"""Figures of the README, from the virtual lab only (never real data: the repository is public).

The scenario is a print through an overexposed chain (blue plateau). The figures use the same
functions as the HTML report, so they change when the report does: rerun this script and commit.

Run: uv run python docs/scripts/readme_figures.py
"""

from datetime import date
from pathlib import Path

import numpy as np

from printlab.calibrate.fit import WedgeFit, fit_measurements
from printlab.report import plots
from printlab.report.html import strips
from printlab.sim.scenarios import simulate
from printlab.targets.sheet import SheetSpec, build_sheet

OUT = Path(__file__).resolve().parents[1] / "img"
SCENARIO = "plateau-blue"
SEED = 1

WIDTH, ROW_H, BAR_Y, BAR_H, PAD = 760, 78, 26, 36, 24


def readme_fit() -> WedgeFit:
    sheet = build_sheet(SheetSpec("SIM", date(2026, 12, 13), "0.1.0", ppi=150))
    return fit_measurements(simulate(SCENARIO, sheet, np.random.default_rng(SEED)))


def strips_svg(fit: WedgeFit) -> str:
    """The three simulated strips of the report as one standalone SVG: name and note above
    each strip, the strip across the whole width."""
    rows = strips(fit)
    height = PAD * 2 + ROW_H * len(rows) - (ROW_H - BAR_Y - BAR_H)
    bar_w = WIDTH - 2 * PAD
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'width="{WIDTH}" height="{height}" font-family="sans-serif">',
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
    ]
    for k, row in enumerate(rows):
        y = PAD + k * ROW_H
        parts.append(
            f'<text x="{PAD}" y="{y + 16}" font-size="15" fill="#191919">'
            f'<tspan font-weight="600">{row.label}</tspan>'
            f'<tspan fill="#666666" font-size="12.5" dx="10">{row.note}</tspan></text>'
        )
        step = bar_w / len(row.colors)
        for i, color in enumerate(row.colors):
            parts.append(
                f'<rect x="{PAD + i * step:.2f}" y="{y + BAR_Y}" width="{step + 0.6:.2f}" '
                f'height="{BAR_H}" fill="{color}"/>'
            )
        parts.append(
            f'<rect x="{PAD}" y="{y + BAR_Y}" width="{bar_w}" height="{BAR_H}" fill="none" '
            'stroke="#e4e4e4"/>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def figures(fit: WedgeFit) -> dict[str, str]:
    """File name → SVG text."""
    return {
        "readme-strips.svg": strips_svg(fit),
        "readme-response.svg": plots.response_chart(fit) + "\n",
        "readme-correction.svg": plots.correction_chart(fit) + "\n",
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, svg in figures(readme_fit()).items():
        (OUT / name).write_text(svg, encoding="utf-8")
        print(OUT / name)


if __name__ == "__main__":
    main()
