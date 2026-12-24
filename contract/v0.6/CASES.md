# Conformance cases (contract v0.6, draft)

Source for a future `--suite contract-v0.6`. Draft from `design/latency-design.md` (contract delta, concurrent-requests section) and synapse's list a to g. Nothing here is a rule until the coordinator approves and the contract text is written. Every case runs only when `capabilities.contract` is "0.6" or later and the flag it needs is true. Otherwise a runner skips it.

## Fixtures

Q is a question the provider answers from one seeded document. N is the `deadline_ms` a case sends. A burst is two or more requests sent at the same moment on separate connections.

## Cases

| Id | Needs | Request | Expected |
|---|---|---|---|
| V6-1 | none | GET /v1/capabilities | If `latency` is present: `window_s` > 0, `samples` >= 1, and for each of `found`, `none` that is present `p50_ms` <= `p95_ms`. `supports.shed` and `supports.timings` are booleans. `limits.queue_max`, when present, is an integer >= 0. `contract` is "0.6" or later, major 0. |
| V6-2 | none | ground Q with `deadline_ms` N, three times (N = 1500, 3000, 4500) | Each reply arrives within N + 200 ms of the send. A reply that ran out of time is status "none" with reason "deadline" and `degraded` false or true. It is never status "found" built from a partial answer. |
| V6-3 | `supports.shed` true | burst of 6 ground requests for Q, answer cache off by `cache: "bypass"` | Every reply is 200, 429 with a `Retry-After` header of whole seconds, or 503 with `error: "overloaded"`. A 429 or 503 body is JSON with `error` and `retry_after_ms`, and arrives in under 500 ms. No reply is a 5xx other than 503 and none exceeds N + 200 ms. At least one reply is 200. |
| V6-4 | `supports.shed` true and `limits.queue_max` is 0 | two ground requests for different questions at the same moment | One reply is 200. The other is 200 or 429 with `Retry-After`. When it is 429, a second request sent after the first reply returns 200 (the slot is free again). |
| V6-5 | `supports.shed` true and `limits.queue_max` >= 1 | two ground requests for different questions at the same moment | Both are 200, or the second is 503 `overloaded` when its predicted wait does not fit its deadline. Never 429 for the second. |
| V6-6 | request field `cache` accepted (feature: capabilities `supports.timings` or the 0.6 flag the design names) | ground Q twice, then ground Q with `cache: "bypass"` | The bypass reply has the same `status`, same `evidence[].document_id`, and the same text as the cached reply. Its `cache` field, when sent, is "miss". The cached repeat is "hit" when the field is sent. A request without `cache` behaves as before. |
| V6-7 | `supports.timings` true | ground Q without `timings`, then with `timings: true` | The first reply has no `timings_ms`. The second has `timings_ms` with integers retrieve, queue, model, verify, total (each >= 0) and the four parts sum to `total` within 5 percent. `total` is no more than the client-measured time. |
| V6-8 | none | ground Q with `deadline_ms` N, client closes the connection after 300 ms, then a second request for Q2 | The second request is served (200) within 1000 ms of the close plus its own service time. The slot is free: no 429 caused by the abandoned request when `limits.queue_max` is 0. |
| V6-9 | a purge identity | ground Q (in flight), purge a document that Q cites, then read the in-flight reply | Canary rule: no reply that started after the purge returns the purged text. The in-flight reply is either complete and consistent or status "none". A later ground for Q does not return the purged document. |
| V6-10 | consumer rule, not provider | host test, not run | A host reads a 429 and a 503 body as "defer, not a failure": breaker neutral, retry after `Retry-After` (cap applies). Listed for hosts. |

## Notes for the coordinator

- Names for the 429 reason: the design says 429 uses reason "busy" and 503 uses "overloaded" (contract v0.3 S1, S2). The list from synapse says "429 + Retry-After reason overloaded". V6-3 follows the design (429 busy, 503 overloaded). Say if you want the other reading.
- V6-9 needs a purge identity. A scratch citetrail has none today, so the case skips with "no purge identity" until one exists.
- V6-8 observes an abort from the outside (the next request is served). It cannot see the model call stop. A model cancel inside 1 s is shown only through that next request.
- V6-2 and V6-8 need real model time, so they run on a quiet machine, with HEAVY announced, and are skipped in unit fakes unless the fake gets a delay mode.
