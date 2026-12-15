# R-09 - TIFF a 16 bit, risoluzione, ICC

Stato: chiusa (verifica manuale in GIMP da fare) · 13/12/2026 · M2

Teoria: [`docs/teoria/05-file-per-la-stampa.md`](../teoria/05-file-per-la-stampa.md).

## Fatti verificati (tifffile 2026.12.12, Pillow 13.0)

- `tifffile.imwrite(..., photometric="minisblack", resolution=(ppi, ppi), resolutionunit="INCH", compression=None, metadata=None)` scrive grigio 16 bit con `XResolution = YResolution = ppi`, `ResolutionUnit = 2` (pollici), senza descrizione JSON automatica né profilo ICC. Rilettura bit a bit identica.
- Pillow legge il grigio 16 bit come modo `I;16` con `dpi = (360.0, 360.0)` e valori integri.
- **Pillow legge l'RGB a 16 bit troncandolo a 8 bit** (modo `RGB`, `uint8`) senza errori: le scansioni RGB 16 bit vanno lette con `tifffile` (M3).

## Decisione

Scrittura con `tifffile`, nessuna compressione (massima compatibilità con driver e RIP), nessun ICC incorporato (stampa senza gestione colore), tag `Software` e `ImageDescription` brevi e testuali. Il test di M2 rilegge ogni file sia con `tifffile` sia con Pillow.

## Da chiedere all'utente

Aprire `CAL-01_sheet_v0_360ppi_MIRRORED.tif` in GIMP e controllare: Immagine → Dimensioni di stampa = 210 × 297 mm a 360 ppi; precisione 16 bit; nessun profilo incorporato.
