"""Calibration sheet layout, schema ``printlab.layout/1`` (PLAN §5.3).

Coordinates are millimetres in the **positive design frame**: the sheet as the print must look
(not mirrored), origin at the top-left corner of the page, x to the right, y downwards.
"""

from typing import Final, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from printlab.model.base import PrintlabModel

LAYOUT_SCHEMA: Final = "printlab.layout/1"

PatchKind = Literal["wedge", "ref_dmax", "ref_ink", "blank_film", "photo", "control_strip"]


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
    """Positive value actually written to file (MATH §2.1); ``None`` for non-uniform areas."""
    wedge: Literal["A", "B"] | None = None
    index: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _wedge_fields(self) -> Self:
        is_wedge = self.kind == "wedge"
        if is_wedge != (self.wedge is not None and self.index is not None):
            raise ValueError("wedge patches (and only them) need 'wedge' and 'index'")
        if self.kind in ("wedge", "ref_dmax", "ref_ink") and self.p is None:
            raise ValueError(f"patch kind '{self.kind}' needs its value p")
        return self


class Marker(PrintlabModel):
    id: int = Field(ge=0)
    cx_mm: float
    cy_mm: float
    side_mm: float = Field(gt=0)


class SheetLayout(PrintlabModel):
    schema_: Literal["printlab.layout/1"] = Field(default=LAYOUT_SCHEMA, alias="schema")
    sheet_id: str = Field(min_length=1)
    page: Page
    mirrored: bool = True
    """True if the delivered TIFF is mirrored (always, for lab files)."""
    values_8bit_exact: bool = True
    marker_dictionary: str | None = None
    markers: list[Marker] = Field(default_factory=list)
    patches: list[Patch] = Field(default_factory=list)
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
