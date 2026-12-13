"""Command line interface (Typer). Messages for the user are in Italian."""

import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from printlab.config import experiments_root
from printlab.model.common import Process
from printlab.model.experiment import EXPERIMENT_ID_PATTERN, ExperimentManifest
from printlab.version import __version__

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
