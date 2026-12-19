"""Steps 9a-9b and the paper change end to end on the virtual lab (MATH §8, §9.1, §9.2).

One experiment: the chain drifts in shape between v0 and v1 (``shape_drift``), so the first
verification asks to refine; the refined profile prints sheet v2, which verifies, and is promoted.
"""

import json
from pathlib import Path

import numpy as np
import pytest
from tests.e2e.simlab import print_and_scan
from tests.e2e.test_cli_iteration import run

from printlab.model.profile import Profile
from printlab.model.verify import PaperCheckResult, VerifyResult
from printlab.sim.chain import shape_drift, soft_paper

pytestmark = pytest.mark.e2e

CHAIN = {
    "lab": "laboratorio di prova",
    "printer": "Epson P900",
    "film": "Pictorico OHP",
    "driver_settings": "nessuna gestione colore",
    "paper": "Canson XL Aquarelle",
    "chemistry": "Jacquard classica",
    "coating": "pennello, 2 mani",
    "uv_source": "LED 365 nm",
    "uv_distance_cm": 20.0,
    "exposure_s": 600.0,
    "wash": "acqua 5 min",
    "dry_hours": 24.0,
}


def ok(*args: str) -> str:
    res = run(*args)
    assert res.exit_code == 0, res.output
    return str(res.output)


def fail(*args: str) -> str:
    res = run(*args)
    assert res.exit_code == 1, res.output
    return str(res.output)


