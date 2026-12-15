"""Cards for the lab (PLAN §9): print and scan instructions, in Italian, Markdown and PDF.

The same structured content is rendered to both formats.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from importlib.resources import files
from pathlib import Path
from typing import Literal

from fpdf import FPDF

from printlab.model.experiment import ExperimentManifest
from printlab.model.layout import SheetLayout

CardKind = Literal["print", "scan"]


@dataclass(frozen=True)
class Section:
    heading: str
    items: list[str]
    numbered: bool = False


@dataclass(frozen=True)
class Card:
    title: str
    intro: list[str]
    sections: list[Section] = field(default_factory=list)
    created: date | None = None


def _or_todo(value: object) -> str:
    return "da indicare" if value is None else str(value)


def print_card(manifest: ExperimentManifest, layout: SheetLayout) -> Card:
    """Step 2b: how to print the sheet on film, and the open questions for the lab (R-08)."""
    chain, page, spec = manifest.chain, layout.page, layout.file
    name = spec.filename or f"{layout.sheet_id}.tif"
    mode = "scala di grigi" if spec.mode == "gray" else "RGB (R = G = B)"
    eight = spec.bits == 8
    return Card(
        title=f"Scheda di stampa · {layout.sheet_id}",
        created=layout.created,
        intro=[
            f"Laboratorio: {_or_todo(chain.lab)} · Esperimento {manifest.id} · "
            f"Print Lab {layout.tool_version}",
            f"File: {name}",
            f"SHA-256: {_or_todo(layout.tiff_sha256)}",
            f"Formato: TIFF {spec.bits} bit, {mode}, {page.ppi} ppi, "
            f"{page.width_mm:g} × {page.height_mm:g} mm, nessun profilo colore incorporato."
            + (" Valori a 8 bit con dithering ordinato." if eight else ""),
        ],
        sections=[
            Section(
                "Come stampare",
                [
                    f"Stampare al 100 %: il foglio deve misurare {page.width_mm:g} × "
                    f"{page.height_mm:g} mm. Nessun adattamento alla pagina.",
                    "Nessuna gestione del colore, né nell'applicazione né nel driver: nessun "
                    "profilo da assegnare o convertire.",
                    "NON specchiare: il file è già specchiato (MIRRORED nel nome).",
                    f"Pellicola: {_or_todo(chain.film)}. Stampante: {_or_todo(chain.printer)}.",
                    f"Nessun ricampionamento: se la risoluzione nativa non è {page.ppi} ppi, "
                    "dircelo prima di stampare.",
                    "Due copie (una di riserva).",
                    "Annotare stampante, driver e tutte le impostazioni (qualità, tipo di "
                    "supporto, densità dell'inchiostro) e salvarle come preset: le prossime "
                    "stampe devono usare esattamente le stesse.",
                ],
                numbered=True,
            ),
            Section(
                "Controlli alla consegna",
                [
                    "Il righello orizzontale e quello verticale misurano 100 mm ± 0,5 mm "
                    "sulla pellicola.",
                    "Guardando la pellicola dal lato dell'inchiostro, la R e le scritte "
                    "appaiono specchiate: è corretto.",
                    "Nessuna banda, striatura o zona con inchiostro mancante nelle scale.",
                ],
            ),
            Section(
                "Domande per il laboratorio",
                [
                    "Modello di stampante, inchiostri (pigmento o dye, set di neri), driver o RIP.",
                    "Pellicola disponibile (marca, modello, lato di stampa).",
                    "Risoluzione nativa d'ingresso (300/360/600/720 ppi)? Il driver ricampiona?",
                    "Accettate TIFF a 16 bit in scala di grigi? Altrimenti RGB o 8 bit?",
                    "Come si stampa senza gestione del colore con il vostro flusso?",
                    "Si può regolare la densità dell'inchiostro? Il nero più denso blocca "
                    "abbastanza UV a 365 nm?",
                    "Potete salvare un preset dedicato e riusarlo identico nel tempo?",
                    "Per le stampe successive accettate i file via email?",
                ],
            ),
        ],
    )


def scan_card(manifest: ExperimentManifest, layout: SheetLayout) -> Card:
    """Steps 5 and 9a: how to scan the exposed print for measurement (R-04 questions)."""
    return Card(
        title=f"Scheda di scansione · {layout.sheet_id}",
        created=layout.created,
        intro=[
            f"Laboratorio: {_or_todo(manifest.chain.lab)} · Esperimento {manifest.id} · "
            f"Print Lab {layout.tool_version}",
            "Oggetto: la stampa in cianotipia del foglio di calibrazione, asciutta da almeno "
            f"{_or_todo(manifest.chain.dry_hours)} ore. Nella verifica (passo 9a) scansionare "
            "nella stessa sessione anche la stampa v0: una scansione per stampa, con le "
            "stesse impostazioni.",
        ],
        sections=[
            Section(
                "Impostazioni",
                [
                    "Colore RGB, 16 bit per canale.",
                    "Risoluzione 600 dpi, scala 100 %.",
                    "Tutte le correzioni automatiche disattivate: esposizione e livelli "
                    "automatici, nitidezza, rimozione di polvere e graffi (ICE), ripristino "
                    "o correzione del colore, riduzione della grana, descreening.",
                    "Nessuna conversione di profilo colore.",
                    "File TIFF non compresso (oppure LZW).",
                    "Inquadrare tutto il foglio con un margine di carta non esposta intorno: "
                    "servono i quattro quadrati neri agli angoli e il bianco della carta.",
                    "Stampa ben piatta sul vetro; stesso orientamento per tutte le scansioni.",
                    "Salvare queste impostazioni come preset e riusarle ogni volta.",
                ],
                numbered=True,
            ),
            Section(
                "Domande per il laboratorio",
                [
                    "Modello di scanner e software di acquisizione.",
                    "Si possono disattivare tutte le correzioni e salvare a 16 bit per canale?",
                    "Il file salvato contiene un profilo ICC? Quale?",
                    "Potete scansionare due volte la stessa stampa (per verificare la "
                    "ripetibilità)?",
                ],
            ),
        ],
    )


def build_card(kind: CardKind, manifest: ExperimentManifest, layout: SheetLayout) -> Card:
    return print_card(manifest, layout) if kind == "print" else scan_card(manifest, layout)


def to_markdown(card: Card) -> str:
    lines = [f"# {card.title}", ""]
    if card.created:
        lines += [f"Data: {card.created.isoformat()}", ""]
    lines += [f"- {line}" for line in card.intro] + [""]
    for sec in card.sections:
        lines += [f"## {sec.heading}", ""]
        for k, item in enumerate(sec.items, 1):
            lines.append(f"{k}. {item}" if sec.numbered else f"- {item}")
        lines.append("")
    return "\n".join(lines)


def to_pdf(card: Card, path: Path) -> None:
    """A4 PDF with the bundled DejaVu font (full Unicode); creation date fixed for determinism."""
    pdf = FPDF(format="A4")
    fonts = files("printlab.assets").joinpath("fonts")
    pdf.add_font("DejaVu", "", str(fonts.joinpath("DejaVuSans.ttf")))
    pdf.add_font("DejaVu", "B", str(fonts.joinpath("DejaVuSans-Bold.ttf")))
    day = card.created or date(2000, 1, 1)
    pdf.set_creation_date(datetime.combine(day, time(12, 0)).astimezone())
    pdf.set_title(card.title)
    pdf.set_creator("Print Lab")
    pdf.set_margins(18, 18, 18)
    pdf.add_page()
    pdf.set_font("DejaVu", "B", 15)
    pdf.multi_cell(0, 8, card.title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", "", 10)
    if card.created:
        pdf.multi_cell(0, 6, f"Data: {card.created.isoformat()}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for line in card.intro:
        pdf.multi_cell(0, 5.5, f"•  {line}", align="L", new_x="LMARGIN", new_y="NEXT")
    for sec in card.sections:
        pdf.ln(4)
        pdf.set_font("DejaVu", "B", 12)
        pdf.multi_cell(0, 7, sec.heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 10)
        for k, item in enumerate(sec.items, 1):
            bullet = f"{k}." if sec.numbered else "•"
            pdf.multi_cell(0, 5.5, f"{bullet}  {item}", align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
    pdf.output(str(path))
