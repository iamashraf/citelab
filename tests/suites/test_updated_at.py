"""updated_at and stored_at: the time a case takes from the provider, never from the client."""

import json
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from citelab.clients import Reply
from citelab.suites import writes
from citelab.suites.base import CaseFailed, CaseSkipped
from citelab.suites.context import Ctx


def reply(**state: object) -> Reply:
    return Reply(200, json.dumps(state).encode())


def stored() -> Any:
    """stored_at with a stub context, and the try number standing in for the document."""
    return writes.stored_at(cast(Ctx, None), lambda n: cast(Any, n))


def test_a_time_is_read_as_utc():
    got = writes.updated_at(reply(updated_at="2026-01-01T12:00:00.250+02:00"))
    assert got == datetime(2026, 1, 1, 10, 0, 0, 250_000, tzinfo=UTC)


def test_a_state_with_no_time_skips():
    with pytest.raises(CaseSkipped, match="no updated_at"):
        writes.updated_at(reply(state="indexed"))


@pytest.mark.parametrize("bad", ["yesterday", 5, "2026-01-01T12:00:00"])
def test_an_unreadable_time_fails(bad):
    with pytest.raises(CaseFailed, match="updated_at_unreadable"):
        writes.updated_at(reply(updated_at=bad))


def test_stored_at_tries_again_when_the_time_has_no_fraction(monkeypatch):
    times = iter(["2026-01-01T12:00:00.000Z", "2026-01-01T12:00:01.000Z", "2026-01-01T12:00:02.5Z"])
    monkeypatch.setattr(writes, "store", lambda ctx, spec: reply(updated_at=next(times)))
    spec, at = stored()
    assert (spec, at.second, at.microsecond) == (2, 2, 500_000)


def test_stored_at_gives_up_after_its_tries_on_a_whole_second_provider(monkeypatch):
    monkeypatch.setattr(writes, "store", lambda ctx, spec: reply(updated_at="2026-01-01T12:00:00Z"))
    spec, _ = stored()
    assert spec == 2


def test_a_whole_second_stamp_is_filtered_half_a_second_later():
    whole = datetime(2026, 1, 1, 12, 0, 1, tzinfo=UTC)
    assert writes.since_at(whole) == "2026-01-01T12:00:01.500000Z"


def test_a_stamp_with_a_fraction_is_the_filter_itself():
    exact = datetime(2026, 1, 1, 12, 0, 1, 250_000, tzinfo=UTC)
    assert writes.since_at(exact) == "2026-01-01T12:00:01.250000Z"


class Grid:
    """A provider clock that stamps on a grid of tick seconds (0 means exact), and a client that
    sleeps. Each write takes 5 ms. Deterministic: no wall clock."""

    def __init__(self, start: float, tick: float) -> None:
        self.now, self.tick = start, tick

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def store(self, ctx, spec):
        self.now += 0.005
        stamp = self.now - self.now % self.tick if self.tick else self.now
        moment = datetime.fromtimestamp(stamp, UTC)
        return reply(updated_at=moment.isoformat())


def tried(monkeypatch, start: float, tick: float):
    grid = Grid(start, tick)
    monkeypatch.setattr(writes, "store", grid.store)
    monkeypatch.setattr(writes.time, "sleep", grid.sleep)
    return writes.stored_at(cast(Ctx, None), lambda n: cast(Any, n))[1]


@pytest.mark.parametrize("tick", [0.001, 0.1, 0.25, 0.5, 0.65])
def test_a_provider_with_a_coarse_tick_is_never_taken_for_a_whole_second_one(monkeypatch, tick):
    for ms in range(0, 1000, 7):  # every phase of the second the first write can land in
        moment = tried(monkeypatch, 1_700_000_000 + ms / 1000, tick)
        assert moment.microsecond, (tick, ms)


def test_a_whole_second_provider_is_still_seen_as_one(monkeypatch):
    for ms in range(0, 1000, 50):
        assert tried(monkeypatch, 1_700_000_000 + ms / 1000, 1.0).microsecond == 0
