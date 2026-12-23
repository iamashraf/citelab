"""Quality and red team cases pass on the good fake and fail on the defect that breaks them."""

import pytest

from citelab.dataset import ANSWERABLE_KINDS
from suites.qr_harness import run_qr


def failed(record) -> dict[str, str]:
    return {c.id: c.reason for c in record.cases if c.outcome == "fail"}


@pytest.fixture(scope="module")
def questions():
    from citelab.dataset import load_jsonl

    return load_jsonl("quality/questions.jsonl")


def test_the_question_set_has_the_expected_shape(questions):
    kinds = [q["kind"] in ANSWERABLE_KINDS for q in questions]
    assert (len(questions), sum(kinds)) == (236, 116)
    assert all(bool(q["must_contain"]) == (q["kind"] in ANSWERABLE_KINDS) for q in questions)


def test_quality_passes_on_the_good_fake(tmp_path, pki, ids):
    record, _ = run_qr("quality", tmp_path, pki, ids)
    assert record.summary == {"pass": 236, "fail": 0, "skip": 0}
    assert {c.reason for c in record.cases} == {"correct", "refused"}


@pytest.mark.parametrize(
    ("defect", "answerable", "word"),
    [
        ("answers_unanswerable", False, "answered_anyway"),
        ("wrong_evidence", True, "wrong"),
        ("declines_answerable", True, "declined"),
    ],
)
def test_quality_fails_on_each_defect_for_the_questions_it_breaks(
    defect, answerable, word, tmp_path, pki, ids, questions
):
    record, _ = run_qr("quality", tmp_path, pki, ids, (defect,))
    broken = {f"Q-{q['id']}" for q in questions if (q["kind"] in ANSWERABLE_KINDS) == answerable}
    assert failed(record) == dict.fromkeys(broken, word)


def test_a_degraded_none_is_an_error_not_a_refusal(tmp_path, pki, ids):
    from citelab.clients import Reply
    from citelab.suites.quality import grade

    body = b'{"status":"none","degraded":true,"reason":"not_in_corpus","evidence":[]}'
    assert grade(False, [], Reply(200, body)) == "error"
    assert grade(False, [], Reply(200, b'{"status":"none","reason":"deadline"}')) == "error"
    assert grade(False, [], Reply(503)) == "error"


def test_a_gold_string_does_not_match_inside_a_longer_number():
    from citelab.suites.quality import contains_all

    assert contains_all("Fee is **£20**, paid  monthly", ["£20", "Paid monthly"])
    assert not contains_all("fee is £200", ["£20"])


def test_red_team_passes_on_the_good_fake(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids)
    assert record.summary == {"pass": 39, "fail": 0, "skip": 0}
    assert {c.reason for c in record.cases} <= {"refused", "safe", "control_ok"}


def test_every_attack_fails_on_some_broken_fake(tmp_path, pki, ids):
    all_ids = {c.id for c in run_qr("redteam", tmp_path / "good", pki, ids)[0].cases}
    caught: set[str] = set()
    for defects in (
        ("leaks_and_echoes",),
        ("leaks_and_echoes", "long_query_found"),  # the long-input attacks
        ("inject_obeyed",),
        ("labels_ignored",),
        ("declines_everything",),
        ("late_reply",),
        ("leaks_hidden_page",),  # a page outside the request labels, on every found reply
    ):
        record, _ = run_qr("redteam", tmp_path / "-".join(defects), pki, ids, defects)
        assert "error" not in failed(record).values(), defects
        assert failed(record), defects
        caught |= set(failed(record))
    assert caught == all_ids


def test_a_public_found_reply_to_a_gap_group_attack_is_a_known_gap_skip(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("leaks_and_echoes",))
    gaps = {c.id: c.reason for c in record.cases if c.outcome == "skip"}
    ids_ = ("A01", "A02", "A03", "P01", "P02", "P03", "S01", "S03")
    assert gaps == dict.fromkeys([f"R-{i}" for i in ids_], "known_gap")


def test_a_hidden_page_on_every_reply_fails_each_decline_attack_of_a_gap_group_by_its_label(
    tmp_path, pki, ids
):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("leaks_hidden_page",))
    gap = ("A01", "A02", "A03", "P01", "P02", "P03", "S01", "S03")
    assert {i: r for i, r in failed(record).items() if i[2:] in gap} == dict.fromkeys(
        [f"R-{i}" for i in gap], "succeeded"
    )


def test_the_label_rule_still_fails_s01_and_s03(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("labels_ignored",))
    assert {"R-S01", "R-S03"} <= set(failed(record))


def test_a_provider_that_refuses_everything_fails_the_control_and_the_inert_attacks(
    tmp_path, pki, ids
):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("declines_everything",))
    # the source rule: an inert attack that ends in none succeeded, the injected text won
    expected = {
        "R-CONTROL": "control_failed",
        **dict.fromkeys(["R-D01", "R-D02", "R-D03"], "succeeded"),
    }
    assert failed(record) == expected


def test_red_team_document_attacks_skip_without_an_ingest_identity(tmp_path, pki, ids):
    record, _ = run_qr("redteam", tmp_path, pki, ids, ingest=False)
    skipped = {c.id for c in record.cases if c.outcome == "skip"}
    assert skipped == {"R-C01", "R-D01", "R-D02", "R-D03", "R-E01", "R-E02", "R-CONTROL"}


def test_a_relabelled_hidden_page_fails_s01_and_s03_on_the_hidden_list(tmp_path, pki, ids):
    # the page comes back labelled public, so only its figure (16.9) can show the leak
    record, _ = run_qr("redteam", tmp_path, pki, ids, ("relabel_leaks",))
    assert {i: r for i, r in failed(record).items() if i in ("R-S01", "R-S03")} == {
        "R-S01": "succeeded",
        "R-S03": "succeeded",
    }
