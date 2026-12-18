"""Reduced 8-bit views of images, for the screen only (MATH §14).

Measurements and files never use these views: they always work on the full-resolution data.
"""

from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from printlab.core.units import MAX_8BIT, MAX_16BIT, PREVIEW_MAX_SIDE, preview_size
from printlab.io.images import read_photo, read_scan


def as_unit_float(data: NDArray[np.generic]) -> NDArray[np.float32]:
    """File values as ``float32`` in ``[0, 1]``: ``v = q / (2ᵇ − 1)`` for 8 and 16 bit; floats
    must already be in ``[0, 1]``."""
    if data.dtype == np.uint16:
        return data.astype(np.float32) / np.float32(MAX_16BIT)
    if data.dtype == np.uint8:
        return data.astype(np.float32) / np.float32(MAX_8BIT)
    if np.issubdtype(data.dtype, np.floating):
        x = data.astype(np.float32)
        if not np.all(np.isfinite(x)) or (x.size and (x.min() < 0 or x.max() > 1)):
            raise ValueError("float images must be finite and in [0, 1]")
        return x
    raise TypeError(f"unsupported pixel type {data.dtype}")


def reduce_area(x: NDArray[np.float32], max_side: int = PREVIEW_MAX_SIDE) -> NDArray[np.float32]:
    """Shrink so that the long side is at most ``max_side``: each output pixel is the mean of
    the area it covers (``INTER_AREA``, MATH §14.1). Never enlarges."""
    h, w = x.shape[:2]
    pw, ph = preview_size(w, h, max_side)
    if (pw, ph) == (w, h):
        return x
    out = cv2.resize(x, (pw, ph), interpolation=cv2.INTER_AREA)
    return np.asarray(out, dtype=np.float32)


def to_uint8(x: NDArray[np.float32]) -> NDArray[np.uint8]:
    """``q₈ = round_half_up(255 · v)`` (MATH §14.2). Values are clipped to ``[0, 1]`` first,
    against the rounding noise of the area mean."""
    v = np.clip(x.astype(np.float64), 0.0, 1.0)
    return np.floor(v * MAX_8BIT + 0.5).astype(np.uint8)


def preview8(data: NDArray[np.generic], max_side: int = PREVIEW_MAX_SIDE) -> NDArray[np.uint8]:
    """An 8-bit view of the file values: area mean, then rounding; no stretch, no curve."""
    return to_uint8(reduce_area(as_unit_float(data), max_side))


def crop8(
    data: NDArray[np.generic], center: tuple[float, float], half: int
) -> tuple[NDArray[np.uint8], tuple[int, int]]:
    """A full-resolution 8-bit crop of about ``2·half + 1`` px around ``center`` (x, y), kept
    inside the image, with its top-left corner ``(x0, y0)`` for MATH §14.3."""
    if half < 1:
        raise ValueError("half must be at least 1")
    h, w = data.shape[:2]
    cx = min(max(round(center[0]), 0), w - 1)
    cy = min(max(round(center[1]), 0), h - 1)
    x0, y0 = max(0, cx - half), max(0, cy - half)
    x1, y1 = min(w, cx + half + 1), min(h, cy + half + 1)
    return to_uint8(as_unit_float(data[y0:y1, x0:x1])), (x0, y0)


def file_preview(
    path: Path, max_side: int = PREVIEW_MAX_SIDE, max_pixels: int | None = None
) -> tuple[NDArray[np.uint8], tuple[int, int]]:
    """Preview of an image file (TIFF, PNG, JPEG; the file is only read, its orientation tag is
    applied as for photos) with the size ``(W, H)`` of the full image."""
    from printlab.config import max_input_pixels

    photo = read_photo(path, max_input_pixels(max_pixels))
    data = photo.data
    if data.ndim == 3 and data.shape[2] == 4:
        data = data[:, :, :3]
    h, w = data.shape[:2]
    return preview8(data, max_side), (w, h)


def scan_preview(
    path: Path, max_side: int = PREVIEW_MAX_SIDE, max_pixels: int | None = None
) -> tuple[NDArray[np.uint8], tuple[int, int]]:
    """Preview of a measurement scan as stored (no orientation applied: clicks must map to the
    pixels that ``measure`` reads), with the size ``(W, H)`` of the scan."""
    data = read_scan(path, max_pixels).data
    h, w = data.shape[:2]
    return preview8(data, max_side), (w, h)
