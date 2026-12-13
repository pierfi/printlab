"""core/tonal.py: normalization, PAVA, PCHIP response, inversion, LUT, composition."""

import numpy as np
import pytest

from printlab.core.target import LINEAR, TargetSpec
from printlab.core.tonal import (
    LUT_SIZE,
    S_FLOOR,
    Lut,
    compose_corrections,
    fit_response,
    invert,
    merge_duplicates,
    normalize,
    patch_weight,
    pava,
)
from printlab.core.units import wedge_codes

# --- normalization (MATH §3.4)


def test_normalize_maps_references_to_0_and_1() -> None:
    n = normalize([0.12, 0.515, 0.91], m_dmax=0.12, m_paper=0.91)
    assert n.y.tolist() == pytest.approx([0.0, 0.5, 1.0])
    assert not n.suspicious.any()


def test_normalize_clips_small_and_flags_large_excursions() -> None:
    n = normalize([0.09, 0.95, 1.2], m_dmax=0.1, m_paper=1.0)
    assert n.y.tolist() == pytest.approx([0.0, 0.95 / 0.9 - 0.1 / 0.9, 1.0])
    assert n.suspicious.tolist() == [False, False, True]


def test_normalize_rejects_paper_darker_than_dmax() -> None:
    with pytest.raises(ValueError, match="m_paper"):
        normalize([0.5], m_dmax=0.9, m_paper=0.1)


# --- PAVA (MATH §5.1)


def test_pava_textbook_example() -> None:
    assert pava([1, 3, 2, 4]).tolist() == [1, 2.5, 2.5, 4]


def test_pava_weighted_merge() -> None:
    # (3 w=3, 1 w=1) -> 2.5 for both
    assert pava([3, 1], [3, 1]).tolist() == [2.5, 2.5]


def test_pava_ties_are_not_violations() -> None:
    assert pava([0.2, 0.2, 0.2]).tolist() == [0.2, 0.2, 0.2]


def test_pava_cascading_merge() -> None:
    assert pava([5, 4, 3, 2, 1]).tolist() == [3.0] * 5


@pytest.mark.parametrize(("y", "w"), [([], None), ([1, 2], [1, 0]), ([1, np.nan], None)])
def test_pava_rejects_bad_input(y: list[float], w: list[float] | None) -> None:
    with pytest.raises(ValueError, match="must be"):
        pava(y, w)


def test_merge_duplicates_weighted_mean() -> None:
    p, y, w = merge_duplicates([0.5, 0.0, 0.5], [0.4, 0.0, 0.6], [1, 1, 3])
    assert p.tolist() == [0.0, 0.5]
    assert y.tolist() == pytest.approx([0.0, (0.4 + 3 * 0.6) / 4])
    assert w.tolist() == [1, 4]


# --- response f (MATH §5.2)


def test_fit_handles_dual_wedge_readings() -> None:
    p = wedge_codes(21)
    f = fit_response(np.concatenate([p, p]), np.concatenate([p, p]))  # A and B readings
    assert f.p_nodes.size == 21
    assert np.allclose(f(p), p)


def test_response_is_constant_outside_nodes() -> None:
    f = fit_response([0.2, 0.5, 0.8], [0.1, 0.4, 0.9])
    assert f(0.0) == pytest.approx(0.1)
    assert f(1.0) == pytest.approx(0.9)


def test_response_keeps_flat_stretches_flat() -> None:
    f = fit_response([0, 0.2, 0.4, 0.6, 0.8, 1], [0, 0, 0, 0.4, 1, 1])
    q = np.linspace(0, 0.4, 50)
    assert np.ptp(f(q)) == 0.0


def test_fit_needs_two_distinct_points() -> None:
    with pytest.raises(ValueError, match="two distinct"):
        fit_response([0.5, 0.5], [0.1, 0.2])


# --- inversion and LUT (MATH §7)


def test_inversion_round_trip_on_known_function() -> None:
    p = np.linspace(0, 1, 21)
    f = fit_response(p, p**1.8)
    c = invert(f, LINEAR)
    q = np.linspace(0.02, 0.98, 50)
    assert np.max(np.abs(f(c(q)) - q)) < 5e-6
    assert c.size == LUT_SIZE


