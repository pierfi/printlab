"""Calibration sheet (PLAN M2, MATH §2): designed as a positive, then turned into the lab file.

Contents: 4 ArUco markers, dual wedge A/B, uniformity strip, REF_DMAX, REF_INK, control R,
mm rulers, blank-film area for the base-time strip test, optional test photo, label.
Geometry is computed from the page size; everything is in millimetres in the positive frame.
"""

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import Lut
from printlab.core.units import wedge_codes
from printlab.io.hashing import sha256_bytes
from printlab.model.layout import FileSpec, Marker, Page, Patch, Rect, SheetLayout
from printlab.negative.mono import resample_positive
from printlab.negative.pipeline import render_file
from printlab.targets.canvas import Canvas
from printlab.targets.markers import (
    DICTIONARY_NAME,
    MARKER_SIDE_MM,
    QUIET_ZONE_MM,
    corner_centers_mm,
    marker_ids,
    marker_image,
)

PAGE_SIZES_MM: Final = {"a4": (210.0, 297.0)}

SIDE_MARGIN_MM: Final = 10.0
MAX_PATCH_W_MM: Final = 10.0
MIN_PATCH_W_MM: Final = 3.0
ROW_H_MM: Final = 16.0
UNIFORMITY_P: Final = 128 / 255
REF_SIZE_MM: Final = 40.0
PAPER_X_MM: Final = 142.0
PAPER_W_MM: Final = 36.0
"""REF_PAPER: transparent film, covered with card during the exposure (MATH §2.3). Placed
between the control R and the vertical ruler."""
BLANK_CELLS: Final = 6
TEXT_MM: Final = 2.6  # em size of small text: cap height ≈ 1.9 mm (R-15)


@dataclass(frozen=True)
class SheetSpec:
    """Parameters of a sheet. ``ppi``, ``bits``, ``mode`` and page are provisional (R-08)."""

    experiment_id: str
    created: date
    tool_version: str
    version: str = "v0"
    page: str = "a4"
    ppi: int = 360
    steps: int = 21
    bits: Literal[8, 16] = 16
    mode: Literal["gray", "rgb"] = "gray"
    profile_id: str | None = None

    @property
    def version_index(self) -> int:
        """``"v2"`` -> 2: the sheet version picks the marker ids (ADR-002)."""
        m = re.fullmatch(r"v([0-9])", self.version)
        if m is None:
            raise ValueError(f"sheet version must be v0..v9, got {self.version!r}")
        return int(m.group(1))

    @property
    def sheet_id(self) -> str:
        return f"{self.experiment_id}_sheet_{self.version}"

    @property
    def tiff_name(self) -> str:
        return f"{self.sheet_id}_{self.ppi}ppi_MIRRORED.tif"

    @property
    def layout_name(self) -> str:
        return f"{self.sheet_id}.layout.json"


@dataclass(frozen=True)
class Geometry:
    width: float
    height: float
    patch_w: float
    x0: float
    x1: float
    y_row_a: float
    y_row_b: float
    y_uniformity: float
    y_refs: float
    y_hruler: float
    y_blank: float
    y_photo: float
    photo_h: float

    @property
    def content_w(self) -> float:
        return self.x1 - self.x0


def geometry(spec: SheetSpec) -> Geometry:
    if spec.page not in PAGE_SIZES_MM:
        raise ValueError(
            f"formato '{spec.page}' non supportato (disponibili: {list(PAGE_SIZES_MM)})"
        )
    w, h = PAGE_SIZES_MM[spec.page]
    usable = w - 2 * SIDE_MARGIN_MM
    patch_w = math.floor(min(MAX_PATCH_W_MM, usable / spec.steps) * 2) / 2
    if patch_w < MIN_PATCH_W_MM:
        raise ValueError(f"{spec.steps} gradini non entrano nella larghezza della pagina")
    wedge_w = patch_w * spec.steps
    x0 = (w - wedge_w) / 2  # wedges symmetric about the page centre (R-14)
    marker_zone = corner_centers_mm(w, h)[0][1] + MARKER_SIDE_MM / 2 + QUIET_ZONE_MM  # 30 mm
    y_row_a = marker_zone + 4
    y_row_b = y_row_a + ROW_H_MM + 5
    y_uniformity = y_row_b + ROW_H_MM + 7
    y_refs = y_uniformity + 10 + 8
    y_hruler = y_refs + REF_SIZE_MM + 10
    y_blank = y_hruler + 17
    y_photo = y_blank + 30 + 9
    photo_h = h - marker_zone - 4 - y_photo
    if photo_h < 30:
        raise ValueError("la pagina è troppo piccola per il foglio di calibrazione")
    return Geometry(
        w,
        h,
        patch_w,
        x0,
        x0 + wedge_w,
        y_row_a,
        y_row_b,
        y_uniformity,
        y_refs,
        y_hruler,
        y_blank,
        y_photo,
        photo_h,
    )


