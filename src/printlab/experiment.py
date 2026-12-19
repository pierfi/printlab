"""Experiment folders on disk: manifest, generated files, hashes (PLAN §5.3).

Generated files can be regenerated with ``force``; input files (scans, photos) are never written.
"""

import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import ValidationError

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import FitError, WedgeFit, fit_measurements
from printlab.calibrate.profile import build_profile
from printlab.config import experiments_root
from printlab.core.target import LINEAR, TargetSpec
from printlab.io.exif import CAMERA_FORMATS, photo_evidence, sniff_format
from printlab.io.hashing import sha256_file
from printlab.io.images import MAX_INPUT_PIXELS, ImageReadError, read_scan, write_tiff
from printlab.labcard.cards import CardKind, build_card, to_markdown, to_pdf
from printlab.measure.detect import check_corners
from printlab.measure.overlay import draw_overlay
from printlab.measure.run import measure_sheet, to_measurements
from printlab.measure.sample import RectMM, SamplingError
from printlab.measure.spaces import SpaceUnavailableError
from printlab.model.common import Chain, FileFormat, MeasurementSpace, Process
from printlab.model.experiment import (
    EXPERIMENT_ID_PATTERN,
    ExperimentManifest,
    FileRecord,
    StepStatus,
)
from printlab.model.layout import SheetLayout
from printlab.model.measurement import ScanInfo, SheetMeasurements
from printlab.model.profile import Profile
from printlab.negative.mono import Weights, read_mono
from printlab.profiles import LoadedProfile
from printlab.report.html import render_report
from printlab.targets.sheet import PAGE_SIZES_MM, SheetSpec, build_sheet
from printlab.version import __version__

MANIFEST = "manifest.json"
MAX_VERSION = 9
"""Sheets v0..v9: more than a few refinements means the chain is not stable (MATH §8)."""
FolderKind = Literal["sheet", "scan", "measure", "profile", "verify"]
_V0_FOLDERS: dict[FolderKind, str] = {
    "sheet": "02_sheet_v0",
    "scan": "05_scan_v0",
    "measure": "06_profile_v0",
    "profile": "06_profile_v0",
}
_VN_FOLDERS: dict[FolderKind, str] = {
    "sheet": "07_sheet_v{n}",
    "scan": "09_scan_v{n}",
    "measure": "09_measure_v{n}",
    "profile": "09_profile_v{n}",
    "verify": "09_verify_v{n}",
}
BASETIME_FOLDER = "03_basetime"
"""Step 3: photo of the strip test and its relative reading (``printlab basetime``)."""
MEASUREMENTS_FILE = "measurements.json"
OVERLAY_FILE = "overlay.png"
PROFILE_FILE = "profile.json"
REPORT_FILE = "report.html"
DPI_MISMATCH = 0.01


class ExperimentError(Exception):
    """A problem the user can fix; the message is in Italian."""


def version_index(version: str) -> int:
    """``"v3"`` -> 3. Sheet ``vN`` is printed with the correction of profile ``v(N-1)``."""
    m = re.fullmatch(r"v([0-9])", version)
    if m is None or int(m.group(1)) > MAX_VERSION:
        raise ExperimentError(f"versione '{version}' non valida: usa v0, v1, ... v{MAX_VERSION}")
    return int(m.group(1))


def folder_name(kind: FolderKind, version: str) -> str:
    """Folder of an experiment step (PLAN §5.3, ADR-002). Version 0 lives in the folders of
    steps 2-6; every later version in those of steps 7-9 (``07_sheet_v1``, ``09_scan_v1`` ...)."""
    n = version_index(version)
    if n == 0:
        if kind not in _V0_FOLDERS:
            raise ExperimentError("la verifica confronta un foglio corretto (v1 o successivo)")
        return _V0_FOLDERS[kind]
    return _VN_FOLDERS[kind].format(n=n)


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
    manifest: ExperimentManifest, folder: Path, path: Path, role: str, step: str | None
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


