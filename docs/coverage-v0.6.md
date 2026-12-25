# Coverage: contract v0.6

`--suite contract-v0.6` holds 10 cases, V6-1 to V6-10 of `contract/v0.6/CASES.md`. It runs on contract 0.6 or later. V6-3 to V6-5 skip unless `supports.shed` is true (V6-4 needs `limits.queue_max` 0, V6-5 needs 1 or more). V6-6 and V6-7 skip unless `supports.timings` is true. Each of V6-1 to V6-8 fails against a broken FakeProvider in `contract_v06` mode (`tests/suites/checks_v06.py`). `baselines/fake-v06.json` is the exact gate for the good fake.

| Case | What it does | Notes |
|---|---|---|
| V6-2, V6-8 | Deadline kept, abandoned request frees its slot | Skip when every reply was quick or the first request ended before the 300 ms close: the provider showed no model time. The fake shows it with `service_delay_s`. V6-8 retries a 429 for 1000 ms after the close. |
| V6-6 | Cache hit, miss and bypass | Asks a question with the run id in it, so the first reply is a miss. |
| V6-9 | Purge | Always skips with "no purge identity". |
| V6-10 | Host reads 429 and 503 as defer | host case, not run |
