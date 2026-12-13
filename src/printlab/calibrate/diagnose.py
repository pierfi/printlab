"""Diagnoses of a fitted sheet, with explanation and suggested action (MATH §2.4, §5.3, §5.4,
PLAN M4). Messages in Italian; thresholds are provisional (R-06, R-14)."""

from dataclasses import dataclass
from typing import Final, Literal

import numpy as np

from printlab.calibrate.fit import ACTIVE_Y, WedgeFit, response_slope
from printlab.core.metrics import LOW_RANGE_THRESHOLD, PLATEAU_BLUE_WARN_FRACTION, PlateauZone
from printlab.model.profile import Diagnostic

Severity = Literal["info", "warning", "error"]

UV_BLOCK_TOLERANCE: Final = 0.03
"""REF_INK must reach the paper white within this, in ``y`` units (MATH §5.4)."""
DMAX_SIGMAS: Final = 3.0
NONUNIFORM_THRESHOLD: Final = 0.03
"""Exposure error across the sheet, in ``y`` units, above which the lamp is flagged (R-14)."""
UNIFORMITY_ACTIVE: Final = ACTIVE_Y
"""Only steps with ``y`` in this range see the exposure: saturated steps do not (R-14, M4)."""
MIN_ACTIVE_STEPS: Final = 4
AUTOCORRECT_WHITE: Final = 0.995
AUTOCORRECT_BLACK: Final = 0.005
SUSPICIOUS_TOLERANCE: Final = 0.05


def _d(code: str, severity: Severity, message: str) -> Diagnostic:
    return Diagnostic(code=code, severity=severity, message_it=message)


def _plateaus(fit: WedgeFit) -> list[Diagnostic]:
    out = []
    for pl in fit.plateaus:
        span = f"tra p = {pl.p_start:.2f} e p = {pl.p_end:.2f} ({pl.end - pl.start + 1} gradini)"
        if pl.zone == PlateauZone.BLUE:
            wide = pl.fraction > PLATEAU_BLUE_WARN_FRACTION
            out.append(
                _d(
                    "PLATEAU_BLUE",
                    "warning" if wide else "info",
                    f"Plateau verso il blu {span}: le zone più trasparenti escono tutte blu "
                    "pieno, la stampa è sovraesposta e quei codici sono sprecati. "
                    + (
                        "Riduci l'esposizione o rivedi il tempo base, poi rifai la scala."
                        if wide
                        else "È stretto: la curva lo salta senza perdite apprezzabili."
                    ),
                )
            )
        elif pl.zone == PlateauZone.WHITE:
            out.append(
                _d(
                    "PLATEAU_WHITE",
                    "info",
                    f"Plateau verso il bianco {span}: le zone più dense della pellicola danno "
                    "tutte bianco carta. C'è più inchiostro del necessario: di norma è innocuo.",
                )
            )
        else:
            out.append(
                _d(
                    "PLATEAU_MID",
                    "warning",
                    f"Plateau nei mezzitoni {span}: non è un comportamento normale della catena. "
                    "Probabile difetto di stampa della pellicola, di stesura o di misura: "
                    "controlla quei gradini sull'overlay e ripeti la scala.",
                )
            )
    return out


def _uv_block(fit: WedgeFit) -> list[Diagnostic]:
    if fit.refs.paper_source != "ref_paper":
        return [
            _d(
                "UV_BLOCK_UNVERIFIED",
                "info",
                "Senza il bianco della carta (REF_PAPER) non si può verificare se l'inchiostro "
                "più denso blocca abbastanza UV: la normalizzazione usa REF_INK come bianco.",
            )
        ]
    y_ink = fit.y_of("ref_ink")
    if y_ink < 1 - UV_BLOCK_TOLERANCE:
        return [
            _d(
                "UV_BLOCK_INSUFFICIENT",
                "warning",
                f"REF_INK arriva a y = {y_ink:.3f} invece che al bianco carta: la pellicola non "
                "protegge abbastanza le luci e la curva non può restituire il bianco. Chiedi al "
                "laboratorio più densità d'inchiostro o un'altra pellicola, oppure accorcia "
                "l'esposizione.",
            )
        ]
    return []


