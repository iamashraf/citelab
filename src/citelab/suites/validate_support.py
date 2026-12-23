"""Texts and small helpers for the I5 and I6 cases."""

from citelab.clients import Reply
from citelab.scratch import ScratchError, list_documents
from citelab.suites.base import expect, expect_status, fail
from citelab.suites.context import Ctx

GOOD_TEXT = "# Probe note\n\nA short paragraph.\n"
BAD_ID = "CITELAB-BAD"
MIB = 1 << 20

# one entry per I5 rule about the text, each broken in exactly one way
TEXT_DEFECTS = {
    "no_title": "A paragraph with no title line.\n",
    "no_blank_line": "# Probe note\nThe paragraph follows the title at once.\n",
    "front_matter": "---\ntitle: Probe note\n---\n" + GOOD_TEXT,
    "related_marker": GOOD_TEXT + "\n# Related\n\nOther notes.\n",
    "cr": GOOD_TEXT.replace("\n", "\r\n"),
    "bom": chr(0xFEFF) + GOOD_TEXT,
    "surrogate": "# Probe note\n\nA paragraph with a lone " + chr(0xD800) + " mark.\n",
}


def sized_text(size: int) -> str:
    """A valid text of exactly size UTF-8 bytes (size >= 20). One two-byte character is in it, so a
    limit counted in characters would let the one-byte-over text through."""
    head, tail = "# Probe note\n\n", "\n"
    return head + chr(0xE9) + "a" * (size - len(head) - len(tail) - 2) + tail


def expect_refused(reply: Reply, status: int, field: str, what: str) -> None:
    expect_status(reply, status, what)
    expect(reply.field == field, f"{what}: wrong field")


def expect_not_stored(ctx: Ctx, ident: str, what: str) -> None:
    expect(ctx.get(ident).status in (400, 404, 422), f"{what}: stored")


def live_count(ctx: Ctx) -> int:
    try:
        records = list_documents(ctx.clients.ingest)
    except ScratchError:
        fail("list_unavailable")
    return sum(1 for r in records if r.get("state") != "withdrawn")
