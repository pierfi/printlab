"""negative/canvas.py (PLAN M5): physical size, inversion, mirror, curve, strip, label."""

from datetime import date

import numpy as np
import pytest

from printlab.core.tonal import Lut
from printlab.core.units import mm_to_px, wedge_codes
from printlab.io.images import Photo
from printlab.negative.canvas import NegativeSpec, Placement, build_negative, place_photo
from printlab.negative.mono import MonoPhoto, to_mono

PPI = 100


def mono(data: np.ndarray) -> MonoPhoto:
    h, w = data.shape[:2]
    return to_mono(Photo(data, "TIFF", 1, None, None, (w, h)))  # type: ignore[arg-type]


def spec(**kw: object) -> NegativeSpec:
    base: dict[str, object] = {
        "box_mm": (60.0, 90.0),
        "created": date(2026, 12, 14),
        "tool_version": "0.1.0",
        "source_name": "foto.tif",
        "source_sha256": "ab" * 32,
        "ppi": PPI,
    }
    return NegativeSpec(**(base | kw))  # type: ignore[arg-type]


def image_codes(neg: object) -> np.ndarray:
    """The image area of the file, mirrored back to the design frame."""
    g = neg.geometry  # type: ignore[attr-defined]
    unmirrored = neg.codes[:, ::-1]  # type: ignore[attr-defined]
    x0, y0 = mm_to_px(10, PPI), mm_to_px(10, PPI)
    return unmirrored[y0 : y0 + g.image_px[1], x0 : x0 + g.image_px[0]]


GAMMA_LUT = Lut(np.linspace(0, 1, 4096) ** 0.7)


def test_black_photo_is_clear_film_and_white_photo_is_full_ink() -> None:
    black = build_negative(mono(np.zeros((30, 20), np.uint16)), spec(), lut=None)
    white = build_negative(mono(np.full((30, 20), 65535, np.uint16)), spec(), lut=None)
    assert np.all(image_codes(black) == 65535)  # p = 0 → n = 1: the paper gets all the UV
    assert np.all(image_codes(white) == 0)


def test_double_inversion_and_mirror_give_back_the_positive() -> None:
    rng = np.random.default_rng(0)
    neg = build_negative(mono(rng.integers(0, 65536, (60, 40), dtype=np.uint16)), spec(), lut=None)
    back = 1 - neg.codes[:, ::-1].astype(np.float64) / 65535
    assert np.abs(back - neg.positive.p).max() <= 0.5 / 65535 + 1e-7


def test_mirror_puts_the_left_of_the_photo_on_the_right_of_the_file() -> None:
    data = np.zeros((30, 20), np.uint16)
    data[:, :10] = 65535  # bright left half
    neg = build_negative(mono(data), spec(), lut=None)
    g = neg.geometry
    x0 = mm_to_px(10, PPI)
    row = neg.codes[mm_to_px(10, PPI) + 5]
    width = neg.codes.shape[1]
    quarter = g.image_px[0] // 4  # away from the softened edge in the middle
    left_in_file = row[width - x0 - g.image_px[0] : width - x0 - 3 * quarter]
    right_in_file = row[width - x0 - quarter : width - x0]
    assert np.all(right_in_file == 0)  # bright → full ink, now on the right
    assert np.all(left_in_file == 65535)


