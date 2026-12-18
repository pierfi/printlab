# 4 · Marker fiduciali e geometria

## Il problema

La scansione arriva ruotata di qualche grado, scalata (lo scanner non è mai esattamente a 600 dpi utili), a volte leggermente prospettica, e da uno scanner che non controlliamo. Per misurare ogni gradino bisogna sapere **dove** cade nell'immagine. Si mettono nel foglio dei punti di riferimento a posizione nota, i *marker fiduciali*, e si calcola la trasformazione tra coordinate del foglio (mm) e coordinate dell'immagine (pixel).

## Marker ArUco

Un marker ArUco è un quadrato con un bordo nero e una griglia interna di celle bianche e nere: in `DICT_4X4_50` sono 4 × 4 bit, 50 codici. Il rilevamento procede così:

1. **Soglia adattiva**: ogni pixel è confrontato con la media del suo intorno meno una costante. Così regge illuminazione e contrasto variabili.
2. **Contorni quadrilateri**: si cercano contorni che approssimati da poligoni hanno 4 lati, convessi e abbastanza grandi.
3. **Lettura dei bit**: ogni quadrilatero si raddrizza con una prospettiva inversa, si divide in celle e si legge ogni cella (soglia di Otsu sul quadrato).
4. **Decodifica**: il codice letto si confronta con il dizionario nelle 4 rotazioni; i dizionari sono costruiti con grande **distanza di Hamming** tra codici, così qualche bit sbagliato si corregge e un codice casuale difficilmente passa per valido.
5. **Raffinamento degli angoli** a livello sub-pixel.

Ogni marker restituisce l'ID e i 4 angoli in un ordine noto (in alto a sinistra, poi in senso orario, nel sistema del marker), quindi anche l'orientamento.

### Contrasto basso e bordi morbidi

Nella cianotipia il "nero" è blu e nel canale rosso, con una stampa debole, carta e blu possono distare solo una cinquantina di livelli su 255. Il contatto e la carta da acquerello ammorbidiscono i bordi, e la scansione aggiunge rumore. Con la costante di soglia di default (7) il rilevamento fallisce. Tre accorgimenti lo rendono robusto (R-03):

- un **filtro gaussiano** di circa 0,085 mm (2 px a 600 dpi) toglie il rumore pixel per pixel senza toccare le celle, che misurano 3,3 mm;
- uno **stiramento del contrasto** ai percentili 0,5-99,5 % riporta carta e blu agli estremi;
- **costante di soglia 3**, adatta a bordi a basso contrasto.

### Specchio

L'immagine speculare di un marker ArUco in generale **non** è un marker valido: specchiare inverte l'ordine dei bit in modo non riducibile a una rotazione. Per gli ID 0-3 di `DICT_4X4_50` l'immagine speculare non viene decodificata come nessun codice del dizionario. Questo permette di riconoscere la pellicola appoggiata dal lato sbagliato: la stampa esce specchiata, i marker non si leggono direttamente ma si leggono tutti sull'immagine ribaltata.

Non vale per tutti i codici: 8, 9, 17 e 47 sono **simmetrici**, e il loro specchio si legge come il codice stesso. Per questo il tool non li usa mai. Ogni versione del foglio ha quattro ID propri (v0: 0-3, v1: 4-7, v2: 10-13, ..., ADR-002): una scansione della stampa sbagliata si riconosce subito, perché i marker trovati appartengono a un altro foglio. Un test controlla tutti i 50 codici del dizionario.

## Omografia

Il passaggio da un piano (il foglio) a un altro (il sensore dello scanner) è un'**omografia**, una trasformazione proiettiva a 8 gradi di libertà:

```
[x']   [h11 h12 h13] [X]
[y'] ~ [h21 h22 h23] [Y]        x = x'/w',  y = y'/w'
[w']   [h31 h32  1 ] [1]
```

Comprende traslazione, rotazione, scala, taglio e prospettiva. Ogni corrispondenza punto-punto dà 2 equazioni lineari nei coefficienti (formulazione DLT), quindi 4 punti la determinano esattamente.

Con i soli 4 **centri** dei marker l'omografia passa esattamente per i punti: l'errore residuo è sempre zero e non dice niente. Print Lab usa i **16 angoli** dei 4 marker: il sistema è sovradeterminato, si risolve ai minimi quadrati e l'**errore di riproiezione** medio (distanza tra angoli rilevati e angoli previsti, riportata in mm) misura davvero la qualità della registrazione. Sopra 0,5 mm qualcosa non va: un marker letto male, una scansione deformata, una carta ondulata.

Con l'omografia ogni rettangolo del layout (in mm) si proietta nell'immagine e si misura.

### Controllare l'omografia

L'errore di riproiezione dice se i marker concordano tra loro. Un secondo controllo indipendente è la **scala**: derivando l'omografia al centro del foglio si ottiene quanti pixel corrispondono a un millimetro, e il valore deve tornare con i dpi dichiarati dal file (`dpi / 25,4`) entro il 5 %. Se non torna, o il file dichiara una risoluzione sbagliata, o qualcuno ha ridimensionato la scansione, oppure la pellicola non è stata stampata al 100 %.

### Pellicola capovolta e specchio nell'omografia

Quando i marker si leggono solo sull'immagine ribaltata, i loro angoli sono in coordinate di quell'immagine. Riportandoli all'immagine originale (`x → W − 1 − x`) lo specchio entra nell'omografia, che ha allora determinante negativo, e le zone si misurano sulla scansione così com'è.

### Quando i marker non si leggono

Se la stampa è troppo debole o rovinata, restano i **4 centri** dei marker indicati a mano. Con 4 punti l'omografia è determinata esattamente: non c'è più un errore residuo per giudicarla, quindi il controllo passa all'occhio, sull'overlay che disegna tutte le zone misurate sulla scansione.

Da riga di comando i centri si scrivono in pixel (`--corners`). Nell'interfaccia (`printlab ui`, pagina Misura) si danno con 4 clic sull'anteprima, e ognuno si affina su un ritaglio della scansione a piena risoluzione: come un clic diventa un pixel, e con quale errore, è nel [capitolo 14](14-vedere-a-schermo.md#dal-clic-al-pixel).

## Nel codice

- Generazione e posizione dei marker: [`targets/markers.py`](../../src/printlab/targets/markers.py).
- Rilevamento, omografia, specchio, angoli manuali: [`measure/detect.py`](../../src/printlab/measure/detect.py).
- Overlay di controllo: [`measure/overlay.py`](../../src/printlab/measure/overlay.py).
- Benchmark: [`docs/research/scripts/r03_aruco_benchmark.py`](../research/scripts/r03_aruco_benchmark.py).

## Riferimenti

S. Garrido-Jurado et al., *Automatic generation and detection of highly reliable fiducial markers under occlusion*, Pattern Recognition 47 (2014). R. Hartley, A. Zisserman, *Multiple View Geometry in Computer Vision*, cap. 4 (stima dell'omografia). Documentazione OpenCV, *Detection of ArUco Markers*.
