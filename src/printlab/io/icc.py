"""Minimal reader of ICC profiles embedded in photos (R-16, MATH §13.1).

Only what the grey conversion needs: the matrix/TRC model of RGB and grey display profiles
(ICC.1:2010 §F.3, §F.2), i.e. the three colorants ``rXYZ gXYZ bXYZ`` and the tone curves
``rTRC gTRC bTRC`` (or ``kTRC``). sRGB, Adobe RGB, Display P3, ProPhoto and Gray Gamma profiles
are of this kind. LUT-based profiles (``A2B0`` only) are recognized but not evaluated here.
"""

import struct
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.floating]

HEADER_SIZE: Final = 128
PARA_COUNTS: Final = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}
"""Number of parameters of each parametric curve type (ICC.1:2010 Table 68)."""


class IccError(ValueError):
    """The profile is malformed or of a kind the tool does not handle (Italian message)."""


@dataclass(frozen=True)
class ToneCurve:
    """An ICC tone curve: ``curveType`` (identity, gamma, table) or ``parametricCurveType``."""

    kind: Literal["identity", "gamma", "table", "para"]
    params: tuple[float, ...] = ()
    function: int = 0
    table: tuple[float, ...] = ()

    def __call__(self, x: NDArray[np.floating]) -> FloatArray:
        """Encoded device value in ``[0, 1]`` → linear value in ``[0, 1]``."""
        v = np.clip(np.asarray(x), 0.0, 1.0)
        if v.dtype != np.float32:
            v = v.astype(np.float64)
        if self.kind == "identity":
            out = v
        elif self.kind == "gamma":
            out = v ** self.params[0]
        elif self.kind == "table":
            t = np.asarray(self.table, dtype=np.float64)
            out = np.interp(v, np.linspace(0.0, 1.0, t.size), t)
        else:
            out = _parametric(v, self.function, self.params)
        return np.clip(out, 0.0, 1.0).astype(v.dtype)


def _parametric(x: FloatArray, function: int, p: tuple[float, ...]) -> FloatArray:
    """ICC.1:2010 Table 68, types 0–4."""
    g = p[0]
    if function == 0:
        return np.asarray(x**g)
    a, b = p[1], p[2]

    def power(v: FloatArray) -> FloatArray:
        return np.asarray(np.maximum(a * v + b, 0.0) ** g)

    if function == 1:
        return np.where(x >= -b / a, power(x), 0.0)
    if function == 2:
        return np.where(x >= -b / a, power(x) + p[3], p[3])
    if function == 3:
        return np.where(x >= p[4], power(x), p[3] * x)
    return np.where(x >= p[4], power(x) + p[5], p[3] * x + p[6])


@dataclass(frozen=True)
class IccProfile:
    """What the grey conversion uses of a profile; ``matrix`` columns are the colorants."""

    version: str
    device_class: str
    color_space: str
    """``RGB`` or ``GRAY`` (other spaces are refused by :func:`parse_icc`)."""
    description: str | None
    matrix: tuple[tuple[float, float, float], ...] | None
    """3 × 3 XYZ(D50) of the red, green and blue colorants (columns), or ``None``."""
    trc: tuple[ToneCurve, ...] | None
    """Three curves for RGB, one for GRAY; ``None`` if the profile has no TRC tags."""

    @property
    def is_matrix_trc(self) -> bool:
        if self.color_space == "GRAY":
            return self.trc is not None
        return self.matrix is not None and self.trc is not None

    @property
    def luminance_weights(self) -> tuple[float, float, float]:
        """The Y row of the colorant matrix: the luminance of each linear channel."""
        if self.matrix is None:
            raise IccError("il profilo non ha i coloranti rXYZ/gXYZ/bXYZ")
        r, g, b = self.matrix[1]
        return (r, g, b)


def _s15f16(data: bytes, offset: int, count: int) -> tuple[float, ...]:
    raw = struct.unpack_from(f">{count}i", data, offset)
    return tuple(v / 65536.0 for v in raw)


def _tag_table(data: bytes) -> dict[str, tuple[int, int]]:
    (count,) = struct.unpack_from(">I", data, HEADER_SIZE)
    if count > 1000 or HEADER_SIZE + 4 + 12 * count > len(data):
        raise IccError("profilo ICC malformato: tabella dei tag non valida")
    tags: dict[str, tuple[int, int]] = {}
    for i in range(count):
        sig, off, size = struct.unpack_from(">4sII", data, HEADER_SIZE + 4 + 12 * i)
        if off + size > len(data) or size < 8:
            raise IccError("profilo ICC malformato: un tag esce dal file")
        tags[sig.decode("latin-1")] = (off, size)
    return tags


