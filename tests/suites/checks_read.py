"""Each read case with the deliberately broken provider it must fail against."""

from suites.harness import Check

OVERLOAD = {"service_delay_s": 0.3, "max_concurrency": 1}

CHECKS: dict[str, Check] = {
    "B1.1": Check("unknown_field_rejected"),
    "B1.2": Check("narrowing_ignored"),
    "B3.1": Check("none_without_reason"),
    "B3.2": Check("sha_mismatch_evidence"),
    "B3.3": Check("long_query_found"),
    "B4.1": Check("duplicate_evidence_ids"),
    "B4.2": Check("unstable_evidence_ids"),
    "B4.3": Check("duplicate_evidence_ids"),
    "B5.1": Check("bad_contract_version"),
    "S3.1": Check("no_index_version"),
    "S8.1": Check("notes_not_list"),
    "S1.1": Check("error_body_not_json"),
    "S1.2": Check("shed_without_retry_after", OVERLOAD),
    "S2.1": Check("max_items_rejected"),
    "S2.2": Check("shed_as_500", OVERLOAD),
    "S2.3": Check("max_items_not_clamped", {"max_items": 1}),
    "S9.1": Check("late_reply"),
    "S9.2": Check("big_deadline_rejected"),
    "S10.1": Check("no_trace_log"),
    "S10.2": Check("long_request_id"),
}
