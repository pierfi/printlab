"""Curva: from the readings to the correction curve and the profile (step 6), then verification,
refinement and promotion of a profile (step 9b). The reports are the tool's own HTML files."""

from pathlib import Path
from typing import Final

import streamlit as st

from printlab.config import data_root
from printlab.core.target import TargetKind, make_target
from printlab.experiment import (
    PROFILE_FILE,
    REPORT_FILE,
    fit_profile,
    folder_name,
    measured_versions,
)
from printlab.model.profile import Profile, ProfileStatus
from printlab.profiles import list_profiles
from printlab.ui import state
from printlab.ui.widgets import attempt, diagnostics, download, files_in, pick_file, report
from printlab.verification import (
    NEXT_STEP_IT,
    OUTCOME_IT,
    VERIFY_REPORT,
    promote_profile,
    refine_profile,
    verify_experiment,
)

TARGET_LABELS: Final = {
    TargetKind.LINEAR: "lineare: y = p",
    TargetKind.GAMMA: "gamma: y = p^γ",
    TargetKind.RANGE: "intervallo: da y_lo a y_hi",
}
STATUS_LABELS: Final = {
    ProfileStatus.DRAFT: "bozza",
    ProfileStatus.CANDIDATE: "candidato",
    ProfileStatus.ACCEPTED: "accettato",
    ProfileStatus.RETIRED: "ritirato",
}


def _profile_summary(path: Path) -> None:
    profile = attempt(lambda: Profile.from_json(path.read_bytes()))
    if profile is None:
        return
    m = profile.metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Profilo", profile.id, STATUS_LABELS[profile.status], delta_color="off")
    c2.metric("Errore medio previsto", "n/d" if m.mae is None else f"{m.mae:.3f}")
    c3.metric("Errore massimo previsto", "n/d" if m.emax is None else f"{m.emax:.3f}")
    c4.metric("Livelli a 8 bit", "n/d" if m.levels_8bit is None else str(m.levels_8bit))
    diagnostics(profile.diagnostics)


def _fit(folder: Path) -> None:
    st.subheader("Passo 6 · La curva dal foglio v0")
    if "v0" not in measured_versions(folder):
        st.info("Misura prima il foglio v0 (pagina Misura).")
        return
    kind = st.radio(
        "Obiettivo tonale (MATH §6)",
        list(TARGET_LABELS),
        format_func=TARGET_LABELS.__getitem__,
        horizontal=True,
        key="c_target",
    )
    c1, c2, c3 = st.columns(3)
    gamma = c1.number_input(
        "γ", value=1.0, min_value=0.1, max_value=10.0, step=0.05, disabled=kind != "gamma"
    )
    y_lo = c2.number_input(
        "y_lo", value=0.0, min_value=0.0, max_value=1.0, step=0.01, disabled=kind != "range"
    )
    y_hi = c3.number_input(
        "y_hi", value=1.0, min_value=0.0, max_value=1.0, step=0.01, disabled=kind != "range"
    )
    out_dir = folder / folder_name("profile", "v0")
    exists = (out_dir / PROFILE_FILE).is_file()
    force = st.checkbox("Rifai la curva", key="c_force") if exists else False
    if st.button("Calcola la curva", type="primary", key="c_fit"):
        target = attempt(lambda: make_target(kind, gamma=gamma, y_lo=y_lo, y_hi=y_hi))
        if target is not None:
            out = attempt(lambda: fit_profile(folder, target=target, force=force))
            if out is not None:
                st.success(f"Profilo (bozza) {out.profile.id} salvato.")
    if (out_dir / PROFILE_FILE).is_file():
        _profile_summary(out_dir / PROFILE_FILE)
        with st.expander("Report della curva", expanded=False):
            download(out_dir / REPORT_FILE, "Scarica il report", key="dl_report_v0")
            report(out_dir / REPORT_FILE)


