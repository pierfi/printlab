"""The virtual lab for the tutorial (docs/tutorial.md): it plays the part of the lab and of the
user's darkroom, so that the whole first calibration can be tried without film, paper or scanner.

- ``strisce``: the phone photo of a strip test (step 3).
- ``stampa``: a sheet of an experiment printed on film, contact printed with ``REF_PAPER``
  covered by a card, and scanned (steps 2b, 4, 5 and 7b, 8, 9a).
- ``catena``: the chain of the diary filled in with the virtual materials (step 1, which in a
  real experiment the user writes in ``manifest.json`` or on the Esperimenti page).

Everything is synthetic and deterministic (fixed seeds): the curves it leads to are examples,
never a calibration of a real chain.

    uv run python examples/laboratorio_virtuale.py --help
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike, NDArray

from printlab.experiment import (
    ExperimentError,
    experiment_folder,
    folder_name,
    load_layout,
    load_manifest,
    update_chain,
)
from printlab.io.images import read_tiff, write_tiff
from printlab.sim.chain import (
    s_curve_with_blue_plateau,
    shape_drift,
    smooth_s_curve,
    soft_paper,
)
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print
from printlab.sim.striptest import SCENARIOS, simulate_photo

Response = Callable[[ArrayLike], NDArray[np.float64]]

CHAINS: dict[str, tuple[Response, str]] = {
    "plateau-blu": (
        s_curve_with_blue_plateau,
        "sovraesposta: le ombre si chiudono in un blu piatto (il caso tipico della prima prova)",
    ),
    "regolare": (smooth_s_curve, "una S morbida, senza plateau"),
    "deriva": (
        shape_drift,
        "la catena regolare un altro giorno (stesura, asciugatura): estremi uguali, "
        "mezzitoni un po' più scuri",
    ),
    "carta-morbida": (soft_paper, "una carta con meno contrasto"),
}
STRIP_SCENARIO = "clean-edge"
"""A clean phone photo, 48 h after the wash, with the covered band at the top of the strips."""
SCAN_DPI = 200.0
"""Below the 600 dpi of the real scan, so that the tutorial runs in seconds; same geometry."""
VIRTUAL_CHAIN: dict[str, object] = {
    "lab": "laboratorio virtuale",
    "printer": "simulata",
    "film": "simulata",
    "driver_settings": "nessuna gestione colore",
    "paper": "carta simulata",
    "chemistry": "cianotipia classica (simulata)",
    "coating": "simulata",
    "uv_source": "LED 365 nm (simulata)",
    "uv_distance_cm": 20.0,
    "wash": "simulato",
    "dry_hours": 24.0,
}
"""The diary of the virtual chain: every field says that nothing here is a real material."""
DEFAULT_EXPOSURE_S = 600.0


def strip_photo(out: Path, seed: int) -> str:
    """Write the strip-test photo and return the ``printlab basetime`` options that describe it."""
    sc = SCENARIOS[STRIP_SCENARIO]
    ph = simulate_photo(sc, np.random.default_rng(seed))
    if ph.jpeg is None:  # pragma: no cover - the scenario is a JPEG
        raise SystemExit("lo scenario delle strisce non produce un JPEG")
    out = out.with_suffix(".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(ph.jpeg)
    t = sc.test
    times = ",".join(f"{m:g}" for m in t.times_min)
    x, y, w, h = ph.crop
    full = (x, y) == (0, 0) and (h, w) == ph.pixels.shape[:2]
    crop = "" if full else f" --crop {x},{y},{w},{h}"
    return (
        f"{out}\n"
        f"opzioni per basetime: --times {times} --paper {t.paper} --direction {t.direction} "
        f"--paper-edge {t.paper_edge}{crop} "
        f"--hours-since-wash {t.hours_since_wash:g} --no-peroxide"
    )


def fill_chain(exp: Path) -> float:
    """Write the virtual chain in the diary; the exposure is the saved base time, if any."""
    exposure = load_manifest(exp).basetime_s or DEFAULT_EXPOSURE_S
    update_chain(exp, {**VIRTUAL_CHAIN, "exposure_s": exposure})
    return exposure


def sheet_folder(exp: Path, version: str) -> Path:
    folder = exp / folder_name("sheet", version)
    if not folder.is_dir():
        raise ExperimentError(f"il foglio {version} non c'è: prima 'printlab sheet'.")
    return folder


def print_and_scan(
    exp: Path, version: str, out: Path, *, chain: str, seed: int, rotate_deg: float
) -> Path:
    """Contact print of a sheet with ``REF_PAPER`` covered by a card, then an RGB 16-bit scan."""
    folder = sheet_folder(exp, version)
    layout = load_layout(exp, version)
    tiff = folder / f"{layout.sheet_id}_{layout.page.ppi}ppi_MIRRORED.tif"
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(tiff),
        layout.page.ppi,
        CHAINS[chain][0],
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    params = ScanParams(dpi=SCAN_DPI, rotate_deg=rotate_deg, grain=0.01, dust=4)
    scan = scan_print(y, layout.page.ppi, np.random.default_rng(seed), params)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_tiff(out, scan, SCAN_DPI)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="laboratorio_virtuale",
        description="Il laboratorio virtuale del tutorial: dati sintetici, mai una calibrazione.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_strips = sub.add_parser("strisce", help="foto del test a strisce (passo 3)")
    p_strips.add_argument("out", type=Path, help="file della foto (.jpg)")
    p_strips.add_argument("--seme", type=int, default=7)

    p_print = sub.add_parser(
        "stampa", help="stampa a contatto e scansione di un foglio (passi 2b-5, 7b-9a)"
    )
    p_print.add_argument("experiment_id", help="esperimento, es. CAL-01")
    p_print.add_argument("out", type=Path, help="file della scansione (.tif)")
    p_print.add_argument("--foglio", default="v0", help="versione del foglio: v0, v1, v2...")
    p_print.add_argument("--catena", choices=sorted(CHAINS), default="regolare")
    p_print.add_argument("--seme", type=int, default=1, help="rumore della scansione")
    p_print.add_argument("--rotazione", type=float, default=0.6, help="gradi sul vetro")
    p_print.add_argument("--root", type=Path, default=None, help="cartella degli esperimenti")

    p_chain = sub.add_parser("catena", help="compila la catena del diario (passo 1)")
    p_chain.add_argument("experiment_id", help="esperimento, es. CAL-01")
    p_chain.add_argument("--root", type=Path, default=None, help="cartella degli esperimenti")

    sub.add_parser("catene", help="le catene simulate disponibili")

    args = parser.parse_args(argv)
    try:
        if args.command == "strisce":
            print(strip_photo(args.out, args.seme))
        elif args.command == "catena":
            exposure = fill_chain(experiment_folder(args.experiment_id, args.root))
            print(f"Catena del laboratorio virtuale nel diario, esposizione {exposure:g} s.")
        elif args.command == "catene":
            for name, (_, text) in CHAINS.items():
                print(f"{name:14} {text}")
        else:
            exp = experiment_folder(args.experiment_id, args.root)
            out = print_and_scan(
                exp,
                args.foglio,
                args.out,
                chain=args.catena,
                seed=args.seme,
                rotate_deg=args.rotazione,
            )
            print(f"{out} (foglio {args.foglio}, catena {args.catena}, {SCAN_DPI:g} dpi)")
    except ExperimentError as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
