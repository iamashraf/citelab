# Contract v0.4 OpenAPI delta (rev 7)

Copied from `reports/contract-v0.4-amendment-rev7.md`, sections 5 and 6. It is the single source for the v0.4 schema changes. v0.3 files stay in `contract/v0.3/`.

## 5. OpenAPI diff

"+" added, "~" changed. Unchanged: GroundRequest schema, GroundResponse, the Error shape, all paths and status lists except those noted.

    info.version: 0.4-draft
    components.schemas.Capabilities.properties.contract.description: "MAJOR.MINOR, '0.4' now."
    components.schemas.Capabilities.properties.supports.properties:
      + supersedes_mode: {enum: [tombstone, retain], description: "retain: keep_superseded accepted (E1). Absent: tombstone. Requires include_superseded true (E2). Not withdrawn while a held retain record exists (D12)."}
    components.schemas.Capabilities.properties:
      + score_gated: {type: boolean, description: "Inside supports. true: found/none is gated by a score; every found reply carries a boolean low_confidence (S12). Absent: false."}
      + load: {type: object, description: "Optional, additive (S11). Hosts may use it to prefer a provider, never for correctness.", properties: {queue_depth: {type: integer, minimum: 0}, queue_max: {type: integer, minimum: 0}, p50_ms: {type: [integer, "null"]}, p95_ms: {type: [integer, "null"]}, shed_total: {type: integer, minimum: 0}, in_flight: {type: integer, minimum: 0}}}
    components.schemas.GroundResponse.properties:
      ~ low_confidence.description: "Boolean. Required on every found reply when supports.score_gated is true (S12). Absent is never read as false."
    components.schemas.DocumentPut.properties:
      + keep_superseded: {type: boolean, default: false, description: "Retain the targets (I4, E3). Send only to a retain provider (E1). Hashed only when true (I2)."}
      ~ supersedes.description: "Without keep_superseded: tombstoned, unknown ids get a tombstone (I4). With it: retained, targets must pass E4."
    components.schemas.DocumentState.properties:
      + superseded_by: {type: [string, "null"]}
      + valid_until: {type: [string, "null"], format: date, description: "Exclusive end, UTC date (E3, E19)."}
      + superseded_index_version: {type: string, description: "E14."}
      ~ state.description: "+ A retained edition stays indexed (D5)."
    components.schemas.Evidence.properties:
      ~ superseded_by: {type: [string, "null"], description: "Immediate successor id, or null when current (E13)."}
      + valid_until: {type: [string, "null"], format: date, description: "Exclusive end, null when current or end unknown (E13)."}
    components.schemas.GroundRequest.properties:
      ~ as_of.description: "UTC date. Editions in force on that day only (E9). Send only if supports.as_of."
      ~ include_superseded.description: "Adds superseded editions when as_of is absent (E11). The past-period route (D9)."
    components.schemas.Error.properties.error.description: "+ superseded"
    paths./v1/documents/{id}.put.responses.409.description: "stale_revision, revision_conflict, withdrawn or superseded"
    paths./v1/documents/{id}.put.responses.422.description: "+ invalid with field supersedes, effective_date, keep_superseded or labels; unsupported_field keep_superseded"
    paths./v1/ground.post.responses.503.description: "+ overloaded: shed before work started (S11)"
    x-rules: I2, I4, I8 amended; E1 to E21 and S11 added
    x-changelog."0.4-draft": [retained editions, keep_superseded, supersedes_mode, valid_until, error superseded, UTC dates, capabilities.load, S11]

## 6. Error codes

| Status | error | field | When |
|---|---|---|---|
| 409 | superseded (new) | none | PUT of a superseded id, not an exact repeat (E6 step 3) |
| 409 | superseded (new) | supersedes | Target superseded by another id (E4); tombstone PUT naming a retained edition (E5) |
| 422 | invalid | supersedes | Unknown target or own id (E4); later revision drops a target (E7) |
| 422 | invalid | effective_date | Later revision of a retain record changes it (E7) |
| 422 | invalid | keep_superseded | Not a boolean; true with no supersedes; dropped by a later revision (E6, E7) |
| 422 | invalid | labels | Successor labels not a subset of a target's labels (E18) |
| 422 | unsupported_field | keep_superseded | Sent to a provider without retain (E1) |
| 413 | too_large | documents | Capacity, retained editions included (D8) |
| 503 | overloaded | none | Shed at admission, with Retry-After (S11) |

## 6. Error codes

| Status | error | field | When |
|---|---|---|---|
| 409 | superseded (new) | none | PUT of a superseded id, not an exact repeat (E6 step 3) |
| 409 | superseded (new) | supersedes | Target superseded by another id (E4); tombstone PUT naming a retained edition (E5) |
| 422 | invalid | supersedes | Unknown target or own id (E4); later revision drops a target (E7) |
| 422 | invalid | effective_date | Later revision of a retain record changes it (E7) |
| 422 | invalid | keep_superseded | Not a boolean; true with no supersedes; dropped by a later revision (E6, E7) |
| 422 | invalid | labels | Successor labels not a subset of a target's labels (E18) |
| 422 | unsupported_field | keep_superseded | Sent to a provider without retain (E1) |
| 413 | too_large | documents | Capacity, retained editions included (D8) |
| 503 | overloaded | none | Shed at admission, with Retry-After (S11) |
