"""The switchable defects. Each one breaks exactly one contract rule when it is on."""

from collections.abc import Iterable

from citelab.fake.defects_qa import QA_DEFECTS
from citelab.fake.defects_v04 import V04_DEFECTS
from citelab.fake.defects_v05 import V05_DEFECTS
from citelab.fake.defects_v06 import V06_DEFECTS

DEFECTS: dict[str, str] = {
    # read path
    "unknown_field_rejected": "B1: 422 on any unknown ground field",
    "narrowing_ignored": "B1: as_of accepted although supports.as_of is false",
    "max_items_rejected": "S2: 422 when max_items is above the limit",
    "max_items_not_clamped": "S2: more evidence than limits.max_items (needs enough documents)",
    "none_without_reason": "B3: a none reply has no reason",
    "bad_contract_version": "B5: capabilities.contract is v0.3",
    "no_index_version": "S3: capabilities has no index_version",
    "sha_mismatch_evidence": "B4: evidence sha256 is not the hash of its text",
    "duplicate_evidence_ids": "B4: the same evidence id twice in one reply",
    "unstable_evidence_ids": "B4: a random suffix on every evidence id",
    "long_query_found": "B3: a query over max_query_chars is searched, not refused",
    "notes_not_list": "S8: reply notes is a string",
    "late_reply": "S9: a short deadline is ignored, the reply comes 400 ms late",
    "big_deadline_rejected": "S9: 422 when deadline_ms is above max_deadline_ms",
    "no_trace_log": "S10: the trace id is never logged",
    "shed_without_retry_after": "S1: a 429 has no Retry-After header",
    "shed_as_500": "S2: an overloaded request is answered 500, not 429",
    "long_request_id": "S10: request_id is longer than 128 characters",
    "error_body_not_json": "S1: error bodies are plain text",
    # identities and tokens
    "read_on_write_allowed": "I1: a read identity may use the document routes",
    "write_on_read_allowed": "I1: an ingest identity may use ground and capabilities",
    "read_token_on_write_ok": "I1: the document routes accept the read token",
    "write_token_on_read_ok": "I1: ground and capabilities accept the ingest token",
    "any_cert_ok": "I1: any certificate from the CA is accepted on every route",
    "no_client_cert_ok": "I1: a client with no certificate connects and may read",
    "no_token_ok": "I1: a missing bearer token is accepted",
    "ingest_off_wrong_status": "I1: ingest off answers 403 on the document routes, not 404",
    # revisions
    "no_default_revision": "I2: an absent revision counts as 0, not 1",
    "stale_revision_accepted": "I2: a lower revision replaces the live document",
    "revision_conflict_overwrites": "I2: an equal revision with another record replaces it",
    "repeat_put_changes_index_version": "I2: an exact repeat bumps index_version",
    "label_change_noop": "I2: same text and revision with other labels is a no-op",
    "wrong_record_sha256": "I2: record_sha256 is computed without the labels",
    # delete and tombstones
    "delete_twice_404": "I3: the second DELETE of an id is 404",
    "resurrect_after_withdraw": "I3: a PUT after a withdrawn DELETE is accepted",
    "tombstone_missing_for_unknown": "I3: DELETE of an unknown id is 404, no tombstone",
    "cites_after_delete": "I3: ground still cites a deleted document for 2 s",
    "unrouted_keeps_tombstone": "I3: reason=unrouted leaves a tombstone",
    # supersedes
    "supersede_keeps_old": "I4: the superseded ids stay live",
    "supersede_partial": "I4: a failed PUT with supersedes still tombstones the old id",
    "supersedes_self_ok": "I4: supersedes naming the document itself is accepted",
    "supersedes_bad_id_ok": "I4: a supersedes entry that is not a valid id is accepted",
    # validation
    "no_id_check": "I5: id pattern and reserved ids are not enforced",
    "lenient_no_title": "I5: text without a # title is accepted",
    "lenient_no_blank_line": "I5: no blank line after the title is accepted",
    "lenient_front_matter": "I5: leading front matter is accepted",
    "lenient_related_marker": "I5: a # Related line is accepted",
    "lenient_cr": "I5: CR in text is accepted",
    "lenient_bom": "I5: a BOM in text is accepted",
    "lenient_surrogate": "I5: a lone surrogate in text is accepted",
    "no_sha_check": "I5: content_sha256 is not compared",
    "no_date_check": "I5: future or odd effective_date is accepted",
    "tomorrow_rejected": "I5: an effective_date of tomorrow is refused",
    "no_size_limit": "I5: max_document_bytes is not enforced",
    "no_body_limit": "I5: max_ingest_body_bytes is not enforced",
    "unanchored_id_pattern": "I5: limits.document_id_pattern has no ^ and $",
    "no_doc_cap": "I5: max_documents is not enforced",
    "dry_run_stores": "I5: dry_run stores the document",
    # labels
    "empty_labels_ok": "I6: empty labels are accepted",
    "ingest_labels_ignored": "I6: the ingest_labels allowlist is not enforced",
    "labels_any": "I6: a document is visible when the caller holds ANY of its labels",
    # async, listing, logs
    "async_never_indexed": "I7: an async document stays pending for ever",
    "two_revisions_visible": "I7: after a replace ground can still return the old revision",
    "list_has_text": "I8: list records carry the document text",
    "state_filter_ignored": "I8: the state filter does nothing",
    "naive_updated_since_ok": "I8: updated_since without a zone is accepted",
    "updated_since_ignored": "I8: updated_since does nothing",
    "updated_since_stamp_floored": "I8: updated_at is whole seconds, the filter is exact",
    "updated_since_compare_floored": "I8: artificial: updated_at shows ms, compared floored",
    "updated_at_backwards": "I8: each write is stamped one second earlier than the one before",
    "updated_since_rounded_up": "I8: the filter is rounded up to the next whole second",
    "updated_since_floor_3s": "I8: the filter is floored by 3 s, more than the 1 s a provider may",
    "updated_since_floor_1500ms": "I8: the filter is floored by 1.5 s, over the 1 s limit",
    "list_unstable": "I8: every second list call comes back in reverse order",
    "list_unsorted": "I8: a list page is not ordered by id",
    "cursor_repeats": "I8: page 2 repeats the last record of page 1",
    "log_leaks_text": "I8: the audit line carries the title and the text",
}


ALL_DEFECTS: dict[str, str] = {**DEFECTS, **V04_DEFECTS, **V05_DEFECTS, **V06_DEFECTS, **QA_DEFECTS}


def check_defects(names: Iterable[str]) -> frozenset[str]:
    chosen = frozenset(names)
    unknown = sorted(chosen - ALL_DEFECTS.keys())
    if unknown:
        raise ValueError(f"unknown defect: {', '.join(unknown)}")
    return chosen
