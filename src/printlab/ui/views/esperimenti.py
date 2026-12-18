"""Esperimenti: create an experiment and keep its diary (chain, steps, notes, files)."""

from datetime import date
from functools import partial
from typing import Final, get_args

import streamlit as st

from printlab.experiment import (
    add_note,
    create_experiment,
    load_manifest,
    set_step,
    update_chain,
)
from printlab.model.common import Process
from printlab.model.experiment import ExperimentManifest, StepStatus
from printlab.report.html import CHAIN_LABELS
from printlab.ui import state
from printlab.ui.widgets import attempt

PROCESS_LABELS: Final = {
    Process.CYANOTYPE_CLASSIC: "cianotipia classica",
    Process.PLATINUM_PALLADIUM: "platino-palladio",
}
ACTOR_LABELS: Final = {"piero": "tu", "tool": "Print Lab", "lab": "laboratorio"}
STATUS_LABELS: Final = {"todo": "da fare", "done": "fatto", "skipped": "saltato"}
NUMERIC: Final = {"uv_distance_cm", "exposure_s", "dry_hours"}


def _create() -> None:
    with (
        st.expander("Nuovo esperimento", expanded=not state.experiment_names()),
        st.form("new_experiment", clear_on_submit=True),
    ):
        name = st.text_input("Nome", placeholder="CAL-01", help="Lettere, cifre, '-' o '_'.")
        process = st.selectbox(
            "Processo", list(PROCESS_LABELS), format_func=PROCESS_LABELS.__getitem__
        )
        if st.form_submit_button("Crea"):
            made = attempt(lambda: create_experiment(name.strip(), process, state.root()))
            if made is not None:
                state.select(made[0].name)
                st.rerun()


def _chain(manifest: ExperimentManifest) -> None:
    st.subheader("Passo 1 · La catena")
    missing = manifest.chain.missing_fields()
    if missing:
        st.warning(
            "Da compilare: " + ", ".join(CHAIN_LABELS.get(m, m) for m in missing) + ". "
            "Il profilo eredita la catena dal diario."
        )
    chain = manifest.chain
    with st.form("chain"):
        values: dict[str, object] = {}
        cols = st.columns(2)
        for i, (name, label) in enumerate(CHAIN_LABELS.items()):
            current = getattr(chain, name)
            with cols[i % 2]:
                if name in NUMERIC:
                    values[name] = st.number_input(
                        label.capitalize(),
                        value=None if current is None else float(current),
                        min_value=0.0,
                        step=1.0,
                        key=f"chain_{manifest.id}_{name}",
                    )
                else:
                    values[name] = st.text_input(
                        label.capitalize(), value=current or "", key=f"chain_{manifest.id}_{name}"
                    )
        st.markdown("**File per il laboratorio**")
        f1, f2, f3 = st.columns(3)
        ff = chain.file_format
        bits = f1.selectbox(
            "Bit", [16, 8], index=[16, 8].index(ff.bits), key=f"chain_{manifest.id}_bits"
        )
        ppi = f2.number_input(
            "ppi", value=ff.ppi, min_value=1, max_value=2880, key=f"chain_{manifest.id}_ppi"
        )
        mode = f3.selectbox(
            "Modo",
            ["gray", "rgb"],
            index=["gray", "rgb"].index(ff.mode),
            key=f"chain_{manifest.id}_mode",
        )
        values["file_format"] = {"bits": bits, "ppi": int(ppi), "mode": mode}
        st.caption(
            "Se cambi la catena dopo la curva, 'promote' confronta la catena del profilo con "
            "quella del diario e si ferma se non coincidono."
        )
        if st.form_submit_button("Salva la catena"):
            folder = state.require_experiment()
            if attempt(lambda: update_chain(folder, values)) is not None:
                st.success("Catena salvata nel manifest.")
                st.rerun()


def _steps(manifest: ExperimentManifest) -> None:
    st.subheader("Passi")
    if manifest.basetime_s is not None:
        st.caption(f"Tempo base registrato: {manifest.basetime_s:g} s.")
    statuses: list[StepStatus] = list(get_args(StepStatus))
    with st.form("steps"):
        edits: dict[str, tuple[StepStatus, date | None, str]] = {}
        for step in manifest.steps:
            c1, c2, c3, c4 = st.columns([3, 1.3, 1.3, 3])
            c1.markdown(f"**{step.number}** · {step.title_it}  \n*{ACTOR_LABELS[step.actor]}*")
            status = c2.selectbox(
                "Stato",
                statuses,
                index=statuses.index(step.status),
                format_func=STATUS_LABELS.__getitem__,
                key=f"step_status_{manifest.id}_{step.number}",
                label_visibility="collapsed",
            )
            day = c3.date_input(
                "Data",
                value=step.done_on,
                key=f"step_day_{manifest.id}_{step.number}",
                label_visibility="collapsed",
                format="DD/MM/YYYY",
            )
            notes = c4.text_input(
                "Note",
                value=step.notes,
                key=f"step_notes_{manifest.id}_{step.number}",
                label_visibility="collapsed",
            )
            edits[step.number] = (status, day if isinstance(day, date) else None, notes)
        if st.form_submit_button("Salva i passi"):
            _save_steps(manifest, edits)


def _save_steps(
    manifest: ExperimentManifest, edits: dict[str, tuple[StepStatus, date | None, str]]
) -> None:
    folder = state.require_experiment()
    for step in manifest.steps:
        status, day, notes = edits[step.number]
        if (status, day, notes) == (step.status, step.done_on, step.notes):
            continue
        save = partial(set_step, folder, step.number, status=status, day=day, notes=notes)
        saved = attempt(save)
        if saved is None:
            return
    st.success("Passi salvati.")
    st.rerun()


def _notes(manifest: ExperimentManifest) -> None:
    st.subheader("Note")
    for note in manifest.notes:
        st.markdown(f"- {note}")
    with st.form("note", clear_on_submit=True):
        text = st.text_area("Nuova nota", key="note_text")
        if st.form_submit_button("Aggiungi la nota"):
            folder = state.require_experiment()
            if attempt(lambda: add_note(folder, text)) is not None:
                st.rerun()


def _files(manifest: ExperimentManifest) -> None:
    st.subheader("File")
    if not manifest.files:
        st.caption("Ancora nessun file: il foglio si genera nella pagina Foglio.")
        return
    st.dataframe(
        [
            {
                "file": f.path,
                "ruolo": f.role,
                "passo": f.step or "",
                "sha256": f.sha256[:12],
                "aggiunto": f.added.strftime("%d/%m/%Y %H:%M"),
            }
            for f in manifest.files
        ],
        hide_index=True,
    )
    st.caption("Le scansioni e le foto sono copie: l'hash prova che non sono cambiate.")


def render() -> None:
    st.title("Esperimenti")
    st.caption("Il diario della calibrazione: catena, passi con il laboratorio, note, file.")
    _create()
    folder = state.current()
    if folder is None:
        return
    manifest = attempt(lambda: load_manifest(folder))
    if manifest is None:
        return
    st.header(f"{manifest.id} · {PROCESS_LABELS[manifest.process]}")
    st.caption(f"Creato il {manifest.created:%d/%m/%Y} con Print Lab {manifest.tool_version}.")
    _chain(manifest)
    _steps(manifest)
    _notes(manifest)
    _files(manifest)
