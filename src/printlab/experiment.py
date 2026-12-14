"""Experiment folders on disk: manifest, generated files, hashes (PLAN §5.3).

Generated files can be regenerated with ``force``; input files (scans, photos) are never written.
"""

import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import numpy as np

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import FitError, WedgeFit, fit_measurements
from printlab.calibrate.profile import build_profile
from printlab.core.target import LINEAR, TargetSpec
from printlab.io.hashing import sha256_file
from printlab.io.images import MAX_INPUT_PIXELS, ImageReadError, read_scan, write_tiff
from printlab.labcard.cards import CardKind, build_card, to_markdown, to_pdf
from printlab.measure.overlay import draw_overlay
from printlab.measure.run import measure_sheet, to_measurements
from printlab.measure.sample import RectMM, SamplingError
from printlab.measure.spaces import SpaceUnavailableError
from printlab.model.common import MeasurementSpace, Process
from printlab.model.experiment import ExperimentManifest, FileRecord
from printlab.model.layout import SheetLayout
from printlab.model.measurement import ScanInfo, SheetMeasurements
from printlab.model.profile import Profile
from printlab.negative.mono import Weights, read_mono
from printlab.profiles import LoadedProfile
from printlab.report.html import render_report
from printlab.targets.sheet import PAGE_SIZES_MM, SheetSpec, build_sheet
from printlab.version import __version__

MANIFEST = "manifest.json"
SHEET_FOLDER = {"v0": "02_sheet_v0", "v1": "07_sheet_v1"}
SCAN_FOLDER = {"v0": "05_scan_v0"}
PROFILE_FOLDER = {"v0": "06_profile_v0"}
MEASUREMENTS_FILE = "measurements.json"
OVERLAY_FILE = "overlay.png"
PROFILE_FILE = "profile.json"
REPORT_FILE = "report.html"
DPI_MISMATCH = 0.01


class ExperimentError(Exception):
    """A problem the user can fix; the message is in Italian."""


def _now() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def load_manifest(folder: Path) -> ExperimentManifest:
    path = folder / MANIFEST
    if not path.is_file():
        raise ExperimentError(f"{path} non esiste: crea l'esperimento con 'printlab init'.")
    return ExperimentManifest.from_json(path.read_bytes())


def save_manifest(folder: Path, manifest: ExperimentManifest) -> None:
    (folder / MANIFEST).write_text(manifest.to_json(), encoding="utf-8")


def record_file(
    manifest: ExperimentManifest, folder: Path, path: Path, role: str, step: str
) -> None:
    """Add (or replace, for regenerated outputs) the record of a file with its hash."""
    rel = path.relative_to(folder).as_posix()
    manifest.files = [f for f in manifest.files if f.path != rel] + [
        FileRecord(path=rel, sha256=sha256_file(path), role=role, step=step, added=_now())
    ]


def mark_step(manifest: ExperimentManifest, number: str, day: date) -> None:
    for step in manifest.steps:
        if step.number == number:
            step.status = "done"
            step.done_on = day
            return
    raise ExperimentError(f"passo {number} non presente nel manifest")


@dataclass(frozen=True)
class SheetOutputs:
    folder: Path
    tiff: Path
    layout: Path
    cards: list[Path]
    layout_model: SheetLayout


def _sheet_photo(
    exp_folder: Path, manifest: ExperimentManifest, photo: Path | None, version: str
) -> Path | None:
    """The test photo of a sheet. v0 keeps a copy of the given photo (inputs are never
    touched); v1 reuses that copy unless another photo is given."""
    if photo is not None:
        if not photo.is_file():
            raise ExperimentError(f"foto non trovata: {photo}")
        return photo
    if version == "v0":
        return None
    for record in manifest.files:
        if record.role == "photo" and record.step == "2a":
            path = exp_folder / record.path
            if not path.is_file() or sha256_file(path) != record.sha256:
                raise ExperimentError(
                    f"la copia della foto di prova {path} manca o è cambiata: indicala con --photo"
                )
            return path
    return None


def _copy_photo(exp_folder: Path, photo: Path, out: Path) -> Path:
    dest_dir = out / "photo"
    dest = dest_dir / photo.name
    if photo.resolve() == dest.resolve():
        return dest
    dest_dir.mkdir(parents=True, exist_ok=True)
    for old in dest_dir.iterdir():  # one photo per sheet: a regenerated sheet replaces it
        if old.is_file():
            old.unlink()
    shutil.copy2(photo, dest)
    return dest


