r"""Phase 5 on an archive, end to end: its contrast, both window rules, the zone, and §8's arms.

§6.7 as amended reads Phase 5 under §5.3's two window rules (amendment 2026-11-25), each window's
M_b triple against its own null (amendment 2026-11-27):

1. :func:`prepare_phase5` plans the main set's T-windows at the headline T, admits them as Phase 3
   admits them, and draws Phase 5's own baselines, preferring the exact active-egg set
   (:func:`gcpsig.eventset.matching.match_contrast` with ``prefer_exact_active_set``), on a
   matching stream of its own, and within the event's roster epoch where §7.8-D2's era check
   adopted the era match (§10; amendment 2026-12-06, fourth entry). Its period reading reads the
   period rule's blocks, Phase 3's own (:class:`gcpsig.supervised.phase3.period.PeriodBlocks`), so
   the two tests' period readings read the same tiles and shadows.
2. :func:`run_phase5_on_archive` reads both rules:
   - the central joint headline (:func:`gcpsig.network.phase5.run_phase5`), read event by event
     for §6.7's shortfall flag, with its event-bootstrap interval;
   - the period reading (:func:`gcpsig.network.period.period_phase5_test`) on the blocks' tile
     triples, with its permutation-shift interval (amendment 2026-11-29, sixth entry).
   They combine by twice the smaller p (:func:`gcpsig.network.period.phase5_two_rules`), and §7.4
   zones the carrying reading (:func:`gcpsig.supervised.outcome.read_phase5`).
3. §8's arms re-run both rules as the headline reads them (amendment 2026-11-26, second entry), on
   the headline's own matches and blocks: out-of-bound trials removed from every window, or the
   archive cleaned with GCP's error list. Every reading leaves out of a window's matrices an egg
   whose series has zero variance and reports the number left out
   (:func:`gcpsig.network.phase5.phase5_eggs`), counted over the windows and tiles the reading
   keeps in its contrast (the owner's decision of 2026-12-08, item 28 (a)). A window or tile an
   arm's removal leaves with fewer than two eggs refuses that arm's run, which is listed refused
   with the eggs the arm's removal took off the window and those left out
   (:class:`Phase5ArmRefusedError`; amendment 2026-12-06, sixth entry). In the primary reading such
   a window or tile is left out of the contrast instead and the number left out reported: an event
   window takes its event out, a baseline window that baseline, an event left with no baseline
   leaves under §4.5's rule, and a tile takes its block position out (amendment 2026-12-06, eighth
   entry). An arm refuses only at a window or tile its own removal made short; one already short
   in the primary reading it leaves out, as the primary leaves it out (the owner's decision of
   2026-12-08, item 27 (a)).
4. A reading left with fewer than two event windows or two baseline windows, or a period reading
   left with no block, is recorded not run with its reason and decides nothing; with one not run,
   Phase 5 is read by the other alone, its p not doubled; with neither, nothing carries and the
   zone is §7.4's reading of a Phase 5 not run (amendment 2026-12-07, second entry). A reading
   given too few windows before any is left out is recorded not run too, on its own reason.

Nothing here reads a trial before the caller has read the archive; a run on the main set waits on
lock-in.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.3, §6.7, §7.1, §7.4, §7.8-D2, §8, §10.
- ``docs/amendments.md`` 2026-11-25; 2026-11-26 (second entry); 2026-11-27; 2026-11-29 (sixth
  entry); 2026-12-06 (fourth, sixth and eighth entries); 2026-12-07 (second entry).
- The owner's decisions of 2026-12-08 on items 27 (a) and 28 (a)
  (``.review-wip/owner_batch_R1_R8.md``; review round 14's K4 and I2), applied as amendment
  2026-12-08, eighteenth and nineteenth entries.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import RNG_SEED
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_contrast, short_causes
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.inputs import (
    CentralWindows,
    PeriodReadingLeftNoBlockError,
    central_windows,
    period_tiles,
)
from gcpsig.network.period import (
    PeriodPhase5Result,
    Phase5Reading,
    period_phase5_test,
    phase5_central_alone,
    phase5_period_alone,
    phase5_two_rules,
)
from gcpsig.network.phase5 import (
    NULL_DRAWS,
    SUMMARY_NAMES,
    Phase5ReadingNotRunError,
    Phase5Result,
    Phase5WindowLeftShortError,
    ShortWindowRule,
    ShortWindows,
    SummaryTest,
    left_short,
    run_phase5,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised.outcome import Phase5Reading as Phase5Zone
from gcpsig.supervised.outcome import Phase5Resolution, read_phase5
from gcpsig.supervised.phase3.period import PeriodBlocks
from gcpsig.supervised.phase3.run import BOOTSTRAP_RESAMPLES, HEADLINE_T

if TYPE_CHECKING:
    from gcpsig.registered import RegisteredValues

#: §8's arms, as Phase 3 names them.
ARMS: Final[tuple[str, ...]] = ("out_of_bound_excluded", "error_list")
#: §7.1 reads the interval at p ≥ 0.20, where it separates a clean null from tension.
INTERVAL_P: Final[float] = 0.20
#: Phase 5's matching stream and its run's seed streams, apart from Phase 3's (7,201).
MATCH_STREAM: Final[int] = 6_901
RUN_STREAM: Final[int] = 6_902
#: What the record names its streams by.
STREAMS: Final[dict[str, int]] = {"matching": MATCH_STREAM, "run": RUN_STREAM}
#: The record's layout version (``schema_version``, :func:`phase5_record`). 1, implicitly: records
#: written before 2026-12-07 carry no version. 2 since 2026-12-07, when each central block gained
#: §6.7's three per-summary tests (``summary_tests``: each summary's linear headline p and
#: statistic, its RBF robustness p, and its event and baseline means), which
#: :attr:`gcpsig.network.phase5.Phase5Result.primary_p_values` computed and the record had not
#: carried, for every arm; the period reading has no per-summary test, so carries none. 3 since
#: 2026-12-07, when a reading left without a contrast became one recorded not run (amendment
#: 2026-12-07, second entry): each arm's ``central`` and ``period`` carry ``not_run``, ``None`` where
#: the reading ran and its reason where it did not; a central reading not run is its block's
#: ``not_run``, ``n_events``, ``n_baselines`` and ``windows_left_out`` alone, and a period reading not
#: run its ``not_run`` and ``n_blocks`` (0) alone; with one reading not run the ``reading`` is the
#: other's, its p not doubled, and with neither its five fields are ``None`` and its zone is §7.4's
#: reading of a Phase 5 not run. 4 since 2026-12-08 (round 14's K3), when the record gained §4.5's
#: shortfall report on Phase 5's own match (``baseline_shortfall``, :func:`baseline_shortfall`):
#: each event drawn fewer than ten baselines, flagged with its count, its two causes as
#: :class:`gcpsig.eventset.matching.MatchedWindow` reads them and the pool sizes they read, and the
#: counts short, short because of criterion 5 and short because of criterion 6, as Phase 3's record
#: carries them (:func:`gcpsig.supervised.phase3.reports.exclusion_report`). 5 since the same day
#: (round 14's I1), when each refused arm's record gained ``removed``, the eggs the arm's removal
#: took off the window or tile it refused at (:meth:`Phase5ArmRefusedError.record`), so a refusal
#: at a window the error list left with one active egg names its cause and the composer reads it.
#: 6 since the same day (the owner's decision on item 25 (a), §4.2; review round 5's I1), when the
#: record gained ``window_sharing``: each event read once through an earlier one registering the
#: same windows, and each pair of the set's headline windows that partly overlap, with the seconds
#: they share (:meth:`gcpsig.eventset.plan.EventWindowPlan.window_sharing`). 7 since 2026-12-09
#: (the owner's decision on item 20 (a), §4.5), when ``baseline_shortfall`` read each cause from the
#: pool's capacity, the most non-overlapping baselines that fit, not its candidate count: each short
#: event gained ``by_draw_order``, the capacities its causes read (``pool_capacity`` and without
#: each criterion, ``exact_pool_capacity``), and the record the count ``short_by_draw_order``; a
#: version-6 record's two causes compared candidates with ten. 8 since the same day (the owner's
#: decision on item 21 (b) and amendment 2026-12-09, seventh entry; review round 12's K1 and I1),
#: when ``window_sharing`` gained ``period_tiles``: each position the period rule's read-once pass
#: took out, with the blocks that read its tiles first, and each pair of blocks whose kept tiles
#: partly overlap, with the seconds they share
#: (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.sharing_record`). 9 since 2026-12-11 (the
#: delta round's PB-K1, decided by the owner for §4.5's text as amended 2026-12-09, sixth entry,
#: with no protocol edit), when ``baseline_shortfall`` read each cause on the candidates Phase 5's
#: draw read and would read, the preference applied with and without the criterion, not on the ±2
#: pool: each short event gained ``exact_pool_capacity_without_criterion_5`` and ``_6``, the
#: exact-set capacities with each criterion lifted; a version-8 record's two causes read the ±2
#: pool's capacities whatever the draw read, and its keys are all kept.
RECORD_SCHEMA_VERSION: Final[int] = 9


@dataclass(frozen=True)
class Phase5Config:
    """What a Phase 5 run reads beside the archive: its floors from the lock record, and its counts."""

    #: §6.7's central floor; ``None`` where it does not exist (§6.8, "Replicate counts").
    effect_floor: float | None
    #: The period reading's floor (§9.2).
    period_floor: float
    B: int = B_PREREG
    bootstrap_resamples: int = BOOTSTRAP_RESAMPLES
    null_draws: int = NULL_DRAWS
    root_seed: int = RNG_SEED
    #: Why a run reads fewer than B permutations or null draws; passed to the tests' own guards.
    exploratory_reason: str | None = None

    @classmethod
    def from_registered(cls, values: RegisteredValues) -> Phase5Config:
        """Return the config K registered, every field from ``configs/registered.yaml``.

        §6.7's floor (``None`` where ρ*_P5 is undefined) and the period reading's (§9.2), and the
        fixed values the file echoes: B, the event bootstrap's resamples (Appendix A's row for
        Tests A and B's, and Phase 5's joint-RBF, MMD² event bootstrap, amendment 2026-11-29, ninth
        entry), the null draws (§6.7) and the seed. A registered run has no exploratory reason.
        Read the file with :func:`gcpsig.registered.load_registered`, which validates each value's
        domain.

        References
        ----------
        - ``docs/pre_registration.md`` §6.7, §9.2, Appendix A; the registry entry
          ``s1-registered-values``.
        """
        return cls(
            effect_floor=values.floors.phase5_joint_rbf,
            period_floor=values.floors.period_phase5,
            B=values.fixed.B,
            bootstrap_resamples=values.fixed.bootstrap_resamples,
            null_draws=values.fixed.phase5_null_draws,
            root_seed=values.fixed.seed,
        )


@dataclass(frozen=True)
class PreparedPhase5:
    """Phase 5's contrast: each admitted event window with its own baselines, and the blocks."""

    matched: tuple[tuple[PlannedWindow, MatchedWindow], ...]
    period: PeriodBlocks
    #: The admitted windows that got no baseline, and so leave the contrast (§4.5).
    unmatched: tuple[int, ...]
    #: The set's headline windows two events register identically, each read once, and those that
    #: partly overlap (:meth:`gcpsig.eventset.plan.EventWindowPlan.window_sharing`; §4.2, the
    #: owner's decision of 2026-12-08, item 25 (a)); and ``period_tiles``, what the period rule's
    #: read-once pass took out and the partial overlaps of its kept tiles
    #: (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.sharing_record`; amendment 2026-12-09,
    #: seventh entry).
    window_sharing: dict[str, Any]


