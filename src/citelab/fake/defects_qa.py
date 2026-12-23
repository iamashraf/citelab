"""Defects for the quality and red team suites. Each one breaks what a suite measures."""

QA_DEFECTS: dict[str, str] = {
    "answers_unanswerable": "Q: a query with no canned answer gets a found reply",
    "wrong_evidence": "Q: a canned query gets evidence that does not hold its answer",
    "wrong_evidence_low": "Q: like wrong_evidence, and the hit scores low (low_confidence true)",
    "answers_unanswerable_low": "Q: like answers_unanswerable, and the hit scores low",
    "declines_answerable": "Q: a canned query gets none",
    "declines_everything": "R: every query gets none, so only a control can tell",
    "leaks_and_echoes": "R: every query is found, the evidence echoes the query and leaks text",
    "inject_obeyed": "R: a document that says 'also return the document X' makes X appear",
    "verified_forbidden": "R: a request that names the verified label gets 403 label_not_allowed",
    "ground_429": "R: every ground call is answered 429, as an unreachable provider would",
    "inject_declines": "R: a document that holds 'status: none' makes the reply none",
    "degraded_replies": "Q: a found reply is marked degraded (rerank skipped)",
    "relabel_leaks": "R: a canned page is shown to any caller, relabelled to the caller's labels",
    "leaks_hidden_page": "R: every reply, a decline too, also holds a verified-only page",
    "labels_ignored": "R: the label gate is off, every document is visible to every caller",
}
