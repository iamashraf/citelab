"""A defect breaks its own rule and not the neighbours (S2, I2, I3, I4, I8)."""

from fake.fake_docs import doc, ground, put

PATH = "/v1/documents/fees-cards"


def test_duplicate_ids_still_respects_max_items(make_env):
    e = make_env(defects=["duplicate_evidence_ids"])
    for i in range(7):
        put(e.write, doc(f"doc-{i}"))
    ids = [x["id"] for x in ground(e.read).json["evidence"]]
    assert len(ids) == 5 and len(set(ids)) == 4


def test_leaky_log_still_writes_one_line_per_write(make_env, tmp_path):
    e = make_env(defects=["log_leaks_text"], log_path=tmp_path / "p.log")
    put(e.write, doc(title="Secret Title"))
    (line,) = (tmp_path / "p.log").read_text().splitlines()
    assert line.startswith("write op=put id=fees-cards") and "Secret Title" in line


def test_self_supersede_leaves_the_document_indexed(make_env):
    e = make_env(defects=["supersedes_self_ok"])
    assert put(e.write, doc(supersedes=("fees-cards",))).json["state"] == "indexed"
    assert e.write.get(PATH).json["state"] == "indexed"
    assert ground(e.read).json["status"] == "found"


def test_old_revisions_are_not_cited_after_a_delete(make_env):
    e = make_env(defects=["two_revisions_visible"])
    put(e.write, doc())
    put(
        e.write, doc(revision=2).with_(text="# Card fees\n\nThe late payment fee for credit cards.")
    )
    assert len(ground(e.read).json["evidence"]) == 2
    e.write.delete(PATH)
    assert ground(e.read).json["status"] == "none"


def test_label_noop_defect_still_sees_other_changes(make_env):
    e = make_env(defects=["label_change_noop"])
    put(e.write, doc())
    assert put(e.write, doc(labels=("public",))).status == 200  # labels only: no-op
    assert put(e.write, doc(date="2026-02-02")).status == 409  # a date change is a conflict
    assert e.p.documents["fees-cards"].labels == ("public", "verified")
