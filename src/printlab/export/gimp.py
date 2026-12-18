"""GIMP Curves presets (MATH §10.2, R-02): a free-form curve of 256 samples.

GIMP stores Curves settings as ``GimpConfig`` text. The ``value`` channel gets ``c``; the
other channels stay identity. The working space must be stated, and its property changed name
between GIMP 2.10 and 3.
"""

from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import Lut

SAMPLES: Final = 256
GimpVersion = Literal["3", "2.10"]
_SPACE: Final[dict[str, str]] = {"3": "(trc non-linear)", "2.10": "(linear no)"}
_IDENTITY: Final = "(curve (curve-type smooth) (points 4 0 0 1 1) (point-types 2 smooth smooth))"


class GimpPresetError(ValueError):
    """A preset that cannot be read; the message is in Italian."""


def _ascii(text: str) -> str:
    """A comment line GIMP and the ASCII file can hold: printable ASCII, no line breaks."""
    return "".join(ch for ch in text if 32 <= ord(ch) < 127)


def gimp_preset(lut: Lut, version: GimpVersion, comments: list[str]) -> str:
    samples = lut(np.linspace(0, 1, SAMPLES))
    values = " ".join(f"{v:.6f}" for v in samples)
    lines = ["# GIMP 'Curves' settings", *(f"# {_ascii(c)}" for c in comments), _SPACE[version]]
    lines += [
        "(channel value)",
        "(curve",
        "    (curve-type free)",
        f"    (points 4 0 {samples[0]:.6f} 1 {samples[-1]:.6f})",
        "    (point-types 2 smooth smooth)",
        f"    (n-samples {SAMPLES})",
        f"    (samples {SAMPLES} {values}))",
    ]
    for channel in ("red", "green", "blue", "alpha"):
        lines += [f"(channel {channel})", _IDENTITY]
    lines.append("# end of 'Curves' settings")
    return "\n".join(lines) + "\n"


def read_value_samples(text: str) -> NDArray[np.float64]:
    """The 256 samples of the ``value`` channel of a preset written by :func:`gimp_preset`."""
    start = text.find("(channel value)")
    tag = text.find("(samples ", start)
    if start < 0 or tag < 0:
        raise GimpPresetError("preset GIMP senza campioni del canale value")
    body = text[tag + len("(samples ") : text.find(")", tag)].split()
    n, values = int(body[0]), [float(t) for t in body[1:]]
    if n != SAMPLES or len(values) != SAMPLES:
        raise GimpPresetError(f"attesi {SAMPLES} campioni, trovati {len(values)}")
    return np.array(values, dtype=np.float64)
