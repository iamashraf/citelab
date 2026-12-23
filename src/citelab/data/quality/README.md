# Quality question set

`questions.jsonl` has 236 questions: `id`, `kind`, `question`, `must_contain`. It is copied from the citetrail tune set (`data/eval/answers_tune.jsonl`), keeping only these four fields. The six kinds basic, constrained, conflicting, advice, past_period and regulated (116 questions) have gold strings. The kinds near_miss and out_of_scope (120 questions) have none and must get status none. No held-out or sealed set is here, and no corpus text, only short gold strings.
