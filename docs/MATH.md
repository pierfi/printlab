# Print Lab - Matematica e convenzioni

> Documento di riferimento per l'implementazione. Ogni formula qui ha un test corrispondente (vedi `PLAN.md`, §8).
> Se cambi una formula nel codice, aggiorna questo file nello stesso commit.
> Il prototipo `docs/prototypes/math_check.py` verifica numericamente i punti 5-8.
> La spiegazione della teoria dietro queste formule è in [`teoria/`](teoria/README.md).

---

## 1. Notazione e convenzioni (vincolanti)

| Simbolo | Significato | Dominio |
|---|---|---|
| `p` | valore tonale del **positivo** (immagine come deve apparire in stampa) | `[0, 1]`, **0 = nero / blu pieno**, **1 = bianco carta** |
| `p'` | valore del positivo **dopo** la curva di correzione | `[0, 1]` |
| `n` | valore del **negativo** scritto nel file per la pellicola (scala di grigi: 0 = nero) | `n = 1 − p'` (0 = nero nel file = inchiostro massimo, 1 = bianco nel file = pellicola trasparente) |
| `m` | misura grezza di una patch dalla scansione (es. canale rosso) | unità dello scanner |
| `y` | tono misurato **normalizzato** | `[0, 1]`, **0 = Dmax** (blu più scuro ottenibile), **1 = bianco carta** |
| `f` | risposta della catena: `y = f(p')` | monotona non decrescente |
| `g` | obiettivo: tono desiderato `y* = g(p)` | monotona crescente, `g(0)=0`, `g(1)=1` |
| `c` | curva di correzione: `p' = c(p) = f⁻¹(g(p))` | `[0,1] → [0,1]` |

Regole fisse:

1. **La curva si applica sempre al positivo, prima dell'inversione.** Pipeline: `p → p' = c(p) → n = 1 − p' → specchiatura → file`.
2. **La specchiatura avviene una sola volta, nel tool.** Il laboratorio non specchia.
3. Tutto il calcolo interno è in `float64`; le immagini in memoria sono `float32` in `[0,1]`; i file sono **16 bit** salvo richiesta esplicita.
4. Le misure fisiche sono in **millimetri**; la risoluzione di uscita in **ppi** (pixel per pollice). `px = round(mm / 25.4 × ppi)`, con arrotondamento metà in su (§2.1).
5. Ogni profilo dichiara esplicitamente: spazio di misura, canale, obiettivo `g`, convenzione di applicazione (`applied_to: positive_before_inversion`), `mirrored: true`.

Con queste convenzioni `f`, `g` e `c` sono tutte **crescenti**: più chiaro nel positivo ⇒ più chiaro in stampa. Questo evita la classica confusione "curva per il positivo o per il negativo".

---

## 2. La scala di calibrazione (wedge)

### 2.1 Valori dei gradini

Per `N` gradini (default 21, opzioni 11/31/51):

```
p_i = i / (N − 1),   i = 0 … N−1
```

Se il file può essere stampato a 8 bit (vedi ricerca R8), i valori vanno resi **esattamente rappresentabili** a 8 bit, altrimenti l'arrotondamento del laboratorio sposta i gradini in modo non controllato:

```
p_i ← round(255 · p_i) / 255
```

Il tool salva nel layout i valori **effettivamente scritti** (non quelli teorici) e li usa nel fit.
Con N = 21 la differenza massima è < 0,2 % del range: piccola, ma registrata.

Qui e in tutto il tool `round` è l'arrotondamento **metà in su** (`⌊x + 0,5⌋`), non quello bancario di Python/NumPy (R-05). Conta solo nei pareggi esatti: con N = 31 si ha `255 · p_i = 8,5 · i`, e i gradini dispari salgono di mezzo codice (differenza massima 0,5/255).

### 2.2 Il foglio è progettato come positivo

Il foglio intero (marker, scale, riferimenti, etichette, foto di prova) viene disegnato **come deve apparire la stampa**, poi convertito in negativo con la pipeline di §1. Conseguenze utili:

- i marker e le scritte escono in stampa **blu su bianco e leggibili**: niente rilevamento "invertito" o "specchiato" in condizioni normali;
- se il negativo viene appoggiato dal lato sbagliato, la stampa esce **specchiata**: il rilevamento fallisce in lettura diretta e riesce sull'immagine ribaltata ⇒ diagnosi automatica "pellicola capovolta".

Marker, scritte e cornici sono **solo** `p = 0` o `p = 1`: non ricevono mai la curva di correzione.

### 2.3 Patch di riferimento

| Patch | Valore positivo | Sulla pellicola | Serve a |
|---|---|---|---|
| `REF_DMAX` (grande) | `p = 0` | trasparente | misura del blu massimo `m_Dmax` |
| `REF_INK` (grande) | `p = 1` | inchiostro massimo | bianco **ottenuto** dalla pellicola |
| `REF_PAPER` | `p = 0` | trasparente, **coperto con cartoncino** durante l'esposizione | bianco **vero** della carta `m_paper` |
| `UNIFORMITY` (striscia larga quanto le scale) | `p = 128/255` | mezzotono costante | profilo dell'esposizione lungo x (§2.4) |

`REF_INK` vs `REF_PAPER` misura se l'inchiostro blocca abbastanza UV (§5.4).

`REF_PAPER` sta **dentro** il foglio perché carta e pellicola possono avere lo stesso formato (A4), e allora fuori dalla pellicola non resta carta. La pellicola lì è trasparente: se il cartoncino viene dimenticato, il riquadro esce blu come `REF_DMAX`, e la misura lo segnala quando `(m_paper − m_Dmax)/(m_ink − m_Dmax) < 0,5`.

### 2.4 Scala doppia (uniformità di esposizione)

Il foglio contiene **due copie** della scala in direzioni opposte (A: da sinistra a destra, B: da destra a sinistra), una sopra l'altra.
Per ogni gradino `i` si hanno due letture in posizioni spaziali diverse:

```
y_i = (w_i^A y_i^A + w_i^B y_i^B) / (w_i^A + w_i^B)    # stima del tono, media pesata (pesi §3.2)
u_i = y_i^A − y_i^B                         # segnale di disuniformità
U   = pendenza della regressione di u_i su x_i^A − x_i^B   (x = posizione orizzontale, mm)
```

Le due letture si salvano **sempre separate** nelle misure e nel profilo (`data` contiene una voce per gradino e per scala): `u_i` e `U` servono alla diagnosi `NONUNIFORM_EXPOSURE` (M4). L'unione A/B avviene solo come ingresso del fit (§5.2), con i pesi della §3.2.

