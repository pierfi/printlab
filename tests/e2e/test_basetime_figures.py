"""The base time figures match what the script produces today
(docs/scripts/basetime_figures.py)."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs" / "scripts" / "basetime_figures.py"


def test_basetime_figures_are_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location("basetime_figures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    chapter = (ROOT / "docs" / "teoria" / "11-tempo-base.md").read_text(encoding="utf-8")
    for name, data in module.figures().items():
        stored = (ROOT / "docs" / "img" / name).read_bytes()
        if name.endswith(".png"):  # compared by content: a few levels of antialiasing allowed
            diff = np.abs(module.pixels(data) - module.pixels(stored))
            assert diff.max() <= 8, f"{name} è vecchia: rilancia docs/scripts/basetime_figures.py"
        else:
            assert data == stored, f"{name} è vecchia: rilancia docs/scripts/basetime_figures.py"
        assert f"../img/{name}" in chapter
