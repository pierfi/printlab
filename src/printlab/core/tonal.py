"""Monotone tonal math: normalization, PAVA, PCHIP, inversion, LUT, composition (MATH §3.4, §5-8).

Conventions (MATH §1): ``p`` is the positive (0 = full blue/black, 1 = paper white), ``y`` the
normalized measured tone (0 = Dmax, 1 = paper white). ``f``, ``g`` and ``c`` are all increasing.
Numerical choices are documented in docs/research/R-05-numerica-monotona.md.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.interpolate import PchipInterpolator

from printlab.core.units import from_uint16, to_uint16

FloatArray = NDArray[np.float64]
ToneFunction = Callable[[ArrayLike], FloatArray]

LUT_SIZE = 4096
INVERSION_EPS = 1e-9
NORMALIZATION_TOLERANCE = 0.05


def _as_1d(name: str, values: ArrayLike) -> FloatArray:
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty 1-D array")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be finite")
    return arr


def _weights(w: ArrayLike | None, n: int) -> FloatArray:
    if w is None:
        return np.ones(n, dtype=np.float64)
    arr = _as_1d("weights", w)
    if arr.size != n:
        raise ValueError("weights must have the same length as the values")
    if np.any(arr <= 0):
        raise ValueError("weights must be strictly positive")
    return arr


# --------------------------------------------------------------------------- normalization (§3.4)


@dataclass(frozen=True)
class Normalized:
    """Normalized tones. ``suspicious`` marks raw values outside ``[0, 1]`` by more than the
    tolerance: they are clipped like the others but must raise a warning (MATH §3.4)."""

    y: FloatArray
    suspicious: NDArray[np.bool_]


def normalize(
    m: ArrayLike,
    m_dmax: float,
    m_paper: float,
    tolerance: float = NORMALIZATION_TOLERANCE,
) -> Normalized:
    """``y = (m − m_Dmax) / (m_paper − m_Dmax)``, clipped to ``[0, 1]``."""
    raw = np.asarray(m, dtype=np.float64)
    span = m_paper - m_dmax
    if not np.isfinite(span) or span <= 0:
        raise ValueError("m_paper must be greater than m_dmax (paper must be lighter than Dmax)")
    y = (raw - m_dmax) / span
    suspicious = (y < -tolerance) | (y > 1 + tolerance)
    return Normalized(y=np.clip(y, 0.0, 1.0), suspicious=suspicious)


# --------------------------------------------------------------------------- weights (§3.2)

S_FLOOR = 1.0 / (255.0 * np.sqrt(12.0))
"""Default noise floor of a reading, in ``m`` units ``[0, 1]``: std of 8-bit quantization error."""


def patch_weight(n_pixels: ArrayLike, s: ArrayLike, s_floor: float = S_FLOOR) -> FloatArray:
    """Fit weight of a patch reading: ``w = n / max(s², s_floor²)`` (MATH §3.2)."""
    n = np.asarray(n_pixels, dtype=np.float64)
    sd = np.asarray(s, dtype=np.float64)
    if s_floor <= 0:
        raise ValueError("s_floor must be positive")
    if np.any(n <= 0) or np.any(sd < 0) or not (np.all(np.isfinite(n)) and np.all(np.isfinite(sd))):
        raise ValueError("n_pixels must be positive and s non-negative, both finite")
    return n / np.maximum(sd**2, s_floor**2)


# --------------------------------------------------------------------------- PAVA (§5.1)


def pava(y: ArrayLike, w: ArrayLike | None = None) -> FloatArray:
    """Weighted isotonic (non-decreasing) regression by Pool Adjacent Violators, O(N).

    Minimizes ``Σ w_i (y_i − ŷ_i)²`` subject to ``ŷ`` non-decreasing. Ties are not violations.
    """
    values = _as_1d("y", y)
    weights = _weights(w, values.size)
    means: list[float] = []
    sums: list[float] = []
    counts: list[int] = []
    for v, wi in zip(values.tolist(), weights.tolist(), strict=True):
        means.append(v)
        sums.append(wi)
        counts.append(1)
        while len(means) > 1 and means[-2] > means[-1]:
            m2, w2, n2 = means.pop(), sums.pop(), counts.pop()
            m1, w1, n1 = means.pop(), sums.pop(), counts.pop()
            wt = w1 + w2
            means.append((m1 * w1 + m2 * w2) / wt)
            sums.append(wt)
            counts.append(n1 + n2)
    return np.repeat(np.asarray(means, dtype=np.float64), counts)


def merge_duplicates(
    p: ArrayLike, y: ArrayLike, w: ArrayLike | None = None
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Sort by ``p`` (stable) and merge equal ``p`` into one node: weighted mean, summed weight."""
    pp = _as_1d("p", p)
    yy = _as_1d("y", y)
    if pp.size != yy.size:
        raise ValueError("p and y must have the same length")
    ww = _weights(w, pp.size)
    order = np.argsort(pp, kind="stable")
    pp, yy, ww = pp[order], yy[order], ww[order]
    unique_p, start = np.unique(pp, return_index=True)
    w_sum = np.add.reduceat(ww, start)
    y_mean = np.add.reduceat(ww * yy, start) / w_sum
    return unique_p, y_mean, w_sum


