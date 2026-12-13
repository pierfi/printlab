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