def test_physical_size_is_exact() -> None:
    fit = build_negative(mono(np.zeros((300, 200), np.uint8)), spec(), lut=None).geometry
    assert fit.image_px == (mm_to_px(60, PPI), mm_to_px(90, PPI))  # same 2:3 aspect
    assert fit.image.w_mm == pytest.approx(fit.image_px[0] / PPI * 25.4)
    assert fit.canvas_px[0] == mm_to_px(fit.canvas_mm[0], PPI)
    wide = build_negative(mono(np.zeros((100, 300), np.uint8)), spec(), lut=None).geometry
    assert wide.image_px == (mm_to_px(60, PPI), mm_to_px(20, PPI))  # fit: whole photo inside
    fill = build_negative(mono(np.zeros((100, 300), np.uint8)), spec(fit="fill"), lut=None)
    assert fill.geometry.image_px == (mm_to_px(60, PPI), mm_to_px(90, PPI))
    x, _, w, h = fill.geometry.crop_px
    assert (h, x) == (100, (300 - w) // 2)  # centred crop of the width
    assert w / h == pytest.approx(60 / 90, abs=0.01)


def test_16_bit_photo_stays_16_bit() -> None:
    ramp = np.tile(np.linspace(0, 65535, 2000).astype(np.uint16), (10, 1))
    neg = build_negative(mono(ramp), spec(box_mm=(200.0, 10.0), ppi=300), lut=None)
    assert neg.codes.dtype == np.uint16
    assert neg.file.bits == 16
    x0 = mm_to_px(10, 300)
    row = neg.codes[x0 + 3, ::-1][x0 : x0 + neg.geometry.image_px[0]]
    assert len(np.unique(row)) > 1000  # an 8-bit file could hold at most 256


def test_8_bit_is_explicit_and_dithered() -> None:
    neg = build_negative(mono(np.zeros((30, 20), np.uint8)), spec(bits=8), lut=None)
    assert neg.codes.dtype == np.uint8
    assert neg.file.dither == "ordered-8x8"


def test_rgb_mode_repeats_the_grey() -> None:
    neg = build_negative(mono(np.zeros((30, 20), np.uint8)), spec(mode="rgb"), lut=None)
    assert neg.codes.shape[2] == 3
    assert np.array_equal(neg.codes[..., 0], neg.codes[..., 2])


def test_curve_goes_on_photo_and_strip_only() -> None:
    rng = np.random.default_rng(1)
    m = mono(rng.integers(0, 65536, (30, 20), dtype=np.uint16))
    neg = build_negative(m, spec(profile_id="cal-01-v0", profile_status="draft"), lut=GAMMA_LUT)
    p = neg.positive.p.astype(np.float64)
    tonal = neg.positive.tonal
    expected = 1 - np.where(tonal, GAMMA_LUT(p), p)
    got = neg.codes[:, ::-1].astype(np.float64) / 65535
    assert np.abs(got - expected).max() <= 0.5 / 65535 + 1e-6
    # margins, frame and text are pure: never a grey outside the tonal areas
    assert set(np.unique(neg.codes[:, ::-1][~tonal]).tolist()) <= {0, 65535}
    strip = neg.control_strip
    assert [s.p for s in strip] == pytest.approx(wedge_codes(11).tolist())
    assert [s.p_written for s in strip] == pytest.approx(GAMMA_LUT(wedge_codes(11)).tolist())
    assert all(s.kind == "control_strip" and s.tonal for s in strip)


def test_strip_patches_hold_their_values_in_the_file() -> None:
    neg = build_negative(mono(np.zeros((300, 200), np.uint8)), spec(), lut=None)
    for s in neg.control_strip:
        r = s.rect
        cx, cy = mm_to_px(r.x_mm + r.w_mm / 2, PPI), mm_to_px(r.y_mm + r.h_mm / 2, PPI)
        assert neg.codes[cy, -1 - cx] == round(65535 * (1 - s.p))  # type: ignore[operator]


def test_curve_and_profile_go_together() -> None:
    m = mono(np.zeros((3, 2), np.uint8))
    with pytest.raises(ValueError, match="profile_id"):
        build_negative(m, spec(), lut=GAMMA_LUT)
    with pytest.raises(ValueError, match="dimensioni"):
        spec(box_mm=(0.0, 10.0))


def test_warnings_for_orientation_and_enlargement() -> None:
    place: Placement = place_photo((300, 100), spec(box_mm=(60.0, 90.0)))
    assert any("orizzontale" in w and "90 × 60" in w for w in place.warnings)
    small = place_photo((60, 90), spec(box_mm=(60.0, 90.0), ppi=360))
    assert any("ingrandita" in w for w in small.warnings)
    fine = place_photo((3000, 4500), spec(box_mm=(60.0, 90.0), ppi=360))
    assert fine.warnings == []


def test_narrow_image_widens_the_film_for_strip_and_label() -> None:
    neg = build_negative(mono(np.zeros((300, 30), np.uint8)), spec(), lut=None)
    g = neg.geometry
    assert g.image.w_mm < 10
    assert g.canvas_mm[0] > 11 * 4 + 20  # strip of 4 mm patches plus margins
    assert neg.control_strip[-1].rect.x_mm + neg.control_strip[-1].rect.w_mm < g.canvas_mm[0]
