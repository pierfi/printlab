# Print Lab

Strumento locale per calibrare negativi digitali per stampe a contatto (cianotipia, poi platino-palladio) e preparare negativi pronti da far stampare a un laboratorio fine art.

> Stato: in sviluppo. Fatto: foglio di calibrazione e schede per il laboratorio (M2), misura dalla scansione (M3), curva di correzione, diagnosi e report (M4), negativi corretti delle foto (M5), tempo base, verifica, raffinamento e cambio carta (M6). Prossimo: esportazioni e anteprima di stampa (M7). Il README completo arriva con la v1.0 (M9).

## A cosa serve

La cianotipia non risponde in modo lineare alla luce: un negativo che a schermo ha una sfumatura regolare stampa con le ombre chiuse in un blu piatto e le luci schiacciate. La cura è una curva applicata alla foto prima di farne il negativo. Quella curva dipende da tutta la catena (stampante e pellicola del laboratorio, carta, chimica, lampada, tempi), quindi Print Lab la **misura** invece di indovinarla.

![Tre strisce simulate: l'obiettivo, una stampa sovraesposta senza correzione con un lungo tratto di blu piatto, e la stessa stampa con la curva, di nuovo regolare](docs/img/readme-strips.svg)

*Una rampa dal blu alla carta stampata con una catena sovraesposta: senza correzione il primo quarto esce tutto blu pieno; con la curva la sfumatura torna regolare. Laboratorio virtuale, colori indicativi.*

## Come funziona

Si stampa una scala di grigi nota, la si espone, la si fa scansionare; Print Lab misura come la catena ha trasformato ogni gradino e calcola la curva che compensa quella trasformazione. Il lavoro passa tra tre attori:

```mermaid
flowchart TD
    s1["1 · Tu: fissi la catena<br/>printlab init"] --> s2a["2a · Print Lab: genera il foglio<br/>printlab sheet"]
    s2a --> s2b["2b · Laboratorio: stampa su pellicola<br/>scheda: printlab labcard --kind print"]
    s2b --> s3["3 · Tu: tempo base con il test a strisce"]
    s3 --> s4["4 · Tu: esponi la scala<br/>cartoncino su REF_PAPER"]
    s4 --> s5["5 · Laboratorio: scansione di misura<br/>scheda: printlab labcard --kind scan"]
    s5 --> s6["6 · Print Lab: misura, curva, diagnosi<br/>printlab measure, printlab fit"]
    s6 -. "la diagnosi chiede di rifare la scala" .-> s4
    s6 --> s7a["7a · Print Lab: foglio corretto<br/>printlab sheet --profile"]
    s7a --> s7b["7b · Laboratorio: stampa del foglio corretto"]
    s7b --> s8["8 · Tu: esponi la verifica"]
    s8 --> s9a["9a · Laboratorio: scansione di verifica"]
    s9a --> s9b["9b · Print Lab: confronto e profilo (M6)"]
    s9b -. "raffina" .-> s7a
    classDef oggi fill:#e3eefc,stroke:#257de0,stroke-width:2px,color:#191919
    classDef dopo stroke-dasharray:5 4,color:#666666
    class s1,s2a,s6,s7a oggi
    class s9b dopo
```

*In blu i passi che Print Lab fa già; tratteggiati quelli in arrivo.*

Il passo 6 produce un report HTML. Il cuore sono due grafici: come la catena trasforma il positivo, e la curva che la raddrizza.

<p>
<img src="docs/img/readme-response.svg" width="49%" alt="Risposta della catena: punti misurati delle scale A e B, risposta stimata e obiettivo lineare; i primi gradini restano a zero, nella fascia del plateau">
<img src="docs/img/readme-correction.svg" width="49%" alt="Curva di correzione: parte con un salto oltre il plateau, sta sopra la diagonale nelle ombre e sotto nelle luci">
</p>

*A sinistra, la risposta misurata `f` (linea nera) contro l'obiettivo lineare (tratteggiato): la fascia azzurra è il plateau, sei gradini che escono tutti blu pieno. A destra, la correzione `c = f⁻¹ ∘ g` che Print Lab applica al positivo prima di invertirlo: salta il plateau e redistribuisce i toni. Stesso scenario simulato delle strisce.*

Il report aggiunge le diagnosi con l'azione consigliata (sovraesposizione, pellicola che non blocca, lampada disuniforme, pellicola capovolta, scansione corretta in automatico...), la tabella dei gradini e la catena. Come leggerlo: [`docs/teoria/08-diagnosi.md`](docs/teoria/08-diagnosi.md).

Le figure si rigenerano con `uv run python docs/scripts/readme_figures.py`: vengono dal laboratorio virtuale, mai da dati reali.

## Installazione (WSL)

```bash
uv sync
uv run printlab --help
uv run pytest -q
```

## Uso in breve

```bash
uv run printlab init CAL-01                         # passo 1: esperimento e manifest
uv run printlab sheet CAL-01                        # passo 2a: foglio da stampare su pellicola
uv run printlab labcard CAL-01 --kind print         # passo 2b: scheda di stampa per il laboratorio
uv run printlab labcard CAL-01 --kind scan          # passo 5: scheda di scansione
uv run printlab measure CAL-01 scansione.tif        # passo 6: misura e overlay di controllo
uv run printlab fit CAL-01                          # passo 6: curva, profilo in bozza, report
uv run printlab sheet CAL-01 --profile cal-01-v0    # passo 7a: scala e foto di prova corrette
uv run printlab negative foto.tif --profile cal-01-v0 --size-cm 13 18   # negativo di una foto
```

Gli esperimenti stanno fuori dal repository, in `~/printlab-data/experiments/` (o `$PRINTLAB_EXPERIMENTS`; `$PRINTLAB_DATA` sposta tutta la cartella dei dati). Per provare senza foto reali: `uv run printlab sample-photo foto-prova.tif` genera una foto di prova sintetica (cielo, sole, alberi in ombra, erba, un narciso), utilizzabile per esempio con `printlab sheet CAL-01 --photo foto-prova.tif`.

## Interfaccia

```bash
uv run printlab ui            # poi apri http://127.0.0.1:8501 nel browser di Windows
uv run printlab ui --open     # in WSL apre il browser da sé, appena il server risponde
```

Le stesse operazioni della CLI in sei pagine: **Esperimenti** (crea, catena, passi, note, file), **Foglio**, **Misura** (overlay e, se i marker non si leggono, 4 clic sui centri con affinamento su un ritaglio a piena risoluzione), **Curva** (fit, verifica, raffinamento, promozione), **Negativo**, **Profili** (esportazioni, anteprima di stampa, confronti). L'interfaccia non ha logica propria: chiama i moduli che usa la CLI, e i file che scrive sono gli stessi.

- Ascolta solo su `127.0.0.1`: da WSL il browser di Windows la raggiunge, la rete locale no.
- Niente telemetria e nessuna risorsa remota: le statistiche d'uso di Streamlit sono spente da riga di comando, qualunque cosa dica un `config.toml`.
- Le anteprime sono a 8 bit e ridotte (al più 1400 px di lato): servono a vedere, mai a misurare. I file a 16 bit restano su disco ([capitolo 14](docs/teoria/14-vedere-a-schermo.md)).
- Si chiude con Ctrl+C nel terminale.
- La cartella dei dati è `~/printlab-data` (o `$PRINTLAB_DATA`); `--root` o `$PRINTLAB_EXPERIMENTS` indicano un'altra cartella di esperimenti.

Restano solo da riga di comando la prova a strisce (`basetime`) e il controllo della carta (`check-paper`).

## Documentazione

- [`docs/PLAN.md`](docs/PLAN.md): obiettivi, architettura, milestone
- [`docs/teoria/`](docs/teoria/README.md): la teoria dietro il progetto: catena tonale, misura, regressione monotona, marker, file, uniformità, materiali, lettura del report
- [`docs/MATH.md`](docs/MATH.md): formule e convenzioni (vincolanti)
- [`docs/conventions.md`](docs/conventions.md): sintesi operativa delle convenzioni
- [`docs/lab-workflow.md`](docs/lab-workflow.md): flusso con il laboratorio, comandi passo per passo
- [`docs/RESEARCH.md`](docs/RESEARCH.md): ricerche aperte
- [`proposals/README.md`](proposals/README.md): statuto delle proposals, come entrano nel repo le idee di chatbot e persone esterne

## Ringraziamenti e ispirazioni

- **CyanoLUT** di Alberto Areta (MIT): canale rosso per la cianotipia, PAVA + PCHIP, esportazioni `.cube/.acv/.csv`, il plateau verso il blu come segno di sovraesposizione. Print Lab ne reimplementa le idee in Python; non è un fork. Le sue curve servono da verifica incrociata (R-01, `tests/golden/cyanolut/`, ottenute eseguendo il suo codice originale).
- **ChartThrob** di Kevin Bjorke: l'idea di generatore di scale + analizzatore.
- **QuadToneProfiler / TirageDN** di Richard Boutwell: idee di flusso (tempo base, scala a 21 gradini, linearizzazione). Nessun codice né formato proprietario usato.
- **PDN** di Mark Nelson: l'idea del negativo colorato (estensione futura).
- Gli strumenti open di "Graham06" (Photrio): la scala di controllo ai margini di ogni negativo.
- **curved** (Codeberg): il flusso generate → analyze → apply.
