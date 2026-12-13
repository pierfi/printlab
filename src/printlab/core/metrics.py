"""Quality metrics, noise, separable steps, plateaus, useful levels (MATH §5.3, §5.4, §7.3, §9).

Thresholds are provisional (docs/research/R-06-obiettivo-tonale.md).
"""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike, NDArray

from printlab.core.target import TargetSpec
from printlab.core.tonal import Lut

FloatArray = NDArray[np.float64]

SEPARABILITY_K = 2.0
"""Two consecutive steps are separable if ``Δy ≥ k·σ`` (MATH §5.3, §9)."""

PLATEAU_BLUE_WARN_FRACTION = 0.15
"""A blue-side plateau wider than this fraction of the range triggers an exposure warning."""

LOW_RANGE_THRESHOLD = 0.8
"""Usable range ``ŷ_max − ŷ_min`` below this raises a warning (MATH §5.4)."""


@dataclass(frozen=True)
class AcceptanceThresholds:
    mae: float
    emax: float
    min_separable_fraction: float | None = None


ACCEPT_REAL = AcceptanceThresholds(mae=0.02, emax=0.05, min_separable_fraction=18 / 20)
"""Profile v1 on a real print (MATH §9, provisional)."""

ACCEPT_SIMULATED = AcceptanceThresholds(mae=0.01, emax=0.03)
"""Virtual lab with realistic noise, after one correction (PLAN §2.3)."""


def _vec(name: str, values: ArrayLike) -> FloatArray:
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1 or arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be a finite, non-empty 1-D array")
    return arr


def noise_sigma(s: ArrayLike, m_paper: float, m_dmax: float) -> float:
    """Typical measurement noise in ``y`` units: ``median(s_i) / (m_paper − m_Dmax)``."""
    span = m_paper - m_dmax
    if span <= 0:
        raise ValueError("m_paper must be greater than m_dmax")
    return float(np.median(_vec("s", s)) / span)


def pair_noise_sigma(
    z: ArrayLike, u: ArrayLike, floor: float = 0.0, *, min_pairs: int = 5
) -> float | None:
    """Noise of one reading from repeated pairs (MATH §5.3).

    ``u_i`` is the difference between the two readings of step ``i``; ``z_i`` the regressor of
    its systematic part. An exposure gradient changes the dose by ``∝ x``; through the film the
    tone moves by ``Δy ≈ k · Δx_i · (1 − p_i) · f'(p_i)`` (MATH §2.4), so with
    ``z_i = Δx_i (1 − p_i) f'(p_i)`` the fit ``u = a + b·z`` removes lamp and offset. What is
    left is repeatability: ``σ = 1.4826 · MAD(r) / √2`` (the difference of two readings has
    variance 2σ²), at least ``floor``. ``None`` with fewer than ``min_pairs`` pairs.
    """
    zv, uv = _vec("z", z), _vec("u", u)
    if zv.shape != uv.shape:
        raise ValueError("z and u must have the same length")
    if uv.size < min_pairs:
        return None
    trend = np.polyval(np.polyfit(zv, uv, 1), zv) if np.ptp(zv) > 0 else np.median(uv)
    r = uv - trend
    mad = float(np.median(np.abs(r - np.median(r))))
    return max(1.4826 * mad / float(np.sqrt(2.0)), floor)


def separable_count(y: ArrayLike, sigma: float, k: float = SEPARABILITY_K) -> int:
    """``#{i : y_{i+1} − y_i ≥ k·σ}`` over the ``N − 1`` intervals."""
    return int(np.count_nonzero(np.diff(_vec("y", y)) >= k * sigma))


def usable_range(y_hat: ArrayLike) -> float:
    arr = _vec("y_hat", y_hat)
    return float(arr.max() - arr.min())


@dataclass(frozen=True)
class QualityMetrics:
    mae: float
    emax: float
    rms: float
    separable: int
    intervals: int
    uniformity_cv: float

    def passes(self, thresholds: AcceptanceThresholds) -> bool:
        ok = self.mae <= thresholds.mae and self.emax <= thresholds.emax
        if thresholds.min_separable_fraction is not None:
            ok = ok and self.separable >= thresholds.min_separable_fraction * self.intervals
        return ok


def quality(
    p: ArrayLike, y: ArrayLike, target: TargetSpec, sigma: float, k: float = SEPARABILITY_K
) -> QualityMetrics:
    """Metrics of a measured wedge against the target (MATH §9). ``e_i = y_i − g(p_i)``."""
    pp, yy = _vec("p", p), _vec("y", y)
    if pp.size != yy.size or pp.size < 2:
        raise ValueError("p and y must have the same length (at least 2)")
    e = yy - target(pp)
    steps = np.diff(yy)
    mean_step = float(steps.mean())
    cv = float(steps.std() / mean_step) if mean_step > 0 else float("inf")
    return QualityMetrics(
        mae=float(np.mean(np.abs(e))),
        emax=float(np.max(np.abs(e))),
        rms=float(np.sqrt(np.mean(e**2))),
        separable=separable_count(yy, sigma, k),
        intervals=int(steps.size),
        uniformity_cv=cv,
    )


class PlateauZone(StrEnum):
    BLUE = "blue"
    WHITE = "white"
    MID = "mid"


@dataclass(frozen=True)
class Plateau:
    """A run of ≥ 2 consecutive non-separable intervals, from node ``start`` to node ``end``.

    Zone: ``blue`` if it touches the first node (small p), ``white`` if it touches the last node,
    ``mid`` otherwise (MATH §5.3).
    """

    start: int
    end: int
    p_start: float
    p_end: float
    zone: PlateauZone

    @property
    def fraction(self) -> float:
        """Width as a fraction of the ``p`` range."""
        return self.p_end - self.p_start


def find_plateaus(
    p: ArrayLike, y_hat: ArrayLike, sigma: float, k: float = SEPARABILITY_K
) -> list[Plateau]:
    """Plateaus of the fitted (monotone) response ``ŷ`` (MATH §5.3)."""
    pp, yy = _vec("p", p), _vec("y_hat", y_hat)
    if pp.size != yy.size:
        raise ValueError("p and y_hat must have the same length")
    flat = np.diff(yy) < k * sigma
    last = pp.size - 1
    plateaus: list[Plateau] = []
    i = 0
    while i < flat.size:
        if not flat[i]:
            i += 1
            continue
        j = i
        while j < flat.size and flat[j]:
            j += 1
        if j - i >= 2:  # intervals i .. j-1, nodes i .. j
            if i == 0:
                zone = PlateauZone.BLUE
            elif j == last:
                zone = PlateauZone.WHITE
            else:
                zone = PlateauZone.MID
            plateaus.append(Plateau(i, j, float(pp[i]), float(pp[j]), zone))
        i = j
    return plateaus


def useful_levels_8bit(lut: Lut) -> int:
    """``|unique(round(255 · c(k/255)))|`` (MATH §7.3): distinct 8-bit outputs after correction."""
    out = np.floor(lut(np.arange(256, dtype=np.float64) / 255) * 255 + 0.5)
    return int(np.unique(out).size)
