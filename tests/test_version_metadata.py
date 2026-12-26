"""Release metadata must agree across pyproject, citation, changelog, and REUSE."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from sunspot import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_consistent_across_metadata() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    assert __version__ == version
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert re.search(rf'^version:\s*"?{re.escape(version)}"?$', citation, re.MULTILINE)
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"^##\s+\[?([^\]\s]+)\]?", changelog, re.MULTILINE)
    released = [heading for heading in headings if heading.lower() != "unreleased"]
    assert released[0] == version


def test_license_and_reuse_metadata_match_project() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "MIT"
    reuse = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))
    assert reuse["SPDX-PackageName"] == project["name"]
    assert reuse["SPDX-PackageVersion"] == project["version"]
    assert reuse["SPDX-PackageDownloadLocation"] == "https://github.com/docxology/sunspot"
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert (ROOT / "LICENSES" / "MIT.txt").read_text(encoding="utf-8") == license_text