def _curve(data: bytes, off: int, size: int) -> ToneCurve:
    kind = data[off : off + 4]
    if kind == b"curv":
        (n,) = struct.unpack_from(">I", data, off + 8)
        if 12 + 2 * n > size:
            raise IccError("profilo ICC malformato: curva troncata")
        if n == 0:
            return ToneCurve("identity")
        if n == 1:
            (g,) = struct.unpack_from(">H", data, off + 12)
            return ToneCurve("gamma", (g / 256.0,))
        table = struct.unpack_from(f">{n}H", data, off + 12)
        return ToneCurve("table", table=tuple(v / 65535.0 for v in table))
    if kind == b"para":
        (function,) = struct.unpack_from(">H", data, off + 8)
        if function not in PARA_COUNTS:
            raise IccError(f"profilo ICC: curva parametrica di tipo {function} sconosciuta")
        n = PARA_COUNTS[function]
        if 12 + 4 * n > size:
            raise IccError("profilo ICC malformato: curva parametrica troncata")
        params = _s15f16(data, off + 12, n)
        if function > 0 and params[1] == 0:
            raise IccError("profilo ICC malformato: curva parametrica con a = 0")
        return ToneCurve("para", params, function)
    raise IccError(f"profilo ICC: tipo di curva {kind!r} non supportato")


def _xyz(data: bytes, off: int, size: int) -> tuple[float, float, float]:
    if data[off : off + 4] != b"XYZ " or size < 20:
        raise IccError("profilo ICC malformato: colorante non XYZ")
    x, y, z = _s15f16(data, off + 8, 3)
    return (x, y, z)


def _description(data: bytes, off: int, size: int) -> str | None:
    kind = data[off : off + 4]
    try:
        if kind == b"desc":
            (n,) = struct.unpack_from(">I", data, off + 8)
            text = data[off + 12 : off + 12 + min(n, size - 12)]
            return text.split(b"\x00", 1)[0].decode("latin-1").strip() or None
        if kind == b"mluc":
            (records,) = struct.unpack_from(">I", data, off + 8)
            if records == 0:
                return None
            length, start = struct.unpack_from(">II", data, off + 20)  # first record
            raw = data[off + start : off + start + length]
            return raw.decode("utf-16-be").strip("\x00 ") or None
    except (struct.error, UnicodeDecodeError):
        return None
    return None


def parse_icc(data: bytes) -> IccProfile:
    """Parse an embedded profile. RGB and GRAY only; malformed data raises :class:`IccError`."""
    if len(data) < HEADER_SIZE + 4 or data[36:40] != b"acsp":
        raise IccError("profilo ICC malformato (firma 'acsp' assente)")
    (declared,) = struct.unpack_from(">I", data, 0)
    if declared > len(data):
        raise IccError("profilo ICC troncato")
    space = data[16:20].decode("latin-1").strip()
    if space not in ("RGB", "GRAY"):
        raise IccError(
            f"spazio colore '{space}' non supportato: converti la foto in RGB o in scala di "
            "grigi prima di usarla"
        )
    tags = _tag_table(data)
    version = f"{data[8]}.{data[9] >> 4}"
    description = _description(data, *tags["desc"]) if "desc" in tags else None
    matrix: tuple[tuple[float, float, float], ...] | None = None
    trc: tuple[ToneCurve, ...] | None = None
    if space == "GRAY":
        if "kTRC" in tags:
            trc = (_curve(data, *tags["kTRC"]),)
    else:
        names = ("rXYZ", "gXYZ", "bXYZ")
        if all(n in tags for n in names):
            cols = [_xyz(data, *tags[n]) for n in names]
            matrix = tuple(tuple(c[i] for c in cols) for i in range(3))  # type: ignore[misc]
        curves = ("rTRC", "gTRC", "bTRC")
        if all(n in tags for n in curves):
            trc = tuple(_curve(data, *tags[n]) for n in curves)
    return IccProfile(
        version=version,
        device_class=data[12:16].decode("latin-1"),
        color_space=space,
        description=description,
        matrix=matrix,
        trc=trc,
    )
