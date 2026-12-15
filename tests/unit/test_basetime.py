"""Base time math (MATH §4, R-07, R-17): every formula, the geometry and the input checks."""

import numpy as np
import pytest

from printlab.calibrate.basetime import (
    DELTA_FLOOR,
    MAD_TO_SIGMA,
    BasetimeError,
    analyze_strips,
    base_index,
    block_sigma,
    criterion_delta,
    d_to_density,
    density_approx,
    fit_saturation,
    format_time,
    locate_bands,
    relative_d,
    sigma_relative_d,
)
from printlab.core.color import linear_to_srgb, srgb_to_linear
from printlab.core.tonal import S_FLOOR

PAPER = 0.85
LEVELS = (PAPER, 0.45, 0.33, 0.27, 0.255, 0.25)
"""Encoded red of the paper band and of five strips (2, 4, 6, 8, 10 min): t_base = 8 min."""
TIMES = [120.0, 240.0, 360.0, 480.0, 600.0]


def bands_image(
    levels: tuple[float, ...] = LEVELS,
    *,
    width: int = 80,
    length: int = 200,
    edges: list[int] | None = None,
    edge_rows: int = 0,
) -> np.ndarray:
    """Grey strips side by side (horizontal), optionally with the given edges and a covered
    paper edge on top."""
    n = len(levels)
    edges = edges or [k * width for k in range(n + 1)]
    img = np.empty((length, edges[-1]))
    for k, v in enumerate(levels):
        img[:, edges[k] : edges[k + 1]] = v
    img[:edge_rows, :] = PAPER
    return img


def test_relative_d_and_its_noise() -> None:
    assert relative_d(0.85, 0.85) == 0
    assert relative_d(0.425, 0.85) == pytest.approx(0.5)
    assert sigma_relative_d(0.002, 0.002, 0.8) == pytest.approx(np.sqrt(2) * 0.002 / 0.8)
    assert sigma_relative_d(0.003, 0.004, 1.0) == pytest.approx(0.005)


def test_delta_has_a_floor_and_follows_the_noise() -> None:
    assert criterion_delta(0.0) == DELTA_FLOOR == 0.02
    assert criterion_delta(0.005) == 0.02
    assert criterion_delta(0.01) == pytest.approx(0.03)


def test_base_index_is_the_first_time_within_delta() -> None:
    d = [0.30, 0.55, 0.66, 0.70, 0.71, 0.705]
    assert base_index(d, 0.02) == 3
    assert base_index(d, 0.06) == 2
    assert base_index(d, 0.0) == 4  # the maximum itself
    assert base_index([0.7, 0.7, 0.7], 0.02) == 0


def test_block_sigma_uses_block_medians_not_pixels() -> None:
    rng = np.random.default_rng(1)
    texture = 0.5 + rng.normal(0, 0.05, (400, 400))  # large per-pixel texture, no structure
    pixel_sigma = MAD_TO_SIGMA * np.median(np.abs(texture - np.median(texture)))
    assert block_sigma(texture) < 0.05 * pixel_sigma  # R-07 test (iv)
    assert block_sigma(np.full((40, 40), 0.5)) == pytest.approx(S_FLOOR)


def test_block_sigma_formula() -> None:
    offsets = np.arange(16, dtype=np.float64).reshape(4, 4) / 1000  # one value per block
    img = np.kron(offsets, np.ones((10, 10)))
    medians = offsets.ravel()
    mad = np.median(np.abs(medians - np.median(medians)))
    assert block_sigma(img) == pytest.approx(MAD_TO_SIGMA * mad / 4)


def test_density_is_computed_with_the_inverse_srgb() -> None:
    assert density_approx(0.8, 0.8) == pytest.approx(0)
    paper = 0.8
    m = float(linear_to_srgb(np.array([srgb_to_linear(np.array([paper]))[0] / 10]))[0])
    assert density_approx(m, paper) == pytest.approx(1.0, abs=1e-9)
    assert d_to_density(1 - m / paper, paper) == pytest.approx(1.0, abs=1e-9)


