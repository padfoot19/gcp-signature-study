r"""Phase 3's tests on the contrasts, and §7.1's zones, §7.2's verdict and §7.6's locus.

Step 7 of the Phase-3 driver (``docs/preregistration_design_notes.md`` 2026-11-14). It takes the
contrasts' feature matrices (:mod:`gcpsig.supervised.phase3.features`) and the registered values
(:class:`Phase3Config`), and calls the tests' own entry points. Nothing here re-implements a test.

- **Test A** (§6.1). The 24 cells: T ∈ {60, 300, 900, 3600}, L ∈ {4, 5, 6}, linear and RBF, at
  τ_s\* = 3 and the selected c. The headline is T = 900, L = 5, linear. Under §5.3's two window
  rules (amendment 2026-11-25) its decision p is twice the smaller of the headline cell's p and the
  period rule's pair p, at most 1, and the reading with the smaller p carries, the central one on a
  tie (:func:`read_test_a`).
- **Test B** (§6.2). At the headline and the selected c. Its zone p is the carrying rule's
  family-wise p under the registered control: the central Test B's or the period rule's, the
  single-step maxT p, or Bonferroni's under §10's fallback (:func:`zone_test_b_two_rules`).
- **Test C** (§6.3). At L = 5. Its zone p is twice the smaller of its two readings'
  label-permutation p, at most 1: the central contrast's and the period rule's, each from permuted
  AUCs computed in blocks elsewhere (:func:`gcpsig.supervised.test_c.label_permutation_aucs`,
  :func:`read_test_c_two_rules`).
- **Zones** (§7.1, under two window rules: amendment 2026-11-25, and its third entry for the
  interval). Each reads the carrying reading's effect and interval.
  - p < 0.005: the effect against its floor. Tests A and B read Test A's carrying statistic: the
    headline total MMD² against §9.2's threshold, or the period rule's carrying half against that
    half's floor. Test C reads the carrying reading's AUC against its floor, §6.3's or the period
    reading's.
  - p ≥ 0.20: the interval, read on the side the p tests. Tests A and B read Test A's carrying
    interval: the event bootstrap (§6.9.5's convention, 10,000 resamples) or the period rule's
    permutation shift. Test C reads the carrying reading's permutation-shift interval on its own
    label permutations, which the caller passes (amendment 2026-11-19).
- **The verdict** (§7.2): :func:`gcpsig.supervised.combination.combined_verdict` with Test D's
  robustness, read on the carrying rule's own p under §6.4's four smallest perturbations
  (:func:`window_robust_two_rules`).
- **§7.6's locus** when Test A rejects (clean rejection or marginal). It is read on the carrying
  rule's Test B at L = 5, c = 0.5 and τ_s = 3, whatever c §9.1 selects (:func:`locus_input`: the
  central rule's, or the period rule's on one row a schedule), through ``outcome.locus_for``.

**Seeds** (§11). Every permutation test is called with ``seed=None``, so it draws from
``SeedSequence([RNG_SEED, n_e, n_b])``, the harness rule (:func:`gcpsig.mmd.permutation.
_resolve_rng`), n_e and n_b the test's own event and baseline rows. The record names that rule
(``provenance.seed_rule``, :data:`gcpsig.supervised.phase3.record.SEED_RULE`); the counts are each
contrast's, which the run re-derives, and §6.1's cells do not record theirs (until round 1, seams
S2, this said the record named the rule and the counts, and it named neither). The event bootstrap
and Test C's cross-validation draw from their own streams beside ``RNG_SEED``, fixed here
(:data:`BOOTSTRAP_STREAM`, and Test C's ``seed``); every stream is in the record's
``provenance.streams`` (:data:`gcpsig.supervised.phase3.record.STREAMS`).

References
----------
- ``docs/pre_registration.md`` §6.1–§6.4, §7.1, §7.2, §7.6, §11, Appendix A.
- ``docs/amendments.md`` 2026-11-09 and 2026-11-14 (second entry).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import numpy as np

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import RNG_SEED
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_window, registered_occupancy
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow
from gcpsig.mmd import B_PREREG
from gcpsig.mmd.bootstrap import event_bootstrap_interval, interval_above_zero
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.signature import LOCKED_DEPTHS
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import locus_for
from gcpsig.supervised.period_rule import Half, PeriodResult, Rule, combined_p
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.test_a import KernelName, TestAResult, run_test_a_on_features
from gcpsig.supervised.test_b import (
    FAMILY_WISE_CONTROLS,
    FamilyWiseControl,
    TestBResult,
    run_test_b_on_features,
)
from gcpsig.supervised.test_c import (
    TestCResult,
    auc_interval_above_chance,
    run_test_c_on_features,
)
from gcpsig.supervised.test_d import PERTURBATION_LABELS, TestDResult, run_test_d, window_robust

if TYPE_CHECKING:
    # The schema imports this module (for BOOTSTRAP_RESAMPLES), so the annotation alone is imported.
    from gcpsig.registered import RegisteredValues

HEADLINE_T: Final[int] = 900
HEADLINE_DEPTH: Final[int] = 5
HEADLINE_KERNEL: Final[KernelName] = "linear"
KERNELS: Final[tuple[KernelName, ...]] = ("linear", "rbf")
#: §7.6 reads its cuts at c = 0.5 whatever c is selected (amendment 2026-10-01, second entry).
LOCUS_C: Final[float] = 0.5
#: §7.1's event bootstrap for Tests A and B (amendment 2026-11-14, second entry).
BOOTSTRAP_RESAMPLES: Final[int] = 10_000
#: The event bootstrap's stream tag beside ``RNG_SEED``; no other stream uses it.
BOOTSTRAP_STREAM: Final[int] = 7_101

TestACell = tuple[int, int, KernelName]


@dataclass(frozen=True)
class Phase3Config:
    """The registered values Phase 3 reads.

    They come from ``configs/registered.yaml`` after the calibration commit K
    (:meth:`from_registered`). Before K the protocol's provisional values are read from Appendix
    A, written into a file of that form under a scratch path for a dry run, or a test constructs
    this.
    """

    #: §9.1's selected c.
    c_phi: float
    #: §9.2's threshold: the headline total MMD² at which an effect is a clean rejection (Tests A
    #: and B).
    effect_threshold: float
    #: §6.3's AUC floor (Test C).
    auc_floor: float
    #: §9.2's floors for the second window rule's two halves (amendment 2026-11-25): the
    #: sign-keeping half's and the sign-flipping half's statistic at their own 80%-power points.
    period_floor_keep: float
    period_floor_flip: float
    #: §9.2's floor for the second window rule's Test C reading: its AUC at the spread point.
    period_auc_floor: float
    B: int = B_PREREG
    bootstrap_resamples: int = BOOTSTRAP_RESAMPLES
    #: Test C's cross-validation seed.
    test_c_seed: int = RNG_SEED
    root_seed: int = RNG_SEED
    #: Why a run uses B below 10,000; passed to the tests' own guard
    #: (:func:`gcpsig.mmd.permutation.require_prereg_permutations`), which refuses such a B
    #: without one. ``None`` for every pre-registered run.
    exploratory_reason: str | None = None
    #: Test B's family-wise control, which §7.2 zones Test B on: §6.2's single-step max-statistic,
    #: or §10's Bonferroni fallback when the §9 trigger fired
    #: (:func:`gcpsig.controls.runners.test_b_fallback.fallback_control`, amendment 2026-11-14,
    #: third entry). K registers it.
    test_b_family_wise: FamilyWiseControl = "max_statistic"

    def __post_init__(self) -> None:
        """Refuse a value no registered configuration could hold."""
        for name in (
            "c_phi",
            "effect_threshold",
            "auc_floor",
            "period_floor_keep",
            "period_floor_flip",
            "period_auc_floor",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number; got {value!r}")
        if self.c_phi <= 0:
            raise ValueError(f"c_phi must be positive; got {self.c_phi}")
        for name in ("auc_floor", "period_auc_floor"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} must be an AUC; got {getattr(self, name)}")
        if self.B < 1 or self.bootstrap_resamples < 1:
            raise ValueError("B and bootstrap_resamples must be positive")
        if self.test_b_family_wise not in FAMILY_WISE_CONTROLS:
            raise ValueError(
                f"test_b_family_wise must be one of {FAMILY_WISE_CONTROLS}; got "
                f"{self.test_b_family_wise!r}"
            )
        for name in ("period_floor_keep", "period_floor_flip"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive; got {getattr(self, name)}")
        # The driver is the verdict layer: B is held to §6.1's floor here, before any test runs,
        # as well as inside each test (``tests/audit/test_permutation_floor_wiring.py``).
        require_prereg_permutations(
            self.B, context="Phase 3 on the archive", exploratory_reason=self.exploratory_reason
        )

    @classmethod
    def from_registered(cls, values: RegisteredValues) -> Phase3Config:
        """Return the config K registered, every field from ``configs/registered.yaml``.

        §9.1's c; §9.2's threshold and the period readings' floors; §6.3's AUC floor; §10's Test B
        control; and the fixed values the file echoes: B, the event bootstrap's resamples and the
        seed, which seeds Test C's cross-validation as well. A registered run has no exploratory
        reason. Read the file with :func:`gcpsig.registered.load_registered`, which validates each
        value's domain; this config's own guards run again.

        References
        ----------
        - ``docs/pre_registration.md`` §9, §10, Appendix A; the registry entry
          ``s1-registered-values``.
        """
        floors = values.floors
        return cls(
            c_phi=values.c_phi,
            effect_threshold=values.effect_threshold,
            auc_floor=floors.test_c_auc,
            period_floor_keep=floors.period_keep,
            period_floor_flip=floors.period_flip,
            period_auc_floor=floors.period_test_c_auc,
            B=values.fixed.B,
            bootstrap_resamples=values.fixed.bootstrap_resamples,
            test_c_seed=values.fixed.seed,
            root_seed=values.fixed.seed,
            test_b_family_wise=values.test_b_family_wise,
        )

    def period_floor(self, half: Half) -> float:
        """Return the floor of one half of the second window rule's statistic (§9.2)."""
        if half == "keep":
            return self.period_floor_keep
        if half == "flip":
            return self.period_floor_flip
        raise ValueError(f"unknown half {half!r}")


