"""R-17, H1: global monotone operations of the phone pipeline (exposure gain, tone curve,
white balance per channel) keep the order of the strip medians and the base time."""

from functools import cache

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from printlab.calibrate.basetime import BasetimeResult, analyze_strips
from printlab.sim.striptest import (
    PhoneCamera,
    StripScenario,
    StripTest,
    photograph,
    strip_print,
)

SCENARIO = StripScenario(
    "property",
    StripTest(band_px=60, length_px=200),
    PhoneCamera(output="tiff16", noise_a=0.0, noise_b=0.0, sharpen=0.0, vignetting=0.0),
)


@cache
def _photo() -> np.ndarray:
    rng = np.random.default_rng(3)
    sp = strip_print(SCENARIO.test, rng)
    return photograph(sp, SCENARIO.test, SCENARIO.camera, rng).cropped()


def _analyze(img: np.ndarray) -> BasetimeResult:
    t = SCENARIO.test
    return analyze_strips(img, t.times_s, paper=t.paper, direction=t.direction, bits=16)


@cache
def _reference() -> BasetimeResult:
    return _analyze(_photo())


@settings(max_examples=25)
@given(
    gain=st.floats(0.6, 1.1),
    gamma=st.floats(0.8, 1.25),
    awb=st.tuples(st.floats(0.8, 1.1), st.floats(0.7, 1.3), st.floats(0.7, 1.3)),
)
def test_global_monotone_operations_keep_order_and_base_time(
    gain: float, gamma: float, awb: tuple[float, float, float]
) -> None:
    img = np.clip(_photo() * np.asarray(awb) * gain, 0, 1) ** gamma
    ref, out = _reference(), _analyze(img)
    order_ref = np.argsort([s.stats.m for s in ref.strips], kind="stable")
    order_out = np.argsort([s.stats.m for s in out.strips], kind="stable")
    assert order_ref.tolist() == order_out.tolist()
    assert out.t_base_s == ref.t_base_s


@settings(max_examples=10)
@given(red=st.floats(0.5, 1.08))
def test_a_gain_on_the_red_leaves_d_unchanged(red: float) -> None:
    """``d = 1 - m / m_paper`` is a ratio: auto exposure and white balance cancel (as long as
    the paper is not clipped: that is ``PHOTO_CLIPPED``)."""
    img = np.clip(_photo() * np.array([red, 1.0, 1.0]), 0, 1)
    ref, out = _reference(), _analyze(img)
    for a, b in zip(ref.strips, out.strips, strict=True):
        assert abs(a.d - b.d) < 1e-6
