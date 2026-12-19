"""Pieces shared by the pages: errors in Italian, previews, file pickers, diagnostics.

No computation happens here: previews come from :mod:`printlab.preview`, everything else from the
modules that the CLI uses too.
"""

from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Final

import numpy as np
import streamlit as st
from numpy.typing import NDArray

from printlab.config import max_input_pixels
from printlab.core.units import PREVIEW_MAX_SIDE
from printlab.experiment import ExperimentError
from printlab.export.run import ExportError
from printlab.io.images import ImageReadError, read_scan
from printlab.negative.make import NegativeError
from printlab.preview import file_preview, scan_preview
from printlab.profiles import ProfileError
from printlab.report.html import SEVERITY_ICON

USER_ERRORS: Final = (
    ExperimentError,
    ProfileError,
    ExportError,
    NegativeError,
    ImageReadError,
    ValueError,
    OSError,
)
"""Problems the user can fix (a refused input, a missing or unreadable file): shown as a
message, never as a traceback."""

IMAGE_SUFFIXES: Final = (".tif", ".tiff", ".png", ".jpg", ".jpeg")
OTHER_PATH: Final = "altro percorso..."


def attempt[T](action: Callable[[], T]) -> T | None:
    """Run a module function; a user error becomes a red message and ``None``."""
    try:
        return action()
    except USER_ERRORS as exc:
        st.error(str(exc))
        return None


def _stamp(path: Path) -> tuple[str, int, int]:
    """Cache key of a file: path, size and modification time (never the pixels, R-13)."""
    st_ = path.stat()
    return str(path.resolve()), st_.st_size, st_.st_mtime_ns


@st.cache_data(max_entries=24, show_spinner="Preparo l'anteprima...")
def _preview(
    path: str, size: int, mtime_ns: int, max_side: int, scan: bool, max_pixels: int
) -> tuple[NDArray[np.uint8], tuple[int, int]]:
    del size, mtime_ns  # part of the cache key only
    return (scan_preview if scan else file_preview)(Path(path), max_side, max_pixels)


def preview(
    path: Path, *, scan: bool = False, max_side: int = PREVIEW_MAX_SIDE
) -> tuple[NDArray[np.uint8], tuple[int, int]]:
    """8-bit view (MATH §14) and full size ``(W, H)`` of an image file, cached."""
    name, size, mtime = _stamp(path)
    return _preview(name, size, mtime, max_side, scan, max_input_pixels())


@st.cache_resource(max_entries=1, show_spinner="Leggo la scansione a piena risoluzione...")
def _scan_data(path: str, size: int, mtime_ns: int) -> NDArray[np.generic]:
    del size, mtime_ns
    return read_scan(Path(path)).data


def scan_data(path: Path) -> NDArray[np.generic]:
    """The full-resolution scan, kept for one file at a time (for the crops of the corners).
    Shared and read-only: never modify the returned array."""
    return _scan_data(*_stamp(path))


def show_image(path: Path, caption: str, *, scan: bool = False) -> None:
    """The preview of a file, or a message when it cannot be read (e.g. above the size limit of
    ``PRINTLAB_MAX_PIXELS``): the file on disk is fine either way."""
    shown = attempt(lambda: preview(path, scan=scan))
    if shown is None:
        st.caption(f"Anteprima non disponibile per {path.name}: il file su disco non cambia.")
        return
    img, (w, h) = shown
    st.image(img, caption=f"{caption} ({w} × {h} px, anteprima a 8 bit)", output_format="PNG")


def files_in(folders: Iterable[Path], suffixes: Sequence[str] = IMAGE_SUFFIXES) -> list[Path]:
    """Files with the given suffixes in the folders (not recursive), sorted by name."""
    found = {
        p.resolve()
        for folder in folders
        if folder.is_dir()
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in suffixes
    }
    return sorted(found, key=lambda p: (p.name, str(p)))


def pick_file(label: str, candidates: Sequence[Path], key: str, help_: str = "") -> Path | None:
    """A file from a list, or a path typed by hand (e.g. ``/mnt/c/Users/.../scan.tif``). Files
    are only read: the modules copy inputs into the experiment, the originals stay untouched."""
    options = [str(p) for p in candidates] + [OTHER_PATH]
    choice = st.selectbox(label, options, key=f"{key}_choice", help=help_ or None)
    if choice != OTHER_PATH:
        return Path(choice)
    typed = st.text_input("Percorso del file", key=f"{key}_path").strip()
    if not typed:
        return None
    path = Path(typed).expanduser()
    if not path.is_file():
        st.warning(f"File non trovato: {path}")
        return None
    return path


def diagnostics(items: Iterable[object]) -> None:
    """Diagnostic codes with their Italian message (``code``, ``severity``, ``message_it``)."""
    show = {"error": st.error, "warning": st.warning, "info": st.info}
    for d in items:
        severity = str(getattr(d, "severity", "info"))
        text = (
            f"{SEVERITY_ICON[severity]} [{getattr(d, 'code', '')}] {getattr(d, 'message_it', '')}"
        )
        show.get(severity, st.info)(text)


def warnings(items: Iterable[str]) -> None:
    for w in items:
        st.warning(w)


def download(path: Path, label: str, key: str) -> None:
    """A button to save a generated file from the browser (reading only)."""
    if path.is_file():
        st.download_button(label, data=path.read_bytes(), file_name=path.name, key=key)


def report(path: Path, height: int = 900) -> None:
    """A self-contained HTML report of the tool, shown inside the page."""
    if path.is_file():
        st.iframe(path, height=height)