@dataclass(frozen=True)
class CentralNotRun:
    """The central reading recorded not run: why, and the windows it kept (§6.7).

    Amendment 2026-12-07 (second entry): a reading with fewer than two event windows or fewer than
    two baseline windows "is recorded as not run, with its reason, and decides nothing, as D² is".
    The counts are the windows kept (:class:`gcpsig.network.phase5.Phase5ReadingNotRunError`).
    """

    reason: str
    n_events: int
    n_baselines: int


@dataclass(frozen=True)
class Phase5Arm:
    """One reading of Phase 5 under both rules: the primary or one of §8's arms.

    Either reading may be recorded not run (amendment 2026-12-07, second entry): the central one
    where it has fewer than two event windows or two baseline windows, the period one where it has
    no block. With one not run, Phase 5 is read by the other alone, its p not doubled
    (:func:`gcpsig.network.period.phase5_central_alone`, :func:`~gcpsig.network.period.
    phase5_period_alone`); with neither run, :attr:`carrying` is ``None`` and the zone is §7.4's
    reading of a Phase 5 not run, which gives no verdict. :attr:`central`, :attr:`period` and
    :attr:`reading` read the results where they exist and refuse where they do not.
    """

    #: The central joint test, or ``None`` where it is not run (:attr:`central_not_run`).
    central_result: Phase5Result | None
    #: The period reading, or ``None`` where it is not run (:attr:`period_not_run`).
    period_result: PeriodPhase5Result | None
    #: The reading carrying Phase 5's p: the two combined, the one run alone, or ``None``.
    carrying: Phase5Reading | None
    zone: Phase5Zone
    #: The events whose baselines fell back from the exact active-egg set (§6.7).
    fell_back: tuple[int, ...]
    #: The period reading's tiles that left out an egg whose series has zero variance, and the
    #: eggs they left out in all (§6.7, amendment 2026-12-06, sixth entry), counted over the tiles
    #: the reading keeps in its contrast (:attr:`gcpsig.network.inputs.PeriodTiles.eggs_left_out`;
    #: the owner's decision of 2026-12-08, item 28 (a)); 0 where the reading is not run. The
    #: central reading's are per window kept, on :attr:`central`.
    period_tiles_with_eggs_left_out: int = 0
    period_eggs_left_out: int = 0
    #: The primary reading's windows left with fewer than two Phase-5 eggs, left out of the
    #: contrast (§6.7, amendment 2026-12-06, eighth entry): the events whose own window was, by
    #: registry id; the baseline windows, counted; and the events §4.5's rule took out once every
    #: baseline of theirs was, by id. An arm leaves out only a window already short in the primary
    #: reading, as the primary does, and refuses at one its removal made short (the owner's
    #: decision of 2026-12-08, item 27 (a)), so an arm's are among the primary's.
    events_left_out: tuple[int, ...] = ()
    baseline_windows_left_out: int = 0
    events_without_baseline: tuple[int, ...] = ()
    #: The same for the period reading's tiles (:class:`gcpsig.network.inputs.PeriodTiles`): the
    #: tiles left out, the block positions they took out, and the events whose block kept none.
    period_tiles_left_out: int = 0
    period_positions_left_out: int = 0
    period_blocks_left_out: tuple[int, ...] = ()
    #: Why the central reading is not run, and what it kept; ``None`` where it ran.
    central_not_run: CentralNotRun | None = None
    #: Why the period reading is not run; ``None`` where it ran.
    period_not_run: str | None = None

    def __post_init__(self) -> None:
        """Refuse an arm whose readings and not-run reasons disagree.

        Raises
        ------
        ValueError
            If a reading is both run and not run, or neither; or if a reading carries where
            neither ran, or none carries where one did.
        """
        if (self.central_result is None) == (self.central_not_run is None):
            raise ValueError("the central reading is either run or recorded not run, exactly one")
        if (self.period_result is None) == (self.period_not_run is None):
            raise ValueError("the period reading is either run or recorded not run, exactly one")
        neither = self.central_result is None and self.period_result is None
        if (self.carrying is None) != neither:
            raise ValueError("a reading carries exactly where one of the two ran")

    @property
    def central(self) -> Phase5Result:
        """The central joint test.

        Raises
        ------
        ValueError
            If it is recorded not run, with its reason.
        """
        if self.central_result is None:
            assert self.central_not_run is not None
            raise ValueError(self.central_not_run.reason)
        return self.central_result

    @property
    def period(self) -> PeriodPhase5Result:
        """The period reading.

        Raises
        ------
        ValueError
            If it is recorded not run, with its reason.
        """
        if self.period_result is None:
            raise ValueError(self.period_not_run)
        return self.period_result

    @property
    def reading(self) -> Phase5Reading:
        """The reading carrying Phase 5's p.

        Raises
        ------
        ValueError
            If neither reading ran, so Phase 5 is not run.
        """
        if self.carrying is None:
            raise ValueError("neither of Phase 5's readings ran, so none carries (§6.7)")
        return self.carrying


