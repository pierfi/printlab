"""The fit report: one self-contained HTML file in Italian (PLAN M4, G6)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from printlab.calibrate.fit import WedgeFit
from printlab.calibrate.verify import signed
from printlab.core.metrics import ACCEPT_REAL
from printlab.model.common import Chain
from printlab.model.profile import Diagnostic, Profile
from printlab.report import plots

TEMPLATES: Final = Path(__file__).parent / "templates"

PRINT_DMAX_SRGB: Final = (0x1F, 0x3C, 0x6E)
"""Indicative Prussian blue, for the simulated strips only (not a measurement)."""
PRINT_PAPER_SRGB: Final = (0xF3, 0xEF, 0xE6)
STRIP_STEPS: Final = 64

SEVERITY_LABEL: Final = {"error": "Errore", "warning": "Attenzione", "info": "Nota"}
SEVERITY_ICON: Final = {"error": "✖", "warning": "▲", "info": "●"}

CHAIN_LABELS: Final = {
    "lab": "laboratorio",
    "printer": "stampante",
    "film": "pellicola",
    "driver_settings": "impostazioni del driver",
    "paper": "carta",
    "chemistry": "chimica",
    "coating": "stesura",
    "uv_source": "sorgente UV",
    "uv_distance_cm": "distanza UV (cm)",
    "exposure_s": "esposizione (s)",
    "wash": "lavaggio",
    "dry_hours": "asciugatura (ore)",
}


def _to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def tone_rgb(y: np.ndarray) -> np.ndarray:
    """sRGB ``uint8`` colors (last axis) of normalized tones ``y`` of any shape (0 = Dmax,
    1 = paper), mixed in linear light: how a cyanotype of those tones looks on screen."""
    lo = _to_linear(np.array(PRINT_DMAX_SRGB) / 255)
    hi = _to_linear(np.array(PRINT_PAPER_SRGB) / 255)
    mix = lo + np.clip(y, 0, 1)[..., None] * (hi - lo)
    return np.asarray(np.round(_to_srgb(mix) * 255), dtype=np.uint8)


def tone_colors(y: np.ndarray) -> list[str]:
    """Hex colors of normalized tones ``y`` (0 = Dmax, 1 = paper), mixed in linear light."""
    return ["#{:02x}{:02x}{:02x}".format(*row) for row in tone_rgb(np.asarray(y)).tolist()]


def number_it(value: float | None, digits: int = 3) -> str:
    """Italian decimal comma, no negative zero, dash for a missing value."""
    if value is None:
        return "-"
    text = f"{value:.{digits}f}"
    if float(text) == 0:
        text = text.lstrip("-")
    return text.replace(".", ",")


@dataclass(frozen=True)
class Strip:
    label: str
    note: str
    colors: list[str]


def strips(fit: WedgeFit) -> list[Strip]:
    """Simulated prints of a smooth ramp: target, today's chain, chain with the correction."""
    q = (np.arange(STRIP_STEPS) + 0.5) / STRIP_STEPS
    return [
        Strip("Obiettivo", "g(p): come dovrebbe uscire la rampa", tone_colors(fit.target(q))),
        Strip("Senza correzione", "f(p): come esce oggi", tone_colors(fit.response(q))),
        Strip(
            "Con la correzione",
            "f(c(p)): come dovrebbe uscire con la curva",
            tone_colors(fit.response(fit.lut(q))),
        ),
    ]


def step_rows(fit: WedgeFit) -> list[dict[str, Any]]:
    by = {(nr.reading.wedge, nr.reading.index): nr for nr in fit.readings}
    rows = []
    for i, p in enumerate(fit.p_codes):
        a, b = by.get(("A", i)), by.get(("B", i))
        g = float(fit.target(np.array([p]))[0])
        flags = sorted({f for nr in (a, b) if nr is not None for f in nr.reading.flags})
        rows.append(
            {
                "i": i,
                "p": float(p),
                "m_a": None if a is None else a.reading.m,
                "m_b": None if b is None else b.reading.m,
                "y_a": None if a is None else a.y,
                "y_b": None if b is None else b.y,
                "y": float(fit.y_merged[i]),
                "y_hat": float(fit.response(np.array([p]))[0]),
                "g": g,
                "e": float(fit.y_merged[i]) - g,
                "c": float(fit.lut(np.array([p]))[0]),
                "flags": ", ".join(flags),
            }
        )
    return rows


def _chain_rows(chain: Chain) -> list[tuple[str, str]]:
    out = []
    for name, label in CHAIN_LABELS.items():
        value = getattr(chain, name)
        out.append((label, "da compilare" if value is None else f"{value}"))
    f = chain.file_format
    out.append(("file per il laboratorio", f"{f.bits} bit, {f.ppi} ppi, {f.mode}"))
    return out


def _env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["n"] = number_it
    return env


