"""printlab sheet / labcard (steps 2a, 2b, 5) on a temporary experiment folder."""

from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.hashing import sha256_file
from printlab.io.images import tiff_info
from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout

runner = CliRunner()


@pytest.fixture
def exp(tmp_path: Path) -> Path:
    result = runner.invoke(app, ["init", "CAL-01", "--root", str(tmp_path)])
    assert result.exit_code == 0
    manifest = tmp_path / "CAL-01" / "manifest.json"
    man = ExperimentManifest.from_json(manifest.read_text())
    man.chain.file_format.ppi = 100  # small files keep the test fast
    manifest.write_text(man.to_json())
    return tmp_path


def run(*args: str) -> object:
    return runner.invoke(app, list(args))


def test_sheet_writes_files_and_updates_manifest(exp: Path) -> None:
    result = runner.invoke(app, ["sheet", "CAL-01", "--date", "2026-12-13", "--root", str(exp)])
    assert result.exit_code == 0, result.output
    out = exp / "CAL-01" / "02_sheet_v0"
    tif = out / "CAL-01_sheet_v0_100ppi_MIRRORED.tif"
    info = tiff_info(tif)
    assert info.ppi == (100.0, 100.0)
    assert not info.has_icc
    with Image.open(tif) as im:
        assert im.info["dpi"] == pytest.approx((100.0, 100.0))
    layout = SheetLayout.from_json((out / "CAL-01_sheet_v0.layout.json").read_text())
    assert layout.tiff_sha256 == sha256_file(tif)
    assert layout.created.isoformat() == "2026-12-13"
    man = ExperimentManifest.from_json((exp / "CAL-01" / "manifest.json").read_text())
    files = {f.path: f for f in man.files}
    assert files["02_sheet_v0/CAL-01_sheet_v0_100ppi_MIRRORED.tif"].sha256 == layout.tiff_sha256
    assert "02_sheet_v0/labcard_print.pdf" in files
    assert next(s for s in man.steps if s.number == "2a").status == "done"
    md = (out / "labcard_print.md").read_text()
    assert "NON specchiare" in md
    assert layout.tiff_sha256 in md
    assert (out / "labcard_print.pdf").read_bytes().startswith(b"%PDF")
    assert "provvisori" in result.output


def test_sheet_refuses_to_overwrite_without_force(exp: Path) -> None:
    args = ["sheet", "CAL-01", "--date", "2026-12-13", "--root", str(exp)]
    assert runner.invoke(app, args).exit_code == 0
    again = runner.invoke(app, args)
    assert again.exit_code == 1
    assert "--force" in again.output
    forced = runner.invoke(app, [*args, "--force", "--bits", "8"])
    assert forced.exit_code == 0, forced.output
    man = ExperimentManifest.from_json((exp / "CAL-01" / "manifest.json").read_text())
    tifs = [f for f in man.files if f.path.endswith(".tif")]
    assert len(tifs) == 1  # record replaced, not duplicated


def test_sheet_is_reproducible(exp: Path, tmp_path: Path) -> None:
    args = ["sheet", "CAL-01", "--date", "2026-12-13", "--root", str(exp)]
    runner.invoke(app, args)
    tif = exp / "CAL-01" / "02_sheet_v0" / "CAL-01_sheet_v0_100ppi_MIRRORED.tif"
    first = sha256_file(tif)
    runner.invoke(app, [*args, "--force"])
    assert sha256_file(tif) == first


def test_labcard_scan(exp: Path) -> None:
    runner.invoke(app, ["sheet", "CAL-01", "--date", "2026-12-13", "--root", str(exp)])
    result = runner.invoke(app, ["labcard", "CAL-01", "--kind", "scan", "--root", str(exp)])
    assert result.exit_code == 0, result.output
    md = (exp / "CAL-01" / "02_sheet_v0" / "labcard_scan.md").read_text()
    assert "16 bit per canale" in md
    assert "600 dpi" in md


def test_labcard_needs_a_sheet(exp: Path) -> None:
    result = runner.invoke(app, ["labcard", "CAL-01", "--kind", "print", "--root", str(exp)])
    assert result.exit_code == 1
    assert "printlab sheet" in result.output


def test_sheet_unknown_experiment(tmp_path: Path) -> None:
    result = runner.invoke(app, ["sheet", "NOPE", "--root", str(tmp_path)])
    assert result.exit_code == 1


def test_the_v0_sheet_format_becomes_the_chain_format(exp: Path) -> None:
    """Profiles and negatives take the format from the chain: it must be the one the
    calibration sheet was printed at."""
    path = exp / "CAL-01" / "manifest.json"
    args = ["sheet", "CAL-01", "--ppi", "80", "--bits", "8", "--root", str(exp)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    man = ExperimentManifest.from_json(path.read_text())
    assert (man.chain.file_format.ppi, man.chain.file_format.bits) == (80, 8)
    assert any("100 ppi 16 bit gray → 80 ppi 8 bit gray" in n for n in man.notes)


def test_a_sheet_in_the_chain_format_adds_no_note(exp: Path) -> None:
    result = runner.invoke(app, ["sheet", "CAL-01", "--root", str(exp)])
    assert result.exit_code == 0, result.output
    man = ExperimentManifest.from_json((exp / "CAL-01" / "manifest.json").read_text())
    assert man.chain.file_format.ppi == 100
    assert not any("formato della catena" in n for n in man.notes)
