"""ArUco fiducial markers (R-03): DICT_4X4_50, ids 0-3 at the corners, 20 mm side."""

from typing import Final

import cv2
import numpy as np
from numpy.typing import NDArray

DICTIONARY_NAME: Final = "DICT_4X4_50"
MARKER_IDS: Final = (0, 1, 2, 3)
"""Corner order: 0 top-left, 1 top-right, 2 bottom-right, 3 bottom-left (clockwise)."""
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


def corner_centers_mm(width_mm: float, height_mm: float) -> dict[int, tuple[float, float]]:
    o = MARKER_CENTER_OFFSET_MM
    return {
        0: (o, o),
        1: (width_mm - o, o),
        2: (width_mm - o, height_mm - o),
        3: (o, height_mm - o),
    }
