"""The scratch namespace: ids, the cleanup journal, the start-of-run sweep and the scratch guard.

Every id a run writes is "citelab-<run6>-<case>". The journal line is flushed to disk before the
PUT, so a crash leaves a record of everything that may exist. Cleanup deletes with
reason=unrouted, which keeps nothing and frees the id. A document a case withdrew leaves a
tombstone that cannot be deleted: cleanup and sweep never touch it, the record counts it.
"""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import quote, urlencode

from citelab.clients import Reply, Requester

PREFIX = "citelab-"
# the only ids that ever go into a path: ours, in the contract's id alphabet
OWN_ID = re.compile(r"citelab-[a-z0-9-]{1,100}")
MAX_PAGES = 1000  # a provider that never ends a listing cannot hang the run
MAX_RECORDS = 100_000
DELETE_TRIES = 3
RETRY_FAILURES = ("timeout", "connect", "transport")  # a tls failure does not heal by waiting
RETRY_STATUSES = (429, 503)
MAX_WAIT_S = 5.0


class ScratchError(Exception):
    """The scratch namespace could not be read or cleaned. No document text is in the message."""


class NotScratch(ScratchError):
    """The target holds documents that are not citelab's, so it is not a scratch instance."""


def doc_id(run_id: str, case_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", case_id.lower()).strip("-")
    return f"{PREFIX}{run_id}-{slug}"


class Journal:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path

    def append(self, op: str, ident: str) -> None:
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"op": op, "id": ident}) + "\n")
            out.flush()
            os.fsync(out.fileno())

    def pending(self) -> list[str]:
        """Written ids still to delete, in order. A withdrawn id is a tombstone, not pending."""
        if not self.path.exists():
            return []
        last: dict[str, str] = {}
        for line in self.path.read_text().splitlines():
            entry = json.loads(line)
            last[entry["id"]] = entry["op"]  # the latest op wins: an id may be written again
        return [ident for ident, op in last.items() if op == "put"]


def list_documents(client: Requester) -> list[dict]:
    """Every record of GET /v1/documents, following the cursor. The provider is untrusted: a
    cursor that repeats or a listing that never ends is an error, not a hang."""
    records: list[dict] = []
    seen: set[str] = set()
    cursor: str | None = None
    for _ in range(MAX_PAGES):
        path = "/v1/documents" + (f"?{urlencode({'cursor': cursor})}" if cursor else "")
        reply = client.request("GET", path)
        if reply.status != 200 or not isinstance(reply.obj().get("documents"), list):
            raise ScratchError(f"cannot list documents: {reply.failure or reply.status}")
        records += [d for d in reply.obj()["documents"] if isinstance(d, dict)]
        cursor = reply.obj().get("next")
        if not cursor:
            return records
        if not isinstance(cursor, str) or cursor in seen or len(records) > MAX_RECORDS:
            raise ScratchError("document listing does not end")
        seen.add(cursor)
    raise ScratchError("document listing does not end")


class Scratch:
    def __init__(self, client: Requester, run_id: str, journal: Journal):
        self.client, self.run_id, self.journal = client, run_id, journal
        self.held: set[str] = set()

    def guard(self) -> list[dict]:
        """Refuse a target that holds a document which is not citelab's. Returns the listing.
        An id from the provider that is not a plain citelab id is never put into a path."""
        records = list_documents(self.client)
        if any(not OWN_ID.fullmatch(str(d.get("id", ""))) for d in records):
            raise NotScratch("not a scratch instance: it holds documents citelab did not write")
        return records

    def sweep(self, records: list[dict]) -> tuple[int, list[str]]:
        """Delete what an earlier crashed run left behind, in any state but withdrawn: a
        tombstone is final, so it is counted (tombstones) and never deleted. Returns how many
        were deleted and the ids that could not be."""
        stale = [d["id"] for d in records if d.get("state") != "withdrawn"]
        failed = [ident for ident in stale if not self._delete_unrouted(ident)]
        return len(stale) - len(failed), failed

    def tombstones(self, records: list[dict]) -> int:
        return sum(1 for d in records if d.get("state") == "withdrawn")

    def before_put(self, ident: str) -> None:
        self.journal.append("put", ident)

    def withdrawn(self, ident: str) -> None:
        self.journal.append("withdrawn", ident)

    def deleted(self, ident: str) -> None:
        self.journal.append("deleted", ident)

    def hold(self, ident: str) -> None:
        """Keep this id through the per-case cleanups (the seed): only the final one deletes it."""
        self.held.add(ident)

    def cleanup(self, final: bool = False) -> list[str]:
        """Delete the journalled ids, so one case never sees another's documents and the store
        stays small. Returns the ids that are still there (ids only)."""
        left = []
        for ident in self.journal.pending():
            if ident in self.held and not final:
                continue
            if self._delete_unrouted(ident):
                self.deleted(ident)
            else:
                left.append(ident)
        return left

    def _delete_unrouted(self, ident: str) -> bool:
        """DELETE is safe to repeat, so a transient answer is retried. 404 means already gone."""
        path = f"/v1/documents/{quote(ident, safe='')}?reason=unrouted"
        for attempt in range(DELETE_TRIES):
            reply: Reply = self.client.request("DELETE", path)
            if reply.status in (200, 404):
                return True
            if reply.status not in RETRY_STATUSES and reply.failure not in RETRY_FAILURES:
                return False
            wait = max(0.2 * (attempt + 1), min(reply.retry_after or 0.0, MAX_WAIT_S))
            time.sleep(wait)
        return False
