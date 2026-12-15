# Print Lab - Ricerche e studi da svolgere

> Alcune funzionalità dipendono da fatti che non vanno indovinati: formati di file, comportamento di scanner e laboratori, scelte numeriche. Ogni ricerca qui sotto va chiusa **prima** della milestone che blocca (colonna *Blocca*), con un documento `docs/research/R-xx-titolo.md`.
>
> Regole:
> - Distinguere sempre **fatto verificato** (con fonte), **ipotesi** e **decisione**.
> - Preferire fonti primarie: specifiche, documentazione ufficiale, codice sorgente con licenza chiara, articoli tecnici.
> - Se una ricerca richiede una prova fisica (stampa, scansione) o una domanda al laboratorio, scriverlo nella sezione *Da chiedere all'utente* invece di supporre.
> - Se l'esito cambia una formula, aggiornare `MATH.md`; se cambia un'architettura, scrivere un ADR.

## Modello di documento

```markdown
# R-xx - Titolo
Stato: aperta | chiusa · Data · Milestone bloccate
## Domande
## Fatti verificati (con fonti)
## Ipotesi non verificate
## Decisione e motivazione
## Impatto su codice, test, MATH.md
## Da chiedere all'utente / al laboratorio
```

## Riepilogo

| ID | Titolo | Blocca | Priorità |
|---|---|---|---|
| R1 | Studio di CyanoLUT | M4 | alta |
| R2 | Formati di curve e LUT (`.acv`, `.cube`, GIMP) | M7 | media |
| R3 | Marker ArUco su pellicola e cianotipia | M2, M3 | **critica** |
| R4 | Scanner del laboratorio e spazi di misura | M3, M11 | alta |
| R5 | Numerica monotona (PAVA, PCHIP, inversione) | M1 | alta |
| R6 | Obiettivo tonale e soglie di accettazione | M1 (provvisorio), M4 | alta |
| R7 | Tempo base e scurimento della cianotipia | M6 | media |
| R8 | Stampa dei negativi in laboratorio | M2, M5 | **critica** |
| R9 | TIFF a 16 bit, risoluzione, profili ICC | M2 | **critica** |
| R10 | Negativi colorati e colore di blocco | M12 | bassa |
| R11 | QuadToneRIP e formato `.quad` | M13 | bassa |
| R12 | Colorimetria per l'anteprima | M7 | media |
| R13 | Streamlit in WSL2 | M8 | media |
| R14 | Uniformità di esposizione e scala doppia | M2, M4 | media |
| R15 | Font ed etichette | M2 | bassa |
| R16 | Lettura sicura delle immagini e RAW | M5 | media |
| R17 | Foto del telefono come misura relativa | M6 | bassa |
| R18 | Registro e contrazione della carta (Layer Lab) | M14 | bassa |

---

## R1 - Studio di CyanoLUT

**Perché.** È il riferimento più vicino al nostro obiettivo, con licenza MIT. Conoscerlo bene evita errori e permette una verifica incrociata.

**Domande.**
1. Come definisce la finestra di misura e quanto è grande rispetto alla patch?
2. Come normalizza (bianco carta, blu massimo)? Usa riferimenti separati o gli estremi della scala?
3. Quale implementazione di PAVA e di PCHIP usa? Con pesi? Come tratta i pareggi?
4. Come costruisce l'inversa e con quanti campioni? Come gestisce i plateau nell'inversa?
5. Struttura esatta dei file `.cube` e `.acv` che produce (dimensioni, convenzione input/output, positivo o negativo)?
6. Quali obblighi impone la licenza MIT se riusiamo idee o frammenti (attribuzione, testo della licenza)?

**Da dove partire.** Repository `github.com/alareta/CyanoLUT` (file HTML unico e README); articolo "Calibrating Digital Negatives and Improving Your Cyanotype Tones" su alternativephotography.com. Per confronto, altri strumenti e guide pubbliche: Jacquard Negative Generator (jacquardcyanotype.com) e la pagina "Digital negatives" di alternativephotography.com.

