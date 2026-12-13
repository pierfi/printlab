"""R-01 cross-check with CyanoLUT (MIT, © 2026 Alberto Areta) on the same readings.

The golden files hold CyanoLUT's own output, computed by its JavaScript functions through node
(docs/research/scripts/r01_cyanolut_cross.py, commit and date inside each file). The two tools
must agree on the chain: printed through our estimated response, CyanoLUT's curve must give what
CyanoLUT aims for (print density linear in the negative value), ours what we aim for (``y = p``).
They differ only in the target (R-06).
"""

import json
from pathlib import Path

import numpy as np
import pytest

from printlab.core.target import LINEAR
from printlab.core.tonal import fit_response, invert
from printlab.core.units import wedge_codes

pytestmark = pytest.mark.e2e

GOLDEN = Path(__file__).parents[1] / "golden" / "cyanolut"
P = wedge_codes(21)
Q = np.linspace(0, 1, 256)


def load(name: str) -> dict:  # type: ignore[type-arg]
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.mark.parametrize("name", ["ideal", "plateau-blue"])
def test_both_tools_invert_the_same_chain(name: str) -> None:
    g = load(name)
    m = np.array(g["m_wedge_a_by_p"])
    md, mw = g["m_dmax"], g["m_white"]
    f = fit_response(P, np.clip((m - md) / (mw - md), 0, 1))

    lut = np.array(g["lut"], dtype=np.float64) / 255  # negative gray -> corrected negative gray
    c_theirs = 1 - np.interp(1 - Q, Q, lut)  # the same correction on the positive (n = 1 − p')
    c_ours = invert(f, LINEAR)(Q)

    def density(c: np.ndarray) -> np.ndarray:
        """Print density relative to the lightest step, as CyanoLUT measures it."""
        printed = md + f(c) * (mw - md)
        return -np.log10(printed) + np.log10(m.max())

    d_max = float(-np.log10(m.min()) + np.log10(m.max()))
    # CyanoLUT's aim: density linear in the negative value n = 1 − p (8-bit LUT: ~1/255 steps)
    assert np.mean(np.abs(density(c_theirs) - d_max * (1 - Q))) < 0.01
    # ours: normalized red linear in p
    assert np.mean(np.abs(f(c_ours) - Q)) < 0.002
    # same chain, different "linear": the curves part in the midtones (R-06)
    assert np.max(np.abs(c_theirs - c_ours)) > 0.04


def test_golden_records_its_source() -> None:
    for name in ("ideal", "plateau-blue"):
        g = load(name)
        assert "MIT" in g["source"]
        assert len(g["commit"]) == 40
        assert len(g["lut"]) == 256
        assert g["lut"] == sorted(g["lut"])
