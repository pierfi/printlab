"""Text helpers of the verification (calibrate/verify.py)."""

import pytest

from printlab.calibrate.verify import signed


@pytest.mark.parametrize(
    ("x", "text"),
    [
        (-0.0001, "+0.000"),  # rounds to zero: never "-0.000"
        (0.0001, "+0.000"),
        (-0.0, "+0.000"),
        (-0.0456, "-0.046"),
        (0.03, "+0.030"),
    ],
)
def test_signed_never_prints_a_negative_zero(x: float, text: str) -> None:
    assert signed(x) == text


def test_signed_digits() -> None:
    assert signed(-0.04, 1) == "+0.0"
    assert signed(0.25, 2) == "+0.25"
