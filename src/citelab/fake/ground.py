"""POST /v1/ground: validate, queue, search, answer."""

import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from citelab.fake import latency
from citelab.fake.budget import CHARS_PER_TOKEN, fit
from citelab.fake.core import Core
from citelab.fake.errors import ApiError
from citelab.fake.logs import trace_id
from citelab.fake.qa import shape
from citelab.fake.search import Hit, search
from citelab.fake.validate import invalid
from citelab.fake.views import select
from citelab.fake.wire import Reply, Req

BODY_LIMIT = 64 * 1024
FIELDS = {"query", "labels", "deadline_ms", "as_of", "include_superseded", "max_items", "tags"}
FIELDS |= {"want_draft"}
NARROWING = ("as_of", "include_superseded", "tags")
LATE_BY_S = 0.4
LATE_MAX_DEADLINE_MS = 1000  # a long deadline would only slow every other call
LOW_CONFIDENCE_BELOW = 4  # v0.4 S12: fewer shared words than this is a low confidence answer
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class Ask:
    query: str
    labels: list[str]
    deadline_ms: int
    max_items: int | None
    as_of: str | None = None
    include: bool = False
    budget: int | None = None
    timings: bool = False
    bypass: bool = False


def _positive(body: dict[str, Any], key: str) -> int:
    value = body.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise invalid(key)
    return value


def parse(body: Any, core: Core) -> Ask:
    cfg, d = core.cfg, core.defects
    if not isinstance(body, dict):
        raise invalid(None)
    if "unknown_field_rejected" in d:
        for key in body:
            if key not in FIELDS:
                raise invalid(key)
    query, labels = body.get("query"), body.get("labels")
    if not isinstance(query, str) or not query:
        raise invalid("query")
    if not isinstance(labels, list) or not labels or not all(isinstance(x, str) for x in labels):
        raise invalid("labels")
    deadline = _positive(body, "deadline_ms")
    max_items = _positive(body, "max_items") if body.get("max_items") is not None else None
    if "big_deadline_rejected" in d and deadline > cfg.max_deadline_ms:
        raise invalid("deadline_ms")
    if "max_items_rejected" in d and max_items is not None and max_items > cfg.max_items:
        raise invalid("max_items")
    flags = cfg.supports_flags()
    for key in NARROWING:
        if key in body and not flags[key] and not (key == "as_of" and "narrowing_ignored" in d):
            raise ApiError(422, "unsupported_field", key)
    return Ask(
        query,
        labels,
        deadline,
        max_items,
        *_editions(body, core),
        _budget(body, core),
        *latency.options(body, core),
    )


def _budget(body: dict[str, Any], core: Core) -> int | None:
    """v0.5 V5: the smaller of max_evidence_chars and max_evidence_tokens times 4, or None."""
    d, sizes = core.defects, {}
    if not core.cfg.evidence_budget:
        return None
    for key, scale in (("max_evidence_chars", 1), ("max_evidence_tokens", CHARS_PER_TOKEN)):
        if key in body:
            try:
                sizes[key] = _positive(body, key) * (
                    1 if "v5_tokens_not_multiplied" in d else scale
                )
            except ApiError:
                if "v5_invalid_budget_ignored" not in d:
                    raise
    if "v5_both_use_chars" in d and "max_evidence_chars" in sizes:
        return sizes["max_evidence_chars"]
    return min(sizes.values(), default=None)


def _editions(body: dict[str, Any], core: Core) -> tuple[str | None, bool]:
    """v0.4 E9, E11: as_of is a date string and include_superseded a boolean. null is not absent."""
    if not core.cfg.v04:
        return None, False
    as_of, include = body.get("as_of"), body.get("include_superseded")
    if "v4_null_as_absent" not in core.defects:
        for key in FIELDS:
            if key in body and body[key] is None:
                raise invalid(key)
    if as_of is not None:
        try:
            if not isinstance(as_of, str) or not DATE_RE.fullmatch(as_of):
                raise ValueError
            date.fromisoformat(as_of)
        except ValueError:
            raise invalid("as_of") from None
    if include is not None and not isinstance(include, bool):
        raise invalid("include_superseded")
    return as_of, include is True


