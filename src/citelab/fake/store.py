"""The document store: records, tombstones and the one index_version they move.

Every method takes the lock, so a ground read sees one whole state. Records are frozen, so a
snapshot is a cheap copy.
"""

import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from citelab.documents import DocSpec
from citelab.fake.errors import ApiError
from citelab.fake.records import INDEXED, PENDING, WITHDRAWN, Record, now
from citelab.fake.settings import ID_RE, Settings
from citelab.fake.validate import Put

ASYNC_DELAY_S = 0.15
DELETED_VISIBLE_S = 2.0


@dataclass(frozen=True)
class Ghost:
    """A replaced or deleted record that a defect lets ground see."""

    record: Record
    kind: str  # "old" or "deleted"
    until: float | None


class Store:
    def __init__(self, cfg: Settings):
        self._cfg = cfg
        self.defects: frozenset[str] = frozenset()  # set by the Core that owns this store
        self._back = 0
        self._lock = threading.RLock()
        self._records: dict[str, Record] = {}
        self._ghosts: list[Ghost] = []
        self._timers: list[threading.Timer] = []
        self._n = 1
        self._closed = False

    def _now(self) -> datetime:
        """The provider clock: shifted by clock_offset_s, whole seconds when the filter floors or
        the updated_since_stamp_floored defect is on. updated_at_backwards stamps each call one
        second earlier than the call before."""
        moment = now() + timedelta(seconds=self._cfg.clock_offset_s)
        if "updated_at_backwards" in self.defects:
            self._back += 1
            moment -= timedelta(seconds=self._back)
        if self._cfg.clock_tick_s:
            stamp = moment.timestamp()
            moment = datetime.fromtimestamp(stamp - stamp % self._cfg.clock_tick_s, moment.tzinfo)
        whole = self._cfg.updated_since_floor or "updated_since_stamp_floored" in self.defects
        return moment.replace(microsecond=0) if whole else moment

    def other_writer(self) -> None:
        """A second writer on a shared scratch provider: one more tombstone, not live."""
        with self._lock:
            self._tombstone(f"other-writer-{len(self._records)}", self.index_version)

    @property
    def index_version(self) -> str:
        return f"{self._cfg.name}-{self._n}"

    def _bump(self) -> str:
        self._n += 1
        return self.index_version

    def snapshot(self) -> dict[str, Record]:
        with self._lock:
            return dict(self._records)

    def get(self, doc_id: str) -> Record | None:
        with self._lock:
            return self._records.get(doc_id)

    def searchable(self, d: frozenset[str]) -> list[tuple[Record, bool]]:
        """Indexed records, plus the ghosts a defect shows. The flag marks a ghost."""
        with self._lock:
            out = [(r, False) for r in self._records.values() if r.state == INDEXED]
            clock = time.monotonic()
            for g in self._ghosts:
                still_live = (cur := self._records.get(g.record.id)) is not None and cur.live
                if g.kind == "old" and "two_revisions_visible" in d and still_live:
                    out.append((g.record, True))
                if g.kind == "deleted" and "cites_after_delete" in d and clock < (g.until or 0):
                    out.append((g.record, True))
            return out

    def put(self, put: Put, d: frozenset[str], *, dry_run: bool = False) -> Record | None:
        """Apply one PUT. Returns the record now stored, or None for a dry run that passed."""
        spec = put.spec
        with self._lock:
            old = self._records.get(spec.id)
            if old is not None and not old.live:
                if "resurrect_after_withdraw" not in d:
                    raise ApiError(409, "withdrawn")
                old = None
            if old is None:
                live = sum(1 for r in self._records.values() if r.live)
                if live >= self._cfg.max_documents and "no_doc_cap" not in d:
                    raise ApiError(413, "too_large", "documents")
            elif self._is_repeat(old, put, d):
                if not dry_run and "repeat_put_changes_index_version" in d:
                    self._bump()
                return None if dry_run else old
            if dry_run:
                return None
            if old is not None:
                self._ghosts.append(Ghost(old, "old", None))
            return self._store(put, d)

    @staticmethod
    def _is_repeat(old: Record, put: Put, d: frozenset[str]) -> bool:
        """I2 against a live record: True for a no-op, False for a replace, else a 409."""
        if put.revision < old.revision and "stale_revision_accepted" not in d:
            raise ApiError(409, "stale_revision")
        if put.revision != old.revision:
            return False
        if "label_change_noop" in d:  # equal when everything but the labels is equal
            bare = DocSpec(
                old.id, old.text, (), old.effective_date or "", None, old.supersedes, old.tags
            )
            same = bare.record_sha256() == put.spec.with_(labels=()).record_sha256()
        else:
            same = old.record_sha256 == put.record_sha256
        if not same and "revision_conflict_overwrites" not in d:
            raise ApiError(409, "revision_conflict")
        return same

    def _store(self, put: Put, d: frozenset[str], **extra: Any) -> Record:
        spec = put.spec
        pending = self._cfg.ingest_async
        rec = Record(
            id=spec.id,
            revision=put.revision,
            state=PENDING if pending else INDEXED,
            text=spec.text,
            labels=tuple(sorted(set(spec.labels))),
            tags=tuple(sorted(set(spec.tags))),
            supersedes=tuple(sorted(set(spec.supersedes))),
            updated_at=self._now(),
            effective_date=spec.effective_date,
            content_sha256=put.content_sha256,
            record_sha256=put.record_sha256,
            keep_superseded=spec.keep_superseded,
            **extra,
        )
        self._records[spec.id] = rec
        if not pending:
            return self._finalize(rec, d)
        if "async_never_indexed" not in d and not self._closed:
            timer = threading.Timer(self._delay(rec), self._finalize, args=(rec, d))
            timer.daemon = True
            self._timers = [t for t in self._timers if t.is_alive()]
            self._timers.append(timer)
            timer.start()
        return rec

    def _delay(self, rec: Record) -> float:
        return ASYNC_DELAY_S

    def _finalize(self, rec: Record, d: frozenset[str]) -> Record:
        """Make rec visible and tombstone what it supersedes: one swap, one index_version."""
        with self._lock:
            if self._records.get(rec.id) is not rec:
                return rec  # replaced or withdrawn while it was pending
            moment = self._now()
            version = self._bump()
            done = replace(
                rec,
                state=INDEXED,
                applied_index_version=version,
                updated_at=moment,
            )
            self._records[rec.id] = done
            if "supersede_keeps_old" not in d:
                for old_id in rec.supersedes:
                    if old_id != rec.id:  # supersedes_self_ok: the new document stays
                        self._tombstone(old_id, version)
            return done

    def _tombstone(self, doc_id: str, version: str) -> None:
        cur = self._records.get(doc_id)
        if cur is not None and not cur.live:
            return
        moment = self._now()
        base = cur or Record(doc_id, 0, WITHDRAWN)
        self._records[doc_id] = replace(
            base,
            state=WITHDRAWN,
            text="",
            updated_at=moment,
            withdrawn_at=moment,
            withdrawn_index_version=version,
        )

    def tombstone_all(self, ids: list[str]) -> None:
        """Tombstone every valid id in one step (the supersede_partial defect uses it)."""
        wanted = [i for i in ids if isinstance(i, str) and ID_RE.fullmatch(i)]
        with self._lock:
            version = self._bump()
            for doc_id in wanted:
                self._tombstone(doc_id, version)

    def delete(self, doc_id: str, reason: str, d: frozenset[str]) -> tuple[Record, str]:
        """DELETE (I3). Returns the record to show and the state to show it with."""
        with self._lock:
            cur = self._records.get(doc_id)
            if reason == "unrouted":
                return self._unroute(doc_id, cur, d)
            if cur is not None and not cur.live:
                if "delete_twice_404" in d:
                    raise ApiError(404, "not_found")
                return cur, WITHDRAWN
            if cur is None and "tombstone_missing_for_unknown" in d:
                raise ApiError(404, "not_found")
            if cur is not None:
                self._ghosts.append(Ghost(cur, "deleted", time.monotonic() + DELETED_VISIBLE_S))
            self._tombstone(doc_id, self._bump())
            return self._records[doc_id], WITHDRAWN

    def _unroute(self, doc_id: str, cur: Record | None, d: frozenset[str]) -> tuple[Record, str]:
        if cur is None:
            return Record(doc_id, 0, WITHDRAWN), "unrouted"
        version = self._bump()
        if cur.live:
            self._ghosts.append(Ghost(cur, "deleted", time.monotonic() + DELETED_VISIBLE_S))
        if "unrouted_keeps_tombstone" in d:
            self._tombstone(doc_id, version)
        else:
            del self._records[doc_id]
        return cur, "unrouted"

    def close(self) -> None:
        with self._lock:
            self._closed = True
            for timer in self._timers:
                timer.cancel()
