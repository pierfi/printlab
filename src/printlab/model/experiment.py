"""Experiment manifest, schema ``printlab.experiment/1``: chain, steps, files, notes.

It is the "diary" of phase 1 (Notion 06). Step numbers match the experiment sub-folders.
"""

from datetime import date, datetime
from typing import Final, Literal, Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from printlab.model.base import PrintlabModel
from printlab.model.common import Chain, Process

EXPERIMENT_SCHEMA: Final = "printlab.experiment/1"
EXPERIMENT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"

Actor = Literal["piero", "tool", "lab"]
StepStatus = Literal["todo", "done", "skipped"]


class Step(PrintlabModel):
    number: str = Field(pattern=r"^[0-9]{1,2}[a-z]?$")
    actor: Actor
    title_it: str
    status: StepStatus = "todo"
    done_on: date | None = None
    notes: str = ""


class FileRecord(PrintlabModel):
    """A file of the experiment. Inputs (scans, photos) are immutable: the hash proves it."""

    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    role: str
    step: str | None = None
    added: datetime


def default_steps() -> list[Step]:
    """Steps 1-9b of phase 1 (docs/lab-workflow.md)."""
    rows: list[tuple[str, Actor, str]] = [
        ("1", "piero", "Fissa la catena"),
        ("2a", "tool", "Genera il foglio di calibrazione"),
        ("2b", "lab", "Stampa del foglio su pellicola"),
        ("3", "piero", "Tempo base con il test a strisce"),
        ("4", "piero", "Esposizione della scala al tempo base"),
        ("5", "lab", "Scansione di misura"),
        ("6", "tool", "Misura, curva e diagnosi"),
        ("7a", "tool", "Scala e foto di prova corrette"),
        ("7b", "lab", "Stampa del foglio corretto"),
        ("8", "piero", "Esposizione della verifica"),
        ("9a", "lab", "Scansione di verifica"),
        ("9b", "tool", "Confronto, decisione, profilo"),
    ]
    return [Step(number=n, actor=a, title_it=t) for n, a, t in rows]


class ExperimentManifest(PrintlabModel):
    schema_: Literal["printlab.experiment/1"] = Field(default=EXPERIMENT_SCHEMA, alias="schema")
    id: str = Field(pattern=EXPERIMENT_ID_PATTERN)
    created: datetime
    tool_version: str
    process: Process
    chain: Chain = Field(default_factory=Chain)
    basetime_s: float | None = Field(default=None, gt=0)
    steps: list[Step] = Field(default_factory=default_steps)
    files: list[FileRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    @field_validator("created")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("created must include a time zone")
        return v

    @model_validator(mode="after")
    def _unique_steps(self) -> Self:
        numbers = [s.number for s in self.steps]
        if len(numbers) != len(set(numbers)):
            raise ValueError("step numbers must be unique")
        return self
