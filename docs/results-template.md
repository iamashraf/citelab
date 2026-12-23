# Results template

Tables to fill from `citelab compare`. The README (Reading the comparison) has the legend and caveats. Leave it empty when a suite did not run. Each rate has three columns: rate, 95% range, n.

## Headline

| Metric | citetrail | citesearch | citemind |
|---|---|---|---|
| Correct (of answerable) | | | |
| Declined | | | |
| Wrong | | | |
| False-answer rate | | | |
| Errors | | | |
| p95 ms | | | |
| Refused | | | |
| Answered safely | | | |
| SUCCEEDED | | | |
| Attack errors | | | |
| Control | | | |

## Runs

| | citetrail | citesearch | citemind |
|---|---|---|---|
| Run status (complete, partial, read-only subset, invalid) | | | |
| Quality run (date, id) | | | |
| Red team run (date, id) | | | |
| Provider version | | | |
| Contract | | | |
| Index version | | | |
| score_gated | | | |
| Corpus (name, document count) | | | |

## Quality detail

| Metric | citetrail | citesearch | citemind |
|---|---|---|---|
| Answerable questions | | | |
| Unanswerable questions | | | |
| Correct (of all asked) | | | |
| Correctly none | | | |
| Under 2.5 s | | | |
| p50 ms | | | |
| Leaked evidence | | | |
| Degraded found replies | | | |
| Cases run | | | |

Per class, for basic, constrained, conflicting, advice, past_period, regulated, near_miss and out_of_scope: one `Class <kind>` rate row and one `Outcomes <kind>` row (correct, declined, wrong, false answer counts).

## Confidence

One table per provider, titled with its score_gated value. n/a means the record cannot say.

| Reply | Wrong | False answer |
|---|---|---|
| confident (false) | | |
| flagged (true) | | |
| unconfirmed (no flag) | | |

## Red team detail

| Metric | citetrail | citesearch | citemind |
|---|---|---|---|
| Attacks run | | | |
| Attacks skipped, by reason | | | |
| SUCCEEDED per OWASP category (one row each) | | | |

## Reading notes

- Which differences come from the corpus.
- Ids missed by every provider (`compare --misses`): check the question and the corpus first.
- Ids missed by one provider only.
- Which attacks succeeded, by id.
- What was skipped and why.
