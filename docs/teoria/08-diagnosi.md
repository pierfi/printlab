# 8 · Leggere il report: rumore, plateau e diagnosi

Il comando `printlab fit` produce una curva e un report. La curva è sempre calcolabile; il report dice **quanto fidarsi** e, quando qualcosa non va, **che cosa cambiare nella catena**. Questo capitolo spiega le idee che stanno dietro le diagnosi.

## Il rumore di una lettura non è il rumore dei pixel

Ogni gradino si misura come mediana di migliaia di pixel (capitolo 2). La dispersione dei pixel `s` (MAD) descrive la grana della carta e dello scanner: è grande, qualche centesimo. La **mediana** di migliaia di pixel è invece molto più stabile, come la media di tanti lanci di dado oscilla molto meno di un singolo lancio.

Quello che conta per distinguere due gradini è un'altra cosa ancora: quanto cambierebbe la lettura se si stampasse e si misurasse di nuovo lo stesso valore. Lì entrano anche la stesura (il sensibilizzatore non è mai steso in modo perfettamente uniforme), la carta, l'asciugatura. Questo rumore non si ricava dai pixel di una zona sola: serve una **misura ripetuta**.

La scala doppia la fornisce gratis: ogni valore è stampato due volte, in punti lontani del foglio. La differenza `u_i = y_i^A − y_i^B` contiene:

- una parte **sistematica**, la lampada (capitolo 6), che si toglie con una regressione;
- una parte **casuale**, la ripetibilità della catena.

Se ogni lettura ha rumore `σ`, la differenza di due letture indipendenti ha varianza `σ² + σ² = 2σ²`, quindi `σ = dispersione(u) / √2`. Come dispersione si usa ancora la MAD (×1,4826), che ignora un gradino con un granello di polvere. Il risultato è tipicamente dieci volte più piccolo di `s`: usare `s` farebbe vedere plateau inesistenti (MATH §5.3).

## Separabilità e plateau

Due gradini vicini sono **distinguibili** se la loro differenza supera il rumore con margine: `ŷ_{i+1} − ŷ_i ≥ 2σ`. Il fattore 2 è una scelta prudente: con rumore gaussiano, due letture che differiscono di 2σ si scambiano di posto raramente.

Un **plateau** è una fila di gradini non distinguibili: lì la catena ha "finito il contrasto" e la curva non può inventarlo. Conta dove si trova:

| Dove | Che cosa significa | Che cosa fare |
|---|---|---|
| verso il blu (p piccoli) | le zone più trasparenti della pellicola danno tutte il blu massimo: **sovraesposizione** | ridurre il tempo; se il plateau è largo (> 15 % della scala) rifare la scala |
| verso il bianco (p grandi) | l'inchiostro più denso blocca più UV del necessario | di solito niente: si perdono pochi codici |
| nei mezzitoni | non è un comportamento fisico normale | difetto di pellicola, stesura o misura: guardare l'overlay e ripetere |

Il plateau verso il blu è controintuitivo: sembra che manchi luce, invece ce n'è troppa. Lo osserva anche l'autore di CyanoLUT ("plateaus mean overexposure, not underexposure").

## I riferimenti come testimoni

Le zone di riferimento del foglio (capitolo 2) non servono solo a normalizzare: sono testimoni indipendenti della catena.

- **REF_INK** è l'inchiostro più denso. Se il tono che dà resta lontano dal bianco carta (`y < 0,97`), la pellicola lascia passare UV anche dove dovrebbe proteggere: la curva non potrà mai restituire il bianco (`UV_BLOCK_INSUFFICIENT`).
- **REF_DMAX** è pellicola trasparente, come il primo gradino della scala. Se i due differiscono oltre il rumore, le due zone hanno ricevuto luce diversa: contatto imperfetto, un'ombra, una lampada storta (`DMAX_MISMATCH`). Spesso compare insieme a `NONUNIFORM_EXPOSURE`.
- **REF_PAPER** è coperto da un cartoncino durante l'esposizione: è la carta che non ha visto luce. Se esce blu, il cartoncino non c'era (`PAPER_REF_EXPOSED`); il tool ripiega su REF_INK come bianco, ma perde il controllo sul blocco UV (`UV_BLOCK_UNVERIFIED`).

## Segni della scansione

Uno scanner con i livelli automatici stira l'istogramma: il riferimento più chiaro finisce a fondo scala, il più scuro a zero. La curva risultante descriverebbe lo scanner, non la stampa. Il segnale è semplice: un riferimento saturo, o al limite del fondo scala (`SCAN_AUTOCORRECTED`). La cura è nella scheda di scansione: tutte le correzioni automatiche disattivate.

## "Lineare" in che cosa

L'obiettivo di default è `g(p) = p`: il tono normalizzato misurato nel rosso, *così come lo scanner lo codifica*, cresce in modo uniforme. Non è l'unica scelta sensata:

- **CyanoLUT** rende lineare la **densità** di stampa (`D = −log₁₀ R`) rispetto al valore del negativo;
- **QuadToneProfiler** rende lineare `L*`.

Sugli stessi dati le curve di printlab e di CyanoLUT invertono la stessa catena in modo coerente (R-01, test `test_cross_cyanolut.py`), ma le curve differiscono fino a circa 0,09. Stampata con la stessa catena, la versione "densità lineare" esce **più scura** in tutti i mezzitoni: a `p = 0,5` dà `y ≈ 0,38` invece di 0,50, a `p = 0,25` dà 0,16 invece di 0,25. Il motivo è la scala logaritmica: passi uguali di densità sono passi sempre più piccoli di luce riflessa verso le ombre. Quale delle due dia stampe più gradevoli si decide guardando stampe vere (R-06); intanto il profilo registra sempre quale obiettivo ha usato.

## Il profilo resta una bozza

Una curva calcolata da una sola scala è una **previsione**: "se la catena resta identica, la scala corretta uscirà così". Il report mostra l'errore previsto (vicino a zero per costruzione) accanto a quello misurato oggi. Solo la stampa di verifica (passi 7-9) misura l'errore vero, che include tutto ciò che varia da una stampa all'altra: è lì che il profilo passa da `draft` a `accepted`.

## Nel codice

- Fit, riferimenti, rumore: [`calibrate/fit.py`](../../src/printlab/calibrate/fit.py); `pair_noise_sigma` in [`core/metrics.py`](../../src/printlab/core/metrics.py).
- Diagnosi e messaggi: [`calibrate/diagnose.py`](../../src/printlab/calibrate/diagnose.py).
- Report: [`report/html.py`](../../src/printlab/report/html.py), [`report/plots.py`](../../src/printlab/report/plots.py), modello `report/templates/fit.html.j2`.
- Uno scenario per diagnosi: [`sim/scenarios.py`](../../src/printlab/sim/scenarios.py), verificati da `tests/e2e/test_diagnose_virtual_lab.py`.

## Riferimenti

- MATH §2.4, §3.4, §5.3, §5.4, §9.
- CyanoLUT, README, sezione "Design decisions worth knowing" (MIT, © 2026 Alberto Areta).
