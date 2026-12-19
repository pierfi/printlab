"""On-screen previews and click coordinates (MATH §14)."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from printlab.core.units import click_error_mm, display_to_full, preview_size
from printlab.io.images import write_tiff
from printlab.measure.detect import check_corners
from printlab.preview import as_unit_float, crop8, file_preview, preview8, reduce_area, scan_preview


# MATH §14.1
@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((4961, 7016), (990, 1400)),  # A4 at 600 dpi
        ((1400, 900), (1400, 900)),  # already small: unchanged
        ((300, 200), (300, 200)),  # never enlarged
        ((2801, 1), (1400, 1)),  # at least one pixel
    ],
)
def test_preview_size(size: tuple[int, int], expected: tuple[int, int]) -> None:
    assert preview_size(*size) == expected


def test_preview_size_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="size"):
        preview_size(0, 10)
    with pytest.raises(ValueError, match="max_side"):
        preview_size(10, 10, 0)


def test_reduce_area_is_the_mean_of_the_covered_area() -> None:
    x = np.zeros((4, 4), dtype=np.float32)
    x[:2, :2] = 1.0  # one quarter white
    small = reduce_area(x, 2)
    np.testing.assert_allclose(small, [[1.0, 0.0], [0.0, 0.0]], atol=1e-6)
    np.testing.assert_allclose(reduce_area(x, 1), [[0.25]], atol=1e-6)


def test_area_mean_keeps_the_average_of_a_fine_texture() -> None:
    """A one-pixel checkerboard (paper texture) stays mid grey, not black or white (aliasing)."""
    x = (np.indices((400, 400)).sum(axis=0) % 2).astype(np.float32)
    small = reduce_area(x, 37)
    np.testing.assert_allclose(small, 0.5, atol=0.02)


# MATH §14.2
def test_preview8_shows_file_values_without_stretch() -> None:
    codes = np.full((10, 10), 257 * 40, dtype=np.uint16)  # a low, flat value
    out = preview8(codes)
    assert out.dtype == np.uint8
    assert np.all(out == 40)  # no stretch to the full range


def test_multiples_of_257_come_back_exactly() -> None:
    n = np.arange(256, dtype=np.uint16)
    codes = np.tile(n * 257, (3, 1))
    np.testing.assert_array_equal(preview8(codes)[0], n)


def test_rounding_is_half_up() -> None:
    x = np.array([[0.5 / 255, 1.5 / 255, 1.0]], dtype=np.float32)
    np.testing.assert_array_equal(preview8(x), [[1, 2, 255]])


def test_as_unit_float_checks_input() -> None:
    with pytest.raises(ValueError, match="finite"):
        as_unit_float(np.array([1.5], dtype=np.float32))
    with pytest.raises(TypeError):
        as_unit_float(np.array([1], dtype=np.int32))


def test_crop8_stays_inside_and_reports_origin() -> None:
    data = np.arange(100 * 80, dtype=np.uint16).reshape(80, 100)
    crop, origin = crop8(data, (2.0, 79.0), 10)
    assert origin == (0, 69)
    assert crop.shape == (11, 13)
    crop, origin = crop8(data, (50.0, 40.0), 10)
    assert origin == (40, 30)
    assert crop.shape == (21, 21)


def test_file_and_scan_previews_report_full_size(tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "s.tif"
    write_tiff(path, np.full((3000, 2000, 3), 65535, dtype=np.uint16), 600)
    img, size = scan_preview(path)
    assert size == (2000, 3000)
    assert img.shape == (1400, 933, 3)
    assert np.all(img == 255)
    img, size = file_preview(path, 100)
    assert size == (2000, 3000)
    assert max(img.shape[:2]) == 100


# MATH §14.3
def test_display_to_full_maps_pixel_centres() -> None:
    # 1000 px shown at 100: the centre of shown pixel 0 is the centre of file pixels 0..9 (4.5)
    assert display_to_full(0, 0, (100, 50), (1000, 500)) == (4.5, 4.5)
    assert display_to_full(99, 49, (100, 50), (1000, 500)) == (994.5, 494.5)
    # a crop shown 1:1 only shifts by its origin
    assert display_to_full(3, 4, (21, 21), (21, 21), (40, 30)) == (43.0, 34.0)


@given(
    st.floats(0, 999),
    st.integers(1, 5000),
    st.integers(1, 5000),
)
def test_display_to_full_identity_at_scale_one(xd: float, w: int, offset: int) -> None:
    x, _ = display_to_full(xd, 0, (w, w), (w, w), (offset, 0))
    assert x == pytest.approx(offset + xd)


def test_display_to_full_rejects_bad_sizes() -> None:
    with pytest.raises(ValueError, match="positive"):
        display_to_full(0, 0, (0, 10), (10, 10))


# MATH §14.4
def test_click_error_example_of_math() -> None:
    assert click_error_mm(4961, 1000, 600) == pytest.approx(0.105, abs=0.001)
    assert click_error_mm(21, 21, 600) == pytest.approx(25.4 / 1200)


# MATH §3.1, point 5: checks on manual corners
def test_check_corners_accepts_four_points() -> None:
    pts = check_corners([10, 10, 90, 10, 90, 70, 10, 70], 100, 80)
    assert pts.shape == (4, 2)


@pytest.mark.parametrize(
    ("points", "match"),
    [
        ([1, 2, 3, 4, 5, 6], "4 punti"),
        ([10, 10, 90, 10, 90, 70, np.nan, 70], "finiti"),
        ([10, 10, 120, 10, 90, 70, 10, 70], "fuori dalla scansione"),
        ([10, 10, 10, 10, 90, 70, 10, 70], "coincidono"),
    ],
)
def test_check_corners_rejects(points: list[float], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        check_corners(points, 100, 80)


def test_mark_points_draws_at_the_shown_position() -> None:
    from printlab.preview import mark_points

    img = np.zeros((100, 200), dtype=np.uint8)
    out = mark_points(img, [(399.5, 99.5)], (0.5, 0.5))  # file 400 x 200, shown at half size
    assert out.shape == (100, 200, 3)
    assert out[49:51, 190:200].any()  # cross centred at (199.5, 49.5), MATH §14.3 inverted
    assert not out[:30, :150].any()
    assert not img.any()  # the input is untouched
