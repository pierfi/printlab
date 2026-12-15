"""Versions of an experiment and their folders (ADR-002)."""

import cv2
import numpy as np
import pytest

from printlab.experiment import (
    ExperimentError,
    check_sheet_version,
    corrected_sheet_version,
    folder_name,
    version_index,
)
from printlab.targets.markers import (
    MIRROR_SYMMETRIC_IDS,
    SHEET_MARKER_IDS,
    dictionary,
    marker_ids,
    version_of_marker,
)


def test_version_zero_lives_in_the_folders_of_steps_2_to_6() -> None:
    assert folder_name("sheet", "v0") == "02_sheet_v0"
    assert folder_name("scan", "v0") == "05_scan_v0"
    assert folder_name("measure", "v0") == "06_profile_v0"
    assert folder_name("profile", "v0") == "06_profile_v0"


def test_later_versions_live_in_the_folders_of_steps_7_to_9() -> None:
    assert folder_name("sheet", "v1") == "07_sheet_v1"
    assert folder_name("scan", "v2") == "09_scan_v2"
    assert folder_name("measure", "v1") == "09_measure_v1"
    assert folder_name("profile", "v1") == "09_profile_v1"
    assert folder_name("verify", "v3") == "09_verify_v3"


def test_there_is_nothing_to_verify_in_version_zero() -> None:
    with pytest.raises(ExperimentError, match="v1"):
        folder_name("verify", "v0")


@pytest.mark.parametrize("bad", ["", "v", "1", "V1", "v-1", "v10", "v1a", "../v1"])
def test_invalid_versions_are_rejected(bad: str) -> None:
    with pytest.raises(ExperimentError, match="non valida"):
        version_index(bad)


def test_the_sheet_printed_with_profile_k_is_version_k_plus_one() -> None:
    assert corrected_sheet_version("CAL-01", "cal-01-v0") == "v1"
    assert corrected_sheet_version("CAL-01", "cal-01-v1") == "v2"
    assert corrected_sheet_version("CAL-01", "cal-02-v3") == "v1"  # another experiment
    assert corrected_sheet_version("CAL-01", "cal-01-v0-canson") == "v1"  # derived profile


def test_there_is_no_sheet_after_v9() -> None:
    with pytest.raises(ExperimentError, match="oltre v9"):
        corrected_sheet_version("CAL-01", "cal-01-v9")


def test_a_profile_of_the_experiment_fixes_its_sheet() -> None:
    check_sheet_version("CAL-01", "cal-01-v1", "v2")
    check_sheet_version("CAL-01", "cal-02-v1", "v3")  # another experiment: free choice
    with pytest.raises(ExperimentError, match="foglio v2, non su v1"):
        check_sheet_version("CAL-01", "cal-01-v1", "v1")


def test_each_sheet_version_has_its_own_markers() -> None:
    assert marker_ids(0) == (0, 1, 2, 3)
    assert marker_ids(1) == (4, 5, 6, 7)
    assert marker_ids(2) == (10, 11, 12, 13)  # 8 and 9 read the same in a mirror
    assert len(set().union(*(marker_ids(v) for v in range(10)))) == 40
    assert {version_of_marker(i) for i in marker_ids(3)} == {3}
    with pytest.raises(ValueError, match="sheet version"):
        marker_ids(10)


def _decoded(img: np.ndarray) -> list[int]:
    detector = cv2.aruco.ArucoDetector(dictionary(), cv2.aruco.DetectorParameters())
    ids = detector.detectMarkers(img)[1]
    return [] if ids is None else np.asarray(ids).ravel().tolist()


@pytest.mark.parametrize("marker_id", range(50))
def test_only_sheet_ids_are_safe_in_a_mirror(marker_id: int) -> None:
    """A flipped film must read as "no marker" (docs/teoria/04), never as a sheet id."""
    img = np.full((240, 240), 255, np.uint8)
    img[60:180, 60:180] = cv2.aruco.generateImageMarker(dictionary(), marker_id, 120)
    assert _decoded(img) == [marker_id]
    mirrored = _decoded(np.ascontiguousarray(img[:, ::-1]))
    assert (mirrored != []) == (marker_id in MIRROR_SYMMETRIC_IDS)
    assert not set(mirrored) & set(SHEET_MARKER_IDS)


def test_detect_markers_keeps_only_the_requested_ids() -> None:
    """Two prints in one scan, plus a code that is not a sheet marker (47, symmetric)."""
    from printlab.measure.detect import detect_markers
    from printlab.targets.markers import SHEET_MARKER_IDS, marker_image

    ids = [0, 1, 2, 3, 4, 5, 6, 7, 47]
    side, pad = 90, 45
    img = np.ones((side + 2 * pad, len(ids) * (side + pad) + pad), dtype=np.float32)
    for k, i in enumerate(ids):
        x = pad + k * (side + pad)
        img[pad : pad + side, x : x + side] = marker_image(i, side)
    assert set(detect_markers(img, 360, SHEET_MARKER_IDS)) == set(range(8))
    assert set(detect_markers(img, 360, (4, 5, 6, 7))) == {4, 5, 6, 7}
    assert set(detect_markers(img, 360)) == {0, 1, 2, 3}
