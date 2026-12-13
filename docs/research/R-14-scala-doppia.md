# R-14 — Uniformità di esposizione e scala doppia

Stato: chiusa per la geometria (M2); soglia da tarare in M4 · 13/12/2026 · M2, M4

Teoria: [`docs/teoria/06-uniformita.md`](../teoria/06-uniformita.md).

## Fatti verificati ([`scripts/r14_dual_wedge.py`](scripts/r14_dual_wedge.py), 21 gradini su 168 mm)

| Errore di esposizione | offset max su A | residuo dopo media A/B | `|U|·W` | `mean(u)` |
|---|---|---|---|---|
| gradiente orizzontale 0,03/W | 0,014 | 0 | 0,030 | 0 |
| gradiente verticale 0,01 tra le righe | 0 | 0 | 0 | −0,010 |
| vignettatura 0,03 ai bordi | 0,027 | 0,027 | 0 | 0 |

La media A/B annulla la componente **dispari** in x; la vignettatura (componente **pari**) non è né annullata né vista da `U`.

## Decisione

- Scale A e B adiacenti, simmetriche rispetto al centro della pagina.
- Nuova **striscia di uniformità**: mezzotono costante `p = 128/255` su tutta la larghezza utile, per misurare il profilo d'esposizione lungo x (componente pari) in M4.
- Soglia `NONUNIFORM_EXPOSURE` provvisoria 0,03 (MATH §2.4), da tarare in M4.
