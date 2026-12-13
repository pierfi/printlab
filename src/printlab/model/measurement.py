"""Measurements of one scanned sheet, schema ``printlab.measurements/1`` (PLAN §5.3, MATH §3).

Raw values only: normalization, fit and diagnosis happen in M4 from this file. A and B readings
of the dual wedge are stored separately (MATH §2.4).
"""

from datetime import datetime
from typing import Final, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from printlab.model.base import PrintlabModel
from printlab.model.common import MeasurementSpace

MEASUREMENTS_SCHEMA: Final = "printlab.measurements/1"

ReadingKind = Literal["wedge", "ref_dmax", "ref_ink", "ref_paper", "uniformity"]
ReadingFlag = Literal["contaminated", "clipped"]


class ScanInfo(PrintlabModel):
    path: str = Field(min_length=1)
    """Path of the scan copy inside the experiment folder."""
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dpi: float = Field(gt=0)
    dpi_source: Literal["file", "option"]
    bits: Literal[8, 16]
    channels: Literal[1, 3]
    width_px: int = Field(gt=0)
    height_px: int = Field(gt=0)
    has_icc: bool


class Detection(PrintlabModel):
    method: Literal["aruco", "manual"]
    flipped: bool
    reprojection_mm: float | None = Field(default=None, ge=0)
    scale_ratio: float = Field(gt=0)
    homography: list[list[float]]
    """3×3, layout mm → scan pixels."""

    @field_validator("homography")
    @classmethod
    def _three_by_three(cls, v: list[list[float]]) -> list[list[float]]:
        if len(v) != 3 or any(len(row) != 3 for row in v):
            raise ValueError("homography must be 3×3")
        return v


class Reading(PrintlabModel):
    """One sampled zone: median ``m`` in the measurement space, robust std ``s``, pixel count
    ``n``, weight ``w = n / max(s², s_floor²)`` (MATH §3.2)."""

    id: str = Field(min_length=1)
    kind: ReadingKind
    wedge: Literal["A", "B"] | None = None
    index: int | None = Field(default=None, ge=0)
    p: float | None = Field(default=None, ge=0, le=1)
    p_written: float | None = Field(default=None, ge=0, le=1)
    x_mm: float
    """Horizontal centre of the zone in the sheet frame (for the uniformity analysis)."""
    m: float
    s: float = Field(ge=0)
    n: int = Field(gt=0)
    w: float = Field(gt=0)
    flags: list[ReadingFlag] = Field(default_factory=list)

    @model_validator(mode="after")
    def _wedge_fields(self) -> Self:
        if (self.kind == "wedge") != (self.wedge is not None):
            raise ValueError("wedge readings (and only them) carry 'wedge'")
        if self.kind in ("wedge", "uniformity") and self.index is None:
            raise ValueError(f"'{self.kind}' readings need 'index'")
        if self.kind == "wedge" and (self.p is None or self.p_written is None):
            raise ValueError("wedge readings need p and p_written")
        return self


class SheetMeasurements(PrintlabModel):
    schema_: Literal["printlab.measurements/1"] = Field(default=MEASUREMENTS_SCHEMA, alias="schema")
    experiment_id: str = Field(min_length=1)
    sheet_id: str = Field(min_length=1)
    created: datetime
    tool_version: str
    layout_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    """``design_sha256`` of the layout the scan was measured against."""
    space: MeasurementSpace
    linearization: Literal["none", "srgb-provisional"]
    roi_fraction: float = Field(gt=0, le=1)
    scan: ScanInfo
    detection: Detection
    readings: list[Reading]
    warnings: list[str] = Field(default_factory=list)
    """Messages for the user, in Italian."""

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [r.id for r in self.readings]
        if len(ids) != len(set(ids)):
            raise ValueError("reading ids must be unique")
        for wedge in ("A", "B"):
            idx = [r.index for r in self.readings if r.wedge == wedge]
            if idx and sorted(idx) != list(range(len(idx))):  # type: ignore[type-var]
                raise ValueError(f"wedge {wedge}: step indices must be 0..n-1")
        return self

    def wedge(self, wedge: Literal["A", "B"]) -> list[Reading]:
        return sorted(
            (r for r in self.readings if r.kind == "wedge" and r.wedge == wedge),
            key=lambda r: r.index or 0,
        )

    def reference(self, kind: ReadingKind) -> Reading | None:
        return next((r for r in self.readings if r.kind == kind), None)

    def uniformity(self) -> list[Reading]:
        return sorted(
            (r for r in self.readings if r.kind == "uniformity"), key=lambda r: r.index or 0
        )
