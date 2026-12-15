# R-15 - Font ed etichette

Stato: chiusa · 13/12/2026 · M2

## Fatti verificati

- DejaVu Sans 2.37 (`DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`): licenza Bitstream Vera, ridistribuibile con il testo della licenza, modifiche solo rinominando il font ([dejavu-fonts.github.io](https://dejavu-fonts.github.io/)). Copiati in `src/printlab/assets/fonts/` con `LICENSE-DejaVu.txt`.
- Pillow disegna testo senza antialias con `ImageDraw.fontmode = "1"`: i pixel sono solo 0 o 1, come richiesto per scritte e marker (MATH §2.2).

## Decisione

Font incluso nel pacchetto (rendering identico su ogni macchina, quindi file deterministici). Testo binario, altezza minima delle maiuscole 2 mm (≈ 28 px a 360 ppi); la R di controllo è alta 30 mm.