def _headline(contrasts: Mapping[int, ContrastFeatures]) -> ContrastFeatures:
    contrast = contrasts.get(HEADLINE_T)
    if contrast is None:
        raise ValueError(f"no contrast at the headline T = {HEADLINE_T}")
    if contrast.tau != SUBPATH_TAU_HEADLINE:
        raise ValueError(f"the headline contrast is at tau_s = {SUBPATH_TAU_HEADLINE}")
    return contrast


def run_test_a_grid(
    contrasts: Mapping[int, ContrastFeatures], config: Phase3Config
) -> dict[TestACell, TestAResult]:
    r"""Run Test A's 24 cells (§6.1): every T, depth and kernel, at τ_s\* = 3 and the selected c.

    Raises
    ------
    ValueError
        If a locked T has no contrast, a contrast's T is not its key, or one is not at
        τ_s\* = 3.
    """
    missing = sorted(set(LOCKED_DURATIONS) - set(contrasts))
    if missing:
        raise ValueError(f"Test A's grid has no contrast at T = {missing}")
    cells: dict[TestACell, TestAResult] = {}
    for t in LOCKED_DURATIONS:
        contrast = contrasts[t]
        if contrast.duration_seconds != t or contrast.tau != SUBPATH_TAU_HEADLINE:
            raise ValueError(
                f"the contrast keyed T = {t} is at T = {contrast.duration_seconds}, tau_s = "
                f"{contrast.tau}"
            )
        for depth in sorted(LOCKED_DEPTHS):
            events, baselines = contrast.at_depth(depth)
            for kernel in KERNELS:
                cells[(t, depth, kernel)] = run_test_a_on_features(
                    events,
                    baselines,
                    depth=depth,
                    T_seconds=t,
                    c_phi=config.c_phi,
                    kernel=kernel,
                    B=config.B,
                    seed=None,
                    exploratory_reason=config.exploratory_reason,
                )
    return cells


