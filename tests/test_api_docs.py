"""Exercise the offline API generator without importing the example package."""

import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("layout", ["src", "."])
def test_module_labels_start_at_the_importable_package(tmp_path: Path, layout: str) -> None:
    package = tmp_path / layout / "example"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "sample.py").write_text("raise AssertionError()", encoding="utf-8")
    script = Path(__file__).parents[1] / "scripts" / "build_api_docs.py"
    output = subprocess.check_output(
        [sys.executable, "-B", str(script), "--root", str(tmp_path), "--package", "example"],
        text=True,
    )
    for label in ("example", "example.sample"):
        assert f"- `{label}`" in output
        assert f"## `{label}`" in output
    assert "`src.example" not in output
