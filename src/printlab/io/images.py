"""Image files: 16-bit TIFF for the lab (R-09) and guarded reading of input photos (R-16).

Writing uses tifffile: no compression, no embedded ICC, resolution tags in inches.
Reading of RGB 16-bit TIFF must go through tifffile: Pillow silently truncates it to 8 bit (R-09).
"""

import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Final

import cv2
import numpy as np
import tifffile
from numpy.typing import NDArray
from PIL import Image, UnidentifiedImageError

MAX_INPUT_PIXELS: Final = 250_000_000
"""Default limit of an input image (R-16): a 100 Mpx 16-bit RGB photo is far below it."""


class ImageReadError(ValueError):
    """An input image that cannot be used; the message, in Italian, says why."""


def _check_size(path: Path, height: int, width: int, max_pixels: int) -> None:
    if height <= 0 or width <= 0:
        raise ImageReadError(f"{path.name}: immagine vuota ({width} × {height} px)")
    if height * width > max_pixels:
        raise ImageReadError(
            f"{path.name}: immagine troppo grande ({width} × {height} px = "
            f"{height * width / 1e6:.0f} Mpx, limite {max_pixels / 1e6:.0f} Mpx). "
            "Riducila, oppure alza il limite con --max-pixels o $PRINTLAB_MAX_PIXELS."
        )


@dataclass(frozen=True)
class TiffInfo:
    shape: tuple[int, ...]
    dtype: str
    photometric: str
    ppi: tuple[float, float] | None
    has_icc: bool
    description: str | None
    software: str | None


def write_tiff(
    path: Path,
    data: NDArray[np.uint16] | NDArray[np.uint8],
    ppi: float,
    *,
    description: str | None = None,
    software: str | None = None,
) -> None:
    """Write a gray (H, W) or RGB (H, W, 3) TIFF with resolution tags, uncompressed, no ICC."""
    if data.dtype not in (np.uint8, np.uint16):
        raise TypeError(f"TIFF data must be uint8 or uint16, got {data.dtype}")
    if data.ndim == 2:
        photometric = "minisblack"
    elif data.ndim == 3 and data.shape[2] == 3:
        photometric = "rgb"
    else:
        raise ValueError(f"unsupported image shape {data.shape}")
    tifffile.imwrite(
        path,
        data,
        photometric=photometric,
        resolution=(ppi, ppi),
        resolutionunit="INCH",
        compression=None,
        metadata=None,
        description=description,
        software=software,
    )


def tiff_info(path: Path) -> TiffInfo:
    with tifffile.TiffFile(path) as tif:
        page = tif.pages.first
        tags = page.tags
        ppi: tuple[float, float] | None = None
        if "XResolution" in tags and "YResolution" in tags:
            unit = int(tags["ResolutionUnit"].value) if "ResolutionUnit" in tags else 2
            if unit in (2, 3):  # 1 = no absolute unit: the file has no physical resolution
                factor = 2.54 if unit == 3 else 1.0  # 3 = centimetre
                xr, yr = tags["XResolution"].value, tags["YResolution"].value
                ppi = (xr[0] / xr[1] * factor, yr[0] / yr[1] * factor)
        return TiffInfo(
            shape=tuple(page.shape),
            dtype=str(page.dtype),
            photometric=str(getattr(page.photometric, "name", page.photometric)),
            ppi=ppi,
            has_icc="InterColorProfile" in tags,
            description=page.description or None,
            software=str(tags["Software"].value) if "Software" in tags else None,
        )


def scan_ppi(path: Path) -> tuple[float, float] | None:
    """The resolution a TIFF declares, read from its tags only; unreadable files raise
    :class:`ImageReadError` with a message in Italian."""
    try:
        return tiff_info(path).ppi
    except (tifffile.TiffFileError, OSError, ValueError, IndexError) as exc:
        raise ImageReadError(f"{path.name}: TIFF illeggibile o danneggiato ({exc})") from exc


def read_tiff(path: Path, max_pixels: int = MAX_INPUT_PIXELS) -> NDArray[np.generic]:
    """Read the first page of a TIFF as stored (dtype preserved). The size is checked on the
    header, before any pixel is decoded (R-16: compressed "decompression bombs")."""
    try:
        with tifffile.TiffFile(path) as tif:
            page = tif.pages.first
            _check_size(path, page.shape[0], page.shape[1], max_pixels)
            return np.asarray(page.asarray())
    except (tifffile.TiffFileError, ValueError, OSError, IndexError) as exc:
        if isinstance(exc, ImageReadError):
            raise
        raise ImageReadError(f"{path.name}: TIFF illeggibile o danneggiato ({exc})") from exc


PHOTO_SUFFIXES: Final = {
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
}
ORIENTATION_TAG: Final = 274
"""TIFF and EXIF tag of the orientation (codes 1-8)."""