**Output atteso.** Documento con le risposte; un test `tests/e2e/test_cross_cyanolut.py` che, sugli stessi valori misurati, confronta la nostra LUT con quella di CyanoLUT (tolleranza da motivare). Se il codice JS non si può eseguire nei test, salvare a mano i suoi output come file golden, citando versione e commit.

---

## R2 - Formati di curve e LUT

**Perché.** L'utente deve poter usare la curva anche in GIMP o Photoshop, e un export sbagliato produce negativi sbagliati senza errori evidenti.

**Domande.**
1. Struttura binaria esatta di `.acv` (versione, numero di curve, ordine output/input dei punti, intervallo dei valori, limite di punti).
2. Con quale spline Photoshop interpola i punti di una curva? Serve per scegliere i ≤ 16 punti e stimare l'errore introdotto.
3. GIMP 3: esiste un formato di preset per Curves importabile? GIMP importa ancora `.acv`? Che spline usa?
4. Specifica dei file `.cube` (Adobe Cube LUT Specification 1.0): sintassi di `LUT_1D_SIZE`, `LUT_3D_SIZE`, `DOMAIN_MIN/MAX`, ordine degli indici nelle LUT 3D.
5. Quali programmi accettano `.cube` 1D e quali solo 3D (Photoshop Color Lookup, GIMP, Darktable, Affinity Photo)?
6. In che spazio colore/gamma un programma applica la LUT a un'immagine in scala di grigi?

**Da dove partire.** Documentazione Adobe sui formati di file di Photoshop; Adobe Cube LUT Specification 1.0; documentazione e codice sorgente di GIMP; codice di CyanoLUT (R1); post "open source tools for curve and test chart manipulation" su Photrio (strumenti di Graham06).

**Output atteso.** Lettori e scrittori con test di round-trip; tabella di compatibilità per programma; errore massimo dell'export `.acv` misurato su 20 curve sintetiche.

---

## R3 - Marker ArUco su pellicola e cianotipia

**Perché.** Il rilevamento automatico del foglio è il cuore di M3. I marker passano per stampa inkjet su pellicola, esposizione a contatto, sviluppo e scansione: bordi più morbidi, carta con texture, blu invece del nero.

**Domande.**
1. API attuale di OpenCV (≥ 4.7): `cv2.aruco.ArucoDetector`, `DetectorParameters`, `getPredefinedDictionary`, `generateImageMarker`. Serve `opencv-contrib`?
2. Quale dizionario (es. `DICT_4X4_50`) e quale dimensione minima in mm per un rilevamento affidabile a 600 dpi su carta da acquerello? Quanto margine bianco serve intorno?
3. Parametri utili per bordi morbidi e basso contrasto (soglia adattiva, raffinamento degli angoli subpixel).
4. Comportamento con immagini specchiate: i marker specchiati vengono scartati o letti come ID diversi? Strategia affidabile per riconoscere la pellicola capovolta.
5. Alternative se ArUco fallisce (cerchi concentrici, croci di registro) e fallback manuale.

**Da dove partire.** Documentazione OpenCV "Detection of ArUco Markers"; esempi ufficiali in `samples/`.

**Output atteso.** Benchmark sul simulatore (sfocatura gaussiana equivalente al contatto, texture di carta, rumore, gamma) che fissa dimensione dei marker e parametri; decisione in ADR.

**Da chiedere all'utente.** Dopo la visita 2: una scansione reale per confermare il benchmark.

---

## R4 - Scanner del laboratorio e spazi di misura

**Perché.** La misura viene da uno scanner che non controlliamo. Dobbiamo sapere cosa contengono i numeri del file.

