"""The conformance fixtures are well formed and their evidence holds the expected strings."""

import json
from pathlib import Path

from citelab.suites.quality import contains_all

DIR = Path(__file__).parent.parent / "conformance"


def test_every_fixture_evidence_holds_its_expected_strings():
    doc = json.loads((DIR / "evidence-figures.json").read_text(encoding="utf-8"))
    schema = json.loads((DIR / "evidence-figures.schema.json").read_text(encoding="utf-8"))
    assert doc["format"] == schema["properties"]["format"]["const"]
    required = set(schema["properties"]["fixtures"]["items"]["required"])
    ids = [f["id"] for f in doc["fixtures"]]
    assert len(ids) == len(set(ids))
    for f in doc["fixtures"]:
        assert required <= set(f), f["id"]
        assert contains_all(f["evidence_text"], f["expect"]), f["id"]
