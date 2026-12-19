# ADR-003 - Interfaccia Streamlit

Stato: accettato · 18 dicembre 2026 · M8

## Contesto

L'utente lavora in WSL2 e apre le pagine nel browser di Windows. Lo strumento deve restare offline, senza telemetria, e l'interfaccia non deve contenere logica (PLAN §7, M8). Fatti e fonti in [R-13](../research/R-13-streamlit-wsl2.md).

## Decisione

- **Streamlit `>=1.67,<2`**, dipendenza normale del pacchetto.
- **Avvio**: `printlab ui` lancia `python -m streamlit run src/printlab/ui/app.py` in un sottoprocesso, con le opzioni passate sempre come flag. I flag prevalgono su ogni `config.toml` dell'utente:
  `--server.address=127.0.0.1 --server.port=<porta> --server.headless=true --browser.gatherUsageStats=false --server.showEmailPrompt=false --browser.serverAddress=127.0.0.1 --server.allowedHosts=127.0.0.1 --server.allowedHosts=localhost --server.fileWatcherType=none --client.toolbarMode=viewer`.
  L'URL `http://127.0.0.1:<porta>` viene stampato. Con `--open`, in WSL lo apre `explorer.exe`.
- **Nessuna logica nell'interfaccia**: le pagine chiamano le funzioni che usa la CLI (`experiment`, `verification`, `negative.make`, `export.run`, `proof.run`, `compare`). Le scritture passano solo da queste funzioni; un test statico lo controlla.
- **Nessun upload**: i file si scelgono da un elenco ordinato della cartella degli esperimenti, o scrivendo un percorso. Gli originali non si toccano: li copiano i moduli, come da CLI.
- **Anteprime**: le calcola `preview.preview8` (media d'area, `round(255 v)`, nessuno stretch, MATH §14), al massimo 1400 px di lato, in PNG. In cache con chiave (percorso, dimensione, `mtime_ns`), mai un array.
- **Angoli manuali**: 4 clic su un componente v2 scritto nel repo (`ui/clicker.py`, HTML e JS in linea, nessuna dipendenza). Per ogni punto segue un ritaglio a piena risoluzione per affinare. Ci sono sempre 8 campi numerici di riserva, che funzionano senza componente e si possono testare.
- **Niente risorse remote**: niente icone `:material/`, mappe o immagini da URL; un test lo controlla.

## Conseguenze

- Il pacchetto si porta dietro circa 100 MB di dipendenze (pandas, pyarrow): accettato dall'utente.
- Il JavaScript del componente non gira in CI: la mappa dal clic al pixel è una funzione Python testata, e il clic va provato a mano una volta per ogni versione di Streamlit.
- `basetime` e `check-paper` restano per ora solo da CLI.
