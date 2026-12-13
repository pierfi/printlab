"""Calibration sheet layout, schema ``printlab.layout/1`` (PLAN §5.3).

Coordinates are millimetres in the **positive design frame**: the sheet as the print must look
(not mirrored), origin at the top-left corner of the page, x to the right, y downwards.
"""

from datetime import date
from typing import Final, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from printlab.model.base import PrintlabModel

LAYOUT_SCHEMA: Final = "printlab.layout/1"

PatchKind = Literal[
    "wedge",
    "ref_dmax",
    "ref_ink",
    "ref_paper",
    "uniformity",
    "blank_film",
    "photo",
    "control_strip",
]


class Page(PrintlabModel):
    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)
    ppi: int = Field(gt=0, le=2880)


class Rect(PrintlabModel):
    x_mm: float = Field(ge=0)
    y_mm: float = Field(ge=0)
    w_mm: float = Field(gt=0)
    h_mm: float = Field(gt=0)


class Patch(PrintlabModel):
    id: str = Field(min_length=1)
    kind: PatchKind
    rect: Rect
    p: float | None = Field(default=None, ge=0, le=1)
    """Design value of the positive (MATH §2.1); ``None`` for non-uniform areas (photo)."""
    p_written: float | None = Field(default=None, ge=0, le=1)
    """Positive value after the correction curve, as written to file (equal to ``p`` in v0)."""
    tonal: bool = True
    """Tonal areas receive the correction curve; references never do (MATH §2.2)."""
    wedge: Literal["A", "B"] | None = None
    index: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _wedge_fields(self) -> Self:
        is_wedge = self.kind == "wedge"
        if is_wedge != (self.wedge is not None and self.index is not None):
            raise ValueError("wedge patches (and only them) need 'wedge' and 'index'")
        if (
            self.kind in ("wedge", "ref_dmax", "ref_ink", "ref_paper", "uniformity")
            and self.p is None
        ):
            raise ValueError(f"patch kind '{self.kind}' needs its value p")
        if (self.p is None) != (self.p_written is None):
            raise ValueError("p and p_written go together")
        if self.kind in ("ref_dmax", "ref_ink", "ref_paper") and self.tonal:
            raise ValueError("reference patches never receive the curve (tonal must be false)")
        return self


class Marker(PrintlabModel):
    id: int = Field(ge=0)
    cx_mm: float
    cy_mm: float
    side_mm: float = Field(gt=0)


class FileSpec(PrintlabModel):
    """How the TIFF was written."""

    bits: Literal[8, 16] = 16
    mode: Literal["gray", "rgb"] = "gray"
    dither: Literal["none", "ordered-8x8"] = "none"
    """8-bit files are dithered (MATH §1.3); exactly representable 8-bit codes stay exact."""
    filename: str | None = None


class SheetLayout(PrintlabModel):
    schema_: Literal["printlab.layout/1"] = Field(default=LAYOUT_SCHEMA, alias="schema")
    sheet_id: str = Field(min_length=1)
    created: date
    tool_version: str
    page: Page
    file: FileSpec = Field(default_factory=FileSpec)
    profile_id: str | None = None
    """Profile whose curve was applied to the tonal areas; ``None`` for the uncorrected v0."""
    mirrored: bool = True
    """True if the delivered TIFF is mirrored (always, for lab files)."""
    values_8bit_exact: bool = True
    marker_dictionary: str | None = None
    markers: list[Marker] = Field(default_factory=list)
    patches: list[Patch] = Field(default_factory=list)
    design_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    """Hash of this layout without the two hashes: printed (short) on the sheet label."""
    tiff_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [p.id for p in self.patches]
        if len(ids) != len(set(ids)):
            raise ValueError("patch ids must be unique")
        mids = [m.id for m in self.markers]
        if len(mids) != len(set(mids)):
            raise ValueError("marker ids must be unique")
        w, h = self.page.width_mm, self.page.height_mm
        for patch in self.patches:
            r = patch.rect
            if r.x_mm + r.w_mm > w or r.y_mm + r.h_mm > h:
                raise ValueError(f"patch '{patch.id}' falls outside the page")
        for m in self.markers:
            half = m.side_mm / 2
            if not (half <= m.cx_mm <= w - half and half <= m.cy_mm <= h - half):
                raise ValueError(f"marker {m.id} falls outside the page")
        return self

    def wedge_patches(self, wedge: Literal["A", "B"]) -> list[Patch]:
        """Patches of one wedge, sorted by step index."""
        return sorted(
            (p for p in self.patches if p.kind == "wedge" and p.wedge == wedge),
            key=lambda p: p.index or 0,
        )

    def patch(self, patch_id: str) -> Patch:
        for p in self.patches:
            if p.id == patch_id:
                return p
        raise KeyError(patch_id)

    def marker_centers_mm(self) -> dict[int, tuple[float, float]]:
        return {m.id: (m.cx_mm, m.cy_mm) for m in self.markers}
