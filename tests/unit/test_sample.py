"""Patch sampling: ROI, median, MAD, flags (MATH §3.2)."""

import numpy as np
import pytest

from printlab.core.tonal import S_FLOOR
from printlab.measure.sample import (
    MIN_PIXELS,
    RectMM,
    SamplingError,
    contaminated,
    pixels_in_polygon,
    robust_stats,
    roi_polygon,
    sample_patch,
)


def identity_px(xy: np.ndarray) -> np.ndarray:
    return np.asarray(xy, dtype=np.float64)


def scale_px(k: float):  # type: ignore[no-untyped-def]
    return lambda xy: np.asarray(xy, dtype=np.float64) * k


def test_shrunk_rect_keeps_the_centre() -> None:
    r = RectMM(10, 20, 8, 16).shrunk(0.5)
    assert (r.x, r.y, r.w, r.h) == (12, 24, 4, 8)
    assert RectMM(10, 20, 8, 16).center == (14, 28)


def test_polygon_pixel_count_matches_area() -> None:
    img = np.zeros((200, 200))
    poly = roi_polygon(RectMM(20, 30, 100, 50), identity_px, fraction=1.0)
    values = pixels_in_polygon(img, poly)
    # pixel centres on the boundary count too: at most one extra row and column
    assert 100 * 50 <= values.size <= 101 * 51


def test_polygon_outside_image_is_refused() -> None:
    img = np.zeros((50, 50))
    with pytest.raises(SamplingError):
        pixels_in_polygon(img, roi_polygon(RectMM(40, 40, 20, 20), identity_px, 1.0))


def test_robust_stats_of_gaussian_noise() -> None:
    rng = np.random.default_rng(0)
    v = rng.normal(0.4, 0.01, 100_000)
    m, s = robust_stats(v)
    assert m == pytest.approx(0.4, abs=2e-4)
    assert s == pytest.approx(0.01, rel=0.02)


def test_median_ignores_dust() -> None:
    rng = np.random.default_rng(1)
    img = 0.5 + rng.normal(0, 0.003, (100, 100))
    img[40:45, 40:45] = 0.05  # a dark speck: 25 of ~3600 ROI pixels
    st = sample_patch(img, RectMM(0, 0, 100, 100), identity_px)
    assert st.m == pytest.approx(0.5, abs=0.001)
    assert st.n == pytest.approx(60 * 60, rel=0.05)
    assert st.w == pytest.approx(st.n / max(st.s, S_FLOOR) ** 2)
    assert not st.clipped


def test_roi_follows_the_mapping() -> None:
    img = np.zeros((400, 400))
    img[100:200, 100:300] = 1.0  # the patch, at scale 10 px/mm
    st = sample_patch(img, RectMM(10, 10, 20, 10), scale_px(10.0))
    assert st.m == 1.0
    assert st.s == 0.0


def test_too_few_pixels_is_an_error() -> None:
    img = np.zeros((100, 100))
    side = np.sqrt(MIN_PIXELS) / 2
    with pytest.raises(SamplingError, match="pixel"):
        sample_patch(img, RectMM(10, 10, side, side), identity_px, name="A00")


def test_clipping_flag() -> None:
    img = np.full((100, 100), 0.7)
    img[:, :50] = 1.0
    assert sample_patch(img, RectMM(0, 0, 100, 100), identity_px).clipped


def test_contamination_flags_only_outliers() -> None:
    s = np.array([0.004, 0.005, 0.0045, 0.03, 0.005])
    assert contaminated(s).tolist() == [False, False, False, True, False]


def test_contamination_with_noiseless_readings_uses_the_floor() -> None:
    s = np.array([0.0, 0.0, 0.0, 0.002, 0.01])
    assert contaminated(s).tolist() == [False, False, False, False, True]


def test_a_scratch_is_seen_by_the_outlier_fraction_not_by_the_mad() -> None:
    rng = np.random.default_rng(2)
    img = 0.6 + rng.normal(0, 0.004, (100, 100))
    img[45:52, :] = 0.05  # scratch across 7 % of the ROI
    st = sample_patch(img, RectMM(0, 0, 100, 100), identity_px)
    assert st.m == pytest.approx(0.6, abs=0.002)  # the median ignores it...
    assert st.s < 0.006  # ...and so does the robust std
    assert st.outliers > 0.05
    assert contaminated(np.array([st.s, st.s]), np.array([st.outliers, 0.0])).tolist() == [
        True,
        False,
    ]


def test_clean_gaussian_patch_has_no_outliers() -> None:
    rng = np.random.default_rng(3)
    st = sample_patch(0.5 + rng.normal(0, 0.004, (100, 100)), RectMM(0, 0, 100, 100), identity_px)
    assert st.outliers < 0.001
