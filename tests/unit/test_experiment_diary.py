"""Experiment folders and the diary (manifest) edited by module functions, shared by the CLI and
the interface: create, list, chain, steps, notes, versions."""

from datetime import date
from pathlib import Path

import pytest

from printlab.experiment import (
    ExperimentError,
    add_note,
    create_experiment,
    experiment_folder,
    list_experiments,
    load_manifest,
    measured_versions,
    set_step,
    sheet_versions,
    update_chain,
)
from printlab.model.common import Process


@pytest.fixture
def exp(tmp_path: Path) -> Path:
    folder, _ = create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, tmp_path)
    return folder


def test_create_writes_manifest_with_empty_chain(exp: Path) -> None:
    man = load_manifest(exp)
    assert man.id == "CAL-01"
    assert "paper" in man.chain.missing_fields()
    assert man.created.tzinfo is not None


@pytest.mark.parametrize("name", ["", "-x", "a b", "ä", "x" * 65])
def test_create_refuses_bad_names(tmp_path: Path, name: str) -> None:
    with pytest.raises(ExperimentError, match="Nome non valido"):
        create_experiment(name, Process.CYANOTYPE_CLASSIC, tmp_path)


def test_create_never_overwrites(exp: Path) -> None:
    before = (exp / "manifest.json").read_bytes()
    with pytest.raises(ExperimentError, match="non la sovrascrivo"):
        create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, exp.parent)
    assert (exp / "manifest.json").read_bytes() == before


def test_experiment_folder(exp: Path) -> None:
    assert experiment_folder("CAL-01", exp.parent) == exp
    with pytest.raises(ExperimentError, match="non trovato"):
        experiment_folder("CAL-99", exp.parent)
    for bad in ("../CAL-01", "/tmp", "CAL-01/.."):
        with pytest.raises(ExperimentError, match="Nome non valido"):
            experiment_folder(bad, exp.parent)


def test_list_experiments_sorted_and_only_with_manifest(tmp_path: Path) -> None:
    for name in ("CAL-02", "CAL-01", "B"):
        create_experiment(name, Process.CYANOTYPE_CLASSIC, tmp_path)
    (tmp_path / "altro").mkdir()  # a folder without a manifest is not an experiment
    assert [p.name for p in list_experiments(tmp_path)] == ["B", "CAL-01", "CAL-02"]
    assert list_experiments(tmp_path / "manca") == []


def test_update_chain_fills_fields_and_empty_text_clears(exp: Path) -> None:
    man = update_chain(exp, {"paper": "  Canson XL Aquarelle  ", "exposure_s": 600})
    assert man.chain.paper == "Canson XL Aquarelle"
    assert man.chain.exposure_s == 600
    assert load_manifest(exp).chain.paper == "Canson XL Aquarelle"
    man = update_chain(exp, {"paper": ""})
    assert man.chain.paper is None


def test_update_chain_merges_file_format(exp: Path) -> None:
    man = update_chain(exp, {"file_format": {"ppi": 720}})
    assert man.chain.file_format.ppi == 720
    assert man.chain.file_format.bits == 16  # untouched


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        ({"exposure_s": -1}, "exposure_s"),
        ({"file_format": {"bits": 12}}, "bits"),
        ({"colore": "blu"}, "sconosciuto"),
    ],
)
def test_update_chain_rejects_and_keeps_file(exp: Path, fields: dict, match: str) -> None:  # type: ignore[type-arg]
    before = (exp / "manifest.json").read_bytes()
    with pytest.raises(ExperimentError, match=match):
        update_chain(exp, fields)
    assert (exp / "manifest.json").read_bytes() == before


def test_set_step_done_skipped_todo(exp: Path) -> None:
    man = set_step(exp, "3", status="done", day=date(2026, 12, 20), notes=" 8 min ")
    step = next(s for s in man.steps if s.number == "3")
    assert (step.status, step.done_on, step.notes) == ("done", date(2026, 12, 20), "8 min")
    man = set_step(exp, "3", status="todo")
    step = next(s for s in man.steps if s.number == "3")
    assert (step.status, step.done_on, step.notes) == ("todo", None, "8 min")
    man = set_step(exp, "3", status="done")
    assert next(s for s in man.steps if s.number == "3").done_on is not None  # today
    with pytest.raises(ExperimentError, match="non presente"):
        set_step(exp, "99", status="done")


def test_add_note(exp: Path) -> None:
    add_note(exp, "carta più umida del solito")
    assert load_manifest(exp).notes == ["carta più umida del solito"]
    with pytest.raises(ExperimentError, match="vuota"):
        add_note(exp, "   ")


def test_versions_follow_the_folders(exp: Path) -> None:
    assert sheet_versions(exp) == []
    assert measured_versions(exp) == []
    for folder in ("02_sheet_v0", "07_sheet_v1"):
        (exp / folder).mkdir()
        (exp / folder / "x.layout.json").write_text("{}")
    (exp / "07_sheet_v2").mkdir()  # no layout: not a sheet
    (exp / "06_profile_v0").mkdir()
    (exp / "06_profile_v0" / "measurements.json").write_text("{}")
    assert sheet_versions(exp) == ["v0", "v1"]
    assert measured_versions(exp) == ["v0"]


def test_editing_notes_keeps_the_recorded_date(exp: Path) -> None:
    set_step(exp, "3", status="done", day=date(2026, 12, 10))
    man = set_step(exp, "3", status="done", notes="8 min")
    step = next(s for s in man.steps if s.number == "3")
    assert (step.done_on, step.notes) == (date(2026, 12, 10), "8 min")
    set_step(exp, "4", status="skipped", day=date(2026, 12, 11))
    man = set_step(exp, "4", status="skipped", notes="rifatto dopo")
    assert next(s for s in man.steps if s.number == "4").done_on == date(2026, 12, 11)
