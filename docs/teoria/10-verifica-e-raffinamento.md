# 10 · Verifica, raffinamento e cambio carta

La prima curva nasce da una sola stampa: è una previsione. Dice "se la catena si comporta come nella prima scala, con questa correzione i gradini cadranno sull'obiettivo". La stampa di verifica (passi 7-9) controlla la previsione. Questo capitolo spiega che cosa si confronta, perché una seconda correzione si **compone** con la prima invece di sostituirla, quando conviene fermarsi e come capire se una carta nuova chiede una calibrazione nuova. Le formule sono in MATH §8, §9.1 e §9.2; il codice è in `src/printlab/calibrate/verify.py` (decisioni) e `src/printlab/verification.py` (file e report).

## Che cosa si verifica

Il foglio corretto `v1` ha lo stesso disegno del foglio `v0`, ma le zone tonali sono scritte con la curva: dove il positivo vale `p`, il negativo riceve `1 − c₁(p)`. Il layout conserva per ogni gradino il valore **di progetto** `p` e quello effettivamente scritto `c₁(p)`. La misura usa `p`: così la scala del foglio corretto racconta direttamente quanto la catena *corretta* `f₁(p) = f(c₁(p))` si avvicina all'obiettivo `g(p)`.

La pagina Notion 06 dà quattro criteri. Due li controlla il tool, due l'utente:

| Criterio | Chi lo controlla | Come |
|---|---|---|
| 1. gradini regolari, senza salti né plateau | `verify` | errore dall'obiettivo (MAE, E_max), gradini distinguibili, plateau |
| 2. bianco carta e blu pieno uguali alla prima stampa | `verify` | spostamento degli estremi grezzi |
| 3. la foto corretta è migliore | l'utente | `promote --photo-ok` dopo averla guardata |
| 4. ogni impostazione è nel diario | `promote` | tutti i campi della catena compilati |

## Perché gli estremi contano più della curva

La normalizzazione (capitolo 2) porta ogni stampa sulla scala da 0 (blu pieno) a 1 (carta) **della stessa stampa**. È comoda, ma nasconde una cosa: se tra la prima e la seconda stampa la lampada si è indebolita, il blu pieno diventa più chiaro, e la normalizzazione lo riporta a 0 come se niente fosse.

![Letture grezze del canale rosso: v0 con la lampada normale e v1 con la lampada indebolita. Il bianco carta coincide, il blu pieno di v1 è molto più chiaro.](../img/doc-extremes.png)

Per questo `verify` confronta prima le letture **grezze** dei riferimenti: `REF_DMAX` e il bianco carta di v1 contro quelli di v0, in frazioni della scala di v0. Se uno dei due si sposta più della tolleranza (0,03 della scala, oppure 3σ se il rumore è maggiore), l'esito è `recheck-exposure`: è cambiata la catena, e correggere la curva sarebbe curare il sintomo. Nella figura la dose è scesa del 15 %: il blu pieno sale di 0,17 della scala.

Questo confronto è affidabile solo se le due stampe passano dallo scanner nella stessa sessione, con le stesse impostazioni. Uno scanner diverso, o lo stesso con l'esposizione automatica, sposta gli estremi da solo. Per questo alla visita 4 si fa riscansionare anche la stampa v0, e `verify --rescan-v0` la misura accanto alla v1.

## Perché le correzioni si compongono

Supponiamo che gli estremi siano a posto ma che la scala corretta sia ancora lontana dall'obiettivo, magari perché la stesura del secondo foglio è venuta più carica. La catena che si è misurata è `f₁ = f ∘ c₁`: la risposta della stampa **già corretta**. Invertendola si ottiene `c₂`, la correzione che porterebbe `f₁` sull'obiettivo.

`c₂` non sostituisce `c₁`: lavora **sopra** di essa. Il negativo deve ricevere prima `c₂`, poi `c₁`:

```
c_tot(p) = c₁(c₂(p))        perché  f(c₁(c₂(p))) = f₁(c₂(p)) = g(p)
```

