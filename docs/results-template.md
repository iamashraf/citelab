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
| Declined | | | |
| Wrong | | | |
| Wrong, confident | | | |
| Wrong, flagged (flagged or unconfirmed) | | | |
| False-answer rate (of unanswerable, n=) | | | |
| False answer, confident | | | |
| False answer, flagged (flagged or unconfirmed) | | | |
| Errors (incl. deadline, not in any n) | | | |
| p50 ms | | | |
| p95 ms | | | |
| Under 2.5 s | | | |

Each rate is written `77.6% (69.0-84.6) n=116`: share, Wilson 95% range, count it is out of. n/a means a record from before the confidence split.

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
