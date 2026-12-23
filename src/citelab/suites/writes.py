"""Small helpers the document write cases share. Reasons are fixed words, codes and numbers."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

from citelab.clients import Reply
from citelab.documents import DocSpec, body_text
from citelab.suites.base import expect, expect_status
from citelab.suites.context import Ctx

OTHER_TEXT = body_text("Probe note", "Another paragraph for the same document.")


def _now() -> datetime:
    return datetime.now(UTC)


def stamp_before_write() -> str:
    """An updated_since value 50 ms before now, taken at 0.1 s to 0.5 s into a whole second so
    that a write of up to 0.4 s ends in the same second. A provider that stores whole seconds
    then holds a time before the stamp, unless it floors the filter as well."""
    fraction = _now().microsecond / 1e6
    if not 0.1 <= fraction <= 0.5:
        time.sleep((0.1 - fraction) % 1.0)
    return (_now() - timedelta(milliseconds=50)).isoformat().replace("+00:00", "Z")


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


def store(ctx: Ctx, spec: DocSpec, what: str = "put") -> None:
    """PUT the document and wait until it is indexed."""
    written(ctx, ctx.put(spec), what)
    expect(ctx.await_state(spec.id).obj().get("state") == "indexed", f"{what}: not_indexed")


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


def note(ctx: Ctx, case_id: str, terms: str, suffix: str = "", **changes: Any) -> DocSpec:
    """A valid document whose paragraph holds the terms."""
    text = body_text("Probe note", f"The {terms} rule applies.")
    return ctx.doc(case_id, suffix, text=text, **changes)
