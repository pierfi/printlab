"""Sheet detection: ArUco markers, homography mm → px, flipped-film check (MATH §3.1, R-03).

Automatic detection uses the 16 marker corners; the manual fallback uses the 4 marker centres
given by the user. The homography always maps layout mm to pixels of the scan *as stored*, also
for a flipped film (the mirror is then part of the homography).
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Literal, cast

import cv2
import numpy as np
from numpy.typing import ArrayLike, NDArray

from printlab.model.layout import SheetLayout
from printlab.targets.markers import MARKER_IDS, SHEET_MARKER_IDS, dictionary, version_of_marker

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


def detect_markers(
    gray: NDArray[np.generic], dpi: float, ids: Collection[int] = MARKER_IDS
) -> dict[int, NDArray[np.float64]]:
    """Corners (4 × (x, y), pixels) of the markers with the given ``ids`` found, in ArUco
    order: top-left, top-right, bottom-right, bottom-left of the marker as designed."""
    corners, ids_raw, _ = _detector().detectMarkers(preprocess(gray, dpi))
    found: dict[int, NDArray[np.float64]] = {}
    raw = cast(Any, ids_raw)  # None when nothing is found, despite the stubs
    if raw is None:
        return found
    for c, i in zip(corners, np.asarray(raw).ravel().tolist(), strict=True):
        if i in ids and i not in found:
            found[int(i)] = np.asarray(c, dtype=np.float64).reshape(4, 2)
    return found


SCALE_TOLERANCE = 0.05
"""Allowed relative difference between the measured scale and the declared dpi (MATH §3.1)."""
MAX_REPROJECTION_MM = 0.5


@dataclass(frozen=True)
class SheetLocation:
    homography: NDArray[np.float64]
    """3×3 matrix mapping layout mm (x, y) to image pixels."""
    flipped: bool
    """True if the print is a mirror image of the design (film laid the wrong way)."""
    reprojection_mm: float | None
    """Mean distance, in mm, between the 16 detected marker corners and the fitted model;
    ``None`` for manual corners (4 points: the homography is exact, the error says nothing)."""
    method: Literal["aruco", "manual"] = "aruco"
    scale_ratio: float = 1.0
    """Measured pixels per mm at the sheet centre divided by the declared ``dpi / 25.4``."""

    def to_px(self, xy_mm: NDArray[np.float64]) -> NDArray[np.float64]:
        pts = np.asarray(xy_mm, dtype=np.float64).reshape(-1, 1, 2)
        out = cv2.perspectiveTransform(pts, self.homography)
        return np.asarray(out, dtype=np.float64).reshape(-1, 2)


def _scale_ratio(h: NDArray[np.float64], layout: SheetLayout, dpi: float) -> float:
    cx, cy = layout.page.width_mm / 2, layout.page.height_mm / 2
    pts = np.array([[cx, cy], [cx + 1, cy], [cx, cy + 1]], dtype=np.float64).reshape(-1, 1, 2)
    px = np.asarray(cv2.perspectiveTransform(pts, h), dtype=np.float64).reshape(-1, 2)
    per_mm = (np.linalg.norm(px[1] - px[0]) + np.linalg.norm(px[2] - px[0])) / 2
    return float(per_mm / (dpi / 25.4))


def _corner_offsets() -> NDArray[np.float64]:
    return np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=np.float64) / 2


def locate_sheet(gray: NDArray[np.generic], dpi: float, layout: SheetLayout) -> SheetLocation:
    """Find the four markers (directly, else on the mirrored image) and fit the homography
    on their 16 corners (MATH §3.1)."""
    expected = layout.marker_centers_mm()
    found = detect_markers(gray, dpi, expected)
    flipped = False
    if set(found) != set(expected):
        width = gray.shape[1]
        mirrored = np.ascontiguousarray(gray[:, ::-1])
        found_m = detect_markers(mirrored, dpi, expected)
        if set(found_m) == set(expected):
            flipped = True
            # back to the coordinates of the image as stored
            found = {i: np.column_stack([width - 1 - c[:, 0], c[:, 1]]) for i, c in found_m.items()}
        else:
            best = found if len(found) >= len(found_m) else found_m
            missing = sorted(set(expected) - set(best))
            others = set(detect_markers(gray, dpi, SHEET_MARKER_IDS)) | set(
                detect_markers(mirrored, dpi, SHEET_MARKER_IDS)
            )
            versions = sorted({version_of_marker(i) for i in others - set(expected)})
            hint = (
                f" Nella scansione ci sono i marker del foglio "
                f"{', '.join(f'v{v}' for v in versions)}: controlla quale foglio stai misurando."
                if versions
                else ""
            )
            raise LookupError(f"marker non trovati: {missing}.{hint}")
    ids = sorted(expected)
    side = {m.id: m.side_mm for m in layout.markers}
    src = np.concatenate([np.asarray(expected[i]) + _corner_offsets() * side[i] for i in ids])
    dst = np.concatenate([found[i] for i in ids])
    h, _ = cv2.findHomography(src, dst, method=0)
    if h is None:
        raise LookupError("omografia non calcolabile dai marker")
    hom = np.asarray(h, dtype=np.float64)
    # mean reprojection error, back in mm through the inverse homography
    back = cv2.perspectiveTransform(dst.reshape(-1, 1, 2), np.linalg.inv(hom)).reshape(-1, 2)
    err = float(np.mean(np.linalg.norm(back - src, axis=1)))
    return SheetLocation(
        homography=hom,
        flipped=flipped,
        reprojection_mm=err,
        method="aruco",
        scale_ratio=_scale_ratio(hom, layout, dpi),
    )


def check_corners(points: ArrayLike, width: int, height: int) -> NDArray[np.float64]:
    """The 4 manual marker centres as a (4, 2) array, after checking that they are finite, inside
    the scan (pixel centres, MATH §14.3) and distinct. Raises ``ValueError`` in Italian."""
    pts = np.asarray(points, dtype=np.float64)
    if pts.size != 8:
        raise ValueError(f"servono esattamente 4 punti (x, y), non {pts.size / 2:g}")
    pts = pts.reshape(4, 2)
    if not np.all(np.isfinite(pts)):
        raise ValueError("i punti devono essere numeri finiti")
    outside = [
        i + 1
        for i, (x, y) in enumerate(pts)
        if not (-0.5 <= x <= width - 0.5 and -0.5 <= y <= height - 0.5)
    ]
    if outside:
        raise ValueError(
            f"punti fuori dalla scansione ({width} × {height} px): "
            + ", ".join(str(i) for i in outside)
        )
    gaps = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    if np.min(gaps[np.triu_indices(4, 1)]) < 1.0:
        raise ValueError("due punti coincidono: indica i centri di 4 marker diversi")
    return pts


def locate_from_corners(
    centers_px: NDArray[np.float64], dpi: float, layout: SheetLayout, *, flipped: bool = False
) -> SheetLocation:
    """Manual fallback (MATH §3.1, point 5): the centres of the four markers, in pixels of the
    scan, in the order top-left, top-right, bottom-right, bottom-left **of the print as it
    looks**, held with the label at the top. With ``flipped`` the print is a mirror image: what
    looks like the top-left marker is the design's top-right one."""
    pts = np.asarray(centers_px, dtype=np.float64).reshape(-1, 2)
    if pts.shape != (4, 2):
        raise ValueError("servono esattamente 4 punti (x, y)")
    expected = layout.marker_centers_mm()
    ids = sorted(expected)  # each sheet's own ids, ascending in corner order (ADR-002)
    order = [1, 0, 3, 2] if flipped else [0, 1, 2, 3]
    src = np.array([expected[ids[i]] for i in order], dtype=np.float64)
    h = cv2.getPerspectiveTransform(src.astype(np.float32), pts.astype(np.float32))
    hom = np.asarray(h, dtype=np.float64)
    if not np.all(np.isfinite(hom)) or abs(np.linalg.det(hom)) < 1e-12:
        raise ValueError("i 4 punti non formano un quadrilatero valido")
    return SheetLocation(
        homography=hom,
        flipped=flipped,
        reprojection_mm=None,
        method="manual",
        scale_ratio=_scale_ratio(hom, layout, dpi),
    )