L'ordine conta: `c₂(c₁(p))` è un'altra curva, e sul laboratorio virtuale dà un errore più grande (il test `test_wrong_composition_order_is_worse` lo controlla).

![Le tre curve: c₁ dalla prima stampa, c₂ dalla stampa v1, e la loro composizione c_tot, che va nel negativo.](../img/doc-composition.png)

Il profilo raffinato conserva tutti e due i pezzi: `lut` = `c₂` (la correzione locale, utile per capire che cosa è cambiato) e `lut_composed` = `c_tot` (quella che il negativo riceve), più `parent`, il profilo da cui discende. Ogni passo resta tracciabile.

![Tre stampe della stessa catena simulata: v0 senza curva, v1 con c₁ (da raffinare), v2 con c_tot (accettata). A destra gli errori, con la fascia di accettazione e quella del rumore.](../img/doc-verify.png)

## Quando fermarsi

Ogni misura ha un rumore `σ` (capitolo 8: lo si stima dalle differenze tra le due scale A e B, che hanno gli stessi valori). Se l'errore più grande della scala corretta è già sotto `3σ`, la differenza dall'obiettivo non si distingue dal rumore: una nuova correzione inseguirebbe il rumore e la curva successiva sarebbe peggiore, non migliore. Il prototipo lo ha mostrato: alla seconda iterazione l'errore è salito da 0,009 a 0,013 con σ = 0,006.

Per questo `refine` rifiuta quando `max|e| < 3σ`, e `verify` segnala `NOISE_LIMITED` se l'esito è comunque `refine`: in quel caso il problema non è la curva ma la misura (scansione, stesura), e va ripetuta prima di correggere ancora. Nella figura qui sopra la fascia azzurra è `±3σ`: la scala v2 ci sta dentro.

## Gli stati di un profilo

Un profilo nasce sempre `draft`. Lo stato cambia solo con `promote`:

- `candidate`: c'è una verifica `accepted` della sua curva;
- `accepted`: in più l'utente ha guardato la foto di prova (`--photo-ok`) e il diario è completo;
- `retired`: non si usa più (resta su disco, per la storia).

La verifica è legata al **profilo e alla sua curva**, non al file: `promote` cerca, in tutti gli esperimenti, un `verify.json` di quel profilo con lo stesso hash dei valori di `c_tot`. Così cambiare lo stato (che riscrive il file) non invalida la verifica, e ricalcolare la curva sì.

## E se cambio carta?

Una carta diversa cambia due cose. Il **Dmax**, cioè quanto blu riesce a trattenere; e la **forma** della risposta, cioè come i mezzitoni si distribuiscono tra blu e bianco. La normalizzazione assorbe il primo: una carta che dà un blu più chiaro produce una stampa meno contrastata, ma i gradini cadono comunque al posto giusto sulla scala 0-1. Il secondo invece la curva non lo può assorbire.

La prova è economica perché la pellicola corretta esiste già: si rifà il tempo base con la carta nuova, si stampa la pellicola v1 e la si scansiona. `check-paper` misura la scala contro l'obiettivo del profilo:

- `keep`: la scala rispetta le soglie. Il tool scrive un profilo derivato in bozza, con la stessa curva, la carta nuova e il tempo base trovato con essa (`--exposure-s`). La prova stessa vale come verifica: il profilo derivato si promuove con `promote`, dopo aver guardato la foto di prova sulla carta nuova. La verifica del profilo di partenza non conta, perché era su un'altra carta;
- `new-calibration`: la forma è cambiata, serve un esperimento nuovo dal passo 1. Il profilo vecchio resta valido per la carta vecchia.

![La stessa pellicola corretta su tre carte simulate: quella della calibrazione, una carta B con il blu più chiaro ma la stessa forma (la curva regge), una carta C più morbida (serve una calibrazione nuova).](../img/doc-paper.png)

## Riferimenti

- Pagina Notion 06 del progetto, passi 7-9 e "E se cambio carta?": criteri di accettazione.
- MATH §8 (composizione e arresto), §9.1 (decisione della verifica), §9.2 (cambio carta).
- ADR-002: versioni dei fogli, cartelle, stati dei profili.
