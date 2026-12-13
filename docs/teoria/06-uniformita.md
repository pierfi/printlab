# 6 · Uniformità dell'esposizione

## Il problema

Una lampada UV non illumina il foglio in modo perfettamente uniforme: può esserci un **gradiente** (lampada più vicina a un lato) o una **vignettatura** (centro più illuminato dei bordi). Se la scala di calibrazione attraversa il foglio, ogni gradino riceve un'esposizione diversa e l'errore finisce nella curva come se fosse una proprietà della catena.

## Scomposizione in componenti pari e dispari

Lungo l'asse x, con l'origine al centro della scala, qualunque errore d'esposizione `e(x)` si scrive come somma di una parte dispari e una pari:

```
e(x) = e_d(x) + e_p(x),     e_d(−x) = −e_d(x),     e_p(−x) = e_p(x)
```

Un gradiente lineare è dispari; una vignettatura simmetrica è pari.

## La scala doppia

Il foglio contiene due copie della scala, A da sinistra a destra e B da destra a sinistra, simmetriche rispetto al centro. Il gradino `i` sta in `xᵢ` sulla scala A e in `−xᵢ` sulla scala B. Allora:

```
media:      (y_i^A + y_i^B)/2 = f(pᵢ) + e_p(xᵢ)            la parte dispari si annulla
differenza:  u_i = y_i^A − y_i^B = 2 e_d(xᵢ)                 la parte pari si annulla
```

- La **media** A/B elimina un gradiente laterale.
- La **differenza** `u_i` misura il gradiente: la pendenza `U` della retta di `u_i` contro `x_i^A − x_i^B` lo stima, e `|U| · larghezza` è l'errore tra i due estremi della scala.
- Un gradiente **verticale** (tra la riga A e la riga B) sposta tutta la differenza di una costante: la media di `u_i` è diversa da zero.
- La **vignettatura** resta nella media e non compare in `u`: la scala doppia non la vede.

Simulazione (R-14, 21 gradini su 168 mm): un gradiente di 0,03 si annulla del tutto nella media ed è stimato esattamente da `U`; una vignettatura di 0,03 ai bordi resta intera nella media e dà `U = 0`.

## La striscia di uniformità

Per la componente pari serve una misura diretta: una striscia a **mezzotono costante** (`p = 128/255`) larga quanto le scale. Se l'esposizione fosse uniforme, il suo profilo lungo x sarebbe piatto; una curvatura (per esempio un fit quadratico) misura la vignettatura. Il mezzotono si sceglie perché lì la stampa è più sensibile alle variazioni d'esposizione: negli estremi la risposta satura e nasconde le differenze.

## In pratica

Se il report segnala disuniformità: allontanare la lampada (l'uniformità migliora con la distanza, al prezzo di tempi più lunghi), centrare il foglio sotto la sorgente, oppure limitare le stampe all'area utile.

## Nel codice

- Geometria simmetrica delle scale e striscia `UNIFORMITY`: [`targets/sheet.py`](../../src/printlab/targets/sheet.py).
- Simulazione: [`docs/research/scripts/r14_dual_wedge.py`](../research/scripts/r14_dual_wedge.py).
- Diagnosi `NONUNIFORM_EXPOSURE`: M4.
