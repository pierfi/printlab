"""`printlab proof`: preview of a photo printed with a profile, in the colours of the
calibration print (MATH §11, R-12). Files are only read; the output goes to a new folder."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import tifffile
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from printlab import __version__
from printlab.config import max_input_pixels
from printlab.core.color import SRGB_TO_XYZ_D50, srgb_to_linear
from printlab.experiment import (
    MANIFEST,
    MAX_VERSION,
    MEASUREMENTS_FILE,
    ExperimentError,
    folder_name,
    latest_measured_sheet,
    load_layout,
)
from printlab.io.hashing import sha256_file
from printlab.io.icc import IccError, parse_icc
from printlab.io.images import read_scan
from printlab.measure.detect import SheetLocation
from printlab.measure.run import zones
from printlab.measure.sample import SamplingError, pixels_in_polygon, roi_polygon
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.negative.mono import read_mono
from printlab.profiles import LoadedProfile
from printlab.proof.softproof import (
    LABEL_IT,
    LABEL_SHORT_IT,
    LIMITS_IT,
    ColorTable,
    preview_lab,
    table_from_steps,
    to_display,
)

PREVIEW_WIDTH: Final = 1200
"""Long side of the preview, in pixels: enough to judge tones on a screen."""
NEUTRAL_CHROMA: Final = 2.0
PAPER_PREFIX: Final = "10_paper_"
"""Folder of a paper test (``printlab check-paper``), where a derived profile lives."""
SRGB_ASSUMED: Final = "sRGB (assunto, nessun profilo nella scansione)"
"""Below this Lab chroma on every step the scan carries no colour (a grey or red-only scan)."""


class ProofError(ExperimentError):
    """A problem the user can fix; the message is in Italian."""


@dataclass(frozen=True)
class ProofResult:
    folder: Path
    image: Path
    table: ColorTable
    clipped: float
    sheet: str
    color_source: str
    warnings: list[str]


def _scan_icc(path: Path) -> bytes | None:
    with tifffile.TiffFile(path) as tif:
        tag = tif.pages.first.tags.get(34675)
        return None if tag is None else bytes(tag.value)


def _to_xyz(rgb: NDArray[np.floating], icc: bytes | None) -> tuple[NDArray[np.float64], str]:
    """Linear light and XYZ D50 of encoded RGB values ``(n, 3)`` (MATH §11)."""
    if icc is not None:
        try:
            prof = parse_icc(icc)
        except IccError as exc:
            raise ProofError(f"profilo colore della scansione non utilizzabile: {exc}") from exc
        if prof.color_space == "RGB" and prof.is_matrix_trc:
            assert prof.trc is not None
            assert prof.matrix is not None
            lin = np.stack([prof.trc[c](rgb[:, c]) for c in range(3)], axis=1)
            return lin @ np.asarray(prof.matrix).T, prof.description or "profilo della scansione"
        raise ProofError(
            "il profilo colore della scansione non è RGB a matrice: chiedi al laboratorio una "
            "scansione RGB in sRGB o Adobe RGB"
        )
    lin = srgb_to_linear(np.asarray(rgb, dtype=np.float64))
    return lin @ SRGB_TO_XYZ_D50.T, SRGB_ASSUMED


def _layout_of(exp_folder: Path, meas: SheetMeasurements) -> SheetLayout:
    """The sheet design the scan was measured against, found by its hash."""
    for n in range(MAX_VERSION + 1):
        try:
            layout = load_layout(exp_folder, f"v{n}")
        except ExperimentError:
            continue
        if layout.design_sha256 == meas.layout_sha256:
            return layout
    raise ProofError(f"il foglio misurato ({meas.sheet_id}) non è più nell'esperimento")


def measurements_for(loaded: LoadedProfile, exp_folder: Path, sheet: str | None) -> Path:
    """Where the colours come from: the paper test for a profile derived for a new paper (its
    own folder), otherwise the chosen or the latest measured sheet of the experiment."""
    own = loaded.path.resolve().parent
    if own.name.startswith(PAPER_PREFIX):
        if sheet is not None:
            raise ProofError(
                f"il profilo {loaded.profile.id} è per una carta nuova: i colori vengono dalla "
                "sua prova della carta, non da un foglio (togli --sheet)"
            )
        return own / MEASUREMENTS_FILE
    sheet = sheet or latest_measured_sheet(exp_folder)
    return exp_folder / folder_name("measure", sheet) / MEASUREMENTS_FILE


def color_table(exp_folder: Path, path: Path) -> tuple[ColorTable, str, list[str]]:
    """Re-read the RGB scan of a measured sheet at its wedge zones (MATH §11): the measurements
    keep only the measurement channel, the colour is in the scan copy."""
    if not path.is_file():
        raise ProofError(f"{path} non esiste: misura prima il foglio.")
    try:
        meas = SheetMeasurements.from_json(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ProofError(f"{path} non è un file di misure valido") from exc
    scan_path = Path(meas.scan.path)
    if not scan_path.is_absolute():
        scan_path = exp_folder / scan_path
    if not scan_path.is_file() or sha256_file(scan_path) != meas.scan.sha256:
        raise ProofError(f"la copia della scansione {scan_path} manca o è cambiata dopo la misura")
    if meas.scan.channels != 3:
        raise ProofError(
            "la scansione è in scala di grigi: per l'anteprima a colori serve una scansione RGB."
        )
    layout = _layout_of(exp_folder, meas)
    loc = SheetLocation(
        homography=np.asarray(meas.detection.homography, dtype=np.float64),
        flipped=meas.detection.flipped,
        reprojection_mm=meas.detection.reprojection_mm,
    )
    scan = read_scan(scan_path)
    img = scan.as_float32()
    by_step: dict[int, dict[str, NDArray[np.float64]]] = {}
    written: dict[int, float] = {}
    for zone in zones(layout):
        if zone.kind != "wedge" or zone.index is None or zone.wedge is None:
            continue
        poly = roi_polygon(zone.rect, loc.to_px, meas.roi_fraction)
        try:
            med = [float(np.median(pixels_in_polygon(img[:, :, c], poly))) for c in range(3)]
        except SamplingError as exc:
            raise ProofError(f"{zone.id}: {exc}") from exc
        by_step.setdefault(zone.index, {})[zone.wedge] = np.array(med)
        assert zone.p_written is not None
        written[zone.index] = zone.p_written
    steps = sorted(i for i, w in by_step.items() if len(w) == 2)
    a = np.array([by_step[i]["A"] for i in steps])
    b = np.array([by_step[i]["B"] for i in steps])
    icc = _scan_icc(scan_path)
    xyz_a, source = _to_xyz(a, icc)
    xyz_b, _ = _to_xyz(b, icc)
    table = table_from_steps(np.array([written[i] for i in steps]), xyz_a, xyz_b)
    warnings = []
    chroma = np.hypot(table.lab[:, 1], table.lab[:, 2])
    if np.max(chroma) < NEUTRAL_CHROMA:
        raise ProofError(
            "la scansione non porta colore (tutti i gradini sono grigi): forse il laboratorio "
            "ha salvato solo il canale rosso o un grigio in RGB. Per l'anteprima serve la "
            "scansione a colori."
        )
    if source == SRGB_ASSUMED:
        warnings.append(
            "La scansione non ha profilo colore: assumo sRGB. Se il laboratorio usa Adobe RGB, "
            "i colori dell'anteprima sono meno saturi del vero."
        )
    return table, source, warnings


def _panel(rgb: NDArray[np.uint8], title: str) -> Image.Image:
    h, w = rgb.shape[:2]
    band = max(28, h // 24)
    out = Image.new("RGB", (w, h + band), (255, 255, 255))
    out.paste(Image.fromarray(rgb, "RGB"), (0, band))
    ImageDraw.Draw(out).text((8, band // 4), title, fill=(0, 0, 0))
    return out


def run_proof(
    photo: Path,
    loaded: LoadedProfile,
    out_dir: Path,
    *,
    sheet: str | None = None,
    force: bool = False,
) -> ProofResult:
    """Side by side: the photo printed without the curve and with it, in the colours measured
    on the experiment's print; plus a JSON with the colour table and the declared limits."""
    exp_folder = loaded.path.resolve().parent.parent
    if not (exp_folder / MANIFEST).is_file():
        raise ProofError(
            f"il profilo {loaded.profile.id} non sta in un esperimento ({loaded.path}): "
            "l'anteprima usa i colori della stampa da cui è nato"
        )
    meas_path = measurements_for(loaded, exp_folder, sheet)
    table, source, warnings = color_table(exp_folder, meas_path)
    sheet = meas_path.parent.name

    mono = read_mono(photo, max_pixels=max_input_pixels())
    w, h = mono.size
    k = min(1.0, PREVIEW_WIDTH / max(w, h))
    p = mono.positive(max(1, round(w * k)), max(1, round(h * k)))
    lut = loaded.profile.correction()
    plain, clip0 = to_display(preview_lab(p, None, table))
    corrected, clip1 = to_display(preview_lab(p, lut, table))
    clipped = max(clip0, clip1)

    pid = loaded.profile.id
    folder = out_dir / f"{photo.stem}_{pid}"
    image = folder / f"{photo.stem}_{pid}_anteprima.png"
    if image.exists() and not force:
        raise ProofError(f"{image} esiste già: usa --force per rifarla.")
    folder.mkdir(parents=True, exist_ok=True)
    left = _panel(plain, "senza curva")
    right = _panel(corrected, f"con la curva {pid}")
    gap = 16
    both = Image.new("RGB", (left.width + gap + right.width, left.height), (255, 255, 255))
    both.paste(left, (0, 0))
    both.paste(right, (left.width + gap, 0))
    note = Image.new("RGB", (both.width, 40), (255, 255, 255))
    ImageDraw.Draw(note).text((8, 12), LABEL_SHORT_IT, fill=(80, 80, 80))
    page = Image.new("RGB", (both.width, both.height + note.height), (255, 255, 255))
    page.paste(both, (0, 0))
    page.paste(note, (0, both.height))
    page.save(image, optimize=True)

    if clipped > 0.001:
        warnings.append(
            f"{100 * clipped:.1f} % dei pixel è fuori dai colori dello schermo (sRGB) ed è "
            "stato tagliato."
        )
    record = {
        "schema": "printlab.proof/1",
        "tool_version": __version__,
        "label": LABEL_IT,
        "limits": list(LIMITS_IT),
        "photo": {"name": photo.name, "sha256": sha256_file(photo)},
        "profile": {"id": pid, "status": loaded.profile.status.value, "sha256": loaded.sha256},
        "experiment": exp_folder.name,
        "sheet": sheet,
        "scan_color": source,
        "color_table": {
            "p_written": [round(float(v), 6) for v in table.p_written],
            "lab_d50": [[round(float(c), 3) for c in row] for row in table.lab],
        },
        "clipped_fraction": round(clipped, 6),
        "image": {"name": image.name, "sha256": sha256_file(image)},
        "warnings": warnings,
    }
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    (folder / f"{photo.stem}_{pid}_anteprima.json").write_text(text, encoding="utf-8")
    return ProofResult(folder, image, table, clipped, sheet, source, warnings)
