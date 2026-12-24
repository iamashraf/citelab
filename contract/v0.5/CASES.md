# Conformance cases (contract v0.5, draft)

Source for the future `--suite contract-v0.5`. Every case runs only when `capabilities.supports.evidence_budget` is true. Otherwise a runner skips it, except V5-13. Rules are in `openapi-delta.md`. Case ids V5-1 to V5-13 are stable.

## Cases

Fixtures: Q is a question the provider answers from one document D (a seeded document, or a scratch document written for V5-9). G is a string that the provider's answer for Q must show. B is the small budget, 320 characters. "No budget" means neither `max_evidence_chars` nor `max_evidence_tokens` is sent.

| Id | Setup | Request | Expected |
|---|---|---|---|
| V5-1 | none | GET /v1/capabilities | `supports.evidence_budget` is a boolean. When true, `limits.evidence_chars_per_token` is an integer of at least 1. `contract` is "0.5" or later, major 0 |
| V5-2 | Q | ground Q, no budget | A found reply has no `evidence_truncated` and no `exceeds_budget` on any item |
| V5-3 | Q cites one document | ground Q with `max_evidence_chars` of `limits.max_item_chars` | Same document id as without a budget. The item text equals the no budget text. `evidence_truncated` false, `exceeds_budget` false |
| V5-4 | Q | ground Q with `max_evidence_chars` B | Every item text has at most B characters unless its `exceeds_budget` is true. `evidence_truncated` and `exceeds_budget` are booleans. G is in the text of the first item |
| V5-5 | Q | ground Q with `max_evidence_chars` 1 | The reply is found. The first item text is not empty, `exceeds_budget` and `evidence_truncated` are true, and G is in the text. Later items are left out |
| V5-6 | Q | ground Q with `max_evidence_tokens` t; then `max_evidence_chars` of t times `limits.evidence_chars_per_token`; then both fields with a larger chars value | The first two replies carry the same text. In the third, the smaller budget applies |
| V5-7 | none | ground any question with `max_evidence_chars` set to 0, -1, 1.5, "10", true, null; the same for `max_evidence_tokens` | Each is 422 invalid with the field name. A request with only a valid budget is 200 |
| V5-8 | a question that cites two or more documents | ground it with `max_evidence_chars` B | The text lengths of all items add up to at most B, unless the first item has `exceeds_budget` true. Then no other item is returned. A left out item adds the note "truncated" |
| V5-9 | scratch: PUT a document longer than B with Q's answer in a later paragraph | ground Q with `max_evidence_chars` B | Each item text is a contiguous substring of that document's normalised text and contains G |
| V5-10 | Q | ground Q with no budget, then with B | For each item, `sha256` is the sha256 of the `text` returned in that reply. Under B it differs from the no budget value when the text differs. `id` and `document_id` are unchanged |
| V5-11 | Q | ground Q with no budget, with B and with 1 | The same `found` status. The same first `document_id` in all three |
| V5-12 | E-03 lineage, A superseded by B | ground Q with `include_superseded` and B | Each edition item is sized on its own text. `superseded_by` and `valid_until` are as without a budget |
| V5-13 | provider with `supports.evidence_budget` false or absent | ground Q with `max_evidence_chars` B | 200 with the no budget reply, or 422 unsupported_field with field `max_evidence_chars`. Never a failure of another kind. No `evidence_truncated` field is expected |
