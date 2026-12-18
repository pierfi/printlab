# R-12 - Colorimetria per l'anteprima

Stato: chiusa per M7 (Lab del blu reale da misurare sulla prima scansione) · 17/12/2026 · M7

Teoria: [`docs/teoria/13-esportare-la-curva.md`](../teoria/13-esportare-la-curva.md). Formule: MATH §11.

## Domande

1. Come si passa dall'RGB dello scanner a CIELAB senza caratterizzare lo scanner?
2. Fra due gradini si interpola in Lab, in RGB lineare o in RGB codificato?
3. Conviene dipendere da `colour-science` o scrivere le funzioni a mano?
4. Come si dichiara onestamente un'anteprima non colorimetrica?
5. Il blu della cianotipia sta dentro sRGB?

## Fatti verificati (con fonti)

- **sRGB** ([IEC 61966-2-1](https://en.wikipedia.org/wiki/SRGB)): decodifica `v ≤ 0,04045 → v/12,92`, altrimenti `((v + 0,055)/1,055)^2,4`. La matrice verso XYZ (D65) a 4 cifre è quella della norma: `0,4124 0,3576 0,1805 / 0,2126 0,7152 0,0722 / 0,0193 0,1192 0,9505`.
- **Adobe RGB (1998)**: gamma pura 563/256 = 2,19921875, bianco D65 ([Wikipedia](https://en.wikipedia.org/wiki/Adobe_RGB_color_space), [Lindbloom](http://www.brucelindbloom.com/WorkingSpaceInfo.html)).
- **Bradford** D65 → D50 ([Lindbloom](http://www.brucelindbloom.com/Eqn_ChromAdapt.html)): `1,0478112 0,0228866 −0,0501270 / 0,0295424 0,9904844 −0,0170491 / −0,0092345 0,0150436 0,7521316`.
- **Bianchi** (ASTM E308): D65 = (0,95047; 1; 1,08883), D50 = (0,96422; 1; 0,82521). Il bianco del PCS ICC è (0,9642; 1; 0,8249): lo scarto su Z è un errore storico che la norma ICC mantiene di proposito ([ICC, lista public-colorweb](https://lists.w3.org/Archives/Public/public-colorweb/2018Apr/0003.html)).
- **XYZ → Lab** ([Lindbloom](http://www.brucelindbloom.com/Eqn_XYZ_to_Lab.html)): `ε = 216/24389`, `κ = 24389/27`; `f(t) = ∛t` se `t > ε`, altrimenti `(κt + 16)/116`.
- Un profilo ICC matrice/TRC (quello che `io/icc.py` legge già dalla M5) porta coloranti già adattati a D50: con il profilo incorporato nella scansione si arriva a XYZ D50 senza altri passi.
- **Interpolazione**, confronto numerico fra due gradini vicini (ΔE76 ≈ 13): il punto medio in RGB codificato dista 0,25 ΔE da quello in Lab, quello in RGB lineare 1,05 ΔE. Su tutta la scala, dal blu alla carta, l'RGB lineare dista 17 ΔE (molto più chiaro): non va usato per interpolare toni.
- **`colour-science` 0.4.7**: licenza BSD-3, circa 95 MB installato, dipende solo da numpy. Il ramo di sviluppo richiede già Python ≥ 3.13 ([pyproject](https://raw.githubusercontent.com/colour-science/colour/develop/pyproject.toml)): la prossima versione non girerà sul nostro 3.12.
- **Vettori di prova** (sRGB a 8 bit → Lab, calcolati con funzioni a mano e con `colour-science`, concordi entro 0,02):

| sRGB | Lab D65 | Lab D50 (Bradford) |
|---|---|---|
| 255, 255, 255 | 100, 0, 0 | 100, 0, 0 |
| 255, 0, 0 | 53,24; 80,09; 67,20 | 54,29; 80,81; 69,89 |
| 0, 0, 255 | 32,30; 79,19; −107,86 | 29,57; 68,30; −112,03 |
| 128, 128, 128 | 53,59; 0; 0 | 53,59; 0; 0 |
| 40, 70, 130 | 30,50; 10,07; −37,16 | 29,95; 5,20; −37,88 |

- Krita e CorelDRAW dichiarano che l'anteprima di stampa dipende da schermo, profili e luce ambiente ([Krita](https://docs.krita.org/en/user_manual/soft_proofing.html), [Corel](https://product.corel.com/help/CorelDRAW/540111147/CorelDRAW-en/CorelDRAW-Soft-proofing.html)). Nessuno dei due usa l'espressione "non colorimetrica".

## Ipotesi non verificate

- Lab tipico del blu pieno della cianotipia. Non si trovano misure pubblicate in chiaro (Held et al. 2011 le riporta solo in figura). Con valori plausibili, da (30; 0; −30) a (25; 10; −45), il blu sta dentro sRGB o appena fuori: **lo si misura sulla prima scansione reale**.
- Che le tarature IT8 dei laboratori diano Lab D50 (è la convenzione delle tavole IT8.7/2).

## Decisione e motivazione

- **Funzioni scritte a mano in `core/color.py`**: decodifica sRGB e Adobe RGB, matrici, Bradford, XYZ ↔ Lab, Lab → sRGB per lo schermo. Sono circa 40 righe di numpy e non aggiungono 95 MB di dipendenze né un vincolo sulla versione di Python. I vettori di prova qui sopra vanno nei test.
- **Spazio della tabella: Lab D50**, la convenzione ICC. Con il profilo nella scansione si usano i suoi coloranti; senza profilo si assume sRGB, adattato a D50 con Bradford, e lo si scrive nel manifest.
- **Tabella colore**: il colore medio di ogni gradino (scale A e B unite) dalla scansione RGB, convertito in Lab. Fra i gradini si interpola **linearmente in Lab** sul valore scritto `p'`, come in MATH §11. Per lo schermo: Lab D50 → Bradford → sRGB, taglio a [0, 1], e si conta la quota di pixel tagliati.
- **Serve una scansione RGB.** Se la scansione ha solo il canale rosso, l'anteprima non si può fare e il tool lo dice.
- **Etichetta**, sempre visibile: «Anteprima simulata, non colorimetrica: colori ricavati dalla scansione del laboratorio (scanner non caratterizzato) e mostrati su uno schermo non calibrato. Indica toni e contrasto, non il colore esatto della stampa.»
- **Limiti dichiarati** nel report: profilo dello scanner assunto (con il nome); luce dello scanner diversa da quella di visione; sbiancanti ottici della carta non modellati; trama della carta mediata; schermo non calibrato; interpolazione fra 21 gradini; valida solo per la catena della stampa di calibrazione.

## Impatto su codice, test, MATH.md

- `core/color.py` (Lab), `proof/` (tabella colore, anteprima), comando `printlab proof`.
- MATH §11 completata con spazio, interpolazione ed etichetta.
- Test: vettori di prova; la tabella di una scansione simulata riproduce i colori degli inchiostri del simulatore; l'anteprima di un positivo uguale a un gradino ridà il colore del gradino.

## Da chiedere all'utente / al laboratorio

- La scansione del laboratorio avrà un profilo ICC incorporato? (È già nella scheda di scansione.)
- Il laboratorio ha un target IT8 per caratterizzare lo scanner? Con quello l'anteprima diventerebbe colorimetrica.
