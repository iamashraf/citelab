"""The mutual-TLS HTTP server: sockets, handshake, and turning a Reply into bytes."""

import json
import select
import ssl
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from citelab.fake.core import Core
from citelab.fake.errors import ApiError
from citelab.fake.routes import route
from citelab.fake.settings import ServerTls
from citelab.fake.wire import Reply, Req

SOCKET_TIMEOUT_S = 15


def make_context(tls: ServerTls, client_cert_optional: bool = False) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(str(tls.cert), str(tls.key))
    ctx.load_verify_locations(str(tls.ca))
    ctx.verify_mode = ssl.CERT_OPTIONAL if client_cert_optional else ssl.CERT_REQUIRED
    return ctx


class TlsServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, core: Core, tls: ServerTls):
        super().__init__(("127.0.0.1", 0), Handler)
        self.core = core
        self.ctx = make_context(tls)
        self._lenient_ctx = make_context(tls, client_cert_optional=True)  # for a defect

    def get_request(self):
        """Wrap the socket here but shake hands in the handler thread, so a stalled client
        cannot block accept."""
        sock, addr = self.socket.accept()
        sock.settimeout(SOCKET_TIMEOUT_S)
        optional = "no_client_cert_ok" in self.core.defects
        ctx = self._lenient_ctx if optional else self.ctx
        return ctx.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr

    def handle_error(self, request, client_address) -> None:
        """A client that hangs up or fails the handshake is not an error. Anything else is."""
        if not isinstance(sys.exception(), OSError):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server: TlsServer

    def setup(self) -> None:
        self.request.do_handshake()
        super().setup()

    def log_message(self, format: str, *args: object) -> None:
        """Silent: the provider's own log lines are the record."""

    def _serve(self) -> None:
        core = self.server.core
        parts = urlsplit(self.path)
        cert = self.request.getpeercert() or {}
        sans = tuple(v for kind, v in cert.get("subjectAltName", ()) if kind == "URI")
        raw_length = self.headers.get("Content-Length", "0")
        length = int(raw_length) if raw_length.isdigit() else None
        req = Req(
            method=self.command,
            path=parts.path,
            query=dict(parse_qsl(parts.query, keep_blank_values=True)),
            headers=self.headers,
            sans=sans,
            has_cert=bool(cert),
            read=self.rfile.read,
            length=length,
            gone=self._gone,
        )
        try:
            reply = route(core, req)
        except ApiError as err:
            plain = "error_body_not_json" in core.defects
            reply = Reply(err.status, f"{err.code}\n" if plain else err.body(), err.headers)
        except Exception:
            traceback.print_exc()
            reply = Reply(500, {"error": "internal"})
        self._send(reply)
        req.drain()

    def _gone(self) -> bool:
        """True once the client has closed: the socket is readable and reads end of stream."""
        if not select.select([self.request], [], [], 0)[0]:
            return False
        try:
            return self.request.recv(1) == b""
        except ssl.SSLWantReadError:
            return False
        except OSError:
            return True

    def _send(self, reply: Reply) -> None:
        if isinstance(reply.body, str):
            data, ctype = reply.body.encode(), "text/plain; charset=utf-8"
        else:
            data, ctype = json.dumps(reply.body).encode(), "application/json"
        self.send_response(reply.status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for key, value in reply.headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_DELETE = _serve
