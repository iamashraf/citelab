"""The v0.5 defects (evidence_budget mode only). Each one breaks the case named in its text."""

V05_DEFECTS: dict[str, str] = {
    "v5_no_chars_per_token": "V5-1: limits has no evidence_chars_per_token",
    "v5_fields_without_budget": "V5-2: evidence has the budget flags on a request with no budget",
    "v5_truncated_always": "V5-3: evidence_truncated is true although the whole text is returned",
    "v5_flags_strings": "V5-4: evidence_truncated and exceeds_budget are strings",
    "v5_empty_at_tiny": "V5-5: a budget under 10 returns an empty text",
    "v5_tokens_not_multiplied": "V5-6: max_evidence_tokens is used as characters",
    "v5_both_use_chars": "V5-6: with both fields, max_evidence_chars wins",
    "v5_invalid_budget_ignored": "V5-7: an invalid budget is ignored, not 422",
    "v5_budget_ignored": "V5-8, V5-9: the budget is read but the whole text is returned",
    "v5_budget_per_item": "V5-8: each item gets the whole budget, not what is left",
    "v5_no_truncated_note": "V5-8: a left out item adds no note truncated",
    "v5_inserted_words": "V5-9: a cut text has words added that the document does not hold",
    "v5_sha_whole_doc": "V5-10: sha256 is of the whole document, not of the returned text",
    "v5_id_changes_with_budget": "V5-10: the evidence id changes with the budget",
    "v5_status_changes_with_budget": "V5-11: a budget of 1 turns found into none",
    "v5_edition_whole_text": "V5-12: a superseded edition is returned whole, not sized",
    "v5_edition_links_dropped": "V5-12: superseded_by and valid_until are dropped under a budget",
}
