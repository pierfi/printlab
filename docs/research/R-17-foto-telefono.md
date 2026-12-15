# R-17 - Foto del telefono come misura relativa

Stato: chiusa · 15 dicembre 2026 · Blocca: M6

## Domande

1. Quanto sono affidabili i confronti relativi tra campi della stessa foto da telefono? Quali passaggi della pipeline conservano l'ordinamento e quali possono romperlo?
2. Lo scatto RAW/DNG (ProRAW, DNG Android) aiuta? Che cosa resta già elaborato?
3. Quali condizioni minime di scatto raccomandare? Quali violazioni il tool può rilevare da solo?
4. Come gestire la geometria con il minimo sforzo per l'utente?
5. Quanti pixel campionare, con quale statistica robusta, e quale rumore aspettarsi?

## Fatti verificati (con fonti)

- I JPEG da telefono non sono lineari: su sette camere tutte le risposte JPEG stanno sotto la soglia di linearità (r < 0,98), mentre il RAW è lineare (r ≈ 0,999). Il gamma che meglio approssima il JPEG varia tra 1,7 e 2,6 tra pixel, canali e dispositivi; i modelli sRGB 2,2/2,4 sbagliano di oltre il 7% RMS; la gamma dinamica del JPEG è molto più stretta. Il bilanciamento del bianco e la curva variabile rendono il JPEG non invertibile verso il RAW ([Burggraaff et al. 2019, SPECTACLE](https://arxiv.org/abs/1906.04155)).
- La vignettatura ottica nel RAW è forte: i fattori di correzione del flat-field arrivano a 2,42 (iPhone SE), 2,03 (iPhone 6S) e 1,43 (Galaxy S8). iOS la corregge con un modello DNG interno, ma su iPhone SE quel modello differisce di circa il 5,9% RMS da quello misurato: nel JPEG può quindi restare una disuniformità di alcuni punti percentuali ([stessa fonte](https://arxiv.org/abs/1906.04155)).
- Nella pipeline dello smartphone la correzione del lens shading usa una maschera di fabbrica, aggiustata a ogni fotogramma. L'AWB scala i canali raw di un fattore globale (adattamento di von Kries). Il tone mapping locale modifica ogni pixel in base al suo intorno (separazione base/dettaglio). Lo sharpening (unsharp mask) aumenta il contrasto ai bordi. L'esposizione automatica agisce su tempo e guadagno ([Delbracio et al. 2021, "Mobile Computational Photography: A Tour"](https://ar5iv.labs.arxiv.org/html/2102.09000)).
- HDR+ unisce da 2 a 15 fotogrammi raw sottoesposti di proposito, poi applica il tone mapping; parte dal Bayer raw per evitare il tone mapping e il denoise spaziale dell'ISP ([Hasinoff et al. 2016](https://research.google/pubs/burst-photography-for-high-dynamic-range-and-low-light-imaging-on-mobile-cameras/), [Google Research, HDR+ with bracketing](https://research.google/blog/hdr-with-bracketing-on-pixel-phones/)). Il tone mapping locale in condizioni difficili schiarisce le ombre senza bruciare le alte luci ([Liba et al. 2019](https://ar5iv.labs.arxiv.org/html/1910.11336)).
- I metodi base/dettaglio di tone mapping locale producono aloni vicino ai bordi forti; per questo Paris et al. li giudicano inaccettabili in fotografia ([Paris, Hasinoff, Kautz 2011](https://people.csail.mit.edu/hasinoff/pubs/ParisEtAl11-lapfilters.pdf)). Un brevetto per la lettura di strisce analitiche con il telefono dice che il tone mapping automatico rende le immagini "meno adatte" alle misure ([US 12,295,730 B2](https://patentsgazette.uspto.gov/week19/OG/html/1534-2/US12295730-20250513.html)).
- Le letture con il telefono dipendono da angolo, distanza, luce ambiente e parametri della camera ([review RSC Anal. Methods 2021](https://pubs.rsc.org/en/content/articlepdf/2021/ay/d1ay01209f)).
- Sugli iPhone recenti l'HDR è automatico e non si disattiva in modo generale; solo su XS, XR, 11, SE 2a gen. e 12 Smart HDR si spegne da Impostazioni > Fotocamera ([Apple, guida iPhone](https://support.apple.com/en-is/guide/iphone/iph2cafe2ebc/16/ios)). Deep Fusion fonde i fotogrammi pixel per pixel con reti neurali e non lascia traccia nell'EXIF ([TechCrunch 2019](https://techcrunch.com/2019/10/01/apple-launches-deep-fusion-feature-in-beta-on-iphone-11-and-iphone-11-pro/)).
- Il blocco AE/AF dell'iPhone si attiva tenendo premuto un punto del mirino finché appare "Blocco AE/AF"; resta attivo anche dopo lo scatto ([iMore](https://www.imore.com/how-to-set-flash-hdr-timer-grid-camera-iphone-and-ipad), [iPhone Photography School](https://iphonephotographyschool.com/ae-af-lock/)). Su Android Camera2 esistono `CONTROL_AE_LOCK`, `CONTROL_AWB_LOCK`, `TONEMAP_MODE` (curva, gamma, preset sRGB), `SHADING_MODE`, `NOISE_REDUCTION_MODE` e `EDGE_MODE`, ma li controllano le app, non l'utente ([Android CaptureRequest](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest)).
- I pixel ProRAW sono già demosaicizzati e, a seconda della scena, fusi da più esposizioni (anche Deep Fusion e Night mode). Sono scene-referred e linearizzabili tramite `LinearizationTable`. Il "look" è salvato come ricetta: `BaselineExposure`, `BaselineSharpness`, `ProfileGainTableMap` (tone mapping locale) e `ProfileToneCurve` (curva globale) ([Apple WWDC21 10160](https://developer.apple.com/videos/play/wwdc2021/10160/)). Il denoise di Deep Fusion è "cotto" nei pixel e il gain map si applica solo se il decoder lo supporta ([Lux, Understanding ProRAW](https://lux.camera/understanding-proraw/)).
- Il DNG di Pixel Camera è anch'esso elaborato con HDR+, cioè fuso ([Wikipedia, Pixel Camera](https://en.wikipedia.org/wiki/Pixel_Camera)). Su Android il RAW può uscire già corretto o non corretto per il lens shading, a seconda del dispositivo ([Android DngCreator](https://developer.android.com/reference/android/hardware/camera2/DngCreator), [AOSP commit](https://android.googlesource.com/platform/system/media/+/c753d59%5E%21)).
- EXIF: `CustomRendered` (0xA401) vale 2/3 per HDR, 7 per Portrait HDR e 8 per Portrait sugli iPhone; `CompositeImage` (0xA460) vale 2/3 per immagini composite; `ExposureMode` e `WhiteBalance` distinguono automatico e manuale ([ExifTool, tag EXIF](https://exiftool.org/TagNames/EXIF.html)). iPhone salva in HEIF, a meno che l'utente scelga Impostazioni > Fotocamera > Formati > "Più compatibile", che salva in JPEG ([Apple 116944](https://support.apple.com/116944)).
- Il JPEG lavora su blocchi DCT 8x8, quantizza con perdita, sottocampiona tipicamente la crominanza a 4:2:0 e produce ringing vicino ai bordi netti ([Wikipedia, JPEG](https://en.wikipedia.org/wiki/JPEG)).
- La densitometria a riflessione normata usa la geometria 45°:0°, che riduce il riflesso superficiale ([ISO 5-4:2009](https://www.iso.org/standard/52916.html), [anteprima](https://standards.iteh.ai/catalog/standards/iso/a911ea9c-fb5b-4f8f-82a4-366509d26ede/iso-5-4-2009)).
- Per dati normali σ ≈ 1,4826 · MAD ([Wikipedia, MAD](https://en.wikipedia.org/wiki/Median_absolute_deviation)).

## Ipotesi non verificate

- H1 (deduzione, non misura): le operazioni globali e monotone conservano l'ordine delle mediane dei campi. Sono il guadagno AE, il guadagno AWB per canale, una curva di tono globale e la correzione di vignettatura se l'illuminazione è uniforme. Il rapporto m_k/m_paper resta ordinato, ma non è più una riflettanza.
- H2: possono rompere l'ordine il tone mapping locale (HDR, Smart HDR, Deep Fusion, gain map), un gradiente di luce o una vignettatura residua (tra il 2% e il 6% dai dati SPECTACLE), il riflesso speculare sulla carta testurizzata e i controluce. Il denoise, lo sharpening e il JPEG agiscono soprattutto ai bordi: al centro di campi uniformi l'effetto sulla mediana dovrebbe essere trascurabile.
- H3: la matrice colore può avere coefficienti fuori diagonale negativi. Per la cianotipia R e G scendono entrambi con l'esposizione, quindi il canale R in uscita dovrebbe restare monotono. Va verificato nel simulatore.
- H4: rumore per pixel su carta opaca in luce diffusa (JPEG di giorno): σ tra 0,005 e 0,02 in unità [0,1], tessitura compresa. La tessitura è correlata nello spazio, quindi l'errore della mediana non scende come 1/√n. Domina l'errore sistematico (gradiente, LTM), non quello statistico.
- H5: gli scanner non scrivono `ExposureTime`, `FNumber`, `FocalLength` e ISO; le camere sì. Le app di messaggistica possono però togliere l'EXIF.
- H6: un margine coperto (non esposto) in testa a ogni striscia dà un bianco carta locale e annulla la maggior parte del gradiente lungo l'asse delle strisce.
- H7: una lieve prospettiva è tollerabile se la ROI è la parte centrale di ogni striscia.

## Decisione e motivazione

1. Il helper `basetime` resta opzionale e produce solo un esito relativo, con `source: phone_photo` e `trust: relative` nel manifest. Non produce profili, curve o densità.
2. Ingressi accettati: JPEG, PNG e TIFF a 8/16 bit, letti come copia, senza conversioni ICC. HEIF e DNG sono rifiutati con il messaggio: "Esporta in JPEG, oppure sviluppa il RAW in TIFF 16 bit con impostazioni neutre: nessun auto-tono, nessun contrasto locale, nessuna nitidezza".
3. Linearizzazione: i valori codificati passano per l'inversa sRGB. È un'approssimazione (H1, gamma reale tra 1,7 e 2,6) e va annotata nel manifest con `linearization: srgb_approx`. Si usa il canale R; d_k = 1 - m_k/m_paper.
4. Geometria: l'utente ritaglia la zona delle strisce (`--crop x,y,w,h` oppure un ritaglio fatto prima) e dichiara orientamento, numero N e ordine (carta, 2, 4 … 12). Il tool calcola il profilo 1D (mediana di R perpendicolare alle strisce) e parte da una divisione in N bande uguali. Sposta ogni confine sul massimo del gradiente entro ±15% della larghezza di banda. Se lo spostamento supera quella soglia o i massimi sono ambigui, torna alla divisione uguale e segnala `PHOTO_GEOMETRY`. Il tool salva un'anteprima PNG con le bande e le ROI disegnate in bianco/nero puro. Il rilevamento libero delle strisce (contorni) è scartato perché fragile con carta testurizzata, sfondo e prospettiva.
5. ROI: il 60% centrale di ogni banda in entrambe le direzioni. Statistica: mediana di R. L'incertezza è la dispersione delle mediane di 4x4 sotto-blocchi, σ_m = 1,4826 · MAD(blocchi)/√16, che regge la correlazione spaziale. Sotto i 2000 px per ROI il tool segnala `PHOTO_SMALL_ROI`. Per propagazione σ_d ≈ √2 · σ_m / m_paper.
6. Controlli automatici (soglie iniziali, da tarare sul simulatore):
   - `PHOTO_CLIPPED`: in qualche ROI più dello 0,5% dei pixel in un canale è ≥ 254/255 o ≤ 1/255. Errore se riguarda la ROI carta.
   - `PHOTO_UNEVEN`: due riferimenti carta (striscia non esposta e margine o testa coperta) differiscono di oltre il 3% relativo; errore oltre l'8%.
   - `PHOTO_EXPOSURE`: m_paper (R, codificato) < 0,35 oppure > 0,97.
   - `PHOTO_NOISY`: σ_d > δ/3.
   - `PHOTO_GLARE`: più del 2% dei pixel di una striscia esposta supera m_paper + 3σ.
   - `PHOTO_NONMONOTONIC`: d_{k+1} < d_k - 3σ_d. Può indicare un artefatto (LTM, riflesso) oppure un effetto reale come il bronzing: il tool non sceglie.
   - `PHOTO_HDR`: `CustomRendered` ∈ {2,3,7} oppure `CompositeImage` ∈ {2,3}.
   - `PHOTO_8BIT`: avviso informativo.
   - Senza riferimento carta il tool si ferma con un errore e chiede di includerlo.
7. `measure` rifiuta il calcolo del profilo (codice `INPUT_IS_PHOTO`) se: il formato è JPEG, HEIF, MPO o DNG; oppure c'è almeno uno tra `ExposureTime`, `FNumber`, `FocalLength`, ISO, `CustomRendered` ≥ 2 o `CompositeImage` ≥ 2; oppure il file è un'uscita di `basetime`. L'assenza di EXIF non basta come prova contraria (H5), perciò `measure` resta legato al flusso della scansione di laboratorio.
8. Istruzioni di scatto (testo CLI in italiano): "Luce diffusa e uniforme: ombra o cielo coperto, niente sole diretto, niente flash. Telefono parallelo al foglio, senza ombre del telefono. Le strisce riempiono l'inquadratura ma restano lontane dai bordi. Tieni premuto sulla striscia carta per bloccare esposizione e messa a fuoco (Blocco AE/AF). Spegni l'HDR se il telefono lo permette. Includi la striscia di carta non esposta, e se puoi un margine coperto in testa a ogni striscia. Inclina appena la luce per evitare riflessi sulla carta ruvida. Salva in JPEG ('Più compatibile') o sviluppa il RAW in TIFF 16 bit con impostazioni neutre."
9. Sul RAW: per un non esperto il JPEG con blocco AE/AF basta per un confronto relativo. ProRAW e DNG Pixel sono già fusi e non offrono garanzie in più se non vengono sviluppati in modo neutro, quindi non vanno raccomandati come "più veri".

## Impatto su codice, test, MATH.md

- `calibrate/basetime.py` (puro, niente I/O): profilo 1D, bande, ROI, mediana, MAD dei blocchi, d_k, criterio δ e controlli che restituiscono codici. `io/photo_exif.py`: lettura dei tag EXIF e classificazione camera/scanner. `measure` riceve la guardia `INPUT_IS_PHOTO`.
- MATH.md: definizione di d_k sul canale R con linearizzazione sRGB approssimata; formule di σ_m e σ_d; criterio di plateau; avvertenza che d da telefono non è una densità né è confrontabile tra foto diverse.
- Simulatore `printlab.sim.striptest` (deterministico, seme fisso). Riflettanza lineare per canale → illuminazione L(x,y) = 1 + g·x → vignettatura V(r) = 1 - v·r² (residua, v tra 0,02 e 0,06) → AE: guadagno k che porta la media della scena a 0,18 (oppure il 99° percentile a 0,9) → AWB: guadagni per canale dal grey-world → LTM opzionale: log-luminanza, base = blur gaussiano grande, out = c·base + detail con c tra 0,5 e 0,8 → OETF sRGB → unsharp mask leggero → rumore σ² = a·x + b → quantizzazione a 8 bit → JPEG Pillow a qualità 85.
- Scenari che provocano un avviso e scenari che non lo provocano: pulito (nessun avviso, tempo base corretto); g = 0,08 (`PHOTO_UNEVEN`); k alto (`PHOTO_CLIPPED`); LTM forte (`PHOTO_NONMONOTONIC` o tempo spostato, documentato); flag EXIF HDR (`PHOTO_HDR`); JPEG con EXIF passato a `measure` (`INPUT_IS_PHOTO`); test di proprietà: operazioni globali monotone che conservano l'ordine delle mediane (H1).

## Da chiedere all'utente / al laboratorio

1. Nel test del tempo base le strisce hanno un margine coperto non esposto? Si può aggiungere (H6)?
2. δ va inteso sul rapporto di riflettanza linearizzato o sul valore codificato? Quale valore iniziale (0,02)?
3. Che telefono usa l'utente (iPhone o Android, modello) e può scattare in JPEG con HDR spento?
4. Al laboratorio: in che formato e a quale profondità consegna le scansioni (TIFF 16 bit?) e quali tag EXIF/TIFF scrive lo scanner? Serve per rendere robusta la guardia di `measure`.
5. Il bronzing o l'inversione con esposizioni lunghe è già stato visto sulla carta dell'utente? Serve per interpretare `PHOTO_NONMONOTONIC`.
