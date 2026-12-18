# Teoria

Questi capitoli spiegano la teoria su cui si basa Print Lab: la catena tonale della stampa a contatto, come la si misura, la matematica che la corregge, la geometria che rende la misura automatica, i file che vanno al laboratorio. Il codice è l'applicazione pratica di ciò che è scritto qui; ogni capitolo indica dove.

Le convenzioni e le formule vincolanti sono in [`MATH.md`](../MATH.md): qui si spiega *perché* funzionano.

| # | Capitolo | In pratica |
|---|---|---|
| 1 | [La catena tonale](01-catena-tonale.md) | perché serve una curva; positivo, negativo, specchio |
| 2 | [Misurare una stampa](02-misura.md) | riflettanza, densità, gamma dello scanner, canale rosso, normalizzazione |
| 3 | [Regressione monotona e inversione](03-regressione-monotona.md) | PAVA, PCHIP, curva inversa, composizione delle correzioni |
| 4 | [Marker fiduciali e geometria](04-marker-e-geometria.md) | ArUco, omografia, pellicola capovolta |
| 5 | [File per la stampa](05-file-per-la-stampa.md) | ppi, TIFF, quantizzazione, dithering |
| 6 | [Uniformità dell'esposizione](06-uniformita.md) | scala doppia, componenti pari e dispari |
| 7 | [Materiali e ricalibrazione](07-materiali.md) | carta, chimica, luce: cosa cambia la curva e quando rifarla |
| 8 | [Leggere il report](08-diagnosi.md) | rumore di una lettura, plateau, riferimenti come testimoni, "lineare" in che cosa |
| 9 | [Dalla foto al negativo](09-negativi.md) | profili ICC, mixer monocromatico, dimensione fisica, striscia di controllo |
| 10 | [Verifica, raffinamento e cambio carta](10-verifica-e-raffinamento.md) | estremi invariati, composizione c₁∘c₂, arresto sul rumore, stati del profilo, carta nuova |
| 11 | [Il tempo base](11-tempo-base.md) | prova a strisce, saturazione, ossidazione dopo il lavaggio, foto del telefono come misura relativa |
| 12 | [Leggere la curva su una foto](12-leggere-la-curva-su-una-foto.md) | un tono e due toni su due ritratti, pendenza della risposta, la foto conferma e la scala decide |
| 13 | [Esportare la curva e vedere la stampa](13-esportare-la-curva.md) | spline dell'.acv, LUT .cube e GIMP, errore sul tono stampato, anteprima in Lab, confronto di più misure |
| 14 | [Vedere a schermo](14-vedere-a-schermo.md) | anteprima e file, decimazione e media d'area, 8 bit senza stiramento, dal clic al pixel, errore di un clic |

Ordine di lettura consigliato: 1 → 2 → 3, poi gli altri secondo necessità.
