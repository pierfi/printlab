"""core/metrics.py (MATH §5.3, §5.4, §7.3, §9)."""

import numpy as np
import pytest

from printlab.core.metrics import (
    ACCEPT_REAL,
    ACCEPT_SIMULATED,
    PlateauZone,
    find_plateaus,
    noise_sigma,
    pair_noise_sigma,
    quality,
    separable_count,
    usable_range,
    useful_levels_8bit,
)
from printlab.core.target import LINEAR
from printlab.core.tonal import Lut, fit_response, invert
from printlab.core.units import wedge_codes

P = wedge_codes(21)


def test_noise_sigma() -> None:
    assert noise_sigma([0.004, 0.005, 0.006], m_paper=0.9, m_dmax=0.1) == pytest.approx(0.005 / 0.8)
    with pytest.raises(ValueError, match="m_paper"):
        noise_sigma([0.01], m_paper=0.1, m_dmax=0.5)


def test_quality_on_perfect_wedge() -> None:
    q = quality(P, P, LINEAR, sigma=0.006)
    assert q.mae == pytest.approx(0)
    assert q.emax == pytest.approx(0)
    assert q.separable == 20
    assert q.intervals == 20
    assert q.uniformity_cv < 0.05
    assert q.passes(ACCEPT_REAL)
    assert q.passes(ACCEPT_SIMULATED)


def test_quality_formulas() -> None:
    y = P + np.where(np.arange(21) == 10, 0.04, 0.0)
    q = quality(P, y, LINEAR, sigma=0.006)
    assert q.emax == pytest.approx(0.04)
    assert q.mae == pytest.approx(0.04 / 21)
    assert q.rms == pytest.approx(np.sqrt(0.04**2 / 21))
    assert q.passes(ACCEPT_REAL)
    assert not q.passes(ACCEPT_SIMULATED)  # E_max 0.04 > 0.03


def test_too_few_separable_fails_real_acceptance() -> None:
    y = np.concatenate([np.zeros(4), np.linspace(0, 1, 17)])  # 5 zeros: 4 flat intervals
    q = quality(P, y, LINEAR, sigma=0.006)
    assert q.separable == 16
    assert not q.passes(ACCEPT_REAL)


def test_separable_count_threshold_is_inclusive() -> None:
    assert separable_count([0.0, 0.012, 0.0239], sigma=0.006) == 1


def test_usable_range() -> None:
    assert usable_range([0.1, 0.5, 0.85]) == pytest.approx(0.75)


@pytest.mark.parametrize(
    ("y_hat", "expected"),
    [
        ([0, 0, 0, 0.3, 0.6, 1.0], [(0, 2, PlateauZone.BLUE)]),
        ([0, 0.3, 0.6, 1.0, 1.0, 1.0], [(3, 5, PlateauZone.WHITE)]),
        ([0, 0.3, 0.5, 0.5, 0.5, 1.0], [(2, 4, PlateauZone.MID)]),
        ([0, 0, 0.4, 0.4, 1.0, 1.0], []),  # isolated flat intervals are not plateaus
    ],
)
def test_find_plateaus(y_hat: list[float], expected: list[tuple[int, int, PlateauZone]]) -> None:
    p = np.linspace(0, 1, 6)
    got = find_plateaus(p, y_hat, sigma=0.006)
    assert [(pl.start, pl.end, pl.zone) for pl in got] == expected


def test_plateau_fraction() -> None:
    pl = find_plateaus(np.linspace(0, 1, 6), [0, 0, 0, 0.3, 0.6, 1.0], sigma=0.006)[0]
    assert pl.fraction == pytest.approx(0.4)


def test_useful_levels_identity_and_posterized() -> None:
    assert useful_levels_8bit(Lut.identity()) == 256
    # a chain with a strong blue plateau wastes codes after correction
    f = fit_response([0, 0.25, 0.5, 0.75, 1], [0, 0, 0, 0.5, 1])
    assert useful_levels_8bit(invert(f, LINEAR)) < 200


def test_pair_noise_sigma_recovers_reading_noise() -> None:
    rng = np.random.default_rng(3)
    sigma = 0.004
    u = rng.normal(0, sigma, 400) - rng.normal(0, sigma, 400)
    z = rng.uniform(-1, 1, 400)
    est = pair_noise_sigma(z, u)
    assert est is not None
    assert est == pytest.approx(sigma, rel=0.15)


def test_pair_noise_sigma_removes_the_lamp_and_offset() -> None:
    rng = np.random.default_rng(4)
    z = np.linspace(-1, 1, 200)
    noise = rng.normal(0, 0.002, 200) - rng.normal(0, 0.002, 200)
    clean = pair_noise_sigma(z, noise)
    lamp = pair_noise_sigma(z, noise + 0.01 + 0.08 * z)
    assert clean is not None
    assert lamp == pytest.approx(clean, rel=1e-9)


def test_pair_noise_sigma_floor_and_too_few_pairs() -> None:
    assert pair_noise_sigma([0.1, 0.2], [0.0, 0.0]) is None
    assert pair_noise_sigma(np.arange(6.0), np.zeros(6), floor=0.001) == 0.001
    with pytest.raises(ValueError, match="same length"):
        pair_noise_sigma([1.0, 2.0], [1.0])
