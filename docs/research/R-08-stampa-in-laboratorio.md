# R-08 - Stampa dei negativi in laboratorio

Stato: **aperta** (default provvisori, domande al laboratorio nella scheda di stampa) · 13/12/2026 · M2, M5

## Default provvisori (parametrici)

| Parametro | Valore | Dove si cambia |
|---|---|---|
| Risoluzione | 360 ppi | `chain.file_format.ppi` nel manifest, oppure `--ppi` |
| Bit | 16 | `chain.file_format.bits`, `--bits` (8 = dithering ordinato, annotato nel layout) |
| Modo | scala di grigi | `chain.file_format.mode`, `--mode rgb` |
| Formato | A4 (210 × 297 mm) | `--page a4|a5` |
| Profilo ICC | nessuno incorporato | - (vedi R-09) |

Il foglio si rigenera con `printlab sheet CAL-01 --force` quando arrivano le risposte.

## Ipotesi non verificate

- La stampante del laboratorio accetta TIFF a 16 bit in scala di grigi e lo stampa senza gestione colore se richiesto.
- Il driver non ricampiona se il file è alla risoluzione nativa.

## Da chiedere al laboratorio (visita 1)

Sono elencate nella scheda di stampa generata (`labcard_print.md`): stampante e inchiostri, pellicola, risoluzione nativa e ricampionamento, TIFF 16 bit grigio/RGB, come si stampa senza gestione colore, densità dell'inchiostro, preset ripetibile, 8 bit e dithering.
