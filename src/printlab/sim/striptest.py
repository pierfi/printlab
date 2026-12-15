"""Virtual strip test and phone photo (R-07, R-17): for the ``basetime`` tests and figures.

The print: density above the paper ``D(t) = D_inf (1 - exp(-t / tau))`` in the red, or a
long-tail logarithmic variant; incomplete reoxidation right after the wash; coating noise in
blocks; paper texture; the penumbra of the card. The photo (R-17, "Impatto"): illumination
gradient, residual vignetting, auto exposure, grey-world white balance, optional local tone
mapping, sRGB encoding, light unsharp mask, signal-dependent noise, 8 bit, JPEG q85 in memory
with camera EXIF (optionally the HDR flags).

Not physically exact: it exists to provoke, or avoid, each diagnosis of ``basetime``.
Deterministic: every random draw comes from the generator passed in.
"""

import io
from dataclasses import dataclass, field, replace
from typing import Final, Literal

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import ExifTags, Image
from scipy.ndimage import gaussian_filter

from printlab.calibrate.basetime import DELTA_FLOOR, Direction, EdgeSide, PaperSide, base_index
from printlab.core.color import REC709, linear_to_srgb

F64 = NDArray[np.float64]

SEED: Final = 20261215
PAPER_RGB: Final = (0.85, 0.84, 0.78)
"""Linear reflectance of the bare paper (watercolour paper, slightly warm)."""
DENSITY_RATIO: Final = (1.0, 0.6, 0.25)
"""Density of each channel relative to the red: Prussian blue absorbs red, reflects blue."""
TABLE: Final = 0.06
"""Linear reflectance of the dark table around the strips (cropped away by the user)."""
SOLARIZE_AFTER_MIN: Final = 6.0
SOLARIZE_RATE: Final = 0.12
"""Density per minute beyond ``SOLARIZE_AFTER_MIN`` still in the reduced (white) form at the
wash; it comes back with oxidation (R-07, simulator section)."""
RECOVERY: Final = ((0.0, 0.5), (24.0, 0.95), (120.0, 0.99))
"""Reoxidation ``rho(hours)``: 0.95 in a day, 0.99 in five days (Ware); 0.5 at the wash
(hypothesis, R-07). Interpolated linearly in ``log10(1 - rho)``."""


@dataclass(frozen=True)
class StripTest:
    """The print: one coated sheet, strips exposed for ``times_min``, one band never exposed."""

    times_min: tuple[float, ...] = (2, 4, 7, 10, 13, 16)
    model: Literal["exp", "log"] = "exp"
    d_inf: float = 1.2
    tau_min: float = 3.0
    log_k_per_min: float = 1.0
    log_t_sat_min: float = 10.0
    hours_since_wash: float = 48.0
    peroxide: bool = False
    paper: PaperSide = "first"
    direction: Direction = "horizontal"
    paper_edge: EdgeSide | None = None
    edge_fraction: float = 0.15
    band_px: int = 140
    length_px: int = 520
    jitter: float = 0.0
    """Band edges displaced alternately by this fraction of the band width (uneven cutting)."""
    coating_sigma: float = 0.01
    """Std of the coating, in density, in blocks of ``coating_block_px``."""
    coating_block_px: int = 24
    grain: float = 0.012
    """Relative std of the paper texture."""
    margin_px: int = 0
    """Dark table around the strips: the user crops it away (``--crop``)."""

    @property
    def times_s(self) -> tuple[float, ...]:
        return tuple(60.0 * t for t in self.times_min)


def final_density(t_min: F64, test: StripTest) -> F64:
    """Density above the paper, red, once fully reoxidized and dry."""
    t = np.asarray(t_min, dtype=np.float64)
    if test.model == "exp":
        return np.asarray(test.d_inf * (1 - np.exp(-t / test.tau_min)), dtype=np.float64)
    k = test.log_k_per_min
    tail = np.log10(1 + k * t) / np.log10(1 + k * test.log_t_sat_min)
    return np.asarray(test.d_inf * np.minimum(1.0, tail), dtype=np.float64)


def reoxidation(hours: float, peroxide: bool) -> float:
    """Fraction ``rho`` of the reduced blue already back; peroxide gives it at once."""
    if peroxide:
        return 1.0
    h, r = zip(*RECOVERY, strict=True)
    log_rest = np.interp(hours, h, np.log10(1 - np.array(r)))
    return float(1 - 10**log_rest)


def print_density(t_min: F64, test: StripTest) -> F64:
    """Density at the time of the photo: ``D(t) - s max(0, t - t_s) (1 - rho)`` (R-07)."""
    t = np.asarray(t_min, dtype=np.float64)
    rest = 1 - reoxidation(test.hours_since_wash, test.peroxide)
    loss = SOLARIZE_RATE * np.maximum(0.0, t - SOLARIZE_AFTER_MIN) * rest
    return np.maximum(final_density(t, test) - loss, 0.0)


