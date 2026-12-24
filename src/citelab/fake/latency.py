"""Contract 0.6 in the fake: shed replies, the answer cache, timings and the latency window.

Everything here runs only when Settings.contract_v06 is set, except shed(), which also keeps the
v0.3 and v0.4 shed replies. The fake service delay stands in for model time.
"""

import threading
import time
from dataclasses import dataclass
from typing import Any

from citelab.fake.errors import ApiError
from citelab.fake.validate import invalid
from citelab.fake.wire import Reply, Req

QUEUE_WAIT_S = 2.0  # how long a queued caller waits for a slot
NAP_S = 0.05  # how often a waiting request looks for a client that hung up
RETRY_MS = 1000
SLOW_SHED_S = 0.6
LATE_S = 0.3
WINDOW_S = 1800
MIN_SAMPLES = 20  # fewer completed calls than this: samples only, no percentiles
PATHS = ("found", "none", "cache_hit")


class Window:
    """Completed answers per path and the count of spent deadlines (capabilities.latency)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ms: dict[str, list[int]] = {p: [] for p in PATHS}
        self.declines = 0

    def done(self, path: str, ms: int) -> None:
        with self._lock:
            self._ms[path].append(ms)

    def decline(self) -> None:
        with self._lock:
            self.declines += 1

    def snapshot(self, sheds: int, defects: frozenset[str]) -> dict[str, Any]:
        out: dict[str, Any] = {"window_s": WINDOW_S, "deadline_declines": self.declines}
        out["sheds"] = sheds
        with self._lock:
            for path, ms in self._ms.items():
                if ms:  # a path with no sample is left out: CASES V6-1 wants samples >= 1
                    out[path] = {"samples": len(ms)}
                    if len(ms) >= MIN_SAMPLES:
                        ordered = sorted(ms)
                        out[path]["p50_ms"] = ordered[len(ms) // 2]
                        out[path]["p95_ms"] = ordered[-(len(ms) // 20) - 1]
        if "v6_p50_over_p95" in defects:
            out["found"] = {"samples": 25, "p50_ms": 900, "p95_ms": 100}
        return out


@dataclass
class Flight:
    """What one ground request tells the reply builder: its clock, its ask and its model time."""

    started: float
    entered: float = 0.0
    ask: Any = None
    hit: bool = False
    model_s: float = 0.0


def load_queue_max(core: Any) -> int:
    return core.cfg.queue_max + (1 if "v6_queue_max_differs" in core.defects else 0)


def extend(core: Any, body: dict[str, Any]) -> None:
    """Add the 0.6 limits, flags and latency to a capabilities body."""
    cfg = core.cfg
    slots = cfg.max_concurrency
    inflight = (
        slots - 1 if "v6_inflight_below_concurrency" in core.defects else slots + cfg.queue_max
    )
    body["limits"].update(model_concurrency=slots, max_inflight=inflight, queue_max=cfg.queue_max)
    body["supports"].update(shed=True, timings=True)
    body["latency"] = core.window.snapshot(core.shed_total, core.defects)


def options(body: dict[str, Any], core: Any) -> tuple[bool, bool]:
    """(timings, bypass) of a request. A non boolean timings or a cache other than bypass is 422."""
    if not core.cfg.contract_v06:
        return False, False
    timings = body.get("timings", False)
    if not isinstance(timings, bool):
        raise invalid("timings")
    if "cache" in body and body["cache"] != "bypass":
        raise invalid("cache")
    return timings, "cache" in body


def shed(core: Any) -> ApiError:
    """S2 (v0.3: 429), S11 (v0.4: 503 overloaded) or, in 0.6, 429 busy with no queue and 503
    overloaded with one. Retry-After is in whole seconds."""
    d, cfg = core.defects, core.cfg
    retry = {} if "shed_without_retry_after" in d else {"Retry-After": "1"}
    if cfg.contract_v06:
        core.shed()
        if "v6_shed_leaks_slot" in d:
            core.leak()
        if "v6_shed_slow" in d:
            core.stopping.wait(SLOW_SHED_S)
        busy = cfg.queue_max == 0 or "v6_429_with_queue" in d
        if "v6_429_no_retry_after" in d:
            retry = {}
        code = "overloaded" if "v6_429_reason_overloaded" in d or not busy else "busy"
        return ApiError(
            429 if busy else 503, code, headers=retry, extra={"retry_after_ms": RETRY_MS}
        )
    if cfg.v04:
        core.shed()
        if "v4_shed_retry_date" in d:
            retry = {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}
        return ApiError(
            503, "unavailable" if "v4_shed_plain_503" in d else "overloaded", headers=retry
        )
    return ApiError(500 if "shed_as_500" in d else 429, "overloaded", headers=retry)


def _key(core: Any, ask: Any) -> tuple:
    labels = tuple(sorted(ask.labels))
    return (
        ask.query,
        labels,
        ask.as_of,
        ask.include,
        ask.budget,
        ask.max_items,
        core.store.index_version,
    )


def nap(core: Any, req: Req, seconds: float) -> bool:
    """Wait; False when the client hangs up first (the slot is then given back at once)."""
    end = time.monotonic() + seconds
    while (rest := end - time.monotonic()) > 0:
        core.stopping.wait(min(rest, NAP_S))
        if "v6_abandoned_keeps_slot" not in core.defects and req.gone():
            return False
    return True


def delay(core: Any, req: Req, flight: Flight, budget_ms: int) -> str | None:
    """Model time. Returns a none reason ("deadline") when the answer is not to be built."""
    cfg, d, ask = core.cfg, core.defects, flight.ask
    flight.hit = not ask.bypass and _key(core, ask) in core.answered
    if flight.hit or cfg.service_delay_s <= 0:
        return None
    left = flight.started + budget_ms / 1000 - time.monotonic()
    spent = left < cfg.service_delay_s
    late = spent and "v6_found_after_deadline" in d  # a found reply built after the deadline
    began = time.monotonic()
    if not nap(
        core, req, max(left, 0) + LATE_S if late else max(left, 0) if spent else cfg.service_delay_s
    ):
        return "deadline"
    flight.model_s = 0.0 if spent else time.monotonic() - began
    return "deadline" if spent and not late else None


def finish(core: Any, reply: Reply, flight: Flight) -> Reply:
    """Count the answer for the latency window, fill the cache, add cache and timings_ms."""
    body, d, ask = reply.body, core.defects, flight.ask
    if reply.status != 200 or not isinstance(body, dict) or ask is None:
        return reply
    total = round((time.monotonic() - flight.started) * 1000)
    if body.get("reason") == "deadline":
        core.window.decline()
    else:
        core.window.done("cache_hit" if flight.hit else body["status"], total)
        if not ask.bypass and not flight.hit:
            core.answered.add(_key(core, ask))
    queue = 0 if flight.hit else round((flight.entered - flight.started) * 1000)
    model = (
        (5 if "v6_hit_has_model_time" in d else 0) if flight.hit else round(flight.model_s * 1000)
    )
    parts = {"retrieve": max(0, total - queue - model), "queue": queue, "model": model, "verify": 0}
    if "v6_timings_sum_over_total" in d:
        parts["retrieve"] += 100
    elif total < sum(parts.values()):
        total = sum(parts.values())
    if ask.timings or "v6_timings_unasked" in d:
        body["timings_ms"] = {**parts, "total": total}
    if ask.timings or "v6_cache_without_timings" in d:
        body["cache"] = "hit" if flight.hit else "miss"
    if ask.bypass and "v6_bypass_other_doc" in d:
        for item in body["evidence"]:
            item["document_id"] = "other-" + item["document_id"]
    return reply
