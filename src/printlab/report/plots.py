"""Static SVG charts for the HTML report: Matplotlib figures without pyplot (no global state),
deterministic output (fixed hash salt, no date)."""

import io
import re
from typing import Any, Final

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from printlab.calibrate.fit import WedgeFit
from printlab.core.metrics import PlateauZone

TEXT: Final = "#191919"
TEXT_2: Final = "#666666"
GRID: Final = "#e4e4e4"
SERIES_A: Final = "#257de0"
SERIES_B: Final = "#f47230"
SERIES_C: Final = "#2e9c5a"
SERIES: Final = (SERIES_A, SERIES_B, SERIES_C, "#8a4fd0", "#d0457a", "#6b6b6b")
"""Line colours of a comparison, in order."""
PLATEAU: Final = {
    PlateauZone.BLUE: "#257de0",
    PlateauZone.WHITE: "#9c9c9c",
    PlateauZone.MID: "#ec4647",
}

_RC: Final[dict[Any, Any]] = {
    "svg.fonttype": "none",
    "svg.hashsalt": "printlab",
    "font.family": "sans-serif",
    "font.size": 9,
    "axes.edgecolor": TEXT_2,
    "axes.labelcolor": TEXT,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": TEXT_2,
    "ytick.color": TEXT_2,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "legend.frameon": False,
}


def _svg(fig: Figure) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", metadata={"Date": None, "Creator": None}, bbox_inches="tight")
    text = buf.getvalue()
    text = text[text.index("<svg") :]  # drop the XML prolog and doctype: inlined in HTML
    return re.sub(r"\s*<metadata>.*?</metadata>", "", text, flags=re.DOTALL)


def _unit_axes(ax: Axes, xlabel: str, ylabel: str) -> None:
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_aspect("equal")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)


def response_chart(fit: WedgeFit) -> str:
    """Measured readings A and B, fitted response ``f``, target ``g``, plateaus."""
    q = np.linspace(0, 1, 401)
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.6))
        ax = fig.add_subplot()
        for pl in fit.plateaus:
            ax.axvspan(pl.p_start, pl.p_end, color=PLATEAU[pl.zone], alpha=0.12, lw=0)
        ax.plot(q, fit.target(q), color=TEXT_2, lw=1.2, ls="--", label="obiettivo g(p)")
        ax.plot(q, fit.response(q), color=TEXT, lw=2, label="risposta stimata f(p)")
        for wedge, color in (("A", SERIES_A), ("B", SERIES_B)):
            pts = [nr for nr in fit.readings if nr.reading.wedge == wedge]
            if pts:
                ax.scatter(
                    [nr.p for nr in pts],
                    [nr.y for nr in pts],
                    s=22,
                    color=color,
                    edgecolors="white",
                    linewidths=1,
                    zorder=3,
                    label=f"scala {wedge}",
                )
        _unit_axes(ax, "p, valore del positivo (0 = blu pieno)", "y, tono stampato (1 = carta)")
        ax.legend(loc="upper left")
        return _svg(fig)


def correction_chart(fit: WedgeFit) -> str:
    """The correction ``c(p)`` against the identity."""
    q = np.linspace(0, 1, 401)
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.6))
        ax = fig.add_subplot()
        ax.plot(q, q, color=TEXT_2, lw=1.2, ls="--", label="nessuna correzione")
        ax.plot(q, fit.lut(q), color=SERIES_A, lw=2, label="correzione c(p)")
        _unit_axes(ax, "p, valore del positivo", "p' = c(p), valore scritto nel negativo")
        ax.legend(loc="upper left")
        return _svg(fig)


def result_chart(fit: WedgeFit) -> str:
    """Errors against the target: measured wedge and the expected one after correction."""
    p = fit.p_codes
    g = fit.target(p)
    before = fit.y_merged - g
    after = fit.response(fit.lut(p)) - g
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 3.2))
        ax = fig.add_subplot()
        ax.axhline(0, color=TEXT_2, lw=1)
        ax.plot(
            p, before, color=SERIES_B, lw=2, marker="o", ms=4, label="senza correzione (misura)"
        )
        ax.plot(p, after, color=SERIES_A, lw=2, marker="o", ms=4, label="con correzione (prevista)")
        ax.set_xlim(-0.02, 1.02)
        lim = max(0.05, float(np.max(np.abs(np.concatenate([before, after])))) * 1.15)
        ax.set_ylim(-lim, lim)
        ax.set_xlabel("p, valore del positivo")
        ax.set_ylabel("errore y − g(p)")
        ax.legend(loc="best")
        return _svg(fig)


