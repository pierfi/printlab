"""Generate an offline notebook from an isolated Print Lab simulation."""

import argparse
import base64
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import cv2
import numpy as np
from matplotlib.cbook import get_sample_data
from typer.testing import CliRunner

import printlab
from printlab.calibrate.fit import fit_measurements
from printlab.cli import app
from printlab.core.units import mm_to_px
from printlab.io.images import read_tiff, write_tiff
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.report.html import tone_rgb
from printlab.sim.chain import shape_drift, smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print
from printlab.sim.striptest import simulate_photo

HELP = """Lezione 1 di Print Lab 0.2.0. Si esegue dalla cartella del repository con uv run.

    uv run proposals/0001-ritratti/prototipo/printlab_studio.py
    uv run proposals/0001-ritratti/prototipo/printlab_studio.py "/percorso/ritratto.jpg" --conserva

Lavora offline. L'originale viene solo letto. Ogni esecuzione crea una cartella
separata sotto ~/printlab-studio/ oppure nella cartella indicata con --uscita.
Servono circa 550 MB temporanei, più spazio per tre copie della foto.
Il quaderno contiene le mappe tonali della foto. Con --conserva restano anche
copie della foto, scansioni sintetiche e report. Nessun profilo è promosso.
"""

ID = "STUDIO-01"
DPI = 200
PPI = 150
RUN = CliRunner()
TEMPLATE = Path(__file__).with_name("quaderno.html")
LANGE_SHA256 = "81e9aebdfecc1e8e541f0df36b366aef5678dc2a7fa2b3999257cea1bd4d4a21"


def is_lange(photo):
    """Only apply the guided coordinates to the documented crop."""
    with photo.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == LANGE_SHA256


def invoke(root, *args):
    cmd = [str(x) for x in args] + ["--root", str(root)]
    result = RUN.invoke(app, cmd)
    if result.exit_code:
        raise RuntimeError("printlab " + " ".join(cmd) + "\n" + result.output) from result.exception


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def panel(folder):
    layout = SheetLayout.from_json(next(folder.glob("*.layout.json")).read_bytes())
    codes = read_tiff(folder / layout.file.filename)
    return layout, codes


def expose(folder, curve=smooth_s_curve, dose=1.0):
    layout, codes = panel(folder)
    box = layout.patch("REF_PAPER").rect
    return contact_print(
        codes,
        layout.page.ppi,
        curve,
        cards=((box.x_mm, box.y_mm, box.w_mm, box.h_mm),),
        exposure=None if dose == 1 else lambda x, y: np.full_like(x, dose),
    )


def scan(print_values, dest, seed):
    arr = scan_print(
        print_values, PPI, np.random.default_rng(seed), ScanParams(dpi=DPI, rotate_deg=0.5)
    )
    write_tiff(dest, arr, DPI)
    return dest


def positive(folder):
    layout, codes = panel(folder)
    r = layout.patch("PHOTO").rect

    def px(distance):
        return mm_to_px(distance, layout.page.ppi)

    roi = codes[px(r.y_mm) : px(r.y_mm + r.h_mm), ::-1][:, px(r.x_mm) : px(r.x_mm + r.w_mm)]
    return r, 1 - roi.astype(np.float64) / 65535


def codes64(values):
    # Only the on-screen teaching maps use 8 bits. Reports use the original files.
    return base64.b64encode(np.clip(values * 255 + 0.5, 0, 255).astype("uint8").tobytes()).decode()


def read_side(path, scan_path, rect, dims, reference=None):
    """Use Print Lab's fit for the 21 steps. Rectify the PHOTO area separately for display."""
    mm = SheetMeasurements.from_json(path.read_bytes())
    fit = fit_measurements(mm)
    black, white = reference or (fit.refs.m_dmax, fit.refs.m_white)
    w, h = dims
    hom = np.array(mm.detection.homography)
    pix = np.array(
        [
            [rect.w_mm / w, 0, rect.x_mm + rect.w_mm / w / 2],
            [0, rect.h_mm / h, rect.y_mm + rect.h_mm / h / 2],
            [0, 0, 1],
        ]
    )
    raw = read_tiff(scan_path)[:, :, 0]
    red = cv2.warpPerspective(raw, hom @ pix, dims, flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR)
    y = (red / 65535 - black) / (white - black)
    return dict(
        p=fit.p_codes.tolist(),
        y=fit.y_merged.tolist(),
        map=codes64(y),
        refs=[fit.refs.m_dmax, fit.refs.m_white],
    )


