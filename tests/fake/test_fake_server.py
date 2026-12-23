import ssl

import pytest

from citelab.fake import DEFECTS, FakeProvider
from fake.fake_client import Client, server_tls
from fake.fake_docs import doc, put
from support import READ_SAN, READ_TOKEN


def test_url_is_https_loopback_and_stop_is_repeatable(provider_factory):
    p = provider_factory()
    assert p.url.startswith("https://127.0.0.1:")
    p.stop()
    p.stop()


def test_context_manager_stops(pki):
    with FakeProvider(server_tls(pki)) as p:
        url = p.url
    with pytest.raises(OSError):
        Client(url, pki.ca, None, None).get("/healthz")


def test_healthz_and_readyz_need_no_token(env):
    for path in ("/healthz", "/readyz"):
        assert env.read.get(path, token=None).status == 200


def test_unknown_route_is_404_json(env):
    r = env.read.get("/v2/nothing")
    assert (r.status, r.code) == (404, "not_found")
    assert env.read.post("/v1/capabilities").status == 404


@pytest.mark.parametrize(
    "kw",
    [
        {"name": "Bad Name"},
        {"read_token": ""},
        {"read_token": "same", "ingest_token": "same"},
        {"read_sans": ["spiffe://x/a"], "ingest_sans": ["spiffe://x/a"]},
        {"ingest_sans": []},
        {"max_items": 0},
        {"service_delay_s": -1},
        {"supports_overrides": {"nope": True}},
        {"defects": ["no_such_defect"]},
    ],
)
def test_refuses_to_start_on_bad_settings(provider_factory, kw):
    with pytest.raises(ValueError):
        provider_factory(**kw)


def test_ingest_off_may_have_no_ingest_sans(provider_factory):
    provider_factory(ingest=False, ingest_sans=[])


def test_set_defects_validates_and_switches_live(env):
    with pytest.raises(ValueError, match="no_such"):
        env.p.set_defects(["no_such"])
    assert env.read.get("/v1/capabilities", token=None).status == 401
    env.p.set_defects(["no_token_ok"])
    assert env.read.get("/v1/capabilities", token=None).status == 200
    env.p.set_defects([])
    assert env.read.get("/v1/capabilities", token=None).status == 401


def test_every_defect_has_a_description():
    assert DEFECTS and all(isinstance(v, str) and v for v in DEFECTS.values())


def test_capabilities(env):
    r = env.read.get("/v1/capabilities")
    c = r.json
    assert r.status == 200 and c["contract"] == "0.3" and c["provenance"] == "quotable"
    assert c["provider"] == {"name": "fake", "version": "0.1"}
    assert c["index_version"] == env.p.index_version
    assert c["supports"] == {
        "as_of": False,
        "include_superseded": False,
        "tags": False,
        "draft": False,
        "ingest": True,
        "ingest_async": False,
    }
    lim = c["limits"]
    assert lim["max_ingest_body_bytes"] == 6 * 4096 + 16384
    assert lim["document_id_pattern"] == "^[a-z0-9][a-z0-9-]{0,99}$"
    assert (lim["max_items"], lim["max_concurrency"], lim["reserved_ids"]) == (
        5,
        4,
        ["admin", "index"],
    )
    assert c["ingest_labels"] == ["citelab", "public", "verified"]


def test_capabilities_ingest_off_and_options(make_env):
    e = make_env(ingest=False, ingest_labels=None, supports_overrides={"tags": True}, name="alt")
    c = e.read.get("/v1/capabilities").json
    assert "ingest" not in c["supports"] and "ingest_async" not in c["supports"]
    assert c["supports"]["tags"] is True
    assert "ingest_labels" not in c and "max_documents" not in c["limits"]
    assert c["provider"]["name"] == "alt"
    assert e.write.get("/v1/documents").status == 404


def test_capabilities_async_flag(make_env):
    c = make_env(ingest_async=True).read.get("/v1/capabilities").json
    assert c["supports"]["ingest_async"] is True


def test_index_version_moves_only_when_content_changes(env):
    before = env.p.index_version
    env.read.get("/v1/capabilities")
    assert env.p.index_version == before
    spec = doc()
    put(env.write, spec)
    after = env.p.index_version
    assert after != before
    put(env.write, spec)
    assert env.p.index_version == after


def test_documents_snapshot_is_read_only(env):
    put(env.write, doc())
    snap = env.p.documents
    assert snap["fees-cards"].state == "indexed"
    with pytest.raises(TypeError):
        snap["x"] = None


def test_default_san_matches_support_constants():
    from citelab.fake.settings import DEFAULT_READ_SAN

    assert DEFAULT_READ_SAN == READ_SAN


@pytest.mark.parametrize("tls_max", [ssl.TLSVersion.TLSv1_2])
def test_tls_12_is_refused(env, pki, ids, tls_max):
    old = Client(env.p.url, pki.ca, ids.read, READ_TOKEN, max_tls=tls_max)
    with pytest.raises(OSError):
        old.get("/v1/capabilities")


def test_a_defect_does_not_change_the_shared_tls_context(make_env):
    e = make_env(defects=["no_client_cert_ok"])
    assert e.anon.get("/v1/capabilities").status == 200
    assert e.p._server.ctx.verify_mode == ssl.CERT_REQUIRED


def test_no_client_certificate_is_refused(env):
    # TLS 1.3 completes the client side first: the refusal shows on the first request
    with pytest.raises(OSError):
        env.anon.get("/v1/capabilities")


def test_certificate_from_another_ca_and_expired_are_refused(env, pki):
    for cert in (pki.other_client, pki.expired_client):
        with pytest.raises(OSError):
            Client(env.p.url, pki.ca, cert, READ_TOKEN).get("/v1/capabilities")
