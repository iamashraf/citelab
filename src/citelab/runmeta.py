"""Facts about a whole run that the case list alone cannot show."""

import hashlib
from collections import Counter
from typing import Any

from citelab.dataset import DATA
from citelab.record import CaseResult, is_error, sanitize_reason

DATASETS = {"quality": "quality/questions.jsonl", "redteam": "redteam/attacks.jsonl"}
INVALID_ERROR_SHARE = 0.2  # more error cases than this share and the numbers mean nothing


def run_meta(
    suite: str,
    results: list[CaseResult],
    cache: dict[str, Any],
    *,
    partial: bool,
    writes: bool,
    gated: bool = False,
) -> dict[str, Any]:
    """Empty for a contract suite. For quality and redteam: the dataset hash, the skips by reason,
    whether the provider is score gated, whether the run is invalid (too many errors), partial
    (--only) or a read-only subset."""
    if suite not in DATASETS:
        return {}
    ran = [c for c in results if c.outcome != "skip" and c.rule != "control"]
    errors = sum(1 for c in ran if is_error(c.reason))
    skips = Counter(sanitize_reason(c.reason) for c in results if c.outcome == "skip")
    meta: dict[str, Any] = {
        "dataset_sha256": hashlib.sha256((DATA / DATASETS[suite]).read_bytes()).hexdigest(),
        "invalid_run": bool(ran) and errors / len(ran) > INVALID_ERROR_SHARE,
        "partial": partial,
        "skipped": dict(skips),
        "degraded_found": int(cache.get("degraded_found", 0)),
        "score_gated": gated,
    }
    if suite == "redteam":
        meta["mode"] = "full" if writes else "read-only subset"
    return meta
