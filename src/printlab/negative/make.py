"""``printlab negative``: a photo → a negative TIFF for the lab plus its manifest (PLAN M5).

The photo is only read; outputs never overwrite it, and existing outputs only with ``force``.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from printlab.io.hashing import sha256_file
from printlab.io.images import ImageReadError, read_photo, write_tiff
from printlab.model.negative import MonoConversion, NegativeManifest, ProfileRef, SourcePhoto
from printlab.model.profile import ProfileStatus
from printlab.negative.canvas import NegativeSpec, build_negative
from printlab.negative.mono import Weights, to_mono
from printlab.profiles import LoadedProfile
from printlab.version import __version__


class NegativeError(Exception):
    """A problem the user can fix; the message is in Italian."""


@dataclass(frozen=True)
class NegativeOutputs:
    tiff: Path
    manifest_path: Path
    manifest: NegativeManifest


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")
    return stem or "foto"


def make_negative(
    photo_path: Path,
    *,
    out_dir: Path,
    box_mm: tuple[float, float],
    profile: LoadedProfile | None,
    fit: Literal["fit", "fill"] = "fit",
    ppi: int = 360,
    bits: Literal[8, 16] = 16,
    mode: Literal["gray", "rgb"] = "gray",
    weights: Weights | None = None,
    max_pixels: int,
    day: date | None = None,
    force: bool = False,
) -> NegativeOutputs:
    try:
        photo = read_photo(photo_path, max_pixels)
        mono = to_mono(photo, weights)
    except ImageReadError as exc:
        raise NegativeError(str(exc)) from exc
    except ValueError as exc:  # mixer weights
        raise NegativeError(str(exc)) from exc
    source_sha = sha256_file(photo_path)
    prof = profile.profile if profile is not None else None
    try:
        spec = NegativeSpec(
            box_mm=box_mm,
            created=day or date.today(),
            tool_version=__version__,
            source_name=photo_path.name,
            source_sha256=source_sha,
            fit=fit,
            ppi=ppi,
            bits=bits,
            mode=mode,
            profile_id=None if prof is None else prof.id,
            profile_status=None if prof is None else prof.status.value,
        )
        neg = build_negative(mono, spec, lut=None if prof is None else prof.correction())
    except ValueError as exc:
        raise NegativeError(str(exc)) from exc

    warnings = list(mono.color.warnings) + neg.warnings
    if prof is None:
        warnings.append("Nessuna curva applicata: negativo di prova, non calibrato.")
    elif prof.status != ProfileStatus.ACCEPTED:
        warnings.append(
            f"Il profilo {prof.id} è '{prof.status.value}': non è ancora verificato con una stampa "
            "(passi 7-9 del flusso)."
        )
    if bits == 8:
        warnings.append("File a 8 bit: retinatura ordinata (dithering) annotata nel manifest.")

    g = neg.geometry
    w_mm, h_mm = round(g.image.w_mm), round(g.image.h_mm)
    curve = prof.id if prof is not None else "nocurve"
    stem = f"{_safe_stem(photo_path.stem)}_{curve}_{w_mm}x{h_mm}mm_{ppi}ppi"
    tiff = out_dir / f"{stem}_MIRRORED.tif"
    manifest_path = out_dir / f"{stem}.negative.json"
    if tiff.resolve() == photo_path.resolve():
        raise NegativeError("il negativo sovrascriverebbe la foto di partenza: cambia --out")
    if not force and (tiff.exists() or manifest_path.exists()):
        raise NegativeError(f"{tiff} esiste già: usa --force per rigenerarlo.")

    out_dir.mkdir(parents=True, exist_ok=True)
    write_tiff(
        tiff,
        neg.codes,
        ppi,
        description=f"Print Lab negativo {stem} #{source_sha[:8]}",
        software=f"Print Lab {__version__}",
    )
    manifest = NegativeManifest(
        negative_id=stem,
        created=datetime.now().astimezone().replace(microsecond=0),
        printed_date=spec.created,
        tool_version=__version__,
        source=SourcePhoto(
            name=photo_path.name,
            sha256=source_sha,
            format=photo.format,
            bits=photo.bits,
            channels=photo.channels,
            stored_px=photo.stored_size,
            orientation=photo.orientation if 1 <= photo.orientation <= 8 else 1,
            ppi=photo.ppi,
        ),
        mono=MonoConversion(
            color_model=mono.color.model, profile=mono.color.profile, weights=mono.color.weights
        ),
        geometry=g,
        profile=None
        if profile is None
        else ProfileRef(
            id=profile.profile.id,
            status=profile.profile.status,
            sha256=profile.sha256,
            path=str(profile.path),
        ),
        file=neg.file.model_copy(update={"filename": tiff.name}),
        tiff_sha256=sha256_file(tiff),
        control_strip=neg.control_strip,
        warnings=warnings,
    )
    manifest_path.write_text(manifest.to_json(), encoding="utf-8")
    return NegativeOutputs(tiff, manifest_path, manifest)
