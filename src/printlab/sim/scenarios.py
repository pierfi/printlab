"""Named virtual-lab scenarios (PLAN §8.2): each one provokes, or avoids, a diagnosis of M4.

A scenario goes from the sheet design to a ``SheetMeasurements``: card on REF_PAPER, film,
lamp, contact print, scan, scanner faults, then the real measurement code.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Final

import cv2
import numpy as np
from numpy.typing import ArrayLike, NDArray

from printlab.core.tonal import Lut
from printlab.measure.detect import locate_sheet
from printlab.measure.run import measure_sheet, to_measurements
from printlab.model.layout import SheetLayout
from printlab.model.measurement import ScanInfo, SheetMeasurements
from printlab.sim.chain import (
    mid_plateau,
    s_curve_with_blue_plateau,
    shape_drift,
    smooth_s_curve,
    soft_paper,
    white_plateau,
)
from printlab.sim.printing import ExposureMap, contact_print
from printlab.sim.scanner import Inks, ScanParams, scan_print
from printlab.targets.sheet import Sheet, SheetSpec, build_sheet

FloatArray = NDArray[np.float64]
Response = Callable[[ArrayLike], FloatArray]

CLEAN_SCAN: Final = ScanParams(dpi=200, channels="red", noise=0.004, grain=0.02, dust=8)


@dataclass(frozen=True)
class Scenario:
    name: str
    response: Response = smooth_s_curve
    block: float = 1.0
    exposure: Callable[[SheetLayout], ExposureMap] | None = None
    card_on_paper: bool = True
    film_flipped: bool = False
    scan: ScanParams = field(default=CLEAN_SCAN)
    autocorrect: bool = False
    scratch: str | None = None
    """Patch id to scratch on the scan."""
    dose: float = 1.0
    """Global UV dose relative to the base time (lamp drift, distance, ageing): 0.85 = 15 % less."""
    inks: Inks = field(default_factory=Inks)
    """Paper white and full blue of the paper (another paper has another Dmax)."""
    description_it: str = ""


def _gradient(strength: float) -> Callable[[SheetLayout], ExposureMap]:
    def make(layout: SheetLayout) -> ExposureMap:
        w = layout.page.width_mm
        return lambda x, y: 1 + strength * (x - w / 2) / w

    return make


def _vignetting(strength: float) -> Callable[[SheetLayout], ExposureMap]:
    def make(layout: SheetLayout) -> ExposureMap:
        w = layout.page.width_mm
        return lambda x, y: 1 - strength * ((x - w / 2) / (w / 2)) ** 2

    return make


def _shadow_on(patch_id: str, factor: float) -> Callable[[SheetLayout], ExposureMap]:
    def make(layout: SheetLayout) -> ExposureMap:
        r = layout.patch(patch_id).rect

        def e(x: FloatArray, y: FloatArray) -> FloatArray:
            inside = (x >= r.x_mm) & (x <= r.x_mm + r.w_mm) & (y >= r.y_mm) & (y <= r.y_mm + r.h_mm)
            return np.where(inside, factor, 1.0)

        return e

    return make


PAPER_B: Final = Inks(paper=(0.88, 0.87, 0.84), dmax=(0.17, 0.29, 0.47))
"""A paper with a lighter full blue than the default (e.g. rougher, or with alkaline buffer)."""


def _with_dose(
    exposure: Callable[[SheetLayout], ExposureMap] | None, dose: float, layout: SheetLayout
) -> ExposureMap | None:
    if dose == 1.0:
        return None if exposure is None else exposure(layout)
    base = None if exposure is None else exposure(layout)

    def e(x: FloatArray, y: FloatArray) -> FloatArray:
        return dose * (np.ones_like(x) if base is None else base(x, y))

    return e


SCENARIOS: Final[dict[str, Scenario]] = {
    s.name: s
    for s in (
        Scenario("ideal", description_it="catena regolare, nessun problema"),
        Scenario(
            "plateau-blue",
            response=s_curve_with_blue_plateau,
            description_it="sovraesposizione: i primi gradini tutti blu pieno",
        ),
        Scenario("plateau-white", response=white_plateau, description_it="inchiostro in eccesso"),
        Scenario("plateau-mid", response=mid_plateau, description_it="anomalia nei mezzitoni"),
        Scenario(
            "weak-block", block=0.9, description_it="l'inchiostro più denso lascia passare UV"
        ),
        Scenario("very-weak-block", block=0.6, description_it="pellicola quasi trasparente"),
        Scenario("uneven-lamp", exposure=_gradient(0.12), description_it="lampada spostata"),
        Scenario("vignetting", exposure=_vignetting(0.15), description_it="centro più esposto"),
        Scenario(
            "dmax-shadow",
            exposure=_shadow_on("REF_DMAX", 0.6),
            description_it="ombra sul riferimento REF_DMAX",
        ),
        Scenario("flipped-film", film_flipped=True, description_it="pellicola capovolta"),
        Scenario("autocorrected-scan", autocorrect=True, description_it="scanner con livelli auto"),
        Scenario("paper-uncovered", card_on_paper=False, description_it="cartoncino dimenticato"),
        Scenario("scratched", scratch="A10", description_it="graffio su un gradino"),
        Scenario(
            "lamp-drift",
            dose=0.85,
            description_it="lampada più debole o più lontana: il 15 % di UV in meno",
        ),
        Scenario(
            "shape-drift",
            response=shape_drift,
            description_it="stesura o asciugatura diverse: stessi estremi, mezzitoni più scuri",
        ),
        Scenario(
            "paper-b",
            inks=PAPER_B,
            description_it="altra carta: blu massimo più chiaro, stessa forma della risposta",
        ),
        Scenario(
            "paper-b-soft",
            inks=PAPER_B,
            response=soft_paper,
            description_it="altra carta: blu massimo più chiaro e risposta più morbida",
        ),
    )
}


def _autolevels(img: NDArray[np.uint16]) -> NDArray[np.uint16]:
    lo, hi = np.percentile(img[::4, ::4], (1, 90))
    x = (img.astype(np.float32) - np.float32(lo)) / np.float32(hi - lo)
    return np.asarray(np.round(np.clip(x, 0, 1) * 65535), dtype=np.uint16)


def _scratch(
    img: NDArray[np.uint16], sheet: Sheet, dpi: float, patch_id: str
) -> NDArray[np.uint16]:
    loc = locate_sheet(img, dpi, sheet.layout)
    r = sheet.layout.patch(patch_id).rect
    pts = loc.to_px(np.array([[r.x_mm, r.y_mm + 4], [r.x_mm + r.w_mm, r.y_mm + r.h_mm - 4]]))
    out = img.copy()
    for k in range(-3, 4):
        p0, p1 = np.add(pts.round().astype(int), [0, 4 * k])
        cv2.line(out, tuple(p0.tolist()), tuple(p1.tolist()), 2000, 2)
    return out


def simulate_print_and_scan(
    scenario: Scenario, sheet: Sheet, rng: np.random.Generator
) -> NDArray[np.uint16]:
    """The scan (red channel or RGB, 16 bit) the lab would deliver for this scenario."""
    ppi = sheet.layout.page.ppi
    cards: tuple[tuple[float, float, float, float], ...] = ()
    if scenario.card_on_paper and any(p.kind == "ref_paper" for p in sheet.layout.patches):
        r = sheet.layout.patch("REF_PAPER").rect
        cards = ((r.x_mm, r.y_mm, r.w_mm, r.h_mm),)
    tone = contact_print(
        sheet.codes,
        ppi,
        scenario.response,
        film_flipped=scenario.film_flipped,
        block=scenario.block,
        exposure=_with_dose(scenario.exposure, scenario.dose, sheet.layout),
        cards=cards,
    )
    img = scan_print(tone, ppi, rng, scenario.scan, scenario.inks)
    if scenario.autocorrect:
        img = _autolevels(img)
    if scenario.scratch is not None:
        img = _scratch(img, sheet, scenario.scan.dpi, scenario.scratch)
    return img


def simulate(scenario: Scenario | str, sheet: Sheet, rng: np.random.Generator) -> SheetMeasurements:
    """Run a scenario through print, scan and the real measurement code."""
    sc = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    img = simulate_print_and_scan(sc, sheet, rng)
    image = img.astype(np.float32) / np.float32(65535)
    result = measure_sheet(image, sc.scan.dpi, sheet.layout, detect_channel=img)
    h, w = img.shape[:2]
    return to_measurements(
        result,
        sheet.layout,
        experiment_id="SIM",
        space="red",
        scan=ScanInfo(
            path=f"sim/{sc.name}.tif",
            sha256="0" * 64,
            dpi=sc.scan.dpi,
            dpi_source="file",
            bits=16,
            channels=1 if img.ndim == 2 else 3,
            width_px=w,
            height_px=h,
            has_icc=False,
        ),
        created=datetime(2026, 12, 13, tzinfo=UTC),
        tool_version="sim",
    )


def with_scan(scenario: Scenario, **changes: object) -> Scenario:
    """The same scenario with other scan parameters (e.g. another noise level)."""
    return replace(scenario, scan=replace(scenario.scan, **changes))  # type: ignore[arg-type]


def corrected_sheet(spec: SheetSpec, lut: Lut, *, version: str = "v1") -> Sheet:
    """The sheet of step 7a: same design as ``spec`` with the correction on the tonal areas."""
    return build_sheet(replace(spec, version=version, profile_id=f"sim-{version}"), lut=lut)