def orient[T: np.generic](data: NDArray[T], code: int) -> NDArray[T]:
    """Apply an EXIF/TIFF orientation code: the result is the image as it must be displayed."""
    ops = {
        1: lambda a: a,
        2: lambda a: a[:, ::-1],
        3: lambda a: a[::-1, ::-1],
        4: lambda a: a[::-1, :],
        5: lambda a: a.swapaxes(0, 1),
        6: lambda a: np.rot90(a, k=-1),
        7: lambda a: a[::-1, ::-1].swapaxes(0, 1),
        8: lambda a: np.rot90(a, k=1),
    }
    if code not in ops:
        code = 1  # unknown values are ignored, as viewers do
    return np.ascontiguousarray(ops[code](data))


@dataclass(frozen=True)
class Photo:
    """An input photo as stored, orientation applied, alpha dropped, never converted.

    ``data`` is ``(H, W)`` grey or ``(H, W, 3)`` RGB, uint8 or uint16 (R-16).
    """

    data: NDArray[np.uint8] | NDArray[np.uint16]
    format: str
    orientation: int
    icc: bytes | None
    ppi: tuple[float, float] | None
    stored_size: tuple[int, int]
    """``(width, height)`` in pixels as stored in the file, before orientation."""

    @property
    def bits(self) -> int:
        return 16 if self.data.dtype == np.uint16 else 8

    @property
    def channels(self) -> int:
        return 1 if self.data.ndim == 2 else 3

    @property
    def size(self) -> tuple[int, int]:
        """``(width, height)`` as displayed."""
        return int(self.data.shape[1]), int(self.data.shape[0])

    def as_float32(self) -> NDArray[np.float32]:
        full = np.float32(65535.0 if self.data.dtype == np.uint16 else 255.0)
        out = np.asarray(self.data, dtype=np.float32)
        out /= full
        return out


def _channels(path: Path, data: NDArray[np.generic]) -> NDArray[np.generic]:
    """Grey or RGB; alpha and extra samples dropped."""
    if data.ndim == 3 and data.shape[2] in (1, 2):  # grey (+ alpha)
        return data[:, :, 0]
    if data.ndim == 3 and data.shape[2] >= 3:
        return data[:, :, :3]
    if data.ndim == 2:
        return data
    raise ImageReadError(f"{path.name}: forma non supportata {data.shape}")


def _read_tiff_photo(path: Path, max_pixels: int) -> Photo:
    try:
        with tifffile.TiffFile(path) as tif:
            page = tif.pages.first
            axes = page.axes.replace("I", "")
            h, w = page.imagelength, page.imagewidth
            _check_size(path, h, w, max_pixels)
            photometric = getattr(page.photometric, "name", str(page.photometric))
            if photometric not in ("MINISBLACK", "MINISWHITE", "RGB"):
                raise ImageReadError(
                    f"{path.name}: TIFF {photometric} non supportato: esporta in RGB o in scala "
                    "di grigi"
                )
            data = np.asarray(page.asarray())
            tags = page.tags
            code = int(tags[ORIENTATION_TAG].value) if ORIENTATION_TAG in tags else 1
            icc_tag = tags.get("InterColorProfile")
            icc = bytes(icc_tag.value) if icc_tag is not None else None
    except ImageReadError:
        raise
    except (tifffile.TiffFileError, ValueError, OSError, IndexError, KeyError) as exc:
        raise ImageReadError(f"{path.name}: TIFF illeggibile o danneggiato ({exc})") from exc
    if axes.startswith("S") and data.ndim == 3:  # planar configuration "separate"
        data = np.moveaxis(data, 0, -1)
    data = _channels(path, data)
    if data.dtype not in (np.uint8, np.uint16):
        raise ImageReadError(
            f"{path.name}: pixel di tipo {data.dtype} non supportati: esporta un TIFF intero a "
            "8 o 16 bit"
        )
    if photometric == "MINISWHITE":
        full = 65535 if data.dtype == np.uint16 else 255
        data = (full - data).astype(data.dtype)
    info = tiff_info(path)
    return Photo(
        data=orient(data, code),
        format="TIFF",
        orientation=code,
        icc=icc,
        ppi=info.ppi,
        stored_size=(w, h),
    )


@contextmanager
def _pillow_limit(max_pixels: int) -> Iterator[None]:
    """Pillow's decompression-bomb guard set to our limit for the duration of a read.

    Pillow warns above the limit and fails above twice the limit; the warning becomes an error.
    """
    old = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            yield
    finally:
        Image.MAX_IMAGE_PIXELS = old


def _png_is_rgb16(raw: bytes) -> bool:
    """IHDR bit depth 16 with colour type RGB or RGBA: Pillow would truncate it to 8 bit."""
    return raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 26 and raw[24] == 16 and raw[25] in (2, 6)