# --------------------------------------------------------------------------- response f (§5.2)


@dataclass(frozen=True)
class Response:
    """Estimated chain response ``y = f(p')``: PCHIP through the PAVA nodes.

    Outside the node range the response is constant (value of the end node): no polynomial
    extrapolation of tones that were never measured (R-05, decision 3).
    """

    p_nodes: FloatArray
    y_hat: FloatArray
    _interp: PchipInterpolator = field(repr=False, compare=False)

    def __call__(self, p: ArrayLike) -> FloatArray:
        x = np.clip(np.asarray(p, dtype=np.float64), self.p_nodes[0], self.p_nodes[-1])
        return np.asarray(self._interp(x), dtype=np.float64)


def fit_response(p: ArrayLike, y: ArrayLike, w: ArrayLike | None = None) -> Response:
    """Measurements ``(p_i, y_i, w_i)`` → monotone response ``f`` (MATH §5.1-5.2)."""
    pu, yu, wu = merge_duplicates(p, y, w)
    if pu.size < 2:
        raise ValueError("at least two distinct p values are needed to fit a response")
    y_hat = pava(yu, wu)
    return Response(
        p_nodes=pu, y_hat=y_hat, _interp=PchipInterpolator(pu, y_hat, extrapolate=False)
    )


# --------------------------------------------------------------------------- LUT (§7)


def lut_grid(size: int = LUT_SIZE) -> FloatArray:
    """Uniform grid ``q_k = k / (K − 1)``."""
    return np.linspace(0.0, 1.0, size, dtype=np.float64)


@dataclass(frozen=True)
class Lut:
    """1-D correction curve sampled on a uniform grid: ``values[k] = c(k / (K − 1))``.

    Always applied to the positive, before inversion (MATH §1, rule 1).
    """

    values: FloatArray

    def __post_init__(self) -> None:
        v = _as_1d("LUT values", self.values)
        if v.size < 2:
            raise ValueError("a LUT needs at least two samples")
        if np.any((v < 0) | (v > 1)):
            raise ValueError("LUT values must be in [0, 1]")
        if np.any(np.diff(v) < 0):
            raise ValueError("LUT values must be non-decreasing")
        v = v.copy()
        v.flags.writeable = False
        object.__setattr__(self, "values", v)

    @property
    def size(self) -> int:
        return int(self.values.size)

    @property
    def grid(self) -> FloatArray:
        return lut_grid(self.size)

    @classmethod
    def identity(cls, size: int = LUT_SIZE) -> "Lut":
        return cls(lut_grid(size))

    def __call__(self, p: ArrayLike) -> FloatArray:
        """Evaluate ``c(p)`` by linear interpolation on the LUT; ``p`` is clipped to ``[0, 1]``."""
        return np.interp(np.asarray(p, dtype=np.float64), self.grid, self.values)

    def apply_to_image(self, img: NDArray[np.float32]) -> NDArray[np.float32]:
        """Apply to an in-memory ``float32`` image in ``[0, 1]`` (computed in ``float64``)."""
        if img.dtype != np.float32:
            raise TypeError(f"expected a float32 image, got {img.dtype}")
        return self(img).astype(np.float32)

    def apply_to_uint16(self, codes: NDArray[np.uint16]) -> NDArray[np.uint16]:
        """Apply to 16-bit codes: interpolation on the LUT, then 16-bit quantization (MATH §7.2)."""
        return to_uint16(self(from_uint16(codes).astype(np.float64)))


def invert(f: ToneFunction, target: ToneFunction, size: int = LUT_SIZE) -> Lut:
    """Correction ``c = f⁻¹ ∘ g`` sampled as a LUT (MATH §7.1).

    ``F_k = max_{j≤k} f(q_j) + k·ε`` makes the samples strictly increasing; inside a plateau of
    ``f`` the inverse crosses the flat stretch in one jump. ``g(p)`` is clipped to
    ``[F_0, F_{K−1}]``: tones the chain cannot reach map to the nearest end.
    """
    if size < 2:
        raise ValueError("LUT size must be at least 2")
    q = lut_grid(size)
    fq = np.asarray(f(q), dtype=np.float64)
    if fq.shape != q.shape or not np.all(np.isfinite(fq)):
        raise ValueError("the response must return finite values on the grid")
    strict = np.maximum.accumulate(fq) + np.arange(size, dtype=np.float64) * INVERSION_EPS
    t = np.clip(np.asarray(target(q), dtype=np.float64), strict[0], strict[-1])
    return Lut(np.clip(np.interp(t, strict, q), 0.0, 1.0))


def compose_corrections(*, previous: Lut, new: Lut) -> Lut:
    """Total correction after a refinement: ``c_tot(p) = previous(new(p))`` (MATH §8).

    ``previous`` (c₁) was printed and measured; ``new`` (c₂) is computed on the corrected chain
    ``f₁ = f ∘ c₁``. ``new`` acts first. Keyword-only to make swapping the order impossible to
    miss in review.
    """
    if previous.size != new.size:
        raise ValueError("LUTs must have the same size to be composed")
    return Lut(previous(new.values))
