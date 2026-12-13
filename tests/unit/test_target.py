"""core/target.py: tonal targets (MATH §6)."""

import numpy as np
import pytest

from printlab.core.target import LINEAR, TargetKind, TargetSpec

P = np.linspace(0, 1, 11)


def test_linear_is_identity_and_default() -> None:
    assert TargetSpec() == LINEAR
    assert np.array_equal(LINEAR(P), P)


def test_gamma() -> None:
    t = TargetSpec(TargetKind.GAMMA, {"gamma": 2.0})
    assert np.allclose(t(P), P**2)
    assert t(0.5) < 0.5  # gamma > 1 darkens midtones


def test_range() -> None:
    t = TargetSpec("range", {"y_lo": 0.05, "y_hi": 0.95})  # type: ignore[arg-type]
    assert t(0.0) == pytest.approx(0.05)
    assert t(1.0) == pytest.approx(0.95)


def test_input_is_clipped() -> None:
    assert LINEAR([-0.5, 1.5]).tolist() == [0.0, 1.0]


@pytest.mark.parametrize(
    ("kind", "params"),
    [
        ("linear", {"gamma": 1.0}),
        ("gamma", {}),
        ("gamma", {"gamma": 0.0}),
        ("range", {"y_lo": 0.9, "y_hi": 0.1}),
        ("range", {"y_lo": 0.1}),
    ],
)
def test_invalid_params(kind: str, params: dict[str, float]) -> None:
    with pytest.raises(ValueError, match=r"target|gamma|range"):
        TargetSpec(kind, params)  # type: ignore[arg-type]


def test_to_dict() -> None:
    assert TargetSpec("gamma", {"gamma": 1.2}).to_dict() == {  # type: ignore[arg-type]
        "kind": "gamma",
        "params": {"gamma": 1.2},
    }
