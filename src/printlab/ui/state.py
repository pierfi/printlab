"""Session state of the interface: which experiment is open. Only names and paths are kept here,
never images or results (ADR-003)."""

from pathlib import Path

import streamlit as st

from printlab.config import experiments_root
from printlab.experiment import list_experiments

EXPERIMENT_KEY = "experiment"


def root() -> Path:
    """The experiments folder: ``$PRINTLAB_EXPERIMENTS`` (set by ``printlab ui --root``) or the
    default ``~/printlab-data/experiments``."""
    return experiments_root()


def experiment_names() -> list[str]:
    return [p.name for p in list_experiments(root())]


def current() -> Path | None:
    """The folder of the experiment chosen in the sidebar, if it still exists."""
    name = st.session_state.get(EXPERIMENT_KEY)
    if not name:
        return None
    folder = root() / str(name)
    return folder if (folder / "manifest.json").is_file() else None


def select(name: str) -> None:
    st.session_state[EXPERIMENT_KEY] = name


def sidebar() -> Path | None:
    """Experiments folder and experiment choice, shown on every page."""
    names = experiment_names()
    with st.sidebar:
        st.caption(f"Cartella degli esperimenti: `{root()}`")
        if not names:
            st.info("Nessun esperimento: crealo nella pagina Esperimenti.")
            return None
        chosen = st.session_state.get(EXPERIMENT_KEY)
        index = names.index(chosen) if chosen in names else 0
        name = st.selectbox("Esperimento", names, index=index)
        select(name)
    return current()


def require_experiment() -> Path:
    """The open experiment, or stop the page with an explanation."""
    folder = current()
    if folder is None:
        st.info("Scegli un esperimento nella barra laterale (o crealo nella pagina Esperimenti).")
        st.stop()
    return folder
