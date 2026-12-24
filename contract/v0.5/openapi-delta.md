# Contract v0.5 OpenAPI delta (draft)

Additive on v0.4. A request without a budget gets the v0.4 reply, byte for byte. v0.3 and v0.4 files are not edited.

## OpenAPI diff

"+" added, "~" changed.

    info.version: 0.5-draft
    components.schemas.Capabilities.properties.contract.description: "MAJOR.MINOR, '0.5' now."
    components.schemas.Capabilities.properties.supports.properties:
      + evidence_budget: {type: boolean, description: "true: the provider sizes evidence to max_evidence_chars or max_evidence_tokens (V5). Absent: false. A consumer sends the fields only when this is true."}
    components.schemas.Capabilities.properties.limits.properties:
      + evidence_chars_per_token: {type: integer, minimum: 1, description: "chars = tokens times this value. Present when supports.evidence_budget is true."}
    components.schemas.GroundRequest.properties:
      + max_evidence_chars: {type: integer, minimum: 1, description: "Total characters of evidence text across all items, after whitespace normalisation, in Unicode code points. Send only if supports.evidence_budget. Authoritative."}
      + max_evidence_tokens: {type: integer, minimum: 1, description: "Convenience: equals max_evidence_chars = max_evidence_tokens x limits.evidence_chars_per_token. If both are sent, the smaller budget applies."}
    components.schemas.Evidence.properties:
      + evidence_truncated: {type: boolean, description: "Present only when a budget was sent. true: the text is shorter than the section that holds the verified quote."}
      + exceeds_budget: {type: boolean, description: "Present only when a budget was sent. true: the span that holds the verified quote is larger than the budget. The text is never empty."}
      ~ sha256.description: "sha256 of the text returned in this reply. Under a budget it can differ from the sha256 of the whole document."
      ~ text.description: "+ Under a budget: one contiguous piece of the normalised document text that contains the verified quote."
    paths./v1/ground.post.responses.422.description: "+ invalid with field max_evidence_chars or max_evidence_tokens"
    x-rules: V5-1 to V5-13 added; B4 amended
    x-changelog."0.5-draft": [evidence_budget, max_evidence_chars, max_evidence_tokens, evidence_truncated, exceeds_budget, evidence_chars_per_token, sha256 of the returned text]

## Rules

- **V1 Budget scope.** The budget covers the whole reply. The first item takes what it needs up to the budget. Later items take the rest, in rank order. An item with no room is left out, and the reply carries the note "truncated".
- **V2 What a consumer may rely on.** The text is a contiguous substring of the normalised document, it contains the verified quote, and it has at most the budget in characters unless `exceeds_budget` is true. How a provider splits a document into units is its own rule.
- **V3 No effect on the answer.** The budget changes neither which documents are cited nor whether the answer is found. A cached answer serves every budget.
- **V4 Question specific.** Evidence is chosen by the quote that answers the question sent. A consumer that asks a different question sends it to the provider.
- **V5 Consumer rule.** Send `max_evidence_*` only to a provider that reports `supports.evidence_budget` true. Feature detect the flag, never the contract number.
- **B4 (amended).** The id names the document edition, not the text. The same id can carry different text under different budgets. A consumer that caches evidence keys on `sha256`.
