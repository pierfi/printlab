"""Step 9b and the paper change: compare a corrected print with the first one and decide
(MATH §8, §9.1, §9.2). Pure computation on two ``WedgeFit``: no file I/O.

The criteria are those of the Notion 06 page (steps 7-9), in numbers:

1. the corrected wedge rises regularly: error against the target within the acceptance
   thresholds, enough separable steps, no plateau;
2. paper white and full blue are the same as in the first print (the chain did not move);
3. the corrected photo looks better: a human judgement, asked by ``promote``;
4. every setting is in the diary: checked by ``promote`` on the manifest.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import WedgeFit
from printlab.core.metrics import ACCEPT_REAL, AcceptanceThresholds, PlateauZone, QualityMetrics
from printlab.model.profile import Diagnostic

EXTREMES_MIN_TOLERANCE: Final = 0.03
"""Smallest allowed shift of REF_DMAX or of the paper white, as a fraction of the first print's
span (MATH §9.1, provisional): about one step of a 31-step wedge."""
EXTREMES_SIGMA_K: Final = 3.0
STOP_SIGMA_K: Final = 3.0
"""Refinement stops when ``max|e_i| < 3σ`` (MATH §8)."""


def signed(x: float, digits: int = 3) -> str:
    """``x`` with its sign and ``digits`` decimals; a value that rounds to zero reads ``+0.000``,
    never ``-0.000``."""
    return f"{round(x, digits) + 0.0:+.{digits}f}"


class Outcome(StrEnum):
    ACCEPTED = "accepted"
    REFINE = "refine"
    RECHECK_EXPOSURE = "recheck-exposure"


class PaperOutcome(StrEnum):
    KEEP = "keep"
    NEW_CALIBRATION = "new-calibration"


@dataclass(frozen=True)
class Extremes:
    """Shift of the two ends of the scale between two prints, in units of the first print's
    span ``m_paper − m_Dmax``. Positive = lighter in the second print."""

    dmax_shift: float
    paper_shift: float
    tolerance: float

    @property
    def ok(self) -> bool:
        return abs(self.dmax_shift) <= self.tolerance and abs(self.paper_shift) <= self.tolerance


@dataclass(frozen=True)
class Criterion:
    code: str
    ok: bool
    message_it: str


@dataclass(frozen=True)
class VerifyDecision:
    outcome: Outcome
    before: QualityMetrics
    after: QualityMetrics
    extremes: Extremes
    criteria: list[Criterion]
    noise_limited: bool
    """``max|e_i| < 3σ``: the corrected chain is at the limit of the measurement (MATH §8)."""
    improved: bool
    diagnostics: list[Diagnostic]


@dataclass(frozen=True)
class PaperDecision:
    outcome: PaperOutcome
    metrics: QualityMetrics
    criteria: list[Criterion]
    dmax_change: float
    """``(m_Dmax,new − m_Dmax,ref) / span_ref``: positive = the new paper gives a lighter blue."""
    diagnostics: list[Diagnostic]


def _d(code: str, severity: Literal["info", "warning", "error"], message: str) -> Diagnostic:
    return Diagnostic(code=code, severity=severity, message_it=message)


def _span(fit: WedgeFit) -> float:
    return fit.sign * (fit.refs.m_white - fit.refs.m_dmax)


def extremes(before: WedgeFit, after: WedgeFit) -> Extremes:
    """MATH §9.1: the raw references of the two prints, in the first print's span."""
    span = _span(before)
    sigma = max(before.sigma, after.sigma)
    return Extremes(
        dmax_shift=before.sign * (after.refs.m_dmax - before.refs.m_dmax) / span,
        paper_shift=before.sign * (after.refs.m_white - before.refs.m_white) / span,
        tolerance=max(EXTREMES_MIN_TOLERANCE, EXTREMES_SIGMA_K * sigma),
    )


def noise_limited(fit: WedgeFit) -> bool:
    """MATH §8 stop criterion on a measured wedge: the error is within the noise."""
    return fit.measured.emax < STOP_SIGMA_K * fit.sigma


def regularity(fit: WedgeFit, thresholds: AcceptanceThresholds = ACCEPT_REAL) -> list[Criterion]:
    """Criterion 1 of the Notion 06 page, split in three checks (MATH §9)."""
    m = fit.measured
    sep_needed = thresholds.min_separable_fraction
    sep_ok = sep_needed is None or m.separable >= sep_needed * m.intervals
    zones = sorted({pl.zone.value for pl in fit.plateaus})
    return [
        Criterion(
            "ERROR",
            m.mae <= thresholds.mae and m.emax <= thresholds.emax,
            f"errore dall'obiettivo: medio {m.mae:.3f} (soglia {thresholds.mae:.2f}), massimo "
            f"{m.emax:.3f} (soglia {thresholds.emax:.2f})",
        ),
        Criterion(
            "SEPARABLE",
            sep_ok,
            f"gradini distinguibili {m.separable}/{m.intervals}"
            + ("" if sep_needed is None else f" (servono {sep_needed * m.intervals:.0f})"),
        ),
        Criterion(
            "NO_PLATEAU",
            not fit.plateaus,
            "nessun plateau" if not fit.plateaus else f"plateau: {', '.join(zones)}",
        ),
    ]


