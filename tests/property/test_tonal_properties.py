"""Property tests (hypothesis) for the monotone math (R-05)."""

import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays
from scipy.optimize import isotonic_regression

from printlab.core.metrics import useful_levels_8bit
from printlab.core.target import LINEAR, TargetSpec
from printlab.core.tonal import fit_response, invert, pava
from printlab.core.units import wedge_codes

finite = st.floats(-1.0, 2.0, allow_nan=False, allow_infinity=False)
positive = st.floats(0.01, 100.0, allow_nan=False, allow_infinity=False)


@st.composite
def values_and_weights(draw: st.DrawFn) -> tuple[np.ndarray, np.ndarray]:
    n = draw(st.integers(1, 60))
    y = draw(arrays(np.float64, n, elements=finite))
    w = draw(arrays(np.float64, n, elements=positive))
    return y, w


@given(values_and_weights())
def test_pava_output_is_monotone(data: tuple[np.ndarray, np.ndarray]) -> None:
    y, w = data
    assert np.all(np.diff(pava(y, w)) >= 0)


@given(values_and_weights())
def test_pava_preserves_weighted_mean(data: tuple[np.ndarray, np.ndarray]) -> None:
    y, w = data
    assert np.isclose(np.sum(w * pava(y, w)), np.sum(w * y), rtol=1e-9, atol=1e-9)


@given(values_and_weights())
def test_pava_matches_scipy_reference(data: tuple[np.ndarray, np.ndarray]) -> None:
    y, w = data
    ref = isotonic_regression(y, weights=w, increasing=True).x
    assert np.allclose(pava(y, w), ref, rtol=1e-9, atol=1e-9)


@given(arrays(np.float64, st.integers(1, 40), elements=finite))
def test_pava_is_identity_on_monotone_input(y: np.ndarray) -> None:
    s = np.sort(y)
    assert np.array_equal(pava(s), s)


@st.composite
def strictly_increasing_response(draw: st.DrawFn) -> tuple[np.ndarray, np.ndarray]:
    """Node values y_i strictly increasing from y_lo to y_hi on wedge codes."""
    n = draw(st.sampled_from([6, 11, 21, 31]))
    steps = draw(arrays(np.float64, n - 1, elements=st.floats(0.05, 1.0)))
    y = np.concatenate([[0.0], np.cumsum(steps)])
    y = y / y[-1]
    return wedge_codes(n), y


@given(strictly_increasing_response(), st.floats(0.5, 2.0))
def test_correction_achieves_target_when_f_is_invertible(
    resp: tuple[np.ndarray, np.ndarray], gamma: float
) -> None:
    p, y = resp
    f = fit_response(p, y)
    g = TargetSpec("gamma", {"gamma": gamma})  # type: ignore[arg-type]
    c = invert(f, g)
    q = np.linspace(0, 1, 201)
    # error bounded by grid resolution times the max slope of f
    max_slope = float(np.max(np.diff(f(np.linspace(0, 1, 4096))) * 4095))
    assert np.max(np.abs(f(c(q)) - g(q))) <= 2e-4 * max(1.0, max_slope)


@st.composite
def response_with_plateaus(draw: st.DrawFn) -> tuple[np.ndarray, np.ndarray]:
    n = draw(st.sampled_from([11, 21]))
    steps = draw(arrays(np.float64, n - 1, elements=st.sampled_from([0.0, 0.0, 0.1, 0.5, 1.0])))
    if steps.sum() == 0:
        steps[-1] = 1.0
    y = np.concatenate([[0.0], np.cumsum(steps)])
    lo = draw(st.floats(0.0, 0.2))
    hi = draw(st.floats(0.8, 1.0))
    return wedge_codes(n), lo + (hi - lo) * y / y[-1]


@given(response_with_plateaus())
def test_correction_is_monotone_and_bounded_with_plateaus(
    resp: tuple[np.ndarray, np.ndarray],
) -> None:
    p, y = resp
    c = invert(fit_response(p, y), LINEAR)
    assert np.all(np.diff(c.values) >= 0)
    assert c.values.min() >= 0.0
    assert c.values.max() <= 1.0
    assert 1 <= useful_levels_8bit(c) <= 256


@given(response_with_plateaus())
def test_noisy_readings_still_give_monotone_response(
    resp: tuple[np.ndarray, np.ndarray],
) -> None:
    p, y = resp
    noisy = y + np.random.default_rng(0).normal(0, 0.02, y.shape)
    f = fit_response(p, noisy)
    assert np.all(np.diff(f(np.linspace(0, 1, 1001))) >= -1e-12)
