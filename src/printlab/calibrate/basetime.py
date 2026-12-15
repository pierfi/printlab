"""Base time from a photo (or scan) of the strip test (MATH §4, R-07, R-17).

Pure computation on an image already read and cropped to the strip area: bands, ROIs, the
relative blue ``d_k``, the criterion ``t_base = min{t_k : d_max - d_k <= delta}`` and the checks
on the photo and on the shape of the curve. No file I/O; ``printlab.basetime`` does it.

The result is a **relative** measure: ``d`` from a phone photo is not a density and is not
comparable between photos (R-17). The visual judgement on the dry strips prevails.
"""

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import curve_fit

from printlab.core.color import srgb_to_linear
from printlab.core.tonal import S_FLOOR
from printlab.model.profile import Diagnostic

FloatArray = NDArray[np.float64]
Direction = Literal["horizontal", "vertical"]
PaperSide = Literal["first", "last"]
EdgeSide = Literal["start", "end"]
Severity = Literal["info", "warning", "error"]

ROI_FRACTION: Final = 0.6
"""Central part of each band used for the reading, in both directions (R-17, decision 5)."""
BOUNDARY_SEARCH: Final = 0.15
"""A band boundary may move at most this fraction of the band width (R-17, decision 4)."""
BOUNDARY_WINDOW: Final = 0.45
"""Half-width of the window where the gradient maximum is looked for, in band widths."""
WEAK_EDGE: Final = 0.01
"""Two neighbouring bands closer than this (encoded red) give no usable edge."""
EDGE_NOISE_RATIO: Final = 4.0
"""...nor do bands whose difference is below this many times the noise of the profile."""
STRONG_EDGE: Final = 3.0
"""Only an edge this many times above the weak threshold can force the equal division; a
weaker one that cannot be placed simply follows its neighbours."""
AMBIGUOUS_RATIO: Final = 0.6
"""A second gradient peak above this fraction of the first makes the edge ambiguous."""
EDGE_FRACTION: Final = 0.15
"""Default length of the covered paper edge, as a fraction of the strip length."""
BLOCKS: Final = 4
"""The ROI is split into BLOCKS x BLOCKS blocks for the uncertainty (R-17, decision 5)."""
MAD_TO_SIGMA: Final = 1.4826
MIN_ROI_PX: Final = 2000
DELTA_FLOOR: Final = 0.02
"""Smallest ``delta``, in encoded red: ~2 L* of the red, ~0.05-0.07 D near Dmax (R-07)."""
DELTA_SIGMAS: Final = 3.0
CLIP_LOW: Final = 1 / 255
CLIP_HIGH: Final = 254 / 255
CLIP_FRACTION: Final = 0.005
UNEVEN_WARNING: Final = 0.03
UNEVEN_ERROR: Final = 0.08
EXPOSURE_RANGE: Final = (0.35, 0.97)
GLARE_FRACTION: Final = 0.02
GLARE_SIGMAS: Final = 3.0
WAIT_HOURS: Final = 24.0
MIN_BAND_PX: Final = 10
MIN_FIT_POINTS: Final = 3
HDR_CUSTOM_RENDERED: Final = frozenset({2, 3, 7})
HDR_COMPOSITE: Final = frozenset({2, 3})

SHOOTING_IT: Final = (
    "Luce diffusa e uniforme: ombra o cielo coperto, niente sole diretto, niente flash. "
    "Telefono parallelo al foglio, senza ombre del telefono. Le strisce riempiono "
    "l'inquadratura ma restano lontane dai bordi. Tieni premuto sulla striscia carta per "
    "bloccare esposizione e messa a fuoco (Blocco AE/AF). Spegni l'HDR se il telefono lo "
    "permette. Includi la striscia di carta non esposta, e se puoi un margine coperto in testa "
    "a ogni striscia. Inclina appena la luce per evitare riflessi sulla carta ruvida. Salva in "
    "JPEG ('Più compatibile') o sviluppa il RAW in TIFF 16 bit con impostazioni neutre."
)
"""Shooting instructions (R-17, decision 8), printed when the photo has warnings."""


class BasetimeError(ValueError):
    """The strip test cannot be read; the message, in Italian, says why."""


