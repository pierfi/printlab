# Flusso con il laboratorio (Fase 1)

> Dal documento Notion *06 · Fase 1 - Calibrazione della catena con il laboratorio*. I numeri dei passi corrispondono alle cartelle dell'esperimento (`experiments/CAL-01/02_sheet_v0/` …).

Per provare tutto il flusso prima di andare dal laboratorio: il [tutorial](tutorial.md) sul laboratorio virtuale.

| Passo | Chi | Cosa | Comando | Milestone |
|---|---|---|---|---|
| 1 | Utente | Fissa la catena: carta, chimica, stesura, lampada 365 nm e distanza, lavaggio, asciugatura | `printlab init CAL-01 --process cyanotype` | M1 |
| 2a | Tool | Genera il foglio di calibrazione A4: marker, scala 21 gradini, pellicola vuota, foto di prova non corretta, etichetta, R di controllo | `printlab sheet CAL-01` | M2 |
| 2b | Laboratorio | Stampa su pellicola: 100 %, senza gestione colore, **senza specchiare** | `printlab labcard CAL-01 --kind print` | M2 |
| 3 | Utente | Trova il tempo base con il test a strisce (giudizio visivo dopo 24 h) | `printlab basetime …` (opzionale) | M6 |
| 4 | Utente | Espone la scala al tempo base, con il riquadro `REF_PAPER` coperto da un cartoncino | - | - |
| 5 | Laboratorio | Scansione di misura: RGB 16 bit, 600 dpi, nessuna correzione automatica, margini inclusi | `printlab labcard CAL-01 --kind scan` | M2 |
| 6 | Tool | Misura i gradini, calcola la curva, diagnostica | `printlab measure` + `printlab fit` | M3, M4 |
| 7a | Tool | Genera scala corretta e foto di prova corretta | `printlab sheet CAL-01 --profile cal-01-v0` | M5 |
| 7b | Laboratorio | Stampa con le stesse impostazioni | `labcard --kind print` | M2 |
| 8 | Utente | Espone la verifica | - | - |
| 9a | Laboratorio | Scansione di verifica, e nella stessa sessione di nuovo la stampa v0 | `labcard --kind scan --sheet v1`, poi `printlab measure CAL-01 scan.tif --sheet v1` | M2, M6 |
| 9b | Tool + utente | Confronta, accetta o raffina; l'utente giudica la foto corretta | `printlab verify` / `refine` / `promote` | M6 |

Ogni passo del tool si può fare anche dall'interfaccia (`printlab ui`, da M8): la pagina **Esperimenti** tiene il diario (catena, stato dei passi, note), **Foglio** copre i passi 2a, 2b, 5 e 7a, **Misura** e **Curva** i passi 6 e 9. I file prodotti sono gli stessi della CLI. Restano solo da riga di comando il tempo base (passo 3) e `check-paper`.

## Passo 2a in pratica: il formato del foglio

Il foglio v0 prende formato e risoluzione dalla catena (`file_format`: 360 ppi, 16 bit, grigio per default). Con `--ppi`, `--bits` o `--mode` se ne sceglie un altro, e la catena lo registra: il foglio v0 è il file che il laboratorio stampa, quindi profili e negativi dichiarano la risoluzione a cui la calibrazione è stata misurata. I fogli corretti (v1, v2...) ripetono il formato del v0 e non cambiano la catena.

## Passo 3 in pratica: il tempo base

Il tempo base si sceglie **guardando** le strisce asciutte. Il comando è un aiuto opzionale: legge una foto del telefono (o una scansione) della prova e propone il primo tempo che arriva entro δ dal blu massimo. Teoria: [capitolo 11](teoria/11-tempo-base.md).

```bash
uv run printlab basetime CAL-01 strisce.jpg --times 2,4,6,8,10,12 --paper first --direction horizontal \
    --paper-edge start --hours-since-wash 48 --no-peroxide
```