**Domande.**
1. Che scanner usa Bottega Fine Art e con che software? È possibile disattivare tutte le correzioni e salvare a 16 bit per canale?
2. Con "nessuna gestione del colore", i valori salvati sono lineari o codificati in gamma? Viene incorporato un profilo ICC?
3. Conviene inserire in ogni scansione una **carta grigia di riferimento** a densità note (tipo scala di grigi fotografica in riflessione)? Quale, quanto costa, con che densità? Come si usa per linearizzare lo scanner (densità di riflessione, `L*`)?
4. Il canale rosso dà davvero più gamma utile della luminanza per la cianotipia? (CyanoLUT dichiara circa il 49 % in più: verificare sul simulatore e poi su una scansione reale.)
5. Per Pt/Pd e Van Dyke qual è lo spazio migliore (`luma`, `L*`, densità)?
6. Ripetibilità: la stessa stampa scansionata due volte dà gli stessi valori? (prova da chiedere al laboratorio)

**Da dove partire.** Documentazione del software di scansione indicato dal laboratorio; letteratura sulla densità di riflessione (definizione `D = −log10 R`); guide sulla caratterizzazione degli scanner.

**Output atteso.** Spazi `lstar` e `density` implementati solo se c'è un modo affidabile per linearizzare; altrimenti restano disabilitati con messaggio chiaro.

**Da chiedere all'utente / al laboratorio.** Modello di scanner, software, possibilità di preset, disponibilità a scansionare due volte la stessa stampa.

---

## R5 - Numerica monotona

**Perché.** È la matematica che produce la curva: deve essere corretta, stabile e testata.

**Domande.**
1. PAVA pesato: implementazione O(N), gestione dei pareggi, confronto con `sklearn.isotonic.IsotonicRegression`.
2. `scipy.interpolate.PchipInterpolator`: comportamento con tratti piatti, estrapolazione, derivate agli estremi; differenze con lo schema di Fritsch-Carlson originale.
3. Inversione: griglia densa vs ricerca della radice; precisione e costo; trattamento dei plateau (scelta del punto, segnalazione).
4. Proprietà da verificare con hypothesis e loro generatori (funzioni monotone casuali, rumore, plateau).

**Da dove partire.** F. N. Fritsch, R. E. Carlson, *Monotone Piecewise Cubic Interpolation*, SIAM J. Numer. Anal. 17 (1980); documentazione SciPy; letteratura sulla regressione isotonica; il prototipo `docs/prototypes/math_check.py`.

**Output atteso.** `core/tonal.py` con test di proprietà; nota sulle scelte numeriche in MATH §5-7 se cambiano.

---

## R6 - Obiettivo tonale e soglie di accettazione

**Perché.** "Lineare" non significa niente finché non si dice *in quale spazio*. La scelta cambia l'aspetto delle stampe.

**Domande.**
1. Che obiettivo usano i sistemi noti? QuadToneProfiler linearizza verso `L*` (da verificare nella documentazione pubblica); CyanoLUT verso il canale rosso (falso: verso la densità, vedi R-01); PDN e il libro di Reeder & Anderson verso densità o `L*`?
2. Quale default è più sensato per la cianotipia: lineare in rosso normalizzato o lineare in `L*`? Differenza visiva attesa sui mezzitoni.
3. Soglie ragionevoli per `MAE`, `E_max`, numero di gradini separabili, alla luce del rumore misurato.
4. Serve un parametro di "contrasto obiettivo" (gamma) per gusto personale, separato dalla calibrazione?

**Da dove partire.** Documentazione pubblica di QuadToneProfiler (publish.obsidian.md/quadtoneprofiler); CyanoLUT; Ron Reeder & Christina Z. Anderson, *Digital Negatives with QuadToneRIP*; Mark Nelson, *Precision Digital Negatives*; Peter Mrhar, *Easy Digital Negatives*; Dan Burkholder, *Making Digital Negatives for Contact Printing*. (I libri vanno citati e sintetizzati, non copiati.)

**Output atteso.** Default provvisorio in M1; conferma o modifica dopo la prima scansione reale (M4), con ADR.

---

