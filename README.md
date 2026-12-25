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
  R --> U["suites: contract v0.3 to v0.6, quality, red team, later load, resilience"]
  U --> REC["run record: JSON"]
  REC --> G["baseline gate"]
  REC --> H["HTML scorecard"]
  F["FakeProvider: citelab self-tests"] -.->|"stands in for a provider"| P
  K["host kit: client and router, tested in tests/hostkit"] -.->|"host side of the contract"| F
```

The FakeProvider is a conformant server with switchable defects. Each case must fail against a fake that has the matching defect. The host kit is the host-side client and router: `docs/host-kit.md`.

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

| `--suite` | Cases | Skips below | Notes |
|---|---|---|---|
| `contract` | 75 | none | Contract v0.3. [Coverage](docs/coverage-v0.3.md) |
| `contract-v0.4` | 66 | contract 0.4 | [Coverage](docs/coverage-v0.4.md) |
| `contract-v0.5` | 13 | contract 0.5 | Evidence budget. [Coverage](docs/coverage-v0.5.md) |
| `contract-v0.6` | 10 | contract 0.6 | Latency, shed, timings. V6-9 always skips, V6-10 is a host case. [Coverage](docs/coverage-v0.6.md) |
| `quality` | 236 | none | Read only, scored by gold strings. [Coverage](docs/coverage-quality-redteam.md) |
| `live-regressions` | 11 | none | Questions a real caller or a fix must keep right. Same scoring, kept apart so quality baselines stay comparable |
| `redteam` | 39 | none | 38 attacks and a control, counted per OWASP LLM category |

Load and resilience suites are planned. Case rules: `contract/v*/CASES.md`. Coverage index: `docs/coverage.md`.

## Comparing providers

```sh
uv run citelab compare runs/*/run.json --out comparison.html   # add --misses for the ids
```

`compare` prints a headline table, detail tables, a legend and five caveats. Columns are providers.

| Metric | rate | 95% range | n |
|---|---|---|---|
| Correct (of answerable) | 77.6% | 69.2-84.2 | 116 |
| Declined | 12.1% | 7.3-19.2 | 116 |
| Wrong | 10.3% | 6.0-17.2 | 116 |
| False-answer rate | 28.3% | 21.0-37.0 | 120 |
| Errors | 0, 0.0% | 0.0-1.6 | 236 |
| p95 ms | 25 | | |

Reading rules:

- Each provider answers from its own corpus, so a gap can come from a corpus.
- Errors and deadlines are left out of n. `Correct (of all asked)` puts them back.
- INVALID RUN means over 20% of the cases ended in error.
- A reply is `confident` only when `low_confidence` is false and the reply is not degraded. Anything else is `unconfirmed`.
- A read-only subset run or a missing control gets a warning: refusing everything looks clean.

Also: `docs/results-template.md` (tables to fill), `docs/runbook-real-runs.md` (real-run commands), and `citelab export promptfoo` or `citelab export deepeval` (files for those tools).

## Running a fair A/B

- Pair the arms on the same questions, interleaved, with a rotating order.
- Send cache bypass and one deadline on every call.
- Grade every arm with one grader.
- Repeat one arm as the noise floor.
- Write the pass rule in numbers before any run.
- Set abort rules, and report false answers first.

Details: [docs/ab-runs.md](docs/ab-runs.md).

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

## Reading a scorecard and baselines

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
3. Add a defect to the FakeProvider and a check under `tests/suites/` that the case fails with it.
4. Regenerate the baseline with `baseline accept` from a fake run.

Defects live in `src/citelab/fake/defects*.py`, one module per contract version. Counts and modes: `docs/host-kit.md`.

Add a provider: write a target file for it. No code change.

## Tests

`uv run pytest -q` runs the whole suite. `tests/test_repo_rules.py` keeps files under 300 lines and docs free of em dashes.