@dataclass(frozen=True)
class Box:
    """A rectangle of pixels in image coordinates: columns ``x..x+w``, rows ``y..y+h``."""

    x: int
    y: int
    w: int
    h: int

    @property
    def n_px(self) -> int:
        return self.w * self.h

    def take(self, img: NDArray[np.floating]) -> FloatArray:
        return np.asarray(img[self.y : self.y + self.h, self.x : self.x + self.w], np.float64)

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.w, self.h)


@dataclass(frozen=True)
class RoiStats:
    """Reading of one ROI on the encoded red channel (MATH §4)."""

    m: float
    """Median."""
    sigma_m: float
    """Uncertainty of the median: ``1.4826 MAD(block medians) / sqrt(16)``."""
    s: float
    """Robust spread of the pixels, ``1.4826 MAD``."""
    n_px: int
    clipped: float
    """Largest fraction of pixels at the extremes (<= 1/255 or >= 254/255) in one channel."""


def _mad(x: FloatArray) -> float:
    return float(np.median(np.abs(x - np.median(x))))


def block_sigma(red: NDArray[np.floating], blocks: int = BLOCKS) -> float:
    """``sigma_m = 1.4826 MAD(block medians) / blocks``: the uncertainty of the median of a ROI
    from the spread of its ``blocks x blocks`` sub-block medians. It sees the coating and the
    light inside the strip, which are spatially correlated, and not only the pixel noise."""
    x = np.asarray(red, dtype=np.float64)
    rows = np.array_split(np.arange(x.shape[0]), blocks)
    cols = np.array_split(np.arange(x.shape[1]), blocks)
    medians = np.array([np.median(x[np.ix_(r, c)]) for r in rows for c in cols if r.size * c.size])
    return max(MAD_TO_SIGMA * _mad(medians) / float(np.sqrt(medians.size)), float(S_FLOOR))


def roi_stats(red: NDArray[np.floating], rgb: NDArray[np.floating], box: Box) -> RoiStats:
    """Median, block uncertainty, pixel spread and clipping of one ROI."""
    r = box.take(red)
    c = box.take(rgb)
    c = c.reshape(-1, 1) if c.ndim == 2 else c.reshape(-1, c.shape[2])
    clipped = np.mean((c <= CLIP_LOW) | (c >= CLIP_HIGH), axis=0)
    return RoiStats(
        m=float(np.median(r)),
        sigma_m=block_sigma(r),
        s=MAD_TO_SIGMA * _mad(r.ravel()),
        n_px=box.n_px,
        clipped=float(np.max(clipped)),
    )


def relative_d(m: float, m_paper: float) -> float:
    """``d = 1 - m / m_paper``: how blue a strip is, 0 = paper (MATH §4)."""
    return 1.0 - m / m_paper


def sigma_relative_d(sigma_m: float, sigma_paper: float, m_paper: float) -> float:
    """First-order propagation of the two medians: ``sqrt(sigma_m^2 + sigma_p^2) / m_paper``
    (the ratio ``m / m_paper <= 1`` taken as 1, a safe bound). Equal uncertainties give
    ``sqrt(2) sigma_m / m_paper`` (R-17, decision 5)."""
    return float(np.hypot(sigma_m, sigma_paper) / m_paper)


def criterion_delta(sigma_d: float, floor: float = DELTA_FLOOR) -> float:
    """``delta = max(0.02, 3 sigma_d)`` (MATH §4, R-07 decision 2)."""
    return max(floor, DELTA_SIGMAS * sigma_d)


def base_index(d: ArrayLike, delta: float) -> int:
    """Index of ``t_base = min{t_k : d_max - d_k <= delta}``; ``d`` in increasing time order."""
    x = np.asarray(d, dtype=np.float64)
    return int(np.flatnonzero(x.max() - x <= delta)[0])


def density_approx(m: float, m_paper: float) -> float:
    """Approximate reflection density above the paper, ``-log10(lin(m) / lin(m_paper))``, with
    the inverse sRGB as linearization (``srgb_approx``, R-17 decision 3). Information only."""
    lin = srgb_to_linear(np.array([m, m_paper], dtype=np.float64))
    return float(-np.log10(max(float(lin[0]), 1e-6) / max(float(lin[1]), 1e-6)))


def d_to_density(d: float, m_paper: float) -> float:
    """Approximate density of a strip with relative blue ``d`` (inverse sRGB)."""
    return density_approx(max(1.0 - d, 1e-6) * m_paper, m_paper)


