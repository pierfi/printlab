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