def test_delta_in_density_near_dmax() -> None:
    """R-07 (iii): delta = 0.02 in encoded red is ~0.05-0.075 D near the Dmax of a
    cyanotype (D 1.0-1.4 above the paper)."""
    paper = 0.85
    for density in (1.0, 1.2, 1.4):
        r = srgb_to_linear(np.array([paper]))[0] * 10**-density
        d_max = 1 - float(linear_to_srgb(np.array([r]))[0]) / paper
        step = d_to_density(d_max, paper) - d_to_density(d_max - DELTA_FLOOR, paper)
        assert 0.045 < step < 0.08


def test_saturation_fit_recovers_an_exponential() -> None:
    t = np.array([120, 240, 420, 600, 780, 960.0])
    d = 0.72 * (1 - np.exp(-t / 180))
    fit = fit_saturation(t, d)
    assert fit is not None
    assert fit.d_inf == pytest.approx(0.72, rel=1e-3)
    assert fit.tau_s == pytest.approx(180, rel=1e-3)
    assert fit(np.array([180.0]))[0] == pytest.approx(0.72 * (1 - np.exp(-1)), rel=1e-3)
    assert fit_saturation(t[:2], d[:2]) is None


def test_equal_bands_are_found_exactly() -> None:
    b = locate_bands(bands_image(), 6, "horizontal")
    assert b.boundaries == (0, 80, 160, 240, 320, 400, 480)
    assert not b.fallback
    roi = b.rois[1]
    assert (roi.x, roi.w) == (96, 48)  # central 60% of the band
    assert (roi.y, roi.h) == (40, 120)


def test_shifted_edges_are_followed_within_15_percent() -> None:
    edges = [0, 88, 152, 248, 312, 400, 480]  # +-10% of the band width
    b = locate_bands(bands_image(edges=edges), 6, "horizontal")
    assert not b.fallback
    assert b.boundaries[:5] == tuple(edges[:5])
    # the last two strips differ by 0.005 only: that edge follows its neighbour (-8 px)
    assert b.boundaries[5] == 392


def test_edges_beyond_15_percent_fall_back_to_equal_bands() -> None:
    edges = [0, 104, 160, 240, 320, 400, 480]  # first edge 30% off
    b = locate_bands(bands_image(edges=edges), 6, "horizontal")
    assert b.fallback
    assert b.boundaries == (0, 80, 160, 240, 320, 400, 480)


def test_weak_edges_follow_their_neighbours() -> None:
    """Saturated strips look the same: their edges take the shift of the visible ones."""
    levels = (PAPER, 0.45, 0.33, 0.25, 0.25, 0.25)
    edges = [0, 86, 166, 246, 326, 406, 480]  # everything 6 px to the right
    b = locate_bands(bands_image(levels, edges=edges), 6, "horizontal")
    assert not b.fallback
    assert b.boundaries[4] == 326
    assert b.boundaries[5] == 406


def test_vertical_strips_are_the_transpose() -> None:
    img = bands_image()
    h = locate_bands(img, 6, "horizontal")
    v = locate_bands(img.T, 6, "vertical")
    assert v.boundaries == h.boundaries
    for a, b in zip(h.rois, v.rois, strict=True):
        assert (b.x, b.y, b.w, b.h) == (a.y, a.x, a.h, a.w)


def test_paper_edge_rois_are_outside_the_exposed_part() -> None:
    img = bands_image(edge_rows=30)  # 15% of 200 rows
    b = locate_bands(img, 6, "horizontal", paper_edge="start")
    assert len(b.edge_rois) == 6
    for roi, edge in zip(b.rois, b.edge_rois, strict=True):
        assert edge.y + edge.h <= 30 <= roi.y
    end = locate_bands(img[::-1], 6, "horizontal", paper_edge="end")
    assert all(e.y >= 170 for e in end.edge_rois)


def test_analysis_of_clean_bands() -> None:
    r = analyze_strips(bands_image(), TIMES, paper="first", direction="horizontal", bits=16)
    assert r.paper_band == 0
    assert [s.time_s for s in r.strips] == TIMES
    assert r.strips[0].d == pytest.approx(1 - 0.45 / PAPER)
    assert r.delta == DELTA_FLOOR
    assert r.t_base_s == 480.0
    assert r.base_band == 4
    assert r.step == pytest.approx((0.255 - 0.25) / PAPER)
    assert r.fit is not None
    assert {d.code for d in r.diagnostics} == {"PHOTO_SINGLE_PAPER"}


