"""`printlab compare`: two simulated chains in the same charts; nothing written in the
experiments."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.images import read_tiff, write_tiff
from printlab.model.layout import SheetLayout
from printlab.sim.chain import s_curve_with_blue_plateau, smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = pytest.mark.e2e

runner = CliRunner()
PPI, DPI = 150, 200


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


def _measured(root: Path, exp: str, response, lab: Path) -> None:  # type: ignore[no-untyped-def]
    assert run("init", exp, "--root", str(root)).exit_code == 0
    assert run("sheet", exp, "--ppi", str(PPI), "--root", str(root)).exit_code == 0
    folder = root / exp / "02_sheet_v0"
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(folder.glob("*_MIRRORED.tif"))),
        PPI,
        response,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    scan = lab / f"{exp}.tif"
    write_tiff(scan, scan_print(y, PPI, np.random.default_rng(5), ScanParams(dpi=DPI)), DPI)
    assert run("measure", exp, str(scan), "--root", str(root)).exit_code == 0


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("exp")
    lab = tmp_path_factory.mktemp("lab")
    _measured(root, "CAL-01", smooth_s_curve, lab)
    _measured(root, "CAL-02", s_curve_with_blue_plateau, lab)
    return root


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_compare_two_chains(root: Path, tmp_path: Path) -> None:
    before = _snapshot(root)
    out = tmp_path / "c.html"
    res = run("compare", "CAL-01", "CAL-02:v0", "--out", str(out), "--root", str(root))
    assert res.exit_code == 0, res.output
    assert "CAL-01 v0: errore medio" in res.output
    html = out.read_text(encoding="utf-8")
    assert html.count("<svg") == 3
    assert "CAL-02 v0" in html
    assert _snapshot(root) == before  # read only


def test_compare_accepts_a_measurements_path(root: Path, tmp_path: Path) -> None:
    path = root / "CAL-02" / "06_profile_v0" / "measurements.json"
    out = tmp_path / "c.html"
    res = run("compare", "CAL-01", str(path), "--out", str(out), "--root", str(root))
    assert res.exit_code == 0, res.output


@pytest.mark.parametrize(
    ("sheets", "message"),
    [
        (["CAL-01"], "da 2 a 6"),
        (["CAL-01", "CAL-01:v0"], "già nel confronto"),
        (["CAL-01", "CAL-09"], "non trovato"),
        (["CAL-01", "CAL-02:v3"], "non è misurato"),
    ],
)
def test_compare_errors(root: Path, tmp_path: Path, sheets: list[str], message: str) -> None:
    res = run("compare", *sheets, "--out", str(tmp_path / "c.html"), "--root", str(root))
    assert res.exit_code == 1
    assert message in res.output


def test_compare_does_not_overwrite(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "c.html"
    out.write_text("x")
    res = run("compare", "CAL-01", "CAL-02", "--out", str(out), "--root", str(root))
    assert res.exit_code == 1
    assert out.read_text() == "x"


def test_compare_with_another_target(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "nuova" / "c.html"  # the folder is created
    res = run("compare", "CAL-01", "CAL-02", "--target", "gamma", "--gamma", "0.8",
              "--out", str(out), "--root", str(root))  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "gamma" in out.read_text(encoding="utf-8")


def test_compare_refuses_a_file_that_is_not_measurements(root: Path, tmp_path: Path) -> None:
    wrong = tmp_path / "profile.json"
    wrong.write_text('{"schema": "printlab.profile/1"}')
    res = run("compare", "CAL-01", str(wrong), "--out", str(tmp_path / "c.html"),
              "--root", str(root))  # fmt: skip
    assert res.exit_code == 1
    assert "non è un file di misure valido" in res.output
