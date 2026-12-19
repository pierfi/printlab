"""The interface (M8) driven by Streamlit's AppTest, without a browser, on experiments built in
the virtual lab. Every page only calls module functions: the tests check that the actions reach
them and that results and errors are shown."""

from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest
from tests.e2e.simlab import PPI, build_experiment, print_and_scan

from printlab.experiment import create_experiment, load_manifest
from printlab.model.common import Process
from printlab.model.measurement import SheetMeasurements
from printlab.sim.photo import write_sample_photo

pytestmark = pytest.mark.e2e
TIMEOUT = 120


def _page(name: str) -> None:
    import importlib

    from printlab.ui import state

    state.sidebar()
    importlib.import_module(f"printlab.ui.views.{name}").render()


def app(name: str, experiment: str | None = None) -> AppTest:
    at = AppTest.from_function(_page, args=(name,), default_timeout=TIMEOUT)
    if experiment is not None:
        at.session_state["experiment"] = experiment
    return at.run()


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private data folder: the tests never see the user's ~/printlab-data."""
    monkeypatch.setenv("PRINTLAB_DATA", str(tmp_path))
    for var in (
        "PRINTLAB_EXPERIMENTS",
        "PRINTLAB_NEGATIVES",
        "PRINTLAB_EXPORTS",
        "PRINTLAB_PROOFS",
    ):
        monkeypatch.delenv(var, raising=False)
    (tmp_path / "experiments").mkdir()
    return tmp_path


