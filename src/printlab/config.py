"""User settings and defaults. Defaults are provisional until the open decisions are closed
(PLAN §11: D1 ppi, D2 format, D4 steps, D5 space/target, D6 data folder)."""

import os
from pathlib import Path

from printlab.core.target import LINEAR, TargetSpec
from printlab.model.common import MeasurementSpace

DEFAULT_PPI = 360  # D1
DEFAULT_STEPS = 21  # D4
DEFAULT_SPACE: MeasurementSpace = "red"  # D5, R-06
DEFAULT_TARGET: TargetSpec = LINEAR  # D5, R-06

EXPERIMENTS_ENV = "PRINTLAB_EXPERIMENTS"
DEFAULT_DATA_DIR = Path("~/printlab-data")  # D6


def experiments_root(override: Path | None = None) -> Path:
    """Where experiments live: explicit override, then ``$PRINTLAB_EXPERIMENTS``, then
    ``~/printlab-data/experiments``. Always outside the git repository."""
    if override is not None:
        return override.expanduser()
    env = os.environ.get(EXPERIMENTS_ENV)
    if env:
        return Path(env).expanduser()
    return (DEFAULT_DATA_DIR / "experiments").expanduser()
