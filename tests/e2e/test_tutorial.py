"""The tutorial (docs/tutorial.md) runs as written: every ```bash block, in order, on the virtual
lab, in a temporary data folder. Blocks marked ```console are shown to the reader, not run.

Each line is one of: ``unset`` of the folder variables (the test starts without any
``PRINTLAB_*`` variable), ``export PRINTLAB_DATA=...`` (redirected to the temporary folder),
``mkdir -p <dir>``, ``uv run printlab ...`` (the Typer app, in process) or
``uv run python examples/laboratorio_virtuale.py ...`` (the script's ``main``, in process).
Anything else fails the test, so the tutorial cannot drift into commands nobody runs.
"""

import importlib.util
import json
import os
import re
import shlex
from pathlib import Path
from types import ModuleType

import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.config import EXPERIMENTS_ENV, EXPORTS_ENV, NEGATIVES_ENV, PROOFS_ENV
from printlab.model.profile import Profile
from printlab.model.verify import VerifyResult

pytestmark = [pytest.mark.e2e, pytest.mark.slow]

REPO = Path(__file__).resolve().parents[2]
TUTORIAL = REPO / "docs" / "tutorial.md"
SCRIPT = REPO / "examples" / "laboratorio_virtuale.py"
FOLDER_VARIABLES = {EXPERIMENTS_ENV, NEGATIVES_ENV, EXPORTS_ENV, PROOFS_ENV}
"""Each moves one data folder and wins over PRINTLAB_DATA (config.py): the tutorial unsets them."""
BLOCK = re.compile(r"^```bash\n(.*?)^```", re.MULTILINE | re.DOTALL)


def bash_lines(text: str) -> list[str]:
    lines: list[str] = []
    for block in BLOCK.findall(text):
        for raw in block.splitlines():
            line = raw.split(" #", 1)[0].strip()
            if line and not line.startswith("#"):
                lines.append(line)
    return lines


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("laboratorio_virtuale", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tutorial(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data = tmp_path_factory.mktemp("printlab-tutorial")
    script = load_script()
    runner = CliRunner()
    saved = {k: v for k, v in os.environ.items() if k.startswith("PRINTLAB_")}
    for k in saved:  # only PRINTLAB_DATA, set by the tutorial, decides where files go
        del os.environ[k]
    try:
        for line in bash_lines(TUTORIAL.read_text(encoding="utf-8")):
            if line.startswith("unset "):
                assert set(line.split()[1:]) == FOLDER_VARIABLES, line
                continue
            if line.startswith("export PRINTLAB_DATA="):
                os.environ["PRINTLAB_DATA"] = str(data)
                continue
            words = [os.path.expandvars(w) for w in shlex.split(line)]
            assert "$" not in " ".join(words), f"variabile non impostata in: {line}"
            if words[:2] == ["mkdir", "-p"]:
                Path(words[2]).mkdir(parents=True, exist_ok=True)
            elif words[:3] == ["uv", "run", "printlab"]:
                res = runner.invoke(app, words[3:])
                assert res.exit_code == 0, f"{line}\n{res.output}"
            elif words[:4] == ["uv", "run", "python", "examples/laboratorio_virtuale.py"]:
                assert script.main(words[4:]) == 0, line
            else:
                pytest.fail(f"riga del tutorial che il test non sa eseguire: {line}")
    finally:
        os.environ.pop("PRINTLAB_DATA", None)
        os.environ.update(saved)
    return data


def test_tutorial_has_the_setup_and_runs_from_the_repository() -> None:
    lines = bash_lines(TUTORIAL.read_text(encoding="utf-8"))
    assert lines[0].startswith("unset ")
    assert lines[1] == "export PRINTLAB_DATA=~/printlab-tutorial"
    assert any(line.startswith("uv run printlab promote") for line in lines)


def test_tutorial_ends_with_an_accepted_v1_profile(tutorial: Path) -> None:
    exp = tutorial / "experiments" / "CAL-01"
    first = VerifyResult.from_json((exp / "09_verify_v1" / "verify.json").read_bytes())
    second = VerifyResult.from_json((exp / "09_verify_v2" / "verify.json").read_bytes())
    assert first.outcome == "refine"
    assert first.same_session
    assert second.outcome == "accepted"
    profile = Profile.from_json((exp / "09_profile_v1" / "profile.json").read_bytes())
    assert profile.id == "cal-01-v1"
    assert profile.status.value == "accepted"
    assert profile.chain.lab == "laboratorio virtuale"
    manifest = json.loads((exp / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["basetime_s"] == 600.0  # the 10 minutes quoted in the tutorial
    assert profile.chain.exposure_s == manifest["basetime_s"]
    assert profile.chain.file_format.ppi == 360  # the v0 sheet; corrected sheets keep it


def test_tutorial_leaves_everything_in_its_data_folder(tutorial: Path) -> None:
    assert next((tutorial / "negatives").glob("*_MIRRORED.tif"))
    assert (tutorial / "exports" / "cal-01-v1" / "LEGGIMI.txt").is_file()
    assert next((tutorial / "anteprime").rglob("*_anteprima.png"))
    assert (tutorial / "confronto.html").is_file()
    assert (tutorial / "lab" / "strisce.jpg").is_file()


def test_the_numbers_quoted_in_the_tutorial(tutorial: Path) -> None:
    exp = tutorial / "experiments" / "CAL-01"
    text = TUTORIAL.read_text(encoding="utf-8")
    first = VerifyResult.from_json((exp / "09_verify_v1" / "verify.json").read_bytes())
    emax = first.after.quality.emax
    assert f"{emax:.3f}".replace(".", ",") in text
    assert "Il tool propone **10 minuti**" in text
    assert load_script().CHAINS.keys() >= {"regolare", "deriva", "plateau-blu", "carta-morbida"}
