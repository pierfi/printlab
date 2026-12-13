# 3 · Regressione monotona e inversione

## Il problema

Abbiamo `N` coppie `(pᵢ, yᵢ)`: i valori della scala e i toni misurati, con rumore. Sappiamo per ragioni fisiche che la risposta vera `f` è **non decrescente**: più trasparenza non può dare meno blu. Vogliamo una funzione `f` continua, monotona, che segua i dati senza inventare oscillazioni, e poi la sua inversa.

Un polinomio o una spline cubica ordinaria non vanno bene: oscillano tra i punti e possono diventare decrescenti, e la loro inversa non esiste.

## Passo 1 · Regressione isotonica (PAVA)

Si cerca la sequenza `ŷ` non decrescente più vicina ai dati, nel senso dei minimi quadrati pesati:

```
minimizza  Σ wᵢ (yᵢ − ŷᵢ)²     con   ŷ₁ ≤ ŷ₂ ≤ … ≤ ŷ_N
```

L'algoritmo **Pool Adjacent Violators** la risolve esattamente in tempo lineare. Si scorrono i punti tenendo una pila di blocchi (valore, peso). Quando l'ultimo blocco ha valore minore del precedente (una *violazione*), i due si fondono in un blocco con la media pesata, e si ricontrolla all'indietro.

Esempio con pesi uguali, `y = [1, 3, 2, 4]`: `3 > 2` è una violazione, il blocco `{3, 2}` diventa `2,5`; il risultato è `[1, 2,5, 2,5, 4]`.

Proprietà che i test verificano: l'uscita è monotona, la media pesata dei dati si conserva, su dati già monotoni PAVA è l'identità. Il risultato coincide con quello di `scipy.optimize.isotonic_regression`.

I tratti piatti di `ŷ` sono informazione, non rumore: dicono che lì la catena **non distingue** i valori. Due gradini vicini sono *separabili* se `ŷᵢ₊₁ − ŷᵢ ≥ 2σ` (σ = rumore di misura); due o più intervalli consecutivi non separabili formano un **plateau**.

Le due letture della scala doppia (A e B) dello stesso `p` si uniscono prima del PAVA in un unico nodo, con media pesata e pesi sommati: è proprio la stima a minima varianza di due misure indipendenti.

## Passo 2 · Interpolazione monotona (PCHIP)

Tra i nodi `(pᵢ, ŷᵢ)` serve una curva continua. **PCHIP** (*piecewise cubic Hermite interpolating polynomial*, Fritsch e Carlson 1980) usa su ogni intervallo una cubica di Hermite, definita da valori e derivate agli estremi, e sceglie le derivate in modo da preservare la monotonia:

- se le pendenze dei due intervalli adiacenti `δₖ₋₁`, `δₖ` hanno segno diverso o una è zero, la derivata nel nodo è 0 (lì c'è un estremo o un tratto piatto);
- altrimenti la derivata è una media armonica pesata delle due pendenze (pesi `2hₖ + hₖ₋₁` e `hₖ + 2hₖ₋₁`, dove `h` è l'ampiezza degli intervalli). Una media armonica è dominata dal valore più piccolo: la derivata non supera mai 3 volte la pendenza minore, che è la condizione sufficiente di Fritsch e Carlson perché la cubica resti monotona.

Conseguenze: nessuna oscillazione, nessun superamento dei dati, e un tratto piatto resta esattamente piatto. Fuori dai nodi misurati Print Lab tiene `f` costante: estrapolare un polinomio vorrebbe dire inventare toni mai misurati.

## Passo 3 · L'inversa

Per una funzione crescente l'inversa si calcola per **scambio degli assi** su una griglia densa: si campiona `f` in `K = 4096` punti `qₖ` e si interpola linearmente `q` in funzione di `f(q)`. Serve che i campioni `f(qₖ)` siano **strettamente** crescenti; nei plateau non lo sono, e allora si aggiunge un incremento minimo:

```
Fₖ = max_{j ≤ k} f(qⱼ) + k·ε,     ε = 10⁻⁹
c(p) = interp(g(p), F, q)
```

Dentro un plateau `F` cresce solo di `ε`, quindi `c` lo attraversa con un salto. È il comportamento giusto: valori di `p` che la catena non distingue non vanno usati. I toni che la catena non sa raggiungere (`g(p)` fuori da `[F₀, F_{K−1}]`) vanno all'estremo più vicino.

Errore dell'inversione: dell'ordine di `pendenza massima / K`; su `p^1,8` con 4096 punti è 4·10⁻⁶.

## Passo 4 · Iterare: composizione delle correzioni

Dopo aver stampato con `c₁`, la catena corretta ha risposta `f₁ = f ∘ c₁`. Misurandola si stima `c₂ = f₁⁻¹ ∘ g`. La correzione totale è

```
c_tot = c₁ ∘ c₂        cioè   c_tot(p) = c₁(c₂(p))
```

perché `f(c₁(c₂(p))) = f₁(c₂(p)) = g(p)`. L'ordine conta: `c₂` agisce **per prima** perché è stata calcolata guardando la catena *già corretta* da `c₁`. Nell'esperimento di riferimento (stima grossolana a 6 gradini, poi rifinitura a 21) l'ordine giusto dà errore massimo 0,015, quello sbagliato 0,046.

Quando fermarsi: se l'errore residuo è già sotto `3σ`, una nuova iterazione stima soprattutto il rumore e può peggiorare (0,009 → 0,013 nell'esempio).

## Livelli utili

Una curva ripida in un punto e piatta in un altro fa sì che più valori d'ingresso finiscano sullo stesso valore d'uscita. Il conteggio `|unique(round(255 · c(k/255)))|` dice quanti dei 256 livelli a 8 bit restano distinti: con un plateau marcato possono essere 153. Per questo la pipeline resta a 16 bit fino al file.

## Nel codice

- [`core/tonal.py`](../../src/printlab/core/tonal.py): `pava`, `merge_duplicates`, `fit_response`, `invert`, `Lut`, `compose_corrections`.
- [`core/metrics.py`](../../src/printlab/core/metrics.py): plateau, gradini separabili, livelli utili.
- Test della tabella di composizione: [`tests/unit/test_composition_table.py`](../../tests/unit/test_composition_table.py).

## Riferimenti

F. N. Fritsch, R. E. Carlson, *Monotone Piecewise Cubic Interpolation*, SIAM J. Numer. Anal. 17 (1980). F. N. Fritsch, J. Butland, *A Method for Constructing Local Monotone Piecewise Cubic Interpolants*, SIAM J. Sci. Stat. Comput. 5 (1984). R. E. Barlow et al., *Statistical Inference under Order Restrictions* (1972), per PAVA.
