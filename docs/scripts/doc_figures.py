"""Figures of the documentation (docs/teoria, lab-workflow, the user guide), from the virtual lab
only: the repository is public, real data never enters it.

Each figure is built with the same functions the tool uses, so it changes when the tool does:
rerun this script and commit. A test checks that the stored files are up to date.

Run: uv run python docs/scripts/doc_figures.py
"""

import io
from collections.abc import Callable
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from PIL import Image

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.core.metrics import ACCEPT_REAL
from printlab.core.tonal import Lut, compose_corrections
from printlab.negative.pipeline import apply_curve, mirror, to_negative
from printlab.report.html import tone_rgb
from printlab.report.plots import (
    _RC,
    SERIES_A,
    SERIES_B,
    SERIES_C,
    TEXT,
    TEXT_2,
    Series,
    _unit_axes,
    draw_comparison,
    draw_errors,
)
from printlab.sim.chain import s_curve_with_blue_plateau
from printlab.sim.photo import sample_photo, to_gray
from printlab.sim.scenarios import corrected_sheet, simulate
from printlab.targets.sheet import SheetSpec, build_sheet

OUT = Path(__file__).resolve().parents[1] / "img"
SEED = 1
SPEC = SheetSpec("SIM", date(2026, 12, 15), "sim", ppi=150)


def chain_fit(scenario: str = "plateau-blue") -> WedgeFit:
    """The first curve (profile v0) of a simulated chain."""
    return fit_measurements(simulate(scenario, build_sheet(SPEC), np.random.default_rng(SEED)))


def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, metadata={"Software": None}, bbox_inches="tight")
    return buf.getvalue()


def negative_png(fit: WedgeFit) -> bytes:
    """From the photo to the print (MATH §1, §13): positive, file for the lab, print without
    and with the curve, through the simulated chain of ``fit``."""
    p = to_gray(sample_photo(300, 400)).astype(np.float32)
    every = np.ones(p.shape, dtype=np.bool_)
    corrected = apply_curve(p, every, fit.lut)
    negative = mirror(to_negative(corrected))
    panels = [
        ("1 · la foto (positivo p)", np.repeat(p[..., None], 3, axis=2)),
        (
            "2 · il file per il laboratorio\n1 - c(p), specchiato",
            np.repeat(negative[..., None], 3, axis=2),
        ),
        ("3 · stampa senza curva", tone_rgb(s_curve_with_blue_plateau(p))),
        ("4 · stampa con la curva", tone_rgb(s_curve_with_blue_plateau(corrected))),
    ]
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(9.6, 3.6))
        for k, (title, img) in enumerate(panels):
            ax = fig.add_subplot(1, 4, k + 1)
            ax.imshow(img if img.dtype == np.uint8 else np.clip(img, 0, 1))
            ax.set_title(title, color=TEXT, fontsize=9)
            ax.set_axis_off()
        fig.subplots_adjust(wspace=0.06)
        return _png(fig)


def _print(scenario: str, lut: Lut | None = None, version: str = "v1", seed: int = 11) -> WedgeFit:
    """A wedge of the virtual lab: sheet v0, or a corrected sheet with ``lut``."""
    sheet = build_sheet(SPEC) if lut is None else corrected_sheet(SPEC, lut, version=version)
    return fit_measurements(simulate(scenario, sheet, np.random.default_rng(seed)))


@cache
def first_print() -> WedgeFit:
    """Sheet v0 on the ideal chain: the curve c₁ of the examples."""
    return _print("ideal", seed=SEED)


@cache
def iterations() -> tuple[WedgeFit, WedgeFit, WedgeFit, Lut]:
    """MATH §8 on the ``shape-drift`` chain: v0, v1 with c₁, v2 with c_tot = c₁ ∘ c₂."""
    v0 = first_print()
    v1 = _print("shape-drift", v0.lut)
    c_tot = compose_corrections(previous=v0.lut, new=v1.lut)
    return v0, v1, _print("shape-drift", c_tot, "v2", 12), c_tot


def _pair(rows: Series, sigma: float, size: tuple[float, float] = (10.4, 4.2)) -> bytes:
    with mpl.rc_context(_RC):
        fig = Figure(figsize=size)
        draw_comparison(fig.add_subplot(1, 2, 1), rows)
        draw_errors(fig.add_subplot(1, 2, 2), rows, ACCEPT_REAL.emax, sigma)
        fig.subplots_adjust(wspace=0.28)
        return _png(fig)


