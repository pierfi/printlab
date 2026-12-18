# 14 · Vedere a schermo

L'interfaccia (`printlab ui`) mostra scansioni, foto e negativi in una pagina del browser. Quello che si vede non è il file: è una versione più piccola e a 8 bit, fatta per gli occhi. Questo capitolo spiega come si riduce un'immagine senza inventare trame, perché l'anteprima non "migliora" i valori, che cosa lo schermo non può mostrare, e come un clic sull'anteprima diventa un punto preciso della scansione. Le formule sono in MATH §14.

## L'anteprima non è il file

Una scansione A4 a 600 dpi misura 4961 × 7016 pixel e ha 65 536 livelli per canale (16 bit). Uno schermo ne mostra al più qualche migliaio per lato e 256 livelli (8 bit). Per vederla intera bisogna rimpicciolirla di circa 5 volte e portarla a 8 bit.

La regola è una sola: **l'anteprima serve agli occhi, mai ai calcoli**. Le misure, le curve e i file per il laboratorio usano sempre i dati a piena risoluzione e a 16 bit. Un clic sull'anteprima indica un punto, poi si torna alla scansione originale; un errore nell'anteprima può rendere un'immagine brutta da vedere, non sbagliare una misura.

## Rimpicciolire un'immagine: campionamento e aliasing

Ridurre un'immagine di un fattore `k` vuol dire che ogni pixel dell'anteprima rappresenta un quadrato di `k × k` pixel del file. Per l'A4 a 600 dpi mostrato con il lato lungo a 1400 px:

```
k = max(1, max(W, H) / L) = 7016 / 1400 ≈ 5,01        anteprima 990 × 1400 px
```

Ci sono due modi di riempire quel pixel.

- **Decimazione**: si prende un pixel ogni `k` e si buttano gli altri. È il ridimensionamento al "vicino più prossimo". Un bilineare senza filtro (come `INTER_LINEAR` di OpenCV), rimpicciolendo più di 2 volte, usa solo i pixel attorno al punto campionato e si comporta quasi allo stesso modo.
- **Media d'area** (`INTER_AREA` di OpenCV): il pixel dell'anteprima è la media di tutti i pixel del quadrato che copre.

Il **teorema del campionamento** dice che, prendendo un campione ogni `k` pixel, si possono rappresentare solo i dettagli più larghi di `2k` pixel. I dettagli più fini non spariscono: si travestono da dettagli larghi che nell'immagine non ci sono. È l'**aliasing**: lo stesso effetto per cui nei film, campionata 24 volte al secondo, una ruota che gira veloce sembra ferma o girare all'indietro. Su una trama regolare si vede come **moiré**. La media d'area è un filtro: prima di campionare toglie (o attenua molto) quello che il campionamento non può rappresentare.

![Due ritagli di una scansione simulata a 600 dpi, mostrati senza stiramento dei livelli. Sopra: due gradini su carta da acquerello, con grana, una fibra e qualche granello di polvere; la decimazione lascia la grana dei singoli pixel e mostra la fibra sottile come un tratto spesso e scuro, la media d'area dà un grigio pulito e la fibra resta appena visibile. Sotto: righe sottili a passo 0,11 mm; la decimazione inventa bande orizzontali chiare e scure larghe circa 3 mm, la media d'area dà un grigio uniforme.](../img/ui-decimation.png)

