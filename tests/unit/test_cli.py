"""CLI smoke tests (M0 acceptance: --help and --version work)."""

import subprocess
import sys

from typer.testing import CliRunner

from printlab import __version__
from printlab.cli import app

runner = CliRunner()


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"printlab {__version__}"


def test_help_is_italian_and_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "calibrazione di negativi digitali" in result.stdout
    assert "info" in result.stdout


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "Usage" in result.stdout


def test_info_states_conventions() -> None:
    result = runner.invoke(app, ["info"])
    assert result.exit_code == 0
    assert "0 = nero/blu pieno, 1 = bianco carta" in result.stdout


def test_python_dash_m_entry_point() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "printlab", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.stdout.strip() == f"printlab {__version__}"
