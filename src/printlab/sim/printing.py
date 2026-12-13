"""Virtual lab, M2 subset: contact print of a lab file and a simple scan (PLAN §8.2).

Not physically exact: it exists to check that the software finds what it must.
"""

from collections.abc import Callable

import cv2
import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


def film_positive(codes: NDArray[np.uint16] | NDArray[np.uint8]) -> FloatArray:
    """Value ``p'`` seen by the paper through the film, in the file's own frame."""
    gray = codes[:, :, 0] if codes.ndim == 3 else codes
    full = 65535.0 if gray.dtype == np.uint16 else 255.0
    return 1.0 - gray.astype(np.float64) / full


ExposureMap = Callable[[FloatArray, FloatArray], FloatArray]
"""Relative UV dose at print positions ``(x_mm, y_mm)``: 1 = nominal (uneven lamp, shadows)."""


def contact_print(
    codes: NDArray[np.uint16] | NDArray[np.uint8],
    ppi: float,
    response: Callable[[ArrayLike], FloatArray],
    *,
    film_flipped: bool = False,
    blur_mm: float = 0.1,
    block: float = 1.0,
    exposure: ExposureMap | None = None,
    cards: tuple[tuple[float, float, float, float], ...] = (),
) -> FloatArray:
    """Normalized print tone ``y`` (0 = Dmax, 1 = paper) in the print's frame.

    Laying the film ink side down mirrors it back; a flipped film leaves the print mirrored.
    ``block`` < 1: the densest ink still lets ``1 − block`` of the UV through (weak film).
    ``exposure``: the dose through the film is ``(1 − p') · E(x, y)``; the response sees the
    equivalent value ``1 − (1 − p') · E``.
    ``cards``: rectangles ``(x, y, w, h)`` in mm of the design frame covered by an opaque card
    during the exposure: there the paper stays white (y = 1), whatever the film.
    """
    p_eff = film_positive(codes)
    if not film_flipped:
        p_eff = p_eff[:, ::-1]
    p_eff = p_eff * block
    if exposure is not None:
        h, w = p_eff.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float64) * (25.4 / ppi)
        p_eff = np.clip(1 - (1 - p_eff) * exposure(xx, yy), 0, 1)
    y = response(p_eff)
    width_mm = p_eff.shape[1] * 25.4 / ppi
    k = ppi / 25.4
    for x_mm, y_mm, w_mm, h_mm in cards:
        if film_flipped:  # the print is the mirror image of the design
            x_mm = width_mm - x_mm - w_mm
        y[
            round(y_mm * k) : round((y_mm + h_mm) * k), round(x_mm * k) : round((x_mm + w_mm) * k)
        ] = 1.0
    sigma = blur_mm / 25.4 * ppi
    if sigma > 0.3:
        y = np.asarray(cv2.GaussianBlur(y, (0, 0), sigma), dtype=np.float64)
    return np.clip(y, 0, 1)


def scan(
    y: FloatArray,
    ppi: float,
    rng: np.random.Generator,
    *,
    dpi: float = 300,
    rotate_deg: float = 0.0,
    m_dmax: float = 0.12,
    m_paper: float = 0.85,
    gamma: float = 2.2,
    noise: float = 0.005,
    margin_mm: float = 10.0,
) -> NDArray[np.uint16]:
    """Red-channel scan: tone → reflectance, rotation and resampling, gamma, noise, 16 bit.

    ``margin_mm`` of unexposed paper surrounds the print (REF_PAPER area).
    """
    refl = m_dmax + (m_paper - m_dmax) * y
    pad = round(margin_mm / 25.4 * ppi)
    refl = np.pad(refl, pad, constant_values=m_paper)
    h, w = refl.shape
    k = dpi / ppi
    m = cv2.getRotationMatrix2D((w / 2, h / 2), rotate_deg, k)
    out_w, out_h = round(w * k), round(h * k)
    m[:, 2] += [(out_w - w) / 2, (out_h - h) / 2]
    img = cv2.warpAffine(refl, m, (out_w, out_h), flags=cv2.INTER_AREA, borderValue=m_paper)
    img = np.clip(img, 0, 1) ** (1 / gamma) + rng.normal(0, noise, img.shape)
    return np.asarray((np.clip(img, 0, 1) * 65535).round(), dtype=np.uint16)


def cover_with_card(
    codes: NDArray[np.uint16] | NDArray[np.uint8],
    ppi: float,
    x_mm: float,
    y_mm: float,
    w_mm: float,
    h_mm: float,
) -> NDArray[np.uint16] | NDArray[np.uint8]:
    """A card laid over the film during the exposure (e.g. on REF_PAPER): no UV passes, like
    full ink. The rectangle is in the design frame; the lab file is mirrored."""
    out = codes.copy()
    width = codes.shape[1]
    k = ppi / 25.4
    y0, y1 = round(y_mm * k), round((y_mm + h_mm) * k)
    x0 = width - round((x_mm + w_mm) * k)
    x1 = width - round(x_mm * k)
    out[y0:y1, x0:x1] = 0
    return out
