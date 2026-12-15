"""EXIF facts of an input image and the "is this a photo?" evidence (R-17, decisions 6-7).

Only tags are read, never pixels; missing or broken tags give ``None``, never an exception.
JPEG and PNG go through Pillow (``getexif`` plus the Exif sub-IFD); TIFF through tifffile,
which also reads TIFF/EP tags stored in the first IFD and the DNG version tag.
"""

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import tifffile
from PIL import ExifTags, Image

EXIF_IFD: Final = 0x8769
MAKE: Final = 0x010F
MODEL: Final = 0x0110
SOFTWARE: Final = 0x0131
EXPOSURE_TIME: Final = 0x829A
F_NUMBER: Final = 0x829D
ISO: Final = 0x8827
FOCAL_LENGTH: Final = 0x920A
CUSTOM_RENDERED: Final = 0xA401
COMPOSITE_IMAGE: Final = 0xA460
DNG_VERSION: Final = 50706

HDR_CUSTOM_RENDERED: Final = frozenset({2, 3, 7})
"""``CustomRendered`` 2/3 = HDR, 7 = Portrait HDR on iPhones (ExifTool, R-17)."""
HDR_COMPOSITE: Final = frozenset({2, 3})
"""``CompositeImage`` 2/3 = composite image (several exposures merged)."""

_TIFF_NAMES: Final = {
    MAKE: ("Make",),
    MODEL: ("Model",),
    SOFTWARE: ("Software",),
    EXPOSURE_TIME: ("ExposureTime",),
    F_NUMBER: ("FNumber",),
    ISO: ("ISOSpeedRatings", "PhotographicSensitivity"),
    FOCAL_LENGTH: ("FocalLength",),
    CUSTOM_RENDERED: ("CustomRendered",),
    COMPOSITE_IMAGE: ("CompositeImage",),
}
_HEIF_BRANDS: Final = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm", b"hevs", b"mif1", b"msf1"}
)


@dataclass(frozen=True)
class ExifInfo:
    """The few EXIF facts Print Lab uses. ``None`` = tag absent or unreadable."""

    make: str | None = None
    model: str | None = None
    software: str | None = None
    exposure_time: float | None = None
    f_number: float | None = None
    focal_length: float | None = None
    iso: int | None = None
    custom_rendered: int | None = None
    composite_image: int | None = None

    @property
    def camera_tags(self) -> list[str]:
        """Names of the tags that a camera writes and a scanner does not (R-17, H5)."""
        out = [
            name
            for name, value in (
                ("ExposureTime", self.exposure_time),
                ("FNumber", self.f_number),
                ("FocalLength", self.focal_length),
                ("ISO", self.iso),
            )
            if value is not None
        ]
        if self.custom_rendered is not None and self.custom_rendered >= 2:
            out.append(f"CustomRendered={self.custom_rendered}")
        if self.composite_image is not None and self.composite_image >= 2:
            out.append(f"CompositeImage={self.composite_image}")
        return out

    @property
    def hdr(self) -> bool:
        """The camera declares an HDR or composite rendering (``PHOTO_HDR``)."""
        return (self.custom_rendered in HDR_CUSTOM_RENDERED) or (
            self.composite_image in HDR_COMPOSITE
        )


def _text(v: Any) -> str | None:
    if isinstance(v, bytes):
        v = v.decode("utf-8", "replace")
    if not isinstance(v, str):
        return None
    v = v.strip("\x00 ").strip()
    return v or None


def _number(v: Any) -> float | None:
    """EXIF rationals come as floats (Pillow), ``(num, den)`` tuples (tifffile) or sequences."""
    try:
        if isinstance(v, tuple | list):
            if len(v) == 2 and all(isinstance(x, int) for x in v):
                return None if v[1] == 0 else float(Fraction(v[0], v[1]))
            v = v[0] if v else None
        if v is None:
            return None
        f = float(v)
    except (TypeError, ValueError, ZeroDivisionError, IndexError):
        return None
    return f if f == f else None  # NaN: unreadable


def _int(v: Any) -> int | None:
    f = _number(v)
    return None if f is None else round(f)


def _from_tags(get: Any) -> ExifInfo:
    return ExifInfo(
        make=_text(get(MAKE)),
        model=_text(get(MODEL)),
        software=_text(get(SOFTWARE)),
        exposure_time=_number(get(EXPOSURE_TIME)),
        f_number=_number(get(F_NUMBER)),
        focal_length=_number(get(FOCAL_LENGTH)),
        iso=_int(get(ISO)),
        custom_rendered=_int(get(CUSTOM_RENDERED)),
        composite_image=_int(get(COMPOSITE_IMAGE)),
    )


def _tiff_exif(path: Path) -> ExifInfo:
    with tifffile.TiffFile(path) as tif:
        tags = tif.pages.first.tags
        sub = tags.get("ExifTag")
        exif = sub.value if sub is not None and isinstance(sub.value, dict) else {}

        def get(code: int) -> Any:
            for name in _TIFF_NAMES[code]:
                if name in exif:
                    return exif[name]
            if code in exif:
                return exif[code]
            tag = tags.get(code)  # TIFF/EP: camera tags in the first IFD
            return None if tag is None else tag.value

        return _from_tags(get)


def _pillow_exif(path: Path) -> ExifInfo:
    with Image.open(path) as im:
        top = im.getexif()
        sub = top.get_ifd(ExifTags.IFD.Exif)

        def get(code: int) -> Any:
            return sub.get(code, top.get(code))

        return _from_tags(get)


def sniff_format(path: Path) -> str | None:
    """The container by its first bytes: JPEG, MPO, PNG, TIFF, DNG, HEIF; ``None`` if unknown.

    The extension is not trusted: a renamed JPEG is still a JPEG.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return None
    if head[:3] == b"\xff\xd8\xff":
        try:
            with Image.open(path) as im:
                return "MPO" if im.format == "MPO" else "JPEG"
        except (OSError, ValueError, Image.DecompressionBombError):
            return "JPEG"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if head[4:8] == b"ftyp" and head[8:12] in _HEIF_BRANDS:
        return "HEIF"
    if head[:4] in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
        try:
            with tifffile.TiffFile(path) as tif:
                if DNG_VERSION in tif.pages.first.tags:
                    return "DNG"
        except (tifffile.TiffFileError, OSError, ValueError, IndexError):
            pass
        return "TIFF"
    return None


def read_exif(path: Path) -> ExifInfo:
    """EXIF facts of an image file; an empty :class:`ExifInfo` if there are none or the file
    cannot be parsed. Never raises."""
    fmt = sniff_format(path)
    try:
        if fmt in ("TIFF", "DNG"):
            return _tiff_exif(path)
        if fmt in ("JPEG", "MPO", "PNG"):
            return _pillow_exif(path)
    except Exception:  # broken metadata must never stop a reading
        return ExifInfo()
    return ExifInfo()


CAMERA_FORMATS: Final = frozenset({"JPEG", "MPO", "HEIF", "DNG"})
"""Containers that scanners of a fine art lab do not deliver for measurement (R-17)."""


def photo_evidence(path: Path) -> list[str]:
    """Why a file looks like a camera photo rather than a lab scan (R-17, decision 7), in
    Italian; empty if nothing points to a camera. The absence of EXIF proves nothing (H5)."""
    reasons: list[str] = []
    fmt = sniff_format(path)
    if fmt in CAMERA_FORMATS:
        reasons.append(f"formato {fmt}")
    tags = read_exif(path).camera_tags
    if tags:
        reasons.append("EXIF di una fotocamera (" + ", ".join(tags) + ")")
    return reasons
