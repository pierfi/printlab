"""Drawing surface for a positive design: values ``p`` in ``[0, 1]`` plus a tonal mask.

Coordinates are millimetres from the top-left corner (positive design frame); every conversion
to pixels goes through :func:`printlab.core.units.mm_to_px`, edges included, so adjacent
rectangles tile without gaps or overlaps.
"""

from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from printlab.core.units import mm_to_px
from printlab.model.layout import Rect

FONT_REGULAR = "DejaVuSans.ttf"
FONT_BOLD = "DejaVuSans-Bold.ttf"


@cache
def _font(name: str, size_px: int) -> ImageFont.FreeTypeFont:
    data = files("printlab.assets").joinpath("fonts", name).read_bytes()
    return ImageFont.truetype(BytesIO(data), size_px)


@dataclass
class Canvas:
    width_mm: float
    height_mm: float
    ppi: int
    p: NDArray[np.float32] = field(init=False, repr=False)
    tonal: NDArray[np.bool_] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        w, h = mm_to_px(self.width_mm, self.ppi), mm_to_px(self.height_mm, self.ppi)
        self.p = np.ones((h, w), dtype=np.float32)  # paper white everywhere
        self.tonal = np.zeros((h, w), dtype=np.bool_)

    def px(self, mm: float) -> int:
        return mm_to_px(mm, self.ppi)

    def box(self, rect: Rect) -> tuple[int, int, int, int]:
        """Pixel box ``(y0, y1, x0, x1)`` of a rectangle in mm (half-open)."""
        return (
            self.px(rect.y_mm),
            self.px(rect.y_mm + rect.h_mm),
            self.px(rect.x_mm),
            self.px(rect.x_mm + rect.w_mm),
        )

    def fill(self, rect: Rect, value: float, *, tonal: bool) -> None:
        y0, y1, x0, x1 = self.box(rect)
        self.p[y0:y1, x0:x1] = value
        self.tonal[y0:y1, x0:x1] = tonal

    def paste(self, rect: Rect, image: NDArray[np.float32], *, tonal: bool) -> None:
        """Paste an image already resampled to the rectangle's pixel size."""
        y0, y1, x0, x1 = self.box(rect)
        if image.shape != (y1 - y0, x1 - x0):
            raise ValueError(f"image {image.shape} does not match box {(y1 - y0, x1 - x0)}")
        self.p[y0:y1, x0:x1] = image
        self.tonal[y0:y1, x0:x1] = tonal

    def paste_centered(
        self, cx_mm: float, cy_mm: float, image: NDArray[np.float32], *, tonal: bool
    ) -> tuple[int, int]:
        """Paste a square-exact image centred on a point; returns its top-left pixel."""
        h, w = image.shape
        y0, x0 = self.px(cy_mm) - h // 2, self.px(cx_mm) - w // 2
        if y0 < 0 or x0 < 0 or y0 + h > self.p.shape[0] or x0 + w > self.p.shape[1]:
            raise ValueError("image falls outside the page")
        self.p[y0 : y0 + h, x0 : x0 + w] = image
        self.tonal[y0 : y0 + h, x0 : x0 + w] = tonal
        return y0, x0

    def outline(self, rect: Rect, width_mm: float) -> None:
        """Pure blue frame drawn just outside ``rect``."""
        w = width_mm
        x, y, rw, rh = rect.x_mm, rect.y_mm, rect.w_mm, rect.h_mm
        for r in (
            Rect(x_mm=x - w, y_mm=y - w, w_mm=rw + 2 * w, h_mm=w),
            Rect(x_mm=x - w, y_mm=y + rh, w_mm=rw + 2 * w, h_mm=w),
            Rect(x_mm=x - w, y_mm=y, w_mm=w, h_mm=rh),
            Rect(x_mm=x + rw, y_mm=y, w_mm=w, h_mm=rh),
        ):
            self.fill(r, 0.0, tonal=False)

    def text(
        self,
        text: str,
        x_mm: float,
        y_mm: float,
        size_mm: float,
        *,
        bold: bool = False,
        anchor: str = "la",
        value: float = 0.0,
    ) -> None:
        """Binary (non-antialiased) text; ``size_mm`` is the font em size. Pillow anchors."""
        font = _font(FONT_BOLD if bold else FONT_REGULAR, max(1, self.px(size_mm)))
        ax, ay = self.px(x_mm), self.px(y_mm)
        probe = ImageDraw.Draw(Image.new("1", (1, 1)))
        bx0, by0, bx1, by1 = probe.textbbox((ax, ay), text, font=font, anchor=anchor)
        h, w = self.p.shape
        bx0, by0, bx1, by1 = max(bx0, 0), max(by0, 0), min(bx1, w), min(by1, h)
        if bx1 <= bx0 or by1 <= by0:
            raise ValueError(f"text '{text}' falls outside the page")
        mask = Image.new("1", (bx1 - bx0, by1 - by0), 0)
        draw = ImageDraw.Draw(mask)
        draw.fontmode = "1"
        draw.text((ax - bx0, ay - by0), text, font=font, fill=1, anchor=anchor)
        on = np.asarray(mask, dtype=np.bool_)
        region = self.p[by0:by1, bx0:bx1]
        region[on] = value
        self.tonal[by0:by1, bx0:bx1][on] = False

    def text_bbox_mm(self, text: str, size_mm: float, *, bold: bool = False) -> tuple[float, float]:
        """Width and height of a text in mm."""
        font = _font(FONT_BOLD if bold else FONT_REGULAR, max(1, self.px(size_mm)))
        x0, y0, x1, y1 = font.getbbox(text)
        return (x1 - x0) / self.ppi * 25.4, (y1 - y0) / self.ppi * 25.4
