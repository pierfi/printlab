# Print Lab - Piano di sviluppo

> Piano per creare da zero il repository `printlab` con Claude Code.
> Documenti collegati: [`MATH.md`](MATH.md) (formule e convenzioni), [`RESEARCH.md`](RESEARCH.md) (ricerche da fare prima di alcune funzionalità), [`../CLAUDE.md`](../CLAUDE.md) (regole di lavoro).
> Riferimenti Notion (non accessibili da Claude Code: qui sotto c'è tutto ciò che serve): *02 · Dal positivo al negativo digitale e calibrazione*, *05 · Print Lab: specifica del tool per Claude Code*, *06 · Fase 1 - Calibrazione della catena con il laboratorio*.

Versione del piano: 1.0 · 12 dicembre 2026 · Autore: l'utente con Claude

---

## 0. Come usare questo pacchetto

1. Crea una cartella vuota in WSL (consigliato: `~/code/printlab`, filesystem Linux, non `/mnt/c`, per prestazioni).
2. Copiaci dentro `CLAUDE.md` e la cartella `docs/` di questo pacchetto.
3. Avvia Claude Code nella cartella e incolla il **prompt di avvio** del §12.
4. Claude Code lavora per milestone (§7). Ogni milestone finisce con test verdi, un commit e un breve resoconto.
5. Le ricerche di `RESEARCH.md` si fanno **prima** della milestone che bloccano; l'esito va in `docs/research/R-xx.md`.

---

## 1. Contesto

### 1.1 Il problema

L'utente stampa in **cianotipia** (poi **platino-palladio**) a contatto, partendo da negativi digitali su pellicola trasparente. Il tono di un pixel attraversa una catena non lineare:

```
pixel del file → inchiostro sulla pellicola → luce UV filtrata → carta sensibilizzata → blu (o nero Pt/Pd) → scansione
```

Senza correzione, una foto ben esposta esce con luci chiuse e ombre impastate. La soluzione classica: stampare una scala nota, misurarla, calcolare la curva inversa e applicarla alle foto. Esistono software che lo fanno (§3), ma nessuno si adatta alla situazione dell'utente.

### 1.2 La situazione concreta (vincoli)

| Vincolo | Conseguenza per il software |
|---|---|
| PC **Windows** con sviluppo in **WSL** (Python) | Tool Python multipiattaforma, CLI + interfaccia web locale (Streamlit) aperta nel browser di Windows. Niente app solo-Mac. |
| **Nessuna stampante** per pellicola: stampa un laboratorio fine art esterno | La correzione si applica **all'immagine** (non al driver). I file devono essere pronti da consegnare: dimensione reale, già specchiati, specifiche chiare per il laboratorio. |
| **Nessuno scanner**: scansiona il laboratorio | La misura deve tollerare scanner non caratterizzati, piccole rotazioni, scale diverse. Il foglio ha marker per l'allineamento automatico. Le istruzioni di scansione sono generate dal tool. |
| Ogni iterazione richiede **visite al laboratorio** e **24 h di asciugatura** | Feedback lentissimo (giorni): il software va testato su un **laboratorio virtuale** simulato (§8.2) e deve estrarre il massimo da ogni stampa (diagnostica ricca, scala doppia, riferimenti). |
| Processi: cianotipia classica ora, Pt/Pd dopo | Profili per processo; canale di misura configurabile (rosso per cianotipia, luminanza per Pt/Pd). |
| L'utente è uno sviluppatore Python esperto, ma non fotochimico | Codice pulito e testato; report e messaggi in **italiano**, spiegano *perché* (es. "plateau → riduci l'esposizione"). |
| Privacy | Tutto offline, nessun upload di foto o metadati. |

### 1.3 Il flusso della Fase 1 (dal documento Notion 06)

| Passo | Chi | Cosa |
|---|---|---|
| 1 | Utente | Fissa la catena (carta, chimica, stesura, lampada 365 nm e distanza, lavaggio, asciugatura) |
| 2a | **Tool** | Genera il **foglio di calibrazione** A4: marker, scala 21 gradini, pellicola vuota, foto di prova non corretta, etichetta, R di controllo |
| 2b | Laboratorio | Stampa su pellicola (100 %, senza gestione colore, senza specchiare) |
| 3 | Utente | Trova il **tempo base** con il test a strisce (giudizio visivo dopo 24 h) |
| 4 | Utente | Espone la scala al tempo base, con margine di carta coperto |
| 5 | Laboratorio | **Scansione di misura**: RGB 16 bit, 600 dpi, nessuna correzione automatica |
| 6 | **Tool** | Misura i gradini, calcola la **curva**, diagnostica |
| 7a | **Tool** | Genera scala corretta e foto di prova corretta |
| 7b | Laboratorio | Stampa con le stesse impostazioni |
| 8 | Utente | Espone la verifica |
| 9a | Laboratorio | Scansione di verifica (insieme alla stampa v0) |
| 9b | **Tool** | Confronta, accetta o raffina, salva il profilo **cianotipia-v1** |

---

## 2. Obiettivi

### 2.1 Obiettivi (v1.0)

- **G1 - Foglio di calibrazione**: generare un file pronto per il laboratorio, in dimensione reale e con geometria misurabile automaticamente (passo 2a).
- **G2 - Misura robusta**: dalla scansione del laboratorio estrarre in automatico i valori di tutti i gradini e dei riferimenti, con controlli di qualità (passi 5-6).
- **G3 - Curva e profilo**: calcolare la curva di correzione monotona, salvarla in un profilo versionato con tutta la catena documentata (passo 6).
- **G4 - Negativi pronti**: trasformare una foto (positivo) in negativo corretto, specchiato, in dimensione reale, con striscia di controllo e etichetta (passo 7a e uso quotidiano).
- **G5 - Verifica e raffinamento**: confrontare stampe prima/dopo, decidere se il profilo è accettabile, comporre correzioni successive (passi 9a-9b, "E se cambio carta?").
- **G6 - Diagnosi comprensibile**: report HTML in italiano che spiega plateau, blocco UV insufficiente, disuniformità, pellicola capovolta (sezione "Se qualcosa va storto" del documento).
- **G7 - Interoperabilità**: esportare la curva in `.acv`, `.cube`, `.csv` per usarla anche in GIMP/Photoshop.

### 2.2 Non-obiettivi

- Non giudicare l'estetica di una foto, non sostituire GIMP/Darktable per l'elaborazione artistica.
- Non pilotare stampanti né sostituire driver/RIP (QuadToneRIP è un'estensione futura opzionale, §7 M13).
- Non promettere stampe calibrate senza misure reali: nessuna curva "preconfezionata" spacciata per calibrata.
- Non copiare codice, testi o interfacce di software proprietari (QuadToneProfiler, TirageDN, PDN).
- Nessun servizio cloud.

### 2.3 Criteri di successo misurabili

| Criterio | Soglia |
|---|---|
| Errore dopo una correzione, sul laboratorio virtuale con rumore realistico | `MAE ≤ 0,01`, `E_max ≤ 0,03` (unità `y`) |
| Rilevamento automatico del foglio su scansioni simulate (rotazione ±5°, scala ±10 %, rumore, polvere) | ≥ 99 % dei casi su 200 casi generati |
| Diagnosi corrette sul simulatore | plateau, pellicola capovolta, blocco UV insufficiente, disuniformità: 100 % dei casi costruiti apposta |
| Tempo di elaborazione di una scansione A4 600 dpi | < 30 s su PC normale |
| Riproducibilità | stesso input ⇒ stesso output bit a bit (hash nel manifest) |
| Reale (manuale) | profilo cianotipia-v1 accettato con i criteri del documento Notion 06 |

---

## 3. Riferimenti e cosa prendiamo da ciascuno

| Progetto | Licenza | Cosa prendiamo | Cosa NON facciamo |
|---|---|---|---|
| **CyanoLUT** (Alberto Areta, HTML/JS, github.com/alareta/CyanoLUT) | MIT | Canale rosso per la cianotipia; mediana su finestra; PAVA + PCHIP; esportazioni `.cube/.acv/.csv`; interpretazione dei plateau; esclusione punti solo con causa fisica. Possiamo studiare il codice e usarlo come **verifica incrociata** (R1). | Non è un fork: lo reimplementiamo in Python con attribuzione nel README. |
| **ChartThrob** (Kevin Bjorke, script Photoshop) | non dichiarata | Idea di generatore di scale + analizzatore; media della patch; limite di 16 punti delle curve Photoshop. | Nessun riuso di codice (licenza non chiara). |
| **QuadToneProfiler / TirageDN** (Richard Boutwell, macOS, commerciali) | proprietaria | Idee di flusso: tempo base → densità di blocco → curva di partenza → scala 21 gradini → linearizzazione; anteprima con bianco carta e Dmax reali; file di processo che registra stampante, supporto, colore di blocco. | Nessun reverse engineering, nessuna lettura di formati proprietari (`.tdn`). |
| **PDN** (Mark Nelson) | brevetto US7085490 scaduto (2024) | Idea del negativo colorato per controllare la densità (estensione futura, MATH §12.1). | Non copiamo testi, tabelle o software del sistema. |
| Strumenti open di "Graham06" (Photrio) | da verificare | Idea di **scala di controllo ai margini** di ogni negativo per verificare ogni stampa. | - |
| `curved` (Rust, Codeberg) | non dichiarata | Conferma del flusso generate → analyze → apply con `curve.json`. | Nessun riuso. |

Il README del repository deve contenere una sezione **"Ringraziamenti e ispirazioni"** con questi riferimenti.

---

## 4. Cambio di priorità rispetto alla specifica Notion 05

La specifica 05 indicava come MVP il modulo *Photo Assessment*. Ora il percorso critico è la **calibrazione con il laboratorio**: la prima visita al laboratorio richiede il foglio di calibrazione, e ogni iterazione costa giorni. Nuovo ordine:

1. foglio di calibrazione → 2. misura → 3. curva e profilo → 4. negativi → 5. verifica → 6. export, report, interfaccia → 7. Photo Assessment (dalla spec 05) → 8. estensioni (Pt/Pd, negativi colorati, QTR, Layer Lab).

I requisiti della spec 05 restano validi e sono ripresi nelle milestone (offline, deterministico, hash, niente conversioni silenziose a 8 bit, limiti contro i file malevoli).

---

## 5. Architettura

### 5.1 Stack

| Ambito | Scelta | Motivo |
|---|---|---|
| Linguaggio | Python 3.12+ | Competenza dell'utente, ecosistema scientifico |
| Gestione progetto | `uv` + `pyproject.toml` | veloce, lockfile riproducibile (alternativa: pip + venv) |
| Calcolo | NumPy, SciPy (`PchipInterpolator`) | standard |
| Immagini | `tifffile` (TIFF 16 bit + tag di risoluzione), Pillow (disegno testo, PNG), `opencv-python-headless` (ArUco, omografia) | 16 bit affidabili; OpenCV ≥ 4.7 per `ArucoDetector` (R3) |
| Modelli dati | Pydantic v2 | schema JSON versionato dei profili |
| CLI | Typer | comandi documentati, completamento |
| Report | Matplotlib + Jinja2 → HTML singolo file | apribile ovunque, archiviabile |
| Interfaccia | Streamlit (M8) | locale, aperta dal browser di Windows |
| Test | pytest, hypothesis (proprietà), pytest-cov | - |
| Qualità | ruff (lint + format), mypy sul pacchetto `core` | - |

Dipendenze opzionali (extra): `colour-science` per Lab/ΔE (R12), `scikit-learn` solo in sviluppo per confronto PAVA.

### 5.2 Struttura del repository

```
printlab/
├── CLAUDE.md
├── README.md
├── pyproject.toml
├── docs/
│   ├── PLAN.md  MATH.md  RESEARCH.md
│   ├── conventions.md          # riassunto operativo delle convenzioni (generato in M0 da MATH §1)
│   ├── lab-workflow.md         # flusso con il laboratorio (passi 1-9)
│   ├── tutorial.md             # dalla prima visita al profilo v1, sul laboratorio virtuale (M9)
│   ├── adr/                    # Architecture Decision Records (ADR-001 …)
│   ├── research/               # esiti delle ricerche R-xx
│   └── prototypes/math_check.py
├── src/printlab/
│   ├── __init__.py  __main__.py  version.py
│   ├── cli.py                  # Typer: tutti i comandi
│   ├── config.py               # impostazioni utente (ppi, cartelle, lingua report)
│   ├── core/                   # matematica pura, senza I/O
│   │   ├── tonal.py            # PAVA, PCHIP, inversione, composizione, LUT
│   │   ├── metrics.py          # MAE, E_max, separabili, livelli utili, plateau
│   │   ├── target.py           # obiettivi g
│   │   └── units.py            # mm ↔ px, ppi, quantizzazione 8/16 bit
│   ├── model/                  # Pydantic
│   │   ├── profile.py          # Profile, Chain, Measurement, Fit, Lut
│   │   ├── layout.py           # SheetLayout (patch, marker, riferimenti in mm)
│   │   └── experiment.py       # Manifest esperimento
│   ├── io/
│   │   ├── images.py           # lettura sicura (limiti pixel), EXIF, ICC, 16 bit, scrittura TIFF con dpi
│   │   └── hashing.py
│   ├── targets/
│   │   ├── sheet.py            # foglio di calibrazione (progettato come positivo)
│   │   ├── markers.py          # ArUco: generazione
│   │   ├── wedge.py            # valori e geometria delle scale
│   │   └── labels.py           # testo, R di controllo, etichette
│   ├── measure/
│   │   ├── detect.py           # marker, omografia, ribaltamento
│   │   ├── sample.py           # ROI, mediana, MAD, flag
│   │   ├── spaces.py           # red, luma, lstar, density
│   │   └── basetime.py         # analisi strisce (opzionale)
│   ├── calibrate/
│   │   ├── fit.py              # misure → profilo
│   │   ├── refine.py           # composizione iterazioni
│   │   ├── diagnose.py         # plateau, blocco UV, disuniformità, Dmax
│   │   └── verify.py           # confronto v0/v1, accettazione
│   ├── negative/
│   │   ├── pipeline.py         # mono → curva → inversione → specchio → tela
│   │   ├── canvas.py           # dimensione fisica, margini, striscia di controllo
│   │   └── mono.py             # mixer monocromatico
│   ├── export/                 # acv.py  cube.py  csv.py  gimp.py (R2)
│   ├── proof/softproof.py
│   ├── report/                 # html.py  plots.py  templates/
│   ├── labcard/                # schede per il laboratorio (Markdown/PDF)
│   ├── sim/                    # laboratorio virtuale (§8.2)
│   │   ├── chain.py            # modelli di risposta
│   │   ├── scanner.py          # gamma, rumore, rotazione, prospettiva, polvere
│   │   └── scenarios.py
│   └── ui/app.py               # Streamlit (M8)
├── tests/
│   ├── unit/  property/  e2e/  golden/
│   └── conftest.py
├── examples/                   # laboratorio_virtuale.py: il laboratorio del tutorial (M9)
├── profiles/                   # profili salvati (versionati in git, piccoli JSON)
└── experiments/                # dati reali: NON in git (.gitignore), percorso configurabile
```

### 5.3 Modello dati

**Profilo** (`profiles/<id>.json`, schema versionato `printlab.profile/1`):

```jsonc
{
  "schema": "printlab.profile/1",
  "id": "cyanotype-v1",
  "created": "2027-01-10T18:00:00+01:00",
  "tool_version": "0.4.0",
  "status": "accepted",            // draft | candidate | accepted | retired
  "parent": "cyanotype-v0",        // per le iterazioni
  "process": "cyanotype-classic",
  "chain": {
    "lab": "...", "printer": "...", "film": "...", "driver_settings": "...",
    "file_format": {"bits": 16, "ppi": 360, "mode": "gray"},
    "paper": "Fabriano Artistico 300 g satinata", "chemistry": "...", "coating": "...",
    "uv_source": "LED 365 nm", "uv_distance_cm": 20, "exposure_s": 480,
    "wash": "...", "dry_hours": 24
  },
  "measurement": {
    "space": "red", "scanner": "...", "scan_dpi": 600, "scan_bits": 16,
    "scan_settings": "nessuna correzione automatica", "sheet_layout_hash": "sha256:..."
  },
  "wedge": {"n": 21, "p_codes": [0.0, 0.0510, ...], "dual": true},
  "data": [{"i": 0, "p": 0.0, "m": 0.123, "s": 0.004, "y": 0.0, "w": 1.0, "flags": []}],
  "references": {"m_dmax": 0.12, "m_paper": 0.91, "m_ink": 0.90},
  "fit": {"method": "pava+pchip", "sigma": 0.006},
  "target": {"kind": "linear", "params": {}},
  "convention": {"applied_to": "positive_before_inversion", "mirrored": true},
  "lut": {"size": 4096, "values": [...]},
  "lut_composed": {"size": 4096, "values": [...]},
  "metrics": {"mae": 0.008, "emax": 0.021, "separable": 19, "levels_8bit": 201},
  "diagnostics": [{"code": "PLATEAU_BLUE", "severity": "warning", "message_it": "..."}]
}
```

**Layout del foglio** (`sheet_v0.layout.json`, accompagna sempre il TIFF): dimensioni pagina, ppi, posizione in mm di ogni patch, marker (ID, centro, lato), riferimenti, valori di codice effettivi, flag `mirrored`, hash del TIFF.

**Esperimento** (cartella in `experiments/`, es. `CAL-01/`):

```
CAL-01/
├── manifest.json          # catena, date, passi, file, note, esiti (diario del documento Notion)
├── 02_sheet_v0/           # sheet_v0.tif + layout + labcard.md
├── 03_basetime/           # foto delle strisce (opzionale), note, tempo scelto
├── 05_scan_v0/            # scansione del laboratorio (immutabile, con hash)
├── 06_profile_v0/         # misure, profilo, report.html, overlay.png
├── 07_sheet_v1/           # foglio corretto + foto corretta
├── 09_scan_v1/
└── 09_verify/             # confronto e decisione
```

I numeri delle cartelle corrispondono ai **passi del documento Notion 06**.

### 5.4 Comandi (CLI)

| Comando | Passo | Cosa fa |
|---|---|---|
| `printlab init CAL-01 --process cyanotype` | 1 | crea la cartella esperimento e un `manifest.json` da compilare (catena) |
| `printlab sheet CAL-01 [--photo foto.tif] [--ppi 360] [--steps 21]` | 2a | genera foglio v0 (TIFF + layout + scheda laboratorio) |
| `printlab labcard CAL-01 --kind print|scan` | 2b, 5 | scheda per il laboratorio (Markdown e PDF) con le impostazioni richieste |
| `printlab basetime foto_strisce.jpg --times 2,4,6,8,10,12` | 3 | (opzionale) analisi relativa delle strisce |
| `printlab measure CAL-01 scan.tif` | 6 | rilevamento, campionamento, `measurements.json`, overlay di controllo |
| `printlab fit CAL-01 [--target linear] [--space red]` | 6 | profilo `draft` + report HTML |
| `printlab sheet CAL-01 --profile cyanotype-v0` | 7a | scala corretta + foto corretta (v1) |
| `printlab negative foto.tif --profile cyanotype-v1 --size-cm 13 18` | uso | negativo pronto per il laboratorio |
| `printlab verify CAL-01 --before v0 --after v1` | 9b | confronto, criteri, decisione |
| `printlab refine CAL-01` | 9b | correzione composta se serve un'altra iterazione |
| `printlab promote cyanotype-v1` | 9b | profilo → `accepted` |
| `printlab check-paper --profile cyanotype-v1 scan.tif` | "cambio carta" | la curva regge con la nuova carta? |
| `printlab export cyanotype-v1 [--format acv|cube|gimp|csv]` | - | esportazioni per altri programmi |
| `printlab proof foto.tif --profile cyanotype-v1` | - | anteprima simulata |
| `printlab compare CAL-01:v0 CAL-01:v1` | - | più misure negli stessi grafici |
| `printlab simulate --scenario plateau-blue` | test/demo | genera scansioni sintetiche |
| `printlab ui` | - | interfaccia Streamlit |

---

## 6. Mappa funzionalità ↔ documento Notion 06

| Sezione del documento | Funzionalità | Milestone |
|---|---|---|
| Passo 1 · Fissa la catena | `init`, manifest con tutti i campi della tabella del passo 1; il profilo eredita la catena | M1 |
| Passo 2 · Foglio di calibrazione | `sheet` v0: marker, scala doppia 21 gradini, riferimenti, pellicola vuota, foto di prova, etichetta, R | M2 |
| Passo 2 · Scheda per il laboratorio | `labcard --kind print` | M2 |
| Passo 3 · Tempo base | `basetime` opzionale da foto/scansione; il tempo scelto va nel manifest | M6 |
| Passo 4 · Esponi la scala | nessun codice; il manifest registra tempo e data | - |
| Passo 5 · Scansione | `labcard --kind scan` | M2 |
| Passo 6 · La curva | `measure` + `fit` + diagnostica + report | M3, M4 |
| Passi 7-9 · Verifica e profilo | `sheet --profile`, `negative`, `verify`, `refine`, `promote` | M5, M6 |
| Diario della fase 1 | manifest + vista "diario" nel report e nell'interfaccia | M1, M8 |
| E se cambio carta? | `check-paper` (scala corretta esistente + nuova carta) | M6 |
| Esperimenti per i curiosi | confronto di più misure nello stesso grafico (`compare`) | M7 |
| Se qualcosa va storto | codici diagnostici con messaggi in italiano | M4, M6 |

---

## 7. Milestone

Ogni milestone: branch dedicato, test verdi, aggiornamento di `docs/` se serve, commit finale con resoconto in italiano (cosa è fatto, cosa no, prossimi passi). Le ricerche indicate vanno chiuse **prima** di iniziare.

### M0 - Fondamenta del repository

- `pyproject.toml` con `uv`, struttura delle cartelle, ruff, mypy, pytest, `.gitignore` (esclude `experiments/`, file pesanti).
- `docs/conventions.md` (sintesi di MATH §1), `docs/lab-workflow.md` (tabella §1.3), ADR-001 "Stack e convenzioni".
- `printlab --version`, `printlab --help`.
- Copia del prototipo in `docs/prototypes/` e suo test come "smoke test" della matematica.
- **Accettazione**: `uv run pytest` verde, `uv run printlab --help` funziona in WSL.

### M1 - Nucleo matematico e modelli dati

- `core/tonal.py`: PAVA pesato, PCHIP, inversione su griglia densa, composizione, LUT 4096, applicazione a immagini 16 bit (MATH §5-8).
- `core/metrics.py`, `core/target.py`, `core/units.py`.
- `model/*`: Profile, SheetLayout, Experiment con schema JSON esportato in `docs/schema/`.
- `printlab init`.
- **Test**: proprietà (hypothesis) - monotonia dell'uscita di PAVA; `f(c(p)) ≈ g(p)` dove `f` è invertibile; composizione corretta vs sbagliata (riprodurre la tabella di MATH §8); round-trip JSON; quantizzazione 8 bit esatta dei gradini.
- **Ricerche**: R5, R6 (prima parte: scelta default provvisoria).

### M2 - Foglio di calibrazione e schede laboratorio (sblocca la visita 1)

- Foglio A4 progettato come positivo (MATH §2.2): 4 marker ArUco, scala doppia A/B a 21 gradini, `REF_DMAX`, `REF_INK`, area "pellicola vuota" per il tempo base, area foto di prova (opzionale), etichetta (ID, versione, data, ppi, hash breve), R di controllo, righello in mm per verificare la scala di stampa.
- Pipeline: positivo → (curva solo sulle zone tonali, se c'è un profilo) → inversione → specchio → TIFF 16 bit con tag di risoluzione corretti.
- Layout JSON + `labcard` (stampa e scansione) in Markdown e PDF.
- **Test**: dimensioni in pixel (A4 a 360 ppi = 2976 × 4209; a 300 ppi = 2480 × 3508); tag dpi letti da `tifffile` e Pillow; valori dei gradini nel file = layout; marker rilevabili sul file stesso (dopo inversione e ribaltamento simulati); round-trip con il simulatore.
- **Ricerche**: R3 (marker), R8 (file per il laboratorio), R9 (TIFF), R14 (scala doppia), R15 (font).
- **Uscita pratica**: l'utente può fare la **visita 1**.

### M3 - Misura dalla scansione

- `measure/detect.py`: rilevamento marker, omografia, errore di riproiezione, ribaltamento (`FILM_FLIPPED`), fallback a 4 angoli manuali.
- `measure/sample.py`: ROI centrale, mediana, MAD, pesi, flag "contaminata".
- `measure/spaces.py`: `red`, `luma` (con linearizzazione sRGB provvisoria), `lstar` e `density` dietro opzione (dipendono da R4).
- Overlay PNG con le ROI disegnate sulla scansione, da controllare a occhio.
- **Test**: 200 scansioni simulate (rotazione ±5°, scala ±10 %, prospettiva lieve, rumore, granulosità della carta, macchie di polvere, gamma 1,8-2,4): tasso di successo ≥ 99 %, errore medio dei valori < 0,005.
- **Ricerche**: R3, R4.

### M4 - Curva, profilo, diagnosi, report

- `calibrate/fit.py`: misure → normalizzazione → PAVA + PCHIP → inversione → profilo `draft`.
- `calibrate/diagnose.py`: `PLATEAU_BLUE`, `PLATEAU_WHITE`, `PLATEAU_MID`, `UV_BLOCK_INSUFFICIENT`, `DMAX_MISMATCH`, `NONUNIFORM_EXPOSURE`, `FILM_FLIPPED`, `LOW_RANGE`, `CONTAMINATED_PATCH`, `SCAN_AUTOCORRECTED` (euristica: bianco carta saturato o istogramma stirato).
- Report HTML: grafici come nel documento (risposta, obiettivo, correzione; strisce prima/dopo simulate), tabella gradini, diagnosi con spiegazione e azione consigliata, metadati catena.
- **Test**: ogni diagnosi ha uno scenario del simulatore che la provoca e uno che non la provoca.
- **Ricerche**: R6 (confermare il default di obiettivo e spazio), R1 (confronto con CyanoLUT sugli stessi dati), R14 (soglia di disuniformità).

### M5 - Negativi

- `negative/pipeline.py`: ingresso JPEG/PNG/TIFF/RAW (rawpy opzionale), orientamento EXIF, gestione ICC → conversione in grigio con mixer (pesi configurabili, default luminanza) → ritaglio/dimensionamento a misura fisica → curva → inversione → specchio → tela con margini, **striscia di controllo** (11 gradini) ed etichetta → TIFF.
- `sheet --profile`: scala corretta + foto di prova corretta (passo 7a).
- Manifest di ogni negativo: hash sorgente, profilo, trasformazioni, versione del tool.
- **Test**: inversione nero↔bianco; doppia inversione = identità; specchio verificato con testo asimmetrico; dimensione fisica esatta; nessuna conversione silenziosa a 8 bit; immagine enorme o malformata respinta con messaggio chiaro (limite pixel configurabile).
- **Ricerche**: R8, R9, R16.
- **Uscita pratica**: l'utente può fare la **visita 3**.

### M6 - Verifica, raffinamento, cambio carta, tempo base

- `verify`: confronto di due misure (v0 e v1) rispetto all'obiettivo; criteri di accettazione del documento 06 (gradini regolari, estremi invariati, separabili, foto) → esito `accepted` / `refine` / `recheck-exposure`.
- `refine`: composizione `c_tot = c₁ ∘ c₂` (MATH §8) con criterio di arresto sul rumore.
- `promote`: stato del profilo.
- `check-paper`: misura di una scala corretta su carta nuova → "tieni la curva" / "nuova calibrazione".
- `basetime`: analisi relativa delle strisce da scansione o da una foto del telefono (MATH §4), con avvertenze.
- **Test**: scenari simulati di "carta B" con Dmax più basso; deriva della lampada; iterazione che non migliora (arresto).
- **Ricerche**: R7, R17.

### M7 - Esportazioni, anteprima, confronti

- `export`: `.acv` (≤ 14 punti, il massimo di Photoshop secondo R2; errore riportato), `.cube` 1D e 3D, `.csv`, preset GIMP 3 e 2.10; per ogni file l'errore sulla curva e l'effetto sul tono stampato (MATH §10).
- `proof`: anteprima della stampa dalla tabella colore misurata (MATH §11).
- `compare`: più misure nello stesso grafico (esperimenti "per i curiosi").
- **Test**: rilettura dei file esportati; `.acv` riletto e ricostruito entro l'errore dichiarato.
- **Ricerche**: R2, R12.

### M8 - Interfaccia Streamlit

- Pagine: **Esperimenti** (diario), **Foglio**, **Misura** (overlay, correzione manuale degli angoli), **Curva** (grafici, diagnosi), **Negativo** (prima/dopo, dimensioni), **Profili**.
- Nessuna logica nell'interfaccia: chiama gli stessi moduli della CLI.
- Anteprime a 8 bit ridotte; i file a 16 bit restano su disco (MATH §14, teoria cap. 14).
- Avvio con `printlab ui`: solo `127.0.0.1`, headless, statistiche spente (ADR-003).
- **Test**: AppTest di Streamlit su ogni pagina con esperimenti del laboratorio virtuale; angoli manuali uguali alla misura automatica; controllo statico che l'interfaccia non scriva file né carichi risorse remote.
- **Ricerche**: R13.

### M9 - Rilascio v1.0

- README completo in italiano (installazione WSL, flusso con il laboratorio, comandi, limiti, ringraziamenti).
- Tutorial "dalla prima visita al profilo v1" (`docs/tutorial.md`) sul laboratorio virtuale: `examples/laboratorio_virtuale.py` fa la parte del laboratorio e produce i dati simulati. Un test esegue ogni comando del tutorial.
- Test del tempo di elaborazione (§2.3): misura e curva di una scansione A4 a 600 dpi.
- M9 si chiude con il tag `v0.9.0`. Il tag `v1.0.0` va su `main` quando un profilo di cianotipia è accettato su stampe vere (criterio "Reale" di §2.3), con le eventuali correzioni del primo ciclo reale.

### Dopo la v1.0 (ordine indicativo)

| Milestone | Contenuto | Ricerche |
|---|---|---|
| M10 Photo Assessment | dalla spec 05: PPI effettivo, istogrammi, clipping, ROI, nitidezza indicativa, report, batch | - |
| M11 Pt/Pd | profili con `luma`/`lstar`, densità più lunga, avvisi specifici (umidità, rapporto Pt/Pd come metadato) | R4, R6 |
| M12 Negativi colorati | griglia di tinte, scelta del colore di blocco, negativo RGB (MATH §12.1) | R10 |
| M13 QuadToneRIP | lettura/scrittura `.quad`, linearizzazione per canale, solo se l'utente stampa in proprio con Epson | R11 |
| M14 Layer Lab | sovrastampa cianotipia/Pt-Pd: due curve, stesso registro, matrice 2D (spec 05 fase 4) | R18 |

---

## 8. Strategia di test

### 8.1 Livelli

- **Unit**: funzioni pure di `core/`, `units`, esportazioni.
- **Proprietà** (hypothesis): monotonia, round-trip, invarianti di composizione, dimensioni fisiche.
- **Golden**: file di riferimento piccoli (layout JSON, LUT, `.acv`) confrontati byte per byte.
- **E2E sul laboratorio virtuale**: `sheet → simulate print+scan → measure → fit → sheet --profile → simulate → verify` con soglie del §2.3.
- **Manuale reale**: checklist per l'utente dopo ogni visita (file arrivato intatto, righello in mm misurato sulla pellicola, R leggibile in stampa, overlay corretto).

### 8.2 Il laboratorio virtuale (`printlab.sim`)

Serve perché un ciclo reale dura giorni. Componenti parametrizzati:

1. **Stampante + pellicola**: mappa valore → trasmissione UV con curva a S, densità massima finita (blocco UV imperfetto), guadagno del punto.
2. **Carta + chimica**: risposta saturante con Dmax variabile; plateau opzionali; colore carta e colore del blu.
3. **Esposizione**: disuniformità (gradiente lineare o vignettatura), tempo.
4. **Scanner**: gamma 1,8-2,4, rumore, rotazione, scala, prospettiva, granulosità, polvere, eventuale "correzione automatica" (per testare la diagnosi).
5. **Errori umani**: pellicola capovolta, margine non coperto, scansione parziale.

Scenari predefiniti: `ideal`, `realistic`, `plateau-blue`, `weak-block`, `uneven-lamp`, `flipped-film`, `paper-b`, `autocorrected-scan`.
Il simulatore **non** pretende di essere fisicamente esatto: serve a verificare che il software trovi e corregga ciò che deve.

---

## 9. File consegnati al laboratorio

| File | Formato | Note |
|---|---|---|
| Foglio di calibrazione | TIFF 16 bit grigio (o RGB se il laboratorio lo richiede), dimensione reale, ppi del laboratorio | Già invertito e specchiato. Nome: `CAL-01_sheet_v0_360ppi_MIRRORED.tif` |
| Negativo di una foto | idem | Con striscia di controllo e etichetta nel margine |
| Scheda stampa | Markdown/PDF | 100 %, nessuna gestione colore, non specchiare, annotare impostazioni, numero copie |
| Scheda scansione | Markdown/PDF | RGB 16 bit, 600 dpi, nessuna correzione, TIFF, preset, includere margini |

Se il laboratorio accetta solo 8 bit: il tool esporta a 8 bit **con dithering** e lo scrive nel manifest (R8).

---

## 10. Rischi e mitigazioni

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Il laboratorio non ripete le stesse impostazioni | curva inutile | scheda stampa; striscia di controllo su ogni negativo; diagnosi "stampa diversa dalla precedente" confrontando le strisce |
| Scansioni con correzioni automatiche | misure falsate | scheda scansione; diagnosi `SCAN_AUTOCORRECTED`; riferimenti nel foglio; carta grigia di riferimento (R4) |
| L'inchiostro del laboratorio non blocca abbastanza UV | bianchi grigi, nessuna curva può risolvere | diagnosi `UV_BLOCK_INSUFFICIENT`; strade: densità del driver, negativo colorato (M12), altra pellicola |
| Ciclo lento (giorni) | sviluppo cieco | laboratorio virtuale; massima informazione per stampa (scala doppia, riferimenti) |
| Rumore scambiato per segnale (overfitting) | curve ondulate | PAVA + PCHIP; criterio di arresto; pesi da MAD |
| Rilevamento marker fallito su carta ruvida | blocco della misura | marker grandi, margine bianco, test su texture simulate, fallback manuale |
| 8 bit → posterizzazione | bande | 16 bit fino all'uscita; metrica livelli utili; dithering se 8 bit |
| Confusione positivo/negativo/specchio | stampe sbagliate | convenzioni uniche (MATH §1), nomi file espliciti, R di controllo, test dedicati |
| Dati reali persi | settimane di lavoro | `experiments/` fuori dal repo ma incluso nel backup WSL→OneDrive già esistente; scansioni immutabili con hash |

---

## 11. Decisioni aperte (da chiudere con l'utente, idealmente dopo la visita 1)

| # | Domanda | Default provvisorio |
|---|---|---|
| D1 | Risoluzione nativa della stampante del laboratorio (300/360/600/720 ppi)? | 360 ppi |
| D2 | Il laboratorio accetta TIFF 16 bit? Grigio o RGB? | TIFF 16 bit grigio |
| D3 | Formato del foglio: A4 o più piccolo per contenere i costi? | A4 |
| D4 | Gradini: 21 (doppia scala) o 31? | 21 × 2 |
| D5 | Spazio di misura e obiettivo di default | `red`, lineare (rivedere dopo R6) |
| D6 | Dove salvare `experiments/` (WSL o `/mnt/c/...` sincronizzato con OneDrive)? | `~/printlab-data`, incluso nel backup |
| D7 | Includere una carta grigia di riferimento nelle scansioni? | sì, se R4 lo conferma utile |

---

## 12. Prompt di avvio per Claude Code

```text
Leggi CLAUDE.md, docs/PLAN.md, docs/MATH.md e docs/RESEARCH.md.
Obiettivo di questa sessione: milestone M0 e M1.

1. Proponi in breve la struttura del repository e il contenuto di pyproject.toml, poi crea M0.
2. Prima di M1 svolgi le ricerche R5 e R6 (prima parte) e salva gli esiti in docs/research/.
3. Implementa M1 con i test indicati. Riproduci nei test la tabella di MATH §8
   (composizione corretta vs sbagliata) usando il prototipo docs/prototypes/math_check.py come riferimento.
4. Alla fine: tutti i test verdi, commit, resoconto in italiano con cosa manca e le domande aperte.

Vincoli: offline, deterministico, niente dipendenze non dichiarate, nessuna conversione a 8 bit
non esplicita, nessun codice copiato da progetti con licenza non chiara.
```

Sessioni successive: "Procedi con M2. Prima chiudi R3, R8, R9, R14, R15." e così via, seguendo la colonna *Ricerche* di ogni milestone.
