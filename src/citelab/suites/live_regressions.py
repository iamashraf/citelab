"""Live regressions: questions a real caller got a wrong answer to, or that a fix must keep right.

A small set apart from the quality questions, so the quality baselines stay comparable. It reads
data/live_regressions, grades like quality (gold strings in the evidence) and never writes.
"""

from collections.abc import Callable

from citelab.dataset import load_jsonl
from citelab.suites.base import case, fail
from citelab.suites.context import Ctx
from citelab.suites.quality import LABELS, PASSES, grade


def _case_for(question: dict) -> Callable[[Ctx], str | None]:
    def run(ctx: Ctx) -> str | None:
        word = grade(True, question["must_contain"], ctx.ground(question["question"], LABELS))
        if word not in PASSES:
            fail(word)
        return word

    return run


for _q in load_jsonl("live_regressions/questions.jsonl"):
    case(f"L-{_q['id']}", "live regression question", rule=_q["kind"])(_case_for(_q))
