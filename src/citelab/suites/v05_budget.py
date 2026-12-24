"""v0.5 cases: sizing evidence to max_evidence_chars or max_evidence_tokens (V5-1 to V5-13).

Every case but V5-13 runs only when supports.evidence_budget is true. Q is the seed question,
G the answer the seed document holds, B the small budget of CASES.md.
"""

import re
from typing import Any

from citelab.documents import DocSpec, body_text, content_sha256
from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, SEED_PARAGRAPH, SEED_QUERY, Ctx
from citelab.suites.v04_support import A_DATE, B_DATE, FOUND_BY_WORDS, need_retain
from citelab.suites.writes import evidence, refused, rule_question, store, words

B = 320
G = "12 pounds"
KEYS = ("max_evidence_chars", "max_evidence_tokens")
SEEDED = (Need.SEED,)
INGEST = (Need.INGEST,)
BOTH = (Need.INGEST, Need.SEED)


def need_budget(ctx: Ctx) -> None:
    if ctx.supports.get("evidence_budget") is not True:
        skip("n/a: no evidence_budget")


def per_token(ctx: Ctx) -> int:
    value = ctx.limits.get("evidence_chars_per_token")
    expect(type(value) is int and value >= 1, "chars_per_token_invalid")
    return int(value)  # type: ignore[arg-type]


def ask(ctx: Ctx, query: str = SEED_QUERY, **extra: Any) -> tuple[dict[str, Any], list[dict]]:
    """The reply body and its items. A reply with no item skips: the question was not answered."""
    reply = ctx.ground(query, [SEED_LABEL], **extra)
    items = evidence(reply)
    if not items:
        skip(FOUND_BY_WORDS)
    return reply.obj(), items


def texts(items: list[dict]) -> list[str]:
    return [str(e.get("text")) for e in items]


def filler(tag: str, count: int) -> str:
    """Sentences with none of the words of a probe question."""
    return " ".join(f"Filler line {tag} {i} pads this note with plain words." for i in range(count))


def sized(item: dict, budget: int = B) -> None:
    flags = (item.get("evidence_truncated"), item.get("exceeds_budget"))
    expect(all(type(f) is bool for f in flags), "flags_not_boolean")
    expect(len(str(item.get("text"))) <= budget or flags[1], "text_over_budget")


@case("V5-1", "evidence_budget is a boolean with evidence_chars_per_token and contract 0.5")
def capabilities_flag(ctx: Ctx) -> None:
    if "evidence_budget" in ctx.supports:
        expect(type(ctx.supports["evidence_budget"]) is bool, "flag_not_boolean")
    need_budget(ctx)
    per_token(ctx)
    minor = re.fullmatch(r"0\.(\d+)", str(ctx.caps.get("contract")))
    expect(minor and int(minor[1]) >= 5, "contract_not_0_5")


@case("V5-2", "A request with no budget gets no budget fields", needs=SEEDED)
def no_budget_no_fields(ctx: Ctx) -> None:
    need_budget(ctx)
    for item in ask(ctx)[1]:
        expect("evidence_truncated" not in item, "evidence_truncated_without_budget")
        expect("exceeds_budget" not in item, "exceeds_budget_without_budget")


@case("V5-3", "A budget of max_item_chars changes nothing", needs=SEEDED)
def large_budget_is_a_noop(ctx: Ctx) -> None:
    need_budget(ctx)
    limit = ctx.limits.get("max_item_chars")
    if type(limit) is not int:
        skip("n/a: limits.max_item_chars is not declared")
    plain = ask(ctx)[1][0]
    big = ask(ctx, max_evidence_chars=max(limit, len(str(plain.get("text")))))[1][0]
    expect(big.get("document_id") == plain.get("document_id"), "document_changed")
    expect(big.get("text") == plain.get("text"), "text_changed")
    expect(big.get("evidence_truncated") is False, "evidence_truncated_wrong")
    expect(big.get("exceeds_budget") is False, "exceeds_budget_wrong")


@case("V5-4", "A small budget bounds every text and keeps the answer", needs=SEEDED)
def small_budget(ctx: Ctx) -> None:
    need_budget(ctx)
    items = ask(ctx, max_evidence_chars=B)[1]
    for item in items:
        sized(item)
    expect(G in str(items[0].get("text")), "answer_missing")


@case("V5-5", "A budget of 1 returns the matching text and no later item", needs=SEEDED)
def budget_of_one(ctx: Ctx) -> None:
    need_budget(ctx)
    items = ask(ctx, max_evidence_chars=1)[1]
    first = items[0]
    expect(str(first.get("text")) != "", "text_empty")
    expect(first.get("exceeds_budget") is True, "exceeds_budget_wrong")
    expect(first.get("evidence_truncated") is True, "evidence_truncated_wrong")
    expect(G in str(first.get("text")), "answer_missing")
    expect(len(items) == 1, "later_items_returned")


@case(
    "V5-6",
    "Tokens count as chars_per_token characters and the smaller budget applies",
    needs=SEEDED,
)
def tokens_and_chars(ctx: Ctx) -> None:
    need_budget(ctx)
    cpt = per_token(ctx)

    def first(**extra: int) -> str:
        return texts(ask(ctx, **extra)[1])[0]

    expect(first(max_evidence_tokens=20) == first(max_evidence_chars=20 * cpt), "tokens_not_scaled")
    alone = first(max_evidence_chars=10 * cpt)
    for extra in (
        {"max_evidence_tokens": 10, "max_evidence_chars": 1000 * cpt},
        {"max_evidence_tokens": 1000, "max_evidence_chars": 10 * cpt},
    ):
        expect(first(**extra) == alone, "smaller_budget_not_applied")


