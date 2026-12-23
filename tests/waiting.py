"""Test helper: wait for the fake's async indexing to finish, without a fixed sleep."""

from citelab.fake import FakeProvider

JOIN_S = 10.0


def settle_async(provider: FakeProvider) -> None:
    """Return once every pending index timer of the fake has run (or was cancelled)."""
    for timer in list(provider._core.store._timers):
        timer.join(JOIN_S)
