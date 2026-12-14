"""negative/mono.py (MATH §13): photo → linear luminance → p = sRGB(Y)."""

from typing import Any

import numpy as np
import pytest
from PIL import ImageCms

from printlab.core.color import (
    REC709,
    linear_to_srgb,
    normalize_weights,
    srgb_to_linear,
)
from printlab.io.images import ImageReadError, Photo
from printlab.negative.mono import CropBox, resample_positive, to_mono


def photo(data: np.ndarray, icc: bytes | None = None) -> Photo:
    h, w = data.shape[:2]
    return Photo(data, "TIFF", 1, icc, None, (w, h))  # type: ignore[arg-type]


def test_srgb_encoding_round_trip() -> None:
    v = np.linspace(0, 1, 4097)
    assert np.abs(linear_to_srgb(srgb_to_linear(v)) - v).max() < 1e-12


@pytest.mark.parametrize("dtype", [np.uint8, np.uint16])
def test_neutral_grey_keeps_its_value(dtype: type) -> None:
    full = np.iinfo(dtype).max
    v = np.linspace(0, full, 64).round().astype(dtype)
    rgb = np.repeat(np.tile(v, (4, 1))[:, :, None], 3, axis=2)
    m = to_mono(photo(rgb))
    p = m.positive(*m.size)
    assert np.abs(p - np.tile(v, (4, 1)) / full).max() < 1e-5
    gray = to_mono(photo(np.tile(v, (4, 1))))
    assert np.abs(gray.positive(*gray.size) - np.tile(v, (4, 1)) / full).max() < 1e-5
    assert gray.color.weights is None
    assert gray.color.model == "srgb-assumed"


def test_untagged_primaries_use_rec709_luminance() -> None:
    rgb = np.zeros((1, 3, 3), np.uint8)
    for c in range(3):
        rgb[0, c, c] = 255
    m = to_mono(photo(rgb))
    assert m.y[0] == pytest.approx(REC709, abs=1e-6)
    assert m.color.model == "srgb-assumed"
    assert "assumo sRGB" in m.color.warnings[0]


def test_mixer_weights_act_on_linear_channels() -> None:
    rgb = np.array([[[255, 0, 0], [0, 0, 255], [128, 128, 128]]], np.uint8)
    m = to_mono(photo(rgb), (2.0, 0.0, 0.0))  # "red filter": normalized to (1, 0, 0)
    assert m.color.weights == (1.0, 0.0, 0.0)
    p = m.positive(*m.size)
    assert p[0, 0] == pytest.approx(1.0)  # red becomes white
    assert p[0, 1] == pytest.approx(0.0)  # blue becomes black (dark sky)
    assert p[0, 2] == pytest.approx(128 / 255, abs=1e-6)  # greys never change


@pytest.mark.parametrize("bad", [(-1.0, 1.0, 1.0), (0.0, 0.0, 0.0), (float("nan"), 1.0, 1.0)])
def test_invalid_weights(bad: tuple[float, float, float]) -> None:
    with pytest.raises(ValueError, match="pesi"):
        normalize_weights(bad)


def test_weights_on_grey_photo_are_ignored_with_a_note() -> None:
    m = to_mono(photo(np.full((2, 2), 100, np.uint8)), (1.0, 0.0, 0.0))
    assert any("non si applicano" in w for w in m.color.warnings)


def test_embedded_srgb_profile_agrees_with_untagged() -> None:
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    rng = np.random.default_rng(3)
    rgb = rng.integers(0, 65536, (20, 20, 3), dtype=np.uint16)
    tagged, untagged = to_mono(photo(rgb, srgb)), to_mono(photo(rgb))
    assert tagged.color.model == "icc-matrix-trc"
    assert tagged.color.profile == "sRGB built-in"
    assert not tagged.color.warnings
    # D50-adapted colorants vs Rec.709: the luminance weights differ by about 0.01
    assert np.abs(tagged.y - untagged.y).max() < 0.012


def test_wide_gamut_profile_changes_saturated_colours_not_greys(icc: Any) -> None:
    profile = icc.rgb(icc.curv_gamma(563 / 256))  # Adobe RGB (1998)
    rgb = np.array([[[0, 255, 0], [128, 128, 128]]], np.uint8)
    m = to_mono(photo(rgb, profile))
    assert m.color.weights == pytest.approx((0.3111, 0.6257, 0.0632), abs=1e-3)
    assert m.y[0, 0] == pytest.approx(0.6257, abs=1e-3)  # Adobe green is less luminous
    grey = (128 / 255) ** (563 / 256)
    assert m.y[0, 1] == pytest.approx(grey, abs=1e-4)


def test_grey_profile(icc: Any) -> None:
    m = to_mono(photo(np.full((2, 2), 128, np.uint8), icc.gray(1.0)))  # linear grey
    assert m.color.model == "icc-gray-trc"
    assert m.y[0, 0] == pytest.approx(128 / 255, abs=1e-6)
    assert m.positive(2, 2)[0, 0] == pytest.approx(float(linear_to_srgb(np.array(128 / 255))))


def test_profiles_that_cannot_be_used(icc: Any) -> None:
    rgb = np.zeros((2, 2, 3), np.uint8)
    with pytest.raises(ImageReadError, match="non utilizzabile"):
        to_mono(photo(rgb, b"garbage"))
    with pytest.raises(ImageReadError, match="GRAY ma la foto è RGB"):
        to_mono(photo(rgb, icc.gray(2.2)))
    curv = icc.curv_gamma(2.2)
    lut_only = icc.build("RGB", {"rTRC": curv, "gTRC": curv, "bTRC": curv})
    with pytest.raises(ImageReadError, match="tabelle"):
        to_mono(photo(rgb, lut_only))


def test_resampling_preserves_mean_luminance_and_crop() -> None:
    stripes = np.zeros((40, 40), np.float32)
    stripes[:, ::2] = 1.0  # black and white lines, linear mean 0.5
    p = resample_positive(stripes, 10, 10)
    assert p.shape == (10, 10)
    assert float(srgb_to_linear(p).mean()) == pytest.approx(0.5, abs=1e-3)
    # averaging the encoded values instead would give 0.5 encoded = 0.21 linear
    m = to_mono(photo(np.tile(np.arange(100, dtype=np.uint8), (50, 1))))
    out = m.positive(10, 50, CropBox(20, 0, 10, 50))
    assert out.shape == (50, 10)
    assert np.allclose(out[0], np.arange(20, 30) / 255, atol=1e-5)
