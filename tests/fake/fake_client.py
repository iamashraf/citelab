"""A tiny https client built from ssl and http.client, so the fake is tested on its own."""

import http.client
import json
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from citelab.fake import ServerTls
from pki import Cert, Pki

DEFAULT: Any = object()  # "use the client's own token"


def server_tls(pki: Pki) -> ServerTls:
    """The fake's TLS files from the scratch PKI: server cert, its key, the client CA."""
    return ServerTls(pki.server.crt, pki.server.key, pki.ca)


@dataclass(frozen=True)
class Resp:
    status: int
    headers: dict[str, str]
    raw: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.raw)

    @property
    def code(self) -> str | None:
        return self.json.get("error")


class Client:
    def __init__(
        self,
        url: str,
        ca: str,
        cert: Cert | None,
        token: str | None,
        *,
        max_tls: ssl.TLSVersion | None = None,
    ):
        self.token = token
        parts = urlsplit(url)
        self.host, self.port = parts.hostname or "", parts.port or 443
        self.ctx = ssl.create_default_context(cafile=ca)
        self.ctx.minimum_version = ssl.TLSVersion.TLSv1_2 if max_tls else ssl.TLSVersion.TLSv1_3
        if max_tls:
            self.ctx.maximum_version = max_tls
        if cert is not None:
            self.ctx.load_cert_chain(cert.crt, cert.key)

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        token: Any = DEFAULT,
        headers: dict[str, str] | None = None,
        raw: bytes | None = None,
        ctype: str | None = "application/json",
    ) -> Resp:
        """Send one request. raw replaces the JSON body. ctype None sends no Content-Type."""
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        head = dict(headers or {})
        token = self.token if token is DEFAULT else token
        if token is not None:
            head["Authorization"] = f"Bearer {token}"
        if data is not None and ctype is not None:
            head["Content-Type"] = ctype
        conn = http.client.HTTPSConnection(self.host, self.port, context=self.ctx, timeout=10)
        try:
            conn.request(method, path, body=data, headers=head)
            res = conn.getresponse()
            return Resp(res.status, {k.lower(): v for k, v in res.getheaders()}, res.read())
        finally:
            conn.close()

    def get(self, path: str, **kw: Any) -> Resp:
        return self.call("GET", path, **kw)

    def post(self, path: str, body: Any = None, **kw: Any) -> Resp:
        return self.call("POST", path, body, **kw)

    def put(self, path: str, body: Any = None, **kw: Any) -> Resp:
        return self.call("PUT", path, body, **kw)

    def delete(self, path: str, **kw: Any) -> Resp:
        return self.call("DELETE", path, **kw)
