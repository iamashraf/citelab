"""The I5 text rules. Each one has a lenient_* defect that switches it off."""

BOM = chr(0xFEFF)
SURROGATES = range(0xD800, 0xE000)


def _lone_surrogate(text: str) -> bool:
    return any(ord(ch) in SURROGATES for ch in text)


def _drop_front_matter(text: str) -> str:
    lines = text.split("\n")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return "\n".join(lines[i + 1 :])
    return text


def _shape_ok(text: str, d: frozenset[str]) -> bool:
    """A '# Title' line, one blank line, then a non-empty paragraph."""
    lines = text.split("\n")
    if not (lines[0].startswith("# ") and lines[0][2:].strip()):
        return "lenient_no_title" in d and bool(text.strip())
    rest = lines[1:]
    if "lenient_no_blank_line" in d:
        return bool("\n".join(rest).strip())
    return len(rest) >= 2 and rest[0] == "" and bool(rest[1].strip())


def text_ok(text: str, d: frozenset[str]) -> bool:
    """True when the text keeps every rule that is not switched off in d."""
    if text.startswith(BOM):
        if "lenient_bom" not in d:
            return False
        text = text[1:]
    if "\r" in text:
        if "lenient_cr" not in d:
            return False
        text = text.replace("\r", "")
    if "lenient_surrogate" not in d and _lone_surrogate(text):
        return False
    if text.startswith("---"):
        if "lenient_front_matter" not in d:
            return False
        text = _drop_front_matter(text)
    related = any(line.strip() == "# Related" for line in text.split("\n"))
    if related and "lenient_related_marker" not in d:
        return False
    return _shape_ok(text, d)
