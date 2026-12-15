# 2 · Misurare una stampa

## Riflettanza e densità

Una stampa si descrive con la **riflettanza** `R` (frazione di luce riflessa, 0-1) o con la **densità di riflessione**

```
D = −log10(R)        D = 0 → riflette tutto;  D = 1 → riflette il 10 %;  D = 2 → l'1 %
```

La densità è la grandezza classica della sensitometria: le curve caratteristiche dei materiali fotografici si tracciano in densità contro logaritmo dell'esposizione, e su questa scala la risposta tende a essere più regolare. La percezione però non è né lineare in `R` né in `D`: lo è approssimativamente in **`L*`** (CIE 1976), che vale `L* = 116 (Y/Yₙ)^(1/3) − 16` (per `Y/Yₙ > 0,0089`; `Y` è la luminanza relativa, `Yₙ` quella del bianco di riferimento) e distribuisce i grigi in passi percepiti come uguali.

## Che cosa contiene una scansione

Uno scanner misura la luce riflessa, ma il file **non** contiene la riflettanza lineare: i valori sono quasi sempre **codificati in gamma** (`v ≈ R^(1/γ)`, γ ≈ 1,8-2,4) per usare bene i livelli disponibili. Senza un riferimento noto (una scala di grigi di densità certificate scansionata insieme alla stampa) non si conosce la codifica esatta. Ne seguono due fatti:

- una correzione stimata e applicata **nello stesso spazio** funziona lo stesso, perché la catena di Print Lab richiede solo la monotonia della misura;
- l'aggettivo "lineare" dell'obiettivo `g(p) = p` dipende dallo spazio: lineare nel valore codificato non è lineare in `D` né in `L*`. Per confrontare con la letteratura (densità) o lavorare percettivamente (`L*`) bisogna prima linearizzare lo scanner.

## Perché il canale rosso

Il blu di Prussia assorbe fortemente il rosso e l'arancio (massimo di assorbimento intorno a 700 nm) e riflette il blu. Nel canale **rosso** della scansione la differenza tra carta bianca e blu pieno è quindi la più ampia: più livelli tra Dmax e bianco significano più gradini distinguibili sopra il rumore. Per processi neutri o caldi (platino-palladio, Van Dyke) nessun canale domina, e si usa una luminanza `0,2126 R + 0,7152 G + 0,0722 B` calcolata su valori linearizzati.

## Normalizzazione

Ogni stampa ha un suo bianco carta e un suo Dmax. Per confrontare stampe diverse si porta la misura grezza `m` a un tono `y` in `[0, 1]` con due riferimenti nello stesso foglio:

```
y = (m − m_Dmax) / (m_paper − m_Dmax)
```

`m_Dmax` è il blu ottenuto attraverso la pellicola trasparente (`REF_DMAX`); `m_paper` è il bianco della carta **non esposta**, cioè il riquadro coperto da un cartoncino durante l'esposizione (`REF_PAPER`). Il quadrato `REF_INK` (inchiostro massimo) misura invece il bianco **ottenuto** attraverso la pellicola: se è sensibilmente sotto `m_paper`, l'inchiostro lascia passare troppo UV.

## Misurare una zona: mediana e MAD

Una zona uniforme scansionata contiene rumore, granulosità della carta, polvere e fibre. La media ne è influenzata; la **mediana** no, finché i pixel anomali sono meno della metà. La dispersione si stima con la **MAD** (deviazione assoluta mediana): `s = 1,4826 · mediana(|x − mediana(x)|)`, che per un rumore gaussiano coincide con la deviazione standard ma non si lascia trascinare dai granelli di polvere. Si misura solo la parte centrale della zona (60 % del lato) per stare lontani dai bordi, dove la diffusione della luce mescola le zone vicine.

La robustezza ha un limite preciso, il **punto di rottura**: mediana e MAD resistono finché i pixel anomali sono meno della metà, e fino a quel punto *non li vedono*. Un graffio che attraversa il 10 % della zona lascia `s` quasi uguale. Per accorgersene serve un'altra statistica: la frazione di pixel lontani dalla mediana più di 5 volte `s`. Con rumore gaussiano questa frazione è circa 6 su 10 milioni; se supera il 2 %, nella zona c'è qualcosa che non è rumore. Mediana e MAD danno il valore, la frazione di pixel anomali dice se c'è qualcosa da controllare.

Ogni lettura riceve un peso inversamente proporzionale alla sua varianza, `w = n / max(s², s_floor²)`, dove `n` è il numero di pixel. Il pavimento `s_floor` (l'errore di quantizzazione di una scansione a 8 bit, `1/(255·√12)`) evita che una zona perfettamente liscia riceva peso infinito.

## Linearizzare lo scanner

Senza un riferimento, l'ipotesi più ragionevole sulla codifica di una scansione è quella standard, **sRGB**: lineare vicino al nero, poi una potenza 2,4:

```
v ≤ 0,04045:  R = v / 12,92          altrimenti:  R = ((v + 0,055) / 1,055)^2,4
```

È un'ipotesi, non una misura: lo scanner del laboratorio può avere una curva diversa. Per il fit nel canale rosso non importa, perché basta la monotonia. Per la densità e per `L*` invece l'errore della linearizzazione finisce tutto nei numeri. Per questo Print Lab le calcola solo su richiesta esplicita, fino a quando una scala di grigi di densità note, scansionata insieme alla stampa, permetterà di misurare la curva vera dello scanner.

## Nel codice

- Normalizzazione e pesi: [`core/tonal.py`](../../src/printlab/core/tonal.py) (`normalize`, `patch_weight`).
- Rumore e gradini separabili: [`core/metrics.py`](../../src/printlab/core/metrics.py).
- Zona centrale, mediana, MAD, pixel anomali: [`measure/sample.py`](../../src/printlab/measure/sample.py).
- Spazi di misura e linearizzazione: [`measure/spaces.py`](../../src/printlab/measure/spaces.py).
