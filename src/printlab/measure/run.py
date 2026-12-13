"""From a scan in memory to the readings of every zone of the sheet (MATH §3).

No file I/O here: ``printlab.experiment`` reads the scan and writes the results.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Final, Literal

import numpy as np
from numpy.typing import NDArray

from printlab.measure.detect import (
    MAX_REPROJECTION_MM,
    SCALE_TOLERANCE,
    SheetLocation,
    locate_from_corners,
    locate_sheet,
)
from printlab.measure.sample import (
    CONTAMINATED_WEIGHT_FACTOR,
    ROI_FRACTION,
    RectMM,
    SamplingError,
    contaminated,
    sample_patch,
)
from printlab.measure.spaces import full_scale, linearization, measurement_channel
from printlab.model.common import MeasurementSpace
from printlab.model.layout import Patch, SheetLayout
from printlab.model.measurement import (
    Detection,
    Reading,
    ReadingFlag,
    ReadingKind,
    ScanInfo,
    SheetMeasurements,
)

UNIFORMITY_SEGMENTS: Final = 10
"""The UNIFORMITY strip is read as this many equal segments along x (MATH §2.4)."""

_MEASURED_KINDS: Final[dict[str, ReadingKind]] = {
    "wedge": "wedge",
    "ref_dmax": "ref_dmax",
    "ref_ink": "ref_ink",
    "ref_paper": "ref_paper",
}
PAPER_EXPOSED_RATIO: Final = 0.5
"""REF_PAPER closer to REF_DMAX than this fraction of the DMAX→INK span → it was not covered."""


@dataclass(frozen=True)
class Zone:
    id: str
    kind: ReadingKind
    rect: RectMM
    wedge: Literal["A", "B"] | None = None
    index: int | None = None
    p: float | None = None
    p_written: float | None = None


@dataclass
class SheetReadings:
    location: SheetLocation
    readings: list[Reading]
    zones: list[Zone]
    warnings: list[str] = field(default_factory=list)


def _rect(patch: Patch) -> RectMM:
    r = patch.rect
    return RectMM(r.x_mm, r.y_mm, r.w_mm, r.h_mm)


def zones(layout: SheetLayout, paper: RectMM | None = None) -> list[Zone]:
    """Every zone to measure: wedge steps, references, uniformity segments, paper. ``paper``,
    if given, replaces the sheet's own REF_PAPER zone (e.g. a paper margin outside the film)."""
    out: list[Zone] = []
    for patch in layout.patches:
        if patch.kind == "ref_paper" and paper is not None:
            continue
        if patch.kind in _MEASURED_KINDS:
            out.append(
                Zone(
                    patch.id,
                    _MEASURED_KINDS[patch.kind],
                    _rect(patch),
                    patch.wedge,
                    patch.index,
                    patch.p,
                    patch.p_written,
                )
            )
        elif patch.kind == "uniformity":
            r = _rect(patch)
            seg = r.w / UNIFORMITY_SEGMENTS
            for k in range(UNIFORMITY_SEGMENTS):
                out.append(
                    Zone(
                        f"{patch.id}.{k}",
                        "uniformity",
                        RectMM(r.x + k * seg, r.y, seg, r.h),
                        index=k,
                        p=patch.p,
                        p_written=patch.p_written,
                    )
                )
    if paper is not None:
        out.append(Zone("REF_PAPER", "ref_paper", paper))
    return out


def locate(
    detect_channel: NDArray[np.generic],
    dpi: float,
    layout: SheetLayout,
    *,
    corners: NDArray[np.float64] | None = None,
    flipped: bool = False,
) -> tuple[SheetLocation, list[str]]:
    """Automatic detection, or the manual fallback when ``corners`` are given; plus warnings."""
    warnings: list[str] = []
    if corners is not None:
        loc = locate_from_corners(corners, dpi, layout, flipped=flipped)
        warnings.append(
            "Foglio posizionato con 4 punti inseriti a mano: controlla l'overlay, l'errore di "
            "riproiezione non è calcolabile."
        )
    else:
        loc = locate_sheet(detect_channel, dpi, layout)
        if loc.reprojection_mm is not None and loc.reprojection_mm > MAX_REPROJECTION_MM:
            warnings.append(
                f"Errore di riproiezione dei marker {loc.reprojection_mm:.2f} mm (> "
                f"{MAX_REPROJECTION_MM} mm): scansione deformata o marker letto male. "
                "Controlla l'overlay."
            )
    if loc.flipped:
        warnings.append(
            "La stampa è specchiata: la pellicola era appoggiata dal lato sbagliato "
            "(FILM_FLIPPED). Le misure sono valide ma il contatto può essere stato morbido."
        )
    if abs(loc.scale_ratio - 1) > SCALE_TOLERANCE:
        warnings.append(
            f"La scala misurata è {loc.scale_ratio:.3f} volte quella attesa dai dpi dichiarati: "
            "dpi del file sbagliati, scansione ridimensionata o pellicola stampata non al 100 %."
        )
    return loc, warnings


