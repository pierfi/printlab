"""R-03 benchmark: ArUco markers through a simulated contact print and scan.

Run: uv run python docs/research/scripts/r03_aruco_benchmark.py
Deterministic (fixed seeds). Synthetic data only.
"""

import cv2
import numpy as np

DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def detector(thresh_constant: float = 7.0) -> cv2.aruco.ArucoDetector:
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.adaptiveThreshConstant = thresh_constant
    return cv2.aruco.ArucoDetector(DICT, params)


DET_DEFAULT = detector()
DET_TUNED = detector(thresh_constant=3.0)


def stretch(img_u8: np.ndarray) -> np.ndarray:
    """Percentile contrast stretch (0.5 %-99.5 %) to the full 8-bit range."""
    lo, hi = np.percentile(img_u8, (0.5, 99.5))
    if hi <= lo:
        return img_u8
    return np.clip((img_u8.astype(np.float64) - lo) * 255 / (hi - lo), 0, 255).astype(np.uint8)


def preprocess(img_u8: np.ndarray, denoise_px: float = 2.0) -> np.ndarray:
    """Denoise (Gaussian, sigma in scan pixels) then stretch contrast."""
    return stretch(cv2.GaussianBlur(img_u8, (0, 0), denoise_px))


def detect(img_u8: np.ndarray, *, tuned: bool = True) -> list[int]:
    if tuned:
        _, ids, _ = DET_TUNED.detectMarkers(preprocess(img_u8))
    else:
        _, ids, _ = DET_DEFAULT.detectMarkers(img_u8)
    return [] if ids is None else sorted(int(i) for i in ids.ravel())


def marker_canvas(marker_id: int, side_mm: float, quiet_mm: float, ppi: float) -> np.ndarray:
    """Positive design: 1 = white paper, 0 = full blue. Marker centred in a quiet zone."""
    px = round(side_mm / 25.4 * ppi)
    q = round(quiet_mm / 25.4 * ppi)
    m = cv2.aruco.generateImageMarker(DICT, marker_id, px).astype(np.float64) / 255
    return np.pad(m, q, constant_values=1.0)


def simulate(
    pos: np.ndarray,
    ppi: float,
    rng: np.random.Generator,
    *,
    blur_mm: float,
    rot_deg: float,
    scale: float,
    dmax: float,
    paper: float,
    noise: float,
    texture: float,
    gamma: float,
    scan_dpi: float = 600,
) -> np.ndarray:
    """Contact print (blur) -> blue tone in the red channel -> scan (geometry, gamma, noise)."""
    sigma = blur_mm / 25.4 * ppi
    img = cv2.GaussianBlur(pos, (0, 0), sigma) if sigma > 0 else pos
    tone = dmax + (paper - dmax) * img
    # paper texture: low-frequency multiplicative mottling
    h, w = tone.shape
    tex = cv2.GaussianBlur(rng.normal(0, 1, (h, w)), (0, 0), 3) * texture
    tone = np.clip(tone * (1 + tex), 0, 1)
    k = scan_dpi / ppi * scale
    m = cv2.getRotationMatrix2D((w / 2, h / 2), rot_deg, k)
    m[:, 2] += [(w * k - w) / 2, (h * k - h) / 2]
    out = cv2.warpAffine(
        tone, m, (int(w * k), int(h * k)), flags=cv2.INTER_LINEAR, borderValue=paper
    )
    out = np.clip(out ** (1 / gamma) + rng.normal(0, noise, out.shape), 0, 1)
    return (out * 255).round().astype(np.uint8)


def mirror_study() -> None:
    clean = [
        i
        for i in range(50)
        if not detect((np.fliplr(marker_canvas(i, 20, 5, 360)) * 255).astype(np.uint8))
    ]
    print(f"IDs whose mirror image is NOT decoded as any marker: {len(clean)}/50 -> {clean}")
    for i in range(4):
        got = detect((np.fliplr(marker_canvas(i, 20, 5, 360)) * 255).astype(np.uint8))
        print(f"  id {i} mirrored -> {got}")


def size_study(ids: list[int], trials: int = 40) -> None:
    print(
        "harsh case: blur 0.25 mm, linear tones 0.45-0.80, gamma 1.8-2.4, texture 4 %, noise 3 %,"
    )
    print("rotation +-5 deg, scale +-10 %. Success = exactly the right id.")
    print("side_mm  default detector   denoise 2px + stretch + threshConstant 3")
    for side in (4, 6, 8, 10, 15, 20):
        res = []
        for tuned in (False, True):
            rng = np.random.default_rng(3)
            res.append(_trials(ids, side, trials, rng, tuned))
        print(f"  {side:5.0f}   {res[0]:>3}/{trials}            {res[1]:>3}/{trials}")


def _trials(ids: list[int], side: float, trials: int, rng: np.random.Generator, tuned: bool) -> int:
    ok = 0
    if True:
        for t in range(trials):
            mid = ids[t % len(ids)]
            pos = marker_canvas(mid, side, quiet_mm=max(3.0, side / 4), ppi=360)
            img = simulate(
                pos,
                360,
                rng,
                blur_mm=0.25,
                rot_deg=rng.uniform(-5, 5),
                scale=rng.uniform(0.9, 1.1),
                dmax=0.45,
                paper=0.80,
                noise=0.03,
                texture=0.04,
                gamma=rng.uniform(1.8, 2.4),
            )
            ok += detect(img, tuned=tuned) == [mid]
    return ok


if __name__ == "__main__":
    mirror_study()
    size_study([0, 1, 2, 3])
