# R-06 - Obiettivo tonale e soglie di accettazione

Stato: **aperta** (prima parte chiusa: default provvisorio) · 13 dicembre 2026 · Blocca: M1 (provvisorio), M4 (conferma)

## Domande

1. Che obiettivo usano i sistemi noti?
2. Default più sensato per la cianotipia: lineare nel rosso normalizzato o lineare in `L*`?
3. Soglie ragionevoli per `MAE`, `E_max`, gradini separabili.
4. Serve un parametro di "contrasto obiettivo" separato dalla calibrazione?

## Fatti verificati (con fonti)

- **QuadToneProfiler linearizza verso `L*`**: lo scopo della linearizzazione è distribuire i valori `L*` misurati in modo uniforme dal bianco carta al tono più scuro; senza misure applica una curva "linear Lab L" da 99,99 a 0,01; tra i tipi di curva d'uscita offre anche "perceptual rendering" e una curva manuale da `.acv` ([QTP-DN v3 - Linearization](https://publish.obsidian.md/quadtoneprofiler/Software+Development/Documentation+and+Instructions/QuadToneProfiler-DN+v3/2+Linearization); [Pro-DN - Linearization with Photoshop Curves Layer](https://publish.obsidian.md/quadtoneprofiler/Documentation+and+Instructions/QuadToneProfiler-Pro-DN/Linearization+with+Photoshop+Curves+Layer)). Fonte: documentazione dell'autore.
- QTP indica che 21 gradini bastano con uno scanner piano, e che più gradini migliorano soprattutto gli estremi (stessa fonte).
- Gli intervalli uguali in `L*` sono percepiti come passi di luminosità uguali; `L*` **non** è la percentuale di luce riflessa (discussioni su [Photrio](https://www.photrio.com/forum/threads/digital-camera-scanning-and-step-wedge-confusion.215097/) e sulla [lista colorsync-users](https://lists.apple.com/archives/list/colorsync-users@lists.apple.com/message/Z462GJSQFKPEDNWHJSK5S6SFR33AKERM)). È la definizione CIE di `L*`, non solo un'opinione.

## Ipotesi non verificate

- ~~CyanoLUT linearizza verso il canale rosso~~: **falso**, verificato in R-01. CyanoLUT misura nel rosso, ma rende lineare la **densità** `−log₁₀(R)` rispetto al valore del negativo. (Nota storica: PLAN §3 lo dava per lineare nel rosso.) La ricerca web del 13/12/2026 non lo trovava; l'utente ha confermato che esiste: [repository](https://github.com/alareta/CyanoLUT) (MIT, `index.html`), [articolo](https://www.alternativephotography.com/calibrating-negatives-cyanotype/), [versione online](https://cyanolut.vercel.app/). Lo studio del codice è in R1 (M4).
- PDN (Nelson) e Reeder & Anderson: non verificato da fonti primarie. L'utente non ha i libri: per decisione dell'utente (13/12/2026) R6 non resta bloccata su questo, si decide con la prima scansione reale.
- Differenza visiva attesa: una scansione senza gestione colore è codificata in gamma (≈ sRGB, ipotesi R4). Il valore codificato è già una scala quasi percettiva, per cui "lineare nel rosso codificato" dovrebbe stare **vicino** a "lineare in `L*` del canale rosso", con differenze maggiori nelle ombre. Rispetto a `L*` del colore reale (blu di Prussia) la differenza non è stimabile senza scansioni reali.

## Decisione e motivazione (provvisoria, M1)

1. **Default: `space = red`, `target = linear` (`g(p) = p`)**, come MATH §6. Motivo: è l'unico spazio misurabile in modo affidabile con uno **scanner non caratterizzato** (serve solo la monotonia). `L*` e densità richiedono la linearizzazione dello scanner (R4, carta grigia di riferimento): finché R4 non è chiusa, `lstar` resta un'opzione e non il default.
2. Ogni profilo registra `measurement.space` e `target.kind/params`: cambiare default in M4 non invalida i profili precedenti.
3. **Obiettivi disponibili** (MATH §6): `linear`, `gamma(γ)`, `range(y_lo, y_hi)`. Il gamma è il parametro di **contrasto per gusto**: resta nel profilo come scelta dichiarata, separato dalla misura della catena (domanda 4: sì, ma come obiettivo, non come seconda curva).
4. **Soglie provvisorie**:

   | Uso | MAE | E_max | Separabili | Plateau |
   |---|---|---|---|---|
   | Accettazione del profilo v1 su stampa reale (MATH §9) | ≤ 0,02 | ≤ 0,05 | ≥ 18/20 | nessuno centrale |
   | Successo sul laboratorio virtuale con rumore realistico (PLAN §2.3) | ≤ 0,01 | ≤ 0,03 | - | - |

   La soglia reale è più larga perché include la variabilità di stesura e asciugatura, che il simulatore non modella.
5. Separabili: `y_{i+1} − y_i ≥ k·σ` con `k = 2` (MATH §5.3, §9).

## Impatto su codice, test, MATH.md

- `core/target.py`: `TargetSpec` con `linear | gamma | range`, default `linear`.
- `config.py`: `DEFAULT_SPACE = "red"`, `DEFAULT_TARGET = linear`; soglie in `core/metrics.py` come costanti nominate.
- MATH.md: nessuna formula cambiata.
- Seconda parte (M4): confronto lineare-in-`red` contro lineare-in-`L*` sulla prima scansione reale, poi ADR.

## Da chiedere all'utente / al laboratorio

Risposte dell'utente (13/12/2026): CyanoLUT esiste (link sopra); i libri non sono disponibili; si tiene il default "lineare nel rosso" e si decide in M4 con la prima scansione reale. Niente di aperto per la prima parte.

## Seconda parte (M4, 13/12/2026)

- **Confronto con CyanoLUT sugli stessi dati (R-01).** Le due correzioni stimano la stessa catena e differiscono solo per l'obiettivo. Stampata, la versione "densità lineare" esce più scura nei mezzitoni: `y ≈ 0,38` contro `0,50` a `p = 0,5`. Le curve differiscono fino a 0,09.
- **Rumore misurato sul laboratorio virtuale.** Con il nuovo `σ` della scala doppia (MATH §5.3), lo scenario regolare ha `σ ≈ 0,002` e 20/20 gradini separabili; la correzione prevista rispetta le soglie simulate (MAE ≤ 0,01, E_max ≤ 0,03). Il simulatore però non modella la disuniformità della stesura, che sulla carta vera alzerà `σ`: le soglie reali restano quelle provvisorie della tabella.
- **Default invariato** (`red`, `linear`): la decisione finale resta legata alla prima stampa reale. Proposta per quel momento: stampare la stessa foto con l'obiettivo di default e con `--target gamma` (o con un obiettivo in densità, se l'utente lo vuole: R-01) e scegliere a vista, poi ADR.
