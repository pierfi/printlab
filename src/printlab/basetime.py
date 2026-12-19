"""Step 3 on disk: the strip test photo, its reading and the base time (MATH §4, R-07, R-17).

The photo is read with the guarded reader of M5 and copied into ``03_basetime/``; the original
is never touched. Outputs: ``basetime.json`` (``printlab.basetime/1``), a control preview and a
self-contained HTML report. ``save`` writes the base time in the manifest and closes step 3.
"""

import math
import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Final

import numpy as np

from printlab.calibrate.basetime import (
    DELTA_FLOOR,
    EDGE_FRACTION,
    ROI_FRACTION,
    BasetimeError,
    BasetimeResult,
    Direction,
    EdgeSide,
    PaperSide,
    analyze_strips,
    format_time,
)
from printlab.experiment import (
    BASETIME_FOLDER,
    ExperimentError,
    load_manifest,
    mark_step,
    record_file,
    save_manifest,
)
from printlab.io.exif import ExifInfo, read_exif, sniff_format
from printlab.io.hashing import sha256_file
from printlab.io.images import MAX_INPUT_PIXELS, ImageReadError, Photo, read_photo
from printlab.model.basetime import (
    BandGeometry,
    BandReadingModel,
    BasetimeRecord,
    BasetimeSource,
    Criterion,
    IndicativeFit,
    PhotoExifSummary,
)
from printlab.report.basetime import preview_png, render_basetime_report
from printlab.version import __version__

BASETIME_FILE: Final = "basetime.json"
PREVIEW_FILE: Final = "basetime_preview.png"
REPORT_FILE: Final = "basetime_report.html"
STEP: Final = "3"

Crop = tuple[int, int, int, int]


@dataclass(frozen=True)
class BasetimeOutputs:
    folder: Path
    photo: Path
    json_path: Path
    preview: Path
    report: Path
    record: BasetimeRecord
    saved: bool
    """The base time went into the manifest (``save`` asked and no error in the photo)."""
    kept_s: float | None = None
    """A base time already in the manifest, from an earlier reading or set by hand, left as it
    is because this reading was not saved: it is not the one in ``basetime.json``."""
    exposure_set: bool = False
    """The saved base time also went into the chain as the exposure of the scale (step 4): the
    exposure was empty, or it was the previous base time."""
    exposure_kept_s: float | None = None
    """An exposure already in the chain, different from both the saved and the previous base
    time, left as it is: it does not come from a reading, so only the user changes it."""


def _now() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def photo_destination(exp_folder: Path, photo: Path) -> Path:
    """Where the photo is kept. A different file already stored under the same name is
    refused: inputs are never replaced."""
    if not photo.is_file():
        raise ExperimentError(f"foto non trovata: {photo}")
    dest = exp_folder / BASETIME_FOLDER / photo.name
    replaced = dest.exists() and photo.resolve() != dest.resolve()
    if replaced and sha256_file(dest) != sha256_file(photo):
        raise ExperimentError(
            f"{dest} esiste già con un contenuto diverso: le foto non si sovrascrivono. "
            "Rinomina il nuovo file."
        )
    return dest


def _read(photo: Path, max_pixels: int) -> Photo:
    fmt = sniff_format(photo)
    if fmt in ("HEIF", "DNG"):
        raise ExperimentError(
            f"{photo.name}: formato {fmt} non accettato. Esporta in JPEG, oppure sviluppa il "
            "RAW in TIFF 16 bit con impostazioni neutre: nessun auto-tono, nessun contrasto "
            "locale, nessuna nitidezza (R-17)."
        )
    try:
        return read_photo(photo, max_pixels=max_pixels)
    except ImageReadError as exc:
        raise ExperimentError(str(exc)) from exc


