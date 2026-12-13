# Print Lab

Strumento locale per calibrare negativi digitali per stampe a contatto (cianotipia, poi platino-palladio) e preparare negativi pronti da far stampare a un laboratorio fine art.

> Stato: in sviluppo (M4: curva di correzione, diagnosi e report; M3: misura dalla scansione; M2: foglio di calibrazione e schede per il laboratorio). Il README completo arriva con la v1.0 (M9).

## Installazione (WSL)

```bash
uv sync
uv run printlab --help
uv run pytest -q
```

Per provare senza foto reali: `uv run printlab sample-photo foto-prova.tif` genera una foto di prova sintetica (cielo, sole, alberi in ombra, erba, un narciso), utilizzabile per esempio con `printlab sheet CAL-01 --photo foto-prova.tif`.

## Documentazione

- [`docs/PLAN.md`](docs/PLAN.md) — obiettivi, architettura, milestone
- [`docs/teoria/`](docs/teoria/README.md) — la teoria dietro il progetto: catena tonale, misura, regressione monotona, marker, file, uniformità, materiali, lettura del report
- [`docs/MATH.md`](docs/MATH.md) — formule e convenzioni (vincolanti)
- [`docs/conventions.md`](docs/conventions.md) — sintesi operativa delle convenzioni
- [`docs/lab-workflow.md`](docs/lab-workflow.md) — flusso con il laboratorio
- [`docs/RESEARCH.md`](docs/RESEARCH.md) — ricerche aperte
- [`proposals/README.md`](proposals/README.md) — statuto delle proposals: come entrano nel repo le idee di chatbot e persone esterne

## Ringraziamenti e ispirazioni

- **CyanoLUT** di Alberto Areta (MIT): canale rosso per la cianotipia, PAVA + PCHIP, esportazioni `.cube/.acv/.csv`, il plateau verso il blu come segno di sovraesposizione. Print Lab ne reimplementa le idee in Python; non è un fork. Le sue curve servono da verifica incrociata (R-01, `tests/golden/cyanolut/`, ottenute eseguendo il suo codice originale).
- **ChartThrob** di Kevin Bjorke: l'idea di generatore di scale + analizzatore.
- **QuadToneProfiler / TirageDN** di Richard Boutwell: idee di flusso (tempo base, scala a 21 gradini, linearizzazione). Nessun codice né formato proprietario usato.
- **PDN** di Mark Nelson: l'idea del negativo colorato (estensione futura).
- Gli strumenti open di "Graham06" (Photrio): la scala di controllo ai margini di ogni negativo.
- **curved** (Codeberg): il flusso generate → analyze → apply.
