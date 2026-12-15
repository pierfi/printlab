# R-03 - Marker ArUco su pellicola e cianotipia

Stato: chiusa per M2 e M3 (benchmark sintetico); conferma su scansione reale dopo la visita 2 · 13/12/2026 · M2, M3

Teoria: [`docs/teoria/04-marker-e-geometria.md`](../teoria/04-marker-e-geometria.md).

## Fatti verificati

- OpenCV 5.1 (`opencv-python-headless`): `cv2.aruco.ArucoDetector`, `DetectorParameters`, `getPredefinedDictionary`, `generateImageMarker` sono nel modulo principale; `opencv-contrib` non serve ([documentazione OpenCV, *Detection of ArUco Markers*](https://docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html)).
- Benchmark [`scripts/r03_aruco_benchmark.py`](scripts/r03_aruco_benchmark.py), dizionario `DICT_4X4_50`, caso duro (sfocatura di contatto 0,25 mm, toni lineari 0,45-0,80 nel canale rosso, gamma 1,8-2,4, texture 4 %, rumore 3 %, rotazione ±5°, scala ±10 %, 40 prove per lato):

  | lato (mm) | rilevatore di default | pre-elaborazione |
  |---|---|---|
  | 4 | 3/40 | 9/40 |
  | 6 | 0/40 | 29/40 |
  | 8-20 | 0/40 | 40/40 |

  Pre-elaborazione: filtro gaussiano σ = 2 px a 600 dpi (≈ 0,085 mm), stiramento del contrasto ai percentili 0,5-99,5 %, `adaptiveThreshConstant = 3`, `CORNER_REFINE_SUBPIX`. Il default (costante 7) fallisce perché il contrasto del blu nel rosso può ridursi a ~50 livelli su 8 bit.
- Immagini speculari: 46 ID su 50 non vengono decodificati come nessun marker; gli ID 0-3 sono tra questi.

## Decisione

Marker `DICT_4X4_50`, ID 0-3 agli angoli (0 in alto a sinistra, poi in senso orario), lato **20 mm**, zona di rispetto bianca ≥ 5 mm. Pellicola capovolta = nessun marker letto direttamente, tutti e quattro letti sull'immagine ribaltata. Parametri di rilevamento sopra, da usare in M3.

## M3

- Collaudo sul simulatore con 200 scansioni a circa 200 dpi: rotazione ±5°, scala ±10 %, prospettiva lieve, gamma 1,8-2,4, rumore, grana, polvere, una scansione su dieci capovolta. Il foglio è stato trovato 200 volte su 200 ([`tests/e2e/test_measure_virtual_lab.py`](../../tests/e2e/test_measure_virtual_lab.py)).
- Pellicola capovolta: gli angoli trovati sull'immagine ribaltata vanno riportati alle coordinate dell'immagine originale prima di calcolare l'omografia. Senza questo passaggio le zone si misurerebbero nel posto sbagliato.
- Fallback manuale: i centri dei 4 marker, con omografia esatta su 4 punti (MATH §3.1).

## Da chiedere all'utente / al laboratorio

Dopo la visita 2: una scansione reale per confermare.