def generate_sheet(
    exp_folder: Path,
    *,
    version: str = "v0",
    photo: Path | None = None,
    profile: LoadedProfile | None = None,
    ppi: int | None = None,
    bits: Literal[8, 16] | None = None,
    mode: Literal["gray", "rgb"] | None = None,
    page: str | None = None,
    steps: int | None = None,
    weights: Weights | None = None,
    max_pixels: int = MAX_INPUT_PIXELS,
    day: date | None = None,
    force: bool = False,
) -> SheetOutputs:
    """Step 2a (v0, no curve) or 7a (v1, the profile's curve on wedges and photo): sheet TIFF +
    layout + print card. Format defaults come from the manifest (v0) or from the v0 sheet (v1),
    so that the two sheets differ only by the curve."""
    manifest = load_manifest(exp_folder)
    if version not in SHEET_FOLDER:
        raise ExperimentError(f"versione '{version}' non supportata")
    if (version == "v1") != (profile is not None):
        raise ExperimentError(
            "il foglio v1 (passo 7a) richiede un profilo, il foglio v0 non ne usa"
        )
    out = exp_folder / SHEET_FOLDER[version]
    if out.exists() and not force:
        raise ExperimentError(
            f"{out} esiste già: usa --force per rigenerare il foglio (i file generati "
            "vengono sostituiti)."
        )
    if profile is not None and profile.profile.process != manifest.process:
        raise ExperimentError(
            f"il profilo {profile.profile.id} è per '{profile.profile.process.value}', "
            f"l'esperimento per '{manifest.process.value}'"
        )
    fmt = manifest.chain.file_format
    base_ppi, base_bits, base_mode, base_page, base_steps = fmt.ppi, fmt.bits, fmt.mode, "a4", 21
    if version == "v1":
        v0 = load_layout(exp_folder, "v0")
        base_ppi, base_bits, base_mode = v0.page.ppi, v0.file.bits, v0.file.mode
        base_steps = len(v0.wedge_patches("A"))
        size = (v0.page.width_mm, v0.page.height_mm)
        base_page = next((k for k, wh in PAGE_SIZES_MM.items() if wh == size), "a4")
    spec = SheetSpec(
        experiment_id=manifest.id,
        created=day or date.today(),
        tool_version=__version__,
        version=version,
        page=page or base_page,
        ppi=ppi or base_ppi,
        steps=steps or base_steps,
        bits=bits or base_bits,
        mode=mode or base_mode,
        profile_id=None if profile is None else profile.profile.id,
    )
    photo_path = _sheet_photo(exp_folder, manifest, photo, version)
    photo_arr = None
    mono = None
    if photo_path is not None:
        try:
            mono = read_mono(photo_path, weights=weights, max_pixels=max_pixels)
        except (ImageReadError, ValueError) as exc:
            raise ExperimentError(str(exc)) from exc
        photo_arr = mono.positive(*mono.size)
    lut = None if profile is None else profile.profile.correction()
    try:
        sheet = build_sheet(spec, lut=lut, photo=photo_arr)
    except ValueError as exc:
        raise ExperimentError(str(exc)) from exc
    out.mkdir(parents=True, exist_ok=True)
    tiff = out / spec.tiff_name
    write_tiff(
        tiff,
        sheet.codes,
        spec.ppi,
        description=f"Print Lab {spec.sheet_id} #{(sheet.layout.design_sha256 or '')[:8]}",
        software=f"Print Lab {__version__}",
    )
    layout = sheet.layout.model_copy(update={"tiff_sha256": sha256_file(tiff)})
    layout_path = out / spec.layout_name
    layout_path.write_text(layout.to_json(), encoding="utf-8")

    step = "2a" if version == "v0" else "7a"
    record_file(manifest, exp_folder, tiff, "sheet", step)
    record_file(manifest, exp_folder, layout_path, "layout", step)
    if photo_path is not None and mono is not None:
        if version == "v0":
            copy = _copy_photo(exp_folder, photo_path, out)
            record_file(manifest, exp_folder, copy, "photo", step)
        manifest.notes.append(
            f"{spec.sheet_id}: foto di prova {photo_path.name} ({mono.color.profile})"
        )
        manifest.notes += [f"{spec.sheet_id}: {w}" for w in mono.color.warnings]
    if profile is not None:
        manifest.notes.append(
            f"{spec.sheet_id}: curva del profilo {profile.profile.id} "
            f"({profile.profile.status.value}, sha256 {profile.sha256[:12]})"
        )
    cards = write_cards(exp_folder, manifest, layout, out, ("print",), version)
    mark_step(manifest, step, spec.created)
    save_manifest(exp_folder, manifest)
    return SheetOutputs(out, tiff, layout_path, cards, layout)


