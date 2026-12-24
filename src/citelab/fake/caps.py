"""GET /v1/capabilities."""

from citelab.fake import latency
from citelab.fake.budget import CHARS_PER_TOKEN
from citelab.fake.core import Core
from citelab.fake.settings import ID_PATTERN
from citelab.fake.wire import Reply


def _load(core: Core) -> dict[str, object]:
    """S11 and rev 7: a provider with no admission queue says queue_max 0 and queue_depth 0."""
    depth = 3 if "v4_load_inconsistent" in core.defects else 0
    return {
        "queue_depth": depth, "queue_max": latency.load_queue_max(core),
        "p50_ms": None, "p95_ms": None,
        "shed_total": core.shed_total, "in_flight": core.in_flight,
    }  # fmt: skip


def capabilities(core: Core) -> Reply:
    cfg, d = core.cfg, core.defects
    limits: dict[str, object] = {
        "max_query_chars": cfg.max_query_chars,
        "max_items": cfg.max_items,
        "max_item_chars": cfg.max_document_bytes,
        "max_concurrency": cfg.max_concurrency,
        "max_deadline_ms": cfg.max_deadline_ms,
    }
    supports: dict[str, bool] = cfg.supports_flags()
    body: dict[str, object] = {
        "contract": "v0.3"
        if "bad_contract_version" in d
        else (
            cfg.contract
            or (
                "0.6"
                if cfg.contract_v06
                else "0.5"
                if cfg.evidence_budget
                else "0.4"
                if cfg.v04
                else "0.3"
            )
        ),
        "provider": {"name": cfg.name, "version": cfg.provider_version},
        "provenance": "quotable",
        "labels": list(cfg.ingest_labels or ("public", "verified")),
        "limits": limits,
        "index_version": core.store.index_version,
        "supports": supports,
    }
    if cfg.ingest:
        limits.update(
            max_document_bytes=cfg.max_document_bytes,
            max_documents=cfg.max_documents,
            max_ingest_body_bytes=cfg.max_ingest_body_bytes,
            document_id_pattern=ID_PATTERN[1:-1] if "unanchored_id_pattern" in d else ID_PATTERN,
            reserved_ids=list(cfg.reserved_ids),
        )
        supports.update(ingest=True, ingest_async=cfg.ingest_async)
        if cfg.ingest_labels is not None:
            body["ingest_labels"] = list(cfg.ingest_labels)
    if cfg.v04:
        supports["supersedes_mode"] = cfg.supersedes_mode  # type: ignore[assignment]
        if cfg.score_gated:
            supports["score_gated"] = True
        body["load"] = _load(core)
    if cfg.evidence_budget:
        supports["evidence_budget"] = True
        if "v5_no_chars_per_token" not in d:
            limits["evidence_chars_per_token"] = CHARS_PER_TOKEN
    if cfg.contract_v06:
        latency.extend(core, body)
    if "no_index_version" in d:
        del body["index_version"]
    return Reply(200, body)