def verify(
    before: WedgeFit, after: WedgeFit, thresholds: AcceptanceThresholds = ACCEPT_REAL
) -> VerifyDecision:
    """MATH §9.1. ``before``: the first print (v0, no curve); ``after``: the print made with the
    profile's curve, fitted against the same target. Its measured error is the error of the
    corrected chain."""
    ext = extremes(before, after)
    criteria = regularity(after, thresholds)
    criteria.append(
        Criterion(
            "EXTREMES",
            ext.ok,
            f"blu pieno spostato di {signed(ext.dmax_shift)}, "
            f"bianco carta di {signed(ext.paper_shift)} "
            f"(tolleranza ±{ext.tolerance:.3f} della scala)",
        )
    )
    limited = noise_limited(after)
    improved = after.measured.mae < before.measured.mae
    diags = list(diagnose(after))
    edge_plateau = any(pl.zone != PlateauZone.MID for pl in after.plateaus)
    if not ext.ok:
        lighter = ext.dmax_shift > 0
        diags.append(
            _d(
                "EXTREMES_CHANGED",
                "error",
                "Il blu pieno o il bianco carta non sono quelli della prima stampa "
                f"({'blu più chiaro' if lighter else 'blu più scuro'}, spostamento "
                f"{signed(ext.dmax_shift)}; carta {signed(ext.paper_shift)}). È cambiata la catena "
                "tra le due stampe: lampada o distanza, tempo, carta, chimica, stesura. "
                "Ricontrolla il tempo base prima di toccare la curva.",
            )
        )
    if not improved:
        diags.append(
            _d(
                "NOT_IMPROVED",
                "warning",
                f"La stampa corretta non è più vicina all'obiettivo della prima (errore medio "
                f"{after.measured.mae:.3f} contro {before.measured.mae:.3f}): la curva non "
                "corrisponde più alla catena.",
            )
        )
    if not ext.ok or edge_plateau:
        outcome = Outcome.RECHECK_EXPOSURE
    elif all(c.ok for c in criteria):
        outcome = Outcome.ACCEPTED
    else:
        outcome = Outcome.REFINE
        if limited:
            diags.append(
                _d(
                    "NOISE_LIMITED",
                    "warning",
                    f"L'errore residuo (massimo {after.measured.emax:.3f}) è già dentro il "
                    f"rumore della misura (3σ = {STOP_SIGMA_K * after.sigma:.3f}): un'altra "
                    "correzione aggiungerebbe solo rumore. Ripeti la scansione o controlla la "
                    "stesura prima di raffinare.",
                )
            )
    return VerifyDecision(
        outcome=outcome,
        before=before.measured,
        after=after.measured,
        extremes=ext,
        criteria=criteria,
        noise_limited=limited,
        improved=improved,
        diagnostics=diags,
    )


def check_paper(
    new: WedgeFit, reference: WedgeFit | None = None, thresholds: AcceptanceThresholds = ACCEPT_REAL
) -> PaperDecision:
    """MATH §9.2. ``new``: the corrected wedge printed on the new paper, fitted against the
    profile's target. The normalization (paper and full blue of the same print) already
    absorbs a different Dmax: what decides is whether the steps still rise regularly.
    ``reference``: the corrected print on the old paper, for the Dmax comparison only."""
    criteria = regularity(new, thresholds)
    ok = all(c.ok for c in criteria)
    diags = list(diagnose(new))
    change = 0.0
    if reference is not None:
        change = reference.sign * (new.refs.m_dmax - reference.refs.m_dmax) / _span(reference)
        if abs(change) > EXTREMES_MIN_TOLERANCE:
            tone = "più chiaro" if change > 0 else "più scuro"
            diags.append(
                _d(
                    "PAPER_DMAX_CHANGED",
                    "info",
                    f"Con la carta nuova il blu pieno è {tone} ({signed(change)} della scala): "
                    "la curva lo compensa solo se la forma della "
                    "risposta resta uguale, ma il contrasto massimo della stampa cambia.",
                )
            )
    return PaperDecision(
        outcome=PaperOutcome.KEEP if ok else PaperOutcome.NEW_CALIBRATION,
        metrics=new.measured,
        criteria=criteria,
        dmax_change=change,
        diagnostics=diags,
    )
