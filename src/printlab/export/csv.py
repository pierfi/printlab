"""CSV exports (MATH §10.4): the curve and the readings it comes from.

Comma separated, decimal point, LF: readable by any spreadsheet or script.
"""

import numpy as np

from printlab.core.tonal import Lut
from printlab.model.profile import Profile

LUT_ROWS = 256


def lut_csv(lut: Lut) -> str:
    """``p, c(p)`` on 256 equally spaced values of ``p``."""
    p = np.linspace(0, 1, LUT_ROWS)
    rows = ["p,c_p"] + [f"{a:.6f},{b:.6f}" for a, b in zip(p, lut(p), strict=True)]
    return "\n".join(rows) + "\n"


def readings_csv(profile: Profile) -> str:
    """One row per wedge step and wedge, as stored in the profile (A and B kept apart)."""
    rows = ["gradino,scala,p,m,s,y,peso,flag"]
    for d in sorted(profile.data, key=lambda d: (d.i, d.wedge or "")):
        rows.append(
            f"{d.i},{d.wedge or ''},{d.p:.6f},{d.m:.6f},{d.s:.6f},{d.y:.6f},{d.w:.6f},"
            + ";".join(d.flags)
        )
    return "\n".join(rows) + "\n"
