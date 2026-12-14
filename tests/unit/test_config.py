"""config.py: data folders and the input size limit (R-16)."""

from pathlib import Path

import pytest

from printlab.config import max_input_pixels, negatives_root
from printlab.io.images import MAX_INPUT_PIXELS


def test_negatives_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("PRINTLAB_NEGATIVES", raising=False)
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
