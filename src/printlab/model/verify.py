"""Results of step 9b and of the paper change: schemas ``printlab.verify/1`` and
``printlab.papercheck/1`` (MATH §9.1, §9.2, ADR-002)."""

from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from printlab.model.base import PrintlabModel
from printlab.model.profile import Diagnostic, Target

SHA256 = r"^[0-9a-f]{64}$"


class Quality(PrintlabModel):
    """A measured wedge against the target (MATH §9)."""

    mae: float = Field(ge=0)
    emax: float = Field(ge=0)
    rms: float = Field(ge=0)
    separable: int = Field(ge=0)
    intervals: int = Field(ge=1)
    uniformity_cv: float
    sigma: float = Field(ge=0)


class Side(PrintlabModel):
    """One print of the comparison: which measurements, from which scan."""

    sheet: str = Field(pattern=r"^v[0-9]$")
    measurements: str
    measurements_sha256: str = Field(pattern=SHA256)
    scan_sha256: str = Field(pattern=SHA256)
    m_dmax: float
    m_paper: float
    quality: Quality


class ExtremesData(PrintlabModel):
    dmax_shift: float
    paper_shift: float
    tolerance: float = Field(gt=0)
    ok: bool


class CriterionData(PrintlabModel):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    ok: bool
    message_it: str


class _Timed(PrintlabModel):
    created: datetime
    tool_version: str

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v


class VerifyResult(_Timed):
    schema_: Literal["printlab.verify/1"] = Field(default="printlab.verify/1", alias="schema")
    experiment_id: str
    profile_id: str
    """The profile whose curve was printed on the ``after`` sheet."""
    curve_sha256: str = Field(pattern=SHA256)
    """Hash of the curve values (``Profile.curve_sha256``): it survives a change of status."""
    target: Target
    before: Side
    after: Side
    same_session: bool
    """The first print was scanned again with the corrected one (Notion 06, step 9)."""
    extremes: ExtremesData
    criteria: list[CriterionData]
    noise_limited: bool
    improved: bool
    outcome: Literal["accepted", "refine", "recheck-exposure"]
    diagnostics: list[Diagnostic] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)


class PaperCheckResult(_Timed):
    schema_: Literal["printlab.papercheck/1"] = Field(
        default="printlab.papercheck/1", alias="schema"
    )
    experiment_id: str
    paper: str = Field(min_length=1)
    profile_id: str
    curve_sha256: str = Field(pattern=SHA256)
    target: Target
    print_: Side = Field(alias="print")
    reference: Side | None = None
    """The same corrected sheet on the old paper, when it was measured."""
    dmax_change: float
    criteria: list[CriterionData]
    outcome: Literal["keep", "new-calibration"]
    derived_profile: str | None = None
    """With ``keep``: the profile written for the new paper (same curve, new chain)."""
    diagnostics: list[Diagnostic] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)
