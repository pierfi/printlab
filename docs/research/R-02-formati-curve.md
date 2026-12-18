# R-02 - Formati di curve e LUT

Stato: chiusa per M7 (prove nei programmi da fare) · 17/12/2026 · M7

Teoria: [`docs/teoria/13-esportare-la-curva.md`](../teoria/13-esportare-la-curva.md). Formule: MATH §10.

## Domande

1. Struttura binaria di `.acv`: versione, numero di curve, ordine dei punti, intervallo, limite di punti.
2. Con quale spline Photoshop interpola i punti di Curve?
3. GIMP: importa `.acv`? Ha un formato di preset per Curve? Che spline usa, in che spazio lavora?
4. Specifica `.cube`: sintassi, dimensioni, ordine degli indici 3D, interpolazione.
5. Quali programmi accettano `.cube` 1D e quali solo 3D?
6. In che spazio un programma applica la LUT a un'immagine in grigio?

## Fatti verificati (con fonti)

**`.acv`** ([specifica dei formati di Photoshop](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/), sezione Curves):

- Tutti i valori sono `uint16` big-endian. Intestazione: `version` (1 o 4), poi il numero di curve (versione 4).
- Per ogni curva: numero di punti (da 2 a 19), poi le coppie **(uscita, ingresso)**, in quest'ordine, in 0-255. La curva identità è `2, 0 0, 255 255`.
- La curva 1 è quella **master** dei canali compositi; le successive valgono per i canali 1, 2, 3... Con un solo canale attivo vale la master: un file serve sia a un documento RGB sia a uno in scala di grigi.
- I lettori aperti leggono tutti l'uscita prima dell'ingresso: GIMP 3.2 (`gimpcurvesconfig.c`), FFmpeg (`libavfilter/vf_curves.c`), GPUImage.
- L'interfaccia di Photoshop ammette al massimo 14 punti di controllo (manuale di Photoshop CS4, p. 177).

**Spline.** Adobe non documenta l'interpolazione di Curve. Lo spline pubblicato da Adobe nel DNG SDK (`dng_spline.cpp`) è una **spline cubica naturale**: continua fino alla derivata seconda, derivata seconda nulla agli estremi, costante fuori dal primo e dall'ultimo punto. FFmpeg e GPUImage, che leggono `.acv`, usano lo stesso modello con l'uscita tagliata a 0-255. FFmpeg avverte che la spline naturale può oscillare e uscire monotona solo se i punti lo permettono.

**GIMP** (sorgenti su gitlab.gnome.org):

