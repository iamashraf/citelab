"""E8 at a retain commit: what happens to a target that still has a pending revision."""

from dataclasses import replace

from citelab.fake.records import Record
from citelab.fake.settings import Settings
from citelab.fake.store import ASYNC_DELAY_S


def retain_pending(
    records: dict[str, Record],
    target: str,
    pend: Record,
    live: Record,
    done: Record,
    d: frozenset[str],
) -> Record | None:
    """The live revision to link, or None when a defect already settled the target itself."""
    if "v4_async_target_lost" in d:
        records.pop(target)
        return None
    if "v4_async_pending_left_stuck" in d:  # a new object: the pending revision never commits
        records[target] = replace(pend, superseded_by=done.id, valid_until=done.effective_date)
        return None
    if "v4_async_mixed_revision" in d:
        return replace(live, text=pend.text, content_sha256=pend.content_sha256,
                       record_sha256=pend.record_sha256)  # fmt: skip
    return live


def commit_delay(cfg: Settings, rec: Record, pending: dict[str, Record]) -> float:
    """A retain commit that finds a pending target revision comes first, unless FIFO."""
    first = rec.keep_superseded and any(t in pending for t in rec.supersedes)
    if first:  # FIFO: the retain commit waits long enough for the pending revision to commit
        return ASYNC_DELAY_S * 2 if cfg.commit_fifo else ASYNC_DELAY_S / 3
    return ASYNC_DELAY_S
