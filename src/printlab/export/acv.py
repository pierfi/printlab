"""Photoshop ``.acv`` curves (MATH §10.1, R-02): reading, writing, point selection.

Pure functions: bytes in, bytes out. The curve exported is always ``c`` on the positive
(input ``p``, output ``p'``), applied before the inversion.
"""

import struct
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline

from printlab.core.tonal import Lut

MAX_POINTS: Final = 14
"""Photoshop's Curves dialog takes at most 14 control points (R-02)."""
TOLERANCE: Final = 0.5
"""Stop adding points when the reconstruction is within half a level of 255."""
IDENTITY: Final = ((0, 0), (255, 255))
LEVELS: Final = np.arange(256, dtype=np.float64)

Points = tuple[tuple[int, int], ...]
"""``(input, output)`` pairs in 0..255, input strictly increasing."""


class AcvError(ValueError):
    """A file that is not a valid ``.acv``; the message is in Italian."""


def natural_spline(points: Points) -> NDArray[np.float64]:
    """How Photoshop draws the curve through ``points`` (R-02): a natural cubic spline
    (second derivative zero at both ends), constant outside the first and last point, clipped
    to 0..255. Returns the 256 output levels."""
    x = np.array([p[0] for p in points], dtype=np.float64)
    y = np.array([p[1] for p in points], dtype=np.float64)
    if len(points) == 2:
        out = np.interp(LEVELS, x, y)
    else:
        out = CubicSpline(x, y, bc_type="natural")(np.clip(LEVELS, x[0], x[-1]))
    return np.asarray(np.clip(out, 0, 255), dtype=np.float64)


def _target(lut: Lut) -> NDArray[np.float64]:
    return 255 * lut(LEVELS / 255)


def reconstruction_error(points: Points, lut: Lut) -> float:
    """Largest distance, in levels of 255, between the drawn curve and ``255 · c(x/255)``."""
    return float(np.max(np.abs(natural_spline(points) - _target(lut))))


def _monotone(points: Points) -> bool:
    return bool(np.all(np.diff(natural_spline(points)) >= -1e-9))


@dataclass(frozen=True)
class AcvCurve:
    points: Points
    error: float
    """Declared error in levels of 255 (MATH §10.1)."""
    monotone: bool


def choose_points(lut: Lut, max_points: int = MAX_POINTS) -> AcvCurve:
    """MATH §10.1: greedy choice of integer points. Each round adds the level where the drawn
    curve is farthest from ``c``, skipping candidates that would make it non-monotone."""
    target = _target(lut)
    rounded = np.round(target).astype(int)
    chosen: dict[int, int] = {0: int(rounded[0]), 255: int(rounded[255])}

    def pts(d: dict[int, int]) -> Points:
        return tuple(sorted(d.items()))

    history = [pts(chosen)]
    while len(chosen) < max_points:
        err = np.abs(natural_spline(pts(chosen)) - target)
        if err.max() <= TOLERANCE:
            break
        order = [int(x) for x in np.argsort(-err, kind="stable") if int(x) not in chosen]
        best = None
        for x in order[:64]:
            trial = {**chosen, x: int(rounded[x])}
            if _monotone(pts(trial)):
                best = trial
                break
        # No monotone candidate: take the worst point anyway, a later one may straighten the
        # curve again; only a monotone set is ever returned.
        chosen = best if best is not None else {**chosen, order[0]: int(rounded[order[0]])}
        history.append(pts(chosen))
    for candidate in reversed(history):
        if _monotone(candidate):
            points = _refine(candidate, target)
            return AcvCurve(points, reconstruction_error(points, lut), _monotone(points))
    points = history[0]  # the two end points: monotone whenever c is
    return AcvCurve(points, reconstruction_error(points, lut), _monotone(points))


def _refine(points: Points, target: NDArray[np.float64], rounds: int = 20) -> Points:
    """Local search: move each inner point by one level in x or y while the largest error
    drops and the curve stays monotone. The end points stay where ``c`` puts them."""

    def error(p: Points) -> float:
        return float(np.max(np.abs(natural_spline(p) - target)))

    best, best_err = points, error(points)
    for _ in range(rounds):
        improved = False
        for k in range(1, len(best) - 1):
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                x, y = best[k][0] + dx, best[k][1] + dy
                if not (best[k - 1][0] < x < best[k + 1][0] and 0 <= y <= 255):
                    continue
                trial = (*best[:k], (x, y), *best[k + 1 :])
                err = error(trial)
                if err < best_err - 1e-9 and _monotone(trial):
                    best, best_err, improved = trial, err, True
        if not improved:
            break
    return best


def write_acv(master: Points) -> bytes:
    """Version 4, four curves: ``master`` (also the grey channel of a grayscale document),
    then identity for red, green and blue. Points are written output first."""
    curves = (master, IDENTITY, IDENTITY, IDENTITY)
    out = bytearray(struct.pack(">HH", 4, len(curves)))
    for curve in curves:
        _check_points(curve)
        out += struct.pack(">H", len(curve))
        for x, y in curve:
            out += struct.pack(">HH", y, x)
    return bytes(out)


def _check_points(points: Points) -> None:
    if not 2 <= len(points) <= 19:
        raise AcvError(f"una curva .acv ha da 2 a 19 punti, non {len(points)}")
    xs = [x for x, _ in points]
    if any(not (0 <= v <= 255) for pt in points for v in pt) or xs != sorted(set(xs)):
        raise AcvError("punti .acv fuori da 0-255 o con ingressi non crescenti")


def read_acv(data: bytes) -> list[Points]:
    """All curves of a version 1 or 4 file, as ``(input, output)`` pairs."""
    try:
        version, field = struct.unpack_from(">HH", data, 0)
        if version == 1:
            count = bin(field).count("1")
        elif version == 4:
            count = field
        else:
            raise AcvError(f"versione .acv sconosciuta: {version}")
        offset, curves = 4, []
        for _ in range(count):
            (n,) = struct.unpack_from(">H", data, offset)
            offset += 2
            raw = struct.unpack_from(f">{2 * n}H", data, offset)
            offset += 4 * n
            curve = tuple((raw[k + 1], raw[k]) for k in range(0, 2 * n, 2))
            _check_points(curve)
            curves.append(curve)
    except struct.error as exc:
        raise AcvError("file .acv troncato") from exc
    return curves