def test_inversion_jumps_over_plateau() -> None:
    p = np.array([0, 0.25, 0.5, 0.75, 1.0])
    f = fit_response(p, [0, 0.5, 0.5, 0.5, 1.0])  # plateau at y = 0.5 for p in [0.25, 0.75]
    c = invert(f, LINEAR)
    assert c(0.49) < 0.26
    assert c(0.51) > 0.74


def test_unreachable_tones_map_to_ends() -> None:
    f = fit_response([0, 1], [0.2, 0.9])  # chain cannot reach y < 0.2 or y > 0.9
    c = invert(f, LINEAR)
    assert c(0.0) == 0.0
    assert c(0.1) == 0.0
    assert c(1.0) == 1.0


def test_lut_validation() -> None:
    with pytest.raises(ValueError, match="non-decreasing"):
        Lut(np.array([0.0, 0.6, 0.5, 1.0]))
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        Lut(np.array([0.0, 1.1]))
    lut = Lut.identity(8)
    with pytest.raises(ValueError, match="read-only"):
        lut.values[0] = 0.5


def test_lut_applies_to_16bit_and_float32_images() -> None:
    lut = invert(fit_response([0, 1], [0, 1]), TargetSpec("gamma", {"gamma": 2.0}))  # type: ignore[arg-type]
    codes = np.array([[0, 32768, 65535]], dtype=np.uint16)
    out = lut.apply_to_uint16(codes)
    assert out.dtype == np.uint16
    assert out[0, 0] == 0
    assert out[0, 2] == 65535
    assert out[0, 1] == pytest.approx(0.25 * 65535, abs=40)
    img = np.array([0.5], dtype=np.float32)
    assert lut.apply_to_image(img).dtype == np.float32
    with pytest.raises(TypeError):
        lut.apply_to_image(np.array([0.5]))  # type: ignore[arg-type]


# --- composition (MATH §8)


def test_compose_order_previous_after_new() -> None:
    sq = Lut(np.linspace(0, 1, LUT_SIZE) ** 2)
    sqrt_like = Lut(np.sqrt(np.linspace(0, 1, LUT_SIZE)))
    tot = compose_corrections(previous=sq, new=Lut.identity())
    assert np.allclose(tot.values, sq.values)
    tot = compose_corrections(previous=sq, new=sqrt_like)  # sq(sqrt(p)) = p
    assert np.allclose(tot.values, np.linspace(0, 1, LUT_SIZE), atol=1e-3)


def test_compose_algebra_on_known_chain() -> None:
    """f(c_tot(p)) = g(p) when c1 is arbitrary and c2 is computed on f1 = f ∘ c1."""

    def f(x: np.ndarray) -> np.ndarray:
        return np.asarray(np.asarray(x) ** 2.2)

    c1 = Lut(np.linspace(0, 1, LUT_SIZE) ** 0.7)  # a rough first correction
    p = np.linspace(0, 1, 41)
    f1 = fit_response(p, f(c1(p)))
    c2 = invert(f1, LINEAR)
    tot = compose_corrections(previous=c1, new=c2)
    q = np.linspace(0, 1, 101)
    assert np.max(np.abs(f(tot(q)) - q)) < 2e-3


def test_compose_requires_same_size() -> None:
    with pytest.raises(ValueError, match="same size"):
        compose_corrections(previous=Lut.identity(16), new=Lut.identity(32))


# --- weights (MATH §3.2)


def test_patch_weight_formula_and_floor() -> None:
    w = patch_weight([1000, 1000, 400], [0.01, 0.0, 0.01])
    assert w[0] == pytest.approx(1000 / 0.01**2)
    assert w[1] == pytest.approx(1000 / S_FLOOR**2)  # s = 0 -> floor, no infinite weight
    assert w[2] == pytest.approx(400 / 0.01**2)
    assert pytest.approx(0.00113, abs=1e-5) == S_FLOOR


@pytest.mark.parametrize(("n", "s"), [([0], [0.01]), ([10], [-0.1]), ([10], [np.nan])])
def test_patch_weight_rejects_bad_input(n: list[float], s: list[float]) -> None:
    with pytest.raises(ValueError, match="must be"):
        patch_weight(n, s)