I numeri del laboratorio virtuale, con `k = 5` (il caso dell'A4 a 600 dpi):

- **Grana della carta.** Sul gradino scuro il rumore (deviazione standard robusta, MATH §3.2) vale 5,9 livelli su 255 nel file, 6,4 con la decimazione, 2,4 con la media d'area. La decimazione tiene il rumore dei singoli pixel, la media d'area lo abbassa. Il tono medio cambia poco in tutti e due i casi (la media d'area lo conserva esattamente, la decimazione lo sposta di 0,7 livelli): una grana casuale aggiunge disordine, non sposta il tono. La polvere sì: un granello o una fibra più piccoli di `k` pixel, con la decimazione, o spariscono o diventano un pixel intero dell'anteprima, scuro come nel file; con la media d'area pesano per la parte di quadrato che coprono.
- **Trama fine.** Le righe sono quasi verticali e il loro passo, 2,5 px, sta esattamente due volte in `k = 5`. Ogni campione cade sulla stessa fase della riga: la decimazione vede un tono uniforme, ma sbagliato. L'inclinazione di 2° fa scorrere la fase lungo l'altezza, e il tono sbagliato diventa una serie di bande larghe circa 3 mm che nel file non esistono. Nelle bande l'anteprima decimata si allontana dalla luce media vera fino a 52 livelli su 255; su tutto il ritaglio il tono medio è più scuro di 4,5 livelli. La media d'area dà ovunque la media vera (errore sotto 0,01 livelli).

Qui il passo della trama divide `k` e la media d'area la cancella del tutto. Con un passo qualunque ne resta un'ombra molto attenuata: il quadrato è un filtro semplice, non ideale. Per guardare un'immagine basta.

Per questo Print Lab riduce sempre con la media d'area (MATH §14.1), come fa quando rimpicciolisce una foto per il negativo (capitolo 9, MATH §13.4). C'è però una differenza. Per il negativo la media si fa in luce lineare, perché quel file si stampa. L'anteprima fa la media dei valori del file così come sono codificati, perché deve mostrare il file, non la stampa. Su una trama fine di bianchi e neri l'anteprima risulta quindi un po' più scura di come l'occhio vedrebbe la stampa da lontano.

### Perché al massimo 1400 px

Il fattore `k` non si sceglie liberamente: lo decide lo spazio sullo schermo. Il lato lungo dell'anteprima è al più 1400 px per una ragione pratica. Streamlit, la libreria dell'interfaccia, ricampiona da sé ogni immagine più larga di 1460 px (il doppio della colonna più larga, per gli schermi ad alta densità), con un filtro bilineare, e se l'immagine è a colori la ricomprime in JPEG (R-13). Sarebbe un secondo ricampionamento, con un filtro che il tool non sceglie, sopra il primo; e il JPEG aggiunge blocchi e aloni ai bordi netti, come quelli dei marker. Stando sotto quel limite l'unica riduzione è quella del tool, con la media d'area, e il PNG arriva al browser senza perdite.

Resta un ultimo passaggio che il tool non controlla: il browser adatta l'immagine alla colonna della pagina (e agli schermi ad alta densità) con un filtro suo. Per questo il passaggio dal clic al pixel usa la larghezza **mostrata** `w_d`, non quella dell'anteprima.

## Da 16 a 8 bit per lo schermo

Il valore di un pixel, a 8 o a 16 bit, diventa un numero `v` fra 0 e 1, poi un codice a 8 bit:

```
v  = q / (2ᵇ − 1)
q₈ = round(255 · v)
```

Nient'altro: nessuno stiramento dei livelli, nessuna curva, nessuna correzione automatica. L'anteprima mostra i valori scritti nel file, anche quando sono "brutti", per esempio una scansione scura o un negativo con poco contrasto. È proprio quello che serve vedere. Un valore a 16 bit multiplo di 257 torna esattamente al codice a 8 bit di partenza, perché `65535 = 255 · 257` (capitolo 5): i gradini del foglio di calibrazione, scelti esattamente rappresentabili a 8 bit, compaiono a schermo con il loro codice esatto.

C'è una sola eccezione: l'**overlay di controllo** della misura, che disegna le zone misurate sopra la scansione. Lì i livelli si allargano fra i percentili 0,5 e 99,5, come per il rilevamento dei marker (capitolo 4): una stampa debole può avere carta e blu a pochi livelli di distanza, e senza stiramento le zone non si distinguerebbero. È un'immagine di controllo della geometria, non un'anteprima del file, e va letta così: i toni che mostra non sono quelli della scansione.

## Lo schermo non è calibrato

L'anteprima arriva al browser come PNG senza profilo colore. I browser, di norma, trattano un'immagine senza profilo come sRGB, e lo schermo su cui la si guarda di solito non è calibrato: luminosità, contrasto e bianco cambiano da un monitor all'altro, e con la luce della stanza.

Un'anteprima serve quindi a giudicare la **geometria** (dove sono i marker, se le zone cadono dentro i gradini, se la foto è tagliata bene) e i **toni grossolani** (una scansione bruciata, un negativo troppo chiaro). Non serve a giudicare un colore o una differenza di pochi livelli. È lo stesso limite dell'anteprima della stampa, che per questo si dichiara «non colorimetrica» (capitolo 13, [Perché «non colorimetrica»](13-esportare-la-curva.md#perché-non-colorimetrica)). Le differenze di tono si leggono nei numeri delle misure, non a occhio.

## Dal clic al pixel

Quando i marker non si leggono, i 4 centri si indicano con un clic (capitolo 4). Il browser restituisce le coordinate del punto cliccato nell'immagine **mostrata**, `(x_d, y_d)`, in pixel mostrati (di solito numeri interi). Bisogna portarle nel sistema della scansione.

### La convenzione del centro del pixel

Il pixel `(i, j)` di un'immagine ha il centro nel punto `(i, j)` e copre il quadrato da `i − ½` a `i + ½`. Con questa convenzione, che è quella di OpenCV e del resto di Print Lab, un pixel dell'anteprima che riassume i pixel del file da 0 a `k − 1` ha il centro nel centro di quell'area, cioè in `(k − 1)/2`, non in 0. Per un'immagine mostrata a `w_d` px che rappresenta una zona del file larga `W` px a partire da `x₀` (MATH §14.3):

```
x = x₀ + (x_d + ½) · W / w_d − ½
y = y₀ + (y_d + ½) · H / h_d − ½
```

Si legge in tre passi: `+ ½` va dal pixel mostrato al suo centro; `· W / w_d` cambia scala, dai pixel mostrati ai pixel del file, misurando dal bordo sinistro dell'immagine; `− ½` torna dalla convenzione "bordo" alla convenzione "centro" del file. Per l'anteprima intera `x₀ = y₀ = 0`; per un ritaglio `(x₀, y₀)` è il suo angolo in alto a sinistra.

**Esempio.** La scansione A4 a 600 dpi (4961 × 7016 px) è mostrata larga 1000 px. Un clic in `(412, 300)`:

```
W / w_d = 4961 / 1000 = 4,961
x = (412 + ½) · 4,961 − ½ = 2045,9
y = (300 + ½) · 4,961 − ½ = 1490,3
```

Senza i due `½` si otterrebbe `x = 412 · 4,961 = 2043,9`: il punto finisce sull'angolo dell'area invece che al centro, spostato di mezzo pixel dell'anteprima meno mezzo pixel del file, cioè di `(k − 1)/2` = 1,98 px della scansione (0,084 mm). È un errore sistematico, sempre nello stesso verso, grande quasi quanto l'incertezza del clic stesso.

![A sinistra: sei pixel di un'anteprima con k = 4 sopra la griglia dei pixel del file. I punti blu sono i centri delle aree, dove la formula manda ogni pixel mostrato; le croci arancioni sono dove li manderebbe la formula senza i due ½, sugli angoli; il quadrato evidenziato è l'incertezza di un clic, mezzo pixel dell'anteprima per lato. A destra: l'errore di un clic in mm in funzione della larghezza mostrata, per una scansione A4 a 600 dpi, con 0,105 mm a 1000 px e la linea di 0,021 mm del ritaglio 1:1.](../img/ui-click.png)

### Quanto è preciso un clic

Il browser non sa dove si è cliccato dentro il pixel mostrato: il punto vero può essere ovunque nel quadrato, fino a mezzo pixel mostrato dal centro. Nel file:

```
e_px = ½ · W / w_d          e_mm = 25,4 · e_px / dpi
```

Con l'A4 a 600 dpi mostrato a 1000 px: `e_px = ½ · 4,961 = 2,48` px, cioè `e_mm = 0,105` mm, un decimo di millimetro. Per affinare, dopo ogni clic l'interfaccia mostra un **ritaglio a piena risoluzione** attorno al punto: 81 × 81 pixel della scansione mostrati larghi 240 px, cioè ingranditi circa 3 volte. Lì `W / w_d = 81 / 240 ≈ 0,34`, meno di 1: il clic è più fine di un pixel della scansione, e l'errore resta sotto mezzo pixel, `25,4 · 0,5 / 600 = 0,021` mm (la linea "1:1" della figura è questo limite). A quel punto conta più quanto bene l'occhio trova il centro del marker che la precisione del clic. La formula è la stessa, con `(x₀, y₀)` uguale all'angolo del ritaglio.

### L'ordine dei 4 centri

I 4 centri si danno sempre nello stesso ordine: **in alto a sinistra, in alto a destra, in basso a destra, in basso a sinistra**, della stampa come appare, tenuta con l'etichetta in alto. "Come appare" conta quando la stampa è specchiata (pellicola appoggiata dal lato sbagliato): il marker che si vede in alto a sinistra è quello che nel progetto sta in alto a destra, e il tool scambia gli ID di conseguenza (MATH §3.1, punto 5; capitolo 4).

## Con 4 punti nessun numero vede l'errore

Un'omografia ha 8 incognite (capitolo 4). Ogni punto dà 2 equazioni, quindi 4 punti danno 8 equazioni in 8 incognite: il sistema ha una sola soluzione, e l'omografia passa **esattamente** per i 4 punti dati, qualunque essi siano. Non resta nessun residuo. Con i marker letti in automatico si usano i 16 angoli, il sistema è sovradeterminato e l'errore di riproiezione dice se i punti concordano. Con 4 clic invece un clic sbagliato produce un'omografia un po' sbagliata, senza che nessun numero lo segnali. Il controllo passa all'occhio, sull'overlay che disegna tutte le zone sulla scansione (capitolo 4, [Quando i marker non si leggono](04-marker-e-geometria.md#quando-i-marker-non-si-leggono)).

Quanto conta un clic sbagliato? Se un centro si sposta di `e` mm, l'omografia si deforma: le zone vicine a quell'angolo si spostano di quasi `e`, quelle lontane di meno, perché gli altri 3 angoli restano fermi. Sul foglio di calibrazione simulato, spostando di 1 mm il centro in alto a sinistra, il gradino più vicino si sposta di 0,91 mm e il più lontano di 0,13 mm.

Le finestre di misura usano il 60 % centrale di ogni gradino (MATH §3.2): su un gradino largo 9 mm restano 1,8 mm di margine per lato. Un errore di qualche decimo di millimetro, che è l'ordine di un clic sull'anteprima intera, non porta nessuna finestra fuori dal suo gradino; con l'affinamento sul ritaglio l'errore scende a centesimi. Un clic sbagliato di millimetri (il marker sbagliato, un punto fuori dal centro) si vede invece subito sull'overlay: le zone escono dai gradini, storte.

## Nel codice

- `printlab/preview.py`: anteprime a 8 bit (`reduce_area`, `to_uint8`, `preview8`), ritaglio a piena risoluzione (`crop8`), anteprime di file e scansioni.
- `printlab/core/units.py`: `preview_size` (dimensione dell'anteprima), `display_to_full` (dal clic al pixel), `click_error_mm` (errore di un clic).
- `printlab/measure/detect.py`: `check_corners` (controllo dei 4 punti), `locate_from_corners` (omografia esatta dai 4 centri, anche specchiata).
- `printlab/measure/overlay.py`: overlay di controllo, con l'unico stiramento dei livelli.
- `printlab/ui/`: l'interfaccia (M8).
- Figure e numeri del capitolo: `docs/scripts/ui_figures.py`, controllati da `tests/e2e/test_ui_figures.py`.

## Riferimenti

- MATH §14 (anteprima e coordinate), §3.1 (geometria, fallback manuale), §3.2 (finestre di misura), §13.4 (ricampionamento), §2.1 (quantizzazione).
- Ricerca R-13 (Streamlit in WSL2) e ADR-003 (interfaccia).
- R. C. Gonzalez, R. E. Woods, *Digital Image Processing*, cap. 4 (campionamento, teorema del campionamento, aliasing e moiré).
- W. Burger, M. J. Burge, *Digital Image Processing: An Algorithmic Introduction*, capitoli su campionamento e interpolazione.
- R. Hartley, A. Zisserman, *Multiple View Geometry in Computer Vision*, cap. 4 (stima dell'omografia, DLT).
- Capitoli 4 (marker e geometria), 5 (quantizzazione), 9 (ricampionamento della foto), 13 (anteprima non colorimetrica).
