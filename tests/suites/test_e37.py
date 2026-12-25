"""E-37 accepts both commit orders (E8 sets none) and fails the broken outcomes."""

import pytest

from citelab.suites.context import Ctx
from suites.harness import run_case

ASYNC = {"v04": True, "ingest_async": True}


def _run(tmp_path, pki, ids, defects=(), **kwargs):
    return run_case("E-37", tmp_path, pki, ids, defects, "contract-v0.4", **ASYNC, **kwargs)


@pytest.mark.parametrize(
    ("fifo", "revision"), [(False, 1), (True, 2)], ids=["retain_first", "revision_first"]
)
def test_both_commit_orders_pass_with_the_revision_each_one_retains(
    fifo, revision, tmp_path, pki, ids, monkeypatch
):
    replies = []
    original = Ctx.await_state

    def spy(self, ident, *args, **kwargs):
        reply = original(self, ident, *args, **kwargs)
        replies.append(reply.obj())
        return reply

    monkeypatch.setattr(Ctx, "await_state", spy)
    result = _run(tmp_path, pki, ids, commit_fifo=fifo)
    assert result.outcome == "pass", result.reason
    retained = [r for r in replies if r.get("superseded_by")]
    assert [r.get("revision") for r in retained] == [revision]


@pytest.mark.parametrize(
    ("defect", "reason"),
    [
        ("v4_async_pending_rev_wins", "pending_revision_unsettled"),
        ("v4_async_target_lost", "live_revision_lost"),
        ("v4_async_pending_left_stuck", "pending_revision_unsettled"),
        ("v4_async_mixed_revision", "mixed_revision"),
    ],
)
def test_each_failure_is_named(defect, reason, tmp_path, pki, ids):
    result = _run(tmp_path, pki, ids, (defect,))
    assert result.outcome == "fail" and result.reason == reason, result.reason
