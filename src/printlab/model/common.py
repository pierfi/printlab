"""Types shared by profiles and experiments."""

from enum import StrEnum
from typing import Literal

from pydantic import Field

from printlab.model.base import PrintlabModel


class Process(StrEnum):
    CYANOTYPE_CLASSIC = "cyanotype-classic"
    PLATINUM_PALLADIUM = "pt-pd"


MeasurementSpace = Literal["red", "luma", "lstar", "density"]


class FileFormat(PrintlabModel):
    """Format of the files delivered to the lab (defaults: PLAN §11, D1-D2)."""

    bits: Literal[8, 16] = 16
    ppi: int = Field(default=360, gt=0, le=2880)
    mode: Literal["gray", "rgb"] = "gray"


class Chain(PrintlabModel):
    """The fixed chain of step 1 (Notion 06). ``None`` means "not filled in yet"."""

    lab: str | None = None
    """The lab that prints the film and scans the prints, as the user writes it in step 1."""
    printer: str | None = None
    film: str | None = None
    driver_settings: str | None = None
    file_format: FileFormat = Field(default_factory=FileFormat)
    paper: str | None = None
    chemistry: str | None = None
    coating: str | None = None
    uv_source: str | None = None
    uv_distance_cm: float | None = Field(default=None, gt=0)
    exposure_s: float | None = Field(default=None, gt=0)
    wash: str | None = None
    dry_hours: float | None = Field(default=None, ge=0)

    def missing_fields(self) -> list[str]:
        """Names of the fields still to fill in."""
        return [name for name, value in self if value is None]
