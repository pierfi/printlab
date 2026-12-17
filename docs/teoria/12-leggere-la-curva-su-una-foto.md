# 12 · Leggere la curva su una foto

`verify` giudica una curva da 21 gradini: errore medio, errore massimo, estremi. Ma una calibrazione si fa per stampare fotografie, e su una fotografia quei numeri non si vedono direttamente. Questo capitolo segue la stessa calibrazione dalla scala a un ritratto, con due prove: dove va a finire **un tono**, e che cosa succede alla **distanza fra due toni**. Poi mette accanto i quattro esiti di `verify` e mostra perché la decisione si prende sulla scala e non sulla foto.

Tutti i numeri vengono dal laboratorio virtuale: la catena regolare (`ideal`) del simulatore, i suoi semi fissi e la misura vera del tool. I ritratti sono due: Grace Hopper, il campione incluso in Matplotlib, e *Migrant Mother* di Dorothea Lange, da una copia di studio della scansione della Library of Congress (`docs/scripts/data/`). Le figure e i numeri li genera `docs/scripts/photo_figures.py`, e il test `tests/e2e/test_photo_figures.py` controlla che il simulatore racconti ancora questa storia.

## Lo spazio in cui si legge

Un valore sulla foto e uno sulla scala si confrontano solo se sono letti allo stesso modo. Il positivo `p` va da 0 (blu pieno) a 1 (carta), come la stampa misurata: canale rosso della scansione, normalizzato fra `REF_DMAX` e il bianco carta (capitolo 2). L'obiettivo di default è lineare, quindi un tono del positivo che vale 0,64 deve arrivare in stampa a 0,64.

Le letture sulla foto usano la mediana di 7 × 7 pixel attorno al punto: un volto non è un gradino uniforme, e un pixel solo leggerebbe la grana.

## Prima prova: un tono

Sulla guancia il positivo vale **0,638**. Senza curva il file per il laboratorio contiene `1 − 0,638 = 0,362`. La catena simulata stampa quel punto a **0,777**: troppo chiaro di quasi 0,14.

Il gradino più vicino della scala è il 13 (p = 0,65). Nella prima stampa misura 0,790. La guancia si comporta come la scala, ed è proprio questo che rende la scala utile: 21 punti noti descrivono come la catena tratta *qualunque* tono.

![A sinistra il positivo con la guancia. A destra la risposta misurata di v0, l'obiettivo e la correzione: la freccia arancione è l'errore di v0, quella azzurra è la correzione, che scende sulla curva di v0 fino al tono che stampa 0,638.](../img/photo-one-tone.png)

Per stampare 0,638 serve il valore del positivo che la catena porta a 0,638. Sulla curva di v0 è **0,509**: la correzione è `c(0,638) = 0,509`. Si scrive un positivo più scuro, il negativo diventa `1 − 0,509 = 0,491`, cioè più chiaro (più UV sulla carta), e la stampa scende. È la regola di MATH §1: la curva agisce sul positivo, prima dell'inversione. Nel foglio corretto la guancia misura **0,638**.

La correzione si ricava dalla scala, non dalla foto. Lo stesso calcolo fatto sulla guancia darebbe un'altra curva per ogni fotografia, e sarebbe pieno del rumore della grana e della messa a fuoco. Sulla scala, invece, ogni gradino è uniforme ed esiste due volte (scale A e B, capitolo 6).

## Seconda prova: due toni

Un tono al posto giusto è metà del lavoro. L'altra metà è la **separazione**: due toni vicini devono restare distinguibili. Il colletto della camicia (A) e la fronte (B) sono due toni chiari vicini.

| | A · colletto | B · fronte | Distanza |
|---|---:|---:|---:|
| Positivo | 0,899 | 0,753 | 0,147 |
| Stampa v0, senza curva | 0,962 | 0,874 | 0,088 |
| Stampa v1, con c₁ | 0,901 | 0,751 | 0,150 |

![Il ritratto da positivo, stampa v0 e stampa v1. In v0 colletto e fronte si avvicinano; in v1 la distanza torna quella del positivo.](../img/photo-two-tones.png)

In v0 la distanza perde il **40 %**. La ragione è la **pendenza** della risposta. Nelle alte luci la curva di v0 è più piatta della diagonale: un intervallo di `p` diventa un intervallo più stretto in stampa, e i dettagli chiari si impastano. Nelle ombre e nei mezzitoni accade il contrario: la curva è più ripida della diagonale e il contrasto aumenta. La correzione inverte la risposta: è ripida dove la catena è piatta e restituisce la distanza.

A occhio la differenza fra v0 e v1 sta proprio lì: le pieghe del colletto e le rughe della fronte. Dove guardare dipende dalla fotografia. Per questo la foto di prova sul foglio non serve a misurare, serve a chi stampa per scegliere che cosa controllare.