def measure_sheet(
    image: NDArray[np.floating],
    dpi: float,
    layout: SheetLayout,
    *,
    space: MeasurementSpace = "red",
    detect_channel: NDArray[np.generic] | None = None,
    corners: NDArray[np.float64] | None = None,
    flipped: bool = False,
    paper: RectMM | None = None,
    allow_provisional: bool = False,
    roi_fraction: float = ROI_FRACTION,
) -> SheetReadings:
    """Locate the sheet and read every zone. ``image`` is the scan in ``[0, 1]``, gray
    ``(H, W)`` or RGB ``(H, W, 3)``; ``detect_channel`` defaults to its red (or gray) channel.

    Raises ``LookupError`` if the sheet cannot be located, ``SamplingError`` if a zone falls
    outside the scan.
    """
    if detect_channel is None:
        detect_channel = image if image.ndim == 2 else image[:, :, 0]
    loc, warnings = locate(detect_channel, dpi, layout, corners=corners, flipped=flipped)
    channel = measurement_channel(image, space, allow_provisional=allow_provisional)
    scale = full_scale(space)
    todo = zones(layout, paper)
    stats = []
    for z in todo:
        try:
            stats.append(
                sample_patch(
                    channel, z.rect, loc.to_px, fraction=roi_fraction, full_scale=scale, name=z.id
                )
            )
        except SamplingError:
            if z.kind == "ref_paper":
                raise SamplingError(
                    "REF_PAPER: la zona del margine di carta indicata cade fuori dalla scansione"
                ) from None
            raise
    dirty = contaminated(np.array([st.s for st in stats]), np.array([st.outliers for st in stats]))
    readings: list[Reading] = []
    for z, st, bad in zip(todo, stats, dirty, strict=True):
        flags: list[ReadingFlag] = []
        if bad:
            flags.append("contaminated")
        if st.clipped:
            flags.append("clipped")
        readings.append(
            Reading(
                id=z.id,
                kind=z.kind,
                wedge=z.wedge,
                index=z.index,
                p=z.p,
                p_written=z.p_written,
                x_mm=z.rect.center[0],
                m=st.m,
                s=st.s,
                n=st.n,
                w=st.w * (CONTAMINATED_WEIGHT_FACTOR if bad else 1.0),
                flags=flags,
            )
        )
    n_dirty = sum("contaminated" in r.flags for r in readings)
    if n_dirty:
        names = ", ".join(r.id for r in readings if "contaminated" in r.flags)
        warnings.append(
            f"{n_dirty} zone con dispersione anomala (polvere, graffi, macchie?): {names}. "
            "Restano nelle misure con un quarto del peso; controllale nell'overlay."
        )
    clipped = [r.id for r in readings if "clipped" in r.flags]
    if clipped:
        warnings.append(
            "Valori saturati (0 o fondo scala) in: " + ", ".join(clipped) + ". Possibile "
            "correzione automatica dello scanner: chiedi una scansione senza correzioni."
        )
    by_kind = {r.kind: r for r in readings if r.kind.startswith("ref_")}
    paper_r, dmax_r, ink_r = (by_kind.get(k) for k in ("ref_paper", "ref_dmax", "ref_ink"))
    if paper_r is None:
        warnings.append(
            "Manca la zona del bianco carta (REF_PAPER): la normalizzazione userà REF_INK, che "
            "non è il bianco vero della carta (MATH §3.4)."
        )
    elif dmax_r is not None and ink_r is not None and ink_r.m != dmax_r.m:
        ratio = (paper_r.m - dmax_r.m) / (ink_r.m - dmax_r.m)
        if ratio < PAPER_EXPOSED_RATIO:
            warnings.append(
                "REF_PAPER è quasi blu come REF_DMAX: il riquadro non era coperto dal cartoncino "
                "durante l'esposizione. Il bianco carta non è misurabile: la normalizzazione userà "
                "REF_INK."
            )
    return SheetReadings(loc, readings, todo, warnings)


def to_measurements(
    result: SheetReadings,
    layout: SheetLayout,
    *,
    experiment_id: str,
    space: MeasurementSpace,
    scan: ScanInfo,
    created: datetime,
    tool_version: str,
    warnings: list[str] | None = None,
    roi_fraction: float = ROI_FRACTION,
) -> SheetMeasurements:
    """The ``measurements.json`` model of one measured sheet."""
    loc = result.location
    return SheetMeasurements(
        experiment_id=experiment_id,
        sheet_id=layout.sheet_id,
        created=created,
        tool_version=tool_version,
        layout_sha256=layout.design_sha256 or "0" * 64,
        space=space,
        linearization=linearization(space),
        roi_fraction=roi_fraction,
        scan=scan,
        detection=Detection(
            method=loc.method,
            flipped=loc.flipped,
            reprojection_mm=loc.reprojection_mm,
            scale_ratio=loc.scale_ratio,
            homography=loc.homography.tolist(),
        ),
        readings=result.readings,
        warnings=(warnings or []) + result.warnings,
    )
