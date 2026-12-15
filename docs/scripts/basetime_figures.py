"""Figures of the base time chapter (docs/teoria/11-tempo-base.md) and of step 3 in
lab-workflow, from the virtual strip test only: the repository is public, real data never
enters it.

The photos are simulated with the phone model of ``printlab.sim.striptest`` and saved as 16-bit
TIFF (no JPEG codec in the loop, so the numbers do not depend on the platform). The figures use
the same functions as ``printlab basetime``: rerun this script and commit when they change. A
test checks that the stored files are up to date.

Run: uv run python docs/scripts/basetime_figures.py
"""

import io
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.figure import Figure
from PIL import Image

from printlab.basetime import to_record
from printlab.calibrate.basetime import BasetimeResult, analyze_strips, format_time
from printlab.io.hashing import sha256_bytes
from printlab.model.basetime import BasetimeRecord, BasetimeSource
from printlab.report import plots
from printlab.report.basetime import basetime_chart, preview_png
from printlab.sim.striptest import SCENARIOS, simulate_photo

OUT = Path(__file__).resolve().parents[1] / "img"
SEED = 1
CREATED = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
COMPARED = (
    ("clean-edge", "foto pulita", plots.TEXT),
    ("uneven-no-edge", "luce che cala del 12%, senza fascia coperta", plots.SERIES_B),
    ("strong-ltm-no-edge", "tone mapping locale, senza fascia coperta", "#ec4647"),
    ("strong-ltm", "tone mapping locale, con fascia coperta", plots.SERIES_A),
)


def reading(name: str) -> tuple[np.ndarray, BasetimeResult, BasetimeRecord]:
    """Simulated photo (16-bit TIFF) of a scenario, its analysis and its record."""
    sc = SCENARIOS[name]
    sc = replace(sc, camera=replace(sc.camera, output="tiff16"))
    ph = simulate_photo(sc, np.random.default_rng(SEED))
    img = ph.cropped()
    t = sc.test
    result = analyze_strips(
        img,
        ph.times_s,
        paper=t.paper,
        direction=t.direction,
        paper_edge=t.paper_edge,
        bits=16,
        hours_since_wash=t.hours_since_wash,
        peroxide=t.peroxide,
    )
    h, w = ph.pixels.shape[:2]
    source = BasetimeSource(
        path="03_basetime/strisce.tif",
        original_name="strisce.tif",
        sha256=sha256_bytes(ph.pixels.tobytes()),
        format="TIFF",
        bits=16,
        channels=3,
        size_px=(w, h),
        orientation=1,
        kind="phone_photo",
    )
    record = to_record(
        result,
        experiment_id="SIM",
        source=source,
        paper=t.paper,
        paper_edge=t.paper_edge,
        edge_fraction=t.edge_fraction,
        hours_since_wash=t.hours_since_wash,
        peroxide=t.peroxide,
        created=CREATED,
    )
    return img, result, record


def comparison_svg() -> str:
    """How a light gradient and local tone mapping move the readings, and what the covered
    paper edge gives back."""
    with mpl.rc_context(plots._RC):
        fig = Figure(figsize=(6.2, 3.9))
        ax = fig.add_subplot()
        marked: list[tuple[float, float]] = []
        for name, label, color in COMPARED:
            _, r, _ = reading(name)
            t = np.array([s.time_s or 0.0 for s in r.strips]) / 60
            d = np.array([s.d for s in r.strips])
            ax.plot(t, d, color=color, lw=1.6, marker="o", ms=4, label=label)
            k = int(np.flatnonzero(t == r.t_base_s / 60)[0])
            ax.scatter([t[k]], [d[k]], s=90, facecolors="none", edgecolors=color, lw=1.4)
            near = any(t0 == t[k] and abs(d0 - d[k]) < 0.02 for t0, d0 in marked)
            marked.append((float(t[k]), float(d[k])))
            ax.annotate(
                format_time(r.t_base_s),
                (t[k], d[k]),
                xytext=(6, 6) if near else (6, -12),
                textcoords="offset points",
                color=color,
                fontsize=8,
            )
        ax.set_xlabel("tempo di esposizione (min)")
        ax.set_ylabel("d = 1 - m / m_carta")
        ax.legend(loc="lower right", fontsize=8)
        return plots._svg(fig)


def figures() -> dict[str, bytes]:
    """File name → content."""
    img, _, record = reading("clean-edge")
    return {
        "basetime-curve.svg": (basetime_chart(record) + "\n").encode("utf-8"),
        "basetime-photo.png": preview_png(img, record, max_side=640),
        "basetime-ltm.svg": (comparison_svg() + "\n").encode("utf-8"),
    }


def pixels(data: bytes) -> np.ndarray:
    """Decoded pixels: PNG files are compared by content, not by bytes."""
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in figures().items():
        (OUT / name).write_bytes(data)
        print(OUT / name)


if __name__ == "__main__":
    main()
