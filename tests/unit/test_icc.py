"""io/icc.py (R-16): the matrix/TRC reader, cross-checked against littlecms through Pillow.

The profiles are built here, byte by byte, from the ICC.1 specification: no third-party files.
"""

import struct
from io import BytesIO
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageCms

from printlab.core.color import lstar_from_y, srgb_to_linear
from printlab.io.icc import IccError, ToneCurve, parse_icc


def lcms_lstar(profile: bytes, pixels: np.ndarray, mode: str) -> np.ndarray:
    """L* (0..1) of 8-bit pixels according to littlecms."""
    src = ImageCms.ImageCmsProfile(BytesIO(profile))
    lab = ImageCms.createProfile("LAB")
    t = ImageCms.buildTransform(src, lab, mode, "LAB")
    out = ImageCms.applyTransform(Image.fromarray(pixels, mode), t)
    assert out is not None
    return np.asarray(out)[..., 0].astype(np.float64) / 255


@pytest.fixture(scope="module")
def colors() -> np.ndarray:
    rng = np.random.default_rng(7)
    return rng.integers(0, 256, size=(16, 16, 3), dtype=np.uint8)


def my_lstar_rgb(profile: bytes, pixels: np.ndarray) -> np.ndarray:
    icc = parse_icc(profile)
    assert icc.trc is not None
    x = pixels.astype(np.float64) / 255
    lin = np.stack([icc.trc[c](x[..., c]) for c in range(3)], axis=2)
    return lstar_from_y(lin @ np.asarray(icc.luminance_weights))


@pytest.mark.parametrize("kind", ["gamma", "table"])
def test_rgb_matrix_trc_matches_littlecms(kind: str, colors: np.ndarray, icc: Any) -> None:
    if kind == "gamma":
        curve = icc.curv_gamma(563 / 256)
    else:
        curve = icc.curv_table(np.linspace(0, 1, 256) ** 1.8)
    profile = icc.rgb(curve)
    parsed = parse_icc(profile)
    assert parsed.is_matrix_trc
    assert parsed.description == "printlab test RGB"
    assert parsed.luminance_weights == pytest.approx((0.3111242, 0.6256560, 0.0632197), abs=1e-4)
    diff = np.abs(my_lstar_rgb(profile, colors) - lcms_lstar(profile, colors, "RGB"))
    assert diff.max() < 0.006  # one 8-bit step of L* in Pillow's LAB mode is 0.0039


def test_builtin_srgb_v4_parametric_matches_iec_curve(colors: np.ndarray) -> None:
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    icc = parse_icc(profile)
    assert icc.version == "4.4"
    assert icc.trc is not None
    assert icc.trc[0].kind == "para"
    assert icc.trc[0].function == 3
    x = np.linspace(0, 1, 1001)
    assert np.abs(icc.trc[1](x) - srgb_to_linear(x)).max() < 1e-4
    assert sum(icc.luminance_weights) == pytest.approx(1.0, abs=1e-3)
    diff = np.abs(my_lstar_rgb(profile, colors) - lcms_lstar(profile, colors, "RGB"))
    assert diff.max() < 0.006


def test_gray_profile_matches_littlecms(icc: Any) -> None:
    profile = icc.gray(2.2)
    parsed = parse_icc(profile)
    assert parsed.color_space == "GRAY"
    assert parsed.is_matrix_trc
    assert parsed.trc is not None
    v = np.arange(256, dtype=np.uint8).reshape(16, 16)
    mine = lstar_from_y(parsed.trc[0](v / 255))
    assert np.abs(mine - lcms_lstar(profile, v, "L")).max() < 0.006


@pytest.mark.parametrize(
    ("function", "params", "x", "expected"),
    [
        (0, (2.0,), 0.5, 0.25),
        (1, (1.0, 2.0, -0.5), 0.2, 0.0),  # below -b/a
        (1, (1.0, 2.0, -0.5), 0.5, 0.5),
        (2, (1.0, 2.0, -0.5, 0.1), 0.2, 0.1),
        (2, (1.0, 2.0, -0.5, 0.1), 0.5, 0.6),
        (3, (2.0, 1.0, 0.0, 0.5, 0.1), 0.05, 0.025),  # linear segment c·x
        (3, (2.0, 1.0, 0.0, 0.5, 0.1), 0.5, 0.25),
        (4, (1.0, 1.0, 0.0, 0.5, 0.1, 0.2, 0.01), 0.05, 0.035),
        (4, (1.0, 1.0, 0.0, 0.5, 0.1, 0.2, 0.01), 0.5, 0.7),
    ],
)
def test_parametric_curves_follow_the_spec(
    function: int, params: tuple[float, ...], x: float, expected: float
) -> None:
    curve = ToneCurve("para", params, function)
    assert float(curve(np.array([x]))[0]) == pytest.approx(expected)


def test_identity_curve_and_missing_matrix(icc: Any) -> None:
    curv0 = b"curv\0\0\0\0" + struct.pack(">I", 0)
    parsed = parse_icc(icc.build("RGB", {"rTRC": curv0, "gTRC": curv0, "bTRC": curv0}))
    assert parsed.trc is not None
    assert parsed.trc[0].kind == "identity"
    assert not parsed.is_matrix_trc  # no colorants: a LUT-only profile looks like this
    with pytest.raises(IccError, match="coloranti"):
        parsed.luminance_weights  # noqa: B018


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b[:100],  # truncated header
        lambda b: b[:36] + b"xxxx" + b[40:],  # no 'acsp' signature
        lambda b: b[: len(b) - 20],  # tags beyond the end
        lambda b: b[:16] + b"CMYK" + b[20:],  # unsupported colour space
    ],
    ids=["truncated", "signature", "tag-out", "cmyk"],
)
def test_malformed_profiles_are_refused(mutate: object, icc: Any) -> None:
    profile = icc.rgb(icc.curv_gamma(2.2))
    with pytest.raises(IccError):
        parse_icc(mutate(profile))  # type: ignore[operator]
