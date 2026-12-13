"""io/images.py and io/hashing.py (R-09)."""

from pathlib import Path

import numpy as np
import pytest
import tifffile
from PIL import Image

from printlab.io.hashing import sha256_bytes, sha256_file
from printlab.io.images import read_photo_gray, read_scan, read_tiff, tiff_info, write_tiff

RAMP16 = (np.arange(64 * 128, dtype=np.uint32) * 8 % 65536).astype(np.uint16).reshape(64, 128)


def test_gray16_round_trip_with_resolution(tmp_path: Path) -> None:
    path = tmp_path / "g.tif"
    write_tiff(path, RAMP16, 360, description="prova", software="Print Lab test")
    assert np.array_equal(read_tiff(path), RAMP16)
    info = tiff_info(path)
    assert info.ppi == (360.0, 360.0)
    assert info.dtype == "uint16"
    assert info.photometric == "MINISBLACK"
    assert not info.has_icc
    assert info.description == "prova"
    assert info.software == "Print Lab test"


def test_pillow_reads_gray16_and_dpi(tmp_path: Path) -> None:
    path = tmp_path / "g.tif"
    write_tiff(path, RAMP16, 300)
    with Image.open(path) as im:
        assert im.mode == "I;16"
        assert im.info["dpi"] == pytest.approx((300.0, 300.0))
        assert np.array_equal(np.asarray(im), RAMP16)


def test_rgb16_and_8bit(tmp_path: Path) -> None:
    rgb = np.dstack([RAMP16] * 3)
    write_tiff(tmp_path / "c.tif", rgb, 360)
    assert tiff_info(tmp_path / "c.tif").photometric == "RGB"
    assert np.array_equal(read_tiff(tmp_path / "c.tif"), rgb)
    g8 = (RAMP16 >> 8).astype(np.uint8)
    write_tiff(tmp_path / "g8.tif", g8, 360)
    assert read_tiff(tmp_path / "g8.tif").dtype == np.uint8


@pytest.mark.parametrize("bad", [np.zeros((4, 4), np.float32), np.zeros((4, 4, 2), np.uint16)])
def test_write_rejects_unsupported(tmp_path: Path, bad: np.ndarray) -> None:
    with pytest.raises((TypeError, ValueError)):
        write_tiff(tmp_path / "x.tif", bad, 360)  # type: ignore[arg-type]


def test_read_photo_gray_formats(tmp_path: Path) -> None:
    rgb8 = np.zeros((10, 20, 3), np.uint8)
    rgb8[..., 1] = 255  # pure green
    Image.fromarray(rgb8).save(tmp_path / "p.png")
    g = read_photo_gray(tmp_path / "p.png")
    assert g.dtype == np.float32
    assert g.shape == (10, 20)
    assert np.allclose(g, 0.7152, atol=1e-6)
    tifffile.imwrite(tmp_path / "p.tif", np.dstack([RAMP16] * 3), photometric="rgb")
    g16 = read_photo_gray(tmp_path / "p.tif")
    assert np.allclose(g16, RAMP16 / 65535, atol=1e-6)  # 16 bit kept, not truncated


def test_read_photo_applies_exif_orientation(tmp_path: Path) -> None:
    img = Image.fromarray(np.zeros((10, 20), np.uint8))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° CW on display
    img.save(tmp_path / "r.jpg", exif=exif)
    assert read_photo_gray(tmp_path / "r.jpg").shape == (20, 10)


def test_hashing(tmp_path: Path) -> None:
    (tmp_path / "f").write_bytes(b"printlab")
    assert sha256_file(tmp_path / "f") == sha256_bytes(b"printlab")


def test_read_scan_keeps_16_bit_rgb_and_drops_alpha(tmp_path: Path) -> None:
    rgba = np.zeros((6, 5, 4), dtype=np.uint16)
    rgba[..., 0] = 40000
    rgba[0, 0, 0] = 40001  # a value that 8 bits could not keep
    path = tmp_path / "scan.tif"
    tifffile.imwrite(
        path, rgba, photometric="rgb", extrasamples=["unassalpha"], resolution=(600, 600)
    )
    sc = read_scan(path)
    assert sc.data.shape == (6, 5, 3)
    assert sc.bits == 16
    assert sc.channels == 3
    assert int(sc.red_or_gray()[0, 0]) == 40001
    assert sc.as_float32().dtype == np.float32
    assert sc.info.ppi == pytest.approx((600, 600))


def test_read_scan_gray_8_bit_and_refuses_jpeg(tmp_path: Path) -> None:
    path = tmp_path / "g.tif"
    write_tiff(path, np.full((4, 4), 200, dtype=np.uint8), 300)
    sc = read_scan(path)
    assert (sc.bits, sc.channels) == (8, 1)
    assert sc.as_float32()[0, 0] == pytest.approx(200 / 255)
    jpg = tmp_path / "scan.jpg"
    Image.fromarray(np.zeros((4, 4), dtype=np.uint8)).save(jpg)
    with pytest.raises(ValueError, match="TIFF"):
        read_scan(jpg)


def test_resolution_without_unit_is_no_resolution(tmp_path: Path) -> None:
    path = tmp_path / "nounit.tif"
    tifffile.imwrite(path, np.zeros((4, 4), dtype=np.uint16))  # tags 1/1, unit "none"
    assert tiff_info(path).ppi is None
