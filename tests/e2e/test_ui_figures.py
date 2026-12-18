"""Chapter 14 of docs/teoria: the figures are up to date and the numbers the chapter quotes
still hold (docs/scripts/ui_figures.py)."""

import importlib.util
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs" / "scripts" / "ui_figures.py"


@pytest.fixture(scope="module")
def module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ui_figures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_figures_are_up_to_date(module: ModuleType) -> None:
    for name, data in module.figures().items():
        stored = (ROOT / "docs" / "img" / name).read_bytes()
        diff = np.abs(module.pixels(data) - module.pixels(stored))
        assert diff.max() <= 8, f"{name} è vecchia: rilancia docs/scripts/ui_figures.py"


def test_the_chapter_numbers(module: ModuleType) -> None:
    n = module.numbers()
    # an A4 scan at 600 dpi and its preview
    assert (n["a4_w"], n["a4_h"]) == (4961, 7016)
    assert (n["a4_preview_w"], n["a4_preview_h"]) == (990, 1400)
    assert n["a4_k"] == pytest.approx(5.01, abs=0.005)
    # the worked example: a click at (412, 300) on the preview shown 1000 px wide
    assert n["click_x"] == pytest.approx(2045.9, abs=0.05)
    assert n["click_y"] == pytest.approx(1490.3, abs=0.05)
    assert n["click_e_px"] == pytest.approx(2.48, abs=0.005)
    assert n["click_e_mm"] == pytest.approx(0.105, abs=0.0005)
    assert n["crop_e_mm"] == pytest.approx(0.021, abs=0.0005)
    assert n["no_half_px"] == pytest.approx(1.98, abs=0.005)
    assert n["no_half_mm"] == pytest.approx(0.084, abs=0.0005)
    # paper grain: decimation keeps the noise of single pixels, the area mean lowers it
    assert n["paper_std_full"] == pytest.approx(5.9, abs=0.05)
    assert n["paper_std_dec"] == pytest.approx(6.4, abs=0.05)
    assert n["paper_std_area"] == pytest.approx(2.4, abs=0.05)
    assert n["paper_mean_area"] == pytest.approx(n["paper_mean_full"], abs=1e-3)
    # the fine pattern: decimation invents bands, the area mean keeps the mean light
    assert n["pattern_err_dec"] == pytest.approx(52, abs=0.5)
    assert n["pattern_err_area"] < 0.01
    assert n["pattern_mean_full"] - n["pattern_mean_dec"] == pytest.approx(4.5, abs=0.05)
    assert n["pattern_mean_area"] == pytest.approx(n["pattern_mean_full"], abs=1e-3)
    # one marker centre moved by 1 mm, exact homography from 4 points
    assert n["nudge_near_mm"] == pytest.approx(0.91, abs=0.005)
    assert n["nudge_far_mm"] == pytest.approx(0.135, abs=0.002)
    assert n["roi_margin_mm"] == pytest.approx(1.8)