def _dmax(fit: WedgeFit) -> list[Diagnostic]:
    zero = [nr for nr in fit.readings if nr.reading.index == 0]
    if not zero:
        return []
    w = np.array([nr.reading.w for nr in zero])
    m0 = float(np.sum(w * np.array([nr.reading.m for nr in zero])) / np.sum(w))
    s_m = float(np.median([nr.reading.s for nr in fit.readings]))
    diff = abs(m0 - fit.refs.m_dmax)
    if diff > DMAX_SIGMAS * s_m:
        return [
            _d(
                "DMAX_MISMATCH",
                "warning",
                f"Il primo gradino della scala (pellicola trasparente) misura {m0:.4f}, REF_DMAX "
                f"{fit.refs.m_dmax:.4f}: la differenza supera {DMAX_SIGMAS:g} volte il rumore. Le "
                "due zone hanno ricevuto luce diversa: controlla contatto, ombre sul vetro, "
                "uniformità della lampada.",
            )
        ]
    return []


@dataclass(frozen=True)
class Uniformity:
    """Exposure error estimates in ``y`` units (R-14, MATH §2.4)."""

    gradient_x: float | None
    """``|U|·L``: odd component along x over the wedge width ``L``, from the dual wedge."""
    gradient_y: float | None
    """``|mean(u)|``: difference between the A and B rows."""
    strip_odd: float | None
    strip_even: float | None
    """From the UNIFORMITY strip: linear and quadratic (vignetting) components across it."""


def uniformity(fit: WedgeFit) -> Uniformity:
    """Exposure errors in ``y`` units (MATH §2.4).

    A relative dose change ``δ`` moves a step by ``Δy ≈ δ · s_i`` with sensitivity
    ``s_i = (1 − p_i) f'(p_i)``. With ``δ = a + b·x`` between the two readings of step ``i``:
    ``u_i = s_i · (a + b · Δx_i)``, fitted by least squares on the active steps. ``a`` is the
    dose difference between the rows A and B (vertical gradient), ``b`` the dose slope along x.
    Both are reported as the ``Δy`` of a typical active step (``s̄ = mediana(s_i)``):
    ``|b|·L·s̄`` across the wedge width ``L`` and ``|a|·s̄`` between the rows.
    """
    slope = response_slope(fit.response)
    by = {(nr.reading.wedge, nr.reading.index): nr for nr in fit.readings}
    rows = []
    for (wedge, i), a in by.items():
        if wedge != "A" or ("B", i) not in by:
            continue
        b = by[("B", i)]
        if UNIFORMITY_ACTIVE[0] <= (a.y + b.y) / 2 <= UNIFORMITY_ACTIVE[1]:
            rows.append((a.reading.x_mm - b.reading.x_mm, a.p, a.y - b.y))
    gx = gy = None
    if len(rows) >= MIN_ACTIVE_STEPS:
        dx, p, u = np.array(rows).T
        sens = (1 - p) * slope(p)
        typical = float(np.median(sens))
        design = np.column_stack([sens, sens * dx])
        if typical > 0 and np.linalg.matrix_rank(design) == 2:
            (coef_a, coef_b), *_ = np.linalg.lstsq(design, u, rcond=None)
            gx = abs(float(coef_b)) * float(np.ptp(dx)) / 2 * typical
            gy = abs(float(coef_a)) * typical
    odd = even = None
    strip = fit.uniformity
    if len(strip) >= 3:
        x = np.array([nr.reading.x_mm for nr in strip])
        yv = np.array([nr.y for nr in strip])
        xc = x - x.mean()
        half = float(np.ptp(x)) / 2
        c2, c1, _ = np.polyfit(xc, yv, 2)
        odd = abs(float(c1)) * 2 * half
        even = abs(float(c2)) * half**2
    return Uniformity(gx, gy, odd, even)


def _nonuniform(fit: WedgeFit) -> list[Diagnostic]:
    un = uniformity(fit)
    parts = []
    if un.gradient_x is not None and un.gradient_x > NONUNIFORM_THRESHOLD:
        parts.append(f"un lato del foglio più esposto dell'altro (Δy ≈ {un.gradient_x:.3f})")
    if un.gradient_y is not None and un.gradient_y > NONUNIFORM_THRESHOLD:
        parts.append(f"la riga A diversa dalla riga B (Δy ≈ {un.gradient_y:.3f})")
    if un.strip_even is not None and un.strip_even > NONUNIFORM_THRESHOLD:
        parts.append(f"il centro diverso dai bordi, vignettatura (Δy ≈ {un.strip_even:.3f})")
    if not parts:
        return []
    return [
        _d(
            "NONUNIFORM_EXPOSURE",
            "warning",
            "Esposizione disuniforme: " + "; ".join(parts) + ". La media delle scale A e B "
            "compensa il gradiente laterale, non la vignettatura. Allontana la lampada o centra "
            "il foglio sotto la sorgente, poi rifai la scala.",
        )
    ]


