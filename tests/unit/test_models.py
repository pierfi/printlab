"""Data models: JSON round trip, validation, schemas in docs/schema/ up to date."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from printlab.core.target import TargetKind
from printlab.core.tonal import Lut, fit_response
from printlab.core.units import wedge_codes
from printlab.model.common import Chain, Process
from printlab.model.experiment import ExperimentManifest, FileRecord
from printlab.model.layout import Marker, Page, Patch, Rect, SheetLayout
from printlab.model.profile import (
    DataPoint,
    Fit,
    LutData,
    Measurement,
    Profile,
    References,
    Target,
    Wedge,
)
from printlab.model.schema import SCHEMAS, render_schema

NOW = datetime(2027, 1, 10, 18, 0, tzinfo=UTC)


def make_profile(**overrides: object) -> Profile:
    p = wedge_codes(21)
    lut = Lut(np.linspace(0, 1, 4096) ** 1.3)
    fields: dict[str, object] = {
        "id": "cyanotype-v0",
        "created": NOW,
        "tool_version": "0.0.1",
        "process": Process.CYANOTYPE_CLASSIC,
        "chain": Chain(paper="Fabriano Artistico 300 g satinata", exposure_s=480),
        "measurement": Measurement(space="red", scan_dpi=600, scan_bits=16),
        "wedge": Wedge(n=21, p_codes=p.tolist()),
        "data": [
            DataPoint(
                i=i,
                wedge=ab,
                p=float(v),
                m=0.1 + 0.8 * float(v) + dy,
                s=0.004,
                y=float(v) + dy,
                w=w,
            )
            for i, v in enumerate(p)
            for ab, dy, w in (("A", 0.0, 1.0), ("B", 0.0, 3.0))
        ],
        "references": References(m_dmax=0.1, m_paper=0.9, m_ink=0.89),
        "fit": Fit(sigma=0.006),
        "target": Target(kind=TargetKind.GAMMA, params={"gamma": 1.1}),
        "lut": LutData.from_lut(lut),
    }
    fields.update(overrides)
    return Profile(**fields)  # type: ignore[arg-type]


def test_profile_json_round_trip_is_exact() -> None:
    prof = make_profile()
    text = prof.to_json()
    again = Profile.from_json(text)
    assert again == prof
    assert again.to_json() == text  # deterministic serialization
    doc = json.loads(text)
    assert doc["schema"] == "printlab.profile/1"
    assert doc["convention"] == {"applied_to": "positive_before_inversion", "mirrored": True}
    assert np.array_equal(again.lut.to_lut().values, prof.lut.to_lut().values)


def test_profile_declares_chain_and_target() -> None:
    prof = make_profile()
    assert prof.status == "draft"
    assert prof.target.to_spec()(0.5) == pytest.approx(0.5**1.1)


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": "Cyanotype V1"},  # id pattern
        {"created": datetime(2027, 1, 10)},  # naive datetime
        {"parent": "cyanotype-v0"},  # refined without lut_composed
        {"lut": {"size": 3, "values": [0.0, 0.7, 0.5]}},  # non-monotone LUT
        {"lut": {"size": 4, "values": [0.0, 0.5, 1.0]}},  # wrong size
        {"wedge": {"n": 3, "p_codes": [0.0, 0.5, 0.5]}},  # not strictly increasing
        {"target": {"kind": "gamma", "params": {}}},  # missing gamma
    ],
)
def test_profile_rejects_invalid(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_profile(**overrides)


def test_convention_cannot_be_changed() -> None:
    raw = json.loads(make_profile().to_json())
    raw["convention"]["applied_to"] = "negative"
    with pytest.raises(ValidationError):
        Profile.model_validate(raw)


def test_unknown_fields_are_rejected() -> None:
    raw = json.loads(make_profile().to_json())
    raw["surprise"] = 1
    with pytest.raises(ValidationError):
        Profile.model_validate(raw)


def make_layout() -> SheetLayout:
    return SheetLayout(
        sheet_id="CAL-01_sheet_v0",
        created=date(2026, 12, 13),
        tool_version="0.1.0",
        page=Page(width_mm=210, height_mm=297, ppi=360),
        marker_dictionary="DICT_4X4_50",
        markers=[Marker(id=0, cx_mm=15, cy_mm=15, side_mm=20)],
        patches=[
            Patch(
                id="A00",
                kind="wedge",
                rect=Rect(x_mm=30, y_mm=40, w_mm=7, h_mm=12),
                p=0.0,
                p_written=0.0,
                wedge="A",
                index=0,
            ),
            Patch(
                id="REF_DMAX",
                kind="ref_dmax",
                rect=Rect(x_mm=30, y_mm=80, w_mm=30, h_mm=30),
                p=0.0,
                p_written=0.0,
                tonal=False,
            ),
            Patch(id="PHOTO", kind="photo", rect=Rect(x_mm=100, y_mm=150, w_mm=90, h_mm=120)),
        ],
    )


def test_layout_round_trip() -> None:
    lay = make_layout()
    assert SheetLayout.from_json(lay.to_json()) == lay


@pytest.mark.parametrize(
    "bad",
    [
        {
            "id": "X",
            "kind": "wedge",
            "rect": {"x_mm": 0, "y_mm": 0, "w_mm": 5, "h_mm": 5},
            "p": 0.5,
        },  # wedge without wedge/index
        {"id": "X", "kind": "ref_ink", "rect": {"x_mm": 0, "y_mm": 0, "w_mm": 5, "h_mm": 5}},
        {"id": "X", "kind": "photo", "rect": {"x_mm": 200, "y_mm": 0, "w_mm": 50, "h_mm": 5}},
        {"id": "A00", "kind": "photo", "rect": {"x_mm": 0, "y_mm": 0, "w_mm": 5, "h_mm": 5}},
        {
            "id": "R",
            "kind": "ref_ink",
            "rect": {"x_mm": 0, "y_mm": 0, "w_mm": 5, "h_mm": 5},
            "p": 1.0,
            "p_written": 1.0,
        },  # references must not be tonal
        {
            "id": "U",
            "kind": "uniformity",
            "rect": {"x_mm": 0, "y_mm": 0, "w_mm": 5, "h_mm": 5},
            "p": 0.5,
        },  # p without p_written
    ],
)
def test_layout_rejects_invalid_patches(bad: dict[str, object]) -> None:
    raw = json.loads(make_layout().to_json())
    raw["patches"].append(bad)
    with pytest.raises(ValidationError):
        SheetLayout.model_validate(raw)


def test_layout_rejects_marker_outside_page() -> None:
    raw = json.loads(make_layout().to_json())
    raw["markers"].append({"id": 1, "cx_mm": 205, "cy_mm": 15, "side_mm": 20})
    with pytest.raises(ValidationError):
        SheetLayout.model_validate(raw)


def test_experiment_manifest_defaults_and_round_trip() -> None:
    man = ExperimentManifest(
        id="CAL-01", created=NOW, tool_version="0.0.1", process=Process.CYANOTYPE_CLASSIC
    )
    assert [s.number for s in man.steps][:3] == ["1", "2a", "2b"]
    assert man.chain.lab is None  # no real name in the repository
    assert {"lab", "paper"} <= set(man.chain.missing_fields())
    man.files.append(
        FileRecord(path="05_scan_v0/scan.tif", sha256="0" * 64, role="scan", step="5", added=NOW)
    )
    assert ExperimentManifest.from_json(man.to_json()) == man


@pytest.mark.parametrize("name", list(SCHEMAS))
def test_exported_schemas_are_up_to_date(name: str, repo_root: Path) -> None:
    path = repo_root / "docs" / "schema" / f"{name}.schema.json"
    assert path.read_text(encoding="utf-8") == render_schema(SCHEMAS[name]), (
        f"{path} non è aggiornato: esegui 'uv run printlab schema'"
    )


def test_dual_wedge_readings_stay_separate_and_merge_only_in_fit() -> None:
    prof = make_profile()
    assert len(prof.data) == 42  # 21 steps x (A, B)
    raw = json.loads(prof.to_json())
    assert {d["wedge"] for d in raw["data"]} == {"A", "B"}
    p, y, w = prof.fit_arrays()
    assert p.size == 42
    # make B lighter than A on step 10 and check the weighted merge (w_A = 1, w_B = 3)
    y[21], y[20] = 0.5, 0.4  # rows sorted (i, wedge): index 20 = 10A, 21 = 10B
    f = fit_response(p, y, w)
    assert f.p_nodes.size == 21
    assert f.y_hat[10] == pytest.approx((1 * 0.4 + 3 * 0.5) / 4)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop(),  # missing B reading of the last step
        lambda d: d.append(dict(d[0])),  # duplicate reading
        lambda d: d[0].update(wedge=None),  # unlabeled reading in a dual wedge
        lambda d: d[2].update(p=0.5),  # p not matching wedge.p_codes
    ],
)
def test_profile_rejects_inconsistent_readings(mutate: Callable[[list[dict]], object]) -> None:
    raw = json.loads(make_profile().to_json())
    mutate(raw["data"])
    with pytest.raises(ValidationError):
        Profile.model_validate(raw)


def test_single_wedge_profile() -> None:
    p = wedge_codes(11)
    prof = make_profile(
        wedge=Wedge(n=11, p_codes=p.tolist(), dual=False),
        data=[
            DataPoint(i=i, p=float(v), m=float(v), s=0.004, y=float(v), w=1.0)
            for i, v in enumerate(p)
        ],
    )
    assert prof.fit_arrays()[0].size == 11
