"""Steps 7a-9b end to end on the virtual lab: corrected sheet, verification scan, measure v1."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import ArrayLike, NDArray
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.images import read_tiff, write_tiff
from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.sim.chain import smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200
Response = Callable[[ArrayLike], NDArray[np.float64]]


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


def print_and_scan(
    sheet_folder: Path, out: Path, seed: int, response: Response = smooth_s_curve
) -> Path:
    """What the user and the lab do with a sheet: contact print (REF_PAPER covered), scan."""
    layout = SheetLayout.from_json(next(sheet_folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(sheet_folder.glob("*_MIRRORED.tif"))),
        PPI,
        response,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    img = scan_print(y, PPI, np.random.default_rng(seed), ScanParams(dpi=DPI, rotate_deg=0.5))
    write_tiff(out, img, DPI)
    return out


@pytest.fixture(scope="module")
def iterated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("exp")
    lab = tmp_path_factory.mktemp("lab")
    exp = root / "CAL-01"
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    assert run("sheet", "CAL-01", "--ppi", str(PPI), "--root", str(root)).exit_code == 0
    scan0 = print_and_scan(exp / "02_sheet_v0", lab / "scan_v0.tif", 1)
    assert run("measure", "CAL-01", str(scan0), "--root", str(root)).exit_code == 0
    assert run("fit", "CAL-01", "--root", str(root)).exit_code == 0
    res = run("sheet", "CAL-01", "--profile", "cal-01-v0", "--root", str(root))
    assert res.exit_code == 0, res.output
    return root


def test_corrected_sheet_goes_to_07_sheet_v1(iterated: Path) -> None:
    folder = iterated / "CAL-01" / "07_sheet_v1"
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    assert layout.profile_id == "cal-01-v0"
    assert [m.id for m in layout.markers] == [4, 5, 6, 7]  # its own markers (ADR-002)


def test_sheet_version_without_profile_is_refused(iterated: Path) -> None:
    res = run("sheet", "CAL-01", "--sheet", "v2", "--force", "--root", str(iterated))
    assert res.exit_code == 2
    assert "--sheet vale solo con --profile" in res.output


def test_profile_and_sheet_version_must_agree(iterated: Path) -> None:
    res = run("sheet", "CAL-01", "--profile", "cal-01-v0", "--sheet", "v2", "--root", str(iterated))
    assert res.exit_code == 1
    assert "si stampa sul foglio v1, non su v2" in res.output


def test_measure_asks_which_print_once_corrected_sheets_exist(
    iterated: Path, tmp_path: Path
) -> None:
    res = run("measure", "CAL-01", str(tmp_path / "x.tif"), "--root", str(iterated))
    assert res.exit_code == 1
    assert "--sheet v0, --sheet v1" in res.output


def test_a_scan_of_the_other_print_is_recognized(iterated: Path, tmp_path: Path) -> None:
    exp = iterated / "CAL-01"
    scan1 = print_and_scan(exp / "07_sheet_v1", tmp_path / "scan_v1_bis.tif", 3)
    res = run("measure", "CAL-01", str(scan1), "--sheet", "v0", "--force", "--root", str(iterated))
    assert res.exit_code == 1
    assert "marker del foglio v1" in res.output
    assert not (exp / "05_scan_v0" / "scan_v1_bis.tif").exists()  # not imported


def test_measure_of_the_verification_scan(iterated: Path, tmp_path: Path) -> None:
    exp = iterated / "CAL-01"
    scan1 = print_and_scan(exp / "07_sheet_v1", tmp_path / "scan_v1.tif", 2)
    res = run("measure", "CAL-01", str(scan1), "--sheet", "v1", "--root", str(iterated))
    assert res.exit_code == 0, res.output
    assert (exp / "09_scan_v1" / "scan_v1.tif").is_file()
    meas = SheetMeasurements.from_json((exp / "09_measure_v1" / "measurements.json").read_bytes())
    v0 = SheetMeasurements.from_json((exp / "06_profile_v0" / "measurements.json").read_bytes())
    assert [r.p for r in meas.wedge("A")] == [r.p for r in v0.wedge("A")]  # design values
    manifest = ExperimentManifest.from_json((exp / "manifest.json").read_bytes())
    assert next(s for s in manifest.steps if s.number == "9a").status == "done"
    assert any(f.role == "scan" and f.step == "9a" for f in manifest.files)


def test_measure_of_a_sheet_that_does_not_exist(iterated: Path, tmp_path: Path) -> None:
    res = run(
        "measure", "CAL-01", str(tmp_path / "x.tif"), "--sheet", "v2", "--root", str(iterated)
    )
    assert res.exit_code == 1
    assert "nessun foglio v2" in res.output


def test_fit_refuses_a_corrected_measurement(iterated: Path) -> None:
    from printlab.experiment import ExperimentError, fit_profile

    with pytest.raises(ExperimentError, match="refine"):
        fit_profile(iterated / "CAL-01", version="v1")
