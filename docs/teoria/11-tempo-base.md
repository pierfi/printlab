# 11 · Il tempo base: la prova a strisce e la foto del telefono

Il tempo base è il primo numero della calibrazione e quello da cui dipendono tutti gli altri. Questo capitolo spiega che cosa misura, perché la cianotipia lo rende sfuggente (saturazione, auto-mascheratura, ossidazione dopo il lavaggio) e perché una foto del telefono può aiutare a sceglierlo solo come misura **relativa**.

## Che cos'è e perché è il riferimento di tutto

Il tempo base è l'esposizione **minima** che dà il blu **massimo** attraverso la pellicola trasparente, senza inchiostro. Ware lo chiama *Standard Printing Exposure*: l'esposizione in cui la pellicola trasparente dà una densità "quasi" massima e lascia ancora separazione nelle ombre più profonde. Aggiunge che non è definito in modo netto. CyanoLUT sceglie il primo tempo il cui blu non si distingue più da quello della striscia successiva.

È il riferimento della catena perché la curva di correzione (capitoli 1 e 3) descrive la stampa **a quel tempo**. Al tempo base, `p = 0` (pellicola trasparente) dà il blu pieno, e la curva distribuisce i toni tra quel blu e il bianco della carta.

- **Tempo più corto**: il blu pieno non arriva. Le ombre restano grigie e nessuna curva può crearle, perché la curva sposta i toni ma non aggiunge densità.
- **Tempo più lungo**: i valori più trasparenti della pellicola danno tutti lo stesso blu. Il report di `fit` lo mostra come plateau verso il blu (capitolo 8): codici sprecati.

Per questo il tempo base si fissa al passo 3, prima della scala (passo 4), e resta lo stesso per tutte le stampe della catena: il manifest lo registra in `basetime_s`.

La prova è semplice: un foglio steso come per le stampe, sotto la stessa pellicola trasparente, esposto a strisce. Si scopre (o si copre) una striscia alla volta, così ogni striscia riceve un tempo diverso. Una striscia resta coperta per tutto il tempo: è la carta, il riferimento del bianco. Se si può, si tiene coperta anche una fascia in testa a tutte le strisce: un bianco carta **locale** per ogni striscia (più avanti si vede perché aiuta).

## Saturazione e auto-mascheratura

La luce UV riduce il citrato ferrico a ferro ferroso, che con il ferricianuro forma il blu di Prussia. All'inizio ogni minuto in più aggiunge molto blu. Poi la crescita rallenta per due ragioni:

- il sensibilizzatore si esaurisce: resta sempre meno sostanza da trasformare;
- il blu già formato assorbe parte della luce destinata allo strato sotto (**auto-mascheratura**, in fotochimica "effetto filtro interno").

La curva del blu in funzione del tempo `d(t)` sale in fretta e poi si appiattisce. La descrizione più semplice è un'esponenziale che satura, `d(t) = d_∞ (1 - e^(-t/τ))`. L'auto-mascheratura però allunga la coda: lo strato profondo riceve sempre meno luce e continua a scurirsi lentamente. Un'esponenziale adattata a dati con coda lunga sbaglia nel modo tipico: `τ` troppo corto, `d_∞` troppo basso. Per questo il tool la disegna solo come aiuto per l'occhio ("indicativo, non usato per il tempo base") e non riporta `τ`.

Il criterio non ha bisogno di un modello: confronta le strisce tra loro. Sul simulatore la saturazione esponenziale e una con coda logaritmica danno lo stesso tempo base (test `test_base_time_does_not_depend_on_the_print_model`).

## Il criterio: entro δ dal massimo

Ogni striscia si legge nel canale rosso, quello in cui il blu di Prussia ha più contrasto (capitolo 2), come rapporto con la carta della stessa foto:

```
d_k = 1 - m_k / m_carta        (0 = carta, più grande = più blu)
```

Il tempo base è il primo tempo che arriva **entro δ dal blu massimo**: `t_base = min{t_k : d_max - d_k ≤ δ}`, con `δ = max(0,02; 3·σ_d)`.

