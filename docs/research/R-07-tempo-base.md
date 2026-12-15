# R-07 - Tempo base e scurimento della cianotipia

Stato: chiusa · 15 dicembre 2026 · Blocca: M6

## Domande

1. Come definiscono il tempo base (SPT/SPE) le fonti pubblicate? "Prima striscia oltre la quale non scurisce più" è il criterio standard? La cianotipia classica può dare una `d(t)` non monotona (solarizzazione, "bronzo")?
2. Quanto e in quanto tempo scurisce il blu di Prussia dopo il lavaggio? Bastano 24 h? I bagni ossidanti o acidi cambiano la curva o accelerano soltanto?
3. Il modello `d(t) = d∞(1 − e^{−t/τ})` è adatto come aiuto visivo? Esiste un modello semplice migliore?
4. Quale `δ` usare per dichiarare raggiunto il massimo?
5. Quali avvisi pratici dare: umidità, riscaldamento della lampada, bordi delle strisce, giudizio da bagnato o da asciutto?

## Fatti verificati (con fonti)

**Criterio del tempo base**
- Ware definisce la Standard Printing Exposure (SPE) come l'esposizione in cui la pellicola trasparente dà una densità "quasi" massima (Dmax) e lascia ancora qualche separazione nelle ombre più profonde (0-10%). Ricava la SPE da un'unica stampa sovraesposta di una scala a 100 gradini: `SPE = E·P/100`, con P la trasmittanza del primo gradino appena distinguibile dal precedente (gradini di ~0,05 D). Sulla definizione scrive: "the SPE is not sharply-defined". La prova si giudica "when it is dry" ([Cyanomicon, pp. 141-143](https://unblinkingeye.com/Cyanomicon.pdf)).
- L'articolo di CyanoLUT usa strisce a passi di 30 s sotto un foglio di pellicola vergine. Sceglie il primo tempo il cui blu "can no longer be distinguished" dalla striscia successiva e giudica le strisce "once dry, by eye and in daylight" ([alternativephotography.com](https://www.alternativephotography.com/calibrating-negatives-cyanotype/)).
- Didattica generale: il tempo giusto è "the minimum amount of time to get the maximum black" attraverso il supporto ([CreativeLive](https://site.creativelive.com/class/introduction-to-alternative-processing-in-photography-daniel-gregory/lessons/setting-the-maximum-black-time)).
- PDN dichiara che la sua calibrazione determina "the Standard Printing Time" ([PDN, About](https://precisiondigitalnegatives.com/pages/about-precision-digital-negatives)). Il criterio esatto non è pubblicato in fonti aperte: vedi le ipotesi.
- **Solarizzazione.** Con esposizioni lunghe il blu di Prussia si riduce a bianco di Prussia e le zone più esposte schiariscono. Dopo l'esposizione il bianco di Prussia si riossida a blu, lentamente all'aria oppure subito con un ossidante. Per Ware la solarizzazione alla fine dà una Dmax **più alta**, perché riduce l'auto-mascheratura ([Cyanomicon, p. 58](https://unblinkingeye.com/Cyanomicon.pdf); [Ware, AIC 2003](https://resources.culturalheritage.org/pmgtopics/2003-volume-ten/10_02_Ware.html)). Nella ricetta classica l'esposizione giusta è quella in cui l'immagine appare "blocked up" con le ombre invertite. Poi il lavaggio porta via buona parte del blu nelle alte luci ([Ware, Traditional Cyanotype](https://mikeware.co.uk/mikeware/Traditional_Cyanotype.html)). Il libretto del kit Jacquard indica di esporre finché le zone esposte "turn bronze" ([Jacquard, istruzioni](https://jacquardproducts.com/s/Cyanotype-Kit-INSTRUCTION-BOOKLET.pdf)): qui il "bronzo" è un segnale visivo durante l'esposizione, non un difetto della stampa finita.
- Ne segue che la `d(t)` **prima** del trattamento è non monotona. Nessuna delle fonti consultate riporta una densità finale, asciutta e riossidata, che cali con l'esposizione.

**Scurimento dopo il lavaggio**
- Ricetta classica: le ombre invertite "slowly regain their densities" durante l'asciugatura, in "several hours". Un bagno di H₂O₂ allo 0,3% per ~30 s mostra subito la densità piena e "does not make any difference to the final densities" ([Ware, Traditional](https://mikeware.co.uk/mikeware/Traditional_Cyanotype.html); [Cyanomicon, pp. 155 e 241](https://unblinkingeye.com/Cyanomicon.pdf)). Per la New Cyanotype il recupero è completo in "about 24 hours" all'aria ([Cyanomicon, pp. 166-167](https://unblinkingeye.com/Cyanomicon.pdf)).
- Jacquard: "Over 24 - 48 hours the shade of blue will continue to deepen"; il perossido fa raggiungere subito il tono finale ([libretto](https://jacquardproducts.com/s/Cyanotype-Kit-INSTRUCTION-BOOKLET.pdf)).
- Dato quantitativo analogo, con la stessa chimica (riossidazione all'aria del bianco di Prussia, misurata su sbiadimento da luce): il recupero è "greater than 95% within one day, and 99% within five days". Un ambiente essiccato "may somewhat inhibit their rate of regain" ([Cyanomicon, pp. 191, 194](https://unblinkingeye.com/Cyanomicon.pdf)).
- La luce intensa dopo il trattamento fa perdere 0,1-0,2 D, recuperabili al buio (2 klux·h, [Cyanomicon, p. 185](https://unblinkingeye.com/Cyanomicon.pdf)).
- L'acido nel primo bagno (citrico o cloridrico diluito) "may improve the image" ([Ware, Traditional](https://mikeware.co.uk/mikeware/Traditional_Cyanotype.html)). Agisce sul trattamento, quindi sulla curva, non solo sulla velocità.
- Sui forum si conferma che il perossido accelera e non scurisce oltre il tono finale (aneddotico: [Photrio](https://www.photrio.com/forum/threads/making-a-cyanotype-darker.13791); [guida al viraggio](https://cdn.shopify.com/s/files/1/0188/6660/2048/files/Toning-Cyanotype-Prints.pdf)).

**Fotochimica**
- Ware scrive che parte della luce "may be absorbed by the self-masking effect of the Prussian blue product as it is formed" ([Cyanomicon, p. 232](https://unblinkingeye.com/Cyanomicon.pdf)). In fotochimica si chiama effetto filtro interno ([IUPAC Gold Book](https://old.goldbook.iupac.org/html/I/I03047.html)).
- Il citrato ferrico in soluzione ha una resa quantica fino a ~0,45, molto dipendente da pH e rapporto legante/metallo ([NCSU, letture sulla chimica della cianotipia](https://multires.eos.ncsu.edu/www-rtnn-ncsu-edu/wp-content/uploads/sites/12/2017/01/Additional-Reading-Cyanotype-Chemistry.pdf)). Non ho trovato costanti cinetiche misurate su strato di cianotipia.
- Le curve D/logH della cianotipia hanno andamento a spalla. Le Dmax in riflessione (rosso) della ricetta di Herschel arrivano a ~1,2-1,36 ([Cyanomicon, pp. 185-188 e tab. 5](https://unblinkingeye.com/Cyanomicon.pdf); [AIC 2003](https://resources.culturalheritage.org/pmgtopics/2003-volume-ten/10_02_Ware.html)).

**Soglie e rumore**
- Ware misura la densità nel canale rosso con incertezza ±0,01 D e nota che la JND "is approximately constant over a wide range of densities" ([Cyanomicon, p. 185](https://unblinkingeye.com/Cyanomicon.pdf)).
- La JND tipica citata per ΔE*ab (CIE76) è ~2,3, valore contestato. Vicino ai grigi sono riportate soglie di 0,25-1 ([colour-science, JND_CIE1976](https://colour.readthedocs.io/en/latest/generated/colour.difference.JND_CIE1976.html); [Wikipedia, Color difference](https://en.wikipedia.org/wiki/Color_difference); [colorsync-users](https://lists.apple.com/archives/colorsync-users/2009/Jul/msg00163.html)).

**Umidità e lampada**
- Ware: "The prevailing relative humidity has very little effect on the results of printing in cyanotype" ([Cyanomicon, p. 135](https://unblinkingeye.com/Cyanomicon.pdf)). Inoltre la secchezza della carta "does not appear to influence image colour or contrast". La carta asciugata con il calore va lasciata riposare 0,5-1 h, altrimenti perde un po' di densità, e un'asciugatura troppo rapida può aumentare le perdite nel lavaggio (pp. 135, 163).
- Jacquard consiglia di far asciugare la carta trattata 24 h al buio ([libretto](https://jacquardproducts.com/s/Cyanotype-Kit-INSTRUCTION-BOOKLET.pdf)).
- **La premessa "umidità = effetto forte" non è confermata dalla fonte più autorevole.** Esistono solo testimonianze contrarie sui forum: tempi diversi al 30-50% di umidità relativa, Dmax migliore con carta pre-umidificata, macchie ([Photrio](https://www.photrio.com/forum/threads/traditional-cyanotype-effect-of-humidity-i-think-on-sensitivity.180253/), [Photrio](https://www.photrio.com/forum/threads/relative-humidity-and-new-cyanotype.218820/page-2); pagine non leggibili direttamente, citate dagli estratti di ricerca).
- L'emissione dei LED cala al salire della temperatura di giunzione ([Compound Semiconductor](https://compoundsemiconductor.net/article/102514/Evaluating_the_capability_of_UV_LEDs), riferito ai LED UVC).

## Ipotesi non verificate

- Il criterio PDN dovrebbe essere simile al "minimo tempo per il massimo nero", forse con un margine. Non è verificato: serve l'eBook PDN o il libro di riferimento sulla cianotipia, che l'utente non ha.
- **Il valore di `δ` dipende dalla codifica di `m`** (calcolo mio, con il rosso della carta a riflettanza 0,85). Nello spazio `red` codificato in gamma (≈ sRGB, MATH §3.3), vicino alla Dmax (D 1,0-1,4 sopra la carta):
  - 1 unità di "L* del rosso" corrisponde a Δd ≈ 0,010;
  - `δ = 0,02` corrisponde a ~2 L* ≈ 0,05-0,075 D, in linea con il gradino "appena distinguibile" di Ware (~0,05 D).
  - In riflettanza **lineare** lo stesso `δ` varrebbe 0,09-0,22 D: troppo largo.
- Il rumore che conta in una foto del telefono è sistematico, non di pixel: gradiente di luce nell'inquadratura, vignettatura, tone mapping/HDR locale, riflessi sulla trama dell'acquerello. La dispersione interna di una striscia non lo vede. Se l'ordine dei tempi coincide con la posizione nella foto, un gradiente sposta `t_base`.
- Cinetica con auto-mascheratura (derivazione mia, non pubblicata): se il prodotto scherma lo strato sottostante, `dN/dt ∝ 10^{−εN}·(1 − N/N₀)`. All'inizio la crescita è logaritmica, poi si satura per esaurimento del sensibilizzante. Ne viene una coda più lunga di un'esponenziale semplice, quindi l'esponenziale tende a stimare un `τ` troppo corto e un `d∞` troppo basso.
- Un "bronzo" speculare sulle ombre dense, fotografato con luce radente, potrebbe abbassare la lettura del rosso e simulare un calo della curva. Non ne ho trovato riscontro scritto.
- LED a 365 nm: in luce visibile il calo con la temperatura è dell'ordine del 5-15% tra freddo e regime. Non ho trovato dati per i 365 nm: dipende dal modello e dal dissipatore.

## Decisione e motivazione

1. **Criterio**: si tiene `t_base = min{t_k : d_max − d_k ≤ δ}`. Coincide con CyanoLUT e con il "minimum time, maximum black"; Ware si ferma un po' prima ("nearly" Dmax). Il report lo dice esplicitamente: il tempo base non è definito in modo netto.
2. **`δ = max(0,02, 3·σ_d)` nello spazio `red` codificato** (default). Equivale a ~0,05-0,07 D e ~2 L* del rosso vicino alla Dmax. Negli spazi lineari (`density`) il criterio diventa `D_max − D_k ≤ 0,05`; il report converte e mostra il valore in D.
3. **`σ_d`**: dispersione robusta (MAD) delle **medie di blocchi**. Ogni striscia si divide in 4-6 blocchi e si escludono 3 mm per bordo; la stima si aggrega su tutte le strisce. Non si usa la dispersione dei pixel, gonfiata dalla trama della carta.
4. **Riferimento carta locale**: si raccomanda una banda di carta coperta per tutto il tempo, perpendicolare alle strisce. `m_paper` diventa locale per ogni striscia, così si compensa il gradiente della foto. Se manca, si usa il riferimento unico con avviso.
5. **Controlli sulla forma della curva**:
   - se `d_K − d_{K−1} > δ`, avviso "massimo non raggiunto, estendi la serie";
   - se dopo `t_base` la curva cala più di `δ`, avviso "curva non monotona: ossidazione incompleta, riflessi o gradiente";
   - `t_base` si calcola comunque su `d_max`.
6. **Fit esponenziale**: resta come aiuto visivo, con la scritta "indicativo, non usato per t_base". Non se ne riportano `τ` né `t_95`.
7. **Attesa prima della foto**: senza perossido, ≥ 24 h al buio o in luce d'interni; meglio 48 h per la ricetta classica. Con il bagno di H₂O₂, basta che la carta sia asciutta. Il file delle misure registra `ore_dal_lavaggio` e `perossido: sì/no`. Sotto 24 h, senza perossido, il tool dà un avviso.
8. **Testi degli avvisi** (italiano, nel report):
   - a) "Giudica e fotografa le strisce **asciutte**: da bagnate sembrano più chiare."
   - b) "Senza perossido aspetta almeno 24 h: il blu continua a scurirsi per ossidazione. Il perossido accelera, non cambia il tono finale."
   - c) "Usa per le strisce lo **stesso trattamento** delle stampe (acqua, acido, perossido): l'acido cambia la curva."
   - d) "Accendi la lampada LED 5-10 minuti prima della prova e delle stampe; distanza fissa."
   - e) "Asciugatura della carta sempre uguale (tempo, metodo, riposo dopo l'asciugatura a caldo). Secondo Ware l'umidità ambiente conta poco nella cianotipia, ma tieni costante il protocollo."
   - f) "Sulla prova metti la stessa pellicola trasparente, senza inchiostro, delle stampe."
   - g) "Foto: luce diffusa e uniforme, niente sole diretto né luce radente, HDR spento, esposizione bloccata, tutte le strisce e la carta nello stesso scatto."
   - h) "Non lasciare le strisce al sole prima della foto: il blu sbiadisce, poi recupera al buio."
   - i) "Strisce larghe almeno 15-20 mm; il tool ignora 3 mm su ogni bordo (penombra del cartoncino)."

## Impatto su codice, test, MATH.md

- **MATH §4**:
  - dichiarare lo spazio di `δ` (rosso codificato) e l'equivalenza ~0,05-0,07 D / ~2 L*;
  - `σ_d` = MAD delle medie dei blocchi;
  - `m_paper` locale se presente;
  - aggiungere i due controlli di forma (massimo non raggiunto, non monotonia > `δ`);
  - aggiungere la nota "fit solo indicativo; con l'auto-mascheratura la coda è più lunga dell'esponenziale".
- **Codice**: `basetime` prende `hours_since_wash` e `peroxide` (manifest); ROI a blocchi con margine di 3 mm; criterio in D per lo spazio `density`.
- **Simulatore** (`printlab.sim`, prova a strisce):
  - densità finale `D(t) = D∞·(1 − e^{−t/τ})` sopra la carta, con `D∞ = 1,2` (rosso, ricetta classica, ordine di grandezza da Ware) e `τ = 3 min` (sintetico: massimo pratico a ~9-10 min);
  - variante con coda lunga: `D(t) = D∞·log10(1 + k·t)/log10(1 + k·t_sat)`, saturata, per verificare che il criterio non dipenda dal modello;
  - **non monotonia solo da ossidazione incompleta**: `D_mis = D(t) − s·max(0, t − t_s)·(1 − ρ)`, con `ρ(24 h) = 0,95` e `ρ(5 g) = 0,99` (analogo ai dati di recupero di Ware) e `ρ(0) ≈ 0,5` (ipotesi). Senza perossido e con foto a 1 h compare il calo e quindi l'avviso; a 24 h no;
  - rumore: coating per blocco (σ ≈ 0,01 in `d`), gradiente lineare dell'inquadratura (0-5%), trama per pixel;
  - lettura codificata in sRGB.
- **Test**:
  - (i) scenari che provocano e che non provocano ciascun avviso: massimo non raggiunto, non monotonia, attesa < 24 h, gradiente senza `m_paper` locale;
  - (ii) `t_base` stabile tra il modello esponenziale e quello logaritmico;
  - (iii) conversione `δ` ↔ D;
  - (iv) `σ_d` a blocchi insensibile alla trama per pixel.

## Da chiedere all'utente / al laboratorio

1. La prova a strisce scopre le strisce progressivamente (la striscia più corta riceve gli ultimi minuti) o le copre (riceve i primi)? Conta per la deriva della lampada nei primi minuti.
2. Usi il perossido o un primo bagno acido? Lo userai sempre?
3. Puoi lasciare una banda di carta coperta per tutto il tempo lungo la serie di strisce?
4. Modello della lampada LED: dati sul raffreddamento o sulla potenza? Distanza effettiva?
5. Come asciughi la carta trattata (tempo, calore) e con quale umidità ambiente, indicativamente?
6. Hai accesso all'eBook PDN o al libro di riferimento sulla cianotipia, per verificare il criterio SPT?
7. Strisce da 2 min fino a 12: se il massimo arriva all'ultima, si può estendere la serie (ad esempio 16-20 min) o usare tempi in progressione geometrica (2, 3, 4, 6, 8, 11, 16 min)?
