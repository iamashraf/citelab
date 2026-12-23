# citelab

Shared contract tests for knowledge providers (citetrail, citesearch, citemind) that ground an LLM host.
It talks to a provider over HTTP/JSON with mutual TLS, records each run as JSON, and compares providers in a static HTML scorecard.

## Install

`uv sync` (Python 3.14 or newer).

## Run

`uv run citelab run --config target.toml --suite contract` (format: docs/target.example.toml)
`uv run citelab report runs/*/run.json --out scorecard.html`

Write cases run only against a target marked `scratch = true`. One run at a time per provider URL: the lock lives in `~/.local/state/citelab/locks/` (or `$XDG_STATE_HOME`), so `--out` and the working directory do not matter. Coverage: docs/coverage.md.
