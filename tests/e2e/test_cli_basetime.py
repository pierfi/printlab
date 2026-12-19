"""`printlab basetime` end to end: init → simulated phone JPEG → reading, copy, report, --save."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.hashing import sha256_file
from printlab.model.basetime import BasetimeRecord
from printlab.model.experiment import ExperimentManifest
from printlab.sim.striptest import SCENARIOS, simulate_photo

pytestmark = pytest.mark.e2e

runner = CliRunner()
MARGIN = 30
TIMES = "2,4,7,10,13,16"


def run(*args: str):  # type: ignore[no-untyped-def]
    return runner.invoke(app, list(args))


def _photo(path: Path, scenario: str, margin: int = MARGIN) -> tuple[Path, str]:
    sc = SCENARIOS[scenario]
    sc = replace(sc, test=replace(sc.test, margin_px=margin))
    ph = simulate_photo(sc, np.random.default_rng(5))
    assert ph.jpeg is not None
    path.write_bytes(ph.jpeg)
    return path, ",".join(str(v) for v in ph.crop)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "exp"
    assert run("init", "CAL-01", "--root", str(root)).exit_code == 0
    return root


def _args(root: Path, photo: Path, crop: str, *extra: str) -> list[str]:
    return [
        "basetime", "CAL-01", str(photo), "--times", TIMES, "--paper", "first",
        "--direction", "horizontal", "--crop", crop, "--paper-edge", "start",
        "--hours-since-wash", "48", "--no-peroxide", "--root", str(root), *extra,
    ]  # fmt: skip


def test_basetime_reads_copies_and_saves(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    before = sha256_file(photo)
    res = run(*_args(root, photo, crop, "--save"))
    assert res.exit_code == 0, res.output
    assert "Tempo base proposto: 10 min" in res.output
    assert "Salvato nel manifest" in res.output
    assert "giudizio visivo" in res.output
    exp = root / "CAL-01"
    folder = exp / "03_basetime"
    assert sha256_file(photo) == before  # the input is never touched
    assert sha256_file(folder / photo.name) == before
    rec = BasetimeRecord.from_json((folder / "basetime.json").read_bytes())
    assert rec.source.sha256 == before
    assert rec.source.kind == "phone_photo"
    assert rec.source.trust == "relative"
    assert rec.source.crop_px == tuple(int(v) for v in crop.split(","))
    assert rec.source.exif.camera_tags
    assert rec.criterion.t_base_s == 600.0
    assert rec.linearization == "srgb_approx"
    assert rec.fit is not None
    assert rec.fit.indicative
    assert rec.hours_since_wash == 48
    assert rec.peroxide is False
    m = ExperimentManifest.from_json((exp / "manifest.json").read_bytes())
    assert m.basetime_s == 600.0
    step = next(s for s in m.steps if s.number == "3")
    assert step.status == "done"
    roles = {f.role: f for f in m.files if f.step == "3"}
    assert set(roles) == {"basetime-photo", "basetime", "basetime-preview", "basetime-report"}
    assert roles["basetime-photo"].sha256 == before
    html = (folder / "basetime_report.html").read_text(encoding="utf-8")
    assert "<script" not in html
    assert 'src="http' not in html
    assert "indicativo, non usato per il tempo base" in html
    assert "tau" not in res.output.lower()
    assert (folder / "basetime_preview.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_rerun_needs_force_and_photos_are_never_replaced(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    assert run(*_args(root, photo, crop)).exit_code == 0
    again = run(*_args(root, photo, crop))
    assert again.exit_code == 1
    assert "--force" in again.output
    assert run(*_args(root, photo, crop, "--force")).exit_code == 0
    other_dir = tmp_path / "altra"
    other_dir.mkdir()
    other, _ = _photo(other_dir / "strisce.jpg", "uneven")  # same name, other content
    res = run(*_args(root, other, crop, "--force"))
    assert res.exit_code == 1
    assert "non si sovrascrivono" in res.output
    m = ExperimentManifest.from_json((root / "CAL-01" / "manifest.json").read_bytes())
    assert m.basetime_s is None  # never saved without --save


def test_errors_in_the_photo_block_save(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "bruciata.jpg", "clipped")
    res = run(*_args(root, photo, crop, "--save"))
    assert res.exit_code == 1
    assert "PHOTO_CLIPPED" in res.output
    assert "NON salvato" in res.output
    assert "Come rifare la foto" in res.output
    m = ExperimentManifest.from_json((root / "CAL-01" / "manifest.json").read_bytes())
    assert m.basetime_s is None
    assert next(s for s in m.steps if s.number == "3").status == "todo"


def test_the_copy_is_refused_by_measure(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    assert run(*_args(root, photo, crop)).exit_code == 0
    copy = root / "CAL-01" / "03_basetime" / photo.name
    res = run("measure", "CAL-01", str(copy), "--root", str(root))
    assert res.exit_code == 1
    assert "INPUT_IS_PHOTO" in res.output


def test_bad_inputs(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    heic = tmp_path / "IMG_0001.heic"
    heic.write_bytes(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic")
    res = run(*_args(root, heic, crop))
    assert res.exit_code == 1
    assert "Esporta in JPEG" in res.output
    res = run(*_args(root, photo, "0,0,99999,10"))
    assert res.exit_code == 1
    assert "--crop" in res.output
    res = run(*_args(root, photo, crop)[:4], "--times", "2", "--paper", "first",
              "--direction", "horizontal", "--root", str(root))  # fmt: skip
    assert res.exit_code == 2
    wrong_side = run(
        "basetime", "CAL-01", str(photo), "--times", TIMES, "--paper", "last",
        "--direction", "horizontal", "--crop", crop, "--root", str(root),
    )  # fmt: skip
    assert wrong_side.exit_code == 1
    assert "--paper" in wrong_side.output


def test_seconds_unit(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    seconds = ",".join(str(int(v) * 60) for v in TIMES.split(","))
    args = _args(root, photo, crop)
    args[args.index(TIMES)] = seconds
    res = run(*args, "--unit", "s")
    assert res.exit_code == 0, res.output
    assert "Tempo base proposto: 10 min" in res.output


def test_a_reading_not_saved_keeps_the_manifest_value_and_says_so(
    root: Path, tmp_path: Path
) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    assert run(*_args(root, photo, crop, "--save")).exit_code == 0
    other_dir = tmp_path / "nuova"
    other_dir.mkdir()
    clipped, _ = _photo(other_dir / "bruciata.jpg", "clipped")
    res = run(*_args(root, clipped, crop, "--save", "--force"))
    assert res.exit_code == 1
    assert "non viene da questa lettura" in res.output
    m = ExperimentManifest.from_json((root / "CAL-01" / "manifest.json").read_bytes())
    assert m.basetime_s == 600.0  # possibly the user's own judgement: never cleared
    assert "non salvata" in m.notes[-1]


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("2,4,7,10", [2, 4, 7, 10]),
        ("2 4 7", [2, 4, 7]),
        ("0.5,1,1.5", [0.5, 1, 1.5]),
        ("0,5;1;1,5", [0.5, 1, 1.5]),
        ("0,5; 1 ;2", [0.5, 1, 2]),
    ],
)
def test_times_accept_the_decimal_comma_with_semicolons(text: str, values: list[float]) -> None:
    from printlab.cli import parse_times

    assert parse_times(text) == values


def test_save_fills_an_empty_exposure_of_the_chain(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    res = run(*_args(root, photo, crop, "--save"))
    assert res.exit_code == 0, res.output
    assert "Esposizione della catena: 10 min, come il tempo base" in res.output
    m = ExperimentManifest.from_json((root / "CAL-01" / "manifest.json").read_bytes())
    assert m.chain.exposure_s == m.basetime_s == 600.0


def test_save_keeps_an_exposure_written_by_the_user(root: Path, tmp_path: Path) -> None:
    path = root / "CAL-01" / "manifest.json"
    m = ExperimentManifest.from_json(path.read_bytes())
    m.chain.exposure_s = 480.0
    path.write_text(m.to_json(), encoding="utf-8")
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    res = run(*_args(root, photo, crop, "--save"))
    assert res.exit_code == 0, res.output
    assert "L'esposizione della catena resta 8 min" in res.output
    m = ExperimentManifest.from_json(path.read_bytes())
    assert m.basetime_s == 600.0
    assert m.chain.exposure_s == 480.0
    assert any("va cambiata a mano" in n for n in m.notes)


def test_save_says_nothing_of_an_exposure_equal_to_the_base_time(
    root: Path, tmp_path: Path
) -> None:
    path = root / "CAL-01" / "manifest.json"
    m = ExperimentManifest.from_json(path.read_bytes())
    m.chain.exposure_s = 600.0
    path.write_text(m.to_json(), encoding="utf-8")
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    res = run(*_args(root, photo, crop, "--save"))
    assert res.exit_code == 0, res.output
    assert "Esposizione della catena" not in res.output
    assert "esposizione della catena" not in res.output


def test_a_reading_not_saved_leaves_the_exposure_empty(root: Path, tmp_path: Path) -> None:
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    assert run(*_args(root, photo, crop)).exit_code == 0
    m = ExperimentManifest.from_json((root / "CAL-01" / "manifest.json").read_bytes())
    assert m.chain.exposure_s is None


def test_a_new_saved_reading_moves_an_exposure_that_followed_the_old_one(
    root: Path, tmp_path: Path
) -> None:
    """The first save filled the exposure: a later save with another base time moves it too,
    instead of treating it as a value written by the user."""
    photo, crop = _photo(tmp_path / "strisce.jpg", "clean-edge")
    assert run(*_args(root, photo, crop, "--save")).exit_code == 0
    path = root / "CAL-01" / "manifest.json"
    m = ExperimentManifest.from_json(path.read_bytes())
    m.basetime_s = m.chain.exposure_s = 420.0  # as if the first reading had proposed 7 min
    path.write_text(m.to_json(), encoding="utf-8")
    res = run(*_args(root, photo, crop, "--save", "--force"))
    assert res.exit_code == 0, res.output
    assert "Esposizione della catena: 10 min, come il tempo base" in res.output
    assert "resta" not in res.output
    m = ExperimentManifest.from_json(path.read_bytes())
    assert m.chain.exposure_s == m.basetime_s == 600.0
