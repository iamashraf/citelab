import hashlib

from citelab.documents import DocSpec, body_text, content_sha256

# CASES.md I2: the published test vector
VECTOR = DocSpec(
    "fees-cards-2026",
    "# Card fees\n\nThe late payment fee is £12.\n",
    ("verified", "public"),
    "2026-01-01",
)


def spec(**changes) -> DocSpec:
    return DocSpec("a-1", body_text("T", "Para."), ("citelab",), "2026-01-01").with_(**changes)


def test_record_sha256_matches_the_contract_vector():
    expected = "2e758a3ab774073243b06a686ee5c2896fb6abfb15634525bbf5a906e7aac1cb"
    assert VECTOR.record_sha256() == expected


def test_keep_superseded_true_is_hashed_and_false_is_the_v03_record():
    # canonical JSON adds "keep_superseded":true after "id" (sorted keys), v0.4 I2
    assert (
        VECTOR.with_(keep_superseded=True).record_sha256()
        == "55dd46467567fdf524065df003b3c914cab2834a55da048a1e4749a6e6947ca1"
    )
    assert VECTOR.with_(keep_superseded=False).record_sha256() == VECTOR.record_sha256()
    assert VECTOR.with_(keep_superseded=True).body()["keep_superseded"] is True
    assert "keep_superseded" not in VECTOR.body()


def test_label_order_and_duplicates_do_not_change_the_hash():
    assert VECTOR.with_(labels=("public", "verified", "public")).record_sha256() == (
        VECTOR.record_sha256()
    )


def test_a_label_change_alone_changes_the_hash():
    assert spec(labels=("citelab", "x")).record_sha256() != spec().record_sha256()


def test_revision_is_not_hashed_but_supersedes_and_tags_are():
    base = spec().record_sha256()
    assert spec(revision=7).record_sha256() == base
    assert spec(supersedes=("old",)).record_sha256() != base
    assert spec(tags=("t",)).record_sha256() != base


def test_empty_optionals_are_omitted_from_the_hash():
    assert spec(tags=(), supersedes=()).record_sha256() == spec().record_sha256()


def test_content_sha256_is_over_utf8_with_no_normalisation():
    assert content_sha256("é") == hashlib.sha256("é".encode()).hexdigest()
    assert content_sha256("e" + chr(0x301)) != content_sha256("é")


def test_content_sha256_accepts_a_lone_surrogate():
    assert len(content_sha256("a" + chr(0xD800) + "b")) == 64


def test_body_has_the_put_fields_and_drops_none():
    body = spec(revision=2, supersedes=("old",)).body()
    assert body["revision"] == 2 and body["supersedes"] == ["old"]
    assert body["content_sha256"] == content_sha256(body["text"])
    assert "revision" not in spec().body()
    assert "id" not in body  # the id is in the path


def test_body_override_replaces_or_drops_a_field():
    assert spec().body(content_sha256="0" * 64)["content_sha256"] == "0" * 64
    assert "labels" not in spec().body(labels=None)


def test_body_text_shape():
    assert body_text("Title", "Para.") == "# Title\n\nPara.\n"


def test_approved_by_and_source_are_hashed_and_sent_when_set():
    base = spec()
    assert spec(approved_by="a").record_sha256() != base.record_sha256()
    assert spec(source="urn:x").record_sha256() != base.record_sha256()
    body = spec(approved_by="a", source="urn:x").body()
    assert body["approved_by"] == "a" and body["source"] == "urn:x"
    assert "source" not in base.body()
