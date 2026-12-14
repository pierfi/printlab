"""The synthetic sample photo: deterministic, photo-like tonal content, no real data."""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from printlab.cli import app
from printlab.io.images import read_scan
from printlab.negative.mono import read_mono
from printlab.sim.photo import sample_photo, to_gray


@pytest.fixture(scope="module")
def photo() -> np.ndarray:
    return sample_photo(320, 400)


def test_shape_range_and_determinism(photo: np.ndarray) -> None:
    assert photo.shape == (400, 320, 3)
    assert photo.dtype == np.float32
    assert photo.min() >= 0
    assert photo.max() <= 1
    assert np.array_equal(photo, sample_photo(320, 400))


def test_tonal_content_has_highlights_shadows_and_no_clipping_areas(photo: np.ndarray) -> None:
    g = to_gray(photo)
    p1, p50, p99 = np.percentile(g, [1, 50, 99])
    assert p1 < 0.15  # deep shadows (tree)
    assert p99 > 0.85  # highlights (sun, petals)
    assert 0.25 < p50 < 0.75
    assert np.mean(g >= 0.999) < 0.01  # highlights stay mostly below clipping
    dark = g[g < 0.2]
    assert dark.std() > 0.01  # the shadows have texture, not a flat black


def test_colours_differ_for_the_mono_mixer(photo: np.ndarray) -> None:
    r, g, b = photo[..., 0], photo[..., 1], photo[..., 2]
    assert np.mean(b - r > 0.3) > 0.1  # blue sky
    assert np.mean((r > 0.85) & (g > 0.55) & (b < 0.3)) > 0.001  # orange/yellow trumpet
    assert np.mean(g - r > 0.05) > 0.1  # green grass and leaves


def test_too_small_is_refused() -> None:
    with pytest.raises(ValueError, match="64"):
        sample_photo(32, 400)


def test_cli_writes_a_16_bit_rgb_tiff(tmp_path: Path) -> None:
    out = tmp_path / "foto.tif"
    runner = CliRunner()
    res = runner.invoke(app, ["sample-photo", str(out), "--width", "200", "--height", "250"])
    assert res.exit_code == 0, res.output
    sc = read_scan(out)
    assert sc.data.shape == (250, 200, 3)
    assert sc.bits == 16
    assert sc.info.ppi == pytest.approx((300, 300))
    assert read_mono(out).size == (200, 250)  # usable as the sheet's test photo
    again = runner.invoke(app, ["sample-photo", str(out)])
    assert again.exit_code == 1
