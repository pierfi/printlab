"""calibrate/fit.py and the report helpers on hand-made measurements (MATH §3.4, §5, §7)."""

from datetime import UTC, datetime

import numpy as np
import pytest

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import FitError, fit_measurements, orientation, references
from printlab.core.target import TargetKind, TargetSpec
from printlab.core.units import wedge_codes
from printlab.model.common import MeasurementSpace
from printlab.model.measurement import Detection, Reading, ScanInfo, SheetMeasurements
from printlab.report.html import number_it, tone_colors

P = wedge_codes(21)
DMAX, WHITE = 0.30, 0.90


def _r(rid: str, kind: str, m: float, x_mm: float = 100.0, **kw: object) -> Reading:
    return Reading(
        id=rid,
        kind=kind,
        m=m,
        x_mm=x_mm,
        s=0.004,
        n=900,
        w=900 / 0.004**2,
        **kw,  # type: ignore[arg-type]
    )


def make(
    y_of_p: object = lambda p: p,
    *,
    space: MeasurementSpace = "red",
    paper: float | None = WHITE,
    ink: float = WHITE,
    noise: float = 0.0,
    seed: int = 0,
) -> SheetMeasurements:
    """Readings of a wedge printed through ``y_of_p``, A on the left and B mirrored."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y_of_p(P), dtype=np.float64)  # type: ignore[operator]
    sign = orientation(space)
    lo, hi = (DMAX, WHITE) if sign > 0 else (-DMAX, -WHITE)
    readings = [_r("REF_DMAX", "ref_dmax", lo), _r("REF_INK", "ref_ink", ink if sign > 0 else -ink)]
    if paper is not None:
        readings.append(_r("REF_PAPER", "ref_paper", paper if sign > 0 else -paper))
    for wedge, xs in (("A", np.linspace(20, 190, 21)), ("B", np.linspace(190, 20, 21))):
        for i, (p, yy, x) in enumerate(zip(P, y, xs, strict=True)):
            m = lo + yy * (hi - lo) + rng.normal(0, noise)
            readings.append(
                _r(
                    f"{wedge}{i:02d}",
                    "wedge",
                    float(m),
                    wedge=wedge,
                    index=i,
                    p=p,
                    p_written=p,
                    x_mm=x,
                )
            )
    return SheetMeasurements(
        experiment_id="T",
        sheet_id="T",
        created=datetime(2026, 12, 13, tzinfo=UTC),
        tool_version="test",
        layout_sha256="0" * 64,
        space=space,
        linearization="none",
        roi_fraction=0.6,
        scan=ScanInfo(
            path="s.tif",
            sha256="0" * 64,
            dpi=600,
            dpi_source="file",
            bits=16,
            channels=3,
            width_px=10,
            height_px=10,
            has_icc=False,
        ),
        detection=Detection(
            method="aruco", flipped=False, scale_ratio=1.0, homography=np.eye(3).tolist()
        ),
        readings=readings,
    )


def test_linear_chain_needs_no_correction() -> None:
    fit = fit_measurements(make())
    assert np.allclose(fit.lut.values, fit.lut.grid, atol=1e-3)
    assert fit.measured.mae == pytest.approx(0, abs=1e-9)
    assert fit.usable_range == pytest.approx(1)
    assert diagnose(fit) == []


def test_correction_inverts_a_gamma_chain() -> None:
    fit = fit_measurements(make(lambda p: p**2.2))
    assert fit.measured.mae > 0.1
    assert fit.predicted.mae < 0.005
    assert fit.lut(np.array([0.5]))[0] == pytest.approx(0.5 ** (1 / 2.2), abs=0.01)


def test_gamma_target() -> None:
    target = TargetSpec(TargetKind.GAMMA, {"gamma": 0.8})
    fit = fit_measurements(make(), target)
    assert fit.lut(np.array([0.5]))[0] == pytest.approx(0.5**0.8, abs=0.01)


def test_density_space_is_flipped_before_normalizing() -> None:
    red = fit_measurements(make(lambda p: p**2))
    dens = fit_measurements(make(lambda p: p**2, space="density"))
    assert orientation("density") == -1
    assert np.allclose(red.y_merged, dens.y_merged)
    assert np.allclose(red.lut.values, dens.lut.values)


def test_uncovered_paper_falls_back_to_ref_ink() -> None:
    refs = references(make(paper=DMAX + 0.05))
    assert refs.paper_exposed
    assert refs.paper_source == "ref_ink"
    assert refs.m_white == WHITE
    codes = [d.code for d in diagnose(fit_measurements(make(paper=DMAX + 0.05)))]
    assert "PAPER_REF_EXPOSED" in codes


def test_missing_paper_uses_ink_without_warning() -> None:
    refs = references(make(paper=None))
    assert refs.paper_source == "ref_ink"
    assert not refs.paper_exposed


def test_flat_print_is_refused() -> None:
    with pytest.raises(FitError, match="REF_INK"):
        fit_measurements(make(ink=DMAX))


def test_noise_from_a_b_pairs() -> None:
    fit = fit_measurements(make(noise=0.003, seed=2))
    assert fit.sigma_source == "A/B"
    assert fit.sigma == pytest.approx(0.003 / (WHITE - DMAX), rel=0.35)


def test_number_it_and_tone_colors() -> None:
    assert number_it(-0.0001) == "0,000"
    assert number_it(0.1234, 2) == "0,12"
    assert number_it(None) == "—"
    dark, light = tone_colors(np.array([0.0, 1.0]))
    assert dark == "#1f3c6e"
    assert light == "#f3efe6"
