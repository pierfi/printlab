"""Base time reading of a strip test, schema ``printlab.basetime/1`` (MATH §4, R-07, R-17).

Written by ``printlab basetime`` in ``03_basetime/``. It is a **relative** reading
(``trust: relative``): ``d`` from a phone photo is neither a density nor comparable between
photos, and it never produces a profile. The visual judgement on the dry strips prevails.
"""

from datetime import datetime
from typing import Final, Literal

from pydantic import ConfigDict, Field, field_validator

from printlab.model.base import PrintlabModel
from printlab.model.profile import Diagnostic

BASETIME_SCHEMA: Final = "printlab.basetime/1"

Sha256 = Field(pattern=r"^[0-9a-f]{64}$")
PixelBox = tuple[int, int, int, int]
"""``(x, y, width, height)`` in pixels."""


class PhotoExifSummary(PrintlabModel):
    make: str | None = None
    model: str | None = None
    software: str | None = None
    custom_rendered: int | None = None
    composite_image: int | None = None
    camera_tags: list[str] = Field(default_factory=list)


class BasetimeSource(PrintlabModel):
    path: str = Field(min_length=1)
    """The copy inside the experiment folder (the original is never touched)."""
    original_name: str
    sha256: str = Sha256
    format: Literal["TIFF", "PNG", "JPEG"]
    bits: Literal[8, 16]
    channels: Literal[1, 3]
    size_px: tuple[int, int]
    """``(width, height)`` as displayed (orientation applied)."""
    orientation: int = Field(ge=1, le=8)
    crop_px: PixelBox | None = None
    kind: Literal["phone_photo", "scan"]
    trust: Literal["relative"] = "relative"
    exif: PhotoExifSummary = Field(default_factory=PhotoExifSummary)


class BandGeometry(PrintlabModel):
    direction: Literal["horizontal", "vertical"]
    paper: Literal["first", "last"]
    paper_edge: Literal["start", "end"] | None = None
    edge_fraction: float | None = Field(default=None, gt=0, lt=0.5)
    bands: int = Field(ge=3)
    boundaries_px: list[int]
    """Band edges along the band axis, in pixels of the cropped image."""
    equal_bands: bool
    """``True`` when the edges found in the photo were not reliable (``PHOTO_GEOMETRY``)."""
    roi_fraction: float = Field(gt=0, le=1)


class BandReadingModel(PrintlabModel):
    band: int = Field(ge=0)
    role: Literal["paper", "strip"]
    time_s: float | None = Field(default=None, gt=0)
    roi_px: PixelBox
    """In the cropped image."""
    n_px: int = Field(gt=0)
    m: float
    """Median of the encoded red, ``[0, 1]``."""
    sigma_m: float = Field(ge=0)
    s: float = Field(ge=0)
    m_paper: float = Field(gt=0)
    """The paper reference of this band (its covered edge, or the paper band)."""
    d: float
    sigma_d: float = Field(ge=0)
    density_approx: float
    """Approximate density above the paper with the inverse sRGB: information only."""
    edge_roi_px: PixelBox | None = None
    edge_m: float | None = None
    clipped: float = Field(ge=0, le=1)
    glare: float = Field(ge=0, le=1)


class Criterion(PrintlabModel):
    """``t_base = min{t_k : d_max - d_k <= delta}``, ``delta = max(0.02, 3 sigma_d)``."""

    space: Literal["red"] = "red"
    rule: Literal["min t: d_max - d <= delta"] = "min t: d_max - d <= delta"
    sigma_d: float = Field(ge=0)
    delta_floor: float = Field(gt=0)
    delta: float = Field(gt=0)
    d_max: float
    t_base_s: float = Field(gt=0)
    base_band: int = Field(ge=0)
    step: float
    """``d_max - d_base``, encoded red."""
    delta_density_approx: float
    step_density_approx: float
    uneven: float | None = None
    """Relative spread of the paper references (``None`` with a single reference)."""


class IndicativeFit(PrintlabModel):
    """Saturation curve drawn in the report as a visual aid; never used for ``t_base``."""

    model: Literal["d_inf*(1-exp(-t/tau))"] = "d_inf*(1-exp(-t/tau))"
    d_inf: float
    tau_s: float = Field(gt=0)
    indicative: Literal[True] = True
    note_it: str = "indicativo, non usato per il tempo base"


class BasetimeRecord(PrintlabModel):
    schema_: Literal["printlab.basetime/1"] = Field(default=BASETIME_SCHEMA, alias="schema")
    experiment_id: str
    created: datetime
    tool_version: str
    source: BasetimeSource
    geometry: BandGeometry
    bands: list[BandReadingModel]
    criterion: Criterion
    fit: IndicativeFit | None = None
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    hours_since_wash: float | None = Field(default=None, ge=0)
    peroxide: bool | None = None
    linearization: Literal["srgb_approx"] = "srgb_approx"
    """Used only for the approximate densities; the criterion works on encoded red."""
    note_it: str = "Misura relativa: il giudizio visivo sulle strisce asciutte, dopo 24 h, prevale."

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v