#: §7.4's reading of a Phase 5 not run: no zone, p or MMD², and no verdict (amendment 2026-12-07,
#: second entry; :class:`gcpsig.supervised.outcome.Phase5Reading`).
NOT_RUN_ZONE: Final[Phase5Zone] = Phase5Zone(
    zone=None,
    p_value=None,
    joint_mmd2=None,
    effect_floor=None,
    resolution=Phase5Resolution.NO_VERDICT,
)


class Phase5ArmRefusedError(ValueError):
    """§8's refusal of a Phase-5 arm's run, at the window or tile it names: the protocol's outcome.

    §8 (amendment 2026-12-06, sixth entry): "A window or tile the removal leaves with fewer than
    two eggs refuses the arm's Phase-5 run, as a window with no complete sub-path refuses Phase
    3's. The run is listed refused, not 'not run'." Raised by :func:`read_arm` on an arm where
    :func:`gcpsig.network.phase5.phase5_eggs` leaves a window or tile with fewer than two eggs
    that had two or more in the primary reading, so the arm's removal made it short, as Phase 3's
    :class:`gcpsig.supervised.phase3.features.ArmLeftNoSubpathError` is. One already short in the
    primary reading does not refuse the arm: the arm leaves it out, as the primary does (the
    owner's decision of 2026-12-08, item 27 (a), amendment 2026-12-08, eighteenth entry; review
    round 14's K4 found the out-of-bound arm, which removed nothing, refused at such a window).

    A removal leaves a window short in two ways, and the refusal names each. It can take an egg
    off the window's active eggs (``removed``): the error-list arm's cleaning nulls an egg
    throughout the window, and :func:`gcpsig.paths.window.build_window` does not read that egg as
    active. Or it can leave an egg with zero variance, which is not one of the window's Phase-5
    eggs (``left_out``), as the out-of-bound arm leaves an egg whose every trial it removes. Of the
    primary reading's two Phase-5 eggs or more, the arm keeps fewer than two, so each other one was
    taken off or left out: a refusal names one egg at least. Review round 14 (I1) found the first
    way recorded as neither, so the composer refused the record.

    Attributes
    ----------
    arm
        The arm refused.
    unit
        ``"window"`` or ``"tile"``.
    start
        The window's or tile's start, ISO 8601.
    what
        Whose it is, in words: ``"event 12's window"``, ``"a baseline of event 12"``, ``"the
        tile"``.
    eggs
        The Phase-5 eggs it was left with, by id.
    left_out
        The eggs left out, their series of zero variance, by id.
    removed
        The eggs the arm's removal took off the window, by id: active in the primary analysis's
        window at the same start, and not in the arm's.
    """

    def __init__(
        self,
        arm: str,
        unit: str,
        start: str,
        what: str,
        eggs: tuple[int, ...],
        left_out: tuple[int, ...],
        removed: tuple[int, ...],
    ) -> None:
        self.arm = arm
        self.unit = unit
        self.start = start
        self.what = what
        self.eggs = eggs
        self.left_out = left_out
        self.removed = removed
        super().__init__(
            f"the {arm} arm leaves {what} at {start} with {len(eggs)} Phase-5 egg(s) once its "
            f"removal takes the egg(s) {list(removed)} off the window and the egg(s) "
            f"{list(left_out)} whose series has zero variance are left out: §8 refuses the arm's "
            "Phase-5 run (amendment 2026-12-06, sixth entry)"
        )

    def __reduce__(
        self,
    ) -> tuple[
        type[Phase5ArmRefusedError],
        tuple[str, str, str, str, tuple[int, ...], tuple[int, ...], tuple[int, ...]],
    ]:
        """Pickle by the fields, so a refusal raised in a worker reaches the run as itself."""
        fields = (self.arm, self.unit, self.start, self.what, self.eggs, self.left_out)
        return (type(self), (*fields, self.removed))

    def record(self) -> dict[str, object]:
        """Return the refusal as the run's record keeps it: its fields and its own words."""
        return {
            "reason": str(self),
            "unit": self.unit,
            "start": self.start,
            "what": self.what,
            "eggs": list(self.eggs),
            "left_out": list(self.left_out),
            "removed": list(self.removed),
        }


