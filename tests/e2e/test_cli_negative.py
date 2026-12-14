"""Step 7a and `printlab negative` end to end: init → sheet with photo → simulated print and scan
→ measure → fit → sheet --profile (v1) → negative of a photo with the profile."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.hashing import sha256_file
from printlab.io.images import read_tiff, tiff_info, write_tiff
from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout
from printlab.model.negative import NegativeManifest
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
def calibrated(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """An experiment with a fitted draft profile ``cal-01-v0``, and the photo used."""
    root = tmp_path_factory.mktemp("exp")
    photo = tmp_path_factory.mktemp("photos") / "narciso.tif"
    assert run("sample-photo", str(photo), "--width", "300", "--height", "400").exit_code == 0
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    res = run("sheet", "CAL-01", "--ppi", str(PPI), "--photo", str(photo), "--root", str(root))
    assert res.exit_code == 0, res.output
    folder = root / "CAL-01" / "02_sheet_v0"
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(folder.glob("*_MIRRORED.tif"))),
        PPI,
        smooth_s_curve,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    img = scan_print(y, PPI, np.random.default_rng(2), ScanParams(dpi=DPI))
    scan = tmp_path_factory.mktemp("lab") / "scan.tif"
    write_tiff(scan, img, DPI)
    assert run("measure", "CAL-01", str(scan), "--root", str(root)).exit_code == 0
    assert run("fit", "CAL-01", "--root", str(root)).exit_code == 0
    return root, photo


def test_v0_keeps_a_copy_of_the_photo(calibrated: tuple[Path, Path]) -> None:
    root, photo = calibrated
    exp = root / "CAL-01"
    copy = exp / "02_sheet_v0" / "photo" / photo.name
    assert sha256_file(copy) == sha256_file(photo)
    manifest = ExperimentManifest.from_json((exp / "manifest.json").read_bytes())
    rec = next(f for f in manifest.files if f.role == "photo")
    assert (rec.path, rec.step) == ("02_sheet_v0/photo/narciso.tif", "2a")


def test_sheet_v1_applies_the_profile_and_reuses_the_photo(calibrated: tuple[Path, Path]) -> None:
    root, _ = calibrated
    res = run("sheet", "CAL-01", "--profile", "cal-01-v0", "--root", str(root))
    assert res.exit_code == 0, res.output
    assert "cal-01-v0 (draft)" in res.output
    exp = root / "CAL-01"
    out = exp / "07_sheet_v1"
    v1 = SheetLayout.from_json((out / "CAL-01_sheet_v1.layout.json").read_bytes())
    v0 = SheetLayout.from_json((exp / "02_sheet_v0" / "CAL-01_sheet_v0.layout.json").read_bytes())
    assert v1.profile_id == "cal-01-v0"
    assert v1.page == v0.page  # same format as v0 without repeating the options
    lut = Profile.from_json((exp / "06_profile_v0" / "profile.json").read_bytes()).correction()
    for patch in v1.wedge_patches("A"):
        assert patch.p_written == pytest.approx(float(lut(patch.p)))
    assert v1.patch("REF_DMAX").p_written == 0.0  # references never receive the curve
    assert v1.patch("PHOTO").rect == v0.patch("PHOTO").rect
    tiff = out / "CAL-01_sheet_v1_150ppi_MIRRORED.tif"
    assert tiff_info(tiff).ppi == pytest.approx((PPI, PPI))
    assert (out / "labcard_print.md").is_file()
    manifest = ExperimentManifest.from_json((exp / "manifest.json").read_bytes())
    assert next(s for s in manifest.steps if s.number == "7a").status == "done"
    assert {f.step for f in manifest.files if f.role == "labcard-print"} == {"2b", "7b"}
    assert any("cal-01-v0" in n and "draft" in n for n in manifest.notes)
    again = run("sheet", "CAL-01", "--profile", "cal-01-v0", "--root", str(root))
    assert again.exit_code == 1
    assert "--force" in again.output


def test_sheet_with_unknown_profile(calibrated: tuple[Path, Path]) -> None:
    root, _ = calibrated
    res = run("sheet", "CAL-01", "--profile", "nope-v9", "--root", str(root))
    assert res.exit_code == 1
    assert "nessun profilo con id 'nope-v9'" in res.output


def test_negative_with_profile(calibrated: tuple[Path, Path], tmp_path: Path) -> None:
    root, photo = calibrated
    before = sha256_file(photo)
    args = ["negative", str(photo), "--size-cm", "6", "8", "--out", str(tmp_path)]
    res = run(*args, "--profile", "cal-01-v0", "--ppi", "200", "--date", "2026-12-14",
              "--root", str(root))  # fmt: skip
    assert res.exit_code == 0, res.output
    assert "Attenzione: Il profilo cal-01-v0 è 'draft'" in res.output
    tiff = tmp_path / "narciso_cal-01-v0_60x80mm_200ppi_MIRRORED.tif"
    info = tiff_info(tiff)
    assert info.ppi == pytest.approx((200, 200))
    assert info.dtype == "uint16"
    assert not info.has_icc
    m = NegativeManifest.from_json((tmp_path / "narciso_cal-01-v0_60x80mm_200ppi.negative.json")
                                   .read_bytes())  # fmt: skip
    assert m.source.sha256 == before
    assert m.source.bits == 16
    assert m.tiff_sha256 == sha256_file(tiff)
    assert m.profile is not None
    assert m.profile.id == "cal-01-v0"
    assert m.profile.sha256 == sha256_file(root / "CAL-01" / "06_profile_v0" / "profile.json")
    assert m.geometry.image_px == (round(60 / 25.4 * 200), round(80 / 25.4 * 200))
    assert info.shape == (m.geometry.canvas_px[1], m.geometry.canvas_px[0])
    assert m.mono.color_model == "srgb-assumed"
    assert len(m.control_strip) == 11
    assert sha256_file(photo) == before  # the photo is only read
    again = run(*args, "--profile", "cal-01-v0", "--ppi", "200", "--root", str(root))
    assert again.exit_code == 1
    assert "--force" in again.output
    forced = run(*args, "--profile", "cal-01-v0", "--ppi", "200", "--force", "--root", str(root))
    assert forced.exit_code == 0


def test_negative_by_profile_path_and_crop(calibrated: tuple[Path, Path], tmp_path: Path) -> None:
    root, photo = calibrated
    profile = root / "CAL-01" / "06_profile_v0" / "profile.json"
    res = run("negative", str(photo), "--size-cm", "5", "5", "--crop", "--profile",
              str(profile), "--ppi", "150", "--bits", "8", "--out", str(tmp_path))  # fmt: skip
    assert res.exit_code == 0, res.output
    m = NegativeManifest.from_json(next(tmp_path.glob("*.negative.json")).read_bytes())
    assert m.geometry.fit == "fill"
    assert m.geometry.image_px == (round(50 / 25.4 * 150), round(50 / 25.4 * 150))
    assert m.file.bits == 8
    assert m.file.dither == "ordered-8x8"
    assert any("8 bit" in w for w in m.warnings)


def test_negative_needs_a_choice_about_the_curve(tmp_path: Path) -> None:
    res = run("negative", "x.jpg", "--size-cm", "5", "5", "--out", str(tmp_path))
    assert res.exit_code == 2
    assert "--profile oppure --no-curve" in res.output


@pytest.mark.parametrize(
    ("content", "extra", "match"),
    [
        (b"not an image", [], "non riconosciuto"),
        (None, ["--max-pixels", "100"], "troppo grande"),
    ],
)
def test_bad_photos_are_refused_clearly(
    tmp_path: Path, content: bytes | None, extra: list[str], match: str
) -> None:
    photo = tmp_path / "foto.png"
    if content is None:
        made = run("sample-photo", str(tmp_path / "s.tif"), "--width", "64", "--height", "64")
        assert made.exit_code == 0
        photo = tmp_path / "s.tif"
    else:
        photo.write_bytes(content)
    res = run("negative", str(photo), "--size-cm", "5", "5", "--no-curve",
              "--out", str(tmp_path / "out"), *extra)  # fmt: skip
    assert res.exit_code == 1
    assert match in res.output
    assert not (tmp_path / "out").exists()


def test_no_curve_negative_is_labelled(tmp_path: Path) -> None:
    photo = tmp_path / "s.tif"
    assert run("sample-photo", str(photo), "--width", "64", "--height", "80").exit_code == 0
    res = run("negative", str(photo), "--size-cm", "4", "5", "--no-curve", "--out", str(tmp_path))
    assert res.exit_code == 0, res.output
    assert "Nessuna curva applicata" in res.output
    assert (tmp_path / "s_nocurve_40x50mm_360ppi_MIRRORED.tif").is_file()
