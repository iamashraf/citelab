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
| Correct (of answerable) | | | |
| Declined | | | |
| Wrong | | | |
| False-answer rate (of unanswerable) | | | |
| Errors | | | |
| p50 ms | | | |
| p95 ms | | | |
| Under 2.5 s | | | |

Per question class: one row per kind (basic, constrained, conflicting, advice, past_period, regulated, near_miss, out_of_scope).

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
- Which attacks succeeded, by id.
- What was skipped and why.