@pytest.fixture(scope="module")
def fitted(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A data folder with CAL-01 measured and fitted (profile cal-01-v0)."""
    base = tmp_path_factory.mktemp("data")
    build_experiment(base / "experiments", base)
    return base


@pytest.fixture
def fitted_data(fitted: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRINTLAB_DATA", str(fitted))
    for var in (
        "PRINTLAB_EXPERIMENTS",
        "PRINTLAB_NEGATIVES",
        "PRINTLAB_EXPORTS",
        "PRINTLAB_PROOFS",
    ):
        monkeypatch.delenv(var, raising=False)
    return fitted


def button(at: AppTest, label: str):  # type: ignore[no-untyped-def]
    return next(b for b in at.button if b.label == label)


def test_whole_app_loads_and_keeps_its_page_on_rerun(data: Path) -> None:
    at = AppTest.from_file(
        str(Path(__file__).parents[2] / "src" / "printlab" / "ui" / "app.py"),
        default_timeout=TIMEOUT,
    ).run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Esperimenti"]
    at.run()
    assert [t.value for t in at.title] == ["Esperimenti"]  # not lost to a pages/ folder


@pytest.mark.parametrize(
    "name", ["esperimenti", "foglio", "misura", "curva", "negativo", "profili"]
)
def test_every_page_loads_without_experiments(data: Path, name: str) -> None:
    at = app(name)
    assert not at.exception


def test_create_experiment_and_fill_the_diary(data: Path) -> None:
    at = app("esperimenti")
    at.text_input[0].input("CAL-01")
    button(at, "Crea").click()
    at.run()
    assert not at.exception
    folder = data / "experiments" / "CAL-01"
    assert (folder / "manifest.json").is_file()
    assert at.header[0].value.startswith("CAL-01")

    at.text_input(key="chain_CAL-01_paper").input("Canson XL Aquarelle")
    at.number_input(key="chain_CAL-01_exposure_s").set_value(600.0)
    button(at, "Salva la catena").click()
    at.run()
    chain = load_manifest(folder).chain
    assert chain.paper == "Canson XL Aquarelle"
    assert chain.exposure_s == 600

    at.selectbox(key="step_status_CAL-01_3").set_value("done")
    at.text_input(key="step_notes_CAL-01_3").input("8 minuti")
    button(at, "Salva i passi").click()
    at.run()
    step = next(s for s in load_manifest(folder).steps if s.number == "3")
    assert (step.status, step.notes) == ("done", "8 minuti")
    assert step.done_on is not None

    at.text_area(key="note_text").input("carta più umida")
    button(at, "Aggiungi la nota").click()
    at.run()
    assert load_manifest(folder).notes == ["carta più umida"]


def test_bad_name_is_explained(data: Path) -> None:
    at = app("esperimenti")
    at.text_input[0].input("a b")
    button(at, "Crea").click()
    at.run()
    assert any("Nome non valido" in e.value for e in at.error)


def test_sheet_page_generates_v0_and_shows_it(data: Path) -> None:
    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    at = app("foglio", "CAL-01")
    at.number_input[0].set_value(PPI)
    button(at, "Genera il foglio v0").click()
    at.run()
    assert not at.exception
    assert any("Foglio" in s.value for s in at.success)
    assert list((data / "experiments" / "CAL-01" / "02_sheet_v0").glob("*_MIRRORED.tif"))
    assert at.image  # the preview of the TIFF


def test_measure_page_measures_a_scan(data: Path) -> None:
    folder = build_experiment(data / "experiments", data, fit=False)
    scan = next((folder / "05_scan_v0").glob("*.tif"))
    at = app("misura", "CAL-01")
    assert not at.exception
    assert any(m.label == "Rilevamento" for m in at.metric)  # the existing measurement
    at.selectbox(key="m_scan_choice").set_value(str(scan.resolve()))
    at.checkbox(key="m_force").check()
    button(at, "Misura").click()
    at.run()
    assert not at.exception
    assert any("Misure salvate" in s.value for s in at.success)


def test_manual_corners_give_the_same_measurement(data: Path) -> None:
    """The fallback fields with the marker centres found automatically reproduce the readings."""
    folder = build_experiment(data / "experiments", data, fit=False)
    meas_path = folder / "06_profile_v0" / "measurements.json"
    auto = SheetMeasurements.from_json(meas_path.read_bytes())
    layout_path = next((folder / "02_sheet_v0").glob("*.layout.json"))
    from printlab.measure.detect import SheetLocation
    from printlab.model.layout import SheetLayout

    layout = SheetLayout.from_json(layout_path.read_bytes())
    loc = SheetLocation(
        homography=np.asarray(auto.detection.homography),
        flipped=auto.detection.flipped,
        reprojection_mm=auto.detection.reprojection_mm,
    )
    centres = layout.marker_centers_mm()
    pts = loc.to_px(np.array([centres[i] for i in sorted(centres)], dtype=np.float64))
    scan = next((folder / "05_scan_v0").glob("*.tif"))

    at = AppTest.from_function(_page, args=("misura",), default_timeout=TIMEOUT)
    at.session_state["experiment"] = "CAL-01"
    at.session_state[f"corners::{scan.resolve()}"] = pts.tolist()
    at.run()
    at.selectbox(key="m_scan_choice").set_value(str(scan.resolve()))
    at.toggle(key="m_manual").set_value(True)
    at.checkbox(key="m_force").check()  # v0 is already measured automatically
    at.run()
    button(at, "Misura con questi angoli").click()
    at.run()
    assert not at.exception, at.exception
    assert any("angoli manuali" in s.value for s in at.success), [e.value for e in at.error]
    manual = SheetMeasurements.from_json(meas_path.read_bytes())
    assert manual.detection.method == "manual"
    a = np.array([r.m for r in auto.wedge("A")])
    m = np.array([r.m for r in manual.wedge("A")])
    np.testing.assert_allclose(m, a, atol=0.01)


def test_curve_page_fits_and_shows_diagnostics(data: Path) -> None:
    build_experiment(data / "experiments", data, fit=False)
    at = app("curva", "CAL-01")
    button(at, "Calcola la curva").click()
    at.run()
    assert not at.exception
    assert any("cal-01-v0" in s.value for s in at.success)
    assert any(m.label == "Profilo" for m in at.metric)


def test_curve_page_without_measurements(data: Path) -> None:
    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    at = app("curva", "CAL-01")
    assert not at.exception
    assert any("Misura prima il foglio v0" in i.value for i in at.info)


def test_negative_page_makes_a_negative(fitted_data: Path, tmp_path: Path) -> None:
    write_sample_photo(fitted_data / "foto-prova-sintetica.tif", 200, 260)
    at = app("negativo", "CAL-01")
    photo = str((fitted_data / "foto-prova-sintetica.tif").resolve())
    at.selectbox(key="n_photo_choice").set_value(photo)
    at.selectbox(key="n_profile").set_value(1)  # the only profile, cal-01-v0
    at.number_input[0].set_value(4.0)
    at.number_input[1].set_value(5.0)
    at.number_input[2].set_value(150)
    at.checkbox(key="n_force").check()
    button(at, "Prepara il negativo").click()
    at.run()
    assert not at.exception, at.exception
    assert list((fitted_data / "negatives").rglob("*MIRRORED*.tif"))
    assert len(at.image) == 2  # before and after
    assert at.table


def test_profiles_page_exports(fitted_data: Path) -> None:
    at = app("profili", "CAL-01")
    assert not at.exception
    at.checkbox(key="p_export_force").check()
    button(at, "Esporta").click()
    at.run()
    assert not at.exception
    assert any("Esportazione" in s.value for s in at.success)
    assert (fitted_data / "exports" / "cal-01-v0").is_dir()


def test_errors_are_messages_not_tracebacks(data: Path) -> None:
    """A second sheet without 'rigenera' is refused by the module: a red message, no crash."""
    folder, _ = create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    at = app("foglio", "CAL-01")
    at.number_input[0].set_value(PPI)
    button(at, "Genera il foglio v0").click()
    at.run()
    print_and_scan(folder / "02_sheet_v0", data / "unused.tif", 1)  # the sheet is printable
    at = app("foglio", "CAL-01")
    at.number_input[0].set_value(PPI)
    button(at, "Genera il foglio v0").click()
    at.run()
    assert not at.exception
    assert any("esiste già" in e.value for e in at.error)


# Regressions from the review of the interface


def test_diary_forms_follow_the_chosen_experiment(data: Path) -> None:
    from printlab.experiment import update_chain

    root = data / "experiments"
    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, root)
    create_experiment("CAL-02", Process.CYANOTYPE_CLASSIC, root)
    update_chain(root / "CAL-01", {"paper": "Canson"})
    at = app("esperimenti", "CAL-01")
    assert at.text_input(key="chain_CAL-01_paper").value == "Canson"
    at.session_state["experiment"] = "CAL-02"
    at.run()
    assert at.text_input(key="chain_CAL-02_paper").value == ""
    button(at, "Salva la catena").click()
    at.run()
    assert load_manifest(root / "CAL-02").chain.paper is None


def test_sheet_page_accepts_any_ppi_of_the_chain(data: Path) -> None:
    from printlab.experiment import update_chain

    folder, _ = create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    update_chain(folder, {"file_format": {"ppi": 50}})
    assert not app("foglio", "CAL-01").exception


def test_sheet_page_with_a_broken_manifest(data: Path) -> None:
    folder, _ = create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    text = (folder / "manifest.json").read_text(encoding="utf-8")
    (folder / "manifest.json").write_text(text.replace('"ppi": 360', '"ppi": "360dpi"'))
    at = app("foglio", "CAL-01")
    assert not at.exception
    assert at.error


def test_manual_corners_do_not_overwrite_without_consent(data: Path) -> None:
    folder = build_experiment(data / "experiments", data, fit=False)
    meas = folder / "06_profile_v0" / "measurements.json"
    before = meas.read_bytes()
    scan = next((folder / "05_scan_v0").glob("*.tif"))
    at = AppTest.from_function(_page, args=("misura",), default_timeout=TIMEOUT)
    at.session_state["experiment"] = "CAL-01"
    at.session_state[f"corners::{scan.resolve()}"] = [
        [100, 100],
        [900, 100],
        [900, 1300],
        [100, 1300],
    ]
    at.run()
    at.selectbox(key="m_scan_choice").set_value(str(scan.resolve()))
    at.toggle(key="m_manual").set_value(True)
    at.run()
    button(at, "Misura con questi angoli").click()
    at.run()
    assert not at.exception
    assert any("esiste" in e.value or "già" in e.value for e in at.error)
    assert meas.read_bytes() == before


def test_unreadable_scan_is_a_message(data: Path) -> None:
    build_experiment(data / "experiments", data, fit=False)
    bad = data / "rotta.tif"
    bad.write_bytes(b"not a tiff")
    at = app("misura", "CAL-01")
    at.selectbox(key="m_scan_choice").set_value("altro percorso...")
    at.run()
    at.text_input(key="m_scan_path").input(str(bad))
    at.run()
    at.toggle(key="m_manual").set_value(True)
    at.run()
    assert not at.exception
    assert at.error


def test_negative_needs_an_explicit_curve_choice(fitted_data: Path) -> None:
    write_sample_photo(fitted_data / "foto-prova-sintetica.tif", 200, 260, force=True)
    at = app("negativo", "CAL-01")
    at.selectbox(key="n_photo_choice").set_value(
        str((fitted_data / "foto-prova-sintetica.tif").resolve())
    )
    assert at.selectbox(key="n_profile").value is None
    button(at, "Prepara il negativo").click()
    at.run()
    assert not at.exception
    assert any("Scegli la curva" in e.value for e in at.error)


def test_negative_page_survives_a_moved_photo(fitted_data: Path, tmp_path: Path) -> None:
    photo = tmp_path / "foto.tif"
    write_sample_photo(photo, 200, 260)
    at = app("negativo", "CAL-01")
    at.selectbox(key="n_photo_choice").set_value("altro percorso...")
    at.run()
    at.text_input(key="n_photo_path").input(str(photo))
    at.selectbox(key="n_profile").set_value(0)  # no curve
    at.checkbox(key="n_force").check()
    button(at, "Prepara il negativo").click()
    at.run()
    assert not at.exception, at.exception
    assert len(at.image) == 2
    photo.unlink()
    at.run()
    assert not at.exception
    assert any("non c'è più" in w.value for w in at.warning)


def test_sheet_page_shows_the_regenerated_tiff(data: Path) -> None:
    """A sheet regenerated at another ppi: the page shows the file of the current layout."""
    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    at = app("foglio", "CAL-01")
    at.number_input[0].set_value(PPI)
    button(at, "Genera il foglio v0").click()
    at.run()
    at.run()  # the form now knows that v0 exists and offers to regenerate it
    at.number_input[0].set_value(100)
    next(c for c in at.checkbox if c.label.startswith("Rigenera")).check()
    button(at, "Genera il foglio v0").click()
    at.run()
    assert not at.exception
    out = data / "experiments" / "CAL-01" / "02_sheet_v0"
    assert len(list(out.glob("*_MIRRORED.tif"))) == 2  # the old file is still there
    assert "100ppi" in at.image[0].proto.imgs[0].caption


def test_preview_above_the_pixel_limit_is_a_message(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    at = app("foglio", "CAL-01")
    at.number_input[0].set_value(PPI)
    button(at, "Genera il foglio v0").click()
    at.run()
    monkeypatch.setenv("PRINTLAB_MAX_PIXELS", "1000")
    at.run()
    assert not at.exception
    assert not at.image
    assert any("Anteprima non disponibile" in c.value for c in at.caption)


def test_verify_passes_dpi_and_camera_of_the_rescan(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from printlab.experiment import ExperimentError
    from printlab.ui.views import curva

    create_experiment("CAL-01", Process.CYANOTYPE_CLASSIC, data / "experiments")
    rescan = data / "riscansione_v0.tif"
    write_sample_photo(rescan, 100, 120)
    seen: dict[str, object] = {}

    def fake_verify(folder: Path, **kwargs: object) -> None:
        seen.update(kwargs)
        raise ExperimentError("fermato dal test")

    monkeypatch.setattr(curva, "measured_versions", lambda folder: ["v0", "v1"])
    monkeypatch.setattr(curva, "verify_experiment", fake_verify)
    at = app("curva", "CAL-01")
    at.checkbox(key="c_rescan").check()
    at.run()
    at.selectbox(key="c_rescan_file_choice").set_value(str(rescan.resolve()))
    at.number_input(key="c_rescan_dpi").set_value(600.0)
    at.checkbox(key="c_rescan_camera").check()
    at.run()
    at.button(key="c_verify").click()
    at.run()
    assert not at.exception
    assert any("fermato dal test" in e.value for e in at.error)
    assert seen["rescan_v0"] == rescan.resolve()
    assert seen["dpi"] == 600.0
    assert seen["camera_scan"] is True
