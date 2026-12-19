"""config.py: data folders and the input size limit (R-16)."""

from pathlib import Path

import pytest

from printlab.config import (
    data_root,
    experiments_root,
    exports_root,
    max_input_pixels,
    negatives_root,
    proofs_root,
)
from printlab.io.images import MAX_INPUT_PIXELS


def test_negatives_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("PRINTLAB_NEGATIVES", raising=False)
    monkeypatch.delenv("PRINTLAB_DATA", raising=False)
    assert negatives_root() == Path("~/printlab-data/negatives").expanduser()
    monkeypatch.setenv("PRINTLAB_NEGATIVES", str(tmp_path))
    assert negatives_root() == tmp_path
    assert negatives_root(tmp_path / "x") == tmp_path / "x"


def test_max_input_pixels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRINTLAB_MAX_PIXELS", raising=False)
    assert max_input_pixels() == MAX_INPUT_PIXELS
    monkeypatch.setenv("PRINTLAB_MAX_PIXELS", "1000")
    assert max_input_pixels() == 1000
    assert max_input_pixels(5) == 5
    monkeypatch.setenv("PRINTLAB_MAX_PIXELS", "tanti")
    with pytest.raises(ValueError, match="intero"):
        max_input_pixels()
    with pytest.raises(ValueError, match="positivo"):
        max_input_pixels(0)


def test_data_root_moves_every_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for var in (
        "PRINTLAB_EXPERIMENTS",
        "PRINTLAB_NEGATIVES",
        "PRINTLAB_EXPORTS",
        "PRINTLAB_PROOFS",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("PRINTLAB_DATA", raising=False)
    assert data_root() == Path("~/printlab-data").expanduser()
    monkeypatch.setenv("PRINTLAB_DATA", str(tmp_path))
    assert data_root() == tmp_path
    assert experiments_root() == tmp_path / "experiments"
    assert negatives_root() == tmp_path / "negatives"
    assert exports_root() == tmp_path / "exports"
    assert proofs_root() == tmp_path / "anteprime"
