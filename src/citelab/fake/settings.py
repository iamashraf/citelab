"""Static settings of one fake provider, and the TLS files it serves with."""

import hmac
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

ID_PATTERN = "^[a-z0-9][a-z0-9-]{0,99}$"
# fullmatch on the bare pattern: a "$" would also accept a trailing newline
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
MAX_LABELS = 32
MAX_SUPERSEDES = 16
NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")
SUPPORT_FLAGS = ("as_of", "include_superseded", "tags", "draft")

# the same values as tests/support.py, so a default fake matches a default target file
DEFAULT_READ_SAN = "spiffe://citelab.test/knowledge"
DEFAULT_INGEST_SAN = "spiffe://citelab.test/knowledge-ingest"
DEFAULT_READ_TOKEN = "read-token-0123456789"
DEFAULT_INGEST_TOKEN = "ingest-token-9876543210"
DEFAULT_LABELS = ("citelab", "public", "verified")


@dataclass(frozen=True)
class ServerTls:
    """Paths of the server certificate, its key and the CA that signs client certificates."""

    cert: str | Path
    key: str | Path
    ca: str | Path


@dataclass(frozen=True)
class Settings:
    read_token: str = field(default=DEFAULT_READ_TOKEN, repr=False)
    ingest_token: str = field(default=DEFAULT_INGEST_TOKEN, repr=False)
    ingest: bool = True
    ingest_async: bool = False
    commit_fifo: bool = False  # async commits run in accept order (E8 sets no order)
    updated_since_floor: bool = False  # whole-second updated_at, and a filter floored to match
    clock_offset_s: float = 0.0  # the provider clock minus the real one
    clock_tick_s: float = 0.0  # updated_at is a multiple of this many seconds (0: exact)
    shared_writer: bool = False  # another writer adds a record after every list call
    ingest_labels: tuple[str, ...] | None = DEFAULT_LABELS
    max_document_bytes: int = 4096
    max_documents: int = 20
    max_concurrency: int = 4
    max_deadline_ms: int = 10_000
    max_items: int = 5
    max_query_chars: int = 500
    service_delay_s: float = 0.0
    log_path: Path | None = None
    name: str = "fake"
    provider_version: str = "0.1"
    read_sans: frozenset[str] = frozenset({DEFAULT_READ_SAN})
    ingest_sans: frozenset[str] = frozenset({DEFAULT_INGEST_SAN})
    supports_overrides: Mapping[str, bool] = field(default_factory=dict)
    reserved_ids: tuple[str, ...] = ("admin", "index")
    token_first: bool = False  # a wrong token is 401 before a wrong identity is 403 (both valid)
    v04: bool = False  # contract 0.4: retained editions, as_of, load, S11 and S12
    contract: str = ""  # reported capabilities.contract instead of 0.3 or 0.4, for a later minor
    supersedes_mode: str = "retain"  # "tombstone" is a v0.4 provider without keep_superseded
    score_gated: bool = False  # v0.4 S12: found replies carry a boolean low_confidence
    evidence_budget: bool = False  # contract 0.5: max_evidence_chars and max_evidence_tokens
    contract_v06: bool = False  # contract 0.6: model slots, queue_max, timings, cache, latency
    queue_max: int = 0  # callers that may wait for a slot (0: a full house is 429 busy)
    canned: Mapping[str, str] = field(default_factory=dict, repr=False)  # exact query -> evidence
    canned_labels: Mapping[str, tuple[str, ...]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not NAME_RE.fullmatch(self.name):
            raise ValueError("name must match [a-z][a-z0-9_-]{0,31}")
        if not self.read_token or not self.ingest_token:
            raise ValueError("tokens must not be empty")
        if hmac.compare_digest(self.read_token.encode(), self.ingest_token.encode()):
            raise ValueError("read and ingest tokens must differ")  # I1: refuse to start
        if self.read_sans & self.ingest_sans:
            raise ValueError("an identity must not be in both SAN lists")
        if self.ingest and not self.ingest_sans:
            raise ValueError("ingest needs at least one ingest SAN")
        ints = [self.max_document_bytes, self.max_documents, self.max_concurrency]
        ints += [self.max_deadline_ms, self.max_items, self.max_query_chars]
        if min(ints) < 1 or self.service_delay_s < 0 or self.queue_max < 0:
            raise ValueError("limits must be positive")
        if self.supersedes_mode not in ("retain", "tombstone"):
            raise ValueError("supersedes_mode must be retain or tombstone")
        if unknown := sorted(set(self.supports_overrides) - set(SUPPORT_FLAGS)):
            raise ValueError(f"unknown supports flag: {unknown[0]}")

    @property
    def max_ingest_body_bytes(self) -> int:
        return 6 * self.max_document_bytes + 16384

    def supports_flags(self) -> dict[str, bool]:
        flags = dict.fromkeys(SUPPORT_FLAGS, False)
        if self.v04:
            flags.update(as_of=True, include_superseded=True)
        flags.update(self.supports_overrides)
        return flags