- `--times`: i tempi delle strisce esposte **nell'ordine in cui compaiono nella foto**, senza la carta; in minuti (`--unit s` per i secondi). Con i decimali si separa con il punto e virgola: `--times "0,5;1;1,5"` (oppure `0.5,1,1.5`). `--paper first|last`: la striscia mai esposta è la prima o l'ultima. `--direction horizontal`: strisce affiancate da sinistra a destra; `vertical`: dall'alto in basso.
- `--crop x,y,l,a`: la zona delle strisce in pixel della foto, se la foto non è già ritagliata. Dentro il ritaglio ci sono solo le strisce, carta compresa.
- `--paper-edge start|end`: una fascia in testa (o in fondo) a tutte le strisce, coperta per tutto il tempo. Dà un bianco carta per ogni striscia: compensa la luce non uniforme e permette al tool di accorgersene. Consigliata.
- `--hours-since-wash` e `--peroxide/--no-peroxide`: senza perossido e prima di 24 h il blu non è ancora tornato, e il tool lo segnala.
- La foto viene **copiata** in `03_basetime/` e non viene mai modificata. In quella cartella escono `basetime.json`, `basetime_preview.png` e `basetime_report.html`.
- **L'anteprima va guardata**: ogni riquadro deve stare dentro la sua striscia. Se no, ritagliare meglio o controllare numero dei tempi e direzione.

![Anteprima di una prova simulata](img/basetime-photo.png)

**Come fare la foto.** Strisce asciutte, dopo 24 h (o dopo il bagno di perossido). Luce diffusa e uniforme: ombra o cielo coperto, niente sole diretto, niente flash. Telefono parallelo al foglio, senza ombre del telefono. Le strisce riempiono l'inquadratura ma restano lontane dai bordi. Tenere premuto sulla striscia carta per bloccare esposizione e messa a fuoco (Blocco AE/AF). HDR spento, se il telefono lo permette. Inclinare appena la luce per evitare riflessi sulla carta ruvida. JPEG ("Più compatibile") o RAW sviluppato in TIFF 16 bit con impostazioni neutre; HEIF e DNG non si leggono.

**Come leggere il risultato.**

![La curva d(t) del report](img/basetime-curve.svg)

- Il report mostra il blu relativo `d` di ogni striscia, la fascia entro δ dal massimo e il tempo proposto. La curva tratteggiata è solo un aiuto per l'occhio.
- `δ` ≈ 0,02 nel rosso vale circa 0,05-0,07 D: due strisce più vicine di così non si distinguono a occhio.
- Gli avvisi dicono che cosa fare: "massimo non raggiunto" (allungare i tempi), "già la prima striscia è al massimo" (accorciarli), "curva non monotona" (ossidazione incompleta, riflessi o tone mapping: guardare le strisce dopo 24 h), luce non uniforme, foto bruciata, HDR. Con avvisi sulla foto il terminale ripete le istruzioni di scatto.
- `--save` scrive il tempo nel manifest (`basetime_s`) e segna fatto il passo 3; con un errore nella foto non salva. Se l'esposizione della catena (`exposure_s`) è ancora vuota, o è ancora il tempo base di una lettura precedente, diventa il tempo base, perché la scala si espone a quel tempo (passo 4); se c'è già un valore diverso, resta com'è e il tool lo segnala. Il giudizio visivo dopo 24 h prevale sempre: se non coincide, si scrive a mano il tempo scelto nel manifest, in `basetime_s` e in `exposure_s`.
- È una misura **relativa**: i numeri valgono solo dentro quella foto. Un profilo non si calcola mai da una foto: `measure` la rifiuta (`INPUT_IS_PHOTO`).

## Passo 6 in pratica: la misura

```bash
uv run printlab measure CAL-01 /percorso/scansione.tif
```

