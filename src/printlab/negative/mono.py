"""From an input photo to the positive ``p`` (MATH §13): colour profile, mixer, sRGB encoding.

The photo is decoded to linear light with its own ICC profile (sRGB assumed when there is
none), mixed to a luminance ``Y`` with the mixer weights, and encoded back with the sRGB curve:
``p = sRGB(Y)``. A neutral grey of an sRGB file keeps its value; resampling happens on ``Y``.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

from printlab.core.color import (
    REC709,
    mix_to_luminance,
    normalize_weights,
    positive_from_luminance,
    srgb_to_linear,
)
from printlab.io.icc import IccError, parse_icc
from printlab.io.images import MAX_INPUT_PIXELS, ImageReadError, Photo, read_photo

F32 = NDArray[np.float32]
Weights = tuple[float, float, float]

ColorModel = Literal["icc-matrix-trc", "icc-gray-trc", "srgb-assumed"]


@dataclass(frozen=True)
class ColorInterpretation:
    """How the photo's numbers were read as light: recorded in every manifest."""

    model: ColorModel
    profile: str
    """Description of the embedded profile, or of the assumption."""
    weights: Weights | None
    """Normalized mixer weights on the linear channels; ``None`` for grey photos."""
    warnings: list[str] = field(default_factory=list)


def linear_luminance(
    photo: Photo, weights: Weights | None = None
) -> tuple[F32, ColorInterpretation]:
    """Linear luminance ``Y`` in ``[0, 1]`` (float32) of the photo, and how it was obtained.

    ``weights`` act on the photo's own linear channels (its profile's primaries); the default is
    the profile's luminance (Rec.709 for untagged sRGB). Grey photos ignore the weights.
    """
    notes: list[str] = []
    x = photo.as_float32()
    icc = None
    if photo.icc is not None:
        try:
            icc = parse_icc(photo.icc)
        except IccError as exc:
            raise ImageReadError(f"profilo colore della foto non utilizzabile: {exc}") from exc
        expected = "GRAY" if photo.channels == 1 else "RGB"
        if icc.color_space != expected:
            raise ImageReadError(
                f"il profilo colore incorporato è {icc.color_space} ma la foto è {expected}"
            )
        if not icc.is_matrix_trc:
            raise ImageReadError(
                f"il profilo colore '{icc.description or 'senza nome'}' è basato su tabelle "
                "(LUT): converti la foto in sRGB, Adobe RGB o ProPhoto RGB nel tuo editor"
            )

    if photo.channels == 1:
        if weights is not None:
            notes.append("Foto in scala di grigi: i pesi del mixer non si applicano.")
        if icc is not None:
            assert icc.trc is not None
            y = icc.trc[0](x).astype(np.float32)
            return y, ColorInterpretation(
                "icc-gray-trc", icc.description or "profilo grigio", None, notes
            )
        notes.append("Nessun profilo colore nella foto: assumo grigio con curva sRGB.")
        return srgb_to_linear(x).astype(np.float32), ColorInterpretation(
            "srgb-assumed", "sRGB (assunto, nessun profilo)", None, notes
        )

    if icc is not None:
        assert icc.trc is not None
        lin = np.stack([icc.trc[c](x[:, :, c]) for c in range(3)], axis=2).astype(np.float32)
        w = normalize_weights(weights or icc.luminance_weights)
        model: ColorModel = "icc-matrix-trc"
        name = icc.description or "profilo RGB"
    else:
        notes.append("Nessun profilo colore nella foto: assumo sRGB.")
        lin = srgb_to_linear(x).astype(np.float32)
        w = normalize_weights(weights or REC709)
        model, name = "srgb-assumed", "sRGB (assunto, nessun profilo)"
    del x
    y = mix_to_luminance(lin, w).astype(np.float32)
    return y, ColorInterpretation(model, name, w, notes)


def resample_luminance(y: F32, width: int, height: int) -> F32:
    """Resize linear luminance: area averaging when shrinking, bicubic (clipped) when enlarging."""
    if width <= 0 or height <= 0:
        raise ValueError(f"target size must be positive, got {width} × {height}")
    if (width, height) == (y.shape[1], y.shape[0]):
        return y
    shrink = width <= y.shape[1] and height <= y.shape[0]
    interp = cv2.INTER_AREA if shrink else cv2.INTER_CUBIC
    out = cv2.resize(y, (width, height), interpolation=interp)
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def resample_positive(p: F32, width: int, height: int) -> F32:
    """Resize a positive in linear light: decode, :func:`resample_luminance`, encode."""
    y = srgb_to_linear(p).astype(np.float32)
    return positive_from_luminance(resample_luminance(y, width, height)).astype(np.float32)


@dataclass(frozen=True)
class CropBox:
    """Pixels of the (oriented) photo that end up in the print: ``x, y, width, height``."""

    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class MonoPhoto:
    """A photo reduced to linear luminance ``y`` (float32, full resolution, oriented)."""

    y: F32
    photo: Photo
    color: ColorInterpretation

    @property
    def size(self) -> tuple[int, int]:
        return int(self.y.shape[1]), int(self.y.shape[0])

    def positive(self, width: int, height: int, crop: CropBox | None = None) -> F32:
        """The positive ``p`` of the (cropped) photo at ``width × height`` pixels."""
        y = self.y
        if crop is not None:
            y = y[crop.y : crop.y + crop.height, crop.x : crop.x + crop.width]
        return positive_from_luminance(resample_luminance(y, width, height)).astype(np.float32)


def to_mono(photo: Photo, weights: Weights | None = None) -> MonoPhoto:
    y, color = linear_luminance(photo, weights)
    return MonoPhoto(y, photo, color)


def read_mono(
    path: Path, *, weights: Weights | None = None, max_pixels: int = MAX_INPUT_PIXELS
) -> MonoPhoto:
    """Read a photo and reduce it to linear luminance (MATH §13). The file is only read."""
    return to_mono(read_photo(path, max_pixels), weights)