def test_paper_last_and_times_in_any_band_order() -> None:
    levels = (0.25, 0.255, 0.27, 0.33, 0.45, PAPER)  # paper last, longest time first
    r = analyze_strips(
        bands_image(levels), TIMES[::-1], paper="last", direction="horizontal", bits=16
    )
    assert r.paper_band == 5
    assert r.t_base_s == 480.0


def test_local_paper_cancels_a_gradient_across_the_strips() -> None:
    img = bands_image(edge_rows=30)
    light = np.linspace(1.1, 0.9, img.shape[1])[None, :]
    lit = img * light
    single = analyze_strips(lit, TIMES, paper="first", direction="horizontal", bits=16)
    local = analyze_strips(
        lit, TIMES, paper="first", direction="horizontal", paper_edge="start", bits=16
    )
    clean = analyze_strips(img, TIMES, paper="first", direction="horizontal", bits=16)
    d_clean = [s.d for s in clean.strips]
    assert max(abs(a.d - b) for a, b in zip(local.strips, d_clean, strict=True)) < 0.01
    assert max(abs(a.d - b) for a, b in zip(single.strips, d_clean, strict=True)) > 0.03
    assert local.uneven is not None
    assert local.uneven > 0.1
    assert {d.code: d.severity for d in local.diagnostics}["PHOTO_UNEVEN"] == "error"


@pytest.mark.parametrize(
    ("custom", "composite", "hdr"),
    [(None, None, False), (1, None, False), (2, None, True), (3, 0, True), (7, None, True),
     (8, None, False), (None, 2, True), (None, 3, True), (None, 1, False)],
)  # fmt: skip
def test_hdr_flags(custom: int | None, composite: int | None, hdr: bool) -> None:
    r = analyze_strips(
        bands_image(),
        TIMES,
        paper="first",
        direction="horizontal",
        custom_rendered=custom,
        composite_image=composite,
    )
    assert ("PHOTO_HDR" in {d.code for d in r.diagnostics}) == hdr


@pytest.mark.parametrize(
    ("hours", "peroxide", "early"),
    [(1, False, True), (1, None, True), (1, True, False), (23.5, False, True), (24, False, False),
     (None, False, False)],
)  # fmt: skip
def test_too_early_without_peroxide(
    hours: float | None, peroxide: bool | None, early: bool
) -> None:
    r = analyze_strips(
        bands_image(),
        TIMES,
        paper="first",
        direction="horizontal",
        hours_since_wash=hours,
        peroxide=peroxide,
    )
    assert ("BASETIME_TOO_EARLY" in {d.code for d in r.diagnostics}) == early


def test_eight_bit_is_noted() -> None:
    codes = {d.code: d.severity for d in analyze_strips(
        bands_image(), TIMES, paper="first", direction="horizontal", bits=8
    ).diagnostics}  # fmt: skip
    assert codes["PHOTO_8BIT"] == "info"


def test_wrong_paper_side_is_refused() -> None:
    with pytest.raises(BasetimeError, match="--paper"):
        analyze_strips(bands_image(), TIMES, paper="last", direction="horizontal")


@pytest.mark.parametrize(
    ("times", "match"),
    [([120.0], "due tempi"), ([120.0, 120.0, 240, 360, 480], "diversi"),
     ([-1.0, 120, 240, 360, 480], "positivi")],
)  # fmt: skip
def test_bad_times_are_refused(times: list[float], match: str) -> None:
    with pytest.raises(BasetimeError, match=match):
        analyze_strips(bands_image(), times, paper="first", direction="horizontal")


def test_too_small_image_is_refused() -> None:
    with pytest.raises(BasetimeError, match="troppo piccola"):
        analyze_strips(np.full((50, 40), 0.5), TIMES, paper="first", direction="horizontal")


def test_format_time() -> None:
    assert format_time(120) == "2 min"
    assert format_time(90) == "1,5 min"
    assert format_time(45) == "45 s"
    assert format_time(600) == "10 min"
