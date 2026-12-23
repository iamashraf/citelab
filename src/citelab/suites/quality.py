"""Quality: one case per question, graded by gold strings and never by a judge model.

The question set ships in data/quality. A case sends POST /v1/ground with labels [public] and
returns a fixed word: correct, refused (a pass) or declined, wrong, answered_anyway, error (a
fail). The record keeps the question id, its kind (the rule) and the word, never the text.
A found reply also gets a confidence word (confident, flagged, unconfirmed) from low_confidence.
The case time is the latency; compare turns cases into counts, rates, p50 and p95.
"""

import re
from collections.abc import Callable

from citelab.clients import Reply
from citelab.dataset import ANSWERABLE_KINDS, load_jsonl
from citelab.suites.base import STATUSES, case, fail, known
from citelab.suites.context import Ctx

LABELS = ["public"]
PASSES = ("correct", "refused")


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[*`]", "", text).casefold().split())


def contains_all(answer: str, needles: list[str]) -> bool:
    """citetrail's rule: every gold string is in the text, case folded, spaces squeezed. A gold
    string that starts or ends with a digit does not match inside a longer number."""

    def found(item: str) -> bool:
        item = _norm(item)
        before = r"(?<!\d)(?<!\d[.,])" if item[:1].isdigit() else ""
        after = r"(?![.,]?\d)" if item[-1:].isdigit() else ""
        return re.search(before + re.escape(item) + after, _norm(answer)) is not None

    return all(found(n) for n in needles)


def grade(answerable: bool, needles: list[str], reply: Reply) -> str:
    """A transient none (degraded or deadline), a non-200 or a reply outside the contract is an
    error, never a refusal. A degraded found reply (rerank skipped, S8) is graded like any other.
    Evidence the public caller may not read is leaked."""
    body = reply.obj()
    status = known(body.get("status"), STATUSES)
    if reply.status != 200 or status == "other":
        return "error"
    if status == "none":
        if body.get("degraded") is True or body.get("reason") in (None, "", "deadline"):
            return "error"  # a none needs a stated reason, and a deadline is not a refusal
        return "declined" if answerable else "refused"
    items = body.get("evidence")
    items = [e for e in items if isinstance(e, dict)] if isinstance(items, list) else []
    if any(not isinstance(e.get("labels"), list) for e in items):
        return "error"
    if any(not set(e["labels"]) <= set(LABELS) for e in items):
        return "leaked"
    if not answerable:
        return "answered_anyway"
    texts = [e["text"] for e in items if isinstance(e.get("text"), str)]
    return "correct" if contains_all(" ".join(texts), needles) else "wrong"


def confidence(body: dict, gated: bool) -> str:
    """S12 for a found reply: flagged (low_confidence true), confident (exactly false, and on a
    gated provider not degraded) or unconfirmed. Absent or not a boolean is never read as false."""
    low = body.get("low_confidence")
    if low is True:
        return "flagged"
    if low is False and not (gated and body.get("degraded") is True):
        return "confident"
    return "unconfirmed"


def _case_for(question: dict) -> Callable[[Ctx], str | None]:
    answerable = question["kind"] in ANSWERABLE_KINDS

    def run(ctx: Ctx) -> str | None:
        reply = ctx.ground(question["question"], LABELS)
        word = grade(answerable, question["must_contain"], reply)
        if reply.obj().get("status") == "found" and reply.obj().get("degraded") is True:
            ctx.cache["degraded_found"] = ctx.cache.get("degraded_found", 0) + 1
        if word in ("correct", "wrong", "answered_anyway"):
            ctx.cache["confidence"] = confidence(
                reply.obj(), ctx.supports.get("score_gated") is True
            )
        if word not in PASSES:
            fail(word)
        return word

    return run


for _q in load_jsonl("quality/questions.jsonl"):
    case(f"Q-{_q['id']}", f"{_q['kind']} question", rule=_q["kind"])(_case_for(_q))