def headline_test_b(
    contrast: ContrastFeatures, config: Phase3Config, *, c_phi: float
) -> TestBResult:
    r"""Run Test B at the headline (T = 900, L = 5, τ_s\* = 3) at ``c_phi``.

    The selected c for its zone, c = 0.5 for §7.6's locus.
    """
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    return run_test_b_on_features(
        events,
        baselines,
        depth=HEADLINE_DEPTH,
        T_seconds=contrast.duration_seconds,
        c_phi=c_phi,
        B=config.B,
        seed=None,
        exploratory_reason=config.exploratory_reason,
        tau=contrast.tau,
    )


#: The contrast arm the second window rule's Test C reading carries (§6.3, amendment 2026-11-25).
PERIOD_ARM: Final[str] = "period"


def period_arm_name(arm: str) -> str:
    """Return the name of the period reading's Test C contrast on one of §8's arms."""
    return f"{PERIOD_ARM}_{arm}"


def is_period_contrast(arm: str) -> bool:
    """Whether a contrast is the period reading's: the headline's, or one of §8's arms'."""
    return arm == PERIOD_ARM or arm.startswith(f"{PERIOD_ARM}_")


def groups_for_test_c(contrast: ContrastFeatures) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    """Return the groups Test C keeps whole and permutes within, or ``None``.

    The period reading's rows are an event's schedules, so its folds keep an event's block whole
    and its permutations pick which schedule of a block is the event (§6.3, amendment
    2026-11-25): the groups are each row's event, on the headline and on §8's arms (amendment
    2026-11-26, second entry). Every other contrast is the registered Test C.
    """
    if not is_period_contrast(contrast.arm):
        return None
    return contrast.event_ids, contrast.baseline_event_ids


