"""Common base for the JSON data models."""

from typing import Self

from pydantic import BaseModel, ConfigDict


class PrintlabModel(BaseModel):
    """Strict model: unknown fields are rejected, assignments are validated."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    def to_json(self) -> str:
        """Deterministic JSON (field order of the model, 2-space indent, trailing newline)."""
        return self.model_dump_json(indent=2) + "\n"

    @classmethod
    def from_json(cls, text: str | bytes) -> Self:
        return cls.model_validate_json(text)
