"""What a case may use: the clients, the capabilities and small request helpers.

A case never builds a request by hand. The helpers journal every PUT first, so cleanup always
knows what may exist.
"""

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from citelab.clients import Clients, RawClient, Reply
from citelab.documents import DocSpec, body_text
from citelab.hostkit.wire import new_traceparent
from citelab.scratch import Scratch, doc_id
from citelab.suites.base import skip

CONTRACT_ID_PATTERN = "^[a-z0-9][a-z0-9-]{0,99}$"  # openapi DocumentPut path parameter
SEED_LABEL = "citelab"
SEED_PARAGRAPH = "The citelab probe fee is 12 pounds for every probe request."
SEED_QUERY = "What is the citelab probe fee?"
MAX_REQUEST_S = 30.0  # a huge deadline_ms must not set a huge socket timeout
INDEX_WAIT_S = 10.0  # an async provider may take a moment; a synchronous one is already done


def section(caps: dict[str, Any], key: str) -> dict[str, Any]:
    """A capabilities object (limits, supports, provider), or {} when it is missing or not one."""
    value = caps.get(key)
    return value if isinstance(value, dict) else {}


@dataclass
class Ctx:
    clients: Clients
    caps: dict[str, Any]
    scratch: Scratch | None
    run_id: str
    log_path: Path | None = None
    scratch_target: bool = False  # the target file says scratch = true
    seed: DocSpec | None = None
    cache: dict[str, Any] = field(default_factory=dict)

    @property
    def limits(self) -> dict[str, Any]:
        return section(self.caps, "limits")

    @property
    def supports(self) -> dict[str, Any]:
        return section(self.caps, "supports")

    @property
    def today(self) -> date:
        return datetime.now(UTC).date()

    def require_ingest(self) -> None:
        if self.supports.get("ingest") is not True:
            skip("n/a: supports.ingest is not true")

    def other_label(self) -> str | None:
        """A second label the provider lets a document carry, or None if it allows only one."""
        allowed = self.caps.get("ingest_labels")
        if allowed is None:
            return "citelab-alt"
        extra = [x for x in allowed if x != SEED_LABEL]
        return extra[0] if extra else None

    def doc(self, case_id: str, suffix: str = "", **changes: Any) -> DocSpec:
        """A valid document with a fresh id for this case. suffix keeps ids apart inside a case."""
        ident = doc_id(self.run_id, case_id + (f"-{suffix}" if suffix else ""))
        spec = DocSpec(
            ident,
            body_text("Probe note", f"Marker {ident} sits in this paragraph."),
            (SEED_LABEL,),
            self.today.isoformat(),
        )
        return spec.with_(**changes) if changes else spec

    # --- read routes -----------------------------------------------------------------------

    def ground(
        self,
        query: str,
        labels: list[str],
        deadline_ms: int = 5000,
        *,
        client: RawClient | None = None,
        trace: str | None = None,
        timeout: float | None = None,
        **extra: Any,
    ) -> Reply:
        body = {"query": query, "labels": labels, "deadline_ms": deadline_ms, **extra}
        return (client or self.clients.read).request(
            "POST",
            "/v1/ground",
            json.dumps(body).encode(),
            headers={"traceparent": trace or new_traceparent()},
            timeout=timeout or min(deadline_ms / 1000 + 2, MAX_REQUEST_S),
        )

    def capabilities(self, client: RawClient | None = None) -> Reply:
        return (client or self.clients.read).request("GET", "/v1/capabilities")

    # --- write routes ----------------------------------------------------------------------

    def put(
        self,
        spec: DocSpec,
        *,
        dry_run: bool = False,
        client: RawClient | None = None,
        raw: bytes | None = None,
        headers: dict[str, str] | None = None,
        **override: Any,
    ) -> Reply:
        """PUT spec. override replaces body fields; raw replaces the whole body. A write needs the
        scratch namespace (guarded, swept, journalled): only a dry run may go without."""
        if self.scratch is None and not dry_run:
            raise RuntimeError("write without a scratch namespace")
        if self.scratch is not None:
            self.scratch.before_put(spec.id)
        body = raw if raw is not None else json.dumps(spec.body(**override)).encode()
        query = "?dry_run=true" if dry_run else ""
        return (client or self.clients.ingest).request(
            "PUT", f"/v1/documents/{spec.id}{query}", body, headers=headers
        )

    def delete(self, ident: str, reason: str | None = None) -> Reply:
        if self.scratch is None:
            raise RuntimeError("write without a scratch namespace")
        query = f"?reason={reason}" if reason else ""
        reply = self.clients.ingest.request("DELETE", f"/v1/documents/{ident}{query}")
        if reason in (None, "withdrawn") and reply.obj().get("state") == "withdrawn":
            self.scratch.withdrawn(ident)  # only a tombstone that exists is left on purpose
        elif reason == "unrouted" and reply.status == 200:
            self.scratch.deleted(ident)
        return reply

    def get(self, ident: str, client: RawClient | None = None) -> Reply:
        return (client or self.clients.ingest).request("GET", f"/v1/documents/{ident}")

    def list(self, client: RawClient | None = None, **params: str) -> Reply:
        query = f"?{urlencode(params)}" if params else ""
        return (client or self.clients.ingest).request("GET", f"/v1/documents{query}")

    def await_state(self, ident: str, state: str = "indexed", timeout_s: float = INDEX_WAIT_S):
        """Poll GET until the document has this state. Returns the last reply."""
        end, reply = time.monotonic() + timeout_s, self.get(ident)
        while reply.obj().get("state") != state and time.monotonic() < end:
            wait = reply.obj().get("poll_after_ms")
            time.sleep(min(max(wait if type(wait) is int else 100, 20), 1000) / 1000)
            reply = self.get(ident)
        return reply

    def log_text(self) -> str:
        return self.log_path.read_text(errors="replace") if self.log_path else ""
