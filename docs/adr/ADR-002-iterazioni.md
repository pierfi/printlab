# ADR-002 - Iterazioni, cartelle e stato del profilo

Stato: accettato · 15 dicembre 2026 · M6

## Contesto

Dopo la prima curva (profilo v0) la calibrazione può richiedere altri giri: foglio corretto, stampa, scansione, verifica, eventuale raffinamento (MATH §8). Servono nomi stabili per ogni giro e una regola per lo stato dei profili (PLAN §5.3).

## Decisione

- Un giro è una **versione** `vN` (`v0`...`v9`). Il foglio `vN` con `N ≥ 1` è stampato con la curva del profilo `v(N-1)`; il profilo `vN` nasce dalla misura del foglio `vN`.
- Cartelle (numeri = passi del documento Notion 06):

  | Cosa | v0 | vN (N ≥ 1) |
  |---|---|---|
  | foglio | `02_sheet_v0` | `07_sheet_vN` |
  | scansione | `05_scan_v0` | `09_scan_vN` |
  | misure | `06_profile_v0` | `09_measure_vN` |
  | profilo | `06_profile_v0` | `09_profile_vN` (da `refine`) |
  | verifica | - | `09_verify_vN` |
  | cambio carta | - | `10_paper_<carta>` |

- Ogni versione del foglio ha **quattro marker propri** (v0: 0-3, v1: 4-7, v2: 10-13...; esclusi gli ID simmetrici allo specchio 8, 9, 17, 47). `measure` cerca quelli del foglio indicato e, se trova quelli di un altro, lo dice. Quando esistono fogli corretti, `measure` vuole `--sheet`.
- Il profilo `v0` nasce con `fit`; i successivi con `refine`, che salva `parent`, la correzione locale `lut` e la composta `lut_composed`.
- Stato del profilo: `draft` (appena calcolato) → `candidate` (verifica numerica superata) → `accepted` (anche la foto convince e il diario è completo) → `retired`. Solo `promote` cambia lo stato; la verifica scrive un proprio file e non tocca il profilo.
- La verifica si lega al profilo e alla curva, non al file: registra l'id del profilo stampato e l'hash dei valori della LUT applicata, che non cambia quando cambia lo stato. Per un profilo derivato da `check-paper` la prova è la prova carta che l'ha prodotto.
- I profili si cercano in `*_profile_*/` e, per quelli derivati per un'altra carta, in `10_paper_*/`.

## Conseguenze

- `printlab sheet --profile cal-01-v1` produce da solo `07_sheet_v2`; `measure --sheet vN` sceglie layout e cartelle.
- Oltre `v9` ci si ferma: tanti giri vogliono dire che la catena non è stabile, e serve tornare al passo 1.
