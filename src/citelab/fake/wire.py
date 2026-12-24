"""The request and reply a route sees. Only server.py touches the socket."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message
from typing import Any

from citelab.fake.errors import ApiError

DRAIN_CAP = 8 << 20


@dataclass
class Reply:
    status: int
    body: dict[str, Any] | str
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class Req:
    method: str
    path: str
    query: dict[str, str]
    headers: Message
    sans: tuple[str, ...]
    has_cert: bool
    read: Callable[[int], bytes]
    length: int | None  # None: the Content-Length header is not a number
    unread: int = 0
    gone: Callable[[], bool] = lambda: False  # the client has hung up

    def __post_init__(self) -> None:
        self.unread = self.length or 0

    def read_json(self, limit: int) -> Any:
        """Check Content-Type (415) and size (413, before reading), then parse (400)."""
        if self.headers.get_content_type() != "application/json":
            raise ApiError(415, "unsupported_media_type")
        if self.length is None:
            raise ApiError(400, "invalid_json")
        if self.length > limit:
            raise ApiError(413, "too_large", "body")
        raw = self.read(self.length)
        self.unread = 0
        try:
            return json.loads(raw)
        except ValueError, RecursionError:
            raise ApiError(400, "invalid_json") from None

    def drain(self) -> None:
        """Discard a body no route read, so closing the socket cannot reset the reply."""
        left = min(self.unread, DRAIN_CAP)
        while left > 0:
            chunk = self.read(min(left, 65536))
            if not chunk:
                break
            left -= len(chunk)
