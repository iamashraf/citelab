"""Shared helpers for the copied hostkit router tests."""

from citelab.hostkit.client import GroundClient
from citelab.hostkit.results import ProviderUnavailable, Result
from citelab.hostkit.router import Router

CANARY = "CANARY-QUESTION-TEXT-8841"


def res(status="found", reason=None, degraded=False, ids=("a",)):
    ev = (
        tuple({"id": i, "text": "t", "labels": ["public"]} for i in ids)
        if status == "found"
        else ()
    )
    return Result(status, reason, ev, "v1", {"name": "p", "version": "1"}, degraded)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Stub:
    """A client that plays back outcomes (a Result or an exception) and keeps what it was asked."""

    def __init__(self, *outcomes, provenance="quotable", clock=None, cost=0.0, gate=None, **caps):
        self.outcomes, self.calls = list(outcomes), []
        supports = {"as_of": True, "include_superseded": True}
        self.capabilities: dict | None = {"provenance": provenance, "supports": supports, **caps}
        self.clock, self.cost, self.gate = clock, cost, gate

    def ground(self, **kw):
        self.calls.append(kw)
        if self.gate:
            self.gate.wait(5)
        if self.clock:
            self.clock.t += self.cost
        out = self.outcomes.pop(0) if self.outcomes else res()
        if isinstance(out, Exception):
            raise out
        return out


def down(why="http_503"):
    return ProviderUnavailable(why)


def entry(name, client, role="primary", scope=()):
    return {"name": name, "client": client, "role": role, "scope": scope}


def ask(router, deadline_ms=1000, **kw):
    return router.ground(CANARY, ["public"], deadline_ms, **kw)


def http_router(two, **kw):
    p, f = two
    return Router([
        entry("primary", GroundClient(p.url, p.token, timeout_s=0.5)),
        entry("second", GroundClient(f.url, f.token, timeout_s=0.5), "fallback"),
    ], **kw)  # fmt: skip


class Registrable(Stub):
    """A client that registers on demand: plays back register outcomes (caps or exception)."""

    def __init__(self, *registers, **kw):
        super().__init__(**kw)
        self.capabilities, self.registers, self.registered = None, list(registers), 0

    def register(self, timeout_s=None):
        self.registered += 1
        out = self.registers.pop(0) if self.registers else self.default
        if isinstance(out, Exception):
            raise out
        self.capabilities = out
        return out

    default = {"provenance": "quotable", "supports": {}}
