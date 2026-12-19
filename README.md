# Print Lab

Strumento locale per calibrare negativi digitali per stampe a contatto (cianotipia, poi platino-palladio) e preparare negativi pronti da far stampare a un laboratorio fine art.

> **Stato: v0.9.0.** Il flusso della fase 1 è completo, dal foglio di calibrazione al profilo accettato e ai negativi delle foto, da riga di comando e dal browser. È provato sul laboratorio virtuale, non ancora su una catena reale: la v1.0 arriva con il primo profilo di cianotipia accettato su stampe vere.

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
    s9a --> s9b["9b · Print Lab: confronto e profilo<br/>printlab verify, refine, promote"]
    s9b -. "raffina" .-> s7a
    classDef tool fill:#e3eefc,stroke:#257de0,stroke-width:2px,color:#191919
    class s1,s2a,s6,s7a,s9b tool
```

*In blu i passi in cui lavora Print Lab; gli altri li fanno il laboratorio o tu. Le schede per il laboratorio le prepara il tool.*

Il passo 6 produce un report HTML. Il cuore sono due grafici: come la catena trasforma il positivo, e la curva che la raddrizza.

<p>
<img src="docs/img/readme-response.svg" width="49%" alt="Risposta della catena: punti misurati delle scale A e B, risposta stimata e obiettivo lineare; i primi gradini restano a zero, nella fascia del plateau">
<img src="docs/img/readme-correction.svg" width="49%" alt="Curva di correzione: parte con un salto oltre il plateau, sta sopra la diagonale nelle ombre e sotto nelle luci">
</p>

*A sinistra, la risposta misurata `f` (linea nera) contro l'obiettivo lineare (tratteggiato): la fascia azzurra è il plateau, sei gradini che escono tutti blu pieno. A destra, la correzione `c = f⁻¹ ∘ g` che Print Lab applica al positivo prima di invertirlo: salta il plateau e redistribuisce i toni. Stesso scenario simulato delle strisce.*

Il report aggiunge le diagnosi con l'azione consigliata (sovraesposizione, pellicola che non blocca, lampada disuniforme, pellicola capovolta, scansione corretta in automatico...), la tabella dei gradini e la catena. Come leggerlo: [`docs/teoria/08-diagnosi.md`](docs/teoria/08-diagnosi.md).

Le figure si rigenerano con `uv run python docs/scripts/readme_figures.py`: vengono dal laboratorio virtuale, mai da dati reali.

## Installazione (WSL)

Print Lab gira in Linux; su Windows dentro **WSL 2** (Ubuntu), e i file si aprono dal browser e dai programmi di Windows. Serve Python 3.12, che installa `uv` da sé.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # uv, una volta sola (poi riapri il terminale)
git clone https://github.com/pierfi/printlab.git ~/repos/printlab
cd ~/repos/printlab
uv sync                                             # ambiente e dipendenze
uv run printlab --version
uv run pytest -q                                    # facoltativo: tutti i test, qualche minuto
```

Ogni comando si dà dalla cartella del repository con `uv run`, senza attivare ambienti. Non serve la rete dopo `uv sync`: Print Lab non fa chiamate di rete e non raccoglie statistiche.

I dati stanno fuori dal repository, in `~/printlab-data/`:

| Cartella | Cosa c'è | Variabile per spostarla |
|---|---|---|
| `experiments/` | un esperimento per cartella (`CAL-01/`), con diario, fogli, scansioni, profili, report | `PRINTLAB_EXPERIMENTS` |
| `negatives/` | i negativi delle foto, pronti per il laboratorio | `PRINTLAB_NEGATIVES` |
| `exports/` | le curve per Photoshop, GIMP, LUT | `PRINTLAB_EXPORTS` |
| `anteprime/` | le anteprime di stampa | `PRINTLAB_PROOFS` |

`PRINTLAB_DATA` sposta tutta la cartella. Le scansioni e le foto che dai al tool vengono copiate: gli originali non si modificano mai. Per aprire un report dal browser di Windows: `explorer.exe "$(wslpath -w percorso/report.html)"`.

## Per cominciare: il tutorial

