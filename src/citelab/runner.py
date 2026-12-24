"""One run of a suite against one target: checks, scratch setup, cases, cleanup, record."""

import re
import time
import uuid
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from citelab import __version__
from citelab.clients import Clients
from citelab.config import Target
from citelab.documents import body_text
from citelab.lock import target_lock
from citelab.record import CaseResult, RunRecord, RunWriter, sanitize_reason
from citelab.runmeta import run_meta
from citelab.scratch import Journal, Scratch, ScratchError, doc_id
from citelab.suites.base import NEED_REASON, Case, CaseFailed, CaseSkipped, Need, Outcome
from citelab.suites.catalog import READ_ONLY, REQUIRES, load_suite
from citelab.suites.context import (
    CONTRACT_ID_PATTERN,
    SEED_LABEL,
    SEED_PARAGRAPH,
    Ctx,
    section,
)

MAX_META_CHARS = 64


class RunError(Exception):
    """The run cannot start or cannot be trusted. Nothing here holds a secret or document text."""


@dataclass(frozen=True)
class RunOptions:
    out_dir: Path
    suite: str = "contract"
    only: frozenset[str] | None = None  # case ids; None runs all
    run_id: str | None = None


def _clean(value: object) -> str:
    """Provider-controlled text that goes into the record: allow-listed characters, short."""
    return sanitize_reason("" if value is None else str(value))[:MAX_META_CHARS]


def _capabilities(clients: Clients) -> dict[str, Any]:
    reply = clients.read.request("GET", "/v1/capabilities")
    caps = reply.obj()
    if reply.status != 200 or not isinstance(caps.get("contract"), str):
        raise RunError(f"capabilities unavailable: {reply.failure or reply.status}")
    return caps


def _contract_minor(contract: str) -> int | None:
    match = re.fullmatch(r"0\.(\d+)", contract)
    return int(match.group(1)) if match else None


def _meets(contract: str, required: str) -> bool:
    """Major 0 and a minor at least the required one: 0.5 meets 0.4, 0.3 does not."""
    have, need = _contract_minor(contract), _contract_minor(required)
    return have is not None and need is not None and have >= need


def _prepare_scratch(
    target: Target, clients: Clients, caps: dict[str, Any], run_id: str, run_dir: Path,
    cases: list[Case],
) -> tuple[Scratch, int, int]:  # fmt: skip
    """Refuse a non-scratch target, sweep earlier leftovers. Returns scratch, swept, tombstones."""
    if not target.scratch:
        raise RunError("refusing to write: the target is not marked scratch = true")
    _check_id_rules(section(caps, "limits"), run_id, cases)
    scratch = Scratch(clients.ingest, run_id, Journal(run_dir / "journal.jsonl"))
    try:
        records = scratch.guard()
        swept, failed = scratch.sweep(records)
    except ScratchError as err:
        raise RunError(str(err)) from None
    if failed:
        raise RunError(f"the sweep could not delete: {', '.join(failed)}")
    return scratch, swept, scratch.tombstones(records)


def _check_id_rules(limits: dict[str, Any], run_id: str, cases: list[Case]) -> None:
    """citelab's ids follow the contract pattern. S-limits-pattern judges the published one."""
    reserved = limits.get("reserved_ids", [])
    if not isinstance(reserved, list) or not all(isinstance(r, str) for r in reserved):
        raise RunError("capabilities limits.reserved_ids is not a list of strings")
    longest = doc_id(run_id, max((c.id for c in cases), key=len) + "-xx")
    if re.fullmatch(CONTRACT_ID_PATTERN, longest) is None or longest in reserved:
        raise RunError("citelab ids do not fit the contract's document_id_pattern")


def _seed(ctx: Ctx) -> str | None:
    """Write and index the seed document. Returns None, or a short code saying why not."""
    spec = ctx.doc("seed", text=body_text("Probe fee", SEED_PARAGRAPH), labels=(SEED_LABEL,))
    put = ctx.put(spec)
    if put.status not in (200, 202):
        return f"put_{put.failure or put.status}"
    if ctx.await_state(spec.id).obj().get("state") != "indexed":
        return "not_indexed"
    ctx.seed = spec
    if ctx.scratch is not None:
        ctx.scratch.hold(spec.id)
    return None


