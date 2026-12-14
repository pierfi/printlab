"""The whole point of M5 on the virtual lab: calibrate the chain, make a negative of a photo with
the curve, print it through the same chain, and get the photo back (MATH §1, §13)."""

from datetime import date

import numpy as np
import pytest

from printlab.calibrate.fit import fit_measurements
from printlab.core.tonal import Lut
from printlab.core.units import mm_to_px, to_uint16
from printlab.io.images import Photo
from printlab.negative.canvas import Negative, NegativeSpec, build_negative
from printlab.negative.mono import to_mono
from printlab.sim.chain import smooth_s_curve
from printlab.sim.photo import sample_photo
from printlab.sim.printing import contact_print
from printlab.sim.scanner import expected_red
from printlab.sim.scenarios import SCENARIOS, simulate
from printlab.targets.sheet import SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

PPI = 150


@pytest.fixture(scope="module")
def lut() -> Lut:
    sheet = build_sheet(SheetSpec("SIM", date(2026, 12, 14), "0.1.0", ppi=PPI))
    return fit_measurements(simulate("ideal", sheet, np.random.default_rng(5))).lut


def negative(lut: Lut | None) -> Negative:
    rgb = to_uint16(sample_photo(400, 500))
    photo = Photo(rgb, "TIFF", 1, None, None, (400, 500))
    profile = {"profile_id": "sim-v0", "profile_status": "draft"} if lut is not None else {}
    spec = NegativeSpec(
        box_mm=(80.0, 100.0),
        created=date(2026, 12, 14),
        tool_version="0.1.0",
        source_name="sample.tif",
        source_sha256="0" * 64,
        ppi=PPI,
        **profile,  # type: ignore[arg-type]
    )
    return build_negative(to_mono(photo), spec, lut=lut)


def measured(tone: np.ndarray) -> np.ndarray:
    """A print tone as the calibration sees it: clean red-channel scan, normalized between
    REF_DMAX and paper (MATH §3.4). The linear target is ``y = p`` in this space."""
    params = SCENARIOS["ideal"].scan
    lo, hi = expected_red(0.0, params), expected_red(1.0, params)
    red = np.vectorize(lambda t: expected_red(float(t), params))
    grid = np.linspace(0, 1, 1001)
    return np.interp(tone, grid, (red(grid) - lo) / (hi - lo))


def print_errors(neg: Negative) -> tuple[float, float]:
    """Mean error of the printed strip against the target (linear: y = p), and of the printed
    image against the positive photo, on the virtual chain the curve was made for."""
    y = measured(contact_print(neg.codes, PPI, smooth_s_curve, blur_mm=0.0))
    strip = []
    for s in neg.control_strip:
        r = s.rect
        y0, y1 = mm_to_px(r.y_mm + 1, PPI), mm_to_px(r.y_mm + r.h_mm - 1, PPI)
        x0, x1 = mm_to_px(r.x_mm + 1, PPI), mm_to_px(r.x_mm + r.w_mm - 1, PPI)
        assert s.p is not None
        strip.append(abs(float(np.median(y[y0:y1, x0:x1])) - s.p))
    tonal = neg.positive.tonal.copy()
    for s in neg.control_strip:  # the image alone
        r = s.rect
        tonal[mm_to_px(r.y_mm, PPI) : mm_to_px(r.y_mm + r.h_mm, PPI), :] = False
    image = float(np.mean(np.abs(y[tonal] - neg.positive.p[tonal])))
    return float(np.mean(strip)), image


def test_the_print_reproduces_the_photo_with_the_curve(lut: Lut) -> None:
    strip, image = print_errors(negative(lut))
    raw_strip, raw_image = print_errors(negative(None))
    assert strip < 0.015
    assert image < 0.015
    assert raw_strip > 3 * strip  # without the curve the S of the chain shows
    assert raw_image > 3 * image


def test_text_and_margins_print_pure(lut: Lut) -> None:
    neg = negative(lut)
    y = contact_print(neg.codes, PPI, smooth_s_curve, blur_mm=0.0)
    outside = y[~neg.positive.tonal]
    assert set(np.round(np.unique(outside), 6).tolist()) <= {0.0, 1.0}
