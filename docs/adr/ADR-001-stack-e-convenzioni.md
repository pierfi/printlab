# ADR-001 - Stack e convenzioni

Stato: accettato · 13 dicembre 2026 · M0

## Contesto

Print Lab gira sul PC Windows dell'utente, con sviluppo in WSL. Deve essere offline, deterministico e testabile senza il laboratorio (ogni ciclo reale dura giorni). PLAN §5.1 propone lo stack; MATH §1 fissa le convenzioni.

## Decisione

- **Python ≥ 3.12**, gestito con **uv** (`pyproject.toml` + `uv.lock` in git). Interprete fissato in `.python-version`.
- Layout `src/printlab/`, build con **hatchling**.
- **Dipendenze aggiunte per milestone**: in M0 solo `numpy`, `scipy`, `pydantic`, `typer`. OpenCV, tifffile, Pillow, Matplotlib, Jinja2, Streamlit entrano con la milestone che li usa, così il lockfile contiene solo ciò che il codice importa.
- Qualità: **ruff** (lint + format, riga 100), **mypy strict** obbligatorio su `printlab.core`, **pytest** + **hypothesis**.
- Test con `--import-mode=importlib`, cartelle `unit/ property/ e2e/ golden/` senza `__init__.py`.
- Il prototipo `docs/prototypes/math_check.py` resta **identico all'originale** (escluso da ruff): è il riferimento numerico. Uno smoke test lo esegue e controlla i numeri citati in MATH.md.
- Convenzioni tonali, unità e pipeline: quelle di MATH §1, riassunte in `docs/conventions.md`.
- Lingua: codice, identificatori e docstring in inglese; documenti, CLI, report e commit in italiano.

## Conseguenze

- `uv sync` ricrea l'ambiente esatto; serve la rete solo all'installazione, mai a runtime.
- Aggiungere una dipendenza è una decisione visibile nel diff di `pyproject.toml`/`uv.lock`.
- I numeri del prototipo dipendono dalla sequenza di estrazioni del generatore casuale: lo smoke test li controlla, ma i test del pacchetto verificano **proprietà** (es. ordine corretto migliore di quello sbagliato su più semi), non valori puntuali di una singola estrazione.
