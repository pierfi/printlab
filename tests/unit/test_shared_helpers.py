"""Helpers moved out of the CLI so that the interface can call them too."""

from pathlib import Path

import numpy as np
import pytest

from printlab.core.target import TargetKind, make_target
from printlab.export.run import ExportError, file_detail, formats_for
from printlab.io.images import ImageReadError, read_scan, write_tiff
from printlab.model.export import ExportedFile
from printlab.sim.photo import write_sample_photo
from printlab.verification import NEXT_STEP_IT, OUTCOME_IT

SHA = "0" * 64


def test_make_target_keeps_only_the_parameters_of_its_kind() -> None:
    assert make_target("linear", gamma=0.8).params == {}
    assert make_target("gamma", gamma=0.8, y_lo=0.1).params == {"gamma": 0.8}
    t = make_target(TargetKind.RANGE, y_lo=0.1, y_hi=0.9)
    assert t.params == {"y_lo": 0.1, "y_hi": 0.9}
    with pytest.raises(ValueError, match="gamma"):
        make_target("gamma", gamma=50)
    with pytest.raises(ValueError, match="curva"):
        make_target("curva")


def test_formats_for_groups_in_fixed_order() -> None:
    assert formats_for(["csv", "acv"]) == ("acv", "csv-lut", "csv-readings")
    assert len(formats_for(["all"])) == 7
    with pytest.raises(ExportError, match="sconosciuto"):
        formats_for(["psd"])


def test_file_detail_in_words() -> None:
    exact = ExportedFile(format="csv-readings", name="letture.csv", sha256=SHA)
    assert file_detail(exact) == ""
    acv = ExportedFile(
        format="acv",
        name="c.acv",
        sha256=SHA,
        error=0.42,
        error_unit="levels-8bit",
        points=14,
        print_error=0.004,
    )
    assert file_detail(acv) == (
        "(distanza dalla curva 0.42 livelli su 255, 14 punti; sulla stampa al massimo 0.004 "
        "di tono)"
    )


def test_outcome_texts_cover_next_steps() -> None:
    assert set(NEXT_STEP_IT) <= set(OUTCOME_IT)


def test_write_sample_photo(tmp_path: Path) -> None:
    out = write_sample_photo(tmp_path / "foto.tif", 64, 80, 300)
    assert out.stat().st_size > 0
    with pytest.raises(FileExistsError):
        write_sample_photo(out, 64, 80)
    write_sample_photo(out, 64, 80, force=True)


def test_read_scan_honours_the_pixel_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "s.tif"
    write_tiff(path, np.zeros((100, 100), dtype=np.uint16), 600)
    assert read_scan(path).data.shape == (100, 100)
    with pytest.raises(ImageReadError):
        read_scan(path, max_pixels=5000)
    monkeypatch.setenv("PRINTLAB_MAX_PIXELS", "5000")
    with pytest.raises(ImageReadError):
        read_scan(path)
