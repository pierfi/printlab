"""Base time report: the ``d(t)`` chart, the control preview and one self-contained HTML file
(MATH §4). Same style as the fit report; no remote resources, no scripts."""

import io
from typing import Final

import matplotlib as mpl
import numpy as np
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from matplotlib.figure import Figure
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from printlab.calibrate.basetime import SHOOTING_IT, format_time
from printlab.model.basetime import BasetimeRecord
from printlab.report import plots
from printlab.report.html import SEVERITY_ICON, SEVERITY_LABEL, TEMPLATES, number_it
from printlab.targets.canvas import FONT_BOLD, _font

PREVIEW_MAX_SIDE: Final = 1600
FIT_LABEL: Final = "fit indicativo, non usato per il tempo base"


def _minutes(record: BasetimeRecord) -> bool:
    times = [b.time_s for b in record.bands if b.time_s is not None]
    return min(times) >= 60


def basetime_chart(record: BasetimeRecord) -> str:
    """``d`` of each strip against time (error bars = ``sigma_d``), the paper at ``t = 0``, the
    band ``[d_max - delta, d_max]``, ``t_base``, and the indicative saturation fit, dashed."""
    c = record.criterion
    k = 60.0 if _minutes(record) else 1.0
    unit = "min" if k == 60 else "s"
    strips = sorted((b for b in record.bands if b.time_s is not None), key=lambda b: b.time_s or 0)
    t = np.array([b.time_s or 0.0 for b in strips]) / k
    d = np.array([b.d for b in strips])
    err = np.array([b.sigma_d for b in strips])
    paper = next(b for b in record.bands if b.role == "paper")
    with mpl.rc_context(plots._RC):
        fig = Figure(figsize=(5.6, 3.8))
        ax = fig.add_subplot()
        ax.axhspan(
            c.d_max - c.delta,
            c.d_max,
            color=plots.SERIES_A,
            alpha=0.12,
            lw=0,
            label=f"entro δ = {number_it(c.delta, 3)} dal massimo",
        )
        ax.axvline(c.t_base_s / k, color=plots.TEXT, lw=1.2, ls=":")
        ax.annotate(
            f"tempo base {format_time(c.t_base_s)}",
            (c.t_base_s / k, 0.02),
            xycoords=("data", "axes fraction"),
            xytext=(4, 0),
            textcoords="offset points",
            color=plots.TEXT,
            fontsize=8,
        )
        if record.fit is not None:
            q = np.linspace(0, float(t.max()) * 1.05, 200)
            y = record.fit.d_inf * (1 - np.exp(-q * k / record.fit.tau_s))
            ax.plot(q, y, color=plots.TEXT_2, lw=1.2, ls="--", label=FIT_LABEL)
        ax.errorbar(
            t,
            d,
            yerr=err,
            fmt="o",
            ms=5,
            color=plots.SERIES_A,
            ecolor=plots.SERIES_A,
            elinewidth=1,
            capsize=2,
            label="strisce (d, ± σ_d)",
            zorder=3,
        )
        ax.scatter([0], [paper.d], s=26, color=plots.SERIES_B, zorder=3, label="carta")
        ax.set_xlim(-0.03 * float(t.max()) * 1.05, float(t.max()) * 1.05)
        top = max(float(d.max()), c.d_max) + 0.08
        ax.set_ylim(min(-0.02, float(d.min()) - 0.02), top)
        ax.set_xlabel(f"tempo di esposizione ({unit})")
        ax.set_ylabel("d = 1 - m / m_carta (rosso codificato)")
        ax.legend(loc="center right", fontsize=8)
        return plots._svg(fig)


def _rect(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], k: float, w: int) -> None:
    x, y, bw, bh = box
    x0, y0, x1, y1 = x * k, y * k, (x + bw) * k - 1, (y + bh) * k - 1
    draw.rectangle((x0 - w, y0 - w, x1 + w, y1 + w), outline=(0, 0, 0), width=w)
    draw.rectangle((x0, y0, x1, y1), outline=(255, 255, 255), width=w)


def preview_image(
    img: NDArray[np.floating], record: BasetimeRecord, max_side: int = PREVIEW_MAX_SIDE
) -> Image.Image:
    """The cropped photo with band edges and ROIs drawn in pure black and white (R-17)."""
    x = np.asarray(img, dtype=np.float64)
    rgb = np.repeat(x[..., None], 3, axis=2) if x.ndim == 2 else x[:, :, :3]
    view = Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB")
    k = min(1.0, max_side / max(view.size))
    if k < 1:
        view = view.resize((round(view.width * k), round(view.height * k)), Image.Resampling.BOX)
    draw = ImageDraw.Draw(view)
    g = record.geometry
    width = max(1, round(2 * k * max(view.size) / 800))
    for e in g.boundaries_px[1:-1]:
        p = e * k
        if g.direction == "horizontal":
            draw.line((p, 0, p, view.height), fill=(0, 0, 0), width=width + 2)
            draw.line((p, 0, p, view.height), fill=(255, 255, 255), width=width)
        else:
            draw.line((0, p, view.width, p), fill=(0, 0, 0), width=width + 2)
            draw.line((0, p, view.width, p), fill=(255, 255, 255), width=width)
    font = _font(FONT_BOLD, max(10, round(min(view.size) / 30)))
    for b in record.bands:
        _rect(draw, b.roi_px, k, width)
        if b.edge_roi_px is not None:
            _rect(draw, b.edge_roi_px, k, width)
        label = "carta" if b.time_s is None else format_time(b.time_s)
        bx, by, bw, _ = b.roi_px
        draw.text(
            ((bx + bw / 2) * k, by * k - 2 * width),
            label,
            fill=(255, 255, 255),
            font=font,
            anchor="md",
            stroke_width=max(1, width),
            stroke_fill=(0, 0, 0),
        )
    return view


def preview_png(
    img: NDArray[np.floating], record: BasetimeRecord, max_side: int = PREVIEW_MAX_SIDE
) -> bytes:
    buf = io.BytesIO()
    preview_image(img, record, max_side).save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def render_basetime_report(record: BasetimeRecord, *, preview_path: str | None) -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["n"] = number_it
    env.filters["t"] = format_time
    chart = Markup(plots.namespace_ids(basetime_chart(record), "dt"))  # our own SVG
    strips = sorted(record.bands, key=lambda b: (b.time_s is not None, b.time_s or 0))
    warnings = [d for d in record.diagnostics if d.severity != "info"]
    return env.get_template("basetime.html.j2").render(
        r=record,
        c=record.criterion,
        chart=chart,
        rows=strips,
        diagnostics=record.diagnostics,
        severity_label=SEVERITY_LABEL,
        severity_icon=SEVERITY_ICON,
        preview_path=preview_path,
        shooting=SHOOTING_IT if warnings else None,
    )
