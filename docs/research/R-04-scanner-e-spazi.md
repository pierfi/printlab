# R-04 - Scanner del laboratorio e spazi di misura

Stato: parziale. Gli spazi di misura sono chiusi per M3; le domande al laboratorio restano aperte fino alla visita 2 · 13/12/2026 · M3, M11

Teoria: [`docs/teoria/02-misura.md`](../teoria/02-misura.md).

## Fatti verificati

- Le scansioni RGB a 16 bit si leggono con `tifffile` senza perdita (R-09). Un TIFF senza risoluzione fisica porta di solito `XResolution = 1`, `ResolutionUnit = 1` (nessuna unità): va trattato come "risoluzione assente" e la misura chiede `--dpi`.
- Decodifica sRGB (IEC 61966-2-1): `v ≤ 0,04045 → v/12,92`, altrimenti `((v + 0,055)/1,055)^2,4`. È continua e crescente; `0,5 → 0,2140`.
- Mediana e MAD hanno **punto di rottura del 50 %**: un graffio o una macchia su meno di metà della ROI non spostano `s` e spostano poco `m`. La regola "s > 3 × mediana" da sola non segnala quindi le zone contaminate; serve anche la frazione di pixel oltre `5 · max(s, s_floor)` (MATH §3.2). Sul simulatore: un graffio sul 7 % della ROI dà `s` invariata e circa il 7 % di pixel anomali; 30 scansioni con polvere e grana casuali non hanno dato nessuna zona segnalata a torto.
- "Il rosso dà circa il 49 % di gamma in più della luminanza" (CyanoLUT) **non si può verificare sul simulatore**: il risultato dipende dai colori di carta e blu che il simulatore assume. Serve una scansione reale RGB.

## Decisione

- `red` è il default per la cianotipia, `luma` per Pt/Pd. `luma` usa la decodifica sRGB **provvisoria**.
- `lstar` e `density` si calcolano con la stessa decodifica, ma solo su richiesta esplicita (`--provisional-space`). Il file delle misure registra la linearizzazione usata.
- Una linearizzazione vera richiede un riferimento scansionato insieme alla stampa: una scala di grigi in riflessione con densità certificate. Si sceglie in M11, controllando nella scheda del prodotto le densità nominali e le tolleranze.

## Da chiedere all'utente / al laboratorio

Visita 2, già nella scheda di scansione:

- modello di scanner e software;
- se si possono disattivare tutte le correzioni e salvare a 16 bit per canale;
- se il file contiene un profilo ICC;
- se si può scansionare due volte la stessa stampa, per verificare la ripetibilità.
