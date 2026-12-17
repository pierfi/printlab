"""Figures of docs/teoria/12-leggere-la-curva-su-una-foto.md, from the virtual lab only.

The portrait is the Grace Hopper sample shipped with Matplotlib (U.S. Navy photo, public
domain), already a dependency: nothing is downloaded. The wedges go through the same
scenarios as the tests (``printlab.sim.scenarios``) and the same decision as ``verify``; the
photo goes through the same negative pipeline as ``negative`` and the same contact print.

Each figure changes when the tool does: rerun this script and commit. A test checks that the
stored files are up to date and that the four outcomes are still the ones the chapter tells.

Run: uv run python docs/scripts/photo_figures.py
"""

import io
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.cbook import get_sample_data
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from numpy.typing import NDArray
from PIL import Image

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.calibrate.verify import Outcome, verify
from printlab.core.tonal import Lut, compose_corrections
from printlab.negative.pipeline import apply_curve, encode, mirror, to_negative
from printlab.report.html import tone_rgb
from printlab.report.plots import _RC, SERIES_A, SERIES_B, TEXT, TEXT_2, _unit_axes
from printlab.sim.photo import to_gray
from printlab.sim.printing import contact_print
from printlab.sim.scenarios import SCENARIOS, corrected_sheet, simulate
from printlab.targets.sheet import SheetSpec, build_sheet

OUT = Path(__file__).resolve().parents[1] / "img"
SPEC = SheetSpec("SIM", date(2026, 12, 17), "sim", ppi=150)
PPI = 150
"""The portrait printed at 150 ppi: 512 px are about 87 mm, the size of a small contact print."""

CROP = (slice(100, 440), slice(130, 400))
"""Face and collar, in rows and columns of the sample."""
WINDOW = 3
"""Local readings: median of the (2·3 + 1)² pixels around a point."""

POINTS: dict[str, tuple[int, int]] = {
    "guancia": (205, 262),
    "A": (207, 392),
    "B": (260, 155),
}
"""Points ``(x, y)`` of the sample: the cheek (one tone), the collar (A) and the forehead (B)."""


@dataclass(frozen=True)
class Case:
    """A corrected print of the chapter: which chain, which curve, what ``verify`` says."""

    title: str
    scenario: str
    version: str
    seed: int


CASES = (
    Case("stessa catena", "ideal", "v1", 2),
    Case("mezzitoni più scuri", "shape-drift", "v1", 2),
    Case("dopo il raffinamento", "shape-drift", "v2", 4),
    Case("dose UV -15 %", "lamp-drift", "v1", 2),
)
EXPECTED = (Outcome.ACCEPTED, Outcome.REFINE, Outcome.ACCEPTED, Outcome.RECHECK_EXPOSURE)


def _wedge(scenario: str, seed: int, lut: Lut | None = None, version: str = "v1") -> WedgeFit:
    sheet = build_sheet(SPEC) if lut is None else corrected_sheet(SPEC, lut, version=version)
    return fit_measurements(simulate(scenario, sheet, np.random.default_rng(seed)))


@cache
def first_print() -> WedgeFit:
    """Sheet v0 on the regular chain: its curve c₁ is the profile v1 of every case."""
    return _wedge("ideal", 1)


@cache
def rescan_v0() -> WedgeFit:
    """The same v0 print scanned again next to the corrected one (``verify --rescan-v0``)."""
    return _wedge("ideal", 3)


@cache
def curves() -> dict[str, Lut]:
    """The curve on each corrected sheet: c₁ on v1, c₁ ∘ c₂ on v2 (MATH §8)."""
    c1 = first_print().lut
    v1 = _wedge("shape-drift", 2, c1)
    return {"v1": c1, "v2": compose_corrections(previous=c1, new=v1.lut)}


@cache
def outcomes() -> tuple[tuple[Outcome, WedgeFit], ...]:
    """``verify`` on each case, against the rescanned v0."""
    out = []
    for case in CASES:
        after = _wedge(case.scenario, case.seed, curves()[case.version], case.version)
        out.append((verify(rescan_v0(), after).outcome, after))
    return tuple(out)


