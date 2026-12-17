# 13 · Esportare la curva e vedere la stampa prima di stamparla

`printlab negative` applica la curva da solo, in modo esatto. Chi prepara le foto in Photoshop, GIMP o darktable deve però portare la curva nel proprio programma, e ogni programma la descrive a modo suo: alcuni con pochi punti, altri con una tabella di valori. Questo capitolo spiega che cosa si perde in ogni formato, perché la misura giusta dell'errore è il **tono stampato** e non il valore scritto, e come si costruisce un'anteprima della stampa dai colori misurati sul foglio di calibrazione. Alla fine c'è `compare`, che mette più misure negli stessi grafici.

## Che cosa si esporta: sempre `c`, sul positivo

La curva esportata è la correzione `c` del profilo (capitoli 1 e 3), da applicare **al positivo, prima di invertire**. Nel programma l'ordine è sempre: curva, inversione, specchio. Con l'ordine sbagliato (prima inverti, poi curva) la curva lavora su toni rovesciati e corregge le ombre al posto delle luci.

Una seconda condizione si vede meno. `c` è definita sui valori del positivo come li calcola Print Lab: la luminanza della foto, codificata con la curva sRGB (capitolo 9). Se nel programma la foto diventa grigia con un altro profilo (Gray Gamma 2.2, Dot Gain 20 %), lo stesso grigio ha un altro numero e la curva lo corregge come se fosse un altro tono. Il file `LEGGIMI.txt` di ogni esportazione lo ricorda, insieme alla catena per cui la curva vale.

## Due modi di descrivere una curva

Tutti i formati usano una di due idee.

- **Pochi punti e una regola per unirli.** È l'`.acv` di Photoshop: al massimo 14 punti, uniti da una spline. Il file è piccolo, ma la curva che il programma disegna è sua, non quella del profilo.
- **Molti campioni uniti da segmenti.** Sono il preset di GIMP (256 campioni), il `.cube` 1D (4096) e il `.cube` 3D (65 per lato). Fra due campioni il programma traccia una retta.

In tutti e due i casi il programma ricostruisce una curva `ĉ` che non è esattamente `c`. Print Lab calcola quanto si allontana e lo scrive nel manifest (MATH §10).

### La spline naturale dell'`.acv`

Adobe non documenta come Photoshop unisce i punti di Curve. Il riferimento più vicino è lo spline del DNG SDK di Adobe: una **spline cubica naturale**, cioè tratti di polinomio di terzo grado raccordati con la stessa pendenza e la stessa curvatura, a curvatura nulla agli estremi, costante fuori dal primo e dall'ultimo punto (R-02). È la curva più "rilassata" che passa per i punti, come un'asticella flessibile bloccata con dei chiodi.

Una spline così ha un difetto noto: dove la curva cambia pendenza di colpo, **oscilla**. Fra due punti vicini a una piega può salire oltre il valore giusto e poi tornare giù. Per una curva di correzione è grave: un tratto che scende inverte i toni in quella fascia. Per questo Print Lab sceglie i punti uno alla volta, ogni volta dove la spline è più lontana da `c`, e scrive solo un insieme di punti con cui la spline è monotona. Alla fine sposta i punti interni di un livello alla volta finché l'errore scende (MATH §10.1).

![Sopra: la curva del profilo (grigio), i punti dell'.acv e la spline che Photoshop disegna. Sotto: la distanza da c dell'.acv e del .cube 3D, in livelli su 255 (scala logaritmica sopra 1).](../img/export-acv.png)

Sulla catena regolare bastano 10 punti: la spline resta entro 0,39 livelli su 255 dalla curva. Sulla catena con il plateau nei blu ne servono 14, il massimo, e la distanza arriva a 3,1 livelli. La curva parte da 0 e sale subito a 0,27: sotto quel valore la catena stampa tutto blu pieno, e la correzione salta il tratto inutile. Una spline non segue bene un salto del genere, e l'errore si sparge su tutta la scala.

### Campioni e segmenti: il `.cube` e il preset di GIMP