Due avvertenze:

- **Distanze uguali non vogliono dire toni giusti.** Una stampa che spostasse A e B tutti e due di 0,05 manterrebbe la distanza, ma sbaglierebbe tutti e due i toni. Le due prove si guardano insieme.
- **La lettura locale non è un gradino.** Sfocatura, risoluzione e allineamento spostano di qualche millesimo i valori su un volto, e molto di più vicino a un bordo netto. Il gradino uniforme resta il riferimento.

## La stessa curva su un'altra foto

*Migrant Mother* (Dorothea Lange, 1936) ha toni molto diversi dal ritratto di Hopper: quasi tutto sta nei mezzitoni, e l'unica alta luce ampia è il panno chiaro in basso. La curva è la stessa c₁, con la stessa catena e gli stessi semi. Il panno (A) e la coperta sopra di esso (B) sono due toni chiari vicini.

| | A · panno chiaro | B · coperta | Distanza |
|---|---:|---:|---:|
| Positivo | 0,914 | 0,737 | 0,177 |
| Stampa v0, senza curva | 0,968 | 0,863 | 0,105 |
| Stampa v1, con c₁ | 0,914 | 0,736 | 0,177 |

![Migrant Mother da positivo, stampa v0 e stampa v1. In v0 la foto è slavata e panno e coperta si avvicinano; in v1 tornano alla distanza del positivo.](../img/photo-two-tones-lange.png)

La distanza perde di nuovo il 40 % e la curva la restituisce. Qui però si vede anche un'altra cosa: in v0 **tutta** la foto è più chiara, perché la risposta della catena sta sopra la diagonale in tutta la scala, e una foto fatta di mezzitoni ne risente ovunque. Il ritratto di Hopper, con il suo nero pieno e il colletto bianco, lo nasconde meglio.

La curva non dipende dalla foto: è la stessa c₁, ricavata dalla scala. Le due foto mostrano lo stesso fatto in punti diversi, e una foto vale come prova solo per i toni che contiene. Per confrontare due stampe fisiche si usano lo stesso file e la stessa inquadratura.

## Quattro verifiche sulla stessa foto

La stessa curva c₁ va su quattro fogli corretti, stampati in quattro situazioni (capitolo 10 per le regole).

| Prova simulata | Errore medio | Errore massimo | Esito di `verify` | Che cosa fare |
|---|---:|---:|---|---|
| Stessa catena | 0,001 | 0,002 | `accepted` | guardare i dettagli della foto e promuovere il profilo |
| Mezzitoni più scuri (stesura diversa) | 0,036 | 0,057 | `refine` | estremi a posto: raffinare, c_tot = c₁ ∘ c₂ |
| Dopo il raffinamento | 0,001 | 0,002 | `accepted` | come il primo caso, con il profilo v2 |
| Dose UV ridotta del 15 % | 0,022 | 0,040 | `recheck-exposure` | prima il tempo base, poi la curva |

![Il ritratto come lo vuole l'obiettivo e nei quattro casi, con l'esito di verify.](../img/photo-verify.png)

Sulla foto i quattro casi si somigliano molto: i mezzitoni più scuri di 0,04 o un blu pieno più chiaro si notano solo affiancando le stampe, e alla luce giusta. La scala li separa con chiarezza. L'esito più istruttivo è l'ultimo. La foto della dose ridotta non sembra "da correggere", ma il blu pieno è salito (capitolo 10, "Perché gli estremi contano più della curva"). Una seconda curva compenserebbe i mezzitoni e lascerebbe le ombre slavate. La catena è cambiata, e va rimessa a posto la catena.

La regola che ne segue: **la foto conferma, la scala decide.** `promote --photo-ok` chiede di guardare la foto solo dopo un `verify` accettato, mai al posto suo.

## Riferimenti

- MATH §1 (convenzioni e pipeline), §3 (curva e inversione), §8 (composizione), §9.1 (decisione della verifica), §13 (dalla foto al positivo).
- Capitoli 2 (misura), 6 (scala doppia), 9 (dalla foto al negativo), 10 (verifica e raffinamento).
- Proposta 0001, "Due ritratti per leggere la curva di correzione": l'idea delle due prove e dei quattro scenari.
- Fotografie (pubblico dominio negli Stati Uniti): Commodore Grace M. Hopper, James S. Davis, U.S. Navy, come campione `grace_hopper.jpg` di Matplotlib; *Migrant Mother*, Dorothea Lange, Nipomo 1936, Farm Security Administration, [Library of Congress fsa.8b29516](https://www.loc.gov/resource/fsa.8b29516/), copia di studio descritta in `docs/scripts/data/README.md`.
