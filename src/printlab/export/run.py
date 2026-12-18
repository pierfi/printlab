"""``printlab export``: a profile's curve as files for other programs (PLAN M7, MATH §10).

Writes into ``<out>/<profile id>/``: the chosen formats, ``LEGGIMI.txt`` and
``<profile id>.export.json``. Existing files are replaced only with ``force``.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np

from printlab.core.metrics import ACCEPT_REAL
from printlab.core.tonal import Lut, Response, fit_response
from printlab.export.acv import choose_points, natural_spline, write_acv
from printlab.export.csv import lut_csv, readings_csv
from printlab.export.cube import SIZE_1D, SIZE_3D, cube_1d, cube_3d
from printlab.export.gimp import SAMPLES, gimp_preset
from printlab.io.hashing import sha256_bytes
from printlab.model.common import Chain
from printlab.model.export import ExportedFile, ExportFormat, ExportManifest
from printlab.model.negative import ProfileRef
from printlab.model.profile import Profile, ProfileStatus
from printlab.profiles import LoadedProfile
from printlab.report.html import CHAIN_LABELS
from printlab.version import __version__

GROUPS: Final[dict[str, tuple[ExportFormat, ...]]] = {
    "acv": ("acv",),
    "cube": ("cube-1d", "cube-3d"),
    "gimp": ("gimp-3", "gimp-2.10"),
    "csv": ("csv-lut", "csv-readings"),
}


def formats_for(groups: Sequence[str]) -> tuple[ExportFormat, ...]:
    """The formats of the chosen groups (``acv``, ``cube``, ``gimp``, ``csv``, or ``all``), in
    the fixed order of :data:`GROUPS`."""
    unknown = sorted(set(groups) - {*GROUPS, "all"})
    if unknown:
        raise ExportError(f"formato sconosciuto: {', '.join(unknown)}")
    chosen = list(GROUPS) if "all" in groups else [g for g in GROUPS if g in groups]
    return tuple(f for g in chosen for f in GROUPS[g])


def file_detail(f: ExportedFile) -> str:
    """How far an exported file is from the curve, in words (MATH §10); empty if exact."""
    if f.error is None:
        detail = ""
    elif f.error_unit == "levels-8bit":
        detail = f" (distanza dalla curva {f.error:.2f} livelli su 255, {f.points} punti)"
    else:
        detail = f" (distanza dalla curva {f.error:.0f} codici a 16 bit)"
    if f.print_error is not None:
        detail = f"{detail[:-1]}; sulla stampa al massimo {f.print_error:.3f} di tono)"
    return detail.strip()


ONE_LEVEL_16: Final = 257.0
"""One level of 8 bits in 16-bit codes: above it a ``.cube`` gets a warning (MATH §10.3)."""
ACV_WARN_LEVELS: Final = 1.0
PRINT_NEGLIGIBLE: Final = 0.005
"""A printed-tone change below this is under the noise of one reading (MATH §10.5)."""


class ExportError(Exception):
    """A problem the user can fix; the message is in Italian."""


@dataclass(frozen=True)
class ExportOutputs:
    folder: Path
    manifest_path: Path
    manifest: ExportManifest


def _error_info(x: np.ndarray, e: np.ndarray, threshold: float) -> dict[str, Any]:
    """Largest error, where it is, and the share of ``p`` where it exceeds ``threshold``."""
    k = int(np.argmax(e))
    share = float(np.mean(e > threshold))
    return {"error": float(e[k]), "error_at_p": float(x[k]), "share_over_one_level": share}


def chain_response(profile: Profile) -> Response | None:
    """The response ``f`` measured on the sheet the profile comes from, as a function of the
    written value. Only for a first profile: a refined one was measured through the parent's
    curve, and its readings alone do not give ``f`` (MATH §10.5)."""
    if profile.parent is not None:
        return None
    return fit_response(*profile.fit_arrays())


def _print_error(f: Response | None, x: np.ndarray, written: np.ndarray, lut: Lut) -> float | None:
    """MATH §10.5: ``max |f(ĉ(p)) − f(c(p))|``, the printed tone the export changes."""
    if f is None:
        return None
    return float(np.max(np.abs(f(np.clip(written, 0, 1)) - f(lut(x)))))


def _lin_error(lut: Lut, nodes: int, f: Response | None) -> dict[str, Any]:
    """Error in 16-bit codes of linear interpolation between ``nodes`` values of ``c``."""
    x = np.linspace(0, 1, 65536)
    grid = np.linspace(0, 1, nodes)
    drawn = np.interp(x, grid, lut(grid))
    e = np.abs(drawn - lut(x)) * 65535
    info = _error_info(x, e, ONE_LEVEL_16)
    info["print_error"] = _print_error(f, x, drawn, lut)
    return {**info, "error_unit": "codes-16bit", "points": nodes}


def _render(
    fmt: ExportFormat, loaded: LoadedProfile, comments: list[str]
) -> tuple[bytes, dict[str, Any]]:
    """File content and the error fields of its manifest entry."""
    prof = loaded.profile
    lut = prof.correction()
    f = chain_response(prof)
    title = f"Print Lab {prof.id}"
    if fmt == "acv":
        curve = choose_points(lut)
        if not curve.monotone:
            raise ExportError(
                "la curva del profilo scende in qualche tratto: il .acv non si può scrivere "
                "senza invertire i toni. Controlla il profilo (printlab fit)."
            )
        x = np.arange(256) / 255
        drawn = natural_spline(curve.points)
        e = np.abs(drawn - 255 * lut(x))
        info = {**_error_info(x, e, ACV_WARN_LEVELS), "error_unit": "levels-8bit"}
        info["print_error"] = _print_error(f, x, drawn / 255, lut)
        return write_acv(curve.points), {**info, "points": len(curve.points)}
    if fmt in ("cube-1d", "cube-3d"):
        size = SIZE_1D if fmt == "cube-1d" else SIZE_3D
        text = (cube_1d if fmt == "cube-1d" else cube_3d)(lut, title, comments, size)
        return text.encode("ascii"), _lin_error(lut, size, f)
    if fmt in ("gimp-3", "gimp-2.10"):
        text = gimp_preset(lut, "3" if fmt == "gimp-3" else "2.10", comments)
        return text.encode("ascii"), _lin_error(lut, SAMPLES, f)
    if fmt == "csv-lut":
        return lut_csv(lut).encode("ascii"), {}
    return readings_csv(prof).encode("ascii"), {}


def _filename(profile_id: str, fmt: ExportFormat) -> str:
    return {
        "acv": f"{profile_id}.acv",
        "cube-1d": f"{profile_id}_1D.cube",
        "cube-3d": f"{profile_id}_3D.cube",
        "gimp-3": f"{profile_id}_gimp-3.txt",
        "gimp-2.10": f"{profile_id}_gimp-2.10.txt",
        "csv-lut": f"{profile_id}_curva.csv",
        "csv-readings": f"{profile_id}_letture.csv",
    }[fmt]


def _warnings(loaded: LoadedProfile, files: list[ExportedFile]) -> list[str]:
    prof = loaded.profile
    out = []
    if prof.status != ProfileStatus.ACCEPTED:
        out.append(
            f"Il profilo {prof.id} è '{prof.status.value}': non è ancora verificato con una stampa "
            "(passi 7-9 del flusso)."
        )
    for f in files:
        if f.error is None or not f.share_over_one_level:
            continue
        where = (
            f"vicino a p = {f.error_at_p:.3f}; oltre un livello sul "
            f"{100 * f.share_over_one_level:.1f} % della scala"
        )
        levels = f.error if f.error_unit == "levels-8bit" else f.error / ONE_LEVEL_16
        if f.print_error is None:
            effect = " L'effetto sulla stampa non si può stimare per un profilo raffinato."
        elif f.print_error <= PRINT_NEGLIGIBLE:
            effect = (
                f" Sulla stampa cambia il tono al massimo di {f.print_error:.3f}: trascurabile "
                "(lì la catena stampa quasi lo stesso tono per valori diversi)."
            )
        else:
            effect = (
                f" Sulla stampa cambia il tono fino a {f.print_error:.3f} (soglia di "
                f"accettazione {ACCEPT_REAL.emax:.2f})."
            )
        if f.format == "acv":
            out.append(
                f"{f.name}: con {f.points} punti Photoshop ricostruisce la curva fino a "
                f"{levels:.1f} livelli su 255 da quella del profilo ({where}).{effect} Per "
                "una curva esatta usa il preset GIMP, il .cube 1D o printlab negative."
            )
        else:
            out.append(
                f"{f.name}: fra i suoi {f.points} nodi la LUT si allontana dalla curva fino a "
                f"{levels:.1f} livelli su 255 ({where}). Succede dove la curva piega di colpo, "
                f"come con un plateau nella stampa.{effect} Per una curva esatta usa "
                f"{_ALTERNATIVE[f.format]}."
            )
    return out


def chain_lines(chain: Chain) -> list[str]:
    """The filled-in fields of the chain, labelled in Italian."""
    out = []
    for name, label in CHAIN_LABELS.items():
        value = getattr(chain, name)
        if value is not None:
            out.append(f"{label}: {value:g}" if isinstance(value, float) else f"{label}: {value}")
    return out or ["catena non compilata"]


def readme(manifest: ExportManifest) -> str:
    """``LEGGIMI.txt``: what the files contain and how to use them, in plain Italian."""
    p = manifest.profile
    lines = [
        f"Print Lab {manifest.tool_version} - curva del profilo {p.id} (stato: {p.status.value})",
        "",
        "VALE SOLO PER QUESTA CATENA",
        *chain_lines(manifest.chain),
        "Con un'altra carta, chimica, pellicola o esposizione la curva va verificata di nuovo.",
        "",
        "COSA CONTENGONO QUESTI FILE",
        "La curva di correzione c del profilo, da applicare al POSITIVO, prima di invertire.",
        "L'ordine giusto nel programma è sempre: 1) curva, 2) inverti, 3) rifletti in orizzontale.",
        "La curva vale per i valori del positivo come li calcola Print Lab: la luminanza",
        "della foto codificata con la curva sRGB. Se converti la foto in scala di grigi con",
        "un altro profilo (Gray Gamma 2.2, Dot Gain 20 %), i valori cambiano e la curva non",
        "è più quella giusta.",
        "Lavora a 16 bit: a 8 bit la curva crea gradini visibili.",
        "Il modo più sicuro resta printlab negative, che fa tutto questo da solo.",
        "",
        "FILE",
    ]
    for f in manifest.files:
        lines.append(f"- {f.name}: {_DESCRIPTIONS[f.format]}")
        if f.error is not None and f.error_unit == "levels-8bit":
            lines.append(f"  distanza massima dalla curva: {f.error:.2f} livelli su 255")
        elif f.error is not None:
            lines.append(
                f"  distanza massima dalla curva: {f.error:.0f} codici a 16 bit "
                f"({f.error / ONE_LEVEL_16:.2f} livelli su 255)"
            )
        if f.print_error is not None:
            lines.append(f"  effetto massimo sul tono stampato: {f.print_error:.3f}")
    if manifest.warnings:
        lines += ["", "AVVISI"] + [f"- {w}" for w in manifest.warnings]
    lines += ["", "COME USARLI", *_HOWTO, ""]
    return "\n".join(lines)


_ALTERNATIVE: Final[dict[str, str]] = {
    "cube-1d": "printlab negative",
    "cube-3d": "il .cube 1D, il preset GIMP o printlab negative",
    "gimp-3": "printlab negative",
    "gimp-2.10": "printlab negative",
}
_DESCRIPTIONS: Final[dict[str, str]] = {
    "acv": "curva per Photoshop (Curve, carica il predefinito). Anche GIMP 3.2, ma la disegna "
    "con un'altra interpolazione: in GIMP meglio il preset.",
    "cube-1d": "LUT 1D (Resolve, ffmpeg). darktable e ImageMagick non la leggono.",
    "cube-3d": "LUT 3D (Photoshop Color Lookup, darktable, Affinity, ImageMagick).",
    "gimp-3": "preset di Curve per GIMP 3 (Importa impostazioni da file).",
    "gimp-2.10": "preset di Curve per GIMP 2.10.",
    "csv-lut": "la curva in tabella: p, c(p), 256 righe.",
    "csv-readings": "le letture dei gradini da cui viene la curva.",
}
_HOWTO: Final = (
    "Photoshop: foto in scala di grigi o RGB, 16 bit. Livello di regolazione Curve, carica",
    "il file .acv. Poi inverti l'immagine e riflettila in orizzontale.",
    "GIMP: Colori > Curve, menu dei predefiniti > Importa impostazioni da file, scegli il",
    "file della tua versione. Poi Colori > Inverti e Immagine > Rifletti orizzontalmente.",
    "darktable: modulo LUT 3D con il file _3D.cube e spazio di applicazione sRGB.",
)


def _previous_files(manifest_path: Path) -> set[str]:
    """Names listed by an earlier export manifest in the same folder (none if unreadable)."""
    try:
        old = ExportManifest.from_json(manifest_path.read_bytes())
    except (OSError, ValueError):
        return set()
    return {f.name for f in old.files if Path(f.name).name == f.name}


def export_profile(
    loaded: LoadedProfile, *, out_dir: Path, formats: tuple[ExportFormat, ...], force: bool
) -> ExportOutputs:
    prof = loaded.profile
    folder = out_dir / prof.id
    manifest_path = folder / f"{prof.id}.export.json"
    names = [_filename(prof.id, f) for f in formats]
    targets = [folder / n for n in [*names, "LEGGIMI.txt", manifest_path.name]]
    if not force and any(t.exists() for t in targets):
        raise ExportError(f"{folder} contiene già un'esportazione: usa --force per rifarla.")
    stale = _previous_files(manifest_path) - set(names)
    comments = [
        f"Print Lab {__version__}, profilo {prof.id} ({prof.status.value})",
        *(f"Catena, {line}" for line in chain_lines(prof.chain)),
        "Curva c sul positivo: applicala PRIMA di invertire, poi rifletti in orizzontale.",
        f"Curva sha256 {prof.curve_sha256()}",
    ]
    contents: list[tuple[str, bytes]] = []
    files: list[ExportedFile] = []
    for fmt, name in zip(formats, names, strict=True):
        data, info = _render(fmt, loaded, comments)
        contents.append((name, data))
        files.append(ExportedFile(format=fmt, name=name, sha256=sha256_bytes(data), **info))
    manifest = ExportManifest(
        created=datetime.now().astimezone().replace(microsecond=0),
        tool_version=__version__,
        profile=ProfileRef(
            id=prof.id, status=prof.status, sha256=loaded.sha256, path=str(loaded.path)
        ),
        chain=prof.chain,
        curve_sha256=prof.curve_sha256(),
        files=files,
        warnings=_warnings(loaded, files),
    )
    folder.mkdir(parents=True, exist_ok=True)
    for name in sorted(stale):  # files of the export being replaced, not regenerated now
        (folder / name).unlink(missing_ok=True)
    for name, data in contents:
        (folder / name).write_bytes(data)
    (folder / "LEGGIMI.txt").write_text(readme(manifest), encoding="utf-8")
    manifest_path.write_text(manifest.to_json(), encoding="utf-8")
    return ExportOutputs(folder, manifest_path, manifest)
