# R-13 - Streamlit in WSL2

Stato: chiusa (resta la prova dei clic nel browser di Windows) · 18/12/2026 · M8

Teoria: [`docs/teoria/14-vedere-a-schermo.md`](../teoria/14-vedere-a-schermo.md). Formule: MATH §14. Decisioni: [ADR-003](../adr/ADR-003-interfaccia.md).

## Domande

1. Il browser di Windows raggiunge un server avviato in WSL2? Con quale indirizzo di ascolto, senza esporre la rete locale?
2. Quali limiti hanno gli upload, e come si lavora sui file locali senza caricarli?
3. Come si mostra un'immagine a 16 bit?
4. Con quale componente si scelgono 4 punti col mouse?
5. Come si avvia tutto con un comando (`printlab ui`), offline e senza telemetria?

## Fatti verificati (con fonti)

- **Versione**: Streamlit 1.68.0 (1/12/2026), licenza Apache-2.0, Python 3.11-3.15 ([PyPI](https://pypi.org/project/streamlit/), [note di rilascio](https://docs.streamlit.io/develop/quick-reference/release-notes)). Dalla 1.57 il server usa Starlette/Uvicorn. I componenti v2 (`st.components.v2.component`, senza iframe) esistono dalla 1.51; con la 1.67 gli eventi non si perdono più.
- **Rete e telemetria** (sorgente, `lib/streamlit/config.py`, `web/bootstrap.py`, `runtime/credentials.py`):
  - `browser.gatherUsageStats` vale `true` per default: il browser scarica `data.streamlit.io/metrics.json` e vi invia eventi.
  - Se `server.address` non è impostato e il server è headless, all'avvio Streamlit chiede l'IP esterno a `checkip.amazonaws.com`.
  - Al primo avvio interattivo chiede un'email nel terminale (`server.showEmailPrompt`).
  - Non c'è controllo di versione.
  - I font sono inclusi nel pacchetto. Vanno in rete solo le icone `:material/` di pagina, `st.map`/pydeck e le immagini passate come URL.
  - I flag da riga di comando prevalgono su ogni `config.toml` e sulle variabili d'ambiente ([opzioni](https://docs.streamlit.io/develop/concepts/configuration/options)).
- **Indirizzo di ascolto**:
  - per default `server.address` ascolta su tutte le interfacce;
  - `server.allowedHosts` (lista, vuota per default = qualunque `Host`) protegge dal DNS rebinding sulle connessioni WebSocket. Da riga di comando ogni valore vuole un flag a sé (verificato all'avvio reale: con `127.0.0.1,localhost` il server rifiuta anche le connessioni legittime con 403).
- **WSL2** ([wsl-config](https://learn.microsoft.com/en-us/windows/wsl/wsl-config), [networking](https://learn.microsoft.com/en-us/windows/wsl/networking)):
  - `localhostForwarding` (attivo per default, modo NAT) rende raggiungibili da Windows su `localhost:porta` le porte aperte in WSL su localhost o su tutte le interfacce;
  - in modo `mirrored` Windows e WSL condividono `127.0.0.1`;
  - ascoltare su `0.0.0.0` in NAT "consente connessioni dalla LAN".
- **Browser**:
  - WSLg imposta `DISPLAY`, quindi Streamlit non headless prova `xdg-open`, che apre un browser Linux (se c'è) e non quello di Windows;
  - `wslview` (wslu) non è più mantenuto nei pacchetti Ubuntu;
  - `explorer.exe URL` apre il browser predefinito di Windows (prassi comune, non documentata; esce con codice 1).
- **Upload**: `server.maxUploadSize` e `server.maxMessageSize` valgono 200 MB. Una scansione A4 a 600 dpi, RGB 16 bit non compressa, pesa circa 199 MiB, cioè sta proprio al limite.
- **`st.image`** (`elements/lib/image_utils.py`):
  - gli interi devono stare in [0, 255]: un `uint16` dà errore, o con `clamp=True` viene tagliato a 255;
  - i float in [0, 1] sono moltiplicati per 255 e **troncati**;
  - oltre 1460 px di larghezza l'immagine è ricampionata (bilineare) e, se RGB, ricodificata in JPEG.
- **Clic su un'immagine**:
  - `st.image` non ha eventi;
  - `on_select` di Plotly non restituisce nulla sulle tracce immagine ([issue #8760](https://github.com/streamlit/streamlit/issues/8760), aperta);
  - `streamlit-image-coordinates` (MIT, 0.4.1) funziona offline, ma è un componente v1 con un solo manutentore;
  - un componente v2 è HTML e JS passati come stringhe, con `setTriggerValue` verso Python.
- **Test**:
  - `streamlit.testing.v1.AppTest` simula l'app senza browser;
  - i componenti custom vi compaiono come `UnknownElement`, senza interazione.
- **Cache**: gli array NumPy con più di 500 000 elementi sono identificati da un campione di 100 000 posizioni (`runtime/caching/hashing.py`). Due immagini che differiscono fuori dal campione possono restituire lo stesso risultato in cache.

## Ipotesi non verificate

- Che i 4 clic funzionino in Edge e in Chrome su Windows con il componente v2: si prova dal vivo (sotto).
- Che il browser tratti come sRGB i PNG senza profilo (prassi comune dei browser, non verificata qui).

## Decisione e motivazione

In sintesi (dettagli in ADR-003):
- `printlab ui` avvia Streamlit in un sottoprocesso con tutte le opzioni di sicurezza passate come flag: ascolto su `127.0.0.1`, headless, statistiche spente, niente richiesta di email, `allowedHosts` limitato a `127.0.0.1` e `localhost` (un flag per valore: con la virgola diventerebbero un solo nome), nessun watcher di file.
- Niente upload: i file si scelgono per percorso.
- Le anteprime a 8 bit le calcola il tool (MATH §14), non Streamlit.
- Per i 4 punti un piccolo componente v2 nel repo, con 8 campi numerici di riserva.

## Impatto su codice, test, MATH.md

- `printlab/preview.py` e `core/units.py` (anteprima, mappa dal clic al pixel); `printlab/ui/` (avvio, pagine, componente).
- MATH §14. Test:
  - formule e argomenti di avvio (flag anti-telemetria, mai `0.0.0.0`);
  - pagine con AppTest;
  - test statico: l'interfaccia non scrive file e non contiene URL.

## Da chiedere all'utente / al laboratorio

- Prova dal vivo: aprire `http://127.0.0.1:8501` dal browser di Windows, dare i 4 clic sulla pagina Misura e controllare l'overlay.
- Modo di rete di WSL in uso (`wsl --status` o `.wslconfig`): con NAT e `localhostForwarding` disattivato, il browser di Windows non raggiunge il server.
