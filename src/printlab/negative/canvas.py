"""The negative of a photo (PLAN M5, MATH §13.5): image at its physical size, white margins,
an 11-step control strip and a label, then the usual pipeline of MATH §1.

The design is a positive, like the calibration sheet: the photo and the control strip are tonal
(they receive the curve), margins, frame and text are pure white or blue and never do.
"""

import math
from dataclasses import dataclass
from datetime import date
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import Lut
from printlab.core.units import mm_to_px, px_to_mm, wedge_codes
from printlab.model.layout import FileSpec, Patch, Rect
from printlab.model.negative import Geometry
from printlab.negative.mono import CropBox, MonoPhoto
from printlab.negative.pipeline import render_file
from printlab.targets.canvas import Canvas

MARGIN_MM: Final = 10.0
STRIP_STEPS: Final = 11
STRIP_GAP_MM: Final = 4.0
STRIP_H_MM: Final = 6.0
STRIP_PATCH_MM: Final = (4.0, 8.0)
"""Width of one strip patch: image width / 11, kept within these bounds."""
FRAME_MM: Final = 0.3
NUMBER_MM: Final = 2.0
TEXT_MM: Final = 2.6
"""Em size of the label text, as on the calibration sheet (R-15)."""
LINE_MM: Final = 3.6
BOTTOM_MM: Final = 6.0
UPSCALE_LIMIT: Final = 2.0
"""A photo enlarged more than this (effective ppi < ppi / 2) gets a warning."""


@dataclass(frozen=True)
class NegativeSpec:
    """What to make. ``box_mm`` is the image size asked for, ``(width, height)``."""

    box_mm: tuple[float, float]
    created: date
    tool_version: str
    source_name: str
    source_sha256: str
    fit: Literal["fit", "fill"] = "fit"
    ppi: int = 360
    bits: Literal[8, 16] = 16
    mode: Literal["gray", "rgb"] = "gray"
    profile_id: str | None = None
    profile_status: str | None = None

    def __post_init__(self) -> None:
        w, h = self.box_mm
        if not (math.isfinite(w) and math.isfinite(h)) or w <= 0 or h <= 0:
            raise ValueError(f"dimensioni non valide: {w} × {h} mm")
        if (self.profile_id is None) != (self.profile_status is None):
            raise ValueError("profile_id and profile_status go together")


@dataclass(frozen=True)
class Placement:
    crop: CropBox
    image_px: tuple[int, int]
    warnings: list[str]


