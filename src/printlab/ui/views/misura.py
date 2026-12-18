"""Misura: from the lab scan to the readings of every step (steps 5-6, or 9a-9b), with the
control overlay; manual marker centres by clicks when the markers cannot be read (MATH §3.1
point 5, §14)."""

import zlib
from pathlib import Path
from typing import Final

import numpy as np
import streamlit as st

from printlab.config import data_root
from printlab.core.units import click_error_mm, display_to_full
from printlab.experiment import (
    MEASUREMENTS_FILE,
    OVERLAY_FILE,
    folder_name,
    measure_scan,
    sheet_versions,
)
from printlab.io.images import scan_ppi
from printlab.measure.sample import RectMM
from printlab.model.common import MeasurementSpace
from printlab.model.measurement import SheetMeasurements
from printlab.preview import crop8, mark_points
from printlab.ui import state
from printlab.ui.clicker import clicker
from printlab.ui.widgets import attempt, files_in, pick_file, preview, scan_data, warnings

CORNER_NAMES: Final = (
    "in alto a sinistra",
    "in alto a destra",
    "in basso a destra",
    "in basso a sinistra",
)
CLICK_SIDE: Final = 1200
"""Long side of the clickable view: a click is then within about 2-3 scan pixels (MATH §14.4)."""
CROP_HALF: Final = 40
"""Half side of the full-resolution crops used to refine each point."""
SPACES: Final[tuple[MeasurementSpace | None, ...]] = (None, "red", "luma", "lstar", "density")
SPACE_LABELS: Final = {
    None: "default del processo",
    "red": "red (canale rosso)",
    "luma": "luma (luminanza)",
    "lstar": "lstar (L*, provvisorio)",
    "density": "density (provvisorio)",
}


def corners_key(scan: Path) -> str:
    """Session key of the manual points of one scan (pixels of the scan, MATH §14.3)."""
    return f"corners::{scan.resolve()}"


def _options() -> dict[str, object]:
    with st.expander("Opzioni di misura"):
        c1, c2 = st.columns(2)
        space = c1.selectbox(
            "Spazio di misura", SPACES, format_func=SPACE_LABELS.__getitem__, key="m_space"
        )
        dpi = c2.number_input(
            "dpi, se il file non li dichiara", value=None, min_value=50.0, step=50.0, key="m_dpi"
        )
        provisional = st.checkbox(
            "Permetti lstar e density con la decodifica sRGB provvisoria (R-04)", key="m_prov"
        )
        camera = st.checkbox(
            "Il laboratorio digitalizza con una fotocamera da riproduzione (--camera-scan)",
            key="m_camera",
        )
        paper = None
        if st.checkbox("Indica il margine di carta coperto (REF_PAPER)", key="m_paper_on"):
            p = st.columns(4)
            vals = [
                p[i].number_input(label, value=0.0, step=1.0, key=f"m_paper_{i}")
                for i, label in enumerate(("x (mm)", "y (mm)", "larghezza", "altezza"))
            ]
            if vals[2] > 0 and vals[3] > 0:
                paper = RectMM(*vals)
            else:
                st.warning("Larghezza e altezza del margine devono essere positive.")
    return {
        "space": space,
        "dpi": dpi,
        "allow_provisional": provisional,
        "camera_scan": camera,
        "paper": paper,
    }


def _summary(meas: SheetMeasurements, overlay: Path) -> None:
    d = meas.detection
    rep = "n/d (4 punti)" if d.reprojection_mm is None else f"{d.reprojection_mm:.2f} mm"
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Rilevamento", "marker" if d.method == "aruco" else "punti manuali")
    c2.metric("Riproiezione", rep)
    c3.metric("Scala", f"{d.scale_ratio:.3f}")
    c4.metric("Stampa", "specchiata" if d.flipped else "dritta")
    st.caption(
        f"Spazio {meas.space}, {len(meas.wedge('A'))} + {len(meas.wedge('B'))} gradini, "
        f"{len(meas.readings)} zone; scansione {meas.scan.dpi:g} dpi, {meas.scan.bits} bit."
    )
    warnings(meas.warnings)
    if overlay.is_file():
        st.image(
            str(overlay),
            caption="Overlay di controllo: ogni zona deve stare dentro il suo gradino "
            "(livelli allargati per vederle, MATH §14.2).",
        )


def _set_point(key: str, index: int, xy: tuple[float, float]) -> None:
    pts: list[list[float]] = st.session_state.setdefault(key, [])
    if index < len(pts):
        pts[index] = [xy[0], xy[1]]
    elif len(pts) < 4:
        pts.append([xy[0], xy[1]])
    st.session_state["corners_rev"] = st.session_state.get("corners_rev", 0) + 1


