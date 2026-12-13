# R-01 — Studio di CyanoLUT

Stato: **chiusa** · 13/12/2026 · M4

Fonte: [github.com/alareta/CyanoLUT](https://github.com/alareta/CyanoLUT), commit `5aebb7cceb1508dc6af6426a406fd3d6066da340` (8/10/2026), file unico `index.html` e README. Licenza MIT, © 2026 Alberto Areta. Clone di sola lettura fuori dal repo (`~/ref/CyanoLUT`). Nessun frammento di codice copiato in printlab.

## Risposte

1. **Finestra di misura.** L'utente clicca primo e ultimo gradino di ogni colonna; i centri intermedi sono interpolati. Su ogni centro una finestra rettangolare proporzionale alla patch (cursore "finestra", in %); valore = **mediana** dei pixel del canale scelto (`r`, `g`, `b` o luma con pesi Rec.601 0,299/0,587/0,114). Si misura sul canvas del browser, quindi a **8 bit**, anche se il file è a 16.
2. **Normalizzazione.** Nessun riferimento separato: `D = −log₁₀(max(v/255; 0,002))`, poi `D − D_min` sugli stessi gradini. Bianco e Dmax sono gli estremi della scala stessa: un cartoncino dimenticato, una pellicola che non blocca o un'ombra non si vedono.
3. **PAVA e PCHIP.** PAVA pesato con pesi dalla pendenza locale: `w = 0,35 + 0,65·√(|D_{i+1} − D_{i−1}| / max)`. I gradini piatti pesano meno, in modo euristico (in printlab il peso viene dal rumore, MATH §3.2). Opzionale un prefiltro `[¼ ½ ¼]`. PCHIP Fritsch–Carlson con media armonica pesata; le derivate agli estremi sono le secanti, non la formula a tre punti di SciPy. Curva campionata su 256 punti.
4. **Inversa.** LUT a 256 voci intere (0–255): obiettivo `D_target = D_max · k/255`, cioè **densità lineare nel valore del negativo**. Nei plateau restituisce il **centro** del tratto piatto (printlab lo attraversa con un salto, MATH §7.1). Opzione "inverti senso": `255 − lut[255 − k]`.
5. **Esportazioni.**
   - `.acv`: versione 4, una curva, **16 punti** `(output, input)` uint16 big-endian presi dalla LUT.
   - `.cube`: `LUT_1D_SIZE 256`, dominio 0–1, la stessa LUT ripetuta sui tre canali.
   - `.csv`: misure e LUT.

   La LUT si applica al **negativo** in scala di grigi (printlab: al positivo, prima dell'inversione; MATH §1). Utile per R2, M7.
6. **Licenza MIT.** Chi copia "porzioni sostanziali" deve riportare copyright e testo della licenza. printlab non copia codice. Il test incrociato esegue le funzioni originali **dal clone**, tramite node, e salva solo gli output, citando commit e data. La citazione resta come cortesia e tracciabilità.

## Confronto sugli stessi dati

Script: [`scripts/r01_cyanolut_cross.py`](scripts/r01_cyanolut_cross.py), [`scripts/r01_cyanolut_run.mjs`](scripts/r01_cyanolut_run.mjs). Scenari `ideal` e `plateau-blue` del laboratorio virtuale, scala A, medie a 8 bit come le vedrebbe il browser. Output in `tests/golden/cyanolut/`; test: `tests/e2e/test_cross_cyanolut.py`.

Stampando entrambe le correzioni attraverso la stessa risposta stimata:

| Scenario | Curva | errore medio da `y = p` | errore medio da `D = D_max(1 − p)` | max differenza tra le curve |
|---|---|---|---|---|
| ideal | printlab | 0,000 | 0,034 | — |
| ideal | CyanoLUT | 0,079 | 0,001 | 0,094 |
| plateau-blue | printlab | 0,000 | 0,034 | — |
| plateau-blue | CyanoLUT | 0,080 | 0,001 | 0,054 |

Ciascuno strumento raggiunge il **proprio** obiettivo. Quindi stimano la stessa catena allo stesso modo, e la differenza viene solo da cosa chiamano "lineare". Con l'obiettivo di CyanoLUT i mezzitoni escono più scuri: `y ≈ 0,38` a `p = 0,5`.

## Decisione

- Nessun cambiamento di formula: la pipeline di printlab (PAVA pesato col rumore, PCHIP, inversa su 4096 punti, 16 bit) resta. Quello che CyanoLUT non ha e printlab sì: riferimenti separati, scala doppia, diagnosi, misura a 16 bit.
- Idea presa da CyanoLUT e citata: il plateau verso il blu indica **sovraesposizione** (testo della diagnosi `PLATEAU_BLUE`, teoria cap. 8).
- La scelta dell'obiettivo (rosso lineare contro densità lineare) passa a R-06: va decisa su stampe vere.

## Da chiedere all'utente

- Vuoi un obiettivo "densità lineare" come opzione (`--target density`), per confrontare a vista con CyanoLUT? Servirebbe una riga in MATH §6. Il costo è piccolo, ma conviene deciderlo dopo la prima stampa.