def verify_png(_fit: WedgeFit) -> bytes:
    """Steps 9b and §8: first print, corrected print (to refine), refined print (accepted)."""
    v0, v1, v2, _ = iterations()
    rows = [
        ("v0, senza curva", v0, SERIES_B),
        ("v1, con c₁: da raffinare", v1, TEXT_2),
        ("v2, con c₁∘c₂: accettata", v2, SERIES_A),
    ]
    return _pair(rows, v2.sigma)


def composition_png(_fit: WedgeFit) -> bytes:
    """MATH §8: c₁ from v0, c₂ from v1, c_tot = c₁(c₂(p))."""
    v0, v1, _, c_tot = iterations()
    q = np.linspace(0, 1, 401)
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.6))
        ax = fig.add_subplot()
        ax.plot(q, q, color=TEXT_2, lw=1.2, ls="--", label="nessuna correzione")
        ax.plot(q, v0.lut(q), color=SERIES_B, lw=1.6, label="c₁, dalla prima stampa")
        ax.plot(q, v1.lut(q), color=SERIES_C, lw=1.6, label="c₂, dalla stampa v1")
        ax.plot(q, c_tot(q), color=SERIES_A, lw=2.2, label="c_tot = c₁(c₂(p))")
        _unit_axes(ax, "p, valore del positivo", "valore scritto nel negativo")
        ax.legend(loc="upper left")
        return _png(fig)


def extremes_png(_fit: WedgeFit) -> bytes:
    """MATH §9.1: raw readings of v0 and of a corrected print after the lamp weakened."""
    v0 = first_print()
    drift = _print("lamp-drift", v0.lut)
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(5.2, 4.2))
        ax = fig.add_subplot()
        for label, fit, color in (
            ("v0, lampada normale", v0, SERIES_B),
            ("v1, lampada indebolita (dose × 0,85)", drift, SERIES_A),
        ):
            for ref, ls in ((fit.refs.m_dmax, "-"), (fit.refs.m_white, ":")):
                ax.axhline(ref, color=color, lw=1, ls=ls)
            pts = sorted((nr.p, nr.reading.m) for nr in fit.readings if nr.reading.wedge == "A")
            ax.plot(
                [a for a, _ in pts],
                [b for _, b in pts],
                color=color,
                lw=1.6,
                marker="o",
                ms=3,
                label=label,
            )
        ax.set_xlim(-0.02, 1.02)
        ax.set_xlabel("p, valore del positivo")
        ax.set_ylabel("lettura grezza m (canale rosso)")
        ax.text(
            0.98,
            v0.refs.m_dmax,
            "blu pieno (REF_DMAX)",
            ha="right",
            va="bottom",
            color=TEXT_2,
            fontsize=8,
        )
        ax.text(0.02, v0.refs.m_white, "carta", ha="left", va="top", color=TEXT_2, fontsize=8)
        ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.94))
        return _png(fig)


def paper_png(_fit: WedgeFit) -> bytes:
    """MATH §9.2: the same corrected film on the calibration paper and on two new papers."""
    v0 = first_print()
    rows = [
        ("carta della calibrazione", _print("ideal", v0.lut, seed=5), SERIES_B),
        ("carta B, stessa forma: la curva regge", _print("paper-b", v0.lut, seed=5), SERIES_A),
        (
            "carta C, più morbida: nuova calibrazione",
            _print("paper-b-soft", v0.lut, seed=5),
            SERIES_C,
        ),
    ]
    return _pair(rows, rows[0][1].sigma)


FIGURES: dict[str, Callable[[WedgeFit], Any]] = {
    "doc-negative.png": negative_png,
    "doc-verify.png": verify_png,
    "doc-composition.png": composition_png,
    "doc-extremes.png": extremes_png,
    "doc-paper.png": paper_png,
}


def figures(fit: WedgeFit) -> dict[str, bytes]:
    """File name → content."""
    return {name: make(fit) for name, make in FIGURES.items()}


def pixels(data: bytes) -> np.ndarray:
    """Decoded pixels: PNG files are compared by content, not by bytes."""
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in figures(chain_fit()).items():
        (OUT / name).write_bytes(data)
        print(OUT / name)


if __name__ == "__main__":
    main()
