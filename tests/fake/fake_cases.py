"""A defect case: one scenario run with the defect off and on, and what each run shows."""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fake.fake_client import Resp
from fake.fake_docs import doc, put


@dataclass(frozen=True)
class Case:
    run: Callable[[Any], object]  # takes the Env, returns what the defect changes
    good: object  # what run returns on a conformant fake
    bad: object  # what run returns with the defect on
    opts: dict[str, Any] = field(default_factory=dict)


def check(make_env: Callable[..., Any], tmp_path: Path, name: str, case: Case) -> None:
    off = case.run(make_env(log_path=tmp_path / "off.log", **case.opts))
    on = case.run(make_env(log_path=tmp_path / "on.log", defects=[name], **case.opts))
    assert off == case.good, f"{name} off: {off!r}"
    assert on == case.bad, f"{name} on: {on!r}"


def seed(e: Any, n: int = 1, **kw: Any) -> None:
    for i in range(n):
        assert put(e.write, doc(f"doc-{i}", **kw)).status == 200


def is_json(r: Resp) -> bool:
    try:
        json.loads(r.raw)
    except ValueError:
        return False
    return True


def flood(call: Callable[[], Resp], n: int) -> list[Resp]:
    """n calls started together."""
    out: list[Resp] = []
    gate = threading.Barrier(n)

    def one() -> None:
        gate.wait()
        out.append(call())

    threads = [threading.Thread(target=one) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out
