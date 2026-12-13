"""`printlab measure` end to end: init → sheet → simulated lab scan → measure (step 6)."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.hashing import sha256_file
from printlab.io.images import read_tiff, write_tiff
from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.sim.chain import s_curve_with_blue_plateau
from printlab.sim.printing import contact_print, cover_with_card
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """An experiment with its sheet, and a scan of it delivered "by the lab" outside it."""
    root = tmp_path_factory.mktemp("exp")
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    assert run("sheet", "CAL-01", "--ppi", str(PPI), "--root", str(root)).exit_code == 0
    folder = root / "CAL-01" / "02_sheet_v0"
    tif = next(folder.glob("*_MIRRORED.tif"))
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    film = cover_with_card(read_tiff(tif), PPI, r.x_mm, r.y_mm, r.w_mm, r.h_mm)
    y = contact_print(film, PPI, s_curve_with_blue_plateau)
    img = scan_print(y, PPI, np.random.default_rng(1), ScanParams(dpi=DPI, rotate_deg=1.0))
    delivered = tmp_path_factory.mktemp("lab") / "CAL-01_scan.tif"
    write_tiff(delivered, img, DPI)
    return root, delivered


def test_measure_writes_measurements_overlay_and_manifest(lab: tuple[Path, Path]) -> None:
    root, scan = lab
    before = sha256_file(scan)
    res = run("measure", "CAL-01", str(scan), "--root", str(root))
    assert res.exit_code == 0, res.output
    assert "21 + 21 gradini" in res.output
    exp = root / "CAL-01"
    assert sha256_file(scan) == before  # the input is never touched
    copy = exp / "05_scan_v0" / scan.name
    assert sha256_file(copy) == before
    m = SheetMeasurements.from_json((exp / "06_profile_v0" / "measurements.json").read_bytes())
    assert m.space == "red"
    assert m.linearization == "none"
    assert m.scan.sha256 == before
    assert m.scan.dpi == DPI
    assert m.scan.dpi_source == "file"
    assert m.detection.method == "aruco"
    assert m.reference("ref_paper") is not None
    assert (exp / "06_profile_v0" / "overlay.png").stat().st_size > 1000
    man = ExperimentManifest.from_json((exp / "manifest.json").read_text())
    roles = {f.role: f for f in man.files}
    assert roles["scan"].sha256 == before
    assert {"measurements", "overlay"} <= set(roles)
    assert next(s for s in man.steps if s.number == "5").status == "done"
    assert next(s for s in man.steps if s.number == "6").status == "todo"

    again = run("measure", "CAL-01", str(scan), "--root", str(root))
    assert again.exit_code == 1
    assert "--force" in again.output
    forced = run("measure", "CAL-01", str(scan), "--force", "--root", str(root))
    assert forced.exit_code == 0, forced.output
    assert "REF_PAPER: m =" in forced.output  # the sheet's own covered zone...
    assert not any(
        "REF_PAPER" in line for line in forced.output.splitlines() if "Attenzione" in line
    )
    margin = run(
        "measure", "CAL-01", str(scan), "--paper", "20,-8,170,5", "--force", "--root", str(root)
    )
    assert margin.exit_code == 0, margin.output


def test_a_different_scan_with_the_same_name_is_refused(
    lab: tuple[Path, Path], tmp_path: Path
) -> None:
    root, scan = lab
    run("measure", "CAL-01", str(scan), "--force", "--root", str(root))
    other = tmp_path / scan.name
    write_tiff(other, np.zeros((50, 50), dtype=np.uint16), DPI)
    res = run("measure", "CAL-01", str(other), "--force", "--root", str(root))
    assert res.exit_code == 1
    assert "non si sovrascrivono" in res.output


def test_scan_without_resolution_needs_dpi(lab: tuple[Path, Path], tmp_path: Path) -> None:
    import tifffile

    root, scan = lab
    bare = tmp_path / "nodpi.tif"
    tifffile.imwrite(bare, read_tiff(scan), photometric="rgb")
    res = run("measure", "CAL-01", str(bare), "--force", "--root", str(root))
    assert res.exit_code == 1
    assert "--dpi" in res.output
    ok = run("measure", "CAL-01", str(bare), "--dpi", str(DPI), "--force", "--root", str(root))
    assert ok.exit_code == 0, ok.output


def test_options_are_validated(lab: tuple[Path, Path]) -> None:
    root, scan = lab
    bad = run("measure", "CAL-01", str(scan), "--corners", "1,2;3", "--root", str(root))
    assert bad.exit_code == 2
    assert run("measure", "CAL-01", str(scan), "--flipped", "--root", str(root)).exit_code == 2
    assert (
        run("measure", "CAL-01", str(scan), "--paper", "0,0,-1,5", "--root", str(root)).exit_code
        == 2
    )
    no = run("measure", "CAL-01", str(scan), "--space", "lstar", "--force", "--root", str(root))
    assert no.exit_code == 1
    assert "R4" in no.output
    yes = run(
        "measure",
        "CAL-01",
        str(scan),
        "--space",
        "lstar",
        "--provisional-space",
        "--force",
        "--root",
        str(root),
    )
    assert yes.exit_code == 0, yes.output


def test_unreadable_markers_suggest_manual_corners(lab: tuple[Path, Path], tmp_path: Path) -> None:
    root, _ = lab
    blank = tmp_path / "blank.tif"
    write_tiff(blank, np.full((400, 300, 3), 50000, dtype=np.uint16), DPI)
    res = run("measure", "CAL-01", str(blank), "--force", "--root", str(root))
    assert res.exit_code == 1
    assert "--corners" in res.output
