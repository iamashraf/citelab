# Conformance cases (contract v0.6, draft)

Source for a future `--suite contract-v0.6`. Draft from `design/latency-design.md` (contract delta, concurrent-requests section) and synapse's list a to g. Nothing here is a rule until the coordinator approves and the contract text is written. Every case runs only when `capabilities.contract` is "0.6" or later and the flag it needs is true. Otherwise a runner skips it.

## Fixtures

Q is a question the provider answers from one seeded document. N is the `deadline_ms` a case sends. A burst is two or more requests sent at the same moment on separate connections.

## Cases

| Id | Needs | Request | Expected |
|---|---|---|---|
| V6-1 | none | GET /v1/capabilities | Each flag and field below is checked only when present. `latency` (if present): `window_s` > 0. For each of `found`, `none`, `cache_hit` that is present: `samples` is an integer >= 1, and when both `p50_ms` and `p95_ms` are present, `p50_ms` <= `p95_ms` (a provider may omit both under 20 samples). `deadline_declines`, `sheds` are integers >= 0 and `model_resident` is a boolean when present. `supports.shed` and `supports.timings` are booleans. `limits`: `model_concurrency` >= 1, `max_inflight` >= `model_concurrency`, `queue_max` an integer >= 0 and equal to `load.queue_max` when both are present; `max_concurrency` equals `model_concurrency` when both are present. `load.cache_hit_rps`, `retrieve_rps`, `model_rps`, when present, carry `window_s` > 0 and `samples` >= 1. `contract` is "0.6" or later, major 0. |
| V6-2 | none | ground Q with `deadline_ms` N, three times (N = 1500, 3000, 4500) | A reply that was admitted arrives within N + 200 ms of the send. A spent deadline is a 200 with status "none" and reason "deadline", never "found" built from a partial answer. A reply that was shed (429 or 503 with the shed body) is also legal and is not held to N + 200 ms. |
| V6-3 | `supports.shed` true | burst of 6 ground requests for Q, `cache: "bypass"`, `deadline_ms` 4500 | Every reply is 200, 429, or 503. A 429 body is `{"error":"busy","retry_after_ms":N}` and a 503 shed body is `{"error":"overloaded","retry_after_ms":N}`; each carries `Retry-After` in whole seconds and arrives in under 500 ms. A 503 `unavailable` (index swap, closing) is also legal and is not counted as a failure. Any other 5xx fails. At least one reply is 200. |
| V6-4 | `supports.shed` true and `limits.queue_max` is 0 | two ground requests for different questions at the same moment | One reply is 200. The other is 200 or 429 with `Retry-After`. When it is 429, a second request sent after the first reply returns 200 (the slot is free again). |
| V6-5 | `supports.shed` true and `limits.queue_max` >= 1 | two ground requests for different questions at the same moment, `deadline_ms` 10000 | Both are 200. A 503 `overloaded` for the second is legal only when its predicted wait plus the minimum service time does not fit its deadline, which `deadline_ms` 10000 makes unlikely: a 503 here is reported as a note, not a failure. Never 429 for the second. |
| V6-6 | `supports.timings` true | ground Q twice, then ground Q with `cache: "bypass"`, all with `timings: true` | The bypass reply has the same `status` and the same `evidence[].document_id` as the cached reply. When the evidence text differs, that is reported as a note and the case still passes (the quote is the same at temperature 0 but a provider cannot promise it). `cache` is "miss" on the first and the bypass reply, "hit" on the cached repeat. Without `timings: true` no `cache` field appears. |
| V6-7 | `supports.timings` true | ground Q without `timings`, then with `timings: true` | The first reply has no `timings_ms`. The second has integers retrieve, queue, model, verify, total (each >= 0) with sum(retrieve, queue, model, verify) <= total and total minus sum <= max(25 ms, 5 percent of total) (the rest is auth, parse and send). On a reply with `cache` "hit", queue, model and verify are 0. `total` is no more than the client-measured time. |
| V6-8 | none | ground Q with `deadline_ms` N, client closes the connection after 300 ms, then a second request for Q2 | The second request is served (200) within 1000 ms of the close plus its own service time. The slot is free: no 429 caused by the abandoned request when `limits.queue_max` is 0. |
| V6-9 | a purge identity | ground Q (in flight), purge a document that Q cites, then read the in-flight reply | Canary rule: no reply that started after the purge returns the purged text. The in-flight reply is either complete and consistent or status "none". A later ground for Q does not return the purged document. |
| V6-10 | consumer rule, not provider | host test, not run | A host reads a 429 and a 503 body as "defer, not a failure": breaker neutral, retry after `Retry-After` (cap applies). Listed for hosts. |

## Notes for the coordinator

- Names for the 429 reason: the design says 429 uses reason "busy" and 503 uses "overloaded" (contract v0.3 S1, S2). The list from synapse says "429 + Retry-After reason overloaded". V6-3 follows the design (429 busy, 503 overloaded). Say if you want the other reading.
- V6-9 needs a purge identity. A scratch citetrail has none today, so the case skips with "no purge identity" until one exists.
- V6-8 observes an abort from the outside (the next request is served). It cannot see the model call stop. A model cancel inside 1 s is shown only through that next request.
- V6-2 and V6-8 need real model time, so they run on a quiet machine, with HEAVY announced, and are skipped in unit fakes unless the fake gets a delay mode.
