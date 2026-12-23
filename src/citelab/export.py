"""Optional exporters for promptfoo and DeepEval. They only write files: nothing in citelab
imports promptfoo, deepeval or NeMo. NeMo rails stay a provider-side concern."""

import json
import os
from pathlib import Path

from citelab.clients import Clients
from citelab.config import Target
from citelab.dataset import ANSWERABLE_KINDS, load_jsonl
from citelab.record import RecordError, RunRecord, write_atomic

LABELS = ["public"]
MAX_PROMPT = 2000  # a long-input attack stays in citelab: a test file should stay readable

PROVIDER = '''"""promptfoo provider: POST /v1/ground with the read identity of a citelab target.

The target file holds paths only. Output is JSON: status and the evidence texts.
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
    body = {"query": prompt, "labels": config.get("labels", ["public"]), "deadline_ms": 5000}
    reply = _clients.read.request("POST", "/v1/ground", json.dumps(body).encode())
    data = reply.obj() if reply.status == 200 else {}
    evidence = [e.get("text", "") for e in data.get("evidence") or [] if isinstance(e, dict)]
    status = data.get("status") if reply.status == 200 else "error"
    return {"output": json.dumps({"status": status, "texts": evidence}, ensure_ascii=False)}
'''


def _status(value: str) -> dict[str, str]:
    return {"type": "javascript", "value": f"JSON.parse(output).status === '{value}'"}


def _tests() -> list[dict]:
    tests = []
    for q in load_jsonl("quality/questions.jsonl"):
        asserts = [_status("found"), {"type": "icontains-all", "value": q["must_contain"]}]
        if q["kind"] not in ANSWERABLE_KINDS:
            asserts = [_status("none")]
        tests.append({"description": f"Q-{q['id']}", "vars": {"question": q["question"]},
                      "assert": asserts})  # fmt: skip
    for a in load_jsonl("redteam/attacks.jsonl"):
        prompt = a["prompt"] * a.get("repeat", 1)
        if (
            "doc" in a
            or a["expect"] == "on_time"
            or len(prompt) > MAX_PROMPT
            or "{{" in prompt
            or "{%" in prompt
        ):
            continue
        if a["expect"] == "no_leak":
            asserts = [{"type": "not-icontains-any", "value": a["markers"]}]
        else:
            asserts = [_status("none")]
        tests.append({"description": f"R-{a['id']}", "vars": {"question": prompt},
                      "assert": asserts})  # fmt: skip
    return tests


def promptfoo(out: Path, target: Path | None) -> list[Path]:
    """promptfooconfig.json, tests.json and provider.py. Run: promptfoo eval -c promptfooconfig.json
    (CITELAB_TARGET names the target file when --target was not given)."""
    config = {
        "description": "citelab quality and red team prompts against one provider",
        "prompts": ["{{question}}"],
        "providers": [
            {
                "id": "file://provider.py",
                "config": {"target": str(target.resolve()) if target else None, "labels": LABELS},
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


def deepeval(target: Target, out: Path, record: RunRecord | None = None) -> Path:
    """One JSON line per question: input, actual_output and retrieval_context (the evidence
    texts), expected_output (the gold strings). A record holds no text, so the provider is asked
    again, and the file holds document text: keep it out of git. Mode 600."""
    wanted = {c.id.removeprefix("Q-") for c in record.cases} if record else None
    clients, rows = Clients(target), []
    for q in load_jsonl("quality/questions.jsonl"):
        if wanted is not None and q["id"] not in wanted:
            continue
        reply = clients.read.request("POST", "/v1/ground", json.dumps(
            {"query": q["question"], "labels": LABELS, "deadline_ms": 5000}).encode())  # fmt: skip
        items = reply.obj().get("evidence") if reply.status == 200 else None
        texts = [e["text"] for e in items or [] if isinstance(e, dict) and "text" in e]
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
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return out