## R7 - Tempo base e scurimento della cianotipia

**Perché.** Il tempo base è il riferimento dell'intera calibrazione; la cianotipia continua a scurirsi dopo il lavaggio.

**Domande.**
1. Criteri pubblicati per il "tempo standard di stampa" (prima esposizione che raggiunge il massimo attraverso la pellicola trasparente).
2. Quanto e in quanto tempo si scurisce il blu di Prussia (ossidazione)? Le 24 h sono sufficienti? Gli acceleratori (es. bagno ossidante) cambiano la curva?
3. Il modello di saturazione `d(t) = d∞(1 − e^{−t/τ})` è adeguato come aiuto visivo?
4. Soglia `δ` sensata per dichiarare raggiunto il massimo.

**Da dove partire.** Mike Ware, *Cyanomicon* (mikeware.co.uk); guide di alternativephotography.com; letteratura PDN sul tempo standard.

**Output atteso.** Parametri di `basetime` e testo del report; eventuale nota nel documento Notion 06.

---

## R8 - Stampa dei negativi in laboratorio

**Perché.** Il laboratorio è parte della catena. Un file "giusto" stampato nel modo sbagliato rende inutile la calibrazione.

**Domande (molte da porre al laboratorio).**
1. Stampante, inchiostri (pigmenti/dye, set di neri), pellicola disponibile (Pictorico, Fixxons, altre) e driver.
2. Risoluzione d'ingresso consigliata (300/360/600/720 ppi) e se il RIP ricampiona.
3. Accettano TIFF a 16 bit? Grigio o solo RGB? PDF? Come garantiscono "nessuna gestione del colore"?
4. Il nero più denso blocca abbastanza UV per la cianotipia e per il Pt/Pd? Esistono impostazioni di densità d'inchiostro nel driver?
5. Possono salvare un preset dedicato e ripeterlo identico nel tempo?
6. Se il file deve essere a 8 bit: quale dithering applicare per evitare bande?

**Da dove partire.** Documentazione della stampante e della pellicola indicate dal laboratorio; guide sui negativi digitali (alternativephotography.com, Bostick & Sullivan) per le impostazioni tipiche dei driver Epson/Canon.

**Output atteso.** Valori di default in `config.py` (ppi, bit, modo), contenuto delle schede `labcard`, ADR "Formato dei file per il laboratorio".

---

## R9 - TIFF a 16 bit, risoluzione, ICC

**Perché.** Un tag di risoluzione sbagliato fa stampare il foglio alla dimensione sbagliata; un profilo ICC inatteso fa applicare conversioni.

**Domande.**
1. `tifffile`: scrittura di grigio 16 bit e RGB 16 bit con `XResolution/YResolution/ResolutionUnit` corretti; compressione (nessuna, LZW, Deflate) e compatibilità con Photoshop, GIMP, driver comuni.
2. Pillow legge correttamente i TIFF 16 bit grigi (`I;16`) e i loro dpi? Limiti noti.
3. Conviene incorporare un profilo ICC (es. Gray Gamma 2.2) o non incorporarne nessuno, dato che si stampa senza gestione colore?
4. Metadati utili da inserire (descrizione, software, hash) senza disturbare i programmi del laboratorio.

**Da dove partire.** Documentazione di `tifffile` e Pillow; specifica TIFF 6.0 (tag di risoluzione).

**Output atteso.** `io/images.py` con test di round-trip; file campione aperto in GIMP dall'utente come verifica manuale.

---

## R10 - Negativi colorati e colore di blocco

**Perché.** Se l'inchiostro nero del laboratorio non blocca abbastanza UV (soprattutto per il Pt/Pd), un negativo colorato può allungare la gamma di densità.

