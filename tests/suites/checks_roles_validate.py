"""One deliberately broken provider per case: the case passes on a good fake and fails on this."""

from suites.harness import Check

CHECKS: dict[str, Check] = {
    "I1.1": Check("read_on_write_allowed"),
    "I1.2": Check("write_on_read_allowed"),
    "I1.3": Check("read_token_on_write_ok"),
    "I1.4": Check("write_token_on_read_ok"),
    "I1.5": Check("any_cert_ok"),
    "I1.6": Check("no_client_cert_ok"),
    "I1.7": Check("no_token_ok"),
    "I1.8": Check("ingest_off_wrong_status", {"ingest": False}),
    "S-limits-pattern": Check("unanchored_id_pattern"),
    "I5.1": Check("no_id_check"),
    "I5.2.no_title": Check("lenient_no_title"),
    "I5.2.no_blank_line": Check("lenient_no_blank_line"),
    "I5.2.front_matter": Check("lenient_front_matter"),
    "I5.2.related_marker": Check("lenient_related_marker"),
    "I5.2.cr": Check("lenient_cr"),
    "I5.2.bom": Check("lenient_bom"),
    "I5.2.surrogate": Check("lenient_surrogate"),
    "I5.3": Check("no_sha_check"),
    "I5.4.two_days_ahead": Check("no_date_check"),
    "I5.4.week_form": Check("no_date_check"),
    "I5.4.tomorrow": Check("tomorrow_rejected"),
    "I5.5": Check("no_size_limit"),
    "I5.6": Check("no_doc_cap"),
    "I5.7": Check("dry_run_stores"),
    "I5.8": Check("no_body_limit"),
    "I6.1": Check("empty_labels_ok"),
    "I6.2": Check("ingest_labels_ignored"),
    "I6.3": Check("labels_any"),
}