def write_cards(
    exp_folder: Path,
    manifest: ExperimentManifest,
    layout: SheetLayout,
    out: Path,
    kinds: tuple[CardKind, ...],
    version: str = "v0",
) -> list[Path]:
    written: list[Path] = []
    for kind in kinds:
        card = build_card(kind, manifest, layout)
        md = out / f"labcard_{kind}.md"
        md.write_text(to_markdown(card), encoding="utf-8")
        pdf = out / f"labcard_{kind}.pdf"
        to_pdf(card, pdf)
        if kind == "print":
            step = "2b" if version == "v0" else "7b"
        else:
            step = "5" if version == "v0" else "9a"
        for path in (md, pdf):
            record_file(manifest, exp_folder, path, f"labcard-{kind}", step)
        written += [md, pdf]
    return written


def generate_labcard(exp_folder: Path, kind: CardKind, version: str = "v0") -> list[Path]:
    manifest = load_manifest(exp_folder)
    layout = load_layout(exp_folder, version)
    out = exp_folder / SHEET_FOLDER[version]
    written = write_cards(exp_folder, manifest, layout, out, (kind,), version)
    save_manifest(exp_folder, manifest)
    return written


def load_layout(exp_folder: Path, version: str = "v0") -> SheetLayout:
    out = exp_folder / SHEET_FOLDER.get(version, "")
    layouts = sorted(out.glob("*.layout.json")) if out.is_dir() else []
    if not layouts:
        raise ExperimentError(
            f"nessun foglio {version} in {exp_folder}: esegui prima 'printlab sheet'."
        )
    return SheetLayout.from_json(layouts[0].read_bytes())


def default_space(process: Process) -> MeasurementSpace:
    """MATH §3.3: red channel for cyanotype, luminance for neutral or warm processes."""
    return "red" if process == Process.CYANOTYPE_CLASSIC else "luma"


def import_scan(exp_folder: Path, scan: Path, version: str = "v0") -> Path:
    """Copy the scan into the experiment (step 5 folder) unless it is already there. The
    original is never modified; an existing copy with different content is never replaced."""
    if not scan.is_file():
        raise ExperimentError(f"scansione non trovata: {scan}")
    dest_dir = exp_folder / SCAN_FOLDER[version]
    dest = dest_dir / scan.name
    if scan.resolve() == dest.resolve():
        return dest
    if dest.exists():
        if sha256_file(dest) != sha256_file(scan):
            raise ExperimentError(
                f"{dest} esiste già con un contenuto diverso: le scansioni non si sovrascrivono. "
                "Rinomina il nuovo file."
            )
        return dest
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(scan, dest)
    return dest


@dataclass(frozen=True)
class MeasureOutputs:
    scan: Path
    measurements_path: Path
    overlay: Path
    measurements: SheetMeasurements


def _parse_dpi(
    info_ppi: tuple[float, float] | None, dpi: float | None
) -> tuple[float, str, list[str]]:
    warnings: list[str] = []
    if dpi is not None:
        if info_ppi is not None and abs(info_ppi[0] / dpi - 1) > DPI_MISMATCH:
            warnings.append(f"Il file dichiara {info_ppi[0]:g} dpi, uso {dpi:g} dpi come indicato.")
        return dpi, "option", warnings
    if info_ppi is None:
        raise ExperimentError(
            "la scansione non dichiara la risoluzione: indicala con --dpi (es. --dpi 600)."
        )
    if abs(info_ppi[0] / info_ppi[1] - 1) > DPI_MISMATCH:
        warnings.append(
            f"Risoluzione diversa in x e y ({info_ppi[0]:g} × {info_ppi[1]:g} dpi): uso x."
        )
    return info_ppi[0], "file", warnings