**Domande.** Principio fisico (assorbimento UV delle diverse tinte d'inchiostro); stato del brevetto US7085490 (risulta scaduto nel 2024: confermare); come progettare una griglia di tinte; come combinare tinta e curva; rischi (banding, granularità).

**Da dove partire.** Google Patents US7085490; discussioni su Photrio ("best UV blocking color", "color vs grayscale digital negatives"); libro di Mark Nelson (citare, non copiare).

**Output atteso.** Proposta di progetto per M12 con griglia di prova.

---

## R11 - QuadToneRIP e formato `.quad`

**Perché.** Solo se l'utente comprerà una stampante Epson: correzione nel driver invece che nell'immagine.

**Domande.** Formato testuale `.quad` (canali, 256 valori, intestazioni); convenzione d'ingresso (positivo/negativo, 0 = nero?); come QTR applica una linearizzazione; QTR su Windows (QTRgui); licenza e costo di QTR.

**Da dove partire.** Sito e documentazione di QuadToneRIP; documentazione pubblica di QuadToneProfiler (solo per capire il flusso, non per copiarlo); libro di Reeder & Anderson.

**Output atteso.** Specifica di M13 e formula definitiva in MATH §12.2.

---

## R12 - Colorimetria per l'anteprima

**Domande.** Conversione RGB scanner → Lab con e senza caratterizzazione; interpolazione tra gradini in Lab; peso della dipendenza `colour-science` vs funzioni scritte a mano; come etichettare onestamente un'anteprima non colorimetrica.

**Output atteso.** `proof/softproof.py` e limiti dichiarati nel report.

---

## R13 - Streamlit in WSL2

**Domande.** Accesso a `localhost` da Windows; limiti di upload e come lavorare su file locali senza upload; visualizzazione di immagini a 16 bit (riduzione a 8 bit per l'anteprima); selezione di 4 angoli con il mouse (componente adatto); avvio con un comando (`printlab ui`).

**Output atteso.** Scelte di M8 in un ADR.

---

## R14 - Uniformità di esposizione e scala doppia

**Domande.** La media di due scale opposte compensa davvero un gradiente lineare? Quanto residuo lascia una vignettatura (calo radiale)? Serve una mappa di uniformità da un foglio esposto solo con pellicola trasparente? Come presentare il risultato all'utente (mappa, numero unico)?

**Output atteso.** Validazione sul simulatore; soglia di `NONUNIFORM_EXPOSURE`; consiglio pratico nel report (distanza lampada, area utile).

---

## R15 - Font ed etichette

**Domande.** Font libero da includere nel pacchetto (licenza compatibile, es. DejaVu o Liberation), rendering con Pillow a dimensione fisica, leggibilità dopo specchiatura e contatto, dimensione minima del testo leggibile in cianotipia.

---

## R16 - Lettura sicura delle immagini e RAW

**Domande.** Limiti di Pillow (`MAX_IMAGE_PIXELS`) e di `tifffile` contro file enormi o malformati; orientamento EXIF; gestione dei profili ICC in ingresso (conversione corretta in grigio); supporto RAW con `rawpy` (opzionale) e impostazioni di sviluppo neutre.

**Output atteso.** `io/images.py` con test su file malformati e su una "decompression bomb" sintetica.

---

## R17 - Foto del telefono come misura relativa

**Perché.** L'utente non ha uno scanner: una foto può aiutare per il tempo base o per un controllo rapido, non per la calibrazione.

**Domande.** Quanto sono affidabili i confronti **nella stessa foto** (esposizione e bilanciamento automatici, HDR, nitidezza)? Il RAW del telefono migliora le cose? Condizioni minime di ripresa (luce diffusa, foto perpendicolare, cartoncino grigio nella foto).

**Output atteso.** Regole e avvertenze di `basetime`; il tool rifiuta di calcolare un profilo da una foto del telefono.

---

## R18 - Registro e contrazione della carta (Layer Lab)

**Domande.** Quanto si deforma la carta bagnata tra due esposizioni (cianotipia su palladio)? Pre-restringimento; misura dello scarto con i marker; trasformazione affine o omografia solo per analisi.

**Output atteso.** Specifica di M14.
