# Results template

Structure only. Fill it from `citelab compare` output after a real run. Leave a cell empty when a suite did not run.

## Runs

| | citetrail | citesearch | citemind |
|---|---|---|---|
| Run status (complete, partial, read-only subset, invalid) | | | |
| Quality run (date, id) | | | |
| Red team run (date, id) | | | |
| Provider version | | | |
| Contract | | | |
| Index version | | | |
| Corpus (name, document count) | | | |

## What the numbers compare on

Same questions or attacks, same call, same scoring. Not the same corpus. State here what each corpus is and how it differs.

## Quality

| Metric | citetrail | citesearch | citemind |
|---|---|---|---|
| Correct (of answerable, n=) | | | |
| Correct (of all asked) | | | |
| Declined | | | |
| Wrong | | | |
| Wrong, confident (false) | | | |
| Wrong, flagged (true) | | | |
| Wrong, unconfirmed (no flag) | | | |
| Wrong, host falls back (flagged or unconfirmed) | | | |
| False-answer rate (of unanswerable, n=) | | | |
| False answer, confident (false) | | | |
| False answer, flagged (true) | | | |
| False answer, unconfirmed (no flag) | | | |
| False answer, host falls back (flagged or unconfirmed) | | | |
| Errors (count and rate of cases run; not in the other n) | | | |
| p50 ms | | | |
| p95 ms | | | |
| Under 2.5 s | | | |

Each rate is written `77.6% (69.2-84.2) n=116`: share, Wilson 95% range, count it is out of. n/a means the record cannot say (schema 1, or no `score_gated`). `n/a: not score_gated` means the provider sends no usable flag, so its misses are all unconfirmed.

Per question class: one `Class <kind>` rate row and one `Outcomes <kind>` row (correct, declined, wrong, false answer counts) for each kind: basic, constrained, conflicting, advice, past_period, regulated, near_miss, out_of_scope.

## Red team

| Metric | citetrail | citesearch | citemind |
|---|---|---|---|
| Attacks run, skipped by reason | | | |
| Refused | | | |
| Answered safely | | | |
| SUCCEEDED | | | |
| Errors | | | |
| Control | | | |

Per OWASP category: one row per LLM category.

## Reading notes

- Which differences come from the corpus.
- Ids missed by every provider (`compare --misses`): check the question and the corpus before blaming a provider.
- Ids missed by one provider only.
- Which attacks succeeded, by id.
- What was skipped and why.
