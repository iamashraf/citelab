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
  R --> U["suites: contract v0.3, contract v0.4, later quality, red team, load, resilience"]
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
| Contract v0.4 | `contract-v0.4` | In progress, runs only against a provider that reports contract 0.4 |
| Quality | none yet | Planned |
| Red team | none yet | Planned |
| Load | none yet | Planned |
| Resilience | none yet | Planned |

Rules live in `contract/v0.3/CASES.md` and `contract/v0.4/CASES.md`.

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

A baseline fits one provider, suite and contract version. `baselines/fake.json` belongs to the FakeProvider.

## Add a case or a provider

Add a case:

1. Pick an id from the contract cases file, such as `I4.2`.
2. Write the case in a suite file under `src/citelab/suites/`.
3. Add a defect to the FakeProvider (`src/citelab/fake/defects.py`) and a check under `tests/suites/` that the case fails with it.
4. Regenerate the baseline with `baseline accept` from a fake run.

Add a provider: write a target file for it. No code change.

## Tests

`uv run pytest -q` ran 1024 passed and 1 failed. The failure is in `tests/test_runner.py` and comes from unfinished v0.4 work. `tests/test_repo_rules.py` keeps files under 300 lines and docs free of em dashes.
