# 1 · La catena tonale

## Dal file al blu

Una stampa a contatto da negativo digitale attraversa questa catena:

```
pixel del file → inchiostro sulla pellicola → UV che passa → carta sensibilizzata → blu → (scansione)
```

Ogni anello è **non lineare**. Il risultato complessivo è una funzione `f` che lega il valore chiesto al tono ottenuto. Se si stampa una foto "così com'è", il tono finale è `f` applicata alla foto: di solito luci chiuse e ombre impastate.

## La cianotipia in breve

La carta è sensibilizzata con citrato ferrico ammoniacale e ferricianuro di potassio. L'UV (intorno a 365 nm) riduce il ferro(III) a ferro(II), che reagisce con il ferricianuro formando **blu di Prussia**, insolubile; il lavaggio toglie il resto. Due proprietà contano per la calibrazione (Ware, *Cyanomicon*):

- **saturazione**: oltre una certa dose di UV il blu non cresce più. Il blu già formato assorbe parte dell'UV e fa da schermo agli strati sotto (auto-mascheratura). Per questo le zone più trasparenti della pellicola tendono a confondersi: è il **plateau verso il blu**;
- **soglia e piede**: dosi piccole producono pochissimo blu. Le luci richiedono un controllo fine della densità d'inchiostro.

Il blu continua a scurirsi per ossidazione dopo il lavaggio: ogni misura si fa a tempo fisso (24 h).

## Positivo, negativo, specchio

Print Lab ragiona sempre sul **positivo** `p`, cioè l'immagine come deve apparire in stampa: `p = 0` blu pieno, `p = 1` bianco carta. Così tutte le funzioni in gioco sono crescenti (più chiaro nel positivo ⇒ più chiaro in stampa) ed è impossibile confondere "curva per il positivo" e "curva per il negativo".

```
p ──c──▶ p' ──n = 1 − p'──▶ n ──specchio──▶ file
```

- **Curva** `c`: corregge il positivo, prima di tutto il resto.
- **Inversione** `n = 1 − p'`: nel file in scala di grigi 0 è nero, cioè inchiostro massimo. Il bianco della stampa (`p = 1`) richiede inchiostro massimo, che blocca l'UV; il blu pieno (`p = 0`) richiede pellicola trasparente.
- **Specchio**: la pellicola si appoggia sulla carta con l'inchiostro a contatto (lato emulsione), per avere il massimo della nitidezza. Guardata dal lato dell'inchiostro, l'immagine deve quindi essere rovesciata. Il tool specchia una volta sola; il laboratorio non specchia.

## La correzione

Sia `f` la risposta misurata (`y = f(p')`, dove `y` è il tono normalizzato) e `g` il tono desiderato (`y* = g(p)`, di norma `g(p) = p`). La curva che rende la stampa uguale all'obiettivo è

```
c = f⁻¹ ∘ g        perché   f(c(p)) = f(f⁻¹(g(p))) = g(p)
```

Tutto il lavoro di calibrazione consiste nello stimare bene `f` da poche misure rumorose (capitolo 3) e nel misurarla in modo affidabile (capitoli 2, 4, 6).

## Che cosa la curva non può fare

`c` sposta i toni dentro la gamma che la catena sa produrre: non la allarga. Se l'inchiostro massimo non blocca abbastanza UV, il bianco carta non si ottiene con nessuna curva (diagnosi `UV_BLOCK_INSUFFICIENT`); se il tempo d'esposizione è troppo lungo, il plateau verso il blu spreca una parte dei valori del file. In questi casi si corregge la catena (tempo, densità d'inchiostro, pellicola), non la curva.

## Nel codice

- Pipeline: [`negative/pipeline.py`](../../src/printlab/negative/pipeline.py) (`apply_curve`, `to_negative`, `mirror`).
- Obiettivi `g`: [`core/target.py`](../../src/printlab/core/target.py).
