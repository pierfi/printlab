"""Command line interface (Typer). Messages for the user are in Italian."""

from typing import Annotated

import typer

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
