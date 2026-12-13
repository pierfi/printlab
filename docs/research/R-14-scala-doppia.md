# R-14 — Uniformità di esposizione e scala doppia

Stato: chiusa per la geometria (M2) e per la stima (M4); soglia da confermare sulla prima stampa reale · 13/12/2026 · M2, M4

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

## M4: stima e soglia (13/12/2026)

- **Stima fisica.** Un errore relativo di dose `δ` sposta un gradino di `δ·(1 − p)·f'(p)`. Regredire `u` su `Δx` (come in M2) confonde il gradiente orizzontale con quello verticale: con una lampada storta del ±6 % la media di `u` arrivava a 0,020. Il modello `u_i = s_i (a + b·Δx_i)` li separa: la media scende a 0,001 (MATH §2.4).
- **Taratura sul laboratorio virtuale** (`sim/scenarios.py`, 20 scansioni dello scenario regolare con rumore e polvere aumentati):
  - massimo delle tre stime nello scenario regolare: 0,0026, al 95° percentile 0,0024;
  - gradiente di dose ±2 / ±3 / ±4 / ±6 % → `|b|·L·s̄` = 0,018 / 0,026 / 0,036 / 0,058;
  - vignettatura −4 / −6 / −10 / −15 % ai bordi → 0,016 / 0,024 / 0,041 / 0,063.
- **Soglia** 0,03 confermata come provvisoria: oltre dieci volte il fondo dello scenario regolare, scatta da circa ±3,5 % di dose lungo la scala o −7 % ai bordi.
- **Limiti.**
  - Il simulatore non modella la disuniformità della stesura, che sulla carta vera aggiunge una componente casuale. Va riverificato sulla prima scansione reale: se lo scenario reale "senza problemi" supera 0,01, alzare la soglia.
  - Un gradiente **verticale** si vede solo attraverso la distanza tra le righe A e B (pochi centimetri): servono differenze di dose grandi perché `|a|·s̄` superi 0,03.
- Rumore di una lettura dalle coppie A/B (MATH §5.3): stessa fonte di dati, stesso modello di lampada.