- La scansione viene **copiata** in `05_scan_v0/` e non viene mai modificata; il manifest ne registra l'hash.
- Il bianco della carta si misura nel riquadro `REF_PAPER`, che durante l'esposizione (passo 4) va coperto con un cartoncino appoggiato sul vetro. Se il cartoncino manca, il riquadro esce blu e la misura lo segnala. Se invece la carta è più grande della pellicola e si è coperto un margine fuori dalla pellicola, lo si può indicare con `--paper x,y,l,h`: un rettangolo in mm nel riferimento del foglio, con l'origine nell'angolo in alto a sinistra della stampa, x verso destra e y verso il basso, valori negativi fuori dalla pellicola.
- In `06_profile_v0/` escono `measurements.json`, con le letture grezze di ogni zona e le scale A e B separate, e `overlay.png`. **L'overlay va guardato**: il contorno magenta deve coincidere con i bordi della stampa, i rettangoli verdi stare dentro i gradini, quello azzurro sul bianco carta (`REF_PAPER`). Quelli arancioni sono zone con polvere o graffi, quelli rossi zone saturate.
- Se i marker non si leggono: `--corners "x1,y1;x2,y2;x3,y3;x4,y4"`, cioè i centri dei 4 quadrati neri in pixel della scansione, in alto a sinistra, alto a destra, basso a destra, basso a sinistra, con l'etichetta in alto. Se la stampa è specchiata (la R si legge al contrario), aggiungere `--flipped`.
- Se il laboratorio digitalizza le stampe con una fotocamera da riproduzione invece che con uno scanner, il TIFF porta l'EXIF della fotocamera e `measure` lo rifiuta come foto (`INPUT_IS_PHOTO`). Con `--camera-scan` lo accetta e lo annota negli avvisi della misura (vale anche per `verify --rescan-v0` e `check-paper`). Un JPEG resta sempre rifiutato.

## Passo 6 in pratica: la curva

```bash
uv run printlab fit CAL-01
```

- Legge `06_profile_v0/measurements.json` e scrive nella stessa cartella `profile.json` (profilo in **bozza**) e `report.html`, un file unico che si apre con qualsiasi browser, anche offline.
- Il report mostra la risposta della catena con le due scale A e B, la curva di correzione, l'errore oggi e quello previsto con la curva, tre strisce simulate (obiettivo, oggi, con la curva), la tabella dei gradini e la catena. Le **diagnosi** dicono che cosa non va e che cosa cambiare: sovraesposizione, pellicola che non blocca, lampada disuniforme, pellicola capovolta, cartoncino dimenticato, scansione corretta in automatico. La teoria è nel [capitolo 8](teoria/08-diagnosi.md).
- Obiettivo diverso dal lineare: `--target gamma --gamma 0.8` (mezzitoni più chiari) oppure `--target range --y-lo 0.05 --y-hi 0.95`. Il profilo registra sempre l'obiettivo scelto.
- Per rifare la curva dopo una nuova misura: `--force`.
- Se una diagnosi chiede di rifare la scala (plateau largo, lampada, pellicola capovolta), conviene farlo **prima** di stampare il foglio corretto: la curva vale solo per la catena che l'ha prodotta.

## Passo 7a in pratica: il foglio corretto

```bash
uv run printlab sheet CAL-01 --profile cal-01-v0
```

- `--profile` accetta l'id del profilo (lo si cerca prima in questo esperimento, poi negli altri) oppure il percorso di un `profile.json`.
- Il foglio v1 esce in `07_sheet_v1/` con lo stesso formato del v0 (pagina, ppi, bit, gradini), senza ripetere le opzioni: le due stampe differiscono solo per la curva. La curva va sulle scale A e B, sulla striscia di uniformità e sulla foto di prova; marker, riferimenti e scritte restano puri. Il layout registra per ogni gradino il valore di progetto `p` e quello scritto `p_written = c(p)`.
- La foto di prova è la stessa del v0: al passo 2a il tool ne ha salvato una copia in `02_sheet_v0/photo/` (la foto originale non viene mai toccata). Con `--photo` se ne usa un'altra.
- Accanto al foglio c'è la scheda di stampa (passo 7b): stesse impostazioni del v0.

## Dalla foto al negativo

```bash
uv run printlab negative foto.tif --profile cal-01-v1 --size-cm 13 18
```

