"""Manifest of a negative for the lab, schema ``printlab.negative/1`` (PLAN M5).

Written next to every negative TIFF: where the photo came from (hash), how its colours were
read, the physical geometry, the profile, the file, the control strip. Millimetres are in the
positive design frame (as the print must look), origin at the top-left corner of the film.
"""

from datetime import date, datetime
from typing import Final, Literal

from pydantic import ConfigDict, Field, field_validator

from printlab.model.base import PrintlabModel
from printlab.model.layout import FileSpec, Patch, Rect
from printlab.model.profile import ProfileStatus

NEGATIVE_SCHEMA: Final = "printlab.negative/1"

Sha256 = Field(pattern=r"^[0-9a-f]{64}$")


class SourcePhoto(PrintlabModel):
    name: str
    sha256: str = Sha256
    format: Literal["TIFF", "PNG", "JPEG"]
    bits: Literal[8, 16]
    channels: Literal[1, 3]
    stored_px: tuple[int, int]
    """``(width, height)`` as stored in the file."""
    orientation: int = Field(ge=1, le=8)
    """EXIF/TIFF orientation code applied (1 = none)."""
    ppi: tuple[float, float] | None = None


class MonoConversion(PrintlabModel):
    """MATH §13: linear light → mixer → ``p = sRGB(Y)``."""

    color_model: Literal["icc-matrix-trc", "icc-gray-trc", "srgb-assumed"]
    profile: str
    weights: tuple[float, float, float] | None
    """Normalized mixer weights on the linear channels; ``None`` for grey photos."""


class Geometry(PrintlabModel):
    ppi: int = Field(gt=0, le=2880)
    box_mm: tuple[float, float]
    """Requested ``(width, height)`` of the image."""
    fit: Literal["fit", "fill"]
    """``fit``: the whole photo inside the box; ``fill``: the box filled, photo cropped."""
    crop_px: tuple[int, int, int, int]
    """``(x, y, width, height)`` of the oriented photo that is printed."""
    image: Rect
    """The image on the film, in mm (its size is ``image_px`` / ppi exactly)."""
    image_px: tuple[int, int]
    canvas_mm: tuple[float, float]
    canvas_px: tuple[int, int]
    effective_ppi: float = Field(gt=0)
    """Photo pixels per inch of print: below ``ppi`` the photo is enlarged."""


class ProfileRef(PrintlabModel):
    id: str
    status: ProfileStatus
    sha256: str = Sha256
    path: str


class NegativeManifest(PrintlabModel):
    schema_: Literal["printlab.negative/1"] = Field(default=NEGATIVE_SCHEMA, alias="schema")
    negative_id: str = Field(min_length=1)
    created: datetime
    printed_date: date
    """Date written on the label."""
    tool_version: str
    source: SourcePhoto
    mono: MonoConversion
    geometry: Geometry
    profile: ProfileRef | None
    """``None``: no curve applied (a test negative, labelled "nessuna curva")."""
    convention: Literal["positive_before_inversion"] = "positive_before_inversion"
    mirrored: Literal[True] = True
    file: FileSpec
    tiff_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    control_strip: list[Patch] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v
