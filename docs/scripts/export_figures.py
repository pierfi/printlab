"""Figures and numbers of chapter 13 (docs/teoria/13-esportare-la-curva.md), from the virtual lab
only: curves fitted on simulated chains, exported with the tool's own functions.

Run: uv run python docs/scripts/export_figures.py
"""

import io
from datetime import date
from functools import cache
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from PIL import Image

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.core.color import SRGB_TO_XYZ_D50, srgb_to_linear
from printlab.core.tonal import Lut
from printlab.export.acv import choose_points, natural_spline
from printlab.export.run import ONE_LEVEL_16
from printlab.proof.softproof import ColorTable, preview_lab, table_from_steps, to_display
from printlab.report.plots import _RC, SERIES_A, SERIES_B, TEXT_2, _unit_axes
from printlab.sim.photo import sample_photo, to_gray
from printlab.sim.scanner import Inks, ScanParams
from printlab.sim.scenarios import SCENARIOS, simulate
from printlab.targets.sheet import SheetSpec, build_sheet

OUT = Path(__file__).resolve().parents[1] / "img"
SEED = 1
SPEC = SheetSpec("SIM", date(2026, 12, 17), "sim", ppi=150)
CHAINS = ("ideal", "plateau-blue")
TITLES = {"ideal": "catena regolare", "plateau-blue": "plateau nei blu"}


@cache
def chain_fit(scenario: str) -> WedgeFit:
    """The first curve (profile v0) of a simulated chain."""
    return fit_measurements(simulate(scenario, build_sheet(SPEC), np.random.default_rng(SEED)))


def lin_error(lut: Lut, nodes: int) -> np.ndarray:
    """Distance, in levels of 255, of linear interpolation between ``nodes`` samples of ``c``,
    on a fine grid of ``p`` (MATH §10.2, §10.3)."""
    x = np.linspace(0, 1, 65536)
    grid = np.linspace(0, 1, nodes)
    return np.abs(np.interp(x, grid, lut(grid)) - lut(x)) * 65535 / ONE_LEVEL_16


def numbers() -> dict[str, float]:
    """The numbers the chapter quotes."""
    out: dict[str, float] = {}
    for name in CHAINS:
        lut = chain_fit(name).lut
        acv = choose_points(lut)
        e65 = lin_error(lut, 65)
        f = chain_fit(name).response
        x, fine, grid = np.arange(256) / 255, np.linspace(0, 1, 65536), np.linspace(0, 1, 65)
        acv_print = np.abs(f(natural_spline(acv.points) / 255) - f(lut(x))).max()
        cube_print = np.abs(f(np.interp(fine, grid, lut(grid))) - f(lut(fine))).max()
        out |= {
            f"{name}_acv_print": float(acv_print),
            f"{name}_cube65_print": float(cube_print),
            f"{name}_acv_points": len(acv.points),
            f"{name}_acv_error": acv.error,
            f"{name}_cube65_error": float(e65.max()),
            f"{name}_cube65_share": float(np.mean(e65 > 1)),
            f"{name}_gimp256_error": float(lin_error(lut, 256).max()),
            f"{name}_cube4096_error": float(lin_error(lut, 4096).max()),
        }
    return out


def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, metadata={"Software": None}, bbox_inches="tight")
    return buf.getvalue()


def acv_png() -> bytes:
    """For each chain: c, the .acv points and the spline Photoshop draws; below, the distance
    from c of the .acv and of the 3D cube with 65 nodes."""
    x = np.arange(256) / 255
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(10.4, 6.4))
        grid = fig.add_gridspec(2, 2, height_ratios=(3, 2), hspace=0.35)
        for k, name in enumerate(CHAINS):
            lut = chain_fit(name).lut
            acv = choose_points(lut)
            ax = fig.add_subplot(grid[0, k])
            ax.plot(x, lut(x), color=TEXT_2, lw=3, alpha=0.35, label="curva c del profilo")
            ax.plot(x, natural_spline(acv.points) / 255, color=SERIES_A, lw=1.2,
                    label=f"spline del .acv ({len(acv.points)} punti)")  # fmt: skip
            px, py = zip(*acv.points, strict=True)
            ax.plot(np.array(px) / 255, np.array(py) / 255, "o", color=SERIES_A, ms=4)
            _unit_axes(ax, "p, valore del positivo", "c(p), valore scritto")
            ax.set_title(TITLES[name], fontsize=10)
            ax.legend(loc="upper left", fontsize=8)
            ax2 = fig.add_subplot(grid[1, k])
            fine = np.linspace(0, 1, 65536)
            spline = np.interp(fine, x, np.abs(natural_spline(acv.points) - 255 * lut(x)))
            ax2.plot(fine, spline, color=SERIES_A, lw=1.2, label=".acv")
            ax2.plot(fine, lin_error(lut, 65), color=SERIES_B, lw=1.2, label=".cube 3D, 65 nodi")
            ax2.axhline(1, color=TEXT_2, lw=0.8, ls="--")
            ax2.set_yscale("symlog", linthresh=1)
            ax2.set_ylim(0, 100)
            ax2.set_xlim(-0.02, 1.02)
            ax2.set_xlabel("p")
            ax2.set_ylabel("distanza da c (livelli su 255)")
            ax2.legend(loc="upper right", fontsize=8)
        return _png(fig)


def ink_table(name: str) -> ColorTable:
    """The colour table a clean RGB scan of the simulated print gives: each step's tone through
    the simulator's inks and scanner gamma, read back as sRGB (MATH §11)."""
    fit = chain_fit(name)
    p = np.unique(fit.p_codes)
    y = SCENARIOS[name].response(p)
    inks, gamma = Inks(), ScanParams().gamma
    lo, hi = np.asarray(inks.dmax), np.asarray(inks.paper)
    encoded = (lo + (hi - lo) * y[:, None]) ** (1 / gamma)
    xyz = srgb_to_linear(encoded) @ SRGB_TO_XYZ_D50.T
    return table_from_steps(p, xyz, xyz)


def proof_png() -> bytes:
    """The preview of `printlab proof` on the sample photo: without and with the curve."""
    p = to_gray(sample_photo(300, 400)).astype(np.float64)
    table = ink_table("plateau-blue")
    lut = chain_fit("plateau-blue").lut
    panels = [
        ("senza curva", to_display(preview_lab(p, None, table))[0]),
        ("con la curva del profilo", to_display(preview_lab(p, lut, table))[0]),
    ]
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(6.4, 4.4))
        for k, (title, img) in enumerate(panels):
            ax = fig.add_subplot(1, 2, k + 1)
            ax.imshow(img)
            ax.set_title(title, fontsize=10)
            ax.axis("off")
        fig.text(0.5, 0.1, "Anteprima simulata, non colorimetrica", ha="center",
                 color=TEXT_2, fontsize=8)  # fmt: skip
        return _png(fig)


FIGURES = {"export-acv.png": acv_png, "export-proof.png": proof_png}


def figures() -> dict[str, bytes]:
    return {name: make() for name, make in FIGURES.items()}


def pixels(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in figures().items():
        (OUT / name).write_bytes(data)
        print(OUT / name)
    for key, value in numbers().items():
        print(f"{key}: {value:.4g}")


if __name__ == "__main__":
    main()