def _crop(img: np.ndarray, crop: Crop | None) -> np.ndarray:
    if crop is None:
        return img
    x, y, w, h = crop
    height, width = img.shape[:2]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ExperimentError(
            f"--crop {x},{y},{w},{h} esce dalla foto ({width} × {height} px, orientamento "
            "applicato): indica x,y,larghezza,altezza in pixel."
        )
    return img[y : y + h, x : x + w]


def _source(
    copy: Path, exp_folder: Path, original: Path, photo: Photo, exif: ExifInfo, crop: Crop | None
) -> BasetimeSource:
    camera = bool(exif.camera_tags) or photo.format == "JPEG"
    return BasetimeSource(
        path=copy.relative_to(exp_folder).as_posix(),
        original_name=original.name,
        sha256=sha256_file(copy),
        format=photo.format,
        bits=photo.bits,
        channels=photo.channels,
        size_px=photo.size,
        orientation=photo.orientation,
        crop_px=crop,
        kind="phone_photo" if camera else "scan",
        exif=PhotoExifSummary(
            make=exif.make,
            model=exif.model,
            software=exif.software,
            custom_rendered=exif.custom_rendered,
            composite_image=exif.composite_image,
            camera_tags=exif.camera_tags,
        ),
    )


def to_record(
    result: BasetimeResult,
    *,
    experiment_id: str,
    source: BasetimeSource,
    paper: PaperSide,
    paper_edge: EdgeSide | None,
    edge_fraction: float,
    hours_since_wash: float | None,
    peroxide: bool | None,
    created: datetime,
) -> BasetimeRecord:
    bands = result.bands
    readings = [
        BandReadingModel(
            band=r.band,
            role="paper" if r.time_s is None else "strip",
            time_s=r.time_s,
            roi_px=r.roi.as_tuple(),
            n_px=r.stats.n_px,
            m=r.stats.m,
            sigma_m=r.stats.sigma_m,
            s=r.stats.s,
            m_paper=r.m_paper,
            d=r.d,
            sigma_d=r.sigma_d,
            density_approx=r.density,
            edge_roi_px=bands.edge_rois[r.band].as_tuple() if bands.edge_rois else None,
            edge_m=None if r.edge is None else r.edge.m,
            clipped=min(1.0, r.stats.clipped),
            glare=r.glare,
        )
        for r in result.readings
    ]
    fit = None
    if result.fit is not None:
        fit = IndicativeFit(d_inf=result.fit.d_inf, tau_s=result.fit.tau_s)
    return BasetimeRecord(
        experiment_id=experiment_id,
        created=created,
        tool_version=__version__,
        source=source,
        geometry=BandGeometry(
            direction=bands.direction,
            paper=paper,
            paper_edge=paper_edge,
            edge_fraction=edge_fraction if paper_edge is not None else None,
            bands=len(result.readings),
            boundaries_px=list(bands.boundaries),
            equal_bands=bands.fallback,
            roi_fraction=ROI_FRACTION,
        ),
        bands=readings,
        criterion=Criterion(
            sigma_d=result.sigma_d,
            delta_floor=DELTA_FLOOR,
            delta=result.delta,
            d_max=result.d_max,
            t_base_s=result.t_base_s,
            base_band=result.base_band,
            step=result.step,
            delta_density_approx=result.delta_density,
            step_density_approx=result.step_density,
            uneven=result.uneven,
        ),
        fit=fit,
        diagnostics=list(result.diagnostics),
        hours_since_wash=hours_since_wash,
        peroxide=peroxide,
    )