- **Perché 0,02 nel rosso codificato.** Vicino alla Dmax della cianotipia 0,02 nel valore del file (codificato in gamma) vale circa 2 L* del rosso e 0,05-0,07 D. È il gradino "appena distinguibile" di Ware, la differenza più piccola che l'occhio coglie su una scala di grigi. Lo stesso 0,02 in riflettanza lineare varrebbe 0,09-0,22 D: nelle ombre la luce riflessa è poca, e un passo fisso di luce è un passo enorme di densità. Il valore codificato, come l'occhio, è quasi uniforme in densità.
- **Perché 3·σ_d.** Se la foto o la stesura sono rumorose, due strisce possono sembrare diverse per caso. `σ_d` viene dalla dispersione delle mediane di 4×4 blocchi di ogni striscia, non da quella dei pixel: come nel capitolo 8, la trama della carta gonfia la dispersione dei pixel ma non sposta la mediana.

![La curva d(t) di una prova simulata: strisce con incertezza, fascia entro δ dal massimo, tempo base, fit indicativo tratteggiato](../img/basetime-curve.svg)

Il tool controlla anche la **forma** della curva. Se l'ultima striscia è ancora più blu della precedente di oltre δ, il massimo non è raggiunto e bisogna allungare i tempi (`BASETIME_NOT_REACHED`). Se già la prima striscia è al massimo, il tempo base può essere più corto di tutti quelli provati (`BASETIME_ALL_SATURATED`).

## Dopo il lavaggio il blu continua a scurirsi

Con esposizioni lunghe parte del blu di Prussia si riduce a **bianco di Prussia**, incolore: le zone più esposte schiariscono (solarizzazione) e il colore "bronzo" che si vede durante l'esposizione ne è un segno. Dopo il lavaggio il bianco di Prussia si riossida all'aria e torna blu: oltre il 95% in un giorno, il 99% in cinque giorni (dati di Ware sulla stessa reazione). Un bagno di acqua ossigenata diluita (0,3% per circa 30 s) dà subito il tono finale e non scurisce oltre.

Conseguenze pratiche:

- senza perossido si aspettano **almeno 24 h** (meglio 48) prima di giudicare o fotografare le strisce, al buio o in luce d'interni;
- si giudicano le strisce **asciutte**: da bagnate sembrano più chiare;
- le strisce hanno lo **stesso trattamento** delle stampe: un primo bagno acido cambia la curva, non solo la velocità.

Una foto fatta un'ora dopo il lavaggio mostra le strisce più lunghe **più chiare** di quelle intermedie: la curva cala dopo il massimo. Il tool lo segnala (`PHOTO_NONMONOTONIC`, e `BASETIME_TOO_EARLY` se le ore dichiarate sono meno di 24 senza perossido). Un calo può avere anche altre cause: un riflesso sulle ombre dense, un gradiente di luce, il tone mapping del telefono. Il tool non sceglie tra queste cause: chiede di guardare le strisce asciutte dopo 24 h.

## Perché la foto del telefono è una misura relativa

Una foto del telefono non è una misura di riflettanza. Tra la carta e il file il telefono applica una catena di operazioni:

1. **esposizione automatica**: un guadagno uguale per tutta l'immagine;
2. **bilanciamento del bianco**: un guadagno per canale;
3. **curva di tono** globale, non lineare (sui JPEG misurati il gamma equivalente va da 1,7 a 2,6);
4. **tone mapping locale** (HDR, Smart HDR, Deep Fusion): ogni pixel cambia in base ai suoi vicini;
5. nitidezza, riduzione del rumore, compressione JPEG.

Le prime tre operazioni sono **globali e monotone**: lo stesso valore diventa lo stesso valore ovunque, e un valore più chiaro resta più chiaro. Non cambiano l'ordine delle strisce. Il rapporto `m_k / m_carta` annulla anche i guadagni: esposizione e bilanciamento si cancellano. La curva di tono cambia i numeri ma, sui margini realistici, non il tempo base (test di proprietà `test_basetime_properties.py`). Per questo il confronto **tra strisce della stessa foto** regge. I valori assoluti invece non valgono niente fuori da quella foto: due foto diverse non si confrontano, e una foto non produce mai un profilo. `measure` rifiuta i JPEG e i file con EXIF di fotocamera (`INPUT_IS_PHOTO`): la curva nasce solo dalla scansione del laboratorio.

Altre cose rompono il confronto, perché agiscono **diversamente in punti diversi** della foto:

- un **gradiente di luce** o la vignettatura residua (2-6% nei telefoni): le strisce stanno in fila in ordine di tempo, quindi un gradiente lungo la fila si somma proprio alla differenza che si vuole misurare;
- il **tone mapping locale**: schiarisce le zone scure grandi più di quelle piccole. Le strisce più lunghe, scure e vicine ad altre scure, vengono sollevate più delle altre: la curva si appiattisce prima e il tempo base sembra più corto;
- un **riflesso** speculare sulla carta ruvida, con luce radente.