def experiment_folder(experiment_id: str, root: Path | None = None) -> Path:
    """The folder of an existing experiment under the experiments root. The id must be a plain
    name: a path (``../x``, ``/x``) would leave the root."""
    if not re.fullmatch(EXPERIMENT_ID_PATTERN, experiment_id):
        raise ExperimentError(
            f"Nome non valido: '{experiment_id}'. Usa lettere, cifre, '-' o '_' (es. CAL-01)."
        )
    folder = experiments_root(root) / experiment_id
    if not folder.is_dir():
        raise ExperimentError(f"Esperimento non trovato: {folder}. Crealo con 'printlab init'.")
    return folder


def create_experiment(
    experiment_id: str, process: Process, root: Path | None = None
) -> tuple[Path, ExperimentManifest]:
    """Step 1: a new experiment folder with a ``manifest.json`` whose chain is still empty.
    An existing folder is never overwritten."""
    if not re.fullmatch(EXPERIMENT_ID_PATTERN, experiment_id):
        raise ExperimentError(
            f"Nome non valido: '{experiment_id}'. Usa lettere, cifre, '-' o '_' (es. CAL-01)."
        )
    folder = experiments_root(root) / experiment_id
    if folder.exists():
        raise ExperimentError(
            f"La cartella {folder} esiste già: non la sovrascrivo. Scegli un altro nome."
        )
    manifest = ExperimentManifest(
        id=experiment_id, created=_now(), tool_version=__version__, process=process
    )
    folder.mkdir(parents=True)
    save_manifest(folder, manifest)
    return folder, manifest


def list_experiments(root: Path | None = None) -> list[Path]:
    """Experiment folders (those with a manifest) under the root, sorted by name."""
    base = experiments_root(root)
    if not base.is_dir():
        return []
    return sorted(
        (p for p in base.iterdir() if p.is_dir() and (p / MANIFEST).is_file()),
        key=lambda p: p.name,
    )


def sheet_versions(exp_folder: Path) -> list[str]:
    """Versions of the sheets generated so far (a layout exists), in order: v0, v1..."""
    return [
        v
        for v in (f"v{n}" for n in range(MAX_VERSION + 1))
        if any((exp_folder / folder_name("sheet", v)).glob("*.layout.json"))
    ]


def measured_versions(exp_folder: Path) -> list[str]:
    """Versions of the sheets measured so far (``measurements.json`` exists), in order."""
    return [
        v
        for v in (f"v{n}" for n in range(MAX_VERSION + 1))
        if (exp_folder / folder_name("measure", v) / MEASUREMENTS_FILE).is_file()
    ]


def _validation_message(exc: ValidationError) -> str:
    parts = [f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()]
    return "valore non valido (" + "; ".join(parts) + ")"


def update_chain(exp_folder: Path, fields: Mapping[str, object]) -> ExperimentManifest:
    """Step 1: fill in (or correct) fields of the chain. Empty texts mean "not filled in yet";
    ``file_format`` may be given as a partial mapping. The manifest is written only if the whole
    new chain is valid."""
    manifest = load_manifest(exp_folder)
    data = manifest.chain.model_dump()
    for name, value in fields.items():
        if name not in Chain.model_fields:
            raise ExperimentError(f"campo della catena sconosciuto: {name}")
        if isinstance(value, str):
            value = value.strip() or None
        if name == "file_format" and isinstance(value, Mapping):
            value = {**data["file_format"], **value}
        data[name] = value
    try:
        manifest.chain = Chain.model_validate(data)
    except ValidationError as exc:
        raise ExperimentError(_validation_message(exc)) from exc
    save_manifest(exp_folder, manifest)
    return manifest