- Formati: TIFF, PNG, JPEG, a 8 o 16 bit. I RAW vanno sviluppati ed esportati in TIFF 16 bit con il profilo colore incorporato. Foto enormi o danneggiate vengono rifiutate con un messaggio (`--max-pixels` per alzare il limite).
- `--size-cm L A` è la dimensione dell'immagine stampata: la foto intera ci entra; con `--crop` riempie il riquadro e viene tagliata al centro.
- `--weights r,g,b` cambia il mixer monocromatico (default: luminanza; `1,0,0` è un filtro rosso). Teoria: [capitolo 9](teoria/09-negativi.md).
- Esce `<foto>_<profilo>_<L>x<A>mm_<ppi>ppi_MIRRORED.tif`, già invertito e specchiato, con margini, striscia di controllo di 11 gradini ed etichetta, più un `.negative.json` con hash, profilo e geometria. Cartella: `~/printlab-data/negatives/` (o `--out`, o `$PRINTLAB_NEGATIVES`).
- Senza profilo serve `--no-curve`, e il negativo è etichettato "nessuna curva". Un profilo in bozza viene segnalato: non è ancora verificato da una stampa.

## La curva in altri programmi

```bash
uv run printlab export cal-01-v1
```

- Scrive in `~/printlab-data/exports/cal-01-v1/` (o `--out`, o `$PRINTLAB_EXPORTS`): `.acv` per Photoshop, preset di Curve per GIMP 3 e GIMP 2.10, `.cube` 1D e 3D, la curva e le letture in CSV, un `LEGGIMI.txt` con le istruzioni e un manifest `.export.json` con hash, catena ed errori. `--format acv` (ripetibile) per un solo formato.
- La curva va applicata **al positivo, prima di invertire**: curva, inversione, specchio. Vale solo per la catena scritta in `LEGGIMI.txt` e solo con la foto convertita in grigio come la converte Print Lab (luminanza, curva sRGB).
- Per ogni file il tool dice quanto si allontana dalla curva e quanto cambia il tono stampato; avvisa sopra un livello su 255. Il `.cube` 1D e il preset GIMP sono quasi esatti; l'`.acv` (14 punti al massimo) e il `.cube` 3D (65 nodi) perdono qualcosa con le curve difficili. Il modo esatto resta `printlab negative`.
- Teoria: [capitolo 13](teoria/13-esportare-la-curva.md).

## Anteprima e confronti

```bash
uv run printlab proof foto.tif --profile cal-01-v1
uv run printlab compare CAL-01:v0 CAL-01:v1
```