![Effetto di luce e tone mapping sulla curva, prova simulata: un gradiente del 12% sposta poco; il tone mapping locale forte appiattisce la curva e anticipa il tempo base a 7 min; con la fascia coperta il tempo base torna a 10 min](../img/basetime-ltm.svg)

La figura viene dal simulatore (`printlab.sim.striptest`). Il tone mapping locale non lascia tracce nel file. Lo dichiarano solo alcuni telefoni, nell'EXIF (`CustomRendered`, `CompositeImage`: avviso `PHOTO_HDR`), e Deep Fusion non lo dichiara mai. Qui aiuta la **fascia coperta**:

- ogni striscia si divide per il bianco della propria fascia, quindi il gradiente tra le strisce si annulla, e lo stesso vale per buona parte del tone mapping, che solleva insieme la striscia e la sua fascia;
- le fasce sono più riferimenti della stessa carta: se differiscono tra loro più del 3%, la luce non era uniforme o il telefono ha elaborato la foto per zone (`PHOTO_UNEVEN`, errore oltre l'8%).

Senza fascia c'è un solo riferimento carta, e il tool può solo dire che l'uniformità non è controllabile.

## Regole di scatto

- Strisce **asciutte**, dopo 24 h senza perossido; non lasciarle al sole prima della foto (il blu sbiadisce, poi recupera al buio).
- Luce **diffusa e uniforme**: ombra o cielo coperto, niente sole diretto, niente flash, niente luce radente. Inclinare appena la luce per evitare riflessi sulla carta ruvida.
- Telefono **parallelo** al foglio, senza la sua ombra; le strisce riempiono l'inquadratura ma restano lontane dai bordi (la vignettatura cresce verso gli angoli).
- **Blocco AE/AF**: tenere premuto sulla striscia carta finché il telefono blocca esposizione e messa a fuoco. Spegnere l'HDR, se il telefono lo permette.
- Tutte le strisce e la carta nello **stesso scatto**; se possibile la fascia coperta in testa a tutte.
- Salvare in **JPEG** ("Più compatibile" sugli iPhone) oppure sviluppare il RAW in TIFF 16 bit con impostazioni neutre: nessun auto-tono, nessun contrasto locale, nessuna nitidezza. HEIF e DNG non si leggono direttamente. Il RAW di un telefono non è "più vero": ProRAW e il DNG dei Pixel sono già fusi da più scatti.

## L'anteprima

Il tool divide l'immagine in bande uguali e sposta ogni confine sul salto di tono più vicino, entro il 15% della larghezza di una banda. Legge poi il 60% centrale di ogni banda, lontano dai bordi, dove la penombra del cartoncino sfuma il passaggio tra due tempi. Se i confini non tornano, usa le bande uguali e lo dice (`PHOTO_GEOMETRY`). L'anteprima va sempre guardata: ogni riquadro deve stare dentro la sua striscia.

![Anteprima di controllo su una foto simulata: bande, zone di lettura e fasce coperte in bianco e nero](../img/basetime-photo.png)

## Nel codice

- Bande, zone di lettura, criterio e controlli: [`calibrate/basetime.py`](../../src/printlab/calibrate/basetime.py).
- Cartella `03_basetime/`, copia della foto, manifest: [`basetime.py`](../../src/printlab/basetime.py); grafico, anteprima e report: [`report/basetime.py`](../../src/printlab/report/basetime.py).
- EXIF e rifiuto delle foto in `measure`: [`io/exif.py`](../../src/printlab/io/exif.py), `refuse_photo` in [`experiment.py`](../../src/printlab/experiment.py).
- Prova a strisce e telefono simulati, uno scenario per ogni diagnosi: [`sim/striptest.py`](../../src/printlab/sim/striptest.py), verificati da `tests/e2e/test_basetime_virtual_lab.py`.

## Riferimenti

- MATH §4; ricerche [R-07](../research/R-07-tempo-base.md) e [R-17](../research/R-17-foto-telefono.md).
- M. Ware, *Cyanomicon* (SPE, solarizzazione, riossidazione, Dmax nel rosso).
- L'articolo di CyanoLUT su alternativephotography.com, "Calibrating negatives for cyanotype" (la prova a strisce).