[**Dalla prima visita al profilo v1**](docs/tutorial.md): una calibrazione completa sul laboratorio virtuale, in pochi minuti, senza pellicola né scanner. Uno script ([`examples/laboratorio_virtuale.py`](examples/laboratorio_virtuale.py)) fa la parte del laboratorio e della camera oscura; tu dai gli stessi comandi di una calibrazione vera e arrivi a un profilo accettato e a un negativo. Il tutorial è controllato da un test, che ne esegue ogni comando.

## Il flusso con il laboratorio

Una calibrazione vera richiede quattro visite al laboratorio, con giorni di attesa tra l'una e l'altra (24 ore di asciugatura per ogni stampa):

1. **Visita 1:** consegni il foglio v0 (`printlab sheet`) e la scheda di stampa (`printlab labcard --kind print`). Il laboratorio stampa su pellicola, a dimensione reale, senza gestione colore e senza specchiare.
2. **A casa:** trovi il tempo base con una prova a strisce (`printlab basetime` legge la foto, facoltativo) ed esponi la scala, con un cartoncino sul riquadro `REF_PAPER`.
3. **Visita 2:** il laboratorio scansiona la stampa (RGB 16 bit, 600 dpi, nessuna correzione automatica: `printlab labcard --kind scan`). `printlab measure` e `printlab fit` danno la curva e il report.
4. **Visite 3 e 4:** il foglio corretto (`printlab sheet --profile`) va stampato, esposto e scansionato insieme a una nuova scansione della stampa v0; `printlab verify` decide se accettare, raffinare o ricontrollare l'esposizione.

Passi, domande da fare al laboratorio e dettagli dei comandi: [`docs/lab-workflow.md`](docs/lab-workflow.md).

## Comandi

| Comando | Passo | Cosa fa |
|---|---|---|
| `printlab init CAL-01` | 1 | crea l'esperimento e il diario (`manifest.json`) da compilare con la catena |
| `printlab sheet CAL-01` | 2a | foglio di calibrazione v0: TIFF invertito e specchiato, layout, scheda |
| `printlab labcard CAL-01 --kind print\|scan` | 2b, 5 | scheda per il laboratorio, in Markdown e PDF |
| `printlab basetime CAL-01 strisce.jpg ...` | 3 | propone il tempo base dalla foto della prova a strisce (misura relativa) |
| `printlab measure CAL-01 scansione.tif` | 6 | trova il foglio nella scansione, misura le zone, overlay di controllo |
| `printlab fit CAL-01` | 6 | curva di correzione, profilo in bozza, report HTML con le diagnosi |
| `printlab sheet CAL-01 --profile cal-01-v0` | 7a | foglio corretto (v1, v2...): curva su scale e foto di prova |
| `printlab measure CAL-01 scansione_v1.tif --sheet v1` | 9b | misura del foglio corretto |
| `printlab verify CAL-01 --rescan-v0 v0.tif` | 9b | confronto con la prima stampa: `accepted`, `refine` o `recheck-exposure` |
| `printlab refine CAL-01` | 9b | correzione composta, profilo successivo |
| `printlab promote cal-01-v1 --photo-ok` | 9b | stato del profilo: `accepted` solo con verifica, foto e diario completi |
| `printlab check-paper CAL-01 scansione.tif ...` | - | la curva regge su una carta nuova? |
| `printlab negative foto.tif --profile cal-01-v1 --size-cm 13 18` | uso | negativo di una foto, pronto per il laboratorio |
| `printlab export cal-01-v1` | uso | la curva per Photoshop (`.acv`), GIMP, LUT `.cube`, CSV |
| `printlab proof foto.tif --profile cal-01-v1` | uso | anteprima simulata della stampa, senza e con la curva |
| `printlab compare CAL-01:v0 CAL-01:v1` | - | più misure negli stessi grafici |
| `printlab sample-photo foto-prova.tif` | - | foto di prova sintetica, al posto di una foto reale |
| `printlab ui` | - | interfaccia nel browser |
| `printlab info` | - | convenzioni principali e dove sta la documentazione |

Ogni comando ha `--help` in italiano.

