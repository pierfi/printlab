"""Measurements → normalized tones → monotone response → correction curve (MATH §3.4, §5-§7, §9).

Pure computation on a ``SheetMeasurements``: no file I/O. ``printlab.experiment`` writes the
profile and the report.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.core.metrics import (
    Plateau,
    QualityMetrics,
    find_plateaus,
    pair_noise_sigma,
    quality,
    usable_range,
    useful_levels_8bit,
)
from printlab.core.target import LINEAR, TargetSpec
from printlab.core.tonal import (
    S_FLOOR,
    Lut,
    Response,
    fit_response,
    invert,
    merge_duplicates,
    normalize,
)
from printlab.model.common import MeasurementSpace
from printlab.model.measurement import Reading, SheetMeasurements

FloatArray = NDArray[np.float64]

PAPER_EXPOSED_RATIO: Final = 0.5
"""REF_PAPER closer to REF_DMAX than this fraction of the DMAX→INK span was not covered."""
ACTIVE_Y: Final = (0.05, 0.95)
"""Steps whose tone is in this range respond to the light; saturated ones do not."""
MIN_PAIRS: Final = 5


class FitError(ValueError):
    """The measurements cannot give a curve (message in Italian)."""


def orientation(space: MeasurementSpace) -> float:
    """+1 if larger ``m`` means lighter (red, luma, lstar), −1 for density (MATH §3.3)."""
    return -1.0 if space == "density" else 1.0


@dataclass(frozen=True)
class References:
    """Raw references in the measurement space, and which white the normalization uses."""

    m_dmax: float
    m_ink: float
    m_paper: float | None
    """The REF_PAPER reading, also when it was not covered (then it is not used)."""
    paper_source: Literal["ref_paper", "ref_ink"]
    paper_exposed: bool

    @property
    def m_white(self) -> float:
        """The white of the normalization (MATH §3.4)."""
        return (
            self.m_paper
            if self.paper_source == "ref_paper" and self.m_paper is not None
            else self.m_ink
        )


def references(meas: SheetMeasurements) -> References:
    dmax, ink, paper = (meas.reference(k) for k in ("ref_dmax", "ref_ink", "ref_paper"))
    if dmax is None or ink is None:
        raise FitError(
            "mancano le letture REF_DMAX o REF_INK: rifai la misura con 'printlab measure'."
        )
    sign = orientation(meas.space)
    if sign * (ink.m - dmax.m) <= 0:
        raise FitError(
            "REF_INK non è più chiaro di REF_DMAX: la stampa non ha contrasto utile (esposizione, "
            "chimica o pellicola sbagliata) oppure la scansione è stata invertita."
        )
    exposed = False
    source: Literal["ref_paper", "ref_ink"] = "ref_ink"
    if paper is not None:
        ratio = (paper.m - dmax.m) / (ink.m - dmax.m)
        exposed = ratio < PAPER_EXPOSED_RATIO
        if not exposed:
            source = "ref_paper"
    return References(
        m_dmax=dmax.m,
        m_ink=ink.m,
        m_paper=None if paper is None else paper.m,
        paper_source=source,
        paper_exposed=exposed,
    )


@dataclass(frozen=True)
class NormalizedReading:
    reading: Reading
    y: float
    """Normalized tone, clipped to ``[0, 1]``."""
    y_raw: float
    suspicious: bool

    @property
    def p(self) -> float:
        """The step value of a wedge reading (MATH §2.1)."""
        if self.reading.p is None:
            raise ValueError(f"{self.reading.id} has no step value")
        return self.reading.p


@dataclass(frozen=True)
class WedgeFit:
    measurements: SheetMeasurements
    refs: References
    sign: float
    sigma: float
    """Noise of one step reading in ``y`` units (MATH §5.3)."""
    sigma_source: str
    """``A/B`` (repeatability of the dual wedge) or ``pixel`` (fallback)."""
    readings: list[NormalizedReading]
    """Wedge readings, A then B, by step index."""
    uniformity: list[NormalizedReading]
    p_codes: FloatArray
    y_merged: FloatArray
    """A and B merged per step (weighted mean, MATH §2.4): the measured wedge."""
    response: Response
    target: TargetSpec
    lut: Lut
    plateaus: list[Plateau]
    measured: QualityMetrics
    """The measured wedge against the target (before correction)."""
    predicted: QualityMetrics
    """``f(c(p))`` against the target: what the correction should give if the chain is stable."""
    usable_range: float
    levels_8bit: int

    def y_of(self, kind: str) -> float:
        r = self.measurements.reference(kind)  # type: ignore[arg-type]
        if r is None:
            raise KeyError(kind)
        return self._norm(r.m)[0]

    def _norm(self, m: float) -> tuple[float, float]:
        n = normalize([self.sign * m], self.sign * self.refs.m_dmax, self.sign * self.refs.m_white)
        raw = (m - self.refs.m_dmax) / (self.refs.m_white - self.refs.m_dmax)
        return float(n.y[0]), float(raw)


def _normalized(readings: list[Reading], sign: float, refs: References) -> list[NormalizedReading]:
    if not readings:
        return []
    m = np.array([r.m for r in readings])
    n = normalize(sign * m, sign * refs.m_dmax, sign * refs.m_white)
    raw = (m - refs.m_dmax) / (refs.m_white - refs.m_dmax)
    return [
        NormalizedReading(r, float(y), float(yr), bool(sus))
        for r, y, yr, sus in zip(readings, n.y, raw, n.suspicious, strict=True)
    ]


def reading_noise(
    readings: list[NormalizedReading], span: float, slope: Callable[[FloatArray], FloatArray]
) -> tuple[float, str]:
    """Noise of one step reading in ``y`` units (MATH §5.3), and how it was estimated.

    With the dual wedge every step is read twice, far apart on the sheet: the differences
    ``u_i = y_i^A − y_i^B``, once the lamp gradient is removed (``core.metrics.pair_noise_sigma``,
    regressor ``Δx_i (1 − p_i) f'(p_i)``), measure the repeatability of a reading, coating and
    paper included. Only steps that respond to the light are used. The floor is the 8-bit
    quantization noise ``s_floor / span``. Without enough pairs: the pixel noise
    ``median(s_i) / span``, much larger (a median of thousands of pixels is far steadier than
    one pixel).
    """
    floor = S_FLOOR / span
    by = {(nr.reading.wedge, nr.reading.index): nr for nr in readings}
    rows = []
    for (wedge, i), a in by.items():
        b = by.get(("B", i))
        if wedge != "A" or b is None:
            continue
        if ACTIVE_Y[0] <= (a.y + b.y) / 2 <= ACTIVE_Y[1]:
            rows.append((a.reading.x_mm - b.reading.x_mm, a.p, a.y - b.y))
    if rows:
        dx, p, u = np.array(rows).T
        sigma = pair_noise_sigma(dx * (1 - p) * slope(p), u, floor, min_pairs=MIN_PAIRS)
        if sigma is not None:
            return sigma, "A/B"
    s = float(np.median([nr.reading.s for nr in readings]))
    return max(s / span, floor), "pixel"


def response_slope(response: Response, h: float = 0.01) -> Callable[[FloatArray], FloatArray]:
    """``f'(p)`` by central differences (one-sided at the ends)."""

    def d(p: FloatArray) -> FloatArray:
        lo, hi = np.clip(p - h, 0, 1), np.clip(p + h, 0, 1)
        return (response(hi) - response(lo)) / (hi - lo)

    return d


def fit_measurements(meas: SheetMeasurements, target: TargetSpec = LINEAR) -> WedgeFit:
    """The whole of MATH §3.4 → §7 on one measured sheet: A and B readings stay separate and
    are merged only as input of the fit, with their weights (MATH §2.4, §5.2)."""
    a, b = meas.wedge("A"), meas.wedge("B")
    if not a:
        raise FitError("le misure non contengono la scala A.")
    if b and [r.p for r in a] != [r.p for r in b]:
        raise FitError("le scale A e B non hanno gli stessi gradini.")
    refs = references(meas)
    sign = orientation(meas.space)
    wedge = a + b
    readings = _normalized(wedge, sign, refs)
    p = np.array([nr.p for nr in readings], dtype=np.float64)
    y = np.array([nr.y for nr in readings])
    w = np.array([nr.reading.w for nr in readings])
    response = fit_response(p, y, w)
    span = abs(refs.m_white - refs.m_dmax)
    sigma, sigma_source = reading_noise(readings, span, response_slope(response))
    p_codes, y_merged, _ = merge_duplicates(p, y, w)
    lut = invert(response, target)
    predicted_y = response(lut(p_codes))
    return WedgeFit(
        measurements=meas,
        refs=refs,
        sign=sign,
        sigma=sigma,
        sigma_source=sigma_source,
        readings=readings,
        uniformity=_normalized(meas.uniformity(), sign, refs),
        p_codes=p_codes,
        y_merged=y_merged,
        response=response,
        target=target,
        lut=lut,
        plateaus=find_plateaus(response.p_nodes, response.y_hat, sigma),
        measured=quality(p_codes, y_merged, target, sigma),
        predicted=quality(p_codes, predicted_y, target, sigma),
        usable_range=usable_range(response.y_hat),
        levels_8bit=useful_levels_8bit(lut),
    )
