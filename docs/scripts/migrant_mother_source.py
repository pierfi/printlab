"""The study copy of Migrant Mother used by docs/scripts/photo_figures.py.

Source: Dorothea Lange, Nipomo, California, March 1936, Farm Security Administration.
Library of Congress, Prints & Photographs Division, fsa.8b29516, "no known restrictions on
publication": https://www.loc.gov/resource/fsa.8b29516/

The master TIFF (8-bit grayscale, 6849 x 8539 px, no ICC profile) is not in the repository.
This script turns it into ``docs/scripts/data/migrant-mother.png``: the film border and its edge
markings cropped away, then reduced to 600 px wide in linear light (MATH §13.4), 8-bit gray.
The committed PNG is the reference; rerunning the script must give the same pixels.

Run (the TIFF downloaded from the address in MASTER_URL, outside the repository):
    uv run python docs/scripts/migrant_mother_source.py /path/to/8b29516u.tif
"""

import hashlib
import sys
from pathlib import Path

import cv2
import numpy as np
import tifffile
from PIL import Image

from printlab.core.color import linear_to_srgb, srgb_to_linear

MASTER_URL = "https://tile.loc.gov/storage-services/master/pnp/fsa/8b29000/8b29500/8b29516u.tif"
MASTER_SHA256 = "c3e54abe0d8b9e845b0f15b15fd7dfccf841ef7795834dbabec5bac4b8be29b3"
CROP = (slice(220, 8185), slice(350, 6470))
"""Rows and columns of the master inside the film border (6120 x 7965 px)."""
WIDTH = 600
OUT = Path(__file__).resolve().parent / "data" / "migrant-mother.png"


def study_copy(master: Path) -> np.ndarray:
    """The 8-bit study copy from the master TIFF, after checking it is the documented file."""
    digest = hashlib.sha256(master.read_bytes()).hexdigest()
    if digest != MASTER_SHA256:
        raise SystemExit(f"SHA-256 diverso da quello documentato: {digest}")
    v = tifffile.imread(master)[CROP].astype(np.float64) / 255
    h, w = v.shape
    size = (WIDTH, round(h * WIDTH / w))
    small = cv2.resize(srgb_to_linear(v), size, interpolation=cv2.INTER_AREA)
    return np.asarray(np.round(np.clip(linear_to_srgb(small), 0, 1) * 255), dtype=np.uint8)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    OUT.parent.mkdir(exist_ok=True)
    Image.fromarray(study_copy(Path(sys.argv[1]))).save(OUT, optimize=True)
    print(OUT)


if __name__ == "__main__":
    main()