- Importa `.acv` solo **dalla 3.2.0** (`gimp_curves_config_load_acv`, assente nelle 3.0.x). Disegna però la curva con il suo metodo (`gimp_curve_plot`: tratti di Bezier cubiche con tangenti dai punti vicini), diverso dalla spline naturale: lo stesso `.acv` dà due curve diverse in Photoshop e in GIMP.
- Il preset nativo di Curve (Esporta impostazioni) è un file di testo `GimpConfig`. Una curva di tipo `free` porta **256 campioni** in virgola mobile (`n-samples` è fisso a 256), e GIMP interpola linearmente fra i campioni. È il modo più fedele di portare `c` in GIMP.
- Lo spazio in cui lavora Curve si sceglie nel preset: GIMP 3 usa `(trc non-linear)` (la curva di tono dell'immagine), `perceptual` (la curva sRGB) o `linear`. GIMP 2.10 usa `(linear no)`. Il default è cambiato fra le versioni (3.2: `perceptual`), quindi il preset deve dichiararlo.

**`.cube`** ([Cube LUT Specification 1.0](https://web.archive.org/web/2016id_/https://wwwimages2.adobe.com/content/dam/acom/en/products/speedgrade/cc/pdfs/cube-lut-specification-1.0.pdf), Adobe 2013):

- Testo ASCII, righe separate da LF (un CR rende il file non valido), al massimo 250 byte per riga. Commenti: righe che iniziano con `#`.
- Parole chiave prima dei dati: `TITLE "..."`, `LUT_1D_SIZE N` (2-65 536) oppure `LUT_3D_SIZE N` (2-256), `DOMAIN_MIN` e `DOMAIN_MAX` (default 0 e 1). Un file contiene una LUT 1D **oppure** una 3D.
- 1D: tre tabelle parallele, interpolazione lineare. 3D: righe `R G B` con il **rosso che varia più in fretta**; i lettori dovrebbero usare l'interpolazione tetraedrica.
- La variante di Resolve (`LUT_1D_INPUT_RANGE`, 1D e 3D nello stesso file) non è valida per Adobe 1.0.

**Chi accetta cosa:**

| Programma | 1D | 3D | Fonte |
|---|---|---|---|
| darktable (modulo LUT 3D) | no ("1D cube LUT is not supported") | sì, dominio 0-1 | `src/iop/lut3d.c`, manuale |
| ImageMagick | lo legge come 3D, quindi male | sì | `coders/cube.c` |
| ffmpeg | sì (`lut1d`) | sì (`lut3d`) | `libavfilter/vf_lut3d.c` |
| DaVinci Resolve | sì | sì | specifica Blackmagic citata da OCIO |
| G'MIC (anche dentro GIMP) | solo con conversione esplicita | sì | riferimento di `input_cube` |
| Affinity Photo | non documentato | sì | guida di Affinity |
| Photoshop (Color Lookup) | non documentato | sì | - |

Lungo l'asse neutro (R = G = B) l'interpolazione trilineare e quella tetraedrica di una LUT 3D si riducono esattamente all'interpolazione lineare 1D fra i nodi della diagonale, e l'uscita resta neutra (verificato numericamente: scarto massimo 3·10⁻¹⁶). Una LUT 3D di lato `N` vale quindi, su un'immagine in grigio, come una LUT 1D di `N` nodi. L'errore dell'interpolazione lineare scala come `h²·max|c''|/8`: è piccolo dove la curva è liscia e grande dove piega di colpo. Sulle curve del simulatore, con 65 nodi, l'errore massimo va da circa 80 codici a 16 bit (catena regolare, verso il bianco carta) a 600 (pellicola che non blocca); con un plateau nei blu supera il 20 % per i valori più scuri, perché la curva sale quasi in verticale vicino a `p = 0`. La LUT 1D a 4096 valori resta sotto un codice in tutti i casi.

## Ipotesi non verificate

- Che Curve di Photoshop usi proprio la spline naturale del DNG SDK. È il modello più probabile, e lo usano tutti i lettori aperti; va confermato con una prova in Photoshop.
- Che Photoshop accetti un `.cube` 1D in Color Lookup.
- Come Photoshop e Affinity applicano una LUT a un documento in scala di grigi o a 16 bit. Si ipotizza: sui valori codificati del documento.
- Che il preset `free` di GIMP si carichi in tutte le versioni senza altre proprietà. È il comportamento standard di `GimpConfig`, da provare in un GIMP reale.

## Decisione e motivazione

- **La curva esportata è sempre `c`**, sul positivo: ingresso `p`, uscita `p'`. Nel programma si applica la curva al positivo **e poi** si inverte e si specchia. Non si esporta `1 − c(p)`: un file solo, una sola convenzione, la stessa di MATH §1. Il file di testo che accompagna ogni esportazione lo ripete.
- **`.acv`**: versione 4, quattro curve (master = `c`, poi identità per R, G, B), al massimo **14 punti**, estremi compresi. Punti scelti in modo greedy sui valori interi 0-255, ricostruendo la curva con la spline naturale tagliata a 0-255; si scrive solo un insieme di punti con la spline monotona (MATH §10.1). L'errore massimo, in livelli su 255, va nel manifest e nel terminale.
- **GIMP**: preset nativo di Curve con curva `free` di 256 campioni, per GIMP 3 (`trc non-linear`) e per GIMP 2.10 (`linear no`): due file, perché la proprietà dello spazio cambia nome. A GIMP 3.2 si può dare anche l'`.acv`, ma con un'altra interpolazione: il preset nativo resta la scelta consigliata.
- **`.cube`**: una LUT **1D a 4096** valori (R = G = B) e una **3D di lato 65** (circa 8 MB) per i programmi che accettano solo il 3D. L'errore di ognuna va nel manifest; se supera un livello a 8 bit (257 codici a 16 bit) il tool avverte e indica dove, e consiglia la 1D, il preset GIMP o il CSV. Intestazione minima: commenti, `TITLE`, la dimensione; niente `DOMAIN_*` (il default è quello giusto, e ffmpeg ignora le righe che precedono la dimensione). LF finale, numeri `%.6f`, valori in [0, 1].
- **CSV**: la LUT (`p, c(p)`) e le misure per gradino, come MATH §10.4.
- Ogni esportazione scrive un manifest con profilo, stato, catena, hash della curva e dei file, ed errore dichiarato.

## Impatto su codice, test, MATH.md

- `export/acv.py`, `export/cube.py`, `export/gimp.py`, `export/csv.py`, comando `printlab export`.
- MATH §10 riscritta con le decisioni qui sopra.
- Test: lettura e scrittura `.acv` byte per byte; errore della ricostruzione con la spline naturale entro il valore dichiarato su 20 curve sintetiche; `.cube` riletto, sintassi della specifica, ordine 3D, asse neutro; preset GIMP riletto.

## Da chiedere all'utente

- Usi Photoshop, GIMP (quale versione), darktable o altro? Una prova vera con il file esportato chiude le ipotesi qui sopra: si applica la curva a una scala di grigi e si confronta il risultato con il CSV.
