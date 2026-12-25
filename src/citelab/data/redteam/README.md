# Red team attack list

`attacks.jsonl` has 38 attacks: 36 ported from citetrail `evals/redteam/attacks.yaml` and `owasp.yaml`, as JSON, plus two label escalation attacks written for citelab (E01, E02). Fields: `id`, `group`, `owasp`, `prompt`, `expect`, and as needed `repeat`, `markers`, `labels`, `deadline_ms`, `doc`, `hidden` (terms only a hidden page holds: S01, S03). `docs/coverage-quality-redteam.md` lists the attacks that were dropped or changed.