@dataclass(frozen=True)
class SaturationFit:
    """``d(t) = d_inf (1 - exp(-t / tau))``: a visual aid, never used for ``t_base`` (R-07).
    Self-masking gives a longer tail than an exponential: ``tau`` is not a property of the
    chemistry and is never reported."""

    d_inf: float
    tau_s: float

    def __call__(self, t: NDArray[np.floating]) -> FloatArray:
        return self.d_inf * (1.0 - np.exp(-np.asarray(t, dtype=np.float64) / self.tau_s))


def fit_saturation(
    t_s: ArrayLike, d: ArrayLike, sigma: ArrayLike | None = None
) -> SaturationFit | None:
    """Least-squares saturation curve through the strips; ``None`` if it does not converge."""
    t = np.asarray(t_s, dtype=np.float64)
    y = np.asarray(d, dtype=np.float64)
    if t.size < MIN_FIT_POINTS or not np.all(np.isfinite(y)):
        return None
    s = None if sigma is None else np.maximum(np.asarray(sigma, dtype=np.float64), 1e-3)
    p0 = (max(float(y.max()), 1e-3), float(np.median(t)) / 2)
    try:
        (d_inf, tau), _ = curve_fit(
            lambda x, a, b: a * (1 - np.exp(-x / b)),
            t,
            y,
            p0=p0,
            sigma=s,
            bounds=([0.0, float(t.min()) / 100], [1.5, float(t.max()) * 10]),
            maxfev=5000,
        )
    except (RuntimeError, ValueError):
        return None
    return SaturationFit(float(d_inf), float(tau))


# --- geometry ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Bands:
    """Where the bands and their ROIs are (R-17, decision 4).

    ``boundaries`` are the N + 1 band edges along the band axis, in pixels of that axis (x for
    ``horizontal``, y for ``vertical``). ``fallback``: the edges found in the photo were not
    reliable and the equal division is used (``PHOTO_GEOMETRY``).
    """

    direction: Direction
    boundaries: tuple[int, ...]
    fallback: bool
    rois: tuple[Box, ...]
    """Reading ROI of each band, band order."""
    edge_rois: tuple[Box, ...]
    """ROI on the covered paper edge of each band (empty without ``paper_edge``)."""


def _central(a: float, b: float, fraction: float) -> tuple[int, int]:
    margin = (b - a) * (1 - fraction) / 2
    lo, hi = round(a + margin), round(b - margin)
    return lo, max(hi, lo + 1)


def _canonical(img: NDArray[np.floating], direction: Direction) -> NDArray[np.floating]:
    """Bands along the columns: vertical images are transposed."""
    return img if direction == "horizontal" else np.swapaxes(img, 0, 1)


def _to_image(box: Box, direction: Direction) -> Box:
    return box if direction == "horizontal" else Box(box.y, box.x, box.h, box.w)


def _length_ranges(
    length: int, paper_edge: EdgeSide | None, edge_fraction: float
) -> tuple[tuple[int, int], tuple[int, int] | None]:
    """Rows (canonical) exposed during the test, and those of the covered edge."""
    if paper_edge is None:
        return (0, length), None
    e = round(edge_fraction * length)
    if paper_edge == "start":
        return (e, length), (0, e)
    return (0, length - e), (length - e, length)


def _edge_shift(
    profile: FloatArray, grad: FloatArray, nominal: float, width: float, noise: float
) -> float | Literal[False] | None:
    """Shift of one band edge from its nominal place: ``None`` if the two bands are too
    similar to show an edge (or a weak edge cannot be placed), ``False`` if a strong edge moved
    too far or is ambiguous."""
    n = profile.size

    def level(a: float, b: float) -> float:
        lo, hi = max(0, round(a)), min(n, round(b))
        return float(np.median(profile[lo:hi])) if hi > lo else float("nan")

    left = level(nominal - 0.75 * width, nominal - 0.25 * width)
    right = level(nominal + 0.25 * width, nominal + 0.75 * width)
    weak = max(WEAK_EDGE, EDGE_NOISE_RATIO * noise)
    if not abs(right - left) >= weak:
        return None
    failure: Literal[False] | None = False if abs(right - left) >= STRONG_EDGE * weak else None
    lo = max(0, round(nominal - BOUNDARY_WINDOW * width))
    hi = min(n, round(nominal + BOUNDARY_WINDOW * width) + 1)
    seg = grad[lo:hi]
    peak = lo + int(np.argmax(seg))
    position = peak + 0.5  # central differences: the edge lies between two pixel centres
    if abs(position - nominal) > BOUNDARY_SEARCH * width:
        return failure
    exclusion = max(3.0, 0.08 * width)
    idx = np.arange(lo, hi)
    inner = (np.abs(idx + 0.5 - nominal) <= BOUNDARY_SEARCH * width) & (
        np.abs(idx - peak) > exclusion
    )
    is_max = np.r_[False, (seg[1:-1] >= seg[:-2]) & (seg[1:-1] >= seg[2:]), False]
    rivals = seg[inner & is_max]
    if rivals.size and float(rivals.max()) > AMBIGUOUS_RATIO * float(grad[peak]):
        return failure
    return position - nominal


