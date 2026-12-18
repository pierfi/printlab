"""Profili: every profile with its chain and state; the curve for other programs, the simulated
print preview, several measurements in the same charts (MATH §10, §11)."""

from typing import Final

import streamlit as st

from printlab.compare import compare
from printlab.config import DEFAULT_TARGET as TARGET
from printlab.config import data_root, exports_root, proofs_root
from printlab.experiment import list_experiments, measured_versions
from printlab.export.run import GROUPS, export_profile, file_detail, formats_for
from printlab.profiles import LoadedProfile, list_profiles
from printlab.proof.run import run_proof
from printlab.proof.softproof import LABEL_IT
from printlab.report.html import CHAIN_LABELS, render_compare
from printlab.ui import state
from printlab.ui.widgets import attempt, diagnostics, files_in, pick_file, warnings

GROUP_LABELS: Final = {
    "acv": "Photoshop (.acv)",
    "cube": "LUT .cube (1D e 3D)",
    "gimp": "GIMP 3 e 2.10",
    "csv": "CSV (curva e letture)",
}


def _table(profiles: list[LoadedProfile]) -> None:
    st.dataframe(
        [
            {
                "profilo": p.profile.id,
                "stato": p.profile.status.value,
                "processo": p.profile.process.value,
                "carta": p.profile.chain.paper or "",
                "errore medio": p.profile.metrics.mae,
                "creato": p.profile.created.strftime("%d/%m/%Y"),
                "file": str(p.path),
            }
            for p in profiles
        ],
        hide_index=True,
    )


def _details(loaded: LoadedProfile) -> None:
    prof = loaded.profile
    st.markdown(
        f"**{prof.id}**, stato *{prof.status.value}*"
        + (f", nato da {prof.parent}" if prof.parent else "")
    )
    chain = prof.chain
    rows = [
        f"- {label}: {getattr(chain, name)}"
        for name, label in CHAIN_LABELS.items()
        if getattr(chain, name) is not None
    ]
    missing = chain.missing_fields()
    with st.expander("Catena"):
        st.markdown("\n".join(rows) or "Catena non compilata.")
        if missing:
            st.caption("Mancano: " + ", ".join(CHAIN_LABELS.get(m, m) for m in missing))
    diagnostics(prof.diagnostics)


def _export(loaded: LoadedProfile) -> None:
    st.subheader("Esporta la curva")
    st.caption(
        "Sempre la curva c sul positivo: nel programma prima la curva, poi inverti e rifletti "
        "(istruzioni in LEGGIMI.txt)."
    )
    groups = st.multiselect(
        "Formati", list(GROUPS), default=list(GROUPS), format_func=GROUP_LABELS.__getitem__
    )
    force = st.checkbox("Rifai un'esportazione esistente", key="p_export_force")
    if st.button("Esporta", disabled=not groups, key="p_export"):
        res = attempt(
            lambda: export_profile(
                loaded, out_dir=exports_root(), formats=formats_for(groups), force=force
            )
        )
        if res is not None:
            st.success(f"Esportazione in {res.folder}")
            for f in res.manifest.files:
                detail = file_detail(f)
                st.markdown(f"- `{f.name}`" + (f" {detail}" if detail else ""))
            warnings(res.manifest.warnings)


def _proof(loaded: LoadedProfile) -> None:
    st.subheader("Anteprima della stampa")
    st.caption(LABEL_IT)
    data_dir = data_root()
    photo = pick_file("Foto da vedere stampata", files_in([data_dir, data_dir / "foto"]), "p_photo")
    force = st.checkbox("Rifai un'anteprima esistente", key="p_proof_force")
    if st.button("Prepara l'anteprima", disabled=photo is None, key="p_proof") and photo:
        res = attempt(lambda: run_proof(photo, loaded, proofs_root(), force=force))
        if res is not None:
            st.image(
                str(res.image),
                caption=f"A sinistra senza curva, a destra con la curva; colori dal foglio "
                f"{res.sheet} ({res.color_source}).",
            )
            if res.clipped > 0:
                st.caption(f"Colori fuori da sRGB tagliati: {res.clipped:.1%} dei pixel.")
            warnings(res.warnings)


def _compare() -> None:
    st.subheader("Confronta più misure")
    specs = [
        f"{exp.name}:{v}" for exp in list_experiments(state.root()) for v in measured_versions(exp)
    ]
    if len(specs) < 2:
        st.caption("Servono almeno due fogli misurati.")
        return
    chosen = st.multiselect("Misure", specs, default=specs[-2:], key="p_compare")
    if st.button("Confronta", disabled=len(chosen) < 2, key="p_compare_run"):
        res = attempt(lambda: compare(chosen, state.root(), TARGET))
        if res is not None:
            st.iframe(render_compare(res), height=1400)


def render() -> None:
    st.title("Profili")
    st.caption("Ogni profilo dichiara la catena per cui vale e il proprio stato.")
    listing = list_profiles(state.root())
    for problem in listing.errors:
        st.warning(problem)
    if not listing.profiles:
        st.info("Nessun profilo: si calcola dalla misura del foglio v0 (pagina Curva).")
        _compare()
        return
    _table(listing.profiles)
    ids = [p.profile.id for p in listing.profiles]
    i = st.selectbox("Profilo", range(len(ids)), format_func=ids.__getitem__, key="p_profile")
    loaded = listing.profiles[i]
    _details(loaded)
    st.divider()
    _export(loaded)
    st.divider()
    _proof(loaded)
    st.divider()
    _compare()
