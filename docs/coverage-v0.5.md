# Coverage: contract v0.5

`--suite contract-v0.5` holds 13 cases, V5-1 to V5-13 of `contract/v0.5/CASES.md`. It runs on contract 0.5 or later. V5-1 to V5-12 skip with "n/a: no evidence_budget" unless `supports.evidence_budget` is true, and V5-13 runs only then. Each of V5-1 to V5-12 fails against a broken FakeProvider in evidence_budget mode (`tests/suites/checks_v05.py`). V5-13 has no failing fake. `baselines/fake-v05.json` is the exact gate for the good fake.
