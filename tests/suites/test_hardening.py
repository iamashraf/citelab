"""A provider that sends hostile values: huge limits are not probed, its text is never echoed."""

import json
from types import SimpleNamespace

import pytest

from citelab.clients import Reply
from citelab.suites.base import REGISTRY, CaseFailed, CaseSkipped, known
from citelab.suites.catalog import load_suite
from citelab.suites.context import Ctx


def run_case(case_id: str, ctx: Ctx) -> None:
    load_suite("contract")
    next(c for c in REGISTRY if c.id == case_id).run(ctx)


class Answers:
    def __init__(self, body: object, status: int = 200):
        self.reply, self.calls = Reply(status, json.dumps(body).encode()), 0

    def request(self, *args, **kwargs):
        self.calls += 1
        return self.reply


def test_known_echoes_only_a_fixed_word():
    assert known("found", ("found", "none")) == "found"
    for value in ("SECRET DOCUMENT TEXT", None, 7, ["found"], ""):
        assert known(value, ("found", "none")) == "other"


@pytest.mark.parametrize(
    ("case_id", "limits"),
    [
        ("B3.3", {"max_query_chars": 10**9}),
        ("S9.2", {"max_deadline_ms": 10**9}),
        ("S2.1", {"max_items": 10**12}),
    ],
)
def test_a_huge_declared_limit_is_not_probed(case_id, limits):
    answers = Answers({})
    ctx = Ctx(SimpleNamespace(read=answers), {"limits": limits}, None, "r1")  # type: ignore[arg-type]
    with pytest.raises(CaseSkipped, match="too large to probe"):
        run_case(case_id, ctx)
    assert answers.calls == 0


def test_a_provider_status_text_never_reaches_a_failure_reason():
    answers = Answers({"status": "THE CARD FEE IS 12 POUNDS", "evidence": []})
    ctx = Ctx(SimpleNamespace(read=answers), {}, None, "r1")  # type: ignore[arg-type]
    ctx.seed = object()  # type: ignore[assignment]
    with pytest.raises(CaseFailed) as err:
        run_case("B3.1", ctx)
    assert "CARD" not in str(err.value) and "other" in str(err.value)