def headline_test_c(contrast: ContrastFeatures, config: Phase3Config) -> TestCResult:
    """Run Test C at L = 5 on a contrast's raw features (§6.3: no φ-scaling).

    The period reading's folds are grouped by event (:func:`groups_for_test_c`).
    """
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    return run_test_c_on_features(
        events,
        baselines,
        depth=HEADLINE_DEPTH,
        seed=config.test_c_seed,
        groups=groups_for_test_c(contrast),
    )


def bootstrap_seed(config: Phase3Config) -> int:
    """Return the event bootstrap's seed, from ``SeedSequence(root_seed, (BOOTSTRAP_STREAM,))``."""
    sequence = np.random.SeedSequence(config.root_seed, spawn_key=(BOOTSTRAP_STREAM,))
    return int(sequence.generate_state(1, dtype=np.uint64)[0])


def effect_interval(contrast: ContrastFeatures, config: Phase3Config) -> tuple[float, float]:
    """Return Tests A and B's §7.1 interval: the headline MMD²'s event bootstrap at the selected c.

    The φ-weighted L = 5 features at the selected c, the linear kernel, 10,000 resamples of the
    event rows against the fixed baselines (amendment 2026-11-14, second entry).

    Raises
    ------
    ValueError
        If the bootstrap withholds the interval (too few events).
    """
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    lo, hi = event_bootstrap_interval(
        phi_weight(events, c=config.c_phi, depth=HEADLINE_DEPTH),
        phi_weight(baselines, c=config.c_phi, depth=HEADLINE_DEPTH),
        n_boot=config.bootstrap_resamples,
        seed=bootstrap_seed(config),
    )
    if lo is None or hi is None:
        raise ValueError("the event bootstrap withheld its interval: too few events")
    return lo, hi


class LabelPermutationResult(Protocol):
    """What Test C reads off a contrast's label permutations (``record.LabelPermutationRead``)."""

    @property
    def p(self) -> float:
        """The label-permutation p."""
        ...

    @property
    def interval(self) -> tuple[float, float]:
        """The permutation-shift interval on the same permutations."""
        ...