Se `|U| · larghezza_scala` supera una soglia (default 0,03 in unità `y`, provvisoria: R-14), il report segnala "esposizione disuniforme" (Notion, risoluzione problemi). La media A/B compensa al primo ordine un gradiente lineare. Nella regressione entrano solo i gradini con `0,05 ≤ y ≤ 0,95`: quelli saturi (blu pieno o carta) non vedono la differenza di esposizione e diluirebbero `U`.

In pratica `U` si stima con il modello fisico (M4). Un errore relativo di dose `δ` sposta un gradino di `Δy ≈ δ · s_i`, con sensibilità `s_i = (1 − p_i) · f'(p_i)`: la luce passa attraverso la pellicola (`1 − p`) e poi attraverso la pendenza della risposta. Con `δ = a + b·x` tra le due letture dello stesso gradino:

```
u_i = s_i · (a + b · Δx_i)        Δx_i = x_i^A − x_i^B; minimi quadrati sui gradini attivi
s̄   = mediana(s_i)                sensibilità di un gradino tipico
```

`a` è la differenza di dose tra la riga A e la riga B (gradiente verticale), `b` la pendenza della dose lungo x. Regredire `u` direttamente su `Δx` mescolerebbe le due cose: `s_i` non è simmetrico, e un gradiente orizzontale sposterebbe anche la media di `u`.

`NONUNIFORM_EXPOSURE` scatta se supera 0,03 almeno una delle tre stime, tutte in unità `y`:

```
gradiente laterale     |b| · L · s̄          L = larghezza della scala (metà dell'intervallo di Δx)
gradiente verticale    |a| · s̄              la riga A più o meno esposta della riga B
vignettatura           |c₂| · (L_s/2)²      c₂ = termine quadratico della parabola y(x) sulla striscia UNIFORMITY
                                            (x centrato, L_s = lunghezza della striscia): centro contro bordi
```

La scala doppia vede e annulla solo la componente **dispari** dell'errore d'esposizione lungo x (le due scale sono simmetriche rispetto al centro); un gradiente verticale compare come media di `u_i` diversa da zero; la vignettatura (componente **pari**) non è né annullata né vista da `U` (R-14). Per questo il foglio ha una striscia `UNIFORMITY` a mezzotono costante su tutta la larghezza: il suo profilo lungo x misura direttamente la componente pari.

---

## 3. Dalla scansione ai numeri

### 3.1 Geometria

