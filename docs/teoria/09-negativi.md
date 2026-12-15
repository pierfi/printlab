# 9 · Dalla foto al negativo

Una volta che la curva esiste, il lavoro di tutti i giorni è trasformare una foto in un negativo da far stampare. In mezzo ci sono quattro passaggi che sembrano ovvi e non lo sono: capire che cosa significano i numeri della foto, ridurla a una scala di grigi, portarla alla dimensione fisica giusta, e aggiungere quel poco che serve a controllare la stampa. Le formule sono in MATH §13, il codice in `src/printlab/negative/`.

## Che cosa significano i numeri di una foto

Un JPEG o un TIFF contiene codici, per esempio `(200, 120, 40)`. Quanta luce rappresentano dipende dallo **spazio colore** in cui la foto è stata salvata: lo stesso `(0, 255, 0)` è un verde più saturo e meno luminoso in Adobe RGB che in sRGB. L'informazione sta nel **profilo ICC** incorporato nel file.

Per le foto il profilo è quasi sempre di tipo *matrice/TRC*:

- tre **curve di tono** (TRC, *tone reproduction curve*), una per canale, dicono come un codice diventa luce lineare. In sRGB la curva è un tratto rettilineo vicino al nero e poi una potenza 2,4; in Adobe RGB una potenza 2,2;
- tre **coloranti**, i colori XYZ dei primari rosso, verde e blu. La loro componente `Y` è la luminosità di ciascun primario: in sRGB il verde conta il 72 %, il blu il 6 %.

Print Lab legge questi due ingredienti dal file e li applica a 16 bit. Se il file non ha profilo, assume sRGB (è l'ipotesi standard del web e delle fotocamere) e lo scrive nel manifest del negativo.

## Ridurre a grigio: il mixer

Il grigio "giusto" di un colore è la sua **luminanza** `Y`, calcolata sulla luce **lineare**, non sui codici. La differenza si vede: mescolare i codici con gli stessi pesi dà grigi più scuri per i colori saturi, e un rosso e un verde di uguale luminosità escono diversi.

Il **mixer monocromatico** generalizza la luminanza con pesi scelti: `Y = w_r R + w_g G + w_b B`, con i pesi normalizzati a somma 1. È l'equivalente digitale dei filtri colorati della pellicola in bianco e nero:

| Pesi | Effetto | Come un filtro |
|---|---|---|
| luminanza (default) | grigi fedeli alla luminosità | nessun filtro |
| `1,0,0` | rossi e gialli chiari, cielo blu scuro | rosso |
| `0,1,0` | vegetazione più chiara | verde |
| `0,0,1` | cielo chiaro, pelle e foglie scure | blu |

Poiché i pesi sommano a 1, i grigi neutri non cambiano mai: il mixer sposta solo i colori.

## Il positivo: perché la curva sRGB

La luminanza lineare non è comoda come scala di toni: metà della scala è occupata dalle luci, e le ombre restano compresse in pochi valori. Il positivo `p` è quindi la luminanza **ricodificata con la curva sRGB**. I passi di `p` sono vicini a passi uguali di chiarezza percepita, e una foto sRGB in bianco e nero mantiene esattamente i suoi valori. Su questa scala lavora la curva di correzione: con l'obiettivo lineare, un grigio `p` della foto viene stampato come il gradino `p` della scala di calibrazione dopo la correzione.

## Dimensione fisica e ricampionamento

Il negativo si stampa a contatto: la sua dimensione **è** la dimensione della stampa. Si chiede un riquadro, per esempio 13 × 18 cm, e si sceglie fra:

- **adattare** (default): la foto intera dentro il riquadro, un lato lo tocca, l'altro può restare più corto;
- **riempire** (`--crop`): il riquadro esatto, la foto tagliata al centro.

Il numero di pixel nasce dai millimetri e dai ppi del file (capitolo 5). Quasi sempre la foto ha più pixel del necessario e si **rimpicciolisce**: Print Lab fa la media dei pixel *in luce lineare*. Una trama fine di bianchi e neri vista da lontano è un grigio al 50 % di luce, non al 50 % di codice; mediare i codici la scurirebbe. Se invece la foto va **ingrandita** più di due volte, i dettagli diventano morbidi e il manifest lo segnala.

## La striscia di controllo e l'etichetta

Sotto l'immagine ogni negativo porta una **striscia di 11 gradini** (0, 10 %, ..., 100 %) che riceve la curva come la foto. Se la catena è quella della calibrazione, la striscia stampata va dal blu pieno al bianco a passi regolari. Due usi:

1. a colpo d'occhio: gradini irregolari o estremi chiusi dicono che la stampa non è andata come previsto, prima ancora di guardare la foto;
2. nel tempo: confrontando le strisce di stampe diverse si vede se il laboratorio, la pellicola o la lampada sono cambiati.

L'etichetta (foto, profilo e stato, dimensioni, ppi, data, hash breve della foto) è testo binario, mai curvato, come la cornice della striscia e i margini. Il testo è anche il controllo dello specchio: sul file si legge al contrario, sulla stampa nel verso giusto.

## Il manifest del negativo

Accanto al TIFF c'è un `.negative.json` che rende il negativo riproducibile: hash della foto e del profilo, come sono stati interpretati i colori (profilo e pesi), ritaglio, dimensioni in pixel e in mm, ppi effettivi, valori della striscia prima e dopo la curva, avvisi. Un negativo fatto con un profilo in **bozza** lo dice nell'etichetta e nel manifest: la curva non è ancora stata verificata da una stampa (passi 7-9).
