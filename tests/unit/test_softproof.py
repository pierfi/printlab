"""Lab conversions and the print preview table (MATH §11, R-12)."""

import numpy as np
import pytest

from printlab.core.color import (
    D50,
    SRGB_TO_XYZ_D50,
    SRGB_TO_XYZ_D65,
    lab_to_display_srgb,
    lab_to_xyz,
    srgb_to_linear,
    xyz_to_lab,
)
from printlab.core.tonal import Lut
from printlab.proof.softproof import ColorTable, preview_lab, table_from_steps, to_display

D65 = (0.95047, 1.0, 1.08883)

# R-12: sRGB 8 bit → Lab D65 and Lab D50 (Bradford), checked against colour-science.
VECTORS = [
    ((255, 255, 255), (100, 0, 0), (100, 0, 0)),
    ((255, 0, 0), (53.24, 80.09, 67.20), (54.29, 80.81, 69.89)),
    ((0, 0, 255), (32.30, 79.19, -107.86), (29.57, 68.30, -112.03)),
    ((128, 128, 128), (53.59, 0, 0), (53.59, 0, 0)),
    ((40, 70, 130), (30.50, 10.07, -37.16), (29.95, 5.20, -37.88)),
]


@pytest.mark.parametrize(("rgb", "lab65", "lab50"), VECTORS)
def test_srgb_to_lab_vectors(rgb, lab65, lab50) -> None:  # type: ignore[no-untyped-def]
    lin = srgb_to_linear(np.array(rgb) / 255)
    assert xyz_to_lab(SRGB_TO_XYZ_D65 @ lin, D65) == pytest.approx(lab65, abs=0.03)
    assert xyz_to_lab(SRGB_TO_XYZ_D50 @ lin) == pytest.approx(lab50, abs=0.03)


def test_srgb_white_is_d50_white() -> None:
    assert SRGB_TO_XYZ_D50 @ np.ones(3) == pytest.approx(D50, abs=2e-4)


def test_lab_round_trip_including_dark_values() -> None:
    xyz = np.random.default_rng(0).uniform(0, 1, (500, 3)) * np.array(D50)
    xyz[:50] *= 0.005  # below ε: the linear branch
    assert np.allclose(lab_to_xyz(xyz_to_lab(xyz)), xyz, atol=1e-12)


@pytest.mark.parametrize(("rgb", "_", "lab50"), VECTORS)
def test_display_returns_the_scanned_colour(rgb, _, lab50) -> None:  # type: ignore[no-untyped-def]
    lin = srgb_to_linear(np.array(rgb) / 255)
    back, outside = lab_to_display_srgb(xyz_to_lab(SRGB_TO_XYZ_D50 @ lin))
    assert back * 255 == pytest.approx(rgb, abs=1e-6)
    assert not outside


def test_display_flags_colours_outside_srgb() -> None:
    _, outside = lab_to_display_srgb(np.array([[50.0, 0, 0], [50.0, -120, 90]]))
    assert outside.tolist() == [False, True]


def _table() -> ColorTable:
    p = np.linspace(0, 1, 5)
    lab = np.stack([40 + 50 * p, -5 + 4 * p, -30 + 32 * p], axis=1)
    return ColorTable(p, lab)


def test_table_returns_the_step_colour_on_a_step_and_interpolates_between() -> None:
    t = _table()
    assert preview_lab(np.array([0.5]), None, t)[0] == pytest.approx(t.lab[2])
    mid = preview_lab(np.array([0.625]), None, t)[0]
    assert mid == pytest.approx((t.lab[2] + t.lab[3]) / 2)


def test_preview_applies_the_curve_before_the_table() -> None:
    t = _table()
    lut = Lut(values=np.linspace(0, 1, 4096) ** 2)
    out = preview_lab(np.array([0.5]), lut, t)[0]
    assert out == pytest.approx(t(np.array([0.25]))[0])


def test_table_from_steps_averages_wedges_and_merges_equal_values() -> None:
    xyz = np.array([[0.1, 0.1, 0.2], [0.5, 0.5, 0.4], [0.5, 0.5, 0.4], [0.9, 0.95, 0.8]])
    t = table_from_steps(np.array([0.0, 0.5, 0.5, 1.0]), xyz, xyz * 0.98)
    assert t.p_written.tolist() == [0.0, 0.5, 1.0]
    assert t.lab[1] == pytest.approx(xyz_to_lab(xyz[1] * 0.99))


def test_table_rejects_bad_shapes() -> None:
    with pytest.raises(ValueError, match="increasing"):
        ColorTable(np.array([0.0, 0.0]), np.zeros((2, 3)))
    with pytest.raises(ValueError, match="Lab"):
        ColorTable(np.array([0.0, 1.0]), np.zeros((3, 3)))


def test_to_display_is_8_bit_rgb() -> None:
    img, clipped = to_display(np.full((4, 5, 3), [60.0, -3.0, -20.0]))
    assert img.shape == (4, 5, 3)
    assert img.dtype == np.uint8
    assert clipped == 0
