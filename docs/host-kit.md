# Host kit

`src/citelab/hostkit` is a host-side client and router for the provider contract. Only `tests/hostkit` runs it. The citelab suites do not.

## Modules

| Module | What it does |
|---|---|
| `client.py` | `GroundClient`: `POST /v1/ground` and `GET /v1/capabilities` over mTLS. Caps the body at 1 MiB. Keeps `Retry-After` from 429 and 503. |
| `router.py` | `Router`: primary, fallback and shadow providers. A primary's `none` is final unless it is transient or degraded. `Breaker` opens after 3 failures in a row and lets one probe through after a cooldown. |
| `verify.py` | `verify`: every figure and quoted span of a sentence must occur in the evidence texts. |
| `wire.py` | Parses and checks replies and capabilities. Builds traceparent headers. |
| `results.py` | `Result` and the three errors: unavailable, rejected, contract mismatch. |
| `fakes.py` | Host-side `FakeProvider` with 27 fault modes (5xx, 429, malformed, oversize and others). |

## Host cases

The contract suites list the host rows and skip them with "host case, not run": E-32, E-33, E-42 to E-44, E-56 to E-61, E-70 and V6-10. The hostkit tests cover the host side of B1, B2, S2, S3 and S10 (see `docs/coverage-v0.3.md`). These tests are not mapped to the E and V ids one by one.

## Server-side FakeProvider modes

`src/citelab/fake` is a different fake: a server that citelab suites run against. Each mode seeds defects, and each case must fail against one.

| Mode | Defect module | Seeded defects |
|---|---|---|
| Contract v0.3 (default) | `defects.py` | 77 |
| Contract v0.4 (`v04`) | `defects_v04.py` | 57 |
| Contract v0.5 (`evidence_budget`) | `defects_v05.py` | 17 |
| Contract v0.6 (`contract_v06`) | `defects_v06.py` | 15 |
| Quality and red team (`canned` answers) | `defects_qa.py` | 15 |

Each later contract mode includes the earlier ones. The counts are the entries of each `*_DEFECTS` dict.