def measure_scan(
    exp_folder: Path,
    scan: Path,
    *,
    version: str = "v0",
    dpi: float | None = None,
    space: MeasurementSpace | None = None,
    allow_provisional: bool = False,
    corners: np.ndarray | None = None,
    flipped: bool = False,
    paper: RectMM | None = None,
    force: bool = False,
) -> MeasureOutputs:
    """Step 6, first half: import the scan, locate the sheet, read every zone, write
    ``measurements.json`` and the control overlay (MATH §3)."""
    manifest = load_manifest(exp_folder)
    if version not in SCAN_FOLDER:
        raise ExperimentError(f"versione '{version}' non ancora supportata (M5)")
    layout = load_layout(exp_folder, version)
    out = exp_folder / PROFILE_FOLDER[version]
    json_path, overlay_path = out / MEASUREMENTS_FILE, out / OVERLAY_FILE
    if json_path.exists() and not force:
        raise ExperimentError(
            f"{json_path} esiste già: usa --force per rifare la misura (la scansione resta)."
        )
    copy = import_scan(exp_folder, scan, version)
    try:
        sc = read_scan(copy)
    except ValueError as exc:
        raise ExperimentError(str(exc)) from exc
    dpi_value, dpi_source, warnings = _parse_dpi(sc.info.ppi, dpi)
    space = space or default_space(manifest.process)
    if sc.bits == 8:
        warnings.append(
            "Scansione a 8 bit: la scheda chiede 16 bit per canale; la misura è più rumorosa."
        )
    if sc.channels == 1 and space == "red":
        warnings.append(
            "Scansione in scala di grigi: il canale rosso non c'è, uso il grigio (meno gamma "
            "utile per la cianotipia). La scheda chiede RGB."
        )
    if sc.info.has_icc:
        warnings.append(
            "La scansione contiene un profilo ICC: viene ignorato, i valori si usano come sono."
        )
    try:
        result = measure_sheet(
            sc.as_float32(),
            dpi_value,
            layout,
            space=space,
            detect_channel=sc.red_or_gray(),
            corners=corners,
            flipped=flipped,
            paper=paper,
            allow_provisional=allow_provisional,
        )
    except LookupError as exc:
        raise ExperimentError(
            f"foglio non trovato nella scansione ({exc}). Se i marker non sono leggibili, "
            "indica a mano i centri dei 4 marker con --corners."
        ) from exc
    except (SamplingError, SpaceUnavailableError, ValueError) as exc:
        raise ExperimentError(str(exc)) from exc
    loc = result.location
    h, w = sc.data.shape[:2]
    measurements = to_measurements(
        result,
        layout,
        experiment_id=manifest.id,
        space=space,
        scan=ScanInfo(
            path=copy.relative_to(exp_folder).as_posix(),
            sha256=sha256_file(copy),
            dpi=dpi_value,
            dpi_source=dpi_source,
            bits=sc.bits,
            channels=sc.channels,
            width_px=w,
            height_px=h,
            has_icc=sc.info.has_icc,
        ),
        created=_now(),
        tool_version=__version__,
        warnings=warnings,
    )
    out.mkdir(parents=True, exist_ok=True)
    json_path.write_text(measurements.to_json(), encoding="utf-8")
    draw_overlay(overlay_path, sc.red_or_gray(), layout, loc, result.zones, result.readings)

    record_file(manifest, exp_folder, copy, "scan", "5")
    record_file(manifest, exp_folder, json_path, "measurements", "6")
    record_file(manifest, exp_folder, overlay_path, "overlay", "6")
    step5 = next(s for s in manifest.steps if s.number == "5")
    if step5.status == "todo":
        mark_step(manifest, "5", date.today())
    save_manifest(exp_folder, manifest)
    return MeasureOutputs(copy, json_path, overlay_path, measurements)


@dataclass(frozen=True)
class FitOutputs:
    profile_path: Path
    report_path: Path
    profile: Profile
    fit: WedgeFit


def profile_id(experiment_id: str, version: str) -> str:
    """Profile ids are lower-case with dashes (schema ``printlab.profile/1``)."""
    return f"{experiment_id.lower().replace('_', '-')}-{version}"


def fit_profile(
    exp_folder: Path,
    *,
    version: str = "v0",
    target: TargetSpec = LINEAR,
    force: bool = False,
) -> FitOutputs:
    """Step 6, second half: from ``measurements.json`` to a draft profile and the HTML report
    (MATH §3.4–§7, diagnoses of §5.3–§5.4)."""
    manifest = load_manifest(exp_folder)
    if version not in PROFILE_FOLDER:
        raise ExperimentError(f"versione '{version}' non ancora supportata (M5)")
    out = exp_folder / PROFILE_FOLDER[version]
    json_path = out / MEASUREMENTS_FILE
    if not json_path.is_file():
        raise ExperimentError(
            f"{json_path} non esiste: misura prima la scansione con 'printlab measure'."
        )
    profile_path, report_path = out / PROFILE_FILE, out / REPORT_FILE
    if profile_path.exists() and not force:
        raise ExperimentError(f"{profile_path} esiste già: usa --force per rifare la curva.")
    meas = SheetMeasurements.from_json(json_path.read_bytes())
    try:
        fit = fit_measurements(meas, target)
    except (FitError, ValueError) as exc:
        raise ExperimentError(str(exc)) from exc
    profile = build_profile(
        fit,
        diagnose(fit),
        profile_id=profile_id(manifest.id, version),
        process=manifest.process,
        chain=manifest.chain,
        created=_now(),
        tool_version=__version__,
    )
    overlay = out / OVERLAY_FILE
    html = render_report(
        fit,
        profile,
        experiment_id=manifest.id,
        measurements_path=json_path.relative_to(exp_folder).as_posix(),
        overlay_path=OVERLAY_FILE if overlay.is_file() else None,
    )
    profile_path.write_text(profile.to_json(), encoding="utf-8")
    report_path.write_text(html, encoding="utf-8")
    record_file(manifest, exp_folder, profile_path, "profile", "6")
    record_file(manifest, exp_folder, report_path, "report", "6")
    mark_step(manifest, "6", date.today())
    save_manifest(exp_folder, manifest)
    return FitOutputs(profile_path, report_path, profile, fit)