Fra due campioni distanti `h`, una retta sbaglia al massimo di circa `h² · |c''| / 8`, dove `c''` è la curvatura. Con 4096 campioni (`.cube` 1D) l'errore non si vede in nessun caso. Con 256 (GIMP) o 65 (`.cube` 3D) l'errore resta piccolo dove la curva è morbida e cresce solo dove piega di colpo: sulla catena regolare 0,35 livelli con 65 nodi, sul plateau 63 livelli, ma solo sul 2,6 % della scala, vicino a `p = 0`.

Perché allora un `.cube` 3D? Perché darktable e ImageMagick non leggono i `.cube` 1D. Una LUT 3D trasforma colori, non grigi: ha 65 × 65 × 65 nodi e per ogni nodo dà un colore. Sull'asse neutro (R = G = B) i nodi sono 65 e il `.cube` 3D si riduce esattamente a una curva con 65 campioni. Una foto in grigio resta sull'asse neutro, e la LUT 3D le applica `c` con 65 campioni.

## L'errore che conta è quello sulla stampa

Un errore nel valore scritto conta solo se cambia il tono stampato. Quanto lo cambia dipende dalla pendenza della risposta `f` (capitolo 3) dove l'errore cade:

```
E_stampa = max_p | f(ĉ(p)) − f(c(p)) |
```

- Dove `f` è **piatta** (un plateau) valori scritti diversi danno lo stesso tono: anche un errore grande non si vede.
- Dove `f` è **ripida** pochi livelli bastano a cambiare il tono.

I numeri del laboratorio virtuale, con la risposta misurata sul foglio:

| Catena | Formato | Errore nel valore scritto | Effetto sulla stampa |
|---|---|---:|---:|
| regolare | `.acv`, 10 punti | 0,39 livelli | 0,002 |
| regolare | `.cube` 3D, 65 nodi | 0,35 livelli | 0,0005 |
| plateau nei blu | `.acv`, 14 punti | 3,1 livelli | 0,028 |
| plateau nei blu | `.cube` 3D, 65 nodi | 63 livelli | 0,014 |

Il `.cube` 3D sbaglia di 63 livelli dentro il plateau e cambia la stampa di 0,014. L'`.acv` sbaglia di 3 livelli, ma nei mezzitoni, dove la risposta è ripida: sulla stampa conta il doppio. Tutti e due restano sotto la soglia di accettazione (errore massimo 0,05, capitolo 10), ma l'`.acv` ne consuma più di metà. Con una catena difficile conviene un formato a campioni.

`printlab export` scrive i due errori per ogni file, nel terminale, nel manifest e in `LEGGIMI.txt`, e avvisa quando un formato si allontana dalla curva più di un livello. Sotto 0,005 l'effetto è trascurabile: sta sotto il rumore di una lettura (capitolo 8). Per un profilo raffinato l'effetto non si calcola: le sue letture sono state fatte attraverso la curva del profilo genitore, e da sole non danno `f` (MATH §10.5).

## L'anteprima: la stampa con i colori misurati

`printlab proof` mostra una foto stampata senza e con la curva, nei colori della stampa di calibrazione. Non serve un modello di colore della cianotipia: i colori ci sono già, sul foglio scansionato.

1. **La tabella colore.** Per ogni gradino si rilegge la scansione RGB nella zona del gradino (la stessa omografia della misura, capitolo 4) e si prende il colore mediano delle due scale. Le misure di `measure` non bastano, perché tengono un solo canale.
2. **Da RGB a Lab.** Il colore della scansione si porta in luce lineare con il profilo della scansione, o con sRGB se il file non ne ha uno. Poi diventa XYZ e infine **CIELAB**, con il bianco D50 delle convenzioni ICC (MATH §11). In Lab le distanze seguono abbastanza bene quelle che l'occhio vede: una media o un'interpolazione fra due colori dà un colore che sta davvero "in mezzo".
3. **La foto.** Ogni pixel del positivo `p` riceve il colore `C(c(p))`: il valore scritto `c(p)` cade fra due gradini, e il colore si interpola in Lab fra i loro due colori. La tabella è indicizzata dal valore **scritto** nel gradino, così vale anche per un foglio corretto.
4. **Lo schermo.** Lab torna in sRGB per il monitor. I colori che sRGB non contiene si tagliano, e il tool dice quanti pixel ha tagliato.

