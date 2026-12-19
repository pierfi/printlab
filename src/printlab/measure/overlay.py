"""Control overlay: the scan with the measured zones drawn on it, to check by eye (PLAN M3).

The picture is a reduced 8-bit view for humans; measurements never use it.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from printlab.measure.detect import SheetLocation
from printlab.measure.run import Zone
from printlab.measure.sample import ROI_FRACTION, RectMM
from printlab.model.layout import SheetLayout
from printlab.model.measurement import Reading
from printlab.preview import as_unit_float, reduce_area, to_uint8

MAX_SIDE_PX: Final = 2400

COLORS: Final = {
    "ok": (0, 170, 0),
    "contaminated": (230, 120, 0),
    "clipped": (220, 0, 0),
    "paper": (0, 150, 220),
    "page": (200, 0, 200),
    "marker": (200, 0, 200),
}


def _view(channel: NDArray[np.generic]) -> tuple[Image.Image, float]:
    """The control view: levels stretched between the 0.5 and 99.5 percentiles to make the zones
    visible (MATH §14.2, the only exception to "show the file values"), then the area mean of
    :mod:`printlab.preview`. Returns the image and the scale from scan pixels to view pixels."""
    x = as_unit_float(np.asarray(channel))
    lo, hi = np.percentile(
        x[:: max(1, x.shape[0] // 500), :: max(1, x.shape[1] // 500)], (0.5, 99.5)
    )
    x = np.clip((x - lo) / max(float(hi - lo), 1e-6), 0, 1).astype(np.float32)
    small = reduce_area(x, MAX_SIDE_PX)
    img = Image.fromarray(to_uint8(small)).convert("RGB")
    return img, img.width / x.shape[1]


def _poly(loc: SheetLocation, rect: RectMM, k: float, fraction: float) -> list[tuple[float, float]]:
    pts = loc.to_px(rect.shrunk(fraction).corners()) * k
    return [(float(x), float(y)) for x, y in pts]


def draw_overlay(
    path: Path,
    channel: NDArray[np.generic],
    layout: SheetLayout,
    loc: SheetLocation,
    zones: Sequence[Zone],
    readings: Sequence[Reading],
    *,
    roi_fraction: float = ROI_FRACTION,
) -> None:
    """Write a PNG: page outline and markers (magenta), ROIs green, orange if contaminated,
    red if clipped, the paper margin blue."""
    img, k = _view(channel)
    draw = ImageDraw.Draw(img)
    page = RectMM(0, 0, layout.page.width_mm, layout.page.height_mm)
    draw.polygon(_poly(loc, page, k, 1.0), outline=COLORS["page"], width=2)
    for m in layout.markers:
        r = RectMM(m.cx_mm - m.side_mm / 2, m.cy_mm - m.side_mm / 2, m.side_mm, m.side_mm)
        draw.polygon(_poly(loc, r, k, 1.0), outline=COLORS["marker"], width=2)
    by_id = {r.id: r for r in readings}
    for z in zones:
        flags = by_id[z.id].flags if z.id in by_id else []
        if "clipped" in flags:
            color = COLORS["clipped"]
        elif "contaminated" in flags:
            color = COLORS["contaminated"]
        elif z.kind == "ref_paper":
            color = COLORS["paper"]
        else:
            color = COLORS["ok"]
        draw.polygon(_poly(loc, z.rect, k, roi_fraction), outline=color, width=2)
    img.save(path, format="PNG", optimize=False)
