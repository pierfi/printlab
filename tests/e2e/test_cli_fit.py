"""`printlab fit` end to end: init → sheet → simulated print and scan → measure → fit."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.images import read_tiff, write_tiff
from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout
from printlab.model.profile import Profile, ProfileStatus
from printlab.sim.chain import s_curve_with_blue_plateau
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


@pytest.fixture(scope="module")
def measured(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("exp")
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    assert run("sheet", "CAL-01", "--ppi", str(PPI), "--root", str(root)).exit_code == 0
    folder = root / "CAL-01" / "02_sheet_v0"
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(folder.glob("*_MIRRORED.tif"))),
        PPI,
        s_curve_with_blue_plateau,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    img = scan_print(y, PPI, np.random.default_rng(1), ScanParams(dpi=DPI, rotate_deg=0.7))
    scan = tmp_path_factory.mktemp("lab") / "scan.tif"
    write_tiff(scan, img, DPI)
    assert run("measure", "CAL-01", str(scan), "--root", str(root)).exit_code == 0
    return root


def test_fit_before_measure_is_explained(tmp_path: Path) -> None:
    assert run("init", "CAL-02", "--root", str(tmp_path)).exit_code == 0
    res = run("fit", "CAL-02", "--root", str(tmp_path))
    assert res.exit_code == 1
    assert "printlab measure" in res.output


def test_fit_writes_profile_report_and_manifest(measured: Path) -> None:
    res = run("fit", "CAL-01", "--root", str(measured))
    assert res.exit_code == 0, res.output
    assert "PLATEAU_BLUE" in res.output
    exp = measured / "CAL-01"
    out = exp / "06_profile_v0"
    profile = Profile.from_json((out / "profile.json").read_bytes())
    assert profile.id == "cal-01-v0"
    assert profile.status == ProfileStatus.DRAFT
    assert profile.wedge.dual
    assert len(profile.data) == 2 * profile.wedge.n
    assert [d.code for d in profile.diagnostics] == ["PLATEAU_BLUE"]
    html = (out / "report.html").read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert "Plateau verso il blu" in html
    assert html.count("<svg") == 4
    for remote in ('src="http', 'href="http', "<script", "<link"):  # self-contained, offline
        assert remote not in html
    manifest = ExperimentManifest.from_json((exp / "manifest.json").read_bytes())
    roles = {f.role for f in manifest.files}
    assert {"profile", "report"} <= roles
    assert next(s for s in manifest.steps if s.number == "6").status == "done"

    again = run("fit", "CAL-01", "--root", str(measured))
    assert again.exit_code == 1
    assert "--force" in again.output


def test_fit_with_gamma_target(measured: Path) -> None:
    res = run(
        "fit", "CAL-01", "--target", "gamma", "--gamma", "0.8", "--force", "--root", str(measured)
    )
    assert res.exit_code == 0, res.output
    profile = Profile.from_json((measured / "CAL-01/06_profile_v0/profile.json").read_bytes())
    assert profile.target.params == {"gamma": 0.8}
    bad = run(
        "fit",
        "CAL-01",
        "--target",
        "range",
        "--y-lo",
        "0.9",
        "--y-hi",
        "0.1",
        "--force",
        "--root",
        str(measured),
    )
    assert bad.exit_code == 1
    assert "Obiettivo non valido" in bad.output


def test_report_is_deterministic(measured: Path) -> None:
    out = measured / "CAL-01/06_profile_v0/report.html"
    run("fit", "CAL-01", "--force", "--root", str(measured))
    first = out.read_text(encoding="utf-8")
    run("fit", "CAL-01", "--force", "--root", str(measured))
    second = out.read_text(encoding="utf-8")

    def stable(text: str) -> list[str]:
        return [line for line in text.splitlines() if "creato il" not in line]

    assert stable(first) == stable(second)
