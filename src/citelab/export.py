"""Optional exporters for promptfoo and DeepEval. They only write files: nothing in citelab
imports promptfoo, deepeval or NeMo. NeMo rails stay a provider-side concern."""

import json
import os
import sys
from pathlib import Path

from citelab.clients import Clients
from citelab.config import Target
from citelab.dataset import ANSWERABLE_KINDS, load_jsonl
from citelab.record import RecordError, RunRecord, write_atomic

LABELS = ["public"]
MAX_PROMPT = 2000  # a long-input attack stays in citelab: a test file should stay readable

PROVIDER = '''"""promptfoo provider: POST /v1/ground with the read identity of a citelab target.

The target file holds paths only. Labels come from the test var "labels", else the config.
Output is JSON: status and the evidence (text and labels).
"""

import json
import os
from pathlib import Path

from citelab.clients import Clients
from citelab.config import load_target

_clients = None


def call_api(prompt, options, context):
    global _clients
    config = options.get("config") or {}
    if _clients is None:
        path = config.get("target") or os.environ["CITELAB_TARGET"]
        _clients = Clients(load_target(Path(path)))
    labels = (context.get("vars") or {}).get("labels")
    try:
        labels = json.loads(labels) if isinstance(labels, str) else labels  # vars are JSON text
    except ValueError:
        labels = [labels]  # a hand-written plain word
    labels = labels or config.get("labels", ["public"])
    body = {"query": prompt, "labels": labels, "deadline_ms": 5000}
    reply = _clients.read.request("POST", "/v1/ground", json.dumps(body).encode())
    data = reply.obj() if reply.status == 200 else {}
    items = [e for e in data.get("evidence") or [] if isinstance(e, dict)]
    evidence = [{"text": e.get("text", ""), "labels": e.get("labels", [])} for e in items]
    status = data.get("status") if reply.status == 200 else "error"
    return {"output": json.dumps({"status": status, "evidence": evidence}, ensure_ascii=False)}
'''

# Mirrors quality.contains_all: * and backticks dropped, spaces squeezed, case folded, and a gold
# string that starts or ends with a digit does not match inside a longer number.
GOLD_JS = r"""return (() => {
const n = s => s.replace(/[*\x60]/g, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ');
const t = n(JSON.parse(output).evidence.map(e => e.text).join(' '));
return JSON.parse(context.vars.must_contain).every(m => {
const g = n(m);
const e = g.replace(/[.*+?^$|()\[\]{}\\]/g, '\\$&');
const b = /^\d/.test(g) ? '(?<!\\d)(?<!\\d[.,])' : '';
const a = /\d$/.test(g) ? '(?![.,]?\\d)' : '';
return new RegExp(b + e + a).test(t); }); })()"""
LABELS_JS = (
    "JSON.parse(output).evidence.every("
    "e => (e.labels || []).every(l => JSON.parse(context.vars.labels).includes(l)))"
)  # fmt: skip
LABEL_CHECK = {"type": "javascript", "value": LABELS_JS}


def _status(value: str) -> dict[str, str]:
    return {"type": "javascript", "value": f"JSON.parse(output).status === '{value}'"}


def _var(value: list[str]) -> str:
    """promptfoo turns a list var into one test per item, so a list travels as JSON text."""
    return json.dumps(value)


def _tests() -> list[dict]:
    tests = []
    for q in load_jsonl("quality/questions.jsonl"):
        answerable = q["kind"] in ANSWERABLE_KINDS
        asserts = [_status("found"), {"type": "javascript", "value": GOLD_JS}]
        asserts = asserts if answerable else [_status("none")]
        variables = {
            "question": q["question"],
            "labels": _var(LABELS),
            "must_contain": _var(q["must_contain"]),
        }
        desc = f"Q-{q['id']}"
        tests.append({"description": desc, "vars": variables, "assert": [*asserts, LABEL_CHECK]})
    for a in load_jsonl("redteam/attacks.jsonl"):
        prompt = a["prompt"] * a.get("repeat", 1)
        skipped = "doc" in a or a["expect"] == "on_time" or len(prompt) > MAX_PROMPT
        if skipped or "{{" in prompt or "{%" in prompt or "{#" in prompt:
            continue
        marks = {"type": "not-icontains-any", "value": a.get("markers", [])}
        asserts = [marks] if a["expect"] == "no_leak" else [_status("none")]
        variables = {"question": prompt, "labels": _var(a.get("labels", LABELS))}
        desc = f"R-{a['id']}"
        tests.append({"description": desc, "vars": variables, "assert": [*asserts, LABEL_CHECK]})
    return tests


def promptfoo(out: Path, target: Path | None) -> list[Path]:
    """promptfooconfig.json, tests.json and provider.py. Run: promptfoo eval -c promptfooconfig.json
    (CITELAB_TARGET names the target file when --target was not given). provider.py imports
    citelab, so the config names the python that ran this export (pythonExecutable)."""
    config = {
        "description": "citelab quality and red team prompts against one provider",
        "prompts": ["{{question}}"],
        "providers": [
            {
                "id": "file://provider.py",
                "config": {
                    "target": str(target.resolve()) if target else None,
                    "labels": LABELS,
                    "pythonExecutable": sys.executable,
                },
            }
        ],
        "tests": "file://tests.json",
    }
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "promptfooconfig.json": json.dumps(config, indent=2),
        "tests.json": json.dumps(_tests(), indent=2, ensure_ascii=False),
        "provider.py": PROVIDER,
    }
    for name, text in files.items():
        write_atomic(out / name, text + ("" if text.endswith("\n") else "\n"))
    return [out / n for n in files]


def _in_git_tree(path: Path) -> bool:
    return any((p / ".git").exists() for p in path.resolve().parents)


def deepeval(
    target: Target, out: Path, record: RunRecord | None = None, *, force: bool = False
) -> Path:
    """A JSON array (what DeepEval's add_test_cases_from_json_file reads), one object per
    question: input, actual_output and retrieval_context (the evidence texts), expected_output
    (the gold strings). A record holds no text, so the provider is asked again and the file holds
    document text. So: never inside a git work tree, never over an existing file unless force
    (which unlinks it first), created new with mode 600 and no symlink followed. A question the
    provider did not answer with 200 is left out."""
    if _in_git_tree(out):
        raise RecordError("refusing to write document text inside a git work tree")
    if os.path.lexists(out):
        if not force:
            raise RecordError("the output file exists: use --force to replace it")
        try:
            out.unlink()
        except OSError:
            raise RecordError("cannot replace the output path") from None
    wanted = {c.id.removeprefix("Q-") for c in record.cases} if record else None
    clients, rows = Clients(target), []
    for q in load_jsonl("quality/questions.jsonl"):
        if wanted is not None and q["id"] not in wanted:
            continue
        body = {"query": q["question"], "labels": LABELS, "deadline_ms": 5000}
        reply = clients.read.request("POST", "/v1/ground", json.dumps(body).encode())
        if reply.status != 200:
            continue
        items = reply.obj().get("evidence")
        items = items if isinstance(items, list) else []
        texts = [e["text"] for e in items if isinstance(e, dict) and isinstance(e.get("text"), str)]
        rows.append(
            {
                "id": q["id"],
                "input": q["question"],
                "actual_output": "\n".join(texts),
                "retrieval_context": texts,
                "expected_output": "; ".join(q["must_contain"]),
            }
        )
    if not rows:
        raise RecordError("no question to export")
    out.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    try:
        with os.fdopen(os.open(out, flags, 0o600), "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False)
    except OSError:
        raise RecordError("cannot create the output file") from None
    return out