def _verify(folder: Path) -> None:
    corrected = [v for v in measured_versions(folder) if v != "v0"]
    st.subheader("Passo 9b · Verifica e raffinamento")
    if not corrected:
        st.info(
            "Qui si confronta la stampa del foglio corretto con la prima: misura prima un foglio "
            "v1 (pagina Misura, foglio v1)."
        )
        return
    version = st.selectbox("Foglio corretto", corrected[::-1], key="c_verify_version")
    rescan, dpi, camera = None, None, False
    if st.checkbox("Ho anche la riscansione della stampa v0 (confronto alla pari)", key="c_rescan"):
        rescan = pick_file(
            "Riscansione del foglio v0",
            files_in([data_root()], (".tif", ".tiff")),
            key="c_rescan_file",
        )
        d1, d2 = st.columns(2)
        dpi = d1.number_input(
            "dpi della riscansione, se il file non li dichiara",
            value=None,
            min_value=50.0,
            step=50.0,
            key="c_rescan_dpi",
        )
        camera = d2.checkbox(
            "Il laboratorio digitalizza con una fotocamera da riproduzione",
            key="c_rescan_camera",
        )
    verify_dir = folder / folder_name("verify", version)
    force = st.checkbox("Rifai la verifica", key="c_verify_force") if verify_dir.exists() else False
    if st.button("Verifica", key="c_verify"):
        out = attempt(
            lambda: verify_experiment(
                folder,
                version=version,
                rescan_v0=rescan,
                dpi=dpi,
                force=force,
                camera_scan=camera,
            )
        )
        if out is not None:
            r = out.result
            st.markdown(f"### Esito: {OUTCOME_IT[r.outcome]}")
            for c in r.criteria:
                (st.success if c.ok else st.error)(c.message_it)
            diagnostics(r.diagnostics)
            if r.outcome in NEXT_STEP_IT:
                st.info(
                    "Prossimo passo: "
                    + NEXT_STEP_IT[r.outcome].format(
                        profile=out.profile.profile.id, exp=folder.name, sheet=version
                    )
                )
    if (verify_dir / VERIFY_REPORT).is_file():
        with st.expander("Report della verifica"):
            report(verify_dir / VERIFY_REPORT)

    st.markdown("**Raffinamento** (correzione composta, MATH §8)")
    refine_dir = folder / folder_name("profile", version)
    rforce = (
        st.checkbox("Rifai il raffinamento", key="c_refine_force")
        if (refine_dir / PROFILE_FILE).is_file()
        else False
    )
    if st.button(f"Raffina dal foglio {version}", key="c_refine"):
        out_r = attempt(lambda: refine_profile(folder, version=version, force=rforce))
        if out_r is not None:
            st.success(
                f"Profilo {out_r.profile.id} = {out_r.parent.profile.id} composto con la nuova "
                "correzione. Prossimo passo: il foglio corretto con questo profilo (pagina Foglio)."
            )
    if (refine_dir / PROFILE_FILE).is_file():
        _profile_summary(refine_dir / PROFILE_FILE)
        with st.expander("Report del raffinamento"):
            report(refine_dir / REPORT_FILE)


def _promote(folder: Path) -> None:
    st.subheader("Stato dei profili")
    listing = list_profiles(state.root(), within=folder)
    if not listing.profiles:
        st.caption("Nessun profilo in questo esperimento.")
        return
    labels = [f"{p.profile.id} ({STATUS_LABELS[p.profile.status]})" for p in listing.profiles]
    i = st.selectbox(
        "Profilo", range(len(labels)), format_func=labels.__getitem__, key="c_promote_profile"
    )
    targets = [ProfileStatus.CANDIDATE, ProfileStatus.ACCEPTED, ProfileStatus.RETIRED]
    status = st.selectbox(
        "Nuovo stato", targets, index=1, format_func=STATUS_LABELS.__getitem__, key="c_status"
    )
    photo_ok = st.checkbox(
        "Ho guardato la foto di prova corretta: luci e ombre hanno dettaglio dove la foto non "
        "corretta lo perdeva",
        key="c_photo_ok",
    )
    st.caption(
        "Accettato vuole una verifica superata, il tuo giudizio sulla foto e il diario completo; "
        "candidato solo la verifica; ritirato è sempre possibile (ADR-002)."
    )
    sure = st.checkbox("Confermo il cambio di stato", key="c_promote_sure")
    if st.button("Cambia lo stato", disabled=not sure, key="c_promote"):
        chosen = listing.profiles[i]
        out = attempt(
            lambda: promote_profile(
                str(chosen.path), experiments=state.root(), status=status, photo_ok=photo_ok
            )
        )
        if out is not None:
            st.success(
                f"{chosen.profile.id}: {STATUS_LABELS[out.previous]} → {STATUS_LABELS[out.status]}"
            )


def render() -> None:
    st.title("Curva")
    st.caption(
        "Dalle misure alla curva di correzione c = f⁻¹ ∘ g, applicata al positivo prima di "
        "invertire; poi verifica, raffinamento e stato del profilo."
    )
    folder = state.require_experiment()
    _fit(folder)
    st.divider()
    _verify(folder)
    st.divider()
    _promote(folder)