def _detection(fit: WedgeFit) -> list[Diagnostic]:
    if fit.measurements.detection.flipped:
        return [
            _d(
                "FILM_FLIPPED",
                "warning",
                "La stampa è specchiata: la pellicola era appoggiata con l'inchiostro verso "
                "l'alto. Il contatto è meno nitido e i toni possono cambiare: rifai la scala "
                "con il lato inchiostrato verso la carta (la R deve leggersi dritta).",
            )
        ]
    return []


def _range(fit: WedgeFit) -> list[Diagnostic]:
    if fit.usable_range < LOW_RANGE_THRESHOLD:
        return [
            _d(
                "LOW_RANGE",
                "warning",
                f"Gamma utile {fit.usable_range:.2f} (sotto {LOW_RANGE_THRESHOLD:g}): la scala non "
                "va dal blu pieno al bianco. La curva distribuisce bene i toni, ma il contrasto "
                "della stampa resta basso.",
            )
        ]
    return []


def _contaminated(fit: WedgeFit) -> list[Diagnostic]:
    ids = [nr.reading.id for nr in fit.readings if "contaminated" in nr.reading.flags]
    if not ids:
        return []
    return [
        _d(
            "CONTAMINATED_PATCH",
            "info",
            "Gradini con polvere, graffi o macchie: " + ", ".join(ids) + ". Restano nel fit con "
            "un quarto del peso; se l'overlay mostra un difetto evidente, si possono escludere "
            "indicando la causa.",
        )
    ]


def _autocorrected(fit: WedgeFit) -> list[Diagnostic]:
    meas = fit.measurements
    if meas.space not in ("red", "luma", "lstar"):
        return []
    refs = [r for r in meas.readings if r.kind.startswith("ref_")]
    clipped = [r.id for r in refs if "clipped" in r.flags]
    white = max(r.m for r in refs)
    black = min(r.m for r in refs)
    if clipped or white >= AUTOCORRECT_WHITE or black <= AUTOCORRECT_BLACK:
        return [
            _d(
                "SCAN_AUTOCORRECTED",
                "warning",
                "La scansione sembra corretta in automatico (bianco o nero al fondo scala"
                + (f", zone saturate: {', '.join(clipped)}" if clipped else "")
                + "). Le correzioni automatiche deformano la misura: chiedi al laboratorio una "
                "scansione con tutte le correzioni disattivate (scheda di scansione).",
            )
        ]
    return []


def _paper(fit: WedgeFit) -> list[Diagnostic]:
    if fit.refs.paper_exposed:
        return [
            _d(
                "PAPER_REF_EXPOSED",
                "warning",
                "Il riquadro REF_PAPER è uscito blu: non era coperto dal cartoncino durante "
                "l'esposizione. La normalizzazione usa REF_INK come bianco; alla prossima stampa "
                "copri il riquadro.",
            )
        ]
    return []


def _suspicious(fit: WedgeFit) -> list[Diagnostic]:
    bad = [
        nr.reading.id
        for nr in fit.readings
        if nr.y_raw < -SUSPICIOUS_TOLERANCE or nr.y_raw > 1 + SUSPICIOUS_TOLERANCE
    ]
    if not bad:
        return []
    return [
        _d(
            "READING_OUT_OF_RANGE",
            "warning",
            "Gradini fuori dall'intervallo tra REF_DMAX e il bianco di oltre "
            f"{SUSPICIOUS_TOLERANCE:g}: {', '.join(bad)}. Misura sospetta: controlla l'overlay "
            "e i riferimenti.",
        )
    ]


def diagnose(fit: WedgeFit) -> list[Diagnostic]:
    """All diagnoses, most serious first."""
    found: list[Diagnostic] = []
    for check in (
        _detection,
        _autocorrected,
        _paper,
        _uv_block,
        _dmax,
        _plateaus,
        _nonuniform,
        _range,
        _suspicious,
        _contaminated,
    ):
        found += check(fit)
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(found, key=lambda d: order[d.severity])