def _confidence(core: Core, body: dict[str, Any], hits: list[Hit]) -> None:
    """S12: a score gated provider sends low_confidence as a boolean on every found reply."""
    d = core.defects
    if core.cfg.score_gated and "v4_gated_omits_low_confidence" not in d:
        body["low_confidence"] = max(h.score for h in hits) < LOW_CONFIDENCE_BELOW
    elif not core.cfg.score_gated and "v4_ungated_low_confidence_string" in d:
        body["low_confidence"] = "false"


def _title(text: str) -> str:
    first = text.split("\n", 1)[0]
    return first[2:].strip() if first.startswith("# ") else ""


def _evidence(core: Core, hit: Hit, sized: tuple[str, bool, bool] | None = None) -> dict[str, Any]:
    rec, d = hit.record, core.defects
    ident = f"{core.cfg.name}:{rec.id}@{rec.effective_date}"
    if hit.ghost:
        ident += f"#r{rec.revision}"
    if "unstable_evidence_ids" in d:
        ident += f"#{secrets.token_hex(3)}"
    text = sized[0] if sized else rec.text
    if sized and "v5_id_changes_with_budget" in d:
        ident += f"#b{len(text)}"
    # a plain utf-8 hash: the contract's NFKC and whitespace normalisation is not applied here
    whole = rec.text if "v5_sha_whole_doc" in d else text
    digest = hashlib.sha256(whole.encode("utf-8", "surrogatepass")).hexdigest()
    out = {
        "id": ident,
        "text": text,
        "document_id": rec.id,
        "title": _title(rec.text),
        "labels": list(rec.labels),
        "effective_date": rec.effective_date,
        "superseded_by": rec.superseded_by,
        "sha256": "0" * 64 if "sha_mismatch_evidence" in d else digest,
        "score": float(hit.score),
    }
    if core.cfg.v04:
        out["valid_until"] = rec.valid_until
        if "v4_evidence_no_links" in d:
            out["superseded_by"] = out["valid_until"] = None
        if sized and "v5_edition_links_dropped" in d:
            out["superseded_by"] = out["valid_until"] = None
    if sized:
        out["evidence_truncated"], out["exceeds_budget"] = sized[1], sized[2]
        if "v5_truncated_always" in d:
            out["evidence_truncated"] = True
        if "v5_flags_strings" in d:
            out["evidence_truncated"], out["exceeds_budget"] = str(sized[1]), str(sized[2])
    return out


def _items(core: Core, hits: list[Hit], ask: Ask | None) -> tuple[list[dict[str, Any]], bool]:
    """The evidence of a reply, and whether a budget left an item out (V1)."""
    d = core.defects
    if ask is None or ask.budget is None:
        items = [_evidence(core, h) for h in hits]
        if "v5_fields_without_budget" in d:
            for item in items:
                item.update(evidence_truncated=False, exceeds_budget=False)
        return items, False
    room, items, left_out = ask.budget, [], False
    for hit in hits:
        text = hit.record.text
        if "v5_budget_ignored" in d or (
            "v5_edition_whole_text" in d and hit.record.superseded_by is not None
        ):
            items.append(_evidence(core, hit, (text, False, False)))
            continue
        sized = ("", True, True) if room < 10 and "v5_empty_at_tiny" in d else None
        sized = sized or fit(text, ask.query, room, not items)
        if sized is None:
            left_out = True
            continue
        if "v5_inserted_words" in d and sized[1]:
            sized = ("[excerpt] " + sized[0], *sized[1:])
        if "v5_budget_per_item" not in d:
            room -= len(sized[0])
        items.append(_evidence(core, hit, sized))
    return items, left_out and "v5_no_truncated_note" not in d


