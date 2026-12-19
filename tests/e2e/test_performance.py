"""PLAN §2.3: an A4 scan at 600 dpi (RGB, 16 bit, the format asked of the lab) is measured and
turned into a curve in less than 30 s on an ordinary PC.

Only ``measure`` and ``fit`` are timed: the virtual lab that prints and scans the sheet is not
part of the tool. On the development PC the two take about 4 s, so the threshold leaves room for
a slower machine, such as a CI runner.
"""

import time
from pathlib import Path

import numpy as np
import pytest

from printlab.experiment import (
    create_experiment,
    fit_profile,
    generate_sheet,
    load_layout,
    measure_scan,
)
from printlab.io.images import read_tiff, write_tiff
from printlab.model.common import Process
from printlab.sim.chain import smooth_s_curve
from printlab.sim.printing import contact_print
from printlab.sim.scanner import ScanParams, scan_print

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

LIMIT_S = 30.0
DPI = 600


def test_a4_scan_at_600_dpi_is_processed_in_less_than_30_s(tmp_path: Path) -> None:
    folder, _ = create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, tmp_path / "exp")
    generate_sheet(folder)  # 360 ppi, as for the lab
    layout = load_layout(folder)
    r = layout.patch("REF_PAPER").rect
    film = read_tiff(next((folder / "02_sheet_v0").glob("*_MIRRORED.tif")))
    y = contact_print(
        film, layout.page.ppi, smooth_s_curve, cards=((r.x_mm, r.y_mm, r.w_mm, r.h_mm),)
    )
    params = ScanParams(dpi=DPI, rotate_deg=0.5, grain=0.01, dust=4)
    scan = tmp_path / "scansione_a4_600dpi.tif"
    pixels = scan_print(y, layout.page.ppi, np.random.default_rng(1), params)
    assert pixels.ndim == 3
    assert pixels.shape[2] == 3
    assert min(pixels.shape[:2]) > 210 / 25.4 * DPI  # the whole A4 sheet, plus the margins
    write_tiff(scan, pixels, DPI)
    del pixels, y, film

    start = time.perf_counter()
    measure_scan(folder, scan)
    fit_profile(folder)
    elapsed = time.perf_counter() - start

    assert (folder / "06_profile_v0" / "profile.json").is_file()
    assert elapsed < LIMIT_S, f"misura e curva in {elapsed:.1f} s (soglia {LIMIT_S:g} s)"