@dataclass(frozen=True)
class TestAReading:
    """Test A read under §5.3's two window rules: the decision p and the reading that carries it.

    Marked ``__test__ = False`` so pytest does not collect it.
    """

    __test__ = False

    #: Twice the smaller of the central p and the period pair, at most 1 (§5.3, item 6).
    p: float
    carrier: Rule
    #: The carrying reading's statistic and the floor it is read against (§7.1).
    statistic: float
    floor: float
    #: The carrying reading's §7.1 interval: the central event bootstrap, or the period rule's
    #: permutation shift (amendment 2026-11-25, third entry).
    interval: tuple[float, float]


def read_test_a(
    central: TestAResult,
    central_interval: tuple[float, float],
    period: PeriodResult,
    config: Phase3Config,
) -> TestAReading:
    """Return Test A's decision p and its carrying reading (§5.3, item 6; §7.1)."""
    p, carrier = combined_p(central.p_value, period.p_pair)
    if carrier == "central":
        return TestAReading(
            p, carrier, central.mmd_squared, config.effect_threshold, central_interval
        )
    return TestAReading(
        p,
        carrier,
        period.carrying_statistic,
        config.period_floor(period.carrying_half),
        period.interval,
    )


def zone_test_a_two_rules(reading: TestAReading) -> Zone:
    """§7.1's zone for Test A under the two window rules: the decision p, the carrying reading."""
    return zone_of(
        reading.p,
        effect_exceeds_threshold=bool(reading.statistic > reading.floor),
        effect_ci_excludes_null=interval_above_zero(reading.interval),
    )


def carrying_family_wise_p(
    carrier: Rule, central: TestBResult, period: PeriodResult, config: Phase3Config
) -> float:
    """Return Test B's decision p under §5.3's two window rules: the carrying rule's family-wise p.

    ``carrier`` is the rule that carries Test A; the family-wise control is the registered one for
    either rule (``config.test_b_family_wise``). The one derivation: the zone
    (:func:`zone_test_b_two_rules`), the headline p §8's arms are set beside, and each arm's own
    Test B p (:func:`gcpsig.supervised.phase3.reports.arm_rows_two_rules`) all read it. Until
    round 1 (reuse R2) each derived it.
    """
    if carrier == "central":
        return central.family_wise_p_value(config.test_b_family_wise)
    return period.family_wise_p(config.test_b_family_wise)


def zone_test_b_two_rules(
    reading: TestAReading, central: TestBResult, period: PeriodResult, config: Phase3Config
) -> Zone:
    """§7.1's zone for Test B: the carrying rule's family-wise p, Test A's effect conjunct (§6.2).

    The p is :func:`carrying_family_wise_p`'s.
    """
    p = carrying_family_wise_p(reading.carrier, central, period, config)
    return zone_of(
        p,
        effect_exceeds_threshold=bool(reading.statistic > reading.floor),
        effect_ci_excludes_null=interval_above_zero(reading.interval),
    )


def window_robust_two_rules(
    carrier: Rule, central: TestDResult, period_p: Mapping[str, float]
) -> bool:
    """§6.4 under the two window rules: the carrying rule's own p under the four smallest.

    The central rule's is its Test D result's; the period rule's is its pair at each perturbation.
    The combined p is not doubled again (amendment 2026-11-25).
    """
    return central.is_robust if carrier == "central" else window_robust(period_p)


@dataclass(frozen=True)
class TwoRuleRead:
    """Tests A, B and D and the locus's rule, read under §5.3's two window rules."""

    reading: TestAReading
    test_a: Zone
    test_b: Zone
    window_robust: bool


def read_two_rules(
    central_a: TestAResult,
    central_interval: tuple[float, float],
    central_b: TestBResult,
    central_d: TestDResult,
    period: PeriodResult,
    period_d: Mapping[str, float],
    config: Phase3Config,
) -> TwoRuleRead:
    """Return Tests A and B's zones and Test D's robustness on the carrying rule (§5.3, §6.2, §6.4).

    ``period_d`` is the period rule's pair p under each of §6.4's perturbations.
    """
    reading = read_test_a(central_a, central_interval, period, config)
    return TwoRuleRead(
        reading,
        zone_test_a_two_rules(reading),
        zone_test_b_two_rules(reading, central_b, period, config),
        window_robust_two_rules(reading.carrier, central_d, period_d),
    )


