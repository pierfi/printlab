"""M3 on the virtual lab: measurement of simulated scans (PLAN M3, MATH §3)."""

from datetime import date

import cv2
import numpy as np
import pytest

from printlab.measure.detect import locate_sheet
from printlab.measure.run import UNIFORMITY_SEGMENTS, measure_sheet
from printlab.measure.sample import RectMM, SamplingError
from printlab.sim.chain import s_curve_with_blue_plateau as response
from printlab.sim.printing import contact_print, cover_with_card
from printlab.sim.scanner import ScanParams, expected_red, random_params, scan_print
from printlab.targets.sheet import SheetSpec, build_sheet

pytestmark = pytest.mark.e2e

PPI = 150
MARGIN = RectMM(20, -8, 170, 5)  # paper margin outside the film (the simulator pads paper)


@pytest.fixture(scope="module")
def sheet():  # type: ignore[no-untyped-def]
    return build_sheet(SheetSpec("CAL-T", date(2026, 12, 13), "0.1.0", ppi=PPI))


def covered(sheet):  # type: ignore[no-untyped-def]
    """The film with a card on REF_PAPER, as in step 4."""
    r = sheet.layout.patch("REF_PAPER").rect
    return cover_with_card(sheet.codes, PPI, r.x_mm, r.y_mm, r.w_mm, r.h_mm)


@pytest.fixture(scope="module")
def tone(sheet):  # type: ignore[no-untyped-def]
    return contact_print(covered(sheet), PPI, response)


def as_float(img: np.ndarray) -> np.ndarray:
    return img.astype(np.float32) / np.float32(65535)


def wedge_errors(result, params: ScanParams) -> np.ndarray:  # type: ignore[no-untyped-def]
    return np.array(
        [
            r.m - expected_red(float(response(r.p_written)), params)
            for r in result.readings
            if r.kind == "wedge"
        ]
    )


