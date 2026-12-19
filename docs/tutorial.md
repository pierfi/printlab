# Tutorial · dalla prima visita al profilo v1

Questo tutorial fa una calibrazione completa sul **laboratorio virtuale**: dal foglio v0 al profilo `cal-01-v1` accettato, poi un negativo pronto per il laboratorio. Ci vogliono pochi minuti e non serve niente di reale: lo script [`examples/laboratorio_virtuale.py`](../examples/laboratorio_virtuale.py) fa la parte del laboratorio (stampa su pellicola, scansione) e la tua in camera oscura (prova a strisce, esposizione).

> Tutto è sintetico. Le curve che escono sono esempi, **non** una calibrazione: valgono per una catena simulata che non esiste. La teoria dei passi è in [`docs/teoria/`](teoria/README.md), i comandi uno per uno in [`lab-workflow.md`](lab-workflow.md).

I blocchi `bash` di questa pagina sono eseguiti, nell'ordine, da un test (`tests/e2e/test_tutorial.py`): se il tool cambia e il tutorial non funziona più, il test fallisce.

## Prima di iniziare

I comandi si danno dalla cartella del repository (`~/repos/printlab`), in WSL. Il tutorial lavora in una cartella dei dati a parte, così non si mescola con i tuoi esperimenti veri in `~/printlab-data`:

```bash
unset PRINTLAB_EXPERIMENTS PRINTLAB_NEGATIVES PRINTLAB_EXPORTS PRINTLAB_PROOFS
export PRINTLAB_DATA=~/printlab-tutorial
mkdir -p $PRINTLAB_DATA/lab
```

Le variabili tolte con `unset` spostano una sola cartella dei dati (esperimenti, negativi, esportazioni, anteprime) e prevalgono su `PRINTLAB_DATA`: se una fosse impostata, per esempio nel `.bashrc`, il tutorial scriverebbe tra i dati veri. `unset` ed `export` valgono finché resta aperto il terminale: se lo chiudi a metà, ridalli prima di continuare. Esperimenti, negativi, esportazioni e anteprime finiscono in `~/printlab-tutorial`; in `lab/` mettiamo i file che nella realtà arrivano dal laboratorio o dal telefono.

Il laboratorio virtuale semplifica in due punti:

- le scansioni sono a **200 dpi** invece di 600, perché tutto giri in pochi secondi. Il foglio resta a 360 ppi come quello vero, e la geometria è la stessa;
- la catena è un modello: una curva di risposta (`uv run python examples/laboratorio_virtuale.py catene` le elenca), con rumore di scansione, grana e polvere, senza le incertezze di carta, chimica e lampada veri.

| Visita reale | Chi | Nel tutorial |
|---|---|---|
| prima della visita 1 | tu | esperimento e foglio v0 |
| visita 1 | laboratorio | stampa del foglio v0 su pellicola |
| a casa | tu | prova a strisce e tempo base, catena nel diario, esposizione della scala |
| visita 2 | laboratorio | scansione della scala esposta |
| visita 3 e 4 | laboratorio e tu | foglio corretto: stampa, esposizione, scansione, verifica |

## 1 · Esperimento, catena e foglio (passi 1-2)

```bash
uv run printlab init CAL-01
uv run printlab sheet CAL-01
uv run printlab labcard CAL-01 --kind print
```

- `init` crea `CAL-01/` con il `manifest.json`, il diario dell'esperimento. La **catena** (laboratorio, pellicola, carta, chimica, lampada, tempi) la compiliamo dopo il tempo base, che ne fa parte.
- `sheet` scrive in `02_sheet_v0/` il TIFF per il laboratorio, già invertito e specchiato (`…_MIRRORED.tif`), e il layout con la posizione di ogni zona.
- `labcard` prepara la scheda di stampa da consegnare con il file: 100 %, nessuna gestione colore, **senza specchiare**.

## 2 · Il tempo base e la catena (passi 3 e 1)

Nella realtà esponi una prova a strisce con tempi crescenti, la lasci asciugare 24 ore e la fotografi col telefono. Il laboratorio virtuale scrive la foto e stampa le opzioni che la descrivono:

```bash
uv run python examples/laboratorio_virtuale.py strisce $PRINTLAB_DATA/lab/strisce.jpg
uv run printlab basetime CAL-01 $PRINTLAB_DATA/lab/strisce.jpg --times 2,4,7,10,13,16 --paper first --direction horizontal --paper-edge start --hours-since-wash 48 --no-peroxide --save
uv run python examples/laboratorio_virtuale.py catena CAL-01
```

