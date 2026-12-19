"""Negativo: from a photo (the positive) to the negative ready for the lab, with the curve of a
profile, at its physical size, mirrored, with control strip and label (MATH §13)."""

from pathlib import Path
from typing import Final, Literal

import streamlit as st

from printlab.config import DEFAULT_PPI, data_root, max_input_pixels, negatives_root
from printlab.experiment import load_manifest
from printlab.model.negative import NegativeManifest
from printlab.model.profile import ProfileStatus
from printlab.negative.make import make_negative
from printlab.profiles import LoadedProfile, list_profiles
from printlab.sim.photo import write_sample_photo
from printlab.ui import state
from printlab.ui.widgets import attempt, download, files_in, pick_file, show_image, warnings

BITS: Final[list[Literal[8, 16]]] = [16, 8]
MODES: Final[list[Literal["gray", "rgb"]]] = ["gray", "rgb"]
NO_CURVE: Final = "nessuna curva (negativo di prova)"
SAMPLE_NAME: Final = "foto-prova-sintetica.tif"


def _photo() -> Path | None:
    data_dir = data_root()
    photo = pick_file(
        "Foto (il positivo: TIFF, PNG o JPEG; non viene modificata)",
        files_in([data_dir, data_dir / "foto"]),
        key="n_photo",
    )
    if st.button("Crea una foto di prova sintetica", key="n_sample"):
        target = data_dir / SAMPLE_NAME
        if target.exists():
            st.info(f"La foto di prova c'è già: {target}")
        else:
            if attempt(lambda: write_sample_photo(target)) is not None:
                st.success(f"Scritta {target}: sceglila nell'elenco.")
                st.rerun()
    return photo


def _profile() -> tuple[bool, LoadedProfile | None]:
    """The explicit choice of a curve, as the CLI wants ``--profile`` or ``--no-curve``:
    ``(chosen, profile)``, with ``profile = None`` for a test negative without curve."""
    listing = list_profiles(state.root())
    for problem in listing.errors:
        st.warning(problem)
    labels = [NO_CURVE] + [
        f"{p.profile.id} ({p.profile.status.value}, {p.profile.process.value})"
        for p in listing.profiles
    ]
    i = st.selectbox(
        "Curva",
        range(len(labels)),
        format_func=labels.__getitem__,
        index=None,
        placeholder="Scegli un profilo, o nessuna curva",
        key="n_profile",
    )
    if i is None:
        return False, None
    if i == 0:
        return True, None
    loaded = listing.profiles[i - 1]
    status = loaded.profile.status
    if status == ProfileStatus.DRAFT:
        st.warning(
            "Profilo in bozza: la curva non è ancora verificata. Va bene per una prova, non per "
            "una stampa da tenere."
        )
    elif status == ProfileStatus.RETIRED:
        st.warning("Profilo ritirato: la sua catena non è più quella in uso.")
    folder = state.current()
    if folder is not None:
        manifest = attempt(lambda: load_manifest(folder))
        if manifest is not None and manifest.process != loaded.profile.process:
            st.warning(
                f"Il profilo è per '{loaded.profile.process.value}', l'esperimento aperto per "
                f"'{manifest.process.value}'."
            )
    return True, loaded


def render() -> None:
    st.title("Negativo")
    st.caption(
        "La foto diventa negativo: curva sul positivo, inversione, specchio, dimensione reale, "
        "striscia di controllo ed etichetta. Il file è pronto per il laboratorio."
    )
    photo = _photo()
    chosen, loaded = _profile()
    with st.form("negative"):
        c1, c2, c3 = st.columns(3)
        w_cm = c1.number_input("Larghezza (cm)", value=13.0, min_value=1.0, step=0.5)
        h_cm = c2.number_input("Altezza (cm)", value=18.0, min_value=1.0, step=0.5)
        fill = c3.radio(
            "Proporzioni",
            ["adatta: la foto intera nel riquadro", "riempi: ritaglia la foto"],
            key="n_fit",
        ).startswith("riempi")
        d1, d2, d3 = st.columns(3)
        ppi = d1.number_input("ppi", value=DEFAULT_PPI, min_value=72, max_value=2880, step=1)
        bits = d2.selectbox("Bit", BITS)
        mode = d3.selectbox("Modo", MODES)
        force = st.checkbox("Rigenera se esiste già", key="n_force")
        submitted = st.form_submit_button("Prepara il negativo", type="primary")
    if submitted:
        if photo is None:
            st.error("Scegli prima una foto.")
            return
        if not chosen:
            st.error(
                "Scegli la curva: un profilo, oppure «nessuna curva» per un negativo di prova."
            )
            return
        res = attempt(
            lambda: make_negative(
                photo,
                out_dir=negatives_root(),
                box_mm=(w_cm * 10, h_cm * 10),
                profile=loaded,
                fit="fill" if fill else "fit",
                ppi=int(ppi),
                bits=bits,
                mode=mode,
                max_pixels=max_input_pixels(),
                force=force,
            )
        )
        if res is not None:
            st.session_state["n_last"] = str(res.tiff)
            st.session_state["n_last_photo"] = str(photo)
            st.session_state["n_last_manifest"] = res.manifest.to_json()
    last = st.session_state.get("n_last")
    if not last or not Path(last).is_file():
        return
    m = NegativeManifest.from_json(st.session_state["n_last_manifest"])
    g = m.geometry
    st.subheader(Path(last).name)
    left, right = st.columns(2)
    with left:
        before = Path(st.session_state["n_last_photo"])
        if before.is_file():
            show_image(before, "Prima: la foto")
        else:
            st.warning(f"La foto {before} non c'è più: il negativo resta.")
    with right:
        show_image(Path(last), "Dopo: il negativo per il laboratorio, invertito e specchiato")
    st.table(
        {
            "": ["immagine", "pellicola", "risoluzione"],
            "mm": [
                f"{g.image.w_mm:.1f} × {g.image.h_mm:.1f}",
                f"{g.canvas_mm[0]:.1f} × {g.canvas_mm[1]:.1f}",
                f"{g.ppi} ppi nel file",
            ],
            "pixel": [
                f"{g.image_px[0]} × {g.image_px[1]}",
                f"{g.canvas_px[0]} × {g.canvas_px[1]}",
                f"{g.effective_ppi:.0f} ppi effettivi della foto",
            ],
        }
    )
    st.caption(
        "Curva: "
        + ("nessuna (negativo di prova)" if m.profile is None else f"profilo {m.profile.id}")
        + f"; conversione in bianco e nero: {m.mono.profile}."
    )
    warnings(m.warnings)
    download(Path(last), "Scarica il TIFF del negativo", key="n_dl")
