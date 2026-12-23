import re

from citelab.documents import content_sha256
from fake.fake_docs import FEE, QUERY, doc, ground, put

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
TP = f"00-{TRACE}-00f067aa0ba902b7-01"


def lines(path):
    return path.read_text().splitlines() if path.exists() else []


def test_ground_line_has_the_trace_id_and_no_query(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    put(e.write, doc())
    r = e.read.post(
        "/v1/ground",
        {"query": QUERY, "labels": ["public", "verified"], "deadline_ms": 5000},
        headers={"traceparent": TP},
    )
    rid = r.json["request_id"]
    assert f"ground trace={TRACE} request_id={rid} status=200" in lines(log)
    text = log.read_text()
    assert "late payment" not in text and "public" not in text and FEE not in text


def test_ground_line_without_or_with_a_bad_traceparent(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    ground(e.read)
    e.read.post(
        "/v1/ground",
        {"query": "x", "labels": ["a"], "deadline_ms": 5},
        headers={"traceparent": "garbage\ttrace"},
    )
    out = lines(log)
    assert len(out) == 2 and all(
        re.fullmatch(r"ground trace=- request_id=[0-9a-f]{16} status=200", x) for x in out
    )


def test_ground_errors_and_sheds_are_logged_with_their_status(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    bad = e.read.post("/v1/ground", {"query": ""}, headers={"traceparent": TP})
    (line,) = lines(log)
    assert line == f"ground trace={TRACE} request_id={bad.json['request_id']} status=422"


def test_denied_requests_write_no_line(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    e.write.get("/v1/capabilities")
    e.read.post("/v1/ground", {"query": "x"}, token="bad")
    assert lines(log) == []


def test_each_write_logs_one_audit_line_without_content(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    spec = doc(title="Secret Title", paragraph="Confidential paragraph body for the fee.")
    put(e.write, spec)
    put(e.write, spec)
    put(e.write, spec.with_(text="bad"))
    put(e.write, spec, labels=["forbidden-label"])
    e.write.delete("/v1/documents/fees-cards")
    e.write.delete("/v1/documents/Bad%0Aid")
    sha = content_sha256(spec.text)[:12]
    version = e.p.index_version
    out = lines(log)
    assert out[0].startswith(
        f"write op=put id=fees-cards revision=1 content_sha256={sha} index_version=fake-"
    )
    assert out[0].endswith("result=200") and out[1].endswith("result=200")
    assert out[2].startswith("write op=put id=fees-cards revision=1 content_sha256=") and out[
        2
    ].endswith("result=422")
    assert out[3].endswith("result=403")
    want = "write op=delete id=fees-cards revision=1 content_sha256={} index_version={} result=200"
    assert out[4] == want.format(sha, version)
    assert out[5].startswith("write op=delete id=- ") and out[5].endswith("result=422")
    assert len(out) == 6
    text = log.read_text()
    for secret in ("Secret Title", "Confidential", "forbidden-label", "public", "verified"):
        assert secret not in text


def test_audit_line_for_a_bad_body_shows_dashes(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    e.write.put("/v1/documents/x", raw=b"{nope")
    e.write.put("/v1/documents/x", {"revision": "1; evil", "content_sha256": "not hex\nforged"})
    first, second = lines(log)
    want = "write op=put id=x revision=- content_sha256=- index_version={} result=400"
    assert first == want.format(e.p.index_version)
    assert "revision=- content_sha256=-" in second and len(lines(log)) == 2


def test_dry_run_is_not_a_write(make_env, tmp_path):
    log = tmp_path / "p.log"
    e = make_env(log_path=log)
    put(e.write, doc(), "?dry_run=true")
    assert lines(log) == []


def test_no_log_path_means_no_file_and_no_error(env, tmp_path):
    put(env.write, doc())
    ground(env.read)
    assert list(tmp_path.iterdir()) == []
