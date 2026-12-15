"""Verification and paper-change decisions on the virtual lab (MATH §8, §9.1, §9.2).

Every diagnosis of ``calibrate.verify`` has a scenario that provokes it and one that does not.
"""

from dataclasses import replace
from datetime import date
from functools import cache

import numpy as np
import pytest

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.calibrate.verify import Outcome, PaperOutcome, check_paper, noise_limited, verify
from printlab.core.tonal import compose_corrections
from printlab.sim.scenarios import corrected_sheet, simulate
from printlab.targets.sheet import SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

SPEC = SheetSpec("SIM", date(2026, 12, 15), "sim", ppi=150)


@cache
def first(scenario: str = "ideal") -> WedgeFit:
    return fit_measurements(simulate(scenario, build_sheet(SPEC), np.random.default_rng(1)))


@cache
def corrected(v0: str, v1: str, seed: int = 11) -> WedgeFit:
    """Sheet v1 printed with the v0 curve, through the ``v1`` scenario."""
    sheet = corrected_sheet(SPEC, first(v0).lut)
    return fit_measurements(simulate(v1, sheet, np.random.default_rng(seed)))


def codes(fit_before: WedgeFit, fit_after: WedgeFit) -> set[str]:
    return {d.code for d in verify(fit_before, fit_after).diagnostics}


@pytest.mark.parametrize("scenario", ["ideal", "plateau-blue", "plateau-mid"])
def test_stable_chain_is_accepted(scenario: str) -> None:
    d = verify(first(scenario), corrected(scenario, scenario))
    assert d.outcome == Outcome.ACCEPTED
    assert all(c.ok for c in d.criteria)
    assert d.extremes.ok
    assert d.improved
    assert d.after.mae < d.before.mae / 10


def test_lamp_drift_changes_the_extremes() -> None:
    d = verify(first(), corrected("ideal", "lamp-drift"))
    assert d.outcome == Outcome.RECHECK_EXPOSURE
    assert d.extremes.dmax_shift > d.extremes.tolerance  # lighter blue
    assert abs(d.extremes.paper_shift) <= d.extremes.tolerance
    assert "EXTREMES_CHANGED" in codes(first(), corrected("ideal", "lamp-drift"))
    assert "EXTREMES_CHANGED" not in codes(first(), corrected("ideal", "ideal"))


def test_shape_drift_asks_to_refine_and_composition_converges() -> None:
    v0, v1 = first(), corrected("ideal", "shape-drift")
    d = verify(v0, v1)
    assert d.outcome == Outcome.REFINE
    assert d.extremes.ok
    assert not d.noise_limited
    c_tot = compose_corrections(previous=v0.lut, new=v1.lut)
    v2 = fit_measurements(
        simulate(
            "shape-drift", corrected_sheet(SPEC, c_tot, version="v2"), np.random.default_rng(12)
        )
    )
    d2 = verify(v0, v2)
    assert d2.outcome == Outcome.ACCEPTED
    assert d2.after.emax < d.after.emax / 5


def test_wrong_composition_order_is_worse() -> None:
    """MATH §8: c_tot = c₁ ∘ c₂, not c₂ ∘ c₁."""
    v0, v1 = first(), corrected("ideal", "shape-drift")
    errors = {}
    for name, curve in {
        "right": compose_corrections(previous=v0.lut, new=v1.lut),
        "wrong": compose_corrections(previous=v1.lut, new=v0.lut),
    }.items():
        sheet = corrected_sheet(SPEC, curve, version="v2")
        errors[name] = fit_measurements(
            simulate("shape-drift", sheet, np.random.default_rng(12))
        ).measured.mae
    assert errors["right"] < errors["wrong"]


def test_not_improved() -> None:
    assert "NOT_IMPROVED" in codes(first(), corrected("ideal", "paper-b-soft"))
    assert "NOT_IMPROVED" not in codes(first(), corrected("ideal", "shape-drift"))


def test_noise_limited_stops_the_refinement() -> None:
    """Same errors, noisier measurement: the residual is no longer distinguishable from noise."""
    v0, v1 = first(), corrected("ideal", "shape-drift")
    assert not noise_limited(v1)
    noisy = replace(v1, sigma=v1.measured.emax)  # 3σ well above every error
    assert noise_limited(noisy)
    d = verify(replace(v0, sigma=v1.measured.emax), noisy)
    assert d.outcome == Outcome.REFINE
    assert "NOISE_LIMITED" in {x.code for x in d.diagnostics}
    assert "NOISE_LIMITED" not in codes(v0, v1)


def test_accepted_wedge_is_at_the_noise_limit() -> None:
    assert noise_limited(corrected("ideal", "ideal"))


def test_paper_with_the_same_shape_keeps_the_curve() -> None:
    d = check_paper(corrected("ideal", "paper-b", 5), corrected("ideal", "ideal"))
    assert d.outcome == PaperOutcome.KEEP
    assert d.dmax_change > 0.05  # paper B gives a lighter blue
    assert "PAPER_DMAX_CHANGED" in {x.code for x in d.diagnostics}


def test_paper_with_another_shape_needs_a_new_calibration() -> None:
    d = check_paper(corrected("ideal", "paper-b-soft", 5), corrected("ideal", "ideal"))
    assert d.outcome == PaperOutcome.NEW_CALIBRATION
    assert not next(c for c in d.criteria if c.code == "ERROR").ok


def test_same_paper_has_no_dmax_note() -> None:
    d = check_paper(corrected("ideal", "ideal", 5), corrected("ideal", "ideal"))
    assert d.outcome == PaperOutcome.KEEP
    assert "PAPER_DMAX_CHANGED" not in {x.code for x in d.diagnostics}
    assert abs(d.dmax_change) < 0.01
