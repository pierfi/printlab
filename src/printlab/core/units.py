"""Physical units and quantization (MATH §1.4, §2.1).

This is the only place where millimetres become pixels.
"""

import math

import numpy as np
from numpy.typing import ArrayLike, NDArray

MM_PER_INCH = 25.4
MAX_8BIT = 255
MAX_16BIT = 65535


def _round_half_up(x: float) -> int:
    """Round to nearest integer, halves away from -inf (not banker's rounding)."""
    return math.floor(x + 0.5)


def mm_to_px(mm: float, ppi: float) -> int:
    """``px = round(mm / 25.4 × ppi)`` with half-up rounding (R-05, decision 7)."""
    if ppi <= 0:
        raise ValueError(f"ppi must be positive, got {ppi}")
    if mm < 0:
        raise ValueError(f"mm must be non-negative, got {mm}")
    return _round_half_up(mm / MM_PER_INCH * ppi)


def px_to_mm(px: float, ppi: float) -> float:
    """Inverse of :func:`mm_to_px` without rounding."""
    if ppi <= 0:
        raise ValueError(f"ppi must be positive, got {ppi}")
    return px / ppi * MM_PER_INCH


def page_size_px(width_mm: float, height_mm: float, ppi: float) -> tuple[int, int]:
    """Page size in pixels as ``(width, height)``."""
    return mm_to_px(width_mm, ppi), mm_to_px(height_mm, ppi)


def quantize_8bit_exact(p: ArrayLike) -> NDArray[np.float64]:
    """Snap values to codes exactly representable at 8 bit: ``round(255 p) / 255`` (MATH §2.1).

    Uses half-up rounding so that the result does not depend on banker's rounding.
    """
    arr = np.asarray(p, dtype=np.float64)
    if np.any((arr < 0) | (arr > 1)) or not np.all(np.isfinite(arr)):
        raise ValueError("values must be finite and in [0, 1]")
    return np.floor(arr * MAX_8BIT + 0.5) / MAX_8BIT


def wedge_codes(n: int, *, eight_bit_exact: bool = True) -> NDArray[np.float64]:
    """Positive values of an ``n``-step wedge, ``p_i = i / (n − 1)`` (MATH §2.1).

    With ``eight_bit_exact`` the values are snapped with :func:`quantize_8bit_exact`; these are the
    values actually written to file and must be the ones saved in the layout and used in the fit.
    """
    if not 2 <= n <= MAX_8BIT + 1:
        raise ValueError(f"wedge steps must be in [2, 256], got {n}")
    p = np.arange(n, dtype=np.float64) / (n - 1)
    return quantize_8bit_exact(p) if eight_bit_exact else p


def to_uint16(img: ArrayLike) -> NDArray[np.uint16]:
    """Quantize ``[0, 1]`` floats to 16-bit codes (half-up). Out-of-range input is an error."""
    arr = np.asarray(img, dtype=np.float64)
    if np.any((arr < 0) | (arr > 1)) or not np.all(np.isfinite(arr)):
        raise ValueError("image values must be finite and in [0, 1]")
    return np.floor(arr * MAX_16BIT + 0.5).astype(np.uint16)


def from_uint16(codes: NDArray[np.uint16]) -> NDArray[np.float32]:
    """16-bit codes to ``float32`` in ``[0, 1]`` (in-memory image convention, MATH §1.3)."""
    if codes.dtype != np.uint16:
        raise TypeError(f"expected uint16, got {codes.dtype}")
    return (codes.astype(np.float64) / MAX_16BIT).astype(np.float32)


def _bayer(n: int) -> NDArray[np.int64]:
    """Bayer index matrix of size n×n (n a power of two), values 0 … n²−1."""
    m = np.zeros((1, 1), dtype=np.int64)
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return m


BAYER_8 = _bayer(8)


def to_uint8_ordered_dither(img: ArrayLike) -> NDArray[np.uint8]:
    """Quantize ``[0, 1]`` to 8 bit with 8×8 ordered (Bayer) dithering, deterministic.

    ``q = ⌊255 v + t⌋`` with thresholds ``t = (B + 0.5) / 64`` in ``(0, 1)``: values exactly
    representable at 8 bit (``v = k/255``) stay exactly ``k`` everywhere, so wedge patches remain
    uniform; intermediate values become a fine pattern whose mean is ``255 v``.
    """
    arr = np.asarray(img, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError("dithering expects a 2-D image")
    if np.any((arr < 0) | (arr > 1)) or not np.all(np.isfinite(arr)):
        raise ValueError("image values must be finite and in [0, 1]")
    h, w = arr.shape
    t = (BAYER_8.astype(np.float64) + 0.5) / 64
    tiles = np.tile(t, (-(-h // 8), -(-w // 8)))[:h, :w]
    # snap values within 1e-9 of an exact code, so float noise cannot drop k to k-1
    scaled = arr * MAX_8BIT
    near = np.round(scaled)
    scaled = np.where(np.abs(scaled - near) < 1e-9, near, scaled)
    return np.clip(np.floor(scaled + tiles), 0, MAX_8BIT).astype(np.uint8)


PREVIEW_MAX_SIDE = 1400
"""Long side of on-screen previews (MATH §14.1): below the 1460 px where Streamlit resamples."""


def preview_size(width: int, height: int, max_side: int = PREVIEW_MAX_SIDE) -> tuple[int, int]:
    """Size ``(w, h)`` of a preview whose long side is at most ``max_side`` (MATH §14.1):
    ``k = max(1, max(W, H) / L)``, ``w = round(W / k)``, ``h = round(H / k)``, never enlarged."""
    if width < 1 or height < 1:
        raise ValueError(f"image size must be positive, got {width} × {height}")
    if max_side < 1:
        raise ValueError(f"max_side must be positive, got {max_side}")
    k = max(1.0, max(width, height) / max_side)
    return max(1, _round_half_up(width / k)), max(1, _round_half_up(height / k))


def display_to_full(
    xd: float,
    yd: float,
    shown: tuple[float, float],
    region: tuple[float, float],
    origin: tuple[float, float] = (0.0, 0.0),
) -> tuple[float, float]:
    """A click at ``(xd, yd)`` on an image shown at ``shown = (w_d, h_d)`` px, which represents
    a region of the file ``region = (W, H)`` px starting at ``origin = (x0, y0)``, in pixel
    coordinates of the file (MATH §14.3, pixel centres): ``x = x0 + (xd + ½)·W/w_d − ½``."""
    (wd, hd), (w, h), (x0, y0) = shown, region, origin
    if wd <= 0 or hd <= 0 or w <= 0 or h <= 0:
        raise ValueError("sizes must be positive")
    return x0 + (xd + 0.5) * w / wd - 0.5, y0 + (yd + 0.5) * h / hd - 0.5


def click_error_mm(region_width: float, shown_width: float, dpi: float) -> float:
    """Uncertainty of one click, half a shown pixel, in mm of the scan (MATH §14.4):
    ``e_mm = 25,4 · (½ · W / w_d) / dpi``."""
    if region_width <= 0 or shown_width <= 0 or dpi <= 0:
        raise ValueError("sizes and dpi must be positive")
    return MM_PER_INCH * 0.5 * region_width / shown_width / dpi
