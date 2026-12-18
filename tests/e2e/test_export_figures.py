"""Chapter 13 of docs/teoria: the figures are up to date and the numbers the chapter quotes
still hold (docs/scripts/export_figures.py)."""

import importlib.util
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs" / "scripts" / "export_figures.py"


@pytest.fixture(scope="module")
def module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_figures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_figures_are_up_to_date(module: ModuleType) -> None:
    for name, data in module.figures().items():
        stored = (ROOT / "docs" / "img" / name).read_bytes()
        diff = np.abs(module.pixels(data) - module.pixels(stored))
        assert diff.max() <= 8, f"{name} è vecchia: rilancia docs/scripts/export_figures.py"


def test_the_chapter_numbers(module: ModuleType) -> None:
    n = module.numbers()
    assert n["ideal_acv_points"] == 10
    assert n["ideal_acv_error"] == pytest.approx(0.39, abs=0.01)
    assert n["plateau-blue_acv_points"] == 14
    assert n["plateau-blue_acv_error"] == pytest.approx(3.1, abs=0.05)
    assert n["ideal_cube65_error"] == pytest.approx(0.35, abs=0.01)
    assert n["plateau-blue_cube65_error"] == pytest.approx(63, abs=0.5)
    assert n["plateau-blue_cube65_share"] == pytest.approx(0.026, abs=0.001)
    assert n["ideal_cube4096_error"] < 0.01
    assert n["plateau-blue_cube4096_error"] < 0.01
    # the chapter's point: on the print the small .acv error weighs more than the large cube one
    assert n["plateau-blue_acv_print"] == pytest.approx(0.028, abs=0.001)
    assert n["plateau-blue_cube65_print"] == pytest.approx(0.014, abs=0.001)
    assert n["plateau-blue_acv_print"] > n["plateau-blue_cube65_print"]
    assert n["ideal_acv_print"] < 0.005
