# R-16 — Lettura sicura delle immagini e RAW

Stato: chiusa (RAW rinviato, vedi decisione) · 14/12/2026 · M5

Teoria: [`docs/teoria/09-negativi.md`](../teoria/09-negativi.md). Formule: MATH §13.

## Domande

1. Come si difende la lettura da file enormi o malformati (Pillow `MAX_IMAGE_PIXELS`, `tifffile`)?
2. Quali formati mantengono i 16 bit?
3. Come si applica l'orientamento EXIF/TIFF?
4. Come si usa il profilo ICC incorporato per arrivare a un grigio corretto?
5. RAW con `rawpy`: con quali impostazioni "neutre"?

## Fatti verificati (Pillow 13.0, tifffile 2026.12.12, OpenCV 5.1, littlecms 2.19)

- **Pillow** legge solo l'intestazione all'apertura. Oltre `Image.MAX_IMAGE_PIXELS` (default 89 478 485) emette `DecompressionBombWarning`, oltre il doppio solleva `DecompressionBombError` già in `Image.open`. Un PNG di 27 kB che dichiara 15 000 × 15 000 pixel viene fermato lì. Il limite è una variabile globale del modulo.
- **tifffile** espone `page.shape` dall'intestazione senza decodificare: un TIFF compresso zlib di 435 kB che dichiara 20 000 × 20 000 si riconosce prima di allocare 400 MB. Un file non TIFF solleva `TiffFileError`.
- Un **JPEG troncato** solleva `OSError: image file is truncated` al caricamento (a meno di `LOAD_TRUNCATED_IMAGES`, che non si usa).
- **16 bit**: Pillow legge il grigio a 16 bit (TIFF e PNG, modo `I;16`) ma **tronca a 8 bit l'RGB a 16 bit**, sia TIFF (R-09) sia PNG, senza errori. `tifffile` (TIFF) e `cv2.imdecode(..., IMREAD_UNCHANGED)` (PNG) lo mantengono intatto.
- **Orientamento**: `tifffile` restituisce i pixel come salvati e ignora il tag 274; Pillow lo applica solo con `ImageOps.exif_transpose`. Gli 8 codici si riproducono con operazioni di NumPy; il test le confronta con `exif_transpose` su tutti e 8.
- **ICC**: il profilo è nei byte del tag TIFF 34675 (`InterColorProfile`) o in `im.info["icc_profile"]`. Pillow (`ImageCms`, littlecms) converte solo immagini a 8 bit: non basta per i TIFF a 16 bit.
- I profili da display più usati (sRGB, Adobe RGB, Display P3, ProPhoto, Gray Gamma) sono **matrice/TRC** (ICC.1:2010 §F.2–F.3): coloranti `rXYZ gXYZ bXYZ` e curve `rTRC gTRC bTRC` (`kTRC` per il grigio), di tipo `curv` o `para`. Il profilo sRGB interno di littlecms è v4 con curve `para` di tipo 3.
- Un lettore minimo di questi tag (≈ 200 righe) coincide con littlecms entro un passo di `L*` a 8 bit su colori casuali, per curve gamma, tabella e parametriche, RGB e grigio (`tests/unit/test_icc.py`, profili costruiti byte per byte nel test).
- `rawpy` non è installato e non ha dati di prova liberi nel repository.

## Decisione e motivazione

- `read_photo` legge TIFF, PNG e JPEG; controlla larghezza × altezza **sull'intestazione**, prima di decodificare, contro un limite configurabile (default 250 milioni di pixel, `--max-pixels`, `$PRINTLAB_MAX_PIXELS`). Durante la lettura il limite di Pillow viene impostato allo stesso valore e ripristinato; l'avviso di Pillow diventa un errore.
- 16 bit sempre conservati: TIFF con `tifffile`, PNG RGB a 16 bit con OpenCV, il resto con Pillow. Il formato si controlla anche sul contenuto (un JPEG chiamato `.png` è rifiutato).
- L'orientamento si applica in un solo punto (`orient`), per ogni formato.
- Il profilo ICC si legge con un parser proprio dei profili matrice/TRC e si applica in `float32` a qualunque profondità (MATH §13.1). Profili solo a tabelle, CMYK, Lab, pixel in virgola mobile: rifiutati con messaggio, nessuna conversione silenziosa. Senza profilo si assume sRGB e lo si scrive nel manifest.
- Ogni errore è un `ImageReadError` con messaggio in italiano; la CLI esce con codice 1 senza scrivere nulla.
- **RAW rinviato.** Lo sviluppo di un RAW (bilanciamento del bianco, esposizione, curva) è una scelta fotografica: le impostazioni "neutre" di LibRaw danno un'immagine diversa da quella che l'utente vede nel suo sviluppatore. Il flusso consigliato è esportare un TIFF 16 bit con profilo incorporato (Adobe RGB o ProPhoto) da Lightroom, darktable o RawTherapee. Un file `.cr2`, `.nef`, `.arw`, `.dng`... riceve questo suggerimento.

## Impatto su codice, test, MATH.md

- `io/images.py` (`read_photo`, `orient`, `ImageReadError`), `io/icc.py`, `core/color.py`, `negative/mono.py`.
- MATH §13. Test: `test_photo_read.py` (bombe sintetiche PNG e TIFF, file troncati e falsi, orientamento, 16 bit), `test_icc.py`, `test_mono.py`.

## Da chiedere all'utente

- Da quale programma esporta le foto e con quale profilo? (Se il profilo è basato su tabelle, il tool lo rifiuta.)
- Servono davvero i RAW diretti, o basta il TIFF esportato?
