# Coverage: contract v0.3

The suite holds 75 cases for contract v0.3, one or more per provider-side row of `contract/v0.3/CASES.md`. Run `uv run citelab run --config target.toml --suite contract` to list them with their outcome. Each case is shown to fail against a deliberately broken FakeProvider (`tests/suites/checks_*.py`), and `tests/test_traceability.py` checks that every rule has a case.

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
| I8 | updated_since boundary | A future time (I8.4), a filter equal to a record's updated_at (I8.7, E-35), equal filters giving equal lists for the records the case wrote (I8.7b) and a record 1.2 s older than the filter (I8.7c) are checked. The exact boundary is not. A provider may floor the filter by at most 1000 ms, never up. I8.7c reads that as: a floor of 1.2 s or more lists the record, so a floor of 1.5 s fails and a floor of 1000 ms passes. A floor between 1 s and 1.2 s is not caught. A 10 s floor on a provider with whole-second stamps is caught only when the second of the stamp, mod 10, is below about 8.8, so about 88% of runs. Making it certain would mean waiting for that phase, which costs up to 10 s a run. |

## Skips on a conformant provider

- S1.2 and S2.2 skip when a burst of calls causes no overload (a fast provider never sheds).
- I1.8 skips when ingest is on.
- I8.7, I8.7b, I8.7c and E-35 skip when the document state has no `updated_at`. The contract makes that field optional, and a case that needs a time cannot take it from the client clock.
- A case that needs the ingest identity, the third certificate or a log file skips with that reason when the target has none.

## Clock and writers

I8.7, I8.7b, I8.7c and E-35 take every filter from the `updated_at` that the provider reports for a record the case just wrote. I8.7c adds 1.2 s to it, after a 1.2 s wait that keeps the filter in the provider's past. No filter comes from the client clock, so a client and a provider whose clocks differ cause no failure. The cases skip when the document state has no `updated_at`.

A time with no fraction says nothing about the precision of the stamp. Up to three records are written, 0.35 s apart, until one has a fraction. The three tries sample three phases of the second, so a provider with a tick of 0.65 s or less cannot show no fraction every time and is not taken for a whole-second one. A provider with whole-second stamps takes three writes and about 0.7 s per case (four writes for I8.7b), and counts them against `limits.max_documents`.

A provider whose stamps all have no fraction stores whole seconds. For it, I8.7, I8.7b and E-35 use a filter half a second after the stamp, and the record must still be listed. A conformant provider floors that filter to the second and lists it. A provider that compares the filter exactly does not. That was the citetrail bug that made E-35 strict. The contract text has no wording on precision yet: this follows the contract note on `updated_since` precision (floor to the second, never up).

I8.7b also checks that the second record's `updated_at` is not before the first, which catches a stamp that goes backwards. Equal stamps pass: two writes can share a millisecond or a second. So a stamp that never moves is not caught.

I8.7b compares only the records it wrote, so a second writer on a shared scratch provider does not fail it.

## updated_since and order defects and the cases they fail

One fault can break the same rule twice, so a defect may fail more than its own case. Each extra case is a real break. `tests/suites/test_defect_overlap.py` runs both full suites per defect and asserts this exact set.

| Defect | Fails (contract) | Fails (contract-v0.4) | Why the extra cases |
|---|---|---|---|
| updated_since_stamp_floored | I8.7, I8.7b | E-35 | The citetrail bug: whole-second `updated_at`, exact filter. A record at the filter plus 0.5 s is not listed. I8.7b and E-35 need the same. |
| updated_since_compare_floored | I8.7, I8.7b | E-35 | Artificial. `updated_at` shows milliseconds but is compared floored. No real provider does this. |
| updated_at_backwards | I8.7b | E-35 | Each write is stamped before the last. I8.7b sees it directly. E-35 loses record A, whose stamp the supersede moves back before the filter. |
| updated_since_rounded_up | I8.7, I8.7b | E-35 | The same, by rounding the filter up. |
| updated_since_floor_3s | I8.7c | none | |
| updated_since_floor_1500ms | I8.7c | none | |
| updated_since_ignored | I8.4, I8.7c | none | Nothing is filtered: the future and the older record are both listed. |
| list_unstable | I8.5, I8.7b | none | A reversed page breaks id order (I8.5) and equal lists (I8.7b). |
| list_unsorted | I8.5 | none | |

The FakeProvider has two modes for these cases. `updated_since_floor` stores whole-second stamps and floors the filter to the second, as a provider with coarse stamps may. `clock_offset_s` shifts the provider clock. `clock_tick_s` stamps on a grid, such as 100 ms. In floored mode the stamp defect changes nothing, because the stamps are already whole seconds. The rounding and compare defects still fail there, because the filter half a second after a stamp has a fraction. All three are tested in the exact mode. The fake shows `updated_at` cut to milliseconds and compares microseconds, so its filter is never above its stamp. A provider that shows a time later than the one it compares fails I8.7, which is right: its stamp is later than the write.

## Open question

The contract does not say whether tombstones count toward limits.max_documents. The runner reports the tombstone count of each run (`scratch.tombstones` in the record). The FakeProvider does not count them.
