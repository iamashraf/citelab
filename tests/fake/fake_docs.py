"""Documents and requests the fake tests send."""

from typing import Any

from citelab.documents import DocSpec, body_text
from fake.fake_client import Client, Resp

LABELS = ("public", "verified")
FEE = "The late payment fee is twelve pounds per month for credit cards."
BAD_TEXT = {
    "no_title": "Plain text\n\nA paragraph.\n",
    "no_blank_line": "# Title\nA paragraph.\n",
    "two_blank_lines": "# Title\n\n\nA paragraph.\n",
    "no_paragraph": "# Title\n\n",
    "title_only": "# Title",
    "front_matter": "---\ntitle: x\n---\n# Title\n\nA paragraph.\n",
    "related_marker": "# Title\n\nA paragraph.\n\n# Related\n",
    "cr": "# Title\r\n\r\nA paragraph.\r\n",
    "bom": chr(0xFEFF) + "# Title\n\nA paragraph.\n",
    "lone_surrogate": "# Title\n\nA " + chr(0xD800) + " paragraph.\n",
    "empty": "",
}

QUERY = "what is the late payment fee for credit cards"


def doc(
    doc_id: str = "fees-cards",
    title: str = "Card fees",
    paragraph: str = FEE,
    labels: tuple[str, ...] = LABELS,
    date: str = "2026-01-01",
    **kw: Any,
) -> DocSpec:
    return DocSpec(doc_id, body_text(title, paragraph), labels, date, **kw)


def put(client: Client, spec: DocSpec, query: str = "", **override: Any) -> Resp:
    return client.put(f"/v1/documents/{spec.id}{query}", spec.body(**override))


def ground(client: Client, query: str = QUERY, labels: Any = LABELS, **extra: Any) -> Resp:
    body = {"query": query, "labels": list(labels), "deadline_ms": 5000, **extra}
    return client.post("/v1/ground", {k: v for k, v in body.items() if v is not None})
