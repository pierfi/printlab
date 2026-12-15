# R-05 - Numerica monotona (PAVA, PCHIP, inversione)

Stato: chiusa · 13 dicembre 2026 · Blocca: M1

## Domande

1. PAVA pesato: implementazione O(N), pareggi, confronto con un riferimento.
2. `scipy.interpolate.PchipInterpolator`: tratti piatti, estrapolazione, derivate agli estremi, differenze con Fritsch-Carlson.
3. Inversione: griglia densa o ricerca della radice; precisione e costo; plateau.
4. Proprietà da verificare con hypothesis e relativi generatori.

## Fatti verificati (con fonti)

**PCHIP in SciPy** ([documentazione `PchipInterpolator`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html); prove eseguite con SciPy 1.18.1):

- Derivate interne: se le pendenze `δ_{k−1}`, `δ_k` hanno segno diverso **o una delle due è zero**, `f'_k = 0`; altrimenti media armonica pesata con pesi `w1 = 2h_k + h_{k−1}`, `w2 = h_k + 2h_{k−1}` (Fritsch-Butland 1984, variante del Fritsch-Carlson 1980).
- **Tratti piatti restano piatti**: dati `y = [0, 0, 0, 0.4, 1, 1]` su 6 nodi → derivate ai nodi `[0, 0, 0, 2.4, 0, 0]`, escursione nulla nei tratti piatti, interpolante monotona (verificato su 1001 punti).
- Derivate agli estremi: formula unilaterale a tre punti (Moler, *Numerical Computing with MATLAB*, `pchipend`), con correzione di forma. Verificato: nodi `x=[0,0.2,0.5,1]`, `y=[0,0.1,0.6,1]` → `f'(0)=0.0333 = ((2h₀+h₁)δ₀ − h₀δ₁)/(h₀+h₁)`.
- Estrapolazione: per default **estrapola il polinomio** del tratto estremo; con `extrapolate=False` restituisce `NaN` fuori dall'intervallo dei nodi.
- **Nodi duplicati rifiutati**: `x` deve essere strettamente crescente (`ValueError`).

**Regressione isotonica in SciPy**: dalla 1.12 esiste `scipy.optimize.isotonic_regression(y, weights=..., increasing=True)` (PAVA). È già una dipendenza: si usa **nei test** come riferimento, senza aggiungere scikit-learn.

**Prototipo** (`docs/prototypes/math_check.py`): round-trip dell'inversione su `p^1.8` con griglia 4096 → errore massimo `4.06·10⁻⁶` (riprodotto, M0).

## Ipotesi non verificate

- La griglia da 4096 basta anche per curve molto ripide vicino agli estremi: errore d'inversione ≈ `pendenza_max / 4096`. Con pendenze fino a 10 (plateau marcati) l'errore resta < 0,003 in `p`, sotto il rumore di misura. Da ricontrollare con dati reali.

## Decisione e motivazione

1. **PAVA proprio**, pesato, a stack, O(N). Si fondono i blocchi solo se `media_prec > media_succ` (stretto): i pareggi non sono violazioni. Pesi `> 0` obbligatori, altrimenti errore. Proprietà garantite: uscita non decrescente, media pesata conservata.
2. **Prima del PAVA si uniscono le letture con lo stesso `p`** (media pesata, pesi sommati), con ordinamento stabile: PCHIP non accetta nodi duplicati e la scala doppia può produrre letture ripetute.
3. **PCHIP di SciPy** con `extrapolate=False`; fuori dall'intervallo dei nodi la risposta è **costante** e uguale al valore del nodo estremo (mai estrapolazione polinomiale: inventerebbe toni non misurati).
4. **Inversione su griglia densa** (MATH §7.1), `K = 4096`, `F_k = max_{j≤k} f(q_j) + k·ε`, `ε = 10⁻⁹`: il massimo cumulativo prima, poi `ε` (MATH). Il prototipo somma `ε` prima del massimo: con PCHIP su dati monotoni il risultato coincide. Niente ricerca della radice: la griglia è vettoriale, deterministica e costa ~4096 valutazioni una volta per curva.
5. **Plateau nell'inversa**: dentro un tratto piatto `F` cresce solo di `ε`, quindi `c` attraversa il plateau in un salto. Il plateau è segnalato dalle metriche (MATH §5.3), non nascosto.
6. **LUT**: 4096 campioni `c(q_k)`; applicazione con `np.interp`; composizione `c_tot = c₁ ∘ c₂` calcolata come `c₁(c₂(q_k))`. L'API usa nomi espliciti (`previous`, `new`) per impedire lo scambio dell'ordine.
7. **Arrotondamento mm → px**: `round` "metà in su" (`floor(x + 0,5)`), non l'arrotondamento bancario di Python/NumPy, perché sia univoco e documentato.

## Impatto su codice, test, MATH.md

- `core/tonal.py`: `pava`, `merge_duplicates`, `fit_response`, `invert`, `Lut`, `compose_corrections`.
- Test di proprietà (hypothesis), generatori:
  - vettori `y` qualsiasi con pesi positivi → uscita monotona, media pesata conservata, uguale a `scipy.optimize.isotonic_regression`;
  - vettori già monotoni → PAVA è l'identità;
  - risposte strettamente crescenti casuali (incrementi positivi cumulati) → `f(c(p)) ≈ g(p)`;
  - risposte con plateau (incrementi nulli inseriti) → `c` monotona e in `[0,1]`.
- MATH §5.2 e §7.1: aggiunte le precisazioni sull'estrapolazione costante e sui nodi duplicati.

## Da chiedere all'utente / al laboratorio

Niente.