def locate_bands(
    red: NDArray[np.floating],
    n_bands: int,
    direction: Direction,
    *,
    paper_edge: EdgeSide | None = None,
    edge_fraction: float = EDGE_FRACTION,
) -> Bands:
    """N equal bands, each edge moved to the maximum of the gradient of the 1D profile (median
    of red along the strips) within +-15% of the band width. Edges between bands too similar to
    show one follow the shift of their neighbours. If an edge moves further or is ambiguous,
    all bands fall back to the equal division."""
    c = np.asarray(_canonical(red, direction), dtype=np.float64)
    length, across = c.shape
    width = across / n_bands
    if width < MIN_BAND_PX or length < MIN_BAND_PX:
        raise BasetimeError(
            f"immagine troppo piccola per {n_bands} bande ({c.shape[1]} × {c.shape[0]} px): "
            "ritaglia solo la zona delle strisce, a risoluzione piena."
        )
    (a, b), edge = _length_ranges(length, paper_edge, edge_fraction)
    profile = np.median(c[a:b, :], axis=0)
    grad = np.abs(np.gradient(gaussian_filter1d(profile, max(1.0, 0.02 * width), mode="nearest")))
    nominal = np.arange(n_bands + 1) * width
    noise = max(
        S_FLOOR,
        np.median(
            [
                MAD_TO_SIGMA * _mad(profile[slice(*_central(e0, e0 + width, 0.5))])
                for e0 in nominal[:-1]
            ]
        ),
    )
    shifts: dict[int, float] = {}
    fallback = False
    for j in range(1, n_bands):
        shift = _edge_shift(profile, grad, float(nominal[j]), width, noise)
        if shift is False:
            fallback = True
            break
        if shift is not None:
            shifts[j] = float(shift)
    inner = np.arange(1, n_bands)
    if fallback or not shifts:
        offsets = np.zeros(inner.size)
    else:
        known = sorted(shifts)
        offsets = np.interp(inner, known, [shifts[j] for j in known])
    edges = [0, *(round(float(nominal[j]) + float(o)) for j, o in zip(inner, offsets, strict=True))]
    edges.append(across)
    if any(e1 - e0 < MIN_BAND_PX for e0, e1 in itertools.pairwise(edges)):
        fallback = True
    if fallback:
        edges = [round(float(v)) for v in nominal]
    y0, y1 = _central(a, b, ROI_FRACTION)
    rois, edge_rois = [], []
    for e0, e1 in itertools.pairwise(edges):
        x0, x1 = _central(e0, e1, ROI_FRACTION)
        rois.append(_to_image(Box(x0, y0, x1 - x0, y1 - y0), direction))
        if edge is not None:
            ey0, ey1 = _central(edge[0], edge[1], ROI_FRACTION)
            edge_rois.append(_to_image(Box(x0, ey0, x1 - x0, ey1 - ey0), direction))
    return Bands(direction, tuple(edges), fallback, tuple(rois), tuple(edge_rois))


# --- analysis ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class BandReading:
    band: int
    time_s: float | None
    """``None`` for the paper band."""
    roi: Box
    stats: RoiStats
    edge: RoiStats | None
    """The covered paper edge of this band, if declared."""
    m_paper: float
    """The paper reference this band is divided by: its own edge, or the paper band."""
    d: float
    sigma_d: float
    density: float
    """Approximate density above the paper (inverse sRGB): information only."""
    glare: float
    """Fraction of ROI pixels brighter than the paper reference + 3 sigma."""