def run_basetime(
    exp_folder: Path,
    photo: Path,
    *,
    times_s: list[float],
    paper: PaperSide,
    direction: Direction,
    crop: Crop | None = None,
    paper_edge: EdgeSide | None = None,
    edge_fraction: float = EDGE_FRACTION,
    hours_since_wash: float | None = None,
    peroxide: bool | None = None,
    save: bool = False,
    force: bool = False,
    max_pixels: int = MAX_INPUT_PIXELS,
    day: date | None = None,
) -> BasetimeOutputs:
    """Step 3 (optional helper): read the strip test, write the record, the preview and the
    report; with ``save`` (and no error in the photo) store ``basetime_s`` and close step 3."""
    manifest = load_manifest(exp_folder)
    out = exp_folder / BASETIME_FOLDER
    json_path, preview, report = out / BASETIME_FILE, out / PREVIEW_FILE, out / REPORT_FILE
    if json_path.exists() and not force:
        raise ExperimentError(
            f"{json_path} esiste già: usa --force per rifare la lettura (la foto resta)."
        )
    dest = photo_destination(exp_folder, photo)
    ph = _read(photo, max_pixels)
    exif = read_exif(photo)
    img = _crop(ph.as_float32(), crop)
    try:
        result = analyze_strips(
            img,
            times_s,
            paper=paper,
            direction=direction,
            paper_edge=paper_edge,
            edge_fraction=edge_fraction,
            bits=ph.bits,
            custom_rendered=exif.custom_rendered,
            composite_image=exif.composite_image,
            hours_since_wash=hours_since_wash,
            peroxide=peroxide,
        )
    except BasetimeError as exc:
        raise ExperimentError(str(exc)) from exc

    out.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copy2(photo, dest)
    record = to_record(
        result,
        experiment_id=manifest.id,
        source=_source(dest, exp_folder, photo, ph, exif, crop),
        paper=paper,
        paper_edge=paper_edge,
        edge_fraction=edge_fraction,
        hours_since_wash=hours_since_wash,
        peroxide=peroxide,
        created=_now(),
    )
    json_path.write_text(record.to_json(), encoding="utf-8")
    preview.write_bytes(preview_png(img, record))
    report.write_text(render_basetime_report(record, preview_path=PREVIEW_FILE), encoding="utf-8")
    record_file(manifest, exp_folder, dest, "basetime-photo", STEP)
    record_file(manifest, exp_folder, json_path, "basetime", STEP)
    record_file(manifest, exp_folder, preview, "basetime-preview", STEP)
    record_file(manifest, exp_folder, report, "basetime-report", STEP)
    saved = save and not result.errors
    kept = None
    exposure_set, exposure_kept = False, None
    if saved:
        previous = manifest.basetime_s
        manifest.basetime_s = result.t_base_s
        mark_step(manifest, STEP, day or date.today())
        manifest.notes.append(
            f"Tempo base {format_time(result.t_base_s)} dalla foto {photo.name} (misura "
            f"relativa, δ = {result.delta:.3f}); il giudizio visivo dopo 24 h prevale."
        )
        # the scale is exposed at the base time (step 4): an empty exposure takes it, and so does
        # one that still is the previous base time; any other value was written by hand and stays
        exposure = manifest.chain.exposure_s
        follows = previous is not None and exposure is not None and math.isclose(exposure, previous)
        if exposure is None or (follows and not math.isclose(exposure, result.t_base_s)):
            manifest.chain = manifest.chain.model_copy(update={"exposure_s": result.t_base_s})
            exposure_set = True
        elif not math.isclose(exposure, result.t_base_s):
            exposure_kept = exposure
            manifest.notes.append(
                f"Esposizione della catena lasciata a {format_time(exposure)}: diversa dal tempo "
                f"base {format_time(result.t_base_s)}, va cambiata a mano se serve."
            )
    elif manifest.basetime_s is not None:
        # never cleared: it may be the user's visual judgement, which prevails
        kept = manifest.basetime_s
        manifest.notes.append(
            f"Nuova lettura del tempo base dalla foto {photo.name}, non salvata: il manifest "
            f"tiene {format_time(kept)}, che non viene da questa lettura."
        )
    save_manifest(exp_folder, manifest)
    return BasetimeOutputs(
        out, dest, json_path, preview, report, record, saved, kept, exposure_set, exposure_kept
    )
