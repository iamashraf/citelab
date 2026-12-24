"""Small helpers the document write cases share. Reasons are fixed words, codes and numbers."""

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from citelab.clients import Reply
from citelab.documents import DocSpec, body_text
from citelab.suites.base import expect, expect_status, fail, skip
from citelab.suites.context import Ctx

OTHER_TEXT = body_text("Probe note", "Another paragraph for the same document.")


def written(ctx: Ctx, reply: Reply, what: str) -> None:
    """Fail unless a PUT was accepted: 200, or 202 as well when the provider is asynchronous."""
    accepted = (200, 202) if ctx.supports.get("ingest_async") is True else (200,)
    got = reply.failure or reply.status
    expect(got in accepted, f"{what}: expected {'/'.join(map(str, accepted))}, got {got}")


def put_withdrawn(ctx: Ctx, spec: DocSpec) -> Reply:
    """PUT a withdrawn id. A provider that wrongly accepts it would leave a live document that the
    journal no longer cleans, so it is removed here."""
    reply = ctx.put(spec)
    if reply.status in (200, 202):
        ctx.delete(spec.id, "unrouted")
    return reply


def store(ctx: Ctx, spec: DocSpec, what: str = "put") -> Reply:
    """PUT the document and wait until it is indexed. Returns the reply that shows it indexed."""
    written(ctx, ctx.put(spec), what)
    reply = ctx.await_state(spec.id)
    expect(reply.obj().get("state") == "indexed", f"{what}: not_indexed")
    return reply


def updated_at(reply: Reply) -> datetime:
    """The updated_at of a document state, on the provider's clock. Skips when it has none, so
    that no case needs the client clock to agree with the provider's."""
    raw = reply.obj().get("updated_at")
    if raw is None:
        skip("n/a: the document state has no updated_at")
    try:
        moment = datetime.fromisoformat(raw)
    except TypeError, ValueError:
        fail("updated_at_unreadable")
    expect(moment.tzinfo is not None, "updated_at_unreadable")
    return moment.astimezone(UTC)


RETRY_S = 0.35


def stored_at(ctx: Ctx, make: Callable[[int], DocSpec], tries: int = 3) -> tuple[DocSpec, datetime]:
    """Store make(n) and return it with its updated_at. A time with no fraction says nothing about
    the precision of the stamp, so up to tries documents are stored until one has a fraction. The
    tries are RETRY_S apart, so they sample three phases of the second: a tick of 0.65 s or less
    cannot give a stamp with no fraction every time."""
    for n in range(tries):
        if n:
            time.sleep(RETRY_S)
        spec = make(n)
        moment = updated_at(store(ctx, spec))
        if moment.microsecond:
            break
    return spec, moment


def since_at(moment: datetime) -> str:
    """The filter that must list a record stamped at moment. A stamp with no fraction is a
    provider that stores whole seconds: it must floor a filter half a second later and still
    list the record, which a provider comparing the filter exactly does not."""
    return iso(moment if moment.microsecond else moment + timedelta(milliseconds=500))


def iso(moment: datetime) -> str:
    """A moment as an updated_since value."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def version(ctx: Ctx) -> str:
    """The index_version of capabilities."""
    found = ctx.capabilities().obj().get("index_version")
    expect(isinstance(found, str), "index_version_missing")
    return str(found)


def refused(reply: Reply, status: int, code: str | None = None, field: str | None = None) -> None:
    """Fail unless the reply is this status and, when given, this error code or field."""
    expect_status(reply, status, "refusal")
    expect(code is None or reply.error == code, f"error_not_{code}")
    expect(field is None or reply.field == field, f"field_not_{field}")


def evidence(reply: Reply) -> list[dict[str, Any]]:
    """The evidence objects of a 200 ground reply."""
    expect_status(reply, 200, "ground")
    items = reply.obj().get("evidence")
    return [e for e in items if isinstance(e, dict)] if isinstance(items, list) else []


def words(ctx: Ctx, tag: str) -> str:
    """Two words found in no other document, so a query made of them finds only its document."""
    return f"quasar{tag}{ctx.run_id} zephyr{tag}{ctx.run_id}"


def rule_question(terms: str) -> str:
    """A grounded provider declines a bare keyword string, so a probe asks about the rule."""
    return f"What does the {terms} rule say?"


def note(ctx: Ctx, case_id: str, terms: str, suffix: str = "", **changes: Any) -> DocSpec:
    """A valid document whose paragraph holds the terms."""
    text = body_text("Probe note", f"The {terms} rule applies.")
    return ctx.doc(case_id, suffix, text=text, **changes)
