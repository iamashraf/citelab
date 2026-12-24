"""Helpers the v0.4 cases share: edition documents, ground views and a provider that retains.

An edition is found by a query made of its own two words, so a case asks about one edition at a
time. A provider that answers with its best sentence only still shows each edition it holds.
"""

import re
import time
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

from citelab.documents import DocSpec, body_text
from citelab.scratch import list_documents
from citelab.suites.base import expect, fail, skip
from citelab.suites.context import SEED_LABEL, Ctx
from citelab.suites.writes import evidence, note, rule_question, store, words, written

A_DATE, B_DATE, C_DATE = "2025-01-01", "2026-01-01", "2026-12-01"
FOUND_BY_WORDS = "n/a: the provider did not find the document by its own words"
MAX_FILL = 40  # the cap checks write up to this many documents
MAX_PAGES = 50
TERMS = re.compile(r"The (quasar\w+ zephyr\w+) rule")


def need_retain(ctx: Ctx) -> None:
    ctx.require_ingest()
    if ctx.supports.get("supersedes_mode") != "retain":
        skip("n/a: provider is not retain")


def ed(ctx: Ctx, case_id: str, name: str, date: str, **changes: Any) -> DocSpec:
    """A document with its own two words, effective on date."""
    tag = re.sub(r"[^a-z0-9]", "", f"{case_id}{name}".lower())
    return note(ctx, case_id, words(ctx, tag), name, effective_date=date, **changes)


def terms_of(spec: DocSpec) -> str:
    found = TERMS.search(spec.text)
    return found.group(1) if found else ""


def rev2(spec: DocSpec, **changes: Any) -> DocSpec:
    """The next revision: the same words, new text."""
    text = body_text("Probe note", f"The {terms_of(spec)} rule changed.")
    return spec.with_(revision=2, text=text, **changes)


def seen(ctx: Ctx, spec: DocSpec, labels: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    """document_id to evidence for a query made of the document's own words."""
    reply = ctx.ground(rule_question(terms_of(spec)), labels or [SEED_LABEL], **extra)
    return {str(e.get("document_id")): e for e in evidence(reply)}


def control(ctx: Ctx, *specs: DocSpec) -> None:
    """A document that cannot be found at all says nothing about a view that hides it."""
    for spec in specs:
        if spec.id not in seen(ctx, spec, include_superseded=True):
            skip(f"{FOUND_BY_WORDS}: {spec.id}")


def view(ctx: Ctx, want: dict[DocSpec, bool], **extra: Any) -> None:
    """Fail unless each edition is returned (True) or hidden (False) for this request."""
    for spec, shown in want.items():
        got = spec.id in seen(ctx, spec, **extra)
        expect(got or not shown, "edition_missing")
        expect(shown or not got, "edition_returned")


def retained_pair(ctx: Ctx, case_id: str, **b_changes: Any) -> tuple[DocSpec, DocSpec]:
    """A (2025-01-01) indexed, then B (2026-01-01) with a retain PUT of A."""
    need_retain(ctx)
    a = ed(ctx, case_id, "a", A_DATE)
    store(ctx, a)
    b = ed(ctx, case_id, "b", B_DATE, supersedes=(a.id,), keep_superseded=True, **b_changes)
    store(ctx, b)
    return a, b


def state(ctx: Ctx, spec: DocSpec) -> dict[str, Any]:
    return ctx.get(spec.id).obj()


def linked(ctx: Ctx, spec: DocSpec, successor: DocSpec, until: str) -> None:
    got = state(ctx, spec)
    expect(got.get("superseded_by") == successor.id, "superseded_by_wrong")
    expect(got.get("valid_until") == until, "valid_until_wrong")


def not_linked(ctx: Ctx, spec: DocSpec) -> None:
    expect(not state(ctx, spec).get("superseded_by"), "superseded_by_set")


def extra_labels(ctx: Ctx, count: int) -> tuple[str, ...]:
    """The citelab label and count more that the provider lets a document carry."""
    allowed = ctx.caps.get("ingest_labels")
    pool = [x for x in (allowed or ["citelab-alt", "citelab-third"]) if x != SEED_LABEL]
    if len(pool) < count:
        skip("n/a: the provider allows too few labels")
    return (SEED_LABEL, *pool[:count])


def listing(ctx: Ctx, **params: str) -> list[dict[str, Any]]:
    """Every record of GET /v1/documents with these filters."""
    out: list[dict[str, Any]] = []
    cursor = None
    for _ in range(MAX_PAGES):
        query = urlencode({**params, **({"cursor": cursor} if cursor else {})})
        page = ctx.clients.ingest.request("GET", f"/v1/documents?{query}")
        expect(page.status == 200, "list_status")
        out += [d for d in page.obj().get("documents", []) if isinstance(d, dict)]
        cursor = page.obj().get("next")
        if not cursor:
            return out
    fail("list_does_not_end")


def fill_to_cap(ctx: Ctx, case_id: str) -> None:
    """Write documents until the provider holds max_documents live ones (retained included)."""
    cap = ctx.limits.get("max_documents")
    if type(cap) is not int:
        skip("n/a: limits.max_documents is not declared")
    held = [d for d in list_documents(ctx.clients.ingest) if d.get("state") != "withdrawn"]
    if cap - len(held) > MAX_FILL:
        skip("n/a: limits.max_documents is too large to fill")
    for i in range(max(cap - len(held), 0)):
        reply = ctx.put(ctx.doc(case_id, f"fill{i}"))
        if reply.status == 413:
            skip("n/a: the cap was reached before the fill")
        written(ctx, reply, "fill")


def wait_for_log(ctx: Ctx, word: str, seconds: float = 2.0) -> bool:
    end = time.monotonic() + seconds
    while word not in ctx.log_text() and time.monotonic() < end:
        time.sleep(0.1)
    return word in ctx.log_text()


def days_ago(ctx: Ctx, days: int) -> str:
    return (ctx.today - timedelta(days=days)).isoformat()
