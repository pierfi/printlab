"""MATH §8: composition of corrections, right order c1(c2(p)) vs wrong order c2(c1(p)).

First test: the prototype's exact random sequence replayed with the package code, so the table in
MATH §8 (and the numbers of §7.3 and the stop criterion) are reproduced by printlab itself.
Second test: the same experiment on many seeds, so the conclusion does not rest on one draw.
"""

import numpy as np
import pytest

from printlab.core.metrics import useful_levels_8bit
from printlab.core.target import LINEAR
from printlab.core.tonal import Lut, compose_corrections, fit_response, invert
from printlab.core.units import wedge_codes
from printlab.sim.chain import measure_wedge
from printlab.sim.chain import s_curve_with_blue_plateau as true_response

P21 = wedge_codes(21)
P6 = wedge_codes(6)


def _errors(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    e = np.abs(y - LINEAR(p))
    return round(float(e.mean()), 3), round(float(e.max()), 3)


def _correction(p: np.ndarray, y: np.ndarray) -> Lut:
    return invert(fit_response(p, y), LINEAR)


def test_reproduces_prototype_numbers() -> None:
    rng = np.random.default_rng(42)  # same seed and same draw order as math_check.py

    y0 = measure_wedge(P21, rng)
    c1 = _correction(P21, y0)
    y1 = measure_wedge(P21, rng, correction=c1)
    c2 = _correction(P21, y1)
    c_tot = compose_corrections(previous=c1, new=c2)
    y2 = measure_wedge(P21, rng, correction=c_tot)
    measure_wedge(P21, rng, correction=compose_corrections(previous=c2, new=c1))  # draw kept

    # Stop criterion example (MATH §8): the second iteration does not improve, 0.009 -> 0.013
    assert _errors(y1, P21) == (0.004, 0.009)
    assert _errors(y2, P21) == (0.005, 0.013)
    # Useful 8-bit levels after the first correction (MATH §7.3)
    assert useful_levels_8bit(c1) == 153

    # Table of MATH §8: coarse first estimate (6 steps), then refinement with 21
    c_a = _correction(P6, measure_wedge(P6, rng))
    y_a = measure_wedge(P21, rng, correction=c_a)
    c_b = _correction(P21, y_a)
    right = measure_wedge(P21, rng, correction=compose_corrections(previous=c_a, new=c_b))
    wrong = measure_wedge(P21, rng, correction=compose_corrections(previous=c_b, new=c_a))
    assert _errors(right, P21) == (0.006, 0.015)
    assert _errors(wrong, P21) == (0.018, 0.046)


@pytest.mark.parametrize("seed", range(30))
def test_right_order_beats_wrong_order(seed: int) -> None:
    rng = np.random.default_rng(seed)
    c_a = _correction(P6, measure_wedge(P6, rng))
    c_b = _correction(P21, measure_wedge(P21, rng, correction=c_a))
    right = compose_corrections(previous=c_a, new=c_b)
    wrong = compose_corrections(previous=c_b, new=c_a)
    # Compare noiseless responses: the order effect, without measurement noise on top.
    e_right = np.abs(true_response(right(P21)) - P21)
    e_wrong = np.abs(true_response(wrong(P21)) - P21)
    assert e_right.mean() < e_wrong.mean()
    assert e_right.max() < 0.03  # within the simulated-lab acceptance (PLAN §2.3)
