"""Foglio: calibration sheet v0 (step 2a) or corrected sheet with a profile (step 7a), its
preview and the lab cards."""

from functools import partial
from pathlib import Path
from typing import Final, Literal

import streamlit as st

from printlab.config import data_root, max_input_pixels
from printlab.experiment import (
    corrected_sheet_version,
    folder_name,
    generate_labcard,
    generate_sheet,
    load_layout,
    load_manifest,
    sheet_versions,
)
from printlab.profiles import LoadedProfile, list_profiles
from printlab.ui import state
from printlab.ui.widgets import attempt, download, files_in, pick_file, show_image

BITS: Final[list[Literal[8, 16]]] = [16, 8]
MODES: Final[list[Literal["gray", "rgb"]]] = ["gray", "rgb"]
STEPS: Final = (11, 21, 31, 51)
CARD_LABELS: Final[dict[Literal["print", "scan"], str]] = {
    "print": "Scheda di stampa",
    "scan": "Scheda di scansione",
}


def _profile_choice() -> LoadedProfile | None:
    listing = list_profiles(state.root())
    for problem in listing.errors:
        st.warning(problem)
    if not listing.profiles:
        st.info("Nessun profilo: prima misura il foglio v0 e calcola la curva (pagina Curva).")
        return None
    labels = [f"{p.profile.id} ({p.profile.status.value})" for p in listing.profiles]
    i = st.selectbox(
        "Profilo", range(len(labels)), format_func=labels.__getitem__, key="sheet_profile"
    )
    return listing.profiles[i]


def _form(folder: Path, profile: LoadedProfile | None, corrected: bool) -> None:
    manifest = attempt(lambda: load_manifest(folder))
    if manifest is None:
        return
    fmt = manifest.chain.file_format
    version = "v0"
    if corrected:
        if profile is None:
            return
        found = attempt(lambda: corrected_sheet_version(manifest.id, profile.profile.id))
        if found is None:
            return
        version = found
        st.caption(
            f"Con il profilo {profile.profile.id} si genera il foglio **{version}**: stessi ppi, "
            "bit, modo e gradini del v0, scala e foto con la curva."
        )
    exists = (folder / folder_name("sheet", version)).exists()
    photo: Path | None = None
    if not corrected and st.checkbox("Aggiungi una foto di prova", key="sheet_with_photo"):
        photo = pick_file(
            "Foto di prova (non viene modificata)",
            files_in([data_root(), folder]),
            key="sheet_photo",
        )
    with st.form("sheet_form"):
        if not corrected:
            c1, c2, c3, c4 = st.columns(4)
            ppi = c1.number_input("ppi", value=fmt.ppi, min_value=1, max_value=2880, step=1)
            bits = c2.selectbox("Bit", BITS, index=BITS.index(fmt.bits))
            mode = c3.selectbox("Modo", MODES, index=MODES.index(fmt.mode))
            steps = c4.selectbox("Gradini per scala", STEPS, index=STEPS.index(21))
            st.caption("I default vengono dalla catena (pagina Esperimenti): ppi, bit e modo.")
        force = (
            st.checkbox(f"Rigenera il foglio {version} esistente", value=False) if exists else False
        )
        if st.form_submit_button(f"Genera il foglio {version}"):
            out = attempt(
                lambda: generate_sheet(
                    folder,
                    profile=profile if corrected else None,
                    photo=photo,
                    ppi=None if corrected else int(ppi),
                    bits=None if corrected else bits,
                    mode=None if corrected else mode,
                    steps=None if corrected else int(steps),
                    max_pixels=max_input_pixels(),
                    force=force,
                )
            )
            if out is not None:
                lay = out.layout_model
                st.success(
                    f"Foglio {out.tiff.name}: {lay.page.width_mm:g} × {lay.page.height_mm:g} mm a "
                    f"{lay.page.ppi} ppi, {lay.file.bits} bit {lay.file.mode}."
                )


def _sheet(folder: Path, version: str) -> None:
    out = folder / folder_name("sheet", version)
    layout = attempt(lambda: load_layout(folder, version))
    if layout is None:
        return
    # the file this layout describes (an older one at another ppi may still be in the folder)
    tiff = out / f"{layout.sheet_id}_{layout.page.ppi}ppi_MIRRORED.tif"
    tiffs = [tiff] if tiff.is_file() else []
    left, right = st.columns([3, 2])
    with left:
        if tiffs:
            show_image(tiff, f"{tiff.name}: il file per il laboratorio, invertito e specchiato")
        else:
            st.warning(f"Manca {tiff.name}: rigenera il foglio {version}.")
    with right:
        st.markdown(
            f"**{layout.page.width_mm:g} × {layout.page.height_mm:g} mm**, {layout.page.ppi} ppi, "
            f"{layout.file.bits} bit {layout.file.mode}"
        )
        if layout.profile_id:
            st.markdown(f"Curva del profilo **{layout.profile_id}**")
        st.caption(f"sha256 del TIFF: `{(layout.tiff_sha256 or '')[:16]}...`")
        if tiffs:
            download(tiffs[0], "Scarica il TIFF", key=f"dl_tiff_{version}")
        for kind, label in CARD_LABELS.items():
            md, pdf = out / f"labcard_{kind}.md", out / f"labcard_{kind}.pdf"
            if not md.is_file():
                if st.button(f"Prepara la {label.lower()}", key=f"card_{kind}_{version}"):
                    made = attempt(partial(generate_labcard, folder, kind, version))
                    if made is not None:
                        st.rerun()
                continue
            with st.expander(label):
                st.markdown(md.read_text(encoding="utf-8"))
            download(pdf, f"{label} (PDF)", key=f"dl_{kind}_{version}")


def render() -> None:
    st.title("Foglio")
    st.caption(
        "Passo 2a: il foglio di calibrazione v0. Passo 7a: il foglio corretto, con la curva di un "
        "profilo applicata a scala e foto."
    )
    folder = state.require_experiment()
    corrected = (
        st.radio(
            "Che foglio",
            ["v0, senza curva", "corretto, con un profilo"],
            horizontal=True,
            key="sheet_kind",
        )
        != "v0, senza curva"
    )
    profile = _profile_choice() if corrected else None
    _form(folder, profile, corrected)
    versions = sheet_versions(folder)
    if not versions:
        return
    st.divider()
    st.subheader("Fogli generati")
    version = st.selectbox("Versione", versions[::-1], key="sheet_view")
    _sheet(folder, version)
