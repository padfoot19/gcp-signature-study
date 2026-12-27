"""The main-set outcome composer: its readers, its audits, the report, and its driver.

The inputs are real runs' records, or written by the drivers' own writers
(``tests/supervised/main_set_records.py`` says which, and what the Phase-3 body rests on): Phase 4's
verdicts by its driver on a substituted scan, Phase 5's record by its driver on a pseudo-archive,
Phase 1's verdict in its own form. One scratch repository holds R, so R, K and the import tie are
read by git itself, as the driver reads them.

Oracles, by part:

- **the outcome**: §7.4/§7.7's assembly (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`)
  on inputs typed here from the records' own fields, with the three zones distinct so that a swap
  is seen; and §7.4's text for the named outcomes the cells reach;
- **Outcome 13's reading**: amendment 2026-11-28 (third entry), its mapping quoted where a test
  turns on it, the zones from §7.1's thresholds;
- **the lag reading**: §7.8-C2's two conjuncts, computed here from the readout;
- **the guards**: one change each, every one a single audit's, so a deleted check lets its change
  through; and, through the driver's entry point, the exit status of each kind of refusal with the
  unchanged inputs' report as the mirror.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_run as br
import gcpsig.supervised.main_set_outcome as mso
from gcpsig.acquisition import phase1_run
from gcpsig.acquisition.day_of_year import TOLERANCES, DayStatistic, read_against
from gcpsig.acquisition.failure_disclosed import (
    release_beside,
    released_with_the_failure_disclosed,
)
from gcpsig.acquisition.phase1_run import (
    CLEAN_RECORD,
    RELEASED_CLEANING_KEYS,
    Phase1HoldError,
    read_released_cleaning,
)
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives import population_density as pd_
from gcpsig.alternatives.attribution import (
    CAVEAT_MASK_ROUTE_LOW_PRIOR,
    FRACTION_NOT_ESTIMABLE,
    MECHANISM_MASK_ROUTE,
    MECHANISM_SOCIOLOGICAL_EM,
    REPORT_NO_RESIDUAL_SHOWN,
    REPORT_OPPOSITE_SIGN,
    SECTION_7_5_MASK_MAGNITUDE_ONLY,
    SECTION_7_5_MASK_NOT_ENGAGED,
    SECTION_7_5_NO_SIGNATURE,
    SECTION_7_5_RESIDUAL,
    BatteryVerdicts,
    Coordinate,
    MaskFamily,
    attribute,
)
from gcpsig.config import MAIN_SET
from gcpsig.controls.phase4_arms import (
    ARM_REFUSAL_FILE,
    ARM_REFUSAL_RULE,
    ARM_VERDICT_FILE,
    SECTION_8_ARMS,
    Phase4ArmReading,
    arm_refusal_failures,
    arm_verdict_failures,
)
from gcpsig.controls.phase4_run import CLONE_VERDICT_FILE, VERDICT_FILE, Phase4Reading
from gcpsig.controls.runners.aggregator import battery_test_key
from gcpsig.controls.runners.lock_record import (
    CalibrationLockRecord,
    VerdictFileEntry,
    lock_record_text,
)
from gcpsig.controls.runners.mask_family_validation import (
    CONTROL_ID as MASK_FAMILY_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.synthetic import PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.mmd.bootstrap import interval_above_zero
from gcpsig.network import phase5_run as p5
from gcpsig.network.inputs import PERIOD_GIVEN_NO_BLOCK
from gcpsig.network.phase5 import SUMMARY_NAMES
from gcpsig.network.phase5_run import INTERVAL_P
from gcpsig.registered import RegisteredValues, load_registered, write_registered
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.combination import Verdict, Zone, zone_of
from gcpsig.supervised.ledger import (
    NO_P_DEMOTED_TEST,
    NO_P_EXPLORATORY_BATTERY,
    NO_P_LEFT_OUT_TEST,
    UNREAD_BATTERY_RUN,
    UNREAD_UNDETERMINED_STANDING,
    EntryState,
    Phase5LedgerValues,
    assemble_ledger,
)
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.lock_in_demotions import (
    BATTERY_PRIMARY_TESTS,
    LockInRecord,
    read_lock_in_demotions,
    write_lock_in_demotions,
)
from gcpsig.supervised.outcome import (
    ATTRIBUTED_STANDING_RULE,
    SECTION_7_5_GATE_NOT_APPLICABLE,
    BaseOutcome,
    BaseOutcomeResult,
    GenuinenessGate,
    LockInStanding,
    OutcomeInputs,
    Phase5Resolution,
    ReportedOutcome,
    assemble_reported_outcome,
    locus_for,
    read_phase5,
)
from gcpsig.supervised.period_rule import N_SHADOWS, BlockSums, Rule
from gcpsig.supervised.phase3 import driver
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3 import reports as rp
from gcpsig.supervised.phase3.driver import NOT_RUN_ERROR_LIST, admit_archive_run
from gcpsig.supervised.phase3.features import ArmLeftNoSubpathError, ContrastFeatures
from gcpsig.supervised.phase3.period import (
    PeriodBlocks,
    period_locus_result,
    prepare_period_blocks,
)
from gcpsig.supervised.phase3.run import (
    LOCUS_C,
    Phase3Config,
    headline_test_b,
    locus_input,
    phase3_verdict,
)
from gcpsig.supervised.supplementaries_run import SupplementariesRun
from tests.acquisition.phase1_days import (
    AFTER_K,
    BROKEN_RELEASES,
    break_release,
    phase1_envelope,
    write_release,
)
from tests.controls import era_records as er
from tests.controls import test_phase4_arms as p4arms
from tests.controls.test_phase4_run_driver import Setup, _run_all, drv, setup  # noqa: F401
from tests.network.test_phase5_not_run import _Seam
from tests.network.test_phase5_run import EVENTS, LAST, _event, _WithExtremes
from tests.network.test_phase5_run import FIRST as P5_FIRST
from tests.supervised import main_set_records as recs
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_outcome.py"


def _load_script() -> Any:
    sys.modules.pop("study1_outcome", None)
    spec = importlib.util.spec_from_file_location("study1_outcome", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome"] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _git(repo: Path, *args: str) -> str:
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(
        ["git", *ident, *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


# ------------------------------------------------------------------------------------ fixtures


@dataclass
class Repo:
    """A scratch repository: R, R's blobs for the modules the runs import, and on R the commit
    whose pre-registration header records it, which the composer reads R from."""

    path: Path
    registration: str
    blobs: dict[str, str]


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Repo:
    path = tmp_path_factory.mktemp("repo")
    files = (
        ("src/gcpsig/__init__.py", "a = 1\n"),
        ("src/gcpsig/supervised/outcome.py", "b = 1\n"),
        (aux.MANIFEST_REL.as_posix(), recs.auxiliary_manifest_text()),
    )
    for rel, text in files:
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    _git(path, "init", "-q")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "R")
    head = _git(path, "rev-parse", "HEAD")
    blobs = {rel: _git(path, "rev-parse", f"{head}:{rel}") for rel, _ in files}
    (path / "docs").mkdir()
    (path / "docs" / "pre_registration.md").write_text(_header(head))
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "record R")
    return Repo(path, head, blobs)


def _header(r: str | None) -> str:
    """A pre-registration whose header records ``r`` as R, or none (a draft)."""
    code = f"the registration commit R `{r}`" if r else "_R to be recorded_"
    return f"# P\n\n**Companion code:** {code}\n\n---\n"


def _phase5_dry(
    tmp_path_factory: pytest.TempPathFactory,
    *,
    B: int,
    alter: Callable[[pytest.MonkeyPatch, p5.PreparedPhase5, Path], p5.PreparedPhase5] | None = None,
) -> dict[str, Any]:
    """The real Phase-5 driver's record on the pseudo-archive of ``tests/network/test_phase5_run.py``:
    a dry run at ``B`` permutations, its bootstrap and null draws at that suite's exploratory
    counts. ``alter``, given, installs a seam for the run's duration and returns the matches the
    run reads (``tests/network/test_phase5_not_run.py``'s, amendment 2026-12-07, second entry)."""
    archive = tmp_path_factory.mktemp("processed")
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:18_000] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        P5_FIRST, LAST, _WithExtremes(), seed=11
    )
    registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
    index = build_archive_index(archive, P5_FIRST, LAST)
    config = p5.Phase5Config(
        effect_floor=1e-3,
        period_floor=1.437e-3,
        B=B,
        bootstrap_resamples=99,
        null_draws=30,
        exploratory_reason="a composer fixture",
    )
    blocks = prepare_period_blocks(
        archive,
        registry,
        [i + 1 for i, _, _ in EVENTS],
        index=index,
        first_day=P5_FIRST,
        last_day=LAST,
        tau=3,
    )
    prepared = p5.prepare_phase5(
        registry, blocks, index=index, first_day=P5_FIRST, last_day=LAST, config=config
    )
    if alter is None:
        result = p5.run_phase5_on_archive(prepared, config, archive, error_list_dir=archive)
    else:
        with pytest.MonkeyPatch.context() as mp:
            prepared = alter(mp, prepared, archive)
            result = p5.run_phase5_on_archive(prepared, config, archive, error_list_dir=archive)
    path = tmp_path_factory.mktemp("p5") / "phase5_record.json"
    body = {
        **p5.phase5_record(result, prepared),
        "synthetic_stand_in": True,
        "phase1_verdict": None,
    }
    p5.write_phase5_record(body, path, config=config)
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return recs.with_phase5_exploratory(doc, result)


@pytest.fixture(scope="module")
def phase5_dry(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The dry run the world's Phase-5 record is, at K's registered B = 10,000, so every
    permutation p it carries is one at the B its configuration states once realised
    (:func:`recs.realised_phase5`): the composer reads each at K's B
    (``TestPhase5PsOnThePermutationLattice``). Its bootstrap resamples and null draws stay at the
    network suite's exploratory counts, which no check of the composer reads."""
    return _phase5_dry(tmp_path_factory, B=10_000)


@pytest.fixture(scope="module")
def phase5_dry_b99(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The same dry run at B = 99: a record computed at another B than K's."""
    return _phase5_dry(tmp_path_factory, B=99)


def _one_match(
    _mp: pytest.MonkeyPatch, prepared: p5.PreparedPhase5, _archive: Path
) -> p5.PreparedPhase5:
    """One matched event: every arm's central reading is given one event window, so is recorded
    not run, and each arm is read by its period reading alone (amendment 2026-12-07, second)."""
    return dataclasses.replace(prepared, matched=prepared.matched[:1])


def _left_no_block(
    mp: pytest.MonkeyPatch, prepared: p5.PreparedPhase5, _archive: Path
) -> p5.PreparedPhase5:
    """Every primary tile left with one Phase-5 egg: the primary's period reading is left with no
    block and recorded not run, and the primary is read by its central reading alone."""
    _Seam(mp, central=None, period=lambda _t: True)
    return prepared


def _left_no_reading(
    mp: pytest.MonkeyPatch, prepared: p5.PreparedPhase5, _archive: Path
) -> p5.PreparedPhase5:
    """Every primary window and tile left with one Phase-5 egg: neither of the primary's readings
    has a contrast, so Phase 5 is not run; §8's arms, on their own windows, read both."""
    _Seam(mp, central=lambda _t: True, period=lambda _t: True)
    return prepared


@pytest.fixture(scope="module")
def phase5_one_match(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The driver's record with every arm's central reading not run: at K's B, as the world's."""
    return _phase5_dry(tmp_path_factory, B=10_000, alter=_one_match)


@pytest.fixture(scope="module")
def phase5_no_block(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The driver's record with the primary's period reading not run: at K's B."""
    return _phase5_dry(tmp_path_factory, B=10_000, alter=_left_no_block)


@pytest.fixture(scope="module")
def phase5_no_reading(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The driver's record with neither of the primary's readings run: at K's B."""
    return _phase5_dry(tmp_path_factory, B=10_000, alter=_left_no_reading)


#: The default K's surviving tests (tests/test_registered.py): §6.9.2 and §6.9.9 are demoted.
_K_SURVIVING = ("§6.9.1", "§6.9.3", "§6.9.4")


def _k_demotions(
    surviving: Sequence[str],
) -> tuple[dict[str, tuple[str, ...]], dict[str, tuple[str, ...]]]:
    """The battery tests the gate demotes beside K's ``surviving`` tests, as it keys them: each of
    §6.9.1-§6.9.4 under §9.4's battery verdict's own key, §6.9.9 under its validation's; one reason
    a key. The gate refuses lock-in unless the two are complements (its survivors check)."""
    keys: dict[str, tuple[str, ...]] = {
        section: (
            MASK_FAMILY_VALIDATION_CONTROL_ID if section == "§6.9.9" else battery_test_key(section),
        )
        for section in BATTERY_PRIMARY_TESTS
        if section not in surviving
    }
    return keys, {section: (f"{key[0]} failed",) for section, key in keys.items()}


@dataclass
class Gate:
    """A LockInRecord as the gate writes one: unreachable exactly where demoted, and the battery
    tests demoted beside the default K's surviving tests. Until 2026-12-06 it also held 7, 9 and 10
    unreachable with no control named, as the gate did then; ``unheld`` writes that shape for the
    outcomes it names."""

    lock_in_permitted: bool = True
    demoted: Mapping[int, tuple[str, ...]] = field(default_factory=dict)
    #: Outcomes held unreachable with no control named (the gate's not-yet-implementable table).
    unheld: tuple[int, ...] = ()
    demoted_tests: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: _k_demotions(_K_SURVIVING)[0]
    )
    demoted_test_reasons: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: _k_demotions(_K_SURVIVING)[1]
    )
    #: The phases the gate demoted (form 3 of K's file): none by default.
    demoted_phases: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_phase_reasons: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def reachable_outcomes(self) -> dict[int, bool]:
        return {o: True for o in range(1, 14) if o not in self.unreachable_outcomes}

    @property
    def unreachable_outcomes(self) -> dict[int, list[str]]:
        held = {o: ["not yet implementable at the gate"] for o in self.unheld}
        held.update({o: [f"{', '.join(keys)} failed"] for o, keys in self.demoted.items()})
        return held

    @property
    def demoted_by(self) -> dict[int, tuple[str, ...]]:
        return dict(self.demoted)


@dataclass
class World:
    """Every input of one composition, on disk, and how to change one."""

    repo: Repo
    tmp: Path
    registered_path: Path
    registered: RegisteredValues
    lock_record: Path
    demotions: Path
    phase1: Path
    phase3: Path
    phase4: Path
    phase4_clone: Path
    phase5: Path
    phase4_setup: Setup
    out: Path
    #: The era decision every real record here was released on (``era_check``,
    #: :func:`recs.era_decision`): the match not adopted.
    era: dict[str, Any]
    #: §7.8's supplementaries' record, written only by the tests that read it
    #: (:func:`_supplementaries`).
    supplementaries: Path | None = None
    #: §8's Phase-4 arms' verdicts, run only by the tests that read them (:func:`_phase4_arms`).
    phase4_arms: tuple[Path, ...] = ()
    #: §8's Phase-4 arms' refusal records, written only by the tests that read them
    #: (:func:`_phase4_arm_refusal`).
    phase4_arm_refusals: tuple[Path, ...] = ()
    #: §6.9's battery record, written only by the tests that read it (:func:`_battery`).
    battery: Path | None = None
    #: §6.6's day-of-year diagnostic's record, written only by the tests that read it
    #: (:func:`_day_of_year`).
    day_of_year: Path | None = None

    def edit(self, name: str, change: Callable[[dict[str, Any]], Any]) -> None:
        """Change one input on disk. Phase 1's verdict is named by Phases 3, 4 and 5 by its sha256
        (Phase 4's since 2026-12-06), so an edit to it re-points theirs, and the Phase-5 record is
        named by the supplementaries' record where it read one, and both by the battery's, so an
        edit to either re-points those: only the change made is a change. §8's Phase-4 arms name
        Phase 4's verdict by its sha256 and are not re-pointed, so no test edits Phase 1 beside
        them. The day-of-year record names Phase 1's verdict as Phases 3 and 5 do, and is re-pointed
        likewise."""
        path: Path = getattr(self, name)
        doc = json.loads(path.read_text(encoding="utf-8"))
        change(doc)
        path.write_text(json.dumps(doc, indent=2, sort_keys=True))
        if name == "phase5" and self.supplementaries:
            sha5 = hashlib.sha256(path.read_bytes()).hexdigest()
            read = json.loads(self.supplementaries.read_text(encoding="utf-8"))["phase5_record"]
            if read is not None:
                self.edit("supplementaries", lambda d: d["phase5_record"].update(sha256=sha5))
        if name in ("phase3", "phase5") and self.battery:
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            self.edit("battery", lambda d: d[f"{name}_record"].update(sha256=sha))
        if name == "phase1":
            assert not (self.phase4_arms or self.phase4_arm_refusals), "arms are not re-pointed"
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            # The release beside it is written again on the verdict as it then stands, and every run
            # says what that release says.
            release = write_release(path)
            said = {
                "release_sha256": hashlib.sha256(release.read_bytes()).hexdigest(),
                **json.loads(release.read_text(encoding="utf-8"))["result"]["failure_disclosed"],
            }
            for run in (
                "phase3",
                "phase4",
                "phase5",
                *(("supplementaries",) if self.supplementaries else ()),
                *(("battery",) if self.battery else ()),
                *(("day_of_year",) if self.day_of_year else ()),
            ):
                self.edit(
                    run, lambda d: d["phase1_verdict"].update(sha256=sha, failure_disclosed=said)
                )

    def inputs(self, *, gate: Gate | None = None) -> mso.MainSetInputs:
        lock_in = (
            read_lock_in_demotions(
                self.demotions, registration=self.repo.registration, lock_record=self.lock_record
            )
            if gate is None
            else gate
        )
        return mso.MainSetInputs(
            phase1=mso.InputDocument.read(self.phase1),
            phase3=mso.InputDocument.read(self.phase3),
            phase4=mso.InputDocument.read(self.phase4),
            phase4_clone=mso.InputDocument.read(self.phase4_clone),
            phase5=mso.InputDocument.read(self.phase5),
            lock_in=lock_in,
            registered=self.registered,
            registration=self.repo.registration,
            calibration=None,
            blobs_at_r=self.repo.blobs,
            supplementaries=(
                None
                if self.supplementaries is None
                else mso.InputDocument.read(self.supplementaries)
            ),
            phase4_arms=tuple(mso.InputDocument.read(path) for path in self.phase4_arms),
            phase4_arm_refusals=tuple(
                mso.InputDocument.read(path) for path in self.phase4_arm_refusals
            ),
            battery=None if self.battery is None else mso.InputDocument.read(self.battery),
            day_of_year=(
                None if self.day_of_year is None else mso.InputDocument.read(self.day_of_year)
            ),
        )

    def argv(self) -> list[str]:
        given = [] if self.supplementaries is None else [str(self.supplementaries)]
        battery = [] if self.battery is None else ["--battery-record", str(self.battery)]
        doy = [] if self.day_of_year is None else ["--day-of-year-record", str(self.day_of_year)]
        arms = [a for path in self.phase4_arms for a in ("--phase4-arm-verdict", str(path))]
        refusals = [
            a for path in self.phase4_arm_refusals for a in ("--phase4-arm-refusal", str(path))
        ]
        return [
            *(["--supplementaries-record", *given] if given else []),
            *battery,
            *doy,
            *arms,
            *refusals,
            *self._argv(),
        ]

    def _argv(self) -> list[str]:
        return [
            "--phase1-verdict", str(self.phase1),
            "--phase3-record", str(self.phase3),
            "--phase4-verdict", str(self.phase4),
            "--phase4-clone-verdict", str(self.phase4_clone),
            "--phase5-record", str(self.phase5),
            "--demotions", str(self.demotions),
            "--out", str(self.out),
            "--repo", str(self.repo.path),
            "--registered", str(self.registered_path),
            "--lock-record", str(self.lock_record),
        ]  # fmt: skip

    def rewrite_phase3(self, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
        """Replace the Phase-3 record with one whose body is :func:`recs.phase3_body`'s at ``body``."""
        self.phase3.unlink()
        _phase3(self, monkeypatch, **body)

    def write_gate(self, gate: LockInRecord) -> None:
        self.demotions.unlink()
        write_lock_in_demotions(
            gate,
            self.demotions,
            registration=self.repo.registration,
            lock_record_sha256=hashlib.sha256(self.lock_record.read_bytes()).hexdigest(),
            demoted_tests=gate.demoted_tests,
            demoted_test_reasons=gate.demoted_test_reasons,
        )

    def write_tests(
        self, tests: Mapping[str, tuple[str, ...]], reasons: Mapping[str, tuple[str, ...]]
    ) -> None:
        """Rewrite K's demotions file with these battery-test demotions, its outcomes as they are."""
        held = read_lock_in_demotions(
            self.demotions, registration=self.repo.registration, lock_record=self.lock_record
        )
        self.write_gate(
            dataclasses.replace(held, demoted_tests=dict(tests), demoted_test_reasons=dict(reasons))
        )


def _phase1_seen(world: World) -> dict[str, Any]:
    seen = admit_archive_run(
        world.phase1, synthetic_stand_in=False, git_head=world.repo.registration
    )
    assert seen is not None
    return seen


def _error_list_archive(tmp: Path) -> Path:
    """Where the world keeps §8's error-list arm's cleaning (``p4arms.write_error_list_archive``)."""
    return tmp / "p4arm_error_list_archive"


def _phase1_cleaning(world: World, *, error_list: bool) -> dict[str, Any]:
    """What a real run records of the cleanings it read (``phase1_cleaning``): each archive read
    by the drivers' own reading against the world's Phase-1 verdict
    (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`), the primary analysis's the
    Phase-4 run's, and the error-list arm's where the run read one (``None`` where not)."""
    seen, r = _phase1_seen(world), world.repo.registration
    return {
        "primary": read_released_cleaning(world.phase4_setup.archive, git_head=r, phase1_seen=seen),
        "error_list": read_released_cleaning(
            _error_list_archive(world.tmp), git_head=r, phase1_seen=seen, arm="error_list"
        )
        if error_list
        else None,
    }


def _phase3(
    world: World, monkeypatch: pytest.MonkeyPatch, *, error_list_read: bool = False, **body: Any
) -> None:
    """The Phase-3 record at ``body`` (:func:`recs.phase3_body`), as the real run writes it; it
    names the error-list arm's cleaning where ``error_list_read`` (the run was given the archive)."""
    config = Phase3Config.from_registered(world.registered)
    period_events = tuple(json.loads(world.phase5.read_text())["period_events"])
    defaults: dict[str, Any] = {"period_events": period_events}
    recs.write_phase3_record(
        recs.phase3_body(config=config, **{**defaults, **body}),
        world.phase3,
        config=config,
        commit=world.repo.registration,
        phase1_seen=_phase1_seen(world),
        cleaning=_phase1_cleaning(world, error_list=error_list_read),
        manifest=recs.tie_manifest(world.repo.blobs),
        monkeypatch=monkeypatch,
        era_check=world.era,
    )


@pytest.fixture
def world(
    repo: Repo,
    phase5_dry: dict[str, Any],
    setup: Setup,  # noqa: F811 -- Phase 4's real driver, its pins on its own fixture span
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> World:
    r = repo.registration
    manifest = recs.tie_manifest(repo.blobs)
    # R's auxiliary manifest, which the composer reads from its own checkout, is the scratch R's.
    monkeypatch.setattr(aux, "DEFAULT_MANIFEST_PATH", repo.path / aux.MANIFEST_REL)
    # K's registered values, tied to R, its Phase-5 floor the fixture run's (1e-3) and its period
    # floor the document's 1.437e-3, the run's too.
    document = _document()
    document["registration_commit"] = r
    document["floors"]["phase5_joint_rbf"] = 1e-3
    registered_path = _written(document, tmp_path)
    registered = load_registered(registered_path)
    lock_record = tmp_path / "k" / "calibration_lock_record.yaml"
    lock_record.parent.mkdir()
    lock_record.write_text(
        lock_record_text(
            CalibrationLockRecord(r, (VerdictFileEntry("v.json", "control", "0" * 64, 1, r),))
        )
    )
    demotions = tmp_path / "lock_in_demotions.json"
    gate = Gate()
    assert registered.battery.surviving_tests == _K_SURVIVING, "the default K moved"
    write_lock_in_demotions(
        gate,
        demotions,
        registration=r,
        lock_record_sha256=hashlib.sha256(lock_record.read_bytes()).hexdigest(),
        demoted_tests=gate.demoted_tests,
        demoted_test_reasons=gate.demoted_test_reasons,
    )
    # Phase 1's verdict at R, with the manifest every verdict carries.
    phase1 = recs.write_json(
        tmp_path / "p1" / "phase1_reproduction.json",
        {**phase1_envelope(r), "import_manifest": manifest},
    )
    # Phase 4's real driver at R, released on that verdict; its fit keeps its draw in the real
    # cache, which §8's arms read (:func:`_phase4_arms`).
    monkeypatch.setattr(drv, "start_state", lambda _driver: r)
    p4arms.install_arm_substitutes(monkeypatch, r)
    setup.phase1_verdict.write_bytes(phase1.read_bytes())
    # §8's error-list arm's cleaning, which Phase 1 makes before its reproduction and names in the
    # verdict beside the primary's (2026-12-06): the Phase-5 record's arm and §8's Phase-4 arm
    # (_phase4_arms) read it.
    p4arms.write_error_list_archive(_error_list_archive(tmp_path), git_head=r)
    setup.name_the_cleaning(_error_list_archive(tmp_path), arm="error_list")
    _run_all(setup)
    # The run's cleaning, once made, is named in the verdict that released it, as Phase 1's
    # reproduce names the cleaning it read (Setup.cleaned): that verdict is the one every record
    # here is released on and the one the composer is given.
    phase1.write_bytes(setup.phase1_verdict.read_bytes())
    release_beside(phase1).write_bytes(release_beside(setup.phase1_verdict).read_bytes())
    for path in (setup.out / VERDICT_FILE, setup.clone_out / CLONE_VERDICT_FILE):
        doc = json.loads(path.read_text())
        doc["import_manifest"] = manifest
        path.write_text(json.dumps(doc))
    w = World(
        repo=repo,
        tmp=tmp_path,
        registered_path=registered_path,
        registered=registered,
        lock_record=lock_record,
        demotions=demotions,
        phase1=phase1,
        phase3=tmp_path / "p3" / "phase3_record.json",
        phase4=setup.out / VERDICT_FILE,
        phase4_clone=setup.clone_out / CLONE_VERDICT_FILE,
        phase5=tmp_path / "p5" / "phase5_record.json",
        phase4_setup=setup,
        out=tmp_path / "report",
        era=recs.era_decision(tmp_path / "era"),
    )
    w.phase3.parent.mkdir()
    recs.write_json(
        w.phase5,
        recs.realised_phase5(
            phase5_dry,
            config=asdict(p5.Phase5Config.from_registered(registered)),
            commit=r,
            phase1_seen=_phase1_seen(w),
            cleaning=_phase1_cleaning(w, error_list=True),
            manifest=manifest,
            era_check=w.era,
        ),
    )
    _phase3(w, monkeypatch)
    monkeypatch.setattr(script, "start_state", lambda _driver: r)
    monkeypatch.setattr(script, "unmoved", lambda _commit, _driver: None)
    return w


# ------------------------------------------------------------------------------ the assembly


def _typed_inputs(world: World) -> OutcomeInputs:
    """The assembly's inputs typed here from the records' own fields, read by hand."""
    p3 = json.loads(world.phase3.read_text())
    p4 = json.loads(world.phase4.read_text())
    p5doc = json.loads(world.phase5.read_text())
    p = p4["result"]["aggregate"]["headline"]["p_value"]
    q = p4["result"]["structure_q"]
    return OutcomeInputs(
        verdict=Verdict(p3["verdict"]),
        test_a_zone=Zone(p3["zones"]["A"]),
        test_b_zone=Zone(p3["zones"]["B"]),
        test_c_zone=Zone(p3["zones"]["C"]),
        locus=None if p3["locus"] is None else LevelLocus(p3["locus"]),
        phase4_enrichment=p < 0.01,
        phase4_event_independent_anomalies=p >= 0.01 and q > 18.42,
        phase5=Phase5Resolution(p5doc["primary"]["zone"]["resolution"]),
        genuineness_gate=GenuinenessGate(p3["gate"]["verdict"]),
        phase1_integrity_reproduced=True,
    )


class TestTheOutcome:
    @pytest.mark.parametrize(
        ("zones", "verdict", "robust", "locus", "gate"),
        [
            (("indeterminate", "clean_null", "marginal"), "inconclusive", False, None, "survived"),
            (
                ("clean_rejection", "marginal", "indeterminate"),
                "suggestive_confirmation",
                True,
                "correlation",
                "survived",
            ),
            (
                ("clean_rejection", "clean_rejection", "clean_null"),
                "strong_rejection",
                True,
                "directional",
                "triggered",
            ),
        ],
    )
    def test_the_report_assembles_the_outcome_from_the_records_own_fields(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        zones: tuple[str, str, str],
        verdict: str,
        robust: bool,
        locus: str | None,
        gate: str,
    ) -> None:
        """Each cell's verdict is §7.2's of its zones; the report's outcome is the assembly's on the
        records' fields, and its zones the record's, in their places."""
        world.rewrite_phase3(
            monkeypatch,
            zones=zones,
            verdict=verdict,
            window_robust=robust,
            locus=locus,
            gate=gate,
        )
        report = mso.compose_outcome_report(world.inputs())
        expected = assemble_reported_outcome(_typed_inputs(world), Gate())
        assert report["outcome"] == mso.reported_outcome_report(expected)
        assert report["phase3"]["zones"] == dict(zip("ABC", zones, strict=True))
        assert report["phase3"]["locus"] == locus

    def test_a_triggered_gate_on_a_rejection_reads_outcome_7(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7: the §6.8.6 gate runs first on a rejection surviving Test D and, when it triggers,
        gives Outcome 7. Changed 2026-12-06: its standing was undetermined, the gate holding 7
        unreachable with no control named; since then the gate reads 7 through §10's map, and 7
        takes its §6.8.6 standing. Oracle: §10's row "§6.8.6 gate-validation ... demotes 1, 4, 6, 7,
        12": confirmatory where K's file demotes nothing, exploratory naming the validation where
        it fails; and, on a file in the old shape, undetermined still, with the ledger's count
        incomplete."""
        world.rewrite_phase3(
            monkeypatch,
            zones=("clean_rejection", "clean_rejection", "clean_null"),
            verdict="strong_rejection",
            window_robust=True,
            locus="correlation",
            gate="triggered",
        )
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["outcome"] == BaseOutcome.INSTRUMENTAL_CONFOUNDS.value
        assert outcome["standing"] == LockInStanding.CONFIRMATORY.value
        assert report["ledger"]["unread_sources"] == []
        row = ("genuineness_validation",)
        world.write_gate(Gate(demoted=dict.fromkeys((1, 4, 6, 7, 12), row)))
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["outcome"]["standing"] == LockInStanding.EXPLORATORY.value
        assert written["outcome"]["demoted_by"] == list(row)
        world.write_gate(Gate(unheld=(7, 9, 10)))
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["standing"] == LockInStanding.UNDETERMINED.value
        assert report["ledger"]["unread_sources"] == [UNREAD_UNDETERMINED_STANDING]

    def test_a_full_null_reads_outcome_2_confirmatory(self, world: World) -> None:
        """§7.4 Outcome 2: all three tests clean null, Phase 4 not enriched, and Q under its band
        (the substituted scan's Q is 7.18), Phase 1 reproduced; Phase 5 at B = 99 cannot reach a
        clean rejection (its smallest p is 0.01)."""
        typed = _typed_inputs(world)
        assert (typed.test_a_zone, typed.test_b_zone, typed.test_c_zone) == (Zone.CLEAN_NULL,) * 3
        assert typed.phase4_enrichment is False
        assert typed.phase4_event_independent_anomalies is False
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["outcome"] == BaseOutcome.FULL_NULL.value
        assert outcome["standing"] == LockInStanding.CONFIRMATORY.value
        assert report["outcome_13_reading"]["reported"] is False

    def test_a_demoted_outcome_is_exploratory_and_a_ledger_entry(self, world: World) -> None:
        """§10's first bullet: the outcome is reported as exploratory, naming the failed control,
        and §12.1 counts it (amendment 2026-11-28, sixth entry)."""
        base = mso.compose_outcome_report(world.inputs())["outcome"]["outcome"]
        gate = Gate(demoted={base: ("phase4_anomaly_scan",)})
        world.write_gate(gate)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == base  # the routing is unchanged
        assert report["outcome"]["standing"] == LockInStanding.EXPLORATORY.value
        assert report["outcome"]["demoted_by"] == ["phase4_anomaly_scan"]
        demoted = [e for e in report["ledger"]["entries"] if e["key"] == f"outcome_{base}"]
        assert len(demoted) == 1 and demoted[0]["demoted_by"] == ["phase4_anomaly_scan"]

    def test_the_gate_s_demotions_are_read_from_the_k_step_s_file(self, world: World) -> None:
        """Through the file, not the object: a demotion written there reaches the report."""
        base = mso.compose_outcome_report(world.inputs())["outcome"]["outcome"]
        world.write_gate(Gate(demoted={base: ("xor_ablation",)}))
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["outcome"]["demoted_by"] == ["xor_ablation"]


def _phase5_relational(world: World) -> None:
    """Phase 5's carrying reading in the clean-rejection zone, its zone written to match: p under
    0.005 and the statistic over its floor (§7.1). The carrying rule's own p is 5/10,001, so the
    carrying p is twice it, 10/10,001 (§6.7, :func:`_carried`)."""

    def change(d: dict[str, Any]) -> None:
        reading, zone = d["primary"]["reading"], d["primary"]["zone"]
        _carried(d["primary"], 5 / (_REGISTERED_B + 1), rezone=False, statistic=1.0)
        zone.update(
            zone="clean_rejection",
            p_value=reading["p"],
            joint_mmd2=1.0,
            effect_floor=reading["floor"],
            resolution="relational",
        )

    world.edit("phase5", change)


class TestASection75Pattern:
    def test_outcomes_8_and_13_together_are_a_mixed_pattern_with_both_readings(
        self, world: World
    ) -> None:
        """§7.4's preamble and Outcome 13 as amended 2026-11-13 (second entry): a pattern
        satisfying both Outcome 8 (Test A null, Phase 5 relational) and Outcome 13 (Phase 4
        enriched) is reported under §7.5 as a mixed pattern with both readings stated; a control
        demoting 8 is stated beside it and counted in the ledger (amendment 2026-11-28, seventh
        entry), and Outcome 13's reading is reported."""
        _phase5_relational(world)
        _enriched(world)
        world.write_gate(Gate(demoted={8: ("generator_iv",)}))
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["outcome"] is None
        assert outcome["section_7_5_label"] == "mixed patterns"
        assert outcome["satisfied_outcomes"] == [8, 13]
        assert outcome["standing"] == LockInStanding.NO_NAMED_OUTCOME.value
        readings = {r["outcome"]: r for r in outcome["section_7_5_readings"]}
        assert readings[8]["demoted_by"] == ["generator_iv"] and readings[13]["demoted_by"] == []
        assert report["outcome_13_reading"]["reported"] is True
        keys = {e["key"] for e in report["ledger"]["entries"]}
        assert "outcome_8" in keys and "outcome_13" not in keys
        assert report["phase5"]["resolution"] == "relational"


# --------------------------------------------------------------------------- Outcome 13's reading


def _no_period_events(d: dict[str, Any]) -> None:
    """The Phase-5 record of an event set with no period events: no period event named, and every
    arm's period reading given no block, so recorded not run with the reason the driver writes
    (``PERIOD_GIVEN_NO_BLOCK``, read from the network module), and each arm read by its central
    reading alone (§6.7, amendment 2026-12-07, second entry). No tile was read, so none left an egg
    out."""
    d["period_events"] = []
    for arm in (d["primary"], *d["arms"].values()):
        arm["period"] = {"not_run": PERIOD_GIVEN_NO_BLOCK, "n_blocks": 0}
        arm["period_eggs_left_out"] = {"tiles": 0, "eggs": 0}
        _retied(arm, d["provenance"]["config"])


def _enriched(world: World) -> None:
    """Phase 4 enriched: the headline's p below 0.01, the zone, the flag and Outcome 5 to match,
    and the two rules' p with ``full`` the smaller."""

    def change(d: dict[str, Any]) -> None:
        headline = d["result"]["aggregate"]["headline"]
        headline.update(p_value=0.001, significant=True)
        headline["full"]["p_value"] = 0.0006
        headline["central"]["p_value"] = 0.02
        d["result"].update(verdict_zone="enriched", event_independent_anomalies=False)

    world.edit("phase4", change)


class TestOutcome13sReading:
    """Amendment 2026-11-28 (third entry): "marginal reads (b); clean null reads (a);
    indeterminate, or the tension cell, reads that the design cannot tell. An event set with no
    period reading reads that the design cannot tell." The report states which Phase-4 rule carried."""

    @pytest.mark.parametrize(
        ("p", "interval", "zone", "reading"),
        [
            (0.03, (1e-6, 3e-6), Zone.MARGINAL, mso.OUTCOME_13_SPREAD_EFFECT),
            (0.6, (-2e-6, 1e-6), Zone.CLEAN_NULL, mso.OUTCOME_13_ARCHIVE_STRUCTURE),
            (0.1, (-2e-6, 1e-6), Zone.INDETERMINATE, mso.OUTCOME_13_CANNOT_TELL),
            (0.6, (1e-7, 1e-6), Zone.POWER_ESTIMATION_TENSION, mso.OUTCOME_13_CANNOT_TELL),
        ],
    )
    def test_the_period_reading_alone_decides(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        p: float,
        interval: tuple[float, float],
        zone: Zone,
        reading: str,
    ) -> None:
        world.rewrite_phase3(monkeypatch, period_p=p, period_interval=interval)
        _enriched(world)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.LABEL_FREE_ENRICHMENT.value
        o13 = report["outcome_13_reading"]
        assert o13["reading"] == reading
        assert o13["period_reading"]["zone"] == zone.value
        assert o13["phase4_carrying_rule"] == "full"
        # §7.1 read here: the period reading alone, against the carrying half's own floor.
        floor = world.registered.floors.period_keep
        assert o13["period_reading"]["floor"] == floor
        assert (
            zone_of(
                p,
                effect_exceeds_threshold=-1e-6 > floor,
                effect_ci_excludes_null=interval[0] > 0.0,
            )
            is zone
        )

    def test_the_carrying_half_s_floor_is_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A sign-flipping half carrying is read against its own floor (§9.2's period_flip)."""
        world.rewrite_phase3(monkeypatch, period_half="flip", period_p=0.6)
        _enriched(world)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["period_reading"]["floor"] == world.registered.floors.period_flip
        assert o13["period_reading"]["carrying_half"] == "flip"

    def test_an_event_set_with_no_period_reading_cannot_tell(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No period events in Phase 3 or Phase 5: the design cannot tell."""
        world.edit("phase5", _no_period_events)
        world.rewrite_phase3(monkeypatch, period_events=())
        _enriched(world)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["reading"] == mso.OUTCOME_13_CANNOT_TELL
        assert o13["period_reading"]["zone"] is None

    @pytest.mark.parametrize(
        ("period", "zone"),
        [
            ({"period_p": 0.03, "period_interval": (1e-6, 3e-6)}, Zone.MARGINAL),
            ({"period_p": 0.6, "period_interval": (-2e-6, 1e-6)}, Zone.CLEAN_NULL),
            ({"period_p": 0.1, "period_interval": (-2e-6, 1e-6)}, Zone.INDETERMINATE),
            ({"period_p": 0.6, "period_interval": (1e-7, 1e-6)}, Zone.POWER_ESTIMATION_TENSION),
            ({"period_events": ()}, None),
        ],
        ids=["marginal", "clean_null", "indeterminate", "tension", "no_period_reading"],
    )
    def test_the_reported_anomaly_is_stated_in_every_reading(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        period: dict[str, Any],
        zone: Zone | None,
    ) -> None:
        """§7.4 Outcome 13, after the three readings and with no condition: "The result is a
        **reported anomaly**: the disagreement stated explicitly, roster composition and seasonal
        period named as the unmatched covariates". The oracle is that sentence: the two covariates
        are its words, and the disagreement is Phase 4 enriched beside a Test A that does not
        reject. Review round 3, K1: these were stated inside reading (a)'s text alone, so the
        three other cells named no covariate and no reading stated the disagreement."""
        if zone is None:
            world.edit("phase5", _no_period_events)
        world.rewrite_phase3(monkeypatch, **period)
        _enriched(world)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["period_reading"]["zone"] == (None if zone is None else zone.value)
        anomaly = o13["reported_anomaly"]
        assert anomaly["unmatched_covariates"] == ["roster composition", "seasonal period"]
        assert anomaly["disagreement"] == mso.OUTCOME_13_DISAGREEMENT
        # The disagreement names both sides: Phase 4's enrichment and Test A not rejecting.
        assert "§6.6's enrichment criterion" in anomaly["disagreement"]
        assert "Test A) does not reject" in anomaly["disagreement"]

    @pytest.mark.parametrize(
        # The headline's min-p, 0.001 (``_enriched``), lies between the smaller rule's p and twice
        # it, as the Phase-4 reading holds it to (review round 13).
        ("full", "central", "rule"),
        [(0.02, 0.0006, "central"), (0.0008, 0.0008, "both")],
    )
    def test_the_phase4_rule_that_carried_is_the_smaller_p(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        full: float,
        central: float,
        rule: str,
    ) -> None:
        """§6.6's min-p reads the smaller of the two rules' p at the calendar."""
        world.rewrite_phase3(monkeypatch, period_p=0.6)
        _enriched(world)

        def rules(d: dict[str, Any]) -> None:
            headline = d["result"]["aggregate"]["headline"]
            headline["full"]["p_value"] = full
            headline["central"]["p_value"] = central

        world.edit("phase4", rules)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["phase4_carrying_rule"].startswith(rule)
        assert o13["phase4_rule_p"] == {"full": full, "central": central}


# ------------------------------------------------------------------------------- the lag reading


def _rejecting(world: World, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
    """Test A and B clean rejections, Test C clean null, robust: §7.2's strong rejection, with the
    gate's verdict and §7.6's locus."""
    world.rewrite_phase3(
        monkeypatch,
        zones=("clean_rejection", "clean_rejection", "clean_null"),
        verdict="strong_rejection",
        window_robust=True,
        locus="correlation",
        gate="survived",
        **body,
    )


class TestTheLagReading:
    """§7.8-C2: FLAT if γ̂₁ > 1.96 SE(γ̂₁) and d > 1.96 SE(d); DECAYING if γ̂₁ is so resolved and
    d < −1.96 SE(d); UNRESOLVED otherwise, with d = γ̂₂ − γ̂₁/2."""

    @pytest.mark.parametrize(
        ("gammas", "reading"),
        [
            ((0.0, 1.0, 1.0), "flat"),  # d = 0.5, SE(d) = sqrt(0.01 + 0.0025) ≈ 0.112
            ((0.0, 1.0, 0.0), "decaying"),  # d = -0.5
            ((0.0, 1.0, 0.5), "unresolved"),  # d = 0
            ((0.0, 0.1, 1.0), "unresolved"),  # γ̂₁ = 0.1 is under 1.96 · 0.1
        ],
    )
    def test_the_reading_is_the_carrying_rules_readout(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        gammas: tuple[float, float, float],
        reading: str,
    ) -> None:
        covariance = [[0.01, 0.0, 0.0], [0.0, 0.01, 0.0], [0.0, 0.0, 0.01]]
        _rejecting(
            world,
            monkeypatch,
            lag_excess=dict(enumerate(gammas)),
            lag_covariance=covariance,
        )
        lag = mso.compose_outcome_report(world.inputs())["lag_reading"]
        assert lag["read"] is True and lag["reading"] == reading and lag["rule"] == "central"
        assert lag["gamma1_z"] == pytest.approx(gammas[1] / 0.1)
        assert lag["contrast"] == pytest.approx(gammas[2] - gammas[1] / 2)
        # d's z, d / SE(d): Var(γ̂₂ − γ̂₁/2) = 0.01 + 0.01/4 on the diagonal covariance.
        se_d = math.sqrt(0.01 + 0.01 / 4)
        assert lag["contrast_se"] == pytest.approx(se_d)
        assert lag["contrast_z"] == pytest.approx((gammas[2] - gammas[1] / 2) / se_d)
        assert lag["lag_excess"]["0"] == gammas[0]

    def test_a_zero_variance_reports_no_z(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.8-C2 reports γ̂₁ and d with their z beside the reading; with a zero variance there is
        no z to report, and the report is still composed, stating none. Oracle: a covariance of
        zeros gives SE(γ̂₁) = SE(d) = 0, and a z is a ratio over its SE. The reading is the rule's
        own on it: γ̂₁ = 1 > 1.96 · 0 and d = 0.5 > 1.96 · 0, so FLAT."""
        _rejecting(
            world,
            monkeypatch,
            lag_excess={0: 0.0, 1: 1.0, 2: 1.0},
            lag_covariance=[[0.0] * 3 for _ in range(3)],
        )
        lag = mso.compose_outcome_report(world.inputs())["lag_reading"]
        assert lag["read"] is True and lag["reading"] == "flat"
        assert (lag["gamma1_se"], lag["contrast_se"]) == (0.0, 0.0)
        assert lag["gamma1_z"] is None and lag["contrast_z"] is None

    def test_it_is_not_read_without_a_test_a_rejection(self, world: World) -> None:
        lag = mso.compose_outcome_report(world.inputs())["lag_reading"]
        assert lag["read"] is False


# ----------------------------------------------- what the report states beside a reading (2026-12-04)

_PREREG = (_ROOT / "docs" / "pre_registration.md").read_text(encoding="utf-8")


#: §6.1's 24 combinations, typed from its text: "For each window size T ∈ {60, 300, 900, 3600}
#: seconds and each truncation depth L ∈ {4, 5, 6}", under the linear and the RBF kernel.
_SECTION_6_1_CELLS: frozenset[tuple[int, int, str]] = frozenset(
    (t, depth, kernel)
    for t in (60, 300, 900, 3600)
    for depth in (4, 5, 6)
    for kernel in ("linear", "rbf")
)
#: §6.1: "Headline result: L = 5, T = 900 s, linear kernel."
_HEADLINE_CELL = (900, 5, "linear")
#: §6.4's twelve, typed from its list: start shifts of ±1, ±5, ±15 and ±30 minutes, and duration
#: changes of ±25% and ±50%, under the driver's labels.
_SECTION_6_4_PERTURBATIONS: frozenset[str] = frozenset(
    {f"start{s:+d}s" for s in (-1800, -900, -300, -60, 60, 300, 900, 1800)}
    | {f"duration*{x}" for x in (0.5, 0.75, 1.25, 1.5)}
)
#: §6.4: "the start shifts of ±1 minute and the duration changes of ±25%".
_SECTION_6_4_FOUR: frozenset[str] = frozenset(
    {"start-60s", "start+60s", "duration*0.75", "duration*1.25"}
)


def _prereg_section(heading: str, until: str) -> str:
    """The pre-registration's text from the line starting ``heading`` to the one starting ``until``,
    its Markdown emphasis and code marks removed and its whitespace collapsed."""
    start = _PREREG.index(f"\n{heading}") + 1
    text = _PREREG[start : _PREREG.index(f"\n{until}", start)]
    return " ".join(text.replace("**", "").replace("`", "").replace("*", "").split())


#: §9.2's provisional c = 1 profile, (e)'s: the c = 1 column beside each c = 0.5 profile below.
_SHARES_C1 = (-0.0, 0.05, 0.03, 0.65, 0.27)


def _locus_block(shares: tuple[float, ...], odd: float, persistence: float) -> dict[str, Any]:
    """A carrying-locus block's §7.6 quantities, replacing the fixture's."""
    return {
        "total_mmd_squared": 4.2e-4,
        "level_share": dict(enumerate(shares, 1)),
        "level_share_unscaled": dict(enumerate(_SHARES_C1, 1)),
        "odd_share": odd,
        "persistence_share": persistence,
    }


def _rejecting_with(world: World, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
    """:func:`_rejecting`'s strong rejection, its locus and every other field ``body``'s."""
    fields: dict[str, Any] = {
        "zones": ("clean_rejection", "clean_rejection", "clean_null"),
        "verdict": "strong_rejection",
        "window_robust": True,
        "locus": "correlation",
        "gate": "survived",
    }
    world.rewrite_phase3(monkeypatch, **{**fields, **body})


class TestTheLocusReading:
    """§7.6, as amended 2026-09-18 (both entries): a reading is reported with the quantities it was
    read from; a borderline directional read "with the full level profile, not forced"; a
    persistent profile reads "neither dominant" with π reported (``s1-level-locus-reporting``).

    The profiles are §7.6's own: the correlational one §9.2(e)'s c = 0.5 shares, the directional
    one §7.6's measured GCP-scale tilt, and the correlational one with π above 0.5 for "neither".
    Each sits in its region by §7.6's cuts, read here: level-2 ≥ 0.25 ∧ level-5 ≤ 0.15 ∧ π < 0.5;
    odd ≥ 0.5."""

    @pytest.mark.parametrize(
        ("locus", "shares", "odd", "persistence"),
        [
            ("correlation", (-0.02, 0.47, 0.08, 0.38, 0.04), 0.02, 0.12),
            ("directional", (0.43, 0.11, 0.35, 0.05, 0.07), 0.91, 0.66),
            ("neither", (-0.02, 0.47, 0.08, 0.38, 0.04), 0.02, 0.71),
        ],
    )
    def test_the_reading_carries_the_quantities_it_was_read_from(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        locus: str,
        shares: tuple[float, ...],
        odd: float,
        persistence: float,
    ) -> None:
        _rejecting_with(
            world, monkeypatch, locus=locus, carrying_locus=_locus_block(shares, odd, persistence)
        )
        block = _phase3_doc(world)["test_b_carrying_locus"]
        reading = mso.compose_outcome_report(world.inputs())["locus_reading"]
        assert (reading["read"], reading["locus"], reading["rule"]) == (True, locus, "central")
        # The record's own values, each in its place: c = 0.5's profile, c = 1's beside it.
        assert reading["level_share"] == block["level_share"]
        assert reading["level_share"] == {str(n): v for n, v in enumerate(shares, 1)}
        assert reading["level_share_c1"] == block["level_share_unscaled"]
        assert reading["odd_share"] == block["odd_share"] == odd
        assert reading["persistence_share"] == block["persistence_share"] == persistence
        assert reading["total_mmd_squared"] == block["total_mmd_squared"]
        assert (reading["c_phi"], reading["tau"]) == (0.5, 3)
        assert reading["cuts"] == {
            "correlation_level2_share_at_least": 0.25,
            "correlation_level5_share_at_most": 0.15,
            "correlation_persistence_share_below": 0.5,
            "directional_odd_share_at_least": 0.5,
        }
        assert ("disclosure" in reading) is (locus == "neither")
        assert "carrying_half" not in reading

    def test_a_neither_reading_carries_section_7_6_s_disclosure(self) -> None:
        """§7.6: "Neither dominant → reported as 'total MMD elevated, no single mechanism
        localised'; no mechanistic claim" — the phrase as the document writes it."""
        section = _prereg_section("### 7.6", "### 7.7")
        phrase = "total MMD elevated, no single mechanism localised"
        assert f'"{phrase}"; no mechanistic claim' in section
        assert f'"{phrase}"; no mechanistic claim' in mso.LOCUS_NEITHER_DISCLOSURE

    def test_under_the_period_rule_the_carrying_half_is_beside_them(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.6, under two window rules (amendment 2026-11-25): "the half that carried the
        rejection is reported beside them". The record's half is the sign-flipping one here."""
        _rejecting_with(world, monkeypatch, carrier="period", period_half="flip")
        reading = mso.compose_outcome_report(world.inputs())["locus_reading"]
        assert reading["rule"] == "period"
        assert reading["carrying_half"] == _phase3_doc(world)["period_rule"]["carrying_half"]
        assert reading["carrying_half"] == "flip"

    def test_it_is_not_read_without_a_test_a_rejection(self, world: World) -> None:
        reading = mso.compose_outcome_report(world.inputs())["locus_reading"]
        assert reading["read"] is False
        assert "level_share" not in reading


class TestOutcome8sEffectSize:
    """§7.4 Outcome 8's detection-margin caveat: an Outcome-8 call is reported with the
    effect-size proximity to ρ* noted (``s1-outcome-report-obligations``). The oracle is the
    record's own fields and K's registered values; the values are distinct, so a swap is seen."""

    def test_an_outcome_8_call_states_test_a_against_the_boundary(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The period rule carries Test A's decision, so its floor (the sign-keeping half's) is not
        # the central one, and the two blocks below cannot be read for each other.
        world.rewrite_phase3(
            monkeypatch,
            carrier="period",
            decision={"p": 0.7, "statistic": 3e-6, "floor": world.registered.floors.period_keep},
            grid_p={(900, 5, "linear"): 0.35},
        )
        _phase5_relational(world)
        report = mso.compose_outcome_report(world.inputs())
        assert (
            report["outcome"]["outcome"]
            == BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
        )
        doc = _phase3_doc(world)
        central = next(
            c
            for c in doc["test_a_grid"]
            if (c["T_seconds"], c["depth"], c["kernel"]) == (900, 5, "linear")
        )
        recorded = doc["test_a_decision"]
        assert recorded["floor"] == world.registered.floors.period_keep
        assert recorded["floor"] != world.registered.effect_threshold
        assert report["outcome_8_reading"] == {
            "reported": True,
            "caveat": mso.OUTCOME_8_MARGIN_CAVEAT,
            "test_a_zone": "clean_null",
            "decision": {
                "carrier": "period",
                "p": 0.7,
                "statistic": 3e-6,
                "floor": recorded["floor"],
            },
            "central": {
                "p": 0.35,
                "statistic": central["mmd_squared"],
                "floor": world.registered.effect_threshold,
            },
            "rho_star": world.registered.rho_star,
            "band": {
                "binding_consequence_i": mso.OUTCOME_8_BAND_CONSEQUENCE,
                "as_measured": mso.OUTCOME_8_BAND_AS_MEASURED,
                "measured_at": mso.OUTCOME_8_BAND_MEASURED_AT,
                "at_the_zones": mso.OUTCOME_8_BAND_AT_THE_ZONES,
            },
        }

    def test_the_band_is_stated_as_section_7_4_records_it(self) -> None:
        """Binding consequence (i) and the band as measured are §7.4's own words (oracle: the
        pre-registration's §7.4, emphasis removed); the α the routings count at is the one
        amendment 2026-11-10 (sixth entry) states, and the zones' routings are named as owed."""
        section = _prereg_section("### 7.4", "### 7.5")
        assert mso.OUTCOME_8_BAND_CONSEQUENCE in section
        assert mso.OUTCOME_8_BAND_AS_MEASURED in section
        assert "count a rejection at α = 0.05 on each test" in section  # noqa: RUF001 (§7.4's alpha, verbatim)
        assert "alpha = 0.05" in mso.OUTCOME_8_BAND_MEASURED_AT
        assert "s1-generator-routing-at-zones" in mso.OUTCOME_8_BAND_AT_THE_ZONES

    def test_outcomes_8_and_13_together_state_it_too(self, world: World) -> None:
        """§7.4's preamble: the §7.5 pattern satisfying both is reported "with both readings
        stated", Outcome 8's among them."""
        _phase5_relational(world)
        _enriched(world)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] is None
        assert report["outcome"]["satisfied_outcomes"] == [8, 13]
        assert report["outcome_8_reading"]["reported"] is True

    def test_it_is_not_stated_without_outcome_8(self, world: World) -> None:
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.FULL_NULL
        assert report["outcome_8_reading"]["reported"] is False


def _outcome_1(world: World, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
    """§7.4 Outcome 1's pattern: a robust strong rejection with the correlation locus and the
    gate survived (:func:`_rejecting`), Phase 4 enriched and Phase 5 relational."""
    _rejecting(world, monkeypatch, **body)
    _enriched(world)
    _phase5_relational(world)


def _beside_s(report: Mapping[str, Any]) -> dict[str, Any]:
    """The report less S's reading and the inputs' hashes, which name the Phase-3 file's bytes."""
    return {k: v for k, v in report.items() if k not in ("signed_shift_reading", "inputs")}


#: One change each to the signed shift of a record whose Test A rejects (:func:`_rejecting`), each
#: seen by one audit alone: :func:`mso.signed_shift_failures`, or the parse. The record's block is
#: :func:`recs.signed_shift_block`'s excess. A text, a bool or a float where the driver writes a
#: number or a count reads back, through ``float()`` or ``int()``, as the record's own value, so
#: only the parse can see it.
_SIGNED_SHIFT_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "no_s_beside_a_rejection": lambda d: d.update(signed_shift=None),
    "no_s_field": lambda d: d.pop("signed_shift"),
    "s_from_another_b": lambda d: d["signed_shift"].update(B=_REGISTERED_B - 1),
    "an_excess_recorded_as_a_deficit": lambda d: d["signed_shift"].update(direction="deficit"),
    "an_excess_recorded_as_indeterminate": lambda d: d["signed_shift"].update(
        direction="indeterminate"
    ),
    # Not finite, beside the direction §7.4's rule reads it as (a NaN S is neither sign; an
    # infinite p is the deficit's, which the excess does not read), so only the finiteness sees it.
    "a_statistic_not_finite": lambda d: d["signed_shift"].update(
        statistic=float("nan"), direction="indeterminate"
    ),
    "a_p_not_finite": lambda d: d["signed_shift"].update(p_deficit=float("inf")),
    # A p outside [0, 1] beside an excess that does not read it: one failure, not a raise.
    "a_p_outside_its_range": lambda d: d["signed_shift"].update(p_deficit=1.5),
    "the_statistic_as_text": lambda d: _as_text(d["signed_shift"], "statistic"),
    "a_p_as_text": lambda d: _as_text(d["signed_shift"], "p_excess"),
    # True reads as 1.0, the deficit's p the excess cannot use, so only the parse sees it.
    "a_p_as_a_bool": lambda d: d["signed_shift"].update(p_deficit=True),
    "a_count_as_a_bool": lambda d: d["signed_shift"].update(n_events=True),
    "a_count_as_a_float": lambda d: d["signed_shift"].update(n_baselines=21.0),
    "b_as_a_float": lambda d: d["signed_shift"].update(B=float(_REGISTERED_B)),
    "a_direction_off_the_three": lambda d: d["signed_shift"].update(direction="up"),
    "an_extra_field": lambda d: d["signed_shift"].update(alpha=0.05),
    "a_field_missing": lambda d: d["signed_shift"].pop("n_baselines"),
    "not_a_block": lambda d: d.update(signed_shift=[d["signed_shift"]["statistic"]]),
    # Amendment 2026-12-08, eighth entry: S is read on the carrying rule's windows. The record's
    # carrier is the central rule, so S read on the period rule's tiles is a rule that does not
    # carry Test A, which the parse reads and only the carrier's check sees.
    "s_on_the_rule_not_carrying_test_a": lambda d: d["signed_shift"].update(rule="period"),
    "a_rule_off_the_two": lambda d: d["signed_shift"].update(rule="both"),
    "no_rule_as_before_a_1": lambda d: d["signed_shift"].pop("rule"),
}


class TestTheSignedShift:
    """§7.4 Outcome 8, binding consequence (iii): "whenever the set-level Test A rejects, the
    signed aggregate-shift statistic is reported alongside the verdict", with its two one-sided
    permutation p-values; Outcome 1's direction disclosure: "an Outcome-1 call additionally reports"
    it; and "the outcome stamp remains as the sign-blind rules produce it"
    (``s1-direction-of-shift-disclosure``; the owner's decision of 2026-12-07). The oracle is the
    record's own block (:func:`recs.signed_shift_block`, each direction typed from §7.4's rule),
    §7.4's sentences, and, for the stamp, the report composed with S taken away."""

    @staticmethod
    def _stated(block: Mapping[str, Any], zone: str, *, outcome_1: bool) -> dict[str, Any]:
        """S's reading as §7.4 states it: the record's block whole, beside the zone, the α its
        direction is read at (0.05, §6.4's arms' α the driver reads it at), §7.4's sentence for
        the direction, whether Outcome 1 is called, and the stamp."""
        return {
            "reported": True,
            "test_a_zone": zone,
            **block,
            "alpha": 0.05,
            "reading": mso.SIGNED_SHIFT_READINGS[block["direction"]],
            "outcome_1": outcome_1,
            "stamp": mso.SIGNED_SHIFT_STAMP,
        }

    def test_an_outcome_1_call_states_s_and_a_deficit_leaves_it_outcome_1(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``scripts/study1_outcome.py``: a deficit beside Outcome 1, the case Outcome 1's
        disclosure names, is stated with §7.4's sentence for a deficit, and Outcome 1 stands."""
        block = recs.signed_shift_block("deficit", B=_REGISTERED_B)
        _outcome_1(world, monkeypatch, signed_shift=block)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["outcome"]["outcome"] == BaseOutcome.STRONG_CONFIRMATION.value
        assert written["signed_shift_reading"] == self._stated(
            block, "clean_rejection", outcome_1=True
        )

    def test_a_marginal_test_a_states_it_without_outcome_1(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test A's marginal zone is a rejection (§7.4 Outcome 8 (iii), "whenever the set-level
        Test A rejects"): S is stated there too, with no Outcome 1 called or satisfied."""
        block = recs.signed_shift_block("indeterminate", B=_REGISTERED_B)
        world.rewrite_phase3(
            monkeypatch,
            zones=("marginal", "clean_rejection", "clean_null"),
            verdict="suggestive_confirmation",
            window_robust=True,
            locus="correlation",
            gate="survived",
            signed_shift=block,
        )
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert BaseOutcome.STRONG_CONFIRMATION.value not in [
            outcome["outcome"],
            *outcome["satisfied_outcomes"],
        ]
        assert report["signed_shift_reading"] == self._stated(block, "marginal", outcome_1=False)

    @pytest.mark.parametrize(
        ("zones", "verdict"),
        [
            (("clean_null", "clean_null", "clean_null"), "suggestive_null"),
            (("indeterminate", "clean_null", "marginal"), "inconclusive"),
        ],
    )
    def test_without_a_rejection_it_is_not_stated_and_says_why(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        zones: tuple[str, str, str],
        verdict: str,
    ) -> None:
        """The run computes no S where Test A does not reject, and the report says so, naming the
        zone, rather than stating nothing."""
        world.rewrite_phase3(monkeypatch, zones=zones, verdict=verdict, gate="survived")
        assert _phase3_doc(world)["signed_shift"] is None
        reading = mso.compose_outcome_report(world.inputs())["signed_shift_reading"]
        assert reading == {
            "reported": False,
            "test_a_zone": zones[0],
            "why": mso.SIGNED_SHIFT_NOT_REPORTED,
        }

    def test_the_outcome_is_the_same_with_s_present_and_absent(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.4: "the outcome stamp remains as the sign-blind rules produce it". On Outcome 1's
        pattern, the report with S in each direction, and with S taken from the composer's reading
        of the record, is the same report apart from S's own reading: the outcome, its standing,
        every other reading and the ledger. Absent is the composer's reader returning the record's
        reading with no S (a record whose Test A rejects and holds no S is refused, so this is the
        only way the composer meets a rejection without one)."""
        reports: dict[str, dict[str, Any]] = {}
        for direction in ("excess", "deficit", "indeterminate"):
            block = recs.signed_shift_block(direction, B=_REGISTERED_B)
            if not reports:
                _outcome_1(world, monkeypatch, signed_shift=block)
            else:
                _rejecting(world, monkeypatch, signed_shift=block)
            reports[direction] = mso.compose_outcome_report(world.inputs())
            assert reports[direction]["signed_shift_reading"]["direction"] == direction
        real = mso.read_phase3_record

        def no_s(doc: Mapping[str, Any], *, config: Phase3Config) -> mso.Phase3RecordReading:
            return dataclasses.replace(real(doc, config=config), signed_shift=None)

        monkeypatch.setattr(mso, "read_phase3_record", no_s)
        absent = mso.compose_outcome_report(world.inputs())
        assert absent["signed_shift_reading"]["reported"] is False
        assert absent["outcome"]["outcome"] == BaseOutcome.STRONG_CONFIRMATION.value
        for direction, report in reports.items():
            assert report["outcome"] == absent["outcome"], direction
            assert _beside_s(report) == _beside_s(absent), direction

    @pytest.mark.parametrize("name", sorted(_SIGNED_SHIFT_ONE_CHANGE))
    def test_one_change_to_s_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """Each change is one failure, and the reader refuses the record; the unchanged record
        reads (the mirror)."""
        _rejecting(world, monkeypatch)
        config = Phase3Config.from_registered(world.registered)
        doc = copy.deepcopy(_phase3_doc(world))
        assert doc["signed_shift"] == recs.signed_shift_block("excess", B=_REGISTERED_B)
        assert mso.phase3_record_failures(doc, config=config) == []
        _SIGNED_SHIFT_ONE_CHANGE[name](doc)
        failures = mso.phase3_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase3_record(doc, config=config)

    @pytest.mark.parametrize(
        ("name", "status"),
        [
            ("no_s_beside_a_rejection", 1),
            ("s_from_another_b", 1),
            ("an_excess_recorded_as_a_deficit", 1),
            ("a_statistic_not_finite", 1),
            ("a_p_outside_its_range", 1),
            ("a_p_as_text", 1),
            ("unchanged", 0),
        ],
    )
    def test_the_guards_refuse_through_the_driver(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str, status: int
    ) -> None:
        """Through ``scripts/study1_outcome.py``: a refusal exits 1 and writes nothing; the
        unchanged record whose Test A rejects exits 0."""
        _rejecting(world, monkeypatch)
        if name != "unchanged":
            world.edit("phase3", _SIGNED_SHIFT_ONE_CHANGE[name])
        assert script.main(world.argv()) == status
        assert (world.out / mso.OUTCOME_REPORT_FILE).exists() is (status == 0)

    def test_a_period_carrier_states_s_on_the_period_rule(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-08 (eighth entry): where the period rule carries Test A, S is read on
        its tiles and states the rule; the record reads with no failure, and S's block on the
        central rule beside that carrier is the one failure (the mirror of
        ``s_on_the_rule_not_carrying_test_a``)."""
        block = recs.signed_shift_block("excess", B=_REGISTERED_B, rule="period")
        _rejecting(world, monkeypatch, carrier="period", signed_shift=block)
        config = Phase3Config.from_registered(world.registered)
        doc = copy.deepcopy(_phase3_doc(world))
        assert mso.phase3_record_failures(doc, config=config) == []
        report = mso.compose_outcome_report(world.inputs())
        assert report["signed_shift_reading"]["rule"] == "period"
        doc["signed_shift"]["rule"] = "central"
        assert len(mso.phase3_record_failures(doc, config=config)) == 1

    def test_its_readings_are_section_7_4_s_words(self) -> None:
        """Oracle: the pre-registration's §7.4, emphasis removed; each direction's sentence is the
        one naming that direction."""
        section = _prereg_section("### 7.4", "### 7.5")
        named = {
            "deficit": "A deficit-direction rejection",
            "excess": "an excess direction",
            "indeterminate": "direction indeterminate",
        }
        assert set(mso.SIGNED_SHIFT_READINGS) == set(named)
        for direction, words in named.items():
            assert mso.SIGNED_SHIFT_READINGS[direction] in section, direction
            assert words in mso.SIGNED_SHIFT_READINGS[direction], direction
        assert mso.SIGNED_SHIFT_STAMP in section


class TestOutcome11sRate:
    """Amendment 2026-11-06: Outcome 11's sentence is stated on many true nulls, "and the report
    reads it with this rate beside it" (``s1-outcome-report-obligations``)."""

    def test_an_outcome_11_call_carries_the_rate_a_true_null_reads_it(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world.rewrite_phase3(
            monkeypatch,
            zones=("indeterminate", "clean_null", "marginal"),
            verdict="inconclusive",
            gate="survived",
        )
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.INSUFFICIENT_RESOLUTION
        assert report["outcome_11_reading"] == {
            "reported": True,
            "true_null_rate": "about 36%",
            "true_null_replicates": 172,
            "of": 475,
            "source": mso.OUTCOME_11_RATE_SOURCE,
        }

    def test_it_is_not_stated_without_outcome_11(self, world: World) -> None:
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome_11_reading"]["reported"] is False

    def test_the_rate_is_section_7_4_s_and_its_count_the_diagnostics(self) -> None:
        """§7.4 Outcome 11's note states "about 36% since amendment 2026-11-19 left it empty";
        the count is ``docs/phase6_diagnostics.md`` 2026-11-09's row for an ignored interval, its
        percentages of the 475 replicates left after the 2 rejections and 3 Outcome-8 ones."""
        note = _prereg_section("11. ", "12. ")
        assert "about 36% since amendment 2026-11-19 left it empty" in note
        diagnostics = (_ROOT / "docs" / "phase6_diagnostics.md").read_text(encoding="utf-8")
        assert "| for comparison, the interval ignored | 301 (63.4%) | 172 (36.2%) | 2 |" in (
            diagnostics
        )
        assert "(475 after the 2 rejections and 3 Outcome-8 replicates)" in diagnostics
        count, of = mso.OUTCOME_11_TRUE_NULL_COUNT
        assert (count, of) == (172, 475)
        assert round(100 * count / of, 1) == 36.2
        assert mso.OUTCOME_11_TRUE_NULL_RATE == "about 36%"


class TestTheGateWithNoVerdict:
    def test_a_rejection_it_has_no_verdict_on_carries_es_full_the_floor_and_the_readings(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7: a rejection §6.8.6's gate has no verdict on "is reported as a mixed pattern
        (§7.5) with its base pattern and the gate's readings beside it". The base pattern is
        Outcome 4's, the tree's partial leaf (correlation locus, Phase 5 relational, Test C clean
        null; amendment 2026-09-18, third entry); the gate's ES_full, floor and
        per-axis readings are the record's (``s1-outcome-report-obligations``)."""
        _rejecting_with(world, monkeypatch, gate="not_applicable")
        _phase5_relational(world)
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["section_7_5"] == SECTION_7_5_GATE_NOT_APPLICABLE
        assert outcome["base_pattern"] == BaseOutcome.LOCALISED_TO_CORRELATION
        recorded = _phase3_doc(world)["gate"]
        gate = report["genuineness_gate"]
        assert gate["verdict"] == recorded["verdict"] == "not_applicable"
        assert (gate["es_full"], gate["es_floor"]) == (recorded["es_full"], recorded["es_floor"])
        assert [{k: v for k, v in a.items() if k != "reads"} for a in gate["axes"]] == (
            recorded["axes"]
        )


def _grid_world(world: World, monkeypatch: pytest.MonkeyPatch, **grid_p: float) -> None:
    """A Phase-3 record whose §6.1 cells' p are ``grid_p``'s, keyed ``"T_depth_kernel"``."""
    cells = {}
    for name, p in grid_p.items():
        t, depth, kernel = name.removeprefix("t").split("_")
        cells[(int(t), int(depth), kernel)] = p
    world.rewrite_phase3(monkeypatch, grid_p=cells)


def _cells_by_key(doc: dict[str, Any]) -> dict[tuple[int, int, str], dict[str, Any]]:
    return {(c["T_seconds"], c["depth"], c["kernel"]): c for c in doc["test_a_grid"]}


class TestTheGridReading:
    """§6.1, "How the 24 are read" (amendment 2026-11-19, third entry; ``s1-test-a-grid-reading``).
    Rule 1: a window's reading is its linear, L = 5 combination, which rejects at p < 0.05; the
    other five are reported and not counted. Rules 2 and 3: beside a rejecting headline a window is
    not called replication or fragility; beside a silent one a rejecting window is not a
    rejection. The headline is the 900-s window's reading (amendment 2026-11-25, its scope)."""

    def test_each_window_s_reading_is_its_linear_l5_cell_and_the_others_are_not_counted(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _grid_world(
            world,
            monkeypatch,
            t60_5_linear=0.3,
            t300_5_linear=0.02,
            t900_5_linear=0.6,
            t3600_5_linear=0.04,
            t3600_5_rbf=0.01,
        )
        recorded = _cells_by_key(_phase3_doc(world))
        grid = mso.compose_outcome_report(world.inputs())["test_a_grid"]
        # The table states how many results it holds (§6.1's 4 × 3 × 2) and no count of how many
        # reject: its keys are exactly these (a change-detector for that absence, by design).
        assert grid["results"] == 24 == len(recorded)
        assert set(grid) == {
            "rule",
            "results",
            "headline_rejects",
            "split_at_the_headline",
            "windows",
            "rbf_cells_disclosure",
            "rates",
        }
        assert [w["T_seconds"] for w in grid["windows"]] == [60, 300, 900, 3600]
        others_expected = {(4, "linear"), (4, "rbf"), (5, "rbf"), (6, "linear"), (6, "rbf")}
        for window in grid["windows"]:
            t = window["T_seconds"]
            cell = recorded[(t, 5, "linear")]
            reading = window["reading"]
            assert (reading["depth"], reading["kernel"]) == (5, "linear")
            assert (reading["mmd_squared"], reading["p_value"]) == (
                cell["mmd_squared"],
                cell["p_value"],
            )
            assert reading["rejects"] is (cell["p_value"] < 0.05)
            others = {(o["depth"], o["kernel"]): o for o in window["others_reported_not_counted"]}
            assert set(others) == others_expected
            for key, other in others.items():
                assert other == recorded[(t, *key)]
        assert [w["reading"]["rejects"] for w in grid["windows"]] == [False, True, False, True]
        assert grid["windows"][2]["beside_the_headline"] == "the headline"

    def test_beside_a_rejecting_headline_no_window_is_replication_or_fragility(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A rejecting window is not called replication, a silent one not fragility; p = 0.05
        exactly does not reject (rule 1's "p < 0.05"). One of the other five at 900 s is silent,
        so the six there split, which is stated."""
        _grid_world(
            world,
            monkeypatch,
            t900_5_linear=0.01,
            t900_4_linear=0.2,
            t900_6_linear=0.01,
            t900_4_rbf=0.01,
            t900_5_rbf=0.01,
            t900_6_rbf=0.01,
            t60_5_linear=0.01,
            t300_5_linear=0.3,
            t3600_5_linear=0.05,
        )
        grid = mso.compose_outcome_report(world.inputs())["test_a_grid"]
        assert grid["headline_rejects"] is True
        beside = {w["T_seconds"]: w["beside_the_headline"] for w in grid["windows"]}
        assert beside == {
            60: mso.GRID_REJECTS_BESIDE_A_REJECTING_HEADLINE,
            300: mso.GRID_SILENT_BESIDE_A_REJECTING_HEADLINE,
            900: "the headline",
            3600: mso.GRID_SILENT_BESIDE_A_REJECTING_HEADLINE,
        }
        assert grid["split_at_the_headline"] is True
        assert grid["windows"][2]["split"] == mso.GRID_SPLIT_AT_THE_HEADLINE
        assert all("section_7_8_limitations_named" not in w for w in grid["windows"])

    def test_six_agreeing_at_900_s_are_no_split(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The mirror of the split: all six at 900 s reject beside the rejecting headline. The
        boundary p = 0.05 is not a rejection, so one of the six at exactly 0.05 is a split."""
        six = {f"t900_{d}_{k}": 0.01 for d in (4, 5, 6) for k in ("linear", "rbf")}
        _grid_world(world, monkeypatch, **six)
        grid = mso.compose_outcome_report(world.inputs())["test_a_grid"]
        assert grid["split_at_the_headline"] is False
        assert "split" not in grid["windows"][2]
        _grid_world(world, monkeypatch, **{**six, "t900_6_rbf": 0.05})
        assert mso.compose_outcome_report(world.inputs())["test_a_grid"]["split_at_the_headline"]

    def test_the_short_windows_bear_on_a2_beside_a_silent_headline(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The owner's mapping (2026-12-04): 60 s and 300 s, the windows shorter than the
        headline's, bear on A2 (within-window concentration); 3,600 s does not reject here, so it
        names none."""
        _grid_world(world, monkeypatch, t900_5_linear=0.3, t60_5_linear=0.01, t300_5_linear=0.02)
        by_t = {
            w["T_seconds"]: w
            for w in mso.compose_outcome_report(world.inputs())["test_a_grid"]["windows"]
        }
        for t in (60, 300):
            assert by_t[t]["section_7_8_limitations_named"] == ["A2"]
            assert by_t[t]["section_7_8_limitations_basis"] == {
                "A2": mso.GRID_SECTION_7_8_LIMITATION_BASIS["A2"]
            }
        assert "section_7_8_limitations_named" not in by_t[3600]

    def test_every_window_but_the_headline_is_tied_to_a_limitation_section_7_8_names(
        self,
    ) -> None:
        """The mapping covers exactly the windows rule 3 can reach, each names only §6.1's three,
        and each limitation's basis is a sentence of its own §7.8 paragraph (oracle: the
        pre-registration's text, emphasis removed)."""
        assert set(mso.GRID_SECTION_7_8_LIMITATIONS) == {60, 300, 3600}
        named = {a for v in mso.GRID_SECTION_7_8_LIMITATIONS.values() for a in v}
        assert named == set(mso.GRID_SECTION_7_8_LIMITATION_BASIS) == {"A1", "A2", "A4"}
        section = _prereg_section("### 7.8", "## 8.")
        for limitation, quote in mso.GRID_SECTION_7_8_LIMITATION_BASIS.items():
            start = section.index(f"{limitation} — ")
            paragraph = section[start : section.index(f"A{int(limitation[1]) + 1} — ", start)]
            assert quote in paragraph, limitation

    @pytest.mark.parametrize("headline_p", [0.3, 0.05])
    def test_beside_a_silent_headline_a_rejecting_window_is_not_a_rejection(
        self, world: World, monkeypatch: pytest.MonkeyPatch, headline_p: float
    ) -> None:
        """Rule 3, with the §7.8 limitations §6.1 names; no split is stated beside a silent
        headline, whatever the other five at 900 s read. A headline at p = 0.05 exactly is silent
        (rule 1's "p < 0.05")."""
        _grid_world(
            world,
            monkeypatch,
            t900_5_linear=headline_p,
            t900_4_linear=0.01,
            t3600_5_linear=0.01,
        )
        grid = mso.compose_outcome_report(world.inputs())["test_a_grid"]
        assert grid["headline_rejects"] is False
        assert grid["windows"][2]["reading"]["rejects"] is False
        assert grid["split_at_the_headline"] is None
        by_t = {w["T_seconds"]: w for w in grid["windows"]}
        assert by_t[3600]["beside_the_headline"] == mso.GRID_REJECTS_BESIDE_A_SILENT_HEADLINE
        assert by_t[3600]["section_7_8_limitations_named"] == ["A1", "A4"]
        assert by_t[3600]["section_7_8_limitations_basis"] == {
            "A1": mso.GRID_SECTION_7_8_LIMITATION_BASIS["A1"],
            "A4": mso.GRID_SECTION_7_8_LIMITATION_BASIS["A4"],
        }
        for t in (60, 300):
            assert by_t[t]["beside_the_headline"] == mso.GRID_SILENT_BESIDE_A_SILENT_HEADLINE
            assert "section_7_8_limitations_named" not in by_t[t]
        assert "split" not in by_t[900]

    def test_the_rates_are_printed_with_the_values_they_were_measured_at(
        self, world: World
    ) -> None:
        rates = mso.compose_outcome_report(world.inputs())["test_a_grid"]["rates"]
        assert rates["sets"] == 400
        assert rates["measured_at"] == {"c_phi": 0.5, "n_cal": 30, "m_events": 450}
        assert rates["locked"] == {
            "c_phi": world.registered.c_phi,
            "n_cal": world.registered.geometry.n_cal,
            "m_events": world.registered.geometry.m_events,
        }
        assert rates["at_the_locked_c_and_n_cal"] is True
        assert "at_the_locked_values" not in rates
        assert rates["rows"] == [dataclasses.asdict(row) for row in mso.GRID_RATES]
        assert rates["notes"] == list(mso.GRID_RATES_NOTES)

    @pytest.mark.parametrize("field", ["c_phi", "n_cal"])
    def test_rates_beside_another_locked_value_say_so(
        self, world: World, monkeypatch: pytest.MonkeyPatch, field: str
    ) -> None:
        """§6.1: if §9 locks another c, or an amendment changes N_cal, the rates are measured
        again. The report states the values they were measured at beside K's, and says when they
        differ; the record is re-written at K's c, so nothing else refuses."""
        registered = world.registered
        if field == "c_phi":
            registered = dataclasses.replace(registered, c_phi=1.0)
        else:
            geometry = dataclasses.replace(registered.geometry, n_cal=31)
            registered = dataclasses.replace(registered, geometry=geometry)
        world.registered = registered
        world.rewrite_phase3(monkeypatch)
        rates = mso.compose_outcome_report(world.inputs())["test_a_grid"]["rates"]
        assert rates["at_the_locked_c_and_n_cal"] is False
        assert rates["locked"] == {
            "c_phi": registered.c_phi,
            "n_cal": registered.geometry.n_cal,
            "m_events": registered.geometry.m_events,
        }
        assert rates["measured_at"] == {"c_phi": 0.5, "n_cal": 30, "m_events": 450}

    @pytest.mark.parametrize("m_events", [450, 467, 451])
    def test_rates_beside_another_m_alone_stand_and_state_both(
        self, world: World, monkeypatch: pytest.MonkeyPatch, m_events: int
    ) -> None:
        """The owner's decision of 2026-12-10 on round 3's K2 (amendment 2026-12-10, first entry):
        §6.1's rates stand at M = 450, the event count they were drawn at, and the report states
        that M beside K's; a change of M alone does not measure them again, so the flag, which
        compares the two values §6.1's re-measurement reads, still reads true. Oracle: the decision,
        at K's c = 0.5 and N_cal = 30 with M = 450, at §6.8.7's 467 and one off 450. Until
        2026-12-10 the report stated no M and its flag, then ``at_the_locked_values``, read true
        beside any (the protocol lens's probe ``k_grid.py``)."""
        registered = world.registered
        assert (registered.c_phi, registered.geometry.n_cal) == (0.5, 30)
        geometry = dataclasses.replace(registered.geometry, m_events=m_events)
        world.registered = dataclasses.replace(registered, geometry=geometry)
        world.rewrite_phase3(monkeypatch)
        rates = mso.compose_outcome_report(world.inputs())["test_a_grid"]["rates"]
        assert rates["at_the_locked_c_and_n_cal"] is True
        assert rates["measured_at"]["m_events"] == 450
        assert rates["locked"]["m_events"] == m_events

    def test_the_rates_are_section_6_1_s_table(self) -> None:
        """The document's own rows (§2.8): each row's five counts, read from the table under "How
        the 24 are read", in order."""
        lines = [
            line
            for line in _PREREG[_PREREG.index("\n### 6.1") : _PREREG.index("\n### 6.2")].split("\n")
            if line.startswith("| ") and not line.startswith("| the synthetic set holds")
        ]
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
        rho = "\N{GREEK SMALL LETTER RHO}"
        assert [row[0].replace(rho, "rho") for row in rows] == [r.holds for r in mso.GRID_RATES]
        for row, rate in zip(rows, mso.GRID_RATES, strict=True):
            counts = [int(c) for c in row[1:]]
            assert counts == [*(rate.by_window[t] for t in (60, 300, 900, 3600)), rate.all_four]

    def test_the_rates_notes_and_their_values_are_section_6_1_s(self) -> None:
        section = _prereg_section("### 6.1", "### 6.2")
        for note in mso.GRID_RATES_NOTES:
            assert note.removesuffix(".") in section, note
        assert "The rates are at §9's provisional c = 0.5 and N = 30 eggs." in section
        assert (mso.GRID_RATES_C, mso.GRID_RATES_N_CAL, mso.GRID_RATES_SETS) == (0.5, 30, 400)
        # The M they were drawn at (amendment 2026-12-10, first entry), as the run's design fixed it
        # before any replicate (``docs/phase3_diagnostics.md`` 2026-11-17). §6.1's sentence stating
        # it is not asserted here until that amendment is applied.
        design = " ".join(
            (_ROOT / "scripts" / "study1_robustness_grid.py").read_text(encoding="utf-8").split()
        )
        assert "Six cells of 400 replicate sets, at §9.2's geometry: 450 events against 4,500" in (
            design
        )
        assert mso.GRID_RATES_M_EVENTS == 450

    def test_the_rbf_disclosure_is_the_amendment_s_sentence(self) -> None:
        """Amendment 2026-11-28, "What it costs": "That is disclosed beside the RBF cells of
        §6.1's table"."""
        amendments = (_ROOT / "docs" / "amendments.md").read_text(encoding="utf-8")
        text = " ".join(amendments.replace("**", "").split())
        assert (
            f"{mso.GRID_RBF_DISCLOSURE} That is disclosed beside the RBF cells of §6.1's table."
            in (text)
        )


class TestTheTauRung:
    """§7.8-A6: the τ_s = 15 rung "is read at the level decomposition — per level, as power, not
    as a §7.6 locus", the pooled near-null disclosed as predicted dilution; no lag readout exists
    at τ_s = 15 (§6.2; ``s1-tau15-rung-reading``)."""

    def test_the_rung_is_reported_per_level_as_the_record_holds_it(self, world: World) -> None:
        # Distinct p per level and per kind, so a swap between the three is seen.
        def distinct(d: dict[str, Any]) -> None:
            block = d["tau_rung"]["test_b"]
            for i, key in enumerate(
                (
                    "level_p_values_max_statistic",
                    "level_p_values_unadjusted",
                    "level_p_values_bonferroni",
                )
            ):
                block[key] = {str(n): round(0.1 * i + 0.01 * n, 4) for n in range(1, 6)}

        world.edit("phase3", distinct)
        recorded = _phase3_doc(world)["tau_rung"]
        rung = mso.compose_outcome_report(world.inputs())["tau_rung"]
        b = recorded["test_b"]
        assert rung["tau"] == recorded["tau"] == 15
        assert rung["levels"] == [
            {
                "level": n,
                "mmd_squared": b["level_mmd_squared"][str(n)],
                "p_max_statistic": b["level_p_values_max_statistic"][str(n)],
                "p_unadjusted": b["level_p_values_unadjusted"][str(n)],
                "p_bonferroni": b["level_p_values_bonferroni"][str(n)],
                "share": b["level_share"][str(n)],
                "share_c1": b["level_share_unscaled"][str(n)],
            }
            for n in range(1, 6)
        ]
        assert (rung["c_phi"], rung["total_mmd_squared"]) == (b["c_phi"], b["total_mmd_squared"])
        assert (rung["max_statistic_p_value"], rung["bonferroni_p_value"]) == (
            b["max_statistic_p_value"],
            b["bonferroni_p_value"],
        )
        assert rung["pooled_test_a"] == {
            "mmd_squared": recorded["test_a"]["mmd_squared"],
            "p_value": recorded["test_a"]["p_value"],
        }
        assert rung["read_at"] == mso.TAU_RUNG_READ_AT
        assert rung["disclosure"] == mso.TAU_RUNG_DISCLOSURE
        assert rung["measured_power_at_rho_w"] == {
            "pooled_test_a_c1": 0.08,
            "pooled_test_a_c05": 0.14,
            "level_2": 0.52,
            "level_4": 0.58,
        }
        # §7.6 is read at τ_s = 3 only and no lag readout exists here: neither is in the block.
        assert not any("locus" in key or "lag" in key for key in rung)

    def test_the_measured_power_and_the_disclosure_are_a6_s(self) -> None:
        """§7.8-A6's own numbers and words, read from the document (§2.8)."""
        a6 = _prereg_section("**A6 —", "**A7 —")
        found = re.search(
            r"near-null power — (\d\.\d+) \(c = 1\) / (\d\.\d+) \(c = 0\.5\) — while the "
            r"level-2 and level-4 coordinates individually retain (\d\.\d+) / (\d\.\d+)",
            a6,
        )
        assert found is not None
        assert [float(v) for v in found.groups()] == list(mso.TAU_RUNG_MEASURED_POWER.values())
        assert (
            "predicted, understood consequence of the coarser sub-window scale (√(T/2τ_s) "
            "dilution), not unexplained τ-fragility" in a6
        )
        assert "per level, as power, not as a §7.6 locus" in a6
        assert (
            "predicted, understood consequence of the coarser sub-window scale (√(T/2τ_s) "
            "dilution), not unexplained τ-fragility" in mso.TAU_RUNG_DISCLOSURE
        )


# ------------------------------------------------------------------- the gate, the arms, the ledger


class TestBesideTheOutcome:
    def test_each_axis_is_reported_with_its_reading(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.8.6: per axis, every subset's R_s and flag, the minima; an axis with no admissible
        subset reads non-triggering by construction, not survived."""
        _rejecting(world, monkeypatch)
        recorded = json.loads(world.phase3.read_text())["gate"]["axes"]
        gate = mso.compose_outcome_report(world.inputs())["genuineness_gate"]
        assert [{k: v for k, v in a.items() if k != "reads"} for a in gate["axes"]] == recorded
        by_axis = {a["axis"]: a for a in gate["axes"]}
        assert set(by_axis) == {"network_composition", "egg_identity", "temporal", "instrumental"}
        # The count tertiles are a third each: no subset of the composition axis is admissible.
        composition = by_axis["network_composition"]
        assert composition["status"] == "non_triggering_by_construction"
        assert composition["reads"].startswith("non-triggering by construction")
        assert by_axis["egg_identity"]["reads"] == "survived"
        assert gate["no_admissible_subset_on_any_axis"] is False

    def test_the_arms_are_one_counted_table_across_phases_3_and_5(self, world: World) -> None:
        """Appendix A's §8 row: every arm result in one table that states its count, outside the
        ledger. Oracle for the count: an enumeration typed here from the text, not the code's
        lists — the record's own rows (the out-of-bound arm's A, B and C and the two strata run),
        §6.1's 24 combinations less its headline (:data:`_SECTION_6_1_CELLS`), §6.4's twelve under
        each of the two rules (:data:`_SECTION_6_4_PERTURBATIONS`; the fixture's period rule has
        events), and Phase 5's two arms. Phase 5's rows are read beside its primary's decision p."""
        p3 = json.loads(world.phase3.read_text())
        p5doc = json.loads(world.phase5.read_text())
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        phase5_rows = [r for r in arms["rows"] if r["test"] == "Phase 5 joint"]
        enumerated = (
            len(p3["arms"]["rows"])
            + len(_SECTION_6_1_CELLS - {_HEADLINE_CELL})
            + 2 * len(_SECTION_6_4_PERTURBATIONS)
            + len(p5doc["arms"])
        )
        assert (len(p3["arms"]["rows"]), len(p5doc["arms"])) == (5, 2)
        assert arms["count"] == enumerated == 5 + 23 + 24 + 2 == len(arms["rows"])
        assert {r["arm"] for r in phase5_rows} == set(p5doc["arms"])
        headline = p5doc["primary"]["reading"]["p"]
        for row in phase5_rows:
            arm = p5doc["arms"][row["arm"]]["reading"]
            assert (row["p_value"], row["statistic"]) == (arm["p"], arm["statistic"])
            assert row["headline_p"] == headline
            agrees = (arm["p"] < 0.05) is (headline < 0.05)
            assert ("agrees" in row["reading"]) is agrees
        assert arms["not_run"]["phase4"] == {
            "out_of_bound_excluded": mso.NOT_RUN_PHASE4_ARM,
            "error_list": mso.NOT_RUN_PHASE4_ARM,
        }
        assert arms["outside_the_ledger"] is True

    def test_the_active_egg_strata_are_stated_beside_the_arms(self, world: World) -> None:
        """§8: "stratified by the event window's number of active eggs into [4, 15), [15, 40) and
        40 or more ... events with fewer than 4 active eggs enter no stratum, and their count is
        reported" (amendment 2026-10-08, fourth entry). Oracle: the fixture's counts cut by hand
        (``main_set_records.STRATA_EGGS``: 2 and 3 under 4; 4 and 14; 15 and 39; 40 alone), the
        record's own statistics and p's, and §8's reading of each beside the central rule's p."""
        recorded = _phase3_doc(world)["active_egg_strata"]
        report = mso.compose_outcome_report(world.inputs())
        stated = report["active_egg_strata"]
        assert stated["below_4"] == {"n_events": 2, "event_ids": [101, 102]}
        assert stated["n_events"] == 7 == len(recs.STRATA_EGGS)
        assert stated["cell"] == {"T_seconds": 900, "depth": 5, "kernel": "linear", "tau": 3}
        assert stated["rule"] == "central"
        central_p = _phase3_doc(world)["test_a_decision"]["central_p"]
        assert stated["headline_p"] == central_p == 0.25
        rows = stated["strata"]
        assert [(r["label"], r["lower"], r["upper"]) for r in rows] == [
            ("active eggs [4, 15)", 4, 15),
            ("active eggs [15, 40)", 15, 40),
            ("active eggs >= 40", 40, None),
        ]
        assert [r["n_events"] for r in rows] == [2, 2, 1]
        for row, block in zip(rows, recorded["strata"], strict=True):
            assert (row["statistic"], row["p_value"]) == (block["statistic"], block["p_value"])
            assert (row["n_baselines"], row["not_run"]) == (block["n_baselines"], block["not_run"])
        # p = 0.03 rejects where the central p = 0.25 does not; 0.7 agrees; 40 or more not run.
        assert rows[0]["reading"].startswith("rejects where the headline does not")
        assert rows[1]["reading"] == "agrees with the headline"
        assert rows[2]["reading"] is None
        assert rows[2]["not_run"] == rp.STRATUM_TOO_FEW
        assert stated["decides"] == mso.STRATA_DECIDE_NOTHING
        # The strata run are rows of §8's one table too, after the arms'.
        arms = [r for r in report["arms"]["rows"] if r["arm"].startswith("active eggs")]
        assert [(r["arm"], r["p_value"]) for r in arms] == [
            ("active eggs [4, 15)", 0.03),
            ("active eggs [15, 40)", 0.7),
        ]

    def test_the_strata_decide_nothing(self, world: World) -> None:
        """§8: no arm "changes a §7.1 zone, a §7.2 verdict or a §7.4 outcome". Every stratum's p
        moved to 0.001, in the block and its row alike, leaves the outcome as it was."""
        before = mso.compose_outcome_report(world.inputs())

        def reject(d: dict[str, Any]) -> None:
            for block in d["active_egg_strata"]["strata"]:
                if block["p_value"] is not None:
                    block["p_value"] = 0.001
            for row in d["arms"]["rows"]:
                if row["arm"].startswith("active eggs"):
                    row["p_value"] = 0.001

        world.edit("phase3", reject)
        after = mso.compose_outcome_report(world.inputs())
        assert [r["p_value"] for r in after["active_egg_strata"]["strata"]] == [0.001, 0.001, None]
        assert after["outcome"] == before["outcome"]
        assert after["phase3"] == before["phase3"]

    def test_the_report_states_phase_5_s_d2_and_1_over_ipr_per_arm(self, world: World) -> None:
        """The primary arm's D² and 1/IPR are the ledger's; §8's arms' are stated beside them,
        each its own record block's, outside the ledger as the arms are. The fixture's error-list
        arm reads the primary's archive, so one arm's p is moved first, to another permutation p
        at K's B: the report must follow each arm's own block, not the primary's."""
        world.edit(
            "phase5",
            lambda d: d["arms"]["error_list"]["central"]["second_moment"].update(
                p=1250 / (_REGISTERED_B + 1)
            ),
        )
        doc = json.loads(world.phase5.read_text())
        block = mso.compose_outcome_report(world.inputs())["phase5"]
        assert "not_in_record" not in block

        def stated(central: dict[str, Any]) -> dict[str, float]:
            m, d = central["second_moment"], central["diagnostics"]
            return {
                "d2_p": m["p"],
                "d2_statistic": m["statistic"],
                "d2_event_mean": m["event_mean"],
                "d2_baseline_mean": m["baseline_mean"],
                "event_inverse_participation": d["event_inverse_participation"],
                "baseline_inverse_participation": d["baseline_inverse_participation"],
                "d2_not_run": m["not_run"],
            }

        assert block["second_moment_and_diagnostics"] == stated(doc["primary"]["central"])
        arms = block["arms_second_moment_and_diagnostics"]
        assert set(arms) == set(doc["arms"]) == {"out_of_bound_excluded", "error_list"}
        for name, arm in doc["arms"].items():
            assert arms[name] == stated(arm["central"])
        moved = arms["error_list"]["d2_p"]
        assert moved == 1250 / (_REGISTERED_B + 1) != block["second_moment_and_diagnostics"]["d2_p"]

    def test_the_report_states_each_arm_s_d2_pairs_left_out_per_window(self, world: World) -> None:
        """§6.7 reports the number of D² pairs left out per window (amendment 2026-12-04, third
        entry). The synthetic run measures every egg every second, so the record's counts are all
        0; a pattern is written into the error-list arm's block, and the report must state that
        block's own windows and sums, and the primary's zeros beside it."""

        def leave_out(d: dict[str, Any]) -> None:
            moment = d["arms"]["error_list"]["central"]["second_moment"]
            moment["event_pairs_left_out"][0] = 3
            moment["event_pairs_left_out"][2] = 1
            moment["baseline_pairs_left_out"][1] = 2

        doc = json.loads(world.phase5.read_text())
        primary = doc["primary"]["central"]
        assert set(primary["second_moment"]["event_pairs_left_out"]) == {0}
        world.edit("phase5", leave_out)
        stated = mso.compose_outcome_report(world.inputs())["phase5"]["d2_pairs_left_out"]
        assert set(stated) == {"primary", "out_of_bound_excluded", "error_list"}
        arm = stated["error_list"]
        n_events = doc["arms"]["error_list"]["central"]["n_events"]
        n_baselines = doc["arms"]["error_list"]["central"]["n_baselines"]
        assert arm["event_windows"] == [3, 0, 1] + [0] * (n_events - 3)
        assert arm["baseline_windows"] == [0, 2] + [0] * (n_baselines - 2)
        assert (arm["event_total"], arm["baseline_total"]) == (4, 2)
        assert (arm["event_windows_with_any"], arm["baseline_windows_with_any"]) == (2, 1)
        zeros = stated["primary"]
        assert zeros["event_windows"] == [0] * primary["n_events"]
        assert zeros["baseline_windows"] == [0] * primary["n_baselines"]
        assert zeros["event_total"] == zeros["baseline_total"] == 0

    def test_a_record_without_d2_and_1_over_ipr_lists_both_not_run_with_the_reason(
        self, world: World
    ) -> None:
        def strip(d: dict[str, Any]) -> None:
            for where in [d["primary"], *d["arms"].values()]:
                for key in ("second_moment", "diagnostics"):
                    where["central"].pop(key)

        world.edit("phase5", strip)
        report = mso.compose_outcome_report(world.inputs())
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in ("d2", "inverse_ipr"):
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == mso.NOT_RUN_PHASE5_LEDGER
        assert report["phase5"]["not_in_record"] == ["second_moment (D²)", "diagnostics (1/IPR)"]
        assert "second_moment_and_diagnostics" not in report["phase5"]
        assert "d2_pairs_left_out" not in report["phase5"]
        # §6.7's nonlinear reading is stated beside D², so with no D² it is not stated.
        assert "nonlinear_reading" not in report["phase5"]
        assert "arms_nonlinear_reading" not in report["phase5"]

    def test_the_ledger_lists_every_entry_and_why_each_unrun_one_was_not_run(
        self, world: World
    ) -> None:
        ledger = mso.compose_outcome_report(world.inputs())["ledger"]
        by_key = {e["key"]: e for e in ledger["entries"]}
        # The document's eleven, and the default K's two demoted battery tests (§10).
        assert ledger["total_entry_count"] == len(ledger["entries"]) == 13
        central = json.loads(world.phase5.read_text())["primary"]["central"]
        moment, diagnostics = central["second_moment"], central["diagnostics"]
        assert by_key["d2"]["state"] == by_key["inverse_ipr"]["state"] == "reported"
        assert by_key["d2"]["p_value"] == moment["p"]
        assert {s["name"]: s["value"] for s in by_key["d2"]["statistics"]} == {
            "MMD² (D² off-diagonal mean)": moment["statistic"],
            "event mean of the D² off-diagonal mean": moment["event_mean"],
            "baseline mean of the D² off-diagonal mean": moment["baseline_mean"],
        }
        assert by_key["inverse_ipr"]["p_value"] is None
        assert {s["name"]: s["value"] for s in by_key["inverse_ipr"]["statistics"]} == {
            "event mean of 1/IPR": diagnostics["event_inverse_participation"],
            "baseline mean of 1/IPR": diagnostics["baseline_inverse_participation"],
        }
        for key in ("day_of_week", "spectral_band"):
            assert by_key[key]["why_not_run"] == mso.NOT_RUN_BATTERY_LEDGER
        for key in ("local_time", "distance_decay"):
            assert by_key[key]["state"] == EntryState.OWED.value
            assert "why_not_run" not in by_key[key]
        assert [e["key"] for e in ledger["entries"][11:]] == ["test_6.9.2", "test_6.9.9"]
        # K's demotions file read, nothing is unread: Outcome 2 stands confirmatory.
        assert ledger["unread_sources"] == [] and ledger["count_is_complete"] is True

    def test_the_phase5_zone_is_reported_whichever_it_is(self, world: World) -> None:
        """§7.4's preamble: Phase 5's zone, p and joint-RBF MMD², whichever zone it is."""
        zone = json.loads(world.phase5.read_text())["primary"]["zone"]
        reported = mso.compose_outcome_report(world.inputs())["phase5"]
        assert {k: reported[k] for k in zone} == zone

    def test_the_clone_is_reported_beside_outcome_5(self, world: World) -> None:
        clone = json.loads(world.phase4_clone.read_text())
        reported = mso.compose_outcome_report(world.inputs())["phase4_clone"]
        assert reported["structure_q"] == clone["result"]["scan"]["structure_q"]
        assert reported["git_commit"] == world.repo.registration


def _section_8_reading(arm_p: float, headline_p: float) -> str:
    """§8's reading of an arm beside its headline, typed from §8: "An arm that rejects where the
    headline does not is not a rejection ... An arm that fails to reject where the headline does
    is reported beside the outcome", each rejecting at p < 0.05. The opening words of the reading
    the table states for each case."""
    arm, headline = arm_p < 0.05, headline_p < 0.05
    if arm and not headline:
        return "rejects where the headline does not"
    if headline and not arm:
        return "does not reject where the headline does"
    return "agrees with the headline"


#: Which §8 arm each of §6.1's combinations at the headline's 900 s is, by hand: §8's "Depth
#: robustness: Test A results at L ∈ {4, 5, 6}" moves L, its "Kernel robustness" the kernel, and
#: a combination moving both is both. The other three windows' are §6.1's other windows.
_ARM_AT_900 = {
    (900, 4, "linear"): "depth robustness",
    (900, 6, "linear"): "depth robustness",
    (900, 5, "rbf"): "kernel robustness",
    (900, 4, "rbf"): "depth and kernel robustness",
    (900, 6, "rbf"): "depth and kernel robustness",
}


class TestTheArmsTable:
    """§8's one counted table holds every arm result, each once (``s1-robustness-arms-reading``):
    §6.1's 23 combinations beside the headline — §8's depth and kernel arms and "§6.1's
    combinations at the other three windows", which "are arms too" — and §8's window robustness,
    Test D's twelve perturbations under each rule, beside the record's own rows and Phase 5's.
    Oracles: §6.1's and §6.4's lists typed here from the text, the record's own numbers read from
    it by hand, and §8's reading typed from §8 (:func:`_section_8_reading`)."""

    @pytest.mark.parametrize("headline_p", [0.3, 0.01])
    def test_each_of_section_6_1_s_23_combinations_is_a_row_once(
        self, world: World, monkeypatch: pytest.MonkeyPatch, headline_p: float
    ) -> None:
        """Each beside the central rule's p (§5.3: "§6.1's table of 24 combinations, and §8's
        depth and kernel arms, read the central rule"), the headline no row. The cells' p's straddle
        0.05 beside a silent headline and a rejecting one, so every reading §8 gives is reached."""
        _grid_world(
            world,
            monkeypatch,
            t900_5_linear=headline_p,
            t900_4_linear=0.01,
            t900_6_rbf=0.2,
            t60_4_rbf=0.04,
            t3600_5_linear=0.03,
            t300_6_linear=0.05,
        )
        recorded = _cells_by_key(_phase3_doc(world))
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        rows = [r for r in arms["rows"] if r["grid_cell"] is not None]
        keys = [
            (r["grid_cell"]["T_seconds"], r["grid_cell"]["depth"], r["grid_cell"]["kernel"])
            for r in rows
        ]
        assert len(keys) == len(set(keys)) == 23
        assert set(keys) == _SECTION_6_1_CELLS - {_HEADLINE_CELL}
        central_p = _phase3_doc(world)["test_a_decision"]["central_p"]
        assert central_p == headline_p
        readings = set()
        for key, row in zip(keys, rows, strict=True):
            cell = recorded[key]
            assert (row["statistic"], row["p_value"]) == (cell["mmd_squared"], cell["p_value"])
            assert (row["test"], row["carrier"], row["headline_p"]) == ("A", "central", headline_p)
            assert (row["n_events"], row["n_baselines"], row["perturbation"]) == (None, None, None)
            assert row["arm"] == _ARM_AT_900.get(key, "§6.1's other windows")
            expected = _section_8_reading(cell["p_value"], headline_p)
            assert row["reading"].startswith(expected), (key, row["reading"])
            readings.add(expected)
        assert len(readings) == 2  # both of §8's readings beside this headline are reached
        assert arms["not_recorded"]["grid_counts"] == mso.ARMS_NOT_RECORDED["grid_counts"]

    @pytest.mark.parametrize("carrier", ["central", "period"])
    def test_test_d_s_twelve_perturbations_are_rows_under_each_rule(
        self, world: World, monkeypatch: pytest.MonkeyPatch, carrier: str
    ) -> None:
        """§8's "Window robustness: Test D, full curve" (§6.4: the twelve "are run and reported for
        both rules"): each perturbation a row under each rule, beside that rule's unperturbed p —
        the decision's central p, or the period rule's pair. The carrying rule's four smallest are
        §6.4's criterion's; every other perturbation, under either rule, is read by §8's rule. One
        non-deciding perturbation under each rule is planted rejecting, so that reading is reached
        under both."""
        world.rewrite_phase3(
            monkeypatch,
            carrier=carrier,
            test_d_p={("central", "start+1800s"): 0.01, ("period", "duration*0.5"): 0.02},
        )
        doc = _phase3_doc(world)
        curve = {r["perturbation"]: r for r in doc["test_d"]["curve"]}
        moves = doc["period_rule"]["test_d"]
        unperturbed = {
            "central": doc["test_a_decision"]["central_p"],
            "period": doc["period_rule"]["p_pair"],
        }
        rows = [
            r
            for r in mso.compose_outcome_report(world.inputs())["arms"]["rows"]
            if r["test"] == "D"
        ]
        keys = [(r["carrier"], r["perturbation"]) for r in rows]
        assert len(keys) == len(set(keys)) == 24
        assert set(keys) == {
            (rule, label) for rule in ("central", "period") for label in _SECTION_6_4_PERTURBATIONS
        }
        decided = set()
        for (rule, label), row in zip(keys, rows, strict=True):
            assert (row["arm"], row["grid_cell"]) == ("window robustness", None)
            assert row["headline_p"] == unperturbed[rule]
            if rule == "central":
                expected = (curve[label]["mmd_squared"], curve[label]["p_value"], None, None)
            else:
                blocks = moves[label]["n_blocks"]
                # §5.3: an event's block is its schedule and its five shadow schedules.
                expected = (None, moves[label]["p_pair"], blocks, 5 * blocks)
            assert (row["statistic"], row["p_value"], row["n_events"], row["n_baselines"]) == (
                expected
            )
            if rule == carrier and label in _SECTION_6_4_FOUR:
                assert row["reading"] == mso.TEST_D_DECIDES
                decided.add(label)
            else:
                assert row["reading"].startswith(
                    _section_8_reading(row["p_value"], unperturbed[rule])
                ), (rule, label)
        assert decided == _SECTION_6_4_FOUR
        planted = {(r["carrier"], r["perturbation"]): r["reading"] for r in rows}
        assert planted[("central", "start+1800s")].startswith("rejects where the headline does not")
        assert planted[("period", "duration*0.5")].startswith("rejects where the headline does not")

    @pytest.mark.parametrize("carrier", ["central", "period"])
    def test_window_robust_is_held_to_the_carrying_rule_s_four(
        self, world: World, monkeypatch: pytest.MonkeyPatch, carrier: str
    ) -> None:
        """§6.4 (amendment 2026-11-25): "The criterion reads the carrying rule's own p under the
        four smallest". A record that says it is window-robust, with the carrying rule's four each
        under 0.05 and the other rule's not, is read; the same record with the two rules' four
        swapped is refused on reading Phase 3, the four the table marks as deciding being the
        carrying rule's."""
        other = "period" if carrier == "central" else "central"

        def four(carrying: float, beside: float) -> dict[tuple[str, str], float]:
            return {(carrier, label): carrying for label in _SECTION_6_4_FOUR} | {
                (other, label): beside for label in _SECTION_6_4_FOUR
            }

        world.rewrite_phase3(
            monkeypatch, carrier=carrier, window_robust=True, test_d_p=four(0.01, 0.3)
        )
        rows = mso.compose_outcome_report(world.inputs())["arms"]["rows"]
        decided = {r["perturbation"] for r in rows if r["reading"] == mso.TEST_D_DECIDES}
        assert decided == _SECTION_6_4_FOUR
        assert {r["carrier"] for r in rows if r["reading"] == mso.TEST_D_DECIDES} == {carrier}
        world.rewrite_phase3(
            monkeypatch, carrier=carrier, window_robust=True, test_d_p=four(0.3, 0.01)
        )
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"

    def test_a_period_rule_with_no_events_has_no_test_d_rows_and_none_recorded(
        self, world: World
    ) -> None:
        """A rule with no reading has no Test D: a record whose period rule has no events and no
        perturbations is read, the table holding the central rule's twelve alone; one with no
        events and twelve perturbations is refused. Through the composer's entry point: the first
        record is read and then refused as Phase 5's period events not being Phase 3's (source
        ``phase5``), the second refused on reading Phase 3 (source ``phase3``)."""

        def no_events(test_d: dict[str, Any]) -> Callable[[dict[str, Any]], Any]:
            return lambda d: d["period_rule"].update(events=0, event_ids=[], test_d=test_d)

        doc = copy.deepcopy(_phase3_doc(world))
        no_events({})(doc)
        config = Phase3Config.from_registered(world.registered)
        reading = mso.read_phase3_record(doc, config=config)
        rows = mso.window_robustness_rows(reading)
        assert len(rows) == 12
        assert {(r.carrier, r.perturbation) for r in rows} == {
            ("central", label) for label in _SECTION_6_4_PERTURBATIONS
        }
        assert reading.test_d["period"] == {}
        # The reading holds the twelve and not the curve's unperturbed run, which is the headline.
        assert set(reading.test_d["central"]) == _SECTION_6_4_PERTURBATIONS
        twelve = copy.deepcopy(_phase3_doc(world)["period_rule"]["test_d"])
        world.edit("phase3", no_events({}))
        with pytest.raises(mso.OutcomeInputError) as read:
            mso.compose_outcome_report(world.inputs())
        assert read.value.source == "phase5"
        world.edit("phase3", no_events(twelve))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"

    def test_the_grid_and_test_d_rows_decide_nothing(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.1: the 23 "are reported, and none of them changes a §7.1 zone, a §7.2 verdict or a
        §7.4 outcome"; §6.4: the perturbations other than the carrying rule's four smallest "gate
        nothing". Every such p moved to 0.001 leaves the outcome and Phase 3's block as they
        were; the table's rows follow."""
        before = mso.compose_outcome_report(world.inputs())
        world.rewrite_phase3(
            monkeypatch,
            grid_p=dict.fromkeys(_SECTION_6_1_CELLS - {_HEADLINE_CELL}, 0.001),
            test_d_p={
                (rule, label): 0.001
                for rule in ("central", "period")
                for label in _SECTION_6_4_PERTURBATIONS
                if not (rule == "central" and label in _SECTION_6_4_FOUR)
            },
        )
        after = mso.compose_outcome_report(world.inputs())
        moved = [
            r["p_value"]
            for r in after["arms"]["rows"]
            if r["grid_cell"] is not None
            or (r["test"] == "D" and r["reading"] != mso.TEST_D_DECIDES)
        ]
        assert moved == [0.001] * (23 + 20)
        assert after["outcome"] == before["outcome"]
        assert after["phase3"] == before["phase3"]

    def test_every_row_has_one_form_and_the_table_counts_no_rejections(self, world: World) -> None:
        """§6.1: "The table states how many results it holds ... and no count of how many reject".
        The block's keys are exactly these (a change-detector for that absence, by design), and
        every row has the same fields."""
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        assert set(arms) == {
            "count",
            "rows",
            "not_run",
            "refused",
            "not_recorded",
            "grid_rows",
            "test_d_rows",
            "test_d_rows_beside",
            "phase4_rows",
            "phase4_rules",
            "outside_the_ledger",
        }
        assert {frozenset(r) for r in arms["rows"]} == {
            frozenset(f.name for f in dataclasses.fields(mso.ArmsTableRow))
        }
        assert arms["not_recorded"] == mso.ARMS_NOT_RECORDED
        assert (arms["grid_rows"], arms["test_d_rows"], arms["phase4_rows"]) == (
            mso.ARMS_GRID_ROWS,
            mso.ARMS_TEST_D_ROWS,
            mso.ARMS_PHASE4_ROWS,
        )
        # The open fork's built reading, stated with the table.
        assert arms["test_d_rows_beside"] == "own_rule"

    def test_test_d_rows_beside_another_p_are_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``TEST_D_ROWS_BESIDE`` is an open fork with one reading built: set to the alternative,
        Test A's two-rule decision p, the composer refuses rather than read the rows beside a p it
        was not built for. Through its entry point."""
        monkeypatch.setattr(mso, "TEST_D_ROWS_BESIDE", "decision")
        with pytest.raises(ValueError):
            mso.compose_outcome_report(world.inputs())

    def test_the_table_s_basis_is_the_pre_registration_s_text(self) -> None:
        """The sentences the table is built on, read from the binding document (§2.8): if an
        amendment moves one, this table is to be read again."""
        section_8 = _prereg_section("## 8.", "## 9.")
        for sentence in (
            "Depth robustness: Test A results at L ∈ {4, 5, 6}, with explicit comparison.",
            "Window robustness: Test D, full curve.",
            "Kernel robustness: Test A under linear and RBF kernels",
            "Every arm result is reported with its statistic and its permutation p, whatever they "
            "are, in one table that states how many results it holds.",
            "§6.1's combinations at the other three windows are arms too and are read the same way",
            "Test D is its own arm.",
            "Each arm's results enter the arms table with the rest.",
        ):
            assert sentence in section_8, sentence
        section_6_1 = _prereg_section("### 6.1", "### 6.2")
        assert (
            "The 23 combinations beside the headline are arms in §8's sense and are read by its "
            "rule" in section_6_1
        )
        section_6_4 = _prereg_section("### 6.4", "### 6.5")
        assert "The criterion reads the carrying rule's own p under the four smallest" in (
            section_6_4
        )
        assert "The other eight perturbations are run and reported for both rules" in section_6_4
        section_5_3 = _prereg_section("### 5.3", "## 6.")
        assert (
            "§6.1's table of 24 combinations, and §8's depth and kernel arms, read the central "
            "rule." in section_5_3
        )


# ------------------------------------------------------------------------------------ the guards


def _phase3_doc(world: World) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(world.phase3.read_text())
    return doc


def _as_text(block: dict[str, Any], key: str) -> None:
    """Spell ``block[key]``, a number, as the text ``float()`` and ``int()`` read back exactly."""
    block[key] = repr(block[key])


def _first_period_event(d: dict[str, Any], spell: Callable[[int], Any]) -> None:
    """Re-spell the period rule's first event id, which ``int()`` reads back as the same id."""
    events = d["period_rule"]["event_ids"]
    events[0] = spell(events[0])


def _respell_key(block: dict[str, Any], spell: Callable[[str], str]) -> None:
    """Re-key ``block``'s smallest key as ``spell`` writes it: ``"01"`` or ``"+1"`` for ``"1"``,
    which ``int()`` reads back as the same level or lag, its value kept."""
    key = min(block)
    block[spell(key)] = block.pop(key)


def _first_entry_as_text(rows: list[list[Any]]) -> None:
    """Spell a matrix's first entry as the text ``np.asarray(..., float64)`` reads back exactly."""
    rows[0][0] = repr(rows[0][0])


#: One change each to the Phase-3 record, every one a single audit's.
_PHASE3_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_dry_run": lambda d: d.update(synthetic_stand_in=True),
    "the_string_False": lambda d: d.update(synthetic_stand_in="False"),
    "no_phase1_verdict": lambda d: d.update(phase1_verdict=None),
    "an_exploratory_run": lambda d: d["provenance"].update(exploratory_reason="a test"),
    "another_c": lambda d: d["config"].update(c_phi=1.0),
    "another_b": lambda d: d["config"].update(B=9_999),
    "a_float_b": lambda d: d["config"].update(B=10_000.0),
    "a_day_late": lambda d: d["span"].update(first_day="2000-01-02"),
    "a_day_short": lambda d: d["span"].update(last_day="2015-12-30"),
    "another_registry": lambda d: d["registry"].update(sha256="0" * 64),
    "a_verdict_off_its_zones": lambda d: d.update(verdict="inconclusive"),
    # "neither" is the default profile's own reading (its total is negative), so the one thing
    # wrong is the rejection the locus needs (locus_profile_failures would see any other locus).
    "a_locus_without_a_rejection": lambda d: d.update(locus="neither"),
    # §7.4's S, which the driver computes only on Test A's rejection: this record's Test A is a
    # clean null (TestTheSignedShift has the changes to a rejection's S).
    "a_signed_shift_without_a_rejection": lambda d: d.update(
        signed_shift=recs.signed_shift_block("excess", B=_REGISTERED_B)
    ),
    "the_gate_on_another_rule": lambda d: d["gate"].update(rule="period"),
    "no_axes_parse": lambda d: d.update(zones={"A": "clean_null", "B": "clean_null"}),
    # §7.6's quantities: read at c = 0.5 and tau_s = 3, five levels.
    "the_locus_block_at_another_c": lambda d: d["test_b_carrying_locus"].update(c_phi=1.0),
    "the_locus_block_at_another_tau": lambda d: d["test_b_carrying_locus"].update(tau=15),
    "a_locus_profile_short_a_level": lambda d: d["test_b_carrying_locus"]["level_share"].pop("5"),
    # Its numbers spelled as text or a bool, which float() and int() read as numbers: text as the
    # very value the record holds, and a bool where no audit reads the value (this record reads
    # no locus, so no cut reads its shares), so only the parse can see either.
    "the_locus_block_c_as_text": lambda d: _as_text(d["test_b_carrying_locus"], "c_phi"),
    "the_locus_block_tau_as_text": lambda d: _as_text(d["test_b_carrying_locus"], "tau"),
    "the_locus_total_as_text": lambda d: _as_text(d["test_b_carrying_locus"], "total_mmd_squared"),
    "a_locus_level_share_as_text": lambda d: _as_text(
        d["test_b_carrying_locus"]["level_share"], "2"
    ),
    "an_unscaled_level_share_as_a_bool": lambda d: d["test_b_carrying_locus"][
        "level_share_unscaled"
    ].update({"1": True}),
    "the_odd_share_as_a_bool": lambda d: d["test_b_carrying_locus"].update(odd_share=True),
    "the_persistence_share_as_text": lambda d: _as_text(
        d["test_b_carrying_locus"], "persistence_share"
    ),
    "a_rung_level_as_text": lambda d: _as_text(d["tau_rung"]["test_b"]["level_mmd_squared"], "1"),
    # The numbers agent 9 found still read by float() and int() (2026-12-06), each spelled as the
    # text that reads back as the record's own value, or as a bool or a float int() reads as it, so
    # only the parse can see it: the rung's scalars and its two τ_s, the lag excesses, Test A's
    # decision, and the period rule's events.
    "the_rung_test_a_mmd_as_text": lambda d: _as_text(d["tau_rung"]["test_a"], "mmd_squared"),
    "the_rung_test_a_p_as_text": lambda d: _as_text(d["tau_rung"]["test_a"], "p_value"),
    "the_rung_c_as_text": lambda d: _as_text(d["tau_rung"]["test_b"], "c_phi"),
    "the_rung_total_as_text": lambda d: _as_text(d["tau_rung"]["test_b"], "total_mmd_squared"),
    "the_rung_max_statistic_p_as_text": lambda d: _as_text(
        d["tau_rung"]["test_b"], "max_statistic_p_value"
    ),
    "the_rung_bonferroni_p_as_text": lambda d: _as_text(
        d["tau_rung"]["test_b"], "bonferroni_p_value"
    ),
    "the_rung_tau_as_a_float": lambda d: d["tau_rung"].update(tau=15.0),
    "the_rung_test_b_tau_as_a_float": lambda d: d["tau_rung"]["test_b"].update(tau=15.0),
    "a_lag_excess_as_text": lambda d: _as_text(
        d["test_b_carrying_locus"]["lag_excess"], min(d["test_b_carrying_locus"]["lag_excess"])
    ),
    "a_lag_excess_as_a_bool": lambda d: d["test_b_carrying_locus"]["lag_excess"].update(
        {min(d["test_b_carrying_locus"]["lag_excess"]): True}
    ),
    "the_decision_p_as_text": lambda d: _as_text(d["test_a_decision"], "p"),
    "the_decision_statistic_as_text": lambda d: _as_text(d["test_a_decision"], "statistic"),
    "the_decision_floor_as_text": lambda d: _as_text(d["test_a_decision"], "floor"),
    "the_decision_central_p_as_text": lambda d: _as_text(d["test_a_decision"], "central_p"),
    "a_period_event_as_text": lambda d: _first_period_event(d, repr),
    "a_period_event_as_a_float": lambda d: _first_period_event(d, float),
    # True, which int() reads as 1: no audit of the record compares the events with anything.
    "a_period_event_as_a_bool": lambda d: _first_period_event(d, lambda _event: True),
    # The numbers agent 11 found still read by float() and int() (2026-12-06), and the keys and the
    # matrix read the same way: §6.1's grid (its first cell, not the headline, whose p §8's audit
    # reads), Test D's two curves (perturbations the criterion does not read), the lags and levels
    # Test B's fields are keyed by, and the lags' covariance. Each is spelled as text, a float or a
    # key that reads back as the record's own value, so only the parse can see it.
    "a_grid_cell_mmd_as_text": lambda d: _as_text(d["test_a_grid"][0], "mmd_squared"),
    "a_grid_cell_p_as_text": lambda d: _as_text(d["test_a_grid"][0], "p_value"),
    "a_grid_cell_t_as_a_float": lambda d: d["test_a_grid"][0].update(
        T_seconds=float(d["test_a_grid"][0]["T_seconds"])
    ),
    "a_grid_cell_depth_as_text": lambda d: _as_text(d["test_a_grid"][0], "depth"),
    "a_curve_mmd_as_text": lambda d: _as_text(_curve_point(d, "start-1800s"), "mmd_squared"),
    "a_curve_p_as_text": lambda d: _as_text(_curve_point(d, "start+1800s"), "p_value"),
    "a_period_move_p_as_text": lambda d: _as_text(
        d["period_rule"]["test_d"]["start-900s"], "p_pair"
    ),
    "a_lag_key_spelled_with_a_zero": lambda d: _respell_key(
        d["test_b_carrying_locus"]["lag_excess"], lambda k: "0" + k
    ),
    "a_level_key_spelled_with_a_plus": lambda d: _respell_key(
        d["tau_rung"]["test_b"]["level_p_values_bonferroni"], lambda k: "+" + k
    ),
    "the_lag_covariance_as_text": lambda d: _first_entry_as_text(
        d["test_b_carrying_locus"]["lag_excess_covariance"]
    ),
    # §6.1's 24: each once, and no other.
    "a_grid_short_a_cell": lambda d: d["test_a_grid"].pop(),
    "a_grid_cell_twice": lambda d: d["test_a_grid"].append(dict(d["test_a_grid"][0])),
    "a_grid_cell_off_the_table": lambda d: d["test_a_grid"][0].update(T_seconds=1800),
    # §5.1's rung: at tau_s = 15, five levels.
    "a_rung_at_another_tau": lambda d: d["tau_rung"].update(tau=3),
    "a_rung_test_b_at_another_tau": lambda d: d["tau_rung"]["test_b"].update(tau=3),
    "a_rung_short_a_level": lambda d: d["tau_rung"]["test_b"]["level_p_values_unadjusted"].pop("5"),
    # §8's active-egg strata: each change below is seen by one audit of strata_failures alone.
    "no_strata_block": lambda d: d.pop("active_egg_strata"),
    "an_egg_count_as_a_float": lambda d: d["active_egg_strata"]["events"][0].update(
        active_eggs=2.0
    ),
    # Event 101's 2 eggs as True (1) or -1: either is under 4, so only the parse sees it.
    "an_egg_count_as_a_bool": lambda d: d["active_egg_strata"]["events"][0].update(
        active_eggs=True
    ),
    "a_negative_egg_count": lambda d: d["active_egg_strata"]["events"][0].update(active_eggs=-1),
    "an_event_counted_twice": lambda d: d["active_egg_strata"]["events"].append(
        dict(d["active_egg_strata"]["events"][0])
    ),
    "a_statistic_as_text": lambda d: d["active_egg_strata"]["strata"][2].update(statistic="none"),
    "the_strata_beside_no_p": lambda d: d["active_egg_strata"].update(headline_p="0.25"),
    "a_stratum_row_beside_another_p": lambda d: _stratum_row(d, "active eggs [15, 40)").update(
        headline_p=0.5
    ),
    "a_stratum_twice_in_the_table": lambda d: [
        d["arms"]["rows"].append(dict(_stratum_row(d, "active eggs [4, 15)"))),
        d["arms"].update(count=len(d["arms"]["rows"])),
    ],
    "a_stratum_row_read_as_test_b": lambda d: _stratum_row(d, "active eggs [4, 15)").update(
        test="B"
    ),
    "a_stratum_row_on_the_period_rule": lambda d: _stratum_row(d, "active eggs [4, 15)").update(
        carrier="period"
    ),
    "the_strata_on_the_period_rule": lambda d: d["active_egg_strata"].update(rule="period"),
    "the_strata_at_another_t": lambda d: d["active_egg_strata"].update(T_seconds=300),
    "a_stratum_cut_at_16": lambda d: d["active_egg_strata"]["strata"][1].update(lower=16),
    "an_event_counted_into_another_stratum": lambda d: _egg_count(d, 104, 15),
    "an_event_counted_under_4": lambda d: _egg_count(d, 103, 3),
    "a_stratum_count_off_its_events": lambda d: d["active_egg_strata"]["strata"][0].update(
        n_events=3
    ),
    "the_count_under_4_off_its_events": lambda d: d["active_egg_strata"]["below_4"].update(
        n_events=3
    ),
    "the_run_counts_another_n": lambda d: d["active_egg_strata"].update(n_events=8),
    "a_small_stratum_with_another_reason": lambda d: d["active_egg_strata"]["strata"][2].update(
        not_run=rp.STRATUM_EMPTY
    ),
    "a_stratum_p_above_1": lambda d: _stratum_field(d, 1, "p_value", 1.5),
    "a_run_stratum_without_a_statistic": lambda d: _stratum_field(d, 0, "statistic", None),
    "a_run_stratum_without_a_p": lambda d: _stratum_field(d, 0, "p_value", None),
    "a_run_stratum_with_a_reason": lambda d: d["active_egg_strata"]["strata"][0].update(
        not_run=rp.STRATUM_TOO_FEW
    ),
    "a_stratum_not_run_with_a_statistic": lambda d: d["active_egg_strata"]["strata"][2].update(
        statistic=1e-6
    ),
    "a_stratum_not_run_with_a_p": lambda d: d["active_egg_strata"]["strata"][2].update(p_value=0.5),
    "an_empty_stratum_with_the_small_reason": lambda d: _empty_the_top(d, rp.STRATUM_TOO_FEW),
    "the_strata_at_another_depth": lambda d: d["active_egg_strata"].update(depth=4),
    "the_strata_with_the_rbf_kernel": lambda d: d["active_egg_strata"].update(kernel="rbf"),
    "the_strata_at_another_tau": lambda d: d["active_egg_strata"].update(tau=15),
    "the_count_under_4_names_another_event": lambda d: d["active_egg_strata"]["below_4"].update(
        event_ids=[101, 103]
    ),
    "a_stratum_row_missing_from_the_table": lambda d: _drop_stratum_row(d, "active eggs [4, 15)"),
    "a_stratum_row_off_its_stratum": lambda d: _stratum_row(d, "active eggs [15, 40)").update(
        p_value=0.69
    ),
    "the_strata_beside_another_p": lambda d: [
        d["active_egg_strata"].update(headline_p=0.5),
        *(
            row.update(headline_p=0.5)
            for row in d["arms"]["rows"]
            if row["arm"].startswith("active eggs")
        ),
    ],
    # §8's table: what the composer reads for it from the record, once (arms_record_failures).
    # The Test D row is added beside the arm's own three, so the arm still holds A, B and C
    # (until round 1 it replaced the arm's A row, which is now a second failure).
    "a_record_row_of_test_d": lambda d: [
        d["arms"]["rows"].append({**d["arms"]["rows"][0], "test": "D"}),
        d["arms"].update(count=len(d["arms"]["rows"])),
    ],
    # An arm that ran without its Test C row, or with Test A alone: the record is written once, so
    # the row could never arrive (round 1, K1).
    "an_arm_without_its_test_c": lambda d: _drop_arm_tests(d, "out_of_bound_excluded", "C"),
    "an_arm_with_test_a_alone": lambda d: _drop_arm_tests(d, "out_of_bound_excluded", "BC"),
    "a_record_row_for_a_grid_arm": lambda d: [
        d["arms"]["rows"].append({**d["arms"]["rows"][0], "arm": "depth robustness"}),
        d["arms"].update(count=len(d["arms"]["rows"])),
    ],
    "the_headline_cell_off_the_central_p": lambda d: _cell(d, 900, 5, "linear").update(
        p_value=0.26
    ),
    "window_robust_off_the_carrying_four": lambda d: _curve_point(d, "start-60s").update(
        p_value=0.01
    ),
    "a_carrying_p_not_a_probability": lambda d: _curve_point(d, "start+60s").update(p_value=1.5),
    # One step past 1, exactly representable: still not a probability. The record reads
    # window_robust = False, so a criterion that read this p as a fragile one would agree with the
    # record, and only §6.4's refusal of a p outside [0, 1] (window_robust's docstring) leaves the
    # record unread.
    "a_carrying_p_one_step_past_1": lambda d: _curve_point(d, "start-60s").update(
        p_value=1.0 + 2**-20
    ),
    # §6.4's twelve under each rule, each once.
    "a_curve_short_a_perturbation": lambda d: d["test_d"]["curve"].pop(),
    "a_curve_perturbation_twice": lambda d: d["test_d"]["curve"].append(
        dict(d["test_d"]["curve"][1])
    ),
    "a_period_test_d_short_a_perturbation": lambda d: d["period_rule"]["test_d"].pop(
        "duration*1.5"
    ),
}


def _cell(d: dict[str, Any], t: int, depth: int, kernel: str) -> dict[str, Any]:
    cell: dict[str, Any] = next(
        c
        for c in d["test_a_grid"]
        if (c["T_seconds"], c["depth"], c["kernel"]) == (t, depth, kernel)
    )
    return cell


def _curve_point(d: dict[str, Any], label: str) -> dict[str, Any]:
    point: dict[str, Any] = next(r for r in d["test_d"]["curve"] if r["perturbation"] == label)
    return point


def _egg_count(d: dict[str, Any], event: int, count: int) -> None:
    """Record ``event``'s active-egg count as ``count``, its stratum lists left as they were."""
    for entry in d["active_egg_strata"]["events"]:
        if entry["event"] == event:
            entry["active_eggs"] = count


def _stratum_row(d: dict[str, Any], label: str) -> dict[str, Any]:
    row: dict[str, Any] = next(r for r in d["arms"]["rows"] if r["arm"] == label)
    return row


def _stratum_field(d: dict[str, Any], k: int, field: str, value: Any) -> None:
    """Set stratum ``k``'s ``field`` in the block and in its row of §8's table alike."""
    block = d["active_egg_strata"]["strata"][k]
    block[field] = value
    _stratum_row(d, block["label"])[field] = value


def _empty_the_top(d: dict[str, Any], reason: str) -> None:
    """Move event 107 from 40 eggs to 39, so [15, 40) holds three events and 40 or more none, the
    empty stratum recorded not run with ``reason``. With :data:`rp.STRATUM_EMPTY` it is §8's."""
    _egg_count(d, 107, 39)
    middle, top = d["active_egg_strata"]["strata"][1:]
    middle["event_ids"].append(107)
    _stratum_field(d, 1, "n_events", 3)
    top.update(event_ids=[], n_events=0, n_baselines=0, not_run=reason)


def _drop_arm_tests(d: dict[str, Any], arm: str, tests: str) -> None:
    """Take ``arm``'s rows of ``tests`` out of §8's table, its count with them."""
    d["arms"]["rows"] = [
        r for r in d["arms"]["rows"] if not (r["arm"] == arm and r["test"] in tests)
    ]
    d["arms"]["count"] = len(d["arms"]["rows"])


def _drop_stratum_row(d: dict[str, Any], label: str) -> None:
    d["arms"]["rows"] = [r for r in d["arms"]["rows"] if r["arm"] != label]
    d["arms"]["count"] = len(d["arms"]["rows"])


def _one_baseline_in_the_middle(d: dict[str, Any]) -> None:
    """[15, 40)'s two events with one baseline between them, recorded not run, its row gone."""
    d["active_egg_strata"]["strata"][1].update(
        n_baselines=1, statistic=None, p_value=None, not_run=rp.STRATUM_TOO_FEW
    )
    _drop_stratum_row(d, "active eggs [15, 40)")


#: Strata records §8 accepts that differ from the fixture's, each read without a failure.
_STRATA_ACCEPTED: dict[str, Callable[[dict[str, Any]], Any]] = {
    # [15, 40)'s two events with one baseline between them: the unbiased MMD² needs two.
    "two_events_and_one_baseline_not_run": lambda d: _one_baseline_in_the_middle(d),
    "an_empty_stratum_not_run": lambda d: _empty_the_top(d, rp.STRATUM_EMPTY),
}


class TestThePhase3Guards:
    def test_the_unchanged_record_reads(self, world: World) -> None:
        config = Phase3Config.from_registered(world.registered)
        assert mso.phase3_record_failures(_phase3_doc(world), config=config) == []

    @pytest.mark.parametrize("name", sorted(_STRATA_ACCEPTED))
    def test_a_stratum_not_run_as_section_8_reads_it_is_read(self, world: World, name: str) -> None:
        """Oracle: the run state §6.1's estimator gives each stratum by its own counts, two events
        and two baselines or not run. A stratum recorded not run where the estimator is undefined,
        with its row absent from §8's table, is §8's record and is read."""
        doc = copy.deepcopy(_phase3_doc(world))
        _STRATA_ACCEPTED[name](doc)
        config = Phase3Config.from_registered(world.registered)
        assert mso.phase3_record_failures(doc, config=config) == []

    @pytest.mark.parametrize("name", sorted(_PHASE3_ONE_CHANGE))
    def test_one_change_is_refused(self, world: World, name: str) -> None:
        doc = copy.deepcopy(_phase3_doc(world))
        _PHASE3_ONE_CHANGE[name](doc)
        config = Phase3Config.from_registered(world.registered)
        failures = mso.phase3_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase3_record(doc, config=config)

    def test_a_dry_run_record_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase3", lambda d: d.update(synthetic_stand_in=True))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    @pytest.mark.parametrize(
        ("name", "status"),
        [
            ("the_locus_block_at_another_c", 1),
            ("a_grid_short_a_cell", 1),
            ("a_rung_at_another_tau", 1),
            # The mirror: the same record with one change that each guard accepts (a cell's own
            # p moved, the locus block re-written at c = 0.5) is read and the report written.
            ("unchanged", 0),
        ],
    )
    def test_the_new_guards_refuse_through_the_driver(
        self, world: World, name: str, status: int
    ) -> None:
        """Each guard added for the four reporting obligations (2026-12-04), driven through
        ``scripts/study1_outcome.py``: a refusal exits 1 and writes nothing; the mirror exits 0.
        Each change is one only that guard sees (``test_one_change_is_refused``)."""
        if name == "unchanged":
            world.edit(
                "phase3",
                lambda d: (
                    d["test_a_grid"][0].update(p_value=0.01),
                    d["test_b_carrying_locus"].update(c_phi=0.5, tau=3),
                ),
            )
        else:
            world.edit("phase3", _PHASE3_ONE_CHANGE[name])
        assert script.main(world.argv()) == status
        assert (world.out / mso.OUTCOME_REPORT_FILE).exists() is (status == 0)

    @pytest.mark.parametrize(
        "name",
        [
            "the_rung_test_a_p_as_text",
            "a_lag_excess_as_text",
            "the_decision_central_p_as_text",
            "a_period_event_as_text",
            # Agent 11's sites (2026-12-06): the grid, a key, the covariance.
            "a_grid_cell_depth_as_text",
            "a_level_key_spelled_with_a_plus",
            "the_lag_covariance_as_text",
        ],
    )
    def test_a_number_spelled_as_text_is_refused_through_the_driver(
        self, world: World, name: str
    ) -> None:
        """One of each of the four parses agent 9 found reading text as a number, through
        ``scripts/study1_outcome.py``: exits 1 and writes no report. The text is the record's own
        value, so a parse that reads it as the number lets the report through; the unchanged
        record's exit 0 is ``test_the_new_guards_refuse_through_the_driver``'s mirror."""
        world.edit("phase3", _PHASE3_ONE_CHANGE[name])
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()


def _written_locus_block() -> dict[str, Any]:
    """§7.6's block as the Phase-3 driver writes it (``driver._test_b``), read back from JSON."""
    written = json.dumps(driver._test_b(recs.locus_test_b("correlation")), default=rec._jsonable)
    block: dict[str, Any] = json.loads(written)
    return block


#: One change each to §7.6's block that puts text, a bool or a non-object where the driver writes a
#: number or a per-level object. Oracle: ``driver._test_b`` writes ``TestBResult``'s floats, its
#: ``int`` τ_s and its per-level dicts, which JSON keeps as numbers and objects; ``float()`` and
#: ``int()`` would read each change below as a number, and ``.items()`` would fail on a non-object
#: as an ``AttributeError``, so a ``ValueError`` here is the parse's own refusal.
_LOCUS_BLOCK_NOT_A_NUMBER: dict[str, Callable[[dict[str, Any]], Any]] = {
    "c_as_text": lambda b: b.update(c_phi="0.5"),
    "tau_as_text": lambda b: b.update(tau="3"),
    "tau_as_a_bool": lambda b: b.update(tau=True),
    # τ_s is a count (:func:`mso._count`, as §8's strata read theirs): int() would truncate 3.9.
    "tau_as_a_float": lambda b: b.update(tau=3.9),
    "total_as_text": lambda b: _as_text(b, "total_mmd_squared"),
    "odd_share_as_a_bool": lambda b: b.update(odd_share=False),
    "persistence_share_as_text": lambda b: _as_text(b, "persistence_share"),
    "a_level_share_as_text": lambda b: _as_text(b["level_share"], "2"),
    "a_level_share_as_a_bool": lambda b: b["level_share"].update({"5": True}),
    "an_unscaled_level_share_as_a_bool": lambda b: b["level_share_unscaled"].update({"1": False}),
    "the_level_shares_as_text": lambda b: b.update(level_share=json.dumps(b["level_share"])),
    "the_level_shares_as_a_list": lambda b: b.update(level_share=list(b["level_share"].values())),
}

#: What the parse must still read: a number that is not finite, which ``locus_profile_failures``
#: names rather than the parse (its docstring), and an ``int`` where a float is written.
_LOCUS_BLOCK_STILL_NUMBERS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_nan_odd_share": lambda b: b.update(odd_share=float("nan")),
    "an_infinite_total": lambda b: b.update(total_mmd_squared=float("inf")),
    "a_nan_level_share": lambda b: b["level_share"].update({"1": float("nan")}),
    "an_int_share": lambda b: b["level_share_unscaled"].update({"1": 0}),
}


class TestTheLocusBlockStatesNumbers:
    """``_locus_profile`` and ``_levels`` read numbers, not text or bools (agent 6's leftover)."""

    def test_the_written_block_reads(self) -> None:
        """The mirror: the driver's own block parses, so the refusals below are not of everything."""
        profile = mso._locus_profile(_written_locus_block())
        assert profile.tau == 3
        assert profile.c_phi == 0.5

    @pytest.mark.parametrize("name", sorted(_LOCUS_BLOCK_NOT_A_NUMBER))
    def test_a_field_not_a_number_is_refused(self, name: str) -> None:
        block = _written_locus_block()
        _LOCUS_BLOCK_NOT_A_NUMBER[name](block)
        with pytest.raises(ValueError):
            mso._locus_profile(block)

    @pytest.mark.parametrize("name", sorted(_LOCUS_BLOCK_STILL_NUMBERS))
    def test_a_number_that_is_not_finite_is_still_read(self, name: str) -> None:
        block = _written_locus_block()
        _LOCUS_BLOCK_STILL_NUMBERS[name](block)
        mso._locus_profile(block)

    @pytest.mark.parametrize("value", ["0.25", True, False, None, [0.25]])
    def test_levels_refuses_a_level_that_is_not_a_number(self, value: object) -> None:
        """``_levels`` read through the τ_s = 15 rung too; ``None`` was refused before, by float()."""
        block = {"level_mmd_squared": {"1": value, "2": 0.1, "3": 0.1, "4": 0.1, "5": 0.1}}
        with pytest.raises(ValueError):
            mso._levels(block, "level_mmd_squared")

    def test_a_locus_block_spelled_as_text_is_refused_through_the_driver(
        self, world: World
    ) -> None:
        """The real entry point, ``scripts/study1_outcome.py``: exits 1 and writes no report. The
        unchanged record's exit 0 is ``test_the_new_guards_refuse_through_the_driver``'s mirror."""
        world.edit("phase3", _PHASE3_ONE_CHANGE["the_locus_block_c_as_text"])
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()


# ------------------------------------------------------ §7.6's locus, re-read from its own profile

#: One representable step, for landing beside a cut (``docs/testing_instructions.md`` §6).
_STEP = 2.0**-20


def _carrying(d: dict[str, Any]) -> dict[str, Any]:
    block: dict[str, Any] = d["test_b_carrying_locus"]
    return block


def _share(d: dict[str, Any], level: int, value: float) -> None:
    _carrying(d)["level_share"][str(level)] = value


#: One change each to a rejecting record whose locus, correlation, is §7.6's reading of the real
#: Test B it carries (:func:`recs.locus_test_b`; level-2 share 0.39, level-5 0.059, odd −0.007,
#: persistence 0.016). Oracle: §7.6's cuts, read by hand on the changed profile, give a locus that
#: is not the record's, or the profile is one the rule cannot read. Each is seen by
#: ``locus_profile_failures`` alone, or (the last) by the parse alone.
_PHASE3_LOCUS_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    # The locus moved, the profile unchanged: correlational levels, fresh, no sign-breaking part.
    "the_locus_read_as_directional": lambda d: d.update(locus="directional"),
    "the_locus_read_as_neither": lambda d: d.update(locus="neither"),
    # The profile moved one step past a cut, the locus unchanged: each reads neither.
    "level_2_share_one_step_under_its_cut": lambda d: _share(d, 2, 0.25 - _STEP),
    "level_5_share_one_step_over_its_cut": lambda d: _share(d, 5, 0.15 + _STEP),
    "persistence_share_on_its_strict_cut": lambda d: _carrying(d).update(persistence_share=0.5),
    # Odd share on its cut: directional, and in the level-share region, so the tie-break: neither.
    "odd_share_on_its_cut": lambda d: _carrying(d).update(odd_share=0.5),
    # No share is defined on a total at or below zero: §7.6 reads neither.
    "a_zero_total": lambda d: _carrying(d).update(total_mmd_squared=0.0),
    "a_negative_total": lambda d: _carrying(d).update(total_mmd_squared=-1e-9),
    # A profile the rule cannot read. Where the cuts would read it as correlation anyway (level 1,
    # which no cut reads; an odd share no comparison holds for; an infinite total), only the
    # readability check sees it.
    "a_nan_level_1_share": lambda d: _share(d, 1, float("nan")),
    "a_nan_level_2_share": lambda d: _share(d, 2, float("nan")),
    "a_nan_odd_share": lambda d: _carrying(d).update(odd_share=float("nan")),
    "a_nan_persistence_share": lambda d: _carrying(d).update(persistence_share=float("nan")),
    "an_infinite_total": lambda d: _carrying(d).update(total_mmd_squared=float("inf")),
    "a_profile_short_a_level": lambda d: _carrying(d)["level_share"].pop("5"),
}

#: Changes to the same record that §7.6's rule still reads as its locus: each cut's own value on
#: the inclusive side, one step inside the strict ones, and a non-positive total read as neither.
_PHASE3_LOCUS_ACCEPTED: dict[str, Callable[[dict[str, Any]], Any]] = {
    "level_2_share_on_its_cut": lambda d: _share(d, 2, 0.25),
    "level_5_share_on_its_cut": lambda d: _share(d, 5, 0.15),
    "persistence_share_one_step_under_its_cut": lambda d: _carrying(d).update(
        persistence_share=0.5 - _STEP
    ),
    "odd_share_one_step_under_its_cut": lambda d: _carrying(d).update(odd_share=0.5 - _STEP),
    "a_zero_total_read_as_neither": lambda d: [
        _carrying(d).update(total_mmd_squared=0.0),
        d.update(locus="neither"),
    ],
}

#: A Phase-3 configuration for the producer's own functions, run here at a unit test's B.
_LOCUS_CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=20,
    exploratory_reason="a composer test",
)


def _headline(locus: str) -> ContrastFeatures:
    """The central rule's headline contrast on :func:`recs.locus_features`, one row a window."""
    events, baselines = recs.locus_features(locus)
    empty = np.zeros((0, events.shape[1]))
    return ContrastFeatures(
        duration_seconds=recs.LOCUS_WINDOW_SECONDS,
        tau=3,
        arm="primary",
        event_ids=tuple(range(len(events))),
        baseline_event_ids=tuple(range(len(baselines))),
        events=events,
        baselines=baselines,
        echo_event_rows=(),
        echo_baseline_rows=(),
        echo_events=empty,
        echo_baselines=empty,
    )


def _period_blocks(locus: str) -> PeriodBlocks:
    """The period rule's blocks on :func:`recs.locus_features`: each event's schedule and its five
    shadows, one tile each, so each schedule's mean tile feature is its window's feature."""
    events, shadows = recs.locus_features(locus, n_baselines=N_SHADOWS * recs.LOCUS_ROWS)
    n = len(events)
    sums = np.concatenate([events[:, None, :], shadows.reshape(n, N_SHADOWS, -1)], axis=1)
    return PeriodBlocks(
        event_ids=tuple(range(1, n + 1)),
        weeks=tuple(tuple(range(1, N_SHADOWS + 1)) for _ in range(n)),
        tile_starts=tuple(() for _ in range(n)),
        kept=tuple(np.ones(1, dtype=np.bool_) for _ in range(n)),
        sums=BlockSums(
            sums=sums,
            squares=np.zeros((n, N_SHADOWS + 1, 10)),
            n_tiles=np.ones(n, dtype=np.int64),
        ),
    )


class TestTheLocusIsItsProfiles:
    """§7.6 applied to the record's own profile must give the record's locus (2026-12-05).

    The record's locus is the Phase-3 run's reading of the carrying rule's Test B, and its profile
    that Test B as the driver serialises it; the report prints the two side by side. Oracle: the
    producer's own reading of the Test B the profile came from (``phase3_verdict``, through
    ``outcome.locus_for``), and §7.6's cuts read by hand on each changed profile.
    """

    @pytest.mark.parametrize("carrier", ["central", "period"])
    @pytest.mark.parametrize("locus", ["correlation", "directional", "neither"])
    def test_the_run_s_locus_re_reads_from_the_profile_the_driver_records(
        self, locus: str, carrier: Rule
    ) -> None:
        """Under either window rule: the producer's functions choose and read the Test B
        (``locus_input``, ``phase3_verdict``; the period rule's through ``period_locus_result``),
        the driver's serialiser and writer's encoder carry it through JSON, the composer's parser
        reads it back, and the re-reading is the producer's locus. Any other locus is refused once.
        """
        central_b = headline_test_b(_headline(locus), _LOCUS_CONFIG, c_phi=LOCUS_C)
        ran = []

        def period() -> Any:
            ran.append(carrier)
            return period_locus_result(
                _period_blocks(locus),
                c_phi=LOCUS_C,
                n_permutations=_LOCUS_CONFIG.B,
                tau=3,
                exploratory_reason=_LOCUS_CONFIG.exploratory_reason,
            )

        carried = locus_input(carrier, central_b, period)
        assert ran == ([carrier] if carrier == "period" else [])
        verdict = phase3_verdict(
            Zone.CLEAN_REJECTION,
            Zone.CLEAN_REJECTION,
            Zone.CLEAN_NULL,
            window_robust=True,
            locus_result=carried,
        )
        # The construction gives its locus on either rule (not saturated: three loci, two rules).
        assert verdict.locus is LevelLocus(locus)
        written = json.dumps({"rule": carrier, **driver._test_b(carried)}, default=rec._jsonable)
        profile = mso._locus_profile(json.loads(written))
        # JSON carries every number the rule reads exactly.
        assert profile.level_share == carried.level_share
        assert (profile.total_mmd_squared, profile.odd_share, profile.persistence_share) == (
            carried.total_mmd_squared,
            carried.odd_share,
            carried.persistence_share,
        )
        assert mso.locus_profile_failures(verdict.locus, profile) == []
        for other in set(LevelLocus) - {verdict.locus}:
            assert len(mso.locus_profile_failures(other, profile)) == 1, other

    @pytest.mark.parametrize(
        ("locus", "carrier"),
        [
            ("correlation", "central"),
            ("directional", "central"),
            ("neither", "central"),
            ("directional", "period"),
        ],
    )
    def test_a_record_s_own_locus_is_read_and_reported(
        self, world: World, monkeypatch: pytest.MonkeyPatch, locus: str, carrier: str
    ) -> None:
        """A record written by the driver's writer, its carrying block the driver's serialiser on
        a real Test B whose producer reading is ``locus``, is read and reported with that locus."""
        _rejecting_with(world, monkeypatch, locus=locus, carrier=carrier)
        doc = _phase3_doc(world)
        result = recs.locus_test_b(locus)
        assert locus_for(result, test_a_rejected=True) is LevelLocus(locus)
        block = doc["test_b_carrying_locus"]
        assert block["level_share"] == {str(n): v for n, v in result.level_share.items()}
        assert block["odd_share"] == result.odd_share
        assert block["persistence_share"] == result.persistence_share
        assert block["total_mmd_squared"] == result.total_mmd_squared
        config = Phase3Config.from_registered(world.registered)
        assert mso.phase3_record_failures(doc, config=config) == []
        reading = mso.compose_outcome_report(world.inputs())["locus_reading"]
        assert (reading["locus"], reading["rule"]) == (locus, carrier)

    @pytest.mark.parametrize("name", sorted(_PHASE3_LOCUS_ONE_CHANGE))
    def test_one_change_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        _rejecting_with(world, monkeypatch)
        doc = copy.deepcopy(_phase3_doc(world))
        _PHASE3_LOCUS_ONE_CHANGE[name](doc)
        config = Phase3Config.from_registered(world.registered)
        failures = mso.phase3_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase3_record(doc, config=config)

    @pytest.mark.parametrize("name", sorted(_PHASE3_LOCUS_ACCEPTED))
    def test_a_profile_the_rule_still_reads_as_its_locus_is_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """The mirror: a guard that refused every changed profile, or read a cut on its wrong
        side, fails here."""
        _rejecting_with(world, monkeypatch)
        doc = copy.deepcopy(_phase3_doc(world))
        _PHASE3_LOCUS_ACCEPTED[name](doc)
        config = Phase3Config.from_registered(world.registered)
        assert mso.phase3_record_failures(doc, config=config) == []

    @pytest.mark.parametrize("name", ["the_locus_read_as_directional", "a_nan_odd_share"])
    def test_compose_outcome_report_refuses_it(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """Through the composer's entry point: one failure, the Phase-3 record's."""
        _rejecting_with(world, monkeypatch)
        world.edit("phase3", _PHASE3_LOCUS_ONE_CHANGE[name])
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"
        assert len(refused.value.failures) == 1

    @pytest.mark.parametrize(
        ("name", "status"),
        [
            ("the_locus_read_as_neither", 1),
            ("level_5_share_one_step_over_its_cut", 1),
            ("a_nan_level_1_share", 1),
            # The mirror: a profile moved onto a cut the rule still reads as the locus.
            ("level_2_share_on_its_cut", 0),
        ],
    )
    def test_the_driver_refuses_it(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str, status: int
    ) -> None:
        """Through ``scripts/study1_outcome.py``: a refusal exits 1 and writes nothing; the mirror
        exits 0 and the report states the moved share beside the locus."""
        _rejecting_with(world, monkeypatch)
        change = _PHASE3_LOCUS_ACCEPTED.get(name) or _PHASE3_LOCUS_ONE_CHANGE[name]
        world.edit("phase3", change)
        assert script.main(world.argv()) == status
        out = world.out / mso.OUTCOME_REPORT_FILE
        assert out.exists() is (status == 0)
        if status == 0:
            reading = json.loads(out.read_text())["locus_reading"]
            assert (reading["locus"], reading["level_share"]["2"]) == ("correlation", 0.25)


class TestTheStrataGuardsThroughTheDriver:
    @pytest.mark.parametrize(
        ("name", "status"),
        [
            ("an_event_counted_into_another_stratum", 1),
            ("the_run_counts_another_n", 1),
            ("a_stratum_cut_at_16", 1),
            ("a_stratum_row_missing_from_the_table", 1),
            ("no_strata_block", 1),
            # The mirror: a change every strata audit accepts.
            ("unchanged", 0),
        ],
    )
    def test_the_strata_audits_refuse_through_the_driver(
        self, world: World, name: str, status: int
    ) -> None:
        """§8's active-egg strata audited through ``scripts/study1_outcome.py``: a record whose
        strata are not cut by its events' own counts, do not sum to its event count, are not cut
        at §8's edges, or disagree with §8's table, exits 1 and writes nothing. The mirror moves
        event 104 from 14 to 4 active eggs, still [4, 15), and stratum [4, 15)'s p in the block and
        its row alike; it is read, and the report states the moved p."""
        if name == "unchanged":

            def accepted(d: dict[str, Any]) -> None:
                _egg_count(d, 104, 4)
                _stratum_field(d, 0, "p_value", 0.04)

            world.edit("phase3", accepted)
        else:
            world.edit("phase3", _PHASE3_ONE_CHANGE[name])
        assert script.main(world.argv()) == status
        out = world.out / mso.OUTCOME_REPORT_FILE
        assert out.exists() is (status == 0)
        if status == 0:
            stated = json.loads(out.read_text())["active_egg_strata"]
            assert stated["strata"][0]["p_value"] == 0.04


class TestTheArmsGuardsThroughTheDriver:
    @pytest.mark.parametrize(
        ("name", "status"),
        [
            ("a_record_row_for_a_grid_arm", 1),
            ("the_headline_cell_off_the_central_p", 1),
            ("window_robust_off_the_carrying_four", 1),
            ("a_carrying_p_not_a_probability", 1),
            ("a_carrying_p_one_step_past_1", 1),
            ("a_curve_short_a_perturbation", 1),
            ("a_period_test_d_short_a_perturbation", 1),
            ("an_arm_without_its_test_c", 1),
            ("an_arm_with_test_a_alone", 1),
            # The mirror: a change every guard accepts.
            ("unchanged", 0),
        ],
    )
    def test_the_arms_audits_refuse_through_the_driver(
        self, world: World, name: str, status: int
    ) -> None:
        """What §8's table reads from the Phase-3 record, audited through
        ``scripts/study1_outcome.py``: a record whose table already holds a row the composer adds,
        whose central p is two numbers, whose window robustness is not §6.4's criterion on the
        carrying rule's four, whose Test D is short a perturbation, or one of whose arms that ran
        lacks its Test C row or holds Test A alone (round 1, K1), exits 1 and writes nothing.
        Each change is one only that guard sees (``test_one_change_is_refused``). The mirror moves
        a non-headline cell's p, a non-deciding perturbation's under each rule, and the record's
        own out-of-bound row's; it is read, and the table states the moved p's."""
        if name == "unchanged":

            def accepted(d: dict[str, Any]) -> None:
                _cell(d, 3600, 6, "rbf").update(p_value=0.02)
                _curve_point(d, "start-1800s").update(p_value=0.03)
                d["period_rule"]["test_d"]["start+1800s"].update(p_pair=0.04)
                d["arms"]["rows"][1].update(p_value=0.045)

            world.edit("phase3", accepted)
        else:
            world.edit("phase3", _PHASE3_ONE_CHANGE[name])
        assert script.main(world.argv()) == status
        out = world.out / mso.OUTCOME_REPORT_FILE
        assert out.exists() is (status == 0)
        if status == 0:
            rows = json.loads(out.read_text())["arms"]["rows"]
            by_cell = {
                (c["T_seconds"], c["depth"], c["kernel"]): r["p_value"]
                for r in rows
                if (c := r["grid_cell"]) is not None
            }
            by_move = {
                (r["carrier"], r["perturbation"]): r["p_value"] for r in rows if r["perturbation"]
            }
            assert by_cell[(3600, 6, "rbf")] == 0.02
            assert by_move[("central", "start-1800s")] == 0.03
            assert by_move[("period", "start+1800s")] == 0.04
            assert rows[1]["p_value"] == 0.045


def _carrying_count_as_a_float(arm: dict[str, Any]) -> None:
    """Spell the count ``arm``'s carrying rule is read with as a float ``int()`` reads back: the
    central block's event count, which D²'s per-window lists are held to by length (``40 == 40.0``,
    so that audit cannot see it), or the period reading's block count."""
    if arm["reading"]["carrier"] == "central":
        arm["central"]["n_events"] = float(arm["central"]["n_events"])
    else:
        arm["period"]["n_blocks"] = float(arm["period"]["n_blocks"])


def _rezoned(
    arm: dict[str, Any], *, joint: object = None, mirror: bool = True, **reading: Any
) -> None:
    """Change ``arm``'s carrying reading and record its zone as the driver records it.

    Oracle: §7.4's own reading of the changed reading (:func:`read_phase5`, its interval read at
    ``p ≥ 0.20``, as ``gcpsig.network.phase5_run`` reads an arm). With ``joint`` the zone's MMD² is
    then spelled so: ``True`` beside a statistic of 1.0 is the value a bare read compares equal. A
    changed statistic or interval is the carrier's own, so it is written into the carrier's block
    too (:func:`_mirrored`), as the driver writes a reading from its carrier; with ``mirror``
    false it is not, so the reading departs from its carrier.
    """
    if mirror:
        _mirrored(arm, reading)
    else:
        arm["reading"].update(reading)
    r = arm["reading"]
    interval = (float(r["interval"][0]), float(r["interval"][1]))
    excludes = interval_above_zero(interval) if r["p"] >= INTERVAL_P else False
    zone = read_phase5(
        r["p"], float(r["statistic"]), effect_floor=r["floor"], effect_ci_excludes_null=excludes
    )
    assert zone.zone is not None
    arm["zone"] = {
        "zone": zone.zone.value,
        "p_value": zone.p_value,
        "joint_mmd2": zone.joint_mmd2 if joint is None else joint,
        "effect_floor": zone.effect_floor,
        "resolution": zone.resolution.value,
    }


def _carried(
    arm: dict[str, Any], rule_p: float, *, rezone: bool = True, joint: object = None, **reading: Any
) -> None:
    """Move ``arm``'s carrying rule's own p to ``rule_p`` and its carrying p with it, as §6.7 ties
    them: twice the smaller of the central and period p's, at most 1 (2026-12-07,
    :func:`mso.carrying_reading_failures`). ``rule_p`` stays the smaller, so the same rule carries. The
    rest of ``reading`` changes with it, and the zone is recorded as :func:`_rezoned` records it,
    or left as it was with ``rezone`` false."""
    carrier = arm["reading"]["carrier"]
    other = arm["period" if carrier == "central" else "central"]["p"]
    assert rule_p < other, (rule_p, other)
    arm[carrier]["p"] = rule_p
    if rezone:
        _rezoned(arm, joint=joint, p=min(1.0, 2.0 * rule_p), **reading)
    else:
        _mirrored(arm, {"p": min(1.0, 2.0 * rule_p), **reading})


def _mirrored(arm: dict[str, Any], reading: Mapping[str, Any]) -> None:
    """Change ``arm``'s carrying reading, and write a changed statistic or interval into the
    carrier's block too: §6.7 reads the carrier's statistic against its floor with its interval,
    and the composer ties the reading's to the carrier's (:func:`mso.carrying_reading_failures`,
    2026-12-07)."""
    arm["reading"].update(reading)
    carrier = arm["reading"]["carrier"]
    for key in ("statistic", "interval"):
        if key in reading:
            arm[carrier][key] = copy.deepcopy(reading[key])


def _retied(arm: dict[str, Any], config: Mapping[str, Any]) -> None:
    """Write ``arm``'s reading again from its central and period p's, as the driver writes it
    (:func:`gcpsig.network.period.phase5_two_rules`, §6.7): twice the smaller, at most 1, carried by
    the smaller's reading (the central one on a tie) with that reading's statistic, interval and
    registered floor (``config``, the record's configuration), and its zone recorded. With one of
    the two readings recorded not run, the other carries alone, its p not doubled (§6.7, amendment
    2026-12-07, second entry)."""
    ran = [name for name in ("central", "period") if arm[name].get("not_run") is None]
    if len(ran) == 2:
        central, period = arm["central"]["p"], arm["period"]["p"]
        carrier = "central" if central <= period else "period"
        p = min(1.0, 2.0 * min(central, period))
    else:
        (carrier,) = ran
        p = arm[carrier]["p"]
    _rezoned(
        arm,
        p=p,
        carrier=carrier,
        statistic=arm[carrier]["statistic"],
        floor=config["effect_floor" if carrier == "central" else "period_floor"],
        interval=arm[carrier]["interval"],
    )


#: K's registered B, which Phase 5's configuration reads (``Phase5Config.from_registered``).
_REGISTERED_B = 10_000

#: Each permutation p the Phase-5 record carries, by where one of each sits: an arm's central joint
#: p (the RBF headline) and its linear p, D²'s, a per-summary test's p and its RBF p, and an arm's
#: period reading's. Each is ``(1 + k)/(B + 1)`` as the run writes it, and the composer reads each
#: at K's B (2026-12-07).
_PERMUTATION_P_SITES: dict[str, Callable[[dict[str, Any]], tuple[dict[str, Any], str]]] = {
    "joint": lambda d: (d["primary"]["central"], "p"),
    "linear": lambda d: (d["arms"]["error_list"]["central"], "linear_p"),
    "d2": lambda d: (d["primary"]["central"]["second_moment"], "p"),
    "summary": lambda d: (_summary(d, _OOB, "offdiagonal_mean"), "p"),
    "summary_rbf": lambda d: (_summary(d, "error_list", "participation_ratio"), "rbf_p"),
    "period": lambda d: (d["arms"][_OOB]["period"], "p"),
}
#: A permutation p at K's B (k = 3,699); one at B = 99 near it (k = 36), which is not one at K's
#: (0.37 · 10,001 = 3,700.37); and the point halfway between two of K's, inside [1/(B + 1), 1].
_P_ON_THE_LATTICE = 3700 / (_REGISTERED_B + 1)
_P_AT_B_99 = 37 / (99 + 1)
_P_OFF_THE_LATTICE = 3700.5 / (_REGISTERED_B + 1)


#: The sites of :data:`_PERMUTATION_P_SITES` an arm's carrying p is read from, by that arm: its
#: central joint p and its period p (§6.7, twice the smaller, at most 1).
_CARRYING_SITES: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "joint": lambda d: d["primary"],
    "period": lambda d: d["arms"][_OOB],
}


def _p_at(site: str, p: float) -> Callable[[dict[str, Any]], None]:
    """The change setting the permutation p at ``site`` (:data:`_PERMUTATION_P_SITES`) to ``p``.

    At a site the carrying p is read from (:data:`_CARRYING_SITES`) the arm's reading is written
    again from its two p's as the driver writes it (:func:`_retied`), so the record changes at that
    p alone and the carrying p's tie (2026-12-07) holds."""

    def change(d: dict[str, Any]) -> None:
        block, key = _PERMUTATION_P_SITES[site](d)
        block[key] = p
        if site in _CARRYING_SITES:
            _retied(_CARRYING_SITES[site](d), d["provenance"]["config"])

    return change


#: Changes to the Phase-5 record the read accepts: each the mirror of a refusal below, the same
#: reading with its numbers numbers.
_PHASE5_ACCEPTED: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_statistic_of_one": lambda d: _rezoned(d["primary"], statistic=1.0),
    "an_interval_read_above_zero": lambda d: _carried(
        d["primary"], 2500 / (_REGISTERED_B + 1), interval=[1.0, 2.0]
    ),
    # The mirror of the upper end spelled as a bool: a point interval, two finite values in order,
    # lies wholly above 0 when its one value does (§7.1), and is read.
    "a_point_interval_read_above_zero": lambda d: _carried(
        d["primary"], 2500 / (_REGISTERED_B + 1), interval=[1.0, 1.0]
    ),
    # The mirrors of the amendment of 2026-12-06 (sixth entry): an arm refused at a window, eggs
    # left out of a window and of a tile, and a window with no D², each as the driver writes it.
    "an_arm_refused_at_a_window": lambda d: _refused_5(d),
    # Round 14's I1: the error-list arm refused at a window its cleaning left with one active egg,
    # the eggs the removal took named and none left out; and one leaving both kinds.
    "an_arm_refused_at_a_window_its_removal_took_eggs_off": lambda d: _refused_5(
        d, left_out=[], removed=[1, 2, 3]
    ),
    "an_arm_refused_at_a_window_its_removal_took_off_and_left_out": lambda d: _refused_5(
        d, left_out=[3], removed=[1, 2]
    ),
    "eggs_left_out": lambda d: (
        d["primary"]["central"]["eggs_left_out"]["event"].__setitem__(0, 2),
        d["primary"]["period_eggs_left_out"].update(tiles=1, eggs=3),
    ),
    "a_window_with_no_d2": lambda d: d["primary"]["central"]["second_moment"].update(
        event_windows_left_out=1
    ),
    # The mirrors of the amendment of 2026-12-06 (eighth entry): a primary window, and a primary
    # tile, left with fewer than two eggs and left out, and D² not run, each as the driver writes
    # it.
    "a_window_left_out": lambda d: _window_left_out(d),
    # The owner's decision of 2026-12-08, item 27 (a): an arm leaves out a window already short
    # in the primary reading, as the primary leaves it out, and is read; one leaving out a window
    # the primary read is refused (``an_arm_leaving_an_event_window_out``).
    "an_arm_leaving_out_the_primary_s_window": lambda d: _the_primary_s_window_left_out(d),
    "an_event_left_with_no_baseline": lambda d: _window_left_out(d, without_baseline=True),
    "a_tile_left_out": lambda d: _tile_left_out(d),
    "d2_not_run": lambda d: _d2_not_run(d),
    # The mirrors of §6.7's per-summary tests' two ties (2026-12-07): a p at exactly the floor a
    # permutation p has at the registered B = 10,000, and a linear statistic at exactly the squared
    # difference of its means, each the bound and each read.
    "a_summary_p_at_the_floor_of_b": lambda d: _summary(d, "primary", "spectral_radius").update(
        p=1 / (_REGISTERED_B + 1)
    ),
    "a_summary_statistic_at_its_means_bound": lambda d: _at_means_bound(
        _summary(d, "error_list", "participation_ratio")
    ),
    # The mirrors of the lattice's refusals (2026-12-07): each permutation p moved to another of
    # K's, and to each end of the lattice, 1/(B + 1) and 1.
    **{f"the_{site}_p_elsewhere_on_the_lattice": _p_at(site, _P_ON_THE_LATTICE) for site in _PERMUTATION_P_SITES},
    **{f"the_{site}_p_at_the_floor": _p_at(site, 1 / (_REGISTERED_B + 1)) for site in _PERMUTATION_P_SITES},
    **{f"the_{site}_p_at_one": _p_at(site, 1.0) for site in _PERMUTATION_P_SITES},
    # The mirrors of the carrying p's tie (2026-12-07): the carrying rule's own p moved and the
    # carrying p twice it; and both p's above one half, so twice the smaller is capped at 1.
    "the_carrying_rule_s_p_moved_with_its_reading": lambda d: _carried(
        d["primary"], 2500 / (_REGISTERED_B + 1)
    ),
    "the_carrying_p_capped_at_one": lambda d: _both_above_one_half(d["primary"], d),
}  # fmt: skip


def _both_above_one_half(arm: dict[str, Any], d: dict[str, Any]) -> None:
    """``arm``'s central p 7,000/10,001 and its period p 6,000/10,001, its reading written again
    from them (:func:`_retied`): the period reading carries, and twice its p, 12,000/10,001, is
    capped at 1."""
    arm["central"]["p"] = 7000 / (_REGISTERED_B + 1)
    arm["period"]["p"] = 6000 / (_REGISTERED_B + 1)
    _retied(arm, d["provenance"]["config"])


def _summary(d: dict[str, Any], arm: str, name: str) -> dict[str, Any]:
    """One per-summary test of one arm's central block, in place."""
    block = d["primary"] if arm == "primary" else d["arms"][arm]
    test: dict[str, Any] = block["central"]["summary_tests"][name]
    return test


def _at_means_bound(test: dict[str, Any], *, beyond: float = 0.0) -> None:
    """Set a linear statistic to the squared difference of its means, ``beyond`` past it."""
    gap = (test["event_mean"] - test["baseline_mean"]) ** 2
    scale = max(1.0, test["event_mean"] ** 2, test["baseline_mean"] ** 2)
    test["statistic"] = gap + beyond * scale


_D2_NOT_RUN = "fewer than two windows on a side of D²'s contrast have a D² (planted)"


def _window_left_out(
    d: dict[str, Any], *, without_baseline: bool = False, arm: str | None = None, **change: Any
) -> None:
    """The primary reading's last event left out, by its own window or for want of a baseline;
    ``change`` then alters the record's ``windows_left_out``. ``arm`` names one of §8's arms to
    leave it out of in place of the primary."""
    central = d["primary"]["central"] if arm is None else d["arms"][arm]["central"]
    left = central["windows_left_out"]
    if without_baseline:
        left.update(events_without_baseline=[d["events"][-1]], baseline=2)
    else:
        left["event"] = [d["events"][-1]]
    left.update(change)
    central["n_events"] -= 1
    central["eggs_left_out"]["event"].pop()
    central["second_moment"]["event_pairs_left_out"].pop()


def _the_primary_s_window_left_out(d: dict[str, Any]) -> None:
    """The primary's last event left out by its own window, and by each of §8's arms alike."""
    _window_left_out(d)
    for arm in d["arms"]:
        _window_left_out(d, arm=arm)


def _tile_left_out(d: dict[str, Any], *, uncounted: bool = False) -> None:
    """The primary period reading's last block left out, its one position's tile short."""
    d["primary"]["period_tiles_left_out"] = {
        "tiles": 1,
        "positions": 1,
        "blocks": [d["period_events"][-1]],
    }
    if not uncounted:
        d["primary"]["period"]["n_blocks"] -= 1


def _d2_not_run(d: dict[str, Any], *, arm: str | None = None, **change: Any) -> None:
    """The primary arm's D² not run, one event window keeping a D², as the driver writes it; or
    ``arm``'s, one of §8's."""
    central = d["primary"]["central"] if arm is None else d["arms"][arm]["central"]
    central["second_moment"].update(
        p=None,
        statistic=None,
        event_mean=None,
        baseline_mean=None,
        not_run=_D2_NOT_RUN,
        event_windows_left_out=central["n_events"] - 1,
    )
    central["second_moment"].update(change)


_OOB = "out_of_bound_excluded"
#: An out-of-bound arm refused at a window, as :meth:`gcpsig.network.phase5_run.
#: Phase5ArmRefusedError.record` keeps it.
_REFUSAL_5: dict[str, Any] = {
    "reason": "the out_of_bound_excluded arm leaves event 12's window with 1 Phase-5 egg(s)",
    "unit": "window",
    "start": "2005-03-01T01:00:00+00:00",
    "what": "event 12's window",
    "eggs": [4],
    "left_out": [1, 2, 3],
    "removed": [],
}


def _refused_5(d: dict[str, Any], **change: Any) -> None:
    """The out-of-bound arm refused at a window in place of its run, the refusal changed."""
    d["arms"].pop(_OOB)
    d["refused"][_OOB] = {**_REFUSAL_5, **change}


def _refused_5_without_removed(d: dict[str, Any]) -> None:
    """The refusal in its form before it named the eggs the removal took (the record's
    version 4)."""
    _refused_5(d)
    d["refused"][_OOB].pop("removed")


def _interval_out_of_order(arm: dict[str, Any]) -> None:
    """Carry ``arm`` at p ≥ 0.20 with its zone recorded for [2.0, 2.0], then write its interval, in
    the reading and the carrier alike, as [2.0, 1.0]: its upper end below its lower."""
    _carried(arm, 2500 / (_REGISTERED_B + 1), interval=[2.0, 2.0])
    _mirrored(arm, {"interval": [2.0, 1.0]})


#: One change each to the Phase-5 record, every one a single audit's.
_PHASE5_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_dry_run": lambda d: d.update(synthetic_stand_in=True),
    "no_phase1_verdict": lambda d: d.update(phase1_verdict=None),
    "an_exploratory_run": lambda d: d["provenance"]["config"].update(exploratory_reason="x"),
    "another_b": lambda d: d["provenance"]["config"].update(B=99),
    "no_span": lambda d: d.pop("span"),
    "another_span": lambda d: d["span"].update(last_day="2014-12-31"),
    "no_registry": lambda d: d.pop("registry"),
    "another_registry": lambda d: d["registry"].update(sha256="0" * 64),
    "a_d2_block_outside_a_central_block": lambda d: d.update(
        second_moment=d["primary"]["central"]["second_moment"]
    ),
    "d2_without_1_over_ipr": lambda d: d["primary"]["central"].pop("diagnostics"),
    "an_arm_without_its_d2_and_1_over_ipr": lambda d: [
        d["arms"]["error_list"]["central"].pop(k) for k in ("second_moment", "diagnostics")
    ],
    # An extra field: only the exact-form check sees it, where a missing one also fails the read.
    "a_d2_block_of_another_form": lambda d: d["primary"]["central"]["second_moment"].update(
        n_events=3
    ),
    "a_d2_p_not_a_probability": lambda d: d["primary"]["central"]["second_moment"].update(p=1.5),
    # §6.7's per-window counts of D² pairs left out (amendment 2026-12-04, third entry).
    "a_d2_count_list_one_window_long": lambda d: d["primary"]["central"]["second_moment"][
        "event_pairs_left_out"
    ].append(0),
    "a_d2_count_list_one_window_short": lambda d: d["arms"]["error_list"]["central"][
        "second_moment"
    ]["baseline_pairs_left_out"].pop(),
    "a_negative_d2_count": lambda d: d["primary"]["central"]["second_moment"][
        "baseline_pairs_left_out"
    ].__setitem__(0, -1),
    "a_d2_count_not_an_integer": lambda d: d["arms"]["out_of_bound_excluded"]["central"][
        "second_moment"
    ]["event_pairs_left_out"].__setitem__(0, 1.0),
    "a_d2_count_a_boolean": lambda d: d["primary"]["central"]["second_moment"][
        "event_pairs_left_out"
    ].__setitem__(0, True),
    "d2_counts_not_a_list": lambda d: d["primary"]["central"]["second_moment"].update(
        baseline_pairs_left_out=0
    ),
    # NaN, which JSON carries and float() accepts: only the finite check sees it.
    "a_1_over_ipr_not_a_number": lambda d: d["arms"]["out_of_bound_excluded"]["central"][
        "diagnostics"
    ].update(event_inverse_participation=float("nan")),
    "a_1_over_ipr_not_positive": lambda d: d["primary"]["central"]["diagnostics"].update(
        baseline_inverse_participation=0.0
    ),
    # The carrying p moved across 0.005 with its rule's own p (:func:`_carried`), its zone left.
    "a_zone_off_its_reading": lambda d: _carried(
        d["primary"],
        (5 if d["primary"]["reading"]["p"] >= 0.005 else 2500) / (_REGISTERED_B + 1),
        rezone=False,
    ),
    # The carrying reading's floor and its zone's moved together off the registered floor, by an
    # amount that moves no zone: only the registered-floor check sees it.
    "another_floor": lambda d: (
        d["primary"]["reading"].update(floor=d["primary"]["reading"]["floor"] + 2**-30),
        d["primary"]["zone"].update(effect_floor=d["primary"]["reading"]["floor"]),
    ),
    # The counts and numbers agent 11 found still read by int() and float() (2026-12-06), each
    # spelled so a bare read takes it for the record's own value: the carrying counts, an arm's p
    # (§8's arms were read by the report and not by this audit), the period events, and the
    # recorded zone's MMD² and the interval beside readings _PHASE5_ACCEPTED reads.
    "the_primary_count_as_a_float": lambda d: _carrying_count_as_a_float(d["primary"]),
    "an_arm_count_as_a_float": lambda d: _carrying_count_as_a_float(d["arms"]["error_list"]),
    "an_arm_p_as_text": lambda d: _as_text(d["arms"]["out_of_bound_excluded"]["reading"], "p"),
    "a_period_event_as_text": lambda d: d["period_events"].__setitem__(
        0, repr(d["period_events"][0])
    ),
    "a_period_event_as_a_float": lambda d: d["period_events"].__setitem__(
        0, float(d["period_events"][0])
    ),
    "the_zone_mmd2_as_a_bool": lambda d: _rezoned(d["primary"], statistic=1.0, joint=True),
    "an_interval_end_as_a_bool": lambda d: _carried(
        d["primary"], 2500 / (_REGISTERED_B + 1), interval=[True, 2.0]
    ),
    # The interval's upper end, read as the lower is (interval_above_zero's refusal of an interval
    # that is not two finite values in order, §7.1): spelled as a bool beside a zone recorded for
    # [1.0, 1.0], and below the lower end beside a zone recorded for [2.0, 2.0]. Each zone is the
    # one a read of the lower end alone would give, so only reading the upper end refuses it.
    "the_upper_interval_end_as_a_bool": lambda d: _carried(
        d["primary"], 2500 / (_REGISTERED_B + 1), interval=[1.0, True]
    ),
    "an_interval_out_of_order": lambda d: _interval_out_of_order(d["primary"]),
    # The amendment of 2026-12-06 (sixth entry): D²'s windows left out, the eggs left out, and an
    # arm refused, each malformed in one place.
    "d2_windows_left_out_leaving_one": lambda d: d["primary"]["central"]["second_moment"].update(
        event_windows_left_out=d["primary"]["central"]["n_events"] - 1
    ),
    "d2_windows_left_out_a_bool": lambda d: d["arms"][_OOB]["central"]["second_moment"].update(
        baseline_windows_left_out=True
    ),
    "eggs_left_out_one_window_short": lambda d: d["primary"]["central"]["eggs_left_out"][
        "event"
    ].pop(),
    "eggs_left_out_negative": lambda d: d["arms"][_OOB]["central"]["eggs_left_out"][
        "baseline"
    ].__setitem__(0, -1),
    "period_eggs_left_out_on_no_tile": lambda d: d["arms"]["error_list"][
        "period_eggs_left_out"
    ].update(eggs=2),
    "no_refused_block": lambda d: d.pop("refused"),
    "an_arm_run_and_refused": lambda d: d["refused"].update({_OOB: dict(_REFUSAL_5)}),
    "a_refusal_left_with_two_eggs": lambda d: _refused_5(d, eggs=[3, 4], left_out=[1, 2]),
    # Naming neither eggs removed nor left out: a window short before any removal.
    "a_refusal_leaving_nothing_out": lambda d: _refused_5(d, left_out=[]),
    "a_refusal_naming_its_removed_eggs_by_no_ids": lambda d: _refused_5(d, removed=["1"]),
    "a_refusal_without_its_removed_eggs": lambda d: _refused_5_without_removed(d),
    "a_refusal_of_another_unit": lambda d: _refused_5(d, unit="day"),
    # The amendment of 2026-12-06 (eighth entry): windows and tiles left out, and D² not run, each
    # malformed in one place.
    "a_window_left_out_uncounted": lambda d: d["primary"]["central"]["windows_left_out"][
        "event"
    ].append(d["events"][-1]),
    "a_window_left_out_naming_no_event": lambda d: _window_left_out(d, event=[999_999]),
    "an_event_left_out_twice": lambda d: _window_left_out(
        d, events_without_baseline=[d["events"][-1]], baseline=1
    ),
    "an_event_without_baseline_and_no_baseline_out": lambda d: _window_left_out(
        d, without_baseline=True, baseline=0
    ),
    "an_arm_leaving_a_baseline_out": lambda d: d["arms"][_OOB]["central"][
        "windows_left_out"
    ].update(baseline=1),
    "an_arm_leaving_an_event_window_out": lambda d: _window_left_out(d, arm=_OOB),
    "windows_left_out_of_another_form": lambda d: d["primary"]["central"][
        "windows_left_out"
    ].update(tiles=0),
    "a_tile_left_out_taking_no_position": lambda d: d["primary"].update(
        period_tiles_left_out={"tiles": 1, "positions": 0, "blocks": []}
    ),
    "a_block_left_out_uncounted": lambda d: _tile_left_out(d, uncounted=True),
    "d2_not_run_stating_its_numbers": lambda d: _d2_not_run(d, p=0.5),
    "d2_not_run_with_two_windows_a_side": lambda d: _d2_not_run(d, event_windows_left_out=0),
    "d2_not_run_with_no_reason": lambda d: _d2_not_run(d, not_run=" "),
    # §6.7's per-summary tests (the record's version 2, 2026-12-07): the version, and each block
    # malformed or off one of its two ties in one place.
    "a_record_of_the_first_form": lambda d: d.pop("schema_version"),
    "an_arm_without_its_summary_tests": lambda d: d["arms"][_OOB]["central"].pop("summary_tests"),
    "summary_tests_on_the_period_reading": lambda d: d["primary"]["period"].update(
        summary_tests=d["primary"]["central"]["summary_tests"]
    ),
    "a_summary_missing": lambda d: d["arms"]["error_list"]["central"]["summary_tests"].pop(
        "spectral_radius"
    ),
    "a_summary_test_of_another_form": lambda d: _summary(d, "primary", "offdiagonal_mean").update(
        n_events=3
    ),
    "a_summary_p_as_text": lambda d: _as_text(_summary(d, _OOB, "offdiagonal_mean"), "p"),
    # Half the floor a permutation p has at the registered B: p = (1 + #ge)/(B + 1) ≥ 1/(B + 1).
    "a_summary_p_below_the_floor_of_b": lambda d: _summary(d, "primary", "offdiagonal_mean").update(
        p=0.5 / (_REGISTERED_B + 1)
    ),
    "an_rbf_p_above_one": lambda d: _summary(d, "error_list", "spectral_radius").update(rbf_p=1.5),
    # A millionth of the squared mean past the bound: a thousand times the allowance.
    "a_summary_statistic_beyond_its_means": lambda d: _at_means_bound(
        _summary(d, "primary", "participation_ratio"), beyond=1e-6
    ),
    # Every permutation p on K's lattice (2026-12-07): each moved halfway between two of K's, and
    # to one at B = 99; and the two read by nothing else, spelled as text. Then the lattice's two
    # ends, each a step past it within the tolerance on p·(B + 1): 0, which is p·(B + 1) whole
    # (k = −1), and the double just above 1, 2e-12 from the whole B + 1. The run writes neither.
    **{f"the_{site}_p_off_the_lattice": _p_at(site, _P_OFF_THE_LATTICE) for site in _PERMUTATION_P_SITES},
    **{f"the_{site}_p_at_b_99": _p_at(site, _P_AT_B_99) for site in _PERMUTATION_P_SITES},
    "the_linear_p_as_text": lambda d: _as_text(d["arms"]["error_list"]["central"], "linear_p"),
    "the_period_p_as_text": lambda d: _as_text(d["arms"][_OOB]["period"], "p"),
    "the_d2_p_zero": _p_at("d2", 0.0),
    "the_joint_p_a_double_above_one": _p_at("joint", float(np.nextafter(1.0, 2.0))),
    # The carrying p off §6.7's combination of its two p's (2026-12-07), each rezoned so the zone
    # check reads it: the smaller p not doubled; one unit in the last place off, the allowance
    # being zero; and an arm's carrying p twice the larger.
    "a_carrying_p_not_doubled": lambda d: _rezoned(
        d["primary"], p=min(d["primary"]["central"]["p"], d["primary"]["period"]["p"])
    ),
    "a_carrying_p_one_ulp_off": lambda d: _rezoned(
        d["primary"], p=float(np.nextafter(d["primary"]["reading"]["p"], 1.0))
    ),
    "an_arm_carrying_p_twice_the_larger": lambda d: _rezoned(
        d["arms"][_OOB],
        p=min(1.0, 2.0 * max(d["arms"][_OOB]["central"]["p"], d["arms"][_OOB]["period"]["p"])),
    ),
}  # fmt: skip


#: Each era decision one field away from another, each well formed (:func:`mso.era_named_failures`
#: accepts it): another verdict, another freeze, the other decision on the same epochs.
_ERA_OTHERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "another_verdict": lambda era: {**era, "sha256": "b" * 64},
    "another_freeze": lambda era: {**era, "freeze_sha256": "e" * 64},
    "another_decision": lambda era: {
        **era,
        "adopted": not era["adopted"],
        "failing_epochs": [] if era["adopted"] else ["e00"],
    },
}


class TestThePhase5Guards:
    def test_the_unchanged_record_reads(self, world: World) -> None:
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        assert mso.phase5_record_failures(doc, config=config) == []
        reading = mso.read_phase5_record(doc, config=config)
        assert reading.zone.resolution.value == doc["primary"]["zone"]["resolution"]

    @pytest.mark.parametrize("name", sorted(_PHASE5_ONE_CHANGE))
    def test_one_change_is_refused(self, world: World, name: str) -> None:
        doc = json.loads(world.phase5.read_text())
        _PHASE5_ONE_CHANGE[name](doc)
        config = p5.Phase5Config.from_registered(world.registered)
        failures = mso.phase5_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase5_record(doc, config=config)

    @pytest.mark.parametrize("name", sorted(_PHASE5_ACCEPTED))
    def test_the_same_reading_with_its_numbers_numbers_is_read(
        self, world: World, name: str
    ) -> None:
        """The mirrors of the zone's MMD² and the interval spelled as bools: the readings they sit
        beside, written as the driver writes them, are read."""
        doc = json.loads(world.phase5.read_text())
        _PHASE5_ACCEPTED[name](doc)
        config = p5.Phase5Config.from_registered(world.registered)
        assert mso.phase5_record_failures(doc, config=config) == []
        mso.read_phase5_record(doc, config=config)

    @pytest.mark.parametrize(
        "name", ["the_primary_count_as_a_float", "an_arm_p_as_text", "a_period_event_as_text"]
    )
    def test_a_number_misspelled_is_refused_through_the_driver(
        self, world: World, name: str
    ) -> None:
        """Agent 11's Phase-5 sites, through ``scripts/study1_outcome.py``: exits 1 and writes no
        report. Mirror: the unchanged record's exit 0 (``TestThePhase3Guards``'s driver test)."""
        world.edit("phase5", _PHASE5_ONE_CHANGE[name])
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    def test_an_arm_refused_at_a_window_is_listed_refused(self, world: World) -> None:
        """§8 (amendment 2026-12-06, sixth entry): the run is listed refused, not 'not run', with
        the window it met, and has no row. Mirror: the unchanged record's arm has its row."""
        rows = mso.compose_outcome_report(world.inputs())["arms"]["rows"]
        assert any(r["arm"] == _OOB and r["test"] == "Phase 5 joint" for r in rows)
        world.edit("phase5", _refused_5)
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        assert arms["refused"]["phase5"] == {_OOB: _REFUSAL_5}
        assert _OOB not in arms["not_run"]["phase5"]
        assert not any(r["arm"] == _OOB and r["test"] == "Phase 5 joint" for r in arms["rows"])

    def test_the_eggs_and_d2_windows_left_out_are_reported_arm_by_arm(self, world: World) -> None:
        """§6.7: the number left out is reported, for every arm. Mirror: the unchanged record
        reports none."""
        phase5 = mso.compose_outcome_report(world.inputs())["phase5"]
        assert set(phase5["eggs_left_out"]) == {"primary", _OOB, "error_list"}
        assert phase5["eggs_left_out"]["primary"]["event_total"] == 0
        world.edit("phase5", _PHASE5_ACCEPTED["eggs_left_out"])
        world.edit("phase5", _PHASE5_ACCEPTED["a_window_with_no_d2"])
        phase5 = mso.compose_outcome_report(world.inputs())["phase5"]
        primary = phase5["eggs_left_out"]["primary"]
        assert primary["event_windows"][0] == 2 and primary["event_total"] == 2
        assert primary["period_tiles_with_any"] == 1 and primary["period_total"] == 3
        assert phase5["d2_pairs_left_out"]["primary"]["event_windows_without_d2"] == 1

    def test_the_windows_left_out_and_d2_not_run_are_reported_and_d2_s_entry_not_run(
        self, world: World
    ) -> None:
        """§6.7 (amendment 2026-12-06, eighth entry): the windows and tiles left out are reported
        by arm, and D² recorded not run is stated with its reason and lists §12.1's D² entry not
        run, 1/IPR's still reported. Oracle: the record's own counts and reason. Mirror: the
        unchanged record reports none left out and D² reported."""
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        assert set(phase5["windows_left_out"]) == {"primary", _OOB, "error_list"}
        assert phase5["windows_left_out"]["primary"] == {
            "event_windows": 0,
            "events": [],
            "baseline_windows": 0,
            "events_without_baseline": [],
            "period_tiles": 0,
            "period_positions": 0,
            "period_blocks": [],
        }
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["d2"]["state"] == EntryState.REPORTED.value
        world.edit("phase5", _PHASE5_ACCEPTED["a_window_left_out"])
        world.edit("phase5", _PHASE5_ACCEPTED["a_tile_left_out"])
        world.edit("phase5", _PHASE5_ACCEPTED["d2_not_run"])
        doc = json.loads(world.phase5.read_text())
        report = mso.compose_outcome_report(world.inputs())
        primary = report["phase5"]["windows_left_out"]["primary"]
        assert primary["events"] == [doc["events"][-1]] and primary["event_windows"] == 1
        assert primary["period_blocks"] == [doc["period_events"][-1]]
        assert (primary["period_tiles"], primary["period_positions"]) == (1, 1)
        assert report["phase5"]["second_moment_and_diagnostics"]["d2_not_run"] == _D2_NOT_RUN
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["d2"]["state"] == EntryState.NOT_RUN.value
        assert by_key["d2"]["why_not_run"] == mso.NOT_RUN_PHASE5_D2 + _D2_NOT_RUN
        assert by_key["inverse_ipr"]["state"] == EntryState.REPORTED.value

    def test_period_events_not_phase_3_s_are_refused(self, world: World) -> None:
        world.edit("phase5", lambda d: d.update(period_events=d["period_events"][:-1]))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"

    @pytest.mark.parametrize("change", sorted(_ERA_OTHERS))
    def test_an_era_decision_not_phase_3_s_is_refused(self, world: World, change: str) -> None:
        """§10 adopts the era match in Phase 3's and Phase 5's §4.5 matches alike (amendment
        2026-12-06, fourth entry), so the two records name one era-check verdict on one freeze and
        one decision (``era_check``, as ``admit_era_verdict`` records it). Mirror: one decision,
        named by two paths, composes. A record naming none is refused by its own reader
        (``TestTheEraDecision``)."""
        world.edit("phase5", lambda d: d.update(era_check={**world.era, "path": "/p5/era.json"}))
        mso.compose_outcome_report(world.inputs())
        world.edit("phase5", lambda d: d.update(era_check=_ERA_OTHERS[change](world.era)))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"

    def test_a_d2_block_of_another_form_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase5", lambda d: d["primary"]["central"].update(second_moment={}))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_another_span_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase5", lambda d: d["span"].update(first_day="2001-01-01"))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_d2_without_1_over_ipr_in_every_block_is_refused_not_read_as_not_run(
        self, world: World
    ) -> None:
        """Every central block carrying one of the two and not the other agrees across blocks, so
        only each block's own read sees it: it is refused, never read as not run."""
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        for where in [doc["primary"], *doc["arms"].values()]:
            where["central"].pop("diagnostics")
        assert len(mso.phase5_record_failures(doc, config=config)) == 1 + len(doc["arms"])
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase5_record(doc, config=config)

    def test_a_record_without_d2_and_1_over_ipr_anywhere_reads_them_as_not_run(
        self, world: World
    ) -> None:
        """The mirror of the refusals: a record whose driver writes neither block, in any central
        block (today's driver), is read, and the two are not run rather than refused."""
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        for where in [doc["primary"], *doc["arms"].values()]:
            for key in ("second_moment", "diagnostics"):
                where["central"].pop(key)
        assert mso.phase5_record_failures(doc, config=config) == []
        reading = mso.read_phase5_record(doc, config=config)
        assert reading.ledger_values is None
        assert reading.arms_exploratory == {}


def _d2_paragraph() -> str:
    """§6.7's D² paragraph in the real document, to the end of §6.7."""
    section = _prereg_section("### 6.7", "### 6.8")
    return section[section.index("Exploratory — nature of the coupling (D²)") :]


def _section_6_7_rule() -> str:
    """§6.7's nonlinear reading, cut from the real document: its one sentence."""
    found = re.search(r"A present D² beside a null off-diagonal mean[^.]*\.", _d2_paragraph())
    assert found is not None
    return found.group(0)


#: What the Phase-5 driver writes in each central block (``gcpsig.network.phase5_run``'s record):
#: the joint's p and statistic, its interval, the linear robustness p, the counts, D² and 1/IPR,
#: since the record's version 2 (2026-12-07) §6.7's per-summary tests, and since its version 3
#: (amendment 2026-12-07, second entry) ``not_run``, None in a block that ran.
_CENTRAL_KEYS: frozenset[str] = frozenset(
    {
        "not_run",
        "p",
        "statistic",
        "interval",
        "linear_p",
        "summary_tests",
        "n_events",
        "n_baselines",
        "null_draws",
        "baselines_off_event_set",
        "active_set_shortfall",
        "eggs_left_out",
        "windows_left_out",
        "second_moment",
        "diagnostics",
    }
)


def _nonlinear_central(d: dict[str, Any], arm: str) -> dict[str, Any]:
    """One arm's central block, in place."""
    block: dict[str, Any] = d["primary"] if arm == "primary" else d["arms"][arm]
    central: dict[str, Any] = block["central"]
    return central


def _nonlinear_ps(d: dict[str, Any], ps: Mapping[str, float], *, arm: str = "primary") -> None:
    """Set the three p's §6.7's nonlinear reading reads on one arm's central reading, in place: D²'s
    event-versus-baseline p (``ps["d2"]``), the off-diagonal mean's per-summary p
    (``ps["offdiagonal"]``) and the central joint's own (``ps["joint"]``); a key left out is left."""
    central = _nonlinear_central(d, arm)
    if "d2" in ps:
        central["second_moment"]["p"] = ps["d2"]
    if "offdiagonal" in ps:
        central["summary_tests"]["offdiagonal_mean"]["p"] = ps["offdiagonal"]
    if "joint" in ps:
        central["p"] = ps["joint"]
        # The joint p is one of the two the carrying p is read from (§6.7): the reading is
        # written again from them, as the driver writes it (:func:`_retied`, 2026-12-07).
        _retied(d["primary"] if arm == "primary" else d["arms"][arm], d["provenance"]["config"])


def _level_numbers(text: str) -> list[float]:
    """Every decimal in ``text`` (the level's statements in the real document)."""
    return [float(n) for n in re.findall(r"\b0\.\d+\b", text)]


#: The sentence each cell of the reading states, by its §6.7 clauses.
_COUPLING_SMALL = f"{mso.NONLINEAR_COUPLING} {mso.NONLINEAR_SMALL_MAGNITUDE}"

#: §6.7's reading on the primary arm's central reading, cell by cell (amendment 2026-12-07, fourth
#: entry): the three p's set, then the reading the rule gives, worked out by hand. ``below`` is the
#: largest double under the level, so each boundary has its mirror one step inside it. These are
#: read at the function (``test_each_cell_at_the_function``); a record carries only permutation p's
#: at K's B, on which the level itself is not (0.05 · 10,001 = 500.05), so through the driver each
#: p is its nearest lattice p on the same side of the level (:func:`_on_the_lattice`).
_BELOW = float(np.nextafter(0.05, 0.0))
_NONLINEAR_CELLS: dict[str, tuple[dict[str, float], str, dict[str, bool]]] = {
    # The positive control: both clauses, as the settling run's ω = 0.025 read (D² 0.981, the
    # off-diagonal mean 0.059, the joint 0.051; docs/phase6_diagnostics.md 2026-11-28).
    "coupling_at_small_magnitude": (
        {"d2": 0.01, "offdiagonal": 0.5, "joint": 0.5},
        _COUPLING_SMALL,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "coupling_the_joint_rejecting": (
        {"d2": 0.01, "offdiagonal": 0.5, "joint": 0.01},
        mso.NONLINEAR_COUPLING,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": False},
    ),
    "d2_not_present": (
        {"d2": 0.5, "offdiagonal": 0.5, "joint": 0.5},
        mso.NONLINEAR_CONDITION_NOT_HELD,
        {"d2_present": False, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "the_off_diagonal_mean_not_null": (
        {"d2": 0.01, "offdiagonal": 0.01, "joint": 0.5},
        mso.NONLINEAR_CONDITION_NOT_HELD,
        {"d2_present": True, "offdiagonal_mean_null": False, "joint_null": True},
    ),
    "neither_half": (
        {"d2": 0.5, "offdiagonal": 0.01, "joint": 0.01},
        mso.NONLINEAR_CONDITION_NOT_HELD,
        {"d2_present": False, "offdiagonal_mean_null": False, "joint_null": False},
    ),
    # The boundary on each half: present needs p < 0.05; null holds at 0.05.
    "d2_at_the_level_is_not_present": (
        {"d2": 0.05, "offdiagonal": 0.5, "joint": 0.5},
        mso.NONLINEAR_CONDITION_NOT_HELD,
        {"d2_present": False, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "d2_just_below_the_level_is_present": (
        {"d2": _BELOW, "offdiagonal": 0.5, "joint": 0.5},
        _COUPLING_SMALL,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "the_off_diagonal_mean_at_the_level_is_null": (
        {"d2": 0.01, "offdiagonal": 0.05, "joint": 0.5},
        _COUPLING_SMALL,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "the_off_diagonal_mean_just_below_is_not_null": (
        {"d2": 0.01, "offdiagonal": _BELOW, "joint": 0.5},
        mso.NONLINEAR_CONDITION_NOT_HELD,
        {"d2_present": True, "offdiagonal_mean_null": False, "joint_null": True},
    ),
    "the_joint_at_the_level_is_null": (
        {"d2": 0.01, "offdiagonal": 0.5, "joint": 0.05},
        _COUPLING_SMALL,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": True},
    ),
    "the_joint_just_below_is_not_null": (
        {"d2": 0.01, "offdiagonal": 0.5, "joint": _BELOW},
        mso.NONLINEAR_COUPLING,
        {"d2_present": True, "offdiagonal_mean_null": True, "joint_null": False},
    ),
}


def _on_the_lattice(p: float) -> float:
    """The permutation p at K's B nearest ``p`` on the same side of §6.7's level: 501/10,001 for
    the level itself (the smallest at or above it) and 500/10,001 for the double just under it (the
    largest below it), so each cell reads through the driver as it reads at the function."""
    n = round(p * (_REGISTERED_B + 1))
    if (n / (_REGISTERED_B + 1) < 0.05) != (p < 0.05):
        n += 1 if p >= 0.05 else -1
    return n / (_REGISTERED_B + 1)


def _lattice_ps(ps: Mapping[str, float]) -> dict[str, float]:
    """Each of a cell's p's on K's lattice (:func:`_on_the_lattice`)."""
    return {key: _on_the_lattice(p) for key, p in ps.items()}


def _nonlinear_stated(
    ps: dict[str, float], reading: str, halves: dict[str, bool]
) -> dict[str, Any]:
    """The reading as the report states it where it is read."""
    return {
        "read": True,
        "reading": reading,
        "halves": halves,
        "p_values": {"d2": ps["d2"], "offdiagonal_mean": ps["offdiagonal"], "joint": ps["joint"]},
        "level": 0.05,
        "rule": _section_6_7_rule(),
        "why_not_read": [],
        "decides": mso.NONLINEAR_DECIDES,
    }


class TestSection67sNonlinearReading:
    """§6.7's nonlinear reading beside D² (amendment 2026-11-28, fifth entry): "A present D² beside
    a null off-diagonal mean therefore indicates coupling in the squared increments with no linear
    correlation, whether or not the joint rejects, and a null joint beside it places that coupling
    at small magnitude." Read at §6.7's reading level, 0.05 (amendment 2026-12-07, fourth entry;
    Appendix A's "§6.7 nonlinear reading level"), on each arm's central reading: D² present at
    p < 0.05, the off-diagonal mean null at its own p ≥ 0.05, the joint null at the central
    reading's own joint p ≥ 0.05, not doubled. Exploratory, as D² is: it decides nothing. Not
    stated where D² is recorded not run, with the record's reason. Oracles: the real document's
    sentence, paragraph and Appendix A row; the real driver's record, its p's set cell by cell;
    and the reading worked out by hand for each cell."""

    def test_the_rule_stated_is_section_6_7_s_sentence_with_its_joint_qualifier(self) -> None:
        rule = _section_6_7_rule()
        assert mso.SECTION_6_7_NONLINEAR_RULE == rule
        assert rule.endswith("a null joint beside it places that coupling at small magnitude.")

    def test_the_level_is_the_one_section_6_7_and_appendix_a_fix(self) -> None:
        """The level is written once, in the constant, and is the real document's: §6.7's three
        statements of it (D² present below it; the off-diagonal mean and the joint null at or above
        it) and Appendix A's row. Until 2026-12-07 §6.7 fixed none and the reading was not read."""
        paragraph = _d2_paragraph()
        statements = [
            re.search(r"D² is present where its event-versus-baseline p is below ([0-9.]+)\.", paragraph),
            re.search(r"The off-diagonal mean is null where its own p,.*?is ([0-9.]+) or above", paragraph),
            re.search(r"The joint is null where the central reading's own joint p, not doubled, is ([0-9.]+) or above", paragraph),
        ]  # fmt: skip
        assert all(found is not None for found in statements), statements
        in_section = [float(found.group(1).rstrip(".")) for found in statements if found]
        row = next(
            line
            for line in _PREREG.splitlines()
            if line.startswith("| §6.7 nonlinear reading level |")
        )
        assert "p < 0.05" in row and row.count("p ≥ 0.05") == 1 and "not doubled" in row
        assert set(in_section) | set(_level_numbers(row)) == {mso.NONLINEAR_READING_LEVEL}
        assert mso.NONLINEAR_READING_LEVEL == 0.05

    def test_the_record_states_the_off_diagonal_mean_s_p_in_every_central_block(
        self, phase5_dry: dict[str, Any]
    ) -> None:
        """Tripwire on the real driver's record: every central block carries the joint's p, D²'s
        and §6.7's per-summary tests, the off-diagonal mean's among them, and the period reading
        none. Until 2026-12-07 it carried no per-summary p, and the reading could not be read; a
        record that stops carrying it fails here."""
        blocks = [phase5_dry["primary"]["central"]]
        blocks += [arm["central"] for arm in phase5_dry["arms"].values()]
        assert len(blocks) == 3
        for central in blocks:
            assert set(central) == _CENTRAL_KEYS
            assert set(central["summary_tests"]) == set(SUMMARY_NAMES)
            offdiagonal = central["summary_tests"]["offdiagonal_mean"]
            assert 0.0 < offdiagonal["p"] <= 1.0
        periods = [phase5_dry["primary"]["period"]]
        periods += [arm["period"] for arm in phase5_dry["arms"].values()]
        assert all("summary_tests" not in period for period in periods)

    def test_each_arm_reads_its_own_central_reading_s_p_s(self, world: World) -> None:
        """The record as the driver wrote it: each arm's reading is the rule applied to its own
        central block's three p's, read from the record here."""
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        doc = json.loads(world.phase5.read_text())
        readings = {"primary": phase5["nonlinear_reading"], **phase5["arms_nonlinear_reading"]}
        assert set(readings) == {"primary", *doc["arms"]} == {"primary", _OOB, "error_list"}
        for arm, reading in readings.items():
            central = _nonlinear_central(doc, arm)
            ps = {
                "d2": central["second_moment"]["p"],
                "offdiagonal": central["summary_tests"]["offdiagonal_mean"]["p"],
                "joint": central["p"],
            }
            halves = {
                "d2_present": ps["d2"] < 0.05,
                "offdiagonal_mean_null": ps["offdiagonal"] >= 0.05,
                "joint_null": ps["joint"] >= 0.05,
            }
            if halves["d2_present"] and halves["offdiagonal_mean_null"]:
                text = _COUPLING_SMALL if halves["joint_null"] else mso.NONLINEAR_COUPLING
            else:
                text = mso.NONLINEAR_CONDITION_NOT_HELD
            assert reading == _nonlinear_stated(ps, text, halves), arm
        assert "exploratory" in mso.NONLINEAR_DECIDES and "§7.4" in mso.NONLINEAR_DECIDES

    @pytest.mark.parametrize("cell", list(_NONLINEAR_CELLS))
    def test_each_cell_at_the_function(self, world: World, cell: str) -> None:
        """Each cell at its exact p's, the level itself and the double just under it among them,
        on the primary arm's central reading as the composer reads it from the world's record:
        the boundary the lattice cannot carry (0.05 is no permutation p at K's B), so the rule's
        own comparisons are read here, and through the driver on the lattice's neighbours."""
        config = p5.Phase5Config.from_registered(world.registered)
        read = mso.read_phase5_record(json.loads(world.phase5.read_text()), config=config)
        assert read.ledger_values is not None
        ps, text, halves = _NONLINEAR_CELLS[cell]
        values = dataclasses.replace(read.ledger_values, d2_p=ps["d2"])
        recorded = read.summary_tests["primary"]
        tests = dataclasses.replace(
            recorded,
            joint_p=ps["joint"],
            tests={
                **recorded.tests,
                "offdiagonal_mean": dataclasses.replace(
                    recorded.tests["offdiagonal_mean"], p=ps["offdiagonal"]
                ),
            },
        )
        assert mso.nonlinear_reading(values, tests) == _nonlinear_stated(ps, text, halves)

    @pytest.mark.parametrize("cell", list(_NONLINEAR_CELLS))
    def test_each_cell_of_the_reading_through_the_driver(self, world: World, cell: str) -> None:
        """Each cell on the primary arm's central reading, its p's on K's lattice, composed and
        written by ``scripts/study1_outcome.py``. The other arms keep the record's p's, so their
        readings are the unedited record's (``test_each_arm_reads_its_own_central_reading_s_p_s``).
        The boundary cells read the lattice's neighbours of the level, 500/10,001 and 501/10,001."""
        before = mso.compose_outcome_report(world.inputs())["phase5"]["arms_nonlinear_reading"]
        exact, text, halves = _NONLINEAR_CELLS[cell]
        ps = _lattice_ps(exact)
        world.edit("phase5", lambda d: _nonlinear_ps(d, ps))
        report = mso.compose_outcome_report(world.inputs())
        assert report["phase5"]["nonlinear_reading"] == _nonlinear_stated(ps, text, halves)
        assert report["phase5"]["arms_nonlinear_reading"] == before
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["schema_version"] == mso.OUTCOME_REPORT_SCHEMA_VERSION == 25
        assert written["phase5"]["nonlinear_reading"] == _nonlinear_stated(ps, text, halves)

    def test_an_arm_reads_its_own_p_s_not_the_primary_s(self, world: World) -> None:
        """The positive control's p's on §8's error-list arm alone: its reading is stated in full,
        and the primary's is the unedited record's."""
        before = mso.compose_outcome_report(world.inputs())["phase5"]["nonlinear_reading"]
        exact, text, halves = _NONLINEAR_CELLS["coupling_at_small_magnitude"]
        ps = _lattice_ps(exact)
        world.edit("phase5", lambda d: _nonlinear_ps(d, ps, arm="error_list"))
        phase5 = mso.compose_outcome_report(world.inputs())["phase5"]
        assert phase5["arms_nonlinear_reading"]["error_list"] == _nonlinear_stated(ps, text, halves)
        assert phase5["nonlinear_reading"] == before
        assert before["reading"] != text  # the mirror: the record's own p's do not read so

    def test_the_joint_read_is_the_central_reading_s_own_not_the_doubled(
        self, world: World
    ) -> None:
        """Phase 5's carrying reading is twice the smaller of the central and period p's; the
        qualifier reads the central joint's own. Set the central joint's p at 0.03 (on K's lattice,
        300/10,001) and the period's record as written: the carrying p is on the other side of 0.05
        (the premise), and the reading, the joint rejecting, states no small magnitude."""
        ps = _lattice_ps({"d2": 0.01, "offdiagonal": 0.5, "joint": 0.03})
        world.edit("phase5", lambda d: _nonlinear_ps(d, ps))
        report = mso.compose_outcome_report(world.inputs())
        assert report["phase5"]["p_value"] >= 0.05  # the carrying reading's p: the premise
        reading = report["phase5"]["nonlinear_reading"]
        assert reading["reading"] == mso.NONLINEAR_COUPLING
        assert reading["halves"]["joint_null"] is False
        assert reading["p_values"]["joint"] == ps["joint"] == 300 / (_REGISTERED_B + 1)

    @pytest.mark.parametrize(
        "cell", ["coupling_at_small_magnitude", "the_off_diagonal_mean_not_null"]
    )
    def test_it_decides_nothing(self, world: World, cell: str) -> None:
        """The reading stated in full, and its condition not holding: the readings differ (the
        mirror) and nothing else in the report does, the stated p's and the inputs' hashes aside.

        Each cell keeps the central joint's p at 0.5, above the period reading's, so the carrying p
        is the record's own: a joint p below it moves the carrying p with it (§6.7's tie,
        2026-12-07), which is a decision moving, not the reading. ``neither_half`` (joint 0.01) was
        the second cell until that tie was read.
        """
        reports = []
        for name in ("d2_not_present", cell):
            ps = _lattice_ps(_NONLINEAR_CELLS[name][0])

            def edit(d: dict[str, Any], ps: dict[str, float] = ps) -> None:
                _nonlinear_ps(d, ps)

            world.edit("phase5", edit)
            reports.append(mso.compose_outcome_report(world.inputs()))
        first, second = reports
        assert first["phase5"]["nonlinear_reading"] != second["phase5"]["nonlinear_reading"]
        for report in reports:
            for key in ("nonlinear_reading", "summary_tests", "second_moment_and_diagnostics"):
                report["phase5"].pop(key)
            report.pop("inputs")
            report.pop("ledger")
        assert first == second

    @pytest.mark.parametrize("where", ["primary", "error_list"])
    def test_d2_not_run_is_not_stated_with_the_record_s_reason(
        self, world: World, where: str
    ) -> None:
        """§6.7 (amendment 2026-12-06, eighth entry; amendment 2026-12-07, fourth entry): D²
        recorded not run has no D² to read as present, so the reading is not stated on that arm,
        with the record's reason, and is read on every other. The reading decides nothing: the
        outcome is the one composed with D² run. Through the driver too."""
        before = mso.compose_outcome_report(world.inputs())
        world.edit("phase5", lambda d: _d2_not_run(d, arm=None if where == "primary" else where))
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        readings = {"primary": phase5["nonlinear_reading"], **phase5["arms_nonlinear_reading"]}
        stated = {"primary": phase5["second_moment_and_diagnostics"]}
        stated.update(phase5["arms_second_moment_and_diagnostics"])
        for name, reading in readings.items():
            if name == where:
                assert stated[name]["d2_not_run"] == _D2_NOT_RUN
                assert (reading["read"], reading["reading"], reading["halves"]) == (
                    False,
                    None,
                    None,
                )
                assert reading["why_not_read"] == [mso.NONLINEAR_NOT_READ_D2 + _D2_NOT_RUN]
                assert reading["p_values"]["d2"] is None
            else:
                assert stated[name]["d2_not_run"] is None
                assert reading["read"] is True and reading["why_not_read"] == []
        assert report["outcome"] == before["outcome"]
        assert report["phase5"]["zone"] == before["phase5"]["zone"]
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["schema_version"] == 25
        assert written["phase5"]["nonlinear_reading"] == phase5["nonlinear_reading"]
        assert written["phase5"]["arms_nonlinear_reading"] == phase5["arms_nonlinear_reading"]

    @pytest.mark.parametrize("d2_run", [True, False], ids=["d2_run", "d2_not_run"])
    def test_without_the_per_summary_tests_it_is_not_stated(self, d2_run: bool) -> None:
        """The record of the driver's version 2 always states the per-summary tests, and the
        composer refuses one without them before this reads (``_PHASE5_ONE_CHANGE``'s
        ``an_arm_without_its_summary_tests``), so this cell is read at the function: no
        off-diagonal mean's p and no joint's, so not stated, saying so after D²'s reason where D²
        is not run too."""
        values = Phase5LedgerValues(
            d2_p=0.01 if d2_run else None,
            d2_statistic=0.1 if d2_run else None,
            d2_event_mean=0.2 if d2_run else None,
            d2_baseline_mean=0.1 if d2_run else None,
            event_inverse_participation=0.5,
            baseline_inverse_participation=0.5,
            d2_not_run=None if d2_run else "planted",
        )
        reading = mso.nonlinear_reading(values, None)
        assert (reading["read"], reading["reading"], reading["halves"]) == (False, None, None)
        assert reading["p_values"] == {
            "d2": 0.01 if d2_run else None,
            "offdiagonal_mean": None,
            "joint": None,
        }
        expected = [] if d2_run else [mso.NONLINEAR_NOT_READ_D2 + "planted"]
        assert reading["why_not_read"] == [*expected, mso.NONLINEAR_NOT_READ_NO_P]


def _realised_like(
    doc: dict[str, Any], dry: dict[str, Any], *, config: dict[str, Any]
) -> dict[str, Any]:
    """``dry`` realised as the world realised its own record, ``doc``: the same Phase-1 verdict,
    cleanings, manifest and era decision, read back from ``doc``; its configuration ``config``."""
    seen = {k: v for k, v in doc["phase1_verdict"].items() if k != "git_commit"}
    return recs.realised_phase5(
        dry,
        config=config,
        commit=doc["phase1_verdict"]["git_commit"],
        phase1_seen=seen,
        cleaning=doc["phase1_cleaning"],
        manifest=doc["provenance"]["import_manifest"],
        era_check=doc["era_check"],
    )


def _off_k_s_lattice(doc: dict[str, Any]) -> int:
    """The failures a record computed at B = 99 earns at K's B, counted by hand: every permutation
    p but 1 is off K's lattice (``j/100`` is ``m/10,001`` only at ``j = 100``, as 100 and 10,001 =
    73 · 137 share no factor), and the composer refuses each joint, linear and period p apart, and a
    block's per-summary tests and its D² once each (each is read whole)."""
    count = 0
    for arm in (doc["primary"], *doc["arms"].values()):
        central = arm["central"]
        count += sum(p != 1.0 for p in (central["p"], central["linear_p"], arm["period"]["p"]))
        tests = central["summary_tests"].values()
        count += any(t[key] != 1.0 for t in tests for key in ("p", "rbf_p"))
        count += central["second_moment"]["p"] not in (None, 1.0)
    return count


class TestPhase5PsOnThePermutationLattice:
    """Every permutation p of the Phase-5 record is ``(1 + k)/(B + 1)`` at K's registered B, read
    at that B and never at one the record states (2026-12-07): the joint's, its linear p, D²'s,
    each per-summary p and RBF p, and each period reading's. This is what refuses a record computed
    at another B: the world's own record is the real driver's at B = 10,000, the B its
    configuration states. Oracles: the lattice's arithmetic (0.37 is a p at B = 99 and
    0.37 · 10,001 = 3,700.37 is not whole; the point halfway between two of K's is on neither), the
    real driver's record at B = 99, and its failures counted by hand (:func:`_off_k_s_lattice`).
    Each change refused is ``_PHASE5_ONE_CHANGE``'s, one failure each; each mirror
    ``_PHASE5_ACCEPTED``'s."""

    @pytest.mark.parametrize("off", ["off_the_lattice", "at_b_99"])
    @pytest.mark.parametrize("site", list(_PERMUTATION_P_SITES))
    def test_a_p_off_k_s_lattice_is_refused_through_the_driver(
        self, world: World, site: str, off: str
    ) -> None:
        world.edit("phase5", _PHASE5_ONE_CHANGE[f"the_{site}_p_{off}"])
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    @pytest.mark.parametrize("site", list(_PERMUTATION_P_SITES))
    def test_the_mirror_another_p_on_k_s_lattice_is_read_through_the_driver(
        self, world: World, site: str
    ) -> None:
        world.edit("phase5", _PHASE5_ACCEPTED[f"the_{site}_p_elsewhere_on_the_lattice"])
        report = mso.compose_outcome_report(world.inputs())
        if site == "joint":
            assert report["phase5"]["summary_tests"]["primary"]["joint"]["p"] == _P_ON_THE_LATTICE
        assert script.main(world.argv()) == 0
        assert (world.out / mso.OUTCOME_REPORT_FILE).exists()

    def test_a_record_computed_at_b_99_is_refused_on_its_p_s_though_it_states_k_s_b(
        self, world: World, phase5_dry_b99: dict[str, Any]
    ) -> None:
        """The real driver's record at B = 99, realised as the world's is and stating K's
        configuration: refused on each p off K's lattice and on nothing else, through the
        composer and the driver. Premise: read at its own configuration, B = 99, it passes, so it
        is a well-formed record and every refusal is its B."""
        doc = json.loads(world.phase5.read_text())
        config = p5.Phase5Config.from_registered(world.registered)
        own = phase5_dry_b99["provenance"]["config"]
        assert own["B"] == 99 and doc["provenance"]["config"]["B"] == config.B == _REGISTERED_B
        stating_k = _realised_like(doc, phase5_dry_b99, config=doc["provenance"]["config"])
        stating_99 = _realised_like(doc, phase5_dry_b99, config=own)
        assert mso.phase5_record_failures(stating_99, config=p5.Phase5Config(**own)) == []
        refused = mso.phase5_record_failures(stating_k, config=config)
        assert len(refused) == _off_k_s_lattice(stating_k) > 0
        # Read at K's B whatever B the record states: stating its own, it is refused on the same
        # p's, and on its configuration besides.
        honest = mso.phase5_record_failures(stating_99, config=config)
        assert len(honest) == len(refused) + 1 and set(refused) < set(honest)

        def replaced(d: dict[str, Any]) -> None:
            d.clear()
            d.update(copy.deepcopy(stating_k))

        world.edit("phase5", replaced)
        with pytest.raises(mso.OutcomeInputError) as read:
            mso.compose_outcome_report(world.inputs())
        assert read.value.source == "phase5"
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    def test_the_world_s_record_is_the_driver_s_at_k_s_b(self, world: World) -> None:
        """The premise of the composer's other Phase-5 tests: every p the world's record carries
        is on K's lattice, so it is read (``TestThePhase5Guards.test_the_unchanged_record_reads``),
        and it is the real driver's at that B, which no p of a B = 99 run is but 1."""
        doc = json.loads(world.phase5.read_text())
        assert _off_k_s_lattice(doc) > 0  # some p is not 1, so the lattice is read
        assert mso.permutation_p_failures(doc, B=_REGISTERED_B) == []
        assert mso.permutation_p_failures(doc, B=99) != []


#: The changes to the carrying p that §6.7's tie refuses (``_PHASE5_ONE_CHANGE``'s), and their
#: mirrors (``_PHASE5_ACCEPTED``'s).
_CARRYING_REFUSED = (
    "a_carrying_p_not_doubled",
    "a_carrying_p_one_ulp_off",
    "an_arm_carrying_p_twice_the_larger",
)
_CARRYING_ACCEPTED = (
    "the_carrying_rule_s_p_moved_with_its_reading",
    "the_carrying_p_capped_at_one",
)


class TestTheCarryingPIsTiedToItsTwoReadings:
    """§6.7 (amendment 2026-11-25): each arm's carrying p is twice the smaller of its central joint
    p and its period p, at most 1, and the composer refuses a record whose carrying p is not
    (:func:`mso.carrying_reading_failures`, 2026-12-07). Oracle: §6.7's sentence, the arithmetic
    written out in each change, at an allowance of zero (every operation between the run's p's and
    the record's is exact). One reading read alone, its p not doubled (amendment 2026-12-07,
    second entry), is :class:`TestAPhase5ReadingNotRun`'s."""

    def test_the_world_s_record_doubles_the_smaller_below_the_cap(self, world: World) -> None:
        """The premise of the refusals: on the driver's own record every arm's carrying p is twice
        the smaller of its two p's, so the doubling is read, and under 1, so the cap is not; the
        cap is read by the mirror that reaches it."""
        doc = json.loads(world.phase5.read_text())
        config = p5.Phase5Config.from_registered(world.registered)
        assert mso.carrying_reading_failures(doc, config=config) == []
        arms = [doc["primary"], *doc["arms"].values()]
        assert len(arms) == 3
        for arm in arms:
            smaller = min(arm["central"]["p"], arm["period"]["p"])
            assert arm["reading"]["p"] == 2.0 * smaller < 1.0

    @pytest.mark.parametrize("name", _CARRYING_REFUSED)
    def test_a_carrying_p_off_its_two_p_s_is_refused_through_the_driver(
        self, world: World, name: str
    ) -> None:
        world.edit("phase5", _PHASE5_ONE_CHANGE[name])
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    @pytest.mark.parametrize("name", _CARRYING_ACCEPTED)
    def test_the_mirror_is_read_through_the_driver(self, world: World, name: str) -> None:
        world.edit("phase5", _PHASE5_ACCEPTED[name])
        doc = json.loads(world.phase5.read_text())
        report = mso.compose_outcome_report(world.inputs())
        assert report["phase5"]["p_value"] == doc["primary"]["reading"]["p"]
        if name == "the_carrying_p_capped_at_one":
            assert report["phase5"]["p_value"] == 1.0 < 2 * doc["primary"]["period"]["p"]
        assert script.main(world.argv()) == 0
        assert (world.out / mso.OUTCOME_REPORT_FILE).exists()


class TestSection67sPerSummaryTests:
    """§6.7: "Report p-values for each summary statistic individually and for the joint MMD on the
    triple" (2026-12-07). The Phase-5 record carries each arm's three per-summary tests in its
    central block (``gcpsig.network.phase5_run``'s version 2; that each p is ``primary_p_values``
    on the run's windows is ``tests/network/test_phase5_run.py``'s), and the report states them
    beside the joint, deciding nothing. Oracles: the real driver's record, read back from disk, and
    the outcome composed from it unchanged; the refusals are ``_PHASE5_ONE_CHANGE``'s, one failure
    each, and here through ``scripts/study1_outcome.py``."""

    def test_each_arm_s_tests_are_stated_beside_its_joint_through_the_driver(
        self, world: World
    ) -> None:
        doc = json.loads(world.phase5.read_text())
        assert doc["schema_version"] == p5.RECORD_SCHEMA_VERSION == 9
        stated = mso.compose_outcome_report(world.inputs())["phase5"]["summary_tests"]
        blocks = {"primary": doc["primary"], **doc["arms"]}
        assert set(stated) == set(blocks) == {"primary", _OOB, "error_list"}
        for arm, block in blocks.items():
            central = block["central"]
            assert stated[arm] == {
                "joint": {"p": central["p"], "statistic": central["statistic"]},
                "per_summary": central["summary_tests"],
                "decides": mso.SUMMARY_TESTS_DECIDE,
            }, arm
            assert set(stated[arm]["per_summary"]) == set(SUMMARY_NAMES)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["phase5"]["summary_tests"] == stated
        assert written["schema_version"] == mso.OUTCOME_REPORT_SCHEMA_VERSION == 25

    def test_they_decide_nothing(self, world: World) -> None:
        """Every per-summary p of every arm moved to an end of its range: the stated p's move (the
        mirror, so the comparison is not vacuous) and nothing else in the report does, the inputs'
        hashes aside (the record's bytes changed) and §6.7's nonlinear reading, which reads the
        off-diagonal mean's p (amendment 2026-12-07, fourth entry) and itself decides nothing
        (``TestSection67sNonlinearReading.test_it_decides_nothing``)."""
        before = mso.compose_outcome_report(world.inputs())

        def moved(d: dict[str, Any]) -> None:
            for arm in ("primary", _OOB, "error_list"):
                for k, name in enumerate(SUMMARY_NAMES):
                    end = 1 / (_REGISTERED_B + 1) if k % 2 == 0 else 1.0
                    _summary(d, arm, name).update(p=end, rbf_p=end)

        world.edit("phase5", moved)
        after = mso.compose_outcome_report(world.inputs())
        assert after["phase5"]["summary_tests"] != before["phase5"]["summary_tests"]
        for report in (before, after):
            for key in ("summary_tests", "nonlinear_reading", "arms_nonlinear_reading"):
                report["phase5"].pop(key)
            report.pop("inputs")
        assert after == before

    @pytest.mark.parametrize(
        "name",
        [
            "a_summary_p_below_the_floor_of_b",
            "an_rbf_p_above_one",
            "a_summary_statistic_beyond_its_means",
            "a_record_of_the_first_form",
        ],
    )
    def test_a_test_off_its_ties_is_refused_through_the_driver(
        self, world: World, name: str
    ) -> None:
        """Exit 1 and no report. Mirror: each tie's bound itself, which composes."""
        for bound in ("a_summary_p_at_the_floor_of_b", "a_summary_statistic_at_its_means_bound"):
            world.edit("phase5", _PHASE5_ACCEPTED[bound])
        mso.compose_outcome_report(world.inputs())
        world.edit("phase5", _PHASE5_ONE_CHANGE[name])
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()


def _set_commit(world: World, name: str, commit: str) -> None:
    """Move one input to ``commit``: Phases 3 and 5 by the hold that released them, Phase 4's
    verdict by its own commit and its hold's, which its reader holds equal (2026-12-06)."""
    if name in ("phase3", "phase5"):
        world.edit(name, lambda d: d["phase1_verdict"].update(git_commit=commit))
    elif name == "phase4":
        world.edit(
            name,
            lambda d: (d.update(git_commit=commit), d["phase1_verdict"].update(git_commit=commit)),
        )
    else:
        world.edit(name, lambda d: d.update(git_commit=commit))


class TestTheCommitAndTheTie:
    def test_the_inputs_name_one_commit_r(self, world: World) -> None:
        assert mso.commit_failures(world.inputs()) == []
        report = mso.compose_outcome_report(world.inputs())
        assert report["run_commit"] == report["registration_commit"] == world.repo.registration

    @pytest.mark.parametrize("name", ["phase1", "phase3", "phase4", "phase4_clone", "phase5"])
    def test_an_input_at_another_commit_is_refused(self, world: World, name: str) -> None:
        _set_commit(world, name, "d" * 40)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"

    def test_every_input_at_one_commit_that_is_not_r_is_refused(self, world: World) -> None:
        for name in ("phase1", "phase3", "phase4", "phase4_clone", "phase5"):
            _set_commit(world, name, "d" * 40)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures

    def test_k_is_allowed_where_it_exists(self, world: World) -> None:
        """The mirror of the above: one commit that is K, given K."""
        for name in ("phase1", "phase3", "phase4", "phase4_clone", "phase5"):
            _set_commit(world, name, "d" * 40)
        inputs = world.inputs()
        assert (
            mso.commit_failures(mso.MainSetInputs(**{**inputs.__dict__, "calibration": "d" * 40}))
            == []
        )

    @pytest.mark.parametrize("name", ["phase3", "phase4", "phase5"])
    def test_a_run_released_on_another_phase1_verdict_is_refused(
        self, world: World, name: str
    ) -> None:
        """Phase 4 joined on 2026-12-06, when its verdict began naming the Phase-1 verdict its fit
        was released on; through the composer and the driver too, so the sha's check is the one
        that refuses (``source`` "inputs", exit 1)."""
        world.edit(name, lambda d: d["phase1_verdict"].update(sha256="e" * 64))
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_the_phase4_sensitivity_arms_are_reported(self, world: World) -> None:
        """§6.6's three sensitivity arms are "reported, deciding nothing": the report's Phase-4
        block carries each arm's min-p as the verdict states it (review round 13, K3). Oracle: the
        verdict file, read here; the fixture's three arms are all present."""
        aggregate = json.loads(world.phase4.read_text())["result"]["aggregate"]
        report = mso.compose_outcome_report(world.inputs())
        stated = report["phase4"]["sensitivity_arm_p_values"]
        assert stated == {
            arm: aggregate[arm]["p_value"]
            for arm in ("all_events", "headline_minus_peace_day", "include_ignored")
        }
        assert all(type(p) is float for p in stated.values())

    def test_phase4_names_the_phase1_verdict_given(self, world: World) -> None:
        """Oracle: the Phase-1 verdict file given to the composer, hashed here, and the runs'
        commit R. The real Phase-4 driver wrote it (the ``world`` fixture runs it), from its fit's
        hold."""
        named = json.loads(world.phase4.read_text())["phase1_verdict"]
        assert named["sha256"] == hashlib.sha256(world.phase1.read_bytes()).hexdigest()
        assert named["git_commit"] == world.repo.registration

    @pytest.mark.parametrize(
        ("change", "source"),
        [
            pytest.param(lambda d: d.pop("phase1_verdict"), "inputs", id="none"),
            pytest.param(
                lambda d: d["phase1_verdict"].update(git_commit="d" * 40),
                "phase4",
                id="another_commit",
            ),
        ],
    )
    def test_a_phase4_verdict_not_released_at_its_commit_is_refused(
        self, world: World, change: Callable[[dict[str, Any]], Any], source: str
    ) -> None:
        """A Phase-4 verdict naming no Phase-1 verdict, as one written before 2026-12-06 does, is
        refused by the sha's check (``source`` "inputs"); one naming a Phase-1 verdict at another
        commit than its own, by its reader (``source`` "phase4"). Mirror:
        ``test_the_inputs_name_one_commit_r``."""
        world.edit("phase4", change)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == source
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    @pytest.mark.parametrize(
        "change", ["dirty", "moved", "missing", "driverless", "driver-unhashed", "driver-moved"]
    )
    @pytest.mark.parametrize("name", ["phase1", "phase3", "phase4", "phase4_clone", "phase5"])
    def test_a_manifest_not_tied_to_r_is_refused(
        self, world: World, name: str, change: str
    ) -> None:
        """Review round 4, K3 added the driver's three: a manifest naming no driver (a script
        outside the repository, or untracked in it), one naming a driver it does not hash, and one
        whose driver is at another blob than R's."""

        def edit(d: dict[str, Any]) -> None:
            manifest = (
                d["provenance"]["import_manifest"]
                if name in ("phase3", "phase5")
                else d["import_manifest"]
            )
            if change == "dirty":
                manifest["clean"] = False
            elif change == "moved":
                manifest["files"]["src/gcpsig/__init__.py"] = "f" * 40
            elif change == "missing":
                manifest["files"] = {}
            elif change == "driverless":
                manifest["driver"] = None
                del manifest["files"][recs.TIE_DRIVER]
            elif change == "driver-unhashed":
                del manifest["files"][recs.TIE_DRIVER]
            else:
                manifest["files"][recs.TIE_DRIVER] = "f" * 40

        world.edit(name, edit)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures

    def test_an_input_off_r_is_refused_through_the_driver(self, world: World) -> None:
        _set_commit(world, "phase4", "d" * 40)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_a_driverless_manifest_is_refused_through_the_driver(self, world: World) -> None:
        """Review round 4, K3, through the composer's entry point: Phase 4's verdict written by a
        script outside the repository (its manifest's driver None, as ``import_manifest`` records
        one) composes no report. Mirror: the default world's driver run composes one, exit 0
        (``test_the_gate_s_demotions_are_read_from_the_k_step_s_file``)."""

        def driverless(d: dict[str, Any]) -> None:
            d["import_manifest"]["driver"] = None
            del d["import_manifest"]["files"][recs.TIE_DRIVER]

        world.edit("phase4", driverless)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


# ------------------------------------------------------------------ the freeze commit F


_FREEZE = "configs/era_freeze.json"
_RUNS = ("phase1", "phase3", "phase4", "phase4_clone", "phase5")


@dataclass
class Chain:
    """A clone of the world's repository with K committed on R: the place F is read against K."""

    path: Path
    k: str

    def commit(self, changes: Mapping[str, str | None], message: str) -> str:
        """Commit ``changes`` (a path's new text, or ``None`` to remove it) on HEAD; its hash."""
        for rel, text in changes.items():
            if text is None:
                (self.path / rel).unlink()
            else:
                (self.path / rel).parent.mkdir(parents=True, exist_ok=True)
                (self.path / rel).write_text(text)
        _git(self.path, "add", "-A")
        _git(self.path, "commit", "-q", "--allow-empty", "-m", message)
        return _git(self.path, "rev-parse", "HEAD")


@pytest.fixture
def chain(world: World, tmp_path: Path) -> Chain:
    """R, then K (its two files, as the K step commits them), in a clone the world now reads.

    The world's records still name R; a test moves them (:func:`_at`)."""
    path = tmp_path / "chain"
    subprocess.run(
        ["git", "clone", "-q", str(world.repo.path), str(path)], check=True, capture_output=True
    )
    head = Chain(path, "")
    k = head.commit(
        {
            "configs/registered.yaml": "a K stand-in\n",
            "configs/calibration_lock_record.yaml": "a lock record stand-in\n",
        },
        "K",
    )
    world.repo = Repo(path, world.repo.registration, world.repo.blobs)
    return Chain(path, k)


def _at(world: World, commit: str, names: Sequence[str] = _RUNS) -> None:
    for name in names:
        _set_commit(world, name, commit)


def _inputs_at(world: World, chain: Chain, *, calibration: str | None = "K") -> mso.MainSetInputs:
    inputs = world.inputs()
    return dataclasses.replace(
        inputs, calibration=chain.k if calibration == "K" else calibration, repo=chain.path
    )


#: Each commit the runs might name, built on K, and whether the composer accepts it. Oracle: the
#: owner's decision (``docs/preregistration_design_notes.md`` 2026-12-06, seventh entry): "also
#: accepts F, where F's only difference from K is the freeze file (``configs/era_freeze.json``,
#: added or modified) ... Everything else stays strict", through the era chain's own rule.
F_CELLS: dict[str, tuple[dict[str, str | None], bool]] = {
    "the_freeze_added": ({_FREEZE: "{}\n"}, True),
    "the_freeze_and_code": ({_FREEZE: "{}\n", "src/gcpsig/__init__.py": "a = 2\n"}, False),
    "the_freeze_and_k_s_file": ({_FREEZE: "{}\n", "configs/registered.yaml": "another\n"}, False),
    "another_config_only": ({"configs/rotten_eggs_source.txt": "a list\n"}, False),
    "the_freeze_at_another_path": ({"configs/era_freeze_v2.json": "{}\n"}, False),
    "nothing": ({}, False),
}


class TestTheFreezeCommit:
    """The composer reads the runs at the freeze commit F as it reads them at K (the owner's
    decision of 2026-12-06, seventh entry), in a scratch repository: R, K on it, then each cell
    on K. Every input names the cell's commit; the mirrors are R and K themselves
    (``TestTheCommitAndTheTie``)."""

    @pytest.mark.parametrize("cell", sorted(F_CELLS))
    def test_only_the_freeze_may_differ_from_k(self, world: World, chain: Chain, cell: str) -> None:
        changes, accepted = F_CELLS[cell]
        f = chain.commit(changes, cell)
        _at(world, f)
        inputs = _inputs_at(world, chain)
        if accepted:
            assert mso.commit_failures(inputs) == []
            report = mso.compose_outcome_report(inputs)
            assert report["run_commit"] == f
            assert (report["registration_commit"], report["calibration_commit"]) == (
                world.repo.registration,
                chain.k,
            )
        else:
            assert len(mso.commit_failures(inputs)) == 1
            with pytest.raises(mso.OutcomeInputError) as refused:
                mso.compose_outcome_report(inputs)
            assert refused.value.source == "inputs"

    def test_the_freeze_modified_on_a_k_that_held_one_is_accepted(
        self, world: World, chain: Chain
    ) -> None:
        """The decision's "added or modified": K's tree with a freeze in it, F's another."""
        chain.commit({_FREEZE: "{}\n"}, "a freeze")
        held = Chain(chain.path, _git(chain.path, "rev-parse", "HEAD"))
        f = held.commit({_FREEZE: '{"cut": 2}\n'}, "F")
        _at(world, f)
        inputs = dataclasses.replace(world.inputs(), calibration=held.k, repo=chain.path)
        assert mso.commit_failures(inputs) == []
        removed = held.commit({_FREEZE: None}, "the freeze removed")
        _at(world, removed)
        inputs = dataclasses.replace(world.inputs(), calibration=held.k, repo=chain.path)
        assert len(mso.commit_failures(inputs)) == 1

    def test_a_freeze_commit_off_k_s_history_is_refused(self, world: World, chain: Chain) -> None:
        """F's own tree committed on R, beside K: its tree differs from K's by the freeze alone,
        so only the chain's ancestry refuses it. Mirror: F itself, accepted."""
        f = chain.commit({_FREEZE: "{}\n"}, "F")
        apart = _git(
            chain.path, "commit-tree", f"{f}^{{tree}}", "-p", world.repo.registration, "-m", "apart"
        )
        _at(world, f)
        assert mso.commit_failures(_inputs_at(world, chain)) == []
        _at(world, apart)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(_inputs_at(world, chain))
        assert refused.value.source == "inputs"

    def test_without_k_a_freeze_commit_is_refused(self, world: World, chain: Chain) -> None:
        f = chain.commit({_FREEZE: "{}\n"}, "F")
        _at(world, f)
        assert mso.commit_failures(_inputs_at(world, chain)) == []  # the mirror, with K
        assert len(mso.commit_failures(_inputs_at(world, chain, calibration=None))) == 1

    @pytest.mark.parametrize("spelling", ["prefix", "HEAD"])
    def test_f_not_named_by_its_full_hash_is_refused(
        self, world: World, chain: Chain, spelling: str
    ) -> None:
        """Git resolves both, and both name F: a record names a full hash, so neither is one.
        Mirror: F's full hash, ``the_freeze_added`` above."""
        f = chain.commit({_FREEZE: "{}\n"}, "F")
        _at(world, f[:12] if spelling == "prefix" else "HEAD")
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(_inputs_at(world, chain))
        assert refused.value.source == "inputs"

    @pytest.mark.parametrize("name", _RUNS)
    def test_one_input_at_k_beside_the_others_at_f_is_refused(
        self, world: World, chain: Chain, name: str
    ) -> None:
        """One commit across the inputs: K and F are each accepted, and not together."""
        f = chain.commit({_FREEZE: "{}\n"}, "F")
        _at(world, f)
        _set_commit(world, name, chain.k)
        failures = mso.commit_failures(_inputs_at(world, chain))
        assert len(failures) == 1 and "one commit" in failures[0]

    def test_the_driver_composes_at_f(
        self, world: World, chain: Chain, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``scripts/study1_outcome.py``: K read from the repository (the commit that first
        added ``registered.yaml``), the runs at F, the composer's own clone at F."""
        f = chain.commit({_FREEZE: "{}\n"}, "F")
        _at(world, f)
        monkeypatch.setattr(script, "start_state", lambda _driver: f)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert (written["run_commit"], written["composer_commit"]) == (f, f)
        assert written["calibration_commit"] == chain.k

    def test_the_driver_refuses_runs_at_a_commit_that_is_not_f(
        self, world: World, chain: Chain
    ) -> None:
        g = chain.commit({_FREEZE: "{}\n", "configs/rotten_eggs_source.txt": "a list\n"}, "G")
        _at(world, g)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_the_driver_refuses_its_own_commit_where_it_is_not_f(
        self, world: World, chain: Chain, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The composer's own clone is held to the same rule (exit 2), the runs at R; mirror:
        the composer at F, ``test_the_driver_composes_at_f``."""
        g = chain.commit({_FREEZE: "{}\n", "src/gcpsig/__init__.py": "a = 2\n"}, "G")
        monkeypatch.setattr(script, "start_state", lambda _driver: g)
        assert script.main(world.argv()) == 2
        assert not world.out.exists()
        f = Chain(chain.path, chain.k)
        _git(chain.path, "checkout", "-q", "-b", "f", chain.k)
        at_f = f.commit({_FREEZE: "{}\n"}, "F")
        monkeypatch.setattr(script, "start_state", lambda _driver: at_f)
        assert script.main(world.argv()) == 0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _named_cleaning(path: Path, arm: str = "primary") -> str:
    """The sha256 the Phase-1 verdict at ``path`` names ``arm``'s cleaning by, read by hand."""
    inputs = json.loads(path.read_text())["result"]["inputs"]
    return str(inputs[RELEASED_CLEANING_KEYS[arm]])


#: Another clean record's sha256: a valid name for a cleaning, not the one the verdict names.
_ANOTHER_CLEANING = hashlib.sha256(b"another cleaning's record").hexdigest()


class TestTheRunsReadTheCleaningsPhase1Names:
    """Every released run records the cleaning of each archive it read by its record's sha256
    (``phase1_cleaning``, 2026-12-06), and the composer holds each to the one the Phase-1 verdict
    given names for that arm, so the three phases read one cleaning a list, Phase 1's. Each record's
    reader requires the field on a real run.

    Oracles: the Phase-1 verdict file given to the composer, its two names read here by hand, and
    the clean records on disk, hashed here."""

    def test_the_runs_name_the_cleanings_the_verdict_names(self, world: World) -> None:
        """The mirror: as the drivers write them, every run names the verdict's primary cleaning,
        and the runs that read the error-list arm's archive its error-list cleaning; the inputs
        tie and the report composes."""
        primary = _named_cleaning(world.phase1)
        error_list = _named_cleaning(world.phase1, "error_list")
        assert primary == _sha256(world.phase4_setup.archive / CLEAN_RECORD)
        assert error_list == _sha256(_error_list_archive(world.tmp) / CLEAN_RECORD)
        for name in ("phase3", "phase4", "phase5"):
            named = json.loads(getattr(world, name).read_text())["phase1_cleaning"]
            assert named["primary"]["record_sha256"] == primary, name
        assert (
            json.loads(world.phase5.read_text())["phase1_cleaning"]["error_list"]["record_sha256"]
            == error_list
        )
        assert json.loads(world.phase3.read_text())["phase1_cleaning"]["error_list"] is None
        assert mso.commit_failures(world.inputs()) == []
        assert mso.compose_outcome_report(world.inputs())["schema_version"] == (
            mso.OUTCOME_REPORT_SCHEMA_VERSION
        )

    @pytest.mark.parametrize(
        ("name", "arm"),
        [
            ("phase3", "primary"),
            ("phase4", "primary"),
            ("phase5", "primary"),
            ("phase5", "error_list"),
        ],
    )
    def test_a_run_that_read_another_cleaning_is_refused(
        self, world: World, name: str, arm: str
    ) -> None:
        """One run names a cleaning the Phase-1 verdict does not, the others the verdict's: the
        three phases name different cleanings, and the inputs are refused (``source`` "inputs",
        exit 1, no report)."""
        world.edit(
            name, lambda d: d["phase1_cleaning"][arm].update(record_sha256=_ANOTHER_CLEANING)
        )
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    @pytest.mark.parametrize("arm", ["primary", "error_list"])
    def test_runs_that_read_a_cleaning_the_verdict_does_not_name_are_refused(
        self, world: World, arm: str
    ) -> None:
        """The Phase-1 verdict given names another cleaning than the one every run read (its
        sha256 re-pointed in the runs, so only the name differs)."""
        world.edit(
            "phase1",
            lambda d: d["result"]["inputs"].update(
                {RELEASED_CLEANING_KEYS[arm]: _ANOTHER_CLEANING}
            ),
        )
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == (3 if arm == "primary" else 1), failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"

    @pytest.mark.parametrize(
        ("name", "change", "source"),
        [
            pytest.param("phase3", lambda d: d.pop("phase1_cleaning"), "phase3", id="phase3-none"),
            pytest.param("phase5", lambda d: d.pop("phase1_cleaning"), "phase5", id="phase5-none"),
            # A name that is no sha256 is another cleaning than the verdict's too, and the check
            # across the inputs, which runs before each reader, refuses it first.
            pytest.param(
                "phase3",
                lambda d: d["phase1_cleaning"]["primary"].update(record_sha256="0" * 63),
                "inputs",
                id="phase3-unhashed",
            ),
            pytest.param(
                "phase5",
                lambda d: d["phase1_cleaning"]["error_list"].update(arm="primary"),
                "phase5",
                id="phase5-of-another-arm",
            ),
            pytest.param(
                "phase5",
                lambda d: d["phase1_cleaning"].update(error_list=None),
                "phase5",
                id="phase5-arm-run-unnamed",
            ),
            pytest.param(
                "phase3",
                lambda d: d["phase1_cleaning"].update(prose={"record_sha256": "a" * 64}),
                "phase3",
                id="phase3-an-arm-phase1-does-not-clean",
            ),
            pytest.param("phase4", lambda d: d.pop("phase1_cleaning"), "phase4", id="phase4-none"),
        ],
    )
    def test_a_record_naming_no_cleaning_it_read_is_refused_by_its_reader(
        self, world: World, name: str, change: Callable[[dict[str, Any]], Any], source: str
    ) -> None:
        """Each record's reader requires the field on a real run: one naming none, or one it
        cannot read, is refused by that input's own reader (``source`` its name), exit 1."""
        world.edit(name, change)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == source
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_a_phase3_run_given_the_error_list_archive_names_its_cleaning(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The arm run (or refused) names the cleaning it read, and the arm not run names none:
        the record as the run writes it with the archive given reads; the same arm recorded not
        run beside a named cleaning does not."""
        refusal = ArmLeftNoSubpathError(
            "error_list", "window", "2010-01-25T12:00:00+00:00", 3, "event 7's window"
        ).record()
        world.rewrite_phase3(
            monkeypatch, error_list_read=True, not_run_arms={}, refused_arms={"error_list": refusal}
        )
        assert mso.compose_outcome_report(world.inputs())["arms"]["refused"]["phase3"] == {
            "error_list": refusal
        }
        world.edit(
            "phase3",
            lambda d: d["arms"].update(not_run={"error_list": NOT_RUN_ERROR_LIST}, refused={}),
        )
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"


class TestAPhase3ArmRefused:
    """§8: "a window the removal leaves with no complete sub-path refuses the arm's run". A Phase-3
    arm refused so is the protocol's outcome on the archives, and the report lists it **refused**,
    with the window or tile, apart from an arm **not run** for want of an archive (2026-12-06, as
    Phase 4's refusals are listed). Oracle: the refusal as the driver serialises it
    (:meth:`~gcpsig.supervised.phase3.features.ArmLeftNoSubpathError.record`)."""

    REFUSAL = ArmLeftNoSubpathError(
        "out_of_bound_excluded", "tile", "2010-01-25T13:00:00+00:00", 3, "the tile"
    ).record()

    def test_a_refused_arm_is_listed_refused_not_not_run(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world.rewrite_phase3(
            monkeypatch, arms=[], refused_arms={"out_of_bound_excluded": self.REFUSAL}
        )
        assert script.main(world.argv()) == 0
        arms = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())["arms"]
        assert arms["refused"]["phase3"] == {"out_of_bound_excluded": self.REFUSAL}
        assert arms["not_run"]["phase3"] == {"error_list": NOT_RUN_ERROR_LIST}
        # No Phase-3 row for the arm (the fixture's are its Tests A, B and C); Phase 5's and Phase
        # 4's rows of the same arm are their own phases' and stay.
        assert not any(
            r["arm"] == "out_of_bound_excluded" and r["test"] in ("A", "B", "C")
            for r in arms["rows"]
        )
        assert any(r["arm"] == "out_of_bound_excluded" for r in arms["rows"])

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(
                {"refused_arms": {"out_of_bound_excluded": REFUSAL}}, id="refused-and-run"
            ),
            pytest.param(
                {
                    "arms": [],
                    "refused_arms": {"out_of_bound_excluded": REFUSAL},
                    "not_run_arms": dict.fromkeys(
                        ("error_list", "out_of_bound_excluded"), NOT_RUN_ERROR_LIST
                    ),
                },
                id="refused-and-not-run",
            ),
            pytest.param({"arms": []}, id="neither-run-nor-refused"),
            pytest.param(
                {"arms": [], "refused_arms": {"out_of_bound_excluded": {**REFUSAL, "unit": "day"}}},
                id="a-refusal-at-no-window-or-tile",
            ),
        ],
    )
    def test_an_arm_not_once_run_not_run_or_refused_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, body: dict[str, Any]
    ) -> None:
        world.rewrite_phase3(monkeypatch, **body)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


class TestThePhase1Hold:
    """§11 (amendment 2026-12-27, second entry): the hold ends on the release beside the Phase-1
    verdict, whether or not check 2 passes, and every report says what the release says."""

    @staticmethod
    def _check_2_fails(d: dict[str, Any]) -> None:
        """Check 2 failing as its figures give it: composites six bands apart (O-S4 = O-I2), the
        two events' Z moved by the same 0.3 between them."""
        d["result"]["reproduction"]["reproduced"] = False
        pipeline = d["result"]["reproduction"]["pipeline"]
        pipeline.update(
            passed=False,
            within_band=False,
            pipeline_composite=pipeline["published_composite"] + 0.3,
        )
        for row in pipeline["compared"]:
            row["pipeline_z"] = row["published_z"] + 0.3 / math.sqrt(2)

    @pytest.mark.parametrize("how", BROKEN_RELEASES)
    def test_a_release_that_does_not_hold_holds_the_report(self, world: World, how: str) -> None:
        """The hold's refusal exits 3; every other refusal 1 (§2.6: told apart by status). Check 2
        passes in the fixture's verdict, which alone released the report before the amendment."""
        break_release(world.phase1, how)
        with pytest.raises(Phase1HoldError):
            mso.compose_outcome_report(world.inputs())
        assert script.main(world.argv()) == 3
        assert not world.out.exists()

    def test_a_verdict_replaced_after_it_was_read_holds_the_report(self, world: World) -> None:
        """The composer reads the verdict once and the hold reads it again, by its path: replaced in
        between, by another that also releases, it is the hold's to refuse."""
        inputs = world.inputs()
        world.edit("phase1", lambda d: d.update(notes="replaced after it was read"))
        with pytest.raises(Phase1HoldError):
            mso.compose_outcome_report(inputs)

    def test_check_2_failing_gives_the_report_which_says_so(
        self, world: World, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Hand oracle for what is said: 1.3 against 1.0 over two events, the whole 0.3 in the one
        period both are counted in, tests 2 and 3 not met. The abstract's sentence is printed."""
        world.edit("phase1", self._check_2_fails)
        assert script.main(world.argv()) == 0
        said = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())[
            "phase1_failure_disclosed"
        ]
        check = said["check_2"]
        assert (check["events"], check["band"]) == (2, 0.05)
        assert (check["pipeline_composite"], check["published_composite"]) == (1.3, 1.0)
        assert check["period_parts"] == {"2000-2005": pytest.approx(0.3, abs=1e-12)}
        assert said["tests_met"] == {"1": True, "2": False, "3": False}
        assert (
            said["release_sha256"]
            == hashlib.sha256(release_beside(world.phase1).read_bytes()).hexdigest()
        )
        assert "1.300 against 1.000" in said["abstract"]
        assert said["abstract"] in capsys.readouterr().out

    @pytest.mark.parametrize("run", ["phase3", "phase4", "phase5"])
    @pytest.mark.parametrize("broken", ["another_release", "says_nothing"])
    def test_a_run_that_does_not_say_what_the_release_says_is_refused(
        self, world: World, run: str, broken: str
    ) -> None:
        def unsaid(d: dict[str, Any]) -> None:
            if broken == "another_release":
                d["phase1_verdict"]["failure_disclosed"]["release_sha256"] = "0" * 64
            else:
                del d["phase1_verdict"]["failure_disclosed"]

        world.edit(run, unsaid)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"
        assert len(refused.value.failures) == 1
        assert refused.value.failures[0].split()[0] == run
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_outcome_2_says_the_published_result_was_not_reproduced(self, world: World) -> None:
        """§7.4: "or, where check 2 still fails when the hold ends under §11's rules, not reproduced
        to its band, which the report says beside both composites". The outcome is Outcome 2 either
        way; with check 2 passing its basis is the registered assembly's. No other outcome's basis
        moves."""
        passing = mso.compose_outcome_report(world.inputs())["outcome"]
        world.edit("phase1", self._check_2_fails)
        failing = mso.compose_outcome_report(world.inputs())["outcome"]
        assert passing["outcome"] == failing["outcome"] == BaseOutcome.FULL_NULL.value
        before, after = passing["base"].pop("basis"), failing["base"].pop("basis")
        assert "reproduction achieved" in before and "reproduction achieved" not in after
        assert "not reproduced to its band" in after and "1.300 against 1.000" in after
        assert passing == failing

    @pytest.mark.parametrize("outcome", [BaseOutcome.FULL_NULL, BaseOutcome.FRAGILE_SIGNAL])
    def test_only_outcome_2_s_basis_moves(self, outcome: BaseOutcome) -> None:
        base = BaseOutcomeResult(
            outcome=outcome, undetermined=None, battery_overlay_applies=False, basis="as registered"
        )
        reported = ReportedOutcome(base=base, standing=LockInStanding.CONFIRMATORY)
        check = {"pipeline_composite": 1.3, "published_composite": 1.0, "band": 0.05}
        same = mso.outcome_2_as_disclosed(reported, {"check_2": check}, reproduced=False)
        assert (same.base.basis == "as registered") is (outcome is not BaseOutcome.FULL_NULL)
        assert mso.outcome_2_as_disclosed(reported, {"check_2": check}, reproduced=True) == reported

    def test_a_reproduced_verdict_writes_the_report(self, world: World) -> None:
        """The mirror: the unchanged inputs give the report, written once and read back."""
        assert script.main(world.argv()) == 0
        path = world.out / mso.OUTCOME_REPORT_FILE
        written = json.loads(path.read_text())
        assert written["composer_commit"] == world.repo.registration
        assert (
            written["inputs"]["phase1"]["sha256"]
            == hashlib.sha256(world.phase1.read_bytes()).hexdigest()
        )
        assert script.main(world.argv()) == 2  # written once
        assert json.loads(path.read_text()) == written


class TestTheLock:
    def test_demotions_for_another_r_are_refused(self, world: World) -> None:
        doc = json.loads(world.demotions.read_text())
        doc["registration_commit"] = "c" * 40
        world.demotions.write_text(json.dumps(doc))
        assert script.main(world.argv()) == 1

    def test_demotions_for_another_lock_record_are_refused(self, world: World) -> None:
        world.lock_record.write_text(world.lock_record.read_text() + "# moved\n")
        assert script.main(world.argv()) == 1

    def test_registered_values_tied_to_another_r_are_refused(self, world: World) -> None:
        other = mso.MainSetInputs(**{**world.inputs().__dict__, "registration": "c" * 40})
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(other)
        assert refused.value.source == "lock_in"

    def test_a_draft_pre_registration_is_refused(self, world: World, chain: Chain) -> None:
        chain.commit({"docs/pre_registration.md": _header(None)}, "a draft header")
        assert script.main(world.argv()) == 2
        assert not world.out.exists()

    @pytest.mark.parametrize("committed", [False, True], ids=["in_the_working_tree", "committed"])
    def test_r_is_the_headers_as_committed(
        self, world: World, chain: Chain, monkeypatch: pytest.MonkeyPatch, committed: bool
    ) -> None:
        """Review round 11, wave 2: the composer read R from the working tree's file, the pattern
        F-I3 closed in the Phase-1 lock state (``348ea7ed``). Through ``main``, R stopped where it
        is first used (the composer's commit check, stubbed to record it): a header naming R
        edited into the working tree of a draft is refused (2, the check unreached); committed, it
        is R. With R committed, an uncommitted header naming another commit (K) changes nothing.
        Mirrors ``tests/acquisition/test_phase1_run_driver.py``'s test of the same name."""
        r = world.repo.registration
        seen: list[str] = []

        def commit_check(_commit: object, *, registration: str, **_kw: object) -> list[str]:
            seen.append(registration)
            return ["reached"]

        monkeypatch.setattr(script, "run_commit_failures", commit_check)
        header = chain.path / "docs" / "pre_registration.md"
        chain.commit({"docs/pre_registration.md": _header(None)}, "a draft header")
        header.write_text(_header(r))
        if committed:
            chain.commit({}, "record R again")
        assert script.main(world.argv()) == 2
        assert seen == ([r] if committed else [])
        if committed:
            header.write_text(_header(chain.k))
            assert script.main(world.argv()) == 2
            assert seen == [r, r]
        assert not world.out.exists()

    def test_a_composer_at_neither_r_nor_k_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(script, "start_state", lambda _driver: "d" * 40)
        assert script.main(world.argv()) == 2
        assert not world.out.exists()

    def test_a_composer_whose_tree_is_not_clean_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        monkeypatch.setattr(script, "start_state", dirty)
        assert script.main(world.argv()) == 2


class TestThePhase4Inputs:
    def test_a_rule_p_that_is_not_a_probability_is_refused(self, world: World) -> None:
        """Outcome 13's reading reads the two rules' own p: a verdict without one is refused."""
        world.edit(
            "phase4", lambda d: d["result"]["aggregate"]["headline"]["full"].update(p_value=2.0)
        )
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4"

    def test_the_real_verdict_given_as_the_clone_s_is_refused(self, world: World) -> None:
        """The clone's input is read by the clone's reader: the real scan's verdict, at the same
        commit, is not the clone's."""
        world.phase4_clone.write_bytes(world.phase4.read_bytes())
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_clone"


class TestTheReadingsRefuseWhatTheyCannotState:
    def test_a_period_reading_that_rejects_cleanly_beside_outcome_13_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-11-28 (third entry): within Outcome 13 the period reading alone "reads
        marginal, indeterminate or null at §7.1's zones, never a clean rejection". A record whose
        period reading does is inconsistent, and is not read as one of the three. Mirror: the
        marginal cell of ``TestOutcome13sReading``."""
        world.rewrite_phase3(
            monkeypatch, period_p=0.001, period_statistic=1.0, period_interval=(0.5, 1.5)
        )
        _enriched(world)
        with pytest.raises(ValueError):
            mso.compose_outcome_report(world.inputs())

    def test_an_unrun_ledger_entry_with_no_known_reason_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reasons = {k: v for k, v in mso._NOT_RUN_REASONS.items() if k != "day_of_week"}
        monkeypatch.setattr(mso, "_NOT_RUN_REASONS", reasons)
        with pytest.raises(ValueError):
            mso.compose_outcome_report(world.inputs())


# ------------------------------------------------------------------------- §8's Phase-4 arms


def _phase4_arms(world: World, *names: str) -> dict[str, Path]:
    """Run §8's Phase-4 arms (both, or ``names``) through their driver on the world's Phase-4 run,
    after its verdict is final, and give them to the composer. Each verdict carries the manifest
    every input carries. Returns each arm's verdict path."""
    s = world.phase4_setup
    manifest = recs.tie_manifest(world.repo.blobs)
    el = _error_list_archive(world.tmp)  # written by the world, named in its Phase-1 verdict
    paths: dict[str, Path] = {}
    for arm in names or SECTION_8_ARMS:
        out = world.tmp / f"p4arm_{arm}"
        p4arms.run_arm(s, arm, out, s.archive if arm == p4arms.OOB else el)
        path = out / ARM_VERDICT_FILE
        doc = json.loads(path.read_text())
        doc["import_manifest"] = manifest
        path.write_text(json.dumps(doc))
        paths[arm] = path
    world.phase4_arms = (*world.phase4_arms, *paths.values())
    return paths


def _arm_edit(path: Path, change: Callable[[dict[str, Any]], Any]) -> None:
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc))


def _phase4_arm_refusal(world: World, arm: str) -> Path:
    """Refuse one of §8's Phase-4 arms at its fit (§8's rule, at a holdout window) through its
    driver on the world's Phase-4 run, after its verdict is final, and give the record to the
    composer. It carries the manifest every input carries. Returns its path."""
    s = world.phase4_setup
    el = _error_list_archive(world.tmp)  # written by the world, named in its Phase-1 verdict
    out = world.tmp / f"p4arm_refused_{arm}"
    p4arms.refuse_arm_at_fit(s, arm, out, s.archive if arm == p4arms.OOB else el)
    path = out / ARM_REFUSAL_FILE
    _arm_edit(path, lambda d: d.update(import_manifest=recs.tie_manifest(world.repo.blobs)))
    world.phase4_arm_refusals = (*world.phase4_arm_refusals, path)
    return path


class TestThePhase4Arms:
    """§8 (amendment 2026-11-12, decision 3): the out-of-bound and error-list arms each re-run
    "Phase 4's §6.6 enrichment test, with Outcome 5's Box–Pierce Q from the same scan, reported
    against its band", and "Each arm's results enter the arms table with the rest". "No other arm
    changes a §7.1 zone, a §7.2 verdict or a §7.4 outcome" (amendment 2026-11-10, sixth entry).

    Oracles: the arms' and the Phase-4 verdict's files, read here by hand, for every number a row
    carries; and §6.6's decision level, p < 0.01, and Outcome 5's band, 18.42, typed here from the
    text for each row's reading."""

    def test_both_arms_enter_the_counted_table_beside_the_headline(self, world: World) -> None:
        paths = _phase4_arms(world)
        p4 = json.loads(world.phase4.read_text())["result"]
        report = mso.compose_outcome_report(world.inputs())
        arms = report["arms"]
        assert arms["count"] == 5 + 23 + 24 + 2 + 4 == len(arms["rows"])
        assert arms["not_run"]["phase4"] == {}
        rows = [r for r in arms["rows"] if r["test"].startswith("Phase 4")]
        assert [(r["arm"], r["test"]) for r in rows] == [
            ("out_of_bound_excluded", "Phase 4 §6.6"),
            ("out_of_bound_excluded", "Phase 4 Outcome 5 Q"),
            ("error_list", "Phase 4 §6.6"),
            ("error_list", "Phase 4 Outcome 5 Q"),
        ]
        headline_p = p4["aggregate"]["headline"]["p_value"]
        headline_q = p4["structure_q"]

        def reading(arm_rejects: bool, headline_rejects: bool) -> str:
            if arm_rejects and not headline_rejects:
                return "rejects where the headline does not"
            if headline_rejects and not arm_rejects:
                return "does not reject where the headline does"
            return "agrees with the headline"

        for arm, path in paths.items():
            doc = json.loads(path.read_text())["result"]
            e = doc["enrichment"]
            enrichment, q = (r for r in rows if r["arm"] == arm)
            full_p, central_p = e["full"]["p_value"], e["central"]["p_value"]
            assert (enrichment["p_value"], enrichment["headline_p"]) == (e["p_value"], headline_p)
            assert enrichment["statistic"] == min(full_p, central_p)
            assert (enrichment["n_events"], enrichment["n_baselines"], enrichment["band"]) == (
                None,
                None,
                None,
            )
            carrier = (
                "full"
                if full_p < central_p
                else "central"
                if central_p < full_p
                else "both: the two rules' p are equal"
            )
            assert enrichment["carrier"] == carrier
            assert enrichment["reading"].startswith(reading(e["p_value"] < 0.01, headline_p < 0.01))
            assert (q["statistic"], q["p_value"], q["headline_p"]) == (
                doc["structure_q"],
                None,
                None,
            )
            assert (q["band"], q["headline_statistic"]) == (18.42, headline_q)
            assert q["reading"].startswith(reading(doc["structure_q"] > 18.42, headline_q > 18.42))
            assert arms["phase4_rules"][arm] == {
                "full": {k: e["full"][k] for k in ("statistic", "p_value", "n_events")},
                "central": {k: e["central"][k] for k in ("statistic", "p_value", "n_events")},
                "structure_empty_days": doc["structure_empty_days"],
                "counts": {
                    k: doc["config_echo"][k]
                    for k in ("holdout_size", "n_scored", "n_skipped", "n_partial")
                },
            }
            assert report["inputs"][f"phase4_arm:{arm}"] == {
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }

    def test_the_arms_decide_nothing(self, world: World) -> None:
        """Oracle: the composition without them. Only the arms table and the inputs move."""
        before = mso.compose_outcome_report(world.inputs())
        _phase4_arms(world)
        after = mso.compose_outcome_report(world.inputs())
        assert set(before) == set(after)
        for key in set(before) - {"arms", "inputs"}:
            assert after[key] == before[key], key
        rows_before = before["arms"]["rows"]
        assert after["arms"]["rows"][: len(rows_before)] == rows_before

    def test_an_arm_not_given_is_listed_not_run(self, world: World) -> None:
        _phase4_arms(world, "out_of_bound_excluded")
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        assert {r["arm"] for r in arms["rows"] if r["test"].startswith("Phase 4")} == {
            "out_of_bound_excluded"
        }
        assert arms["not_run"]["phase4"] == {"error_list": mso.NOT_RUN_PHASE4_ARM}
        assert set(arms["phase4_rules"]) == {"out_of_bound_excluded"}
        assert arms["count"] == 5 + 23 + 24 + 2 + 2

    def test_the_report_is_of_the_form_the_arms_gave_it(self, world: World) -> None:
        """The arms changed the arms table's form (rows without a p, a band, the Phase-4 rules, a
        refused block), and the report's version moved to 2 with it (the owner's decision,
        ``docs/preregistration_design_notes.md`` 2026-12-06), then to 3 the same day, when §7.7's
        attribution added ``battery_attribution`` (the composer build's brief: bump the version
        where the report's shape changes), then to 4, when K's battery-test demotions added
        ``battery_test_demotions`` (the same brief), then to 5, when an attributed outcome's
        standing (fork B) added ``battery_attribution.attributed_standing`` and removed
        ``outcome_standing_not_read``, then to 6, when the arms Phase 3 refused were listed apart
        from those not run (``arms.refused.phase3``), then to 7, when the phases the gate demoted at
        K added ``phase_demotions`` (K's demotions file, form 3), then to 8, when each ledger entry
        gained ``reasons`` (a primary test the battery's run left out, the owner's decision of
        2026-12-06), then to 9, when §6.9.5's ledger entry took the weekday/weekend contrast once and
        each scheme's strata, and the ledger listed the battery's archive run unread where the
        outcome engages the battery (the owner's decisions of 2026-12-06, fifth entry, items 1 and
        2), then to 10, when §6.6's day-of-year diagnostic was reported beside §6.6
        (``day_of_year``; the owner's decision of 2026-12-06, fourth entry, item 1), then to 11,
        when Phase 5's refused arms were listed (``arms.refused.phase5``) and each arm's eggs and
        D² windows left out reported (amendment 2026-12-06, sixth entry). Later moves are listed at
        the constant; the last, to 25, came with ``phase1_failure_disclosed`` (amendment 2026-12-27,
        second entry). Oracle: the
        decision's number, read from the file the driver writes, beside the keys that changed. A
        pin by design: moving the version is a decision of its own, and this names the one that
        set it."""
        _phase4_arms(world, "out_of_bound_excluded")
        _phase4_arm_refusal(world, "error_list")
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["schema_version"] == mso.OUTCOME_REPORT_SCHEMA_VERSION == 25
        assert written["day_of_year"]["status"] == "not_run"
        assert "battery_attribution" in written and "battery_test_demotions" in written
        assert written["phase_demotions"] == {}
        assert all("reasons" in e for e in written["ledger"]["entries"])
        assert {"refused", "phase4_rows", "phase4_rules"} <= set(written["arms"])
        assert set(written["arms"]["refused"]) == {"phase3", "phase4", "phase5"}
        assert "primary" in written["phase5"]["eggs_left_out"]
        assert "event_windows_without_d2" in written["phase5"]["d2_pairs_left_out"]["primary"]
        assert isinstance(written["arms"]["not_run"]["phase4"], dict)

    def test_the_driver_reads_the_arms(self, world: World) -> None:
        _phase4_arms(world)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["arms"]["not_run"]["phase4"] == {}
        assert sum(r["test"].startswith("Phase 4") for r in written["arms"]["rows"]) == 4

    def test_an_arm_beside_another_phase4_verdict_is_refused(self, world: World) -> None:
        """The arm names the Phase-4 verdict it was composed beside by sha256: a verdict changed
        since is not that one. Mirror: the unchanged verdict reads (the tests above)."""
        _phase4_arms(world, "error_list")
        world.edit("phase4", lambda d: d.update(notes="composed again"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"
        assert script.main(world.argv()) == 1

    def test_arm_counts_that_are_not_the_phase4_verdicts_are_refused(self, world: World) -> None:
        """§6.6's scored window is read on the primary's cells: an arm whose unscored counts are
        not the Phase-4 verdict's, its own accounting intact (one window moved between the two
        kinds), is refused."""
        [path] = _phase4_arms(world, "out_of_bound_excluded").values()

        def moved(d: dict[str, Any]) -> None:
            echo = d["result"]["config_echo"]
            echo["n_skipped"] += 1
            echo["n_partial"] -= 1

        _arm_edit(path, moved)
        assert arm_verdict_failures(json.loads(path.read_text())) == []
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"

    def test_a_second_verdict_of_one_arm_is_refused(self, world: World) -> None:
        [path] = _phase4_arms(world, "out_of_bound_excluded").values()
        world.phase4_arms = (path, path)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"

    def test_every_audit_of_an_arms_verdict_refuses_it(self, world: World) -> None:
        """Each edit of ``tests/controls/test_phase4_arms.AUDIT_EDITS`` through the composer: the
        arm's own reader refuses it, or, for its commit, the one-commit check does."""
        [path] = _phase4_arms(world, "error_list").values()
        original = path.read_bytes()
        assert mso.compose_outcome_report(world.inputs())["arms"]["not_run"]["phase4"] == {
            "out_of_bound_excluded": mso.NOT_RUN_PHASE4_ARM
        }
        for param in p4arms.AUDIT_EDITS:
            [change] = param.values
            path.write_bytes(original)
            _arm_edit(path, change)
            with pytest.raises(mso.OutcomeInputError) as refused:
                mso.compose_outcome_report(world.inputs())
            # A commit that is not a commit is the one-commit check's; every other, the reader's.
            want = "inputs" if param.id == "commit" else "phase4_arms"
            assert refused.value.source == want, param.id
        path.write_bytes(original)
        mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize("change", ["commit", "manifest"])
    def test_an_arm_off_the_one_commit_or_not_tied_to_r_is_refused(
        self, world: World, change: str
    ) -> None:
        [path] = _phase4_arms(world, "out_of_bound_excluded").values()

        def edit(d: dict[str, Any]) -> None:
            if change == "commit":
                d["git_commit"] = "d" * 40
                d["result"]["primary"]["git_commit"] = "d" * 40
            else:
                d["import_manifest"]["files"] = {}

        _arm_edit(path, edit)
        assert len(mso.commit_failures(world.inputs())) == 1
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"


class TestARefusedPhase4Arm:
    """§8: "a window the removal leaves with no complete sub-path refuses the arm's run". A refused
    arm's record is read by its own reader, tied as an arm's verdict is, and reported as the arm
    refused, with the window and the rule, apart from an arm not run; it decides nothing.

    Oracles: the record's file, read here by hand, for every value the report carries of it; the
    Phase-4 verdict's file for the tie."""

    def test_a_refused_arm_is_reported_refused_not_not_run(self, world: World) -> None:
        _phase4_arms(world, "out_of_bound_excluded")
        path = _phase4_arm_refusal(world, "error_list")
        report = mso.compose_outcome_report(world.inputs())
        arms = report["arms"]
        result = json.loads(path.read_text())["result"]
        assert arms["refused"]["phase4"] == {
            "error_list": {
                "reason": result["reason"],
                "step": "fit",
                "block": None,
                "window_start": result["window_start"],
                "n_complete": result["n_complete"],
                "n_subpaths": 300,
                "rule": ARM_REFUSAL_RULE,
            }
        }
        assert arms["not_run"]["phase4"] == {}
        assert {r["arm"] for r in arms["rows"] if r["test"].startswith("Phase 4")} == {
            "out_of_bound_excluded"
        }
        assert set(arms["phase4_rules"]) == {"out_of_bound_excluded"}
        assert arms["count"] == 5 + 23 + 24 + 2 + 2
        assert report["inputs"]["phase4_arm_refusal:error_list"] == {
            "path": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    def test_an_arm_with_neither_is_still_not_run(self, world: World) -> None:
        _phase4_arm_refusal(world, "out_of_bound_excluded")
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        assert arms["not_run"]["phase4"] == {"error_list": mso.NOT_RUN_PHASE4_ARM}
        assert set(arms["refused"]["phase4"]) == {"out_of_bound_excluded"}

    def test_a_refusal_decides_nothing(self, world: World) -> None:
        """Oracle: the composition without it. Only the arms table and the inputs move, and in the
        table only the refusal and what is not run."""
        before = mso.compose_outcome_report(world.inputs())
        _phase4_arm_refusal(world, "out_of_bound_excluded")
        after = mso.compose_outcome_report(world.inputs())
        assert set(before) == set(after)
        for key in set(before) - {"arms", "inputs"}:
            assert after[key] == before[key], key
        for key in set(before["arms"]) - {"refused", "not_run"}:
            assert after["arms"][key] == before["arms"][key], key

    def test_the_driver_reads_the_refusal(self, world: World) -> None:
        _phase4_arm_refusal(world, "error_list")
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert set(written["arms"]["refused"]["phase4"]) == {"error_list"}
        assert written["arms"]["not_run"]["phase4"] == {
            "out_of_bound_excluded": mso.NOT_RUN_PHASE4_ARM
        }

    def test_a_refusal_beside_another_phase4_verdict_is_refused(self, world: World) -> None:
        """The record names the Phase-4 verdict it was refused beside by sha256. Mirror: the
        unchanged verdict reads (the tests above)."""
        _phase4_arm_refusal(world, "error_list")
        world.edit("phase4", lambda d: d.update(notes="composed again"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"
        assert script.main(world.argv()) == 1

    def test_an_arm_given_a_verdict_and_a_refusal_is_refused(self, world: World) -> None:
        _phase4_arms(world, "out_of_bound_excluded")
        _phase4_arm_refusal(world, "out_of_bound_excluded")
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"

    def test_a_second_refusal_of_one_arm_is_refused(self, world: World) -> None:
        path = _phase4_arm_refusal(world, "error_list")
        world.phase4_arm_refusals = (path, path)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_arms"

    def test_every_audit_of_a_refusal_refuses_it(self, world: World) -> None:
        """Each edit of ``tests/controls/test_phase4_arms.REFUSAL_AUDIT_EDITS`` through the
        composer: the record's own reader refuses it, or, for its commit, the one-commit check
        does."""
        path = _phase4_arm_refusal(world, "out_of_bound_excluded")
        original = path.read_bytes()
        assert arm_refusal_failures(json.loads(original)) == []
        mso.compose_outcome_report(world.inputs())
        for param in p4arms.REFUSAL_AUDIT_EDITS:
            [change] = param.values
            path.write_bytes(original)
            _arm_edit(path, change)
            with pytest.raises(mso.OutcomeInputError) as refused:
                mso.compose_outcome_report(world.inputs())
            want = "inputs" if param.id == "commit" else "phase4_arms"
            assert refused.value.source == want, param.id
        path.write_bytes(original)
        mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize("change", ["commit", "manifest"])
    def test_a_refusal_off_the_one_commit_or_not_tied_to_r_is_refused(
        self, world: World, change: str
    ) -> None:
        path = _phase4_arm_refusal(world, "error_list")

        def edit(d: dict[str, Any]) -> None:
            if change == "commit":
                d["git_commit"] = "d" * 40
                d["result"]["primary"]["git_commit"] = "d" * 40
            else:
                d["import_manifest"]["files"] = {}

        _arm_edit(path, edit)
        assert len(mso.commit_failures(world.inputs())) == 1
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"


def _p4_reading(*, p: float, q: float) -> Phase4Reading:
    return Phase4Reading(
        enrichment=p < 0.01,
        event_independent_anomalies=p >= 0.01 and q > 18.42,
        p_value=p,
        structure_q=q,
        seasonal_amplitude=0.0,
        structure_empty_days=0,
        n_skipped=1,
        n_partial=1,
        git_commit="a" * 40,
        full_p_value=p,
        central_p_value=p,
        sensitivity_arm_p_values={
            "all_events": p,
            "headline_minus_peace_day": None,
            "include_ignored": p,
        },
    )


def _arm_reading(arm: str, *, p: float, q: float, full: float, central: float) -> Phase4ArmReading:
    return Phase4ArmReading(
        arm=arm,
        p_value=p,
        full_p_value=full,
        central_p_value=central,
        full_statistic=1.0,
        central_statistic=2.0,
        full_n_events=3,
        central_n_events=4,
        structure_q=q,
        structure_q_band=18.42,
        structure_empty_days=0,
        holdout_size=10,
        n_scored=100,
        n_skipped=1,
        n_partial=1,
        primary_verdict_sha256="b" * 64,
        primary_git_commit="a" * 40,
        git_commit="a" * 40,
    )


class TestThePhase4RowsReadings:
    """How a Phase-4 arm's two rows are read, on readings typed here. Oracles: §6.6's decision,
    p < 0.01 (§6.6, "significant at p < 0.01"), which §8 reads the arm by "as the headline reads it"
    (amendment 2026-11-26, second entry); Outcome 5's band, Q above 18.42 (§7.4); and §8's three
    readings (amendment 2026-11-10, sixth entry)."""

    def test_an_arm_p_between_001_and_005_agrees_with_a_headline_that_does_not_reject(
        self,
    ) -> None:
        """At §8's 0.05 the arm would read as rejecting; at §6.6's 0.01 it does not."""
        [row, _] = mso.phase4_arm_rows(
            _p4_reading(p=0.5, q=1.0),
            {"error_list": _arm_reading("error_list", p=0.03, q=1.0, full=0.02, central=0.04)},
        )
        assert row.reading.startswith("agrees with the headline")
        assert (row.statistic, row.carrier) == (0.02, "full")

    def test_an_arm_below_001_rejects_where_the_headline_does_not(self) -> None:
        [row, _] = mso.phase4_arm_rows(
            _p4_reading(p=0.5, q=1.0),
            {"error_list": _arm_reading("error_list", p=0.005, q=1.0, full=0.01, central=0.004)},
        )
        assert row.reading.startswith("rejects where the headline does not")
        assert (row.statistic, row.carrier) == (0.004, "central")

    def test_a_headline_below_001_and_an_arm_not_is_reported_beside_it(self) -> None:
        [row, _] = mso.phase4_arm_rows(
            _p4_reading(p=0.009, q=1.0),
            {"error_list": _arm_reading("error_list", p=0.01, q=1.0, full=0.02, central=0.02)},
        )
        assert row.reading.startswith("does not reject where the headline does")
        assert row.carrier == "both: the two rules' p are equal"

    @pytest.mark.parametrize(
        ("arm_q", "headline_q", "reads"),
        [
            (18.43, 10.0, "rejects where the headline does not"),
            (18.42, 10.0, "agrees with the headline"),
            (10.0, 18.43, "does not reject where the headline does"),
            (30.0, 25.0, "agrees with the headline"),
        ],
    )
    def test_q_is_read_against_its_band(self, arm_q: float, headline_q: float, reads: str) -> None:
        """Above the band, strictly: 18.42 itself is inside it."""
        [_, row] = mso.phase4_arm_rows(
            _p4_reading(p=0.5, q=headline_q),
            {
                "out_of_bound_excluded": _arm_reading(
                    "out_of_bound_excluded", p=0.5, q=arm_q, full=0.5, central=0.5
                )
            },
        )
        assert row.reading.startswith(reads)
        assert (row.statistic, row.p_value, row.headline_p) == (arm_q, None, None)
        assert (row.band, row.headline_statistic) == (18.42, headline_q)

    def test_the_rows_follow_section_8s_order_whatever_the_mappings(self) -> None:
        arms = {
            name: _arm_reading(name, p=0.5, q=1.0, full=0.5, central=0.5)
            for name in ("error_list", "out_of_bound_excluded")
        }
        rows = mso.phase4_arm_rows(_p4_reading(p=0.5, q=1.0), arms)
        assert [r.arm for r in rows] == ["out_of_bound_excluded"] * 2 + ["error_list"] * 2


class TestTheDriverWritesOnce:
    def test_an_existing_report_is_refused_before_anything_is_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert script.main(world.argv()) == 0

        def nothing(_driver: Path) -> str:
            raise AssertionError("the composer read its state after the report was found")

        monkeypatch.setattr(script, "start_state", nothing)
        assert script.main(world.argv()) == 2

    def test_code_that_moved_while_composing_writes_no_report(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(script, "unmoved", moved)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


# ------------------------------------------------------------------ §7.8's supplementaries


@pytest.fixture(scope="module")
def supplementaries(
    phase5_dry: dict[str, Any], tmp_path_factory: pytest.TempPathFactory
) -> SupplementariesRun:
    """A1, A2 and C1, each by its own function, on synthetic windows for Phase 5's events.

    At K's c and K's null-draw count (the world's registered values differ from these only in R
    and Phase 5's floor), so a record written from them is K's run.
    """
    registered = load_registered(_written(_document(), tmp_path_factory.mktemp("k")))
    return recs.supplementaries_run(
        phase5_dry["events"],
        period_event_ids=phase5_dry["period_events"],
        c_phi=Phase3Config.from_registered(registered).c_phi,
        null_draws=p5.Phase5Config.from_registered(registered).null_draws,
    )


def _supplementaries(
    world: World,
    run: SupplementariesRun,
    monkeypatch: pytest.MonkeyPatch,
    *,
    phase5_given: bool = True,
) -> dict[str, Any]:
    """Write ``run`` as the real driver's record, tied to the world's runs; return it.

    A1's period half is kept where the world's Phase-5 record's period reading carries and is
    otherwise recorded not run with the driver's reason; ``phase5_given=False`` writes the record
    of a run given no Phase-5 record.
    """
    path = world.tmp / "supp" / "supplementaries_record.json"
    recs.write_supplementaries_record(
        run,
        path,
        config=Phase3Config.from_registered(world.registered),
        phase5_config=p5.Phase5Config.from_registered(world.registered),
        phase3=world.phase3,
        phase5=world.phase5 if phase5_given else None,
        commit=world.repo.registration,
        phase1_seen=_phase1_seen(world),
        cleaning={"primary": _phase1_cleaning(world, error_list=False)["primary"]},
        manifest=recs.tie_manifest(world.repo.blobs),
        monkeypatch=monkeypatch,
        era_check=world.era,
    )
    world.supplementaries = path
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def _json(value: Any) -> Any:
    return json.loads(json.dumps(value))


def _phase5_central(world: World) -> None:
    """Phase 5's central reading carrying, in a record the composer reads as the driver's: the
    period reading's p moved to 1, the lattice's top, so the central p is the smaller, and the
    reading written again from the two (:func:`_retied`): twice the central p, carried by the
    central reading with its statistic, its interval and the registered central floor, its zone
    §7.4's reading of it (agent 38's gap, closed 2026-12-07: until then this set the carrier and
    floor alone, which the composer did not tie)."""

    def change(d: dict[str, Any]) -> None:
        d["primary"]["period"]["p"] = 1.0
        _retied(d["primary"], d["provenance"]["config"])
        assert d["primary"]["reading"]["carrier"] == "central"

    world.edit("phase5", change)


def _a1_statistics(entry: dict[str, Any]) -> list[str]:
    return [s["name"] for s in entry["statistics"]]


#: A1's period half's statistic names in the ledger, written out.
_PERIOD_NAMES = [
    f"lag-augmented {name}, period tiles: {what}"
    for name in ("offdiagonal_mean", "spectral_radius", "participation_ratio")
    for what in ("event mean", "shadow mean", "event less shadow")
]


class TestTheSupplementaries:
    """§7.8's five, read from their record into §12.1's ledger (amendment 2026-11-28, sixth entry).

    Oracles: each analysis's own result, computed here (:func:`recs.supplementaries_run`), and the
    ledger's own assembly of those results (:func:`gcpsig.supervised.ledger.assemble_ledger`); the
    composer must add nothing to either. The record's audits are refused one change at a time
    against the unchanged record's report.
    """

    def test_with_no_record_all_five_are_listed_not_run_with_the_reason(self, world: World) -> None:
        report = mso.compose_outcome_report(world.inputs())
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in mso.SUPPLEMENTARY_KEYS:
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == mso.NOT_RUN_SUPPLEMENTARIES
        assert report["supplementaries"]["given"] is False
        assert "supplementaries" not in report["inputs"]

    def test_a_record_enters_a1_a2_and_c1_with_their_own_numbers(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        doc = _supplementaries(world, supplementaries, monkeypatch)
        given: list[dict[str, Any]] = []
        real = assemble_ledger

        def recording(**kw: Any) -> Any:
            given.append(kw)
            return real(**kw)

        monkeypatch.setattr(mso, "assemble_ledger", recording)
        report = mso.compose_outcome_report(world.inputs())
        run = supplementaries
        assert json.loads(world.phase5.read_text())["primary"]["reading"]["carrier"] == "period"
        # The ledger is given the results computed here, equal field for field: the record's JSON
        # carries each float exactly, and the composer adds nothing.
        assert given[0]["lagged_correlation"] == run.lagged.result
        assert run.lagged.period.result is not None
        assert given[0]["lagged_correlation_period"] == run.lagged.period.result
        assert given[0]["sub_window_scan"] == run.scan
        assert given[0]["per_event_distribution"] == run.per_event
        assert given[0]["per_category_level1"] is given[0]["origin_type_stratification"] is None
        block = report["supplementaries"]
        assert block["given"] is True
        assert run.lagged.result is not None
        assert block["lagged_correlation"] == _json(asdict(run.lagged.result))
        assert block["lagged_correlation_period"] == {
            "phase5_carrier": "period",
            "result": _json(asdict(run.lagged.period.result)),
            "not_run": None,
        }
        assert block["sub_window_scan"] == _json(asdict(run.scan))
        p3 = json.loads(world.phase3.read_text())
        assert block["per_event_distribution"] == {
            **_json(asdict(run.per_event)),
            "phase3_statistic": p3["test_a_decision"]["statistic"],
        }
        assert block["carrying_rule"] == {
            "rule": p3["test_a_decision"]["carrier"],
            "half": p3["period_rule"]["carrying_half"],
        }
        assert (
            report["inputs"]["supplementaries"]["sha256"]
            == hashlib.sha256(
                world.supplementaries.read_bytes()  # type: ignore[union-attr]
            ).hexdigest()
        )
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in ("lagged_correlation", "sub_window_scan", "per_event_distribution"):
            assert by_key[key]["state"] == EntryState.REPORTED.value
            assert by_key[key]["p_value"] is None and by_key[key]["statistics"]
        # A1's one entry holds both halves: the central half's nine, then the period half's nine.
        assert _a1_statistics(by_key["lagged_correlation"])[9:] == _PERIOD_NAMES
        for key in ("per_category_level1", "origin_type_stratification"):
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == doc["not_run"][key] == sr.NOT_RUN[key]

    def test_a1_s_central_half_not_run_is_stated_and_its_period_half_still_reported(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The world's Phase-5 period reading carries, so the period half ran: A1's entry is
        reported with the period half's statistics alone, and the central half's reason is the
        record's, stated in the report's not-run list."""
        _supplementaries(world, supplementaries, monkeypatch)
        why = "Not run: the lag-augmented construction refused a window on the archive: planted"

        def not_run(d: dict[str, Any]) -> None:
            del d["lagged_correlation"]
            d["not_run"]["lagged_correlation"] = why

        world.edit("supplementaries", not_run)
        report = mso.compose_outcome_report(world.inputs())
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["lagged_correlation"]["state"] == EntryState.REPORTED.value
        assert _a1_statistics(by_key["lagged_correlation"]) == _PERIOD_NAMES
        assert by_key["sub_window_scan"]["state"] == EntryState.REPORTED.value
        assert "lagged_correlation" not in report["supplementaries"]
        assert report["supplementaries"]["not_run"]["lagged_correlation"] == why

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(synthetic_stand_in=True), id="a-dry-run"),
            pytest.param(
                lambda d: d["phase1_verdict"].update(sha256="e" * 64), id="another-phase1-verdict"
            ),
            pytest.param(
                lambda d: d["phase1_verdict"].update(git_commit="f" * 40), id="another-commit"
            ),
            pytest.param(
                lambda d: d["provenance"]["import_manifest"].update(clean=False),
                id="an-unclean-tree",
            ),
            pytest.param(
                lambda d: d["provenance"].update(exploratory_reason="a test"), id="exploratory"
            ),
            pytest.param(lambda d: d["config"].update(c_phi=1.0), id="another-phase3-config"),
            pytest.param(lambda d: d["phase5_config"].update(B=99), id="another-phase5-config"),
            pytest.param(lambda d: d["span"].update(first_day="2001-01-01"), id="another-span"),
            pytest.param(lambda d: d["registry"].update(sha256="1" * 64), id="another-registry"),
            pytest.param(lambda d: d.update(schema_version=1), id="another-form"),
            pytest.param(
                lambda d: d["not_run"].update(sub_window_scan="Not run: x"), id="run-and-not-run"
            ),
            pytest.param(
                lambda d: d["not_run"].pop("origin_type_stratification"), id="neither-run-nor-not"
            ),
            pytest.param(lambda d: d["not_run"].update(per_category_level1=" "), id="no-reason"),
            pytest.param(
                lambda d: d["phase3_record"].update(sha256="2" * 64), id="another-phase3-record"
            ),
            pytest.param(
                lambda d: d["phase3_record"].update(carrier="period"), id="another-carrier"
            ),
            pytest.param(
                lambda d: d["phase3_record"].update(carrying_half="flip"), id="another-half"
            ),
            pytest.param(
                lambda d: d["per_event_distribution"]["result"].update(
                    reading="period rule, keep half"
                ),
                id="c1-on-another-reading",
            ),
            pytest.param(
                lambda d: d["per_event_distribution"]["result"]["contributions"].__setitem__(
                    0, "x"
                ),
                id="c1-a-contribution-not-a-number",
            ),
            pytest.param(
                lambda d: d["lagged_correlation"]["event_ids"].reverse(), id="a1-other-events"
            ),
            pytest.param(
                lambda d: d["lagged_correlation"].update(
                    n_baselines=d["lagged_correlation"]["n_baselines"] + 1
                ),
                id="a1-baselines-miscounted",
            ),
            pytest.param(
                lambda d: d["lagged_correlation"]["result"].update(null_draws=30),
                id="a1-another-draw-count",
            ),
            pytest.param(
                lambda d: d["sub_window_scan"]["event_ids"].pop(), id="a2-events-not-its-scan-s"
            ),
            pytest.param(
                lambda d: d["phase5_record"].update(sha256="3" * 64), id="a1p-another-phase5-record"
            ),
            pytest.param(
                lambda d: d["phase5_record"].update(carrier="central"), id="a1p-another-carrier"
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"]["event_ids"].reverse(),
                id="a1p-other-blocks",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"].update(null_draws=30),
                id="a1p-another-draw-count",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"].update(not_run="Not run: x"),
                id="a1p-run-and-not-run",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"].update(result=None),
                id="a1p-neither-run-nor-not",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"].update(result=None, not_run=" "),
                id="a1p-no-reason",
            ),
            pytest.param(lambda d: d.update(phase5_record=None), id="a1p-ran-reading-no-phase5"),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"]["n_tiles"].pop(),
                id="a1p-tiles-miscounted",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"]["summaries"][0].update(
                    shadow_mean="x"
                ),
                id="a1p-a-mean-not-a-number",
            ),
            pytest.param(lambda d: d.pop("lagged_correlation_period"), id="a1p-absent"),
            # The amendment of 2026-12-06 (eighth entry): A1's counts left out, malformed.
            pytest.param(
                lambda d: d["lagged_correlation"]["result"]["event_windows_left_out"].append(0),
                id="a1-a-window-left-out-uncounted",
            ),
            pytest.param(
                lambda d: d["lagged_correlation"]["result"]["event_eggs_left_out"].pop(),
                id="a1-eggs-left-out-one-window-short",
            ),
            pytest.param(
                lambda d: d["lagged_correlation"]["result"]["baseline_windows_left_out"].append(
                    10_000
                ),
                id="a1-a-baseline-left-out-not-its-own",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"].update(
                    blocks_left_out=[123_456], tiles_left_out=1, positions_left_out=1
                ),
                id="a1p-a-block-left-out-not-phase5-s",
            ),
            pytest.param(
                lambda d: d["lagged_correlation_period"]["result"].update(
                    tiles_with_eggs_left_out=1
                ),
                id="a1p-a-tile-with-no-egg-left-out",
            ),
        ],
    )
    def test_a_record_the_report_cannot_vouch_for_is_refused(
        self,
        change: Callable[[dict[str, Any]], Any],
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Each change is one audit's (mirror: the unchanged record's report, above)."""
        _supplementaries(world, supplementaries, monkeypatch)
        world.edit("supplementaries", change)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source in {"supplementaries", "inputs"}

    def test_a1_s_windows_and_blocks_left_out_are_read_and_reported(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The mirrors of the refusals above: A1's first event left out with one of its baselines,
        one of its eggs left out of another window, and the period half's first block left out,
        each as the driver writes it, are read, and the report states them. Oracle: the record's
        own counts."""
        _supplementaries(world, supplementaries, monkeypatch)

        def left_out(d: dict[str, Any]) -> None:
            r = d["lagged_correlation"]["result"]
            r.update(event_windows_left_out=[0], n_event_windows=r["n_event_windows"] - 1)
            r["event_eggs_left_out"] = [1, *r["event_eggs_left_out"][2:]]
            period = d["lagged_correlation_period"]["result"]
            period.update(
                blocks_left_out=period["event_ids"][:1],
                event_ids=period["event_ids"][1:],
                n_tiles=period["n_tiles"][1:],
                n_blocks=period["n_blocks"] - 1,
                tiles_left_out=1,
                positions_left_out=1,
            )

        world.edit("supplementaries", left_out)
        report = mso.compose_outcome_report(world.inputs())
        a1 = report["supplementaries"]["lagged_correlation"]
        assert a1["event_windows_left_out"] == [0] and a1["event_eggs_left_out"][0] == 1
        period = report["supplementaries"]["lagged_correlation_period"]["result"]
        assert period["blocks_left_out"] and period["positions_left_out"] == 1

    def test_a1_s_period_half_is_not_run_where_the_central_reading_carried(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the driver's reason (:data:`sr.NOT_RUN_A1_PERIOD_CENTRAL_CARRIED`), reported
        beside the central half; the ledger's A1 entry holds the central half's statistics only."""
        _phase5_central(world)
        doc = _supplementaries(world, supplementaries, monkeypatch)
        assert doc["phase5_record"]["carrier"] == "central"
        given: list[dict[str, Any]] = []
        real = assemble_ledger

        def recording(**kw: Any) -> Any:
            given.append(kw)
            return real(**kw)

        monkeypatch.setattr(mso, "assemble_ledger", recording)
        report = mso.compose_outcome_report(world.inputs())
        assert given[0]["lagged_correlation_period"] is None
        assert given[0]["lagged_correlation"] == supplementaries.lagged.result
        assert report["supplementaries"]["lagged_correlation_period"] == {
            "phase5_carrier": "central",
            "result": None,
            "not_run": sr.NOT_RUN_A1_PERIOD_CENTRAL_CARRIED,
        }
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["lagged_correlation"]["state"] == EntryState.REPORTED.value
        names = _a1_statistics(by_key["lagged_correlation"])
        assert len(names) == 9 and not set(names) & set(_PERIOD_NAMES)

    def test_a1_s_period_half_run_where_the_central_reading_carried_is_refused(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A record that read the central carrier from the Phase-5 record given, by its sha256,
        and ran the period half anyway. Mirror: the same record with the half not run, above, and
        the record whose period half ran on a period carrier, which passes."""
        _supplementaries(world, supplementaries, monkeypatch)
        mso.compose_outcome_report(world.inputs())
        _phase5_central(world)  # re-points the record at the edited Phase-5 record by sha256
        world.edit("supplementaries", lambda d: d["phase5_record"].update(carrier="central"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "supplementaries"

    def test_a_run_that_read_no_phase5_record_is_refused(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A run given no Phase-5 record records the period half not run
        (:data:`sr.NOT_RUN_A1_PERIOD_NO_PHASE5`), though the Phase-5 record the outcome reads
        carries its period reading here, so the half was skipped where it should have run. The
        composer refuses the run, whatever reason it states (the review of 2026-12-05). The job
        requires the record, so only the driver run by hand reaches this."""
        doc = _supplementaries(world, supplementaries, monkeypatch, phase5_given=False)
        assert doc["phase5_record"] is None
        assert doc["lagged_correlation_period"]["not_run"] == sr.NOT_RUN_A1_PERIOD_NO_PHASE5
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "supplementaries"

    def test_a_run_that_read_no_phase5_record_is_refused_where_the_central_reading_carried(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The refusal does not depend on which reading carried: a run that did not read the
        Phase-5 record the outcome reads is not tied to it (the review of 2026-12-05)."""
        _phase5_central(world)
        doc = _supplementaries(world, supplementaries, monkeypatch, phase5_given=False)
        assert doc["phase5_record"] is None
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "supplementaries"

    def test_with_neither_half_run_a1_is_listed_not_run_with_the_central_half_s_reason(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _phase5_central(world)
        _supplementaries(world, supplementaries, monkeypatch)
        why = "Not run: the lag-augmented construction refused a window on the archive: planted"

        def not_run(d: dict[str, Any]) -> None:
            del d["lagged_correlation"]
            d["not_run"]["lagged_correlation"] = why

        world.edit("supplementaries", not_run)
        report = mso.compose_outcome_report(world.inputs())
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["lagged_correlation"]["state"] == EntryState.NOT_RUN.value
        assert by_key["lagged_correlation"]["why_not_run"] == why
        assert by_key["sub_window_scan"]["state"] == EntryState.REPORTED.value
        assert report["supplementaries"]["lagged_correlation_period"]["not_run"] == (
            sr.NOT_RUN_A1_PERIOD_CENTRAL_CARRIED
        )

    def test_a_phase5_record_naming_no_events_refuses_a_record_whose_a1_ran(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _supplementaries(world, supplementaries, monkeypatch)
        world.edit("phase5", lambda d: d.pop("events"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "supplementaries"

    def test_the_driver_reads_the_record_given_and_refuses_one_it_cannot(
        self, world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _supplementaries(world, supplementaries, monkeypatch)
        good = world.supplementaries.read_bytes()  # type: ignore[union-attr]
        world.edit("supplementaries", lambda d: d.update(synthetic_stand_in=True))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()
        world.supplementaries.write_bytes(good)  # type: ignore[union-attr]
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["supplementaries"]["given"] is True
        assert written["inputs"]["supplementaries"]["sha256"] == hashlib.sha256(good).hexdigest()


# ------------------------------------------------------------------------- §7.7's attribution


def _battery(world: World, monkeypatch: pytest.MonkeyPatch, **record: Any) -> dict[str, Any]:
    """Write the battery's record as its driver writes a real run's, on the world's Phase-3 and
    Phase-5 records and K as the world holds it, and give it to the composer; return it."""
    path = world.tmp / "battery" / br.RECORD_FILE
    path.unlink(missing_ok=True)
    recs.write_battery_record(
        path,
        registered=world.registered,
        phase3=world.phase3,
        phase5=world.phase5,
        commit=world.repo.registration,
        phase1_seen=_phase1_seen(world),
        cleaning={"primary": _phase1_cleaning(world, error_list=False)["primary"]},
        manifest=recs.tie_manifest(world.repo.blobs),
        monkeypatch=monkeypatch,
        **{"era_check": world.era, **record},
    )
    world.battery = path
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def _k(world: World, **battery: Any) -> None:
    """K's §9.4 battery keys as ``battery`` sets them, the rest of K as it is: where the surviving
    tests move, K's demotions file carries the gate's demotions beside them, as the gate writes
    them at one K (it refuses lock-in otherwise). K's ``registered.yaml`` is written with them, so
    the driver, which reads the file, and the composer, given the values, read one K."""
    world.registered = dataclasses.replace(
        world.registered, battery=dataclasses.replace(world.registered.battery, **battery)
    )
    world.registered_path.unlink()  # write_registered refuses to overwrite a K
    write_registered(world.registered, world.registered_path)
    if "surviving_tests" in battery:
        world.write_tests(*_k_demotions(battery["surviving_tests"]))


def _base_12(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """A rejection surviving Test D and the gate in §7.6's directional locus: Outcome 12."""
    _rejecting_with(world, monkeypatch, locus="directional")


def _typed(read: Mapping[str, str], mask: MaskFamily = MaskFamily.DEMOTED) -> BatteryVerdicts:
    """The verdicts ``read`` by test, typed by hand as §7.7's rules take them."""
    return BatteryVerdicts(
        device_family=Coordinate(read["device_family"]),
        population_density=Coordinate(read["population_density"]),
        event_category=Coordinate(read["event_category"]),
        timing_archive=Coordinate(read["timing_archive"]),
        mask_family=mask,
    )


class TestTheBatteryAttribution:
    """§7.7's overlay on the base outcome, read from the battery's record
    (``s1-battery-attribution-rules``). The oracle for each reading is §7.7's text: its rules'
    outcomes (rule 1 Outcome 10, rule 2 Outcome 9, rule 3 Outcome 7, rule 4 the base retained,
    rule 5 §7.5), the levels of "Calibration and fallback", and §6.9.9's two tiers for a base
    Outcome 8. Each is also checked to be :func:`gcpsig.alternatives.attribution.attribute`'s on
    the verdicts typed here by hand, so the composer applies the rules and re-implements none."""

    def test_with_no_record_it_is_not_run_where_owed_and_nothing_is_assumed(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _base_12(world, monkeypatch)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR.value
        assert report["battery_attribution"] == {
            "status": "not_run",
            "why": mso.NOT_RUN_BATTERY,
            "record_given": False,
            "base_outcome": 12,
            "attribution": None,
        }
        assert "battery" not in report["inputs"]
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        assert by_key["day_of_week"]["why_not_run"] == mso.NOT_RUN_BATTERY_LEDGER

    def test_on_an_outcome_it_does_not_modify_it_is_not_applicable_and_the_record_is_audited(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Outcome 2 holds no rejection (§7.7's scope). The record given is still one of the
        runs: read, audited and named among the inputs, and the ledger reads its §6.9.5 and §6.9.6
        (``TestTheBatteryRecordsLedgerEntries``). Mirror: the same record made synthetic is
        refused."""
        _battery(world, monkeypatch)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.FULL_NULL.value
        assert report["battery_attribution"] == {
            "status": "not_applicable",
            "why": mso.NOT_APPLICABLE_BATTERY,
            "record_given": True,
            "attribution": None,
        }
        assert world.battery is not None
        assert report["inputs"]["battery"]["sha256"] == (
            hashlib.sha256(world.battery.read_bytes()).hexdigest()
        )
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in ("day_of_week", "spectral_band"):
            assert by_key[key]["state"] == EntryState.REPORTED.value
        world.edit("battery", lambda d: d.update(synthetic_stand_in=True))
        with pytest.raises(mso.OutcomeInputError):
            mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize(
        ("verdicts", "rule", "outcome", "underpowered"),
        [
            pytest.param({"timing_archive": "consistent"}, 1, 10, [], id="rule-1-archive"),
            pytest.param({"device_family": "consistent"}, 3, 7, [], id="rule-3-instrumental"),
            pytest.param({}, 4, 12, [], id="rule-4-retained"),
            pytest.param(
                {"event_category": "underpowered"}, 4, 12, ["§6.9.3"], id="rule-4-underpowered"
            ),
            pytest.param(
                {"device_family": "consistent", "timing_archive": "consistent"},
                5,
                None,
                [],
                id="rule-5-no-signature",
            ),
        ],
    )
    def test_a_base_outcome_12_is_attributed_by_the_four_at_alpha(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        verdicts: dict[str, str],
        rule: int,
        outcome: int | None,
        underpowered: list[str],
    ) -> None:
        """Under the default K §6.9.2 is demoted (§9.4), so it reads ``demoted`` and is named and
        left out; the others read their verdicts at α, K adopting no fallback."""
        _base_12(world, monkeypatch)
        _battery(world, monkeypatch, evaluation=recs.battery_evaluation(verdicts))
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == 12  # the base is reported as assembled
        battery = report["battery_attribution"]
        read = {**recs.QUIET_BATTERY, **verdicts, "population_density": "demoted"}
        assert battery["status"] == "applied"
        assert battery["level"] == 0.05
        assert battery["fallback_adopted"] is False
        assert battery["joint_false_positive_rate"] == (
            world.registered.battery.joint_false_positive_rate
        )
        assert battery["engaged"] == {br.SECTIONS[t]: v for t, v in read.items()}
        assert battery["descriptive"] == {}
        got = battery["attribution"]
        assert (got["rule"], got["outcome"]) == (rule, outcome)
        assert (got["section_7_5"] == SECTION_7_5_NO_SIGNATURE) is (rule == 5)
        assert got["demoted"] == ["§6.9.2"] and got["underpowered"] == underpowered
        typed = _typed(read)
        assert got == mso._plain(asdict(attribute(BaseOutcome(12), typed)))
        assert "outcome_standing_not_read" not in battery  # removed with fork B (schema 5)
        if rule == 4:
            assert battery["outcome_standing"] == report["outcome"]["standing"]
            assert battery["attributed_standing"] is None
        elif rule in (1, 3):
            # Fork B on the default K's file, which demotes no outcome: the gate's standing for
            # the attributed number and the base's are confirmatory, and so is the join.
            got_standing = battery["attributed_standing"]
            assert got_standing["outcome"] == outcome
            assert got_standing["gate"]["standing"] == LockInStanding.CONFIRMATORY.value
            assert got_standing["base"] == {
                "outcome": 12,
                "standing": LockInStanding.CONFIRMATORY.value,
                "demoted_by": [],
                "unreachable_reasons": [],
            }
            assert battery["outcome_standing"] == got_standing["standing"] == "confirmatory"
            assert got_standing["rule"] == ATTRIBUTED_STANDING_RULE
        else:
            assert battery["outcome_standing"] is None
            assert battery["attributed_standing"] is None
        assert battery["reading"]["test_a"] == {"carrier": "central", "carrying_half": "keep"}

    def test_rule_2_reads_population_and_category_where_k_kept_both(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _base_12(world, monkeypatch)
        _k(world, surviving_tests=("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"))
        _battery(
            world,
            monkeypatch,
            evaluation=recs.battery_evaluation(
                {"population_density": "consistent", "event_category": "consistent"}
            ),
        )
        got = mso.compose_outcome_report(world.inputs())["battery_attribution"]["attribution"]
        assert (got["rule"], got["outcome"], got["demoted"]) == (2, 9, [])

    @pytest.mark.parametrize(
        ("failed", "verdicts", "on_power"),
        [
            # The egg-host file demotes §6.9.1, §6.9.2 and §6.9.9 (auxiliary.READERS); with §6.9.3
            # not supported and §6.9.4 consistent the code read rule 1, Outcome 10.
            pytest.param(
                "egghosts", {"timing_archive": "consistent"}, (1, 10), id="egg-host-file-rule-1"
            ),
            # The raster demotes §6.9.2; with §6.9.1 consistent and the rest not supported the code
            # read rule 3, Outcome 7.
            pytest.param("raster", {"device_family": "consistent"}, (3, 7), id="raster-rule-3"),
        ],
    )
    def test_a_failed_dataset_leaves_no_reading_so_no_signature_naming_it_is_asserted(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        failed: str,
        verdicts: dict[str, str],
        on_power: tuple[int, int],
    ) -> None:
        """§10's auxiliary-data bullet: "The dependent test is demoted … no outcome requiring it can
        be asserted." Review round 2's K1, reproduced through the composer: K keeps all four, the
        record's dataset fails, and §7.7's rule 1 (Outcome 10) or rule 3 (Outcome 7) would match
        only by reading the demoted tests' null, which they do not have. Oracle: §10's two bullets
        read apart, the owner's decision of 2026-12-08 (option (a)): the result is rule 5, §7.5,
        naming the tests with no reading, and no outcome stands for it. Mirror (§10's power bullet,
        "is modified"): the same verdicts with §6.9.2 demoted by K on power read the rule the
        signature, modified, still matches."""
        named = [s for s in aux.READERS[failed] if s in _ALL_FOUR]
        _base_12(world, monkeypatch)
        _k(world, surviving_tests=_ALL_FOUR)
        _battery(
            world,
            monkeypatch,
            evaluation=recs.battery_evaluation(verdicts),
            auxiliary_failures={failed: "fails its sha256"},
        )
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        got = battery["attribution"]
        assert (got["rule"], got["outcome"], got["mechanism"]) == (5, None, None)
        assert got["section_7_5"] == SECTION_7_5_NO_SIGNATURE
        assert (got["no_reading"], got["demoted"]) == (named, [])
        assert battery["outcome_standing"] is None and battery["attributed_standing"] is None
        assert sorted(s for s, v in battery["engaged"].items() if v == "no_reading") == named
        # The mirror: §6.9.2 demoted on power, the same evaluation, no dataset failed.
        _k(world, surviving_tests=tuple(s for s in _ALL_FOUR if s != "§6.9.2"))
        _battery(world, monkeypatch, evaluation=recs.battery_evaluation(verdicts))
        power = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        assert (power["attribution"]["rule"], power["attribution"]["outcome"]) == on_power
        assert (power["attribution"]["demoted"], power["attribution"]["no_reading"]) == (
            ["§6.9.2"],
            [],
        )
        assert power["engaged"]["§6.9.2"] == "demoted"

    def test_rule_4_leaves_a_test_without_a_reading_out_and_names_it(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7 rule 4: "A test that is underpowered or demoted is left out of this rule and named
        beside the retained outcome", read for a failed dataset's test as §7.7's scope paragraph
        reads §6.9.9 left out by a failed egg-host file. The egg-host file fails and §6.9.3 and
        §6.9.4 are not supported: Outcome 12 is retained, §6.9.1 and §6.9.2 named. Mirror: with
        §6.9.3 and §6.9.4 left out too nothing is engaged, and the result is §7.5 (rule 4's last
        sentence)."""
        _base_12(world, monkeypatch)
        _k(world, surviving_tests=_ALL_FOUR)
        _battery(world, monkeypatch, auxiliary_failures={"egghosts": "fails its sha256"})
        got = mso.compose_outcome_report(world.inputs())["battery_attribution"]["attribution"]
        assert (got["rule"], got["outcome"]) == (4, 12)
        assert (got["no_reading"], got["demoted"]) == (["§6.9.1", "§6.9.2"], [])
        _k(world, surviving_tests=("§6.9.1", "§6.9.2"))
        _battery(world, monkeypatch, auxiliary_failures={"egghosts": "fails its sha256"})
        nothing = mso.compose_outcome_report(world.inputs())["battery_attribution"]["attribution"]
        assert (nothing["rule"], nothing["outcome"]) == (None, None)
        assert (nothing["no_reading"], nothing["demoted"]) == (
            ["§6.9.1", "§6.9.2"],
            ["§6.9.3", "§6.9.4"],
        )

    def test_under_the_fallback_the_four_are_read_at_alpha_over_four(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7, "Calibration and fallback": where §9.4 adopts the fallback each of the four is
        read at α/4 = 0.0125. §6.9.4 consistent at α and not at α/4 reads rule 4 under the
        fallback. Mirror: the same evaluation without it reads rule 1."""
        _base_12(world, monkeypatch)
        evaluation = recs.battery_evaluation(
            {"timing_archive": "consistent"}, at_fallback={"timing_archive": "not_supported"}
        )
        _k(world, fallback_adopted=True)
        _battery(world, monkeypatch, evaluation=evaluation)
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        assert (battery["level"], battery["fallback_adopted"]) == (0.0125, True)
        assert (battery["attribution"]["rule"], battery["attribution"]["outcome"]) == (4, 12)
        _k(world, fallback_adopted=False)
        _battery(world, monkeypatch, evaluation=evaluation)
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        assert battery["level"] == 0.05
        assert (battery["attribution"]["rule"], battery["attribution"]["outcome"]) == (1, 10)

    @pytest.mark.parametrize(
        ("mask", "rule", "outcome", "section_7_5", "mechanism", "caveat"),
        [
            pytest.param(MaskFamily.NOT_SUPPORTED, 4, 8, None, None, None, id="not-supported"),
            pytest.param(
                MaskFamily.MAGNITUDE_ONLY,
                None,
                None,
                SECTION_7_5_MASK_MAGNITUDE_ONLY,
                None,
                None,
                id="magnitude-only",
            ),
            pytest.param(
                MaskFamily.MAGNITUDE_AND_SIGN,
                None,
                None,
                None,
                MECHANISM_MASK_ROUTE,
                CAVEAT_MASK_ROUTE_LOW_PRIOR,
                id="magnitude-and-sign",
            ),
            pytest.param(
                None, None, None, SECTION_7_5_MASK_NOT_ENGAGED, None, None, id="undefined"
            ),
        ],
    )
    def test_a_base_outcome_8_is_attributed_by_section_6_9_9_alone(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        mask: MaskFamily | None,
        rule: int | None,
        outcome: int | None,
        section_7_5: str | None,
        mechanism: str | None,
        caveat: str | None,
    ) -> None:
        """§7.7's scope and §6.9.9: a base Outcome 8 engages §6.9.9 alone, read on its two tiers;
        §6.9.1–§6.9.4 are reported descriptively at α. The four here read rule 5 were they
        engaged, so a reading that let them decide would show. An undefined statistic demotes
        §6.9.9 (``battery_run.UNDEFINED_READING``) and the result goes to §7.5."""
        _phase5_relational(world)
        _k(world, surviving_tests=(*_K_SURVIVING, "§6.9.9"))
        four = {"device_family": "consistent", "timing_archive": "consistent"}
        _battery(world, monkeypatch, evaluation=recs.battery_evaluation(four), mask=mask)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == 8
        battery = report["battery_attribution"]
        read = {**recs.QUIET_BATTERY, **four, "population_density": "demoted"}
        assert battery["engaged"] == {"§6.9.9": "demoted" if mask is None else mask.value}
        assert battery["descriptive"] == {br.SECTIONS[t]: v for t, v in read.items()}
        assert battery["level"] == 0.05
        got = battery["attribution"]
        assert (got["rule"], got["outcome"], got["section_7_5"]) == (rule, outcome, section_7_5)
        assert (got["mechanism"], got["caveat"]) == (mechanism, caveat)
        assert got["demoted"] == (["§6.9.9"] if mask is None else [])
        typed = _typed(read, MaskFamily.DEMOTED if mask is None else mask)
        assert got == mso._plain(asdict(attribute(BaseOutcome(8), typed)))

    def test_a_base_outcome_8_with_section_6_9_9_demoted_by_k_goes_to_section_7_5(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7 rule 4 and §6.9.9's Calibration: with §6.9.9 demoted the battery engages no test
        for a base Outcome 8, which is reported under §7.5 with the caveat that the battery could
        not have attributed it (``attribution.SECTION_7_5_MASK_NOT_ENGAGED``). Under the default
        K §6.9.9 is demoted; the record keeps the result it read beside the reason."""
        _phase5_relational(world)
        doc = _battery(world, monkeypatch, mask=MaskFamily.MAGNITUDE_AND_SIGN)
        assert doc["mask_family"]["result"]["verdict"] == "magnitude_and_sign"
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        assert battery["engaged"] == {"§6.9.9": "demoted"}
        got = battery["attribution"]
        assert (got["section_7_5"], got["mechanism"]) == (SECTION_7_5_MASK_NOT_ENGAGED, None)
        assert got["demoted"] == ["§6.9.9"]

    def test_the_driver_reads_the_record_given_and_states_the_attribution(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``scripts/study1_outcome.py`` with ``--battery-record``. Mirror: the record
        made synthetic exits 1 and writes nothing."""
        _base_12(world, monkeypatch)
        _battery(
            world, monkeypatch, evaluation=recs.battery_evaluation({"timing_archive": "consistent"})
        )
        assert world.battery is not None
        good = world.battery.read_bytes()
        world.edit("battery", lambda d: d.update(synthetic_stand_in=True))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()
        world.battery.write_bytes(good)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["schema_version"] == mso.OUTCOME_REPORT_SCHEMA_VERSION
        assert written["inputs"]["battery"]["sha256"] == hashlib.sha256(good).hexdigest()
        battery = written["battery_attribution"]
        assert (battery["status"], battery["attribution"]["outcome"]) == ("applied", 10)


#: Each of §7.7's rules 1 to 3 on a base Outcome 12: the evaluation that reads it, the surviving tests
#: K must keep for it (``None``: the default K, §6.9.2 and §6.9.9 demoted), and the outcome it
#: attributes. Rule 2 needs §6.9.2 and §6.9.3 both engaged.
_RULES_1_TO_3: dict[int, tuple[dict[str, str], tuple[str, ...] | None, int]] = {
    1: ({"timing_archive": "consistent"}, None, 10),
    2: (
        {"population_density": "consistent", "event_category": "consistent"},
        ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"),
        9,
    ),
    3: ({"device_family": "consistent"}, None, 7),
}
_XOR = ("xor_ablation",)
_VALIDATION = ("genuineness_validation",)


class TestAnAttributedOutcomesStanding:
    """``docs/preregistration_design_notes.md`` 2026-12-06 (second entry), fork B, through the
    composer's entry points (``compose_outcome_report`` and ``scripts/study1_outcome.py``'s main),
    on K's demotions file as the composer reads it: an outcome §7.7's rules 1 to 3 attribute "reads
    as: the lock-in gate's standing for the attributed outcome's own number, joined with every
    demotion of the base outcome it was attributed from".

    Oracle: the rule applied by hand to each typed file. The file is written as the gate writes one
    (``Gate``): §10's rows the gate has (§6.8.4 demoting 1, 4, 6, 12; §6.8.6's validation demoting
    1, 4, 6, 7, 12), a number the gate demotes while the base stands (a cell §10's map cannot write
    for 7, 9 or 10, which tests the join's attributed side alone), and a number held with no
    control named, as the gate held 7, 9 and 10 until 2026-12-06. The expected join is typed per
    case: exploratory naming both sides' controls, base first, each once, where either is demoted;
    undetermined where a side has no reading; confirmatory otherwise. The base outcome's own
    standing and routing are unchanged by the attribution."""

    def _attributed(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        rule: int,
        gate: Gate,
    ) -> dict[str, Any]:
        evaluation, surviving, _ = _RULES_1_TO_3[rule]
        _base_12(world, monkeypatch)
        world.write_gate(gate)
        if surviving is not None:
            _k(world, surviving_tests=surviving)
        _battery(world, monkeypatch, evaluation=recs.battery_evaluation(evaluation))
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == 12  # the base is reported as assembled
        battery: dict[str, Any] = report["battery_attribution"]
        assert battery["attribution"]["rule"] == rule
        return {"report": report, "battery": battery}

    @pytest.mark.parametrize("rule", [1, 2, 3])
    @pytest.mark.parametrize(
        ("case", "demoted", "unheld"),
        [
            ("nothing_demoted", {}, ()),
            ("base_by_6_8_4", dict.fromkeys((1, 4, 6, 12), _XOR), ()),
            ("validation_row", dict.fromkeys((1, 4, 6, 7, 12), _VALIDATION), ()),
            ("attributed_number_alone", "attributed", ()),
            ("both_by_different_controls", "both", ()),
            ("attributed_number_unheld", {}, "attributed"),
            ("unheld_beside_a_demoted_base", dict.fromkeys((1, 4, 6, 12), _XOR), "attributed"),
        ],
    )
    def test_the_join_on_k_s_file(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        rule: int,
        case: str,
        demoted: dict[int, tuple[str, ...]] | str,
        unheld: tuple[int, ...] | str,
    ) -> None:
        number = _RULES_1_TO_3[rule][2]
        own = ("attributed_key",)
        if demoted == "attributed":
            demoted = {number: own}
        elif demoted == "both":
            demoted = {**dict.fromkeys((1, 4, 6, 12), _XOR), number: own}
        assert isinstance(demoted, dict)
        held = (number,) if unheld == "attributed" else ()
        got = self._attributed(world, monkeypatch, rule, Gate(demoted=demoted, unheld=held))
        battery, report = got["battery"], got["report"]
        # The rule by hand: each side's standing as the file states it, then the join.
        base_keys = list(demoted.get(12, ()))
        gate_keys = list(demoted.get(number, ()))
        gate_side = "exploratory" if gate_keys else "undetermined" if held else "confirmatory"
        base_side = "exploratory" if base_keys else "confirmatory"
        named = list(dict.fromkeys([*base_keys, *gate_keys]))
        joined = (
            "exploratory"
            if named
            else "undetermined"
            if "undetermined" in (gate_side, base_side)
            else "confirmatory"
        )
        expected_named = {
            "nothing_demoted": [],
            "base_by_6_8_4": ["xor_ablation"],
            "validation_row": ["genuineness_validation"],
            "attributed_number_alone": ["attributed_key"],
            "both_by_different_controls": ["xor_ablation", "attributed_key"],
            "attributed_number_unheld": [],
            "unheld_beside_a_demoted_base": ["xor_ablation"],
        }[case]
        assert named == expected_named  # the hand rule agrees with the case's own reading
        standing = battery["attributed_standing"]
        assert standing["outcome"] == number
        assert standing["gate"]["outcome"] == number
        assert standing["gate"]["standing"] == gate_side
        assert standing["gate"]["demoted_by"] == gate_keys
        assert standing["base"]["outcome"] == 12
        assert standing["base"]["standing"] == base_side
        assert standing["base"]["demoted_by"] == base_keys
        assert standing["standing"] == battery["outcome_standing"] == joined
        assert standing["demoted_by"] == named
        assert standing["rule"] == ATTRIBUTED_STANDING_RULE
        # The base outcome's own standing is the report's outcome's, unchanged by the attribution.
        assert report["outcome"]["standing"] == base_side
        assert battery["base_standing"] == base_side
        # §12.1 (agent 16's findings, 2026-12-06): the outcome reported is the attributed one, so
        # its ledger entry is keyed by the attributed number, made where the join is exploratory
        # and naming the join's controls, the base's first; none is keyed by the base. Its count is
        # incomplete exactly where the join is undetermined.
        ledger = report["ledger"]
        demotions = {
            e["key"]: e["demoted_by"]
            for e in ledger["entries"]
            if e["category"] == "an outcome §10 reports as exploratory"
        }
        assert demotions == ({f"outcome_{number}": named} if joined == "exploratory" else {})
        assert (UNREAD_UNDETERMINED_STANDING in ledger["unread_sources"]) is (
            joined == "undetermined"
        )

    @pytest.mark.parametrize(
        ("case", "gate", "entries", "unread"),
        [
            (
                # Finding (a): the base's demotion entered under the attributed number, the base's
                # controls named; it was entered as outcome_12.
                "demoted_base",
                Gate(demoted=dict.fromkeys((1, 4, 6, 12), _XOR)),
                {"outcome_10": ["xor_ablation"]},
                [],
            ),
            (
                # Finding (a): the attributed number demoted alone; it made no entry.
                "attributed_number_alone",
                Gate(demoted={10: ("attributed_key",)}),
                {"outcome_10": ["attributed_key"]},
                [],
            ),
            (
                # Finding (b): the attributed number held with no control named and the base
                # standing; the count read complete.
                "attributed_number_unheld",
                Gate(unheld=(10,)),
                {},
                [UNREAD_UNDETERMINED_STANDING],
            ),
            ("nothing_demoted", Gate(), {}, []),
        ],
    )
    def test_the_driver_enters_the_attributed_outcome_in_the_ledger(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        case: str,
        gate: Gate,
        entries: dict[str, list[str]],
        unread: list[str],
    ) -> None:
        """Through ``scripts/study1_outcome.py``: rule 1 on a base Outcome 12 attributes Outcome
        10. Oracle: fork B's join typed per case, and §12.1's "an outcome §10 reports as
        exploratory" for the attributed outcome reported. Mirror: ``nothing_demoted``."""
        _base_12(world, monkeypatch)
        world.write_gate(gate)
        _battery(
            world, monkeypatch, evaluation=recs.battery_evaluation({"timing_archive": "consistent"})
        )
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["battery_attribution"]["attributed_standing"]["outcome"] == 10
        ledger = written["ledger"]
        demotions = {
            e["key"]: e["demoted_by"]
            for e in ledger["entries"]
            if e["category"] == "an outcome §10 reports as exploratory"
        }
        assert demotions == entries
        assert ledger["unread_sources"] == unread
        assert ledger["count_is_complete"] is (not unread)

    def test_rule_4_keeps_the_base_outcomes_standing(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Rule 4 retains the base outcome: its standing is the outcome's, with no attributed
        standing, even where the file demotes 7, 9 and 10. Mirror: the cases above."""
        _base_12(world, monkeypatch)
        world.write_gate(
            Gate(demoted={**dict.fromkeys((1, 4, 6, 12), _XOR), 7: ("k",), 9: ("k",), 10: ("k",)})
        )
        _battery(world, monkeypatch)
        report = mso.compose_outcome_report(world.inputs())
        battery = report["battery_attribution"]
        assert battery["attribution"]["rule"] == 4
        assert battery["outcome_standing"] == "exploratory" == battery["base_standing"]
        assert battery["attributed_standing"] is None
        # The base retained is the outcome reported, so its entry is keyed by the base.
        keyed = [e["key"] for e in report["ledger"]["entries"] if e["key"].startswith("outcome_")]
        assert keyed == ["outcome_12"]

    def test_the_driver_writes_the_attributed_standing(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``scripts/study1_outcome.py``: rule 3 on a file whose §6.8.6 validation row
        failed reads Outcome 7 exploratory, the row named once though it demotes both sides."""
        _base_12(world, monkeypatch)
        world.write_gate(Gate(demoted=dict.fromkeys((1, 4, 6, 7, 12), _VALIDATION)))
        _battery(
            world, monkeypatch, evaluation=recs.battery_evaluation({"device_family": "consistent"})
        )
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        standing = written["battery_attribution"]["attributed_standing"]
        assert (standing["outcome"], standing["standing"]) == (7, "exploratory")
        assert standing["demoted_by"] == ["genuineness_validation"]
        assert (
            standing["gate"]["demoted_by"]
            == standing["base"]["demoted_by"]
            == ["genuineness_validation"]
        )


# ----------------------------------------------- §7.7's residual and fraction (amendment 2026-12-06)

#: The verdicts that read §7.7 rule 2, Outcome 9, on a base Outcome 12.
_RULE_2: dict[str, str] = {"population_density": "consistent", "event_category": "consistent"}
#: K keeping §6.9.1 to §6.9.4, so that §6.9.2 carries a verdict and its residual block.
_ALL_FOUR: tuple[str, ...] = ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4")


def _line(a: float, b: float, *, noise: bool = True) -> dict[int, float]:
    """Each unit's Δ on a + b·x over ``recs.RESIDUAL_X``, with its noise unless told otherwise."""
    return {
        u: a + b * x + (recs.RESIDUAL_NOISE[u] if noise else 0.0)
        for u, x in recs.RESIDUAL_X.items()
    }


#: §7.7's residual blocks, each the real estimator's on a line (``recs.residual_block``):
#: r = a + b·x_min at x_min = 4, Δ̄ = a + b·5.5, and the noise of order 0.002, so every interval
#: lies far from the boundaries each test asserts it clear of, first.
_BLOCKS: dict[str, Callable[[], dict[str, Any]]] = {
    # r = 0.9, Δ̄ = 1.05: wholly on Δ̄'s side, positive.
    "substantial_positive": lambda: recs.residual_block(_line(0.5, 0.1)),
    # r = −0.9, Δ̄ = −1.05: wholly on Δ̄'s side, negative.
    "substantial_negative": lambda: recs.residual_block(
        {u: -d for u, d in _line(0.5, 0.1).items()}
    ),
    # r = 0 plus the noise at the least-exposed unit: the interval holds zero.
    "no_residual_shown": lambda: recs.residual_line(-0.4, 0.1),
    # r = −0.15, Δ̄ = 0.15: wholly on the other side.
    "opposite_sign": lambda: recs.residual_line(-0.95, 0.2),
    # Δ = 0.5·(x − 5.5), dyadic, so Δ̄ is exactly zero; an exact line, so the interval has no width.
    "zero_mean": lambda: recs.residual_block(
        {u: 0.5 * (x - 5.5) for u, x in recs.RESIDUAL_X.items()}
    ),
}


def _with_residual(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    block: Mapping[str, Any],
    verdicts: Mapping[str, str] = _RULE_2,
    *,
    gate: Gate | None = None,
    surviving: tuple[str, ...] = _ALL_FOUR,
    base_8: bool = False,
    mask: MaskFamily = MaskFamily.NOT_SUPPORTED,
) -> None:
    """A base Outcome 12 (or 8), K keeping ``surviving``, and a battery record whose evaluation
    reads ``verdicts`` and states ``block`` as §6.9.2's residual, as its driver writes one."""
    if base_8:
        _phase5_relational(world)
    else:
        _base_12(world, monkeypatch)
    if gate is not None:
        world.write_gate(gate)
    _k(world, surviving_tests=surviving)
    evaluation = recs.battery_evaluation(verdicts, residual=block)
    _battery(world, monkeypatch, evaluation=evaluation, mask=mask)


def _stated(block: Mapping[str, Any], reading: str, report: str | None) -> dict[str, Any]:
    """What the report states of an estimable ``block``, typed from the block's numbers and the
    reading and wording §7.7 gives it (the caller's oracle), in the report's own layout."""
    r = block["residual"]
    undefined = block["fraction_undefined"]
    assert block["radius_km"] == 100.0 and block["confidence"] == pytest.approx(0.95)
    return {
        "estimable": True,
        "reading": reading,
        "why": None,
        "section_7_5": SECTION_7_5_RESIDUAL if reading == "substantial" else None,
        "report": report,
        "decides": mso.FRACTION_DECIDES_NOTHING,
        # §6.9.2's 100 km regressor and §7.7's "95% intervals" (asserted on the block first).
        "radius_km": block["radius_km"],
        "confidence": block["confidence"],
        "n": 6,
        "delta_bar": block["delta_bar"],
        "residual": {
            "estimate": r,
            "se": block["residual_se"],
            "interval": block["residual_interval"],
            "sign": "positive" if r > 0 else "negative" if r < 0 else "zero",
        },
        "fraction": {
            "estimate": None if undefined else block["fraction"],
            "se": None if undefined else block["fraction_se"],
            "interval": None if undefined else block["fraction_interval"],
            "undefined": undefined,
        },
    }


class TestTheResidualAndTheFraction:
    """§7.7's residual at the least-exposed unit and attributable fraction, read by the composer
    (``s1-attribution-residual-fraction``) through its entry points, ``compose_outcome_report`` and
    ``scripts/study1_outcome.py``'s main.

    Oracle: §7.7's text. "A residual is substantial when its interval lies wholly on Δ̄'s side of
    zero", and "The result is then a §7.5 mixed pattern and not Outcome 9. Outcome 9's reading is
    stated beside it, with its own standing, as §7.5 states a demoted reading, and Outcome 9 is not
    the reported outcome" (amendment 2026-12-06, ninth entry). "Any other residual is reported as
    'no residual shown'"; "A residual whose interval lies wholly on the other side is reported with
    its sign"; "Where Δ̄ is zero, f is undefined and reported so"; "Every other attribution reports
    it as not estimable" (fifth entry). Each block's interval and Δ̄ are asserted first, so the
    expected reading is read by hand from the text, not from the block's own ``reading``. Outcome
    9's standing is fork B's, typed by hand per case. Each routing has its positive control: the
    other readings on the same world, and the same substantial block under another attribution."""

    @pytest.mark.parametrize("sign", ["positive", "negative"])
    def test_a_substantial_residual_makes_a_mixed_pattern_with_outcome_9_beside(
        self, world: World, monkeypatch: pytest.MonkeyPatch, sign: str
    ) -> None:
        block = _BLOCKS[f"substantial_{sign}"]()
        low, high = block["residual_interval"]
        side = 1.0 if sign == "positive" else -1.0
        assert side * block["delta_bar"] > 0.0 and side * low > 0.0 and side * high > 0.0
        _with_residual(world, monkeypatch, block)
        report = mso.compose_outcome_report(world.inputs())
        # The base outcome is reported as assembled; the overlay routes the result.
        assert report["outcome"]["outcome"] == 12
        battery = report["battery_attribution"]
        got = battery["attribution"]
        assert (got["rule"], got["outcome"], got["mechanism"]) == (
            2,
            None,
            MECHANISM_SOCIOLOGICAL_EM,
        )
        assert got["section_7_5"] == SECTION_7_5_RESIDUAL
        assert got["basis"] == "§7.7 rule 2" + mso.RESIDUAL_ROUTING_BASIS
        assert battery["section_7_5_label"] == "mixed patterns"
        # Outcome 9 is not the reported outcome, so no outcome's standing is the result's.
        assert battery["outcome_standing"] is None
        # Beside it, Outcome 9's reading with its own standing: fork B's join, on the default
        # file, which demotes neither 12 nor 9.
        assert battery["outcome_beside"] == {
            "outcome": 9,
            "rule": 2,
            "mechanism": MECHANISM_SOCIOLOGICAL_EM,
            "standing": "confirmatory",
            "demoted_by": [],
            "stated": mso.OUTCOME_BESIDE_SECTION_7_5,
        }
        standing = battery["attributed_standing"]
        assert (standing["outcome"], standing["standing"]) == (9, "confirmatory")
        assert standing["rule"] == ATTRIBUTED_STANDING_RULE
        assert battery["residual_fraction"] == _stated(block, "substantial", SECTION_7_5_RESIDUAL)
        assert battery["residual_fraction"]["residual"]["sign"] == sign

    @pytest.mark.parametrize(
        ("name", "reading", "report"),
        [
            ("no_residual_shown", "no_residual_shown", REPORT_NO_RESIDUAL_SHOWN),
            ("opposite_sign", "opposite_sign", REPORT_OPPOSITE_SIGN),
            ("zero_mean", "no_residual_shown", REPORT_NO_RESIDUAL_SHOWN),
        ],
    )
    def test_any_other_residual_keeps_outcome_9_with_the_residual_beside_it(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        reading: str,
        report: str,
    ) -> None:
        block = _BLOCKS[name]()
        low, high = block["residual_interval"]
        if name == "no_residual_shown":
            assert low < 0.0 < high and block["delta_bar"] > 0.0
        elif name == "opposite_sign":
            # Wholly on the other side of zero from Δ̄: reported with its sign, r's, negative.
            assert block["delta_bar"] > 0.0 and high < 0.0
        else:
            # Δ̄ is zero, so it has no side: the residual, wholly negative, is neither substantial
            # nor opposite, and the fraction, a share of Δ̄, is undefined.
            assert block["delta_bar"] == 0.0 and high < 0.0
        _with_residual(world, monkeypatch, block)
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        got = battery["attribution"]
        # Outcome 9 stays the reported outcome: the rules' reading, unrouted.
        typed = _typed({**recs.QUIET_BATTERY, **_RULE_2})
        assert got == mso._plain(asdict(attribute(BaseOutcome(12), typed)))
        assert (got["rule"], got["outcome"], got["section_7_5"]) == (2, 9, None)
        assert battery["section_7_5_label"] is None and battery["outcome_beside"] is None
        assert battery["outcome_standing"] == battery["attributed_standing"]["standing"]
        assert battery["outcome_standing"] == "confirmatory"
        stated = battery["residual_fraction"]
        assert stated == _stated(block, reading, report)
        if name == "opposite_sign":
            assert stated["residual"]["estimate"] < 0.0
            assert stated["residual"]["sign"] == "negative"
        if name == "zero_mean":
            assert stated["fraction"] == {
                "estimate": None,
                "se": None,
                "interval": None,
                "undefined": pd_.FRACTION_UNDEFINED,
            }
        else:
            # The fraction is reported in either case, and decides nothing.
            assert stated["fraction"]["undefined"] is None
            assert stated["fraction"]["estimate"] == block["fraction"] is not None

    @pytest.mark.parametrize(
        ("verdicts", "base_8", "mask", "rule", "outcome"),
        [
            pytest.param({"timing_archive": "consistent"}, False, None, 1, 10, id="rule-1"),
            pytest.param({"device_family": "consistent"}, False, None, 3, 7, id="rule-3"),
            pytest.param({}, False, None, 4, 12, id="rule-4"),
            # §6.9.2 consistent and §6.9.3 not: a partial EMI signature, rule 5.
            pytest.param({"population_density": "consistent"}, False, None, 5, None, id="rule-5"),
            pytest.param(_RULE_2, True, MaskFamily.MAGNITUDE_AND_SIGN, None, None, id="mask-route"),
            pytest.param(_RULE_2, True, MaskFamily.MAGNITUDE_ONLY, None, None, id="mask-magnitude"),
            pytest.param(_RULE_2, True, MaskFamily.NOT_SUPPORTED, 4, 8, id="mask-not-supported"),
        ],
    )
    def test_every_other_attribution_reads_it_not_estimable(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        verdicts: dict[str, str],
        base_8: bool,
        mask: MaskFamily | None,
        rule: int | None,
        outcome: int | None,
    ) -> None:
        """The record's §6.9.2 block reads substantial in every case, so a reading that let it
        route anything but Outcome 9 would show. For a base Outcome 8 the four, rule 2 among them,
        are descriptive (§7.7's scope). Positive control: the same block under rule 2 routes
        (``test_a_substantial_residual_makes_a_mixed_pattern_with_outcome_9_beside``)."""
        block = _BLOCKS["substantial_positive"]()
        assert block["residual_interval"][0] > 0.0 and block["delta_bar"] > 0.0
        _with_residual(
            world,
            monkeypatch,
            block,
            verdicts,
            surviving=(*_ALL_FOUR, "§6.9.9") if base_8 else _ALL_FOUR,
            base_8=base_8,
            mask=mask or MaskFamily.NOT_SUPPORTED,
        )
        battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        got = battery["attribution"]
        assert (got["rule"], got["outcome"]) == (rule, outcome)
        assert got["section_7_5"] != SECTION_7_5_RESIDUAL
        assert battery["residual_fraction"] == {
            "estimable": False,
            "reading": "not_estimable",
            "why": FRACTION_NOT_ESTIMABLE,
            "section_7_5": None,
            "report": None,
            "decides": None,
            "residual": None,
            "fraction": None,
        }
        assert battery["section_7_5_label"] is None and battery["outcome_beside"] is None

    @pytest.mark.parametrize(
        ("case", "gate", "joined", "named"),
        [
            ("nothing_demoted", Gate(), "confirmatory", []),
            (
                "base_by_6_8_4",
                Gate(demoted=dict.fromkeys((1, 4, 6, 12), _XOR)),
                "exploratory",
                ["xor_ablation"],
            ),
            ("9_alone", Gate(demoted={9: ("attributed_key",)}), "exploratory", ["attributed_key"]),
            ("9_unheld", Gate(unheld=(9,)), "undetermined", []),
        ],
    )
    def test_outcome_9_beside_carries_its_own_standing(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        case: str,
        gate: Gate,
        joined: str,
        named: list[str],
    ) -> None:
        """Outcome 9's standing beside the §7.5 result is the attributed standing (fork B): the
        gate's standing for 9 joined with the base's demotions, typed here per case. §12.1 counts
        it as §7.5's demoted readings are counted (amendment 2026-11-28, sixth and seventh
        entries): an entry keyed by 9 where it is exploratory, naming the join's controls, none by
        the base; the count incomplete where it is undetermined. Mirror: ``nothing_demoted``."""
        _with_residual(world, monkeypatch, _BLOCKS["substantial_positive"](), gate=gate)
        report = mso.compose_outcome_report(world.inputs())
        battery = report["battery_attribution"]
        assert battery["attribution"]["outcome"] is None
        assert battery["outcome_standing"] is None
        beside = battery["outcome_beside"]
        assert (beside["outcome"], beside["standing"], beside["demoted_by"]) == (9, joined, named)
        standing = battery["attributed_standing"]
        assert (standing["standing"], standing["demoted_by"]) == (joined, named)
        assert standing["gate"]["outcome"] == 9 and standing["base"]["outcome"] == 12
        ledger = report["ledger"]
        demotions = {
            e["key"]: e["demoted_by"]
            for e in ledger["entries"]
            if e["category"] == "an outcome §10 reports as exploratory"
        }
        assert demotions == ({"outcome_9": named} if joined == "exploratory" else {})
        assert (UNREAD_UNDETERMINED_STANDING in ledger["unread_sources"]) is (
            joined == "undetermined"
        )

    @pytest.mark.parametrize("residual", ["substantial_positive", "no_residual_shown"])
    def test_the_ledger_labels_outcome_9_beside_a_mixed_pattern(
        self, world: World, monkeypatch: pytest.MonkeyPatch, residual: str
    ) -> None:
        """§12.1's entry for an exploratory Outcome 9 says where it stands: beside the §7.5 mixed
        pattern a substantial residual makes, naming the residual (§7.7, amendment 2026-12-06,
        ninth entry; design notes 2026-12-06, tenth entry), or, with no residual shown, as the
        attributed outcome reported. Oracle: those sentences, the labels typed here; the gate
        demotes 9 alone, so the entry exists in both cases and only its label tells them apart.
        Mirror: ``no_residual_shown``, the old label."""
        block = _BLOCKS[residual]()
        low, high = block["residual_interval"]
        substantial = residual == "substantial_positive"
        # Wholly on Δ̄'s side of zero is substantial; holding zero is no residual shown (§7.7).
        assert block["delta_bar"] > 0.0 and high > 0.0
        assert (low > 0.0) is substantial
        _with_residual(world, monkeypatch, block, gate=Gate(demoted={9: ("attributed_key",)}))
        report = mso.compose_outcome_report(world.inputs())
        assert (report["battery_attribution"]["outcome_beside"] is not None) is substantial
        (entry,) = (e for e in report["ledger"]["entries"] if e["key"].startswith("outcome_"))
        assert (entry["key"], entry["demoted_by"]) == ("outcome_9", ["attributed_key"])
        assert entry["label"] == (
            "§7.4 Outcome 9, attributed by §7.7 from a base Outcome 12, reported as exploratory"
            + (
                " beside a §7.5 mixed pattern: §7.7's residual at the least-exposed unit is "
                "substantial (amendment 2026-12-06, ninth entry)"
                if substantial
                else ""
            )
        )
        # Through the driver: the written report's ledger carries the same entry.
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert entry in written["ledger"]["entries"]

    def test_the_driver_writes_the_mixed_pattern_and_states_outcome_9_beside(
        self, world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Through ``scripts/study1_outcome.py``: the written report routes a substantial residual
        to §7.5 with Outcome 9 beside it, and the summary says so. Mirror: a residual with no
        residual shown on the same world reads Outcome 9."""
        _with_residual(world, monkeypatch, _BLOCKS["substantial_negative"]())
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["schema_version"] == mso.OUTCOME_REPORT_SCHEMA_VERSION == 25
        battery = written["battery_attribution"]
        assert battery["attribution"]["outcome"] is None
        assert battery["attribution"]["section_7_5"] == SECTION_7_5_RESIDUAL
        assert battery["outcome_beside"]["outcome"] == 9
        assert battery["residual_fraction"]["reading"] == "substantial"
        said = capsys.readouterr().out
        assert "§7.5 by §7.7 rule 2" in said
        assert "beside it: Outcome 9, standing confirmatory" in said
        assert "§7.7's residual: substantial" in said
        shutil.rmtree(world.out)
        evaluation = recs.battery_evaluation(_RULE_2, residual=_BLOCKS["no_residual_shown"]())
        _battery(world, monkeypatch, evaluation=evaluation)
        assert script.main(world.argv()) == 0
        battery = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())[
            "battery_attribution"
        ]
        assert (battery["attribution"]["outcome"], battery["outcome_beside"]) == (9, None)
        said = capsys.readouterr().out
        assert "Outcome 9 by §7.7 rule 2" in said and "beside it" not in said
        assert "§7.7's residual: no residual shown" in said


def _both_blocks(change: Callable[[dict[str, Any]], Any]) -> Callable[[dict[str, Any]], Any]:
    """One change to §6.9.2's residual block, made where the record states it twice: in §6.9.2's
    entry and in the evaluation it was copied from, so the copies still agree."""

    def edit(d: dict[str, Any]) -> None:
        change(d["primary"]["population_density"]["residual"])
        change(d["evaluation"]["population_residual"])

    return edit


def _no_block(d: dict[str, Any]) -> None:
    d["primary"]["population_density"].pop("residual")
    d["evaluation"]["population_residual"] = None


#: One change to §6.9.2's residual block, each found by one of its audits
#: (:func:`mso.residual_record_failures`) and no other, on a record whose K keeps §6.9.2 and whose
#: block reads no residual shown, the slope stated (the central evaluation's form).
_RESIDUAL_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "the_entry_against_its_evaluation": lambda d: d["primary"]["population_density"][
        "residual"
    ].update(residual=d["primary"]["population_density"]["residual"]["residual"] + 0.5),
    "a_beta_other_than_the_slope": lambda d: d["primary"]["population_density"].update(
        statistic=d["primary"]["population_density"]["statistic"] * 2.0
    ),
    # Since the record's version 4 both forms state the slope, so one stated as none beside a
    # block with a β̂ is a disagreement, not a form with nothing to compare.
    "the_slope_unstated_beside_a_fit": lambda d: d["primary"]["population_density"].update(
        statistic=None
    ),
    "a_beta_moved_in_both_copies": _both_blocks(lambda b: b.update(beta=b["beta"] * 2.0)),
    "no_block": _no_block,
    "a_residual_not_finite": _both_blocks(lambda b: b.update(residual=float("nan"))),
    "a_standard_error_infinite": _both_blocks(lambda b: b.update(residual_se=float("inf"))),
    "an_interval_end_missing": _both_blocks(
        lambda b: b.update(residual_interval=[b["residual_interval"][0], None])
    ),
    "a_count_not_a_count": _both_blocks(lambda b: b.update(n=6.0)),
    "a_fraction_not_finite": _both_blocks(lambda b: b.update(fraction_se=float("nan"))),
    "the_fraction_undefined_beside_a_mean": _both_blocks(
        lambda b: b.update(fraction_undefined="the units' mean effect change is zero")
    ),
    "the_fraction_defined_at_a_zero_mean": _both_blocks(lambda b: b.update(delta_bar=0.0)),
}


class TestTheResidualBlocksGuards:
    """The battery record's audit of §6.9.2's residual block (:func:`mso.residual_record_failures`),
    each guard through the composer's entry points; and the reader's refusals
    (:func:`gcpsig.alternatives.attribution.attributable_fraction`) where an Outcome-9 attribution
    reads the block. Oracle: what the record's writers write (``battery_run.primary_entries``
    copies ``evaluation.population_residual``; ``battery_eval`` states ``population_slope`` from the
    one fit both read) and the fifth entry's estimator (finite numbers; f undefined exactly where
    Δ̄ is zero). Mirror: the unchanged record."""

    def _record(
        self, world: World, monkeypatch: pytest.MonkeyPatch, *, form: str = "central"
    ) -> dict[str, Any]:
        """K keeping §6.9.2, and a battery record of ``form``: the central evaluation's, on the
        world's central-carried Phase 3; or the period one, ``battery_eval.evaluate_period``'s own
        record (``recs.period_battery_evaluation``) on a Phase 3 whose period rule carries, so the
        record states it stratified the period reading, as the driver writes such a run's."""
        _k(world, surviving_tests=_ALL_FOUR)
        if form == "central":
            return _battery(world, monkeypatch, evaluation=recs.battery_evaluation())
        world.rewrite_phase3(monkeypatch, carrier="period")
        return _battery(world, monkeypatch, evaluation=recs.period_battery_evaluation(monkeypatch))

    @pytest.mark.parametrize("form", ["central", "period"])
    def test_the_unchanged_record_passes(
        self, world: World, monkeypatch: pytest.MonkeyPatch, form: str
    ) -> None:
        """Either form states §6.9.2's slope (``period``: since the record's version 4, when
        ``battery_eval.evaluate_period`` began stating it), and it is the residual block's β̂,
        which the audit compares; on the period form it is the slope of Δ on the regressor taken
        independently here (``numpy.polyfit`` on ``recs.RESIDUAL_X`` and the units' Δ), so the
        record states the fit's slope and not some other number both copies agree on."""
        doc = self._record(world, monkeypatch, form=form)
        entry = doc["primary"]["population_density"]
        assert entry["residual"] == doc["evaluation"]["population_residual"]
        assert entry["statistic"] is not None
        assert entry["statistic"] == entry["residual"]["beta"]
        assert entry["residual"]["reading"] == "no_residual_shown"
        assert doc["reading"]["carrier"] == form
        if form == "period":
            # The producer's own form: evaluate_period's keys, not the central evaluation's.
            assert "network_keep" in doc["evaluation"]
            assert "network_mmd2" not in doc["evaluation"]
            units = sorted(recs.RESIDUAL_X)
            x = [recs.RESIDUAL_X[u] for u in units]
            y = [-0.4 + 0.1 * recs.RESIDUAL_X[u] + recs.RESIDUAL_NOISE[u] for u in units]
            assert entry["statistic"] == pytest.approx(np.polyfit(x, y, 1)[0], rel=1e-9)
        assert mso.battery_record_failures(doc, registered=world.registered) == []
        mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize("form", ["central", "period"])
    def test_a_beta_other_than_the_slope_is_refused_on_either_form(
        self, world: World, monkeypatch: pytest.MonkeyPatch, form: str
    ) -> None:
        """The residual block's β̂ and §6.9.2's slope read one fit, so a slope changed in the entry
        alone is refused on the period form as on the central one: one failure, the beta check's.
        Mirror: ``test_the_unchanged_record_passes`` on the same form. Through the driver too."""
        self._record(world, monkeypatch, form=form)
        world.edit(
            "battery",
            lambda d: d["primary"]["population_density"].update(
                statistic=d["primary"]["population_density"]["statistic"] * 2.0
            ),
        )
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        assert doc["reading"]["carrier"] == form
        failures = mso.battery_record_failures(doc, registered=world.registered)
        assert len(failures) == 1, failures
        assert len(mso.residual_record_failures(doc, mso._parse_battery(doc))) == 1
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_a_demoted_section_6_9_2_carries_no_block_and_is_not_audited(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Under the default K §6.9.2 is demoted: its entry carries no verdict and no block, and no
        Outcome-9 attribution can read one, so its evaluation's block, broken here, is not
        audited. Mirror: ``test_one_change_is_refused[a_residual_not_finite]``, the same change
        with §6.9.2 kept."""
        doc = _battery(world, monkeypatch)
        assert "residual" not in doc["primary"]["population_density"]
        world.edit("battery", lambda d: d["evaluation"]["population_residual"].update(n=None))
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        assert mso.battery_record_failures(doc, registered=world.registered) == []
        mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize("name", sorted(_RESIDUAL_ONE_CHANGE))
    def test_one_change_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        self._record(world, monkeypatch)
        world.edit("battery", _RESIDUAL_ONE_CHANGE[name])
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        failures = mso.battery_record_failures(doc, registered=world.registered)
        assert len(failures) == 1, failures
        assert len(mso.residual_record_failures(doc, mso._parse_battery(doc))) == 1
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    @pytest.mark.parametrize("attribution", ["outcome_9", "rule_4"])
    @pytest.mark.parametrize("tamper", ["a_reading_its_interval_does_not_give", "not_estimable"])
    def test_an_outcome_9_attribution_refuses_a_block_it_cannot_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch, tamper: str, attribution: str
    ) -> None:
        """The reader's own refusals, through the composer: for Outcome 9, a block whose reading
        is not the one its interval and Δ̄ give, and a block with no estimate (rule 2 reads §6.9.2
        consistent, so its fit has one). Both pass the record's audit, which does not re-derive the
        reading, and is not owed numbers where the reading is not estimable. Mirror: the same
        record under rule 4, whose reading is not read, composes."""
        block = _BLOCKS["no_residual_shown"]()
        if tamper == "not_estimable":
            # As the writer writes a fit with no interval, and so with no slope to compare.
            block = {
                **dict.fromkeys(block),
                "radius_km": block["radius_km"],
                "confidence": block["confidence"],
                "reading": "not_estimable",
                "not_estimable": pd_.NO_FIT,
            }
        else:
            low, high = block["residual_interval"]
            assert low < 0.0 < high
            block = {**block, "reading": "substantial"}
        _with_residual(world, monkeypatch, block, _RULE_2 if attribution == "outcome_9" else {})
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        assert mso.battery_record_failures(doc, registered=world.registered) == []
        if attribution == "rule_4":
            battery = mso.compose_outcome_report(world.inputs())["battery_attribution"]
            assert battery["residual_fraction"]["why"] == FRACTION_NOT_ESTIMABLE
            return
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


#: One change to the battery's record, each found by one of its audits and no other
#: (:func:`mso.battery_record_failures`), on the default world's record: K's default battery keys
#: (§6.9.2 and §6.9.9 demoted, no fallback), every verdict not supported, no dataset failed.
_BATTERY_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "not_a_real_run": lambda d: d.update(synthetic_stand_in=True),
    "no_phase1_verdict": lambda d: d.pop("phase1_verdict"),
    "exploratory": lambda d: d["provenance"].update(exploratory_reason="a trial"),
    "no_provenance": lambda d: d.pop("provenance"),
    "another_schema": lambda d: d.update(schema_version=br.SCHEMA_VERSION + 1),
    "another_control": lambda d: d.update(control_id="§6.9 battery (synthetic)"),
    "another_span": lambda d: d["span"].update(first_day="2001-01-01"),
    "another_registry": lambda d: d["registry"].update(sha256="0" * 64),
    "an_echo_of_another_joint_rate": lambda d: d["registered"].update(
        joint_false_positive_rate=0.05
    ),
    "an_echo_of_another_fallback": lambda d: d["registered"].update(fallback_adopted=True),
    "an_echo_of_other_survivors": lambda d: d["registered"]["surviving_tests"].append("§6.9.2"),
    "a_verdict_not_a_coordinate": lambda d: d["primary"]["device_family"]["verdicts"].update(
        {"0.05": "maybe"}
    ),
    "an_entry_of_another_section": lambda d: d["primary"]["device_family"].update(section="§6.9.3"),
    "an_entry_missing": lambda d: d["primary"].pop("event_category"),
    "a_verdict_beside_a_demotion": lambda d: d["primary"]["device_family"].update(demoted="x"),
    "a_demotion_with_no_reason": lambda d: d["primary"]["population_density"].update(demoted=" "),
    "a_verdict_read_as_demoted": lambda d: d["primary"]["device_family"]["verdicts"].update(
        {"0.05": "demoted"}
    ),
    # Its evaluation reads the same, so only the entry's parse can find it: a test with no reading
    # is one a failed dataset demoted (§10), which carries no verdict and gives its reason.
    "a_verdict_read_as_no_reading": lambda d: (
        d["primary"]["device_family"]["verdicts"].update({"0.05": "no_reading"}),
        d["evaluation"]["levels"]["0.05"].update(device_family="no_reading"),
    ),
    "a_verdict_at_a_level_k_did_not_adopt": lambda d: d["primary"]["device_family"][
        "verdicts"
    ].update({"0.0125": "not_supported"}),
    "timing_underpowered": lambda d: (
        d["primary"]["timing_archive"]["verdicts"].update({"0.05": "underpowered"}),
        d["evaluation"]["levels"]["0.05"].update(timing_archive="underpowered"),
    ),
    "an_entry_against_its_evaluation": lambda d: d["evaluation"]["levels"]["0.05"].update(
        device_family="consistent"
    ),
    "a_surviving_test_demoted_with_no_cause": lambda d: d["primary"]["device_family"].update(
        verdicts=None, demoted="§10: the locked egg-host file failed (§11)"
    ),
    # Written as an entry with a verdict is (since battery_run.SCHEMA_VERSION 2): with its slope and
    # §7.7's residual block, both the evaluation's, so only the demotion's audit finds it.
    "a_k_demoted_test_with_a_verdict": lambda d: d["primary"]["population_density"].update(
        verdicts={"0.05": "not_supported"},
        demoted=None,
        statistic=d["evaluation"]["population_slope"],
        residual=d["evaluation"]["population_residual"],
    ),
    "the_mask_test_read_where_k_demoted_it": lambda d: d["mask_family"].update(
        verdict="not_supported", demoted=None
    ),
    "the_mask_test_undefined_unstated": lambda d: d["mask_family"].update(
        undefined="no event holds a read pair of one class"
    ),
    "a_failed_dataset_the_entries_ignore": lambda d: d["inputs"]["auxiliary_failures"].update(
        raster="fails its sha256"
    ),
    "failures_not_by_dataset": lambda d: d["inputs"].update(auxiliary_failures=["raster"]),
    "a_stranger_dataset": lambda d: d["inputs"]["auxiliary_failures"].update(stranger="x"),
    "the_reading_against_its_phase3_block": lambda d: d["phase3_record"].update(
        carrying_half="flip"
    ),
    "a_phase3_record_named_by_no_sha": lambda d: d["phase3_record"].update(sha256="x" * 64),
    "the_mask_demoted_with_no_reason": lambda d: d["mask_family"].update(demoted=None),
    "the_mask_verdict_not_a_family": lambda d: d["mask_family"].update(verdict="maybe"),
    # §6.9.9's pairs left out for an egg of zero variance (amendment 2026-12-06, eighth entry).
    "the_mask_pairs_left_out_unstated": lambda d: d["mask_family"].update(pairs_left_out=None),
    "the_mask_pairs_left_out_not_a_count": lambda d: d["mask_family"].update(pairs_left_out=-1),
    # §6.9.5's and §6.9.6's entries, which §12.1's ledger reads (the owner's decision, 2026-12-06).
    "an_exploratory_section_missing": lambda d: d["exploratory"].pop("§6.9.6"),
    "an_exploratory_section_the_run_does_not_write": lambda d: d["exploratory"].update(
        {"§6.9.7": {"reading": br.EXPLORATORY_READING, "refused": "not built"}}
    ),
    "an_exploratory_section_read_elsewhere": lambda d: d["exploratory"]["§6.9.5"].update(
        reading="Test A's period tiles"
    ),
    "a_section_refused_beside_its_result": lambda d: d["exploratory"]["§6.9.6"].update(
        refused="no events"
    ),
    "a_section_refused_with_no_reason": lambda d: d["exploratory"].update(
        {"§6.9.5": {"reading": br.EXPLORATORY_READING, "refused": " "}}
    ),
    "a_section_with_neither_result_nor_reason": lambda d: d["exploratory"]["§6.9.6"].pop("result"),
    "a_day_of_week_scheme_missing": lambda d: d["exploratory"]["§6.9.5"]["schemes"].pop(
        "seven_way"
    ),
    "a_scheme_read_under_another_name": lambda d: d["exploratory"]["§6.9.5"]["schemes"][
        "seven_way"
    ].update(scheme="weekday_weekend"),
    "a_contrast_not_a_number": lambda d: d["exploratory"]["§6.9.5"]["schemes"][
        "weekday_weekend"
    ].update(weekday_weekend_difference="0.5"),
    # The ledger enters the contrast once and each scheme's strata (the owner's decision of
    # 2026-12-06, fifth entry, item 1); a record it would misread is refused as the battery's.
    "a_stratum_not_a_number": lambda d: d["exploratory"]["§6.9.5"]["schemes"]["seven_way"][
        "strata"
    ][2].update(mmd_squared="0.15625"),
    "a_stratum_of_another_name": lambda d: d["exploratory"]["§6.9.5"]["schemes"]["seven_way"][
        "strata"
    ][0].update(name="Monday"),
    "a_seven_way_contrast_of_its_own": lambda d: d["exploratory"]["§6.9.5"]["schemes"][
        "seven_way"
    ].update(weekday_weekend_difference=-0.125),
    "weekday_weekend_strata_not_the_contrasts": lambda d: d["exploratory"]["§6.9.5"]["schemes"][
        "weekday_weekend"
    ]["strata"][0].update(mmd_squared=0.625),
    "a_band_share_not_a_number": lambda d: d["exploratory"]["§6.9.6"]["result"]["bands"][0].update(
        share_difference=True
    ),
}


def _the_other(value: str, pair: tuple[str, str]) -> str:
    return pair[1] if value == pair[0] else pair[0]


#: Changes found by the composer's ties of the record to the other inputs, by the source refusing.
_BATTERY_TIES: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    "another_phase3_record": (
        "battery",
        lambda d: d["phase3_record"].update(sha256="2" * 64),
    ),
    "another_half": (
        "battery",
        lambda d: [
            block.update(carrying_half=_the_other(block["carrying_half"], ("keep", "flip")))
            for block in (d["reading"], d["phase3_record"])
        ],
    ),
    "another_carrier": (
        "battery",
        lambda d: [
            block.update(carrier=_the_other(block["carrier"], ("central", "period")))
            for block in (d["reading"], d["phase3_record"])
        ],
    ),
    "another_phase5_record": (
        "battery",
        lambda d: d["phase5_record"].update(sha256="3" * 64),
    ),
    "another_phase5_carrier": (
        "battery",
        lambda d: d["phase5_record"].update(
            carrier=_the_other(d["phase5_record"]["carrier"], ("central", "period"))
        ),
    ),
    "another_phase1_verdict": (
        "inputs",
        lambda d: d["phase1_verdict"].update(sha256="4" * 64),
    ),
    "another_commit": ("inputs", lambda d: d["phase1_verdict"].update(git_commit="5" * 40)),
    "an_unclean_tree": (
        "inputs",
        lambda d: d["provenance"]["import_manifest"].update(clean=False),
    ),
}

#: One change to the battery record's §10 integrity checks (``inputs.auxiliary``), each found by
#: :func:`mso.battery_manifest_failures` alone, on the default world's record: every dataset
#: checked against the world's R manifest (:data:`recs.AUXILIARY_FROZEN`) and passed. Each is one
#: failure, but a run checked against another manifest, which is one for each of the five datasets.
_FOREIGN = "f" * 64
_BATTERY_CHECKS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "every_check_against_a_foreign_manifest": lambda d: [
        check.update(frozen=_FOREIGN, sha256=_FOREIGN)
        for check in d["inputs"]["auxiliary"].values()
    ],
    "a_pass_whose_bytes_are_not_rs": lambda d: d["inputs"]["auxiliary"]["egghosts"].update(
        sha256="e" * 64
    ),
    "a_failure_the_failures_leave_out": lambda d: d["inputs"]["auxiliary"]["raster"].update(
        sha256="e" * 64, failure="fails its hash: its SHA-256 is not the frozen one"
    ),
    "the_egg_host_file_unchecked": lambda d: d["inputs"]["auxiliary"].pop("egghosts"),
    "one_coding_sheet_unchecked": lambda d: d["inputs"]["auxiliary"].pop("event_category_first"),
    "a_stranger_checked": lambda d: d["inputs"]["auxiliary"].update(
        stranger=d["inputs"]["auxiliary"]["raster"]
    ),
}


class TestTheBatteryRecordIsCheckedAgainstR:
    """Round 8, S4. Oracle: ``configs/auxiliary_manifest.yaml`` is "committed at R … never after"
    (:mod:`gcpsig.alternatives.auxiliary`), and the record's §10 demotions are re-derived from its
    own failures (:func:`mso.battery_record_failures`), which are §10's only where its checks were
    against R's frozen hashes. Until 2026-12-08 the composer read no check's frozen hash, so a run
    handed another manifest (``--auxiliary-manifest``) passed its audit with demotions it never
    made."""

    @pytest.mark.parametrize("name", sorted(_BATTERY_CHECKS))
    def test_a_check_that_was_not_r_s_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        _battery(world, monkeypatch)
        world.edit("battery", _BATTERY_CHECKS[name])
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        assert mso.battery_record_failures(doc, registered=world.registered) == []
        surviving = world.registered.battery.surviving_tests
        found = mso.battery_manifest_failures(doc, recs.AUXILIARY_FROZEN, surviving_tests=surviving)
        foreign = name == "every_check_against_a_foreign_manifest"
        assert len(found) == (len(aux.DATASETS) if foreign else 1)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"

    def test_the_world_s_record_checked_against_r_composes(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The control: the same record unchanged is read."""
        _battery(world, monkeypatch)
        assert mso.compose_outcome_report(world.inputs())["battery_attribution"] is not None

    def test_a_manifest_that_is_not_r_s_blob_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """The checkout's manifest, edited after R (here a comment added, every value the same),
        is not R's, and the record cannot be held to it."""
        _battery(world, monkeypatch)
        edited = tmp_path / "auxiliary_manifest.yaml"
        edited.write_text("# edited\n" + recs.auxiliary_manifest_text(), encoding="utf-8")
        assert aux.read_manifest(edited) == recs.AUXILIARY_FROZEN
        monkeypatch.setattr(aux, "DEFAULT_MANIFEST_PATH", edited)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"


class TestTheBatteryRecordsGuards:
    """Each guard through the composer's entry points (``compose_outcome_report``,
    :func:`mso.battery_record_failures`, and ``scripts/study1_outcome.py``'s main). Mirror: the
    unchanged record's report, in ``TestTheBatteryAttribution``."""

    def test_the_unchanged_record_passes_every_audit(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        doc = _battery(world, monkeypatch)
        assert mso.battery_record_failures(doc, registered=world.registered) == []
        mso.compose_outcome_report(world.inputs())

    @pytest.mark.parametrize("name", sorted(_BATTERY_ONE_CHANGE))
    def test_one_change_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        _battery(world, monkeypatch)
        world.edit("battery", _BATTERY_ONE_CHANGE[name])
        assert world.battery is not None
        doc = json.loads(world.battery.read_text(encoding="utf-8"))
        assert len(mso.battery_record_failures(doc, registered=world.registered)) == 1
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source in {"battery", "inputs"}

    @pytest.mark.parametrize("name", sorted(_BATTERY_TIES))
    def test_a_record_not_tied_to_the_runs_given_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        source, change = _BATTERY_TIES[name]
        _battery(world, monkeypatch)
        world.edit("battery", change)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == source

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(_BATTERY_ONE_CHANGE["a_k_demoted_test_with_a_verdict"], id="audit"),
            pytest.param(_BATTERY_TIES["another_phase3_record"][1], id="tie"),
            pytest.param(_BATTERY_TIES["another_commit"][1], id="commit"),
            pytest.param(
                _BATTERY_ONE_CHANGE["a_seven_way_contrast_of_its_own"], id="day-of-week-contrast"
            ),
        ],
    )
    def test_the_driver_refuses_a_record_it_cannot_read(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        change: Callable[[dict[str, Any]], Any],
    ) -> None:
        _battery(world, monkeypatch)
        world.edit("battery", change)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_a_phase3_record_rewritten_after_the_run_unties_it(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The record names the Phase-3 record it stratified by sha256: the same record written
        again in other bytes, which every audit of Phase 3 reads alike, is not the one it read."""
        _battery(world, monkeypatch)
        before = world.phase3.read_bytes()
        world.phase3.write_text(json.dumps(json.loads(before), indent=3))
        assert world.phase3.read_bytes() != before
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"


# ------------------------------------------------------- K's battery-test demotions (§10)

#: The default K's demotions file, typed by hand from the gate's keys (§10: §6.9.2 short of its
#: §9.4 power, under §9.4's battery verdict's key for it; §6.9.9 by its validation).
_DEFAULT_K_TESTS: dict[str, dict[str, list[str]]] = {
    "§6.9.2": {
        "demoted_by": [f"{battery_test_key('§6.9.2')}"],
        "reasons": [f"{battery_test_key('§6.9.2')} failed"],
    },
    "§6.9.9": {
        "demoted_by": [MASK_FAMILY_VALIDATION_CONTROL_ID],
        "reasons": [f"{MASK_FAMILY_VALIDATION_CONTROL_ID} failed"],
    },
}


def _without(tests: Mapping[str, Any], section: str) -> dict[str, Any]:
    return {k: v for k, v in tests.items() if k != section}


#: K's demotions file changed against K's registered.yaml (default surviving tests §6.9.1, §6.9.3,
#: §6.9.4), each change one of the two directions the gate's survivors check refuses at K.
_K_DISAGREES: dict[str, Callable[[], tuple[dict[str, Any], dict[str, Any]]]] = {
    "a_test_k_keeps_demoted": lambda: (
        {**Gate().demoted_tests, "§6.9.1": (battery_test_key("§6.9.1"),)},
        {**Gate().demoted_test_reasons, "§6.9.1": ("§6.9.1 short of its power",)},
    ),
    "a_test_k_demotes_not_demoted": lambda: (
        _without(Gate().demoted_tests, "§6.9.2"),
        _without(Gate().demoted_test_reasons, "§6.9.2"),
    ),
    "section_6_9_9_k_demotes_not_demoted": lambda: (
        _without(Gate().demoted_tests, "§6.9.9"),
        _without(Gate().demoted_test_reasons, "§6.9.9"),
    ),
}


class TestKsBatteryTestDemotions:
    """The primary battery tests the lock-in gate demoted at K, read from K's demotions file
    (form 2, ``LockInVerdict.demoted_tests``): reported with the gate's keys and reasons, each a
    §12.1 ledger entry, and refused where K's two readings of them disagree. Oracles: for what is
    reported, the file as typed here by hand (:data:`_DEFAULT_K_TESTS`); for what is refused, the
    gate's own rule at K (its survivors check): a primary test is demoted in the file exactly when
    K's registered.yaml leaves it out of the battery's surviving tests. The battery record's
    demotions by K are held to those surviving tests by its own audit
    (``TestTheBatteryRecordsGuards``), so a record whose demotions the file does not hold is
    refused here too."""

    def test_the_report_states_them_and_the_ledger_counts_them(self, world: World) -> None:
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["battery_test_demotions"] == _DEFAULT_K_TESTS
        by_key = {e["key"]: e for e in written["ledger"]["entries"]}
        for section, read in _DEFAULT_K_TESTS.items():
            entry = by_key[f"test_{section.removeprefix('§')}"]
            assert entry["category"] == "a primary battery test §10 demotes to exploratory"
            assert entry["demoted_by"] == read["demoted_by"]
            assert (entry["state"], entry["p_value"]) == ("reported", None)
        assert written["ledger"]["unread_sources"] == []

    def test_none_demoted_reports_none(self, world: World) -> None:
        """K kept all five: the file demotes nothing, and nothing is reported or entered. Mirror of
        the default K's two."""
        _k(world, surviving_tests=BATTERY_PRIMARY_TESTS)
        report = mso.compose_outcome_report(world.inputs())
        assert report["battery_test_demotions"] == {}
        assert not [e for e in report["ledger"]["entries"] if e["key"].startswith("test_")]
        assert report["ledger"]["count_is_complete"] is True

    @pytest.mark.parametrize("record", [False, True], ids=["no-record", "with-record"])
    @pytest.mark.parametrize("name", sorted(_K_DISAGREES))
    def test_a_file_k_s_surviving_tests_disagree_with_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str, record: bool
    ) -> None:
        """With the battery record given, the record reads the test as K's registered.yaml has it
        (its audit holds it there), so the file and the record disagree: a test the file demotes
        that the record reads engaged, or one the record reads demoted by K that the file does not
        demote. Through the composer and the driver (exit 1, nothing written)."""
        if record:
            _battery(world, monkeypatch)
        world.write_tests(*_K_DISAGREES[name]())
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "lock_in"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_a_record_demoting_for_another_cause_than_the_files_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """K kept §6.9.2, and the record demotes it for a failed raster alone (§10's dataset
        bullet), not as K demoted it. A file demoting §6.9.2 is then not K's. Mirror: the file
        as K's surviving tests give it composes, with the record's demotion read by §7.7."""
        _k(world, surviving_tests=("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"))
        doc = _battery(world, monkeypatch, auxiliary_failures={"raster": "fails its sha256"})
        assert doc["primary"]["population_density"]["demoted"].startswith("§10: ")
        mso.compose_outcome_report(world.inputs())
        tests, reasons = _k_demotions(("§6.9.1", "§6.9.3", "§6.9.4"))
        world.write_tests(tests, reasons)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "lock_in"

    def test_a_record_not_of_the_gates_form_is_refused(self, world: World) -> None:
        """A demoted test whose reasons are not one a key: the gate never writes one, and the
        file's reader refuses it, so it is given here as the object."""
        gate = Gate(demoted_test_reasons=_without(Gate().demoted_test_reasons, "§6.9.9"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs(gate=gate))
        assert refused.value.source == "lock_in"


def _phase5_null(world: World) -> None:
    """Phase 5's carrying reading in the clean-null zone, its zone written to match: p at or over
    0.20 and its interval holding zero (§7.1), so it reads null (Outcome 6's Phase 5)."""
    world.edit(
        "phase5",
        lambda d: _carried(d["primary"], 2500 / (_REGISTERED_B + 1), interval=[-1.0, 1.0]),
    )


def _set_base(world: World, monkeypatch: pytest.MonkeyPatch, outcome: int) -> None:
    """Write ``outcome``'s §7.4 conjuncts to the records the composer and the driver read; the
    default world reads Outcome 2 (all three tests clean null)."""
    if outcome in (1, 4, 6):
        # A rejection in the correlation locus, the gate survived (§7.7 hands 1 / 4 / 6 to Phase
        # 5): Phase 5 relational with Phase 4 enriched (1) or not (4, the tree's partial leaf,
        # amendment 2026-09-18, third entry), or Phase 5 null (6).
        _rejecting_with(world, monkeypatch)
        if outcome == 6:
            _phase5_null(world)
        else:
            _phase5_relational(world)
        if outcome == 1:
            _enriched(world)
    elif outcome == 8:
        # Test A null while Phase 5 is relational, Phase 4 not enriched.
        _phase5_relational(world)
    elif outcome == 12:
        _base_12(world, monkeypatch)
    elif outcome == 7:
        # A rejection the §6.8.6 gate triggers on (§7.7, "genuineness first").
        _rejecting_with(world, monkeypatch, gate="triggered")
    else:
        assert outcome == 2


class TestABatteryRecordNotGiven:
    """The owner's decision of 2026-12-06 (fifth entry, item 2): with no battery record given,
    §12.1's ledger lists the battery's archive run unread only where the composed outcome engages
    the battery, a base Outcome 1, 4, 6 or 12 (§6.9.1–§6.9.4) or 8 (§6.9.9), as §7.7's rule 4
    engages them; elsewhere no record is owed and the count stays complete. Oracle: that list,
    typed here; the report's attribution is not run exactly there (``battery_attribution_report``
    reads the same predicate). Through ``compose_outcome_report`` and
    ``scripts/study1_outcome.py``'s main, each on the records the world writes."""

    @pytest.mark.parametrize(
        ("outcome", "owed"),
        [(1, True), (4, True), (6, True), (8, True), (12, True), (2, False), (7, False)],
    )
    def test_the_run_is_unread_exactly_where_the_outcome_engages_the_battery(
        self, world: World, monkeypatch: pytest.MonkeyPatch, outcome: int, owed: bool
    ) -> None:
        _set_base(world, monkeypatch, outcome)
        composed = mso.compose_outcome_report(world.inputs())
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        for report in (composed, written):
            assert report["outcome"]["outcome"] == outcome
            assert report["outcome"]["standing"] == LockInStanding.CONFIRMATORY.value
            ledger = report["ledger"]
            assert ledger["unread_sources"] == ([UNREAD_BATTERY_RUN] if owed else [])
            assert ledger["count_is_complete"] is (not owed)
            status = report["battery_attribution"]["status"]
            assert status == ("not_run" if owed else "not_applicable")

    def test_a_record_given_reads_the_run(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Mirror of the engaged cases: Outcome 1 with the battery's record given, the count is
        complete."""
        _set_base(world, monkeypatch, 1)
        _battery(world, monkeypatch)
        composed = mso.compose_outcome_report(world.inputs())
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        for report in (composed, written):
            assert report["outcome"]["outcome"] == 1
            assert report["ledger"]["unread_sources"] == []
            assert report["ledger"]["count_is_complete"] is True


#: §10's reasons the record writes for a failed dataset (``aux.demotions``), typed by hand.
_RASTER_FAILED = "§10: the GPW population raster fails its sha256 (§11)"
_EGGHOSTS_FAILED = "§10: the locked egg-host file fails its sha256 (§11)"
_K = "§9.4: not among K's surviving tests (registered.yaml battery)"


class TestTheBatteryRecordsLedgerEntries:
    """What §12.1's ledger reads from the battery's archive record (the owner's decision of
    2026-12-06). A primary test the run left out enters as a demoted test does, with the reason its
    record states and no statistic, in all three cases: K demoted it, §6.9.9 reads "not evaluable"
    (amendment 2026-12-06, first entry), its auxiliary dataset failed (§10). §6.9.5 enters the
    weekday/weekend contrast once and each scheme's per-stratum MMD², two and seven, named by
    scheme and stratum (the owner's decision of 2026-12-06, fifth entry, item 1); §6.9.6 each
    band's share difference; neither with a p. Oracles: the records built by hand
    (``recs.battery_exploratory``'s numbers, typed in :data:`recs.BATTERY_DAY_OF_WEEK`,
    :data:`recs.BATTERY_STRATA` and :data:`recs.BATTERY_BAND_SHARES`, and typed again below; the
    reasons typed above), read through ``compose_outcome_report`` and ``scripts/study1_outcome.py``'s
    main."""

    @staticmethod
    def _ledgers(world: World) -> tuple[dict[str, Any], dict[str, Any]]:
        """The ledger as the composer returns it and as the driver writes it."""
        composed = mso.compose_outcome_report(world.inputs())["ledger"]
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())["ledger"]
        return composed, written

    def test_section_6_9_5_under_both_schemes_and_6_9_6_are_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Mirror: with no record both are not run (``TestComposeOutcomeReport``)."""
        _battery(world, monkeypatch)
        for ledger in self._ledgers(world):
            by_key = {e["key"]: e for e in ledger["entries"]}
            for key in ("day_of_week", "spectral_band"):
                entry = by_key[key]
                assert (entry["state"], entry["p_value"]) == ("reported", None)
                assert entry["no_p_value"] == NO_P_EXPLORATORY_BATTERY
            days = [(s["name"], s["value"]) for s in by_key["day_of_week"]["statistics"]]
            assert days == [
                ("weekday/weekend contrast (MMD² difference)", 0.5),
                ("weekday_weekend: weekday MMD²", 0.75),
                ("weekday_weekend: weekend MMD²", 0.25),
                ("seven_way: Mon MMD²", 0.03125),
                ("seven_way: Tue MMD²", 0.09375),
                ("seven_way: Wed MMD²", 0.15625),
                ("seven_way: Thu MMD²", 0.21875),
                ("seven_way: Fri MMD²", 0.28125),
                ("seven_way: Sat MMD²", 0.34375),
                ("seven_way: Sun MMD²", 0.40625),
            ]
            bands = {s["name"]: s["value"] for s in by_key["spectral_band"]["statistics"]}
            assert bands == {
                "low band share difference": 0.0625,
                "mid band share difference": -0.1875,
                "high band share difference": 0.125,
            }

    @pytest.mark.parametrize(
        ("refused", "key", "other"),
        [
            ("day_of_week_refused", "day_of_week", "spectral_band"),
            ("spectral_band_refused", "spectral_band", "day_of_week"),
        ],
    )
    def test_a_section_the_run_refused_is_not_run_with_its_reason(
        self, world: World, monkeypatch: pytest.MonkeyPatch, refused: str, key: str, other: str
    ) -> None:
        """The run writes a section its function refuses with the reason and no result
        (``battery_run.exploratory_entries``); the entry is not run, saying so. Mirror: the
        other section, which the run read, is reported."""
        why = "no headline event has a window"
        _battery(world, monkeypatch, exploratory=recs.battery_exploratory(**{refused: why}))
        for ledger in self._ledgers(world):
            by_key = {e["key"]: e for e in ledger["entries"]}
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == (
                "Not run: the battery's archive run refused it: no headline event has a window"
            )
            assert by_key[other]["state"] == EntryState.REPORTED.value

    @pytest.mark.parametrize(
        ("surviving", "record", "rows"),
        [
            pytest.param(
                _K_SURVIVING,
                {},
                {"§6.9.2": (True, [_K]), "§6.9.9": (True, [_K])},
                id="k-demoted",
            ),
            pytest.param(
                (*_K_SURVIVING, "§6.9.9"),
                {"mask": None},
                {"§6.9.2": (True, [_K]), "§6.9.9": (False, [br.UNDEFINED_READING])},
                id="not-evaluable",
            ),
            pytest.param(
                BATTERY_PRIMARY_TESTS,
                {"auxiliary_failures": {"raster": "fails its sha256"}},
                {"§6.9.2": (False, [_RASTER_FAILED])},
                id="failed-dataset",
            ),
            pytest.param(
                BATTERY_PRIMARY_TESTS,
                {"auxiliary_failures": {"egghosts": "fails its sha256"}},
                {s: (False, [_EGGHOSTS_FAILED]) for s in ("§6.9.1", "§6.9.2", "§6.9.9")},
                id="failed-dataset-three-readers",
            ),
            pytest.param(
                _K_SURVIVING,
                {"auxiliary_failures": {"raster": "fails its sha256"}},
                {"§6.9.2": (True, [f"{_K}; {_RASTER_FAILED}"]), "§6.9.9": (True, [_K])},
                id="k-and-a-failed-dataset",
            ),
            pytest.param(BATTERY_PRIMARY_TESTS, {}, {}, id="none-left-out"),
        ],
    )
    def test_a_test_the_run_left_out_is_an_entry_with_the_record_s_reason(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        surviving: tuple[str, ...],
        record: dict[str, Any],
        rows: dict[str, tuple[bool, list[str]]],
    ) -> None:
        """Each primary test the record leaves without a verdict is one entry, in section order
        after the document's eleven: the gate's keys where K demoted it (``True``), none where the
        run alone left it out, and the record's reason as it states it. Mirror:
        ``none-left-out``."""
        _k(world, surviving_tests=surviving)
        _battery(world, monkeypatch, **record)
        keys = {s: v["demoted_by"] for s, v in _DEFAULT_K_TESTS.items()}
        for ledger in self._ledgers(world):
            entries = [e for e in ledger["entries"] if e["key"].startswith("test_")]
            assert [e["key"] for e in entries] == [f"test_{s.removeprefix('§')}" for s in rows]
            for entry, (section, (by_k, reasons)) in zip(entries, rows.items(), strict=True):
                assert entry["category"] == "a primary battery test §10 demotes to exploratory"
                assert (entry["state"], entry["p_value"], entry["statistics"]) == (
                    "reported",
                    None,
                    [],
                )
                assert entry["demoted_by"] == (keys[section] if by_k else [])
                assert entry["reasons"] == reasons
                assert entry["no_p_value"] == (NO_P_DEMOTED_TEST if by_k else NO_P_LEFT_OUT_TEST)
            assert ledger["total_entry_count"] == 11 + len(rows)
            assert ledger["count_is_complete"] is True


class TestKsPhaseDemotions:
    """The phases the lock-in gate demoted at K, read from K's demotions file (form 3,
    ``LockInVerdict.demoted_phases``): §10's first bullet, "A demoted phase is reported
    descriptively rather than inferentially, in its own tables, with the failure stated beside
    it; its tests are not ledger entries", and for Phase 4 its bullet on Phase 4's null. Oracles:
    the file as written here by hand, and §10's words. Through ``scripts/study1_outcome.py``'s main
    (the file) and ``compose_outcome_report`` (an object the writer refuses)."""

    P5 = "§6.8.1.phase5"
    P4 = "phase4_enrichment_control.type_i"

    def _demote(self, world: World, phase: str, key: str, outcomes: tuple[int, ...]) -> Gate:
        gate = Gate(
            demoted=dict.fromkeys(outcomes, (key,)),
            demoted_phases={phase: (key,)},
            demoted_phase_reasons={phase: (f"{key} failed",)},
        )
        world.write_gate(gate)
        return gate

    @pytest.mark.parametrize(
        ("phase", "key", "outcomes"),
        [("Phase 5", P5, (1, 4, 6, 8)), ("Phase 4", P4, (1, 4, 5, 13))],
        ids=["phase-5", "phase-4"],
    )
    def test_the_report_states_the_phase_with_the_failure_beside_it(
        self, world: World, phase: str, key: str, outcomes: tuple[int, ...]
    ) -> None:
        unphased = Gate(demoted=dict.fromkeys(outcomes, (key,)))
        ledger = mso.compose_outcome_report(world.inputs(gate=unphased))["ledger"]
        self._demote(world, phase, key, outcomes)
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        stated = written["phase_demotions"]
        assert list(stated) == [phase]
        assert stated[phase]["demoted_by"] == [key]
        assert stated[phase]["reasons"] == [f"{key} failed"]
        assert stated[phase]["reported_as"] == mso.PHASE_DEMOTION_REPORTING
        assert ("caveat" in stated[phase]) is (phase == "Phase 4")
        # Its tests are not ledger entries, so the phase adds none: the ledger is the one its row's
        # outcome demotions alone give.
        assert written["ledger"] == json.loads(json.dumps(ledger))

    def test_none_demoted_reports_none(self, world: World) -> None:
        """Mirror: the default K demotes no phase."""
        report = mso.compose_outcome_report(world.inputs())
        assert report["phase_demotions"] == {}

    @pytest.mark.parametrize(
        ("phases", "reasons"),
        [
            ({"Phase 5": ("§6.8.1.phase5",)}, {"Phase 5": ("r",)}),
            ({"Phase 3": ("x",)}, {"Phase 3": ("r",)}),
            ({"Phase 5": ("x",)}, {}),
        ],
        ids=["a-key-demoting-no-outcome", "phase-3", "no-reasons"],
    )
    def test_a_record_not_of_the_form_is_refused(
        self,
        world: World,
        phases: dict[str, tuple[str, ...]],
        reasons: dict[str, tuple[str, ...]],
    ) -> None:
        """The gate never writes one, and the file's reader refuses it, so it is given here as the
        object. Mirror: ``test_none_demoted_reports_none``."""
        gate = Gate(demoted={6: ("x",)}, demoted_phases=phases, demoted_phase_reasons=reasons)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs(gate=gate))
        assert refused.value.source == "lock_in"
        # The same gate with its phase of the form composes.
        good = Gate(
            demoted={6: ("x",)},
            demoted_phases={"Phase 5": ("x",)},
            demoted_phase_reasons={"Phase 5": ("x failed",)},
        )
        assert mso.compose_outcome_report(world.inputs(gate=good))["phase_demotions"]


# ---------------------------------------------------------- §6.6's day-of-year diagnostic

#: Main-set days on which no egg reports a second, as the archive's gaps leave them: one in the
#: baseline, one in §6.6's window (29 December – 4 January).
_DOY_UNREPORTED: tuple[date, ...] = (date(2003, 6, 1), date(2010, 12, 30))


def _main_set_day_statistics() -> tuple[DayStatistic, ...]:
    """A statistic for every main-set day, standing in for the archive's: a chi-square sum over
    the day's seconds, as the network z of a null day gives, and none on :data:`_DOY_UNREPORTED`."""
    first, last = MAIN_SET
    rng = np.random.default_rng(20261206)
    days, day = [], first
    while day <= last:
        if day in _DOY_UNREPORTED:
            days.append(DayStatistic(day, 0.0, 0))
        else:
            n = int(rng.integers(43_200, 86_401))
            days.append(DayStatistic(day, float(rng.chisquare(n)), n))
        day += timedelta(days=1)
    return tuple(days)


_DOY_DAYS = _main_set_day_statistics()


def _day_of_year(world: World, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run Phase 1's day-of-year step as the real run does, at R, on the world's Phase-1 verdict,
    the primary cleaning it names (the Phase-4 run's archive) and K's file as the world holds it,
    and give its record to the composer; return the record.

    The archive's day statistics stand in (:data:`_DOY_DAYS`; the Phase-1 driver's tests read a
    real archive): the stand-in checks it is asked for the main set's days of that archive. The
    record's import manifest is R's, as every world record's is (``recs.tie_manifest``)."""
    out = world.tmp / "day_of_year"
    shutil.rmtree(out, ignore_errors=True)
    archive = world.phase4_setup.archive

    def statistics(processed_dir: Path, first: date, last: date) -> tuple[DayStatistic, ...]:
        assert (Path(processed_dir), first, last) == (archive, *MAIN_SET)
        return _DOY_DAYS

    monkeypatch.setattr(phase1_run, "archive_day_statistics", statistics)
    # As its driver runs it: §11's hold stands in for the registered one.
    with released_with_the_failure_disclosed():
        phase1_run.day_of_year_diagnostic(
            archive,
            out,
            phase1_verdict=world.phase1,
            registered_path=world.registered_path,
            state=AFTER_K,
            git_head=world.repo.registration,
        )
    path = out / phase1_run.DAY_OF_YEAR_FILE
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    doc["import_manifest"] = recs.tie_manifest(world.repo.blobs)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True))
    world.day_of_year = path
    return doc


def _first_file(d: dict[str, Any]) -> None:
    files = d["import_manifest"]["files"]
    files[sorted(files)[0]] = "0" * 40


def _departure(**change: Any) -> Callable[[dict[str, Any]], None]:
    return lambda d: d["result"]["departure"].update(change)


def _bump(key: str, by: float) -> Callable[[dict[str, Any]], None]:
    def edit(d: dict[str, Any]) -> None:
        d["result"]["departure"][key] += by

    return edit


def _new_year_row(d: dict[str, Any]) -> None:
    row = next(r for r in d["result"]["calendar_profile"] if (r["month"], r["day"]) == (1, 1))
    row["mean_sq"] *= 1.01


def _interval_end(d: dict[str, Any]) -> None:
    d["result"]["departure"]["interval"][1] += 1e-9


def _interval_away(d: dict[str, Any]) -> None:
    """The ratio interval moved off its departure, the interval and its readings moved with it,
    so only the interval's holding its own estimate is wrong."""
    departure, unit = d["result"]["departure"], d["result"]["fixed_date_unit"]
    departure["ratio_interval"] = [end + 1.0 for end in departure["ratio_interval"]]
    departure["interval"] = [end / unit for end in departure["ratio_interval"]]
    interval = (departure["interval"][0], departure["interval"][1])
    departure["readings"] = {name: read_against(interval, tol) for name, tol in TOLERANCES.items()}


def _profile_swapped(d: dict[str, Any]) -> None:
    rows = d["result"]["calendar_profile"]
    rows[0], rows[1] = rows[1], rows[0]


def _unit_doubled(d: dict[str, Any]) -> None:
    """The record's unit changed and nothing else: its estimate is still the ratio's in K's."""
    d["result"]["fixed_date_unit"] *= 2


#: One change to the record on disk, each seen by exactly one guard, and the input the composer
#: names in refusing it: ``"inputs"`` for the checks across the inputs (:func:`commit_failures`),
#: ``"day_of_year"`` for the record's own audit (:func:`day_of_year_record_failures`).
_DOY_ONE_CHANGE: dict[str, tuple[Callable[[dict[str, Any]], Any], str]] = {
    "another_control": (lambda d: d.update(control_id="phase1_reproduction"), "day_of_year"),
    "released_on_another_verdict": (
        lambda d: d["phase1_verdict"].update(sha256="0" * 64),
        "inputs",
    ),
    "released_at_another_commit": (
        lambda d: d["phase1_verdict"].update(git_commit="f" * 40),
        "day_of_year",
    ),
    "written_at_another_commit": (lambda d: d.update(git_commit="f" * 40), "inputs"),
    "another_primary_cleaning": (
        lambda d: d["phase1_cleaning"]["primary"].update(record_sha256="0" * 64),
        "inputs",
    ),
    "naming_the_arms_cleaning": (
        lambda d: d["phase1_cleaning"].update(error_list=None),
        "day_of_year",
    ),
    "naming_no_cleaning": (lambda d: d.pop("phase1_cleaning"), "day_of_year"),
    "not_rs_code": (_first_file, "inputs"),
    "another_span": (lambda d: d["result"]["span"].update(first_day="1999-12-31"), "day_of_year"),
    "another_construction": (
        lambda d: d["result"]["construction"]["tolerances"].update(all_events_2026_09_23=0.2),
        "day_of_year",
    ),
    "deciding_something": (lambda d: d["result"].update(decides="Outcome 1"), "day_of_year"),
    "an_estimate_of_its_own": (_bump("estimate", 1e-3), "day_of_year"),
    "an_interval_of_its_own": (_interval_end, "day_of_year"),
    "an_interval_not_holding_its_departure": (_interval_away, "day_of_year"),
    "a_unit_not_ks": (_unit_doubled, "day_of_year"),
    "a_reading_of_its_own": (
        _departure(readings={"full_rule_2026_09_20": "beyond", "all_events_2026_09_23": "beyond"}),
        "day_of_year",
    ),
    "a_figure_not_finite": (_departure(standard_error=float("nan")), "day_of_year"),
    "a_side_of_one_day": (_departure(window_days=1), "day_of_year"),
    # A count JSON reads as a float: the profile's sums compare equal to it, so only the record's
    # own count check sees it.
    "a_count_not_whole": (
        lambda d: d["result"]["departure"].update(
            window_days=float(d["result"]["departure"]["window_days"])
        ),
        "day_of_year",
    ),
    "a_season_of_no_year": (
        lambda d: d["result"]["departure"]["by_season"].update(season=0.0),
        "day_of_year",
    ),
    "window_seconds_of_its_own": (_bump("window_seconds", 1), "day_of_year"),
    "a_profile_mean_of_its_own": (_new_year_row, "day_of_year"),
    "a_profile_out_of_order": (_profile_swapped, "day_of_year"),
    # Not a number at all: the ratio's sum could not be taken, so only the row check refuses it.
    "a_profile_mean_not_a_number": (
        lambda d: d["result"]["calendar_profile"][0].update(mean_sq="1.0"),
        "day_of_year",
    ),
    "a_profile_mean_not_finite": (
        lambda d: d["result"]["calendar_profile"][0].update(mean_sq=float("inf")),
        "day_of_year",
    ),
    "a_profile_row_of_other_fields": (
        lambda d: d["result"]["calendar_profile"][0].update(weekday="Sat"),
        "day_of_year",
    ),
    "unreported_days_not_a_list": (
        lambda d: d["result"].update(days_unreported=dict.fromkeys(d["result"]["days_unreported"])),
        "day_of_year",
    ),
    "a_profile_row_of_no_date": (
        lambda d: d["result"]["calendar_profile"][0].update(day=32),
        "day_of_year",
    ),
    "an_unreported_day_more": (
        lambda d: d["result"]["days_unreported"].insert(1, "2005-05-05"),
        "day_of_year",
    ),
    "an_unreported_day_of_the_tuning_set": (
        lambda d: d["result"]["days_unreported"].__setitem__(0, "1999-12-30"),
        "day_of_year",
    ),
}


def _normal(report: Mapping[str, Any]) -> dict[str, Any]:
    normal: dict[str, Any] = json.loads(json.dumps(mso._plain(dict(report))))
    return normal


class TestTheDayOfYearDiagnostic:
    """§6.6's day-of-year diagnostic, "a label-free Phase-1 profile" deciding nothing, read by the
    composer as an optional input beside §6.6 or reported not run (the owner's decision of
    2026-12-06, ``docs/preregistration_design_notes.md`` fourth entry, item 1). Its record is the
    one Phase 1's own step writes (:func:`_day_of_year`), read through ``compose_outcome_report``
    and ``scripts/study1_outcome.py``'s main. Oracles: the record's bytes read here; the stand-in
    days, counted by hand; the report composed without the record, for what it decides."""

    @staticmethod
    def _reports(world: World) -> tuple[dict[str, Any], dict[str, Any]]:
        """The report as the composer returns it and as the driver writes it."""
        composed = _normal(mso.compose_outcome_report(world.inputs()))
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        return composed, written

    def test_not_given_it_is_reported_not_run(self, world: World) -> None:
        for report in self._reports(world):
            assert report["day_of_year"] == {
                "given": False,
                "status": "not_run",
                "why": mso.NOT_RUN_DAY_OF_YEAR,
                "decides": phase1_run.DAY_OF_YEAR_DECIDES,
            }
            assert "day_of_year" not in report["inputs"]

    def test_given_it_is_reported_beside_section_6_6_and_decides_nothing(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Everything else the report holds, the outcome and the ledger among it, is the report's
        without the record. Hand oracle for what the step read: 16 years of 29 December – 4
        January, 7 days each, less 1999's three tuning-set days and plus 2015's, so 112 window days
        and 5,732 baseline days, less one unreported day on each side; seasons 2000 to 2016."""
        without = _normal(mso.compose_outcome_report(world.inputs()))
        doc = _day_of_year(world, monkeypatch)
        assert world.day_of_year is not None
        sha = hashlib.sha256(world.day_of_year.read_bytes()).hexdigest()
        result = {key: value for key, value in doc["result"].items() if key != "inputs"}
        for report in self._reports(world):
            block = report["day_of_year"]
            assert block == {"given": True, "status": "reported", **result}
            assert report["inputs"]["day_of_year"] == {
                "path": str(world.day_of_year),
                "sha256": sha,
            }
            assert block["days_unreported"] == [d.isoformat() for d in _DOY_UNREPORTED]
            departure = block["departure"]
            assert (departure["window_days"], departure["baseline_days"]) == (111, 5731)
            assert sorted(departure["by_season"]) == [str(y) for y in range(2000, 2017)]
            assert block["fixed_date_unit"] == world.registered.day_of_year.fixed_date_unit
            kept = set(report) - {"day_of_year", "inputs", "composer_commit"}
            assert {k: report[k] for k in kept} == {k: without[k] for k in kept}

    @pytest.mark.parametrize("name", sorted(_DOY_ONE_CHANGE))
    def test_one_change_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """Each change refused by exactly one guard, naming the input, through both entry points;
        the driver writes no report. The mirror is the record unchanged (the test above)."""
        _day_of_year(world, monkeypatch)
        change, source = _DOY_ONE_CHANGE[name]
        world.edit("day_of_year", change)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == source
        assert len(refused.value.failures) == 1, refused.value.failures
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    def test_its_unit_is_ks(self, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
        """K rewritten at twice its A_W, as the driver reads it (the file) and as the composer is
        given it (the values): the record written at the old K is refused by both; the step run
        again reads the new file, and its record is read by both."""
        _day_of_year(world, monkeypatch)
        unit = world.registered.day_of_year.fixed_date_unit
        world.registered = dataclasses.replace(
            world.registered,
            day_of_year=dataclasses.replace(world.registered.day_of_year, fixed_date_unit=2 * unit),
        )
        world.registered_path.unlink()  # write_registered refuses to overwrite a K
        write_registered(world.registered, world.registered_path)
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "day_of_year"
        assert script.main(world.argv()) == 1
        doc = _day_of_year(world, monkeypatch)
        assert doc["result"]["fixed_date_unit"] == 2 * unit
        for report in self._reports(world):
            assert report["day_of_year"]["fixed_date_unit"] == 2 * unit

    def test_the_phase1_verdict_it_names_is_the_one_given(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Phase 1's verdict changed and every run re-pointed but this record: refused, by the
        check across the inputs. Saying of check 2's failure what the new release says is not
        enough: the verdict it names is still another. That re-pointed too, the report is
        written."""
        _day_of_year(world, monkeypatch)
        kept = world.day_of_year
        world.day_of_year = None
        world.edit("phase1", lambda d: d.update(notes="the verdict, changed"))
        world.day_of_year = kept
        said = json.loads(world.phase3.read_text())["phase1_verdict"]["failure_disclosed"]
        for says_so in (False, True):
            if says_so:
                world.edit(
                    "day_of_year", lambda d: d["phase1_verdict"].update(failure_disclosed=said)
                )
            with pytest.raises(mso.OutcomeInputError) as refused:
                mso.compose_outcome_report(world.inputs())
            assert refused.value.source == "inputs"
        sha = hashlib.sha256(world.phase1.read_bytes()).hexdigest()
        world.edit("day_of_year", lambda d: d["phase1_verdict"].update(sha256=sha))
        assert self._reports(world)[1]["day_of_year"]["status"] == "reported"


# ------------------------------------------------------------------------ the era decision

#: The real records that make or rebuild a §4.5 match, by the source the composer refuses each as.
_ERA_RECORDS = ("phase3", "phase5", "supplementaries", "battery")

#: An era decision malformed in one way, each refused by :func:`mso.era_named_failures`. Oracle:
#: the record :func:`gcpsig.controls.era_freeze.admit_era_verdict` writes (``recs.era_decision``),
#: whose fields hold two sha256 digests, a non-empty list of merged epochs, a list of failing
#: epochs' labels, and the decision the era check's rule gives them (``era_check_verdict``: the
#: match adopted exactly when an epoch fails).
_ERA_MALFORMED: dict[str, Callable[[dict[str, Any]], object]] = {
    "not_a_mapping": lambda era: "the era check's verdict",
    "no_sha256": lambda era: {k: v for k, v in era.items() if k != "sha256"},
    "no_merged_epochs_field": lambda era: {k: v for k, v in era.items() if k != "merged_epochs"},
    "sha256_not_a_digest": lambda era: {**era, "sha256": "A" * 64},
    "freeze_sha256_not_a_digest": lambda era: {**era, "freeze_sha256": era["freeze_sha256"][:12]},
    # Adopted, as a failing epoch would make it, so only the labels' form is wrong.
    "failing_epochs_not_a_list": lambda era: {**era, "failing_epochs": "e00", "adopted": True},
    "failing_epochs_not_labels": lambda era: {**era, "failing_epochs": [0], "adopted": True},
    "adopted_with_no_failing_epoch": lambda era: {**era, "adopted": True},
    "not_adopted_with_a_failing_epoch": lambda era: {**era, "failing_epochs": ["e00"]},
    "adopted_not_a_bool": lambda era: {**era, "adopted": 0},
    "merged_epochs_empty": lambda era: {**era, "merged_epochs": []},
}


def _every_era_record(
    world: World, supplementaries: SupplementariesRun, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The world with the supplementaries' and the battery's records given beside Phases 3 and 5."""
    _supplementaries(world, supplementaries, monkeypatch)
    _battery(world, monkeypatch)


class TestTheEraDecision:
    """Every real record that makes or rebuilds a §4.5 match names the era decision its era hold
    released it on, and all four name Phase 3's: §10 adopts the era match "in every §4.5 match the
    main-set analyses make" (amendment 2026-12-06, fourth entry), the supplementaries and the
    battery rebuild Phase 3's and Phase 5's matches, and the owner's decision of 2026-12-06 (seventh
    entry) requires the field on the real records. No protocol text keeps a real record made before
    the era hold was built, so none is kept. Through ``compose_outcome_report`` and
    ``scripts/study1_outcome.py``; mirror: the four records at one decision compose
    (:meth:`test_one_decision_on_every_record_composes`)."""

    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["not_adopted", "adopted"])
    def test_one_decision_on_every_record_composes(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        failing: tuple[str, ...],
    ) -> None:
        world.era = recs.era_decision(world.tmp / "era_decided", failing=failing)
        assert world.era["adopted"] is bool(failing)
        for name in ("phase3", "phase5"):
            world.edit(name, lambda d: d.update(era_check=world.era))
        _every_era_record(world, supplementaries, monkeypatch)
        report = mso.compose_outcome_report(world.inputs())
        assert report["supplementaries"]["given"] is True
        assert world.battery is not None
        assert report["inputs"]["battery"]["sha256"] == _sha256(world.battery)
        # §10's §7.8-D2 bullet (amendment 2026-12-06, fourth entry): "The report states that they
        # [the §6.8.1 and §6.8.2 controls] calibrated the unrestricted match", where the era match
        # was adopted; where it was not, every match is the controls' and nothing is stated.
        # And E′, the freeze's epoch count after the merge, with a clean archive's probability of
        # adopting the era match at it (amendment 2026-12-08, seventh entry): oracle, the
        # amendment's 1 − (1 − 0.0924)^E′, at the record's two merged epochs; its freeze is cut
        # at E = 10, so a rate at E is told from it.
        assert len(world.era["merged_epochs"]) == 2
        assert report["era_check"] == {
            "adopted": bool(failing),
            "failing_epochs": list(failing),
            "null_controls": mso.NULL_CONTROLS_UNRESTRICTED_MATCH if failing else None,
            "merged_epoch_count": 2,
            "clean_adoption_rate": pytest.approx(1 - (1 - 0.0924) ** 2, rel=1e-12),
            "disclosure": mso.ERA_CHECK_POWER_UNMEASURED,
        }
        assert "calibrated the unrestricted §4.5 match" in mso.NULL_CONTROLS_UNRESTRICTED_MATCH
        # §7.8-D2: "The write-up states that the check's power against an era imbalance that does
        # inflate Test A is unmeasured" (review round 7, K1), adopted or not.
        assert (
            "the check's power against an era imbalance that does inflate Test A is unmeasured"
            in mso.ERA_CHECK_POWER_UNMEASURED
        )
        # Through the driver: the report it writes states it too.
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["era_check"] == report["era_check"]

    def test_a_decision_on_a_freeze_not_cut_at_k_s_e_is_refused(self, world: World) -> None:
        """Review round 7's E guard: each run's hold compares the freeze with its own --registered
        file's E, so runs made together on one file that is not K's are each admitted. The
        composer reads the freeze's E from the record every §4.5 match is tied to: its merged
        epochs' labels join the roster epochs ``e00`` .... Oracle, by hand: merged epochs joining
        e00 .. e08 are a freeze cut at E = 9, refused beside K's E = 10, through the composer and
        the driver; the mirror, beside a K holding 9 the same records compose, so the check reads
        K's value, not a constant."""
        cut = er.cut_at(9)
        nine = cut["calendar"].merged([m.members for m in cut["plan"]]).as_record()
        assert [row["label"] for row in nine] == ["e00", "+".join(f"e0{k}" for k in range(1, 9))]
        era = {**world.era, "merged_epochs": nine}
        assert mso.era_named_failures(era, "the record") == []
        for name in ("phase3", "phase5"):
            world.edit(name, lambda d: d.update(era_check=era))
        assert world.registered.era_check.epoch_count == 10
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"
        assert script.main(world.argv()) == 1
        assert not world.out.exists()
        e = dataclasses.replace(world.registered.era_check, epoch_count=9)
        world.registered = dataclasses.replace(world.registered, era_check=e)
        assert mso.compose_outcome_report(world.inputs())["era_check"]["merged_epoch_count"] == 2

    def test_the_freeze_s_e_is_read_from_the_merged_labels(self) -> None:
        """:func:`mso.era_cut_failures` by hand: the members of the labels, in order, are the
        cut's epochs; a record whose form :func:`mso.era_named_failures` refuses is left to it."""

        def merged(*labels: str) -> dict[str, Any]:
            return {"merged_epochs": [{"label": label} for label in labels]}

        assert mso.era_cut_failures(merged("e00", "e01+e02"), 3) == []
        assert mso.era_cut_failures(merged("e00+e01", "e02"), 3) == []
        assert mso.era_cut_failures(merged("e00", "e01"), 3)
        assert mso.era_cut_failures(merged("e00", "e01+e02+e03"), 3)
        assert mso.era_cut_failures(merged("e01", "e00+e02"), 3)  # not in order
        assert mso.era_cut_failures({"merged_epochs": [{"first_day": "2000-01-01"}]}, 3)
        assert mso.era_cut_failures(None, 3) == []
        assert mso.era_cut_failures({"merged_epochs": []}, 3) == []

    @pytest.mark.parametrize("rate", [0.0, 1.0], ids=["rate_0", "rate_1"])
    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["not_adopted", "adopted"])
    def test_the_clean_adoption_rate_decides_nothing(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        failing: tuple[str, ...],
        rate: float,
    ) -> None:
        """The rate is reported beside E′ and decides nothing (amendment 2026-12-08, seventh
        entry): with the records fixed and the rate moved to either end, the report differs in
        that one field and nowhere else, through the composer and through the driver."""
        world.era = recs.era_decision(world.tmp / "era_decided", failing=failing)
        for name in ("phase3", "phase5"):
            world.edit(name, lambda d: d.update(era_check=world.era))
        _every_era_record(world, supplementaries, monkeypatch)
        before = mso.compose_outcome_report(world.inputs())
        monkeypatch.setattr(mso, "clean_adoption_rate", lambda merged_epoch_count: rate)
        after = mso.compose_outcome_report(world.inputs())
        assert after["era_check"]["clean_adoption_rate"] == rate
        stated = before["era_check"]["clean_adoption_rate"]
        assert after["era_check"]["clean_adoption_rate"] != stated
        after["era_check"]["clean_adoption_rate"] = stated
        assert after == before
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["era_check"]["clean_adoption_rate"] == rate
        assert written["outcome"] == before["outcome"]
        assert written["era_check"]["adopted"] is bool(failing)

    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["not_adopted", "adopted"])
    def test_the_power_disclosure_decides_nothing(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        failing: tuple[str, ...],
    ) -> None:
        """§7.8-D2's disclosure is stated and decides nothing (review round 7, K1): with the
        records fixed and the constant replaced, the report differs in that one field and nowhere
        else, through the composer and through the driver; and the outcome is the same."""
        world.era = recs.era_decision(world.tmp / "era_decided", failing=failing)
        for name in ("phase3", "phase5"):
            world.edit(name, lambda d: d.update(era_check=world.era))
        _every_era_record(world, supplementaries, monkeypatch)
        before = mso.compose_outcome_report(world.inputs())
        assert before["era_check"]["disclosure"] == mso.ERA_CHECK_POWER_UNMEASURED
        monkeypatch.setattr(mso, "ERA_CHECK_POWER_UNMEASURED", "another sentence")
        after = mso.compose_outcome_report(world.inputs())
        assert after["era_check"]["disclosure"] == "another sentence"
        after["era_check"]["disclosure"] = before["era_check"]["disclosure"]
        assert after == before
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["era_check"]["disclosure"] == "another sentence"
        assert written["outcome"] == before["outcome"]
        assert written["era_check"]["adopted"] is bool(failing)

    @pytest.mark.parametrize("named", ["absent", "none"])
    @pytest.mark.parametrize("name", _ERA_RECORDS)
    def test_a_real_record_naming_no_era_decision_is_refused(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        named: str,
    ) -> None:
        _every_era_record(world, supplementaries, monkeypatch)
        if named == "absent":
            world.edit(name, lambda d: d.pop("era_check"))
        else:
            world.edit(name, lambda d: d.update(era_check=None))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == name

    @pytest.mark.parametrize("name", _ERA_RECORDS)
    def test_a_real_record_naming_no_era_decision_is_refused_through_the_driver(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
    ) -> None:
        _every_era_record(world, supplementaries, monkeypatch)
        world.edit(name, lambda d: d.pop("era_check"))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    @pytest.mark.parametrize("cell", sorted(_ERA_MALFORMED))
    def test_a_malformed_era_decision_is_refused(self, world: World, cell: str) -> None:
        """One field at a time, on Phase 3's record and Phase 5's alike, so the two still agree and
        only the form refuses: by Phase 3's reader, the first to read one."""
        assert mso.era_named_failures(world.era, "the record") == []
        malformed = _ERA_MALFORMED[cell](world.era)
        assert len(mso.era_named_failures(malformed, "the record")) == 1
        for name in ("phase3", "phase5"):
            world.edit(name, lambda d: d.update(era_check=malformed))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase3"

    @pytest.mark.parametrize("change", sorted(_ERA_OTHERS))
    @pytest.mark.parametrize("name", ["supplementaries", "battery"])
    def test_a_rebuild_s_era_decision_not_phase_3_s_is_refused(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        change: str,
    ) -> None:
        """The supplementaries' and the battery's rebuilds take Phase 3's decision
        (:func:`mso.era_tie_failures`). Mirror: Phase 3's decision named by another path, read."""
        _every_era_record(world, supplementaries, monkeypatch)
        world.edit(name, lambda d: d.update(era_check={**world.era, "path": "/elsewhere.json"}))
        mso.compose_outcome_report(world.inputs())
        world.edit(name, lambda d: d.update(era_check=_ERA_OTHERS[change](world.era)))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == name

    @pytest.mark.parametrize("name", ["supplementaries", "battery"])
    def test_a_rebuild_s_era_decision_not_phase_3_s_is_refused_through_the_driver(
        self,
        world: World,
        supplementaries: SupplementariesRun,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
    ) -> None:
        _every_era_record(world, supplementaries, monkeypatch)
        world.edit(name, lambda d: d.update(era_check=_ERA_OTHERS["another_freeze"](world.era)))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


# ------------------------------------------------------- a Phase-5 reading not run (2026-12-07)


def _with_phase5(world: World, dry: dict[str, Any]) -> dict[str, Any]:
    """The world with ``dry`` as its Phase-5 record, realised as the world's own (its period events
    are the world's, so Phase 3's record, which reads them, stands); the record is returned."""
    realised = recs.realised_phase5(
        dry,
        config=asdict(p5.Phase5Config.from_registered(world.registered)),
        commit=world.repo.registration,
        phase1_seen=_phase1_seen(world),
        cleaning=_phase1_cleaning(world, error_list=True),
        manifest=recs.tie_manifest(world.repo.blobs),
        era_check=world.era,
    )
    recs.write_json(world.phase5, realised)
    return realised


#: §10's table: "§6.8.1 or §6.8.2, Phase-5 arm | demotes 1, 4, 6, 8", typed here by hand.
_SECTION_10_PHASE5_OUTCOMES = (1, 4, 6, 8)


def _phase5_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [r for r in report["arms"]["rows"] if r["test"] == "Phase 5 joint"]


class TestAPhase5ReadingNotRun:
    """§6.7 (amendment 2026-12-07, second entry): "A reading left by these rules with fewer than
    two event windows or fewer than two baseline windows, or a period reading left with no block,
    is recorded as not run, with its reason, and decides nothing, as D² is. With one of the two
    readings not run, Phase 5 is read by the other alone, its p not doubled [...]. With neither
    run, Phase 5 is reported as not run, and §7's outcomes read it as §10 reads a Phase 5 demoted
    by its own Type-I control."

    The records are the real Phase-5 driver's at K's B, its windows left without a contrast by
    ``tests/network/test_phase5_not_run.py``'s seam (``phase5_one_match``, ``phase5_no_block``,
    ``phase5_no_reading``). Through ``compose_outcome_report`` and ``scripts/study1_outcome.py``'s
    main. Oracles: the record's own reading's p, un-doubled; the tree's outcome on the record's own
    zone with the gate's record (:func:`assemble_reported_outcome`, typed by hand); and, for
    neither, the tree's outcome for a §10-demoted Phase 5 on the same other inputs, its outcomes
    typed from §10's table."""

    def test_a_central_reading_not_run_is_read_by_the_period_reading_alone(
        self, world: World, phase5_one_match: dict[str, Any]
    ) -> None:
        doc = _with_phase5(world, phase5_one_match)
        primary = doc["primary"]
        reason, q = primary["central"]["not_run"], primary["period"]["p"]
        assert reason and 0.0 < q < 1.0  # so doubling it, capped at 1, would move it
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        assert phase5["p_value"] == q != min(1.0, 2.0 * q)
        assert phase5["carrier"] == "period" and phase5["not_run"] is None
        assert phase5["readings_not_run"]["primary"] == {"central": reason, "period": None}
        not_run = mso.NOT_RUN_PHASE5_CENTRAL + reason
        assert phase5["summary_tests"]["primary"] == {"not_run": not_run}
        assert phase5["second_moment_and_diagnostics"] == {"not_run": not_run}
        reading = phase5["nonlinear_reading"]
        assert (reading["read"], reading["why_not_read"]) == (False, [not_run])
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in ("d2", "inverse_ipr"):
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == not_run
        oracle = assemble_reported_outcome(_typed_inputs(world), Gate())
        assert report["outcome"] == _json(mso.reported_outcome_report(oracle))
        assert report["phase_demotions"] == {}
        # §8's arms, each read by its own period reading alone: a row each, its p its own.
        rows = _phase5_rows(report)
        assert sorted(r["arm"] for r in rows) == sorted(doc["arms"]) == sorted(p5.ARMS)
        for row in rows:
            arm = doc["arms"][row["arm"]]
            assert arm["central"]["not_run"]
            assert (row["p_value"], row["carrier"]) == (arm["period"]["p"], "period")
            assert row["headline_p"] == q
            assert phase5["arms_nonlinear_reading"][row["arm"]]["read"] is False
        assert script.main(world.argv()) == 0

    def test_each_arm_s_d2_not_run_is_stated_under_the_arms_with_its_own_reason(
        self, world: World, phase5_one_match: dict[str, Any]
    ) -> None:
        """§6.7 (amendment 2026-12-07, second entry): a central reading not run "is recorded as not
        run, with its reason". With every arm's central reading not run, §8's arms' D² and 1/IPR
        block holds each of §8's arms, not run with the record's own reason for it, and not the
        primary, whose not-run D² is stated once beside it. Oracle: the driver's record
        (``phase5_one_match``), its arms read from it, and ``p5.ARMS``."""
        doc = _with_phase5(world, phase5_one_match)
        assert sorted(doc["arms"]) == sorted(p5.ARMS)
        phase5 = mso.compose_outcome_report(world.inputs())["phase5"]
        assert phase5["arms_second_moment_and_diagnostics"] == {
            name: {"not_run": mso.NOT_RUN_PHASE5_CENTRAL + arm["central"]["not_run"]}
            for name, arm in doc["arms"].items()
        }
        assert phase5["second_moment_and_diagnostics"] == {
            "not_run": mso.NOT_RUN_PHASE5_CENTRAL + doc["primary"]["central"]["not_run"]
        }

    def test_a_period_reading_not_run_is_read_by_the_central_reading_alone(
        self, world: World, phase5_no_block: dict[str, Any]
    ) -> None:
        doc = _with_phase5(world, phase5_no_block)
        primary = doc["primary"]
        c = primary["central"]["p"]
        assert primary["period"] == {"not_run": primary["period"]["not_run"], "n_blocks": 0}
        assert 0.0 < c < 1.0  # so doubling it, capped at 1, would move it
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        assert phase5["p_value"] == c != min(1.0, 2.0 * c)
        assert phase5["carrier"] == "central"
        assert phase5["readings_not_run"]["primary"] == {
            "central": None,
            "period": primary["period"]["not_run"],
        }
        # The central reading ran, so its per-summary tests and D² are read.
        assert "not_run" not in phase5["summary_tests"]["primary"]
        oracle = assemble_reported_outcome(_typed_inputs(world), Gate())
        assert report["outcome"] == _json(mso.reported_outcome_report(oracle))
        # The arms read both: twice the smaller, beside a headline read alone.
        for row in _phase5_rows(report):
            arm = doc["arms"][row["arm"]]
            assert row["p_value"] == min(1.0, 2.0 * min(arm["central"]["p"], arm["period"]["p"]))
        assert script.main(world.argv()) == 0

    @pytest.mark.parametrize("pattern", ["outcome_2", "a_rejection"])
    def test_neither_run_is_read_as_10_reads_a_demoted_phase_5(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        phase5_no_reading: dict[str, Any],
        pattern: str,
    ) -> None:
        """Oracle: the tree's outcome on the same other inputs with Phase 5 demoted as §10 demotes
        it, its outcomes typed from §10's table, and its zone §7.4's not-run one (no verdict). On
        the rejection pattern a null Phase 5 would name Outcome 6, so a 'neither' read as a null is
        not this; on both, a 'neither' read without the demotion names no failed control."""
        doc = _with_phase5(world, phase5_no_reading)
        if pattern == "a_rejection":
            _rejecting_with(world, monkeypatch)
        primary = doc["primary"]
        assert primary["reading"] == dict.fromkeys(
            ("p", "carrier", "statistic", "floor", "interval")
        )
        report = mso.compose_outcome_report(world.inputs())
        phase5 = report["phase5"]
        why = phase5["not_run"]
        assert why.startswith(mso.PHASE5_NOT_RUN)
        assert primary["central"]["not_run"] in why and primary["period"]["not_run"] in why
        assert (phase5["zone"], phase5["p_value"], phase5["carrier"]) == (None, None, None)
        assert phase5["resolution"] == Phase5Resolution.NO_VERDICT.value
        typed = _typed_inputs(world)
        assert typed.phase5 is Phase5Resolution.NO_VERDICT
        key = mso.PHASE5_NOT_RUN_KEY
        demoted = Gate(
            demoted=dict.fromkeys(_SECTION_10_PHASE5_OUTCOMES, (key,)),
            demoted_phases={"Phase 5": (key,)},
            demoted_phase_reasons={"Phase 5": (why,)},
        )
        oracle = assemble_reported_outcome(typed, demoted)
        assert report["outcome"] == _json(mso.reported_outcome_report(oracle))
        assert key in report["outcome"]["failed_controls"]
        assert report["phase_demotions"]["Phase 5"]["demoted_by"] == [key]
        assert report["phase_demotions"]["Phase 5"]["reasons"] == [why]
        null = assemble_reported_outcome(
            dataclasses.replace(typed, phase5=Phase5Resolution.NULL), Gate()
        )
        if pattern == "a_rejection":
            assert int(null.base.outcome or 0) == 6 != report["outcome"]["outcome"]
        # The arms, on their own windows, read both and keep their rows, beside no headline.
        rows = _phase5_rows(report)
        assert sorted(r["arm"] for r in rows) == sorted(p5.ARMS)
        assert {r["reading"] for r in rows} == {mso.ARMS_BESIDE_PHASE5_NOT_RUN}
        assert {r["headline_p"] for r in rows} == {None}
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["phase5"]["not_run"] == why

    @pytest.mark.parametrize("pattern", ["outcome_2", "a_rejection"])
    def test_neither_run_reads_as_a_phase_5_the_gate_demoted_in_a_no_verdict_zone(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        phase5_no_reading: dict[str, Any],
        pattern: str,
    ) -> None:
        """The same equivalence the other way: a record whose both readings ran, its zone one §7.4
        reads as no verdict, beside a gate that demotes Phase 5 by §6.8.1's own key, is read to the
        same outcome and standing as the record with neither run."""
        if pattern == "a_rejection":
            _rejecting_with(world, monkeypatch)

        def no_verdict(d: dict[str, Any]) -> None:
            d["primary"]["central"]["p"] = 250 / (_REGISTERED_B + 1)
            d["primary"]["period"]["p"] = 5000 / (_REGISTERED_B + 1)
            _retied(d["primary"], d["provenance"]["config"])
            assert d["primary"]["zone"]["resolution"] == Phase5Resolution.NO_VERDICT.value

        world.edit("phase5", no_verdict)
        p5_key = "§6.8.1.phase5"
        world.write_gate(
            Gate(
                demoted=dict.fromkeys(_SECTION_10_PHASE5_OUTCOMES, (p5_key,)),
                demoted_phases={"Phase 5": (p5_key,)},
                demoted_phase_reasons={"Phase 5": (f"{p5_key} failed",)},
            )
        )
        demoted = mso.compose_outcome_report(world.inputs())["outcome"]
        world.write_gate(Gate())
        _with_phase5(world, phase5_no_reading)
        not_run = mso.compose_outcome_report(world.inputs())["outcome"]
        for name in ("outcome", "standing", "standing_undetermined"):
            assert not_run[name] == demoted[name], name
        assert not_run["failed_controls"] == [mso.PHASE5_NOT_RUN_KEY]
        assert demoted["failed_controls"] == [p5_key]

    def test_neither_run_leaves_a_base_outcome_12_attributed_by_the_four_as_usual(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        phase5_no_reading: dict[str, Any],
    ) -> None:
        """Amendment 2026-12-10, second entry (the owner's decision of 2026-12-10 on round 3's I1):
        beside a Phase 5 with neither reading run, §6.9.9 has no reading, recorded as a failed
        auxiliary dataset's entry is, and §6.9.1–§6.9.4, which read nothing of Phase 5, are read as
        usual. §7.7 engages those four alone for a base Outcome 12 (rule 4 and its framework
        paragraph), the one base outcome the battery attributes that stays reachable here (amendment
        2026-12-08, twenty-first entry, item 5). Oracle: the control, the same world with its own
        Phase 5, both readings run: the attribution is the control's on the quiet evaluation,
        rule 4. Until 2026-12-10 a battery record beside such a Phase 5 could not be written, and
        one given was refused with the whole report (round 3's behaviour probe)."""
        _base_12(world, monkeypatch)
        _battery(world, monkeypatch)
        control = mso.compose_outcome_report(world.inputs())["battery_attribution"]
        assert control["status"] == "applied" and control["attribution"]["rule"] == 4
        _with_phase5(world, phase5_no_reading)
        battery = _battery(world, monkeypatch)
        assert battery["phase5_record"]["carrier"] is None
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR.value
        assert report["phase5"]["resolution"] == Phase5Resolution.NO_VERDICT.value
        got = report["battery_attribution"]
        assert got["status"] == "applied" and got["attribution"]["rule"] == 4
        for key in ("base_outcome", "level", "engaged", "descriptive", "attribution"):
            assert got[key] == control[key], key
        assert got["outcome_standing"] == control["outcome_standing"]
        assert got["reading"]["phase5"] is None
        # §6.9.9's entry: no reading, beside the reason K's demotion gives in this world.
        mask = got["entries"]["mask_family"]
        assert mask["verdict"] == "demoted"
        assert mask["demoted"].split("; ") == [br.K_DEMOTED, br.NO_PHASE5_READING]
        assert mask["n_events"] is None and mask["pairs_left_out"] is None

    @pytest.mark.parametrize(
        "case",
        ["ran_beside_no_carrier", "no_reading_beside_a_carrier", "a_carrier_beside_no_reading"],
    )
    def test_a_battery_record_out_of_step_with_phase5_s_carrier_is_refused(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        phase5_no_reading: dict[str, Any],
        case: str,
    ) -> None:
        """Each record is the writer's, with one change. ``ran_beside_no_carrier``: §6.9.9's entry
        is the control's, a test run, beside a Phase 5 with no carrier; ``no_reading_beside_a_
        carrier``: the no-reading entry beside a Phase 5 that carried; both refused by the
        demotion audit, which re-derives §6.9.9's reasons from the record's Phase-5 carrier
        (amendment 2026-12-10, second entry). ``a_carrier_beside_no_reading``: the record names the
        control's carrier and holds the control's entry, consistent with each other, beside a Phase
        5 with no carrier: only the tie to Phase 5's own record refuses it
        (:func:`gcpsig.supervised.main_set_outcome. battery_tie_failures`). The unchanged records
        are read by the test above."""
        _base_12(world, monkeypatch)
        ran = _battery(world, monkeypatch)["mask_family"]
        assert "result" in ran
        if case == "no_reading_beside_a_carrier":
            no_reading = {
                "section": br.MASK_SECTION,
                "verdict": "demoted",
                "demoted": f"{br.K_DEMOTED}; {br.NO_PHASE5_READING}",
                "undefined": None,
                "n_events": None,
                "pairs_left_out": None,
            }
            world.edit("battery", lambda d: d.update(mask_family=no_reading))
        else:
            _with_phase5(world, phase5_no_reading)
            _battery(world, monkeypatch)
            world.edit("battery", lambda d: d.update(mask_family=ran))
            if case == "a_carrier_beside_no_reading":
                world.edit("battery", lambda d: d["phase5_record"].update(carrier="central"))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "battery"


#: One change each to a record with a reading not run, each refused once (2026-12-07), and the
#: fixture it is made on.
_NOT_RUN_ONE_CHANGE: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    "a_blank_reason": ("one_match", lambda d: d["primary"]["central"].update(not_run="  ")),
    "a_not_run_central_carrying_a_p": (
        "one_match",
        lambda d: d["primary"]["central"].update(p=0.5),
    ),
    "a_not_run_central_carrying_d2": (
        "one_match",
        lambda d: d["arms"]["error_list"]["central"].update(second_moment={}),
    ),
    "a_not_run_period_carrying_a_p": (
        "no_block",
        lambda d: d["primary"]["period"].update(p=0.5),
    ),
    "a_run_period_stating_no_not_run": (
        "no_block",
        lambda d: d["arms"]["error_list"]["period"].pop("not_run"),
    ),
    # The p read alone, doubled, its zone rezoned so only the tie sees it.
    "a_read_alone_p_doubled": (
        "one_match",
        lambda d: _rezoned(d["primary"], p=min(1.0, 2.0 * d["primary"]["period"]["p"])),
    ),
    "an_arm_s_read_alone_p_doubled": (
        "one_match",
        lambda d: _rezoned(d["arms"][_OOB], p=min(1.0, 2.0 * d["arms"][_OOB]["period"]["p"])),
    ),
    "a_central_p_read_alone_doubled": (
        "no_block",
        lambda d: _rezoned(d["primary"], p=min(1.0, 2.0 * d["primary"]["central"]["p"])),
    ),
    # The floor read alone the other reading's, its zone rezoned.
    "a_read_alone_floor_the_central_s": (
        "one_match",
        lambda d: _rezoned(d["primary"], floor=d["provenance"]["config"]["effect_floor"]),
    ),
    "a_neither_run_reading_naming_a_carrier": (
        "no_reading",
        lambda d: d["primary"]["reading"].update(carrier="period"),
    ),
    "a_neither_run_zone_read_null": (
        "no_reading",
        lambda d: d["primary"]["zone"].update(resolution="null"),
    ),
}


def _other(carrier: str) -> str:
    return "period" if carrier == "central" else "central"


def _other_floor(d: dict[str, Any], arm: dict[str, Any]) -> float:
    key = "period_floor" if arm["reading"]["carrier"] == "central" else "effect_floor"
    floor: float = d["provenance"]["config"][key]
    return floor


#: One change each to the world's both-run record that only the carrying reading's tie sees
#: (agent 38's gap, closed 2026-12-07): the carrier, statistic, floor or interval the other
#: reading's, each rezoned where it moves the zone.
_CARRYING_TIE_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "the_carrier_swapped": lambda d: d["primary"]["reading"].update(
        carrier=_other(d["primary"]["reading"]["carrier"])
    ),
    "the_statistic_the_other_reading_s": lambda d: _rezoned(
        d["primary"],
        mirror=False,
        statistic=d["primary"][_other(d["primary"]["reading"]["carrier"])]["statistic"],
    ),
    "the_interval_the_other_reading_s": lambda d: _rezoned(
        d["primary"],
        mirror=False,
        interval=d["primary"][_other(d["primary"]["reading"]["carrier"])]["interval"],
    ),
    "the_floor_the_other_reading_s": lambda d: _rezoned(
        d["primary"], floor=_other_floor(d, d["primary"])
    ),
    "an_arm_s_floor_the_other_reading_s": lambda d: _rezoned(
        d["arms"][_OOB], floor=_other_floor(d, d["arms"][_OOB])
    ),
}


class TestAPhase5ReadingNotRunIsRefusedOffItsForm:
    """Each change is refused once by :func:`mso.phase5_record_failures`, so the composer and the
    driver refuse the record; the unchanged record, its mirror, reads (the tests above, and the
    premise asserted here before the change)."""

    @pytest.mark.parametrize("name", sorted(_NOT_RUN_ONE_CHANGE))
    def test_one_change_is_refused_through_the_driver(
        self,
        world: World,
        phase5_one_match: dict[str, Any],
        phase5_no_block: dict[str, Any],
        phase5_no_reading: dict[str, Any],
        name: str,
    ) -> None:
        which, change = _NOT_RUN_ONE_CHANGE[name]
        dry = {
            "one_match": phase5_one_match,
            "no_block": phase5_no_block,
            "no_reading": phase5_no_reading,
        }[which]
        _with_phase5(world, dry)
        config = p5.Phase5Config.from_registered(world.registered)
        assert mso.phase5_record_failures(json.loads(world.phase5.read_text()), config=config) == []
        world.edit("phase5", change)
        failures = mso.phase5_record_failures(json.loads(world.phase5.read_text()), config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"
        assert script.main(world.argv()) == 1
        assert not (world.out / mso.OUTCOME_REPORT_FILE).exists()

    @pytest.mark.parametrize("name", sorted(_CARRYING_TIE_ONE_CHANGE))
    def test_a_carrying_reading_off_its_carrier_is_refused_through_the_driver(
        self, world: World, name: str
    ) -> None:
        config = p5.Phase5Config.from_registered(world.registered)
        world.edit("phase5", _CARRYING_TIE_ONE_CHANGE[name])
        doc = json.loads(world.phase5.read_text())
        failures = mso.phase5_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        assert mso.carrying_reading_failures(doc, config=config) == failures
        with pytest.raises(mso.OutcomeInputError):
            mso.compose_outcome_report(world.inputs())
        assert script.main(world.argv()) == 1
