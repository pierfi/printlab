---
proposta: "0001"
revisore: Claude Code
data: 2026-12-17
esito: accettare con modifiche
---

# Revisione di 0001

## Conformità

- MATH §1: rispettata. Zero è il blu pieno, la curva agisce sul positivo prima dell'inversione (gradino 12: positivo scritto 0,478, codice del negativo 0,522), la specchiatura avviene una volta sola.
- PLAN G3-G6: la proposta non tocca `src/`, i comandi o le formule. È materiale didattico costruito sul laboratorio virtuale.
- Nessuna chiamata di rete nei quaderni (solo link), nessun `promote`, la foto in ingresso viene solo letta.

## Impatto

- **Riproducibilità.** Il prototipo, rieseguito su Print Lab 0.2.0 con la foto predefinita (Grace Hopper, campione di Matplotlib), dà in circa 35 s gli esiti della tabella: `accepted`, `recheck-exposure`, `refine`, `accepted`. Gradino 12: v0 0,740, v1 0,5999. I dati coincidono con il quaderno versionato; nelle mappe a 8 bit differiscono 1-2 pixel su 110.880, di 1/255 (arrotondamento).
- **Laboratorio.** Nessun effetto sui file consegnati. Tempi e profili sono dichiarati validi solo per la simulazione.
- **Licenze.** Le due fotografie sono di pubblico dominio negli Stati Uniti. Grace Hopper arriva da Matplotlib, già tra le dipendenze.

## Problemi

1. **Peso.** I due HTML generati sono circa 1,8 MB con le mappe delle foto in base64. Il quaderno 01 è la versione originale conservata e duplica quasi tutto `prototipo/quaderno.html`, che rigenera entrambi.
2. **Fonte della foto di Lange.** La copia di studio viene da un repository GitHub di terzi senza licenza dichiarata (`usv240/trueprint`), e i punti guidati dipendono dallo SHA-256 di quel ritaglio. L'immagine è libera; la dipendenza dal ritaglio è fragile. Meglio la scansione della Library of Congress con un ritaglio documentato.
3. **API interne.** Il prototipo usa `calibrate.fit`, `sim.*`, `report.html.tone_rgb` e `CliRunner`. Avvisa se la versione non è 0.2.0, ma senza un test che lo esegua smetterà di funzionare in silenzio.
4. **Dettagli.** Opzioni CLI in italiano (`--uscita`, `--conserva`) mentre quelle di `printlab` sono in inglese. La descrizione della PR #12 punta al branch, non a un commit.
5. **Percorso.** La proposta è entrata in `main` (PR #12) ancora in `bozza` e senza revisione. È stata tolta con una revert; lo statuto ora dice che una proposta resta sul suo branch finché non è accettata.

## Esito

Accettare con modifiche. Le idee migliori sono:

- il confronto A-B sulla coperta, che mostra la perdita del 40% della distanza fra due toni in v0 e il recupero in v1, e che due distanze uguali possono cadere in punti diversi;
- lo scenario con la dose UV ridotta del 15%, che porta alla decisione corretta: prima il tempo base, poi la curva.

Destinazione proposta:

- **Capitolo di teoria** `docs/teoria/12-leggere-la-curva-su-una-foto.md`: le due prove (un tono, due toni) e i quattro scenari di `verify`, con figure statiche generate dal laboratorio virtuale su `sample_photo` o su Grace Hopper. Uno script che genera le figure, con un test che ne controlla gli esiti, sostituisce il prototipo.
- **Quaderno interattivo**, eventualmente, come vista dell'interfaccia in M8.

I due HTML restano sul branch della proposta come riferimento e non entrano in `main`.

Nota tecnica: `main` contiene la revert della PR #12, quindi un nuovo merge di questo branch non riporterebbe i file. Il lavoro che attua la proposta parte da `main` e riprende ciò che serve da questo branch (`git checkout proposal-0001-ritratti -- <percorso>`).

La decisione è dell'utente.

## Decisione

2026-12-17: accettata come capitolo di teoria. Attuata con il capitolo 12, lo script `docs/scripts/photo_figures.py` e il test `tests/e2e/test_photo_figures.py`. Rispetto alla destinazione proposta, le due prove usano lo stesso ritratto (Grace Hopper): la foto di Lange e la sua copia di studio non entrano nel repository.

Aggiornamento 2026-12-17, su richiesta dell'utente: *Migrant Mother* entra nel capitolo 12 come seconda foto, da una copia di studio della scansione della Library of Congress con ritaglio documentato (`docs/scripts/data/README.md`). Il problema 2 della revisione è risolto così; la copia del repository di terzi resta fuori.
