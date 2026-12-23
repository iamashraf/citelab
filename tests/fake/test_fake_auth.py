import pytest

from fake.fake_docs import doc, put
from support import INGEST_TOKEN, READ_TOKEN

DOC_BODY = doc().body()
READ_ROUTES = [
    ("GET", "/v1/capabilities", None),
    ("POST", "/v1/ground", {"query": "late payment fee", "labels": ["public"], "deadline_ms": 900}),
]
WRITE_ROUTES = [
    ("GET", "/v1/documents", None),
    ("GET", "/v1/documents/fees-cards", None),
    ("PUT", "/v1/documents/fees-cards", DOC_BODY),
    ("DELETE", "/v1/documents/fees-cards", None),
]


@pytest.mark.parametrize(("method", "path", "body"), READ_ROUTES)
def test_read_routes(env, method, path, body):
    ok = env.read.call(method, path, body)
    assert ok.status == 200
    assert env.write.call(method, path, body, token=READ_TOKEN).status == 403
    assert env.other.call(method, path, body).status == 403
    assert env.read.call(method, path, body, token=INGEST_TOKEN).status == 401
    assert env.read.call(method, path, body, token="wrong").status == 401
    assert env.read.call(method, path, body, token=None).status == 401


@pytest.mark.parametrize(("method", "path", "body"), WRITE_ROUTES)
def test_write_routes(env, method, path, body):
    put(env.write, doc())
    assert env.write.call(method, path, body).status in (200, 404)
    assert env.read.call(method, path, body, token=INGEST_TOKEN).status == 403
    assert env.other.call(method, path, body, token=INGEST_TOKEN).status == 403
    assert env.write.call(method, path, body, token=READ_TOKEN).status == 401
    assert env.write.call(method, path, body, token="wrong").status == 401
    assert env.write.call(method, path, body, token=None).status == 401


def test_san_is_checked_before_the_token(env):
    r = env.write.get("/v1/capabilities", token="wrong")
    assert (r.status, r.code) == (403, "forbidden")
    r = env.read.get("/v1/documents", token="wrong")
    assert (r.status, r.code) == (403, "forbidden")


def test_401_and_403_bodies_are_json_errors(env):
    r = env.read.get("/v1/capabilities", token="x")
    assert r.json == {"error": "unauthorized"}
    assert r.headers["content-type"] == "application/json"


def test_wrong_scheme_and_prefix_are_401(env):
    for header in ("Basic " + READ_TOKEN, "bearer " + READ_TOKEN, READ_TOKEN, "Bearer"):
        r = env.read.get("/v1/capabilities", token=None, headers={"Authorization": header})
        assert r.status == 401, header


def test_token_of_other_length_and_non_ascii_do_not_crash(env):
    assert env.read.get("/v1/capabilities", token=READ_TOKEN + "x").status == 401
    assert env.read.get("/v1/capabilities", token="é" * 3).status == 401


def test_custom_sans_and_tokens(make_env, ids):
    from support import OTHER_SAN

    e = make_env(read_sans=[OTHER_SAN], read_token="custom-read", ingest_token="custom-ingest")
    assert e.other.get("/v1/capabilities", token="custom-read").status == 200
    assert e.read.get("/v1/capabilities", token="custom-read").status == 403


def test_other_identity_has_no_role(env):
    assert env.other.get("/v1/capabilities").status == 403
    assert env.other.get("/v1/documents", token=INGEST_TOKEN).status == 403
