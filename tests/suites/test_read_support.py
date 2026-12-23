"""Helpers and boundary cases of the read group that no defect of the fake can reach."""

import json
from types import SimpleNamespace
from typing import cast

import pytest

from citelab.clients import Clients, Reply
from citelab.suites.base import CaseFailed, CaseSkipped
from citelab.suites.context import Ctx
from citelab.suites.contract_limits import evidence_clamped, max_items_not_rejected, query_too_long
from citelab.suites.contract_read import contract_version
from citelab.suites.read_support import nonsense_query, parsed


def stub_ctx(caps_reply: Reply, caps: dict | None = None) -> Ctx:
    clients = SimpleNamespace(read=SimpleNamespace(request=lambda *a, **k: caps_reply))
    return Ctx(cast(Clients, clients), caps or {}, None, "t")


def test_nonsense_query_is_four_random_words():
    first, second = nonsense_query(), nonsense_query()
    assert len(first.split()) == 4
    assert first != second


def test_parsed_names_the_broken_part():
    with pytest.raises(CaseFailed, match="ground: expected 200, got 500"):
        parsed(Reply(500, b"{}"))
    with pytest.raises(CaseFailed, match="ground_json"):
        parsed(Reply(200, b"not json"))


def test_parsed_accepts_a_valid_none():
    body = {
        "status": "none", "reason": "not_in_corpus", "evidence": [], "index_version": "v1",
        "provider": {"name": "p", "version": "1"},
    }  # fmt: skip
    assert parsed(Reply(200, json.dumps(body).encode())).status == "none"


@pytest.mark.parametrize("contract", ["0.3", "0.10", "0.0"])
def test_contract_version_accepts_major_zero(contract):
    contract_version(stub_ctx(Reply(200, json.dumps({"contract": contract}).encode())))


@pytest.mark.parametrize("contract", ["v0.3", "1.0", "0.3.1", "0", "", 3, None])
def test_contract_version_refuses_anything_else(contract):
    with pytest.raises(CaseFailed):
        contract_version(stub_ctx(Reply(200, json.dumps({"contract": contract}).encode())))


def test_a_limit_the_provider_does_not_declare_is_n_a():
    ctx = stub_ctx(Reply(200, b"{}"))
    for run in (query_too_long, max_items_not_rejected):
        with pytest.raises(CaseSkipped, match="not declared"):
            run(ctx)


def test_a_read_only_provider_skips_the_cases_that_write():
    with pytest.raises(CaseSkipped, match="supports.ingest"):
        evidence_clamped(stub_ctx(Reply(200, b"{}"), {"limits": {"max_items": 1}}))


def test_a_large_max_items_skips_the_fill_check():
    caps = {"supports": {"ingest": True}, "limits": {"max_items": 50}}
    with pytest.raises(CaseSkipped, match="too large"):
        evidence_clamped(stub_ctx(Reply(200, b"{}"), caps))
