"""Calibration profile, schema ``printlab.profile/1`` (PLAN §5.3)."""

from datetime import datetime
from enum import StrEnum
from typing import Final, Literal, Self

import numpy as np
from pydantic import ConfigDict, Field, field_validator, model_validator

from printlab.core.target import TargetKind, TargetSpec
from printlab.core.tonal import Lut
from printlab.model.base import PrintlabModel
from printlab.model.common import Chain, MeasurementSpace, Process

PROFILE_SCHEMA: Final = "printlab.profile/1"


class ProfileStatus(StrEnum):
    DRAFT = "draft"
    CANDIDATE = "candidate"
    ACCEPTED = "accepted"
    RETIRED = "retired"


class Measurement(PrintlabModel):
    space: MeasurementSpace = "red"
    scanner: str | None = None
    scan_dpi: int | None = Field(default=None, gt=0)
    scan_bits: Literal[8, 16] | None = None
    scan_settings: str | None = None
    sheet_layout_hash: str | None = None


class Wedge(PrintlabModel):
    n: int = Field(ge=2, le=256)
    p_codes: list[float]
    dual: bool = True

    @model_validator(mode="after")
    def _check_codes(self) -> Self:
        if len(self.p_codes) != self.n:
            raise ValueError("p_codes must have n values")
        if any(not 0 <= v <= 1 for v in self.p_codes):
            raise ValueError("p_codes must be in [0, 1]")
        if any(b <= a for a, b in zip(self.p_codes, self.p_codes[1:], strict=False)):
            raise ValueError("p_codes must be strictly increasing")
        return self


class DataPoint(PrintlabModel):
    """One wedge step: raw median ``m``, robust std ``s``, normalized ``y``, weight ``w``."""

    i: int = Field(ge=0)
    p: float = Field(ge=0, le=1)
    m: float
    s: float = Field(ge=0)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0)
    flags: list[str] = Field(default_factory=list)


class References(PrintlabModel):
    m_dmax: float | None = None
    m_paper: float | None = None
    m_ink: float | None = None


class Fit(PrintlabModel):
    method: Literal["pava+pchip"] = "pava+pchip"
    sigma: float = Field(ge=0)


class Target(PrintlabModel):
    kind: TargetKind = TargetKind.LINEAR
    params: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> Self:
        self.to_spec()
        return self

    def to_spec(self) -> TargetSpec:
        return TargetSpec(self.kind, dict(self.params))


class Convention(PrintlabModel):
    """Fixed by MATH §1: the curve acts on the positive before inversion; files are mirrored."""

    applied_to: Literal["positive_before_inversion"] = "positive_before_inversion"
    mirrored: Literal[True] = True


class LutData(PrintlabModel):
    size: int = Field(ge=2)
    values: list[float]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if len(self.values) != self.size:
            raise ValueError("LUT must have exactly 'size' values")
        self.to_lut()  # range and monotonicity
        return self

    @classmethod
    def from_lut(cls, lut: Lut) -> Self:
        return cls(size=lut.size, values=lut.values.tolist())

    def to_lut(self) -> Lut:
        return Lut(values=np.asarray(self.values, dtype=np.float64))


class Metrics(PrintlabModel):
    mae: float | None = None
    emax: float | None = None
    separable: int | None = None
    levels_8bit: int | None = None


class Diagnostic(PrintlabModel):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    severity: Literal["info", "warning", "error"]
    message_it: str


class Profile(PrintlabModel):
    schema_: Literal["printlab.profile/1"] = Field(default=PROFILE_SCHEMA, alias="schema")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    created: datetime
    tool_version: str
    status: ProfileStatus = ProfileStatus.DRAFT
    parent: str | None = None
    process: Process
    chain: Chain
    measurement: Measurement
    wedge: Wedge
    data: list[DataPoint]
    references: References
    fit: Fit
    target: Target = Field(default_factory=Target)
    convention: Convention = Field(default_factory=Convention)
    lut: LutData
    lut_composed: LutData | None = None
    metrics: Metrics = Field(default_factory=Metrics)
    diagnostics: list[Diagnostic] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> Self:
        if self.parent is not None and self.lut_composed is None:
            raise ValueError("a refined profile (with parent) must store lut_composed")
        if self.parent == self.id:
            raise ValueError("a profile cannot be its own parent")
        return self
