"""Simulated chain responses. Not physically exact: they exist to test the software (PLAN §8.2)."""

from collections.abc import Callable

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


def s_curve_with_blue_plateau(p: ArrayLike) -> FloatArray:
    """Reference response of the prototype (docs/prototypes/math_check.py, ``chain_true``):
    S-curve whose first steps saturate at Dmax, giving a plateau towards blue."""
    x = np.asarray(p, dtype=np.float64)
    s = 1 / (1 + np.exp(-9 * (x - 0.55)))
    s0, s1 = 1 / (1 + np.exp(9 * 0.55)), 1 / (1 + np.exp(-9 * 0.45))
    y = (s - s0) / (s1 - s0)
    return np.asarray(np.clip(y * 1.08 - 0.08, 0, 1), dtype=np.float64)


def smooth_s_curve(p: ArrayLike) -> FloatArray:
    """A non-linear response without plateaus: every step stays separable."""
    x = np.asarray(p, dtype=np.float64)
    return np.asarray(0.5 * (1 + np.tanh(2.2 * (x - 0.5)) / np.tanh(1.1)), dtype=np.float64)


def white_plateau(p: ArrayLike) -> FloatArray:
    """Too much ink: the densest quarter of the film all prints as paper white."""
    return np.asarray(np.clip(smooth_s_curve(p) * 1.3, 0, 1), dtype=np.float64)


def mid_plateau(p: ArrayLike) -> FloatArray:
    """An anomaly: four midtone steps print the same (bad film or coating)."""
    x = np.asarray(p, dtype=np.float64)
    squeezed = np.where(x < 0.42, x, np.where(x <= 0.6, 0.42, x - 0.18)) / 0.82
    return smooth_s_curve(squeezed)


def soft_paper(p: ArrayLike) -> FloatArray:
    """Another paper: the tones rise faster in the shadows and flatten in the highlights."""
    x = np.asarray(p, dtype=np.float64)
    return np.asarray(smooth_s_curve(x) ** 0.6, dtype=np.float64)


def shape_drift(p: ArrayLike) -> FloatArray:
    """The same chain on another day (coating, drying): same ends, midtones a little darker."""
    x = np.asarray(p, dtype=np.float64)
    return np.asarray(smooth_s_curve(x) ** 1.15, dtype=np.float64)


def measure_wedge(
    p_codes: ArrayLike,
    rng: np.random.Generator,
    *,
    response: Callable[[ArrayLike], FloatArray] = s_curve_with_blue_plateau,
    correction: Callable[[ArrayLike], FloatArray] | None = None,
    noise: float = 0.006,
) -> FloatArray:
    """Normalized readings ``y`` of a wedge printed through ``correction`` (if any), with
    Gaussian noise of std ``noise``, clipped to ``[0, 1]``."""
    p = np.asarray(p_codes, dtype=np.float64)
    p_eff = p if correction is None else correction(p)
    return np.clip(response(p_eff) + rng.normal(0, noise, p.shape), 0, 1)