@case("V5-7", "An invalid budget is 422 invalid with its field name")
def invalid_budget(ctx: Ctx) -> None:
    need_budget(ctx)
    for key in KEYS:
        for bad in (0, -1, 1.5, "10", True, None):
            refused(ctx.ground(SEED_QUERY, [SEED_LABEL], **{key: bad}), 422, "invalid", key)
        expect_status(ctx.ground(SEED_QUERY, [SEED_LABEL], **{key: B}), 200, f"{key}_valid")


@case("V5-8", "The budget is the total of all items and a left out item is noted", needs=BOTH)
def total_budget(ctx: Ctx) -> None:
    need_budget(ctx)
    # a second answer with a matching sentence of about 310 characters: no room beside the seed
    sentence = SEED_PARAGRAPH[:-1] + ", " + "and so on " * 25 + "and on."
    store(
        ctx, ctx.doc("V5-8", text=body_text("Probe fee copy", f"{sentence}\n\n{filler('v58', 2)}"))
    )
    plain = ask(ctx)[1]
    if len(plain) < 2:
        skip("n/a: the question cites one document")
    body, items = ask(ctx, max_evidence_chars=B)
    exceeds = items[0].get("exceeds_budget") is True
    expect(sum(map(len, texts(items))) <= B or exceeds, "total_over_budget")
    expect(len(items) == 1 or not exceeds, "later_items_returned")
    notes = body.get("notes")
    expect(
        len(items) == len(plain) or (isinstance(notes, list) and "truncated" in notes), "no_note"
    )


@case("V5-9", "A cut text is a contiguous piece of the document and holds the answer", needs=INGEST)
def cut_text_is_a_substring(ctx: Ctx) -> None:
    need_budget(ctx)
    terms = words(ctx, "v59")
    paragraphs = [filler(str(n), 4) for n in range(6)] + [f"The {terms} rule says the fee is {G}."]
    spec = ctx.doc("V5-9", text=body_text("Probe note", "\n\n".join(paragraphs)))
    if len(spec.text) > int(ctx.limits.get("max_document_bytes") or 0):
        skip("n/a: limits.max_document_bytes is too small for the document")
    store(ctx, spec)
    for item in ask(ctx, rule_question(terms), max_evidence_chars=B)[1]:
        text = str(item.get("text"))
        expect(" ".join(text.split()) in " ".join(spec.text.split()), "text_not_a_substring")
        expect(G in text, "answer_missing")
        sized(item)
        expect(item.get("evidence_truncated") is True, "evidence_truncated_wrong")


@case("V5-10", "sha256 is of the returned text and the ids do not change", needs=SEEDED)
def sha_of_the_text(ctx: Ctx) -> None:
    need_budget(ctx)
    firsts = [
        ask(ctx, **extra)[1][0]
        for extra in ({}, {"max_evidence_chars": B}, {"max_evidence_chars": 1})
    ]
    for item in firsts:
        expect(item.get("sha256") == content_sha256(str(item.get("text"))), "sha256_not_of_text")
    for key in ("id", "document_id"):
        expect(len({e.get(key) for e in firsts}) == 1, f"{key}_changed")


@case("V5-11", "The budget changes neither the status nor the cited document", needs=SEEDED)
def budget_does_not_change_the_answer(ctx: Ctx) -> None:
    need_budget(ctx)
    plain = ask(ctx)[1][0].get("document_id")
    for size in (B, 1):
        body = ctx.ground(SEED_QUERY, [SEED_LABEL], max_evidence_chars=size).obj()
        expect(body.get("status") == "found", "status_changed")
        expect(body["evidence"][0].get("document_id") == plain, "document_changed")


@case("V5-12", "Each edition is sized on its own text and keeps its links", needs=INGEST)
def editions_are_sized(ctx: Ctx) -> None:
    need_budget(ctx)
    need_retain(ctx)
    terms = words(ctx, "v512")

    def make(name: str, date: str, **more: Any) -> DocSpec:
        text = body_text("Probe note", f"{filler(name, 2)}\n\nThe {terms} rule applies.")
        return ctx.doc("V5-12", name, effective_date=date, text=text, **more)

    a = make("a", A_DATE)
    store(ctx, a)
    b = make("b", B_DATE, supersedes=(a.id,), keep_superseded=True)
    store(ctx, b)
    question = rule_question(terms)
    plain = {e.get("document_id"): e for e in ask(ctx, question, include_superseded=True)[1]}
    if not {a.id, b.id} & plain.keys():
        skip(f"{FOUND_BY_WORDS}: {a.id} {b.id}")
    items = ask(ctx, question, include_superseded=True, max_evidence_chars=B)[1]
    expect(sum(map(len, texts(items))) <= B, "total_over_budget")
    own = {a.id: " ".join(a.text.split()), b.id: " ".join(b.text.split())}
    for item in items:
        ident = item.get("document_id")
        expect(
            ident in own and " ".join(str(item.get("text")).split()) in own[ident],
            "text_not_of_the_edition",
        )
        expect(item.get("sha256") == content_sha256(str(item.get("text"))), "sha256_not_of_text")
        for key in ("superseded_by", "valid_until"):
            expect(ident not in plain or item.get(key) == plain[ident].get(key), f"{key}_changed")


@case("V5-13", "A provider with no evidence_budget ignores or refuses the field")
def unsupported_budget(ctx: Ctx) -> None:
    if ctx.supports.get("evidence_budget") is True:
        skip("n/a: evidence_budget is supported")
    reply = ctx.ground(SEED_QUERY, [SEED_LABEL], max_evidence_chars=B)
    if reply.status == 422:
        refused(reply, 422, "unsupported_field", "max_evidence_chars")
    else:
        expect_status(reply, 200, "ground")
