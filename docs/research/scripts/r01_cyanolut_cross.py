"""R-01: golden files for the CyanoLUT cross-check (tests/e2e/test_cross_cyanolut.py).

Simulates a sheet, measures it, hands the wedge A readings (8-bit medians, the way CyanoLUT
samples a browser canvas) to CyanoLUT's own functions through node, and stores input and output.

Run (needs node and a clone of CyanoLUT):
    uv run python docs/research/scripts/r01_cyanolut_cross.py ~/ref/CyanoLUT
"""

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np

from printlab.calibrate.fit import fit_measurements
from printlab.sim.scenarios import simulate
from printlab.targets.sheet import SheetSpec, build_sheet

HERE = Path(__file__).parent
GOLDEN = HERE.parents[2] / "tests" / "golden" / "cyanolut"


def main(clone: Path) -> None:
    commit = subprocess.run(
        ["git", "-C", str(clone), "log", "-1", "--format=%H %cs"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    sheet = build_sheet(SheetSpec("SIM", date(2026, 12, 13), "0.1.0", ppi=150))
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for name in ("ideal", "plateau-blue"):
        fit = fit_measurements(simulate(name, sheet, np.random.default_rng(1)))
        m = [r.m for r in fit.measurements.wedge("A")]  # p increasing: 0 = Dmax
        mean_by_n = [float(np.round(v * 255)) for v in m[::-1]]  # CyanoLUT: negative gray
        out = subprocess.run(
            ["node", str(HERE / "r01_cyanolut_run.mjs"), str(clone / "index.html")],
            input=json.dumps({"mean_0_255": mean_by_n}),
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(out.stdout)
        golden = {
            "source": "CyanoLUT (MIT, © 2026 Alberto Areta), github.com/alareta/CyanoLUT",
            "commit": commit[0],
            "commit_date": commit[1],
            "scenario": name,
            "note": "steps in CyanoLUT order: negative gray 0 (black film) -> 255 (clear film)",
            "m_wedge_a_by_p": m,
            "m_dmax": fit.refs.m_dmax,
            "m_white": fit.refs.m_white,
            "mean_0_255": mean_by_n,
            "lut": result["lut"],
        }
        path = GOLDEN / f"{name}.json"
        path.write_text(json.dumps(golden, indent=1) + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
