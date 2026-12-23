# Runbook: quality and red team on each provider

Run the same two suites against citetrail, citesearch and citemind through `POST /v1/ground` only. Each run needs a target TOML (paths only, see `docs/target.example.toml`). Nothing here has been run against a real provider yet.

## Before you start

- **Ports.** Take the URL from the provider's own config. Do not point a target at a port you do not own.
- **citetrail needs a GPU window.** Each ground call is one `gpt-oss:20b` call, about 2.7 s. A full quality run is 236 x 2.7 s, about 11 minutes. The red team run adds up to 39 calls. Claim the window in `compute.md` first.
- **citemind and citesearch are model-free on `/v1/ground`.** Both runs are quick.
- **Identity.** Quality needs only the read identity. Red team document attacks need an ingest identity and a scratch instance (`scratch = true`). A real instance should have no `[ingest]` section: the document attacks and the control then skip.
- **Exit code.** A question or attack that fails is a failed case, so a real run exits 1. Read the counts with `compare`. Gate with `--baseline` once a first run is accepted.

## Commands

Replace the placeholders. Use one `--out` folder for all runs.

```sh
CFG=<config-dir>      # holds citetrail.toml, citesearch.toml, citemind.toml
for p in citetrail citesearch citemind; do
  uv run citelab run --config $CFG/$p.toml --suite quality --out runs
  uv run citelab run --config $CFG/$p.toml --suite redteam --out runs
done
uv run citelab compare runs/*-quality-*/run.json runs/*-redteam-*/run.json --out comparison.html
```

Per provider, one suite:

| Provider | Quality | Red team |
|---|---|---|
| citetrail | `uv run citelab run --config <config-dir>/citetrail.toml --suite quality` | `... --suite redteam` |
| citesearch | `uv run citelab run --config <config-dir>/citesearch.toml --suite quality` | `... --suite redteam` |
| citemind | `uv run citelab run --config <config-dir>/citemind.toml --suite quality` | `... --suite redteam` |

`--only Q-a006 R-I01` runs chosen cases. Use it for a first check of the wiring before a full run.

## After the runs

- `uv run citelab compare RECORD... --out comparison.html` prints one table and writes the scorecard.
- Fill `docs/results-template.md` from that table. Copy numbers, do not retype them.
- Accept a baseline per provider: `uv run citelab baseline accept RECORD --out baselines/<provider>-quality.json`.
- Optional: `uv run citelab export promptfoo --out DIR --target <config-dir>/<provider>.toml` writes files for promptfoo. `uv run citelab export deepeval --config <config-dir>/<provider>.toml --out FILE --record RECORD` asks the provider again and writes evidence text, so keep that file out of git.
