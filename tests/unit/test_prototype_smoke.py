"""Smoke test of the math: run the reference prototype and check the numbers quoted in MATH.md.

The prototype is kept verbatim in docs/prototypes/. Its numbers depend on the exact sequence of
random draws, so they are checked here as a golden output; the package tests (M1) check
properties instead.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def prototype_output(repo_root: Path) -> str:
    script = repo_root / "docs" / "prototypes" / "math_check.py"
    proc = subprocess.run(
        [sys.executable, "-I", str(script)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return proc.stdout


def _pair(out: str, label: str) -> tuple[float, float]:
    match = re.search(re.escape(label) + r": MAE=([\d.]+) max=([\d.]+)", out)
    assert match, f"riga '{label}' non trovata nell'output del prototipo"
    return float(match.group(1)), float(match.group(2))


def test_composition_table_math_section_8(prototype_output: str) -> None:
    # MATH §8: right order c1(c2(p)) vs wrong order c2(c1(p))
    assert _pair(prototype_output, "giusto  c1(c2(p))") == (0.006, 0.015)
    assert _pair(prototype_output, "sbagliato c2(c1(p))") == (0.018, 0.046)


def test_inversion_round_trip_math_section_7_1(prototype_output: str) -> None:
    match = re.search(r"round-trip max err: ([\d.e+-]+)", prototype_output)
    assert match
    assert float(match.group(1)) < 5e-6


def test_useful_levels_math_section_7_3(prototype_output: str) -> None:
    assert "livelli distinti usati su 256: 153" in prototype_output


def test_stop_criterion_example_math_section_8(prototype_output: str) -> None:
    # second iteration does not improve: max error 0.009 -> 0.013 with sigma = 0.006
    assert "v1  MAE=0.004  max=0.009" in prototype_output
    assert "v2  MAE=0.005  max=0.013" in prototype_output
