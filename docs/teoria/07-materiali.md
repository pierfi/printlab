# 7 · Materiali e ricalibrazione

## La curva appartiene alla catena

La curva di correzione compensa la risposta di **tutta** la catena: stampante e inchiostro, pellicola, lampada, carta, chimica, stesura, lavaggio (capitolo 1). Non è una proprietà della foto né del formato. Vale finché ogni anello resta uguale: cambiarne uno può spostare il blu massimo, il bianco o la forma della risposta. Per questo ogni profilo registra la catena completa: si può sempre controllare a quale catena appartiene una curva.

## Che cosa cambia, e quanto

| Se cambi | Che cosa si sposta | Che cosa fare |
|---|---|---|
| Carta | tempo base, blu massimo, forma della curva, bianco | rifare il tempo base e verificare la curva con una scala; spesso serve un profilo nuovo |
| Ricetta o lotto della chimica | velocità e profondità del blu | verificare; profilo nuovo se cambia la ricetta |
| Stesura (quantità, pennello, passate) | profondità e uniformità del blu | verificare |
| Lampada o distanza | quantità di UV, quindi il tempo base | rifare il tempo base; la forma della curva di solito regge |
| Pellicola, stampante, impostazioni del laboratorio | quanto UV blocca ogni grigio del file | ricalibrare |
| Scanner o impostazioni di scansione | solo la **misura**, non la stampa | rifare le misure, non le stampe |
| La foto | niente | niente: la curva vale per tutte le foto |
| Il formato | niente: a contatto la scala è 1:1 | niente |

"Verificare" vuol dire stampare la scala corretta con la curva attuale e misurarla (passi 7–9 del flusso di lavoro): se i gradini salgono regolari, la curva resta e la catena aggiornata va annotata nel profilo; se no, si fa un profilo nuovo, figlio del precedente.

Una regola segue da questa tabella: in ogni prova **si cambia una sola variabile**. Se due anelli cambiano insieme, la misura non dice quale dei due ha spostato la curva.

## La carta

La carta non è un supporto neutro: è il luogo dove avviene la reazione.

- **Collatura e assorbenza.** La collatura (interna o superficiale) decide quanta emulsione resta in superficie e quanta penetra tra le fibre. Più sensibilizzatore in superficie dà di solito un blu più profondo; una carta molto assorbente lo porta in profondità, dove la luce arriva meno e il lavaggio lo rimuove peggio.
- **Riserva alcalina.** Molte carte "acid free" sono tamponate con carbonato di calcio. Il blu di Prussia è instabile in ambiente alcalino: si decompone verso idrossido di ferro, giallastro. Su carta tamponata il blu può risultare più debole o sbiadire con il tempo. La scheda tecnica della carta lo dice ("buffered", "riserva alcalina"); per la cianotipia sono preferibili carte non tamponate.
- **Superficie.** Una superficie ruvida diffonde di più la luce riflessa: lo stesso deposito di blu appare più chiaro e il blu massimo misurato (`Dmax`) scende rispetto a una carta satinata.
- **Tono del bianco.** Una carta calda o fredda sposta il punto di partenza della scala. La normalizzazione (capitolo 2) si riferisce al bianco della carta, quindi la curva resta coerente, ma il contrasto disponibile cambia.

## Chimica, luce, tempo

- **Ossidazione dopo il lavaggio.** Il blu della cianotipia si scurisce per ore dopo il lavaggio, mentre il ferro si riossida all'aria. Per questo ogni stampa si giudica e si scansiona dopo **24 ore**: misurare prima vorrebbe dire calibrare su un blu che sta ancora cambiando.
- **Sorgente.** La lampada UV va accesa qualche minuto prima, perché l'emissione si stabilizzi, e tenuta sempre alla stessa distanza: l'irradianza cala con la distanza, e con lei si allunga il tempo base. Il sole varia con l'ora, la stagione e le nuvole: va bene per stampare, non per calibrare.
- **Pressione di contatto.** Senza contatto uniforme (vetro pesante o torchietto) il negativo si stacca in alcuni punti e l'immagine si ammorbidisce. La R di controllo letta dritta nella stampa conferma insieme lo specchio e il lato giusto della pellicola.

## Il foglio di controllo

Quando il bianco della stampa non è bianco, le cause possibili sono due: un'emulsione già velata (vecchia, esposta alla luce mentre asciugava, stesa su carta inadatta) oppure un negativo che non blocca abbastanza UV, o un'esposizione troppo lunga. Per distinguerle basta un **foglio sensibilizzato e solo lavato**, senza esposizione: se esce bianco, l'emulsione è sana e il problema è nel negativo o nel tempo; se esce azzurrino, il problema è nella chimica o nella carta, e nessuna curva può correggerlo.

## Nel codice

- La catena e il suo stato: modello `Chain` in [`model/common.py`](../../src/printlab/model/common.py).
- Profili figli e composizione delle curve: [`model/profile.py`](../../src/printlab/model/profile.py), capitolo 3.
- Diagnosi della carta velata e del cambio di laboratorio: M4.

## Riferimenti

M. Ware, *Cyanomicon* (2014), su chimica, carte e stabilità della cianotipia. C. James, *The Book of Alternative Photographic Processes*, capitoli su cianotipia e carte.