def _read_pillow_photo(path: Path, fmt: str, max_pixels: int) -> Photo:
    raw = path.read_bytes()
    data: NDArray[np.generic]
    try:
        with _pillow_limit(max_pixels), Image.open(BytesIO(raw)) as im:
            w, h = im.size
            _check_size(path, h, w, max_pixels)
            # MPO (phones: a JPEG with extra frames) is read as its first frame, a JPEG
            if im.format != fmt and not (fmt == "JPEG" and im.format == "MPO"):
                raise ImageReadError(
                    f"{path.name}: il contenuto è {im.format}, non {fmt} come dice l'estensione"
                )
            code = int(im.getexif().get(ORIENTATION_TAG, 1))
            icc = im.info.get("icc_profile") or None
            dpi = im.info.get("dpi")
            mode = im.mode
            if mode in ("CMYK", "YCbCr", "LAB", "HSV", "I", "F"):
                raise ImageReadError(
                    f"{path.name}: modo {mode} non supportato: esporta in RGB o in scala di grigi"
                )
            if _png_is_rgb16(raw):
                decoded = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
                if decoded is None or decoded.shape[:2] != (h, w):
                    raise ImageReadError(f"{path.name}: PNG a 16 bit illeggibile")
                data = np.ascontiguousarray(decoded[:, :, 2::-1])  # BGR(A) → RGB
            else:
                rgb = im.convert("RGB" if mode != "1" else "L") if mode in ("P", "PA", "1") else im
                data = np.asarray(rgb)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageReadError(
            f"{path.name}: immagine troppo grande (limite {max_pixels / 1e6:.0f} Mpx): "
            "possibile file malevolo o danneggiato"
        ) from exc
    except UnidentifiedImageError as exc:
        raise ImageReadError(f"{path.name}: formato non riconosciuto o file danneggiato") from exc
    except OSError as exc:
        raise ImageReadError(f"{path.name}: file danneggiato o troncato ({exc})") from exc
    data = _channels(path, data)
    if data.dtype not in (np.uint8, np.uint16):
        raise ImageReadError(f"{path.name}: pixel di tipo {data.dtype} non supportati")
    ppi = (float(dpi[0]), float(dpi[1])) if dpi else None
    return Photo(
        data=orient(data, code),  # type: ignore[arg-type]
        format=fmt,
        orientation=code,
        icc=icc,
        ppi=ppi,
        stored_size=(w, h),
    )


def read_photo(path: Path, max_pixels: int = MAX_INPUT_PIXELS) -> Photo:
    """Read an input photo (TIFF, PNG, JPEG) safely and without conversions (R-16).

    The size is checked on the header before decoding; 16-bit data stays 16 bit (TIFF through
    tifffile, RGB PNG through OpenCV: Pillow would truncate both); the orientation tag is
    applied; the embedded ICC profile is returned, not applied. The file is only read.
    """
    fmt = PHOTO_SUFFIXES.get(path.suffix.lower())
    if fmt is None:
        raise ImageReadError(
            f"{path.name}: formato non supportato (usa TIFF, PNG o JPEG; i RAW vanno sviluppati "
            "e esportati in TIFF 16 bit, R-16)"
        )
    if not path.is_file():
        raise ImageReadError(f"foto non trovata: {path}")
    if fmt == "TIFF":
        return _read_tiff_photo(path, max_pixels)
    return _read_pillow_photo(path, fmt, max_pixels)


@dataclass(frozen=True)
class Scan:
    """A scan as stored (dtype preserved) and the facts read from its TIFF tags."""

    data: NDArray[np.generic]
    """``(H, W)`` gray or ``(H, W, 3)`` RGB, uint8 or uint16; alpha dropped."""
    info: TiffInfo

    @property
    def bits(self) -> int:
        return 16 if self.data.dtype == np.uint16 else 8

    @property
    def channels(self) -> int:
        return 1 if self.data.ndim == 2 else 3

    def as_float32(self) -> NDArray[np.float32]:
        full = 65535.0 if self.data.dtype == np.uint16 else 255.0
        out = np.asarray(self.data, dtype=np.float32)
        out /= np.float32(full)
        return out

    def red_or_gray(self) -> NDArray[np.generic]:
        return self.data if self.data.ndim == 2 else self.data[:, :, 0]


def read_scan(path: Path, max_pixels: int | None = None) -> Scan:
    """Read a measurement scan (TIFF, 8 or 16 bit, gray or RGB) without converting it.

    tifffile keeps 16-bit RGB intact (R-09); the file itself is only read, never written.
    ``max_pixels``: default ``$PRINTLAB_MAX_PIXELS`` or :data:`MAX_INPUT_PIXELS` (R-16).
    """
    from printlab.config import max_input_pixels

    if path.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError(f"{path.name}: la scansione di misura deve essere un TIFF (scheda R-04)")
    try:
        info = tiff_info(path)
    except (tifffile.TiffFileError, OSError, ValueError, IndexError) as exc:
        raise ImageReadError(f"{path.name}: TIFF illeggibile o danneggiato ({exc})") from exc
    data = read_tiff(path, max_input_pixels(max_pixels))
    if data.dtype not in (np.uint8, np.uint16):
        raise ValueError(f"{path.name}: tipo di pixel non supportato ({data.dtype})")
    if data.ndim == 3:
        if data.shape[2] == 4:
            data = data[:, :, :3]
        if data.shape[2] == 1:
            data = data[:, :, 0]
        elif data.shape[2] != 3:
            raise ValueError(f"{path.name}: numero di canali non supportato ({data.shape[2]})")
    elif data.ndim != 2:
        raise ValueError(f"{path.name}: forma non supportata {data.shape}")
    return Scan(data=np.ascontiguousarray(data), info=info)