def set_step(
    exp_folder: Path,
    number: str,
    *,
    status: StepStatus,
    day: date | None = None,
    notes: str | None = None,
) -> ExperimentManifest:
    """Diary: mark a step as done (today, if no day is given), skipped or still to do, and
    optionally replace its notes."""
    manifest = load_manifest(exp_folder)
    step = next((s for s in manifest.steps if s.number == number), None)
    if step is None:
        raise ExperimentError(f"passo {number} non presente nel manifest")
    if day is None and status == step.status:
        day = step.done_on  # editing only the notes keeps the date already recorded
    step.status = status
    if status == "done":
        step.done_on = day or _now().date()
    else:
        step.done_on = day if status == "skipped" else None
    if notes is not None:
        step.notes = notes.strip()
    save_manifest(exp_folder, manifest)
    return manifest


def add_note(exp_folder: Path, text: str) -> ExperimentManifest:
    """Diary: append a free note to the experiment."""
    note = text.strip()
    if not note:
        raise ExperimentError("la nota è vuota")
    manifest = load_manifest(exp_folder)
    manifest.notes = [*manifest.notes, note]
    save_manifest(exp_folder, manifest)
    return manifest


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
    version: str | None = None,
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
    so that the two sheets differ only by the curve.

    ``version``: ``None`` means v0 without a profile, and with a profile the sheet it is printed
    on (v1 with the profile v0, v2 with the v1...)."""
    manifest = load_manifest(exp_folder)
    if version is None:
        version = (
            "v0" if profile is None else corrected_sheet_version(manifest.id, profile.profile.id)
        )
    corrected = version_index(version) > 0
    if profile is not None and corrected:
        check_sheet_version(manifest.id, profile.profile.id, version)
    if corrected != (profile is not None):
        raise ExperimentError(
            f"il foglio {version} (passo 7a) richiede un profilo, il foglio v0 non ne usa"
            if corrected
            else "il foglio v0 non usa profili: con --profile si genera un foglio corretto"
        )
    out = exp_folder / folder_name("sheet", version)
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
    if corrected:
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

    step = "7a" if corrected else "2a"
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
    if not corrected:
        # the v0 sheet is the file the lab prints: its format is the chain's, so that profiles
        # and negatives declare the resolution the calibration was measured at
        new_fmt = FileFormat(bits=spec.bits, ppi=spec.ppi, mode=spec.mode)
        if new_fmt != manifest.chain.file_format:
            old = manifest.chain.file_format
            manifest.chain = manifest.chain.model_copy(update={"file_format": new_fmt})
            manifest.notes.append(
                f"{spec.sheet_id}: formato della catena {old.ppi} ppi {old.bits} bit {old.mode}"
                f" → {new_fmt.ppi} ppi {new_fmt.bits} bit {new_fmt.mode}, come il foglio."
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
    out = exp_folder / folder_name("sheet", version)
    written = write_cards(exp_folder, manifest, layout, out, (kind,), version)
    save_manifest(exp_folder, manifest)
    return written


def load_layout(exp_folder: Path, version: str = "v0") -> SheetLayout:
    out = exp_folder / folder_name("sheet", version)
    layouts = sorted(out.glob("*.layout.json")) if out.is_dir() else []
    if not layouts:
        raise ExperimentError(
            f"nessun foglio {version} in {exp_folder}: esegui prima 'printlab sheet'."
        )
    return SheetLayout.from_json(layouts[0].read_bytes())


def default_space(process: Process) -> MeasurementSpace:
    """MATH §3.3: red channel for cyanotype, luminance for neutral or warm processes."""
    return "red" if process == Process.CYANOTYPE_CLASSIC else "luma"


def scan_destination(
    exp_folder: Path, scan: Path, version: str = "v0", folder: Path | None = None
) -> Path:
    """Where the scan is kept in the experiment (step 5 or 9a folder, or ``folder``). Refuses a
    missing file and a different file already stored under the same name: scans are never
    replaced."""
    if not scan.is_file():
        raise ExperimentError(f"scansione non trovata: {scan}")
    dest = (folder or exp_folder / folder_name("scan", version)) / scan.name
    replaced = dest.exists() and scan.resolve() != dest.resolve()
    if replaced and sha256_file(dest) != sha256_file(scan):
        raise ExperimentError(
            f"{dest} esiste già con un contenuto diverso: le scansioni non si sovrascrivono. "
            "Rinomina il nuovo file."
        )
    return dest


def import_scan(
    exp_folder: Path, scan: Path, version: str = "v0", folder: Path | None = None
) -> Path:
    """Copy the scan into the experiment unless it is already there. The original is never
    modified; an existing copy with different content is never replaced."""
    dest = scan_destination(exp_folder, scan, version, folder)
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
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


def latest_measured_sheet(exp_folder: Path) -> str:
    """The most recent sheet with ``measurements.json``: v0, v1..."""
    found = [
        v
        for v in (f"v{n}" for n in range(MAX_VERSION + 1))
        if (exp_folder / folder_name("measure", v) / MEASUREMENTS_FILE).is_file()
    ]
    if not found:
        raise ExperimentError(f"nessuna misura in {exp_folder}: esegui prima 'printlab measure'.")
    return found[-1]


def measured_sheet(exp_folder: Path, version: str | None) -> str:
    """The sheet a scan shows: as given, or v0 while no corrected sheet exists. Once there is
    one, the user must say which print was scanned: a wrong guess would overwrite measures."""
    if version is not None:
        return version
    corrected = sorted(p.name for p in exp_folder.glob("07_sheet_v*") if p.is_dir())
    if corrected:
        names = ", ".join(n.removeprefix("07_sheet_") for n in corrected)
        raise ExperimentError(
            f"l'esperimento ha anche fogli corretti ({names}): indica quale stampa è nella "
            "scansione con --sheet v0, --sheet v1..."
        )
    return "v0"


def refuse_photo(scan: Path, *, camera_scan: bool = False) -> list[str]:
    """``measure`` works only on the lab scan (R-17, decision 7): a camera file, or an output of
    ``basetime``, is refused before any reading. The absence of EXIF proves nothing (H5).

    ``camera_scan``: the lab digitizes with a camera (reproduction stand, RAW developed to TIFF),
    so camera EXIF in a TIFF is expected. A camera format (JPEG, HEIF...) is still refused.
    Returns the warnings to record with the measurements."""
    fmt = sniff_format(scan)
    reasons = photo_evidence(scan)
    accepted = []
    if camera_scan and fmt not in CAMERA_FORMATS:
        accepted = [r for r in reasons if r.startswith("EXIF")]
        reasons = [r for r in reasons if r not in accepted]
    if scan.resolve().parent.name == BASETIME_FOLDER:
        reasons.append(f"file della cartella {BASETIME_FOLDER}")
    if reasons:
        hint = (
            ""
            if fmt in CAMERA_FORMATS
            else " Se il laboratorio digitalizza le stampe con una fotocamera da riproduzione "
            "(TIFF con EXIF di fotocamera), usa --camera-scan."
        )
        raise ExperimentError(
            f"INPUT_IS_PHOTO: {scan.name} sembra una foto ({'; '.join(reasons)}). Un profilo non "
            "si calcola mai da una foto del telefono: serve la scansione del laboratorio (TIFF, "
            "passo 5). Per il tempo base usa 'printlab basetime'." + hint
        )
    return [
        f"Scansione fatta con una fotocamera ({r}, --camera-scan): luce e obiettivo devono "
        "essere uniformi, senza correzioni automatiche."
        for r in accepted
    ]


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
    dest: Path | None = None,
    steps: tuple[str, str] | None = None,
    camera_scan: bool = False,
) -> MeasureOutputs:
    """Step 6, first half: import the scan, locate the sheet, read every zone, write
    ``measurements.json`` and the control overlay (MATH §3).

    ``dest``: one folder for the scan copy and the measurements, instead of the step folders
    of ``version`` (the rescan of v0 in step 9, the paper change). ``steps``: the manifest steps
    of the scan and of the measurements (default 5/6 for v0, 9a/9b for later sheets)."""
    manifest = load_manifest(exp_folder)
    camera_warnings = (  # first of all: a profile never comes from a photo (R-17)
        refuse_photo(scan, camera_scan=camera_scan) if scan.is_file() else []
    )
    layout = load_layout(exp_folder, version)
    out = dest or exp_folder / folder_name("measure", version)
    json_path, overlay_path = out / MEASUREMENTS_FILE, out / OVERLAY_FILE
    if json_path.exists() and not force:
        raise ExperimentError(
            f"{json_path} esiste già: usa --force per rifare la misura (la scansione resta)."
        )
    scan_destination(exp_folder, scan, version, dest)  # fail early, before any work
    try:
        sc = read_scan(scan)  # read-only; the copy is made once the sheet is found
    except ValueError as exc:
        raise ExperimentError(str(exc)) from exc
    dpi_value, dpi_source, warnings = _parse_dpi(sc.info.ppi, dpi)
    warnings += camera_warnings
    if space is None and version_index(version) > 0:
        first = exp_folder / folder_name("measure", "v0") / MEASUREMENTS_FILE
        if first.is_file():  # a corrected sheet is read like the first one (MATH §9.1)
            space = SheetMeasurements.from_json(first.read_bytes()).space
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
    if corners is not None:
        try:
            corners = check_corners(corners, sc.data.shape[1], sc.data.shape[0])
        except ValueError as exc:
            raise ExperimentError(f"angoli manuali: {exc}") from exc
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
    copy = import_scan(exp_folder, scan, version, dest)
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

    scan_step, measure_step = steps or (("9a", "9b") if version_index(version) > 0 else ("5", "6"))
    record_file(manifest, exp_folder, copy, "scan", scan_step)
    record_file(manifest, exp_folder, json_path, "measurements", measure_step)
    record_file(manifest, exp_folder, overlay_path, "overlay", measure_step)
    step = next(s for s in manifest.steps if s.number == scan_step)
    if step.status == "todo":
        mark_step(manifest, scan_step, date.today())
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


def corrected_sheet_version(experiment_id: str, profile_ref: str) -> str:
    """The sheet printed with profile ``<exp>-vK`` of this experiment is ``v(K+1)``; a profile
    from another experiment (or a derived one) gives the first corrected sheet, ``v1``."""
    for k in range(MAX_VERSION + 1):
        if profile_ref == profile_id(experiment_id, f"v{k}"):
            if k == MAX_VERSION:
                raise ExperimentError(
                    f"oltre v{MAX_VERSION} non si va: tanti giri vogliono dire che la catena "
                    "non è stabile. Torna al passo 1 (ADR-002)."
                )
            return f"v{k + 1}"
    return "v1"


def check_sheet_version(experiment_id: str, profile_ref: str, version: str) -> None:
    """A profile of this experiment fixes the sheet it is printed on (ADR-002)."""
    expected = corrected_sheet_version(experiment_id, profile_ref)
    own = any(profile_ref == profile_id(experiment_id, f"v{k}") for k in range(MAX_VERSION))
    if own and version != expected:
        raise ExperimentError(
            f"il profilo {profile_ref} si stampa sul foglio {expected}, non su {version}"
        )


def fit_profile(
    exp_folder: Path,
    *,
    version: str = "v0",
    target: TargetSpec = LINEAR,
    force: bool = False,
) -> FitOutputs:
    """Step 6, second half: from ``measurements.json`` to a draft profile and the HTML report
    (MATH §3.4-§7, diagnoses of §5.3-§5.4)."""
    manifest = load_manifest(exp_folder)
    if version_index(version) != 0:
        raise ExperimentError(
            f"le misure {version} vengono da un foglio corretto: usa 'printlab refine'"
        )
    out = exp_folder / folder_name("profile", version)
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
