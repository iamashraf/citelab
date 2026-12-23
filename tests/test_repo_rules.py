"""House rules that a file can break: size and punctuation."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LINES = 300
EM_DASH = chr(0x2014)


def python_files() -> list[Path]:
    return sorted(p for top in ("src", "tests") for p in (ROOT / top).rglob("*.py"))


def test_no_python_file_is_over_300_lines():
    sizes = {str(p.relative_to(ROOT)): len(p.read_text().splitlines()) for p in python_files()}
    assert {name: n for name, n in sizes.items() if n > MAX_LINES} == {}


def test_no_em_dash_in_code_or_docs():
    files = [*python_files(), *ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]
    assert [str(p.relative_to(ROOT)) for p in files if EM_DASH in p.read_text()] == []