def simulate(home, photo, default):
    root, lab = home / "stabile", home / "scanner"
    lab.mkdir()
    folder = root / ID
    invoke(root, "init", ID)
    man = folder / "manifest.json"
    manifest = load(man)
    manifest["chain"]["file_format"]["ppi"] = PPI
    manifest["chain"]["lab"] = "SIMULAZIONE DIDATTICA"
    man.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Preparo il foglio v0 con la fotografia e il test del tempo base.", flush=True)
    invoke(root, "sheet", ID, "--photo", photo)
    strips = simulate_photo("clean-edge", np.random.default_rng(7))
    source = lab / "strisce.jpg"
    source.write_bytes(strips.jpeg)
    times = ",".join(str(int(v / 60)) for v in strips.times_s)
    invoke(
        root,
        "basetime",
        ID,
        source,
        "--times",
        times,
        "--paper",
        "first",
        "--direction",
        "horizontal",
        "--paper-edge",
        "start",
        "--hours-since-wash",
        "48",
        "--no-peroxide",
    )
    timing = load(folder / "03_basetime" / "basetime.json")
    first = folder / "02_sheet_v0"
    r, original = positive(first)
    h, w = original.shape
    p0 = expose(first)
    scan0 = scan(p0, lab / "v0.tif", 1)
    invoke(root, "measure", ID, scan0)
    invoke(root, "fit", ID)
    print("Applico la curva al secondo foglio e preparo le verifiche.", flush=True)
    invoke(root, "sheet", ID, "--profile", ID.lower() + "-v0")
    scanned_again = scan(p0, lab / "v0-bis.tif", 3)
    del p0
    data = dict(
        default=default,
        version=printlab.__version__,
        width=w,
        height=h,
        mm=[r.w_mm, r.h_mm],
        original=codes64(original),
        palette=tone_rgb(np.linspace(0, 1, 256)).tolist(),
        times=[
            dict(minutes=b["time_s"] / 60, d=b["d"])
            for b in timing["bands"]
            if b["role"] == "strip"
        ],
        base=timing["criterion"],
        cases={},
    )
    # Branch from the identical v0 and v1, before the first verification.
    for branch in ["mezzitoni", "lampada"]:
        shutil.copytree(root, home / branch)
    for branch, v, curve, dose in [
        ("stabile", 1, smooth_s_curve, 1.0),
        ("lampada", 1, smooth_s_curve, 0.85),
        ("mezzitoni", 1, shape_drift, 1.0),
        ("raffinata", 2, shape_drift, 1.0),
    ]:
        dest = home / ("mezzitoni" if v == 2 else branch)
        exp = dest / ID
        if v == 2:
            if data["cases"]["mezzitoni"]["outcome"] != "refine":
                raise RuntimeError(
                    "Simulatore diverso dalla versione 0.2.0. Controlla la verifica."
                )
            invoke(dest, "refine", ID, "--sheet", "v1")
            invoke(dest, "sheet", ID, "--profile", ID.lower() + "-v1")
        sheet = exp / f"07_sheet_v{v}"
        corrected = expose(sheet, curve, dose)
        filename = scan(corrected, lab / (branch + ".tif"), 2 if v == 1 else 4)
        del corrected
        invoke(dest, "measure", ID, filename, "--sheet", f"v{v}")
        invoke(dest, "verify", ID, "--sheet", f"v{v}", "--rescan-v0", scanned_again)
        test = load(exp / f"09_verify_v{v}" / "verify.json")
        if "before" not in data:
            data["before"] = read_side(
                exp / test["before"]["measurements"], scanned_again, r, (w, h)
            )
            data["before"]["q"] = test["before"]["quality"]
        after = read_side(
            exp / test["after"]["measurements"], filename, r, (w, h), data["before"]["refs"]
        )
        layout, _ = panel(sheet)
        after.update(
            q=test["after"]["quality"],
            outcome=test["outcome"],
            ext=test["extremes"],
            c=[p.p_written for p in layout.wedge_patches("A")],
            checks=[k["message_it"] for k in test["criteria"]],
            ver=v,
        )
        data["cases"][branch] = after
        print(f"{branch:12} {test['outcome']:18} MAE {after['q']['mae']:.6f}", flush=True)
    return data


def render(data, lange):
    """Keep local paths and raw filenames out of shareable notebooks."""
    if lange:
        data = {**data, "subject": "lange"}
    source = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    return source.replace("__MEASURES__", payload.replace("<", r"\u003c"))


def main():
    parser = argparse.ArgumentParser(
        description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "foto",
        nargs="?",
        type=Path,
        help="TIFF, JPEG o PNG. Senza foto uso il ritratto di Grace Hopper incluso in Matplotlib.",
    )
    parser.add_argument(
        "--uscita",
        type=Path,
        default=Path.home() / "printlab-studio",
        help="Cartella dove creare una nuova sottocartella per la prova.",
    )
    parser.add_argument(
        "--conserva",
        action="store_true",
        help="Conserva TIFF e report nativi, circa 520 MB più le copie della foto.",
    )
    args = parser.parse_args()
    default = args.foto is None
    photo = (
        Path(get_sample_data("grace_hopper.jpg", asfileobj=False))
        if default
        else args.foto.expanduser().resolve()
    )
    if not photo.is_file():
        parser.error(f"Foto assente: {photo}")
    if printlab.__version__ != "0.2.0":
        print(f"Versione {printlab.__version__}. La lezione è stata provata con Print Lab 0.2.0.")
    lange = not default and is_lange(photo)
    parent = args.uscita.expanduser().resolve()
    parent.mkdir(exist_ok=True, parents=True)
    target = Path(tempfile.mkdtemp(prefix="ritratto-", dir=parent))
    print("Prova isolata in", target, flush=True)
    if args.conserva:
        data = simulate(target, photo, default)
    else:
        with tempfile.TemporaryDirectory(prefix="sim-", dir=target) as work:
            data = simulate(Path(work), photo, default)
    filename = "PrintLab-01B-migrant-mother.html" if lange else "PrintLab-01-ritratto.html"
    html = target / filename
    html.write_text(render(data, lange), encoding="utf-8")
    print("Apri nel browser", html)
    print("Simulazione didattica. I profili di prova non vanno usati in laboratorio.")


if __name__ == "__main__":
    main()