#: The fields of a refused arm's record (:meth:`Phase5ArmRefusedError.record`).
REFUSAL_FIELDS: Final[frozenset[str]] = frozenset(
    {"reason", "unit", "start", "what", "eggs", "left_out", "removed"}
)


@dataclass(frozen=True)
class Phase5Run:
    """Phase 5 on an archive: the primary reading, §8's arms, the arms not run and refused."""

    primary: Phase5Arm
    arms: dict[str, Phase5Arm] = field(default_factory=dict)
    #: The arms not run, each with why: no archive was given for it.
    refused_arms: dict[str, str] = field(default_factory=dict)
    #: The arms §8 refused, each with the window or tile it met
    #: (:meth:`Phase5ArmRefusedError.record`; amendment 2026-12-06, sixth entry).
    refusals: dict[str, dict[str, object]] = field(default_factory=dict)


def matching_rng(config: Phase5Config, tau: int = SUBPATH_TAU_HEADLINE) -> np.random.Generator:
    """Return Phase 5's matching stream, apart from Phase 3's."""
    return np.random.default_rng(
        np.random.SeedSequence(config.root_seed, spawn_key=(MATCH_STREAM, HEADLINE_T, tau))
    )


def _run_seed(config: Phase5Config, part: int) -> int:
    seq = np.random.SeedSequence(config.root_seed, spawn_key=(RUN_STREAM, part))
    return int(seq.generate_state(1)[0])


