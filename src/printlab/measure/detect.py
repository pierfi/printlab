"""Sheet detection: ArUco markers, homography mm → px, flipped-film check (MATH §3.1, R-03).

M2 uses it to prove the sheet is detectable; M3 extends it (fallback corners, overlay).
"""

from dataclasses import dataclass
from typing import Any, cast

import cv2
import numpy as np
from numpy.typing import NDArray

from printlab.model.layout import SheetLayout
from printlab.targets.markers import MARKER_IDS, dictionary

DENOISE_MM = 0.085
"""Gaussian pre-filter (≈ 2 px at 600 dpi): makes detection robust to scan noise (R-03)."""
THRESH_CONSTANT = 3.0
STRETCH_PERCENTILES = (0.5, 99.5)


def to_uint8(gray: NDArray[np.generic]) -> NDArray[np.uint8]:
    """Detection-only 8-bit view of a gray image (measurements never use it)."""
    if gray.dtype == np.uint8:
        return np.asarray(gray, dtype=np.uint8)
    if gray.dtype == np.uint16:
        return (gray.astype(np.float64) / 257).round().astype(np.uint8)
    x = np.clip(np.asarray(gray, dtype=np.float64), 0, 1)
    return (x * 255).round().astype(np.uint8)


def preprocess(gray: NDArray[np.generic], dpi: float) -> NDArray[np.uint8]:
    img = to_uint8(gray)
    sigma = DENOISE_MM / 25.4 * dpi
    if sigma > 0.3:
        img = np.asarray(cv2.GaussianBlur(img, (0, 0), sigma), dtype=np.uint8)
    lo, hi = np.percentile(img, STRETCH_PERCENTILES)
    if hi > lo:
        img = np.clip((img.astype(np.float64) - lo) * 255 / (hi - lo), 0, 255).astype(np.uint8)
    return img


def _detector() -> cv2.aruco.ArucoDetector:
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.adaptiveThreshConstant = THRESH_CONSTANT
    return cv2.aruco.ArucoDetector(dictionary(), params)


def detect_markers(gray: NDArray[np.generic], dpi: float) -> dict[int, NDArray[np.float64]]:
    """Corners (4 × (x, y), pixels) of the sheet markers found, in ArUco order: top-left,
    top-right, bottom-right, bottom-left of the marker as designed."""
    corners, ids_raw, _ = _detector().detectMarkers(preprocess(gray, dpi))
    found: dict[int, NDArray[np.float64]] = {}
    ids = cast(Any, ids_raw)  # None when nothing is found, despite the stubs
    if ids is None:
        return found
    for c, i in zip(corners, np.asarray(ids).ravel().tolist(), strict=True):
        if i in MARKER_IDS and i not in found:
            found[int(i)] = np.asarray(c, dtype=np.float64).reshape(4, 2)
    return found


@dataclass(frozen=True)
class SheetLocation:
    homography: NDArray[np.float64]
    """3×3 matrix mapping layout mm (x, y) to image pixels."""
    flipped: bool
    """True if the sheet was found only on the mirrored image (film laid the wrong way)."""
    reprojection_mm: float
    """Mean distance, in mm, between the 16 detected marker corners and the fitted model."""

    def to_px(self, xy_mm: NDArray[np.float64]) -> NDArray[np.float64]:
        pts = np.asarray(xy_mm, dtype=np.float64).reshape(-1, 1, 2)
        out = cv2.perspectiveTransform(pts, self.homography)
        return np.asarray(out, dtype=np.float64).reshape(-1, 2)


def locate_sheet(gray: NDArray[np.generic], dpi: float, layout: SheetLayout) -> SheetLocation:
    """Find the four markers (directly, else on the mirrored image) and fit the homography."""
    expected = layout.marker_centers_mm()
    found = detect_markers(gray, dpi)
    flipped = False
    if set(found) != set(expected):
        mirrored = np.ascontiguousarray(gray[:, ::-1])
        found_m = detect_markers(mirrored, dpi)
        if set(found_m) == set(expected):
            flipped, found = True, found_m
        else:
            missing = sorted(set(expected) - set(found))
            raise LookupError(f"marker non trovati: {missing}")
    ids = sorted(expected)
    side = {m.id: m.side_mm for m in layout.markers}
    offsets = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=np.float64) / 2
    src = np.concatenate([np.asarray(expected[i]) + offsets * side[i] for i in ids])
    dst = np.concatenate([found[i] for i in ids])
    h, _ = cv2.findHomography(src, dst, method=0)
    if h is None:
        raise LookupError("omografia non calcolabile dai marker")
    # mean reprojection error, back in mm through the inverse homography
    h_inv = np.linalg.inv(h)
    back = cv2.perspectiveTransform(dst.reshape(-1, 1, 2), h_inv).reshape(-1, 2)
    err = float(np.mean(np.linalg.norm(back - src, axis=1)))
    hom = np.asarray(h, dtype=np.float64)
    return SheetLocation(homography=hom, flipped=flipped, reprojection_mm=err)
