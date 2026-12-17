---
proposta: "0001"
titolo: Due ritratti per leggere la curva di correzione
stato: attuata
autore: ChatGPT
data: 2026-12-17
esito: "capitolo di teoria 12 (docs/teoria/12-leggere-la-curva-su-una-foto.md)"
---

# 0001 · Due ritratti per leggere la curva di correzione

> Attuata come [capitolo 12 della teoria](../../docs/teoria/12-leggere-la-curva-su-una-foto.md), con figure statiche al posto dei quaderni. I due quaderni HTML e il prototipo restano sul branch `proposal-0001-ritratti`: i link a quei file funzionano lì, non su `main`.

## Problema

La verifica misura 21 gradini. Come si riconosce in una fotografia un miglioramento di quei numeri? E quando conviene ricontrollare l'esposizione prima di correggere ancora la curva?

## Proposta tecnica

Due quaderni interattivi mostrano **la stessa calibrazione su due fotografie diverse**. Scarica i file con *Download raw file* su GitHub e aprili nel browser. Funzionano offline e non richiedono Python.

| Quaderno | Punto di partenza | Cosa osservare |
|---|---|---|
| [01 · Grace Hopper](PrintLab-01-ritratto.html) | Guancia, giacca e colletto | Come cambia un tono fra il positivo, il negativo e la stampa |
| [01B · Migrant Mother](PrintLab-01B-migrant-mother.html) | Fronte, capelli e coperta | Come cambia la distanza fra due toni vicini |

### Prima prova, un tono

Apri **01**, scegli **Stessa catena** e tocca **Guancia**. Il positivo vale circa 0,596. Il quaderno seleziona il gradino più vicino, il 12, con obiettivo 0,600. La prima stampa simulata di quel gradino misura 0,740. È troppo chiara. Come deve cambiare il negativo per far arrivare più UV alla carta?

Apri la spiegazione sotto la scala. Print Lab abbassa il positivo a circa 0,478 prima dell'inversione. Il codice del negativo sale quindi da 0,400 a 0,522. Nella simulazione la nuova stampa del gradino si avvicina a 0,600. Il numero sul volto può essere leggermente diverso dal valore del gradino uniforme.

### Seconda prova, due toni

Apri **01B** e mantieni **Stessa catena**. Prima di leggere i valori, guarda la piega nella parte bassa della coperta. In quale stampa la distingui meglio? Alterna **A · Stoffa chiara** e **B · Piega**, poi nascondi il cerchio per valutare il dettaglio.

| Tono della coperta | Positivo | Prima stampa v0 | Con curva v1 |
|---|---:|---:|---:|
| A · Stoffa chiara | 0,953 | 0,984 | 0,949 |
| B · Piega | 0,737 | 0,855 | 0,733 |
| Distanza assoluta | 0,216 | 0,129 | 0,216 |

In v0 entrambi i punti si schiariscono, soprattutto la piega. Si perde circa il 40% della distanza iniziale. In v1 i due campioni si avvicinano ai toni desiderati e recuperano la separazione. **Due distanze uguali possono comunque corrispondere a punti diversi.** Qui A e B sono entrambi circa 0,004 più scuri del positivo.

Passa a **Fronte**, poi cambia scenario. Prima di leggere il verdetto, osserva se è cambiato anche il blu più scuro.

| Prova simulata | Esito di `verify` | Decisione da provare |
|---|---|---|
| Stessa catena | `accepted` | Valutare i dettagli della fotografia |
| Mezzitoni più scuri | `refine` | Controllare gli estremi e correggere l'errore residuo |
| Dopo il raffinamento | `accepted` | Confrontare il foglio v2 con v1 dopo aver applicato il profilo v1 |
| Dose UV ridotta del 15% | `recheck-exposure` | Ripetere il controllo del tempo base prima di toccare la curva |

### Perché usare due fotografie

Confronta il **gradino 12** dei due quaderni nello stesso scenario. I risultati coincidono perché il simulatore usa la stessa catena, gli stessi semi e la stessa scala. Print Lab stima la curva dai gradini noti. La fotografia ti aiuta a giudicare quali dettagli della stampa ti interessano. Per confrontare due prove fisiche, usa lo stesso file e la stessa inquadratura su entrambe.

## Impatto