@pytest.fixture(scope="module")
def flow(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("exp")
    lab = tmp_path_factory.mktemp("lab")
    exp = root / "CAL-01"
    r = ("--root", str(root))
    ok("init", "CAL-01", *r)
    ok("sheet", "CAL-01", "--ppi", "150", *r)
    scan0 = print_and_scan(exp / "02_sheet_v0", lab / "v0.tif", 1)
    ok("measure", "CAL-01", str(scan0), *r)
    ok("fit", "CAL-01", *r)
    ok("sheet", "CAL-01", "--profile", "cal-01-v0", *r)
    # visit 4: the corrected print, and the v0 print scanned again in the same session
    scan1 = print_and_scan(exp / "07_sheet_v1", lab / "v1.tif", 2, shape_drift)
    rescan0 = print_and_scan(exp / "02_sheet_v0", lab / "v0-again.tif", 3)
    ok("measure", "CAL-01", str(scan1), "--sheet", "v1", *r)
    return {"root": root, "exp": exp, "lab": lab, "rescan0": rescan0}


def test_shape_drift_asks_to_refine(flow: dict[str, Path]) -> None:
    root, exp = flow["root"], flow["exp"]
    out = ok("verify", "CAL-01", "--rescan-v0", str(flow["rescan0"]), "--root", str(root))
    assert "DA RAFFINARE" in out
    result = VerifyResult.from_json((exp / "09_verify_v1" / "verify.json").read_bytes())
    assert result.outcome == "refine"
    assert result.same_session
    assert result.extremes.ok
    assert result.after.quality.mae < result.before.quality.mae
    assert (exp / "09_verify_v1" / "before" / "v0-again.tif").is_file()
    assert (exp / "09_verify_v1" / "before" / "measurements.json").is_file()
    html = (exp / "09_verify_v1" / "verify.html").read_text(encoding="utf-8")
    assert "Serve un&#39;altra correzione." in html
    assert "<svg" in html


def test_verify_twice_needs_force(flow: dict[str, Path]) -> None:
    assert "--force" in fail("verify", "CAL-01", "--root", str(flow["root"]))


def test_promote_without_verification_is_refused(flow: dict[str, Path]) -> None:
    out = fail("promote", "cal-01-v0", "--photo-ok", "--root", str(flow["root"]))
    assert "nessuna verifica superata" in out


def test_refine_then_v2_is_accepted_and_promoted(flow: dict[str, Path]) -> None:
    root, exp, lab = flow["root"], flow["exp"], flow["lab"]
    r = ("--root", str(root))
    ok("refine", "CAL-01", *r)
    refined = Profile.from_json((exp / "09_profile_v1" / "profile.json").read_bytes())
    parent = Profile.from_json((exp / "06_profile_v0" / "profile.json").read_bytes())
    assert refined.id == "cal-01-v1"
    assert refined.parent == "cal-01-v0"
    assert refined.lut_composed is not None
    q = np.linspace(0, 1, 101)
    c_tot = refined.correction()(q)
    assert np.all(np.diff(c_tot) >= 0)
    np.testing.assert_allclose(c_tot, parent.correction()(refined.lut.to_lut()(q)), atol=1e-3)

    ok("sheet", "CAL-01", "--profile", "cal-01-v1", *r)
    assert (exp / "07_sheet_v2").is_dir()
    scan2 = print_and_scan(exp / "07_sheet_v2", lab / "v2.tif", 4, shape_drift)
    ok("measure", "CAL-01", str(scan2), "--sheet", "v2", *r)
    out = ok("verify", "CAL-01", "--sheet", "v2", *r)
    assert "VERIFICA SUPERATA" in out
    assert "non alla pari" in (exp / "09_verify_v2" / "verify.html").read_text(encoding="utf-8")
    v1 = VerifyResult.from_json((exp / "09_verify_v1" / "verify.json").read_bytes())
    v2 = VerifyResult.from_json((exp / "09_verify_v2" / "verify.json").read_bytes())
    assert v2.after.quality.mae < v1.after.quality.mae / 3

    # criteria 3 and 4 of the Notion 06 page
    assert "--photo-ok" in fail("promote", "cal-01-v1", *r)
    assert "nel diario mancano" in fail("promote", "cal-01-v1", "--photo-ok", *r)
    assert "candidate" in ok("promote", "cal-01-v1", "--to", "candidate", *r)
    manifest_path = exp / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["chain"].update(CHAIN)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    assert "accepted" in ok("promote", "cal-01-v1", "--photo-ok", *r)
    promoted = Profile.from_json((exp / "09_profile_v1" / "profile.json").read_bytes())
    assert promoted.status.value == "accepted"
    assert promoted.chain.paper == "Canson XL Aquarelle"
    assert promoted.curve_sha256() == refined.curve_sha256()

    # MATH §8 stop criterion: the v2 error is within the noise
    assert "rumore della misura" in fail("refine", "CAL-01", "--sheet", "v2", *r)

    # the v0 curve never passed a verification of its own
    assert "nessuna verifica superata" in fail("promote", "cal-01-v0", "--photo-ok", *r)
    ok("promote", "cal-01-v0", "--to", "retired", *r)
    assert "ritirato" in fail("promote", "cal-01-v0", "--to", "candidate", *r)


def test_refine_from_v0_is_refused(flow: dict[str, Path]) -> None:
    assert "foglio corretto" in fail(
        "refine", "CAL-01", "--sheet", "v0", "--root", str(flow["root"])
    )


def test_paper_change(tmp_path_factory: pytest.TempPathFactory) -> None:
    root = tmp_path_factory.mktemp("paper")
    lab = tmp_path_factory.mktemp("lab")
    exp = root / "CAL-01"
    r = ("--root", str(root))
    ok("init", "CAL-01", *r)
    ok("sheet", "CAL-01", "--ppi", "150", *r)
    ok("measure", "CAL-01", str(print_and_scan(exp / "02_sheet_v0", lab / "v0.tif", 1)), *r)
    ok("fit", "CAL-01", *r)
    ok("sheet", "CAL-01", "--profile", "cal-01-v0", *r)
    ok(
        "measure",
        "CAL-01",
        str(print_and_scan(exp / "07_sheet_v1", lab / "v1.tif", 2)),
        "--sheet",
        "v1",
        *r,
    )
    assert "VERIFICA SUPERATA" in ok("verify", "CAL-01", *r)

    # same shape, lighter blue: the curve holds, a derived draft profile is written
    paper = ("--paper", "Fabriano Artistico 300 g")
    scan = print_and_scan(exp / "07_sheet_v1", lab / "paper-b.tif", 5)
    ok("check-paper", "CAL-01", str(scan), *paper, *r)
    folder = exp / "10_paper_fabriano-artistico-300-g"
    result = PaperCheckResult.from_json((folder / "papercheck.json").read_bytes())
    assert result.outcome == "keep"
    assert (folder / "paper-b.tif").is_file()
    derived = Profile.from_json((folder / "profile.json").read_bytes())
    parent = Profile.from_json((exp / "06_profile_v0" / "profile.json").read_bytes())
    assert derived.id == result.derived_profile == "cal-01-v0-fabriano-artistico-300-g"
    assert derived.parent == "cal-01-v0"
    assert derived.chain.paper == "Fabriano Artistico 300 g"
    assert derived.chain.exposure_s is None  # the base time of the old paper does not apply
    assert derived.status.value == "draft"
    assert derived.curve_sha256() == parent.curve_sha256()

    # found by id; its evidence is the paper check, not the verification on the old paper
    out = ok("promote", derived.id, "--to", "candidate", *r)
    assert "10_paper_fabriano-artistico-300-g" in out
    manifest_path = exp / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["chain"].update(CHAIN)  # the diary keeps the calibration paper
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    assert "--exposure-s" in fail("promote", derived.id, "--photo-ok", *r)
    ok("check-paper", "CAL-01", str(scan), *paper, "--exposure-s", "720", "--force", *r)
    assert "accepted" in ok("promote", derived.id, "--photo-ok", *r)
    promoted = Profile.from_json((folder / "profile.json").read_bytes())
    assert promoted.chain.paper == "Fabriano Artistico 300 g"
    assert promoted.chain.exposure_s == 720
    assert promoted.chain.chemistry == CHAIN["chemistry"]

    # the same paper tried again (--force) with another response: the derived profile goes
    soft = print_and_scan(exp / "07_sheet_v1", lab / "paper-c.tif", 6, soft_paper)
    ok("check-paper", "CAL-01", str(soft), *paper, "--force", *r)
    result = PaperCheckResult.from_json((folder / "papercheck.json").read_bytes())
    assert result.outcome == "new-calibration"
    assert result.derived_profile is None
    assert not (folder / "profile.json").exists()
    files = json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
    assert all(not f["path"].endswith(f"{folder.name}/profile.json") for f in files)


def test_promote_by_relative_path(flow: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(flow["root"])
    out = ok("promote", "CAL-01/09_profile_v1/profile.json", "--to", "candidate", "--root", ".")
    assert "candidate" in out


def test_measurement_space_follows_v0_and_must_match_the_profile(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root = tmp_path_factory.mktemp("space")
    lab = tmp_path_factory.mktemp("lab")
    exp = root / "CAL-01"
    r = ("--root", str(root))
    ok("init", "CAL-01", *r)
    ok("sheet", "CAL-01", "--ppi", "150", *r)
    scan0 = print_and_scan(exp / "02_sheet_v0", lab / "v0.tif", 1)
    ok("measure", "CAL-01", str(scan0), "--space", "luma", "--provisional-space", *r)
    ok("fit", "CAL-01", *r)
    ok("sheet", "CAL-01", "--profile", "cal-01-v0", *r)
    scan1 = print_and_scan(exp / "07_sheet_v1", lab / "v1.tif", 2)
    ok("measure", "CAL-01", str(scan1), "--sheet", "v1", *r)  # no --space: like v0
    meas = json.loads((exp / "09_measure_v1" / "measurements.json").read_text(encoding="utf-8"))
    assert meas["space"] == "luma"
    ok("verify", "CAL-01", *r)
    ok("measure", "CAL-01", str(scan1), "--sheet", "v1", "--space", "red", "--force", *r)
    assert "spazio red" in fail("verify", "CAL-01", "--force", *r)
    assert "spazio red" in fail("refine", "CAL-01", "--force", *r)
