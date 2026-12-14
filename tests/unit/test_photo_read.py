"""io/images.read_photo (R-16): formats, 16 bit kept, orientation, size limits, broken files."""

import io
import struct
import zlib
from pathlib import Path

import cv2
import numpy as np
import pytest
import tifffile
from PIL import Image, ImageOps

from printlab.io.images import ImageReadError, orient, read_photo

ASYM = np.arange(3 * 5, dtype=np.uint8).reshape(3, 5) * 10  # no symmetry at all


@pytest.mark.parametrize("code", range(1, 9))
def test_orientation_matches_pillow_exif_transpose(tmp_path: Path, code: int) -> None:
    img = Image.fromarray(ASYM)
    exif = Image.Exif()
    exif[0x0112] = code
    path = tmp_path / f"o{code}.png"
    img.save(path, exif=exif)
    with Image.open(path) as im:
        expected = np.asarray(ImageOps.exif_transpose(im))
    assert np.array_equal(orient(ASYM, code), expected)
    photo = read_photo(path)
    assert np.array_equal(photo.data, expected)
    assert photo.orientation == code
    assert photo.stored_size == (5, 3)


def test_tiff_orientation_tag_is_applied(tmp_path: Path) -> None:
    path = tmp_path / "o.tif"
    tifffile.imwrite(path, ASYM, extratags=[(274, "H", 1, 6, True)])
    photo = read_photo(path)
    assert photo.size == (3, 5)
    assert np.array_equal(photo.data, np.rot90(ASYM, k=-1))


def test_jpeg_orientation(tmp_path: Path) -> None:
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.fromarray(np.zeros((10, 20), np.uint8)).save(tmp_path / "r.jpg", exif=exif)
    assert read_photo(tmp_path / "r.jpg").size == (10, 20)


