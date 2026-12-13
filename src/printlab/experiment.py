"""Experiment folders on disk: manifest, generated files, hashes (PLAN §5.3).

Generated files can be regenerated with ``force``; input files (scans, photos) are never written.
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from printlab.io.hashing import sha256_file
from printlab.io.images import read_photo_gray, write_tiff
from printlab.labcard.cards import CardKind, build_card, to_markdown, to_pdf
from printlab.model.experiment import ExperimentManifest, FileRecord
from printlab.model.layout import SheetLayout
from printlab.targets.sheet import SheetSpec, build_sheet
from printlab.version import __version__

MANIFEST = "manifest.json"
SHEET_FOLDER = {"v0": "02_sheet_v0"}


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


def generate_sheet(
    exp_folder: Path,
    *,
    version: str = "v0",
    photo: Path | None = None,
    ppi: int | None = None,
    bits: Literal[8, 16] | None = None,
    mode: Literal["gray", "rgb"] | None = None,
    page: str = "a4",
    steps: int = 21,
    day: date | None = None,
    force: bool = False,
) -> SheetOutputs:
    """Step 2a: sheet TIFF + layout + print card; file format defaults come from the manifest."""
    manifest = load_manifest(exp_folder)
    if version not in SHEET_FOLDER:
        raise ExperimentError(f"versione '{version}' non ancora supportata (M5)")
    out = exp_folder / SHEET_FOLDER[version]
    if out.exists() and not force:
        raise ExperimentError(
            f"{out} esiste già: usa --force per rigenerare il foglio (i file generati "
            "vengono sostituiti)."
        )
    fmt = manifest.chain.file_format
    spec = SheetSpec(
        experiment_id=manifest.id,
        created=day or date.today(),
        tool_version=__version__,
        version=version,
        page=page,
        ppi=ppi or fmt.ppi,
        steps=steps,
        bits=bits or fmt.bits,
        mode=mode or fmt.mode,
    )
    photo_arr = read_photo_gray(photo) if photo is not None else None
    try:
        sheet = build_sheet(spec, photo=photo_arr)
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

    record_file(manifest, exp_folder, tiff, "sheet", "2a")
    record_file(manifest, exp_folder, layout_path, "layout", "2a")
    if photo is not None:
        manifest.notes.append(f"{spec.sheet_id}: foto di prova da {photo.name}")
    cards = write_cards(exp_folder, manifest, layout, out, ("print",))
    mark_step(manifest, "2a", spec.created)
    save_manifest(exp_folder, manifest)
    return SheetOutputs(out, tiff, layout_path, cards, layout)


def write_cards(
    exp_folder: Path,
    manifest: ExperimentManifest,
    layout: SheetLayout,
    out: Path,
    kinds: tuple[CardKind, ...],
) -> list[Path]:
    written: list[Path] = []
    for kind in kinds:
        card = build_card(kind, manifest, layout)
        md = out / f"labcard_{kind}.md"
        md.write_text(to_markdown(card), encoding="utf-8")
        pdf = out / f"labcard_{kind}.pdf"
        to_pdf(card, pdf)
        step = "2b" if kind == "print" else "5"
        for path in (md, pdf):
            record_file(manifest, exp_folder, path, f"labcard-{kind}", step)
        written += [md, pdf]
    return written


def generate_labcard(exp_folder: Path, kind: CardKind, version: str = "v0") -> list[Path]:
    manifest = load_manifest(exp_folder)
    out = exp_folder / SHEET_FOLDER.get(version, "")
    layouts = sorted(out.glob("*.layout.json")) if out.is_dir() else []
    if not layouts:
        raise ExperimentError(
            f"nessun foglio {version} in {exp_folder}: esegui prima 'printlab sheet'."
        )
    layout = SheetLayout.from_json(layouts[0].read_bytes())
    written = write_cards(exp_folder, manifest, layout, out, (kind,))
    save_manifest(exp_folder, manifest)
    return written
