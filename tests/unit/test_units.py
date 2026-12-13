"""core/units.py: mm ↔ px, 8/16-bit quantization, wedge codes (MATH §1.4, §2.1)."""

import numpy as np
import pytest

from printlab.core.units import (
    from_uint16,
    mm_to_px,
    page_size_px,
    px_to_mm,
    quantize_8bit_exact,
    to_uint16,
    wedge_codes,
)


@pytest.mark.parametrize(
    ("ppi", "expected"), [(360, (2976, 4209)), (300, (2480, 3508)), (600, (4961, 7016))]
)
def test_a4_size_in_pixels(ppi: int, expected: tuple[int, int]) -> None:
    assert page_size_px(210, 297, ppi) == expected


def test_round_half_up_not_bankers() -> None:
    # 2.5 px exactly: 2.5 / 72 * 25.4 mm at 72 ppi
    assert mm_to_px(2.5 / 72 * 25.4, 72) == 3
    assert mm_to_px(25.4, 100) == 100


def test_px_to_mm_inverse() -> None:
    assert px_to_mm(mm_to_px(100, 360), 360) == pytest.approx(100, abs=25.4 / 360)


@pytest.mark.parametrize("bad", [(-1, 300), (10, 0), (10, -5)])
def test_mm_to_px_rejects_invalid(bad: tuple[float, float]) -> None:
    with pytest.raises(ValueError, match="must be"):
        mm_to_px(*bad)


@pytest.mark.parametrize("n", [11, 21, 31, 51, 256])
def test_wedge_codes_are_exact_8bit(n: int) -> None:
    p = wedge_codes(n)
    codes = p * 255
    assert np.array_equal(codes, np.round(codes))  # exactly representable
    assert p[0] == 0.0
    assert p[-1] == 1.0
    assert np.all(np.diff(p) > 0)
    # half-up rounding: ties (e.g. n = 31, 255·p = 8.5·i) move by exactly half a code
    assert np.max(np.abs(p - np.linspace(0, 1, n))) <= 0.5 / 255 + 1e-12


def test_wedge_21_differs_from_theory_by_less_than_0_2_percent() -> None:
    assert np.max(np.abs(wedge_codes(21) - np.linspace(0, 1, 21))) < 0.002


def test_wedge_codes_theoretical_when_requested() -> None:
    assert np.array_equal(wedge_codes(21, eight_bit_exact=False), np.arange(21) / 20)


@pytest.mark.parametrize("n", [1, 257])
def test_wedge_codes_reject_bad_n(n: int) -> None:
    with pytest.raises(ValueError, match="wedge steps"):
        wedge_codes(n)


def test_quantize_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        quantize_8bit_exact([0.5, 1.2])


def test_uint16_round_trip_is_exact() -> None:
    codes = np.arange(65536, dtype=np.uint16)
    assert np.array_equal(to_uint16(from_uint16(codes)), codes)
    assert from_uint16(codes).dtype == np.float32


def test_uint16_extremes_and_errors() -> None:
    assert to_uint16([0.0, 1.0]).tolist() == [0, 65535]
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        to_uint16([1.0001])
    with pytest.raises(TypeError):
        from_uint16(np.zeros(3, dtype=np.uint8))  # type: ignore[arg-type]


# --- ordered dithering (8-bit files)


def test_dither_keeps_exact_codes_exact() -> None:
    from printlab.core.units import to_uint8_ordered_dither

    k = np.arange(256)
    img = np.repeat((k / 255)[None, :], 16, axis=0)
    out = to_uint8_ordered_dither(img)
    assert np.array_equal(out, np.repeat(k[None, :], 16, axis=0).astype(np.uint8))


def test_dither_preserves_mean_of_intermediate_values() -> None:
    from printlab.core.units import to_uint8_ordered_dither

    v = (100 + 0.3) / 255
    out = to_uint8_ordered_dither(np.full((64, 64), v))
    assert set(np.unique(out).tolist()) == {100, 101}
    assert out.mean() == pytest.approx(100.3, abs=0.02)


def test_dither_rejects_bad_input() -> None:
    from printlab.core.units import to_uint8_ordered_dither

    with pytest.raises(ValueError, match="2-D"):
        to_uint8_ordered_dither(np.zeros(4))
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        to_uint8_ordered_dither(np.full((2, 2), 1.5))