def _smooth_noise(shape: tuple[int, int], sigma_px: float, rng: np.random.Generator) -> F64:
    f = rng.standard_normal(shape)
    if sigma_px > 0.3:
        f = gaussian_filter(f, sigma_px)
    return f / max(float(f.std()), 1e-9)


@dataclass(frozen=True)
class StripPrint:
    reflectance: F64
    """Linear RGB reflectance ``(H, W, 3)`` as photographed (margins included)."""
    crop: tuple[int, int, int, int]
    """The strip area ``(x, y, w, h)`` in the image."""
    edges: tuple[int, ...]
    """Band edges along the band axis, inside the strip area."""
    band_density: tuple[float, ...]
    """Red density of each band at the time of the photo, band order."""
    times_s: tuple[float, ...]


def strip_print(test: StripTest, rng: np.random.Generator) -> StripPrint:
    n = len(test.times_min) + 1
    paper_band = 0 if test.paper == "first" else n - 1
    w = test.band_px
    across, length = n * w, test.length_px
    edges = [0]
    for j in range(1, n):
        sign = 1 if j % 2 else -1
        edges.append(round(j * w + sign * test.jitter * w))
    edges.append(across)
    t = list(test.times_min)
    band_t = [*t[:paper_band], 0.0, *t[paper_band:]]
    dens = print_density(np.array(band_t), test)
    dens[paper_band] = 0.0
    density = np.zeros((length, across))
    for k in range(n):
        density[:, edges[k] : edges[k + 1]] = dens[k]
    if test.paper_edge is not None:
        e = round(test.edge_fraction * length)
        if test.paper_edge == "start":
            density[:e, :] = 0.0
        else:
            density[length - e :, :] = 0.0
    if test.coating_sigma > 0:
        gy = max(1, length // test.coating_block_px)
        gx = max(1, across // test.coating_block_px)
        grid = rng.standard_normal((gy, gx)) * test.coating_sigma
        coat = cv2.resize(grid, (across, length), interpolation=cv2.INTER_LINEAR)
        density = np.where(density > 0, density + coat, density)
    density = gaussian_filter(np.maximum(density, 0.0), 1.5)  # penumbra of the card
    refl = np.empty((length, across, 3))
    for c in range(3):
        refl[:, :, c] = PAPER_RGB[c] * 10 ** (-DENSITY_RATIO[c] * density)
    if test.grain > 0:
        refl *= 1 + test.grain * _smooth_noise((length, across), 1.2, rng)[..., None]
    if test.direction == "vertical":
        refl = np.swapaxes(refl, 0, 1)
    h, w_img = refl.shape[:2]
    m = test.margin_px
    full = np.full((h + 2 * m, w_img + 2 * m, 3), TABLE)
    full[m : m + h, m : m + w_img] = refl
    return StripPrint(
        reflectance=np.clip(full, 0.0, 1.0),
        crop=(m, m, w_img, h),
        edges=tuple(edges),
        band_density=tuple(float(v) for v in dens),
        times_s=test.times_s,
    )


@dataclass(frozen=True)
class PhoneCamera:
    gradient: float = 0.0
    """Relative change of the light from one side of the frame to the other."""
    gradient_axis: Literal["x", "y"] = "x"
    vignetting: float = 0.03
    """Residual vignetting ``V = 1 - v r^2``, ``r`` = 1 at the corners (R-17: 0.02-0.06)."""
    illuminant: tuple[float, float, float] = (1.0, 0.96, 0.88)
    ae_target: float = 0.18
    ev: float = 1.0
    """Exposure compensation (gain on top of the auto exposure)."""
    awb: bool = True
    ltm: float = 0.0
    """Local tone mapping strength ``1 - c``: the large-scale log luminance is scaled by ``c``."""
    ltm_sigma: float = 0.08
    """Size of the tone-mapping base, as a fraction of the larger side."""
    sharpen: float = 0.3
    noise_a: float = 4e-5
    noise_b: float = 4e-6
    glare_band: int | None = None
    """Band (index in band order) with a specular reflection."""
    glare_strength: float = 1.2
    output: Literal["jpeg", "tiff16"] = "jpeg"
    quality: int = 85
    hdr_exif: bool = False


@dataclass(frozen=True)
class SimPhoto:
    pixels: NDArray[np.uint8] | NDArray[np.uint16]
    """What the file stores (before JPEG compression for a JPEG)."""
    jpeg: bytes | None
    crop: tuple[int, int, int, int]
    times_s: tuple[float, ...]
    ideal_d: tuple[float, ...]
    """``d`` of the strips in time order for an ideal photo (same exposure, uniform light, no
    noise, no tone mapping): the ground truth of the criterion."""
    expected_tbase_s: float

    @property
    def suffix(self) -> str:
        return ".jpg" if self.jpeg is not None else ".tif"

    def decoded(self) -> NDArray[np.float64]:
        """Encoded values in ``[0, 1]`` as a reader gets them from the file."""
        if self.jpeg is not None:
            with Image.open(io.BytesIO(self.jpeg)) as im:
                return np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0
        full = 65535.0 if self.pixels.dtype == np.uint16 else 255.0
        return np.asarray(self.pixels, dtype=np.float64) / full

    def cropped(self) -> NDArray[np.float64]:
        x, y, w, h = self.crop
        return self.decoded()[y : y + h, x : x + w]


def camera_exif(hdr: bool) -> Image.Exif:
    """EXIF of a phone JPEG: camera tags, plus ``CustomRendered``/``CompositeImage`` for HDR."""
    exif = Image.Exif()
    exif[0x010F] = "Print Lab"
    exif[0x0110] = "telefono simulato"
    sub = exif.get_ifd(ExifTags.IFD.Exif)
    sub[0x829A] = 1 / 120  # ExposureTime
    sub[0x829D] = 1.8  # FNumber
    sub[0x8827] = 64  # ISO
    sub[0x920A] = 4.2  # FocalLength
    if hdr:
        sub[0xA401] = 2  # CustomRendered: HDR
        sub[0xA460] = 2  # CompositeImage
    return exif


def _glare(shape: tuple[int, int], sp: StripPrint, test: StripTest, band: int) -> F64:
    """A soft specular spot in the middle of a band."""
    x0, y0 = sp.crop[:2]
    e0, e1 = sp.edges[band], sp.edges[band + 1]
    centre_across, centre_len = (e0 + e1) / 2, test.length_px / 2
    if test.direction == "horizontal":
        cx, cy = x0 + centre_across, y0 + centre_len
    else:
        cx, cy = x0 + centre_len, y0 + centre_across
    yy, xx = np.mgrid[0 : shape[0], 0 : shape[1]]
    r = 0.22 * (e1 - e0)
    return np.asarray(np.exp(-((((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r**2)) ** 2)), np.float64)


def photograph(
    sp: StripPrint, test: StripTest, camera: PhoneCamera, rng: np.random.Generator
) -> SimPhoto:
    refl = sp.reflectance
    h, w = refl.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    pos = (xx - w / 2) / w if camera.gradient_axis == "x" else (yy - h / 2) / h
    light = 1 + camera.gradient * pos
    r2 = ((xx - w / 2) ** 2 + (yy - h / 2) ** 2) / ((w / 2) ** 2 + (h / 2) ** 2)
    light = light * (1 - camera.vignetting * r2)
    rad = refl * light[..., None] * np.asarray(camera.illuminant)
    if camera.glare_band is not None:
        rad += camera.glare_strength * _glare((h, w), sp, test, camera.glare_band)[..., None]
    lum = rad @ np.asarray(REC709)
    gain = camera.ev * camera.ae_target / float(lum.mean())
    awb = np.ones(3)
    if camera.awb:
        means = rad.reshape(-1, 3).mean(axis=0)
        awb = means[1] / means
    lin = rad * gain * awb
    scale_red = gain * awb[0] * camera.illuminant[0]
    if camera.ltm > 0:
        y = np.maximum(lin @ np.asarray(REC709), 1e-4)
        log_y = np.log(y)
        base = gaussian_filter(log_y, camera.ltm_sigma * max(h, w))
        new = (1 - camera.ltm) * base + (log_y - base) + camera.ltm * float(base.mean())
        lin = lin * np.exp(new - log_y)[..., None]
    enc = linear_to_srgb(np.clip(lin, 0.0, 1.0))
    if camera.sharpen > 0:
        blur = np.stack([gaussian_filter(enc[:, :, c], 1.2) for c in range(3)], axis=2)
        enc = enc + camera.sharpen * (enc - blur)
    enc = enc + rng.standard_normal(enc.shape) * np.sqrt(
        camera.noise_a * np.clip(enc, 0, 1) + camera.noise_b
    )
    enc = np.clip(enc, 0.0, 1.0)

    # ground truth: the same exposure of the red, ideal photo
    t_order = np.argsort(sp.times_s)
    n = len(sp.band_density)
    paper_band = 0 if test.paper == "first" else n - 1
    strip_dens = np.array([sp.band_density[k] for k in range(n) if k != paper_band])
    paper_lin = min(1.0, scale_red * PAPER_RGB[0])
    strips_lin = np.minimum(1.0, scale_red * PAPER_RGB[0] * 10 ** (-strip_dens))
    ideal = 1 - linear_to_srgb(strips_lin) / float(linear_to_srgb(np.array([paper_lin]))[0])
    ideal_d = ideal[t_order]
    expected = float(np.array(sp.times_s)[t_order][base_index(ideal_d, DELTA_FLOOR)])

    if camera.output == "tiff16":
        px16 = np.round(enc * 65535).astype(np.uint16)
        return SimPhoto(px16, None, sp.crop, sp.times_s, tuple(ideal_d.tolist()), expected)
    px8 = np.round(enc * 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(px8).save(
        buf, format="JPEG", quality=camera.quality, exif=camera_exif(camera.hdr_exif)
    )
    return SimPhoto(px8, buf.getvalue(), sp.crop, sp.times_s, tuple(ideal_d.tolist()), expected)


@dataclass(frozen=True)
class StripScenario:
    name: str
    test: StripTest = field(default_factory=StripTest)
    camera: PhoneCamera = field(default_factory=PhoneCamera)
    description_it: str = ""


_T = StripTest()
_C = PhoneCamera()


def _s(name: str, description: str, **changes: object) -> StripScenario:
    test_fields = {k: v for k, v in changes.items() if k in StripTest.__dataclass_fields__}
    cam_fields = {k: v for k, v in changes.items() if k in PhoneCamera.__dataclass_fields__}
    return StripScenario(
        name,
        replace(_T, **test_fields),  # type: ignore[arg-type]
        replace(_C, **cam_fields),  # type: ignore[arg-type]
        description,
    )


SCENARIOS: Final = {
    s.name: s
    for s in (
        _s("clean", "foto pulita, 48 h dopo il lavaggio: nessun avviso, tempo base giusto"),
        _s("clean-edge", "come clean, con il margine coperto in testa", paper_edge="start"),
        _s(
            "vertical",
            "strisce dall'alto in basso, carta in fondo, margine a destra",
            direction="vertical",
            paper="last",
            paper_edge="end",
        ),
        _s("tiff16", "foto sviluppata in TIFF 16 bit", output="tiff16"),
        _s("too-short", "tempi troppo corti: il massimo non arriva", times_min=(1, 2, 3, 4, 5)),
        _s(
            "too-long",
            "tempi troppo lunghi: già la prima striscia è al massimo",
            times_min=(12, 15, 18, 21, 24),
        ),
        _s(
            "uneven",
            "luce che cala del 12% attraverso la foto, con margine coperto",
            gradient=-0.12,
            paper_edge="start",
        ),
        _s(
            "uneven-no-edge",
            "la stessa luce, senza margine coperto: il gradiente non si vede",
            gradient=-0.12,
        ),
        _s("clipped", "esposizione troppo alta: carta bruciata", ev=2.6),
        _s("dark", "esposizione troppo bassa", ev=0.1),
        _s("hdr-exif", "il telefono dichiara HDR nell'EXIF", hdr_exif=True),
        _s(
            "strong-ltm",
            "tone mapping locale forte (HDR non dichiarato), con margine coperto",
            ltm=0.6,
            paper_edge="start",
        ),
        _s(
            "strong-ltm-no-edge",
            "lo stesso tone mapping senza margine coperto: il tempo base si sposta",
            ltm=0.6,
        ),
        _s(
            "early-photo",
            "foto 1 h dopo il lavaggio, senza perossido: il blu non è ancora tornato",
            hours_since_wash=1.0,
        ),
        _s(
            "early-peroxide",
            "foto 1 h dopo il lavaggio con bagno di perossido",
            hours_since_wash=1.0,
            peroxide=True,
        ),
        _s("long-tail", "modello logaritmico con coda lunga", model="log"),
        _s("glare", "riflesso speculare su una striscia", glare_band=4),
        _s(
            "noisy",
            "stesura molto irregolare",
            coating_sigma=0.2,
            coating_block_px=60,
        ),
        _s("small", "foto da lontano: zone di lettura piccole", band_px=30, length_px=110),
        _s("jitter", "strisce tagliate un po' storte: i bordi si trovano", jitter=0.1),
        _s("geometry", "strisce molto diverse dalle bande uguali", jitter=0.3),
    )
}


def simulate_photo(scenario: str | StripScenario, rng: np.random.Generator) -> SimPhoto:
    """Print and photograph a named scenario (or a custom one)."""
    sc = SCENARIOS[scenario] if isinstance(scenario, str) else scenario
    sp = strip_print(sc.test, rng)
    return photograph(sp, sc.test, sc.camera, rng)