def _skip_reason(
    case: Case, ctx: Ctx, target: Target, seed_code: str | None, minor: int | None,
    required: str | None = None,
):  # fmt: skip
    if required is not None and not _meets(str(ctx.caps.get("contract")), required):
        return f"provider not v{required}"
    if minor is None and case.rule != "B5":  # fail closed: only the version check still runs
        return "n/a: contract major differs"
    if case.rule.startswith("I") and minor is not None and minor < 3:
        return f"n/a: contract {ctx.caps.get('contract')} has no write path"
    needs = {
        Need.INGEST: ctx.clients.has("ingest"),
        Need.OTHER: ctx.clients.has("other"),
        Need.LOG: target.log_path is not None,
        Need.SEED: ctx.seed is not None,
    }
    for need in Need:
        if need in case.needs and not needs[need]:
            if need is Need.SEED and seed_code:
                return f"seed failed: {seed_code}"
            return NEED_REASON[need]
    return None


def _run_case(case: Case, ctx: Ctx, skip_reason: str | None) -> CaseResult:
    start = time.monotonic()
    outcome, reason = Outcome.PASS, ""
    if skip_reason:
        outcome, reason = Outcome.SKIP, skip_reason
    else:
        try:
            reason = case.run(ctx) or ""
        except CaseSkipped as err:
            outcome, reason = Outcome.SKIP, str(err)
        except CaseFailed as err:
            outcome, reason = Outcome.FAIL, str(err)
        except Exception as err:  # a case bug or a provider surprise: the type is the whole story
            outcome, reason = Outcome.FAIL, f"error: {type(err).__name__}"
    ms = round((time.monotonic() - start) * 1000)
    confidence = ctx.cache.pop("confidence", "")  # on every path, so it never leaks to a next case
    return CaseResult(case.id, case.rule, str(outcome), sanitize_reason(reason), ms, confidence)


def run_suite(
    target: Target,
    options: RunOptions,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> tuple[RunRecord, Path]:
    """A scratch provider takes one run at a time, whatever --out says."""
    with target_lock(target.url) if target.scratch else nullcontext():
        return _run_suite(target, options, clock)


def _run_suite(
    target: Target, options: RunOptions, clock: Callable[[], datetime]
) -> tuple[RunRecord, Path]:
    run_id = options.run_id or uuid.uuid4().hex[:6]
    started = clock()
    clients = Clients(target)
    caps = _capabilities(clients)
    minor = _contract_minor(caps["contract"])
    cases = [c for c in load_suite(options.suite) if options.only is None or c.id in options.only]
    if options.only and len(cases) != len(options.only):
        raise RunError("unknown case id in --only")
    provider = section(caps, "provider")
    writer = RunWriter(options.out_dir, run_id, target.name, options.suite)
    ingest_on = section(caps, "supports").get("ingest") is True
    required = REQUIRES.get(options.suite)
    wrong = required is not None and not _meets(
        caps["contract"], required
    )  # no write to the wrong contract
    writes = minor is not None and clients.has("ingest") and ingest_on and not wrong
    writes = writes and options.suite not in READ_ONLY
    scratch: Scratch | None = None
    swept = tombstones = 0
    results: list[CaseResult] = []
    ctx = Ctx(clients, caps, None, run_id, target.log_path, scratch_target=target.scratch)
    try:
        seed_code = None
        if writes:
            scratch, swept, tombstones = _prepare_scratch(
                target, clients, caps, run_id, writer.dir, cases
            )  # fmt: skip
            ctx.scratch = scratch
            seed_code = _seed(ctx)
        for case in cases:
            result = _run_case(
                case, ctx, _skip_reason(case, ctx, target, seed_code, minor, required)
            )
            writer.append_case(result)
            results.append(result)
            if scratch:
                scratch.cleanup()
    finally:
        leftovers = scratch.cleanup(final=True) if scratch else []
    record = RunRecord(
        run_id=run_id,
        started=started.isoformat(),
        finished=clock().isoformat(),
        provider={
            "name": target.name,
            "version": _clean(provider.get("version")),
            "index_version": _clean(caps.get("index_version")),
        },
        contract_version=caps["contract"],
        suite=options.suite,
        citelab_version=__version__,
        scratch={"swept": swept, "tombstones": tombstones, "leftovers": leftovers},
        cases=results,
        meta=run_meta(
            options.suite,
            results,
            ctx.cache,
            partial=options.only is not None,
            writes=writes,
            gated=ctx.supports.get("score_gated") is True,
        ),
    )
    return record, writer.finish(record)
