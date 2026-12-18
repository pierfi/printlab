"""`printlab export` end to end: a profile fitted on the virtual lab → files for other programs,
LEGGIMI.txt and a manifest that matches them (MATH §10)."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.export.acv import natural_spline, read_acv
from printlab.export.cube import parse_cube
from printlab.export.gimp import read_value_samples
from printlab.io.hashing import sha256_file
from printlab.io.images import read_tiff, write_tiff
from printlab.model.export import ExportManifest
from printlab.model.layout import SheetLayout
from printlab.model.profile import Profile
from printlab.sim.chain import smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An experiment with a fitted draft profile ``cal-01-v0``."""
    root = tmp_path_factory.mktemp("exp")
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    assert run("sheet", "CAL-01", "--ppi", str(PPI), "--root", str(root)).exit_code == 0
    folder = root / "CAL-01" / "02_sheet_v0"
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(folder.glob("*_MIRRORED.tif"))),
        PPI,
        smooth_s_curve,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    scan = tmp_path_factory.mktemp("lab") / "scan.tif"
    write_tiff(scan, scan_print(y, PPI, np.random.default_rng(2), ScanParams(dpi=DPI)), DPI)
    assert run("measure", "CAL-01", str(scan), "--root", str(root)).exit_code == 0
    assert run("fit", "CAL-01", "--root", str(root)).exit_code == 0
    return root


def _profile(root: Path) -> Profile:
    return Profile.from_json((root / "CAL-01" / "06_profile_v0" / "profile.json").read_bytes())


def test_export_all_formats(root: Path, tmp_path: Path) -> None:
    res = run("export", "cal-01-v0", "--out", str(tmp_path), "--root", str(root))
    assert res.exit_code == 0, res.output
    assert "prima di invertire" in res.output.lower() or "inverti" in res.output
    assert "bozza" in res.output or "draft" in res.output  # not verified yet
    folder = tmp_path / "cal-01-v0"
    manifest = ExportManifest.from_json((folder / "cal-01-v0.export.json").read_bytes())
    prof = _profile(root)
    lut = prof.correction()
    assert manifest.curve_sha256 == prof.curve_sha256()
    assert manifest.convention == "positive_before_inversion"
    assert manifest.chain == prof.chain
    assert {f.format for f in manifest.files} == {
        "acv", "cube-1d", "cube-3d", "gimp-3", "gimp-2.10", "csv-lut", "csv-readings"
    }  # fmt: skip
    for f in manifest.files:
        assert sha256_file(folder / f.name) == f.sha256
    by = {f.format: f for f in manifest.files}

    for fmt in ("acv", "cube-1d", "cube-3d", "gimp-3", "gimp-2.10"):
        assert by[fmt].print_error is not None
        assert by[fmt].print_error < 0.05, fmt
    assert by["cube-1d"].print_error < 1e-3
    master = read_acv((folder / by["acv"].name).read_bytes())[0]
    err = np.max(np.abs(natural_spline(master) - 255 * lut(np.arange(256) / 255)))
    assert err == pytest.approx(by["acv"].error)
    assert len(master) <= 14

    one = parse_cube((folder / by["cube-1d"].name).read_text(encoding="ascii"))
    assert (one.kind, one.size) == ("1D", 4096)
    assert np.allclose(one.neutral(), lut(np.linspace(0, 1, 4096)), atol=5e-7)
    three = parse_cube((folder / by["cube-3d"].name).read_text(encoding="ascii"))
    assert (three.kind, three.size) == ("3D", 65)
    assert np.allclose(three.neutral(), lut(np.linspace(0, 1, 65)), atol=5e-7)

    samples = read_value_samples((folder / by["gimp-3"].name).read_text(encoding="ascii"))
    assert np.allclose(samples, lut(np.linspace(0, 1, 256)), atol=5e-7)
    readings = (folder / by["csv-readings"].name).read_text().splitlines()
    assert len(readings) == 1 + len(prof.data)

    readme = (folder / "LEGGIMI.txt").read_text(encoding="utf-8")
    assert "POSITIVO" in readme
    assert "VALE SOLO PER QUESTA CATENA" in readme
    assert "inverti" in readme


def test_export_one_format_and_force(root: Path, tmp_path: Path) -> None:
    args = ("export", "cal-01-v0", "--format", "acv", "--out", str(tmp_path), "--root", str(root))
    assert run(*args).exit_code == 0
    names = {p.name for p in (tmp_path / "cal-01-v0").iterdir()}
    assert names == {"cal-01-v0.acv", "LEGGIMI.txt", "cal-01-v0.export.json"}
    again = run(*args)
    assert again.exit_code == 1
    assert "--force" in again.output
    assert run(*args, "--force").exit_code == 0


def test_force_with_fewer_formats_removes_the_old_files(root: Path, tmp_path: Path) -> None:
    base = ("export", "cal-01-v0", "--out", str(tmp_path), "--root", str(root))
    assert run(*base).exit_code == 0
    assert run(*base, "--format", "csv", "--force").exit_code == 0
    folder = tmp_path / "cal-01-v0"
    manifest = ExportManifest.from_json((folder / "cal-01-v0.export.json").read_bytes())
    listed = {f.name for f in manifest.files}
    assert listed == {"cal-01-v0_curva.csv", "cal-01-v0_letture.csv"}
    assert {p.name for p in folder.iterdir()} == listed | {"LEGGIMI.txt", "cal-01-v0.export.json"}


def test_export_unknown_profile(root: Path, tmp_path: Path) -> None:
    res = run("export", "nessuno", "--out", str(tmp_path), "--root", str(root))
    assert res.exit_code == 1
    assert "nessun profilo" in res.output
