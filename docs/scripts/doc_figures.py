"""Figures of the documentation (docs/teoria, lab-workflow, the user guide), from the virtual lab
only: the repository is public, real data never enters it.

Each figure is built with the same functions the tool uses, so it changes when the tool does:
rerun this script and commit. A test checks that the stored files are up to date.

Run: uv run python docs/scripts/doc_figures.py
"""

import io
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from PIL import Image

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.negative.pipeline import apply_curve, mirror, to_negative
from printlab.report.html import tone_rgb
from printlab.report.plots import _RC, TEXT
from printlab.sim.chain import s_curve_with_blue_plateau
from printlab.sim.photo import sample_photo, to_gray
from printlab.sim.scenarios import simulate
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


FIGURES: dict[str, Callable[[WedgeFit], Any]] = {
    "doc-negative.png": negative_png,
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
