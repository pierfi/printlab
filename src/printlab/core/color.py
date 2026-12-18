"""Colour to grey for the positive (MATH §13): linear light, mixer weights, sRGB encoding.

Pure functions on arrays. float32 images stay float32 (memory, CLAUDE.md); anything else is
computed in float64.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.floating]

REC709: Final = (0.2126, 0.7152, 0.0722)
"""Luminance weights of linear sRGB / Rec.709 primaries (D65)."""


def _float(v: NDArray[np.floating]) -> FloatArray:
    x = np.asarray(v)
    return x if x.dtype == np.float32 else np.asarray(x, dtype=np.float64)


def srgb_to_linear(v: NDArray[np.floating]) -> FloatArray:
    """IEC 61966-2-1 decoding of values in ``[0, 1]``."""
    x = np.clip(_float(v), 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(x.dtype)


def linear_to_srgb(y: NDArray[np.floating]) -> FloatArray:
    """IEC 61966-2-1 encoding of linear values in ``[0, 1]``: inverse of :func:`srgb_to_linear`."""
    t = np.clip(_float(y), 0.0, 1.0)
    return np.where(t <= 0.0031308, 12.92 * t, 1.055 * t ** (1 / 2.4) - 0.055).astype(t.dtype)


def lstar_from_y(y: NDArray[np.floating]) -> FloatArray:
    """CIE 1976 ``L*`` of relative luminance ``Y/Yn`` in ``[0, 1]``, scaled to ``[0, 1]``."""
    t = np.clip(_float(y), 0.0, 1.0)
    eps = (6 / 29) ** 3
    f = np.where(t > eps, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    return ((116 * f - 16) / 100).astype(t.dtype)


def normalize_weights(weights: tuple[float, float, float]) -> tuple[float, float, float]:
    """Mixer weights scaled to sum 1, so that white stays white (MATH §13.2)."""
    w = np.asarray(weights, dtype=np.float64)
    if not np.all(np.isfinite(w)) or np.any(w < 0) or w.sum() <= 0:
        raise ValueError(
            f"pesi del mixer non validi {weights}: servono tre numeri ≥ 0 con somma > 0"
        )
    r, g, b = (w / w.sum()).tolist()
    return (r, g, b)


def mix_to_luminance(
    linear_rgb: NDArray[np.floating], weights: tuple[float, float, float]
) -> FloatArray:
    """``Y = w_r R + w_g G + w_b B`` on linear channels ``(H, W, 3)``; weights must sum to 1."""
    x = _float(linear_rgb)
    if x.ndim != 3 or x.shape[2] != 3:
        raise ValueError(f"expected (H, W, 3) linear RGB, got {x.shape}")
    w = np.asarray(weights, dtype=x.dtype)
    return np.clip(x @ w, 0.0, 1.0).astype(x.dtype)


def positive_from_luminance(y: NDArray[np.floating]) -> FloatArray:
    """The positive ``p`` of a linear luminance: ``p = sRGB(Y)`` (MATH §13.3)."""
    return linear_to_srgb(y)


# ---- CIELAB for the print preview (MATH §11, R-12) ---------------------------------------------

SRGB_TO_XYZ_D65: Final = np.array(
    [[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]
)
"""IEC 61966-2-1: linear sRGB → XYZ, white D65 (the 4-digit matrix of the standard)."""
BRADFORD_D65_TO_D50: Final = np.array(
    [
        [1.0478112, 0.0228866, -0.0501270],
        [0.0295424, 0.9904844, -0.0170491],
        [-0.0092345, 0.0150436, 0.7521316],
    ]
)
"""Bradford chromatic adaptation D65 → D50 (Lindbloom)."""
D50: Final = (0.96422, 1.0, 0.82521)
"""ASTM E308 white D50: the white of every Lab in Print Lab."""
SRGB_TO_XYZ_D50: Final = BRADFORD_D65_TO_D50 @ SRGB_TO_XYZ_D65
"""Linear sRGB → XYZ D50, as the colorants of an sRGB ICC profile."""

_EPS: Final = 216 / 24389
_KAPPA: Final = 24389 / 27


def xyz_to_lab(xyz: NDArray[np.floating], white: tuple[float, float, float] = D50) -> FloatArray:
    """CIE 1976 ``L*a*b*`` of XYZ ``(..., 3)`` relative to ``white`` (MATH §11)."""
    t = np.asarray(xyz, dtype=np.float64) / np.asarray(white, dtype=np.float64)
    f = np.where(t > _EPS, np.cbrt(t), (_KAPPA * t + 16) / 116)
    return np.stack(
        [116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])],
        axis=-1,
    )


def lab_to_xyz(lab: NDArray[np.floating], white: tuple[float, float, float] = D50) -> FloatArray:
    """Inverse of :func:`xyz_to_lab`."""
    lab = np.asarray(lab, dtype=np.float64)
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], axis=-1)
    t = np.where(f**3 > _EPS, f**3, (116 * f - 16) / _KAPPA)
    t[..., 1] = np.where(lab[..., 0] > _KAPPA * _EPS, fy**3, lab[..., 0] / _KAPPA)
    return t * np.asarray(white, dtype=np.float64)


def lab_to_display_srgb(lab: NDArray[np.floating]) -> tuple[FloatArray, NDArray[np.bool_]]:
    """Lab D50 → Bradford → sRGB for the screen, encoded in ``[0, 1]``; plus a boolean mask of
    the colours outside sRGB, clipped (MATH §11)."""
    xyz = lab_to_xyz(lab)
    linear = xyz @ np.linalg.inv(SRGB_TO_XYZ_D50).T
    outside = np.any((linear < -1e-4) | (linear > 1 + 1e-4), axis=-1)
    return linear_to_srgb(np.clip(linear, 0.0, 1.0)), outside