def _photo_rect(g: Geometry, photo_shape: tuple[int, int]) -> Rect:
    """Largest rectangle with the photo's aspect ratio, centred in the photo area."""
    ph, pw = photo_shape
    aspect = pw / ph
    area_w, area_h = g.content_w, g.photo_h
    if area_w / area_h > aspect:
        rh, rw = area_h, area_h * aspect
    else:
        rw, rh = area_w, area_w / aspect
    return Rect(x_mm=g.x0 + (area_w - rw) / 2, y_mm=g.y_photo + (area_h - rh) / 2, w_mm=rw, h_mm=rh)


def design_layout(
    spec: SheetSpec, *, lut: Lut | None = None, photo_shape: tuple[int, int] | None = None
) -> SheetLayout:
    """Geometry and values of every measurable element, with the design hash."""
    if (lut is None) != (spec.profile_id is None):
        raise ValueError("a curve needs its profile_id, and a profile_id needs its curve")
    g = geometry(spec)
    codes = wedge_codes(spec.steps)

    def written(p: float, tonal: bool) -> float:
        # with 8-bit dithering the file pattern has this mean value
        return p if lut is None or not tonal else float(lut(p))

    patches: list[Patch] = []
    for wedge, y in (("A", g.y_row_a), ("B", g.y_row_b)):
        for i, p in enumerate(codes.tolist()):
            slot = i if wedge == "A" else spec.steps - 1 - i  # B runs right to left
            patches.append(
                Patch(
                    id=f"{wedge}{i:02d}",
                    kind="wedge",
                    rect=Rect(x_mm=g.x0 + slot * g.patch_w, y_mm=y, w_mm=g.patch_w, h_mm=ROW_H_MM),
                    p=p,
                    p_written=written(p, True),
                    wedge=wedge,
                    index=i,
                )
            )
    fixed = [
        (
            "UNIFORMITY",
            "uniformity",
            Rect(x_mm=g.x0, y_mm=g.y_uniformity, w_mm=g.content_w, h_mm=10),
            UNIFORMITY_P,
        ),
        (
            "REF_DMAX",
            "ref_dmax",
            Rect(x_mm=g.x0, y_mm=g.y_refs, w_mm=REF_SIZE_MM, h_mm=REF_SIZE_MM),
            0.0,
        ),
        (
            "REF_INK",
            "ref_ink",
            Rect(x_mm=g.x0 + REF_SIZE_MM + 6, y_mm=g.y_refs, w_mm=REF_SIZE_MM, h_mm=REF_SIZE_MM),
            1.0,
        ),
        (
            "REF_PAPER",
            "ref_paper",
            Rect(x_mm=PAPER_X_MM, y_mm=g.y_refs, w_mm=PAPER_W_MM, h_mm=REF_SIZE_MM),
            0.0,
        ),
        (
            "BLANK_FILM",
            "blank_film",
            Rect(x_mm=g.x0, y_mm=g.y_blank, w_mm=25.0 * BLANK_CELLS, h_mm=30),
            0.0,
        ),
    ]
    for pid, kind, rect, p in fixed:
        patches.append(Patch(id=pid, kind=kind, rect=rect, p=p, p_written=p, tonal=False))
    if photo_shape is not None:
        patches.append(Patch(id="PHOTO", kind="photo", rect=_photo_rect(g, photo_shape)))

    ids = marker_ids(spec.version_index)
    markers = [
        Marker(id=mid, cx_mm=cx, cy_mm=cy, side_mm=MARKER_SIDE_MM)
        for mid, (cx, cy) in corner_centers_mm(g.width, g.height, ids).items()
    ]
    layout = SheetLayout(
        sheet_id=spec.sheet_id,
        created=spec.created,
        tool_version=spec.tool_version,
        page=Page(width_mm=g.width, height_mm=g.height, ppi=spec.ppi),
        file=FileSpec(
            bits=spec.bits,
            mode=spec.mode,
            dither="ordered-8x8" if spec.bits == 8 else "none",
            filename=spec.tiff_name,
        ),
        profile_id=spec.profile_id,
        values_8bit_exact=True,
        marker_dictionary=DICTIONARY_NAME,
        markers=markers,
        patches=patches,
    )
    return layout.model_copy(update={"design_sha256": sha256_bytes(layout.to_json().encode())})