def uniformity_chart(fit: WedgeFit) -> str | None:
    """Tone along the UNIFORMITY strip, if the sheet has one."""
    strip = fit.uniformity
    if not strip:
        return None
    x = np.array([nr.reading.x_mm for nr in strip])
    y = np.array([nr.y for nr in strip])
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 2.6))
        ax = fig.add_subplot()
        ax.plot(x, y, color=SERIES_A, lw=2, marker="o", ms=4)
        ax.axhline(float(np.median(y)), color=TEXT_2, lw=1, ls="--")
        span = max(0.05, float(np.ptp(y)) * 1.5)
        mid = float(np.median(y))
        ax.set_ylim(mid - span, mid + span)
        ax.set_xlabel("posizione sul foglio, x in mm")
        ax.set_ylabel("y")
        return _svg(fig)


_ID = re.compile(r'id="([^"]+)"')


def namespace_ids(svg: str, prefix: str) -> str:
    """Make the ids of one inlined SVG unique in the page (clip paths would collide)."""
    ids = set(_ID.findall(svg))
    for old in sorted(ids, key=len, reverse=True):
        svg = svg.replace(f'id="{old}"', f'id="{prefix}-{old}"')
        svg = svg.replace(f"url(#{old})", f"url(#{prefix}-{old})")
        svg = svg.replace(f'href="#{old}"', f'href="#{prefix}-{old}"')
    return svg


Series = list[tuple[str, WedgeFit, str]]
"""(label, fit, color) of each wedge in a comparison."""


def draw_comparison(ax: Axes, rows: Series) -> None:
    """Measured wedges (A and B merged) against the same target (MATH §9.1, §9.2)."""
    q = np.linspace(0, 1, 401)
    ax.plot(q, rows[0][1].target(q), color=TEXT_2, lw=1.2, ls="--", label="obiettivo g(p)")
    for label, fit, color in rows:
        ax.plot(fit.p_codes, fit.y_merged, color=color, lw=1.6, marker="o", ms=4, label=label)
    _unit_axes(ax, "p, valore del positivo (0 = blu pieno)", "y, tono stampato (1 = carta)")
    ax.legend(loc="upper left")


def draw_errors(ax: Axes, rows: Series, tolerance: float, sigma: float) -> None:
    """Errors ``y_i − g(p_i)`` with the acceptance band (± ``tolerance``) and the noise band
    (± 3σ, MATH §8: inside it a refinement adds only noise)."""
    ax.axhspan(-tolerance, tolerance, color=GRID, alpha=0.6, lw=0, label="soglia E_max")
    ax.axhspan(-3 * sigma, 3 * sigma, color=SERIES_A, alpha=0.15, lw=0, label="rumore ±3σ")
    ax.axhline(0, color=TEXT_2, lw=1)
    lim = tolerance * 1.3
    for label, fit, color in rows:
        e = fit.y_merged - fit.target(fit.p_codes)
        ax.plot(fit.p_codes, e, color=color, lw=1.6, marker="o", ms=4, label=label)
        lim = max(lim, float(np.max(np.abs(e))) * 1.15)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-lim, lim)
    ax.set_xlabel("p, valore del positivo")
    ax.set_ylabel("errore y − g(p)")
    ax.legend(loc="best", fontsize=8)


def comparison_chart(rows: Series) -> str:
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.6))
        draw_comparison(fig.add_subplot(), rows)
        return _svg(fig)


def error_chart(rows: Series, tolerance: float, sigma: float) -> str:
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 3.6))
        draw_errors(fig.add_subplot(), rows, tolerance, sigma)
        return _svg(fig)


def raw_chart(rows: Series, ylabel: str) -> str:
    """Raw readings ``m`` per step, A and B averaged: here exposure and paper differences show,
    the normalized chart hides them on purpose (MATH §3.4)."""
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.0))
        ax = fig.add_subplot()
        for label, fit, color in rows:
            p = np.array([r.p for r in fit.readings])
            m = np.array([r.reading.m for r in fit.readings])
            steps = np.unique(p)
            mean = [float(np.mean(m[p == v])) for v in steps]
            ax.plot(steps, mean, color=color, lw=1.6, marker="o", ms=4, label=label)
            ax.axhline(fit.refs.m_white, color=color, lw=0.8, ls=":")
        ax.set_xlim(-0.02, 1.02)
        ax.set_xlabel("p, valore del positivo (0 = blu pieno)")
        ax.set_ylabel(ylabel)
        ax.legend(loc="upper left", fontsize=8)
        return _svg(fig)