def test_16_bit_is_kept_for_tiff_and_png(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    rgb16 = rng.integers(0, 65536, size=(12, 9, 3), dtype=np.uint16)
    tifffile.imwrite(tmp_path / "c.tif", rgb16, photometric="rgb")
    cv2.imwrite(str(tmp_path / "c.png"), rgb16[:, :, ::-1])  # Pillow would truncate this PNG
    gray16 = rgb16[:, :, 0]
    cv2.imwrite(str(tmp_path / "g.png"), gray16)
    for name, expected in (("c.tif", rgb16), ("c.png", rgb16), ("g.png", gray16)):
        photo = read_photo(tmp_path / name)
        assert photo.bits == 16, name
        assert np.array_equal(photo.data, expected), name


def test_alpha_palette_and_planar(tmp_path: Path) -> None:
    rgba = np.zeros((4, 6, 4), np.uint8)
    rgba[..., 0] = 200
    Image.fromarray(rgba, "RGBA").save(tmp_path / "a.png")
    assert read_photo(tmp_path / "a.png").data.shape == (4, 6, 3)
    Image.fromarray(rgba[..., :3]).convert("P").save(tmp_path / "p.png")
    assert read_photo(tmp_path / "p.png").data.shape == (4, 6, 3)
    planar = np.zeros((3, 4, 6), np.uint16)
    planar[0] = 1000
    tifffile.imwrite(tmp_path / "s.tif", planar, photometric="rgb", planarconfig="separate")
    photo = read_photo(tmp_path / "s.tif")
    assert photo.data.shape == (4, 6, 3)
    assert int(photo.data[0, 0, 0]) == 1000


def test_miniswhite_tiff_is_inverted(tmp_path: Path) -> None:
    tifffile.imwrite(tmp_path / "w.tif", np.full((2, 2), 10, np.uint8), photometric="miniswhite")
    assert int(read_photo(tmp_path / "w.tif").data[0, 0]) == 245


def test_icc_and_ppi_are_returned_not_applied(tmp_path: Path) -> None:
    icc = b"fake profile bytes"
    tifffile.imwrite(
        tmp_path / "i.tif",
        np.zeros((2, 2, 3), np.uint16),
        photometric="rgb",
        iccprofile=icc,
        resolution=(300, 300),
        resolutionunit="INCH",
    )
    photo = read_photo(tmp_path / "i.tif")
    assert photo.icc == icc
    assert photo.ppi == pytest.approx((300, 300))


def _png_header_only(width: int, height: int) -> bytes:
    """A tiny PNG whose header claims a huge 1-bit image (a "decompression bomb")."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    row = b"\0" * (1 + (width + 7) // 8)
    idat = zlib.compress(row * 16, 9)  # far fewer rows than declared: never decoded anyway
    ihdr = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_decompression_bomb_png_is_refused_before_decoding(tmp_path: Path) -> None:
    path = tmp_path / "bomb.png"
    path.write_bytes(_png_header_only(30000, 30000))
    assert path.stat().st_size < 10_000
    with pytest.raises(ImageReadError, match="troppo grande"):
        read_photo(path)
    old = Image.MAX_IMAGE_PIXELS
    with pytest.raises(ImageReadError, match="troppo grande"):
        read_photo(path, max_pixels=1_000)
    assert old == Image.MAX_IMAGE_PIXELS  # Pillow's global limit is restored


def test_compressed_tiff_bomb_is_refused_on_the_header(tmp_path: Path) -> None:
    path = tmp_path / "bomb.tif"
    tile = np.zeros((256, 256), np.uint8)
    tifffile.imwrite(
        path,
        (tile for _ in range(40 * 40)),
        shape=(10240, 10240),
        dtype=np.uint8,
        tile=(256, 256),
        compression="zlib",
    )
    with pytest.raises(ImageReadError, match="troppo grande"):
        read_photo(path, max_pixels=50_000_000)


def test_limit_is_configurable(tmp_path: Path) -> None:
    Image.fromarray(np.zeros((100, 100), np.uint8)).save(tmp_path / "x.png")
    assert read_photo(tmp_path / "x.png", max_pixels=10_000).size == (100, 100)
    with pytest.raises(ImageReadError, match="limite"):
        read_photo(tmp_path / "x.png", max_pixels=9_999)


def _jpeg() -> bytes:
    buf = io.BytesIO()
    rng = np.random.default_rng(1)
    Image.fromarray(rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("name", "content", "match"),
    [
        ("t.jpg", _jpeg()[:800], "troncato"),
        ("g.jpg", b"not an image at all", "non riconosciuto"),
        ("g.png", b"\x89PNG\r\n\x1a\ngarbage", "danneggiato|non riconosciuto"),
        ("g.tif", b"II*\x00garbage" * 3, "TIFF"),
        ("x.png", _jpeg(), "JPEG"),  # wrong extension
        ("x.webp", b"", "formato non supportato"),
        ("x.cr2", b"", "RAW"),
    ],
)
def test_broken_files_give_clear_messages(
    tmp_path: Path, name: str, content: bytes, match: str
) -> None:
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(ImageReadError, match=match):
        read_photo(path)


def test_cmyk_and_float_are_refused(tmp_path: Path) -> None:
    Image.new("CMYK", (4, 4)).save(tmp_path / "c.jpg")
    with pytest.raises(ImageReadError, match="CMYK"):
        read_photo(tmp_path / "c.jpg")
    tifffile.imwrite(tmp_path / "f.tif", np.zeros((4, 4), np.float32))
    with pytest.raises(ImageReadError, match="float32"):
        read_photo(tmp_path / "f.tif")
    tifffile.imwrite(tmp_path / "k.tif", np.zeros((4, 4, 4), np.uint8), photometric="separated")
    with pytest.raises(ImageReadError, match="SEPARATED"):
        read_photo(tmp_path / "k.tif")


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ImageReadError, match="non trovata"):
        read_photo(tmp_path / "nope.jpg")


def test_input_file_is_never_modified(tmp_path: Path) -> None:
    path = tmp_path / "x.png"
    Image.fromarray(ASYM).save(path)
    before = path.read_bytes()
    read_photo(path)
    assert path.read_bytes() == before
