"""Patch sampling: central ROI, median, MAD, weight, flags (MATH §3.2)."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import cv2
import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import S_FLOOR, patch_weight

FloatArray = NDArray[np.float64]
ToPx = Callable[[FloatArray], FloatArray]

ROI_FRACTION: Final = 0.6
"""Side of the central ROI as a fraction of the patch side (MATH §3.2)."""
MAD_TO_SIGMA: Final = 1.4826
CONTAMINATION_FACTOR: Final = 3.0
"""A reading whose ``s`` exceeds this many times the median ``s`` is "contaminated"."""
OUTLIER_SIGMAS: Final = 5.0
OUTLIER_FRACTION: Final = 0.02
"""More than this fraction of ROI pixels farther than ``5 · max(s, s_floor)`` from the median
→ "contaminated": the robust ``s`` cannot see a scratch or stain on less than half the ROI."""
CONTAMINATED_WEIGHT_FACTOR: Final = 0.25
"""Contaminated readings keep a quarter of their weight (provisional, MATH §3.2)."""
MIN_PIXELS: Final = 25
CLIP_FRACTION: Final = 0.01
"""More than this fraction of ROI pixels at 0 or full scale → flag "clipped"."""
_SHIFT: Final = 4  # sub-pixel bits for cv2.fillPoly


class SamplingError(ValueError):
    """A patch cannot be measured (outside the scan, too few pixels); message in Italian."""


@dataclass(frozen=True)
class RectMM:
    """Rectangle in the sheet frame (mm). Unlike the layout ``Rect`` it may lie outside the
    page (e.g. the covered paper margin, REF_PAPER)."""

    x: float
    y: float
    w: float
    h: float

    def shrunk(self, fraction: float) -> "RectMM":
        """Same centre, sides scaled by ``fraction``."""
        cx, cy = self.x + self.w / 2, self.y + self.h / 2
        w, h = self.w * fraction, self.h * fraction
        return RectMM(cx - w / 2, cy - h / 2, w, h)

    def corners(self) -> FloatArray:
        x0, y0, x1, y1 = self.x, self.y, self.x + self.w, self.y + self.h
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float64)

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.w / 2, self.y + self.h / 2


@dataclass(frozen=True)
class PatchStats:
    m: float
    s: float
    n: int
    w: float
    clipped: bool
    outliers: float
    """Fraction of ROI pixels farther than ``OUTLIER_SIGMAS · max(s, s_floor)`` from ``m``."""


def roi_polygon(rect: RectMM, to_px: ToPx, fraction: float = ROI_FRACTION) -> FloatArray:
    """The central ROI of a patch, projected into the scan (4 × (x, y) pixels)."""
    return to_px(rect.shrunk(fraction).corners())


def pixels_in_polygon(channel: NDArray[np.floating], poly: FloatArray) -> FloatArray:
    """Values of the pixels whose centre lies inside ``poly`` (original pixels, no
    resampling). Raises if the polygon is not entirely inside the image."""
    h, w = channel.shape[:2]
    x0, y0 = np.floor(poly.min(axis=0)).astype(int)
    x1, y1 = np.ceil(poly.max(axis=0)).astype(int)
    if x0 < 0 or y0 < 0 or x1 >= w or y1 >= h:
        raise SamplingError("zona fuori dalla scansione")
    mask = np.zeros((y1 - y0 + 1, x1 - x0 + 1), dtype=np.uint8)
    pts = np.round((poly - [x0, y0]) * (1 << _SHIFT)).astype(np.int32).reshape(-1, 1, 2)
    cv2.fillPoly(mask, [pts], 1, lineType=cv2.LINE_8, shift=_SHIFT)
    return np.asarray(channel[y0 : y1 + 1, x0 : x1 + 1][mask.astype(bool)], dtype=np.float64)


def robust_stats(values: FloatArray) -> tuple[float, float]:
    """Median and robust standard deviation ``1.4826 · MAD``."""
    m = float(np.median(values))
    return m, float(MAD_TO_SIGMA * np.median(np.abs(values - m)))


def sample_patch(
    channel: NDArray[np.floating],
    rect: RectMM,
    to_px: ToPx,
    *,
    fraction: float = ROI_FRACTION,
    full_scale: tuple[float, float] = (0.0, 1.0),
    name: str = "",
) -> PatchStats:
    """Median, robust std, pixel count and weight of the central ROI of one patch."""
    try:
        values = pixels_in_polygon(channel, roi_polygon(rect, to_px, fraction))
    except SamplingError as exc:
        raise SamplingError(f"{name}: {exc} (scansione parziale?)") from exc
    if values.size < MIN_PIXELS:
        raise SamplingError(
            f"{name}: solo {values.size} pixel nella zona di misura (risoluzione troppo bassa)"
        )
    m, s = robust_stats(values)
    lo, hi = min(full_scale), max(full_scale)
    clipped = bool(np.mean((values <= lo) | (values >= hi)) > CLIP_FRACTION)
    w = float(patch_weight(values.size, s))
    outliers = float(np.mean(np.abs(values - m) > OUTLIER_SIGMAS * max(s, S_FLOOR)))
    return PatchStats(m=m, s=s, n=int(values.size), w=w, clipped=clipped, outliers=outliers)


def contaminated(
    s_values: FloatArray,
    outlier_fractions: FloatArray | None = None,
    factor: float = CONTAMINATION_FACTOR,
) -> NDArray[np.bool_]:
    """Readings that are "contaminated" (dust, scratch, stain; MATH §3.2): robust std above
    ``factor`` times the median one, or more than ``OUTLIER_FRACTION`` of outlying pixels."""
    s = np.asarray(s_values, dtype=np.float64)
    if s.size == 0:
        return np.zeros(0, dtype=bool)
    ref = max(float(np.median(s)), S_FLOOR)
    bad = s > factor * ref
    if outlier_fractions is not None:
        bad |= np.asarray(outlier_fractions, dtype=np.float64) > OUTLIER_FRACTION
    return np.asarray(bad, dtype=np.bool_)
