"""Curve exports (MATH §10, R-02): .acv, .cube, GIMP presets, CSV."""

import struct

import numpy as np
import pytest

from printlab.core.tonal import Lut
from printlab.export.acv import (
    IDENTITY,
    MAX_POINTS,
    AcvError,
    choose_points,
    natural_spline,
    read_acv,
    reconstruction_error,
    write_acv,
)
from printlab.export.csv import lut_csv
from printlab.export.cube import CubeError, cube_1d, cube_3d, interpolation_error, parse_cube
from printlab.export.gimp import gimp_preset, read_value_samples


def _lut(f) -> Lut:  # type: ignore[no-untyped-def]
    return Lut(values=np.asarray(f(np.linspace(0, 1, 4096)), dtype=np.float64))


def synthetic_curves() -> list[Lut]:
    """20 monotone corrections like the ones the fit produces: gammas, S-curves, shoulders."""
    rng = np.random.default_rng(7)
    out = []
    for k in range(20):
        g = rng.uniform(0.5, 2.0)
        s = rng.uniform(0.0, 4.0)
        lo, hi = rng.uniform(0, 0.08), rng.uniform(0.92, 1.0)

        def f(x, g=g, s=s, lo=lo, hi=hi):  # type: ignore[no-untyped-def]
            base = x**g
            bend = np.tanh(s * (base - 0.5)) / np.tanh(s / 2) * 0.5 + 0.5 if s > 0.05 else base
            return lo + (hi - lo) * (0.5 * base + 0.5 * bend)

        out.append(_lut(f))
        assert np.all(np.diff(out[-1].values) >= 0), k
    return out


# ---- .acv --------------------------------------------------------------------------------------


def test_acv_identity_bytes_are_the_documented_ones() -> None:
    data = write_acv(IDENTITY)
    assert data[:4] == struct.pack(">HH", 4, 4)
    assert data[4:14] == struct.pack(">5H", 2, 0, 0, 255, 255)
    assert len(data) == 4 + 4 * 10


def test_acv_points_are_written_output_first() -> None:
    data = write_acv(((0, 10), (100, 60), (255, 250)))
    n, out0, in0, out1, in1 = struct.unpack_from(">5H", data, 4)
    assert (n, out0, in0, out1, in1) == (3, 10, 0, 60, 100)


def test_acv_round_trip() -> None:
    pts = ((0, 3), (64, 40), (128, 120), (255, 251))
    curves = read_acv(write_acv(pts))
    assert curves == [pts, IDENTITY, IDENTITY, IDENTITY]


def test_acv_reads_version_1_bitmap() -> None:
    data = struct.pack(">HH", 1, 0b101) + struct.pack(">5H", 2, 0, 0, 255, 255) * 2
    assert len(read_acv(data)) == 2


@pytest.mark.parametrize(
    "data",
    [b"\x00\x04\x00\x01\x00\x05", struct.pack(">HH", 7, 1), struct.pack(">HHH", 4, 1, 1)],
)
def test_acv_rejects_bad_files(data: bytes) -> None:
    with pytest.raises(AcvError):
        read_acv(data)


def test_natural_spline_goes_through_points_and_is_flat_outside() -> None:
    pts = ((10, 20), (80, 70), (200, 230))
    s = natural_spline(pts)
    assert [round(s[x], 9) for x, _ in pts] == [20, 70, 230]
    assert np.all(s[:10] == 20)
    assert np.all(s[200:] == 230)
    d2 = np.diff(natural_spline(((0, 0), (60, 100), (128, 140), (255, 255))), 2)
    assert abs(d2[0]) < 0.05
    assert abs(d2[-1]) < 0.05  # natural: no curvature at the ends


def test_acv_identity_curve_needs_two_points() -> None:
    curve = choose_points(_lut(lambda x: x))
    assert curve.points == IDENTITY
    assert curve.error == 0


@pytest.mark.parametrize("k", range(20))
def test_acv_reconstruction_within_declared_error(k: int) -> None:
    lut = synthetic_curves()[k]
    curve = choose_points(lut)
    assert len(curve.points) <= MAX_POINTS
    assert curve.monotone
    rebuilt = natural_spline(read_acv(write_acv(curve.points))[0])
    measured = np.max(np.abs(rebuilt - 255 * lut(np.arange(256) / 255)))
    assert measured == pytest.approx(curve.error)
    assert curve.error == pytest.approx(reconstruction_error(curve.points, lut))
    assert curve.error < 1.0  # smooth corrections: within one level of 255