@cache
def positive() -> NDArray[np.float32]:
    """The portrait as a positive ``p`` (0 = full blue, 1 = paper), default mixer (MATH §13)."""
    path = get_sample_data("grace_hopper.jpg", asfileobj=False)
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / np.float32(255)
    return np.asarray(to_gray(rgb), dtype=np.float32)


def reading(tone: NDArray[np.float64], scenario: str = "ideal") -> NDArray[np.float64]:
    """What a clean scan of ``tone`` reads in the measurement space of the wedges: the red
    channel normalized between the full blue and the paper of v0 (MATH §2). The print tone of
    the simulator is not that space: the scanner's gamma bends it."""
    sc = SCENARIOS[scenario]
    lo, hi = sc.inks.dmax[0], sc.inks.paper[0]
    k = 1 / sc.scan.gamma
    m = (lo + (hi - lo) * tone) ** k
    return np.asarray((m - lo**k) / (hi**k - lo**k), dtype=np.float64)


def photo_print(lut: Lut | None, scenario: str = "ideal") -> NDArray[np.float64]:
    """The portrait through the whole chain, read like the wedges: c(p), 1 − p', mirror, 16 bit
    file, contact print, scan."""
    sc = SCENARIOS[scenario]
    p = positive()
    every = np.ones(p.shape, dtype=np.bool_)
    codes = encode(mirror(to_negative(apply_curve(p, every, lut))), 16, "gray")
    dose = sc.dose
    exposure = None if dose == 1.0 else (lambda x, y: np.full_like(x, dose))
    return reading(contact_print(codes, PPI, sc.response, exposure=exposure), scenario)


def read(img: NDArray[np.floating], point: str) -> float:
    x, y = POINTS[point]
    return float(np.median(img[y - WINDOW : y + WINDOW + 1, x - WINDOW : x + WINDOW + 1]))


@cache
def numbers() -> dict[str, float]:
    """The values quoted in the chapter."""
    fit, c1 = first_print(), curves()["v1"]
    p = positive()
    v0, v1 = photo_print(None), photo_print(c1)
    cheek = read(p, "guancia")
    step = int(np.argmin(np.abs(fit.p_codes - cheek)))
    out = {
        "cheek_p": cheek,
        "step": float(step),
        "step_p": float(fit.p_codes[step]),
        "step_v0": float(fit.y_merged[step]),
        "step_c": float(c1(fit.p_codes[step])),
        "cheek_c": float(c1(cheek)),
        "cheek_v0": read(v0, "guancia"),
        "cheek_v1": read(v1, "guancia"),
    }
    for name, img in (("p", p), ("v0", v0), ("v1", v1)):
        out[f"A_{name}"], out[f"B_{name}"] = read(img, "A"), read(img, "B")
        out[f"AB_{name}"] = out[f"A_{name}"] - out[f"B_{name}"]
    for case, (outcome, after) in zip(CASES, outcomes(), strict=True):
        out[f"{case.title}: mae"] = after.measured.mae
        out[f"{case.title}: emax"] = after.measured.emax
        out[f"{case.title}: {outcome.value}"] = 1.0
    return out


def _png(fig: Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, metadata={"Software": None}, bbox_inches="tight")
    return buf.getvalue()


def _show(ax: Axes, img: NDArray[np.floating], title: str, *, gray: bool = False) -> None:
    crop = img[CROP]
    rgb = np.repeat(crop[..., None], 3, axis=2) if gray else tone_rgb(crop)
    ax.imshow(rgb if rgb.dtype == np.uint8 else np.clip(rgb, 0, 1))
    ax.set_title(title, color=TEXT, fontsize=9)
    ax.set_axis_off()


def _mark(ax: Axes, point: str, label: str, color: str = SERIES_B) -> None:
    x, y = POINTS[point]
    cx, cy = x - CROP[1].start, y - CROP[0].start
    ax.add_patch(Circle((cx, cy), 9, fill=False, ec=color, lw=1.6))
    ax.text(cx + 12, cy - 10, label, color=color, fontsize=9, weight="bold")