@dataclass(frozen=True)
class BasetimeResult:
    bands: Bands
    readings: tuple[BandReading, ...]
    """Band order, the paper band included."""
    paper_band: int
    m_paper: float
    """Paper band median (encoded red): the global reference and the exposure check."""
    sigma_d: float
    delta: float
    d_max: float
    t_base_s: float
    base_band: int
    step: float
    """``d_max - d_base``."""
    delta_density: float
    step_density: float
    uneven: float | None
    """Relative spread of the paper references, ``None`` with a single reference."""
    fit: SaturationFit | None
    diagnostics: tuple[Diagnostic, ...]

    @property
    def strips(self) -> list[BandReading]:
        """Exposed strips in increasing time order."""
        return sorted(
            (r for r in self.readings if r.time_s is not None), key=lambda r: r.time_s or 0.0
        )

    @property
    def paper(self) -> BandReading:
        return self.readings[self.paper_band]

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]


def _diag(code: str, severity: Severity, message: str) -> Diagnostic:
    return Diagnostic(code=code, severity=severity, message_it=message)


def format_time(t_s: float) -> str:
    """``120`` -> ``"2 min"``, ``90`` -> ``"1,5 min"``, ``45`` -> ``"45 s"``."""
    if t_s < 60:
        return f"{t_s:g} s".replace(".", ",")
    return f"{t_s / 60:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " min"


def _photo_checks(
    readings: Sequence[BandReading],
    paper: BandReading,
    sigma_d: float,
    *,
    bits: int,
    custom_rendered: int | None,
    composite_image: int | None,
    fallback: bool,
) -> tuple[list[Diagnostic], float | None]:
    out: list[Diagnostic] = []
    if custom_rendered in HDR_CUSTOM_RENDERED or composite_image in HDR_COMPOSITE:
        out.append(
            _diag(
                "PHOTO_HDR",
                "warning",
                "Il telefono dichiara uno scatto HDR o composto: il tone mapping locale può "
                "schiarire le strisce scure e spostare il tempo base. Spegni l'HDR e rifai la "
                "foto, se il telefono lo permette.",
            )
        )
    if bits == 8:
        out.append(
            _diag(
                "PHOTO_8BIT",
                "info",
                "Foto a 8 bit: va bene per un confronto relativo, con un po' più di rumore.",
            )
        )
    if fallback:
        out.append(
            _diag(
                "PHOTO_GEOMETRY",
                "warning",
                "Non trovo con certezza i bordi delle strisce: uso bande uguali. Controlla "
                "l'anteprima: ogni riquadro deve stare dentro la sua striscia. Se no, ritaglia "
                "meglio (--crop) o verifica il numero di tempi e la direzione.",
            )
        )
    small = [r for r in readings if r.stats.n_px < MIN_ROI_PX]
    small_edges = [r for r in readings if r.edge is not None and r.edge.n_px < MIN_ROI_PX]
    if small or small_edges:
        n = (
            min(r.stats.n_px for r in small)
            if small
            else min(r.edge.n_px for r in small_edges if r.edge is not None)
        )
        out.append(
            _diag(
                "PHOTO_SMALL_ROI",
                "warning",
                f"Zone di lettura piccole ({n} px, ne servono almeno {MIN_ROI_PX}): usa la foto "
                "a piena risoluzione e avvicina il telefono alle strisce.",
            )
        )
    paper_clipped = paper.stats.clipped > CLIP_FRACTION or any(
        r.edge is not None and r.edge.clipped > CLIP_FRACTION for r in readings
    )
    strips_clipped = [
        r for r in readings if r.time_s is not None and r.stats.clipped > CLIP_FRACTION
    ]
    if paper_clipped:
        out.append(
            _diag(
                "PHOTO_CLIPPED",
                "error",
                "Il bianco della carta è bruciato (pixel al massimo): il rapporto con la carta "
                "non vale. Blocca l'esposizione sulla striscia carta (tieni premuto) o "
                "abbassala, poi rifai la foto.",
            )
        )
    elif strips_clipped:
        out.append(
            _diag(
                "PHOTO_CLIPPED",
                "warning",
                "Alcune strisce hanno pixel al minimo o al massimo: la lettura è meno sicura. "
                "Rifai la foto con luce diffusa ed esposizione bloccata sulla carta.",
            )
        )
    lo, hi = EXPOSURE_RANGE
    if not lo <= paper.stats.m <= hi:
        what = "scura" if paper.stats.m < lo else "chiara"
        out.append(
            _diag(
                "PHOTO_EXPOSURE",
                "warning",
                f"Foto troppo {what}: la carta vale {paper.stats.m:.2f} nel rosso (bene tra "
                f"{lo:.2f} e {hi:.2f}). Blocca l'esposizione sulla striscia carta.",
            )
        )
    refs = [paper.stats.m] + [r.edge.m for r in readings if r.edge is not None]
    uneven: float | None = None
    if len(refs) > 1:
        uneven = float((max(refs) - min(refs)) / np.median(refs))
        if uneven > UNEVEN_WARNING:
            out.append(
                _diag(
                    "PHOTO_UNEVEN",
                    "error" if uneven > UNEVEN_ERROR else "warning",
                    f"Luce non uniforme: i riferimenti carta differiscono del {uneven:.0%}. Il "
                    "margine coperto compensa il gradiente tra le strisce, non quello lungo le "
                    "strisce: rifai la foto in luce diffusa, senza ombre.",
                )
            )
    else:
        out.append(
            _diag(
                "PHOTO_SINGLE_PAPER",
                "info",
                "Un solo riferimento carta: il tool non può controllare l'uniformità della "
                "luce. Se puoi, tieni coperto un margine in testa a tutte le strisce "
                "(--paper-edge).",
            )
        )
    if sigma_d > DELTA_FLOOR / DELTA_SIGMAS:
        out.append(
            _diag(
                "PHOTO_NOISY",
                "warning",
                f"Strisce poco uniformi (σ_d = {sigma_d:.3f}): la soglia δ si allarga e il "
                "tempo base è meno preciso. Cause: stesura irregolare, trama della carta in "
                "luce radente, foto rumorosa.",
            )
        )
    glare = [r for r in readings if r.time_s is not None and r.glare > GLARE_FRACTION]
    if glare:
        times = ", ".join(format_time(r.time_s or 0) for r in glare)
        out.append(
            _diag(
                "PHOTO_GLARE",
                "warning",
                f"Riflessi sulle strisce ({times}): punti più chiari della carta. Cambia "
                "l'angolo della luce o del telefono e rifai la foto.",
            )
        )
    return out, uneven


