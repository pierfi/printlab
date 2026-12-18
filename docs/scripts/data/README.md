# Dati delle figure

Solo immagini di pubblico dominio, mai foto o misure dell'utente.

## `migrant-mother.png`

- **Foto**: Dorothea Lange, *Destitute pea pickers in California. Mother of seven children. Age thirty-two. Nipomo, California*, marzo 1936, Farm Security Administration.
- **Fonte**: Library of Congress, Prints & Photographs Division, [fsa.8b29516](https://www.loc.gov/resource/fsa.8b29516/), "no known restrictions on publication". Opera di un'agenzia federale, di pubblico dominio negli Stati Uniti.
- **File di partenza**: il TIFF d'archivio `8b29516u.tif` (scala di grigi, 8 bit, 6849 × 8539 px, nessun profilo ICC), SHA-256 `c3e54abe0d8b9e845b0f15b15fd7dfccf841ef7795834dbabec5bac4b8be29b3`. Non è nel repository.
- **Lavorazione**: [`migrant_mother_source.py`](../migrant_mother_source.py) controlla lo SHA-256, toglie il bordo nero della pellicola e le sue scritte (righe 220-8185, colonne 350-6470), riduce a 600 px di larghezza in luce lineare (MATH §13.4) e salva in PNG a 8 bit in grigio (600 × 781 px).

Usata da [`photo_figures.py`](../photo_figures.py) per il capitolo 12 della teoria.
