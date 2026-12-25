"""Which defect each contract-v0.4 case must fail against, and the fake it runs on."""

from suites.harness import Check

SUITE = "contract-v0.4"
V = {"v04": True}
ASYNC = {"v04": True, "ingest_async": True}
TOMB = {"v04": True, "supersedes_mode": "tombstone"}
GATED = {"v04": True, "score_gated": True}
SHED = {"v04": True, "max_concurrency": 1, "service_delay_s": 0.3}  # a burst finds no free slot

# more defects that one case must fail against (the table above holds one per case)
MORE = {
    "E-37": (
        "v4_async_target_lost",
        "v4_async_pending_left_stuck",
        "v4_async_mixed_revision",
    )
}

# cases that no run can reach: they always skip, with the reason of their case
UNREACHABLE = {"E-38", "E-41", "E-45", "E-64", "E-67"}

CHECKS: dict[str, Check] = {
    "E-01": Check("v4_default_retain", V, SUITE),
    "E-02": Check("v4_tombstone_accepts_keep", TOMB, SUITE),
    "E-03": Check("v4_bumps_target_revision", V, SUITE),
    "E-04": Check("v4_default_returns_superseded", V, SUITE),
    "E-05": Check("v4_evidence_no_links", V, SUITE),
    "E-06": Check("v4_as_of_exclusive_start", V, SUITE),
    "E-07": Check("v4_as_of_hides_superseded", V, SUITE),
    "E-08": Check("v4_valid_until_inclusive", V, SUITE),
    "E-09": Check("v4_as_of_before_first_422", V, SUITE),
    "E-10": Check("v4_include_overrides_as_of", V, SUITE),
    "E-11": Check("v4_two_bumps", V, SUITE),
    "E-12": Check("repeat_put_changes_index_version", V, SUITE),
    "E-13": Check("v4_superseded_repeat_409", V, SUITE),
    "E-14": Check("v4_superseded_put_accepted", V, SUITE),
    "E-15": Check("v4_chain_flattens", V, SUITE),
    "E-16": Check("v4_second_successor_ok", V, SUITE),
    "E-17": Check("v4_superseded_put_accepted", V, SUITE),
    "E-18": Check("v4_retain_unknown_ignored", V, SUITE),
    "E-19": Check("v4_tombstone_unknown_refused", V, SUITE),
    "E-20": Check("v4_withdrawn_target_rejected", V, SUITE),
    "E-21": Check("v4_deleted_retained_visible", V, SUITE),
    "E-22": Check("v4_successor_delete_clears_link", V, SUITE),
    "E-23": Check("v4_restore_current", V, SUITE),
    "E-24a": Check("v4_superseded_labels_ignored", V, SUITE),
    "E-24b": Check("v4_no_label_subset_check", V, SUITE),
    "E-25a": Check("v4_later_rev_drops_target_ok", V, SUITE),
    "E-25b": Check("v4_effective_date_change_ok", V, SUITE),
    "E-25c": Check("v4_later_rev_resets_links", V, SUITE),
    "E-25d": Check("v4_empty_supersedes_keep_ok", V, SUITE),
    "E-26": Check("v4_same_day_refused", V, SUITE),
    "E-27": Check("v4_default_is_in_force_today", V, SUITE),
    "E-28": Check("v4_retained_free_slot", V, SUITE),
    "E-29": Check("v4_hash_false_included", V, SUITE),
    "E-30": Check("v4_async_supersede_early", ASYNC, SUITE),
    "E-31": Check("v4_async_pending_target_ok", ASYNC, SUITE),
    "E-34": Check("v4_deleted_retained_visible", V, SUITE),
    "E-35": Check("v4_list_no_links", V, SUITE),
    "E-36": Check("v4_tombstone_retained_ok", V, SUITE),
    "E-37": Check("v4_async_pending_rev_wins", ASYNC, SUITE),
    "E-39": Check("v4_later_rev_drops_keep_ok", V, SUITE),
    "E-40": Check("v4_chain_conflict_409", V, SUITE),
    "E-46": Check("v4_merge_first_target_only", V, SUITE),
    "E-47": Check("v4_shed_plain_503", SHED, SUITE),
    "E-48": Check("v4_repeat_at_cap_413", V, SUITE),
    "E-49": Check("v4_restore_ignores_withdrawn_naming", V, SUITE),
    "E-50": Check("v4_restore_skips_label_check", V, SUITE),
    "E-51": Check("v4_absent_target_422", V, SUITE),
    "E-52": Check("v4_later_rev_skips_label_check", V, SUITE),
    "E-53": Check("v4_tombstone_absent_named_ok", V, SUITE),
    "E-54": Check("v4_precedence_supersedes_first", V, SUITE),
    "E-55": Check("v4_shed_retry_date", SHED, SUITE),
    "E-62": Check("v4_restore_accepts_supersedes", V, SUITE),
    "E-63": Check("v4_restore_last_naming", V, SUITE),
    "E-65": Check("v4_flattened_replay_422", V, SUITE),
    "E-66": Check("v4_unrouted_successor_unlinks", V, SUITE),
    "E-68": Check("v4_gated_omits_low_confidence", GATED, SUITE),
    "E-69": Check("v4_ungated_low_confidence_string", V, SUITE),
    "E-71": Check("v4_restore_no_recompute", V, SUITE),
    "E-72": Check("v4_async_pending_target_ok", ASYNC, SUITE),
    "E-73": Check("v4_null_as_absent", V, SUITE),
    "E-74": Check("v4_load_inconsistent", V, SUITE),
}
