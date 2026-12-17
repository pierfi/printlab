"""Manifest of an export of a profile's curve, schema ``printlab.export/1`` (PLAN M7, MATH §10).

Every file carries ``c`` on the positive, to apply before the inversion; the manifest says which
profile and which curve, and how far each file is from ``c``.
"""

from datetime import datetime
from typing import Final, Literal

from pydantic import ConfigDict, Field, field_validator

from printlab.model.base import PrintlabModel
from printlab.model.common import Chain
from printlab.model.negative import ProfileRef

EXPORT_SCHEMA: Final = "printlab.export/1"

ExportFormat = Literal[
    "acv", "cube-1d", "cube-3d", "gimp-3", "gimp-2.10", "csv-lut", "csv-readings"
]


class ExportedFile(PrintlabModel):
    format: ExportFormat
    name: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    error: float | None = Field(default=None, ge=0)
    """Largest distance from ``c`` (MATH §10); ``None`` for the readings table."""
    error_unit: Literal["levels-8bit", "codes-16bit"] | None = None
    error_at_p: float | None = Field(default=None, ge=0, le=1)
    """Where the error is largest."""
    share_over_one_level: float | None = Field(default=None, ge=0, le=1)
    """Share of the values of ``p`` where the error exceeds one level of 8 bits."""
    print_error: float | None = Field(default=None, ge=0)
    """Largest change of the printed tone the error causes, through the response measured on
    the calibration sheet (MATH §10.5); ``None`` when it cannot be estimated."""
    points: int | None = Field(default=None, ge=2)
    """Control points (``.acv``) or nodes per axis (``.cube``, GIMP samples)."""


class ExportManifest(PrintlabModel):
    schema_: Literal["printlab.export/1"] = Field(default=EXPORT_SCHEMA, alias="schema")
    created: datetime
    tool_version: str
    profile: ProfileRef
    chain: Chain
    """The chain the curve was calibrated for: valid only for it (MATH §10)."""
    curve_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    """Hash of the exported curve, as ``Profile.curve_sha256`` (ADR-002)."""
    convention: Literal["positive_before_inversion"] = "positive_before_inversion"
    files: list[ExportedFile]
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v
