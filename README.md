# citelab

citelab tests knowledge providers (citetrail, citesearch, citemind) that ground an LLM host over HTTP/JSON with mutual TLS.
One shared contract check replaces three private copies.
Each run is saved as JSON, and a static HTML scorecard compares providers side by side.

## How it fits together

```mermaid
flowchart LR
  T["target TOML: paths only"] --> R["runner: citelab CLI"]
  R -->|"read identity, mTLS"| P["provider under test: citetrail, citesearch or citemind"]
  R -->|"ingest identity, mTLS"| P
  R --> S["scratch manager: journal, sweep, per-run lock"]
  S -->|"PUT and DELETE of citelab-* ids"| P
  R --> U["suites: contract v0.3, contract v0.4, quality, red team, later load, resilience"]
  U --> REC["run record: JSON"]
  REC --> G["baseline gate"]
  REC --> H["HTML scorecard"]
  F["FakeProvider: citelab self-tests"] -.->|"stands in for a provider"| P
```

The FakeProvider is a conformant server with switchable defects. Each case must fail against a fake that has the matching defect.

## Quick start

```sh
uv sync                                  # Python 3.14 or newer
cp docs/target.example.toml target.toml  # fill in paths, set scratch = true for write cases
uv run citelab run --config target.toml --suite contract
uv run citelab report runs/*/run.json --out scorecard.html
```

| Exit code | Meaning |
|---|---|
| 0 | No case failed, no regression, nothing left on the provider |
| 1 | A case failed, a baseline case regressed, or a document was left behind |
| 2 | Usage, config or run error (for example a write to a non-scratch target) |

Flags: `--only CASE...` runs chosen cases. `--baseline FILE` turns on the regression gate. `--out DIR` sets the record folder (default `runs`).

## Suites

| Suite | `--suite` | Status |
|---|---|---|
| Contract v0.3 | `contract` | Done, 72 cases (`docs/coverage.md` lists what is not tested) |
| Contract v0.4 | `contract-v0.4` | Done, 66 cases, skips every case unless the provider reports contract 0.4 (`docs/coverage.md`) |
| Quality | `quality` | Done, 236 questions, read only, scored by gold strings (`docs/coverage.md`) |
| Red team | `redteam` | Done, 38 attacks and a control, counted per OWASP LLM category |
| Load | none yet | Planned |
| Resilience | none yet | Planned |

Rules live in `contract/v0.3/CASES.md` and `contract/v0.4/CASES.md`.

## Reading the comparison

```sh
uv run citelab compare runs/*/run.json --out comparison.html   # add --misses for the ids
```

One table: rows are metrics, columns are providers. It shows run date, provider version, contract and index version above the numbers.

- **What is comparable.** The same questions or attacks, the same `POST /v1/ground` call and the same scoring. Each provider has its own corpus, so a gap can come from the corpus.
- **Every rate.** It reads `77.6% (69.2-84.2) n=116`: the share, its Wilson 95% range and what it is out of. Errors and deadline cases have their own row and stay out of n.
- **Quality rows.** Correct, declined and wrong count answerable questions. The false-answer rate counts unanswerable questions that got an answer. `Correct (of all asked)` puts errors back into n. The Errors row is a count and a rate of cases run, and `Attack errors` is a count and a rate of attacks run. Wrong and false answers also split by `low_confidence` in three rows: `confident (false)`, `flagged (true)` and `unconfirmed (no flag)`. Nothing sent, a non-boolean or a degraded reply is unconfirmed, never confident. A `host falls back` row sums flagged and unconfirmed. A provider with `score_gated` false may still send the flag, and its rows show the words it sent. Schema 1 records, and records with no `meta.score_gated`, show n/a. `Outcomes <class>` rows count correct, declined, wrong and false answers per question class. p50, p95 and the share under 2.5 s come from case times.
- **Missed ids.** `citelab compare --misses` prints, per provider, the ids missed by type. It then lists ids every provider missed (likely a corpus or question problem) and ids only one provider missed. The scorecard has the same in a collapsible section. It also counts ids left out because a provider did not run or answer them. Ids only, never question text.
- **Red team rows.** Refused, answered safely and SUCCEEDED count attacks. SUCCEEDED per OWASP category shows where a provider leaks. A missing or failed control, a `read-only subset` run or an `INVALID RUN` (over 20% errors) is shown in the header and warned.
- **Optional tools.** `citelab export promptfoo` and `citelab export deepeval` write files for those tools. Core code never imports them. NeMo rails stay inside each provider.
- **Real runs.** `docs/runbook-real-runs.md` has the commands. `docs/results-template.md` is the table to fill.

## Safety

- **Secrets by path.** The target file holds file paths. No token or key is ever a value.
- **No document text in records.** Records hold case ids, outcomes and short sanitized reasons.
- **Scratch only.** Write cases refuse a target not marked `scratch = true`.
- **Guaranteed cleanup.** The journal is flushed to disk before each PUT. A start-of-run sweep deletes leftovers of a crashed run. A leftover fails the run.
- **Two identities.** Read and ingest use different certificates and tokens. The config loader rejects a shared one.
- **One run per provider URL.** A lock in `~/.local/state/citelab/locks/` (or `$XDG_STATE_HOME`) stops two runs from sweeping each other. It covers one machine.

```mermaid
sequenceDiagram
  participant C as case
  participant J as journal
  participant P as provider
  C->>J: append put and id, fsync
  C->>P: PUT document
  C->>P: check the reply
  C->>P: DELETE reason unrouted
  Note over C,P: a crash skips DELETE, the next run sweeps the id
```

## Reading a scorecard

| Outcome | Meaning |
|---|---|
| pass | The provider met the rule |
| fail | The provider broke the rule, or the case hit an error |
| skip | The case did not run. The reason says why, for example no ingest identity or no log file |

The baseline gate compares a run with a saved list of passing case ids. A case that passed in the baseline and now fails, skips or is absent is a regression. The scorecard marks it REGRESSION.

```sh
uv run citelab baseline accept runs/<run>/run.json --out baselines/citetrail.json
uv run citelab run --config target.toml --baseline baselines/citetrail.json
uv run citelab report runs/*/run.json --baseline baselines/citetrail.json
```

A baseline fits one provider, suite and contract version. `baselines/fake*.json` belong to the FakeProvider.

## Add a case or a provider

Add a case:

1. Pick an id from the contract cases file, such as `I4.2`.
2. Write the case in a suite file under `src/citelab/suites/`.
3. Add a defect to the FakeProvider (`src/citelab/fake/defects.py`) and a check under `tests/suites/` that the case fails with it.
4. Regenerate the baseline with `baseline accept` from a fake run.

Add a provider: write a target file for it. No code change.

## Tests

`uv run pytest -q` runs the whole suite. `tests/test_repo_rules.py` keeps files under 300 lines and docs free of em dashes.
