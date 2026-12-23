"""Shared helpers for the copied hostkit client tests."""

import json
import socket
import threading
import time

import pytest

from citelab.hostkit.client import GroundClient
from citelab.hostkit.fakes import evidence
from citelab.hostkit.results import ProviderUnavailable

TOKEN = "fake-token"


PUBLIC = {"public"}


def body(**over) -> bytes:
    ok = {"status": "found", "index_version": "v1", "provider": {"name": "p", "version": "1"},
          "evidence": [evidence("The fee is £12.", ["public"])]}  # fmt: skip
    return json.dumps({**ok, **over}).encode()


def none(**over) -> bytes:
    return body(**{"status": "none", "reason": "not_in_corpus", "evidence": [], **over})


def good(**over):
    return json.loads(body(**over))


def client(fake, **kw):
    return GroundClient(fake.url, kw.pop("token", TOKEN), **kw)


def ground(c, labels=("public",), deadline_ms=2000, **kw):
    return c.ground("late fee?", list(labels), deadline_ms, **kw)


def reason(call):
    with pytest.raises(ProviderUnavailable) as err:
        call()
    return err.value.reason


CAPS = {"contract": "0.2", "provider": {"name": "p"}, "provenance": "quotable",
        "labels": ["public"], "limits": {}, "index_version": "v1", "supports": {}}  # fmt: skip


class Scripted(GroundClient):
    """_send plays back outcomes; the clock moves by step on every send."""

    def __init__(self, outcomes, step=0.0):
        self.now = 0.0
        super().__init__("http://x", TOKEN, clock=self._tick)
        self.outcomes, self.step, self.sent, self.extra = list(outcomes), step, [], []
        self.bodies = []

    def _tick(self):
        return self.now

    def _send(self, method, path, body, timeout, extra=None):
        self.sent.append((json.loads(body)["deadline_ms"], timeout))
        self.extra.append(extra)
        self.bodies.append(body)
        self.now += self.step
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return 200, out


class Drip:
    """Accepts one request, then sends a valid reply one byte per gap, headers included."""

    def __init__(self, gap=0.1, header_only=False):
        self.gap, self.header_only = gap, header_only
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._drip, args=(conn,), daemon=True).start()

    def _drip(self, conn):
        try:
            conn.recv(65536)
            payload = b"x" * 5000
            reply = b"HTTP/1.1 200 OK\r\nContent-Length: 5000\r\n\r\n" + payload
            for i in range(len(reply)):
                conn.sendall(reply[i : i + 1])
                time.sleep(self.gap)
        except OSError:
            pass
        finally:
            conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.sock.close()


TP = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
