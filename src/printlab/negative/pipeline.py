"""Positive -> file for the lab (MATH §1): ``p → c(p) on tonal areas → n = 1 − p' → mirror``.

The curve is applied once, to the positive, before inversion; mirroring happens once, here.
"""

from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import Lut
from printlab.core.units import to_uint8_ordered_dither, to_uint16


def apply_curve(
    p: NDArray[np.float32], tonal: NDArray[np.bool_], lut: Lut | None
) -> NDArray[np.float64]:
    """``p' = c(p)`` on tonal pixels only; markers, text and references are left untouched."""
    out = p.astype(np.float64)
    if lut is not None:
        out[tonal] = lut(out[tonal])
    return out


def to_negative(p_prime: NDArray[np.float64]) -> NDArray[np.float64]:
    """``n = 1 − p'``: 0 = black in the file = maximum ink."""
    return 1.0 - p_prime


def mirror(n: NDArray[np.float64]) -> NDArray[np.float64]:
    """Horizontal mirror (the film is laid ink side down on the paper)."""
    return np.ascontiguousarray(n[:, ::-1])


def encode(
    n: NDArray[np.float64], bits: Literal[8, 16], mode: Literal["gray", "rgb"]
) -> NDArray[np.uint16] | NDArray[np.uint8]:
    """Quantize the negative: 16 bit exact, or 8 bit with ordered dithering (never silent)."""
    codes: NDArray[np.uint16] | NDArray[np.uint8]
    codes = to_uint16(n) if bits == 16 else to_uint8_ordered_dither(n)
    if mode == "rgb":
        codes = cast(
            NDArray[np.uint16] | NDArray[np.uint8], np.repeat(codes[:, :, None], 3, axis=2)
        )
    return codes


def render_file(
    p: NDArray[np.float32],
    tonal: NDArray[np.bool_],
    *,
    lut: Lut | None,
    bits: Literal[8, 16],
    mode: Literal["gray", "rgb"],
) -> NDArray[np.uint16] | NDArray[np.uint8]:
    """Full pipeline from a positive design to the file codes."""
    return encode(mirror(to_negative(apply_curve(p, tonal, lut))), bits, mode)
