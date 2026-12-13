# CLAUDE.md — Regole di lavoro per Print Lab

Print Lab è uno strumento locale per calibrare negativi digitali per stampe a contatto (cianotipia, poi platino-palladio) e preparare negativi pronti da far stampare a un laboratorio fine art.

## Leggi prima di tutto

1. `docs/PLAN.md` — obiettivi, architettura, milestone, criteri di accettazione.
2. `docs/MATH.md` — convenzioni e formule. **Sono vincolanti.**
3. `docs/RESEARCH.md` — ricerche da chiudere prima di alcune milestone.

## Contesto dell'utente

- Piero sviluppa in Python su **Windows + WSL**. Niente soluzioni solo-Mac.
- Non ha scanner né stampante per pellicola: stampa e scansione le fa il laboratorio *Bottega Fine Art*. Ogni ciclo reale dura giorni: tutto ciò che si può verificare va verificato sul **laboratorio virtuale** (`printlab.sim`).
- Lingua: codice, identificatori e docstring in **inglese**; documentazione, report, messaggi CLI e commit in **italiano**.

## Convenzioni non negoziabili (dettagli in MATH §1)

- `p` = positivo, **0 = nero/blu pieno, 1 = bianco carta**. `f`, `g`, `c` sono crescenti.
- La curva si applica **al positivo, prima dell'inversione**. Pipeline: `p → c(p) → 1 − p' → specchio → file`.
- La specchiatura la fa **solo il tool**, una volta. I file per il laboratorio hanno `MIRRORED` nel nome.
- Calcolo in `float64`, immagini in `float32 [0,1]`, file a **16 bit**. Nessuna conversione a 8 bit implicita; se richiesta, con dithering e annotata nel manifest.
- Misure fisiche in mm, risoluzione in ppi. Le dimensioni in pixel si calcolano in un solo posto (`core/units.py`).
- Marker, scritte e cornici sono solo bianco o nero puri e non ricevono mai la curva.

## Modo di lavorare

- Una milestone alla volta, su un branch `mX-nome`. Prima di iniziare: chiudi le ricerche indicate e salva l'esito in `docs/research/R-xx-*.md` (modello in RESEARCH.md).
- Test prima o insieme al codice. Ogni formula di MATH.md ha almeno un test; ogni diagnosi ha uno scenario del simulatore che la provoca e uno che non la provoca.
- `core/` è matematica pura: niente I/O, niente stato globale.
- Determinismo: semi fissi, ordinamenti stabili, hash di input e output nei manifest.
- Decisioni di architettura → ADR in `docs/adr/` (numerati, brevi).
- Se cambi una formula, aggiorna MATH.md nello stesso commit.
- Fine milestone: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src/printlab/core`, `uv run pytest` tutti verdi; commit; resoconto in italiano (fatto, non fatto, domande per Piero).

## Cose da non fare

- Non leggere, scrivere o scaricare foto reali di Piero nei test: usa solo dati sintetici. I dati reali stanno in `experiments/` (fuori da git).
- Nessuna chiamata di rete a runtime, nessuna telemetria.
- Non copiare codice da progetti con licenza assente o proprietaria (ChartThrob, QuadToneProfiler, TirageDN, PDN). CyanoLUT è MIT: si può studiare e citare; ogni riuso va attribuito.
- Non spacciare curve di esempio per calibrate. Ogni profilo dichiara la propria catena e il proprio stato.
- Non indovinare formati di file o comportamenti del laboratorio: se manca un dato, scrivilo tra le domande per Piero.
- Non modificare mai i file in ingresso (scansioni, foto): si lavora su copie, gli originali restano immutabili.

## Comandi utili

```bash
uv sync                         # ambiente
uv run printlab --help          # CLI
uv run pytest -q                # test
uv run pytest tests/e2e -q      # laboratorio virtuale
uv run printlab ui              # interfaccia (da M8)
```