def _answer(
    core: Core, rid: str, hits: list[Hit] | None, reason: str, ask: Ask | None = None
) -> Reply:
    cfg, d = core.cfg, core.defects
    items, left_out = _items(core, hits or [], ask)
    body: dict[str, Any] = {
        "status": "found" if hits else "none",
        "evidence": items,
        "index_version": core.store.index_version,
        "provider": {"name": cfg.name, "version": cfg.provider_version},
        "request_id": rid * 9 if "long_request_id" in d else rid,  # 144 chars
        "degraded": "degraded_replies" in d and bool(hits),
    }
    if hits and "duplicate_evidence_ids" in d:
        # overwrite the last item once there are two, so S2 (max_items) still holds
        copy = dict(body["evidence"][0])
        body["evidence"][-1:] = [copy] if len(body["evidence"]) > 1 else [body["evidence"][0], copy]
    if hits and cfg.v04:
        _confidence(core, body, hits)
    if not hits and "none_without_reason" not in d:
        body["reason"] = reason
    if left_out:
        body["notes"] = ["truncated"]
    if "notes_not_list" in d:
        body["notes"] = "rerank_skipped"
    return Reply(200, body)


def _serve(core: Core, req: Req, rid: str, started: float, flight: latency.Flight) -> Reply:
    cfg, d = core.cfg, core.defects
    ask = parse(req.read_json(BODY_LIMIT), core)
    if len(ask.query) > cfg.max_query_chars and "long_query_found" not in d:
        return _answer(core, rid, None, "input_too_long")
    flight.ask = ask
    budget_ms = min(ask.deadline_ms, cfg.max_deadline_ms)
    if cfg.contract_v06:
        if stop := latency.delay(core, req, flight, budget_ms):
            return _answer(core, rid, None, stop)
    elif "late_reply" in d and budget_ms <= LATE_MAX_DEADLINE_MS:
        core.stopping.wait(budget_ms / 1000 + LATE_BY_S)
    elif cfg.service_delay_s > 0:
        remaining = started + budget_ms / 1000 - time.monotonic()
        if remaining < cfg.service_delay_s:
            core.stopping.wait(max(remaining, 0))
            return _answer(core, rid, None, "deadline")
        core.stopping.wait(cfg.service_delay_s)
    clamped = ask.max_items or cfg.max_items
    limit = clamped if "max_items_not_clamped" in d else min(clamped, cfg.max_items)
    entries = core.store.searchable(d)
    if cfg.v04:
        today = datetime.now(UTC).date().isoformat()
        entries = select(entries, ask.as_of, ask.include, ask.labels, today, d)
    if "verified_forbidden" in d and "verified" in ask.labels:
        raise ApiError(403, "label_not_allowed")
    if "ground_429" in d:
        raise ApiError(429, "overloaded", headers={"Retry-After": "1"})
    found = search(entries, ask.query, ask.labels, limit, d)
    hits = shape(core, ask.query, ask.labels, found, limit)
    if "v5_status_changes_with_budget" in d and ask.budget == 1:
        hits = []
    return _answer(core, rid, hits, "not_in_corpus", ask)


def handle(core: Core, req: Req) -> Reply:
    started = time.monotonic()
    flight = latency.Flight(started)
    rid = secrets.token_hex(8)
    trace = trace_id(req.headers.get("traceparent")) or "-"
    status = 500
    try:
        if not core.enter(core.cfg.queue_max > 0 and "v6_429_with_queue" not in core.defects):
            raise latency.shed(core)
        flight.entered = time.monotonic()
        try:
            reply = _serve(core, req, rid, started, flight)
        finally:
            core.leave()
        if core.cfg.contract_v06:
            reply = latency.finish(core, reply, flight)
        status = reply.status
        return reply
    except ApiError as err:
        err.request_id = rid
        status = err.status
        raise
    finally:
        core.log.ground(None if "no_trace_log" in core.defects else trace, rid, status)
