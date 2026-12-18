"""Figures and numbers of chapter 14 (docs/teoria/14-vedere-a-schermo.md), from the virtual lab
only: crops of a simulated 600 dpi scan, reduced with the tool's own preview functions, and the
click mapping of MATH §14.

Run: uv run python docs/scripts/ui_figures.py
"""

import io
from datetime import date
from functools import cache
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from PIL import Image

from printlab.core.units import (
    PREVIEW_MAX_SIDE,
    click_error_mm,
    display_to_full,
    mm_to_px,
    preview_size,
)
from printlab.measure.detect import locate_from_corners
from printlab.measure.sample import ROI_FRACTION
from printlab.preview import as_unit_float, reduce_area
from printlab.report.plots import _RC, GRID, SERIES_A, SERIES_B, TEXT_2
from printlab.sim.scanner import ScanParams, scan_print
from printlab.targets.sheet import SheetSpec, build_sheet

OUT = Path(__file__).resolve().parents[1] / "img"
SEED = 1
DPI = 600
A4_PX = (mm_to_px(210, DPI), mm_to_px(297, DPI))  # (4961, 7016)
K = 5  # reduction factor of an A4 600 dpi scan shown at 1400 px: 7016 / 1400 ≈ 5
CROP = 160  # side of the full-resolution crops, px of the scan
LEVELS = 255  # differences are given in levels of the 8-bit screen
SHOWN = 1000  # width at which the browser shows the preview in the worked example
CLICK = (412, 300)  # the click of the worked example, px of the shown preview
NUDGE_MM = 1.0  # displacement of one marker centre in the propagation example


def _scan(tone: np.ndarray, params: ScanParams, seed: int) -> np.ndarray:
    """The red channel of a virtual-lab scan of ``tone`` printed at the scan resolution (no
    resampling), as file values in [0, 1], without the white border the scanner adds."""
    red = scan_print(tone, DPI, np.random.default_rng(seed), params)
    return as_unit_float(red)[4 : 4 + CROP, 4 : 4 + CROP]


