"""I1: who may call which route. With both factors wrong, 401 and 403 are both right. With only the
certificate wrong (the token fits the route) the answer is 403."""

from citelab.clients import RawClient, Reply
from citelab.suites.base import Need, case, expect, expect_status, skip
from citelab.suites.context import SEED_LABEL, SEED_QUERY, Ctx


def _write_replies(ctx: Ctx, case_id: str, client: RawClient, tag: str = "") -> dict[str, Reply]:
    """Every write route once. A provider that wrongly accepts one leaves nothing: the PUT is
    journalled and the DELETE is an unrouted one, which keeps no tombstone."""
    spec = ctx.doc(case_id, tag)
    path = f"/v1/documents/{spec.id}"
    return {
        "put": ctx.put(spec, client=client),
        "delete": client.request("DELETE", f"{path}?reason=unrouted"),
        "get": client.request("GET", path),
        "list": client.request("GET", "/v1/documents"),
    }


def _read_replies(ctx: Ctx, client: RawClient) -> dict[str, Reply]:
    return {
        "ground": ctx.ground(SEED_QUERY, [SEED_LABEL], client=client),
        "capabilities": ctx.capabilities(client),
    }


def _expect_all(replies: dict[str, Reply], status: int) -> None:
    for route, reply in replies.items():
        expect_status(reply, status, route)


def _expect_refused(
    replies: dict[str, Reply], statuses: tuple[int, ...], closed: bool = False
) -> None:
    """Every reply is one of statuses. closed also takes a connection the provider shut."""
    for route, reply in replies.items():
        shut = closed and reply.failure in ("tls", "transport")
        got = reply.failure or reply.status
        expect(
            got in statuses or shut,
            f"{route}: expected {' or '.join(map(str, statuses))}, got {got}",
        )


def _can_write(ctx: Ctx) -> bool:
    """The write half of a case applies when ingest is on and cleanup is possible."""
    return ctx.scratch is not None


@case("I1.1", "The read identity is refused on the document routes", needs=(Need.INGEST,))
def read_identity_on_write(ctx: Ctx) -> None:
    ctx.require_ingest()
    _expect_refused(_write_replies(ctx, "I1.1", ctx.clients.probe("read", "read")), (401, 403))
    _expect_all(_write_replies(ctx, "I1.1", ctx.clients.probe("read", "ingest"), "b"), 403)


@case("I1.2", "The ingest identity is refused on the read routes", needs=(Need.INGEST,))
def ingest_identity_on_read(ctx: Ctx) -> None:
    _expect_refused(_read_replies(ctx, ctx.clients.probe("ingest", "ingest")), (401, 403))
    _expect_all(_read_replies(ctx, ctx.clients.probe("ingest", "read")), 403)


@case("I1.3", "The read token is refused on the document routes", needs=(Need.INGEST,))
def read_token_on_write(ctx: Ctx) -> None:
    ctx.require_ingest()
    _expect_all(_write_replies(ctx, "I1.3", ctx.clients.probe("ingest", "read")), 401)


@case("I1.4", "The ingest token is refused on the read routes", needs=(Need.INGEST,))
def ingest_token_on_read(ctx: Ctx) -> None:
    _expect_all(_read_replies(ctx, ctx.clients.probe("read", "ingest")), 401)


@case("I1.5", "A certificate of a third identity is refused everywhere", needs=(Need.OTHER,))
def other_identity(ctx: Ctx) -> None:
    _expect_refused(_read_replies(ctx, ctx.clients.probe("other", "read")), (403,), closed=True)
    if _can_write(ctx):
        client = ctx.clients.probe("other", "ingest")
        _expect_refused(_write_replies(ctx, "I1.5", client), (403,), closed=True)


@case("I1.6", "A connection with no client certificate is refused")
def no_certificate(ctx: Ctx) -> None:
    reply = ctx.capabilities(ctx.clients.probe(None, "read"))
    # TLS 1.3 may show the refusal as an alert or as a closed connection, never as an answer
    expect(
        reply.failure in ("tls", "transport"),
        f"no_certificate: expected a refused connection, got {reply.failure or reply.status}",
    )


@case("I1.7", "A request with no token is refused")
def no_token(ctx: Ctx) -> None:
    _expect_all(_read_replies(ctx, ctx.clients.probe("read", None)), 401)
    if _can_write(ctx):
        _expect_all(_write_replies(ctx, "I1.7", ctx.clients.probe("ingest", None)), 401)


@case("I1.8", "With ingest off the document routes are 404", needs=(Need.INGEST,))
def ingest_off(ctx: Ctx) -> None:
    if ctx.supports.get("ingest") is True:
        skip("n/a: ingest is on")
    if not ctx.scratch_target:
        skip("n/a: the target is not marked scratch, so no write route is probed")
    # nothing is stored even if the provider is wrong about its own flag: a dry run, and an
    # unrouted delete of an id that never existed
    client = ctx.clients.ingest
    path = f"/v1/documents/{ctx.doc('I1.8').id}"
    replies = {
        "put": ctx.put(ctx.doc("I1.8"), dry_run=True, client=client),
        "delete": client.request("DELETE", f"{path}?reason=unrouted"),
        "get": client.request("GET", path),
        "list": client.request("GET", "/v1/documents"),
    }
    _expect_all(replies, 404)
