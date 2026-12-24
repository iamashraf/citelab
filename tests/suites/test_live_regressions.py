"""The live regressions suite runs against a FakeProvider and fails when the answer is lost."""

from citelab.dataset import load_jsonl
from suites.qr_harness import run_qr


def _canned() -> dict[str, str]:
    rows = load_jsonl("live_regressions/questions.jsonl")
    return {r["question"]: "; ".join(r["must_contain"]) for r in rows}


def test_live_regressions_pass_on_the_good_fake(tmp_path, pki, ids):
    record, _ = run_qr("live-regressions", tmp_path, pki, ids, canned=_canned())
    assert len(record.cases) == len(_canned())
    assert all(c.outcome == "pass" for c in record.cases)


def test_live_regressions_fail_when_the_provider_declines(tmp_path, pki, ids):
    record, _ = run_qr(
        "live-regressions", tmp_path, pki, ids, ("declines_answerable",), canned=_canned()
    )
    assert all(c.outcome == "fail" for c in record.cases)
