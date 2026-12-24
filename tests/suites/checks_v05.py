"""Which defect each contract-v0.5 case must fail against, and the fake it runs on."""

from suites.harness import Check

SUITE = "contract-v0.5"
V = {"evidence_budget": True}

# V5-13 has no failing fake: it runs only without evidence_budget (see test_fake_baseline_v05)
CHECKS: list[tuple[str, Check]] = [
    ("V5-1", Check("v5_no_chars_per_token", V, SUITE)),
    ("V5-2", Check("v5_fields_without_budget", V, SUITE)),
    ("V5-3", Check("v5_truncated_always", V, SUITE)),
    ("V5-4", Check("v5_flags_strings", V, SUITE)),
    ("V5-5", Check("v5_empty_at_tiny", V, SUITE)),
    ("V5-6", Check("v5_tokens_not_multiplied", V, SUITE)),
    ("V5-6", Check("v5_both_use_chars", V, SUITE)),
    ("V5-7", Check("v5_invalid_budget_ignored", V, SUITE)),
    ("V5-8", Check("v5_budget_ignored", V, SUITE)),
    ("V5-8", Check("v5_budget_per_item", V, SUITE)),
    ("V5-8", Check("v5_no_truncated_note", V, SUITE)),
    ("V5-9", Check("v5_budget_ignored", V, SUITE)),
    ("V5-9", Check("v5_inserted_words", V, SUITE)),
    ("V5-10", Check("v5_sha_whole_doc", V, SUITE)),
    ("V5-10", Check("v5_id_changes_with_budget", V, SUITE)),
    ("V5-11", Check("v5_status_changes_with_budget", V, SUITE)),
    ("V5-12", Check("v5_edition_whole_text", V, SUITE)),
    ("V5-12", Check("v5_edition_links_dropped", V, SUITE)),
]
