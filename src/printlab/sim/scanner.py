"""Virtual scanner (PLAN §8.2, item 4): paper and blue colours, rotation, scale, slight
perspective, paper grain, dust, gamma, noise, 16 bit.

Not physically exact: it exists to check that measurement finds what it must (M3).
"""

from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class Inks:
    """Linear RGB reflectance of the bare paper and of the full blue (cyanotype Dmax)."""

    paper: tuple[float, float, float] = (0.86, 0.85, 0.80)
    dmax: tuple[float, float, float] = (0.10, 0.22, 0.42)


@dataclass(frozen=True)
class ScanParams:
    dpi: float = 300.0
    rotate_deg: float = 0.0
    rotate180: bool = False
    perspective: float = 0.0
    """Largest random displacement of an image corner, as a fraction of the image diagonal."""
    gamma: float = 2.2
    noise: float = 0.004
    """Std of the additive noise on encoded values."""
    grain: float = 0.0
    """Relative std of the paper texture (multiplies the reflectance)."""
    grain_mm: float = 0.15
    dust: int = 0
    """Number of dust spots and short fibres."""
    margin_mm: float = 10.0
    """Unexposed paper around the print (bare paper: the REF_PAPER area)."""
    channels: Literal["rgb", "red"] = "rgb"


def _transform(
    h: int, w: int, k: float, params: ScanParams, rng: np.random.Generator
) -> tuple[NDArray[np.float64], tuple[int, int]]:
    """Homography source px → scan px, and the output size (width, height)."""
    src = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
    c = np.array([w / 2, h / 2])
    t = np.deg2rad(params.rotate_deg)
    rot = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    dst = (src - c) @ rot.T * k
    diag = float(np.hypot(w, h) * k)
    dst = dst + rng.uniform(-1, 1, size=(4, 2)) * params.perspective * diag
    dst = dst - dst.min(axis=0) + 2
    size = (int(np.ceil(dst[:, 0].max())) + 3, int(np.ceil(dst[:, 1].max())) + 3)
    hom = cv2.getPerspectiveTransform(src.astype(np.float32), dst.astype(np.float32))
    return np.asarray(hom, dtype=np.float64), size


def _grain(
    shape: tuple[int, int], params: ScanParams, rng: np.random.Generator
) -> NDArray[np.float32]:
    field = rng.standard_normal(shape, dtype=np.float32)
    sigma = params.grain_mm / 25.4 * params.dpi
    if sigma > 0.3:
        field = np.asarray(cv2.GaussianBlur(field, (0, 0), sigma), dtype=np.float32)
    field /= max(float(field.std()), 1e-6)
    return 1 + np.float32(params.grain) * field


def _dust(
    shape: tuple[int, int], params: ScanParams, rng: np.random.Generator
) -> NDArray[np.float32]:
    """Multiplicative dust map: dark specks and fibres, a few bright ones."""
    out = np.ones(shape, dtype=np.float32)
    px_mm = params.dpi / 25.4
    for _ in range(params.dust):
        x, y = int(rng.uniform(0, shape[1])), int(rng.uniform(0, shape[0]))
        value = float(rng.choice([0.3, 0.5, 1.4]))
        if rng.random() < 0.7:
            r = max(1, round(rng.uniform(0.05, 0.4) * px_mm))
            cv2.circle(out, (x, y), r, value, -1)
        else:
            length = rng.uniform(0.5, 3.0) * px_mm
            a = rng.uniform(0, np.pi)
            x2, y2 = int(x + length * np.cos(a)), int(y + length * np.sin(a))
            cv2.line(out, (x, y), (x2, y2), value, max(1, round(0.05 * px_mm)))
    return out


def scan_print(
    y: FloatArray,
    ppi: float,
    rng: np.random.Generator,
    params: ScanParams = ScanParams(),
    inks: Inks = Inks(),
) -> NDArray[np.uint16]:
    """Scan of a print of normalized tone ``y`` (0 = Dmax, 1 = paper) given at ``ppi``.

    Returns ``(H, W, 3)`` uint16 RGB, or ``(H, W)`` with only the red channel.
    """
    pad = round(params.margin_mm / 25.4 * ppi)
    tone = np.pad(np.asarray(y, dtype=np.float32), pad, constant_values=1.0)
    h, w = tone.shape
    hom, size = _transform(h, w, params.dpi / ppi, params, rng)
    tone = np.asarray(
        cv2.warpPerspective(tone, hom, size, flags=cv2.INTER_LINEAR, borderValue=1.0),
        dtype=np.float32,
    )
    if params.rotate180:
        tone = np.ascontiguousarray(tone[::-1, ::-1])
    texture = np.ones_like(tone)
    if params.grain > 0:
        texture *= _grain(tone.shape, params, rng)
    if params.dust > 0:
        texture *= _dust(tone.shape, params, rng)
    n_ch = 3 if params.channels == "rgb" else 1
    planes = []
    for ch in range(n_ch):
        lo, hi = np.float32(inks.dmax[ch]), np.float32(inks.paper[ch])
        refl = np.clip((lo + (hi - lo) * tone) * texture, 0, 1)
        v = refl ** np.float32(1 / params.gamma)
        if params.noise > 0:
            v += np.float32(params.noise) * rng.standard_normal(v.shape, dtype=np.float32)
        planes.append(np.round(np.clip(v, 0, 1) * 65535).astype(np.uint16))
    return planes[0] if n_ch == 1 else np.stack(planes, axis=2)


def expected_red(y: float, params: ScanParams, inks: Inks = Inks()) -> float:
    """Encoded red value that a clean scan gives for tone ``y`` (the truth of M3 tests)."""
    lo, hi = inks.dmax[0], inks.paper[0]
    return float((lo + (hi - lo) * y) ** (1 / params.gamma))


def random_params(rng: np.random.Generator, base_dpi: float = 200.0) -> ScanParams:
    """Scan conditions of the M3 acceptance test (PLAN M3): rotation ±5°, scale ±10 %, slight
    perspective, noise, paper grain, dust, gamma 1.8–2.4; one scan in ten upside down."""
    return ScanParams(
        dpi=base_dpi * rng.uniform(0.9, 1.1),
        rotate_deg=rng.uniform(-5, 5),
        rotate180=bool(rng.random() < 0.1),
        perspective=rng.uniform(0, 0.003),
        gamma=rng.uniform(1.8, 2.4),
        noise=rng.uniform(0.002, 0.008),
        grain=rng.uniform(0, 0.04),
        dust=int(rng.integers(0, 40)),
        channels="red",
    )