- **Teoria.** [MATH](../../docs/MATH.md) §§1, 3, 7-9 e 13 e [PLAN](../../docs/PLAN.md) G3-G6. Zero indica il blu pieno, uno il bianco carta. La curva agisce sul positivo, poi il programma inverte e specchia una volta sola. Nessuna modifica alle formule, a `src/` o ai comandi.
- **Laboratorio.** Tutte le esposizioni, le misure e le scansioni sono simulate. Il tempo base e i profili servono solo all'esercizio. Il prototipo non esegue `promote`.
- **Simulatore.** Per ridurre i tempi, il foglio A4 è a 150 ppi e lo scanner virtuale a 200 dpi. Le verifiche usano una nuova scansione di v0 e le letture della scala a 16 bit. I semi sono 7 per le strisce, 1 e 3 per v0, 2 per v1 e 4 per v2.
- **Lettura locale.** Le mappe a schermo usano 8 bit e la mediana di una zona fino a 7 × 7 pixel. Entrambe le stampe sono mostrate rispetto ai riferimenti di v0. Il blu è indicativo. Le letture locali risentono di sfocatura, risoluzione e allineamento.

## Verifica

I quaderni sono stati provati su Print Lab 0.2.0, commit `b66b15f`. Per ripetere il calcolo dalla radice del progetto con Python 3.12 o successivo, prepara l'ambiente e avvia il [prototipo](prototipo/printlab_studio.py).

```sh
uv sync --locked
uv run --frozen proposals/0001-ritratti/prototipo/printlab_studio.py
```

Il primo comando può scaricare le dipendenze. Il secondo usa il campione di Matplotlib già installato. Per la prova di Lange, scarica la [copia di studio in JPEG](https://raw.githubusercontent.com/usv240/trueprint/f04ae54c00ac7db488dbc78bb769a622ed93fe58/assets/samples/migrant_mother.jpg) fuori dal repository e indica il percorso locale.

```sh
uv run --frozen proposals/0001-ritratti/prototipo/printlab_studio.py "$HOME/Downloads/migrant_mother.jpg"
```

Il prototipo riconosce il ritaglio esatto di Lange tramite SHA-256. Un'altra immagine, anche una scansione diversa dello stesso soggetto, attiva l'esplorazione libera senza i punti preimpostati. La versione originale del quaderno 01 è conservata integralmente. Il [modello condiviso](prototipo/quaderno.html) rigenera gli stessi dati con il supporto per entrambi i ritratti.

Ogni esecuzione scrive in una nuova sottocartella di `~/printlab-studio/`. Con `--uscita` si può scegliere la cartella di base. Servono circa 550 MB temporanei più lo spazio per le copie della foto. Con `--conserva` restano anche i TIFF, i report e le copie della foto. Il quaderno incorpora mappe riconoscibili dell'immagine. Tieni fuori da Git i risultati ottenuti con fotografie personali.

Per controllare il risultato, verifica i quattro esiti della tabella, il gradino 12 in entrambi i quaderni e la distanza A-B nello scenario stabile. La verifica di un profilo per una stampa reale richiede prove sulla propria catena.

### Fotografie e fonti

- **Grace Hopper.** James S. Davis, U.S. Navy. Il campione `grace_hopper.jpg` di Matplotlib misura 512 × 600 pixel. [Scheda, attribuzione e immagine più grande](https://commons.wikimedia.org/wiki/File:Commodore_Grace_M._Hopper,_USN_\(covered\).jpg).
- **Migrant Mother.** Dorothea Lange, Nipomo, 1936. [Library of Congress, fsa.8b29516](https://www.loc.gov/resource/fsa.8b29516/) e [scansione ad alta risoluzione](https://commons.wikimedia.org/wiki/File:Migrant_Mother_\(LOC_fsa.8b29516\).jpg). La [copia di studio](https://github.com/usv240/trueprint/blob/f04ae54c00ac7db488dbc78bb769a622ed93fe58/assets/samples/migrant_mother.jpg) in grigio misura 1.280 × 1.664 pixel e ha SHA-256 `81e9aebdfecc1e8e541f0df36b366aef5678dc2a7fa2b3999257cea1bd4d4a21`.

Le schede di Wikimedia Commons indicano il pubblico dominio negli Stati Uniti per le due fotografie. I quaderni includono le mappe tonali ricavate da copie pubbliche. Il progetto non include i JPEG originali né fotografie o misure personali.
