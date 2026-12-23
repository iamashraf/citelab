"""Which defect each docs_listing case must fail against."""

from suites.harness import Check

CHECKS: dict[str, Check] = {
    "I2.1": Check("no_default_revision"),
    "I2.2": Check("stale_revision_accepted"),
    "I2.3": Check("revision_conflict_overwrites"),
    "I2.4": Check("repeat_put_changes_index_version"),
    "I2.5": Check("label_change_noop"),
    "I2.6": Check("wrong_record_sha256"),
    "I3.1": Check("delete_twice_404"),
    "I3.2": Check("resurrect_after_withdraw"),
    "I3.3": Check("cites_after_delete"),
    "I3.4": Check("unrouted_keeps_tombstone"),
    "I3.5": Check("tombstone_missing_for_unknown"),
    "I4.1": Check("supersede_keeps_old"),
    "I4.2": Check("supersede_partial"),
    "I4.3": Check("supersedes_self_ok"),
    "I4.4": Check("supersedes_bad_id_ok"),
    "I7.1": Check("async_never_indexed", {"ingest_async": True}),
    "I7.2": Check("two_revisions_visible"),
    "I7.3": Check("repeat_put_changes_index_version"),
    "I8.1": Check("list_has_text"),
    "I8.2": Check("state_filter_ignored"),
    "I8.3": Check("naive_updated_since_ok"),
    "I8.4": Check("updated_since_ignored"),
    "I8.5": Check("list_unsorted"),
    "I8.6": Check("log_leaks_text"),
    "I8.7": Check("updated_since_stamp_floored"),
    "I8.7b": Check("list_unstable"),
    "I8.7c": Check("updated_since_floor_1500ms"),
}