def _manual(folder: Path, scan: Path, version: str, opts: dict[str, object], force: bool) -> None:
    key = corners_key(scan)
    pts: list[list[float]] = st.session_state.setdefault(key, [])
    shown = attempt(lambda: preview(scan, scan=True, max_side=CLICK_SIDE))
    declared = attempt(lambda: scan_ppi(scan))
    if shown is None:
        return
    img, (w_full, h_full) = shown
    h_img, w_img = img.shape[:2]
    dpi = float(opts["dpi"] or (declared[0] if declared else 0) or 0)  # type: ignore[arg-type]

    st.markdown(
        "Clicca i **centri dei 4 marker** della stampa tenuta con l'etichetta in alto, "
        "nell'ordine: " + ", ".join(f"{i + 1}. {n}" for i, n in enumerate(CORNER_NAMES)) + ". "
        "Poi affina ogni punto sul ritaglio a piena risoluzione."
    )
    if len(pts) < 4:
        st.info(f"Prossimo punto: **{len(pts) + 1}, {CORNER_NAMES[len(pts)]}**.")
    marked = mark_points(img, [(p[0], p[1]) for p in pts], (w_img / w_full, h_img / h_full))
    click = clicker(marked, key="corners_full", alt="anteprima della scansione")
    if click is not None and len(pts) < 4:
        xy = display_to_full(click["x"], click["y"], (click["w"], click["h"]), (w_full, h_full))
        _set_point(key, len(pts), xy)
        st.session_state["corners_shown_w"] = click["w"]
        st.rerun()
    shown_w = float(st.session_state.get("corners_shown_w", w_img))
    if dpi > 0:
        st.caption(
            f"Un clic sull'anteprima è preciso a ±{click_error_mm(w_full, shown_w, dpi):.2f} mm; "
            f"sul ritaglio a ±{click_error_mm(1, 1, dpi):.2f} mm (MATH §14.4)."
        )
    b1, b2 = st.columns(2)
    if b1.button("Annulla l'ultimo punto", disabled=not pts, key="corners_undo"):
        pts.pop()
        st.session_state["corners_rev"] = st.session_state.get("corners_rev", 0) + 1
        st.rerun()
    if b2.button("Ricomincia", disabled=not pts, key="corners_reset"):
        pts.clear()
        st.session_state["corners_rev"] = st.session_state.get("corners_rev", 0) + 1
        st.rerun()

    data = attempt(lambda: scan_data(scan)) if pts else None
    if pts and data is not None:
        st.markdown("**Affina i punti** (clic sul centro del marker nel ritaglio)")
        cols = st.columns(4)
        for i, p in enumerate(pts):
            crop, origin = crop8(data, (p[0], p[1]), CROP_HALF)
            local = [(p[0] - origin[0], p[1] - origin[1])]
            with cols[i]:
                st.caption(f"{i + 1}. {CORNER_NAMES[i]}")
                c = clicker(mark_points(crop, local, (1.0, 1.0)), key=f"corner_crop_{i}", width=240)
            if c is not None:
                ch, cw = crop.shape[:2]
                xy = display_to_full(c["x"], c["y"], (c["w"], c["h"]), (cw, ch), origin)
                _set_point(key, i, xy)
                st.rerun()

    # the fields are rebuilt when the points change or another scan is chosen
    rev = f"{zlib.crc32(key.encode()):08x}_{st.session_state.get('corners_rev', 0)}"
    with st.form("corners_form"):
        st.markdown("**Coordinate in pixel della scansione** (si possono anche scrivere a mano)")
        values: list[float] = []
        for i, name in enumerate(CORNER_NAMES):
            cx, cy = st.columns(2)
            x0, y0 = pts[i] if i < len(pts) else (0.0, 0.0)
            values.append(
                cx.number_input(f"{i + 1}. x, {name}", value=float(x0), key=f"cx{i}_{rev}")
            )
            values.append(
                cy.number_input(f"{i + 1}. y, {name}", value=float(y0), key=f"cy{i}_{rev}")
            )
        flipped = st.checkbox(
            "La stampa è specchiata (la R di controllo si legge al contrario)", key="corners_flip"
        )
        if (folder / folder_name("measure", version) / MEASUREMENTS_FILE).is_file() and not force:
            st.caption(
                f"Il foglio {version} è già misurato: per sostituire la misura spunta «Rifai la "
                "misura» qui sopra."
            )
        if st.form_submit_button("Misura con questi angoli"):
            corners = np.array(values, dtype=np.float64).reshape(4, 2)
            out = attempt(
                lambda: measure_scan(
                    folder,
                    scan,
                    version=version,
                    corners=corners,
                    flipped=flipped,
                    force=force,
                    **opts,  # type: ignore[arg-type]
                )
            )
            if out is not None:
                st.session_state[key] = corners.tolist()
                st.success("Misura fatta con gli angoli manuali: controlla l'overlay.")


def render() -> None:
    st.title("Misura")
    st.caption(
        "Passi 5-6 (o 9a-9b): la scansione del laboratorio diventa la misura di ogni gradino. "
        "La scansione non viene mai modificata: nell'esperimento va una copia."
    )
    folder = state.require_experiment()
    versions = sheet_versions(folder)
    if not versions:
        st.info("Genera prima il foglio (pagina Foglio).")
        return
    version = st.selectbox(
        "Foglio stampato nella scansione",
        versions[::-1],
        key="m_version",
        help="v0 al passo 5; v1, v2... per la scansione di verifica (passo 9a).",
    )
    candidates = files_in(
        [folder / folder_name("scan", v) for v in versions] + [data_root()],
        (".tif", ".tiff"),
    )
    scan = pick_file("Scansione TIFF del laboratorio", candidates, key="m_scan")
    opts = _options()
    meas_path = folder / folder_name("measure", version) / MEASUREMENTS_FILE
    force = (
        st.checkbox(f"Rifai la misura del foglio {version}", key="m_force")
        if meas_path.is_file()
        else False
    )
    if st.button("Misura", type="primary", disabled=scan is None, key="m_run") and scan:
        out = attempt(
            lambda: measure_scan(folder, scan, version=version, force=force, **opts)  # type: ignore[arg-type]
        )
        if out is None:
            st.session_state["m_manual"] = True  # the toggle below, not drawn yet in this run
        else:
            st.success(f"Misure salvate in {out.measurements_path}")
    if meas_path.is_file():
        st.subheader(f"Misura del foglio {version}")
        meas = attempt(lambda: SheetMeasurements.from_json(meas_path.read_bytes()))
        if meas is not None:
            _summary(meas, meas_path.parent / OVERLAY_FILE)
    if scan is not None and st.toggle("Angoli manuali, se i marker non si leggono", key="m_manual"):
        _manual(folder, scan, version, opts, force)
