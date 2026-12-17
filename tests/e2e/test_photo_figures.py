"""Chapter 12 of docs/teoria: the figures are up to date and the virtual lab still tells the
story the chapter tells (docs/scripts/photo_figures.py)."""

import importlib.util
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs" / "scripts" / "photo_figures.py"


@pytest.fixture(scope="module")
def module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("photo_figures", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_verify_outcomes_are_the_chapter_ones(module: ModuleType) -> None:
    got = tuple(outcome for outcome, _ in module.outcomes())
    assert got == module.EXPECTED


def test_one_tone_lands_on_the_target(module: ModuleType) -> None:
    n = module.numbers()
    assert n["cheek_v0"] > n["cheek_p"] + 0.1  # v0 prints the cheek too light
    assert n["cheek_c"] < n["cheek_p"]  # so the curve writes a darker positive
    assert n["cheek_v1"] == pytest.approx(n["cheek_p"], abs=0.01)


@pytest.mark.parametrize("prefix", ["", "lange_"])
def test_two_tones_lose_and_recover_their_distance(module: ModuleType, prefix: str) -> None:
    n = module.numbers()
    assert n[f"{prefix}AB_v0"] < 0.7 * n[f"{prefix}AB_p"]
    assert n[f"{prefix}AB_v1"] == pytest.approx(n[f"{prefix}AB_p"], abs=0.01)


def test_photo_figures_are_up_to_date(module: ModuleType) -> None:
    for name, data in module.figures().items():
        stored = (ROOT / "docs" / "img" / name).read_bytes()
        diff = np.abs(module.pixels(data) - module.pixels(stored))
        assert diff.max() <= 8, f"{name} è vecchia: rilancia docs/scripts/photo_figures.py"
