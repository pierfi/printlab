"""``.cube`` LUTs, Adobe Cube LUT Specification 1.0 (MATH §10.3, R-02).

Pure functions: text in, text out. Both variants carry ``c`` on the positive.
"""

from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.core.tonal import Lut

SIZE_1D: Final = 4096
SIZE_3D: Final = 65
CHECK_POINTS: Final = 65536
"""Where the declared error is measured: every 16-bit input."""


class CubeError(ValueError):
    """A file that is not a valid ``.cube``; the message is in Italian."""


MAX_TEXT: Final = 200
"""Title and comments are cut here: a line may not exceed 250 bytes."""


def _ascii(text: str) -> str:
    return "".join(ch for ch in text if 32 <= ord(ch) < 127)[:MAX_TEXT]


def _title(text: str) -> str:
    return f'TITLE "{_ascii(text.replace(chr(34), ""))}"'


def _header(title: str, comments: list[str]) -> list[str]:
    lines = [f"# {_ascii(c)}" for c in comments]
    lines.append(_title(title))
    return lines


def _fmt(v: float) -> str:
    return f"{min(max(v, 0.0), 1.0):.6f}"


def cube_1d(lut: Lut, title: str, comments: list[str], size: int = SIZE_1D) -> str:
    """``LUT_1D_SIZE size``: row ``k`` holds ``c(k / (size − 1))`` on R, G and B."""
    values = lut(np.linspace(0, 1, size))
    lines = _header(title, comments)
    lines.append(f"LUT_1D_SIZE {size}")
    lines += [f"{(v := _fmt(x))} {v} {v}" for x in values]
    return "\n".join(lines) + "\n"


def cube_3d(lut: Lut, title: str, comments: list[str], size: int = SIZE_3D) -> str:
    """``LUT_3D_SIZE size``: row ``(r, g, b)`` holds ``(c(r), c(g), c(b))``, red fastest."""
    v = [_fmt(x) for x in lut(np.linspace(0, 1, size))]
    lines = _header(title, comments)
    lines.append(f"LUT_3D_SIZE {size}")
    lines += [
        f"{v[r]} {v[g]} {v[b]}" for b in range(size) for g in range(size) for r in range(size)
    ]
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class Cube:
    kind: Literal["1D", "3D"]
    size: int
    title: str | None
    table: NDArray[np.float64]
    """``(size, 3)`` for 1D; ``(size, size, size, 3)`` indexed ``[b, g, r]`` for 3D."""

    def neutral(self) -> NDArray[np.float64]:
        """The nodes along the grey axis, red channel (the curve a grey image receives)."""
        if self.kind == "1D":
            return np.asarray(self.table[:, 0], dtype=np.float64)
        k = np.arange(self.size)
        return np.asarray(self.table[k, k, k, 0], dtype=np.float64)


def parse_cube(text: str) -> Cube:
    """Read a file written by this module, checking the rules of the specification."""
    if "\r" in text:
        raise CubeError("righe .cube con CR: la specifica vuole solo LF")
    kind: Literal["1D", "3D"] | None = None
    size, title, rows = 0, None, []
    for line in text.split("\n"):
        if not line or line.startswith("#"):
            continue
        if len(line.encode("ascii")) > 250:
            raise CubeError("riga .cube più lunga di 250 byte")
        key = line.split()[0]
        if key == "TITLE":
            title = line[len("TITLE") :].strip().strip('"')
        elif key in ("LUT_1D_SIZE", "LUT_3D_SIZE"):
            if kind is not None:
                raise CubeError("un .cube contiene una sola LUT, 1D oppure 3D")
            kind = "1D" if key == "LUT_1D_SIZE" else "3D"
            size = int(line.split()[1])
        elif key in ("DOMAIN_MIN", "DOMAIN_MAX"):
            continue
        else:
            rows.append([float(t) for t in line.split()])
    if kind is None:
        raise CubeError("manca LUT_1D_SIZE o LUT_3D_SIZE")
    table = np.array(rows, dtype=np.float64)
    expected = size if kind == "1D" else size**3
    if table.shape != (expected, 3):
        raise CubeError(f"attese {expected} righe di tre numeri, trovate {len(rows)}")
    if kind == "3D":
        table = table.reshape(size, size, size, 3)
    return Cube(kind, size, title, table)


def interpolation_error(lut: Lut, nodes: int) -> float:
    """Declared error, in 16-bit codes: the largest distance between ``c`` and the linear
    interpolation between ``nodes`` equally spaced values of it (also a 3D LUT on grey)."""
    x = np.linspace(0, 1, CHECK_POINTS)
    grid = np.linspace(0, 1, nodes)
    return float(np.max(np.abs(np.interp(x, grid, lut(grid)) - lut(x))) * 65535)
