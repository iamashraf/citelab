# What the contract suite covers

The suite holds 71 cases for contract v0.3, one or more per provider-side row of `contract/v0.3/CASES.md`. Run `uv run citelab run --config target.toml --suite contract` to list them with their outcome. Each case is shown to fail against a deliberately broken FakeProvider (`tests/suites/checks_*.py`), and `tests/test_traceability.py` checks that every rule has a case.

## Rules without a provider-side case

| Rule | Why |
|---|---|
| B2 | CASES.md marks the provider column n/a. It is host behaviour. |

## Sub-checks of a row that are not tested

| Rule | Not tested | Why |
|---|---|---|
| B1, S2, S3, S10 | The host omits fields, clamps, refreshes capabilities, sends traceparent | Host side. Covered by the copied hostkit tests. |
| B3 | Unknown provenance and unknown reason handling | Host side. |
| B3 | Reasons deadline and step_limit | Depend on provider internals. |
| B4 | Same index, same id after a rebuild; paths cards/fees and loans/fees | Needs a provider with files and a rebuild. |
| S8 | degraded is true when rerank is skipped | Cannot be provoked from outside. |
| S9 | Queue time counts in the deadline | Cannot be told apart from service time. |
| I1 | Provider refuses to start with equal tokens or one identity in both lists | Needs a differently configured provider. |
| I2 | The fixed hash of fees-cards-2026 | Covered by `tests/test_documents.py`. Cases compare with the local hash. |
| I3 | Every later ground request after a DELETE | One immediate request is checked. |
| I4 | Exactly one new index_version | index_version is opaque, so only a change is checked. |
| I5 | The exact UTC date boundary | Tomorrow is checked by dry run, two days ahead by refusal. Wrong for a few seconds around midnight UTC. |
| I7 | A provider backend 5xx is retried | Host side. A failed state cannot be forced. |
| I8 | updated_since boundary | Only a future time is checked. |

## Skips on a conformant provider

- S1.2 and S2.2 skip when a burst of calls causes no overload (a fast provider never sheds).
- I1.8 skips when ingest is on.
- A case that needs the ingest identity, the third certificate or a log file skips with that reason when the target has none.

## Open question

The contract does not say whether tombstones count toward limits.max_documents. The runner reports the tombstone count of each run (`scratch.tombstones` in the record). The FakeProvider does not count them.
