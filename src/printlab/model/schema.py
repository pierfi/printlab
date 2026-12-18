"""Export of the JSON Schemas of the data models to ``docs/schema/``."""

import json
from pathlib import Path

from printlab.model.base import PrintlabModel
from printlab.model.basetime import BasetimeRecord
from printlab.model.experiment import ExperimentManifest
from printlab.model.export import ExportManifest
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.model.negative import NegativeManifest
from printlab.model.profile import Profile
from printlab.model.verify import PaperCheckResult, VerifyResult

SCHEMAS: dict[str, type[PrintlabModel]] = {
    "profile": Profile,
    "layout": SheetLayout,
    "experiment": ExperimentManifest,
    "measurements": SheetMeasurements,
    "negative": NegativeManifest,
    "verify": VerifyResult,
    "papercheck": PaperCheckResult,
    "basetime": BasetimeRecord,
    "export": ExportManifest,
}


def render_schema(model: type[PrintlabModel]) -> str:
    schema = model.model_json_schema(by_alias=True, mode="serialization")
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def export_schemas(directory: Path) -> list[Path]:
    """Write ``<name>.schema.json`` for every model; returns the written paths."""
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in SCHEMAS.items():
        path = directory / f"{name}.schema.json"
        path.write_text(render_schema(model), encoding="utf-8")
        written.append(path)
    return written
