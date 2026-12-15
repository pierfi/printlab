"""``measure`` refuses phone photos (R-17, decision 7): a profile never comes from a photo."""

from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image
from typer.testing import CliRunner

from printlab.cli import app
from printlab.experiment import BASETIME_FOLDER, ExperimentError, refuse_photo
from printlab.io.images import write_tiff
from printlab.sim.striptest import camera_exif

pytestmark = pytest.mark.e2e

runner = CliRunner()


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("exp")
    assert runner.invoke(app, ["init", "CAL-01", "--root", str(root)]).exit_code == 0
    res = runner.invoke(app, ["sheet", "CAL-01", "--ppi", "150", "--root", str(root)])
    assert res.exit_code == 0, res.output
    return root


def _jpeg(path: Path, exif: Image.Exif | None) -> Path:
    img = Image.fromarray(np.full((40, 60, 3), 200, np.uint8))
    img.save(path, format="JPEG", **({} if exif is None else {"exif": exif}))
    return path


@pytest.mark.parametrize("exif", [True, False])
def test_measure_refuses_a_jpeg(root: Path, tmp_path: Path, exif: bool) -> None:
    photo = _jpeg(tmp_path / "strisce.jpg", camera_exif(hdr=False) if exif else None)
    res = runner.invoke(app, ["measure", "CAL-01", str(photo), "--root", str(root)])
    assert res.exit_code == 1
    assert "INPUT_IS_PHOTO" in res.output
    assert "scansione del laboratorio" in res.output
    assert not (root / "CAL-01" / "05_scan_v0").exists()  # nothing copied


def test_measure_refuses_a_renamed_jpeg_and_a_camera_tiff(tmp_path: Path) -> None:
    renamed = tmp_path / "scan.tif"
    renamed.write_bytes(_jpeg(tmp_path / "x.jpg", None).read_bytes())
    with pytest.raises(ExperimentError, match=r"INPUT_IS_PHOTO.*formato JPEG"):
        refuse_photo(renamed)
    cam = tmp_path / "developed.tif"
    tifffile.imwrite(
        cam, np.zeros((8, 8, 3), np.uint16), photometric="rgb",
        extratags=[(33437, 5, 1, (18, 10), True)],
    )  # fmt: skip
    with pytest.raises(ExperimentError, match=r"FNumber.*--camera-scan"):
        refuse_photo(cam)
    # the lab digitizes with a reproduction camera: accepted on request, with a warning
    warnings = refuse_photo(cam, camera_scan=True)
    assert len(warnings) == 1
    assert "fotocamera" in warnings[0]
    with pytest.raises(ExperimentError, match="formato JPEG"):
        refuse_photo(renamed, camera_scan=True)  # never a camera format


def test_measure_refuses_basetime_outputs(tmp_path: Path) -> None:
    folder = tmp_path / BASETIME_FOLDER
    folder.mkdir()
    tif = folder / "strisce.tif"
    write_tiff(tif, np.zeros((8, 8, 3), np.uint16), 300)
    with pytest.raises(ExperimentError, match=BASETIME_FOLDER):
        refuse_photo(tif)


def test_lab_scans_pass_the_guard(tmp_path: Path) -> None:
    scan = tmp_path / "CAL-01_scan.tif"
    write_tiff(scan, np.zeros((8, 8, 3), np.uint16), 600, software="Print Lab sim")
    refuse_photo(scan)  # no exception
