"""README must document install, quick start, and verification commands."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_documents_install_quickstart_and_verification() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    headings = ("## Install", "## Quick start", "## Verification", "## Testing and verification")
    for heading in headings:
        assert heading in text
    for command in (
        "uv sync --locked --all-groups",
        "sunspot --help",
        "sunspot correlate --help",
        "ruff check src tests scripts",
        "pytest -q -m 'not integration'",
        "pytest -q -m integration",
    ):
        assert command in text
    assert "(docs/api/README.md)" in text
    assert "(docs/verification.md)" in text
