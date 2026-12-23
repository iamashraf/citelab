"""The two log lines a provider writes. They hold ids, counts and hashes, never document text."""

import re
import threading
from pathlib import Path

HEX64 = re.compile(r"[0-9a-f]{64}")
TRACEPARENT = re.compile(r"[0-9a-f]{2}-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}")
SAFE_ID = re.compile(r"[A-Za-z0-9._~-]{1,100}")


class Logger:
    def __init__(self, path: Path | None):
        self._path = path
        self._lock = threading.Lock()

    def line(self, text: str) -> None:
        if self._path is None:
            return
        with self._lock, self._path.open("a", encoding="utf-8") as out:
            out.write(text + "\n")

    def ground(self, trace: str | None, request_id: str, status: int) -> None:
        mark = f"trace={trace} " if trace else ""
        self.line(f"ground {mark}request_id={request_id} status={status}")

    def write(
        self,
        op: str,
        doc_id: str,
        revision: object,
        sha: object,
        index_version: str,
        status: int,
        extra: str = "",
    ) -> None:
        """One audit line per write. Anything that is not a plain value is shown as -."""
        ident = doc_id if SAFE_ID.fullmatch(doc_id) else "-"
        rev = revision if isinstance(revision, int) and not isinstance(revision, bool) else "-"
        digest = sha[:12] if isinstance(sha, str) and HEX64.fullmatch(sha) else "-"
        self.line(
            f"write op={op} id={ident} revision={rev} content_sha256={digest} "
            f"index_version={index_version} result={status}{extra}"
        )


def trace_id(traceparent: str | None) -> str | None:
    match = TRACEPARENT.fullmatch(traceparent or "")
    return match.group(1) if match else None
