# Convenzioni operative

> Sintesi di [MATH §1](MATH.md#1-notazione-e-convenzioni-vincolanti). In caso di dubbio vale MATH.md.

## Toni

| Simbolo | Cosa è | 0 | 1 |
|---|---|---|---|
| `p` | positivo, come deve apparire la stampa | nero / blu pieno | bianco carta |
| `p'` | positivo dopo la curva, `p' = c(p)` | | |
| `n` | negativo nel file (grigio, 0 = nero), `n = 1 − p'` | nero = inchiostro massimo | bianco = pellicola trasparente |
| `m` | misura grezza dalla scansione (es. canale rosso) | unità dello scanner | |
| `y` | misura normalizzata | Dmax (blu più scuro) | bianco carta |

`f` (risposta della catena), `g` (obiettivo) e `c = f⁻¹ ∘ g` (correzione) sono tutte **crescenti**.

## Pipeline

```
p ──c──▶ p' ──1−·──▶ n ──specchio──▶ file 16 bit
```

1. La curva si applica **al positivo, prima dell'inversione**.
2. La specchiatura la fa **solo il tool**, una volta. I file per il laboratorio hanno `MIRRORED` nel nome.
3. Marker, scritte e cornici sono solo `p = 0` o `p = 1` e non ricevono mai la curva.

## Scala doppia

Le letture A e B di ogni gradino si salvano **separate**; si uniscono (media pesata, pesi di MATH §3.2) solo come ingresso del fit.

## Numeri e unità

- Calcolo in `float64`, immagini in memoria `float32` in `[0, 1]`, file a **16 bit**.
- Nessuna conversione implicita a 8 bit; se richiesta: dithering e annotazione nel manifest.
- Misure fisiche in **mm**, risoluzione in **ppi**: `px = round(mm / 25.4 × ppi)`, calcolato solo in `core/units.py`.
- Valori dei gradini resi esattamente rappresentabili a 8 bit: `p ← round(255 p) / 255`; il layout salva i valori effettivamente scritti.

## Profili

Ogni profilo dichiara: spazio di misura, canale, obiettivo `g`, `applied_to: positive_before_inversion`, `mirrored: true`, catena completa e stato (`draft | candidate | accepted | retired`). Nessuna curva di esempio è spacciata per calibrata.

## Composizione delle correzioni

`c_tot(p) = c₁(c₂(p))`: **prima** la correzione nuova `c₂`, **poi** quella vecchia `c₁` (MATH §8).