1. Rilevare i 4 marker ArUco (`DICT_4X4_50`, lato 20 mm, R-03; ID 0-3 nel foglio v0, quattro ID propri per ogni versione successiva, ADR-002) sul canale con più contrasto (rosso per la cianotipia), dopo un filtro gaussiano di 0,085 mm e lo stiramento del contrasto ai percentili 0,5-99,5 %.
2. Calcolare l'omografia `H` dai **16 angoli** dei 4 marker (posizioni nominali in mm del layout → pixel), ai minimi quadrati (`cv2.findHomography`, metodo 0). Con i soli 4 centri l'omografia passerebbe esattamente per i punti e l'errore di riproiezione sarebbe sempre zero; con 16 angoli è sovradeterminata e l'errore misura davvero la qualità del rilevamento.
3. Ogni patch è un rettangolo nominale in mm → proiettato in pixel con `H`.
4. Controlli: errore di riproiezione medio < 0,5 mm; scala stimata (pixel per mm al centro del foglio, dallo jacobiano di `H`) coerente con i dpi dichiarati della scansione (±5 %); se il rilevamento riesce solo sull'immagine ribaltata → `FILM_FLIPPED`. In quel caso gli angoli trovati si riportano alle coordinate dell'immagine com'è salvata (`x → W − 1 − x`): lo specchio entra in `H` (determinante negativo) e le misure si fanno sulla scansione originale.
5. Fallback se i marker non si leggono: i **centri** dei 4 marker inseriti a mano (CLI `--corners`, poi clic nell'interfaccia), nell'ordine in alto a sinistra, in alto a destra, in basso a destra, in basso a sinistra della stampa tenuta con l'etichetta in alto. Con 4 punti l'omografia è esatta (`getPerspectiveTransform`) e l'errore di riproiezione non è definito. Se la stampa è specchiata (`--flipped`) il marker che appare in alto a sinistra è quello del progetto in alto a destra: l'ordine diventa ID 1, 0, 3, 2.

### 3.2 Campionamento della patch

Per ogni patch si usa la **ROI centrale** (default 60 % del lato, per evitare bordi, diffusione e fibre di bordo): il rettangolo della patch, ridotto attorno al centro **in mm**, si proietta con `H` e si prendono i pixel originali il cui centro cade nel quadrilatero (bordo compreso, nessun ricampionamento). Meno di 25 pixel → errore (risoluzione troppo bassa); ROI fuori dall'immagine → errore (scansione parziale).

```
m_i   = mediana(ROI_i)                      # robusta a polvere e fibre
s_i   = 1.4826 · MAD(ROI_i)                 # deviazione standard robusta
n_i   = numero di pixel nella ROI
w_i   = n_i / max(s_i², s_floor²)           # peso per il fit (s_floor evita pesi infiniti)
```

`m` è espresso in `[0, 1]` (codice dello scanner diviso per il massimo, es. 65535). Default `s_floor = 1 / (255 · √12) ≈ 0,00113`: la deviazione standard dell'errore di quantizzazione di una scansione a 8 bit, cioè il rumore minimo credibile di una lettura. Provvisorio, da rivedere con le scansioni reali (R4).

Una patch è segnalata come **"contaminata"** (polvere, graffio, macchia) se:

- `s_i` > 3 volte la mediana delle `s` (con `s_floor` come minimo della mediana): zona disomogenea;
- oppure più del 2 % dei pixel della ROI dista dalla mediana più di `5 · max(s_i, s_floor)`.

Il secondo criterio serve perché MAD e mediana sono robusti **fino al 50 %** di pixel anomali: un graffio o una macchia su meno di metà della ROI non cambiano `s_i` (né, quasi, `m_i`), quindi il primo criterio da solo non li vede. Con rumore gaussiano la frazione di pixel oltre 5σ è circa 6·10⁻⁷.

La lettura contaminata resta nelle misure con **un quarto del peso** (`w_i ← w_i / 4`, valore provvisorio); l'utente può escluderla solo indicando una causa (stesso principio di CyanoLUT). Se più dell'1 % dei pixel della ROI vale 0 o il fondo scala, la lettura è segnalata come **"saturata"** (`clipped`): indizio di correzioni automatiche dello scanner (diagnosi `SCAN_AUTOCORRECTED`, M4).

La striscia `UNIFORMITY` si legge come **10 segmenti** uguali lungo x, ciascuno con la sua ROI centrale; la posizione `x` del centro di ogni zona si salva con la lettura (§2.4).

### 3.3 Canale e spazio di misura

| Spazio (`measurement.space`) | Formula | Uso |
|---|---|---|
| `red` (default cianotipia) | `m = R` (valore del canale rosso della scansione) | massimo contrasto per il blu di Prussia |
| `luma` | `m = 0.2126 R + 0.7152 G + 0.0722 B` su valori **linearizzati** | processi neutri/caldi (Pt/Pd, Van Dyke) |
| `lstar` | `m = L*/100` della luminanza lineare (`Yₙ = 1`) | confronti percettivi, ΔE |
| `density` | `m = −log10(max(r, 10⁻⁴))`, con `r` riflettanza **lineare** del rosso; `D = −log10(r / r_paper) = m − m_paper` | confronto con la letteratura (densità di riflessione) |

Linearizzazione **provvisoria** (finché R4 non dà un riferimento): decodifica sRGB (IEC 61966-2-1) dei valori dello scanner. `luma` la usa sempre; `lstar` e `density`, che dipendono molto più dalla linearizzazione, sono disponibili solo su richiesta esplicita (`--provisional-space`). Il file delle misure registra `linearization: none | srgb-provisional`. Le scansioni in scala di grigi danno lo stesso valore in tutti gli spazi basati sul rosso, con un avviso.

Attenzione: senza un riferimento noto la scansione del laboratorio è **codificata in gamma**, non lineare. Per `red` e `luma` il fit funziona lo stesso (serve solo la monotonia), ma la "linearità" dell'obiettivo dipende dallo spazio scelto. Per `density` e `lstar` serve linearizzare lo scanner (ricerca R4: carta grigia di riferimento scansionata insieme alla stampa).

### 3.4 Normalizzazione

```
y_i = (m_i − m_Dmax) / (m_paper − m_Dmax)
```

La formula vale in ogni spazio, con il segno giusto: in `density` la carta ha `m` **più basso** del Dmax, e il codice nega `m` prima di normalizzare (rapporto identico, ma i controlli "la carta è più chiara del Dmax" restano gli stessi). Se `REF_INK` non è più chiaro di `REF_DMAX` la stampa non ha contrasto e il fit si ferma con un messaggio.

`m_paper` è il riquadro `REF_PAPER` coperto dal cartoncino; se manca, o non era coperto, si usa `REF_INK` con avviso. In alternativa si può indicare un margine di carta coperto fuori dalla pellicola come rettangolo in mm nel riferimento del foglio (`--paper x,y,l,h`, valori negativi = fuori dalla pellicola): sostituisce il riquadro del foglio, e l'overlay di controllo lo mostra. Valori fuori da `[0,1]` di poco (rumore) vengono tagliati, di molto (> 0,05) generano un avviso di misura sospetta.

---

## 4. Tempo base (passo 3)

Il giudizio principale è **visivo**, sulle strisce asciutte (l'utente non ha uno scanner). `printlab basetime` è un aiuto opzionale da **una sola foto** del telefono (o da una scansione) delle strisce: nella stessa foto la luce è comune, quindi i confronti **relativi** tra strisce sono affidabili anche se i valori assoluti non lo sono (R-17). Il risultato è `trust: relative`: non produce profili né densità, e `measure` rifiuta le foto (`INPUT_IS_PHOTO`). La teoria è nel [capitolo 11](teoria/11-tempo-base.md).

### 4.1 Bande e zone di lettura

L'immagine, ritagliata sulla zona delle strisce (`--crop x,y,l,a` in pixel, oppure un ritaglio fatto prima), contiene `N = K + 1` bande: `K` strisce esposte ai tempi `t_k` e una striscia di carta mai esposta, prima o ultima (`--paper first|last`). Le bande sono affiancate da sinistra a destra (`horizontal`) o dall'alto in basso (`vertical`); i tempi si danno nell'ordine delle bande.

1. Profilo 1D: per ogni posizione lungo l'asse delle bande, la mediana del rosso lungo le strisce, smussata con una gaussiana di 0,02 bande.
2. Si parte da `N` bande uguali. Ogni confine si sposta sul massimo del modulo del gradiente entro ±15% della larghezza di banda.
3. Un confine tra due bande quasi uguali (differenza dei livelli < max(0,01; 4·σ del profilo)) non si vede: prende lo spostamento interpolato dei confini visibili.
4. Se un confine netto (tre volte sopra quella soglia) cade oltre ±15%, oppure ha un secondo massimo più alto del 60% del primo, si torna alle bande uguali e si segnala `PHOTO_GEOMETRY`.
5. ROI: il 60% centrale di ogni banda, nelle due direzioni. Un'anteprima PNG mostra bande e ROI in bianco e nero puri.

### 4.2 Lettura di una striscia

Sul rosso **codificato** (spazio `red`, §3.3, nessuna linearizzazione):

```
m_k    = mediana(ROI_k)
σ_m,k  = 1,4826 · MAD(mediane dei 4×4 blocchi della ROI) / √16      (minimo s_floor, §3.2)
d_k    = 1 - m_k / m_paper,k                    # quanto è blu: 0 = carta
σ_d,k  = √(σ_m,k² + σ_m,paper²) / m_paper,k     # ≈ √2 · σ_m / m_paper
σ_d    = mediana sulle strisce di σ_d,k
```

Le mediane dei blocchi vedono la stesura e la luce dentro la striscia, che sono correlate nello spazio: la loro dispersione regge la correlazione, quella dei pixel (gonfiata dalla trama della carta) no. Il rapporto `m_k / m_paper` annulla il guadagno dell'esposizione automatica e del bilanciamento del bianco.

**Carta locale** (`--paper-edge start|end`): una fascia in testa (o in fondo) a tutte le strisce, coperta per tutto il tempo, lunga il 15% della striscia. Allora `m_paper,k` è la mediana della fascia della stessa striscia e il rapporto annulla il gradiente di luce **tra** le strisce. Senza fascia `m_paper,k = m_paper`, la striscia carta, per tutte.

### 4.3 Criterio

Con le strisce in ordine di tempo:

```
δ      = max(0,02; 3·σ_d)
d_max  = max d_k
t_base = min{ t_k : d_max - d_k ≤ δ }
```

È il "tempo minimo per il blu massimo" (R-07): il primo tempo che non si distingue dal massimo. Il tempo base non è definito in modo netto; `δ` ne fissa il margine.

**Equivalenza di δ.** Vicino alla Dmax della cianotipia (D 1,0-1,4 sopra la carta, carta ≈ 0,85 nel rosso), `δ = 0,02` nel rosso codificato vale circa 2 L* del rosso e **0,05-0,07 D**: il gradino "appena distinguibile" di Ware. In riflettanza lineare lo stesso numero varrebbe 0,09-0,22 D, troppo largo: per questo il criterio lavora sul valore codificato. Il report converte `δ` e il gradino `d_max - d_base` in densità con la decodifica sRGB (`linearization: srgb_approx`), **solo come informazione**:

```
D(d) = -log10( lin((1 - d) · m_paper) / lin(m_paper) ),   lin = decodifica sRGB (§3.3)
```

### 4.4 Controlli

Forma della curva (il tempo base si calcola comunque su `d_max`):

| Codice | Condizione | Che cosa dire |
|---|---|---|
| `BASETIME_NOT_REACHED` | `d_K - d_(K-1) > δ` | l'ultima striscia scurisce ancora: allungare i tempi |
| `BASETIME_ALL_SATURATED` | `t_base` è il primo tempo | già la prima striscia è al massimo: accorciare i tempi |
| `PHOTO_NONMONOTONIC` | dopo `t_base` la curva cala di più di `δ` rispetto al massimo raggiunto | ossidazione incompleta, riflessi, gradiente o tone mapping locale: il tool non sceglie |
| `BASETIME_TOO_EARLY` | senza perossido e meno di 24 h dal lavaggio | il blu non è ancora tornato (R-07) |

Foto (soglie iniziali, tarate sul simulatore `printlab.sim.striptest`):

| Codice | Condizione | Gravità |
|---|---|---|
| `PHOTO_CLIPPED` | in una ROI più dello 0,5% dei pixel di un canale è ≤ 1/255 o ≥ 254/255 | errore se è un riferimento carta, altrimenti avviso |
| `PHOTO_UNEVEN` | riferimenti carta (striscia carta e fasce coperte): `(max - min) / mediana > 3%` | errore oltre l'8% |
| `PHOTO_SINGLE_PAPER` | un solo riferimento carta: l'uniformità non si può controllare | nota |
| `PHOTO_EXPOSURE` | `m_paper < 0,35` oppure `> 0,97` | avviso |
| `PHOTO_NOISY` | `σ_d > 0,02/3`: il rumore allarga `δ` oltre il minimo | avviso |
| `PHOTO_GLARE` | più del 2% dei pixel di una striscia sopra `m_paper + 3·s_paper` | avviso |
| `PHOTO_SMALL_ROI` | una ROI sotto i 2000 pixel | avviso |
| `PHOTO_GEOMETRY` | bordi delle strisce non trovati (§4.1) | avviso |
| `PHOTO_HDR` | EXIF `CustomRendered` ∈ {2, 3, 7} oppure `CompositeImage` ∈ {2, 3} | avviso |
| `PHOTO_8BIT` | file a 8 bit | nota |

Con un errore il tempo base non si salva nel manifest (`--save`). Con avvisi sulla foto il tool ripete le istruzioni di scatto (R-17, decisione 8).

### 4.5 Fit di saturazione (indicativo)

`d(t) = d_∞ (1 - e^(-t/τ))`, ai minimi quadrati pesati, è disegnato tratteggiato nel report come aiuto per l'occhio: non entra nel criterio e `τ` non si riporta. Con l'auto-mascheratura (il blu già formato scherma lo strato sotto) la coda reale è più lunga di un'esponenziale, che tende a dare `τ` troppo corto e `d_∞` troppo basso (R-07).

---

## 5. Stima della risposta `f`

### 5.1 Regressione isotonica pesata (PAVA)

Dati `(p_i, y_i, w_i)`, si cerca la sequenza non decrescente `ŷ` che minimizza `Σ w_i (y_i − ŷ_i)²`.
Algoritmo Pool Adjacent Violators: si scorrono i punti; quando un blocco viola la monotonia lo si fonde con il precedente sostituendolo con la media pesata. Complessità O(N). Implementazione propria (≈ 20 righe) per evitare la dipendenza da scikit-learn; test di confronto con `sklearn.isotonic` solo in sviluppo.

### 5.2 Interpolazione monotona (PCHIP)

`f(p) = PCHIP(p_i, ŷ_i)` (Fritsch-Carlson, `scipy.interpolate.PchipInterpolator`): continua, monotona dove i dati sono monotoni, senza oscillazioni. I tratti piatti di `ŷ` restano piatti.

Precisazioni (R-05):
- prima del PAVA le letture con lo stesso `p` (es. scala doppia A/B) si uniscono in un nodo: media pesata, pesi sommati. PCHIP non accetta nodi duplicati;
- fuori dall'intervallo dei nodi `f` è **costante** (valore del nodo estremo): nessuna estrapolazione polinomiale.

### 5.3 Plateau

`σ` è il rumore di **una lettura** di gradino, in unità `y`: quanto cambierebbe la lettura stampando e misurando di nuovo lo stesso valore. Non è il rumore dei pixel `s_i`: la mediana di migliaia di pixel è molto più stabile di un pixel, e usare `s_i` (decine di volte più grande) farebbe vedere plateau dove la stampa distingue benissimo i gradini.

Con la scala doppia ogni gradino è stampato e letto due volte, lontano sul foglio, e la differenza `u_i = y_i^A − y_i^B` contiene stesura, carta, grana e scansione. La parte sistematica è la lampada: una dose che cambia lungo x di `ΔE ∝ Δx` sposta il tono di

```
Δy ≈ k · Δx_i · (1 − p_i) · f'(p_i)        (la dose passa attraverso la pellicola: 1 − p, poi la pendenza della risposta)
```

per cui si stima, sui gradini con `0,05 ≤ y ≤ 0,95`:

```
z_i = (x_i^A − x_i^B) · (1 − p_i) · f'(p_i)       f' dalla risposta stimata (§5.2), differenze centrali
r_i = u_i − (a + b·z_i)                           regressione lineare: toglie offset e lampada
σ   = max( 1,4826 · MAD(r_i) / √2 ,  s_floor / (m_paper − m_Dmax) )
```

(`/√2` perché la differenza di due letture ha varianza `2σ²`; `s_floor` della §3.2). Servono almeno 5 coppie; senza scala doppia si ripiega su `σ = mediana(s_i) / (m_paper − m_Dmax)`, molto prudente, e il report indica quale stima ha usato. Un tratto tra due gradini è **non separabile** se

```
ŷ_{i+1} − ŷ_i < k · σ        (k = 2 default)
```

Un **plateau** è una sequenza di ≥ 2 tratti non separabili consecutivi.
Interpretazione nel report (coerente con il documento Notion):

- plateau verso il **blu** (p piccoli): le zone più trasparenti sono sovraesposte → codici sprecati; se coprono > 15 % del range: "riduci l'esposizione o rivedi il tempo base";
- plateau verso il **bianco** (p grandi): più densità d'inchiostro di quanta ne serva → codici sprecati, di norma innocuo;
- plateau **in mezzo**: anomalia di misura o di stampa → ripetere.

La curva non "inventa" separazione dove non c'è: nei plateau l'inversa salta il tratto, e il report lo dice.

### 5.4 Controlli di catena

| Controllo | Condizione | Messaggio |
|---|---|---|
| Blocco UV insufficiente | `y(REF_INK) < 1 − 0.03` cioè l'inchiostro massimo non arriva al bianco carta | "La pellicola non protegge abbastanza le luci: la curva non può restituire il bianco." |
| Dmax incoerente | `m(p=0 della scala)` (media pesata A/B) diverso da `m_Dmax` oltre `3 · mediana(s_i)` | "La zona trasparente della scala non corrisponde al riferimento: controlla esposizione/contatto." |
| Gamma utile | `ŷ_max − ŷ_min` | numero riportato; se < 0,8 → avviso |
| Riferimento carta esposto | `REF_PAPER` più vicino a `REF_DMAX` che a `REF_INK` (§3.4) | `PAPER_REF_EXPOSED`: il cartoncino non c'era; si normalizza su `REF_INK`, e il blocco UV non si può verificare (`UV_BLOCK_UNVERIFIED`, nota) |
| Lettura fuori scala | `y_i` grezzo fuori da `[−0,05; 1,05]` | `READING_OUT_OF_RANGE`: misura sospetta (§3.4) |
| Scansione corretta | un riferimento saturo, o il riferimento più chiaro ≥ 0,995 o il più scuro ≤ 0,005 del fondo scala (spazi `red`, `luma`, `lstar`) | `SCAN_AUTOCORRECTED`: livelli automatici dello scanner |

Per Dmax la soglia usa il rumore dei pixel, non il `σ` della §5.3: le due zone hanno forma e bordi diversi (sfocatura del contatto), e una soglia di pochi millesimi segnalerebbe differenze innocue.

---

## 6. L'obiettivo `g`

Default: **lineare nello spazio di misura scelto**, `g(p) = p`.
Opzioni (parametro `target`):

```
lineare:          g(p) = p
gamma:            g(p) = p^γ                              (γ < 1 schiarisce i mezzitoni, γ > 1 li scurisce)
range ridotto:    g(p) = y_lo + (y_hi − y_lo) · p        (per non usare gli estremi più instabili)
```

Nota: un obiettivo "lineare" in `red` non è percettivamente uniforme. Per scegliere il default definitivo vedi ricerca R6 (confronto lineare-in-`red` vs lineare-in-`L*` su stampe reali).

---

## 7. Inversione e LUT

### 7.1 Inversione numerica

1. Campionare `f` su griglia densa `q_k = k/(K−1)`, `K = 4096`.
2. Rendere la sequenza strettamente crescente: `F_k = max_{j≤k}(f(q_j)) + k·ε`, `ε = 10⁻⁹` (prima il massimo cumulativo, poi `ε`; il prototipo fa il contrario, con lo stesso risultato su dati monotoni).
3. `c(p) = interp(g(p), F, q)` con `g(p)` tagliato in `[F_0, F_{K−1}]`.

Round-trip verificato nel prototipo: errore massimo `4·10⁻⁶` su una funzione nota.

### 7.2 LUT

La curva si salva come LUT 1D da 4096 campioni (`c(q_k)`) nel profilo JSON. Applicazione a un'immagine a 16 bit: interpolazione lineare sulla LUT (`np.interp`), poi quantizzazione a 16 bit.

### 7.3 Livelli utili

Dopo la correzione non tutti i livelli d'ingresso producono livelli d'uscita distinti. Metrica nel report:

```
livelli_utili_8bit = | unique( round(255 · c(k/255)) ) |
```

Nel prototipo, su una catena con plateau marcato, solo **153 livelli su 256** restano distinti → a 8 bit c'è rischio di posterizzazione. Per questo la pipeline resta a 16 bit fino al file finale.

---

## 8. Iterazioni (raffinamento)

Dopo aver stampato con la correzione `c₁`, la catena "corretta" ha risposta `f₁(p) = f(c₁(p))`. Misurandola si calcola

```
c₂ = f₁⁻¹ ∘ g
```

e la correzione totale è

```
c_tot(p) = c₁( c₂(p) )        ← prima c₂, poi c₁
```

Dimostrazione: `f(c_tot(p)) = f(c₁(c₂(p))) = f₁(c₂(p)) = g(p)`.

Verifica numerica nel prototipo (prima stima grossolana a 6 gradini, poi rifinitura a 21):

| Composizione | MAE | errore max |
|---|---|---|
| `c₁(c₂(p))` (corretta) | 0,006 | 0,015 |
| `c₂(c₁(p))` (ordine sbagliato) | 0,018 | 0,046 |

Il tool salva le correzioni come **catena** (`parent_profile` + LUT locale) e anche la LUT composta, così ogni passo resta tracciabile.

**Criterio di arresto.** Iterare solo se l'errore supera il rumore: se `max|e_i| < 3σ` la catena è già al limite di misura e un'altra iterazione aggiunge solo rumore (nel prototipo, alla seconda iterazione l'errore non scende: 0,009 → 0,013 con σ = 0,006).

In Print Lab (`printlab refine`, `calibrate/verify.py`):

- `f₁` si stima dalla scala del foglio `vN` misurata con i valori `p` **di progetto** (il layout conserva anche `p_written = c₁(p)`, ma il fit usa `p`); `c₂` è la sua inversione contro lo stesso obiettivo `g` del profilo padre.
- Il profilo raffinato `cal-01-vN` ha `parent` = profilo stampato, `lut` = `c₂`, `lut_composed` = `c_tot`. Il negativo riceve sempre `lut_composed` quando c'è.
- `refine` rifiuta se `max|e_i| < 3σ` sulla scala corretta (si forza con `--force`).
- Nel laboratorio virtuale (scenario `shape-drift`: tra v0 e v1 i mezzitoni scuriscono, gli estremi restano): v1 ha MAE 0,036 e E_max 0,057 (da raffinare), v2 con `c_tot` ha MAE 0,0006 e E_max 0,002.

---

## 9. Metriche di qualità

Per una scala misurata contro l'obiettivo:

```
e_i      = y_i − g(p_i)
MAE      = mean |e_i|
E_max    = max |e_i|
RMS      = sqrt(mean e_i²)
separabili = #{ i : y_{i+1} − y_i ≥ 2σ }         (gradini distinguibili, su N−1)
uniformità = CV(y_{i+1} − y_i)                    (coefficiente di variazione dei passi)
```

Valori indicativi di accettazione per il profilo v1 (da confermare con dati reali, ricerca R6): `E_max ≤ 0,05`, `MAE ≤ 0,02`, separabili ≥ 18/20, nessun plateau centrale.
Con lo spazio `lstar` si riporta anche `ΔE*` (solo ΔL*, la tinta non si corregge).

### 9.1 La decisione della verifica (passo 9b)

Si confrontano due stampe misurate contro lo stesso obiettivo `g`: la prima (v0, senza curva) e quella corretta (vN, stampata con la curva del profilo). L'errore misurato della corretta è l'errore della catena corretta.

**Estremi invariati** (criterio 2 della pagina Notion 06). Con `span = m_paper,0 − m_Dmax,0` della prima stampa (col segno di §3.4):

```
Δ_Dmax  = (m_Dmax,N  − m_Dmax,0)  / span        positivo = blu più chiaro
Δ_paper = (m_paper,N − m_paper,0) / span
estremi ok  ⇔  |Δ_Dmax| ≤ τ  e  |Δ_paper| ≤ τ,     τ = max(0,03; 3σ)
```

`σ` è il maggiore dei due rumori di misura (§5.4). 0,03 della scala corrisponde a circa un gradino di una scala a 31: valore **provvisorio**, tarato sul laboratorio virtuale (scenario `lamp-drift`, dose × 0,85: Δ_Dmax = +0,17). Il confronto è alla pari solo se le due stampe sono scansionate nella stessa sessione: per questo `verify --rescan-v0` misura la riscansione della prima stampa fatta insieme alla corretta.

**Esito**, nell'ordine:

1. `recheck-exposure` se gli estremi sono cambiati, o se la scala corretta ha un plateau al blu o alla carta: è cambiata la catena, e una nuova curva correggerebbe un problema che non è della curva. Diagnosi `EXTREMES_CHANGED`.
2. `accepted` se la scala corretta rispetta le soglie di §9 (`ACCEPT_REAL`: MAE ≤ 0,02, E_max ≤ 0,05, separabili ≥ 90 %) e non ha plateau.
3. altrimenti `refine` (§8). Se già `max|e_i| < 3σ` si aggiunge `NOISE_LIMITED`: il residuo non si distingue dal rumore, prima di raffinare si ripete la scansione o si controlla la stesura.

In più `NOT_IMPROVED` se `MAE_N ≥ MAE_0`: la curva non corrisponde più alla catena.

I criteri 3 (la foto corretta è migliore, giudizio dell'utente) e 4 (diario completo) li controlla `promote`, che porta il profilo ad `accepted` solo con una verifica `accepted` **dello stesso profilo e della stessa curva** (id del profilo e hash dei valori di `c_tot`, che non cambia con lo stato; la si cerca in tutti gli esperimenti), l'opzione `--photo-ok` e tutti i campi della catena compilati.

### 9.2 Cambio carta

Si stampa la pellicola corretta che si ha già (foglio vN) sulla carta nuova, dopo aver rifatto il tempo base con quella carta (§4). La normalizzazione di §3.4 usa carta e blu pieno della stessa stampa, quindi un Dmax diverso si assorbe da solo: conta la **forma** della risposta.

```
keep             ⇔  la scala sulla carta nuova rispetta le soglie di §9 e non ha plateau
new-calibration  altrimenti
Δ_Dmax,carta = (m_Dmax,nuova − m_Dmax,vecchia) / span_vecchia     solo informativo
```

Con `keep` il tool scrive un profilo derivato in bozza: `lut` = identità, `lut_composed` = la curva del profilo di partenza, `parent` = profilo di partenza, `chain.paper` = carta nuova e `chain.exposure_s` = il tempo base trovato con quella carta (`--exposure-s`; senza, resta da compilare). Ogni profilo dichiara la sua catena (CLAUDE.md). La prova stessa è la verifica della curva sulla carta nuova: `promote` la accetta come prova per il profilo derivato, mai la verifica del profilo di partenza sulla carta vecchia. Carta e tempo sono del profilo derivato; gli altri campi della catena vengono dal diario. Nel laboratorio virtuale: carta B con Dmax più chiaro e stessa forma (`paper-b`) → `keep`, MAE 0,018; carta B più morbida (`paper-b-soft`) → `new-calibration`, MAE 0,11.

---

## 10. Esportazioni

Ogni file esportato contiene **`c`**, la curva sul positivo: ingresso `p`, uscita `p'`. Nel programma di destinazione la curva si applica al positivo, **poi** si inverte e si specchia (§1). Non si esporta mai `1 − c(p)`. Un manifest accompagna ogni esportazione: profilo e stato, catena, hash della curva e dei file, errore dichiarato di ogni file (R2).

### 10.1 Photoshop `.acv`

Formato binario, tutti i valori `uint16` big-endian:

```
version = 4, count = 4
per ogni curva:  npoints, poi npoints coppie (uscita, ingresso) in 0..255
curva 1 = c (master: vale anche per un documento in scala di grigi), curve 2-4 = identità (0,0) (255,255)
```

Al massimo **14 punti** per curva, estremi compresi (limite dell'interfaccia di Photoshop). Photoshop ricostruisce la curva con una **spline cubica naturale** per i punti (derivata seconda nulla agli estremi, costante fuori dal primo e dall'ultimo punto), tagliata a 0..255: è il modello del DNG SDK di Adobe e dei lettori aperti (R2).

Scelta dei punti, sui valori interi `x ∈ {0..255}` e `y = round(255 · c(x/255))`:

```
P = {(0, y₀), (255, y₂₅₅)}
ripeti finché |P| < 14 e E(P) > 0,5:
    aggiungi il punto (x, y_x) con x = argmax |S_P(x) − 255 · c(x/255)|
E(P) = max_x |S_P(x) − 255 · c(x/255)|       (in livelli su 255)
```

dove `S_P` è la spline naturale per i punti di `P`, tagliata a [0, 255]. Fra i punti candidati si prende il primo, in ordine di errore, che lascia `S_P` monotona su 0..255; se nessuno la lascia monotona si aggiunge comunque il peggiore, perché un punto successivo può raddrizzarla. Alla fine si scrive l'ultimo insieme `P` con `S_P` monotona, rifinito con una ricerca locale che sposta i punti interni di ±1 finché `E` scende: un `.acv` non monotono non esce mai. `E` è l'errore dichiarato: va nel manifest e nel terminale.

### 10.2 GIMP

Preset nativo di Curve (testo `GimpConfig`), canale `value` con curva `free` di **256 campioni** `c(i/255)`, `i = 0..255`; GIMP interpola linearmente fra i campioni. Lo spazio di lavoro va dichiarato: GIMP 3 `(trc non-linear)`, GIMP 2.10 `(linear no)`, cioè la curva di tono dell'immagine (per un file sRGB, quella di `p`). Due file, uno per versione. GIMP 3.2 legge anche l'`.acv`, ma lo ricostruisce con tratti di Bezier e non con la spline naturale.

### 10.3 `.cube`

Cube LUT Specification 1.0: testo ASCII, righe separate da LF, numeri `%.6f` in [0, 1], intestazione con commenti `#`, `TITLE` e dimensione, niente `DOMAIN_*` (default 0..1).

- **1D**, `LUT_1D_SIZE 4096`: riga `k` = `c(k/4095)` ripetuto su R, G, B.
- **3D**, `LUT_3D_SIZE 65`, per i programmi che accettano solo il 3D: riga `(r, g, b)` = `(c(r/64), c(g/64), c(b/64))`, con il rosso che varia più in fretta. Applica `c` a ogni canale: su un grigio (R = G = B) l'interpolazione trilineare o tetraedrica si riduce a quella lineare fra i nodi della diagonale, e l'uscita resta grigia.

Errore dichiarato: `max_x |L(x) − c(x)|` su 65 536 valori di `x`, con `L` l'interpolazione lineare fra i nodi, in codici a 16 bit. Oltre 257 codici (un livello a 8 bit) l'esportazione avverte e indica il valore di `p` dove l'errore è massimo: succede con la 3D quando la curva piega di colpo agli estremi (un plateau).

### 10.4 CSV

Due file: la LUT (`p, c(p)`, 256 righe) e le letture del profilo, una riga per gradino e scala (`gradino, scala, p, m, s, y, peso, flag`). Separatore virgola, punto decimale.

### 10.5 Effetto sulla stampa

L'errore di un formato è nel valore scritto; quello che conta è il tono stampato. Con la risposta `f` misurata sul foglio da cui nasce il profilo (§5, sui valori scritti):

```
E_stampa = max_p | f(ĉ(p)) − f(c(p)) |        ĉ = la curva come la disegna il programma
```

su 256 valori per l'`.acv`, su 65 536 per le LUT. Dove `f` è piatta (un plateau) anche un errore grande nel valore scritto non cambia la stampa; dove `f` è ripida un errore piccolo sì. `E_stampa` va nel manifest e nel terminale accanto all'errore del formato, e si confronta con la soglia di accettazione `E_max` (§9). Sotto 0,005 è trascurabile: è sotto il rumore di una lettura. Per un profilo raffinato (§8) le letture sono state fatte attraverso la curva del genitore e da sole non danno `f`: `E_stampa` non si calcola.

---

## 11. Anteprima di stampa (soft proof)

Dalla scansione **RGB** della stampa di calibrazione si costruisce una tabella colore `C(p')`: per ogni gradino il colore mediano delle due scale, in **CIELAB D50**. Il colore RGB `v` della scansione diventa luce lineare con il profilo incorporato (§13.1); senza profilo si assume sRGB e lo si scrive nel manifest. Poi:

```
XYZ_D50 = M_D50 · ℓ          M_D50: coloranti del profilo (già adattati a D50); per sRGB senza
                              profilo, la matrice sRGB → XYZ D65 seguita da Bradford D65 → D50
L* = 116 f(Y/Y_n) − 16,  a* = 500 (f(X/X_n) − f(Y/Y_n)),  b* = 200 (f(Y/Y_n) − f(Z/Z_n))
f(t) = ∛t  se t > ε,  altrimenti (κ t + 16) / 116          ε = 216/24389,  κ = 24389/27
bianco (X_n, Y_n, Z_n) = D50 = (0,96422; 1; 0,82521)
```

Per un pixel del positivo `p`:

```
colore_previsto = C( c(p) )      interpolazione lineare in Lab fra i due gradini vicini a c(p)
```

dove la tabella è indicizzata dal valore **scritto** nel gradino (`p' = p` per il foglio v0, `p' = c(p)` per un foglio corretto). Per lo schermo: Lab D50 → XYZ D50 → Bradford D50 → D65 → sRGB lineare, taglio a [0, 1], codifica sRGB; si conta la quota di pixel tagliati.

L'anteprima mostra **come uscirà la stampa con quella catena**, colore della carta incluso. È etichettata «Anteprima simulata, non colorimetrica» finché lo scanner non è caratterizzato (R12).

---

## 12. Estensioni future (non nella v1)

### 12.1 Negativi colorati (metodo a tinta, ispirato a PDN)

Il negativo non è grigio ma una tinta `κ` (RGB) scalata: `RGB_file = 1 − (1 − κ) · (1 − n)` (con `n` in [0,1] come in §1: `n = 0` inchiostro massimo → tinta `κ`; `n = 1` → bianco). Una griglia di tinte stampata e esposta al tempo base individua la tinta che porta `REF_INK` esattamente al bianco carta con il minimo di inchiostro. Il brevetto US7085490 risulta scaduto (2024): idea utilizzabile, da riscrivere senza copiare materiali di terzi (R10).

### 12.2 Linearizzazione di curve QuadToneRIP (`.quad`)

Se un giorno si stampa in proprio con Epson + QTR, la correzione non si applica all'immagine ma all'ingresso di ogni canale d'inchiostro della curva `.quad` (256 valori per canale):

```
quad_k_new(v) = quad_k_old( h(v) )
```

dove `h` è la stessa `c` riscritta nella convenzione d'ingresso di QTR (quale valore d'ingresso corrisponde al nero, se QTR riceve il positivo o il negativo). Questa convenzione va stabilita in R11 prima di scrivere codice: un errore qui inverte la correzione.

### 12.3 Pt/Pd e sovrastampa

Stessa matematica con `space = luma` o `lstar` e profili separati. Per la sovrastampa cianotipia-su-palladio servono due curve con lo stesso registro geometrico (spec 05, Layer Lab).

---

## 13. Dalla foto al positivo, dal positivo al negativo (M5)

### 13.1 Interpretare i numeri del file

Un pixel della foto è una terna di codici `v = (v_r, v_g, v_b)` in `[0, 1]` (o un solo `v` in scala di grigi). Per sapere quanta luce rappresentano serve il **profilo colore** del file:

- **profilo ICC matrice/TRC** (sRGB, Adobe RGB, Display P3, ProPhoto, Gray Gamma): ogni canale ha una curva di tono `TRC_k` e un colorante `(X_k, Y_k, Z_k)` in D50. La luce lineare del canale è `ℓ_k = TRC_k(v_k)`; le curve sono di tipo `curv` (identità, gamma `v^γ`, tabella interpolata linearmente) o `para` (funzioni 0-4 della specifica ICC.1:2010, tabella 68);
- **nessun profilo**: si assume sRGB, `ℓ = sRGB⁻¹(v)` con la formula IEC 61966-2-1 (sotto), e lo si annota nel manifest;
- profili basati su tabelle (`A2B0` senza matrice), spazi CMYK o Lab: rifiutati, con l'invito a convertire la foto nell'editor.

### 13.2 Mixer monocromatico

```
Y = w_r ℓ_r + w_g ℓ_g + w_b ℓ_b          w_k ≥ 0,  w_r + w_g + w_b = 1
```

I pesi si normalizzano a somma 1, così il bianco resta bianco e ogni grigio neutro (`ℓ_r = ℓ_g = ℓ_b`) resta identico qualunque siano i pesi. Default: la luminanza, cioè la riga `Y` dei coloranti del profilo (per sRGB senza profilo: Rec.709, `0,2126 · 0,7152 · 0,0722`). Pesi diversi agiscono sui canali lineari **della foto** (sui suoi primari) e imitano i filtri colorati del bianco e nero: `1,0,0` schiarisce i rossi e scurisce il cielo.

### 13.3 Codifica del positivo

```
p = sRGB(Y) = 12,92 Y                    se Y ≤ 0,0031308
            = 1,055 Y^(1/2,4) − 0,055    altrimenti
```

Il positivo è la luminanza codificata con la curva sRGB: per un file sRGB un grigio neutro mantiene esattamente il suo valore (`p = v`), e i passi di `p` sono vicini a passi uguali di chiarezza percepita (come `L*`). La curva di correzione tratta `p` come "il tono che la stampa deve avere, misurato come nella calibrazione": con l'obiettivo lineare, il gradino `p` della scala deve dare `y = p` nello spazio di misura (§3.3-3.4).

### 13.4 Ricampionamento

Il ritaglio e il cambio di dimensione si fanno su `Y` (luce lineare), poi si codifica: rimpicciolendo, media sull'area (`INTER_AREA`), che conserva la luce media di trame fini; ingrandendo, bicubica con taglio a `[0, 1]`. Le stesse regole valgono per la foto di prova del foglio di calibrazione, così foto di prova e negativo della stessa foto coincidono. La **risoluzione effettiva** è `ppi_eff = larghezza_ritaglio_px × ppi / larghezza_immagine_px`; sotto `ppi / 2` il manifest avverte che la foto viene ingrandita più di 2×.

### 13.5 Il negativo

- **Dimensione fisica**: il riquadro richiesto `B_w × B_h` mm. Con `fit` (default) la foto intera vi entra, `s = min(B_w / W, B_h / H)` mm per pixel della foto; con `fill` (`--crop`) l'immagine è esattamente `B_w × B_h` e la foto si ritaglia al centro alla stessa proporzione. Ogni lato in pixel è `round(mm / 25,4 × ppi)` (§1.4), e l'immagine parte da un pixel intero: le sue dimensioni fisiche reali sono `px / ppi × 25,4` e sono scritte nel manifest.
- **Tela**: margini di 10 mm a `p = 1` (bianco carta: inchiostro pieno sulla pellicola), allargati se striscia o etichetta sono più larghe dell'immagine.
- **Striscia di controllo**: 11 gradini `p_i = round(255 · i/10)/255`, **tonali**: ricevono la curva come la foto. Con la catena per cui la curva è stata fatta, il gradino `i` stampato deve misurare `g(p_i)`: confrontata con quella della stampa precedente, la striscia mostra subito se la catena è cambiata.
- **Etichetta** (nome della foto, profilo e stato, dimensioni, ppi, bit, data, hash breve della foto) e cornice della striscia: `p = 0` o `p = 1`, mai curva (§2.2).
- Poi la pipeline di §1: `p → c(p)` sulle zone tonali `→ n = 1 − p' →` specchio `→` 16 bit.

---

## 14. Anteprima a schermo e coordinate (M8)

Le anteprime dell'interfaccia servono agli occhi, mai ai calcoli: le misure e i file usano sempre i dati a piena risoluzione e a 16 bit. Teoria: [`teoria/14-vedere-a-schermo.md`](teoria/14-vedere-a-schermo.md).

### 14.1 Riduzione

Un'immagine `W × H` si riduce in modo che il lato lungo sia al più `L` px (default `L = 1400`, sotto i 1460 px oltre i quali Streamlit ricampiona da sé):

```
k = max(1, max(W, H) / L)          fattore di riduzione (mai ingrandire)
w = round_half_up(W / k),  h = round_half_up(H / k)
```

Ogni pixel dell'anteprima è la **media d'area** dei pixel che copre (`INTER_AREA`), calcolata in `float32` sui valori del file. Il fattore reale per asse è `W / w` e `H / h`. Si usa quello, non `k`, per tornare alle coordinate del file.

### 14.2 Quantizzazione per lo schermo

```
v = q / (2ᵇ − 1)              valori del file (b = 8 o 16)
q₈ = round_half_up(255 · v)   nessuno stretch, nessuna curva
```

L'anteprima mostra i valori scritti nel file, non una versione "migliorata". Un valore a 16 bit multiplo di 257 torna esattamente al codice a 8 bit di partenza (§2.1, `65535 = 255 · 257`). Unica eccezione: l'overlay di controllo della misura (§3) allarga i livelli fra i percentili 0,5 e 99,5 per rendere visibili le zone. È un'immagine di controllo e lo dichiara.

### 14.3 Dal clic al pixel

Le coordinate di un pixel si riferiscono al suo **centro**: il pixel `(i, j)` copre `[i − ½, i + ½] × [j − ½, j + ½]`. Un clic nel punto `(x_d, y_d)` di un'immagine mostrata a `w_d × h_d` px (dopo un eventuale ridimensionamento del browser), che rappresenta una zona del file larga `W × H` px con origine in `(x₀, y₀)`:

```
x = x₀ + (x_d + ½) · W / w_d − ½
y = y₀ + (y_d + ½) · H / h_d − ½
```

Per l'anteprima intera `x₀ = y₀ = 0`. Per un ritaglio a piena risoluzione `(x₀, y₀)` è il suo angolo e `W × H` la sua dimensione. La formula è esatta per ogni rapporto di scala e manda il centro del pixel dell'anteprima nel centro dell'area che riassume.

### 14.4 Errore di un clic

Un clic è preciso al mezzo pixel mostrato. Nel file:

```
e_px = ½ · W / w_d           e_mm = 25,4 · e_px / dpi
```

Esempio: una scansione A4 a 600 dpi (4961 px di larghezza) mostrata a 1000 px dà `e_px ≈ 2,5` px, cioè `e_mm ≈ 0,10` mm. Su un ritaglio mostrato 1:1 l'errore scende a mezzo pixel della scansione (0,02 mm). Con 4 centri l'omografia passa esattamente per i punti dati (§3.1, punto 5): l'errore dei clic si trasferisce alle zone, senza essere rilevato. Le zone usano il 60 % centrale della patch (§3.2), quindi errori di qualche decimo di mm non le portano fuori dal gradino; il controllo resta l'overlay.
