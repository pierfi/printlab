"""The fit report: one self-contained HTML file in Italian (PLAN M4, G6)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from printlab.calibrate.fit import WedgeFit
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
        return "—"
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


def render_report(
    fit: WedgeFit,
    profile: Profile,
    *,
    experiment_id: str,
    measurements_path: str,
    overlay_path: str | None,
) -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["n"] = number_it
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
