"""What a ground reply and the capabilities must look like (B1, B3, B4, B5, S3, S8)."""

import re
import secrets
from typing import Any

from citelab.documents import body_text
from citelab.hostkit.results import ContractMismatch
from citelab.hostkit.wire import parse_capabilities
from citelab.suites.base import STATUSES, Need, case, expect, expect_status, fail, known, skip
from citelab.suites.context import Ctx
from citelab.suites.read_support import LABELS, ask, ask_seed, indexed, nonsense_query

# a value of the right type for each narrowing field, so only the missing support can refuse it
NARROWING = {"as_of": None, "include_superseded": True, "tags": ["citelab"]}


@case("B1.1", "an unknown request field is ignored")
def unknown_field_ignored(ctx: Ctx) -> None:
    reply = ctx.ground(nonsense_query(), LABELS, surprise_field=1)
    expect_status(reply, 200, "unknown_field")


@case("B1.2", "a narrowing field the provider does not support is refused with 422")
def narrowing_refused(ctx: Ctx) -> None:
    off = [f for f in NARROWING if ctx.supports.get(f) is not True]
    if not off:
        skip("n/a: every narrowing field is supported")
    for name in off:
        value = ctx.today.isoformat() if name == "as_of" else NARROWING[name]
        extra: dict[str, Any] = {name: value}
        reply = ctx.ground(nonsense_query(), LABELS, **extra)
        expect_status(reply, 422, f"{name}_status")
        expect(reply.error == "unsupported_field", f"{name}_error_code")
        expect(reply.field == name, f"{name}_error_field")


@case("B3.1", "a query with no match is none with a reason and no evidence")
def none_has_reason(ctx: Ctx) -> None:
    body = ctx.ground(nonsense_query(), LABELS).obj()
    expect(body.get("status") == "none", f"status_{known(body.get('status'), STATUSES)}")
    reason = body.get("reason")
    expect(isinstance(reason, str) and reason != "", "none_without_reason")
    expect(body.get("evidence") == [], "none_with_evidence")


@case("B3.2", "a found reply is valid and cites the seed document", needs=(Need.SEED,))
def found_cites_seed(ctx: Ctx) -> None:
    result = ask_seed(ctx)
    expect(result.status == "found", f"status_{result.status}")
    expect(ctx.seed and ctx.seed.id in {e["document_id"] for e in result.evidence}, "seed_missing")


@case("B4.1", "evidence ids are unique within a reply", needs=(Need.SEED,))
def evidence_ids_unique(ctx: Ctx) -> None:
    ids = [e["id"] for e in ask_seed(ctx).evidence]
    expect(ids, "no_evidence")
    expect(len(ids) == len(set(ids)), "duplicate_evidence_id")


@case(
    "B4.2", "the same query gives the same ids while index_version is unchanged", needs=(Need.SEED,)
)
def evidence_ids_stable(ctx: Ctx) -> None:
    first, second = ask_seed(ctx), ask_seed(ctx)
    if first.index_version != second.index_version:
        skip("n/a: index_version moved between the two calls")
    ids = sorted(e["id"] for e in first.evidence)
    expect(ids, "no_evidence")
    expect(ids == sorted(e["id"] for e in second.evidence), "evidence_ids_changed")


@case("B4.3", "two documents with one date still get two evidence ids", needs=(Need.INGEST,))
def same_date_two_ids(ctx: Ctx) -> None:
    ctx.require_ingest()
    token = secrets.token_hex(4)
    paragraph = f"Quasar {token} ledger entry applies to every account."
    specs = [ctx.doc("B4.3", s, text=body_text("Entry", paragraph)) for s in ("a", "b")]
    with indexed(ctx, specs):
        evidence = ask(ctx, f"What does the Quasar {token} ledger entry say?").evidence
    ours = [e["id"] for e in evidence if e["document_id"] in {s.id for s in specs}]
    if len(ours) < 2:  # a grounded provider may cite one of two identical copies
        skip(f"n/a: the provider cited {len(ours)} of the 2 documents")
    expect(len(set(ours)) == 2, "same_evidence_id")


@case("B5.1", "capabilities.contract is MAJOR.MINOR with major 0")
def contract_version(ctx: Ctx) -> None:
    reply = ctx.capabilities()
    expect_status(reply, 200, "capabilities")
    contract = reply.obj().get("contract")
    expect(isinstance(contract, str) and re.fullmatch(r"\d+\.\d+", contract), "contract_format")
    expect(str(contract).startswith("0."), "contract_major")


@case("S3.1", "capabilities and a ground reply carry the required fields")
def required_fields(ctx: Ctx) -> None:
    reply = ctx.capabilities()
    expect_status(reply, 200, "capabilities")
    try:
        caps = parse_capabilities(reply.body)
    except ContractMismatch:
        fail("capabilities_incomplete")
    for key in ("name", "version"):
        value = caps["provider"].get(key)
        expect(isinstance(value, str) and value != "", f"provider_{key}")
    ask(ctx, nonsense_query())  # the reply check covers index_version and provider


@case("S8.1", "notes is a list of strings and degraded is a boolean when present")
def notes_and_degraded(ctx: Ctx) -> None:
    body = ctx.ground(nonsense_query(), LABELS).obj()
    notes = body.get("notes", [])
    expect(isinstance(notes, list) and all(isinstance(n, str) for n in notes), "notes_not_list")
    expect(isinstance(body.get("degraded", False), bool), "degraded_not_bool")