- Il tool propone **10 minuti**: il primo tempo il cui blu arriva entro δ dal blu massimo. Con `--save` il tempo va nel diario. È un aiuto: il giudizio a occhio sulle strisce asciutte prevale sempre ([capitolo 11](teoria/11-tempo-base.md)).
- In un esperimento vero la catena la scrivi tu nel `manifest.json` o dalla pagina Esperimenti dell'interfaccia, con il tempo base come esposizione. Qui la compila lo script: l'esposizione è il tempo base appena salvato, gli altri campi dicono tutti "simulata".

## 3 · Prima stampa e misura (passi 4-6)

Il laboratorio stampa il foglio v0, tu lo esponi al tempo base con un cartoncino sul riquadro `REF_PAPER`, il laboratorio scansiona la stampa:

```bash
uv run python examples/laboratorio_virtuale.py stampa CAL-01 $PRINTLAB_DATA/lab/scansione_v0.tif
uv run printlab measure CAL-01 $PRINTLAB_DATA/lab/scansione_v0.tif
uv run printlab fit CAL-01
```

- `measure` copia la scansione in `05_scan_v0/` (l'originale non si tocca), trova i quattro marker (errore di riproiezione intorno a 0,1 mm) e legge 21 + 21 gradini e i riferimenti. Prima di tutto si guarda `06_profile_v0/overlay.png`: i rettangoli verdi devono stare dentro i gradini.
- `fit` calcola la curva di correzione, salva il profilo **in bozza** `cal-01-v0` e scrive `report.html`. La catena simulata è una S morbida: errore medio dall'obiettivo circa 0,075, tutti i 20 salti tra gradini distinguibili, nessuna diagnosi. Come leggere il report: [capitolo 8](teoria/08-diagnosi.md).

Per aprire overlay e report nel browser di Windows:

```console
explorer.exe "$(wslpath -w $PRINTLAB_DATA/experiments/CAL-01/06_profile_v0/report.html)"
```

## 4 · Foglio corretto e verifica (passi 7-9)

```bash
uv run printlab sheet CAL-01 --profile cal-01-v0
```

Il foglio v1 (`07_sheet_v1/`) ha la curva applicata a scale e foto di prova; marker e scritte restano puri. Il laboratorio lo stampa con le stesse impostazioni e tu lo esponi.

Qui il laboratorio virtuale simula una cosa che succede davvero: **un altro giorno la catena non è identica**. La catena `deriva` ha gli stessi estremi ma i mezzitoni un po' più scuri (stesura, asciugatura). Alla visita di verifica il laboratorio scansiona la stampa v1 e, nella stessa sessione, di nuovo la stampa v0:

```bash
uv run python examples/laboratorio_virtuale.py stampa CAL-01 $PRINTLAB_DATA/lab/scansione_v1.tif --foglio v1 --catena deriva --seme 2
uv run python examples/laboratorio_virtuale.py stampa CAL-01 $PRINTLAB_DATA/lab/scansione_v0_di_nuovo.tif --seme 3
uv run printlab measure CAL-01 $PRINTLAB_DATA/lab/scansione_v1.tif --sheet v1
uv run printlab verify CAL-01 --rescan-v0 $PRINTLAB_DATA/lab/scansione_v0_di_nuovo.tif
```

`verify` risponde **DA RAFFINARE**: gli estremi sono gli stessi della prima stampa (la catena è stabile), ma l'errore massimo, circa 0,056, supera la soglia di 0,05. La riscansione della v0 nella stessa sessione rende il confronto alla pari. Teoria: [capitolo 10](teoria/10-verifica-e-raffinamento.md).

## 5 · Il raffinamento

```bash
uv run printlab refine CAL-01
uv run printlab sheet CAL-01 --profile cal-01-v1
uv run python examples/laboratorio_virtuale.py stampa CAL-01 $PRINTLAB_DATA/lab/scansione_v2.tif --foglio v2 --catena deriva --seme 4
uv run printlab measure CAL-01 $PRINTLAB_DATA/lab/scansione_v2.tif --sheet v2
uv run printlab verify CAL-01 --sheet v2
```

- `refine` compone la curva di prima con la correzione misurata sulla stampa v1 (`c₁ ∘ c₂`, MATH §8) e scrive il profilo `cal-01-v1` in `09_profile_v1/`.
- Il foglio v2 porta la curva composta. Stampato sulla stessa catena `deriva`, la `verify` dice **VERIFICA SUPERATA**: errore dentro il rumore della misura.

![Il ciclo di verifica sul laboratorio virtuale: v0 senza curva, v1 da raffinare, v2 accettata.](img/doc-verify.png)

*Le stesse catene del tutorial: a sinistra il tono stampato dei 21 gradini, a destra l'errore dall'obiettivo con la soglia (grigio) e il rumore della misura (azzurro).*

## 6 · Il profilo v1

Prima di accettare il profilo si guarda la foto di prova del foglio v2: luci e ombre devono avere dettaglio dove la foto del foglio v0 lo perdeva. Poi:

```bash
uv run printlab promote cal-01-v1 --photo-ok
```

`promote` porta il profilo a **accepted** solo con tre cose: una verifica superata della sua curva, il tuo giudizio sulla foto (`--photo-ok`) e la catena completa nel diario. Se manca qualcosa, lo elenca e non cambia niente.

## 7 · Usare il profilo

```bash
uv run printlab export cal-01-v1
uv run printlab sample-photo $PRINTLAB_DATA/lab/foto-prova.tif
uv run printlab proof $PRINTLAB_DATA/lab/foto-prova.tif --profile cal-01-v1
uv run printlab negative $PRINTLAB_DATA/lab/foto-prova.tif --profile cal-01-v1 --size-cm 13 18
uv run printlab compare CAL-01:v0 CAL-01:v1 CAL-01:v2 --out $PRINTLAB_DATA/confronto.html
```

- `export` scrive la curva per Photoshop (`.acv`), GIMP, le LUT `.cube` e i CSV in `exports/cal-01-v1/`, con un `LEGGIMI.txt`. La curva va applicata al positivo, prima di invertire ([capitolo 13](teoria/13-esportare-la-curva.md)).
- `sample-photo` crea una foto di prova sintetica; `proof` la mostra stampata senza e con la curva, nei colori misurati sulla scansione (un'anteprima, non una prova colore).
- `negative` fa il file per il laboratorio: curva, inversione, specchio, 13 × 18 cm a 360 ppi, striscia di controllo ed etichetta. Esce in `negatives/` con `MIRRORED` nel nome e un `.negative.json` accanto.
- `compare` mette le tre stampe negli stessi grafici: l'errore medio scende da circa 0,075 (v0) a 0,036 (v1) e quasi a zero (v2).

## La stessa cosa dall'interfaccia

Con `PRINTLAB_DATA` ancora impostato, l'interfaccia mostra l'esperimento del tutorial:

```console
uv run printlab ui --open
```

La pagina Esperimenti ha il diario con i passi fatti, Curva i report di fit e verifica, Profili le esportazioni e l'anteprima. Il laboratorio virtuale invece resta da riga di comando.

## Per provare altro

Un esperimento nuovo per ogni prova, con gli stessi comandi della sezione 3:

```console
uv run printlab init CAL-02
uv run printlab sheet CAL-02
uv run python examples/laboratorio_virtuale.py stampa CAL-02 $PRINTLAB_DATA/lab/cal-02_v0.tif --catena plateau-blu
uv run printlab measure CAL-02 $PRINTLAB_DATA/lab/cal-02_v0.tif
uv run printlab fit CAL-02
```

- `--catena plateau-blu`: una stampa sovraesposta. Il report segnala `PLATEAU_BLUE` (sei gradini tutti blu pieno) e consiglia di ridurre l'esposizione e rifare la scala **prima** di stampare il foglio corretto.
- `--catena carta-morbida` sul foglio v2 di `CAL-01`, con `printlab check-paper`: la prova di una carta nuova con la pellicola già corretta.

## Cosa il tutorial non dimostra

- Che la curva funzioni sulla tua catena: la si misura solo con stampe e scansioni vere. Il primo ciclo reale passa per le stesse visite, con giorni di attesa tra l'una e l'altra.
- Che il laboratorio scansioni come il modello: dpi dichiarati, profilo colore, correzioni automatiche, fotocamera o scanner sono da chiedere alla visita 2 (vedi [`lab-workflow.md`](lab-workflow.md)).
- Che i file esportati si aprano bene in Photoshop o GIMP: seguono le specifiche, ma vanno provati nei programmi veri.

## Alla fine

Il tutorial non lascia niente fuori da `~/printlab-tutorial`. Per cancellarlo: `rm -rf ~/printlab-tutorial`, poi chiudi il terminale (o `unset PRINTLAB_DATA`) per tornare ai dati veri.
