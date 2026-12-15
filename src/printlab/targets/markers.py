"""ArUco fiducial markers (R-03): DICT_4X4_50, four ids at the corners, 20 mm side.

Each sheet version has its own four ids (v0: 0-3, v1: 4-7, v2: 10-13, ..., ADR-002): a scan
of the wrong print is recognized, and two prints in one scan cannot be mixed up. Ids whose
mirror image decodes as a valid code (8, 9, 17, 47) are never used: a flipped film must read
as "no marker", not as another sheet (docs/teoria/04)."""

from typing import Final

import cv2
import numpy as np
from numpy.typing import NDArray

DICTIONARY_NAME: Final = "DICT_4X4_50"
MARKER_IDS: Final = (0, 1, 2, 3)
"""Ids of sheet v0. Corner order: top-left, top-right, bottom-right, bottom-left (clockwise)."""
MAX_SHEET_VERSION: Final = 9
MIRROR_SYMMETRIC_IDS: Final = frozenset({8, 9, 17, 47})
"""Codes of DICT_4X4_50 whose mirror image decodes as themselves (checked by a test)."""
SHEET_MARKER_IDS: Final = tuple(i for i in range(50) if i not in MIRROR_SYMMETRIC_IDS)[
    : 4 * (MAX_SHEET_VERSION + 1)
]
"""Every id a sheet may carry, four per version: the others are not ours."""
MARKER_SIDE_MM: Final = 20.0
MARKER_CENTER_OFFSET_MM: Final = 15.0
QUIET_ZONE_MM: Final = 5.0


def dictionary() -> cv2.aruco.Dictionary:
    return cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def marker_image(marker_id: int, side_px: int) -> NDArray[np.float32]:
    """Positive marker: 0 = full blue (black cells and border), 1 = paper white."""
    if marker_id not in range(50):
        raise ValueError(f"marker id must be in [0, 49], got {marker_id}")
    img = cv2.aruco.generateImageMarker(dictionary(), marker_id, side_px)
    return (img > 127).astype(np.float32)


def marker_ids(version: int) -> tuple[int, int, int, int]:
    """The four corner ids of sheet ``v<version>``, in corner order."""
    if not 0 <= version <= MAX_SHEET_VERSION:
        raise ValueError(f"sheet version must be in [0, {MAX_SHEET_VERSION}], got {version}")
    a, b, c, d = SHEET_MARKER_IDS[4 * version : 4 * version + 4]
    return (a, b, c, d)


def version_of_marker(marker_id: int) -> int:
    """The sheet version that carries ``marker_id`` (which must be a sheet id)."""
    return SHEET_MARKER_IDS.index(marker_id) // 4


def corner_centers_mm(
    width_mm: float, height_mm: float, ids: tuple[int, int, int, int] = MARKER_IDS
) -> dict[int, tuple[float, float]]:
    o = MARKER_CENTER_OFFSET_MM
    tl, tr, br, bl = ids
    return {
        tl: (o, o),
        tr: (width_mm - o, o),
        br: (width_mm - o, height_mm - o),
        bl: (o, height_mm - o),
    }
