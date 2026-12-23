"""Checks of a PUT body, in the order a client should meet them (I2, I5, I6). Nothing is stored."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from citelab.documents import DocSpec, content_sha256
from citelab.fake.errors import ApiError
from citelab.fake.settings import (
    ID_RE,
    LABEL_RE,
    MAX_LABELS,
    MAX_SUPERSEDES,
    Settings,
)
from citelab.fake.textrules import text_ok

DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class Put:
    spec: DocSpec
    revision: int
    content_sha256: str
    record_sha256: str


def invalid(field: str | None) -> ApiError:
    return ApiError(422, "invalid", field)


def _text(value: Any, cfg: Settings, d: frozenset[str]) -> str:
    if not isinstance(value, str):
        raise invalid("text")
    if "no_size_limit" not in d and len(value.encode("utf-8", "surrogatepass")) > (
        cfg.max_document_bytes
    ):
        raise ApiError(413, "too_large", "text")
    if not text_ok(value, d):
        raise invalid("text")
    return value


def _labels(value: Any, cfg: Settings, d: frozenset[str]) -> tuple[str, ...]:
    if not isinstance(value, list) or (not value and "empty_labels_ok" not in d):
        raise invalid("labels")
    if len(value) > MAX_LABELS or not all(
        isinstance(x, str) and LABEL_RE.fullmatch(x) for x in value
    ):
        raise invalid("labels")
    allowed = cfg.ingest_labels
    if allowed is not None and "ingest_labels_ignored" not in d and not set(value) <= set(allowed):
        raise ApiError(403, "label_not_allowed", "labels")
    return tuple(value)


def _date(value: Any, d: frozenset[str], today: date) -> str:
    if "no_date_check" in d and isinstance(value, str):
        return value
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise invalid("effective_date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise invalid("effective_date") from None
    if parsed > today + timedelta(days=0 if "tomorrow_rejected" in d else 1):
        raise invalid("effective_date")
    return value


def _sha(value: Any, text: str, d: frozenset[str]) -> str:
    actual = content_sha256(text)
    if "no_sha_check" in d:
        return actual
    if not isinstance(value, str):
        raise invalid("content_sha256")
    if value != actual:
        raise ApiError(422, "sha_mismatch", "content_sha256")
    return actual


def _revision(value: Any, d: frozenset[str]) -> int:
    if value is None:
        return 0 if "no_default_revision" in d else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise invalid("revision")
    return value


def _supersedes(value: Any, doc_id: str, d: frozenset[str]) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or len(value) > MAX_SUPERSEDES:
        raise invalid("supersedes")
    for old in value:
        if not isinstance(old, str) or not (ID_RE.fullmatch(old) or "supersedes_bad_id_ok" in d):
            raise invalid("supersedes")
        if old == doc_id and "supersedes_self_ok" not in d:
            raise invalid("supersedes")
    return tuple(value)


def _tags(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(
        isinstance(x, str) and x and not re.search(r"[\s,]", x) for x in value
    ):
        raise invalid("tags")
    return tuple(value)


def check_id(doc_id: str, cfg: Settings, d: frozenset[str]) -> None:
    if "no_id_check" in d:
        return
    if not ID_RE.fullmatch(doc_id) or doc_id in cfg.reserved_ids:
        raise invalid("id")


def _optional_text(body: dict, name: str) -> str:
    value = body.get(name, "")
    if not isinstance(value, str):
        raise invalid(name)
    return value


def parse_put(doc_id: str, body: Any, cfg: Settings, d: frozenset[str]) -> Put:
    """Validate a decoded PUT body for doc_id. Raises ApiError, never stores."""
    if not isinstance(body, dict):
        raise invalid(None)
    check_id(doc_id, cfg, d)
    text = _text(body.get("text"), cfg, d)
    labels = _labels(body.get("labels"), cfg, d)
    effective = _date(body.get("effective_date"), d, datetime.now(UTC).date())
    sha = _sha(body.get("content_sha256"), text, d)
    revision = _revision(body.get("revision"), d)
    spec = DocSpec(
        doc_id,
        text,
        labels,
        effective,
        revision,
        _supersedes(body.get("supersedes"), doc_id, d),
        _tags(body.get("tags")),
        _optional_text(body, "approved_by"),
        _optional_text(body, "source"),
    )
    hashed = spec.with_(labels=()) if "wrong_record_sha256" in d else spec
    return Put(spec, revision, sha, hashed.record_sha256())