@pytest.mark.parametrize("width", [0.01, 0.03, 0.1])
def test_acv_stays_monotone_on_a_sharp_shoulder(width: float) -> None:
    lut = _lut(lambda x: 0.05 + 0.9 / (1 + np.exp(-(x - 0.4) / width)))
    curve = choose_points(lut)
    assert curve.monotone
    assert np.all(np.diff(natural_spline(curve.points)) >= -1e-9)


# ---- .cube -------------------------------------------------------------------------------------


def test_cube_1d_round_trip() -> None:
    lut = _lut(lambda x: x**0.8)
    text = cube_1d(lut, 'Print "Lab" è', ["commento"], size=64)
    assert "\r" not in text
    assert text.endswith("\n")
    assert "DOMAIN" not in text
    cube = parse_cube(text)
    assert (cube.kind, cube.size, cube.title) == ("1D", 64, "Print Lab ")
    assert np.allclose(cube.neutral(), lut(np.linspace(0, 1, 64)), atol=5e-7)
    assert np.all(cube.table[:, 0] == cube.table[:, 2])


def test_cube_3d_order_is_red_fastest() -> None:
    lut = _lut(lambda x: x**2)
    text = cube_3d(lut, "t", [], size=3)
    rows = [line for line in text.splitlines() if line[0].isdigit()]
    v = [f"{x:.6f}" for x in lut(np.array([0, 0.5, 1.0]))]
    assert rows[1] == f"{v[1]} {v[0]} {v[0]}"  # r = 1, g = 0, b = 0
    assert rows[3] == f"{v[0]} {v[1]} {v[0]}"  # r = 0, g = 1
    assert rows[9] == f"{v[0]} {v[0]} {v[1]}"  # b = 1
    cube = parse_cube(text)
    assert np.allclose(cube.neutral(), lut(np.array([0, 0.5, 1.0])), atol=5e-7)


def test_cube_lines_follow_the_specification() -> None:
    text = cube_3d(_lut(lambda x: x), "x" * 400, ["a"], size=5)
    assert all(len(line.encode("ascii")) <= 250 for line in text.split("\n"))


@pytest.mark.parametrize(
    "text",
    [
        "LUT_1D_SIZE 2\r\n0 0 0\r\n1 1 1\r\n",
        "LUT_1D_SIZE 3\n0 0 0\n1 1 1\n",
        "LUT_1D_SIZE 2\nLUT_3D_SIZE 2\n0 0 0\n1 1 1\n",
        "0 0 0\n",
    ],
)
def test_cube_rejects_bad_files(text: str) -> None:
    with pytest.raises(CubeError):
        parse_cube(text)


def test_cube_error_shrinks_with_nodes() -> None:
    lut = _lut(lambda x: x**1.6)
    e33, e65, e4096 = (interpolation_error(lut, n) for n in (33, 65, 4096))
    assert e33 > e65 > e4096
    assert e4096 < 1


# ---- GIMP and CSV ------------------------------------------------------------------------------


@pytest.mark.parametrize(("version", "space"), [("3", "(trc non-linear)"), ("2.10", "(linear no)")])
def test_gimp_preset_carries_the_samples(version: str, space: str) -> None:
    lut = _lut(lambda x: x**1.3)
    text = gimp_preset(lut, version, ["prova"])  # type: ignore[arg-type]
    assert space in text
    assert "(curve-type free)" in text
    assert np.allclose(read_value_samples(text), lut(np.linspace(0, 1, 256)), atol=5e-7)
    assert text.count("(channel ") == 5


def test_lut_csv() -> None:
    lines = lut_csv(_lut(lambda x: x)).splitlines()
    assert lines[0] == "p,c_p"
    assert len(lines) == 257
    assert lines[-1] == "1.000000,1.000000"


def test_gimp_comments_stay_ascii_and_on_one_line() -> None:
    text = gimp_preset(_lut(lambda x: x), "3", ["carta: Canson 300 g/m²\n(channel red)"])
    assert text.isascii()
    comment = next(line for line in text.splitlines() if line.startswith("# carta"))
    assert comment == "# carta: Canson 300 g/m(channel red)"
    assert sum(line.startswith("(channel ") for line in text.splitlines()) == 5