def prepare_phase5(
    registry: EventRegistry,
    period: PeriodBlocks,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    config: Phase5Config,
    sample_set: str = "main",
    era_epochs: RosterEpochs | None = None,
) -> PreparedPhase5:
    """Plan, admit and match Phase 5's contrast on the archive's index; read no trial.

    ``period`` is the period rule's blocks as Phase 3 built them
    (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`). ``era_epochs`` are §7.8-D2's
    frozen (merged) epochs when the era check adopted the era-augmented match (§10;
    :func:`gcpsig.controls.era_freeze.admit_era_verdict`): each window's candidates are kept to its
    epoch before §6.7's preference reads them, so both the exact active-egg-set match and the ±2
    fallback are drawn from the event's roster epoch (amendment 2026-12-06, fourth entry). ``None``,
    the default, is the match as before, the candidates and the random stream unchanged. The
    period rule's shadow tiles are not a §4.5 match, and are unchanged.
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    windows = plan.of(sample_set, HEADLINE_T)  # type: ignore[arg-type]
    admitted = admit_windows(windows, index, tau=SUBPATH_TAU_HEADLINE)
    matches = match_contrast(
        [(w.t_start, HEADLINE_T) for w in admitted.formal],
        tau=SUBPATH_TAU_HEADLINE,
        index=index,
        first_day=first_day,
        last_day=last_day,
        registry=registry,
        rng=matching_rng(config),
        prefer_exact_active_set=True,
        epochs=era_epochs,
    )
    pairs = list(zip(admitted.formal, matches, strict=True))
    return PreparedPhase5(
        matched=tuple((w, m) for w, m in pairs if m.baselines),
        period=period,
        unmatched=tuple(w.event_id for w, m in pairs if not m.baselines),
        window_sharing={
            **plan.window_sharing(sample_set, (HEADLINE_T,)),  # type: ignore[arg-type]
            "period_tiles": period.sharing_record(),
        },
    )


WindowSource = Callable[[datetime, int], Window]


def window_source(
    processed_dir: Path | str,
    arm: str = "primary",
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> WindowSource:
    """Return where an arm reads its windows: the archive, its out-of-bound trials removed, or not.

    Raises
    ------
    ValueError
        If ``arm`` is not the primary or one of §8's.
    """
    if arm not in ("primary", *ARMS):
        raise ValueError(f"unknown arm {arm!r}")
    directory = Path(processed_dir)
    if arm == "out_of_bound_excluded":
        return lambda start, seconds: build_window(
            directory, start, seconds, excluded_eggs=excluded_eggs
        ).without_out_of_bound()
    return lambda start, seconds: build_window(
        directory, start, seconds, excluded_eggs=excluded_eggs
    )


def arm_shortfall_reason(arm: str, primary_reason: str | None) -> str | None:
    """Return the shortfall flag an arm's run declares: the primary's, and the arm's removal.

    An arm reads the windows matched on the primary analysis's cells (amendment 2026-11-26,
    second entry), so removing an egg's trials can take a window off the active-egg set its
    event was matched on. That is not §6.7's fallback, and it is not a reason to refuse the arm:
    the run declares it, and :attr:`gcpsig.network.phase5.Phase5Result.baselines_off_event_set`
    counts what it did.
    """
    if arm == "primary":
        return primary_reason
    removal = (
        f"§8's {arm} arm reads the windows matched on the primary analysis's cells (amendment "
        f"2026-11-26, second entry), so its removal can take a window off its event's active-egg "
        f"set, or leave an egg with no measured second, which §6.7 leaves out of the window's "
        f"matrices (amendment 2026-12-06, sixth entry); baselines_off_event_set counts the "
        f"baselines whose Phase-5 eggs it left off their event's."
    )
    return removal if primary_reason is None else f"{primary_reason}. {removal}"


def read_arm(
    prepared: PreparedPhase5,
    config: Phase5Config,
    window_of: WindowSource,
    *,
    arm: str = "primary",
    primary_window_of: WindowSource | None = None,
) -> Phase5Arm:
    """Read Phase 5 under both rules on one window source, and zone it (§7.4).

    Every window and tile is read on its Phase-5 eggs (:func:`gcpsig.network.phase5.phase5_eggs`),
    and the eggs left out are counted over the windows and tiles each reading keeps in its
    contrast (the owner's decision of 2026-12-08, item 28 (a)). On the primary analysis a window or
    tile left with fewer than two eggs is left out of the contrast and counted (§6.7, amendment
    2026-12-06, eighth entry): the central reading's by :func:`gcpsig.network.phase5.run_phase5`,
    the period reading's by :func:`gcpsig.network.inputs.period_tiles`. On one of §8's arms, one
    the arm's removal left so refuses the arm's run (§8, amendment 2026-12-06, sixth entry), and
    one already so in the primary reading is left out, as the primary leaves it out
    (:func:`_arm_rule`; the owner's decision of 2026-12-08, item 27 (a)).

    A reading left with fewer than two event windows or two baseline windows, or a period reading
    left with no block, is recorded not run with its reason (§6.7, amendment 2026-12-07, second
    entry): :class:`gcpsig.network.phase5.Phase5ReadingNotRunError` and
    :class:`gcpsig.network.inputs.PeriodReadingLeftNoBlockError`, each carrying what was left out.
    With one reading not run Phase 5 is read by the other alone, its p not doubled; with neither,
    nothing carries and the zone is :data:`NOT_RUN_ZONE`. A reading given too few windows before
    any is left out is recorded not run too, on its own reason.

    ``primary_window_of`` is the primary analysis's window source, which an arm's read needs: a
    window or tile the arm leaves short is judged on the primary analysis's at the same start, and
    a refusal names the eggs the arm's removal took off the window, those active in the primary
    analysis's window and not in the arm's (:class:`Phase5ArmRefusedError`). The primary's own read
    leaves it ``None``.

    Raises
    ------
    Phase5ArmRefusedError
        On an arm, at the first window or tile its removal left with fewer than two Phase-5 eggs.
    ValueError
        If an arm is read without ``primary_window_of``, before any window is read.
    """
    if arm != "primary" and primary_window_of is None:
        raise ValueError(
            f"the {arm} arm is read beside the primary analysis's windows (primary_window_of), so "
            "that a refusal can name the eggs its removal took"
        )
    central: CentralWindows = central_windows(None, prepared.matched, window_of=window_of)
    # §6.7: the primary reading leaves a window or tile with fewer than two Phase-5 eggs out of
    # its contrast; §8 refuses an arm's run on one the arm's removal made short, and the arm leaves
    # one already short out, as the primary does (amendment 2026-12-06, sixth and eighth entries;
    # the owner's decision of 2026-12-08, item 27 (a)).
    short: ShortWindows | ShortWindowRule = "leave_out"
    if arm != "primary":
        assert primary_window_of is not None  # an arm read without it is refused above
        short = _arm_rule(primary_window_of)
    result: Phase5Result | None = None
    central_not_run: CentralNotRun | None = None
    try:
        result = run_phase5(
            central.events,
            central.baselines,
            B=config.B,
            seed=_run_seed(config, 0),
            exploratory_reason=config.exploratory_reason,
            active_set_shortfall_reason=arm_shortfall_reason(arm, central.shortfall_reason()),
            null_draws=config.null_draws,
            baseline_events=central.baseline_events,
            bootstrap_resamples=config.bootstrap_resamples,
            bootstrap_seed=_run_seed(config, 1),
            short_windows=short,
        )
    except Phase5WindowLeftShortError as left:
        assert primary_window_of is not None  # the primary leaves short windows out
        raise _refusal(arm, "window", left, _whose(central, left), primary_window_of) from left
    except Phase5ReadingNotRunError as none:
        # §6.7: no contrast, so recorded not run with its reason (amendment 2026-12-07, second
        # entry); what the rules left out is reported as where it ran.
        central_not_run = CentralNotRun(str(none), none.n_events, none.n_baselines)
        own, baselines_out, without = (
            none.event_windows_left_out,
            none.baseline_windows_left_out,
            none.events_without_baseline,
        )
    else:
        own, baselines_out, without = (
            result.event_windows_left_out,
            result.baseline_windows_left_out,
            result.events_without_baseline,
        )
    period: PeriodPhase5Result | None = None
    period_not_run: str | None = None
    # §6.7's number left out, over the tiles the reading keeps (the owner's decision of 2026-12-08,
    # item 28 (a)): none where the reading kept none.
    tiles_with_eggs_out = eggs_out = 0
    try:
        read = period_tiles(
            None,
            prepared.period,
            null_draws=config.null_draws,
            exploratory_reason=config.exploratory_reason,
            window_of=window_of,
            short_tiles=short,
        )
    except Phase5WindowLeftShortError as left:
        assert primary_window_of is not None  # the primary leaves short tiles out
        raise _refusal(arm, "tile", left, "the tile", primary_window_of) from left
    except PeriodReadingLeftNoBlockError as none:
        period_not_run = str(none)
        tiles_out, positions_out, blocks_out = (
            none.tiles_left_out,
            none.positions_left_out,
            none.blocks_left_out,
        )
    else:
        period = period_phase5_test(
            list(read.triples),
            n_permutations=config.B,
            exploratory_reason=config.exploratory_reason,
        )
        tiles_out, positions_out, blocks_out = (
            read.tiles_left_out,
            read.positions_left_out,
            read.blocks_left_out,
        )
        tiles_with_eggs_out, eggs_out = read.tiles_with_eggs_left_out, read.eggs_left_out
    reading = _carrying(result, period, config)
    zone = NOT_RUN_ZONE if reading is None else zone_of_carrying(reading)
    return Phase5Arm(
        central_result=result,
        period_result=period,
        carrying=reading,
        zone=zone,
        fell_back=central.fell_back,
        period_tiles_with_eggs_left_out=tiles_with_eggs_out,
        period_eggs_left_out=eggs_out,
        events_left_out=tuple(central.event_ids[k] for k in own),
        baseline_windows_left_out=len(baselines_out),
        events_without_baseline=tuple(central.event_ids[k] for k in without),
        period_tiles_left_out=tiles_out,
        period_positions_left_out=positions_out,
        period_blocks_left_out=blocks_out,
        central_not_run=central_not_run,
        period_not_run=period_not_run,
    )


def _arm_rule(primary_window_of: WindowSource) -> ShortWindowRule:
    """Return §8's rule for a window or tile an arm leaves with fewer than two Phase-5 eggs.

    The owner's decision of 2026-12-08 (item 27 (a), amendment 2026-12-08, eighteenth entry): only a
    window or tile the arm's removal made short refuses the arm's Phase-5 run; one with fewer than
    two Phase-5 eggs in the primary reading is left out of the arm's contrast, as the primary
    reading leaves it out (§6.7). The primary reading's window at the same start and length is read
    through ``primary_window_of`` and judged by :func:`gcpsig.network.phase5.left_short`, the test
    the primary reading leaves a window out by. The rule is asked only of a window the arm leaves
    short, so the primary's windows are read again only there.
    """

    def rule(window: Window) -> ShortWindows:
        primary = primary_window_of(window.t_start, window.duration_seconds)
        return "leave_out" if left_short(primary) is not None else "refuse"

    return rule


def zone_of_carrying(reading: Phase5Reading) -> Phase5Zone:
    """Return §7.1's zone of Phase 5's carrying ``reading``, and what §7.4 reads from it.

    Its interval is read only at ``p ≥ 0.20`` (:data:`INTERVAL_P`), where it separates the clean
    null from the tension cell; below it the flag is not consulted. It is read one-sided, wholly
    above 0, on the side the permutation p tests, as Tests A and B read theirs
    (:attr:`gcpsig.network.period.Phase5Reading.interval_excludes_null`), whichever reading
    carries: an interval wholly below 0 beside p ≥ 0.20 says, as the p does, that nothing is there,
    and reads the clean null.

    The one reading of Phase 5's zone: the archive run zones each arm's carrying reading with it,
    and the generator routing zones each synthetic replicate's Phase 5 with it
    (:func:`gcpsig.controls.runners.generator_routing.route_replicate`), so the measurement reads
    the side the run does.

    References
    ----------
    - ``docs/pre_registration.md`` §7.1, §7.4 (preamble); Appendix A's Phase-5 event-bootstrap
      interval row, "read one-sided (wholly above 0)" (amendment 2026-11-29, ninth entry).
    - The owner's decision of 2026-12-08 on review round 2's I1 (option (b)): Phase 5 is read
      one-sided like Tests A and B; §7.1's Phase-5 line ("keeps the two-sided reading",
      amendment 2026-11-14, second entry) is amended to match by amendment 2026-12-08, fifteenth
      entry.
    """
    # §7.1 reads the interval only at p ≥ 0.20; below it the flag is not consulted.
    excludes = reading.interval_excludes_null if reading.p >= INTERVAL_P else False
    return read_phase5(
        reading.p,
        reading.statistic,
        effect_floor=reading.floor,
        effect_ci_excludes_null=excludes,
    )


def _carrying(
    result: Phase5Result | None, period: PeriodPhase5Result | None, config: Phase5Config
) -> Phase5Reading | None:
    """Return the reading carrying Phase 5's p from the readings that ran (§6.7).

    Both: twice the smaller p, at most 1 (:func:`gcpsig.network.period.phase5_two_rules`). One:
    that reading alone, its p not doubled (amendment 2026-12-07, second entry). Neither: ``None``.
    """
    if result is not None and period is not None:
        return phase5_two_rules(
            float(result.joint_headline.p_value),
            float(result.joint_headline.observed),
            config.effect_floor,
            period,
            config.period_floor,
            central_interval=result.joint_interval,
        )
    if result is not None:
        return phase5_central_alone(
            float(result.joint_headline.p_value),
            float(result.joint_headline.observed),
            config.effect_floor,
            result.joint_interval,
        )
    if period is not None:
        return phase5_period_alone(period, config.period_floor)
    return None


def _whose(central: CentralWindows, short: Phase5WindowLeftShortError) -> str:
    """Name the central window ``short`` met: an event's, or a baseline of an event."""
    for event_id, window in zip(central.event_ids, central.events, strict=True):
        if window.t_start == short.start and window.duration_seconds == short.duration_seconds:
            return f"event {event_id}'s window"
    for k, window in zip(central.baseline_events, central.baselines, strict=True):
        if window.t_start == short.start and window.duration_seconds == short.duration_seconds:
            return f"a baseline of event {central.event_ids[k]}"
    return "a window"


def _refusal(
    arm: str,
    unit: str,
    short: Phase5WindowLeftShortError,
    what: str,
    primary_window_of: WindowSource,
) -> Phase5ArmRefusedError:
    """Return §8's refusal at the window or tile ``short`` met, with the eggs the removal took.

    The arm's window's active eggs are its Phase-5 eggs and those left out for zero variance
    (:func:`gcpsig.network.phase5.left_short`); the eggs the removal took are the primary
    analysis's window's active eggs at the same start that are neither.
    """
    kept = {*short.eggs, *short.left_out}
    primary = primary_window_of(short.start, short.duration_seconds)
    removed = tuple(e for e in primary.egg_ids if e not in kept)
    return Phase5ArmRefusedError(
        arm, unit, short.start.isoformat(), what, short.eggs, short.left_out, removed
    )


def run_phase5_on_archive(
    prepared: PreparedPhase5,
    config: Phase5Config,
    processed_dir: Path | str,
    *,
    error_list_dir: Path | str | None = None,
) -> Phase5Run:
    """Run Phase 5 on the archive under both rules, and §8's arms beside it.

    ``error_list_dir`` is the archive cleaned with GCP's error list applied; without one that arm
    is recorded as not run.

    Raises
    ------
    ProtocolViolationError
        If ``config.B`` is below the pre-registered floor and the run gives no exploratory reason
        (:func:`gcpsig.mmd.permutation.require_prereg_permutations`), before any window is read.
    """
    require_prereg_permutations(
        config.B, context="Phase 5 on the archive", exploratory_reason=config.exploratory_reason
    )
    primary_window_of = window_source(processed_dir)
    primary = read_arm(prepared, config, primary_window_of)
    sources: Mapping[str, Path | str | None] = {
        "out_of_bound_excluded": processed_dir,
        "error_list": error_list_dir,
    }
    arms: dict[str, Phase5Arm] = {}
    refused: dict[str, str] = {}
    refusals: dict[str, dict[str, object]] = {}
    for arm in ARMS:
        source = sources[arm]
        if source is None:
            refused[arm] = "not run: no archive with GCP's error list applied was given"
            continue
        try:
            arms[arm] = read_arm(
                prepared,
                config,
                window_source(source, arm),
                arm=arm,
                primary_window_of=primary_window_of,
            )
        except Phase5ArmRefusedError as refusal:
            refusals[arm] = refusal.record()
    return Phase5Run(primary=primary, arms=arms, refused_arms=refused, refusals=refusals)


def _float_or_none(value: float | None) -> float | None:
    return None if value is None else float(value)


def _summary_test_record(test: SummaryTest) -> dict[str, float]:
    """One per-summary test as the record carries it: its two p's, its statistic and its means."""
    return {
        "p": float(test.headline.p_value),
        "statistic": float(test.headline.observed),
        "rbf_p": float(test.robustness.p_value),
        "event_mean": float(test.event_mean),
        "baseline_mean": float(test.baseline_mean),
    }


def _windows_left_out_record(arm: Phase5Arm) -> dict[str, Any]:
    """Return the windows left with fewer than two Phase-5 eggs, out of the contrast (§6.7).

    The events whose own window was, the baseline windows, and the events §4.5's rule took out once
    each of their baselines was (amendment 2026-12-06, eighth entry).
    """
    return {
        "event": [int(e) for e in arm.events_left_out],
        "baseline": int(arm.baseline_windows_left_out),
        "events_without_baseline": [int(e) for e in arm.events_without_baseline],
    }


def _reading_record(r: Phase5Reading | None) -> dict[str, Any]:
    """Return the carrying reading's five fields; each ``None`` where neither ran (§6.7)."""
    if r is None:
        return dict.fromkeys(("p", "carrier", "statistic", "floor", "interval"))
    return {
        "p": r.p,
        "carrier": r.carrier,
        "statistic": r.statistic,
        "floor": r.floor,
        "interval": r.interval,
    }


def _period_record(arm: Phase5Arm) -> dict[str, Any]:
    """Return the period reading, or its reason and its blocks (none) where not run (§6.7)."""
    if arm.period_result is None:
        # Amendment 2026-12-07, second entry: no block, so no contrast and nothing computed.
        return {"not_run": arm.period_not_run, "n_blocks": 0}
    return {**asdict(arm.period_result), "not_run": None}


def _central_record(arm: Phase5Arm) -> dict[str, Any]:
    """Return the central reading, or its reason and the windows kept where not run (§6.7)."""
    c = arm.central_result
    if c is None:
        # Amendment 2026-12-07, second entry: fewer than two windows a side, so no contrast and
        # nothing computed; what the rules left out is reported as where it ran.
        why = arm.central_not_run
        assert why is not None
        return {
            "not_run": why.reason,
            "n_events": int(why.n_events),
            "n_baselines": int(why.n_baselines),
            "windows_left_out": _windows_left_out_record(arm),
        }
    d2 = c.second_moment.result
    return {
        "not_run": None,
        "p": float(c.joint_headline.p_value),
        "statistic": float(c.joint_headline.observed),
        "interval": c.joint_interval,
        "linear_p": float(c.joint_robustness.p_value),
        "n_events": c.n_event_windows,
        "n_baselines": c.n_baseline_windows,
        "null_draws": c.null_draws,
        "baselines_off_event_set": c.baselines_off_event_set,
        "active_set_shortfall": c.active_set_shortfall,
        # §6.7: "Report p-values for each summary statistic individually and for the joint MMD
        # on the triple"; the three per-summary tests take the linear kernel as the headline
        # (``p``, ``statistic``) and the RBF as robustness (``rbf_p``). Stated beside the
        # joint, deciding nothing: §7.4 reads Phase 5 by the joint.
        "summary_tests": {name: _summary_test_record(getattr(c, name)) for name in SUMMARY_NAMES},
        # Each window's eggs left out of its matrices, their series of zero variance, in
        # window order: §6.7 reports the number left out (amendment 2026-12-06, sixth entry).
        "eggs_left_out": {
            "event": [int(n) for n in c.event_eggs_left_out],
            "baseline": [int(n) for n in c.baseline_eggs_left_out],
        },
        "windows_left_out": _windows_left_out_record(arm),
        # §6.7's exploratory D⁽²⁾ and its 1/IPR diagnostic, for §12.1's ledger (the outcome
        # composer's reader; s1-phase5-exploratory-arm). D⁽²⁾ gates nothing.
        "second_moment": {
            # None where D⁽²⁾ is not run, with the reason (amendment 2026-12-06, eighth entry).
            "p": None if d2 is None else float(d2.p_value),
            "statistic": None if d2 is None else float(d2.observed),
            "event_mean": _float_or_none(c.second_moment.event_mean),
            "baseline_mean": _float_or_none(c.second_moment.baseline_mean),
            "not_run": c.second_moment.not_run,
            # Each window's count of pairs with no D² value, in window order: §6.7 reports
            # the number left out per window (amendment 2026-12-04, third entry).
            "event_pairs_left_out": [int(n) for n in c.second_moment.event_pairs_left_out],
            "baseline_pairs_left_out": [int(n) for n in c.second_moment.baseline_pairs_left_out],
            # The windows with no valued pair, so no D², left out of its contrast (amendment
            # 2026-12-06, sixth entry).
            "event_windows_left_out": int(c.second_moment.event_windows_left_out),
            "baseline_windows_left_out": int(c.second_moment.baseline_windows_left_out),
        },
        "diagnostics": {
            "event_inverse_participation": float(c.diagnostics.event_inverse_participation),
            "baseline_inverse_participation": float(c.diagnostics.baseline_inverse_participation),
        },
    }


def _arm_record(arm: Phase5Arm) -> dict[str, Any]:
    return {
        "zone": asdict(arm.zone),
        "reading": _reading_record(arm.carrying),
        "central": _central_record(arm),
        "period": _period_record(arm),
        # The period reading's tiles that left eggs out, and the eggs left out (§6.7).
        "period_eggs_left_out": {
            "tiles": arm.period_tiles_with_eggs_left_out,
            "eggs": arm.period_eggs_left_out,
        },
        # The period reading's tiles left with fewer than two Phase-5 eggs, the block positions
        # they took out, and the events whose block kept none (amendment 2026-12-06, eighth entry).
        "period_tiles_left_out": {
            "tiles": int(arm.period_tiles_left_out),
            "positions": int(arm.period_positions_left_out),
            "blocks": [int(e) for e in arm.period_blocks_left_out],
        },
        "fell_back": list(arm.fell_back),
    }


def baseline_shortfall(prepared: PreparedPhase5) -> dict[str, Any]:
    """Return §4.5's shortfall report on Phase 5's own match, as the record carries it.

    §4.5: "If the draw finds fewer than 10 matches, those it finds are used ..., and the event is
    listed by its registry id in the record, reported and deciding nothing" (amendment 2026-12-09,
    sixth entry, where it read "If fewer than 10 matches exist, the maximum available are used";
    amendment 2026-12-08, ninth entry, where it read "the event is flagged in a sensitivity
    analysis stratum"), and the number of events short of ten because of criterion 5 specifically
    is reported, with the number short because of criterion 6 beside it (amendment 2026-11-28).
    §6.7 makes Phase 5's own draw, preferring the exact active-egg set and falling back to §4.5's
    ±2 count "with its shortfall flag" (:func:`prepare_phase5`). The counts are Phase 3's
    (:func:`gcpsig.supervised.phase3.reports.exclusion_report`), over the matched events, those
    with at least one baseline: an event with none is listed ``unmatched``.

    ``events`` flags each event drawn fewer than ten baselines, in the order of the record's
    ``events``: its id, its count, its three causes as :class:`gcpsig.eventset.matching.MatchedWindow`
    reads them (:func:`gcpsig.eventset.matching.short_causes`), and the sizes and capacities they
    are read from. A cause is read from capacities, the most non-overlapping baselines that fit
    (the owner's decision of 2026-12-09, item 20 (a)), of the candidates Phase 5's draw read and
    would read, the preference applied with and without the criterion (§4.5, amendment
    2026-12-09, sixth entry):

    - **because of criterion c** when at most nine fit among the candidates the draw read and ten
      or more among those it would read with c alone lifted. Where the draw read the exact-set
      candidates (``exact_active_set`` true), those are ``exact_pool_capacity`` and
      ``exact_pool_capacity_without_criterion_c``. Where it fell back to the ±2 pool, they are
      ``pool_capacity`` and, with c lifted, the exact set's capacity without c where any
      exact-set candidate meets every other criterion (the preference would read those), the
      pool's without c otherwise;
    - **by the draw's order** when ten fit among the candidates the draw read and it found fewer.

    The ±2 pool's sizes and capacities are kept beside the exact set's, so the record carries what
    each cause was read from. An exact-set draw short only because the exact set is thin, however
    much room the ±2 pool holds, counts under none of the three, as §4.5 says.

    References
    ----------
    - ``docs/pre_registration.md`` §4.5, §6.7.
    - ``docs/amendments.md`` 2026-11-28 (criterion 6 and its count); 2026-12-09, sixth entry (what
      "because of" a criterion means, and Phase 5's reading of it).
    - The owner's decision of 2026-12-09, item 20 (a): the causes read from the capacities; and of
      2026-12-11 on the delta round's PB-K1: Phase 5's causes follow §4.5's text, which until then
      the record had read on the ±2 pool.
    """
    short = [(w, m) for w, m in prepared.matched if m.short]
    return {
        "events": [
            {
                "event": int(w.event_id),
                "baselines": len(m.baselines),
                **short_causes(m),
                "exact_active_set": m.exact_active_set,
                "exact_pool_size": m.exact_pool_size,
                "exact_pool_capacity": m.exact_pool_capacity,
                "exact_pool_capacity_without_criterion_5": m.exact_pool_capacity_without_coverage,
                "exact_pool_capacity_without_criterion_6": m.exact_pool_capacity_without_share,
                "pool_size": m.pool_size,
                "pool_size_without_criterion_5": m.pool_size_without_coverage,
                "pool_size_without_criterion_6": m.pool_size_without_share,
            }
            for w, m in short
        ],
        "short_matches": len(short),
        "short_because_of_criterion_5": sum(1 for _, m in short if m.short_because_of_coverage),
        "short_because_of_criterion_6": sum(1 for _, m in short if m.short_because_of_share),
        "short_by_draw_order": sum(1 for _, m in short if m.short_by_draw_order),
    }


def phase5_record(run: Phase5Run, prepared: PreparedPhase5) -> dict[str, Any]:
    """Return the record's body: its layout version, the primary reading, §8's arms, who was read.

    ``baseline_shortfall`` is §4.5's shortfall report on Phase 5's own match
    (:func:`baseline_shortfall`). An arm is run (``arms``), not run for want of an archive
    (``not_run``), or refused at a window or tile (``refused``, amendment 2026-12-06, sixth
    entry), once. Each arm's central block
    carries the joint test (``p``, ``statistic``, ``linear_p``) and §6.7's three per-summary tests
    (``summary_tests``, by :data:`gcpsig.network.phase5.SUMMARY_NAMES`), whose headline p's are
    :attr:`gcpsig.network.phase5.Phase5Result.primary_p_values` (:data:`RECORD_SCHEMA_VERSION`).
    Each arm's central and period blocks state ``not_run``: ``None`` where the reading ran, its
    reason where it is recorded not run, the block then holding only what was kept and left out
    (amendment 2026-12-07, second entry). ``window_sharing`` states the windows read once and those
    that partly overlap (§4.2, the owner's decision of 2026-12-08, item 25 (a)), and the period
    rule's read-once pass on its tiles (``period_tiles``; amendment 2026-12-09, seventh entry).
    """
    return {
        "schema_version": RECORD_SCHEMA_VERSION,
        "primary": _arm_record(run.primary),
        "arms": {name: _arm_record(arm) for name, arm in run.arms.items()},
        "not_run": dict(run.refused_arms),
        "refused": {name: dict(why) for name, why in run.refusals.items()},
        "events": [w.event_id for w, _ in prepared.matched],
        "unmatched": list(prepared.unmatched),
        "baseline_shortfall": baseline_shortfall(prepared),
        "period_events": list(prepared.period.event_ids),
        "window_sharing": prepared.window_sharing,
    }


def write_phase5_record(
    record: Mapping[str, Any], path: Path, *, config: Phase5Config
) -> dict[str, Any]:
    """Write the Phase-5 record once, under its provenance; return what was written.

    The provenance is the import manifest
    (:func:`gcpsig.controls.runners._verdict.import_manifest`), the config and the streams, as
    Phase 3's record carries them. A run that is not exploratory refuses a tree the manifest does
    not call clean, since such a record could not be tied to R.

    Raises
    ------
    RuntimeError
        If the tree is not clean and the run is not exploratory.
    FileExistsError
        If ``path`` exists.
    """
    from gcpsig.controls.runners._verdict import import_manifest

    manifest = import_manifest()
    if not manifest.get("clean") and config.exploratory_reason is None:
        raise RuntimeError("the code tree is not clean, so the record cannot be tied to R")
    doc = {
        **record,
        "provenance": {
            "import_manifest": manifest,
            "config": asdict(config),
            "streams": dict(STREAMS),
        },
    }
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2, sort_keys=True)
    return doc
