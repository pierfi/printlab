"""printlab init (step 1)."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.model.common import Process
from printlab.model.experiment import ExperimentManifest

runner = CliRunner()


def test_init_creates_manifest(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "CAL-01", "--root", str(tmp_path)])
    assert result.exit_code == 0, result.output
    man = ExperimentManifest.from_json((tmp_path / "CAL-01" / "manifest.json").read_text())
    assert man.id == "CAL-01"
    assert man.process is Process.CYANOTYPE_CLASSIC
    assert man.created.tzinfo is not None
    assert "Da compilare" in result.stdout


def test_init_ptpd(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "PTPD-01", "--process", "ptpd", "--root", str(tmp_path)])
    assert result.exit_code == 0
    man = ExperimentManifest.from_json((tmp_path / "PTPD-01" / "manifest.json").read_text())
    assert man.process is Process.PLATINUM_PALLADIUM


def test_init_never_overwrites(tmp_path: Path) -> None:
    (tmp_path / "CAL-01").mkdir()
    (tmp_path / "CAL-01" / "manifest.json").write_text("dati dell'utente")
    result = runner.invoke(app, ["init", "CAL-01", "--root", str(tmp_path)])
    assert result.exit_code == 1
    assert "non la sovrascrivo" in result.output
    assert (tmp_path / "CAL-01" / "manifest.json").read_text() == "dati dell'utente"


@pytest.mark.parametrize("bad", ["../escape", "a/b", "", "-x"])
def test_init_rejects_bad_names(tmp_path: Path, bad: str) -> None:
    result = runner.invoke(app, ["init", bad, "--root", str(tmp_path)])
    assert result.exit_code != 0
    assert not any(tmp_path.iterdir())


def test_init_uses_env_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRINTLAB_EXPERIMENTS", str(tmp_path / "data"))
    result = runner.invoke(app, ["init", "CAL-02"])
    assert result.exit_code == 0
    assert (tmp_path / "data" / "CAL-02" / "manifest.json").exists()
