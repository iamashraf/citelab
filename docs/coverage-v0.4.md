# Coverage: contract v0.4

`--suite contract-v0.4` holds 66 provider-side cases, one per row of `contract/v0.4/CASES.md` (rev 7, E-01 to E-74, the E-24 and E-25 variants counted apart). It runs only when `capabilities.contract` is "0.4". On any other contract every case skips with "provider not v0.4" and nothing is written. Each case is shown to fail against a deliberately broken FakeProvider in v0.4 mode (`tests/suites/checks_v04.py`). `baselines/fake-v04.json` is the exact gate for the good fake.

## Host cases

These rows test a host library against host fakes. citelab lists them and does not run them.

| Rows | Subject | Status |
|---|---|---|
| E-32, E-33 | Host drops superseded items on a default request. Host cache key. | host case, not run |
| E-42, E-43, E-44 | Host superseded set. Host range filter (E21). Host against a v0.3 provider. | host case, not run |
| E-56, E-57, E-58, E-59, E-60, E-61 | Host reads a 503 overloaded as breaker neutral. Retry-After cap. E21 null, empty and no-range cases. | host case, not run |
| E-70 | Host policy that needs a confirmed found reply (S12). | host case, not run |

## Skips on a conformant provider

| Case | Reason | Why |
|---|---|---|
| E-02 | provider is retain | Runs only on a provider that declares supersedes_mode "tombstone" or none. |
| E-30, E-31, E-37, E-72 | provider is synchronous | Run only when supports.ingest_async is true. |
| E-47, E-55 | no overload provoked | A burst of ground calls must draw a 503. A fast provider with no queue never sheds. |
| E-68 | provider is not score gated | Runs only when supports.score_gated is true. E-69 is the reverse. |
| E-74 | no load published, or provider has an admission queue | Runs only for a provider that publishes load with queue_max 0. |
| E-28, E-48 | max_documents too large to fill | The cap is filled with up to 40 scratch documents. |
| E-38, E-41, E-45, E-64, E-67 | always | They need a seed or folder document, an operator switch, a restart, or folder ids. A run has none of these. |

## Sub-checks of a row that are not tested

| Case | Not tested | Why |
|---|---|---|
| E-20 | retain_target_withdrawn in the log | Checked only when the target file has a log path. |
| E-37 | The failed state of the pending revision | A GET shows one record. The contract sets no commit order, so the case accepts both: revision 1 retained with revision 2 failed, or revision 2 committed first and retained. It checks the link, that the revision settles, and that no revision is mixed with the other's text. |
| E-47 | No 200 none reason deadline for load | From outside, work that ran out of time looks the same. |
| E-64 | Folder or corpus ids | Step 1 of E6 for ids a PUT cannot create has no scratch case. |
| E17 | An id that fails the id pattern | Same reason as E-64. |