![Anteprima della foto di prova sulla catena con il plateau nei blu: a sinistra senza curva, a destra con la curva del profilo, nei colori del simulatore.](../img/export-proof.png)

Senza curva l'albero e il prato finiscono nel blu pieno del plateau, senza dettaglio. Con la curva riprendono trama e il cielo vicino all'orizzonte scende dal bianco verso i mezzitoni.

### Perché «non colorimetrica»

L'anteprima porta sempre l'etichetta «Anteprima simulata, non colorimetrica». I colori vengono da uno scanner non caratterizzato e arrivano su uno schermo non calibrato. In mezzo ci sono limiti che nessun calcolo toglie:

- lo scanner illumina la stampa con una luce diversa da quella in cui la guardi;
- gli sbiancanti ottici della carta reagiscono all'UV dello scanner e non a quello di una stanza;
- la trama della carta si riduce a un colore medio per gradino;
- fra un gradino e l'altro il colore è interpolato;
- la tabella vale solo per la catena della stampa di calibrazione: altra carta, altra chimica, altra esposizione, altri colori.

L'anteprima serve a giudicare toni e contrasto, a vedere dove una foto finisce nel plateau o perde le luci. Non serve a scegliere il colore. Per questo una scansione con il solo canale rosso viene rifiutata: è una buona misura, ma non porta colore.

## Confrontare più misure

`printlab compare` mette da 2 a 6 fogli misurati negli stessi grafici. Gli esperimenti non cambiano. Due viste dicono cose diverse:

- **Toni normalizzati** (blu pieno = 0, carta = 1, capitolo 2). Mostrano la *forma* della risposta. Due fogli con la stessa forma si correggono con la stessa curva, anche se uno è più esposto.
- **Valori grezzi**. Mostrano quello che la normalizzazione nasconde di proposito: un blu pieno più chiaro (meno dose, chimica più debole) o una carta più gialla.

Due esempi: v0 e v1 dello stesso esperimento, per vedere che cosa ha fatto la curva; due carte o due tempi di esposizione, per capire quale catena conviene calibrare. Per decidere su una stampa corretta c'è `verify` (capitolo 10): `compare` serve a capire, non a decidere.

## Nel codice

- `printlab/export/`: `acv.py` (spline naturale, scelta dei punti, file binario), `cube.py`, `gimp.py`, `csv.py`, `run.py` (errori, effetto sulla stampa, avvisi, `LEGGIMI.txt`, manifest `printlab.export/1`).
- `printlab/core/color.py`: sRGB, matrici, Bradford, XYZ ↔ Lab.
- `printlab/proof/`: `softproof.py` (tabella colore e anteprima, funzioni pure), `run.py` (rilettura della scansione e file di uscita).
- `printlab/compare.py` e il report `compare.html`.
- Figure e numeri del capitolo: `docs/scripts/export_figures.py`, controllati da `tests/e2e/test_export_figures.py`.

## Riferimenti

- MATH §10 (esportazioni, effetto sulla stampa), §11 (anteprima), §5 (risposta `f`), §9 (soglie di accettazione).
- Ricerche R-02 (formati delle curve) e R-12 (colorimetria dell'anteprima).
- Adobe, [specifica dei formati di Photoshop](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) (`.acv`) e [Cube LUT Specification 1.0](https://web.archive.org/web/2016id_/https://wwwimages2.adobe.com/content/dam/acom/en/products/speedgrade/cc/pdfs/cube-lut-specification-1.0.pdf).
- B. Lindbloom, [XYZ → Lab](http://www.brucelindbloom.com/Eqn_XYZ_to_Lab.html) e [adattamento cromatico](http://www.brucelindbloom.com/Eqn_ChromAdapt.html).
- Capitoli 2 (misura), 3 (risposta e inversione), 8 (rumore), 9 (dalla foto al positivo), 10 (verifica).
