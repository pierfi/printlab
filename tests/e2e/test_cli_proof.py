"""`printlab proof` end to end: the colour table read back from a simulated RGB scan matches the
simulator's inks, and a red-only scan is refused (MATH §11, R-12)."""

import json
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.core.color import SRGB_TO_XYZ_D50, srgb_to_linear, xyz_to_lab
from printlab.io.images import read_tiff, write_tiff
from printlab.model.layout import SheetLayout
from printlab.sim.chain import smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import Inks, ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


def _experiment(root: Path, lab: Path, channels: str) -> None:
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
    params = ScanParams(dpi=DPI, channels=channels)  # type: ignore[arg-type]
    scan = lab / "scan.tif"
    write_tiff(scan, scan_print(y, PPI, np.random.default_rng(2), params), DPI)
    assert run("measure", "CAL-01", str(scan), "--root", str(root)).exit_code == 0
    assert run("fit", "CAL-01", "--root", str(root)).exit_code == 0


@pytest.fixture(scope="module")
def rgb_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("exp")
    _experiment(root, tmp_path_factory.mktemp("lab"), "rgb")
    return root


@pytest.fixture(scope="module")
def photo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("photos") / "narciso.tif"
    assert run("sample-photo", str(path), "--width", "200", "--height", "260").exit_code == 0
    return path


def _ink_lab(rgb: tuple[float, float, float]) -> np.ndarray:
    """What the simulated scanner writes for a linear reflectance, read back as sRGB."""
    encoded = np.asarray(rgb) ** (1 / ScanParams().gamma)
    return xyz_to_lab(SRGB_TO_XYZ_D50 @ srgb_to_linear(encoded))


def test_proof_writes_preview_and_colour_table(rgb_root: Path, photo: Path, tmp_path: Path) -> None:
    res = run("proof", str(photo), "--profile", "cal-01-v0", "--root", str(rgb_root),
              "--out", str(tmp_path))  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "non colorimetrica" in res.output
    assert "assumo sRGB" in res.output
    folder = tmp_path / "narciso_cal-01-v0"
    record = json.loads((folder / "narciso_cal-01-v0_anteprima.json").read_text())
    assert record["sheet"] == "06_profile_v0"
    assert len(record["limits"]) >= 5
    lab = np.array(record["color_table"]["lab_d50"])
    assert record["color_table"]["p_written"][0] == 0
    # the paper step is the simulator's paper colour, within the scanner noise
    assert np.linalg.norm(lab[-1] - _ink_lab(Inks().paper)) < 1.5
    # full blue: darker and bluer than the paper
    assert lab[0, 0] < lab[-1, 0] - 20
    assert lab[0, 2] < -15
    assert (folder / "narciso_cal-01-v0_anteprima.png").is_file()


def test_proof_needs_a_colour_scan(tmp_path_factory: pytest.TempPathFactory, photo: Path) -> None:
    root = tmp_path_factory.mktemp("exp-red")
    _experiment(root, tmp_path_factory.mktemp("lab-red"), "red")
    res = run("proof", str(photo), "--profile", "cal-01-v0", "--root", str(root),
              "--out", str(tmp_path_factory.mktemp("out")))  # fmt: skip
    assert res.exit_code == 1
    assert "scala di grigi" in res.output


def test_proof_refuses_to_overwrite(rgb_root: Path, photo: Path, tmp_path: Path) -> None:
    args = ("proof", str(photo), "--profile", "cal-01-v0", "--root", str(rgb_root),
            "--out", str(tmp_path))  # fmt: skip
    assert run(*args).exit_code == 0
    again = run(*args)
    assert again.exit_code == 1
    assert "--force" in again.output


def test_proof_with_a_relative_profile_path(
    rgb_root: Path, photo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(rgb_root / "CAL-01" / "06_profile_v0")
    res = run("proof", str(photo), "--profile", "profile.json", "--out", str(tmp_path))
    assert res.exit_code == 0, res.output


def test_a_paper_profile_takes_the_colours_of_its_paper_test(rgb_root: Path) -> None:
    from printlab.profiles import load_profile
    from printlab.proof.run import ProofError, measurements_for

    exp = rgb_root / "CAL-01"
    paper = exp / "10_paper_canson"
    paper.mkdir()
    (paper / "profile.json").write_bytes((exp / "06_profile_v0" / "profile.json").read_bytes())
    loaded = load_profile(paper / "profile.json")
    assert measurements_for(loaded, exp, None) == paper / "measurements.json"
    with pytest.raises(ProofError, match="carta nuova"):
        measurements_for(loaded, exp, "v0")
