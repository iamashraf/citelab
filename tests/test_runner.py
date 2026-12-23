"""run_suite mechanics, with small hand-made cases against the FakeProvider over real mTLS."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from citelab.clients import Clients
from citelab.config import Target, load_target
from citelab.fake import FakeProvider
from citelab.runner import RunError, RunOptions, _skip_reason, run_suite
from citelab.scratch import Scratch
from citelab.suites.base import Case, Need, fail, skip
from citelab.suites.context import Ctx
from fake.fake_client import server_tls
from support import Identities, write_target


def mk(case_id: str, fn: Callable[[Ctx], None] | None = None, *needs: Need) -> Case:
    return Case(case_id, case_id.split(".")[0], "t", fn or (lambda ctx: None), frozenset(needs))


@pytest.fixture
def suite(monkeypatch):
    def use(*cases: Case) -> None:
        monkeypatch.setattr("citelab.runner.load_suite", lambda name: list(cases))

    return use


@pytest.fixture
def start(tmp_path, pki, ids: Identities):
    """start(**target_opts, **fake_opts) -> (fake, target). Fakes stop at the end of the test."""
    started: list[FakeProvider] = []

    def make(
        ingest: bool = True, other: bool = True, scratch: bool = True, **fake_kwargs: Any
    ) -> tuple[FakeProvider, Target]:
        log = tmp_path / "p.log"
        log.touch()
        fake = FakeProvider(server_tls(pki), log_path=log, **fake_kwargs)
        started.append(fake)
        path = write_target(
            tmp_path / f"t{len(started)}", pki, ids, fake.url,
            ingest=ingest, other=other, scratch=scratch, log=log,
        )  # fmt: skip
        return fake, load_target(path)

    yield make
    for fake in started:
        fake.stop()


def go(target: Target, tmp_path: Path, **opts: Any):
    return run_suite(target, RunOptions(tmp_path / "runs", **opts))


def by_id(record) -> dict[str, Any]:
    return {c.id: c for c in record.cases}


def test_outcomes_reasons_and_a_crash_that_leaks_no_text(start, suite, tmp_path):
    def bad(ctx):
        fail("status_422_expected")

    def boom(ctx):
        raise KeyError("SECRET-DOCUMENT-TEXT")

    suite(
        mk("B1.1"),
        mk("B1.2", bad),
        mk("B1.3", boom),
        mk("B1.4", lambda ctx: skip("n/a: no as_of")),
    )
    _, target = start()
    record, path = go(target, tmp_path)
    got = by_id(record)
    assert [got[i].outcome for i in ("B1.1", "B1.2", "B1.3", "B1.4")] == [
        "pass", "fail", "fail", "skip",
    ]  # fmt: skip
    assert got["B1.2"].reason == "status_422_expected"
    assert got["B1.3"].reason == "error: KeyError" and "SECRET" not in path.read_text()
    assert got["B1.4"].reason == "n/a: no as_of"
    assert record.summary == {"pass": 1, "fail": 2, "skip": 1}


def test_the_record_and_its_files(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start(provider_version="9.9")
    before = fake.index_version
    record, path = go(target, tmp_path, run_id="abc123")
    assert record.provider == {
        "name": "fake",
        "version": "9.9",
        "index_version": before,
    }
    assert record.contract_version == "0.3" and record.suite == "contract"
    assert record.run_id == "abc123" and json.loads(path.read_text())["run_id"] == "abc123"
    files = {p.name for p in path.parent.iterdir()}
    assert files == {"run.json", "cases.jsonl", "journal.jsonl"}
    assert len((path.parent / "cases.jsonl").read_text().splitlines()) == 1


def test_a_default_run_id_is_six_hex_characters(start, suite, tmp_path):
    suite(mk("B1.1"))
    record, _ = go(start()[1], tmp_path)
    assert re.fullmatch(r"[0-9a-f]{6}", record.run_id)


def test_a_missing_need_is_a_skip_with_its_reason(start, suite, tmp_path):
    suite(
        mk("I1.1", None, Need.INGEST),
        mk("I1.2", None, Need.OTHER),
        mk("S10.1", None, Need.LOG),
        mk("B3.2", None, Need.SEED),
    )
    _, target = start(ingest=False, other=False)
    target = replace(target, log_path=None)
    got = by_id(go(target, tmp_path)[0])
    assert got["I1.1"].reason == "no ingest identity" and got["I1.2"].reason == "no other identity"
    assert got["S10.1"].reason == "no log"
    assert got["B3.2"].reason == "no seed (no ingest identity)"
    assert {c.outcome for c in got.values()} == {"skip"}


def test_a_read_only_run_writes_nothing_and_needs_no_scratch_flag(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start(ingest=False, scratch=False)
    go(target, tmp_path)
    assert fake.documents == {}


def test_a_target_not_marked_scratch_is_refused_before_any_write(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start(scratch=False)
    with pytest.raises(RunError, match="not marked scratch"):
        go(target, tmp_path)
    assert fake.documents == {}


def put_foreign(target: Target, ident: str) -> None:
    from citelab.documents import DocSpec, body_text

    spec = DocSpec(ident, body_text("T", "P."), ("citelab",), "2020-01-01")
    reply = Clients(target).ingest.request(
        "PUT", f"/v1/documents/{ident}", json.dumps(spec.body()).encode()
    )
    assert reply.status == 200


def test_a_target_holding_foreign_documents_is_not_scratch(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start()
    put_foreign(target, "fees-cards")
    with pytest.raises(RunError, match="not a scratch instance") as err:
        go(target, tmp_path)
    assert "fees-cards" not in str(err.value) and "fees-cards" in fake.documents


def test_the_sweep_removes_old_leftovers_and_keeps_tombstones(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start()
    put_foreign(target, "citelab-old-1")
    Clients(target).ingest.request("DELETE", "/v1/documents/citelab-old-2?reason=withdrawn")
    record, _ = go(target, tmp_path)
    assert record.scratch["swept"] == 1 and record.scratch["tombstones"] == 1
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_the_seed_is_written_indexed_and_cleaned_up(start, suite, tmp_path):
    seen: dict[str, Any] = {}

    def look(ctx: Ctx) -> None:
        assert ctx.seed is not None
        seen["seed"] = ctx.seed
        seen["state"] = ctx.get(ctx.seed.id).obj()["state"]

    suite(mk("B3.2", look, Need.SEED))
    fake, target = start()
    record, _ = go(target, tmp_path, run_id="r1r1r1")
    assert seen["seed"].id == "citelab-r1r1r1-seed" and seen["state"] == "indexed"
    assert by_id(record)["B3.2"].outcome == "pass"
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_each_case_starts_with_only_the_seed_in_the_store(start, suite, tmp_path):
    seen: dict[str, list[str]] = {}

    def writer(ctx: Ctx) -> None:
        ctx.put(ctx.doc("B1.1"))

    def look(ctx: Ctx) -> None:
        records = ctx.list().obj()["documents"]
        seen["live"] = sorted(d["id"] for d in records if d["state"] != "withdrawn")

    suite(mk("B1.1", writer, Need.INGEST), mk("B1.2", look, Need.INGEST))
    _, target = start()
    go(target, tmp_path, run_id="c1c1c1")
    assert seen["live"] == ["citelab-c1c1c1-seed"]


def test_a_failed_seed_skips_the_cases_that_need_it_with_a_code(start, suite, tmp_path):
    suite(mk("B3.2", None, Need.SEED), mk("B1.1"))
    _, target = start(ingest_labels=("other",))
    got = by_id(go(target, tmp_path)[0])
    assert got["B3.2"].reason == "seed failed: put_403" and got["B1.1"].outcome == "pass"


def test_cleanup_runs_even_when_the_run_is_interrupted(start, suite, tmp_path, monkeypatch):
    suite(mk("B1.1"))

    def interrupt(*args: object) -> None:
        raise SystemExit(3)

    monkeypatch.setattr("citelab.runner._run_case", interrupt)
    fake, target = start()
    with pytest.raises(SystemExit):
        go(target, tmp_path)
    assert [d for d in fake.documents.values() if d.state != "withdrawn"] == []


def test_documents_that_cannot_be_deleted_are_reported_as_leftovers(
    start, suite, tmp_path, monkeypatch
):
    suite(mk("B1.1"))
    monkeypatch.setattr(Scratch, "_delete_unrouted", lambda self, ident: False)
    _, target = start()
    record, _ = go(target, tmp_path, run_id="aaaaaa")
    assert record.scratch["leftovers"] == ["citelab-aaaaaa-seed"]


def test_ids_that_do_not_fit_the_provider_pattern_stop_the_run(start, suite, tmp_path):
    suite(mk("B1." + "9" * 120))
    fake, target = start()
    with pytest.raises(RunError, match="do not fit"):
        go(target, tmp_path)
    assert fake.documents == {}


def test_another_published_id_pattern_does_not_stop_the_run(start, suite, tmp_path):
    suite(mk("B1.1"))
    _, target = start()
    _, target = start(defects=["unanchored_id_pattern"])
    seen = []
    suite(mk("B1.1", lambda ctx: seen.append(ctx.limits["document_id_pattern"])))
    record, _ = go(target, tmp_path)
    assert by_id(record)["B1.1"].outcome == "pass" and seen == ["[a-z0-9][a-z0-9-]{0,99}"]


def test_only_selects_cases_and_an_unknown_id_is_an_error(start, suite, tmp_path):
    suite(mk("B1.1"), mk("B1.2"))
    _, target = start()
    record, _ = go(target, tmp_path, only=frozenset({"B1.2"}))
    assert [c.id for c in record.cases] == ["B1.2"]
    with pytest.raises(RunError, match="unknown case id"):
        go(target, tmp_path, only=frozenset({"B9.9"}))


def test_a_provider_that_is_down_is_a_clear_error(start, suite, tmp_path):
    suite(mk("B1.1"))
    fake, target = start()
    fake.stop()
    with pytest.raises(RunError, match="capabilities unavailable: connect"):
        go(target, tmp_path)


def test_another_contract_major_fails_closed_and_writes_nothing(start, suite, tmp_path):
    suite(mk("B1.1"), mk("B5.1"), mk("I2.1", None, Need.INGEST))
    fake, target = start(defects=["bad_contract_version"])
    got = by_id(go(target, tmp_path)[0])
    assert got["B5.1"].outcome == "pass"  # the version case itself still runs
    assert got["B1.1"].reason == got["I2.1"].reason == "n/a: contract major differs"
    assert fake.documents == {}


def test_write_rules_are_n_a_for_a_contract_without_a_write_path():
    ctx = Ctx(None, {"contract": "0.2"}, None, "r")  # type: ignore[arg-type]
    case = mk("I2.1")
    assert _skip_reason(case, ctx, None, None, 2) == "n/a: contract 0.2 has no write path"  # type: ignore[arg-type]
