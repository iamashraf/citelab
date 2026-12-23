# citelab

Shared contract tests for knowledge providers (citetrail, citesearch, citemind) that ground an LLM host.
It talks to a provider over HTTP/JSON with mutual TLS, records each run as JSON, and compares providers in a static HTML scorecard.

## Install

`uv sync` (Python 3.14 or newer).

## Run

`uv run citelab run --config target.toml --suite contract`
`uv run citelab report runs/*/run.json --out scorecard.html`

Outline only. Config format, suites and the regression gate are described in docs/ later.
