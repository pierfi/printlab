"""Image files: 16-bit TIFF for the lab (R-09) and guarded reading of input photos.

Writing uses tifffile: no compression, no embedded ICC, resolution tags in inches.
Reading of RGB 16-bit TIFF must go through tifffile: Pillow silently truncates it to 8 bit (R-09).
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile
from numpy.typing import NDArray
from PIL import Image, ImageOps

MAX_INPUT_PIXELS = 250_000_000
"""Inputs larger than this are refused (decompression bombs, R16 will refine)."""

REC709 = (0.2126, 0.7152, 0.0722)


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


def read_tiff(path: Path) -> NDArray[np.generic]:
    """Read the first page of a TIFF as stored (dtype preserved)."""
    with tifffile.TiffFile(path) as tif:
        page = tif.pages.first
        if int(np.prod(page.shape[:2])) > MAX_INPUT_PIXELS:
            raise ValueError(f"{path.name}: immagine troppo grande ({page.shape})")
        return np.asarray(page.asarray())


def read_photo_gray(path: Path) -> NDArray[np.float32]:
    """Read a photo as a positive in ``[0, 1]`` (float32), EXIF orientation applied.

    Provisional conversion for the M2 test area: Rec.709 weights on the encoded values, no ICC
    handling (M5 will add the mono mixer and colour management). Never converts to 8 bit.
    """
    if path.suffix.lower() in (".tif", ".tiff"):
        arr = read_tiff(path)
    else:
        Image.MAX_IMAGE_PIXELS = MAX_INPUT_PIXELS
        with Image.open(path) as opened:
            arr = np.asarray(ImageOps.exif_transpose(opened))
    if arr.dtype == np.uint8:
        x = arr.astype(np.float64) / 255
    elif arr.dtype == np.uint16:
        x = arr.astype(np.float64) / 65535
    elif np.issubdtype(arr.dtype, np.floating):
        x = np.clip(arr.astype(np.float64), 0, 1)
    else:
        raise ValueError(f"{path.name}: tipo di pixel non supportato ({arr.dtype})")
    if x.ndim == 3:
        if x.shape[2] == 4:  # drop alpha
            x = x[:, :, :3]
        if x.shape[2] != 3:
            raise ValueError(f"{path.name}: numero di canali non supportato ({x.shape[2]})")
        x = x @ np.asarray(REC709)
    elif x.ndim != 2:
        raise ValueError(f"{path.name}: forma non supportata {x.shape}")
    return x.astype(np.float32)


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


def read_scan(path: Path) -> Scan:
    """Read a measurement scan (TIFF, 8 or 16 bit, gray or RGB) without converting it.

    tifffile keeps 16-bit RGB intact (R-09); the file itself is only read, never written.
    """
    if path.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError(f"{path.name}: la scansione di misura deve essere un TIFF (scheda R-04)")
    info = tiff_info(path)
    data = read_tiff(path)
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
