"""Measurement spaces (MATH §3.3)."""

import numpy as np
import pytest

from printlab.measure.spaces import (
    SpaceUnavailableError,
    full_scale,
    linearization,
    lstar_from_y,
    measurement_channel,
    srgb_to_linear,
)


def test_srgb_decoding_known_values() -> None:
    v = np.array([0.0, 0.04045, 0.5, 1.0])
    out = srgb_to_linear(v)
    assert out[0] == 0.0
    assert out[1] == pytest.approx(0.04045 / 12.92)
    assert out[2] == pytest.approx(0.21404, abs=1e-5)
    assert out[3] == pytest.approx(1.0)


def test_srgb_decoding_is_continuous_and_increasing() -> None:
    v = np.linspace(0, 1, 10001)
    out = srgb_to_linear(v)
    assert np.all(np.diff(out) > 0)
    assert np.max(np.abs(np.diff(out))) < 1e-3  # no jump at the 0.04045 knee


def test_lstar_of_reference_greys() -> None:
    assert lstar_from_y(np.array([0.0, 0.18, 1.0])) == pytest.approx([0.0, 0.4950, 1.0], abs=1e-4)


def test_red_takes_the_red_channel_and_gray_stays_gray() -> None:
    rgb = np.zeros((2, 2, 3))
    rgb[..., 0], rgb[..., 1], rgb[..., 2] = 0.3, 0.6, 0.9
    assert np.all(measurement_channel(rgb, "red") == 0.3)
    gray = np.full((2, 2), 0.4)
    assert np.all(measurement_channel(gray, "red") == 0.4)


def test_luma_uses_rec709_weights_on_linear_values() -> None:
    rgb = np.zeros((1, 1, 3))
    rgb[..., 1] = 1.0  # pure green
    assert measurement_channel(rgb, "luma")[0, 0] == pytest.approx(0.7152)
    grey = np.full((1, 1, 3), 0.5)
    assert measurement_channel(grey, "luma")[0, 0] == pytest.approx(0.21404, abs=1e-5)


def test_float32_images_stay_float32() -> None:
    img = np.full((4, 4, 3), 0.5, dtype=np.float32)
    for space in ("red", "luma"):
        assert measurement_channel(img, space).dtype == np.float32
    assert measurement_channel(img, "lstar", allow_provisional=True).dtype == np.float32


@pytest.mark.parametrize("space", ["lstar", "density"])
def test_provisional_spaces_need_explicit_consent(space: str) -> None:
    with pytest.raises(SpaceUnavailableError, match="R4"):
        measurement_channel(np.ones((2, 2, 3)), space)  # type: ignore[arg-type]
    assert linearization(space) == "srgb-provisional"  # type: ignore[arg-type]


def test_density_relative_to_paper_is_minus_log_of_reflectance_ratio() -> None:
    enc = np.array([[1.0, 0.5]])  # sRGB-encoded red
    d = measurement_channel(enc, "density", allow_provisional=True)
    assert d[0, 0] == pytest.approx(0.0)
    assert d[0, 1] - d[0, 0] == pytest.approx(-np.log10(0.21404), abs=1e-4)
    assert full_scale("density") == pytest.approx((4.0, 0.0))
    assert np.isfinite(
        measurement_channel(np.zeros((1, 1)), "density", allow_provisional=True)
    ).all()


def test_red_needs_no_linearization() -> None:
    assert linearization("red") == "none"
