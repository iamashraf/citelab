"""One case per revision, tombstone, supersedes and validation defect (I2 to I5)."""

from datetime import UTC, datetime, timedelta

import pytest

from fake.fake_cases import Case, check
from fake.fake_docs import BAD_TEXT, doc, ground, put

PATH = "/v1/documents/fees-cards"
OTHER_TEXT = "# Card fees\n\nAn entirely different fee paragraph for the card.\n"


def _tomorrow() -> str:
    return (datetime.now(UTC).date() + timedelta(days=1)).isoformat()


def _first_put(e, **kw):
    return put(e.write, doc(**kw))


def _then(e, second, first=None, **kw):
    """PUT first, then second, and return the status of the second."""
    put(e.write, first or doc())
    return put(e.write, second, **kw).status


def _noop_keeps_version(e):
    spec = doc()
    put(e.write, spec)
    before = e.p.index_version
    put(e.write, spec)
    return e.p.index_version == before


def _after_delete(e, then):
    put(e.write, doc())
    e.write.delete(PATH)
    return then(e)


def _state_after_supersede(e):
    put(e.write, doc("old-a"))
    put(e.write, doc("new-a", supersedes=("old-a",)))
    return e.p.documents["old-a"].state


def _state_after_bad_supersede(e):
    put(e.write, doc("old-a"))
    put(e.write, doc("new-a", supersedes=("old-a",)).with_(text="no title"))
    return e.p.documents["old-a"].state


def _text_status(name):
    return Case(
        lambda e: put(e.write, doc().with_(text=BAD_TEXT[name])).status,
        422,
        200,
    )


CASES = {
    "no_default_revision": Case(lambda e: _first_put(e).json["revision"], 1, 0),
    "stale_revision_accepted": Case(
        lambda e: _then(e, doc(revision=1).with_(text=OTHER_TEXT), doc(revision=2)), 409, 200
    ),
    "revision_conflict_overwrites": Case(
        lambda e: _then(e, doc().with_(text=OTHER_TEXT)), 409, 200
    ),
    "repeat_put_changes_index_version": Case(_noop_keeps_version, True, False),
    "label_change_noop": Case(lambda e: _then(e, doc(labels=("public",))), 409, 200),
    "wrong_record_sha256": Case(
        lambda e: _first_put(e).json["record_sha256"] == doc().record_sha256(), True, False
    ),
    "delete_twice_404": Case(
        lambda e: _after_delete(e, lambda e: e.write.delete(PATH).status), 200, 404
    ),
    "resurrect_after_withdraw": Case(
        lambda e: _after_delete(e, lambda e: put(e.write, doc()).status), 409, 200
    ),
    "tombstone_missing_for_unknown": Case(
        lambda e: e.write.delete("/v1/documents/unknown-id").status, 200, 404
    ),
    "cites_after_delete": Case(
        lambda e: _after_delete(e, lambda e: ground(e.read).json["status"]), "none", "found"
    ),
    "unrouted_keeps_tombstone": Case(
        lambda e: _after_delete(
            e, lambda e: (e.write.delete(PATH + "?reason=unrouted"), put(e.write, doc()).status)[1]
        ),
        200,
        409,
    ),
    "supersede_keeps_old": Case(_state_after_supersede, "withdrawn", "indexed"),
    "supersede_partial": Case(_state_after_bad_supersede, "indexed", "withdrawn"),
    "supersedes_self_ok": Case(
        lambda e: put(e.write, doc(supersedes=("fees-cards",))).status, 422, 200
    ),
    "supersedes_bad_id_ok": Case(
        lambda e: put(e.write, doc(supersedes=("BAD-ID",))).status, 422, 200
    ),
    "no_id_check": Case(lambda e: put(e.write, doc("Bad_ID")).status, 422, 200),
    "lenient_no_title": _text_status("no_title"),
    "lenient_no_blank_line": _text_status("no_blank_line"),
    "lenient_front_matter": _text_status("front_matter"),
    "lenient_related_marker": _text_status("related_marker"),
    "lenient_cr": _text_status("cr"),
    "lenient_bom": _text_status("bom"),
    "lenient_surrogate": _text_status("lone_surrogate"),
    "no_sha_check": Case(lambda e: put(e.write, doc(), content_sha256="0" * 64).status, 422, 200),
    "no_date_check": Case(
        lambda e: put(e.write, doc(), effective_date="2999-01-01").status, 422, 200
    ),
    "tomorrow_rejected": Case(
        lambda e: put(e.write, doc(), effective_date=_tomorrow()).status, 200, 422
    ),
    "no_size_limit": Case(
        lambda e: put(e.write, doc().with_(text="# T\n\n" + "a" * 300)).status,
        413,
        200,
        {"max_document_bytes": 200},
    ),
    "no_body_limit": Case(
        lambda e: put(e.write, doc(), junk="x" * 20000).status,
        413,
        200,
        {"max_document_bytes": 200},
    ),
    "no_doc_cap": Case(
        lambda e: (put(e.write, doc("one")), put(e.write, doc("two")).status)[1],
        413,
        200,
        {"max_documents": 1},
    ),
    "unanchored_id_pattern": Case(
        lambda e: e.read.get("/v1/capabilities").json["limits"]["document_id_pattern"][0],
        "^",
        "[",
    ),
    "dry_run_stores": Case(
        lambda e: (put(e.write, doc(), "?dry_run=true"), "fees-cards" in e.p.documents)[1],
        False,
        True,
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_defect(make_env, tmp_path, name):
    check(make_env, tmp_path, name, CASES[name])
