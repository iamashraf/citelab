# Conformance cases (contract v0.4, rev 7)

Copied from `reports/contract-v0.4-amendment-rev7.md`, section 11. It is the single source for `--suite contract-v0.4`. The E-37 row differs from the copy on purpose: the contract sets no commit order, so the row also accepts revision 2 committing first. Rows marked (host) run against host fakes and are not run by citelab: see docs/coverage-v0.4.md.

## Cases

Fixtures: P = [public], V = [verified]. A has effective_date 2025-01-01, B 2026-01-01, C 2026-12-01 (all in the past). T = today (UTC), T+1 = tomorrow. "Retain PUT" sends keep_superseded true. "Default" = no as_of, include_superseded false. Cases marked async apply only when supports.ingest_async is true; a runner skips them for synchronous providers (citetrail, citemind).

| Id | Setup | Request | Expected |
|---|---|---|---|
| E-01 | retain provider; PUT A | PUT B supersedes [A], no keep_superseded | 200. A withdrawn. PUT A: 409 withdrawn |
| E-02 | v0.4 tombstone provider (a v0.3 provider ignores the field; E-44 covers the host) | PUT B supersedes [A], keep_superseded true | 422 unsupported_field, field keep_superseded |
| E-03 | PUT A | retain PUT B supersedes [A] | 200. A indexed, superseded_by B, valid_until 2026-01-01, revision and record_sha256 unchanged, superseded_index_version = B.applied_index_version |
| E-04 | E-03 | default ground for A's text | No item with document_id A or superseded_by set |
| E-05 | E-03 | include_superseded | A with superseded_by B, valid_until 2026-01-01; B with both null |
| E-06 | E-03 | as_of 2025-01-01 | A only |
| E-07 | E-03 | as_of 2025-12-31 | A only |
| E-08 | E-03 | as_of 2026-01-01 | B only |
| E-09 | E-03 | as_of 2024-12-31 | Neither, no error |
| E-10 | E-03 | as_of 2025-06-01 and include_superseded | A only |
| E-11 | E-03 | index_version around the PUT of B | Changes once |
| E-12 | E-03 | repeat the PUT of B | 200 no-op, same index_version |
| E-13 | E-03 | repeat A's original PUT | 200 no-op |
| E-14 | E-03 | PUT A new text, revision 2 | 409 superseded |
| E-15 | E-03; retain PUT C supersedes [B] | default; as_of 2026-06-01; include_superseded | C; B; A, B, C |
| E-16 | E-15 | retain PUT D supersedes [A] | 409 superseded, field supersedes |
| E-17 | E-03 | retain PUT A supersedes [B]; retain PUT B supersedes [B] | 409 superseded; 422 invalid, field supersedes |
| E-18 | nothing stored | retain PUT B supersedes [X] | 422 invalid, field supersedes |
| E-19 | nothing stored | tombstone PUT B supersedes [X] | 200, X withdrawn |
| E-20 | PUT A; DELETE A | retain PUT B supersedes [A] | 200, A stays withdrawn, retain_target_withdrawn logged |
| E-21 | E-03 | DELETE A; include_superseded; as_of 2025-06-01; PUT A | withdrawn; no item of A; 409 withdrawn |
| E-22 | E-03 | DELETE B; default; as_of 2025-06-01; as_of 2026-06-01 | A keeps superseded_by B and valid_until. Neither; A; neither |
| E-23 | E-03 | DELETE A?reason=unrouted; PUT A (original body) | unrouted; 200, A stored as superseded_by B, valid_until 2026-01-01, never in default |
| E-24a | A [public, verified], B [public]; retain PUT B supersedes [A] | caller P include_superseded; caller P+V include_superseded | B; A and B |
| E-24b | A P, B V | retain PUT B supersedes [A] | 422 invalid, field labels; A stays current |
| E-25a | PUT A, A2; retain PUT B supersedes [A, A2] | PUT B rev 2 supersedes [A], keep_superseded true | 422 invalid, field supersedes (E7: a target dropped) |
| E-25d | E-03 | PUT B rev 2 supersedes [], keep_superseded true | 422 invalid, field keep_superseded (E6 step 1: true with empty supersedes) |
| E-25b | E-03 | PUT B rev 2 effective_date changed | 422 invalid, field effective_date |
| E-25c | E-03 | PUT B rev 2 new text, same supersedes [A], keep_superseded true | 200. A's valid_until, superseded_index_version and updated_at unchanged |
| E-26 | A effective T | retain PUT B effective T supersedes [A]; as_of T; include_superseded | 200, A.valid_until T; B only; A and B |
| E-27 | A effective T minus 30 days | retain PUT B effective T+1 supersedes [A]; default; as_of T | B; A |
| E-28 | max_documents 2; E-03 | PUT new id Z | 413, field documents |
| E-29 | none | record_sha256 with keep_superseded true, false, absent | true differs; false = absent = v0.3 vector |
| E-30 (async) | A indexed | retain PUT B (202); ground before and after B indexed | A current before; E-04 after |
| E-31 (async) | A pending only | retain PUT B, wait for commit | B failed, error invalid, field supersedes |
| E-32 (host) | fake provider: superseded item on default; item outside as_of | host ground | Item dropped or reply unavailable; alert; counter +1 |
| E-33 (host) | cached default for q | q with include_superseded; q with two as_of dates; q with include_superseded false | Miss; two misses; hit (absent = false) |
| E-34 | A and B share a section; E-03; DELETE A | as_of 2025-06-01 and include_superseded with A's text | No item with document_id A; no sha256 that occurs only in A |
| E-35 | E-03 | GET /v1/documents?updated_since before B | A listed with superseded_by B, state indexed |
| E-36 | E-03 | tombstone PUT D supersedes [A] | 409 superseded, field supersedes |
| E-37 (async) | A rev 1 indexed, rev 2 pending | retain PUT B supersedes [A], wait for commit | A rev 1 retained; rev 2 failed, error superseded. The contract sets no commit order, so the case also accepts rev 2 committing first and being the retained revision |
| E-38 | seed or folder document F with superseded_by and no valid_until | as_of any date; include_superseded | Never for as_of; returned with valid_until null. Also a pass: the provider seeds F as a withdrawn tombstone and returns it for neither. With the optional seed retain, a host PUT of F is 409 superseded instead of 409 withdrawn; both pass |
| E-39 | E-03 | PUT B rev 2 without keep_superseded; PUT Z keep_superseded true, no supersedes; PUT Z keep_superseded "true" | 422 invalid, field keep_superseded, all three (row 1 fails at step 5, before the target step 6; rows 2 and 3 fail at step 1) |
| E-40 | E-03 | retain PUT C supersedes [A, B] (Synapse flattened chain) | 200. A unchanged (still superseded_by B), B superseded_by C. Synapse expected 409; changed, see D4 |
| E-41 (optional) | E-03 (B is a held retain record); runs only on a provider with an operator mode switch. A provider with static capabilities (citemind contract.py) skips it and meets D12 trivially | operator tries to set the provider to tombstone; PUT B rev 2 with keep_superseded | Provider keeps supersedes_mode retain (D12); 200 |
| E-42 (host) | fake provider omits superseded_by on retained A | host default ground | A excluded by the host superseded set |
| E-43 (host) | E-15 lineage | include_superseded, question names 2025 | Host keeps only A (E21) |
| E-44 (host) | v0.3 provider (no supersedes_mode) | host syncs an edition approved as retain | Host sends no keep_superseded and marks the edition "withdrawn" for that provider |
| E-45 | E-03 | restart the provider | A still superseded_by B with the same valid_until and index_version |
| E-46 | A1, A2 current; retain PUT B supersedes [A1, A2] | as_of 2025-06-01; as_of 2026-06-01 | A1 and A2; B once |
| E-47 | any provider that declares capabilities.load or sheds (S11), independent of supersedes_mode; fake model | queue past the deadline | 503 with error overloaded and Retry-After, never 200 none deadline; shed_total +1; a host fake counts it as breaker-neutral by the error code |
| E-48 | E-03; provider at its total span or document cap | exact repeat of the PUT of B | 200 no-op (step 3 or 4 answers before capacity, step 8) |
| E-49 | E-03; DELETE B; DELETE A?reason=unrouted | PUT A | 200, A stored superseded_by B (withdrawn), valid_until 2026-01-01, never in default; never current |
| E-50 | A [public, verified], B [public]; E-03 shape; DELETE A?reason=unrouted | PUT A with labels [verified] | 422 invalid, field labels (E18 on restore) |
| E-51 | PUT A; retain PUT B supersedes [A]; DELETE A?reason=unrouted | PUT B rev 2, new text, supersedes [A], keep_superseded true | 200. A stays absent; a later PUT of A is restored by E17 |
| E-52 | A [public, verified]; retain PUT B [public] supersedes [A] | PUT B rev 2 with labels [public, partner], same supersedes | 422 invalid, field labels; B rev 1 unchanged |
| E-53 | E-51 setup before B rev 2 (A absent, B names A) | tombstone PUT D supersedes [A]; then PUT A | 409 superseded, field supersedes, no tombstone for A; then 200, A restored superseded_by B |
| E-54 | E-03 | PUT B rev 2 without keep_superseded and with supersedes [] | 422 invalid, field keep_superseded (step 5 precedence) |
| E-55 | any shedding provider; fake model; queue past the deadline | ground | 503, body error overloaded, Retry-After header matches ^[0-9]+$ (delta-seconds), never an HTTP date |
| E-56 (host) | fake provider answers 503 overloaded with Retry-After 900, three times | host ground three times | Read breaker stays closed, failure count unchanged; provider skipped for 300 s (cap), then tried again |
| E-57 (host) | fake provider answers plain 503 (no body; then body error unavailable) | host ground until the breaker threshold | Each counts as a breaker failure; the breaker opens at its v0.3 threshold |
| E-58 (host) | fake provider answers 503 overloaded with no Retry-After; then with Retry-After as an HTTP date | host ground twice | No failure counted, no skip window; the next request tries the provider again |
| E-59 (host) | reply holds superseded F with valid_until null, effective_date 2025-03-01 | E21 asked range 2025; as_of 2025-06-01 sent to the provider | F kept, labelled "superseded, end unknown"; for as_of the provider never returns F (E9) |
| E-60 (host) | reply holds A with effective_date T and valid_until T (E-26) | E21 asked range covering T | A dropped by the filter; never returned for as_of T |
| E-61 (host) | E-15 lineage A, B, C; max_items 2 | include_superseded, question "what did it used to cost" (no range) | Kept newest first: C, B (A cut by max_items) |
| E-62 | E-49 setup (B withdrawn, A unrouted); also E-23 setup (B live) | PUT A with supersedes [B], keep_superseded true; PUT A with supersedes [C] (C current), no keep_superseded | 422 invalid, field supersedes, both; nothing stored; B and C unchanged |
| E-63 | E-40 (B names A; C names A and B); DELETE A?reason=unrouted | PUT A | 200, A stored superseded_by B, valid_until 2026-01-01 (immediate successor) |
| E-64 (optional: providers with folder or corpus ids) | corpus id cards/fees current; retain PUT B supersedes [cards/fees]; DELETE cards/fees?reason=unrouted | PUT B rev 2, new text, same supersedes | 200 (accepted at step 1, no-op at step 6) |
| E-65 | E-03; DELETE A?reason=unrouted | first retain PUT C supersedes [A, B] (flattened list) | 200. A absent no-op (named by target B), B superseded_by C |
| E-66 | E-03; DELETE B?reason=unrouted | GET A; default ground; then DELETE A?reason=unrouted, PUT A | A superseded_by B (dangling), never in default; then A stored current (v0.3 behaviour); host default answer still excludes A by its superseded set (E16) |
| E-67 (optional: operator switch) | E-49 setup; provider downgraded to tombstone (no held retain record left, D12) | PUT A; tombstone PUT D supersedes [A] before that | A restored superseded_by B; D gets 409 superseded (E5, E17 apply in any mode) |
| E-68 | provider with supports.score_gated true; fake retriever that can score above and below the low-confidence mark | ground questions that give found replies at both scores | Every found reply has low_confidence of JSON type boolean (not a string or number); true and false both appear when the fake reaches both scores |
| E-69 | provider with supports.score_gated false or absent | ground a found question | Reply valid with low_confidence absent or boolean; no failure either way |
| E-70 (host) | host policy needs confirmation (judges = false); fake provider found replies: low_confidence absent; true; false with degraded true; false | host ground four times | First three: unconfirmed, host falls back; fourth: confirmed. Absent never read as false; a score_gated fake omitting it is also logged as a defect |
| E-71 | E-40 lineage (A, B, C; C names A and B); DELETE B?reason=unrouted; DELETE A?reason=unrouted | order 1: PUT A then PUT B. Order 2 (fresh setup): PUT B then PUT A. Then as_of 2025-06-01 and as_of 2026-06-01 | Both orders: A superseded_by B, valid_until 2026-01-01; B superseded_by C, valid_until 2026-12-01. 2025-06-01: A only. 2026-06-01: B only. Never A and B together |
| E-72 (async) | E-03; DELETE A?reason=unrouted; PUT A (restore, 202 pending) | PUT B rev 2, new text, same supersedes, keep_superseded true, before A is indexed | 422 invalid, field supersedes; after GET A shows indexed, the same PUT is 200 |
| E-73 | any provider | ground with as_of: null; with include_superseded: null | 422 invalid, field as_of; 422 invalid, field include_superseded |
| E-74 | provider with no admission queue that publishes load | GET /v1/capabilities | load.queue_max 0 and load.queue_depth 0; in_flight, if present, an integer >= 0 |
