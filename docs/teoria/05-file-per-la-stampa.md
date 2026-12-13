# 5 · File per la stampa

## Dimensione fisica: ppi

Un file raster ha solo pixel; la dimensione fisica nasce dalla **risoluzione** dichiarata nel file, in pixel per pollice (ppi):

```
px = round(mm / 25,4 × ppi)          A4 a 360 ppi: 210 mm → 2976 px, 297 mm → 4209 px
```

*ppi* si riferisce al file; *dpi* (punti d'inchiostro per pollice) alla stampante, che con il retino produce molti punti per pixel. Se la risoluzione del file non è quella nativa del driver, il driver ricampiona: un passaggio in più, e non controllato, nella catena. Per questo la risoluzione è un parametro del foglio e una domanda al laboratorio.

Print Lab converte mm in pixel in un solo punto del codice, con arrotondamento "metà in su", e calcola i bordi di ogni rettangolo da quelle conversioni: rettangoli adiacenti si toccano senza buchi né sovrapposizioni.

## TIFF

Il TIFF descrive l'immagine con dei *tag*. Quelli che contano qui:

| Tag | Valore | Perché |
|---|---|---|
| `BitsPerSample` | 16 (o 8) | profondità dei toni |
| `PhotometricInterpretation` | `MinIsBlack` (grigio) o `RGB` | 0 = nero |
| `XResolution`, `YResolution`, `ResolutionUnit` | ppi, ppi, pollici | dimensione di stampa |
| `Compression` | nessuna | massima compatibilità con driver e RIP |
| `ICCProfile` | assente | si stampa senza gestione del colore |

Un **profilo ICC** dice a un programma come interpretare i numeri. Se è presente e l'applicazione gestisce il colore, i valori vengono convertiti prima di arrivare alla stampante. In una calibrazione conta solo che la stessa catena si ripeta identica, quindi la scelta è stampare **senza gestione del colore** e non incorporare profili: i numeri del file arrivano tali e quali al driver.

## Quantizzazione

Un valore `v ∈ [0, 1]` diventa un intero a `b` bit, `q = round(v · (2ᵇ − 1))`. L'errore massimo è mezzo passo: `1/510` a 8 bit, `1/131070` a 16 bit. A 8 bit il passo è dell'ordine delle differenze che la calibrazione vuole controllare. In più, dopo una curva ripida molti ingressi collassano sullo stesso livello (capitolo 3) e nelle sfumature compaiono **bande**. Per questo tutto resta a 16 bit fino al file.

### Valori esatti a 8 bit

Se un file può finire a 8 bit (lo converte il laboratorio, o lo chiede), un gradino a `p = 0,05` diventerebbe 12,75 → 13 e si sposterebbe in modo non controllato. I gradini si scelgono allora **esattamente rappresentabili**: `p ← round(255 p)/255`. A 16 bit questi valori diventano multipli esatti di 257 (`65535 = 255 · 257`), quindi la conversione 16 → 8 bit li riporta esattamente al codice di partenza.

### Dithering ordinato

Se il file deve essere a 8 bit, per i toni intermedi si usa il **dithering ordinato**: a ogni pixel si somma una soglia che dipende dalla sua posizione in una matrice di Bayer 8 × 8 e si tronca:

```
q = ⌊255 v + t⌋,        t = (B + 0,5) / 64 ∈ (0, 1)
```

Su una zona uniforme i pixel si dividono tra i due livelli vicini in proporzione esatta: in media `q` vale `255 v`, e l'occhio (e il contatto, che sfuma) vede il tono intermedio. Proprietà utile: se `v = k/255` esattamente, `⌊k + t⌋ = k` per ogni `t < 1`, quindi i gradini esatti **restano uniformi**, senza pattern. Il dithering è deterministico: stesso file in ingresso, stesso file in uscita.

## Nel codice

- Unità e quantizzazione: [`core/units.py`](../../src/printlab/core/units.py) (`mm_to_px`, `wedge_codes`, `to_uint16`, `to_uint8_ordered_dither`).
- Scrittura TIFF: [`io/images.py`](../../src/printlab/io/images.py).
