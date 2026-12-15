"""Base time on the virtual lab (R-07, R-17): every diagnosis has a scenario that provokes it
and one that avoids it; the clean photo gives the right base time, whatever the print model.

Each photo goes through a file, as in the real flow: JPEG bytes (or a 16-bit TIFF) written,
read back with the guarded reader, EXIF read from the file.
"""

from pathlib import Path

import numpy as np
import pytest

from printlab.calibrate.basetime import BasetimeResult, analyze_strips
from printlab.io.exif import read_exif
from printlab.io.images import read_photo, write_tiff
from printlab.sim.striptest import SCENARIOS, SimPhoto, simulate_photo

pytestmark = pytest.mark.e2e

SEED = 7


def run(name: str, tmp_path: Path) -> tuple[BasetimeResult, SimPhoto]:
    sc = SCENARIOS[name]
    ph = simulate_photo(sc, np.random.default_rng(SEED))
    path = tmp_path / f"{name}{ph.suffix}"
    if ph.jpeg is not None:
        path.write_bytes(ph.jpeg)
    else:
        write_tiff(path, ph.pixels, 300)
    photo = read_photo(path)
    exif = read_exif(path)
    x, y, w, h = ph.crop
    t = sc.test
    result = analyze_strips(
        photo.as_float32()[y : y + h, x : x + w],
        ph.times_s,
        paper=t.paper,
        direction=t.direction,
        paper_edge=t.paper_edge,
        bits=photo.bits,
        custom_rendered=exif.custom_rendered,
        composite_image=exif.composite_image,
        hours_since_wash=t.hours_since_wash,
        peroxide=t.peroxide,
    )
    return result, ph


def codes(r: BasetimeResult) -> dict[str, str]:
    return {d.code: d.severity for d in r.diagnostics}


ALL_WARNINGS = {
    "PHOTO_HDR",
    "PHOTO_GEOMETRY",
    "PHOTO_SMALL_ROI",
    "PHOTO_CLIPPED",
    "PHOTO_EXPOSURE",
    "PHOTO_UNEVEN",
    "PHOTO_NOISY",
    "PHOTO_GLARE",
    "PHOTO_NONMONOTONIC",
    "BASETIME_NOT_REACHED",
    "BASETIME_ALL_SATURATED",
    "BASETIME_TOO_EARLY",
}


@pytest.mark.parametrize("name", ["clean", "clean-edge", "vertical", "tiff16", "jitter"])
def test_clean_photos_give_the_right_base_time_without_warnings(name: str, tmp_path: Path) -> None:
    r, ph = run(name, tmp_path)
    assert r.t_base_s == ph.expected_tbase_s == 600.0
    assert not set(codes(r)) & ALL_WARNINGS
    assert ("PHOTO_8BIT" in codes(r)) == (ph.jpeg is not None)
    assert ("PHOTO_SINGLE_PAPER" in codes(r)) == (SCENARIOS[name].test.paper_edge is None)


def test_base_time_does_not_depend_on_the_print_model(tmp_path: Path) -> None:
    """R-07 (ii): exponential and long-tail logarithmic saturation give the same t_base."""
    exp_, _ = run("clean", tmp_path)
    log_, ph = run("long-tail", tmp_path)
    assert log_.t_base_s == exp_.t_base_s == ph.expected_tbase_s
    assert not set(codes(log_)) & ALL_WARNINGS


PROVOKED = [
    ("too-short", "BASETIME_NOT_REACHED", "warning"),
    ("too-long", "BASETIME_ALL_SATURATED", "warning"),
    ("uneven", "PHOTO_UNEVEN", "warning"),
    ("strong-ltm", "PHOTO_UNEVEN", "error"),
    ("clipped", "PHOTO_CLIPPED", "error"),
    ("glare", "PHOTO_CLIPPED", "warning"),
    ("dark", "PHOTO_EXPOSURE", "warning"),
    ("clipped", "PHOTO_EXPOSURE", "warning"),
    ("hdr-exif", "PHOTO_HDR", "warning"),
    ("early-photo", "PHOTO_NONMONOTONIC", "warning"),
    ("early-photo", "BASETIME_TOO_EARLY", "warning"),
    ("glare", "PHOTO_GLARE", "warning"),
    ("noisy", "PHOTO_NOISY", "warning"),
    ("small", "PHOTO_SMALL_ROI", "warning"),
    ("geometry", "PHOTO_GEOMETRY", "warning"),
    ("uneven-no-edge", "PHOTO_SINGLE_PAPER", "info"),
]


@pytest.mark.parametrize(("name", "code", "severity"), PROVOKED)
def test_each_diagnosis_is_provoked(name: str, code: str, severity: str, tmp_path: Path) -> None:
    r, _ = run(name, tmp_path)
    assert codes(r).get(code) == severity, codes(r)


@pytest.mark.parametrize(
    ("name", "absent"),
    [
        ("early-peroxide", {"PHOTO_NONMONOTONIC", "BASETIME_TOO_EARLY"}),
        ("clean-edge", {"PHOTO_UNEVEN", "PHOTO_SINGLE_PAPER"}),
        ("jitter", {"PHOTO_GEOMETRY"}),
        ("uneven-no-edge", {"PHOTO_UNEVEN"}),
        ("clean", {"PHOTO_HDR", "PHOTO_CLIPPED", "PHOTO_GLARE", "PHOTO_NOISY"}),
    ],
)
def test_and_avoided(name: str, absent: set[str], tmp_path: Path) -> None:
    r, _ = run(name, tmp_path)
    assert not set(codes(r)) & absent


def test_shape_warnings_point_the_right_way(tmp_path: Path) -> None:
    short, _ = run("too-short", tmp_path)
    assert "Allunga" in next(d.message_it for d in short.diagnostics if d.code.endswith("REACHED"))
    long_, _ = run("too-long", tmp_path)
    assert long_.t_base_s == min(s.time_s or 0 for s in long_.strips)
    assert "Accorcia" in next(d.message_it for d in long_.diagnostics if "SATURATED" in d.code)


def test_early_photo_shows_the_drop_and_the_criterion_still_uses_d_max(tmp_path: Path) -> None:
    r, ph = run("early-photo", tmp_path)
    d = [s.d for s in r.strips]
    assert d[-1] < max(d) - r.delta  # the longest strips are not yet back
    assert r.t_base_s == ph.expected_tbase_s
    later, _ = run("early-peroxide", tmp_path)
    assert later.t_base_s == 600.0


def test_uneven_light_is_compensated_by_the_local_paper(tmp_path: Path) -> None:
    r, ph = run("uneven", tmp_path)
    assert r.t_base_s == ph.expected_tbase_s
    assert r.uneven is not None
    assert 0.03 < r.uneven < 0.08


def test_strong_local_tone_mapping_shifts_the_base_time_without_a_covered_edge(
    tmp_path: Path,
) -> None:
    """Documented limit (R-17, H2): local tone mapping compresses the large-scale contrast; the
    darkest strips come out lighter and the plateau looks reached earlier. Without a covered
    edge nothing in the photo shows it; with the edge the paper references disagree."""
    blind, ph = run("strong-ltm-no-edge", tmp_path)
    assert blind.t_base_s < ph.expected_tbase_s
    assert "PHOTO_UNEVEN" not in codes(blind)
    seen, ph_edge = run("strong-ltm", tmp_path)
    assert codes(seen)["PHOTO_UNEVEN"] == "error"
    assert seen.t_base_s == ph_edge.expected_tbase_s