CRITERION_LABEL: Final = {
    "ERROR": "Errore dall'obiettivo",
    "SEPARABLE": "Gradini distinguibili",
    "NO_PLATEAU": "Niente plateau",
    "EXTREMES": "Bianco carta e blu pieno invariati",
}
OUTCOME_TEXT: Final = {
    "accepted": (
        "Verifica superata.",
        "La scala corretta segue l'obiettivo e la catena non è cambiata. Guarda la foto di prova "
        "corretta: se luci e ombre hanno dettaglio dove la foto non corretta lo perdeva, "
        "promuovi il profilo con 'printlab promote ... --photo-ok'.",
    ),
    "refine": (
        "Serve un'altra correzione.",
        "La catena è stabile ma la scala corretta è ancora lontana dall'obiettivo: "
        "'printlab refine' calcola una correzione da comporre con quella attuale (MATH §8).",
    ),
    "recheck-exposure": (
        "Ricontrolla l'esposizione prima della curva.",
        "La stampa corretta non è confrontabile con la prima (estremi diversi o plateau): "
        "una nuova curva correggerebbe un problema che non è della curva. Rifai il tempo base "
        "e controlla lampada, distanza, carta e chimica.",
    ),
    "keep": (
        "La curva regge con la carta nuova.",
        "I gradini salgono regolari: il tool ha scritto un profilo derivato con la carta nuova "
        "nella catena. Va verificato e promosso come gli altri.",
    ),
    "new-calibration": (
        "Con questa carta serve una calibrazione nuova.",
        "La forma della risposta è cambiata: apri un nuovo esperimento con la carta nuova "
        "nella catena e riparti dal passo 1. Il profilo attuale resta valido per la carta vecchia.",
    ),
}


def _svg_pair(
    rows: list[tuple[str, WedgeFit, str]], tolerance: float, sigma: float
) -> dict[str, Markup]:
    return {
        "comparison": Markup(plots.namespace_ids(plots.comparison_chart(rows), "cmp")),
        "errors": Markup(plots.namespace_ids(plots.error_chart(rows, tolerance, sigma), "err")),
    }


def _source(side: Any) -> str:
    return f"{side.measurements} (scansione sha256 {side.scan_sha256[:12]})"


def _q(m: Any) -> str:
    return f"{number_it(m.mae)} / {number_it(m.emax)}"


def render_verify(result: Any, before: WedgeFit, after: WedgeFit, notes: list[str]) -> str:
    """Report of ``printlab verify`` (a ``VerifyResult``): decision, criteria, the two wedges."""
    title, text = OUTCOME_TEXT[result.outcome]
    rows = [
        (f"prima stampa ({result.before.sheet}, senza curva)", before, plots.SERIES_B),
        (f"stampa corretta ({result.after.sheet})", after, plots.SERIES_A),
    ]
    q0, q1 = result.before.quality, result.after.quality
    return (
        _env()
        .get_template("verify.html.j2")
        .render(
            title="Verifica del profilo",
            experiment_id=result.experiment_id,
            profile_id=result.profile_id,
            target=result.target.kind.value,
            created=result.created,
            tool_version=result.tool_version,
            outcome_title=title,
            outcome_text=text,
            tiles=[
                (_q(q0), "errore medio / massimo della prima stampa"),
                (_q(q1), "errore medio / massimo della stampa corretta"),
                (f"{q1.separable}/{q1.intervals}", "gradini distinguibili (corretta)"),
                (signed(result.extremes.dmax_shift), "spostamento del blu pieno"),
                (signed(result.extremes.paper_shift), "spostamento del bianco carta"),
                (number_it(3 * q1.sigma), "rumore della misura (3σ)"),
            ],
            criteria=result.criteria,
            criterion_label=CRITERION_LABEL,
            human_criteria=[
                (
                    "Foto corretta migliore",
                    "luci e ombre con dettaglio dove la foto non corretta lo perdeva: lo dici tu "
                    "con 'promote --photo-ok'",
                ),
                (
                    "Diario completo",
                    "tutte le impostazioni della catena annotate: lo controlla 'promote'",
                ),
            ],
            diagnostics=result.diagnostics,
            severity_label=SEVERITY_LABEL,
            severity_icon=SEVERITY_ICON,
            notes=notes,
            charts_text=(
                "In arancione la prima stampa, senza curva; in blu la stampa fatta con la "
                "curva del profilo. La verifica guarda la seconda: deve stare sull'obiettivo."
            ),
            charts=_svg_pair(rows, ACCEPT_REAL.emax, after.sigma),
            sources=[
                (
                    "prima stampa",
                    _source(result.before),
                ),
                (
                    "stampa corretta",
                    _source(result.after),
                ),
                (
                    "stessa sessione di scansione",
                    "sì" if result.same_session else "no: confronto non alla pari",
                ),
                ("curva verificata", f"sha256 {result.curve_sha256[:12]}"),
            ],
        )
    )


