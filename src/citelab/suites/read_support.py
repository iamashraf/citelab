"""Helpers the read-side cases share: a nonsense query, a checked reply, documents that clean up."""

import secrets
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from citelab.clients import Reply
from citelab.documents import DocSpec
from citelab.hostkit.results import ProviderUnavailable, Result
from citelab.hostkit.wire import parse_response
from citelab.suites.base import expect, expect_status, fail
from citelab.suites.context import SEED_LABEL, SEED_QUERY, Ctx

LABELS = [SEED_LABEL]


def nonsense_query() -> str:
    """Random words no document holds, so a provider has nothing to find."""
    return " ".join(secrets.token_hex(4) for _ in range(4))


def parsed(reply: Reply, what: str = "ground") -> Result:
    """The reply as a checked GroundResponse. Fails with a code that names the broken part."""
    expect_status(reply, 200, what)
    try:
        return parse_response(reply.body, set(LABELS), False)
    except ProviderUnavailable as err:
        fail(f"{what}_{err.reason}")


def ask(ctx: Ctx, query: str, **extra: Any) -> Result:
    return parsed(ctx.ground(query, LABELS, **extra))


def ask_seed(ctx: Ctx) -> Result:
    return ask(ctx, SEED_QUERY)


@contextmanager
def indexed(ctx: Ctx, specs: Sequence[DocSpec]) -> Iterator[None]:
    """Write the documents, wait until they are searchable, and remove them on the way out."""
    try:
        for spec in specs:
            reply = ctx.put(spec)
            expect(reply.status in (200, 202), f"put_{reply.failure or reply.status}")
            expect(ctx.await_state(spec.id).obj().get("state") == "indexed", "not_indexed")
        yield
    finally:
        for spec in specs:
            ctx.delete(spec.id, "unrouted")
