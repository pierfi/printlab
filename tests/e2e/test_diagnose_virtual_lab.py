"""Every diagnosis of M4 has a virtual-lab scenario that provokes it and one that does not
(CLAUDE.md): the scenario goes through print, scan and the real measurement code."""

from datetime import date
from typing import Final

import numpy as np
import pytest

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.core.metrics import ACCEPT_SIMULATED
from printlab.sim.scenarios import SCENARIOS, simulate
from printlab.targets.sheet import Sheet, SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

EXPECTED: Final[dict[str, set[str]]] = {
    "ideal": set(),
    "plateau-blue": {"PLATEAU_BLUE"},
    "plateau-white": {"PLATEAU_WHITE"},
    "plateau-mid": {"PLATEAU_MID"},
    "weak-block": {"UV_BLOCK_INSUFFICIENT"},
    "very-weak-block": {"UV_BLOCK_INSUFFICIENT", "LOW_RANGE"},
    "uneven-lamp": {"NONUNIFORM_EXPOSURE"},
    # vignetting also lights the wedge ends and REF_DMAX differently: a true DMAX_MISMATCH
    "vignetting": {"NONUNIFORM_EXPOSURE", "DMAX_MISMATCH"},
    # a lighter REF_DMAX pushes the darkest steps below 0: they read as a blue plateau
    "dmax-shadow": {"DMAX_MISMATCH", "PLATEAU_BLUE", "READING_OUT_OF_RANGE"},
    "flipped-film": {"FILM_FLIPPED"},
    "autocorrected-scan": {"SCAN_AUTOCORRECTED"},
    "paper-uncovered": {"PAPER_REF_EXPOSED", "UV_BLOCK_UNVERIFIED"},
    "scratched": {"CONTAMINATED_PATCH"},
    # a single print looks regular: lamp drift and another paper show only against a second
    # print, in verify and check-paper (M6)
    "lamp-drift": set(),
    "shape-drift": set(),
    "paper-b": set(),
    "paper-b-soft": set(),
}
SEEDS: Final = (1, 2)


@pytest.fixture(scope="module")
def sheet() -> Sheet:
    return build_sheet(SheetSpec("SIM", date(2026, 12, 13), "0.1.0", ppi=150))


@pytest.fixture(scope="module")
def fits(sheet: Sheet) -> dict[tuple[str, int], WedgeFit]:
    return {
        (name, seed): fit_measurements(simulate(name, sheet, np.random.default_rng(seed)))
        for name in SCENARIOS
        for seed in SEEDS
    }


def test_every_scenario_has_expectations() -> None:
    assert set(EXPECTED) == set(SCENARIOS)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("name", list(EXPECTED))
def test_scenario_gives_exactly_its_diagnoses(
    name: str, seed: int, fits: dict[tuple[str, int], WedgeFit]
) -> None:
    codes = {d.code for d in diagnose(fits[(name, seed)])}
    assert codes == EXPECTED[name]


def test_every_diagnosis_is_provoked_and_avoided() -> None:
    provoked = set().union(*EXPECTED.values())
    assert provoked >= {
        "PLATEAU_BLUE",
        "PLATEAU_WHITE",
        "PLATEAU_MID",
        "UV_BLOCK_INSUFFICIENT",
        "DMAX_MISMATCH",
        "NONUNIFORM_EXPOSURE",
        "FILM_FLIPPED",
        "LOW_RANGE",
        "CONTAMINATED_PATCH",
        "SCAN_AUTOCORRECTED",
        "PAPER_REF_EXPOSED",
    }
    assert EXPECTED["ideal"] == set()


@pytest.mark.parametrize("name", ["ideal", "plateau-white", "uneven-lamp", "flipped-film"])
def test_correction_reaches_the_target_on_a_stable_chain(
    name: str, fits: dict[tuple[str, int], WedgeFit]
) -> None:
    """PLAN §2.3: in the virtual lab, after one correction, the expected wedge meets the
    simulated acceptance thresholds."""
    fit = fits[(name, 1)]
    assert fit.predicted.passes(ACCEPT_SIMULATED)
    assert fit.sigma_source == "A/B"