def render_papercheck(
    result: Any, new: WedgeFit, reference: WedgeFit | None, notes: list[str]
) -> str:
    """Report of ``printlab check-paper`` (a ``PaperCheckResult``)."""
    title, text = OUTCOME_TEXT[result.outcome]
    rows = [(f"carta nuova: {result.paper}", new, plots.SERIES_A)]
    if reference is not None:
        rows.insert(0, ("carta della calibrazione", reference, plots.SERIES_B))
    q = result.print_.quality
    return (
        _env()
        .get_template("verify.html.j2")
        .render(
            title=f"Cambio carta: {result.paper}",
            experiment_id=result.experiment_id,
            profile_id=result.profile_id,
            target=result.target.kind.value,
            created=result.created,
            tool_version=result.tool_version,
            outcome_title=title,
            outcome_text=text,
            tiles=[
                (_q(q), "errore medio / massimo con la carta nuova"),
                (f"{q.separable}/{q.intervals}", "gradini distinguibili"),
                (signed(result.dmax_change), "blu pieno rispetto alla carta vecchia"),
                (number_it(3 * q.sigma), "rumore della misura (3σ)"),
            ],
            criteria=result.criteria,
            criterion_label=CRITERION_LABEL,
            human_criteria=[],
            diagnostics=result.diagnostics,
            severity_label=SEVERITY_LABEL,
            severity_icon=SEVERITY_ICON,
            notes=notes,
            charts_text=(
                "La stessa pellicola corretta stampata sulla carta nuova (in blu) e, se misurata, "
                "sulla carta della calibrazione (in arancione). Conta la forma: un blu pieno più "
                "chiaro si normalizza, una risposta più morbida o più dura no."
            ),
            charts=_svg_pair(rows, ACCEPT_REAL.emax, new.sigma),
            sources=[
                (
                    "stampa sulla carta nuova",
                    _source(result.print_),
                ),
                ("curva provata", f"sha256 {result.curve_sha256[:12]}"),
            ],
        )
    )


def render_report(
    fit: WedgeFit,
    profile: Profile,
    *,
    experiment_id: str,
    measurements_path: str,
    overlay_path: str | None,
) -> str:
    env = _env()
    charts = {
        "response": plots.response_chart(fit),
        "correction": plots.correction_chart(fit),
        "result": plots.result_chart(fit),
        "uniformity": plots.uniformity_chart(fit),
    }
    svgs = {
        k: None if v is None else Markup(plots.namespace_ids(v, k))  # our own SVG, not user text
        for k, v in charts.items()
    }
    diagnostics: list[Diagnostic] = profile.diagnostics
    meas = fit.measurements
    return env.get_template("fit.html.j2").render(
        experiment_id=experiment_id,
        profile=profile,
        fit=fit,
        meas=meas,
        charts=svgs,
        strips=strips(fit),
        rows=step_rows(fit),
        diagnostics=diagnostics,
        severity_label=SEVERITY_LABEL,
        severity_icon=SEVERITY_ICON,
        chain_rows=_chain_rows(profile.chain),
        accept=ACCEPT_REAL,
        measurements_path=measurements_path,
        overlay_path=overlay_path,
    )


def _corrected(fit: WedgeFit) -> bool:
    """A curve was applied to the sheet: written values differ from the nominal ones."""
    return any(
        r.reading.p_written is not None and abs(r.reading.p_written - r.p) > 1e-9
        for r in fit.readings
    )


def render_compare(result: Any) -> str:
    """Report of ``printlab compare`` (a ``CompareResult``)."""
    series = [
        (c.label, c.fit, plots.SERIES[k % len(plots.SERIES)]) for k, c in enumerate(result.sheets)
    ]
    rows = []
    for (label, fit, color), c in zip(series, result.sheets, strict=True):
        m = fit.measured
        rows.append(
            {
                "label": label,
                "color": color,
                "curve": "sì" if _corrected(fit) else "no",
                "mae": m.mae,
                "emax": m.emax,
                "separable": m.separable,
                "intervals": m.intervals,
                "usable": fit.usable_range,
                "m_dmax": fit.refs.m_dmax,
                "m_white": fit.refs.m_white,
                "noise": 3 * fit.sigma,
                "source": str(c.source),
                "sha": c.sha256,
            }
        )
    space = series[0][1].measurements.space
    charts = {
        "comparison": Markup(plots.namespace_ids(plots.comparison_chart(series), "cmp")),
        "errors": Markup(
            plots.namespace_ids(
                plots.error_chart(series, ACCEPT_REAL.emax, max(f.sigma for _, f, _ in series)),
                "err",
            )
        ),
        "raw": Markup(plots.namespace_ids(plots.raw_chart(series, f"m ({space})"), "raw")),
    }
    return (
        _env()
        .get_template("compare.html.j2")
        .render(
            labels=[r["label"] for r in rows],
            rows=rows,
            target=result.target.kind.value,
            space=space,
            created=result.created,
            tool_version=result.tool_version,
            charts=charts,
        )
    )
