"""RawClient and Clients against a tiny mTLS echo server: who connected, with which token."""

import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from citelab.clients import Clients, Reply, tls_context
from citelab.config import load_target
from support import INGEST_SAN, INGEST_TOKEN, OTHER_SAN, READ_SAN, READ_TOKEN, write_target


class Echo(BaseHTTPRequestHandler):
    def log_message(self, *_):
        """Silent."""

    def _answer(self):
        size = int(self.headers.get("Content-Length", 0))
        self.rfile.read(size)
        if self.path == "/slow":
            time.sleep(1.0)
        if self.path == "/shed":
            self.send_response(429)
            self.send_header("Retry-After", "7")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        cert = self.connection.getpeercert() or {}
        san = [v for k, v in cert.get("subjectAltName", ()) if k == "URI"]
        body = json.dumps(
            {
                "san": san,
                "auth": self.headers.get("Authorization"),
                "type": self.headers.get("Content-Type"),
                "method": self.command,
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = _answer


@pytest.fixture
def echo(pki):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(pki.server.crt, pki.server.key)
    ctx.load_verify_locations(cafile=pki.ca)
    ctx.verify_mode = ssl.CERT_REQUIRED
    server = ThreadingHTTPServer(("127.0.0.1", 0), Echo)
    server.daemon_threads = True
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield f"https://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def clients(tmp_path, pki, ids, echo) -> Clients:
    target = load_target(write_target(tmp_path / "t", pki, ids, echo))
    return Clients(target, timeout_s=3.0)


def test_read_and_ingest_use_their_own_certificate_and_token(clients):
    read = clients.read.request("GET", "/x").obj()
    ingest = clients.ingest.request("GET", "/x").obj()
    assert read["san"] == [READ_SAN] and read["auth"] == f"Bearer {READ_TOKEN}"
    assert ingest["san"] == [INGEST_SAN] and ingest["auth"] == f"Bearer {INGEST_TOKEN}"


def test_probe_mixes_a_certificate_with_another_identitys_token(clients):
    got = clients.probe("read", "ingest").request("GET", "/x").obj()
    assert got["san"] == [READ_SAN] and got["auth"] == f"Bearer {INGEST_TOKEN}"
    got = clients.probe("other", "read").request("GET", "/x").obj()
    assert got["san"] == [OTHER_SAN] and got["auth"] == f"Bearer {READ_TOKEN}"


def test_probe_with_no_token_sends_no_authorization_header(clients):
    assert clients.probe("read", None).request("GET", "/x").obj()["auth"] is None


def test_probe_with_no_certificate_is_refused_at_the_tls_layer(clients):
    reply = clients.probe(None, "read").request("GET", "/x")
    assert reply.status == 0 and reply.failure in ("tls", "transport")


def test_probe_is_cached_and_an_unconfigured_identity_is_an_error(tmp_path, pki, ids, echo):
    path = write_target(tmp_path / "t", pki, ids, echo, ingest=False, other=False)
    c = Clients(load_target(path))
    assert c.probe("read", "read") is c.read and not c.has("ingest") and c.has("read")
    with pytest.raises(LookupError):
        c.probe("ingest", "ingest")
    with pytest.raises(LookupError):
        c.probe("read", "ingest")


def test_a_header_can_replace_content_type(clients):
    got = clients.read.request("PUT", "/x", b"hi", headers={"Content-Type": "text/plain"}).obj()
    assert got["type"] == "text/plain"
    assert clients.read.request("PUT", "/x", b"hi").obj()["type"] == "application/json"


def test_retry_after_and_status_come_back_without_raising(clients):
    reply = clients.read.request("POST", "/shed", b"{}")
    assert reply.status == 429 and reply.retry_after == 7.0 and reply.failure is None


def test_a_slow_answer_is_a_timeout_failure_within_the_budget(clients):
    start = time.monotonic()
    reply = clients.read.request("GET", "/slow", timeout=0.3)
    assert reply.status == 0 and reply.failure == "timeout"
    assert time.monotonic() - start < 0.9


def test_a_closed_port_is_a_connect_failure(tmp_path, pki, ids):
    path = write_target(tmp_path / "t", pki, ids, "https://127.0.0.1:1")
    assert Clients(load_target(path), timeout_s=1.0).read.request("GET", "/x").failure == "connect"


def test_an_untrusted_server_is_a_tls_failure(tmp_path, pki, ids, echo):
    path = write_target(tmp_path / "t", pki, ids, echo)
    text = path.read_text().replace(f'ca_path = "{pki.ca}"', f'ca_path = "{pki.other_ca}"')
    path.write_text(text)
    assert Clients(load_target(path)).read.request("GET", "/x").failure == "tls"


def test_reply_helpers_tolerate_garbage():
    assert Reply(200, b"not json").json() is None and Reply(200, b"[1]").obj() == {}
    r = Reply(422, b'{"error": "invalid", "field": "text"}')
    assert (r.error, r.field) == ("invalid", "text")
    assert Reply(422, b'{"error": 5, "field": []}').error is None


def test_tls_context_verifies_the_server_and_requires_tls13(pki):
    ctx = tls_context(Path(pki.ca))
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_3
