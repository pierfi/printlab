"""Finding and loading profiles by path or by id (PLAN §5.4: ``--profile``)."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from printlab.io.hashing import sha256_file
from printlab.model.profile import Profile

PROFILE_GLOBS = ("*_profile_*/profile.json", "10_paper_*/profile.json")
"""Profiles of an experiment: from fit and refine, and derived for another paper (ADR-002)."""


class ProfileError(Exception):
    """A profile that cannot be found or read; the message is in Italian."""


@dataclass(frozen=True)
class LoadedProfile:
    profile: Profile
    path: Path
    sha256: str


def load_profile(path: Path) -> LoadedProfile:
    try:
        profile = Profile.from_json(path.read_bytes())
    except OSError as exc:
        raise ProfileError(f"profilo non leggibile: {path} ({exc})") from exc
    except ValidationError as exc:
        raise ProfileError(f"{path} non è un profilo valido ({exc.error_count()} errori)") from exc
    return LoadedProfile(profile, path, sha256_file(path))


def _candidates(folder: Path, *, nested: bool) -> list[Path]:
    """Profile files of one experiment folder, or (``nested``) of every experiment under it."""
    if not folder.is_dir():
        return []
    prefix = "*/" if nested else ""
    return sorted({path for glob in PROFILE_GLOBS for path in folder.glob(prefix + glob)})


@dataclass(frozen=True)
class ProfileListing:
    profiles: list[LoadedProfile]
    errors: list[str]
    """Files that look like profiles but cannot be read, with the reason (in Italian)."""


def list_profiles(experiments: Path, *, within: Path | None = None) -> ProfileListing:
    """Every profile of the experiment ``within``, or of all experiments under ``experiments``,
    sorted by path. Unreadable files are reported, not raised: one broken file must not hide the
    others."""
    paths = (
        _candidates(within, nested=False)
        if within is not None
        else _candidates(experiments, nested=True)
    )
    profiles, errors = [], []
    for path in paths:
        try:
            profiles.append(load_profile(path))
        except ProfileError as exc:
            errors.append(str(exc))
    return ProfileListing(profiles, errors)


def find_profile(ref: str, *, experiments: Path, prefer: Path | None = None) -> LoadedProfile:
    """``ref`` is the path of a profile JSON, or a profile id (e.g. ``cal-01-v0``) searched in the
    experiment ``prefer`` first, then in every experiment under ``experiments``."""
    as_path = Path(ref).expanduser()
    if as_path.is_file():
        return load_profile(as_path)
    if as_path.suffix.lower() == ".json" or "/" in ref:
        raise ProfileError(f"profilo non trovato: {as_path}")
    folders = [prefer] if prefer is not None else []
    folders.append(experiments)
    for folder in folders:
        found = []
        for path in _candidates(folder, nested=folder != prefer):
            loaded = load_profile(path)
            if loaded.profile.id == ref:
                found.append(loaded)
        if len({f.sha256 for f in found}) > 1:
            paths = ", ".join(str(f.path) for f in found)
            raise ProfileError(f"più profili con id '{ref}': {paths}. Indica il percorso del file.")
        if found:
            return found[0]
    raise ProfileError(
        f"nessun profilo con id '{ref}' negli esperimenti ({experiments}): indica il percorso "
        "del file profile.json"
    )