# --------------------------------------------------------------------------- drawing


def _draw_ruler_h(c: Canvas, x: float, y: float, length: float = 100.0) -> None:
    """Horizontal mm ruler: baseline at the top, ticks every mm (5 and 10 mm longer)."""
    lw = 0.25
    c.fill(Rect(x_mm=x, y_mm=y, w_mm=length + lw, h_mm=lw), 0.0, tonal=False)
    for mm in range(int(length) + 1):
        tick = 5.0 if mm % 10 == 0 else 3.5 if mm % 5 == 0 else 2.0
        c.fill(Rect(x_mm=x + mm, y_mm=y, w_mm=lw, h_mm=tick), 0.0, tonal=False)
        if mm % 10 == 0:
            c.text(str(mm // 10), x + mm, y + 5.6, TEXT_MM, anchor="mt")
    c.text("cm  (100 mm: misurare sulla pellicola)", x + length + 3, y + 1, TEXT_MM, anchor="lt")


def _draw_ruler_v(c: Canvas, x_right: float, y: float, length: float = 100.0) -> None:
    lw = 0.25
    c.fill(Rect(x_mm=x_right - lw, y_mm=y, w_mm=lw, h_mm=length + lw), 0.0, tonal=False)
    for mm in range(int(length) + 1):
        tick = 5.0 if mm % 10 == 0 else 3.5 if mm % 5 == 0 else 2.0
        c.fill(Rect(x_mm=x_right - tick, y_mm=y + mm, w_mm=tick, h_mm=lw), 0.0, tonal=False)
        if mm % 10 == 0:
            c.text(str(mm // 10), x_right - 6, y + mm, TEXT_MM, anchor="rm")


def _resample(photo: NDArray[np.float32], c: Canvas, rect: Rect) -> NDArray[np.float32]:
    y0, y1, x0, x1 = c.box(rect)
    return resample_positive(photo, x1 - x0, y1 - y0)  # in linear light (MATH §13.4)


def render_positive(
    spec: SheetSpec, layout: SheetLayout, photo: NDArray[np.float32] | None = None
) -> Canvas:
    """Draw the positive design: values ``p`` and the tonal mask (curve not applied yet)."""
    g = geometry(spec)
    c = Canvas(g.width, g.height, spec.ppi)
    for m in layout.markers:
        c.paste_centered(m.cx_mm, m.cy_mm, marker_image(m.id, c.px(m.side_mm)), tonal=False)

    for patch in layout.patches:
        if patch.kind == "photo":
            if photo is None:
                raise ValueError("the layout has a photo area but no photo was given")
            c.paste(patch.rect, _resample(photo, c, patch.rect), tonal=True)
        else:
            assert patch.p is not None
            c.fill(patch.rect, patch.p, tonal=patch.tonal)

    # label (MATH §2.2: text is pure blue on white, never curved)
    cx = g.width / 2
    curve = f"profilo {spec.profile_id}" if spec.profile_id else "nessuna curva"
    c.text(f"{spec.experiment_id} · foglio {spec.version}", cx, 12, 4.5, bold=True, anchor="mm")
    bits = f"{spec.bits} bit {'grigio' if spec.mode == 'gray' else 'RGB'}"
    short = (layout.design_sha256 or "")[:8]
    c.text(
        f"{spec.created.isoformat()} · {spec.ppi} ppi · {bits} · #{short}",
        cx,
        18.5,
        TEXT_MM,
        anchor="mm",
    )
    c.text(f"Print Lab {spec.tool_version} · {curve}", cx, 23, TEXT_MM, anchor="mm")

    # wedge captions and step numbers
    c.text(
        f"A: 0 → {spec.steps - 1}   ·   B (sotto): {spec.steps - 1} → 0",
        cx,
        g.y_row_a - 1.2,
        TEXT_MM,
        anchor="ms",
    )
    for wedge, y in (("A", g.y_row_a), ("B", g.y_row_b)):
        c.outline(Rect(x_mm=g.x0, y_mm=y, w_mm=g.content_w, h_mm=ROW_H_MM), 0.3)
        for patch in layout.wedge_patches(wedge):  # type: ignore[arg-type]
            r = patch.rect
            c.text(str(patch.index), r.x_mm + r.w_mm / 2, y + ROW_H_MM + 0.8, 2.0, anchor="mt")

    unif = layout.patch("UNIFORMITY").rect
    c.text("uniformità · p = 128/255", unif.x_mm, unif.y_mm + unif.h_mm + 0.8, TEXT_MM, anchor="lt")

    dmax, ink = layout.patch("REF_DMAX").rect, layout.patch("REF_INK").rect
    c.outline(ink, 0.5)
    below = g.y_refs + REF_SIZE_MM + 1.5
    c.text("REF_DMAX · p = 0", dmax.x_mm, below, TEXT_MM, anchor="lt")
    c.text("REF_INK · p = 1", ink.x_mm, below, TEXT_MM, anchor="lt")
    r_x = ink.x_mm + REF_SIZE_MM + 10
    c.text("R", r_x, g.y_refs + REF_SIZE_MM, 41.0, bold=True, anchor="ls")  # cap height ≈ 30 mm
    c.text("R di controllo", r_x, below, TEXT_MM, anchor="lt")
    paper = layout.patch("REF_PAPER").rect
    c.text("REF_PAPER · coprire con", paper.x_mm, below, TEXT_MM, anchor="lt")
    c.text("cartoncino in esposizione", paper.x_mm, below + 3.4, TEXT_MM, anchor="lt")

    _draw_ruler_h(c, g.x0, g.y_hruler)
    _draw_ruler_v(c, g.x1, g.y_refs)

    blank = layout.patch("BLANK_FILM").rect
    cell = blank.w_mm / BLANK_CELLS
    for k in range(1, BLANK_CELLS):
        c.fill(
            Rect(x_mm=blank.x_mm + k * cell - 0.25, y_mm=blank.y_mm, w_mm=0.5, h_mm=blank.h_mm),
            1.0,
            tonal=False,
        )
    for k in range(BLANK_CELLS):
        c.text(
            str(k + 1),
            blank.x_mm + (k + 0.5) * cell,
            blank.y_mm + blank.h_mm / 2,
            6.0,
            bold=True,
            anchor="mm",
            value=1.0,
        )
    c.text(
        "pellicola vuota · test a strisce del tempo base (passo 3)",
        blank.x_mm,
        blank.y_mm + blank.h_mm + 1.2,
        TEXT_MM,
        anchor="lt",
    )

    if photo is not None:
        pr = layout.patch("PHOTO").rect
        what = f"corretta ({spec.profile_id})" if spec.profile_id else "non corretta"
        c.text(f"foto di prova · {what}", cx, pr.y_mm + pr.h_mm + 1.0, TEXT_MM, anchor="mt")
    return c


@dataclass(frozen=True)
class Sheet:
    layout: SheetLayout
    codes: NDArray[np.uint16] | NDArray[np.uint8]


def build_sheet(
    spec: SheetSpec, *, lut: Lut | None = None, photo: NDArray[np.float32] | None = None
) -> Sheet:
    """Layout + file codes (inverted, mirrored, quantized). Deterministic for equal inputs."""
    layout = design_layout(spec, lut=lut, photo_shape=None if photo is None else photo.shape)
    canvas = render_positive(spec, layout, photo)
    codes = render_file(canvas.p, canvas.tonal, lut=lut, bits=spec.bits, mode=spec.mode)
    return Sheet(layout=layout, codes=codes)
