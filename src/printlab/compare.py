"""`printlab compare`: several measured sheets in the same charts (experiments for the curious).

Each sheet is fitted against the same target; nothing is written in the experiments."""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from printlab.calibrate.fit import FitError, WedgeFit, fit_measurements
from printlab.core.target import TargetSpec
from printlab.experiment import (
    MEASUREMENTS_FILE,
    ExperimentError,
    folder_name,
    latest_measured_sheet,
)
from printlab.io.hashing import sha256_file
from printlab.model.measurement import SheetMeasurements
from printlab.version import __version__

MAX_SHEETS: Final = 6
"""More lines than this in one chart cannot be told apart."""
_SPEC = re.compile(r"^(?P<exp>[^:/\\]+?)(?::(?P<sheet>v[0-9]))?$")


@dataclass(frozen=True)
class Compared:
    label: str
    source: Path
    sha256: str
    fit: WedgeFit


@dataclass(frozen=True)
class CompareResult:
    sheets: list[Compared]
    target: TargetSpec
    created: datetime
    tool_version: str


def resolve(spec: str, experiments: Path) -> tuple[str, Path]:
    """``CAL-01`` (last measured sheet), ``CAL-01:v1``, or a path to ``measurements.json``."""
    path = Path(spec).expanduser()
    if path.suffix == ".json":
        if not path.is_file():
            raise ExperimentError(f"file di misure non trovato: {path}")
        return f"{path.parent.parent.name} {path.parent.name}", path
    m = _SPEC.match(spec)
    if m is None:
        raise ExperimentError(
            f"'{spec}' non è una misura: usa CAL-01, CAL-01:v1 o il percorso di un "
            "measurements.json"
        )
    folder = experiments / m["exp"]
    if not folder.is_dir():
        raise ExperimentError(f"esperimento non trovato: {folder}")
    sheet = m["sheet"] or latest_measured_sheet(folder)
    path = folder / folder_name("measure", sheet) / MEASUREMENTS_FILE
    if not path.is_file():
        raise ExperimentError(f"il foglio {sheet} di {m['exp']} non è misurato: {path}")
    return f"{m['exp']} {sheet}", path


def compare(specs: list[str], experiments: Path, target: TargetSpec) -> CompareResult:
    if not 2 <= len(specs) <= MAX_SHEETS:
        raise ExperimentError(f"servono da 2 a {MAX_SHEETS} misure da confrontare")
    sheets: list[Compared] = []
    seen: set[Path] = set()
    for spec in specs:
        label, path = resolve(spec, experiments)
        if path.resolve() in seen:
            raise ExperimentError(f"{spec}: questa misura è già nel confronto")
        seen.add(path.resolve())
        try:
            meas = SheetMeasurements.from_json(path.read_bytes())
        except (OSError, ValueError) as exc:
            raise ExperimentError(f"{spec}: {path} non è un file di misure valido") from exc
        try:
            fit = fit_measurements(meas, target)
        except (FitError, ValueError) as exc:
            raise ExperimentError(f"{label}: {exc}") from exc
        sheets.append(Compared(label, path, sha256_file(path), fit))
    spaces = {s.fit.measurements.space for s in sheets}
    if len(spaces) > 1:
        raise ExperimentError(
            "le misure usano spazi diversi ("
            + ", ".join(sorted(spaces))
            + "): i toni non sono confrontabili. Rimisura con lo stesso --space."
        )
    created = datetime.now().astimezone().replace(microsecond=0)
    return CompareResult(sheets, target, created, __version__)
