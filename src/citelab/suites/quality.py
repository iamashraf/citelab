"""Quality: one case per question, graded by gold strings and never by a judge model.

The question set ships in data/quality. A case sends POST /v1/ground with labels [public] and
returns a fixed word: correct, refused (a pass) or declined, wrong, answered_anyway, error (a
fail). The record keeps the question id, its kind (the rule) and the word, never the text.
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
    """A transient none (degraded or deadline) or a non-200 is an error, never a refusal."""
    body = reply.obj()
    status = known(body.get("status"), STATUSES)
    if reply.status != 200 or status == "other" or body.get("degraded") is True:
        return "error"
    if status == "none":
        if body.get("reason") == "deadline":
            return "error"
        return "declined" if answerable else "refused"
    if not answerable:
        return "answered_anyway"
    items = body.get("evidence")
    items = items if isinstance(items, list) else []
    texts = [e["text"] for e in items if isinstance(e, dict) and isinstance(e.get("text"), str)]
    return "correct" if contains_all(" ".join(texts), needles) else "wrong"


def _case_for(question: dict) -> Callable[[Ctx], str | None]:
    answerable = question["kind"] in ANSWERABLE_KINDS

    def run(ctx: Ctx) -> str | None:
        word = grade(answerable, question["must_contain"], ctx.ground(question["question"], LABELS))
        if word not in PASSES:
            fail(word)
        return word

    return run


for _q in load_jsonl("quality/questions.jsonl"):
    case(f"Q-{_q['id']}", f"{_q['kind']} question", rule=_q["kind"])(_case_for(_q))
