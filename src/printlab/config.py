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
DATA_ENV = "PRINTLAB_DATA"
DEFAULT_DATA_DIR = Path("~/printlab-data")  # D6


def data_root() -> Path:
    """The user's data folder: ``$PRINTLAB_DATA`` or ``~/printlab-data`` (D6). The default
    folders of experiments, negatives, exports and previews live inside it."""
    env = os.environ.get(DATA_ENV)
    return Path(env).expanduser() if env else DEFAULT_DATA_DIR.expanduser()


def experiments_root(override: Path | None = None) -> Path:
    """Where experiments live: explicit override, then ``$PRINTLAB_EXPERIMENTS``, then
    ``~/printlab-data/experiments``. Always outside the git repository."""
    if override is not None:
        return override.expanduser()
    env = os.environ.get(EXPERIMENTS_ENV)
    if env:
        return Path(env).expanduser()
    return data_root() / "experiments"


NEGATIVES_ENV = "PRINTLAB_NEGATIVES"
MAX_PIXELS_ENV = "PRINTLAB_MAX_PIXELS"


def negatives_root(override: Path | None = None) -> Path:
    """Where negatives are written: explicit override, then ``$PRINTLAB_NEGATIVES``, then
    ``~/printlab-data/negatives``."""
    if override is not None:
        return override.expanduser()
    env = os.environ.get(NEGATIVES_ENV)
    if env:
        return Path(env).expanduser()
    return data_root() / "negatives"


EXPORTS_ENV = "PRINTLAB_EXPORTS"


def exports_root(override: Path | None = None) -> Path:
    """Where curve exports are written: explicit override, then ``$PRINTLAB_EXPORTS``, then
    ``~/printlab-data/exports``."""
    if override is not None:
        return override.expanduser()
    env = os.environ.get(EXPORTS_ENV)
    if env:
        return Path(env).expanduser()
    return data_root() / "exports"


PROOFS_ENV = "PRINTLAB_PROOFS"


def proofs_root(override: Path | None = None) -> Path:
    """Where print previews are written: explicit override, then ``$PRINTLAB_PROOFS``, then
    ``~/printlab-data/anteprime``."""
    if override is not None:
        return override.expanduser()
    env = os.environ.get(PROOFS_ENV)
    if env:
        return Path(env).expanduser()
    return data_root() / "anteprime"


def max_input_pixels(override: int | None = None) -> int:
    """Largest input photo accepted (R-16): option, then ``$PRINTLAB_MAX_PIXELS``, then the
    default of :data:`printlab.io.images.MAX_INPUT_PIXELS`."""
    from printlab.io.images import MAX_INPUT_PIXELS

    if override is not None:
        value = override
    else:
        env = os.environ.get(MAX_PIXELS_ENV)
        try:
            value = int(env) if env else MAX_INPUT_PIXELS
        except ValueError as exc:
            raise ValueError(
                f"${MAX_PIXELS_ENV} deve essere un numero intero, non '{env}'"
            ) from exc
    if value <= 0:
        raise ValueError("il limite di pixel deve essere positivo")
    return value
