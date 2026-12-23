"""mTLS clients. One per identity, so a read credential never reaches a write route by accident.

RawClient never raises on a bad answer: a case wants to see the status the provider chose.
"""

import json
import ssl
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from citelab.config import Identity, Target
from citelab.hostkit.client import GroundClient, _ConnectError
from citelab.hostkit.results import ProviderUnavailable

MAX_BODY = 8 << 20  # a document list can be long; anything larger is an outage
Who = Literal["read", "ingest", "other"]


@dataclass(frozen=True)
class Reply:
    """status 0 means no HTTP answer: failure then says why (tls, timeout, connect, transport)."""

    status: int
    body: bytes = b""
    retry_after: float | None = None
    elapsed_ms: int = 0
    failure: str | None = None

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError, RecursionError:
            return None

    def obj(self) -> dict[str, Any]:
        value = self.json()
        return value if isinstance(value, dict) else {}

    @property
    def error(self) -> str | None:
        code = self.obj().get("error")
        return code if isinstance(code, str) else None

    @property
    def field(self) -> str | None:
        name = self.obj().get("field")
        return name if isinstance(name, str) else None


class Requester(Protocol):
    """What the scratch manager and the cases need from a client."""

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        *,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Reply: ...


class RawClient(GroundClient):
    def _headers(self, has_body: bool, extra: dict | None) -> dict:
        headers = super()._headers(has_body, None)
        headers.update(extra or {})  # a case may replace Content-Type or Authorization
        return headers

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        *,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Reply:
        start = time.monotonic()
        try:
            out = self._send(method, path, body, timeout or self.timeout_s, headers)
        except _ConnectError:
            return Reply(0, failure="connect", elapsed_ms=_ms(start))
        except ProviderUnavailable as err:
            return Reply(0, failure=err.reason, elapsed_ms=_ms(start))
        return Reply(out[0], out[1], getattr(out, "retry_after", None), _ms(start))


def _ms(start: float) -> int:
    return round((time.monotonic() - start) * 1000)


def tls_context(ca: Path, cert: Path | None = None, key: Path | None = None) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_verify_locations(cafile=str(ca))
    if cert is not None and key is not None:
        ctx.load_cert_chain(str(cert), str(key))
    return ctx


class Clients:
    """Builds a client for any pairing of client certificate and bearer token. The matching pairs
    are read and ingest. Mixed pairs (read cert with the ingest token) are for refusal cases.
    The other identity has no token of its own: probe("other", "read")."""

    def __init__(self, target: Target, timeout_s: float = 5.0):
        self._target, self._timeout = target, timeout_s
        self._cache: dict[tuple[Who | None, Who | None], RawClient] = {}

    def _identity(self, who: Who | None) -> Identity | None:
        return None if who is None else getattr(self._target, who)

    def has(self, who: Who) -> bool:
        return self._identity(who) is not None

    def probe(self, cert: Who | None, token: Who | None) -> RawClient:
        """cert None: connect with no client certificate. token None: send no bearer token."""
        key = (cert, token)
        if key not in self._cache:
            owner, holder = self._identity(cert), self._identity(token)
            if (cert and owner is None) or (token and holder is None):
                raise LookupError("identity not configured")
            ctx = tls_context(
                self._target.ca_path, owner.cert_path if owner else None,
                owner.key_path if owner else None,
            )  # fmt: skip
            self._cache[key] = RawClient(
                self._target.url,
                holder.token if holder else None,
                timeout_s=self._timeout,
                max_body=MAX_BODY,
                ssl_context=ctx,
            )
        return self._cache[key]

    @property
    def read(self) -> RawClient:
        return self.probe("read", "read")

    @property
    def ingest(self) -> RawClient:
        return self.probe("ingest", "ingest")