@pytest.mark.slow
def test_acceptance_200_simulated_scans(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    """PLAN M3: rotation ±5°, scale ±10 %, slight perspective, noise, grain, dust, gamma
    1.8–2.4 → success ≥ 99 %, mean value error < 0.005."""
    rng = np.random.default_rng(2026)
    ok, errors = 0, []
    for _ in range(200):
        params = random_params(rng)
        img = scan_print(tone, PPI, rng, params)
        try:
            res = measure_sheet(as_float(img), params.dpi, sheet.layout, detect_channel=img)
        except (LookupError, SamplingError):
            continue
        loc = res.location
        if loc.flipped or loc.reprojection_mm is None or loc.reprojection_mm >= 0.5:
            continue
        ok += 1
        errors.append(wedge_errors(res, params))
    assert ok >= 198
    err = np.abs(np.concatenate(errors))
    assert err.mean() < 0.005
    assert np.percentile(err, 99) < 0.01


def test_wedges_uniformity_and_references(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, rotate_deg=1.5, channels="rgb", grain=0.02, dust=10)
    img = scan_print(tone, PPI, np.random.default_rng(5), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout)
    a = [r for r in res.readings if r.wedge == "A"]
    b = [r for r in res.readings if r.wedge == "B"]
    assert len(a) == len(b) == 21
    assert [r.index for r in sorted(a, key=lambda r: r.index or 0)] == list(range(21))
    uni = [r for r in res.readings if r.kind == "uniformity"]
    assert len(uni) == UNIFORMITY_SEGMENTS
    assert np.ptp([r.m for r in uni]) < 0.01  # uniform lamp: flat profile
    assert np.all(np.diff([r.x_mm for r in sorted(uni, key=lambda r: r.index or 0)]) > 0)
    kinds = {r.kind: r for r in res.readings if r.kind.startswith("ref_")}
    assert set(kinds) == {"ref_dmax", "ref_ink", "ref_paper"}
    assert kinds["ref_paper"].m == pytest.approx(expected_red(1.0, params), abs=0.005)
    assert kinds["ref_dmax"].m == pytest.approx(expected_red(0.0, params), abs=0.005)
    assert not any("REF_PAPER" in w for w in res.warnings)
    assert np.abs(wedge_errors(res, params)).max() < 0.01


def test_uncovered_ref_paper_is_reported(sheet) -> None:  # type: ignore[no-untyped-def]
    y = contact_print(sheet.codes, PPI, response)  # the card was forgotten
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(y, PPI, np.random.default_rng(6), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout, detect_channel=img)
    paper = next(r for r in res.readings if r.kind == "ref_paper")
    assert paper.m == pytest.approx(expected_red(0.0, params), abs=0.01)
    assert any("non era coperto" in w for w in res.warnings)


def test_a_paper_margin_outside_the_film_replaces_ref_paper(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(6), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout, detect_channel=img, paper=MARGIN)
    papers = [r for r in res.readings if r.kind == "ref_paper"]
    assert len(papers) == 1
    assert papers[0].x_mm == pytest.approx(MARGIN.center[0])
    assert papers[0].m == pytest.approx(expected_red(1.0, params), abs=0.005)


def test_paper_margin_outside_the_scan_is_an_error(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(6), params)
    with pytest.raises(SamplingError, match="REF_PAPER"):
        measure_sheet(as_float(img), params.dpi, sheet.layout, paper=RectMM(20, -40, 170, 5))


def test_flipped_film_is_measured_in_the_right_place(sheet) -> None:  # type: ignore[no-untyped-def]
    y = contact_print(covered(sheet), PPI, response, film_flipped=True)
    params = ScanParams(dpi=200, rotate_deg=-2.0, channels="red")
    img = scan_print(y, PPI, np.random.default_rng(9), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout)
    assert res.location.flipped
    assert any("FILM_FLIPPED" in w for w in res.warnings)
    assert np.abs(wedge_errors(res, params)).max() < 0.01


def test_upside_down_scan(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, rotate180=True, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(10), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout)
    assert not res.location.flipped
    assert np.abs(wedge_errors(res, params)).max() < 0.01


def _centers_px(loc, sheet, order) -> np.ndarray:  # type: ignore[no-untyped-def]
    c = sheet.layout.marker_centers_mm()
    return loc.to_px(np.array([c[i] for i in order], dtype=np.float64))


def test_manual_corners_give_the_same_readings(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, rotate_deg=3.0, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(11), params)
    auto = measure_sheet(as_float(img), params.dpi, sheet.layout)
    clicks = _centers_px(auto.location, sheet, [0, 1, 2, 3]) + np.random.default_rng(1).normal(
        0, 1.0, (4, 2)
    )  # a click is off by about a pixel
    manual = measure_sheet(as_float(img), params.dpi, sheet.layout, corners=clicks)
    assert manual.location.method == "manual"
    assert manual.location.reprojection_mm is None
    assert abs(manual.location.scale_ratio - 1) < 0.01
    da = np.array([r.m for r in auto.readings if r.kind == "wedge"])
    dm = np.array([r.m for r in manual.readings if r.kind == "wedge"])
    assert np.abs(da - dm).max() < 0.003


def test_manual_corners_on_a_flipped_print(sheet) -> None:  # type: ignore[no-untyped-def]
    y = contact_print(sheet.codes, PPI, response, film_flipped=True)
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(y, PPI, np.random.default_rng(12), params)
    auto = measure_sheet(as_float(img), params.dpi, sheet.layout)
    # in a mirrored print the marker that looks top-left is the design's top-right one (ID 1)
    clicks = _centers_px(auto.location, sheet, [1, 0, 3, 2])
    manual = measure_sheet(as_float(img), params.dpi, sheet.layout, corners=clicks, flipped=True)
    assert np.abs(wedge_errors(manual, params)).max() < 0.01


def test_a_scratch_marks_the_patch_as_contaminated(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(13), params)
    loc = locate_sheet(img, params.dpi, sheet.layout)
    r = sheet.layout.patch("A10").rect
    pts = loc.to_px(np.array([[r.x_mm, r.y_mm + 4], [r.x_mm + r.w_mm, r.y_mm + r.h_mm - 4]]))
    scratched = img.copy()
    for k in range(-3, 4):  # a dark diagonal scratch across the ROI
        p0, p1 = np.add(pts.round().astype(int), [0, 4 * k])
        cv2.line(scratched, tuple(p0.tolist()), tuple(p1.tolist()), 2000, 2)
    res = measure_sheet(as_float(scratched), params.dpi, sheet.layout, detect_channel=scratched)
    dirty = [r.id for r in res.readings if "contaminated" in r.flags]
    assert dirty == ["A10"]
    assert any("A10" in w for w in res.warnings)


def test_partial_scan_names_the_missing_markers(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(14), params)
    top = np.ascontiguousarray(img[: img.shape[0] // 2])
    with pytest.raises(LookupError, match=r"\[2, 3\]"):
        measure_sheet(as_float(top), params.dpi, sheet.layout, detect_channel=top)


def test_wrong_declared_dpi_is_reported(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="red")
    img = scan_print(tone, PPI, np.random.default_rng(15), params)
    res = measure_sheet(as_float(img), 240, sheet.layout, detect_channel=img)
    assert res.location.scale_ratio == pytest.approx(200 / 240, rel=0.01)
    assert any("scala misurata" in w for w in res.warnings)


def test_luma_space_on_an_rgb_scan_is_monotone(sheet, tone) -> None:  # type: ignore[no-untyped-def]
    params = ScanParams(dpi=200, channels="rgb")
    img = scan_print(tone, PPI, np.random.default_rng(16), params)
    res = measure_sheet(as_float(img), params.dpi, sheet.layout, space="luma")
    a = [
        r.m for r in sorted((r for r in res.readings if r.wedge == "A"), key=lambda r: r.index or 0)
    ]
    assert np.all(np.diff(a) > -0.003)
    assert a[-1] - a[0] > 0.5
