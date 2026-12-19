"""Virtual-lab helpers shared by the end-to-end tests: what the user and the lab do with a
sheet (contact print, scan), and a complete experiment built through the same module functions
that the CLI and the interface call."""

from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike, NDArray

from printlab.experiment import create_experiment, fit_profile, generate_sheet, measure_scan
from printlab.io.images import read_tiff, write_tiff
from printlab.model.common import Process
from printlab.model.layout import SheetLayout
from printlab.sim.chain import smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

PPI, DPI = 150, 200
"""Low resolutions keep the virtual lab fast; the geometry is the same as at 360/600."""
Response = Callable[[ArrayLike], NDArray[np.float64]]


def print_and_scan(
    sheet_folder: Path,
    out: Path,
    seed: int,
    response: Response = smooth_s_curve,
    rotate_deg: float = 0.5,
) -> Path:
    """What the user and the lab do with a sheet: contact print (REF_PAPER covered), scan."""
    layout = SheetLayout.from_json(next(sheet_folder.glob("*.layout.json")).read_bytes())
    r = layout.patch("REF_PAPER").rect
    y = contact_print(
        read_tiff(next(sheet_folder.glob("*_MIRRORED.tif"))),
        PPI,
        response,
        cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),),
    )
    params = ScanParams(dpi=DPI, rotate_deg=rotate_deg)
    write_tiff(out, scan_print(y, PPI, np.random.default_rng(seed), params), DPI)
    return out


def build_experiment(
    root: Path, lab: Path, *, name: str = "CAL-01", fit: bool = True, seed: int = 1
) -> Path:
    """init → sheet v0 → print and scan → measure (→ fit): the experiment folder."""
    folder, _ = create_experiment(name, Process.CYANOTYPE_CLASSIC, root)
    generate_sheet(folder, ppi=PPI)
    scan = print_and_scan(folder / "02_sheet_v0", lab / f"{name}_scan_v0.tif", seed)
    measure_scan(folder, scan)
    if fit:
        fit_profile(folder)
    return folder
