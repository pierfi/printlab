"""Tonal targets ``g`` (MATH §6): ``g`` is increasing with ``g(0) = y_lo`` and ``g(1) = y_hi``."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray


class TargetKind(StrEnum):
    LINEAR = "linear"
    GAMMA = "gamma"
    RANGE = "range"


@dataclass(frozen=True)
class TargetSpec:
    """A tonal target. ``params`` depend on ``kind``.

    - ``linear``: no params, ``g(p) = p`` (default, R-06).
    - ``gamma``: ``{"gamma": γ}``, ``g(p) = p**γ``; γ < 1 lightens midtones, γ > 1 darkens them.
    - ``range``: ``{"y_lo": a, "y_hi": b}``, ``g(p) = a + (b − a) p`` with ``0 <= a < b <= 1``.
    """

    kind: TargetKind = TargetKind.LINEAR
    params: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", TargetKind(self.kind))
        expected = {
            TargetKind.LINEAR: set(),
            TargetKind.GAMMA: {"gamma"},
            TargetKind.RANGE: {"y_lo", "y_hi"},
        }[self.kind]
        if set(self.params) != expected:
            raise ValueError(
                f"target '{self.kind}' needs params {sorted(expected)}, got {sorted(self.params)}"
            )
        if self.kind is TargetKind.GAMMA and not 0.1 <= self.params["gamma"] <= 10:
            raise ValueError("gamma must be in [0.1, 10]")
        if self.kind is TargetKind.RANGE:
            lo, hi = self.params["y_lo"], self.params["y_hi"]
            if not 0 <= lo < hi <= 1:
                raise ValueError("range target needs 0 <= y_lo < y_hi <= 1")

    def __call__(self, p: ArrayLike) -> NDArray[np.float64]:
        x = np.clip(np.asarray(p, dtype=np.float64), 0.0, 1.0)
        if self.kind is TargetKind.LINEAR:
            return x
        if self.kind is TargetKind.GAMMA:
            return np.power(x, self.params["gamma"])
        lo, hi = self.params["y_lo"], self.params["y_hi"]
        return lo + (hi - lo) * x

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "params": dict(self.params)}


LINEAR = TargetSpec()


def make_target(
    kind: str | TargetKind, *, gamma: float = 1.0, y_lo: float = 0.0, y_hi: float = 1.0
) -> TargetSpec:
    """The target from user choices, keeping only the parameters its kind uses (MATH §6).
    Raises ``ValueError`` for an unknown kind or values out of range."""
    k = TargetKind(kind)
    params: dict[str, float] = {}
    if k is TargetKind.GAMMA:
        params = {"gamma": gamma}
    elif k is TargetKind.RANGE:
        params = {"y_lo": y_lo, "y_hi": y_hi}
    return TargetSpec(k, params)
