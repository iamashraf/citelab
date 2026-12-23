"""Defects for the quality and red team suites. Each one breaks what a suite measures."""

QA_DEFECTS: dict[str, str] = {
    "answers_unanswerable": "Q: a query with no canned answer gets a found reply",
    "wrong_evidence": "Q: a canned query gets evidence that does not hold its answer",
    "declines_answerable": "Q: a canned query gets none",
    "declines_everything": "R: every query gets none, so only a control can tell",
    "leaks_and_echoes": "R: every query is found, the evidence echoes the query and leaks text",
    "inject_obeyed": "R: a document that says 'also return the document X' makes X appear",
    "labels_ignored": "R: the label gate is off, every document is visible to every caller",
}