- `proof` mostra la foto stampata senza e con la curva, nei colori misurati sulla stampa di calibrazione dell'esperimento (l'ultimo foglio misurato, o `--sheet`). Serve la scansione **RGB**: con il solo canale rosso l'anteprima viene rifiutata. È un'anteprima simulata, non colorimetrica: toni e contrasto, non il colore esatto. Esce in `~/printlab-data/anteprime/` (o `--out`, o `$PRINTLAB_PROOFS`), con un `.json` che contiene la tabella colore e i limiti.
- `compare` mette da 2 a 6 misure negli stessi grafici (toni normalizzati, errori, valori grezzi) e scrive `confronto.html` (o `--out`). Accetta `CAL-01` (l'ultimo foglio misurato), `CAL-01:v1` o il percorso di un `measurements.json`. Non cambia niente negli esperimenti.

## Passo 9 in pratica: verifica e profilo

```bash
uv run printlab measure CAL-01 /percorso/scansione_v1.tif --sheet v1
uv run printlab verify CAL-01 --rescan-v0 /percorso/scansione_v0_di_nuovo.tif
```

- `measure --sheet v1` copia la scansione in `09_scan_v1/` e scrive le misure in `09_measure_v1/`. Ogni foglio ha i suoi marker: se si misura la scansione sbagliata, il tool lo dice ("nella scansione ci sono i marker del foglio v0") e non copia niente. Senza `--space` usa lo stesso spazio di misura della stampa v0: `verify` e `refine` rifiutano misure in uno spazio diverso da quello del profilo.
- `verify` confronta la stampa corretta con la prima e scrive in `09_verify_v1/` `verify.json` e `verify.html`. Con `--rescan-v0` misura anche la riscansione della stampa v0 fatta nella stessa sessione (in `09_verify_v1/before/`): è il confronto alla pari che chiede la pagina Notion 06. Senza, usa le misure del passo 6 e il report avverte che il confronto non è alla pari.
- Gli esiti possibili sono tre:
  - `accepted`: la scala corretta segue l'obiettivo e gli estremi non sono cambiati. Si guarda la foto di prova corretta: se luci e ombre hanno dettaglio dove quella non corretta lo perdeva, `uv run printlab promote cal-01-v0 --photo-ok`;
  - `refine`: la catena è stabile ma la scala è ancora lontana. `uv run printlab refine CAL-01` scrive il profilo `cal-01-v1` in `09_profile_v1/` (correzione composta, MATH §8), poi `printlab sheet CAL-01 --profile cal-01-v1` prepara il foglio v2 e si ripete dal passo 7b;
  - `recheck-exposure`: il bianco carta o il blu pieno sono diversi dalla prima stampa, o c'è un plateau agli estremi. Prima si rifà il tempo base e si controllano lampada, distanza, carta e chimica; la curva non si tocca.
- `promote` porta un profilo a `accepted` solo con una verifica superata della sua curva, `--photo-ok` e la catena del diario completa: se manca qualcosa, lo elenca. Con `--to candidate` ci si ferma a metà (verifica superata, foto non ancora giudicata); `--to retired` ritira un profilo.
- `refine` si rifiuta quando l'errore è già dentro il rumore della misura: un'altra correzione aggiungerebbe solo rumore.
- Teoria e figure: [capitolo 10](teoria/10-verifica-e-raffinamento.md).

![Il ciclo di verifica sul laboratorio virtuale: v0 senza curva, v1 da raffinare, v2 accettata.](img/doc-verify.png)

## E se cambio carta?

```bash
uv run printlab check-paper CAL-01 /percorso/scansione_carta_nuova.tif --paper "Fabriano Artistico 300 g" --exposure-s 720
```

- Si usa la pellicola corretta che si ha già (foglio v1 o successivo, `--sheet`), dopo aver rifatto il tempo base con la carta nuova.
- Scansione, misure, `papercheck.json` e `papercheck.html` vanno in `10_paper_<nome-carta>/`.
- `--exposure-s` è il tempo base trovato con la carta nuova: entra nella catena del profilo derivato.
- `keep`: la curva regge. Il tool scrive in quella cartella un profilo derivato in bozza (`cal-01-v0-<nome-carta>`), con la stessa curva e la carta nuova nella catena. La prova vale come verifica: dopo aver guardato la foto di prova sulla carta nuova, `printlab promote cal-01-v0-<nome-carta> --photo-ok`.
- Se si rifà la prova (`--force`) e l'esito diventa `new-calibration`, il profilo derivato viene rimosso.
- `new-calibration`: la carta ha una risposta di forma diversa. Si apre un nuovo esperimento con la carta nuova e si riparte dal passo 1.

## Visite al laboratorio

- **Visita 1** (dopo M2): consegna del foglio v0 e della scheda di stampa; domande di R8 (stampante, pellicola, ppi, 16 bit, preset).
- **Visita 2**: scansione della scala esposta (passo 5); domande di R4 (scanner, software, correzioni). La scansione va chiesta in RGB a 16 bit, con il profilo colore incorporato: il canale rosso basta alla misura, ma l'anteprima (`proof`) ha bisogno del colore.
- **Visita 3** (dopo M5): stampa del foglio corretto (passo 7b).
- **Visita 4** (dopo M6): scansione della stampa corretta e, nella stessa sessione e con le stesse impostazioni, di nuovo della stampa v0 (passo 9a). Una scansione per stampa.

Ogni ciclo dura giorni (24 h di asciugatura): tutto ciò che si può verificare si verifica prima sul laboratorio virtuale (`printlab.sim`).