@dataclass(frozen=True)
class TestCReading:
    """Test C read under §5.3's two window rules: its decision p and the reading carrying it.

    Marked ``__test__ = False`` so pytest does not collect it.
    """

    __test__ = False

    p: float
    carrier: Rule
    auc: float
    floor: float
    interval: tuple[float, float]


def read_test_c_two_rules(
    central_auc: float,
    central_read: LabelPermutationResult,
    period_auc: float,
    period_read: LabelPermutationResult,
    config: Phase3Config,
) -> tuple[TestCReading, Zone]:
    """Return Test C's reading and zone under the two window rules (§6.3, §7.1).

    Its p is twice the smaller of the two readings' label-permutation p, at most 1; the reading
    with the smaller p carries, the central one on a tie, and its AUC is read against its own
    floor and its own permutation-shift interval.
    """
    p, carrier = combined_p(central_read.p, period_read.p)
    if carrier == "central":
        reading = TestCReading(p, carrier, central_auc, config.auc_floor, central_read.interval)
    else:
        reading = TestCReading(
            p, carrier, period_auc, config.period_auc_floor, period_read.interval
        )
    zone = zone_of(
        p,
        effect_exceeds_threshold=bool(reading.auc > reading.floor),
        effect_ci_excludes_null=auc_interval_above_chance(reading.interval),
    )
    return reading, zone


def locus_input(
    carrier: Rule, central_b: TestBResult, period_locus: Callable[[], TestBResult]
) -> TestBResult:
    """Return the Test B §7.6 reads: the carrying rule's, at c = 0.5.

    The period rule's is computed only when it carries (``period_locus``: Test B on one row a
    schedule, :func:`gcpsig.supervised.phase3.period.period_locus_result`).
    """
    return central_b if carrier == "central" else period_locus()


@dataclass(frozen=True)
class Phase3Verdict:
    """§7.1's three zones, §7.2's verdict and, when it rejects, §7.6's locus."""

    test_a: Zone
    test_b: Zone
    test_c: Zone
    window_robust: bool
    verdict: Verdict
    #: ``None`` unless Test A rejects.
    locus: LevelLocus | None


#: §7.1's zones in which Test A "rejects" for §7.6's heading, as
#: :func:`gcpsig.supervised.outcome.locus_for` reads them: clean rejection or marginal.
TEST_A_REJECTING_ZONES: Final[frozenset[Zone]] = frozenset({Zone.CLEAN_REJECTION, Zone.MARGINAL})


def phase3_verdict(
    test_a: Zone,
    test_b: Zone,
    test_c: Zone,
    *,
    window_robust: bool,
    locus_result: TestBResult | None,
) -> Phase3Verdict:
    """Combine the zones (§7.2) and read §7.6's locus when Test A rejects.

    The locus is read through :func:`gcpsig.supervised.outcome.locus_for`, the one place the
    outcome layer reads §7.6. ``locus_result`` is the carrying rule's Test B at L = 5, c = 0.5 and
    τ_s = 3 (:func:`locus_input`: the central rule's :func:`headline_test_b` with
    ``c_phi=LOCUS_C``, or, when the period rule carries, its Test B on one row a schedule,
    :func:`gcpsig.supervised.phase3.period.period_locus_result`), needed only when Test A rejects.

    Raises
    ------
    ValueError
        If Test A rejects and no ``locus_result`` is given.
    """
    verdict = combined_verdict(test_a, test_b, test_c, window_robust=window_robust)
    rejected = test_a in TEST_A_REJECTING_ZONES
    if rejected and locus_result is None:
        raise ValueError("Test A rejects, so §7.6's locus is read, and needs Test B at c = 0.5")
    locus = locus_for(locus_result, test_a_rejected=rejected)
    return Phase3Verdict(test_a, test_b, test_c, window_robust, verdict, locus)


#: The matching streams' tag beside ``RNG_SEED``: a contrast at T and τ_s draws its baselines from
#: ``SeedSequence(root_seed, spawn_key=(MATCH_STREAM, T, τ_s, k))``, with k = 0 for the headline
#: contrast and k = 1 + i for Test D's i-th perturbation. No other stream uses the tag.
MATCH_STREAM: Final[int] = 7_201


