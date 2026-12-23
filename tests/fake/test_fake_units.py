import re

import pytest

from citelab.fake.errors import ApiError
from citelab.fake.logs import Logger, trace_id
from citelab.fake.records import Record
from citelab.fake.search import search, tokens
from citelab.fake.settings import Settings
from citelab.fake.store import Store
from citelab.fake.textrules import BOM, text_ok
from citelab.fake.validate import parse_put
from fake.fake_docs import doc

NONE: frozenset[str] = frozenset()
GOOD = "# Title\n\nA paragraph.\n"


def rec(doc_id, text, labels=("public",)):
    return Record(doc_id, 1, "indexed", text=text, labels=labels)


@pytest.mark.parametrize(
    ("text", "defect"),
    [
        ("Plain\n\nBody\n", "lenient_no_title"),
        ("# T\nBody\n", "lenient_no_blank_line"),
        ("---\nk: v\n---\n" + GOOD, "lenient_front_matter"),
        (GOOD + "\n# Related\n", "lenient_related_marker"),
        ("# T\r\n\r\nBody\r\n", "lenient_cr"),
        (BOM + GOOD, "lenient_bom"),
        ("# T\n\nA " + chr(0xDC00) + "\n", "lenient_surrogate"),
    ],
)
def test_text_rule_is_on_unless_its_defect_is_set(text, defect):
    assert not text_ok(text, NONE)
    assert text_ok(text, frozenset({defect}))


def test_a_lenient_defect_does_not_loosen_the_other_rules():
    assert not text_ok("# T\r\n\r\nBody", frozenset({"lenient_bom"}))
    assert not text_ok("# T\n\n", frozenset({"lenient_cr"}))
    assert not text_ok("", frozenset({"lenient_no_title", "lenient_no_blank_line"}))
    assert not text_ok("---\nnever closed\n# T\n\nBody", frozenset({"lenient_front_matter"}))


def test_good_text():
    assert text_ok(GOOD, NONE) and text_ok("# T\n\nBody", NONE)


def test_tokens_are_lowercase_words_of_three_or_more():
    assert tokens("The Late-Fee is 12, ok?") == {"the", "late", "fee"}


def test_search_needs_two_shared_tokens_and_all_labels():
    docs = [(rec("a", "# A\n\nlate payment fee"), False), (rec("b", "# B\n\nlate", ("x",)), False)]
    assert [h.record.id for h in search(docs, "late payment", ["public"], 5, NONE)] == ["a"]
    assert search(docs, "late payment", ["other"], 5, NONE) == []
    assert (
        search([(rec("n", "late payment", ()), False)], "late payment", ["public"], 5, NONE) == []
    )
    assert search(docs, "late payment", ["public", "x"], 0, NONE) == []


def test_search_ranking_breaks_ties_by_id():
    docs = [(rec(i, f"# {i}\n\nlate payment fee"), False) for i in ("c", "a", "b")]
    assert [h.record.id for h in search(docs, "late payment fee", ["public"], 2, NONE)] == [
        "a",
        "b",
    ]


def test_search_labels_any_defect():
    docs = [(rec("a", "late payment fee", ("public", "verified")), False)]
    assert search(docs, "late payment fee", ["public"], 5, NONE) == []
    assert len(search(docs, "late payment fee", ["public"], 5, frozenset({"labels_any"}))) == 1


def test_trace_id():
    good = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    assert trace_id(good) == "4bf92f3577b34da6a3ce929d0e0e4736"
    for bad in (None, "", good + "\n", good.upper(), "00-short-00f067aa0ba902b7-01"):
        assert trace_id(bad) is None


def test_audit_line_shows_only_plain_values(tmp_path):
    path = tmp_path / "x.log"
    Logger(path).write("put", "evil\nwrite op=delete", True, "zz", "v-1", 200)
    assert (
        path.read_text()
        == "write op=put id=- revision=- content_sha256=- index_version=v-1 result=200\n"
    )
    Logger(None).write("put", "x", 1, None, "v", 200)  # no path: nothing happens


def test_ground_line_without_trace(tmp_path):
    path = tmp_path / "x.log"
    Logger(path).ground(None, "abc", 429)
    assert path.read_text() == "ground request_id=abc status=429\n"


def test_settings_repr_hides_tokens():
    assert "read-token" not in repr(Settings()) and "ingest-token" not in repr(Settings())


def test_max_ingest_body_bytes_formula():
    assert Settings(max_document_bytes=100).max_ingest_body_bytes == 6 * 100 + 16384


def put_for(store, spec, d=NONE):
    return store.put(parse_put(spec.id, spec.body(), Settings(), d), d)


def test_store_replace_keeps_one_live_record_and_bumps_once():
    store = Store(Settings())
    put_for(store, doc("a"))
    v = store.index_version
    out = put_for(store, doc("a").with_(revision=2, text="# New\n\nBody here\n"))
    assert out.revision == 2 and store.index_version != v
    assert [r.revision for r, _ in store.searchable(NONE)] == [2]
    assert [r.revision for r, g in store.searchable(frozenset({"two_revisions_visible"}))] == [2, 1]


def test_store_dry_run_changes_nothing():
    store = Store(Settings())
    parsed = parse_put("a", doc("a").body(), Settings(), NONE)
    assert store.put(parsed, NONE, dry_run=True) is None
    assert store.snapshot() == {} and store.index_version == "fake-1"


def test_store_close_cancels_async_timers():
    store = Store(Settings(ingest_async=True))
    put_for(store, doc("a"))
    store.close()
    pending = store.get("a")
    assert pending is not None and pending.state == "pending"


def test_store_conflicts_raise_api_errors():
    store = Store(Settings())
    put_for(store, doc("a"))
    with pytest.raises(ApiError) as err:
        put_for(store, doc("a", labels=("public",)))
    assert (err.value.status, err.value.code) == (409, "revision_conflict")
    store.delete("a", "withdrawn", NONE)
    with pytest.raises(ApiError) as err:
        put_for(store, doc("a"))
    assert err.value.code == "withdrawn"


def test_parse_put_hash_matches_docspec():
    spec = doc("a", tags=("t",))
    parsed = parse_put("a", spec.body(), Settings(), NONE)
    assert parsed.record_sha256 == spec.record_sha256() and re.fullmatch(
        "[0-9a-f]{64}", parsed.content_sha256
    )


def test_store_prunes_finished_async_timers():
    store = Store(Settings(ingest_async=True))
    for name in ("a", "b", "c"):
        put_for(store, doc(name))
    for timer in list(store._timers):
        timer.join(10)
    put_for(store, doc("d"))
    assert len(store._timers) == 1
    store.close()