## Uso quotidiano

Con un profilo accettato, un negativo è un comando:

```bash
uv run printlab negative foto.tif --profile cal-01-v1 --size-cm 13 18
```

Il file esce già invertito e specchiato (`MIRRORED` nel nome), a dimensione reale, con una striscia di controllo di 11 gradini e un'etichetta con foto, profilo e il suo stato, dimensioni e data; accanto, un `.negative.json` con hash, profilo e geometria. Il laboratorio lo stampa senza specchiarlo di nuovo e senza gestione colore. Per provare senza foto reali: `uv run printlab sample-photo foto-prova.tif`.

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

## Limiti

- **Una catena per profilo.** La curva vale per la catena che l'ha prodotta: laboratorio, stampante, pellicola, carta, chimica, lampada, tempi. Se cambia un elemento, si verifica (`check-paper` per la carta) o si ricalibra.
- **Validato sul laboratorio virtuale, non ancora su stampe vere.** Il simulatore copre geometria, rumore, diagnosi e matematica; le incognite della catena reale (come scansiona il laboratorio, carta e chimica vere) si chiudono solo con il primo ciclo reale.
- **Solo cianotipia, per ora.** Platino-palladio, negativi colorati, QuadToneRIP e sovrastampa sono milestone future (PLAN §7).
- **Le esportazioni seguono le specifiche, ma non sono ancora state aperte in Photoshop o GIMP.** Il modo esatto per applicare la curva resta `printlab negative`.
- **L'anteprima di stampa non è una prova colore:** usa i colori della scansione, da uno scanner non caratterizzato, su uno schermo non calibrato.
- **Formati in ingresso:** TIFF, PNG, JPEG. I RAW vanno sviluppati in TIFF 16 bit; HEIF e DNG non si leggono. Le misure vogliono una scansione, mai una foto del telefono.
- **I clic della pagina Misura** (angoli manuali) sono testati in Python, ma il componente nel browser va provato a mano a ogni versione di Streamlit.

## Documentazione

- [`docs/tutorial.md`](docs/tutorial.md): il tutorial sul laboratorio virtuale
- [`docs/lab-workflow.md`](docs/lab-workflow.md): flusso con il laboratorio, comandi passo per passo
- [`docs/teoria/`](docs/teoria/README.md): la teoria dietro il progetto: catena tonale, misura, regressione monotona, marker, file, uniformità, materiali, diagnosi, negativi, verifica, tempo base, esportazioni, anteprime a schermo
- [`docs/MATH.md`](docs/MATH.md): formule e convenzioni (vincolanti)
- [`docs/conventions.md`](docs/conventions.md): sintesi operativa delle convenzioni
- [`docs/PLAN.md`](docs/PLAN.md): obiettivi, architettura, milestone
- [`docs/RESEARCH.md`](docs/RESEARCH.md) e [`docs/research/`](docs/research/): le ricerche e i loro esiti
- [`docs/adr/`](docs/adr/): le decisioni di architettura
- [`proposals/README.md`](proposals/README.md): statuto delle proposals, come entrano nel repo le idee di chatbot e persone esterne

## Ringraziamenti e ispirazioni

- **CyanoLUT** di Alberto Areta (MIT): canale rosso per la cianotipia, PAVA + PCHIP, esportazioni `.cube/.acv/.csv`, il plateau verso il blu come segno di sovraesposizione. Print Lab ne reimplementa le idee in Python; non è un fork. Le sue curve servono da verifica incrociata (R-01, `tests/golden/cyanolut/`, ottenute eseguendo il suo codice originale).
- **ChartThrob** di Kevin Bjorke: l'idea di generatore di scale + analizzatore.
- **QuadToneProfiler / TirageDN** di Richard Boutwell: idee di flusso (tempo base, scala a 21 gradini, linearizzazione). Nessun codice né formato proprietario usato.
- **PDN** di Mark Nelson: l'idea del negativo colorato (estensione futura).
- Gli strumenti open di "Graham06" (Photrio): la scala di controllo ai margini di ogni negativo.
- **curved** (Codeberg): il flusso generate → analyze → apply.
