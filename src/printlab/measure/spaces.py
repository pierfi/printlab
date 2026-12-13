"""Measurement spaces: from scan pixels to the raw value ``m`` (MATH §3.3, R-04).

``red`` and ``luma`` are always available. ``lstar`` and ``density`` need a linear scanner
response: until R4 provides a real linearization (grey reference scanned with the print) they
are computed with the provisional sRGB decoding, only on explicit request.
"""

from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.model.common import MeasurementSpace

FloatArray = NDArray[np.floating]

REC709: Final = (0.2126, 0.7152, 0.0722)
PROVISIONAL_SPACES: Final = frozenset({"lstar", "density"})
DENSITY_FLOOR: Final = 1e-4
"""Reflectance floor before the logarithm: caps density at 4, far beyond any print."""

Linearization = Literal["none", "srgb-provisional"]


class SpaceUnavailableError(ValueError):
    """The space needs a scanner linearization that is not available (R-04)."""


def _float(v: NDArray[np.floating]) -> FloatArray:
    """Keep float32 images in float32 (memory, CLAUDE.md); anything else becomes float64."""
    x = np.asarray(v)
    return x if x.dtype == np.float32 else np.asarray(x, dtype=np.float64)


def srgb_to_linear(v: NDArray[np.floating]) -> FloatArray:
    """IEC 61966-2-1 decoding of values in ``[0, 1]`` (provisional scanner model)."""
    x = np.clip(_float(v), 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(x.dtype)


def lstar_from_y(y: NDArray[np.floating]) -> FloatArray:
    """CIE 1976 ``L*`` of relative luminance ``Y/Yn`` in ``[0, 1]``, scaled to ``[0, 1]``."""
    t = np.clip(_float(y), 0.0, 1.0)
    eps = (6 / 29) ** 3
    f = np.where(t > eps, np.cbrt(t), t / (3 * (6 / 29) ** 2) + 4 / 29)
    return ((116 * f - 16) / 100).astype(t.dtype)


def _rgb(img: NDArray[np.floating]) -> tuple[FloatArray, bool]:
    x = _float(img)
    if x.ndim == 2:
        return x, True
    if x.ndim == 3 and x.shape[2] >= 3:
        return x[:, :, :3], False
    raise ValueError(f"forma dell'immagine non supportata: {x.shape}")


def linearization(space: MeasurementSpace) -> Linearization:
    return "none" if space == "red" else "srgb-provisional"


def measurement_channel(
    img: NDArray[np.floating], space: MeasurementSpace, *, allow_provisional: bool = False
) -> FloatArray:
    """Per-pixel value ``m`` of a scan in ``[0, 1]`` (``(H, W)`` gray or ``(H, W, 3)`` RGB).
    float32 images stay float32; the patch statistics are computed in float64 (sample.py).

    - ``red``: the encoded red channel (gray scans: the gray value);
    - ``luma``: Rec.709 weights on sRGB-decoded values (MATH §3.3);
    - ``lstar``: ``L*/100`` of that luminance (provisional);
    - ``density``: ``−log10`` of the sRGB-decoded red reflectance (provisional); the density
      relative to the paper is ``m − m_paper`` (MATH §3.3).
    """
    if space in PROVISIONAL_SPACES and not allow_provisional:
        raise SpaceUnavailableError(
            f"lo spazio '{space}' richiede la linearizzazione dello scanner (ricerca R4): "
            "usa 'red' o 'luma', oppure chiedi esplicitamente la versione provvisoria "
            "(decodifica sRGB)."
        )
    x, gray = _rgb(img)
    if space == "red":
        return x if gray else x[:, :, 0]
    if space == "density":
        r = srgb_to_linear(x if gray else x[:, :, 0])
        return (-np.log10(np.maximum(r, DENSITY_FLOOR))).astype(r.dtype)
    lin = srgb_to_linear(x)
    y = lin if gray else lin @ np.asarray(REC709, dtype=lin.dtype)
    if space == "luma":
        return y
    if space == "lstar":
        return lstar_from_y(y)
    raise ValueError(f"spazio di misura sconosciuto: {space}")


def full_scale(space: MeasurementSpace) -> tuple[float, float]:
    """Values that the space gives to scanner codes 0 and full scale (clipping check)."""
    if space == "density":
        return (-float(np.log10(DENSITY_FLOOR)), 0.0)
    return (0.0, 1.0)
