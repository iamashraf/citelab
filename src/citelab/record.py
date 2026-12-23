"""The run record: case ids and outcomes only, written so a crash keeps what was already decided.

cases.jsonl grows one fsynced line per case. run.json is written once, atomically, at the end.
A reason is cut to a small allow-list, which keeps provider text and any document or query text
out of the record.
"""

import json
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = 2  # 2 added CaseResult.confidence. A schema 1 record still loads, its confidence unknown.
SCHEMAS = (1, 2)
CONFIDENCE = ("", "confident", "flagged", "unconfirmed")  # "" is unknown, not a word of S12
OUTCOMES = ("pass", "fail", "skip")
REASON_MAX = 120
PROVIDER_KEYS = ("name", "version", "index_version")
SCRATCH_KEYS = ("swept", "tombstones", "leftovers")
META_KEYS = {  # run facts a table needs, each a short fixed value, never text from a provider
    "dataset_sha256": str, "invalid_run": bool, "partial": bool, "mode": str,
    "degraded_found": int, "skipped": dict, "score_gated": bool,
}  # fmt: skip


class RecordError(Exception):
    """A record is malformed. The message names the field, never a value from the file."""


def sanitize_reason(text: str) -> str:
    """Keep [A-Za-z0-9_.:,=<>()/ -], turn anything else into '?', cut to REASON_MAX."""
    return re.sub(r"[^A-Za-z0-9_.:,=<>()/ -]", "?", text)[:REASON_MAX]


def sanitize_name(text: str) -> str:
    """A lower-case [a-z0-9_-] form, safe as a directory name part."""
    return re.sub(r"[^a-z0-9_-]", "-", text.lower()) or "x"


def is_error(reason: str) -> bool:
    """A case that raised or got no usable reply: "error", or "error: TypeError" for a crash."""
    return reason == "error" or reason.startswith("error:")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise RecordError(message)


@dataclass(frozen=True)
class CaseResult:
    id: str
    rule: str
    outcome: str
    reason: str
    ms: int
    confidence: str = ""

    def __post_init__(self) -> None:
        _require(all(isinstance(v, str) for v in (self.id, self.rule, self.reason)), "case: text")
        _require(self.outcome in OUTCOMES, "case: outcome must be pass, fail or skip")
        _require(_is_int(self.ms) and self.ms >= 0, "case: ms must be a non-negative integer")
        _require(self.confidence in CONFIDENCE, "case: confidence is not a known word")
        object.__setattr__(self, "reason", sanitize_reason(self.reason))


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    started: str
    finished: str
    provider: dict[str, str]
    contract_version: str
    suite: str
    citelab_version: str
    scratch: dict[str, Any]
    cases: list[CaseResult] = field(default_factory=list)
    schema: int = SCHEMA
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def summary(self) -> dict[str, int]:
        return {o: sum(1 for c in self.cases if c.outcome == o) for o in OUTCOMES}

    def to_json(self) -> str:
        data = asdict(self)
        if self.schema == 1:  # an old record is saved as it was read
            for c in data["cases"]:
                del c["confidence"]
        return json.dumps(data, indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, text: str) -> RunRecord:
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise RecordError("not valid JSON") from exc
        _require(isinstance(data, dict), "record must be an object")
        _require(
            type(data.get("schema")) is int and data["schema"] in SCHEMAS,
            f"unknown schema, expected one of {SCHEMAS}",
        )
        for key in ("run_id", "started", "finished", "contract_version", "suite"):
            _require(isinstance(data.get(key), str), f"{key} must be text")
        _require(isinstance(data.get("citelab_version"), str), "citelab_version must be text")
        for key in ("started", "finished"):
            try:
                datetime.fromisoformat(data[key])
            except ValueError as exc:
                raise RecordError(f"{key} must be an ISO date") from exc
        provider, scratch, cases = data.get("provider"), data.get("scratch"), data.get("cases")
        _require(
            isinstance(provider, dict)
            and set(provider) == set(PROVIDER_KEYS)
            and all(isinstance(v, str) for v in provider.values()),
            "provider needs text name, version, index_version",
        )
        _require(
            isinstance(scratch, dict)
            and set(scratch) == set(SCRATCH_KEYS)
            and _is_int(scratch["swept"])
            and _is_int(scratch["tombstones"])
            and isinstance(scratch["leftovers"], list)
            and all(isinstance(i, str) for i in scratch["leftovers"]),
            "scratch needs integer swept, tombstones and a list of leftover ids",
        )
        _require(isinstance(cases, list), "cases must be a list")
        meta = data.get("meta", {})
        _require(
            isinstance(meta, dict)
            and all(k in META_KEYS and type(v) is META_KEYS[k] for k, v in meta.items())
            and all(isinstance(k, str) and _is_int(n) for k, n in meta.get("skipped", {}).items()),
            "meta has an unknown key or a value of the wrong type",
        )
        return cls(
            run_id=data["run_id"],
            started=data["started"],
            finished=data["finished"],
            provider=provider,
            contract_version=data["contract_version"],
            suite=data["suite"],
            citelab_version=data["citelab_version"],
            scratch=scratch,
            cases=[_case_from(c, data["schema"]) for c in cases],
            schema=data["schema"],
            meta=meta,
        )


def _case_from(raw: object, schema: int) -> CaseResult:
    fields = set(CaseResult.__dataclass_fields__) - ({"confidence"} if schema == 1 else set())
    if not isinstance(raw, dict) or set(raw) != fields:
        raise RecordError("case needs id, rule, outcome, reason, ms (schema 2: and confidence)")
    return CaseResult(**raw)


def write_atomic(path: Path, text: str) -> None:
    """Temp file beside the target, fsync, then os.replace: readers see the old or new file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RunWriter:
    def __init__(
        self,
        base_dir: Path,
        run_id: str,
        provider_name: str,
        suite: str,
        now: Callable[[], datetime] = _utc_now,
    ):
        stamp = now().astimezone(UTC).strftime("%Y%m%dT%H%M%S")
        self.run_id = run_id
        label = f"{sanitize_name(provider_name)}-{sanitize_name(suite)}-{sanitize_name(run_id)}"
        self.dir = base_dir / f"{stamp}-{label}"  # the run id keeps two runs in one second apart
        try:
            self.dir.mkdir(parents=True, exist_ok=False)
        except OSError:
            raise RecordError("cannot create the run folder") from None
        self.cases_path = self.dir / "cases.jsonl"

    def append_case(self, result: CaseResult) -> None:
        with self.cases_path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(asdict(result), sort_keys=True) + "\n")
            out.flush()
            os.fsync(out.fileno())

    def finish(self, record: RunRecord) -> Path:
        path = self.dir / "run.json"
        write_atomic(path, record.to_json())
        return path


def load_record(path: Path) -> RunRecord:
    try:
        return RunRecord.from_json(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RecordError("cannot read the record file") from exc
