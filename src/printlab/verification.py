"""Steps 9b and the paper change on disk: verify, refine, promote, check-paper (ADR-002).

The decisions are computed by ``printlab.calibrate.verify`` (pure); this module reads and writes
the experiment folder: measurements, profiles, ``verify.json``/``papercheck.json`` and reports.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import numpy as np

from printlab.calibrate.diagnose import diagnose
from printlab.calibrate.fit import FitError, WedgeFit, fit_measurements
from printlab.calibrate.profile import build_profile
from printlab.calibrate.verify import (
    STOP_SIGMA_K,
    Criterion,
    PaperDecision,
    VerifyDecision,
    check_paper,
    noise_limited,
    verify,
)
from printlab.core.metrics import QualityMetrics
from printlab.core.target import TargetSpec
from printlab.core.tonal import Lut, compose_corrections
from printlab.experiment import (
    MEASUREMENTS_FILE,
    PROFILE_FILE,
    REPORT_FILE,
    ExperimentError,
    _now,
    folder_name,
    load_layout,
    load_manifest,
    mark_step,
    measure_scan,
    profile_id,
    record_file,
    save_manifest,
    version_index,
)
from printlab.io.hashing import sha256_file
from printlab.model.common import Chain
from printlab.model.layout import SheetLayout
from printlab.model.measurement import SheetMeasurements
from printlab.model.profile import LutData, Profile, ProfileStatus
from printlab.model.verify import (
    CriterionData,
    ExtremesData,
    PaperCheckResult,
    Quality,
    Side,
    VerifyResult,
)
from printlab.profiles import LoadedProfile, ProfileError, find_profile
from printlab.report.html import CHAIN_LABELS, render_papercheck, render_report, render_verify
from printlab.version import __version__

VERIFY_FILE: Final = "verify.json"
VERIFY_REPORT: Final = "verify.html"
PAPER_FILE: Final = "papercheck.json"
PAPER_REPORT: Final = "papercheck.html"
CURVE_TOLERANCE: Final = 1e-9
"""``p_written`` in the layout is ``c(p)`` of the printed profile, exactly."""


# Texts for the user, shared by the CLI and the interface.
OUTCOME_IT = {
    "accepted": "VERIFICA SUPERATA",
    "refine": "DA RAFFINARE",
    "recheck-exposure": "RICONTROLLA L'ESPOSIZIONE",
    "keep": "LA CURVA REGGE",
    "new-calibration": "SERVE UNA CALIBRAZIONE NUOVA",
}
NEXT_STEP_IT = {
    "accepted": "Guarda la foto di prova corretta; se ti convince: printlab promote {profile} "
    "--photo-ok",
    "refine": "printlab refine {exp} --sheet {sheet}, poi printlab sheet {exp} --profile "
    "<nuovo profilo>",
    "recheck-exposure": "Rifai il tempo base (passo 3) e controlla lampada, distanza, carta, "
    "chimica; la curva non va toccata.",
}


def _fit(meas: SheetMeasurements, target: TargetSpec) -> WedgeFit:
    try:
        return fit_measurements(meas, target)
    except (FitError, ValueError) as exc:
        raise ExperimentError(str(exc)) from exc


def _read_measurements(path: Path, hint: str) -> SheetMeasurements:
    if not path.is_file():
        raise ExperimentError(f"{path} non esiste: {hint}")
    return SheetMeasurements.from_json(path.read_bytes())


def _same_space(meas: SheetMeasurements, path: Path, profile: Profile) -> None:
    """A curve fitted in one measurement space says nothing about readings in another."""
    if meas.space != profile.measurement.space:
        raise ExperimentError(
            f"le misure di {path} usano lo spazio {meas.space}, il profilo {profile.id} lo "
            f"spazio {profile.measurement.space}: rifai la misura con --space "
            f"{profile.measurement.space} --force"
        )


def printed_profile(exp_folder: Path, layout: SheetLayout) -> LoadedProfile:
    """The profile whose curve is on a corrected sheet, checked against the values the layout
    says were written: a profile recomputed after the print would verify the wrong curve."""
    if layout.profile_id is None:
        raise ExperimentError(
            f"il foglio {layout.sheet_id} non ha curva: non c'è niente da verificare"
        )
    try:
        loaded = find_profile(layout.profile_id, experiments=exp_folder.parent, prefer=exp_folder)
    except ProfileError as exc:
        raise ExperimentError(str(exc)) from exc
    curve = loaded.profile.correction()
    wedge = [p for p in layout.patches if p.kind == "wedge" and p.p is not None]
    expected = curve(np.array([p.p for p in wedge]))
    written = np.array([p.p_written for p in wedge], dtype=np.float64)
    if np.max(np.abs(expected - written)) > CURVE_TOLERANCE:
        raise ExperimentError(
            f"il profilo {loaded.profile.id} ({loaded.path}) non ha più la curva stampata sul "
            f"foglio {layout.sheet_id}: è stato ricalcolato dopo la stampa. Rigenera e ristampa "
            "il foglio, oppure ripristina il profilo."
        )
    return loaded


def _quality(m: QualityMetrics, sigma: float) -> Quality:
    return Quality(
        mae=m.mae,
        emax=m.emax,
        rms=m.rms,
        separable=m.separable,
        intervals=m.intervals,
        uniformity_cv=m.uniformity_cv if np.isfinite(m.uniformity_cv) else 0.0,
        sigma=sigma,
    )


def _side(exp_folder: Path, sheet: str, path: Path, fit: WedgeFit) -> Side:
    return Side(
        sheet=sheet,
        measurements=path.relative_to(exp_folder).as_posix(),
        measurements_sha256=sha256_file(path),
        scan_sha256=fit.measurements.scan.sha256,
        m_dmax=fit.refs.m_dmax,
        m_paper=fit.refs.m_white,
        quality=_quality(fit.measured, fit.sigma),
    )


def _criteria(items: list[Criterion]) -> list[CriterionData]:
    return [CriterionData(code=c.code, ok=c.ok, message_it=c.message_it) for c in items]


# --- verify -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class VerifyOutputs:
    result_path: Path
    report_path: Path
    result: VerifyResult
    decision: VerifyDecision
    profile: LoadedProfile


def verify_experiment(
    exp_folder: Path,
    *,
    version: str = "v1",
    rescan_v0: Path | None = None,
    dpi: float | None = None,
    force: bool = False,
    camera_scan: bool = False,
) -> VerifyOutputs:
    """Step 9b: the corrected print ``version`` against the first print v0 (MATH §9.1)."""
    manifest = load_manifest(exp_folder)
    if version_index(version) == 0:
        raise ExperimentError("si verifica un foglio corretto: --sheet v1 (o v2...)")
    out = exp_folder / folder_name("verify", version)
    result_path, report_path = out / VERIFY_FILE, out / VERIFY_REPORT
    if result_path.exists() and not force:
        raise ExperimentError(f"{result_path} esiste già: usa --force per rifare la verifica.")
    loaded = printed_profile(exp_folder, load_layout(exp_folder, version))
    target = loaded.profile.target.to_spec()
    after_path = exp_folder / folder_name("measure", version) / MEASUREMENTS_FILE
    after_meas = _read_measurements(
        after_path,
        f"misura prima la scansione di verifica con 'printlab measure --sheet {version}'.",
    )
    _same_space(after_meas, after_path, loaded.profile)
    notes: list[str] = []
    if rescan_v0 is not None:
        before_out = measure_scan(
            exp_folder,
            rescan_v0,
            version="v0",
            dpi=dpi,
            space=after_meas.space,
            force=force,
            dest=out / "before",
            steps=("9a", "9b"),
            camera_scan=camera_scan,
        )
        before_path, same_session = before_out.measurements_path, True
    else:
        before_path, same_session = (
            exp_folder / folder_name("measure", "v0") / MEASUREMENTS_FILE,
            False,
        )
        notes.append(
            "La prima stampa non è stata riscansionata insieme alla corretta: se lo scanner o le "
            "sue impostazioni sono cambiati, il confronto degli estremi non è alla pari. Con "
            "--rescan-v0 si misura la riscansione della visita 4 (Notion 06, passo 9)."
        )
    before_meas = _read_measurements(
        before_path, "misura prima la stampa v0 con 'printlab measure'."
    )
    if before_meas.space != after_meas.space:
        raise ExperimentError(
            f"le due misure usano spazi diversi ({before_meas.space} e {after_meas.space})"
        )
    before, after = _fit(before_meas, target), _fit(after_meas, target)
    decision = verify(before, after)
    result = VerifyResult(
        created=_now(),
        tool_version=__version__,
        experiment_id=manifest.id,
        profile_id=loaded.profile.id,
        curve_sha256=loaded.profile.curve_sha256(),
        target=loaded.profile.target,
        before=_side(exp_folder, "v0", before_path, before),
        after=_side(exp_folder, version, after_path, after),
        same_session=same_session,
        extremes=ExtremesData(
            dmax_shift=decision.extremes.dmax_shift,
            paper_shift=decision.extremes.paper_shift,
            tolerance=decision.extremes.tolerance,
            ok=decision.extremes.ok,
        ),
        criteria=_criteria(decision.criteria),
        noise_limited=decision.noise_limited,
        improved=decision.improved,
        outcome=decision.outcome.value,
        diagnostics=decision.diagnostics,
    )
    out.mkdir(parents=True, exist_ok=True)
    result_path.write_text(result.to_json(), encoding="utf-8")
    report_path.write_text(render_verify(result, before, after, notes), encoding="utf-8")
    manifest = load_manifest(exp_folder)  # measure_scan may have saved it
    record_file(manifest, exp_folder, result_path, "verify", "9b")
    record_file(manifest, exp_folder, report_path, "verify-report", "9b")
    manifest.notes.append(
        f"verifica {version} con {loaded.profile.id}: {decision.outcome.value}"
        + ("" if same_session else " (senza riscansione di v0)")
    )
    mark_step(manifest, "9b", date.today())
    save_manifest(exp_folder, manifest)
    return VerifyOutputs(result_path, report_path, result, decision, loaded)


# --- refine -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RefineOutputs:
    profile_path: Path
    report_path: Path
    profile: Profile
    parent: LoadedProfile
    fit: WedgeFit


def refine_profile(exp_folder: Path, *, version: str = "v1", force: bool = False) -> RefineOutputs:
    """MATH §8: from the measured corrected print ``version`` (chain ``f₁ = f ∘ c₁``) a new
    correction ``c₂ = f₁⁻¹ ∘ g``, composed as ``c_tot = c₁ ∘ c₂``. Refused when the error is
    already within the noise (stop criterion), unless ``force``."""
    manifest = load_manifest(exp_folder)
    if version_index(version) == 0:
        raise ExperimentError("si raffina dalla misura di un foglio corretto: --sheet v1 (o v2...)")
    parent = printed_profile(exp_folder, load_layout(exp_folder, version))
    target = parent.profile.target.to_spec()
    meas_path = exp_folder / folder_name("measure", version) / MEASUREMENTS_FILE
    meas = _read_measurements(
        meas_path, f"misura prima la scansione con 'printlab measure --sheet {version}'."
    )
    _same_space(meas, meas_path, parent.profile)
    fit = _fit(meas, target)
    if noise_limited(fit) and not force:
        raise ExperimentError(
            f"l'errore della stampa corretta (massimo {fit.measured.emax:.3f}) è già dentro il "
            f"rumore della misura (3σ = {STOP_SIGMA_K * fit.sigma:.3f}): un'altra correzione "
            "aggiungerebbe solo rumore (MATH §8). Usa --force solo se sai perché."
        )
    out = exp_folder / folder_name("profile", version)
    profile_path, report_path = out / PROFILE_FILE, out / REPORT_FILE
    if profile_path.exists() and not force:
        raise ExperimentError(f"{profile_path} esiste già: usa --force per rifare la correzione.")
    c_tot = compose_corrections(previous=parent.profile.correction(), new=fit.lut)
    draft = build_profile(
        fit,
        diagnose(fit),
        profile_id=profile_id(manifest.id, version),
        process=manifest.process,
        chain=manifest.chain,
        created=_now(),
        tool_version=__version__,
    )
    data = draft.model_dump(by_alias=True)
    data["parent"] = parent.profile.id
    data["lut_composed"] = LutData.from_lut(c_tot).model_dump()
    profile = Profile.model_validate(data)
    html = render_report(
        fit,
        profile,
        experiment_id=manifest.id,
        measurements_path=meas_path.relative_to(exp_folder).as_posix(),
        overlay_path=None,
    )
    out.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(profile.to_json(), encoding="utf-8")
    report_path.write_text(html, encoding="utf-8")
    record_file(manifest, exp_folder, profile_path, "profile", "9b")
    record_file(manifest, exp_folder, report_path, "report", "9b")
    manifest.notes.append(
        f"{profile.id}: correzione raffinata dalla misura {version}, composta con "
        f"{parent.profile.id} (MATH §8)"
    )
    save_manifest(exp_folder, manifest)
    return RefineOutputs(profile_path, report_path, profile, parent, fit)


# --- promote ----------------------------------------------------------------------------------


class PromoteError(ExperimentError):
    """The profile cannot reach the requested status; the message lists what is missing."""


@dataclass(frozen=True)
class PromoteOutputs:
    profile_path: Path
    previous: ProfileStatus
    status: ProfileStatus
    evidence: Path | None


def _experiment_of(path: Path) -> Path:
    """Profiles live in ``<experiment>/<step folder>/profile.json``."""
    folder = path.resolve().parent.parent
    if not (folder / "manifest.json").is_file():
        raise ExperimentError(f"{path} non è dentro una cartella di esperimento")
    return folder


PAPER_OWN_FIELDS: Final = frozenset({"paper", "exposure_s"})
"""Chain fields a profile derived for another paper declares itself (MATH §9.2): the diary
of the experiment still describes the calibration paper."""


def _merge_chain(profile_chain: Chain, diary: Chain, own: frozenset[str] = frozenset()) -> Chain:
    """Fields filled in the diary after the fit enter the profile; a field that differs is a
    change of chain, and the profile no longer describes it. Fields in ``own`` belong to the
    profile only."""
    values = profile_chain.model_dump()
    for name, value in diary.model_dump().items():
        mine = values.get(name)
        if name in own:
            continue
        if mine is None:
            values[name] = value
        elif value is not None and value != mine:
            label = CHAIN_LABELS.get(name, name)
            raise PromoteError(
                f"la catena del profilo e quella del diario differiscono su '{label}' "
                f"({mine!r} contro {value!r}): con una catena diversa serve una nuova calibrazione."
            )
    return Chain.model_validate(values)


@dataclass(frozen=True)
class Evidence:
    path: Path
    paper: bool
    """A paper check (``keep``) of a derived profile, not a verification print."""


def _evidence(folders: list[Path], profile: Profile) -> Evidence | None:
    """An accepted verification of this profile and of this curve, in any experiment (a profile
    can be printed in another experiment); for a profile derived for another paper, the paper
    check that produced it (MATH §9.2)."""
    curve = profile.curve_sha256()
    for folder in folders:
        for path in sorted(folder.glob(f"*/09_verify_v*/{VERIFY_FILE}")):
            v = VerifyResult.from_json(path.read_bytes())
            if v.outcome == "accepted" and v.profile_id == profile.id and v.curve_sha256 == curve:
                return Evidence(path, paper=False)
        for path in sorted(folder.glob(f"*/10_paper_*/{PAPER_FILE}")):
            c = PaperCheckResult.from_json(path.read_bytes())
            if c.outcome == "keep" and c.derived_profile == profile.id and c.curve_sha256 == curve:
                return Evidence(path, paper=True)
    return None


def promote_profile(
    ref: str,
    *,
    experiments: Path,
    status: ProfileStatus = ProfileStatus.ACCEPTED,
    photo_ok: bool = False,
) -> PromoteOutputs:
    """The status of a profile (ADR-002): ``candidate`` needs an accepted verification of its
    curve; ``accepted`` also the user's judgement of the corrected photo (``photo_ok``) and a
    complete diary (Notion 06, criteria 3 and 4); ``retired`` is always allowed."""
    try:
        loaded = find_profile(ref, experiments=experiments)
    except ProfileError as exc:
        raise ExperimentError(str(exc)) from exc
    profile, previous = loaded.profile, loaded.profile.status
    profile_path = loaded.path.resolve()
    exp_folder = _experiment_of(profile_path)
    manifest = load_manifest(exp_folder)
    evidence = None
    updates: dict[str, object] = {"status": status.value}
    if status in (ProfileStatus.CANDIDATE, ProfileStatus.ACCEPTED):
        if previous == ProfileStatus.RETIRED:
            raise PromoteError(f"{profile.id} è ritirato: non torna in uso.")
        folders = list(dict.fromkeys([exp_folder.parent, experiments.resolve()]))
        evidence = _evidence(folders, profile)
        if evidence is None:
            raise PromoteError(
                f"nessuna verifica superata per la curva di {profile.id}: stampa il foglio "
                "corretto, misuralo ed esegui 'printlab verify' (passi 7-9)."
            )
    if status == ProfileStatus.ACCEPTED:
        missing = []
        if not photo_ok:
            missing.append(
                "il tuo giudizio sulla foto di prova corretta (--photo-ok, dopo averla guardata)"
            )
        assert evidence is not None
        own = PAPER_OWN_FIELDS if evidence.paper else frozenset()
        chain = _merge_chain(profile.chain, manifest.chain, own)
        absent = [CHAIN_LABELS.get(n, n) for n in chain.missing_fields() if n not in own]
        if absent:
            missing.append("nel diario mancano: " + ", ".join(absent))
        if own and chain.exposure_s is None:
            missing.append(
                "il tempo di esposizione usato con la carta nuova (rifai 'printlab check-paper' "
                "con --exposure-s e --force)"
            )
        if missing:
            raise PromoteError(f"{profile.id} non può diventare accepted: " + "; ".join(missing))
        updates["chain"] = chain.model_dump()
    data = profile.model_dump(by_alias=True)
    data.update(updates)
    new = Profile.model_validate(data)
    profile_path.write_text(new.to_json(), encoding="utf-8")
    record_file(manifest, exp_folder, profile_path, "profile", None)
    proof = None if evidence is None else evidence.path
    manifest.notes.append(
        f"{profile.id}: {previous.value} → {status.value}"
        + ("" if proof is None else f" ({proof.parent.parent.name}/{proof.parent.name})")
    )
    save_manifest(exp_folder, manifest)
    return PromoteOutputs(profile_path, previous, status, proof)


# --- check-paper ------------------------------------------------------------------------------


def paper_slug(paper: str) -> str:
    """``"Canson XL Aquarelle 300 g"`` -> ``"canson-xl-aquarelle-300-g"``."""
    ascii_ = unicodedata.normalize("NFKD", paper).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    if not slug:
        raise ExperimentError("indica il nome della carta con --paper")
    return slug[:40].rstrip("-")


@dataclass(frozen=True)
class PaperOutputs:
    result_path: Path
    report_path: Path
    result: PaperCheckResult
    decision: PaperDecision
    derived: Path | None


def check_paper_experiment(
    exp_folder: Path,
    scan: Path,
    *,
    paper: str,
    sheet: str = "v1",
    exposure_s: float | None = None,
    dpi: float | None = None,
    force: bool = False,
    camera_scan: bool = False,
) -> PaperOutputs:
    """The paper change (Notion 06): the corrected film the user already has, printed on the
    new paper and scanned (MATH §9.2). With ``keep`` a derived profile records the new paper
    and ``exposure_s``, the base time found with it."""
    manifest = load_manifest(exp_folder)
    if version_index(sheet) == 0:
        raise ExperimentError("la prova della carta usa un foglio corretto: --sheet v1 (o v2...)")
    slug = paper_slug(paper)
    out = exp_folder / f"10_paper_{slug}"
    result_path, report_path = out / PAPER_FILE, out / PAPER_REPORT
    if result_path.exists() and not force:
        raise ExperimentError(f"{result_path} esiste già: usa --force per rifare la prova.")
    loaded = printed_profile(exp_folder, load_layout(exp_folder, sheet))
    target = loaded.profile.target.to_spec()
    space = loaded.profile.measurement.space
    ref_path = exp_folder / folder_name("measure", sheet) / MEASUREMENTS_FILE
    ref_meas = SheetMeasurements.from_json(ref_path.read_bytes()) if ref_path.is_file() else None
    if ref_meas is not None and ref_meas.space != space:
        raise ExperimentError(
            f"le misure di {ref_path} usano lo spazio {ref_meas.space}, il profilo "
            f"{loaded.profile.id} lo spazio {space}: non si confrontano"
        )
    measured = measure_scan(
        exp_folder,
        scan,
        version=sheet,
        dpi=dpi,
        space=space,
        force=force,
        dest=out,
        steps=("9a", "9b"),
        camera_scan=camera_scan,
    )
    new = _fit(measured.measurements, target)
    reference = None if ref_meas is None else _fit(ref_meas, target)
    decision = check_paper(new, reference)
    derived_path = None
    derived_id = None
    if decision.outcome.value == "keep":
        derived_id = f"{loaded.profile.id}-{slug}"[:60].rstrip("-")
        base = build_profile(
            new,
            decision.diagnostics,
            profile_id=derived_id,
            process=manifest.process,
            chain=manifest.chain.model_copy(update={"paper": paper, "exposure_s": exposure_s}),
            created=_now(),
            tool_version=__version__,
        )
        data = base.model_dump(by_alias=True)
        data["parent"] = loaded.profile.id
        data["lut"] = LutData.from_lut(Lut.identity(loaded.profile.lut.size)).model_dump()
        data["lut_composed"] = LutData.from_lut(loaded.profile.correction()).model_dump()
        data["target"] = loaded.profile.target.model_dump()
        derived = Profile.model_validate(data)
        derived_path = out / PROFILE_FILE
    manifest = load_manifest(exp_folder)
    result = PaperCheckResult(
        created=_now(),
        tool_version=__version__,
        experiment_id=manifest.id,
        paper=paper,
        profile_id=loaded.profile.id,
        curve_sha256=loaded.profile.curve_sha256(),
        target=loaded.profile.target,
        print_=_side(exp_folder, sheet, measured.measurements_path, new),
        reference=None if reference is None else _side(exp_folder, sheet, ref_path, reference),
        dmax_change=decision.dmax_change,
        criteria=_criteria(decision.criteria),
        outcome=decision.outcome.value,
        derived_profile=derived_id,
        diagnostics=decision.diagnostics,
    )
    notes = [
        "La prova vale solo se la pellicola è stata esposta al tempo base trovato con la carta "
        "nuova (passo 3), non a quello della carta vecchia."
    ]
    if exposure_s is None and derived_id is not None:
        notes.append(
            "Il tempo di esposizione con la carta nuova non è indicato (--exposure-s): il "
            "profilo derivato non potrà diventare accepted finché manca."
        )
    result_path.write_text(result.to_json(), encoding="utf-8")
    report_path.write_text(render_papercheck(result, new, reference, notes), encoding="utf-8")
    record_file(manifest, exp_folder, result_path, "papercheck", None)
    record_file(manifest, exp_folder, report_path, "papercheck-report", None)
    stale = out / PROFILE_FILE
    if derived_path is not None:
        derived_path.write_text(derived.to_json(), encoding="utf-8")
        record_file(manifest, exp_folder, derived_path, "profile", None)
    elif stale.exists():  # a previous run (--force) said keep: that profile no longer holds
        rel = stale.relative_to(exp_folder).as_posix()
        stale.unlink()
        manifest.files = [f for f in manifest.files if f.path != rel]
        manifest.notes.append(f"{rel} rimosso: la nuova prova della carta dice new-calibration")
    manifest.notes.append(f"carta '{paper}' con {loaded.profile.id}: {decision.outcome.value}")
    save_manifest(exp_folder, manifest)
    return PaperOutputs(result_path, report_path, result, decision, derived_path)
