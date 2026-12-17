"""Print preview from the measured colours of a calibration print (MATH §11, R-12).

Pure functions on arrays. The colour table maps the value written in a wedge step, ``p'``,
to the CIELAB D50 colour measured on the print; a photo is previewed as ``C(c(p))``.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from printlab.core.color import lab_to_display_srgb, xyz_to_lab
from printlab.core.tonal import Lut

FloatArray = NDArray[np.float64]

LABEL_IT: Final = (
    "Anteprima simulata, non colorimetrica: colori ricavati dalla scansione del laboratorio "
    "(scanner non caratterizzato) e mostrati su uno schermo non calibrato. Indica toni e "
    "contrasto, non il colore esatto della stampa."
)
LABEL_SHORT_IT: Final = (
    "Anteprima simulata, non colorimetrica: indica toni e contrasto, non il colore esatto."
)
LIMITS_IT: Final = (
    "luce dello scanner diversa da quella in cui guardi la stampa",
    "sbiancanti ottici della carta non considerati",
    "trama della carta ridotta a un colore medio per gradino",
    "schermo non calibrato",
    "fra un gradino e l'altro il colore è interpolato",
    "vale solo per la catena della stampa di calibrazione (carta, chimica, esposizione)",
)


@dataclass(frozen=True)
class ColorTable:
    """``C(p')``: Lab D50 of each wedge step, by the value written in the step."""

    p_written: FloatArray
    """Strictly increasing."""
    lab: FloatArray
    """``(n, 3)``."""

    def __post_init__(self) -> None:
        if self.lab.shape != (self.p_written.size, 3):
            raise ValueError("one Lab triple per step")
        if self.p_written.size < 2 or np.any(np.diff(self.p_written) <= 0):
            raise ValueError("p_written must be strictly increasing, at least two steps")

    def __call__(self, p_prime: NDArray[np.floating]) -> FloatArray:
        """Lab of a value ``p'``: linear interpolation between the two nearest steps, the end
        steps outside the measured range (MATH §11)."""
        x = np.asarray(p_prime, dtype=np.float64)
        out = [np.interp(x, self.p_written, self.lab[:, k]) for k in range(3)]
        return np.stack(out, axis=-1)


def table_from_steps(
    p_written: NDArray[np.floating], xyz_a: NDArray[np.floating], xyz_b: NDArray[np.floating]
) -> ColorTable:
    """The table from the XYZ D50 of the two wedges, step by step (median of A and B, i.e.
    their mean, MATH §11). Steps with the same written value are merged."""
    p = np.asarray(p_written, dtype=np.float64)
    lab = xyz_to_lab((np.asarray(xyz_a) + np.asarray(xyz_b)) / 2)
    order = np.argsort(p, kind="stable")
    p, lab = p[order], lab[order]
    keep_p, keep_lab = [p[0]], [lab[0]]
    for v, c in zip(p[1:], lab[1:], strict=True):
        if v - keep_p[-1] < 1e-9:
            keep_lab[-1] = (keep_lab[-1] + c) / 2
        else:
            keep_p.append(v)
            keep_lab.append(c)
    return ColorTable(np.array(keep_p), np.array(keep_lab))


def preview_lab(p: NDArray[np.floating], lut: Lut | None, table: ColorTable) -> FloatArray:
    """``C(c(p))`` for every pixel of the positive; without a curve, ``C(p)``."""
    x = np.asarray(p, dtype=np.float64)
    return table(x if lut is None else lut(x))


def to_display(lab: NDArray[np.floating]) -> tuple[NDArray[np.uint8], float]:
    """8-bit sRGB for the screen and the share of pixels clipped to the sRGB gamut."""
    rgb, outside = lab_to_display_srgb(lab)
    img = np.asarray(np.round(rgb * 255), dtype=np.uint8)
    return img, float(np.mean(outside))
