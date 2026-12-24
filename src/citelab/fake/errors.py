"""The one exception a route raises to answer with an error status."""


class ApiError(Exception):
    """An error reply: status, a code, and optionally the field it is about and extra headers."""

    def __init__(
        self,
        status: int,
        code: str,
        field: str | None = None,
        headers: dict[str, str] | None = None,
        extra: dict[str, int] | None = None,
    ):
        super().__init__(f"{status} {code}")
        self.status, self.code, self.field = status, code, field
        self.headers = headers or {}
        self.extra = extra or {}
        self.request_id: str | None = None

    def body(self) -> dict[str, object]:
        out: dict[str, object] = {"error": self.code}
        if self.field is not None:
            out["field"] = self.field
        if self.request_id is not None:
            out["request_id"] = self.request_id
        return {**out, **self.extra}
