"""A ``WedgeFit`` as a draft ``Profile`` (PLAN §5.3)."""

from datetime import datetime

from printlab.calibrate.fit import WedgeFit
from printlab.model.common import Chain, Process
from printlab.model.profile import (
    DataPoint,
    Fit,
    LutData,
    Measurement,
    Metrics,
    Profile,
    ProfileStatus,
    References,
    Target,
    Wedge,
)
from printlab.model.profile import Diagnostic as DiagnosticModel


def build_profile(
    fit: WedgeFit,
    diagnostics: list[DiagnosticModel],
    *,
    profile_id: str,
    process: Process,
    chain: Chain,
    created: datetime,
    tool_version: str,
) -> Profile:
    """Always ``draft``: a profile is accepted only after a verification print (MATH §9)."""
    meas = fit.measurements
    dual = any(nr.reading.wedge == "B" for nr in fit.readings)
    return Profile(
        id=profile_id,
        created=created,
        tool_version=tool_version,
        status=ProfileStatus.DRAFT,
        process=process,
        chain=chain,
        measurement=Measurement(
            space=meas.space,
            scan_dpi=round(meas.scan.dpi),
            scan_bits=meas.scan.bits,
            sheet_layout_hash=meas.layout_sha256,
        ),
        wedge=Wedge(n=len(fit.p_codes), p_codes=fit.p_codes.tolist(), dual=dual),
        data=[
            DataPoint(
                i=nr.reading.index if nr.reading.index is not None else 0,
                wedge=nr.reading.wedge if dual else None,
                p=nr.p,
                m=nr.reading.m,
                s=nr.reading.s,
                y=nr.y,
                w=nr.reading.w,
                flags=list(nr.reading.flags),
            )
            for nr in fit.readings
        ],
        references=References(
            m_dmax=fit.refs.m_dmax, m_paper=fit.refs.m_white, m_ink=fit.refs.m_ink
        ),
        fit=Fit(sigma=fit.sigma),
        target=Target(kind=fit.target.kind, params=dict(fit.target.params)),
        lut=LutData.from_lut(fit.lut),
        metrics=Metrics(
            mae=fit.measured.mae,
            emax=fit.measured.emax,
            separable=fit.measured.separable,
            levels_8bit=fit.levels_8bit,
        ),
        diagnostics=diagnostics,
    )