def _shape_checks(
    t: FloatArray,
    d: FloatArray,
    k_base: int,
    delta: float,
    *,
    hours_since_wash: float | None,
    peroxide: bool | None,
) -> list[Diagnostic]:
    out: list[Diagnostic] = []
    if d.size >= 2 and d[-1] - d[-2] > delta:
        out.append(
            _diag(
                "BASETIME_NOT_REACHED",
                "warning",
                "Massimo non raggiunto: l'ultima striscia è ancora più blu della precedente. "
                "Allunga i tempi (ad esempio fino a 16-20 min) e rifai il test.",
            )
        )
    elif k_base == 0:
        out.append(
            _diag(
                "BASETIME_ALL_SATURATED",
                "warning",
                "Già la prima striscia è al massimo: il tempo base può essere più corto. "
                "Accorcia i tempi (parti da 1-2 min) e rifai il test.",
            )
        )
    running = np.maximum.accumulate(d[k_base:])
    drop = float(np.max(running - d[k_base:]))
    if drop > delta:
        out.append(
            _diag(
                "PHOTO_NONMONOTONIC",
                "warning",
                f"Dopo il tempo base la curva cala di {drop:.3f} (più di δ): ossidazione "
                "incompleta (foto troppo presto), riflessi, gradiente di luce o tone mapping "
                "locale. Il tool non sceglie: guarda le strisce asciutte dopo 24 h.",
            )
        )
    if not peroxide and hours_since_wash is not None and hours_since_wash < WAIT_HOURS:
        out.append(
            _diag(
                "BASETIME_TOO_EARLY",
                "warning",
                f"Foto {hours_since_wash:g} h dopo il lavaggio, senza perossido: il blu continua "
                "a scurirsi per ossidazione. Aspetta almeno 24 h (meglio 48) e rifai la foto.",
            )
        )
    return out


