"""stamp_before_write: the write that follows lands in the same whole second as the stamp."""

from datetime import UTC, datetime, timedelta

import pytest

from citelab.suites import writes


class Clock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.mark.parametrize("micro", [0, 50_000, 100_000, 300_000, 500_000, 600_000, 900_000, 999_000])
def test_the_write_budget_stays_inside_the_stamp_second(monkeypatch, micro):
    clock = Clock(datetime(2026, 1, 1, 12, 0, 7, micro, tzinfo=UTC))
    monkeypatch.setattr(writes, "_now", lambda: clock.now)
    monkeypatch.setattr(writes.time, "sleep", clock.sleep)
    stamp = datetime.fromisoformat(writes.stamp_before_write())
    assert stamp < clock.now
    assert clock.now - stamp < timedelta(milliseconds=200)
    # a write that takes 0.35 s still ends in the second the stamp is in
    assert (clock.now + timedelta(seconds=0.35)).second == stamp.second
