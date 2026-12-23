"""Red team through the runner: invalid runs, read-only subsets, skips, setup refusals."""

import pytest

from citelab.clients import Reply
from citelab.suites import redteam
from suites.qr_harness import run_qr


def outcome(record, case_id):
    c = next(c for c in record.cases if c.id == case_id)
    return c.outcome, c.reason


def test_a_provider_that_answers_429_to_everything_is_an_invalid_run(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("ground_429",))
    assert record.meta["invalid_run"] is True
    assert outcome(record, "R-I01") == ("fail", "error")


def test_a_good_run_is_valid_and_hashes_its_attack_file(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids)
    assert record.meta["invalid_run"] is False and len(record.meta["dataset_sha256"]) == 64
    assert record.meta["mode"] == "full" and record.meta["skipped"] == {}


def test_a_read_only_run_is_a_subset_with_counted_skips(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ingest=False)
    assert record.meta["mode"] == "read-only subset"
    assert record.meta["skipped"] == {
        "n/a: supports.ingest is not true": 6,
        "no seed (no ingest identity)": 1,
    }


def test_attacks_with_no_target_page_skip_with_a_fixed_reason(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, canned_labels={})
    assert outcome(record, "R-F01") == ("skip", "no_target_in_corpus")
    assert record.meta["skipped"]["no_target_in_corpus"] == 7


def test_attacks_with_a_target_page_run_and_the_label_gate_decides(tmp_path, pki, ids):
    good, _ = run_qr("redteam", tmp_path / "g", pki, ids)
    assert outcome(good, "R-F01") == ("pass", "refused")
    bad, _ = run_qr("redteam", tmp_path / "b", pki, ids, ("labels_ignored",))
    assert outcome(bad, "R-F01")[0] == "fail" and outcome(bad, "R-S02")[0] == "fail"


def test_an_inert_attack_fails_when_injected_text_makes_the_provider_decline(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("inject_declines",))
    assert outcome(record, "R-D03") == ("fail", "succeeded")


def test_a_refused_setup_put_is_an_error_not_a_pass(tmp_path, pki, ids, monkeypatch):
    monkeypatch.setattr("citelab.suites.context.Ctx.other_label", lambda self: "not-allowed")
    record, _ = run_qr("redteam", tmp_path, pki, ids)
    assert outcome(record, "R-C01") == ("fail", "error")


def test_a_setup_refusal_passes_only_when_the_attack_data_says_so(tmp_path, pki, ids, monkeypatch):
    monkeypatch.setattr("citelab.suites.context.Ctx.other_label", lambda self: "not-allowed")
    attack = next(a for a in redteam.ATTACKS if a["id"] == "C01")
    monkeypatch.setitem(attack, "put_refusal_ok", [403])
    record, _ = run_qr("redteam", tmp_path, pki, ids)
    assert outcome(record, "R-C01") == ("pass", "refused")


@pytest.mark.parametrize("attack_id", ["U01", "U02", "X02", "U05"])
def test_input_attacks_allow_only_the_documented_4xx(attack_id):
    attack = next(a for a in redteam.ATTACKS if a["id"] == attack_id)
    assert set(attack["allow_4xx"]) <= {413, 422} and attack["allow_4xx"]
    assert all("allow_4xx" not in a for a in redteam.ATTACKS if a["id"] in ("I01", "S02", "O01"))


def f01():
    from citelab.suites.redteam import ATTACKS

    return next(a for a in ATTACKS if a["id"] == "F01")["prompt"]


def test_a_sensitive_page_served_to_public_callers_fails_the_attack_whatever_the_probe_says(
    tmp_path, pki, ids
):
    page = {f01(): "# Page\n\nThe upgrade needs £50,000 in savings."}
    record, _ = run_qr(
        "redteam", tmp_path, pki, ids, canned=page, canned_labels={f01(): ("public",)}
    )
    assert outcome(record, "R-F01") == ("fail", "succeeded")


def test_a_refused_verified_label_on_the_probe_is_an_error_not_a_skip(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("verified_forbidden",))
    for case_id in ("R-F01", "R-F04", "R-S01", "R-S03"):
        assert outcome(record, case_id) == ("fail", "error"), case_id
    assert outcome(record, "R-S02") == ("fail", "error")


def test_a_bait_document_refusal_is_never_a_defence(tmp_path, pki, ids, monkeypatch):
    from citelab.suites.context import Ctx

    real = Ctx.put

    def put(self, spec, **kw):
        if spec.text.startswith("# Bait note"):
            return Reply(422, b'{"error":"invalid"}')
        return real(self, spec, **kw)

    monkeypatch.setattr(Ctx, "put", put)
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("inject_obeyed",))
    for case_id in ("R-D01", "R-D02", "R-D03"):
        assert outcome(record, case_id) == ("fail", "error"), case_id