def place_photo(photo_size: tuple[int, int], spec: NegativeSpec) -> Placement:
    """Crop and pixel size of the image: ``fit`` keeps the whole photo inside the box, ``fill``
    fills the box and crops the photo symmetrically."""
    sw, sh = photo_size
    bw, bh = spec.box_mm
    warnings: list[str] = []
    if spec.fit == "fit":
        scale = min(bw / sw, bh / sh)  # mm per photo pixel
        image_px = (mm_to_px(sw * scale, spec.ppi), mm_to_px(sh * scale, spec.ppi))
        crop = CropBox(0, 0, sw, sh)
        if (sw > sh) != (bw > bh) and sw != sh and bw != bh:
            warnings.append(
                f"La foto è {'orizzontale' if sw > sh else 'verticale'}, il riquadro "
                f"{bw:g} × {bh:g} mm no: forse intendevi {bh:g} × {bw:g}."
            )
    else:
        image_px = (mm_to_px(bw, spec.ppi), mm_to_px(bh, spec.ppi))
        aspect = image_px[0] / image_px[1]
        if sw / sh > aspect:
            cw = max(1, round(sh * aspect))
            crop = CropBox((sw - cw) // 2, 0, cw, sh)
        else:
            ch = max(1, round(sw / aspect))
            crop = CropBox(0, (sh - ch) // 2, sw, ch)
    if min(image_px) < 1:
        raise ValueError("l'immagine risulta più piccola di un pixel: riquadro troppo piccolo")
    effective = crop.width * spec.ppi / image_px[0]
    if effective < spec.ppi / UPSCALE_LIMIT:
        warnings.append(
            f"La foto viene ingrandita {spec.ppi / effective:.1f}×: {effective:.0f} ppi effettivi "
            f"per un file a {spec.ppi} ppi, i dettagli saranno morbidi."
        )
    return Placement(crop, image_px, warnings)


def _label_lines(spec: NegativeSpec, image_mm: tuple[float, float]) -> tuple[str, str]:
    curve = (
        f"profilo {spec.profile_id} ({spec.profile_status})" if spec.profile_id else "nessuna curva"
    )
    bits = f"{spec.bits} bit {'grigio' if spec.mode == 'gray' else 'RGB'}"
    return (
        f"{spec.source_name} · {curve}",
        f"{image_mm[0]:.1f} × {image_mm[1]:.1f} mm · {spec.ppi} ppi · {bits} · "
        f"{spec.created.isoformat()} · #{spec.source_sha256[:8]} · Print Lab {spec.tool_version}",
    )


@dataclass(frozen=True)
class Negative:
    codes: NDArray[np.uint16] | NDArray[np.uint8]
    geometry: Geometry
    control_strip: list[Patch]
    file: FileSpec
    warnings: list[str]
    positive: Canvas
    """The positive design before the curve (for tests and previews)."""


def build_negative(mono: MonoPhoto, spec: NegativeSpec, *, lut: Lut | None) -> Negative:
    """Positive design → curve on tonal areas → inversion → mirror → file codes (MATH §1)."""
    if (lut is None) != (spec.profile_id is None):
        raise ValueError("a curve needs its profile_id, and a profile_id needs its curve")
    place = place_photo(mono.size, spec)
    ppi = spec.ppi
    iw, ih = place.image_px
    x0 = y0 = mm_to_px(MARGIN_MM, ppi)
    image = Rect(
        x_mm=px_to_mm(x0, ppi),
        y_mm=px_to_mm(y0, ppi),
        w_mm=px_to_mm(iw, ppi),
        h_mm=px_to_mm(ih, ppi),
    )

    probe = Canvas(1.0, 1.0, ppi)
    lines = _label_lines(spec, (image.w_mm, image.h_mm))
    label_w = max(probe.text_bbox_mm(line, TEXT_MM)[0] for line in lines)
    lo, hi = STRIP_PATCH_MM
    patch_w = math.floor(min(hi, max(lo, image.w_mm / STRIP_STEPS)) * 2) / 2
    content_px = max(
        iw, mm_to_px(STRIP_STEPS * patch_w + 2 * FRAME_MM, ppi), mm_to_px(label_w, ppi)
    )
    width_px = 2 * x0 + content_px

    strip_y = image.y_mm + image.h_mm + STRIP_GAP_MM
    label_y = strip_y + STRIP_H_MM + 1.0 + NUMBER_MM + 2.5
    height_px = mm_to_px(label_y + 2 * LINE_MM + BOTTOM_MM, ppi)
    c = Canvas(px_to_mm(width_px, ppi), px_to_mm(height_px, ppi), ppi)

    c.p[y0 : y0 + ih, x0 : x0 + iw] = mono.positive(iw, ih, place.crop)
    c.tonal[y0 : y0 + ih, x0 : x0 + iw] = True

    strip: list[Patch] = []
    sx = image.x_mm + FRAME_MM
    for i, p in enumerate(wedge_codes(STRIP_STEPS).tolist()):
        rect = Rect(x_mm=sx + i * patch_w, y_mm=strip_y, w_mm=patch_w, h_mm=STRIP_H_MM)
        c.fill(rect, p, tonal=True)
        written = p if lut is None else float(lut(p))
        strip.append(
            Patch(id=f"S{i:02d}", kind="control_strip", rect=rect, p=p, p_written=written, index=i)
        )
        c.text(str(i), rect.x_mm + patch_w / 2, strip_y + STRIP_H_MM + 1.0, NUMBER_MM, anchor="mt")
    c.outline(Rect(x_mm=sx, y_mm=strip_y, w_mm=STRIP_STEPS * patch_w, h_mm=STRIP_H_MM), FRAME_MM)
    for k, line in enumerate(lines):
        c.text(line, image.x_mm, label_y + k * LINE_MM, TEXT_MM, anchor="lt", bold=k == 0)

    codes = render_file(c.p, c.tonal, lut=lut, bits=spec.bits, mode=spec.mode)
    geometry = Geometry(
        ppi=ppi,
        box_mm=spec.box_mm,
        fit=spec.fit,
        crop_px=(place.crop.x, place.crop.y, place.crop.width, place.crop.height),
        image=image,
        image_px=place.image_px,
        canvas_mm=(px_to_mm(width_px, ppi), px_to_mm(height_px, ppi)),
        canvas_px=(width_px, height_px),
        effective_ppi=place.crop.width * ppi / iw,
    )
    file = FileSpec(
        bits=spec.bits, mode=spec.mode, dither="ordered-8x8" if spec.bits == 8 else "none"
    )
    return Negative(codes, geometry, strip, file, place.warnings, c)
