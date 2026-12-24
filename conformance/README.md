# Conformance fixtures

Provider evidence text paired with the figures a consumer must still show its model. A consumer that trims or rewrites evidence runs each fixture through its own path. The fictional bank in the corpus has a name that matches no consumer.

## File format

`evidence-figures.json` holds `{format, fixtures[]}`. The schema is `evidence-figures.schema.json`.

| Field | Meaning |
|---|---|
| `id` | Stable fixture id, `C001` and up |
| `question` | The question as a caller asks it |
| `evidence_text` | What a provider returned for it, verbatim |
| `expect` | Strings that must survive in the text the model sees |
| `document_id` | Provider document id (informational) |
| `source` | Id of the citelab question it came from |

## Run a fixture

1. Take `question` and `evidence_text`.
2. Pass them through the consumer's trimming and prompt building.
3. Read the text the model would see.
4. Fail unless every `expect` string is in it. Compare case folded with spaces squeezed. A figure does not match inside a longer number.

## Add a fixture

Capture the reply from a live provider and keep `evidence_text` as returned. Keep only fixtures whose evidence holds `expect`. Never edit the text.

## Not covered

Provider retrieval, model answers and which section a provider picks.
