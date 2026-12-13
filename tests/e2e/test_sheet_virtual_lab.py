"""M2 on the virtual lab: the sheet survives a simulated contact print and scan."""

import numpy as np
import pytest

from printlab.measure.detect import detect_markers, locate_sheet
from printlab.sim.chain import s_curve_with_blue_plateau
from printlab.sim.printing import contact_print, film_positive, scan
from printlab.targets.sheet import SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

PPI, DPI = 150, 200


@pytest.fixture(scope="module")
def sheet():  # type: ignore[no-untyped-def]
    from datetime import date

    return build_sheet(SheetSpec("CAL-T", date(2026, 12, 13), "0.1.0", ppi=PPI))


def test_markers_readable_on_the_file_itself_after_inversion_and_unmirroring() -> None:
    from datetime import date

    s = build_sheet(SheetSpec("CAL-T", date(2026, 12, 13), "0.1.0", ppi=360))
    positive = film_positive(s.codes)[:, ::-1]  # what the paper sees, in the print frame
    assert set(detect_markers(positive, 360)) == {0, 1, 2, 3}
    assert detect_markers(film_positive(s.codes), 360) == {}  # mirrored: nothing decodes


def sample(img: np.ndarray, loc, rect) -> float:  # type: ignore[no-untyped-def]
    cx, cy = loc.to_px(np.array([[rect.x_mm + rect.w_mm / 2, rect.y_mm + rect.h_mm / 2]]))[0]
    hw = 0.3 * rect.w_mm / 25.4 * DPI
    hh = 0.3 * rect.h_mm / 25.4 * DPI
    roi = img[int(cy - hh) : int(cy + hh) + 1, int(cx - hw) : int(cx + hw) + 1]
    return float(np.median(roi)) / 65535


@pytest.mark.parametrize("rotate", [-4.0, 0.0, 2.5])
def test_print_scan_detect_and_read_wedges(sheet, rotate: float) -> None:  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(7)
    y = contact_print(sheet.codes, PPI, s_curve_with_blue_plateau)
    img = scan(y, PPI, rng, dpi=DPI, rotate_deg=rotate)
    loc = locate_sheet(img, DPI, sheet.layout)
    assert not loc.flipped
    assert loc.reprojection_mm < 0.5  # MATH §3.1
    a = np.array([sample(img, loc, p.rect) for p in sheet.layout.wedge_patches("A")])
    b = np.array([sample(img, loc, p.rect) for p in sheet.layout.wedge_patches("B")])
    assert np.all(np.diff(a) >= -0.003)  # monotone up to noise
    assert np.all(np.diff(b) >= -0.003)
    assert np.max(np.abs(a - b)) < 0.01  # uniform simulated lamp: A and B agree
    dmax = sample(img, loc, sheet.layout.patch("REF_DMAX").rect)
    ink = sample(img, loc, sheet.layout.patch("REF_INK").rect)
    assert dmax == pytest.approx(a[0], abs=0.01)
    assert ink == pytest.approx(a[-1], abs=0.01)


def test_flipped_film_is_recognised(sheet) -> None:  # type: ignore[no-untyped-def]
    y = contact_print(sheet.codes, PPI, s_curve_with_blue_plateau, film_flipped=True)
    img = scan(y, PPI, np.random.default_rng(8), dpi=DPI, rotate_deg=1.0)
    loc = locate_sheet(img, DPI, sheet.layout)
    assert loc.flipped
    assert loc.reprojection_mm < 0.5
