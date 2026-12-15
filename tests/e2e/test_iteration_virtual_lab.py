"""Virtual-lab scenarios of M6: corrected sheet, lamp drift, another paper."""

from datetime import date

import numpy as np
import pytest

from printlab.calibrate.fit import References, fit_measurements
from printlab.sim.scenarios import corrected_sheet, simulate
from printlab.targets.sheet import Sheet, SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

SPEC = SheetSpec("SIM", date(2026, 12, 15), "sim", ppi=150)


@pytest.fixture(scope="module")
def sheet_v0() -> Sheet:
    return build_sheet(SPEC)


def refs(scenario: str, sheet: Sheet) -> References:
    return fit_measurements(simulate(scenario, sheet, np.random.default_rng(1))).refs


def test_corrected_sheet_readings_carry_the_design_value(sheet_v0: Sheet) -> None:
    fit0 = fit_measurements(simulate("ideal", sheet_v0, np.random.default_rng(1)))
    sheet_v1 = corrected_sheet(SPEC, fit0.lut)
    assert sheet_v1.layout.profile_id == "sim-v1"
    a = simulate("ideal", sheet_v1, np.random.default_rng(2)).wedge("A")
    assert [r.p for r in a] == [p.p for p in sheet_v0.layout.wedge_patches("A")]
    assert any(abs((r.p_written or 0) - (r.p or 0)) > 0.01 for r in a)
    fit1 = fit_measurements(simulate("ideal", sheet_v1, np.random.default_rng(2)))
    assert fit1.measured.mae < fit0.measured.mae / 10  # f1 = f ∘ c1 against p (MATH §8)


def test_lamp_drift_lightens_the_full_blue_but_not_the_paper(sheet_v0: Sheet) -> None:
    ideal, drift = refs("ideal", sheet_v0), refs("lamp-drift", sheet_v0)
    assert drift.m_dmax is not None
    assert ideal.m_dmax is not None
    assert drift.m_dmax - ideal.m_dmax > 0.05
    assert abs(drift.m_white - ideal.m_white) < 0.005


def test_paper_b_has_a_lighter_full_blue(sheet_v0: Sheet) -> None:
    a, b = refs("ideal", sheet_v0), refs("paper-b", sheet_v0)
    assert b.m_dmax is not None
    assert a.m_dmax is not None
    assert b.m_dmax - a.m_dmax > 0.05