def analyze_strips(
    img: NDArray[np.floating],
    times_s: Sequence[float],
    *,
    paper: PaperSide,
    direction: Direction,
    paper_edge: EdgeSide | None = None,
    edge_fraction: float = EDGE_FRACTION,
    bits: int = 8,
    custom_rendered: int | None = None,
    composite_image: int | None = None,
    hours_since_wash: float | None = None,
    peroxide: bool | None = None,
) -> BasetimeResult:
    """Read a strip test (MATH §4).

    ``img``: ``(H, W, 3)`` RGB or ``(H, W)`` grey, encoded values in ``[0, 1]``, already cropped
    to the strip area. ``times_s``: exposure times in band order, without the paper band;
    ``paper``: the unexposed band is the first or the last. ``direction``: ``horizontal`` =
    strips side by side from left to right, ``vertical`` = from top to bottom.
    """
    times = np.asarray(times_s, dtype=np.float64)
    if times.size < 2:
        raise BasetimeError("servono almeno due tempi (--times).")
    if np.any(times <= 0) or np.unique(times).size != times.size:
        raise BasetimeError("i tempi devono essere positivi e tutti diversi.")
    if not 0 < edge_fraction < 0.5:
        raise BasetimeError("la frazione del margine coperto deve stare tra 0 e 0,5.")
    x = np.asarray(img, dtype=np.float64)
    red = x if x.ndim == 2 else x[:, :, 0]
    n = times.size + 1
    bands = locate_bands(red, n, direction, paper_edge=paper_edge, edge_fraction=edge_fraction)
    paper_band = 0 if paper == "first" else n - 1
    band_times: list[float | None] = list(times.tolist())
    band_times.insert(paper_band, None)

    stats = [roi_stats(red, x, box) for box in bands.rois]
    edges: list[RoiStats | None] = (
        [roi_stats(red, x, box) for box in bands.edge_rois] if bands.edge_rois else [None] * n
    )
    p = stats[paper_band]
    if p.m <= 0:
        raise BasetimeError("la banda della carta è nera: controlla il ritaglio e --paper.")
    readings: list[BandReading] = []
    for k in range(n):
        ref = edges[k] or p
        if ref.m <= 0:
            raise BasetimeError("il margine coperto è nero: controlla --paper-edge e il ritaglio.")
        st = stats[k]
        own_paper = k == paper_band and edges[k] is None
        glare = float(np.mean(bands.rois[k].take(red) > ref.m + GLARE_SIGMAS * ref.s))
        readings.append(
            BandReading(
                band=k,
                time_s=band_times[k],
                roi=bands.rois[k],
                stats=st,
                edge=edges[k],
                m_paper=ref.m,
                d=0.0 if own_paper else relative_d(st.m, ref.m),
                sigma_d=sigma_relative_d(st.sigma_m, ref.sigma_m, ref.m),
                density=0.0 if own_paper else density_approx(st.m, ref.m),
                glare=glare,
            )
        )
    strips = sorted((r for r in readings if r.time_s is not None), key=lambda r: r.time_s or 0.0)
    t = np.array([r.time_s for r in strips], dtype=np.float64)
    d = np.array([r.d for r in strips], dtype=np.float64)
    if float(np.median(d)) < 0:
        raise BasetimeError(
            "la banda indicata come carta è più scura delle strisce: controlla --paper "
            "(first/last), --direction e l'ordine dei tempi."
        )
    sigma_d = float(np.median([r.sigma_d for r in strips]))
    delta = criterion_delta(sigma_d)
    k_base = base_index(d, delta)
    d_max = float(d.max())
    step = d_max - float(d[k_base])

    diagnostics, uneven = _photo_checks(
        readings,
        readings[paper_band],
        sigma_d,
        bits=bits,
        custom_rendered=custom_rendered,
        composite_image=composite_image,
        fallback=bands.fallback,
    )
    diagnostics += _shape_checks(
        t, d, k_base, delta, hours_since_wash=hours_since_wash, peroxide=peroxide
    )
    return BasetimeResult(
        bands=bands,
        readings=tuple(readings),
        paper_band=paper_band,
        m_paper=p.m,
        sigma_d=sigma_d,
        delta=delta,
        d_max=d_max,
        t_base_s=float(t[k_base]),
        base_band=strips[k_base].band,
        step=step,
        delta_density=d_to_density(d_max, p.m) - d_to_density(d_max - delta, p.m),
        step_density=d_to_density(d_max, p.m) - d_to_density(d_max - step, p.m),
        uneven=uneven,
        fit=fit_saturation(t, d, [r.sigma_d for r in strips]),
        diagnostics=tuple(diagnostics),
    )
