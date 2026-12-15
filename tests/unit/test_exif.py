"""EXIF facts and "is this a photo?" evidence (R-17, decisions 6-7)."""

import io
from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from printlab.io.exif import ExifInfo, photo_evidence, read_exif, sniff_format
from printlab.io.images import read_photo, write_tiff
from printlab.sim.striptest import camera_exif

PIXELS = np.full((16, 24, 3), 128, dtype=np.uint8)


def _jpeg(path: Path, exif: Image.Exif | None = None) -> Path:
    kwargs = {} if exif is None else {"exif": exif}
    Image.fromarray(PIXELS).save(path, format="JPEG", quality=85, **kwargs)
    return path


def test_phone_jpeg_tags(tmp_path: Path) -> None:
    info = read_exif(_jpeg(tmp_path / "a.jpg", camera_exif(hdr=True)))
    assert info.make == "Print Lab"
    assert info.exposure_time == pytest.approx(1 / 120)
    assert info.f_number == pytest.approx(1.8)
    assert info.iso == 64
    assert info.focal_length == pytest.approx(4.2)
    assert (info.custom_rendered, info.composite_image) == (2, 2)
    assert info.hdr
    assert info.camera_tags == [
        "ExposureTime",
        "FNumber",
        "FocalLength",
        "ISO",
        "CustomRendered=2",
        "CompositeImage=2",
    ]
    plain = read_exif(_jpeg(tmp_path / "b.jpg", camera_exif(hdr=False)))
    assert not plain.hdr
    assert plain.custom_rendered is None


def test_missing_or_broken_metadata_never_fails(tmp_path: Path) -> None:
    assert read_exif(_jpeg(tmp_path / "bare.jpg")) == ExifInfo()
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"\xff\xd8\xff\xe1\x00\x10Exif\x00\x00garbage")
    assert read_exif(broken) == ExifInfo()
    assert read_exif(tmp_path / "missing.jpg") == ExifInfo()
    text = tmp_path / "notes.txt"
    text.write_text("nessuna immagine")
    assert read_exif(text) == ExifInfo()
    assert sniff_format(text) is None


def test_scan_tiff_has_no_camera_tags(tmp_path: Path) -> None:
    path = tmp_path / "scan.tif"
    write_tiff(path, np.zeros((8, 8, 3), np.uint16), 600, software="EPSON Scan")
    assert sniff_format(path) == "TIFF"
    info = read_exif(path)
    assert info.camera_tags == []
    assert info.software == "EPSON Scan"
    assert photo_evidence(path) == []


def test_tiff_with_camera_tags_and_dng(tmp_path: Path) -> None:
    cam = tmp_path / "camera.tif"
    tifffile.imwrite(
        cam,
        np.zeros((8, 8, 3), np.uint8),
        photometric="rgb",
        extratags=[(33434, 5, 1, (1, 125), True), (37386, 5, 1, (42, 10), True)],
    )
    info = read_exif(cam)
    assert info.exposure_time == pytest.approx(1 / 125)
    assert info.focal_length == pytest.approx(4.2)
    assert "ExposureTime" in photo_evidence(cam)[0]
    dng = tmp_path / "raw.tif"
    tifffile.imwrite(
        dng, np.zeros((8, 8), np.uint16), extratags=[(50706, 1, 4, (1, 4, 0, 0), True)]
    )
    assert sniff_format(dng) == "DNG"
    assert photo_evidence(dng) == ["formato DNG"]


def test_formats_are_sniffed_from_the_content(tmp_path: Path) -> None:
    renamed = tmp_path / "scan.tif"
    renamed.write_bytes(_jpeg(tmp_path / "x.jpg").read_bytes())
    assert sniff_format(renamed) == "JPEG"
    assert photo_evidence(renamed) == ["formato JPEG"]
    heif = tmp_path / "IMG_0001.HEIC"
    heif.write_bytes(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic")
    assert sniff_format(heif) == "HEIF"
    png = tmp_path / "a.png"
    Image.fromarray(PIXELS).save(png)
    assert sniff_format(png) == "PNG"
    assert photo_evidence(png) == []


def test_mpo_is_sniffed_and_read_as_its_first_frame(tmp_path: Path) -> None:
    frames = [Image.fromarray(PIXELS), Image.fromarray(255 - PIXELS)]
    buf = io.BytesIO()
    frames[0].save(buf, format="MPO", save_all=True, append_images=frames[1:])
    path = tmp_path / "phone.jpg"
    path.write_bytes(buf.getvalue())
    assert sniff_format(path) == "MPO"
    photo = read_photo(path)
    assert photo.format == "JPEG"
    assert abs(int(photo.data[0, 0, 0]) - 128) <= 2
