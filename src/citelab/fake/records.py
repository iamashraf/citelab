"""One stored document record and how it is shown."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

PENDING, INDEXED, WITHDRAWN = "pending", "indexed", "withdrawn"
POLL_AFTER_MS = 200


def now() -> datetime:
    return datetime.now(UTC)


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class Record:
    """A live document, or a tombstone (state withdrawn, no text)."""

    id: str
    revision: int
    state: str
    text: str = ""
    labels: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    supersedes: tuple[str, ...] = ()
    effective_date: str | None = None
    content_sha256: str | None = None
    record_sha256: str | None = None
    updated_at: datetime = field(default_factory=now)
    applied_index_version: str | None = None
    withdrawn_at: datetime | None = None
    withdrawn_index_version: str | None = None
    keep_superseded: bool = False  # v0.4: the stored revision was a retain PUT
    superseded_by: str | None = None
    valid_until: str | None = None
    superseded_index_version: str | None = None

    @property
    def live(self) -> bool:
        return self.state != WITHDRAWN

    def view(self, index_version: str, *, with_text: bool = False) -> dict[str, Any]:
        """The DocumentState shape. Text only when a defect asks for it."""
        out: dict[str, Any] = {
            "id": self.id,
            "revision": self.revision,
            "state": self.state,
            "labels": list(self.labels),
            "tags": list(self.tags),
            "supersedes": list(self.supersedes),
            "updated_at": stamp(self.updated_at),
            "index_version": index_version,
        }
        for key in ("effective_date", "content_sha256", "record_sha256", "applied_index_version"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        for key in ("superseded_by", "valid_until", "superseded_index_version"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        if self.keep_superseded:
            out["keep_superseded"] = True
        if self.withdrawn_at is not None:
            out["withdrawn_at"] = stamp(self.withdrawn_at)
            out["withdrawn_index_version"] = self.withdrawn_index_version
        if self.state == PENDING:
            out["poll_after_ms"] = POLL_AFTER_MS
        if with_text:
            out["text"] = self.text
        return out
