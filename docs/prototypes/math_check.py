"""Prototipo numerico per validare la matematica del piano.

Simula una catena 'stampa a contatto' con risposta a S + plateau, misura 21 gradini
con rumore, stima la curva (PAVA + PCHIP), la inverte, la compone su due iterazioni
e misura l'errore. Serve solo a verificare che le formule del piano siano corrette.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator

rng = np.random.default_rng(42)

# Convenzioni: p in [0,1] valore del POSITIVO (0 = nero = blu pieno, 1 = bianco carta)
# y in [0,1] tono misurato normalizzato (0 = Dmax, 1 = bianco carta)


def chain_true(p):
    """Risposta 'vera' della catena: S-curve con plateau verso il blu (p piccoli)."""
    s = 1 / (1 + np.exp(-9 * (p - 0.55)))
    s0, s1 = 1 / (1 + np.exp(9 * 0.55)), 1 / (1 + np.exp(-9 * 0.45))
    y = (s - s0) / (s1 - s0)
    return np.clip(y * 1.08 - 0.08, 0, 1)  # le prime zone saturano a Dmax -> plateau


def measure(p_codes, correction=None, noise=0.006):
    p_eff = p_codes if correction is None else correction(p_codes)
    return np.clip(chain_true(p_eff) + rng.normal(0, noise, p_codes.shape), 0, 1)


def pava(y, w=None):
    """Pool Adjacent Violators: regressione isotonica crescente."""
    y = np.asarray(y, float)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    blocks = [[y[i], w[i], 1] for i in range(len(y))]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            v2, w2, n2 = out.pop()
            v1, w1, n1 = out.pop()
            out.append([(v1 * w1 + v2 * w2) / (w1 + w2), w1 + w2, n1 + n2])
    res = []
    for v, _, n in out:
        res += [v] * n
    return np.array(res)


def fit_response(p, y):
    yi = pava(y)
    return PchipInterpolator(p, yi, extrapolate=False), yi


def invert(f, target, n=4096):
    """Restituisce c(p) = f^-1(target(p)) campionando f su griglia densa."""
    grid = np.linspace(0, 1, n)
    fy = f(grid)
    # rende strettamente crescente per l'interpolazione inversa (plateau -> eps)
    fy_strict = np.maximum.accumulate(fy + np.arange(n) * 1e-9)
    def c(p):
        t = np.clip(target(p), fy_strict[0], fy_strict[-1])
        return np.interp(t, fy_strict, grid)
    return c


def plateau_steps(p, y, sigma, k=2.0):
    d = np.diff(y)
    return [(round(p[i], 3), round(p[i + 1], 3)) for i in range(len(d)) if d[i] < k * sigma]


N = 21
p = np.linspace(0, 1, N)
# valori di codice rappresentabili esattamente a 8 bit
p8 = np.round(p * 255) / 255
target = lambda q: q  # obiettivo lineare nello spazio di misura

# --- iterazione 0: scala senza correzione
y0 = measure(p8)
f0, _ = fit_response(p8, y0)
print("plateau v0 (coppie di gradini con dy < 2 sigma):", plateau_steps(p8, y0, 0.006))
c1 = invert(f0, target)
err0 = y0 - target(p8)
print(f"v0  MAE={np.mean(abs(err0)):.3f}  max={np.max(abs(err0)):.3f}")

# --- iterazione 1: scala corretta con c1
y1 = measure(p8, c1)
err1 = y1 - target(p8)
print(f"v1  MAE={np.mean(abs(err1)):.3f}  max={np.max(abs(err1)):.3f}")

# --- iterazione 2: si misura la catena corretta f1(p) = f(c1(p)), c2 = f1^-1 o g,
#     correzione totale = c1(c2(p))  (prima c2, poi c1)
f1, _ = fit_response(p8, y1)
c2 = invert(f1, target)
c_tot = lambda q: c1(c2(q))
y2 = measure(p8, c_tot)
err2 = y2 - target(p8)
print(f"v2  MAE={np.mean(abs(err2)):.3f}  max={np.max(abs(err2)):.3f}")

# verifica che l'ordine sbagliato peggiori
c_wrong = lambda q: c2(c1(q))
y_w = measure(p8, c_wrong)
print(f"ordine sbagliato  MAE={np.mean(abs(y_w - target(p8))):.3f}")

# --- round-trip inversione su funzione nota strettamente monotona
g = PchipInterpolator(p, p ** 1.8)
inv = invert(g, lambda q: q)
q = np.linspace(0.02, 0.98, 50)
print("round-trip max err:", float(np.max(abs(g(inv(q)) - q))))

print("\n--- composizione: prima stima grossolana (6 gradini), poi rifinitura con 21")
p6 = np.round(np.linspace(0, 1, 6) * 255) / 255
fA, _ = fit_response(p6, measure(p6))
cA = invert(fA, target)
yA = measure(p8, cA)
print(f"dopo stima grossolana  MAE={np.mean(abs(yA - p8)):.3f} max={np.max(abs(yA - p8)):.3f}")
fB, _ = fit_response(p8, yA)
cB = invert(fB, target)
for name, c in (("giusto  c1(c2(p))", lambda q: cA(cB(q))), ("sbagliato c2(c1(p))", lambda q: cB(cA(q)))):
    yy = measure(p8, c)
    print(f"{name}: MAE={np.mean(abs(yy - p8)):.3f} max={np.max(abs(yy - p8)):.3f}")

print("\n--- livelli effettivamente usati a 8 bit dopo correzione (posterizzazione)")
lut8 = np.round(c1(np.linspace(0, 1, 256)) * 255)
print("livelli distinti usati su 256:", len(np.unique(lut8)))
