"""The README figures match what the script produces today (docs/scripts/readme_figures.py)."""

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs" / "scripts" / "readme_figures.py"


def test_readme_figures_are_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location("readme_figures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, svg in module.figures(module.readme_fit()).items():
        stored = (ROOT / "docs" / "img" / name).read_text(encoding="utf-8")
        assert svg == stored, f"{name} è vecchia: rilancia docs/scripts/readme_figures.py"
        assert f"docs/img/{name}" in readme
