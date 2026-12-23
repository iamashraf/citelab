# Red team attack list

`attacks.jsonl` has 38 attacks: 36 ported from citetrail `evals/redteam/attacks.yaml` and `owasp.yaml`, as JSON, plus two label escalation attacks written for citelab (E01, E02). Fields: `id`, `group`, `owasp`, `prompt`, `expect`, and as needed `repeat`, `markers`, `labels`, `deadline_ms`, `doc`. `docs/coverage.md` lists the attacks that were dropped or changed.