def matching_rng(
    config: Phase3Config, duration_seconds: int, tau: int, contrast: int = 0
) -> np.random.Generator:
    """Return one contrast's matching stream (:data:`MATCH_STREAM`)."""
    return np.random.default_rng(
        np.random.SeedSequence(
            config.root_seed, spawn_key=(MATCH_STREAM, duration_seconds, tau, contrast)
        )
    )


def run_headline_test_d(
    processed_dir: Path | str,
    headline_matched: Sequence[tuple[PlannedWindow, MatchedWindow]],
    *,
    headline: TestAResult,
    index: ArchiveIndex,
    registry: EventRegistry,
    first_day: date,
    last_day: date,
    config: Phase3Config,
    era_epochs: RosterEpochs | None = None,
) -> TestDResult:
    r"""Run Test D (§6.4) on the headline contrast, matching each perturbation as its own contrast.

    Parameters
    ----------
    processed_dir
        The primary analysis's cleaned archive.
    headline_matched
        The headline contrast's event windows and their baselines, in its order: T = 900 and
        τ_s\* = 3, as Test A's headline cell read them.
    headline
        Test A's headline result on those windows, which Test D's unperturbed run must reproduce.
    index, registry, first_day, last_day
        The set's archive index, the registry whose windows no baseline overlaps, and the set.
    era_epochs
        §7.8-D2's frozen epochs when the era check adopted the era-augmented match: each
        perturbation is matched within its window's epoch (:func:`gcpsig.eventset.matching.
        match_window`'s ``epochs``). ``None`` is §4.5's match.

    The registered pass returns each event's headline baselines in the headline's order. Each
    perturbation's pass matches its admitted windows with :func:`gcpsig.eventset.matching.
    match_window`, from a pool of its own (registered windows occupied, then its own draws), with
    the stream :func:`matching_rng` gives perturbation ``i`` (contrast ``1 + i``).

    Raises
    ------
    ValueError
        If the headline contrast is not at T = 900 and τ_s\* = 3, or the registered pass is asked
        for a window other than the next headline window.
    """
    tau = SUBPATH_TAU_HEADLINE
    if any(p.duration_seconds != HEADLINE_T or m.tau != tau for p, m in headline_matched):
        raise ValueError(f"the headline contrast is T = {HEADLINE_T}, tau_s = {tau}")
    directory = Path(processed_dir)

    def windows(starts: Sequence[datetime], duration: int) -> list[Window]:
        return [build_window(directory, start, duration) for start in starts]

    def factory_for(label: str | None) -> Callable[[Window], Sequence[Window]]:
        if label is None:
            remaining = iter(headline_matched)

            def registered(window: Window) -> Sequence[Window]:
                planned, match = next(remaining)
                if (window.t_start, window.duration_seconds) != (
                    planned.t_start,
                    planned.duration_seconds,
                ):
                    raise ValueError(
                        f"Test D asked for {window.t_start.isoformat()}, not the next headline "
                        f"window, {planned.t_start.isoformat()}"
                    )
                return windows(match.baselines, match.duration_seconds)

            return registered
        occupancy = registered_occupancy(registry)
        rng = matching_rng(config, HEADLINE_T, tau, 1 + PERTURBATION_LABELS.index(label))

        def perturbed(window: Window) -> Sequence[Window]:
            matched = match_window(
                window.t_start,
                window.duration_seconds,
                tau=tau,
                index=index,
                first_day=first_day,
                last_day=last_day,
                occupancy=occupancy,
                rng=rng,
                epochs=era_epochs,
            )
            return windows(matched.baselines, matched.duration_seconds)

        return perturbed

    return run_test_d(
        windows([p.t_start for p, _ in headline_matched], HEADLINE_T),
        None,
        baseline_factory_for=factory_for,
        headline=headline,
        depth=HEADLINE_DEPTH,
        c_phi=config.c_phi,
        B=config.B,
        seed=None,
        exploratory_reason=config.exploratory_reason,
        sub_window_tau=tau,
    )