@cache
def paper_crop() -> np.ndarray:
    """Two wedge steps (tones 0,45 and 0,70) on watercolour paper: fine grain, a little dust,
    scanner noise."""
    tone = np.full((CROP + 8, CROP + 8), 0.45)
    tone[:, (CROP + 8) // 2 :] = 0.70
    params = ScanParams(dpi=DPI, channels="red", margin_mm=0, grain=0.07, grain_mm=0.03,
                        noise=0.006, dust=4)  # fmt: skip
    return _scan(tone, params, SEED)


@cache
def pattern_crop() -> np.ndarray:
    """A fine pattern, finer than one preview pixel: lines with a period of 2,5 px (0,11 mm),
    slightly slanted, as the weave of a fabric in a photo."""
    yy, xx = np.mgrid[0 : CROP + 8, 0 : CROP + 8].astype(np.float64)
    angle = np.deg2rad(2.0)
    u = xx * np.cos(angle) + yy * np.sin(angle)
    tone = 0.55 + 0.35 * np.sin(2 * np.pi * u / 2.5)
    params = ScanParams(dpi=DPI, channels="red", margin_mm=0, noise=0.004)
    return _scan(tone, params, SEED + 1)


def decimate(x: np.ndarray, k: int = K) -> np.ndarray:
    """One pixel every ``k``, the one at the centre of each block: what a naive resize does."""
    return x[k // 2 :: k, k // 2 :: k]


def area(x: np.ndarray, k: int = K) -> np.ndarray:
    """The tool's preview reduction (``reduce_area``, INTER_AREA) by the factor ``k``."""
    return reduce_area(x.astype(np.float32), max_side=max(x.shape) // k)


def block_mean(x: np.ndarray, k: int = K) -> np.ndarray:
    """The true mean light of each ``k × k`` block (the reference for both reductions)."""
    h, w = (x.shape[0] // k) * k, (x.shape[1] // k) * k
    return x[:h, :w].reshape(h // k, k, w // k, k).mean(axis=(1, 3))


def robust_std(x: np.ndarray) -> float:
    """``1,4826 · MAD`` in levels of 255, as the patch noise of MATH §3.2: dust does not count."""
    return float(1.4826 * np.median(np.abs(x - np.median(x))) * LEVELS)


def nudge_shift_mm() -> tuple[float, float, float]:
    """Move the top-left marker centre by ``NUDGE_MM`` along x and redo the exact homography of
    the manual fallback (MATH §3.1, point 5): shift, in mm, of the nearest and of the farthest
    wedge patch centre, and the margin between a measuring window and the patch edge."""
    layout = build_sheet(SheetSpec("SIM", date(2026, 12, 18), "sim")).layout
    centers = layout.marker_centers_mm()
    mm = np.array([centers[i] for i in sorted(centers)], dtype=np.float64)
    px = mm * DPI / 25.4
    base = locate_from_corners(px, DPI, layout)
    moved = px.copy()
    moved[0, 0] += NUDGE_MM * DPI / 25.4
    other = locate_from_corners(moved, DPI, layout)
    wedge = [p.rect for p in layout.patches if p.kind == "wedge"]
    pts = np.array([[r.x_mm + r.w_mm / 2, r.y_mm + r.h_mm / 2] for r in wedge])
    shift = np.linalg.norm(other.to_px(pts) - base.to_px(pts), axis=1) * 25.4 / DPI
    margin = min(r.w_mm for r in wedge) * (1 - ROI_FRACTION) / 2
    return float(shift.max()), float(shift.min()), margin


def numbers() -> dict[str, float]:
    """The numbers the chapter quotes."""
    paper, pattern = paper_crop(), pattern_crop()
    left = paper[:, :70]  # the 0,45 step only, away from the edge
    w, h = A4_PX
    pw, ph = preview_size(w, h)
    x, y = display_to_full(*CLICK, (SHOWN, SHOWN * h / w), (w, h))
    near, far, margin = nudge_shift_mm()
    ref = block_mean(pattern)
    out = {
        "a4_w": w,
        "a4_h": h,
        "a4_preview_w": pw,
        "a4_preview_h": ph,
        "a4_k": max(w, h) / PREVIEW_MAX_SIDE,
        "click_x": x,
        "click_y": y,
        "click_e_px": 0.5 * w / SHOWN,
        "click_e_mm": click_error_mm(w, SHOWN, DPI),
        "click_e_mm_preview": click_error_mm(w, pw, DPI),
        "crop_e_mm": click_error_mm(1, 1, DPI),
        "no_half_px": (w / SHOWN - 1) / 2,
        "no_half_mm": (w / SHOWN - 1) / 2 * 25.4 / DPI,
        "paper_std_full": robust_std(left),
        "paper_std_dec": robust_std(decimate(left)),
        "paper_std_area": robust_std(area(left)),
        "paper_mean_full": float(left.mean() * LEVELS),
        "paper_mean_dec": float(decimate(left).mean() * LEVELS),
        "paper_mean_area": float(area(left).mean() * LEVELS),
        "pattern_err_dec": float(np.abs(decimate(pattern) - ref).max() * LEVELS),
        "pattern_err_area": float(np.abs(area(pattern) - ref).max() * LEVELS),
        "pattern_mean_full": float(pattern.mean() * LEVELS),
        "pattern_mean_dec": float(decimate(pattern).mean() * LEVELS),
        "pattern_mean_area": float(area(pattern).mean() * LEVELS),
        "nudge_near_mm": near,
        "nudge_far_mm": far,
        "roi_margin_mm": margin,
    }
    return out


def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, metadata={"Software": None}, bbox_inches="tight")
    return buf.getvalue()


def decimation_png() -> bytes:
    """Two crops of a simulated scan, at full resolution, decimated (one pixel every K) and
    reduced by area mean, all shown without stretch (0 = black, 1 = white)."""
    rows = [("carta e due gradini", paper_crop()), ("trama fine (passo 0,11 mm)", pattern_crop())]
    cols = ["file a piena risoluzione", f"decimazione: 1 pixel ogni {K}", "media d'area"]
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(7.2, 5.0))
        for r, (label, crop) in enumerate(rows):
            for c, img in enumerate((crop, decimate(crop), area(crop))):
                ax = fig.add_subplot(2, 3, 3 * r + c + 1)
                ax.imshow(img, cmap="gray", vmin=0, vmax=1, interpolation="nearest",
                          extent=(0, CROP, CROP, 0))  # fmt: skip
                ax.set_xticks([])
                ax.set_yticks([])
                if r == 0:
                    ax.set_title(cols[c], fontsize=9)
                if c == 0:
                    ax.set_ylabel(label, fontsize=9)
        fig.subplots_adjust(wspace=0.05, hspace=0.08)
        return _png(fig)


def click_png() -> bytes:
    """Left: six preview pixels (k = 4) over the file pixel grid, their centres, a click and its
    uncertainty. Right: the error of one click against the shown width, A4 at 600 dpi."""
    k, cols, rows = 4, 3, 2
    right, bottom = k * cols - 0.5, k * rows - 0.5
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(10.4, 4.2))
        ax = fig.add_subplot(1, 2, 1)
        fine = np.arange(-0.5, right + 1)
        ax.vlines(fine, -0.5, bottom, color=GRID, lw=0.8)
        ax.hlines(np.arange(-0.5, bottom + 1), -0.5, right, color=GRID, lw=0.8)
        ax.vlines(np.arange(cols + 1) * k - 0.5, -0.5, bottom, color=TEXT_2, lw=1.6)
        ax.hlines(np.arange(rows + 1) * k - 0.5, -0.5, right, color=TEXT_2, lw=1.6)
        fx, fy = np.meshgrid(np.arange(k * cols), np.arange(k * rows))
        ax.plot(fx.ravel(), fy.ravel(), ".", color=TEXT_2, ms=2.5)
        ax.add_patch(Rectangle((k - 0.5, -0.5), k, k, color=SERIES_A, alpha=0.15, lw=0))
        xd, yd = np.meshgrid(np.arange(cols), np.arange(rows))
        ax.plot((xd.ravel() + 0.5) * k - 0.5, (yd.ravel() + 0.5) * k - 0.5, "o", color=SERIES_A,
                ms=7, label="x = (x_d + ½)·k − ½: centro dell'area")  # fmt: skip
        shift = f"{(k - 1) / 2:g}".replace(".", ",")
        ax.plot(xd.ravel() * k, yd.ravel() * k, "x", color=SERIES_B, ms=8, mew=2,
                label=f"x = x_d·k, senza i due ½: spostato di (k − 1)/2 = {shift} px")  # fmt: skip
        ax.annotate("", xy=(k - 0.5, -1.0), xytext=(2 * k - 0.5, -1.0),
                    arrowprops={"arrowstyle": "<->", "color": SERIES_A})  # fmt: skip
        ax.text(1.5 * k - 0.5, -1.4, "clic sul pixel (1, 0): il punto vero è in questo quadrato,\n"
                f"± ½ pixel dell'anteprima = ± k/2 = ± {k // 2} px del file", ha="center",
                va="bottom", fontsize=8, color=TEXT_2)  # fmt: skip
        ax.set_xlim(-1, right + 0.5)
        ax.set_ylim(bottom + 0.5, -3.6)
        ax.set_aspect("equal")
        ax.set_xticks(range(0, k * cols, 2))
        ax.set_yticks(range(0, k * rows, 2))
        ax.set_xlabel("x, pixel del file (centri sugli interi)")
        ax.set_ylabel("y, pixel del file")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), fontsize=7.5, frameon=False)
        ax.set_title("k = 4: un pixel dell'anteprima copre 4 × 4 pixel del file", fontsize=9)

        ax2 = fig.add_subplot(1, 2, 2)
        w = A4_PX[0]
        shown = np.geomspace(300, w, 200)
        ax2.plot(shown, [click_error_mm(w, s, DPI) for s in shown], color=SERIES_A, lw=1.4,
                 label="un clic sull'anteprima intera")  # fmt: skip
        e1 = click_error_mm(1, 1, DPI)
        ax2.axhline(e1, color=SERIES_B, lw=1.2, ls="--",
                    label=f"un clic sul ritaglio 1:1: {e1:.3f} mm".replace(".", ","))  # fmt: skip
        e = click_error_mm(w, SHOWN, DPI)
        ax2.plot([SHOWN], [e], "o", color=SERIES_A, ms=5)
        ax2.annotate(f"mostrata a {SHOWN} px: {e:.3f} mm".replace(".", ","), xy=(SHOWN, e),
                     xytext=(1300, 0.25), fontsize=8,
                     arrowprops={"arrowstyle": "->", "color": TEXT_2})  # fmt: skip
        ax2.set_xscale("log")
        ax2.set_yscale("log")
        ticks = [300, 500, 1000, 2000, w]
        ax2.set_xticks(ticks, [str(t) for t in ticks])
        ax2.set_xticks([], minor=True)
        ax2.set_yticks([0.01, 0.03, 0.1, 0.3, 1], ["0,01", "0,03", "0,1", "0,3", "1"])
        ax2.set_yticks([], minor=True)
        ax2.set_ylim(0.01, 1)
        ax2.set_xlabel(f"larghezza mostrata w_d (px); scansione A4 a {DPI} dpi, W = {w} px")
        ax2.set_ylabel("errore di un clic e_mm (mm)")
        ax2.legend(loc="upper right", fontsize=8)
        ax2.set_title("e_mm = 25,4 · (½ · W / w_d) / dpi", fontsize=9)
        fig.subplots_adjust(wspace=0.3)
        return _png(fig)


FIGURES = {"ui-decimation.png": decimation_png, "ui-click.png": click_png}


def figures() -> dict[str, bytes]:
    return {name: make() for name, make in FIGURES.items()}


def pixels(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in figures().items():
        (OUT / name).write_bytes(data)
        print(OUT / name, f"{len(data) / 1024:.0f} KiB")
    for key, value in numbers().items():
        print(f"{key}: {value:.4g}")


if __name__ == "__main__":
    main()
