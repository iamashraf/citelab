"""The scratch namespace: ids, the cleanup journal, the start-of-run sweep and the scratch guard.

Every id a run writes is "citelab-<run6>-<case>". The journal line is flushed to disk before the
PUT, so a crash leaves a record of everything that may exist. Cleanup deletes with
reason=unrouted, which keeps nothing and frees the id.
"""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode

from citelab.clients import Reply, Requester

PREFIX = "citelab-"
MAX_PAGES = 1000  # a provider that never ends a listing cannot hang the run
DELETE_TRIES = 3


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
        """Written ids still to delete, in order. A withdrawn id keeps its tombstone on purpose."""
        if not self.path.exists():
            return []
        last: dict[str, str] = {}
        for line in self.path.read_text().splitlines():
            entry = json.loads(line)
            last[entry["id"]] = entry[
                "op"
            ]  # the latest word on an id wins: it may be written again
        return [ident for ident, op in last.items() if op == "put"]


def list_documents(client: Requester) -> list[dict]:
    """Every record of GET /v1/documents, following the cursor."""
    records: list[dict] = []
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
    raise ScratchError("document listing does not end")


class Scratch:
    def __init__(self, client: Requester, run_id: str, journal: Journal):
        self.client, self.run_id, self.journal = client, run_id, journal
        self.held: set[str] = set()

    def guard(self) -> list[dict]:
        """Refuse a target that holds a document which is not citelab's. Returns the listing."""
        records = list_documents(self.client)
        if any(not str(d.get("id", "")).startswith(PREFIX) for d in records):
            raise NotScratch("not a scratch instance: it holds documents citelab did not write")
        return records

    def sweep(self, records: list[dict]) -> int:
        """Delete what an earlier crashed run left behind. Tombstones stay: they are final."""
        stale = [d["id"] for d in records if d.get("state") != "withdrawn"]
        for ident in stale:
            self._delete_unrouted(ident)
        return len(stale)

    def tombstones(self, records: list[dict]) -> int:
        return sum(1 for d in records if d.get("state") == "withdrawn")

    def before_put(self, ident: str) -> None:
        self.journal.append("put", ident)

    def withdrawn(self, ident: str) -> None:
        self.journal.append("withdrawn", ident)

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
                self.journal.append("deleted", ident)
            else:
                left.append(ident)
        return left

    def _delete_unrouted(self, ident: str) -> bool:
        for attempt in range(DELETE_TRIES):
            reply: Reply = self.client.request("DELETE", f"/v1/documents/{ident}?reason=unrouted")
            if reply.status == 200:
                return True
            if reply.status not in (0, 429, 503):  # only a transient answer is worth a retry
                return False
            time.sleep(0.2 * (attempt + 1))
        return False
