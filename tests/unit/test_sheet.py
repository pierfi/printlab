"""Calibration sheet (M2): geometry, values in the file, mirroring, curve only on tonal areas."""

from datetime import date
from itertools import combinations

import numpy as np
import pytest

from printlab.core.target import TargetSpec
from printlab.core.tonal import Lut, fit_response, invert
from printlab.core.units import to_uint16
from printlab.model.layout import Rect, SheetLayout
from printlab.targets.sheet import SheetSpec, build_sheet, design_layout, render_positive

DAY = date(2026, 12, 13)


def spec(**kw: object) -> SheetSpec:
    base: dict[str, object] = {"experiment_id": "CAL-T", "created": DAY, "tool_version": "0.1.0"}
    base.update(kw)
    return SheetSpec(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def sheet150():  # type: ignore[no-untyped-def]
    return build_sheet(spec(ppi=150))


def file_center(codes: np.ndarray, layout: SheetLayout, rect: Rect, half: int = 2) -> np.ndarray:
    """File pixels around the centre of a positive-frame rectangle (the file is mirrored)."""
    ppi = layout.page.ppi
    cx = round((rect.x_mm + rect.w_mm / 2) / 25.4 * ppi)
    cy = round((rect.y_mm + rect.h_mm / 2) / 25.4 * ppi)
    fx = codes.shape[1] - 1 - cx
    return codes[cy - half : cy + half + 1, fx - half : fx + half + 1]


@pytest.mark.parametrize(("ppi", "shape"), [(360, (4209, 2976)), (300, (3508, 2480))])
def test_a4_pixel_size(ppi: int, shape: tuple[int, int]) -> None:
    s = build_sheet(spec(ppi=ppi))
    assert s.codes.shape == shape
    assert s.codes.dtype == np.uint16


def test_wedge_and_reference_values_in_file_match_layout(sheet150) -> None:  # type: ignore[no-untyped-def]
    lay = sheet150.layout
    measured = [p for p in lay.patches if p.p is not None]
    assert len(measured) == 2 * 21 + 5  # wedges, UNIFORMITY, DMAX, INK, PAPER, BLANK_FILM
    for patch in measured:
        if patch.kind == "blank_film":  # its centre holds a cell separator: check a cell corner
            r = patch.rect
            corner = Rect(x_mm=r.x_mm + 2, y_mm=r.y_mm + 2, w_mm=4, h_mm=4)
            assert np.all(file_center(sheet150.codes, lay, corner) == 65535)
            continue
        expected = to_uint16(np.array(1.0 - patch.p_written))
        assert np.all(file_center(sheet150.codes, lay, patch.rect) == expected), patch.id


def test_wedge_codes_are_exact_8bit_and_multiples_of_257(sheet150) -> None:  # type: ignore[no-untyped-def]
    for patch in sheet150.layout.wedge_patches("A"):
        assert (patch.p * 255) == pytest.approx(round(patch.p * 255), abs=1e-12)
        assert np.all(file_center(sheet150.codes, sheet150.layout, patch.rect) % 257 == 0)


def test_dual_wedge_runs_in_opposite_directions_and_is_centred(sheet150) -> None:  # type: ignore[no-untyped-def]
    lay = sheet150.layout
    a, b = lay.wedge_patches("A"), lay.wedge_patches("B")
    assert [p.index for p in a] == list(range(21))
    xa = [p.rect.x_mm for p in a]
    xb = [p.rect.x_mm for p in b]
    assert xa == sorted(xa)
    assert xb == sorted(xb, reverse=True)
    centre = lay.page.width_mm / 2
    left, right = a[0].rect.x_mm, a[-1].rect.x_mm + a[-1].rect.w_mm
    assert (left + right) / 2 == pytest.approx(centre)  # symmetric (R-14)


def test_file_is_the_inverted_mirrored_positive() -> None:
    sp = spec(ppi=100)
    layout = design_layout(sp)
    canvas = render_positive(sp, layout)
    codes = build_sheet(sp).codes
    assert np.array_equal(codes, to_uint16(1.0 - canvas.p[:, ::-1].astype(np.float64)))


def test_non_tonal_pixels_outside_patches_are_pure_black_or_white() -> None:
    sp = spec(ppi=100)
    layout = design_layout(sp)
    c = render_positive(sp, layout)
    outside = ~c.tonal.copy()
    for patch in layout.patches:
        y0, y1, x0, x1 = c.box(patch.rect)
        outside[y0:y1, x0:x1] = False
    values = np.unique(c.p[outside])
    assert set(values.tolist()) <= {0.0, 1.0}


def test_patches_do_not_overlap_each_other_or_marker_zones(sheet150) -> None:  # type: ignore[no-untyped-def]
    lay = sheet150.layout

    def overlap(r: Rect, s: Rect) -> bool:
        return (
            r.x_mm < s.x_mm + s.w_mm
            and s.x_mm < r.x_mm + r.w_mm
            and r.y_mm < s.y_mm + s.h_mm
            and s.y_mm < r.y_mm + r.h_mm
        )

    for p, q in combinations(lay.patches, 2):
        assert not overlap(p.rect, q.rect), (p.id, q.id)
    for m in lay.markers:
        zone = m.side_mm / 2 + 5
        mz = Rect(x_mm=m.cx_mm - zone, y_mm=m.cy_mm - zone, w_mm=2 * zone, h_mm=2 * zone)
        assert not any(overlap(p.rect, mz) for p in lay.patches), m.id


def test_deterministic_output() -> None:
    a, b = build_sheet(spec(ppi=100)), build_sheet(spec(ppi=100))
    assert a.layout == b.layout
    assert np.array_equal(a.codes, b.codes)


def test_design_hash_depends_on_parameters() -> None:
    h1 = design_layout(spec(ppi=100)).design_sha256
    h2 = design_layout(spec(ppi=150)).design_sha256
    assert h1 is not None
    assert h1 != h2


def test_curve_applies_only_to_tonal_areas() -> None:
    lut = invert(fit_response([0, 1], [0, 1]), TargetSpec("gamma", {"gamma": 2.0}))  # type: ignore[arg-type]
    plain = build_sheet(spec(ppi=100))
    curved = build_sheet(spec(ppi=100, profile_id="cyanotype-test"), lut=lut)
    lay = curved.layout
    assert lay.profile_id == "cyanotype-test"
    for patch in lay.patches:
        if patch.p is None or patch.kind == "blank_film":
            continue
        if patch.tonal:
            assert patch.p_written == pytest.approx(float(lut(patch.p)))
        else:
            assert patch.p_written == patch.p
        expected = to_uint16(np.array(1.0 - patch.p_written))
        assert np.all(file_center(curved.codes, lay, patch.rect) == expected), patch.id
    # markers are identical with and without the curve
    m = lay.markers[0]
    box = Rect(x_mm=m.cx_mm - 10, y_mm=m.cy_mm - 10, w_mm=20, h_mm=20)
    assert np.array_equal(
        file_center(curved.codes, lay, box, 30), file_center(plain.codes, plain.layout, box, 30)
    )


def test_curve_and_profile_go_together() -> None:
    with pytest.raises(ValueError, match="profile_id"):
        build_sheet(spec(ppi=100), lut=Lut.identity())


def test_8bit_dithered_file_keeps_wedge_patches_exact() -> None:
    s = build_sheet(spec(ppi=100, bits=8))
    assert s.codes.dtype == np.uint8
    assert s.layout.file.dither == "ordered-8x8"
    for patch in s.layout.wedge_patches("B"):
        block = file_center(s.codes, s.layout, patch.rect, 3)
        assert np.all(block == round(255 * (1 - patch.p)))


def test_rgb_mode_repeats_the_gray_channel() -> None:
    s = build_sheet(spec(ppi=100, mode="rgb"))
    assert s.codes.shape[2] == 3
    assert np.array_equal(s.codes[:, :, 0], s.codes[:, :, 2])


def test_photo_area_keeps_aspect_and_is_tonal() -> None:
    photo = np.tile(np.linspace(0, 1, 300, dtype=np.float32), (200, 1))  # 3:2
    sp = spec(ppi=100)
    s = build_sheet(sp, photo=photo)
    rect = s.layout.patch("PHOTO").rect
    assert rect.w_mm / rect.h_mm == pytest.approx(1.5, rel=1e-6)
    c = render_positive(sp, s.layout, photo)
    y0, y1, x0, x1 = c.box(rect)
    assert c.tonal[y0:y1, x0:x1].all()


@pytest.mark.parametrize(
    ("kw", "match"), [({"steps": 256}, "gradini"), ({"page": "a3"}, "formato")]
)
def test_invalid_specs(kw: dict[str, object], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        build_sheet(spec(**kw))
