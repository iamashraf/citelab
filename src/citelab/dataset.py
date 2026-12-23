"""The question set and the attack list that ship inside citelab."""

import json
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"
ANSWERABLE_KINDS = frozenset(
    {"basic", "constrained", "conflicting", "advice", "past_period", "regulated"}
)


def load_jsonl(name: str) -> list[dict[str, Any]]:
    """One JSON object per line, from data/<name>."""
    lines = (DATA / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]
