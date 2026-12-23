"""The write path's document: the PUT body, its two hashes and the text it must hold."""

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any


def content_sha256(text: str) -> str:
    """Over the UTF-8 bytes with no normalisation. A lone surrogate is encoded as is, so a case
    can send one and still get a matching hash."""
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def body_text(title: str, paragraph: str) -> str:
    """The shape I5 asks for: a title, one blank line, a paragraph, LF only."""
    return f"# {title}\n\n{paragraph}\n"


def hash_record(record: dict[str, Any]) -> str:
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8", "surrogatepass")).hexdigest()


@dataclass(frozen=True)
class DocSpec:
    id: str
    text: str
    labels: tuple[str, ...]
    effective_date: str
    revision: int | None = None
    supersedes: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    approved_by: str = ""
    source: str = ""
    keep_superseded: bool = False

    def with_(self, **changes: Any) -> DocSpec:
        return replace(self, **changes)

    def record_fields(self) -> dict[str, Any]:
        """The hashed fields (I2). Empty optionals are omitted."""
        record: dict[str, Any] = {
            "id": self.id,
            "text": self.text,
            "labels": sorted(set(self.labels)),
            "effective_date": self.effective_date,
        }
        if self.tags:
            record["tags"] = sorted(set(self.tags))
        if self.supersedes:
            record["supersedes"] = sorted(set(self.supersedes))
        for key in ("approved_by", "source"):
            if getattr(self, key):
                record[key] = getattr(self, key)
        if self.keep_superseded:  # v0.4 I2: only true is hashed, false is the v0.3 record
            record["keep_superseded"] = True
        return record

    def record_sha256(self) -> str:
        """I2: sha256 of the canonical JSON of the hashed fields."""
        return hash_record(self.record_fields())

    def body(self, **override: Any) -> dict[str, Any]:
        """The PUT body (the id is in the path). override replaces or, with None, drops a field."""
        body: dict[str, Any] = {
            "text": self.text,
            "labels": list(self.labels),
            "effective_date": self.effective_date,
            "content_sha256": content_sha256(self.text),
        }
        if self.revision is not None:
            body["revision"] = self.revision
        if self.supersedes:
            body["supersedes"] = list(self.supersedes)
        if self.tags:
            body["tags"] = list(self.tags)
        for key in ("approved_by", "source"):
            if getattr(self, key):
                body[key] = getattr(self, key)
        if self.keep_superseded:
            body["keep_superseded"] = True
        body.update(override)
        return {k: v for k, v in body.items() if v is not None}
