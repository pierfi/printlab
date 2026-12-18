"""Module functions used by the interface, on an experiment built in the virtual lab."""

from pathlib import Path

import numpy as np
import pytest
from tests.e2e.simlab import build_experiment

from printlab.experiment import ExperimentError, measure_scan, measured_versions, sheet_versions
from printlab.profiles import list_profiles

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def exp(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_experiment(tmp_path_factory.mktemp("exp"), tmp_path_factory.mktemp("lab"))


def test_versions_and_profiles(exp: Path) -> None:
    assert sheet_versions(exp) == ["v0"]
    assert measured_versions(exp) == ["v0"]
    everywhere = list_profiles(exp.parent)
    assert [p.profile.id for p in everywhere.profiles] == ["cal-01-v0"]
    assert everywhere.errors == []
    assert [p.profile.id for p in list_profiles(exp.parent, within=exp).profiles] == ["cal-01-v0"]


def test_broken_profile_is_reported_not_raised(exp: Path, tmp_path: Path) -> None:
    other = tmp_path / "X" / "06_profile_v0"
    other.mkdir(parents=True)
    (other / "profile.json").write_text("{}")
    listing = list_profiles(tmp_path)
    assert listing.profiles == []
    assert len(listing.errors) == 1


def test_manual_corners_outside_the_scan_are_refused(exp: Path) -> None:
    scan = next((exp / "05_scan_v0").glob("*.tif"))
    bad = np.array([[0, 0], [10, 0], [10, 10], [99999, 10]], dtype=np.float64)
    with pytest.raises(ExperimentError, match="angoli manuali: punti fuori"):
        measure_scan(exp, scan, corners=bad, force=True)
