"""Command line interface (Typer). Messages for the user are in Italian."""

import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from printlab.config import experiments_root
from printlab.experiment import (
    ExperimentError,
    corrected_sheet_version,
    fit_profile,
    generate_labcard,
    generate_sheet,
    load_manifest,
    measure_scan,
    measured_sheet,
)
from printlab.model.common import Process
from printlab.model.experiment import EXPERIMENT_ID_PATTERN, ExperimentManifest
from printlab.version import __version__

if TYPE_CHECKING:
    from printlab.core.target import TargetSpec

app = typer.Typer(
    name="printlab",
    help=(
        "Print Lab: calibrazione di negativi digitali per stampa a contatto "
        "(cianotipia, poi platino-palladio). Tutto offline."
    ),
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"printlab {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Mostra la versione ed esce.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Print Lab: dal positivo al negativo digitale calibrato."""


@app.command()
def info() -> None:
    """Mostra le convenzioni principali e dove trovare la documentazione."""
    typer.echo(
        "Convenzioni (MATH §1):\n"
        "  p = positivo, 0 = nero/blu pieno, 1 = bianco carta\n"
        "  la curva si applica al positivo, prima dell'inversione\n"
        "  pipeline: p -> c(p) -> 1 - p' -> specchio -> file a 16 bit\n"
        "Documentazione: docs/PLAN.md, docs/MATH.md, docs/conventions.md"
    )


class ProcessChoice(StrEnum):
    cyanotype = "cyanotype"
    ptpd = "ptpd"


_PROCESS_MAP = {
    ProcessChoice.cyanotype: Process.CYANOTYPE_CLASSIC,
    ProcessChoice.ptpd: Process.PLATINUM_PALLADIUM,
}


@app.command()
def init(
    experiment_id: Annotated[str, typer.Argument(help="Nome dell'esperimento, es. CAL-01.")],
    process: Annotated[
        ProcessChoice, typer.Option(help="Processo di stampa.")
    ] = ProcessChoice.cyanotype,
    root: Annotated[
        Path | None,
        typer.Option(
            help="Cartella degli esperimenti (default: $PRINTLAB_EXPERIMENTS o "
            "~/printlab-data/experiments)."
        ),
    ] = None,
) -> None:
    """Passo 1: crea la cartella dell'esperimento e un manifest.json da compilare con la catena."""
    if not re.fullmatch(EXPERIMENT_ID_PATTERN, experiment_id):
        typer.echo(
            f"Nome non valido: '{experiment_id}'. Usa lettere, cifre, '-' o '_' (es. CAL-01).",
            err=True,
        )
        raise typer.Exit(code=2)
    folder = experiments_root(root) / experiment_id
    if folder.exists():
        typer.echo(
            f"La cartella {folder} esiste già: non la sovrascrivo. Scegli un altro nome.",
            err=True,
        )
        raise typer.Exit(code=1)
    manifest = ExperimentManifest(
        id=experiment_id,
        created=datetime.now().astimezone().replace(microsecond=0),
        tool_version=__version__,
        process=_PROCESS_MAP[process],
    )
    folder.mkdir(parents=True)
    path = folder / "manifest.json"
    path.write_text(manifest.to_json(), encoding="utf-8")
    missing = ", ".join(manifest.chain.missing_fields())
    typer.echo(f"Creato {path}")
    typer.echo(f"Da compilare nella sezione 'chain' (passo 1): {missing}.")


@app.command(hidden=True)
def schema(
    out: Annotated[Path, typer.Option(help="Cartella di destinazione.")] = Path("docs/schema"),
) -> None:
    """Esporta gli schemi JSON dei modelli dati (uso di sviluppo)."""
    from printlab.model.schema import export_schemas

    for path in export_schemas(out):
        typer.echo(f"Scritto {path}")


class BitsChoice(StrEnum):
    b16 = "16"
    b8 = "8"


class ModeChoice(StrEnum):
    gray = "gray"
    rgb = "rgb"


class CardChoice(StrEnum):
    print = "print"
    scan = "scan"


def _experiment(experiment_id: str, root: Path | None) -> Path:
    folder = experiments_root(root) / experiment_id
    if not folder.is_dir():
        typer.echo(f"Esperimento non trovato: {folder}. Crealo con 'printlab init'.", err=True)
        raise typer.Exit(code=1)
    return folder


RootOption = Annotated[
    Path | None, typer.Option(help="Cartella degli esperimenti (come per 'init').")
]


def _weights(text: str | None) -> tuple[float, float, float] | None:
    if text is None:
        return None
    r, g, b = _numbers(text, 3, "--weights")
    return (r, g, b)


def _max_pixels(value: int | None) -> int:
    from printlab.config import max_input_pixels

    try:
        return max_input_pixels(value)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc


WeightsOption = Annotated[
    str | None,
    typer.Option(
        help="Pesi del mixer monocromatico 'r,g,b' sui canali lineari (default: luminanza). "
        "Es. '1,0,0' come un filtro rosso."
    ),
]
MaxPixelsOption = Annotated[
    int | None,
    typer.Option(help="Pixel massimi della foto (default: $PRINTLAB_MAX_PIXELS o 250 milioni)."),
]


@app.command()
def sheet(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    photo: Annotated[
        Path | None,
        typer.Option(help="Foto di prova da inserire nel foglio (v1: default la stessa del v0)."),
    ] = None,
    profile: Annotated[
        str | None,
        typer.Option(
            help="Passo 7a: id (es. cal-01-v0) o percorso del profilo. Genera il foglio corretto "
            "(v1 con il profilo v0, v2 con il v1...) con scala e foto corrette."
        ),
    ] = None,
    ppi: Annotated[
        int | None, typer.Option(help="Risoluzione del file (default: dal manifest, 360).")
    ] = None,
    bits: Annotated[
        BitsChoice | None, typer.Option(help="Bit del file (default: dal manifest, 16).")
    ] = None,
    mode: Annotated[
        ModeChoice | None, typer.Option(help="gray o rgb (default: dal manifest, gray).")
    ] = None,
    page: Annotated[str | None, typer.Option(help="Formato della pagina (default a4).")] = None,
    steps: Annotated[
        int | None, typer.Option(help="Gradini per scala (11, 21, 31, 51; default 21).")
    ] = None,
    weights: WeightsOption = None,
    max_pixels: MaxPixelsOption = None,
    on: Annotated[
        datetime | None,
        typer.Option("--date", formats=["%Y-%m-%d"], help="Data stampata sul foglio (AAAA-MM-GG)."),
    ] = None,
    sheet_version: Annotated[
        str | None,
        typer.Option(
            "--sheet",
            help="Versione del foglio corretto (default: v1 con il profilo v0, v2 con il v1...).",
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Rigenera un foglio già esistente.")] = False,
    root: RootOption = None,
) -> None:
    """Passo 2a: foglio di calibrazione v0 (TIFF invertito e specchiato, layout, scheda).
    Con --profile, passo 7a: foglio corretto (v1, v2...) con la curva applicata a scala e foto."""
    from printlab.profiles import ProfileError, find_profile

    folder = _experiment(experiment_id, root)
    if sheet_version is not None and profile is None:
        typer.echo("--sheet vale solo con --profile: il foglio v0 non ha curva.", err=True)
        raise typer.Exit(code=2)
    loaded = None
    if profile is not None:
        try:
            loaded = find_profile(profile, experiments=experiments_root(root), prefer=folder)
        except ProfileError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
    try:
        out = generate_sheet(
            folder,
            version=(
                "v0"
                if loaded is None
                else sheet_version
                or corrected_sheet_version(load_manifest(folder).id, loaded.profile.id)
            ),
            photo=photo,
            profile=loaded,
            ppi=ppi,
            bits=None if bits is None else int(bits.value),  # type: ignore[arg-type]
            mode=None if mode is None else mode.value,
            page=page,
            steps=steps,
            weights=_weights(weights),
            max_pixels=_max_pixels(max_pixels),
            day=None if on is None else on.date(),
            force=force,
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    lay = out.layout_model
    typer.echo(f"Foglio: {out.tiff}")
    typer.echo(
        f"  {lay.page.width_mm:g} × {lay.page.height_mm:g} mm a {lay.page.ppi} ppi, "
        f"{lay.file.bits} bit {lay.file.mode}, sha256 {lay.tiff_sha256}"
    )
    if loaded is not None:
        typer.echo(f"  curva del profilo {loaded.profile.id} ({loaded.profile.status.value})")
    typer.echo(f"Layout: {out.layout}")
    for card in out.cards:
        typer.echo(f"Scheda: {card}")
    typer.echo(
        "Valori provvisori finché il laboratorio non risponde (R-08): ppi, bit, modo, formato."
    )


@app.command()
def negative(
    photo: Annotated[Path, typer.Argument(help="Foto (TIFF, PNG o JPEG): non viene modificata.")],
    size_cm: Annotated[
        tuple[float, float],
        typer.Option(help="Larghezza e altezza dell'immagine stampata in cm, es. 13 18."),
    ],
    profile: Annotated[
        str | None, typer.Option(help="Id (es. cal-01-v1) o percorso del profilo.")
    ] = None,
    no_curve: Annotated[
        bool, typer.Option(help="Negativo di prova senza curva (al posto di --profile).")
    ] = False,
    crop: Annotated[
        bool,
        typer.Option(
            help="Riempie il riquadro tagliando la foto (default: la foto intera dentro il "
            "riquadro)."
        ),
    ] = False,
    ppi: Annotated[int, typer.Option(help="Risoluzione del file.")] = 360,
    bits: Annotated[BitsChoice, typer.Option(help="Bit del file.")] = BitsChoice.b16,
    mode: Annotated[ModeChoice, typer.Option(help="gray o rgb.")] = ModeChoice.gray,
    weights: WeightsOption = None,
    max_pixels: MaxPixelsOption = None,
    out: Annotated[
        Path | None,
        typer.Option(
            help="Cartella di uscita (default: $PRINTLAB_NEGATIVES o ~/printlab-data/negatives)."
        ),
    ] = None,
    on: Annotated[
        datetime | None,
        typer.Option("--date", formats=["%Y-%m-%d"], help="Data stampata sull'etichetta."),
    ] = None,
    force: Annotated[bool, typer.Option(help="Rigenera un negativo già esistente.")] = False,
    root: RootOption = None,
) -> None:
    """Negativo di una foto, pronto per il laboratorio: curva, inversione, specchio, misura
    fisica, striscia di controllo ed etichetta; con il suo manifest."""
    from printlab.config import negatives_root
    from printlab.negative.make import NegativeError, make_negative
    from printlab.profiles import ProfileError, find_profile

    if (profile is None) == (not no_curve):
        typer.echo("Indica --profile oppure --no-curve (uno dei due).", err=True)
        raise typer.Exit(code=2)
    loaded = None
    if profile is not None:
        try:
            loaded = find_profile(profile, experiments=experiments_root(root))
        except ProfileError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
    try:
        res = make_negative(
            photo,
            out_dir=negatives_root(out),
            box_mm=(size_cm[0] * 10, size_cm[1] * 10),
            profile=loaded,
            fit="fill" if crop else "fit",
            ppi=ppi,
            bits=int(bits.value),  # type: ignore[arg-type]
            mode=mode.value,
            weights=_weights(weights),
            max_pixels=_max_pixels(max_pixels),
            day=None if on is None else on.date(),
            force=force,
        )
    except NegativeError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    m = res.manifest
    g = m.geometry
    typer.echo(f"Negativo: {res.tiff}")
    typer.echo(
        f"  immagine {g.image.w_mm:.1f} × {g.image.h_mm:.1f} mm "
        f"({g.image_px[0]} × {g.image_px[1]} px), pellicola {g.canvas_mm[0]:.1f} × "
        f"{g.canvas_mm[1]:.1f} mm a {g.ppi} ppi, {m.file.bits} bit {m.file.mode}"
    )
    typer.echo(f"  colore: {m.mono.profile}; {g.effective_ppi:.0f} ppi effettivi della foto")
    typer.echo(f"Manifest: {res.manifest_path}")
    for w in m.warnings:
        typer.echo(f"Attenzione: {w}")


@app.command()
def labcard(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    kind: Annotated[CardChoice, typer.Option(help="print (passo 2b) o scan (passi 5, 9a).")],
    sheet_version: Annotated[
        str, typer.Option("--sheet", help="Foglio a cui si riferisce la scheda: v0, v1...")
    ] = "v0",
    root: RootOption = None,
) -> None:
    """Scheda per il laboratorio, in Markdown e PDF."""
    folder = _experiment(experiment_id, root)
    try:
        paths = generate_labcard(folder, kind.value, sheet_version)
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    for path in paths:
        typer.echo(f"Scheda: {path}")


class SpaceChoice(StrEnum):
    red = "red"
    luma = "luma"
    lstar = "lstar"
    density = "density"


def _numbers(text: str, count: int, what: str) -> list[float]:
    try:
        values = [float(v) for v in re.split(r"[;,\s]+", text.strip()) if v]
    except ValueError:
        values = []
    if len(values) != count:
        typer.echo(f"{what}: servono {count} numeri, ricevuto '{text}'.", err=True)
        raise typer.Exit(code=2)
    return values


def parse_times(text: str) -> list[float]:
    """``--times``: with ';' the comma is the Italian decimal separator ('0,5;1;1,5'), otherwise
    it separates the values ('2,4,6' or '0.5,1,1.5'). Raises ValueError on anything else."""
    if ";" in text:
        parts = [v.strip().replace(",", ".") for v in text.split(";")]
    else:
        parts = re.split(r"[,\s]+", text.strip())
    return [float(v) for v in parts if v]


CameraScanOption = Annotated[
    bool,
    typer.Option(
        "--camera-scan",
        help="Il laboratorio digitalizza le stampe con una fotocamera da riproduzione: accetta "
        "un TIFF con EXIF di fotocamera (mai un JPEG).",
    ),
]


@app.command()
def measure(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    scan: Annotated[
        Path, typer.Argument(help="Scansione TIFF del laboratorio (non viene mai modificata).")
    ],
    dpi: Annotated[
        float | None, typer.Option(help="Risoluzione della scansione, se il file non la dichiara.")
    ] = None,
    space: Annotated[
        SpaceChoice | None,
        typer.Option(help="Spazio di misura (default: red per la cianotipia, luma per Pt/Pd)."),
    ] = None,
    provisional_space: Annotated[
        bool,
        typer.Option(help="Permette lstar e density con la decodifica sRGB provvisoria (R4)."),
    ] = False,
    paper: Annotated[
        str | None,
        typer.Option(
            help="Margine di carta coperto (REF_PAPER): 'x,y,l,h' in mm nel riferimento del "
            "foglio (origine in alto a sinistra della pellicola, valori negativi = fuori)."
        ),
    ] = None,
    corners: Annotated[
        str | None,
        typer.Option(
            help="Fallback manuale: centri dei 4 marker in pixel, 'x1,y1;x2,y2;x3,y3;x4,y4', in "
            "alto a sinistra, alto a destra, basso a destra, basso a sinistra."
        ),
    ] = None,
    flipped: Annotated[
        bool, typer.Option(help="Con --corners: la stampa è specchiata (R letta al contrario).")
    ] = False,
    sheet_version: Annotated[
        str | None,
        typer.Option(
            "--sheet",
            help="Foglio stampato nella scansione: v0 (passo 5) o v1, v2... (passo 9a). "
            "Obbligatorio quando esistono fogli corretti.",
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Rifà una misura già esistente.")] = False,
    camera_scan: CameraScanOption = False,
    root: RootOption = None,
) -> None:
    """Passo 6 (o 9b con --sheet v1): rileva il foglio nella scansione, misura le zone, scrive
    measurements.json e l'overlay di controllo."""
    import numpy as np

    from printlab.measure.sample import RectMM

    folder = _experiment(experiment_id, root)
    paper_rect = None
    if paper is not None:
        x, y, w, h = _numbers(paper, 4, "--paper")
        if w <= 0 or h <= 0:
            typer.echo("--paper: larghezza e altezza devono essere positive.", err=True)
            raise typer.Exit(code=2)
        paper_rect = RectMM(x, y, w, h)
    corner_pts = None
    if corners is not None:
        corner_pts = np.array(_numbers(corners, 8, "--corners"), dtype=np.float64).reshape(4, 2)
    elif flipped:
        typer.echo("--flipped vale solo insieme a --corners.", err=True)
        raise typer.Exit(code=2)
    try:
        out = measure_scan(
            folder,
            scan,
            version=measured_sheet(folder, sheet_version),
            dpi=dpi,
            space=None if space is None else space.value,
            allow_provisional=provisional_space,
            corners=corner_pts,
            flipped=flipped,
            paper=paper_rect,
            force=force,
            camera_scan=camera_scan,
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    m = out.measurements
    d = m.detection
    rep = "n/d" if d.reprojection_mm is None else f"{d.reprojection_mm:.2f} mm"
    typer.echo(f"Scansione: {out.scan} ({m.scan.dpi:g} dpi, {m.scan.bits} bit)")
    typer.echo(
        f"Foglio: {'marker' if d.method == 'aruco' else 'punti manuali'}, riproiezione {rep}, "
        f"scala {d.scale_ratio:.3f}{', SPECCHIATO' if d.flipped else ''}"
    )
    a, b = m.wedge("A"), m.wedge("B")
    typer.echo(f"Misure ({m.space}): {len(a)} + {len(b)} gradini, {len(m.readings)} zone in tutto")
    for kind in ("ref_dmax", "ref_ink", "ref_paper"):
        r = m.reference(kind)
        if r is not None:
            typer.echo(f"  {kind.upper()}: m = {r.m:.4f} (s = {r.s:.4f})")
    typer.echo(f"Misure: {out.measurements_path}")
    typer.echo(f"Overlay da controllare: {out.overlay}")
    for w_ in m.warnings:
        typer.echo(f"Attenzione: {w_}")


class TargetChoice(StrEnum):
    LINEAR = "linear"
    GAMMA = "gamma"
    RANGE = "range"


@app.command()
def fit(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    target: Annotated[
        TargetChoice, typer.Option(help="Obiettivo tonale g(p) (MATH §6).")
    ] = TargetChoice.LINEAR,
    gamma: Annotated[
        float, typer.Option(help="Per --target gamma: γ < 1 schiarisce i mezzitoni.")
    ] = 1.0,
    y_lo: Annotated[float, typer.Option(help="Per --target range: tono più scuro voluto.")] = 0.0,
    y_hi: Annotated[float, typer.Option(help="Per --target range: tono più chiaro voluto.")] = 1.0,
    force: Annotated[bool, typer.Option(help="Rifà la curva se esiste già.")] = False,
    root: RootOption = None,
) -> None:
    """Passo 6: dalle misure alla curva di correzione, al profilo (bozza) e al report HTML."""
    spec = _target_spec(target, gamma, y_lo, y_hi)
    folder = _experiment(experiment_id, root)
    try:
        out = fit_profile(folder, target=spec, force=force)
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    f = out.fit
    typer.echo(f"Profilo (bozza): {out.profile_path}")
    typer.echo(f"Report: {out.report_path}")
    typer.echo(
        f"Errore medio oggi {f.measured.mae:.3f}, previsto con la curva {f.predicted.mae:.3f}; "
        f"gradini distinguibili {f.measured.separable}/{f.measured.intervals}; "
        f"gamma utile {f.usable_range:.2f}."
    )
    for d in out.profile.diagnostics:
        label = {"error": "Errore", "warning": "Attenzione", "info": "Nota"}[d.severity]
        typer.echo(f"{label} [{d.code}]: {d.message_it}")


def _target_spec(target: TargetChoice, gamma: float, y_lo: float, y_hi: float) -> "TargetSpec":
    """The tonal target of ``fit`` and ``compare`` (MATH §6), or exit with the reason."""
    from printlab.core.target import TargetKind, TargetSpec

    params: dict[str, float] = {}
    if target == TargetChoice.GAMMA:
        params = {"gamma": gamma}
    elif target == TargetChoice.RANGE:
        params = {"y_lo": y_lo, "y_hi": y_hi}
    try:
        return TargetSpec(TargetKind(target.value), params)
    except ValueError as exc:
        typer.echo(f"Obiettivo non valido: {exc}", err=True)
        raise typer.Exit(code=1) from exc


def _echo_diagnostics(diagnostics: list) -> None:  # type: ignore[type-arg]
    for d in diagnostics:
        label = {"error": "Errore", "warning": "Attenzione", "info": "Nota"}[d.severity]
        typer.echo(f"{label} [{d.code}]: {d.message_it}")


OUTCOME_IT = {
    "accepted": "VERIFICA SUPERATA",
    "refine": "DA RAFFINARE",
    "recheck-exposure": "RICONTROLLA L'ESPOSIZIONE",
    "keep": "LA CURVA REGGE",
    "new-calibration": "SERVE UNA CALIBRAZIONE NUOVA",
}
NEXT_STEP_IT = {
    "accepted": "Guarda la foto di prova corretta; se ti convince: printlab promote {profile} "
    "--photo-ok",
    "refine": "printlab refine {exp} --sheet {sheet}, poi printlab sheet {exp} --profile "
    "<nuovo profilo>",
    "recheck-exposure": "Rifai il tempo base (passo 3) e controlla lampada, distanza, carta, "
    "chimica; la curva non va toccata.",
}


@app.command()
def verify(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    sheet_version: Annotated[
        str, typer.Option("--sheet", help="Foglio corretto da verificare (v1, v2...).")
    ] = "v1",
    rescan_v0: Annotated[
        Path | None,
        typer.Option(
            help="Riscansione della stampa v0 fatta insieme a quella corretta (visita 4): "
            "confronto alla pari."
        ),
    ] = None,
    dpi: Annotated[
        float | None, typer.Option(help="Risoluzione della riscansione, se non la dichiara.")
    ] = None,
    force: Annotated[bool, typer.Option(help="Rifà una verifica già esistente.")] = False,
    camera_scan: CameraScanOption = False,
    root: RootOption = None,
) -> None:
    """Passo 9b: confronta la stampa corretta con la prima e decide: accettare, raffinare o
    ricontrollare l'esposizione."""
    from printlab.verification import verify_experiment

    folder = _experiment(experiment_id, root)
    try:
        out = verify_experiment(
            folder,
            version=sheet_version,
            rescan_v0=rescan_v0,
            dpi=dpi,
            force=force,
            camera_scan=camera_scan,
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    r = out.result
    typer.echo(f"Esito: {OUTCOME_IT[r.outcome]} ({r.outcome})")
    for c in r.criteria:
        typer.echo(f"  [{'ok' if c.ok else 'no'}] {c.message_it}")
    _echo_diagnostics(r.diagnostics)
    typer.echo(f"Report: {out.report_path}")
    typer.echo(
        "Prossimo passo: "
        + NEXT_STEP_IT[r.outcome].format(
            profile=r.profile_id, exp=experiment_id, sheet=sheet_version
        )
    )


@app.command()
def refine(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    sheet_version: Annotated[
        str, typer.Option("--sheet", help="Foglio corretto misurato (v1, v2...).")
    ] = "v1",
    force: Annotated[
        bool,
        typer.Option(help="Raffina anche se l'errore è già nel rumore, o rifà il profilo."),
    ] = False,
    root: RootOption = None,
) -> None:
    """Passo 9b: correzione composta (MATH §8) dalla misura di un foglio corretto."""
    from printlab.verification import refine_profile

    folder = _experiment(experiment_id, root)
    try:
        out = refine_profile(folder, version=sheet_version, force=force)
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    f = out.fit
    typer.echo(f"Profilo raffinato (bozza): {out.profile_path}")
    typer.echo(
        f"  {out.profile.id} = {out.parent.profile.id} composto con la nuova correzione; errore "
        f"della stampa corretta {f.measured.mae:.3f} (medio), {f.measured.emax:.3f} (massimo)"
    )
    typer.echo(f"Report: {out.report_path}")
    typer.echo(f"Prossimo passo: printlab sheet {experiment_id} --profile {out.profile.id}")


class StatusChoice(StrEnum):
    candidate = "candidate"
    accepted = "accepted"
    retired = "retired"


@app.command()
def promote(
    profile: Annotated[str, typer.Argument(help="Id (es. cal-01-v0) o percorso del profilo.")],
    to: Annotated[StatusChoice, typer.Option(help="Stato da raggiungere.")] = StatusChoice.accepted,
    photo_ok: Annotated[
        bool,
        typer.Option(
            help="Hai guardato la foto di prova corretta: luci e ombre hanno dettaglio dove la "
            "foto non corretta lo perdeva."
        ),
    ] = False,
    root: RootOption = None,
) -> None:
    """Passo 9b: cambia lo stato del profilo. 'accepted' vuole una verifica superata, il tuo
    giudizio sulla foto (--photo-ok) e il diario completo."""
    from printlab.model.profile import ProfileStatus
    from printlab.verification import promote_profile

    try:
        out = promote_profile(
            profile,
            experiments=experiments_root(root),
            status=ProfileStatus(to.value),
            photo_ok=photo_ok,
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"{profile}: {out.previous.value} → {out.status.value} ({out.profile_path})")
    if out.evidence is not None:
        typer.echo(f"  verifica: {out.evidence}")


class ExportChoice(StrEnum):
    acv = "acv"
    cube = "cube"
    gimp = "gimp"
    csv = "csv"
    all = "all"


@app.command()
def export(
    profile: Annotated[str, typer.Argument(help="Id (es. cal-01-v1) o percorso del profilo.")],
    format_: Annotated[
        list[ExportChoice] | None,
        typer.Option("--format", help="acv, cube, gimp, csv o all (default). Si può ripetere."),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option(
            help="Cartella di uscita (default: $PRINTLAB_EXPORTS o ~/printlab-data/exports)."
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Rifà un'esportazione già esistente.")] = False,
    root: RootOption = None,
) -> None:
    """La curva del profilo per altri programmi: Photoshop (.acv), GIMP, LUT .cube, CSV. Sempre
    la curva sul positivo, da applicare prima di invertire."""
    from printlab.config import exports_root
    from printlab.export.run import GROUPS, ExportError, export_profile
    from printlab.profiles import ProfileError, find_profile

    chosen = [c.value for c in (format_ or [ExportChoice.all])]
    groups = list(GROUPS) if "all" in chosen else [g for g in GROUPS if g in chosen]
    formats = tuple(f for g in groups for f in GROUPS[g])
    try:
        loaded = find_profile(profile, experiments=experiments_root(root))
        res = export_profile(loaded, out_dir=exports_root(out), formats=formats, force=force)
    except (ProfileError, ExportError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Esportazione: {res.folder}")
    for f in res.manifest.files:
        if f.error is None:
            detail = ""
        elif f.error_unit == "levels-8bit":
            detail = f" (distanza dalla curva {f.error:.2f} livelli su 255, {f.points} punti)"
        else:
            detail = f" (distanza dalla curva {f.error:.0f} codici a 16 bit)"
        if f.print_error is not None:
            detail = f"{detail[:-1]}; sulla stampa al massimo {f.print_error:.3f} di tono)"
        typer.echo(f"  {f.name}{detail}")
    typer.echo("Applica la curva al positivo, poi inverti e rifletti: istruzioni in LEGGIMI.txt.")
    for w in res.manifest.warnings:
        typer.echo(f"Attenzione: {w}")


@app.command()
def proof(
    photo: Annotated[Path, typer.Argument(help="Foto da vedere stampata (TIFF, PNG, JPEG).")],
    profile: Annotated[str, typer.Option(help="Id (es. cal-01-v1) o percorso del profilo.")],
    sheet: Annotated[
        str | None,
        typer.Option(help="Foglio misurato da cui prendere i colori (default: l'ultimo)."),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option(
            help="Cartella di uscita (default: $PRINTLAB_PROOFS o ~/printlab-data/anteprime)."
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Rifà un'anteprima già esistente.")] = False,
    root: RootOption = None,
) -> None:
    """Anteprima simulata: la foto stampata senza e con la curva, nei colori misurati sulla
    stampa di calibrazione (serve la scansione RGB). Non è una prova colore."""
    from printlab.config import proofs_root
    from printlab.io.images import ImageReadError
    from printlab.profiles import ProfileError, find_profile
    from printlab.proof.run import run_proof
    from printlab.proof.softproof import LABEL_IT

    try:
        loaded = find_profile(profile, experiments=experiments_root(root))
        res = run_proof(photo, loaded, proofs_root(out), sheet=sheet, force=force)
    except (ProfileError, ExperimentError, ImageReadError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    lab = res.table.lab
    typer.echo(f"Anteprima: {res.image}")
    typer.echo(
        f"  colori misurati in {res.sheet}: carta L* {lab[-1, 0]:.0f}, massimo blu L* "
        f"{lab[0, 0]:.0f} ({len(lab)} gradini); colore della scansione: {res.color_source}"
    )
    typer.echo(LABEL_IT)
    for w in res.warnings:
        typer.echo(f"Attenzione: {w}")


@app.command()
def compare(
    sheets: Annotated[
        list[str],
        typer.Argument(
            help="Da 2 a 6 misure: CAL-01 (l'ultimo foglio misurato), CAL-01:v1, oppure il "
            "percorso di un measurements.json."
        ),
    ],
    target: Annotated[
        TargetChoice, typer.Option(help="Obiettivo tonale g(p) (MATH §6).")
    ] = TargetChoice.LINEAR,
    gamma: Annotated[
        float, typer.Option(help="Per --target gamma: γ < 1 schiarisce i mezzitoni.")
    ] = 1.0,
    y_lo: Annotated[float, typer.Option(help="Per --target range: tono più scuro voluto.")] = 0.0,
    y_hi: Annotated[float, typer.Option(help="Per --target range: tono più chiaro voluto.")] = 1.0,
    out: Annotated[
        Path | None,
        typer.Option(
            help="File HTML da scrivere (default: confronto.html nella cartella corrente)."
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Sovrascrive il file se esiste.")] = False,
    root: RootOption = None,
) -> None:
    """Per i curiosi: più misure negli stessi grafici (fogli, esposizioni, carte). Non cambia
    niente negli esperimenti."""
    from printlab.compare import compare as run_compare
    from printlab.report.html import render_compare

    spec = _target_spec(target, gamma, y_lo, y_hi)
    path = out or Path("confronto.html")
    if path.exists() and not force:
        typer.echo(f"{path} esiste già: usa --force per sovrascriverlo.", err=True)
        raise typer.Exit(code=1)
    try:
        res = run_compare(sheets, experiments_root(root), spec)
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_compare(res), encoding="utf-8")
    typer.echo(f"Confronto: {path}")
    for s in res.sheets:
        m = s.fit.measured
        typer.echo(
            f"  {s.label}: errore medio {m.mae:.3f}, massimo {m.emax:.3f}, gradini "
            f"distinguibili {m.separable}/{m.intervals}"
        )


@app.command("check-paper")
def check_paper_cmd(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    scan: Annotated[
        Path, typer.Argument(help="Scansione della pellicola corretta stampata sulla carta nuova.")
    ],
    paper: Annotated[str, typer.Option(help="Nome della carta nuova, es. 'Fabriano Artistico'.")],
    sheet_version: Annotated[
        str, typer.Option("--sheet", help="Foglio corretto stampato sulla carta nuova.")
    ] = "v1",
    exposure_s: Annotated[
        float | None,
        typer.Option(
            "--exposure-s", min=0.1, help="Tempo base trovato con la carta nuova, in secondi."
        ),
    ] = None,
    dpi: Annotated[
        float | None, typer.Option(help="Risoluzione della scansione, se non la dichiara.")
    ] = None,
    force: Annotated[bool, typer.Option(help="Rifà una prova già esistente.")] = False,
    camera_scan: CameraScanOption = False,
    root: RootOption = None,
) -> None:
    """E se cambio carta? La curva regge se la scala corretta, stampata sulla carta nuova, sale
    ancora regolare; altrimenti serve una calibrazione nuova."""
    from printlab.verification import check_paper_experiment

    folder = _experiment(experiment_id, root)
    try:
        out = check_paper_experiment(
            folder,
            scan,
            paper=paper,
            sheet=sheet_version,
            exposure_s=exposure_s,
            dpi=dpi,
            force=force,
            camera_scan=camera_scan,
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    r = out.result
    typer.echo(f"Esito: {OUTCOME_IT[r.outcome]} ({r.outcome})")
    for c in r.criteria:
        typer.echo(f"  [{'ok' if c.ok else 'no'}] {c.message_it}")
    _echo_diagnostics(r.diagnostics)
    if out.derived is not None:
        typer.echo(f"Profilo per la carta nuova (bozza): {out.derived}")
    typer.echo(f"Report: {out.report_path}")


@app.command("sample-photo")
def sample_photo_cmd(
    out: Annotated[Path, typer.Argument(help="File TIFF da scrivere (RGB, 16 bit).")],
    width: Annotated[int, typer.Option(help="Larghezza in pixel.")] = 1600,
    height: Annotated[int, typer.Option(help="Altezza in pixel.")] = 2000,
    ppi: Annotated[int, typer.Option(help="Risoluzione dichiarata nel file.")] = 300,
    force: Annotated[bool, typer.Option(help="Sovrascrive un file esistente.")] = False,
) -> None:
    """Foto di prova sintetica (cielo, sole, alberi in ombra, erba, un narciso): per prove,
    demo e documentazione, al posto di una foto reale."""
    from printlab.core.units import to_uint16
    from printlab.io.images import write_tiff
    from printlab.sim.photo import sample_photo

    if out.exists() and not force:
        typer.echo(f"{out} esiste già: usa --force per sovrascriverlo.", err=True)
        raise typer.Exit(code=1)
    try:
        img = sample_photo(width, height)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    write_tiff(out, to_uint16(img), ppi, software=f"Print Lab {__version__}")
    typer.echo(f"Scritto {out}: {width} × {height} px, RGB 16 bit, {ppi} ppi")


class UnitChoice(StrEnum):
    min = "min"
    s = "s"


class PaperChoice(StrEnum):
    first = "first"
    last = "last"


class DirectionChoice(StrEnum):
    horizontal = "horizontal"
    vertical = "vertical"


class EdgeChoice(StrEnum):
    start = "start"
    end = "end"


@app.command()
def basetime(
    experiment_id: Annotated[str, typer.Argument(help="Esperimento, es. CAL-01.")],
    photo: Annotated[
        Path,
        typer.Argument(help="Foto (JPEG, PNG o TIFF) delle strisce asciutte: non si modifica."),
    ],
    times: Annotated[
        str,
        typer.Option(
            help="Tempi delle strisce esposte nell'ordine delle bande, senza la carta, es. "
            "'2,4,6,8,10,12'. Con i decimali separa con ';': '0,5;1;1,5' (o '0.5,1,1.5')."
        ),
    ],
    paper: Annotated[
        PaperChoice, typer.Option(help="La striscia di carta non esposta è la prima o l'ultima.")
    ],
    direction: Annotated[
        DirectionChoice,
        typer.Option(
            help="horizontal: strisce affiancate da sinistra a destra; vertical: dall'alto in "
            "basso."
        ),
    ],
    unit: Annotated[UnitChoice, typer.Option(help="Unità dei tempi.")] = UnitChoice.min,
    crop: Annotated[
        str | None,
        typer.Option(
            help="Zona delle strisce 'x,y,l,a' in pixel della foto (default: la foto intera, "
            "già ritagliata)."
        ),
    ] = None,
    paper_edge: Annotated[
        EdgeChoice | None,
        typer.Option(
            help="Margine coperto per tutto il tempo in testa (start) o in fondo (end) a tutte "
            "le strisce: dà un bianco carta locale per ogni striscia."
        ),
    ] = None,
    hours_since_wash: Annotated[
        float | None, typer.Option(help="Ore passate dal lavaggio alla foto.")
    ] = None,
    peroxide: Annotated[
        bool | None,
        typer.Option(
            "--peroxide/--no-peroxide", help="Le strisce sono passate nel bagno di perossido."
        ),
    ] = None,
    save: Annotated[
        bool, typer.Option(help="Scrive il tempo base nel manifest e chiude il passo 3.")
    ] = False,
    max_pixels: MaxPixelsOption = None,
    force: Annotated[bool, typer.Option(help="Rifà una lettura già esistente.")] = False,
    root: RootOption = None,
) -> None:
    """Passo 3 (opzionale): legge la foto del test a strisce e propone il tempo base. Misura
    relativa: il giudizio visivo sulle strisce asciutte dopo 24 h prevale."""
    from printlab.basetime import run_basetime
    from printlab.calibrate.basetime import SHOOTING_IT, format_time

    folder = _experiment(experiment_id, root)
    try:
        values = parse_times(times)
    except ValueError:
        values = []
    if len(values) < 2:
        typer.echo(f"--times: servono almeno due tempi, ricevuto '{times}'.", err=True)
        raise typer.Exit(code=2)
    factor = 60.0 if unit == UnitChoice.min else 1.0
    box = None
    if crop is not None:
        x, y, w, h = _numbers(crop, 4, "--crop")
        if any(v != int(v) for v in (x, y, w, h)):
            typer.echo("--crop: servono pixel interi.", err=True)
            raise typer.Exit(code=2)
        box = (int(x), int(y), int(w), int(h))
    if hours_since_wash is not None and hours_since_wash < 0:
        typer.echo("--hours-since-wash: le ore non possono essere negative.", err=True)
        raise typer.Exit(code=2)
    try:
        out = run_basetime(
            folder,
            photo,
            times_s=[v * factor for v in values],
            paper=paper.value,
            direction=direction.value,
            crop=box,
            paper_edge=None if paper_edge is None else paper_edge.value,
            hours_since_wash=hours_since_wash,
            peroxide=peroxide,
            save=save,
            force=force,
            max_pixels=_max_pixels(max_pixels),
        )
    except ExperimentError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    rec = out.record
    c = rec.criterion
    typer.echo(f"Foto: {out.photo} ({rec.source.format}, {rec.source.bits} bit)")
    typer.echo(
        f"Tempo base proposto: {format_time(c.t_base_s)} (primo tempo entro δ = {c.delta:.3f} "
        f"dal blu massimo, ≈ {c.delta_density_approx:.2f} D; misura relativa)."
    )
    strips = sorted((b for b in rec.bands if b.time_s is not None), key=lambda b: b.time_s or 0)
    typer.echo("  " + "  ".join(f"{format_time(b.time_s or 0)}: d={b.d:.3f}" for b in strips))
    for d in rec.diagnostics:
        label = {"error": "Errore", "warning": "Attenzione", "info": "Nota"}[d.severity]
        typer.echo(f"{label} [{d.code}]: {d.message_it}")
    if any(d.code.startswith("PHOTO_") and d.severity != "info" for d in rec.diagnostics):
        typer.echo(f"Come rifare la foto: {SHOOTING_IT}")
    typer.echo(f"Anteprima da controllare: {out.preview}")
    typer.echo(f"Report: {out.report}")
    if out.kept_s is not None:
        typer.echo(
            f"Il manifest tiene il tempo base {format_time(out.kept_s)}, che non viene da questa "
            "lettura.",
            err=True,
        )
    if out.saved:
        typer.echo(
            f"Salvato nel manifest: tempo base {format_time(c.t_base_s)}, passo 3 fatto. "
            "Ricorda: il giudizio visivo sulle strisce asciutte, dopo 24 h, prevale."
        )
    elif save:
        typer.echo(
            "Tempo base NON salvato: la foto ha errori. Rifai la foto e rilancia con --force.",
            err=True,
        )
        raise typer.Exit(code=1)
    else:
        typer.echo("Per scriverlo nel manifest: rilancia con --save --force.")
