"""Shared pytest configuration."""

import struct
from pathlib import Path

import numpy as np
import pytest
from hypothesis import settings

# Determinism (CLAUDE.md): hypothesis explores the same examples on every run.
settings.register_profile("default", derandomize=True, deadline=None, print_blob=True)
settings.load_profile("default")

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


# --- ICC profiles built byte by byte from ICC.1 (R-16 tests): no third-party files.
# Test modules get them through the ``icc`` fixture (tests are not an importable package).

D50 = (0.9642, 1.0, 0.8249)
ADOBE_RGB_D50 = (  # colorants of Adobe RGB (1998), Bradford-adapted to D50
    (0.6097559, 0.3111242, 0.0194811),
    (0.2052401, 0.6256560, 0.0608902),
    (0.1492240, 0.0632197, 0.7448387),
)


def _s15(*values: float) -> bytes:
    return struct.pack(f">{len(values)}i", *(round(v * 65536) for v in values))


def _xyz(x: float, y: float, z: float) -> bytes:
    return b"XYZ \0\0\0\0" + _s15(x, y, z)


def _curv_gamma(g: float) -> bytes:
    return b"curv\0\0\0\0" + struct.pack(">IH", 1, round(g * 256)) + b"\0\0"


def _curv_table(values: np.ndarray) -> bytes:
    codes = np.round(np.clip(values, 0, 1) * 65535).astype(">u2").tobytes()
    data = b"curv\0\0\0\0" + struct.pack(">I", len(values)) + codes
    return data + b"\0" * (-len(data) % 4)


def _desc(text: str) -> bytes:
    ascii_ = text.encode("ascii") + b"\0"
    data = b"desc\0\0\0\0" + struct.pack(">I", len(ascii_)) + ascii_
    data += struct.pack(">II", 0, 0) + struct.pack(">HB", 0, 0) + b"\0" * 67
    return data + b"\0" * (-len(data) % 4)


def build_profile(space: str, tags: dict[str, bytes]) -> bytes:
    """A v2.1 display profile with the given tags (plus desc and wtpt)."""
    tags = {"desc": _desc(f"printlab test {space}"), "wtpt": _xyz(*D50), **tags}
    table_size = 4 + 12 * len(tags)
    offset = 128 + table_size
    entries, blobs = b"", b""
    for sig, blob in tags.items():
        entries += struct.pack(">4sII", sig.encode(), offset + len(blobs), len(blob))
        blobs += blob + b"\0" * (-len(blob) % 4)
    body = struct.pack(">I", len(tags)) + entries + blobs
    size = 128 + len(body)
    header = struct.pack(
        ">I4sI4s4s4s", size, b"lcms", 0x02100000, b"mntr", space.ljust(4).encode(), b"XYZ "
    )
    header += b"\0" * 12 + b"acsp" + b"\0" * 24 + b"\0" * 4 + _s15(*D50) + b"\0" * 4
    header += b"\0" * (128 - len(header))
    return header + body


def rgb_profile(curve: bytes) -> bytes:
    (r, g, b) = ADOBE_RGB_D50
    return build_profile(
        "RGB",
        {
            "rXYZ": _xyz(*r),
            "gXYZ": _xyz(*g),
            "bXYZ": _xyz(*b),
            "rTRC": curve,
            "gTRC": curve,
            "bTRC": curve,
        },
    )


class IccBuilder:
    xyz = staticmethod(_xyz)
    curv_gamma = staticmethod(_curv_gamma)
    curv_table = staticmethod(_curv_table)
    build = staticmethod(build_profile)
    rgb = staticmethod(rgb_profile)

    @staticmethod
    def gray(gamma: float) -> bytes:
        return build_profile("GRAY", {"kTRC": _curv_gamma(gamma)})


@pytest.fixture(scope="session")
def icc() -> type[IccBuilder]:
    return IccBuilder
