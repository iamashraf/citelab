"""EditionStore: the v0.4 write path on top of the v0.3 store (rules E3 to E8, E17, E18).

The v0.3 Store is untouched, so a fake without v04 behaves exactly as before. The check order
of a PUT is E6: validation (validate.py), own id withdrawn, own id superseded, revision, later
revision, targets, labels, capacity.
"""

from dataclasses import replace
from typing import Any

from citelab.fake.errors import ApiError
from citelab.fake.records import INDEXED, PENDING, Record
from citelab.fake.settings import Settings
from citelab.fake.store import ASYNC_DELAY_S, Ghost, Store
from citelab.fake.validate import Put, invalid


def _superseded(field: str | None = None) -> ApiError:
    return ApiError(409, "superseded", field)


def _key(rec: Record) -> tuple[str, str]:
    return (rec.effective_date or "", rec.id)


class EditionStore(Store):
    def __init__(self, cfg: Settings):
        super().__init__(cfg)
        self._prev: dict[str, Record] = {}  # the live revision under a pending later one (E8)

    # --- PUT -------------------------------------------------------------------------------

    def put(self, put: Put, d: frozenset[str], *, dry_run: bool = False) -> Record | None:
        spec = put.spec
        with self._lock:
            old = self._records.get(spec.id)
            if old is not None and not old.live:
                if "resurrect_after_withdraw" not in d:
                    raise ApiError(409, "withdrawn")
                old = None
            if old is not None and old.superseded_by is not None:
                exact = old.revision == put.revision and old.record_sha256 == put.record_sha256
                if exact and "v4_superseded_repeat_409" not in d:
                    return None if dry_run else old
                if "v4_superseded_put_accepted" not in d:
                    raise _superseded()
            named = self._naming(spec.id, d) if old is None else []
            if named and spec.supersedes:
                if "v4_restore_accepts_supersedes" not in d:
                    raise invalid("supersedes")
                named = []
            if named:
                return self._restore(put, named, d, dry_run)
            if old is not None and "v4_repeat_at_cap_413" in d:
                self._room(None, d)
            if old is not None and self._is_repeat(old, put, d):
                if not dry_run and "repeat_put_changes_index_version" in d:
                    self._bump()
                return None if dry_run else old
            if old is not None and old.keep_superseded:
                self._later_revision(old, put, d)
            current = self._targets(old, put, d)
            self._labels(old, put, current, d)
            self._room(old, d)
            if dry_run:
                return None
            if old is not None:
                self._ghosts.append(Ghost(old, "old", None))
                if self._cfg.ingest_async and old.state == INDEXED:
                    self._prev[spec.id] = old
            return self._store(put, d)

    def _later_revision(self, old: Record, put: Put, d: frozenset[str]) -> None:
        """E7: keep_superseded, then supersedes, then effective_date."""
        spec = put.spec
        checks = [
            ("keep_superseded", spec.keep_superseded or "v4_later_rev_drops_keep_ok" in d),
            (
                "supersedes",
                set(old.supersedes) <= set(spec.supersedes) or "v4_later_rev_drops_target_ok" in d,
            ),
            (
                "effective_date",
                spec.effective_date == old.effective_date or "v4_effective_date_change_ok" in d,
            ),
        ]
        if "v4_precedence_supersedes_first" in d:
            checks[0], checks[1] = checks[1], checks[0]
        for field, ok in checks:
            if not ok:
                raise invalid(field)

    def _targets(self, old: Record | None, put: Put, d: frozenset[str]) -> list[Record]:
        """E4 and E5. Returns the current targets of a retain PUT."""
        spec = put.spec
        if not spec.keep_superseded:
            self._tombstone_targets(spec.supersedes, d)
            return []
        ids = set(spec.supersedes)
        own = set(old.supersedes) if old is not None else set()
        via = {s for t in ids if (r := self._records.get(t)) for s in r.supersedes}
        current = []
        for t in sorted(ids):
            r = self._records.get(t)
            if r is None:
                known = (t in own and "v4_absent_target_422" not in d) or (
                    t in via and "v4_flattened_replay_422" not in d
                )
                if not known and "v4_retain_unknown_ignored" not in d:
                    raise invalid("supersedes")
            elif not r.live:
                if "v4_withdrawn_target_rejected" in d:
                    raise ApiError(409, "withdrawn")
            elif r.state == PENDING and t not in self._prev:
                if "v4_async_pending_target_ok" not in d:
                    raise invalid("supersedes")
            elif r.superseded_by is None:
                if "v4_same_day_refused" in d and r.effective_date == spec.effective_date:
                    raise invalid("effective_date")
                current.append(r)
            elif (r.superseded_by in ids and "v4_chain_conflict_409" in d) or (
                r.superseded_by not in ids | {spec.id} and "v4_second_successor_ok" not in d
            ):
                raise _superseded("supersedes")
        return current

    def _tombstone_targets(self, ids: tuple[str, ...], d: frozenset[str]) -> None:
        """E5: DELETE stays the only erasure of a retained edition or of an id a record names."""
        for t in ids:
            r = self._records.get(t)
            if r is not None and r.live and r.superseded_by is not None:
                if "v4_tombstone_retained_ok" not in d:
                    raise _superseded("supersedes")
            elif r is None and self._naming(t, d):
                if "v4_tombstone_absent_named_ok" not in d:
                    raise _superseded("supersedes")
            elif r is None and "v4_tombstone_unknown_refused" in d:
                raise invalid("supersedes")

    def _labels(self, old: Record | None, put: Put, current: list[Record], d: frozenset[str]):
        """E18: the successor's labels are a subset of every live edition it supersedes."""
        spec = put.spec
        if not spec.keep_superseded:
            return
        mine = set(spec.labels)
        wanted = list(current) if "v4_no_label_subset_check" not in d else []
        if old is not None and old.keep_superseded and "v4_later_rev_skips_label_check" not in d:
            wanted += [r for r in self._records.values() if r.live and r.superseded_by == spec.id]
        if any(not mine <= set(r.labels) for r in wanted):
            raise invalid("labels")

    def _room(self, old: Record | None, d: frozenset[str]) -> None:
        """Capacity (E6 step 8). A retained edition holds a slot (D8)."""
        if old is not None:
            return
        held = sum(
            1
            for r in self._records.values()
            if r.live and (r.superseded_by is None or "v4_retained_free_slot" not in d)
        )
        if held >= self._cfg.max_documents and "no_doc_cap" not in d:
            raise ApiError(413, "too_large", "documents")

    # --- restore (E17) ---------------------------------------------------------------------

    def _naming(self, doc_id: str, d: frozenset[str]) -> list[Record]:
        """The retain records that name this absent id, live or withdrawn."""
        if "v4_restore_current" in d:
            return []
        return [
            r
            for r in self._records.values()
            if r.keep_superseded
            and doc_id in r.supersedes
            and (r.live or "v4_restore_ignores_withdrawn_naming" not in d)
        ]

    @staticmethod
    def _immediate(named: list[Record], d: frozenset[str]) -> Record:
        """The naming record that names no other naming record (E-63)."""
        if "v4_restore_last_naming" in d:
            return max(named, key=_key)
        ids = {r.id for r in named}
        roots = [r for r in named if not set(r.supersedes) & ids]
        return min(roots or named, key=_key)

    def _restore(
        self, put: Put, named: list[Record], d: frozenset[str], dry_run: bool
    ) -> Record | None:
        spec, succ = put.spec, self._immediate(named, d)
        narrowing = not set(succ.labels) <= set(spec.labels)
        if succ.live and narrowing and "v4_restore_skips_label_check" not in d:
            raise invalid("labels")
        self._room(None, d)
        if dry_run:
            return None
        return self._store(put, d, superseded_by=succ.id, valid_until=succ.effective_date)

    def _recompute(self, succ: Record, version: str, moment, d: frozenset[str], only: str) -> None:
        """Each held edition that succ names gets the next one in date order as its successor."""
        held = sorted(
            (r for r in self._records.values() if r.id in succ.supersedes and r.state == INDEXED),
            key=_key,
        )
        if "v4_restore_no_recompute" in d or "v4_restore_last_naming" in d:
            held = [r for r in held if r.id == only]
        later = [*held[1:], succ]
        for rec, nxt in zip(held, later, strict=False):
            self._records[rec.id] = replace(
                rec, superseded_by=nxt.id, valid_until=nxt.effective_date,
                superseded_index_version=version, updated_at=moment,
            )  # fmt: skip

    # --- commit ----------------------------------------------------------------------------

    def _store(self, put: Put, d: frozenset[str], **extra: Any) -> Record:
        rec = super()._store(put, d, **extra)
        if rec.state == PENDING and rec.keep_superseded and "v4_async_supersede_early" in d:
            self._retain(rec, self.index_version, self._now(), d)
        return rec

    def _delay(self, rec: Record) -> float:
        """A retain commit that finds a target's pending revision comes first (E8, E-37)."""
        if rec.keep_superseded and any(t in self._prev for t in rec.supersedes):
            return ASYNC_DELAY_S / 3
        return ASYNC_DELAY_S

    def _finalize(self, rec: Record, d: frozenset[str]) -> Record:
        if not rec.keep_superseded and rec.superseded_by is None:
            self._prev.pop(rec.id, None)
            return super()._finalize(rec, d)
        with self._lock:
            if self._records.get(rec.id) is not rec:
                return rec
            moment, version = self._now(), self._bump()
            done = replace(rec, state=INDEXED, applied_index_version=version, updated_at=moment)
            self._records[rec.id] = done
            self._prev.pop(rec.id, None)
            if done.keep_superseded:
                self._retain(done, version, moment, d)
            elif (succ := self._records.get(done.superseded_by or "")) is not None:
                self._recompute(succ, version, moment, d, done.id)
            return done

    def _retain(self, done: Record, version: str, moment, d: frozenset[str]) -> None:
        """E3: each current target gets superseded_by, valid_until and this swap's version."""
        targets = sorted(done.supersedes)
        if "v4_merge_first_target_only" in d:
            targets = targets[:1]
        for t in targets:
            cur = self._records.get(t)
            if cur is None or t == done.id:
                continue
            if cur.state == PENDING and t in self._prev and "v4_async_pending_rev_wins" not in d:
                cur = self._prev.pop(t)  # E8: the live revision is retained, the pending fails
            again = cur.superseded_by == done.id and "v4_later_rev_resets_links" in d
            if cur.live and (cur.superseded_by is None or again or "v4_second_successor_ok" in d):
                bump = 1 if "v4_bumps_target_revision" in d else 0
                self._records[t] = replace(
                    cur, superseded_by=done.id, valid_until=done.effective_date,
                    superseded_index_version=version, updated_at=moment,
                    revision=cur.revision + bump,
                )  # fmt: skip
                if "v4_chain_flattens" in d:
                    self._relink(t, done)
        if "v4_two_bumps" in d:
            self._bump()

    def _relink(self, middle: str, done: Record) -> None:
        for r in list(self._records.values()):
            if r.superseded_by == middle:
                self._records[r.id] = replace(
                    r, superseded_by=done.id, valid_until=done.effective_date
                )

    # --- DELETE ----------------------------------------------------------------------------

    def delete(self, doc_id: str, reason: str, d: frozenset[str]) -> tuple[Record, str]:
        with self._lock:
            cur = self._records.get(doc_id)
            self._prev.pop(doc_id, None)
            if cur is not None and cur.live and cur.superseded_by is not None:
                self._ghosts.append(Ghost(cur, "kept", None))  # shown by a defect only
            out = super().delete(doc_id, reason, d)
            clears = {
                "withdrawn": "v4_successor_delete_clears_link",
                "unrouted": "v4_unrouted_successor_unlinks",
            }[reason]
            if cur is not None and cur.live and clears in d:
                for r in list(self._records.values()):
                    if r.superseded_by == doc_id:
                        self._records[r.id] = replace(r, superseded_by=None, valid_until=None)
            return out

    def searchable(self, d: frozenset[str]) -> list[tuple[Record, bool]]:
        out = super().searchable(d)
        if "v4_deleted_retained_visible" in d:
            with self._lock:
                out += [(g.record, True) for g in self._ghosts if g.kind == "kept"]
        return out