def one_tone_png() -> bytes:
    """MATH §3: the cheek on the positive, then on the wedge: where v0 puts it, what c(p) writes."""
    fit, c1, n = first_print(), curves()["v1"], numbers()
    p, y0, pc = n["cheek_p"], float(fit.response(np.array([n["cheek_p"]]))[0]), n["cheek_c"]
    q = np.linspace(0, 1, 401)
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(9.4, 4.4))
        _show(fig.add_subplot(1, 2, 1), positive(), "il positivo p", gray=True)
        _mark(fig.axes[0], "guancia", f"guancia {p:.2f}".replace(".", ","))
        ax = fig.add_subplot(1, 2, 2)
        ax.plot(q, q, color=TEXT_2, lw=1.2, ls="--", label="obiettivo: stampa = p")
        ax.plot(q, fit.response(q), color=SERIES_B, lw=2, label="stampa v0, senza curva")
        ax.plot(fit.p_codes, fit.y_merged, "o", color=SERIES_B, ms=3)
        ax.plot(q, c1(q), color=SERIES_A, lw=1.4, alpha=0.6, label="correzione c(p)")
        ax.annotate("", (p, y0), (p, p), arrowprops={"arrowstyle": "->", "color": SERIES_B})
        ax.annotate("", (pc, p), (p, p), arrowprops={"arrowstyle": "->", "color": SERIES_A})
        ax.plot([pc, pc], [0, p], color=SERIES_A, lw=1, ls=":")
        ax.plot([p], [y0], "o", color=SERIES_B, ms=6)
        ax.plot([pc], [p], "o", color=SERIES_A, ms=6)
        ax.text(p + 0.02, y0 + 0.01, "v0: troppo chiara", color=SERIES_B, fontsize=8, va="bottom")
        ax.text(pc + 0.01, 0.03, "c(p): il valore scritto", color=SERIES_A, fontsize=8)
        _unit_axes(ax, "p, valore del positivo", "stampa (0 = blu pieno, 1 = carta)")
        ax.legend(loc="upper left")
        fig.subplots_adjust(wspace=0.12)
        return _png(fig)


def two_tones_png() -> bytes:
    """MATH §3: two light tones close together on the positive, v0 and v1 of the same chain."""
    n = numbers()
    panels: list[tuple[str, NDArray[np.floating], str, bool]] = [
        ("il positivo", positive(), "p", True),
        ("stampa v0, senza curva", photo_print(None), "v0", False),
        ("stampa v1, con c₁", photo_print(curves()["v1"]), "v1", False),
    ]
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(9.6, 4.6))
        for k, (title, img, key, gray) in enumerate(panels):
            ax = fig.add_subplot(1, 3, k + 1)
            _show(ax, img, title, gray=gray)
            for point in ("A", "B"):
                _mark(ax, point, point)
            dist = f"A {n[f'A_{key}']:.2f} · B {n[f'B_{key}']:.2f} · distanza {n[f'AB_{key}']:.2f}"
            ax.text(
                0.5, -0.04, dist.replace(".", ","), transform=ax.transAxes,
                ha="center", va="top", color=TEXT, fontsize=8,
            )  # fmt: skip
        fig.subplots_adjust(wspace=0.05)
        return _png(fig)


def verify_png() -> bytes:
    """MATH §9.1: the portrait as the target wants it, then the four cases of ``verify``."""
    c = curves()
    with mpl.rc_context(_RC):
        fig = Figure(figsize=(11.6, 3.6))
        _show(fig.add_subplot(1, 5, 1), positive().astype(np.float64), "obiettivo")
        for k, (case, (outcome, _)) in enumerate(zip(CASES, outcomes(), strict=True)):
            img = photo_print(c[case.version], case.scenario)
            _show(fig.add_subplot(1, 5, k + 2), img, f"{case.title}, {case.version}\n{outcome}")
        fig.subplots_adjust(wspace=0.05)
        return _png(fig)


FIGURES = {
    "photo-one-tone.png": one_tone_png,
    "photo-two-tones.png": two_tones_png,
    "photo-verify.png": verify_png,
}


def figures() -> dict[str, bytes]:
    """File name → content."""
    return {name: make() for name, make in FIGURES.items()}


def pixels(data: bytes) -> np.ndarray:
    """Decoded pixels: PNG files are compared by content, not by bytes."""
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in figures().items():
        (OUT / name).write_bytes(data)
        print(OUT / name)
    for key, value in numbers().items():
        print(f"{key:32} {value:.4f}")


if __name__ == "__main__":
    main()
