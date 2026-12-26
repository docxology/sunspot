"""Committed manuscript figure must exist and resolve from the Markdown link."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_archived_example_figure_link_resolves() -> None:
    section = ROOT / "docs" / "manuscript" / "03_archived_example.md"
    text = section.read_text(encoding="utf-8")
    targets = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
    assert targets == ["figures/archived-author-ssn-scatter.png"]
    figure = section.parent / targets[0]
    assert figure.is_file() and figure.stat().st_size > 0
    source = ROOT / "report" / "docxology" / "ssn" / "scatter.png"
    assert figure.read_bytes() == source.read_bytes()
