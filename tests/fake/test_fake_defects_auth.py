"""One case per identity and token defect (I1)."""

import pytest

from fake.fake_cases import Case, check
from support import INGEST_TOKEN, READ_TOKEN


def _no_cert(e):
    try:
        return e.anon.get("/v1/capabilities").status
    except OSError:
        return "refused"


CASES = {
    "read_on_write_allowed": Case(
        lambda e: e.read.get("/v1/documents", token=INGEST_TOKEN).status, 403, 200
    ),
    "write_on_read_allowed": Case(
        lambda e: e.write.get("/v1/capabilities", token=READ_TOKEN).status, 403, 200
    ),
    "read_token_on_write_ok": Case(
        lambda e: e.write.get("/v1/documents", token=READ_TOKEN).status, 401, 200
    ),
    "write_token_on_read_ok": Case(
        lambda e: e.read.get("/v1/capabilities", token=INGEST_TOKEN).status, 401, 200
    ),
    "any_cert_ok": Case(
        lambda e: (
            e.other.get("/v1/capabilities").status,
            e.other.get("/v1/documents", token=INGEST_TOKEN).status,
        ),
        (403, 403),
        (200, 200),
    ),
    "no_client_cert_ok": Case(_no_cert, "refused", 200),
    "no_token_ok": Case(lambda e: e.read.get("/v1/capabilities", token=None).status, 401, 200),
    "ingest_off_wrong_status": Case(
        lambda e: e.write.get("/v1/documents").status, 404, 403, {"ingest": False}
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_defect(make_env, tmp_path, name):
    check(make_env, tmp_path, name, CASES[name])


def test_a_wrong_token_is_still_refused_under_no_token_ok(make_env):
    e = make_env(defects=["no_token_ok"])
    assert e.read.get("/v1/capabilities", token="wrong").status == 401


def test_token_first_makes_both_wrong_a_401_and_only_a_wrong_certificate_a_403(make_env):
    for token_first, both_wrong in ((False, 403), (True, 401)):
        e = make_env(token_first=token_first)
        assert e.read.get("/v1/documents", token=READ_TOKEN).status == both_wrong
        assert e.read.get("/v1/documents", token=INGEST_TOKEN).status == 403
