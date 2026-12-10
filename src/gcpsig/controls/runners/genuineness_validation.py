"""§6.8.6's gate-validation at §9.2's geometry: the verdict the lock-in gate requires.

:mod:`gcpsig.controls.genuineness_control` holds the two-sided control on a small synthetic
geometry with a self-scaling floor, which shows the gate discriminates. This reads it where the
gate operates, at the §9.2 floor (amendment 2026-10-30, seventh entry), by the gate's rule: a
removal that leaves under a third of the effect (amendment 2026-11-19, second entry). This is the
central arm; the period arm, the gate read on a rejection §5.3's second window rule carries, is
:mod:`gcpsig.controls.runners.genuineness_validation_period`.

- **Uniform arm.** Generator (ii) at 2ρ_w, all eggs and all windows. It must survive. At §9.2's own
  magnitude the floor is the median effect, so half of replicates would be under it, where the gate
  has no verdict.
- **Carrier arm.** A generator-(i)-type mean shift of 0.1 SD on one egg, in all windows. It must
  trigger on that egg, with no other egg's removal leaving under a third.

**The count, in two stages** (amendment 2026-11-30, third entry; :func:`two_stage_reading` and
:func:`read_half`, which the period arm and the lock-in gate read too). Each arm runs 200
replicates. It passes at 197 or more, the least count whose exact one-sided 99% lower bound lies
above 0.95 (0.9507), and fails at 181 or fewer, the most whose upper bound lies below it. Otherwise
it runs on to 1,900, the first 200 among them, as §9.4's stages run on (amendment 2026-11-26, third
entry), and passes at 1,805 or more, 0.95 of them. Until then each arm read 190 of 200, which passes
a gate whose true rate is 0.93 one time in six.

Neither arm has been run under the share reading at this geometry. The nearest measured cells are
an even effect at ρ_w, which triggered in none of 340 rejections at thirty eggs, and one egg at
0.04 and 0.05 SD, caught in 368 of 372 (``docs/phase6_diagnostics.md`` 2026-11-19).

Each replicate runs the whole roster: every egg left out, 16 calendar years, the tertiles, the
leverage decile and the integrity sliver. Its integrity metrics are drawn independently of the
effect, as a uniform effect's are of them. Years are equal random groups of event windows.

Baselines are not re-matched for a leave-out, as the real gate's are: on synthetic null windows the
reduced set's baselines have the same law (``docs/phase6_diagnostics.md`` 2026-10-30). One arm's
replicate cost 4–7 core-minutes there, so the first stage takes up to about 45 core-hours, and an
arm that runs on to 1,900 about 200 more.

References
----------
- ``docs/pre_registration.md`` §6.8.6, §9.2, §10, §11; ``docs/amendments.md`` 2026-10-30, seventh
  entry, 2026-11-19, second entry, 2026-11-26, third entry (§9.4's two stages, the precedent), and
  2026-11-30, third entry; ``docs/phase6_diagnostics.md`` 2026-10-30 and 2026-11-19.
- Clopper, C. J. & Pearson, E. S. (1934), Biometrika 26, 404–413: the exact binomial bounds the
  first stage's cuts sit on.
"""

from __future__ import annotations

import math
import multiprocessing as mp
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import (
    ATTENUATION_CUT,
    N_INTEGRITY_METRICS,
    N_TERTILES,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.genuineness_control import CARRIER_EGG, carrier_triggered, egg_name
from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    EVENT_SET_INJECTION,
    _simulate_group,
)
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
    series_features,
)
from gcpsig.paths.signature import LOCKED_PHI_C_GRID

F64 = npt.NDArray[np.float64]

#: Verdict identifier; §6.8.6's row of the lock-in gate (§10).
CONTROL_ID: Final[str] = "§6.8.6"

#: The uniform arm's magnitude as a multiple of ρ_w, and the carrier's shift, in SDs of an egg's z.
UNIFORM_RHO_MULTIPLE: Final[float] = 2.0
CARRIER_DELTA_SIGMA: Final[float] = 0.1
#: §9.2's geometry.
N_EGGS: Final[int] = 30
T_SECONDS: Final[int] = 900
DEPTH: Final[int] = 5
#: τ_s*, read from its one definition: the floor the gate is validated at is measured there. A
#: literal 3 here was checked against itself by the lock-in row, so a τ_s* moved by amendment would
#: have left this read at 3 beside a floor at the new τ (the ``controls/`` round, chunk 3, lens 8, L1).
SUB_WINDOW_TAU: Final[int] = SUBPATH_TAU_HEADLINE
#: Calendar years in the main set, 2000–2015; each holds a sixteenth of the event windows. It was
#: 15 until amendment 2026-11-15 folded 2015 into the main set.
N_YEARS: Final[int] = 16
#: Fresh streams, one an arm, disjoint from every other family (§11; amendment 2026-10-21).
VALIDATION_STREAMS: Final[dict[str, int]] = {"uniform": 120, "carrier": 121}


# ---------------------------------------------------------------------------
# The two-stage count, both arms' (amendment 2026-11-30, third entry)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TwoStageCount:
    """§6.8.6's count for one half: a first stage, its two cuts, and the run on.

    Parameters
    ----------
    first
        The first stage's replicates.
    pass_at, fail_at
        At the first stage a half passes at ``pass_at`` or more and fails at ``fail_at`` or fewer.
    second
        The replicates a half between the cuts runs on to, the first stage's among them.
    second_pass_at
        At the second stage a half passes at ``second_pass_at`` or more, and fails otherwise.

    Raises
    ------
    ValueError
        If a count is not a whole number, or the counts are not ordered
        ``0 <= fail_at < pass_at <= first < second`` with ``0 < second_pass_at <= second``.
    """

    first: int = 200
    pass_at: int = 197
    fail_at: int = 181
    second: int = 1_900
    second_pass_at: int = 1_805

    def __post_init__(self) -> None:
        """Refuse a count with no stage to read, or cuts outside their stage."""
        values = (self.first, self.pass_at, self.fail_at, self.second, self.second_pass_at)
        if not all(type(v) is int for v in values):
            raise ValueError(f"a two-stage count is whole numbers; got {values}")
        if not 0 <= self.fail_at < self.pass_at <= self.first < self.second:
            raise ValueError(f"the first stage's cuts are not ordered: {values}")
        if not 0 < self.second_pass_at <= self.second:
            raise ValueError(f"the second stage's cut lies outside it: {values}")


#: The registered count (§6.8.6, Appendix A): 200 a half, passing at 197 or more and failing at 181
#: or fewer, otherwise 1,900 and passing at 1,805 or more.
TWO_STAGE: Final[TwoStageCount] = TwoStageCount()


class HalfReading(str, Enum):
    """One half's reading by the two-stage count."""

    PASSED = "passed"
    FAILED = "failed"
    #: Between the first stage's cuts: the half's second stage is due.
    RUN_ON = "run_on"


def two_stage_reading(
    successes: int, replicates: int, count: TwoStageCount = TWO_STAGE
) -> HalfReading:
    """Return one half's reading of ``successes`` in ``replicates`` by the two-stage count.

    At the first stage :attr:`HalfReading.PASSED` at ``count.pass_at`` or more,
    :attr:`HalfReading.FAILED` at ``count.fail_at`` or fewer, and :attr:`HalfReading.RUN_ON`
    between. At the second, passed at ``count.second_pass_at`` or more and failed otherwise.

    Raises
    ------
    ValueError
        If ``replicates`` is neither stage's count, or ``successes`` is not a whole number in
        ``[0, replicates]``.
    """
    if type(successes) is not int or not 0 <= successes <= replicates:
        raise ValueError(f"a count of successes lies in [0, {replicates}]; got {successes!r}")
    if replicates == count.first:
        if successes >= count.pass_at:
            return HalfReading.PASSED
        if successes <= count.fail_at:
            return HalfReading.FAILED
        return HalfReading.RUN_ON
    if replicates == count.second:
        return HalfReading.PASSED if successes >= count.second_pass_at else HalfReading.FAILED
    raise ValueError(
        f"a half holds {count.first} or {count.second} replicates by the count; got {replicates}"
    )


def read_half(holds: Sequence[bool], count: TwoStageCount = TWO_STAGE) -> HalfReading:
    """Read one half's replicates, in replicate order, by the two-stage count.

    ``holds[r]`` is whether replicate r held: the gate survived (a uniform half), or it triggered on
    the carrier alone (a carrier half). A first stage between the cuts reads
    :attr:`HalfReading.RUN_ON`: its second stage is due. A half run on to the second stage is read
    there, and only if its first ``count.first`` replicates fell between the cuts.

    Raises
    ------
    ValueError
        If a hold is not a bool, the half holds neither stage's count, or it ran on past a first
        stage that had decided.
    """
    flags = list(holds)
    if not all(type(h) is bool for h in flags):
        raise ValueError("each replicate's hold is a bool")
    if len(flags) == count.second:
        first = two_stage_reading(sum(flags[: count.first]), count.first, count)
        if first is not HalfReading.RUN_ON:
            raise ValueError(
                f"the half ran on to {count.second} past a first stage that read {first.value}"
            )
    return two_stage_reading(sum(flags), len(flags), count)


# ---------------------------------------------------------------------------
# The plan and a replicate
# ---------------------------------------------------------------------------


#: The form this harness computes the §5.1 feature in (amendment 2026-12-10, sixth entry): the
#: exact polynomial form, since its trials are drawn in memory. A harness whose check against
#: iisignature fails computes it through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL


@dataclass(frozen=True, kw_only=True)
class ValidationPlan:
    """What a run reads at. Only ``es_floor`` and ``c_phi`` are not registered here: §9 sets both.

    The rest default to the registered values, and the lock-in gate audits the echo of each.

    Parameters
    ----------
    es_floor
        The §9.2 clean-rejection threshold, as the event-set verdict records it.
    c_phi
        The locked c, as the event-set verdict records it.
    """

    es_floor: float
    c_phi: float
    rho: float = UNIFORM_RHO_MULTIPLE * rho_window_equivalent(N_EGGS, float(T_SECONDS))
    carrier_delta_sigma: float = CARRIER_DELTA_SIGMA
    #: The two-stage count (amendment 2026-11-30, third entry); 200 replicates an arm, each holding
    #: in at least 190, until then.
    count: TwoStageCount = TWO_STAGE
    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = T_SECONDS
    n_eggs: int = N_EGGS
    depth: int = DEPTH
    sub_window_tau: int = SUB_WINDOW_TAU
    n_years: int = N_YEARS
    seed: int = RNG_SEED
    #: The form the events' and baselines' §5.1 feature is computed in (amendment 2026-12-10,
    #: sixth entry). It moves no draw.
    feature_form: str = DEFAULT_FEATURE_FORM

    def __post_init__(self) -> None:
        """Refuse what no replicate could validate, before a run of 45 core-hours writes it.

        Raises
        ------
        ValueError
            If ``es_floor`` is not positive and finite, ``c_phi`` is off the locked grid, or the
            feature form is not one of the two. A count with no replicate to read is refused by
            :class:`TwoStageCount` itself.
        """
        require_feature_form(self.feature_form)
        if not (math.isfinite(self.es_floor) and self.es_floor > 0.0):
            raise ValueError(f"es_floor must be positive and finite; got {self.es_floor}")
        if self.c_phi not in LOCKED_PHI_C_GRID:
            raise ValueError(f"c_phi must be on the locked grid; got {self.c_phi}")


@dataclass(frozen=True)
class GenuinenessValidationResult:
    """The control's replicates, counts and readings; the lock-in gate re-derives them all.

    Each arm holds the first stage's 200 replicates, or 1,900 where its first 200 fell between the
    cuts. Its counts are over every replicate it ran, and its reading is :func:`read_half`'s.
    """

    uniform_replicates: int
    carrier_replicates: int
    uniform_survived: int
    uniform_triggered: int
    uniform_not_applicable: int
    carrier_held: int
    #: Each arm's reading by the two-stage count, ``"passed"`` or ``"failed"``.
    uniform_reading: str
    carrier_reading: str
    passed: bool
    #: Each uniform replicate's gate verdict, and whether each carrier replicate held, in replicate
    #: order: the records the gate reads each arm's stages from.
    uniform_verdicts: tuple[str, ...]
    carrier_holds: tuple[bool, ...]
    #: Each replicate's ES_full, in replicate order, for the report.
    uniform_es_full: tuple[float, ...]
    carrier_es_full: tuple[float, ...]
    config_echo: Mapping[str, Any]


def _effect(x: F64, y_sum: F64, y_squares: float, n: int) -> float:
    """Unbiased linear-kernel MMD², with the baselines' sums held fixed across leave-outs."""
    x_sum, m = x.sum(axis=0), x.shape[0]
    return float(
        (x_sum @ x_sum - (x * x).sum()) / (m * (m - 1))
        + (y_sum @ y_sum - y_squares) / (n * (n - 1))
        - 2.0 * (x_sum @ y_sum) / (m * n)
    )


def _event_z(
    plan: ValidationPlan, rho: float, seq: np.random.SeedSequence
) -> npt.NDArray[np.float64]:
    """Per-egg z of each event window, ``(windows, seconds, eggs)``."""
    children = seq.spawn(plan.m_events)
    sums = [
        _generate_window_trial_sums(
            injection=EVENT_SET_INJECTION,
            magnitude=rho,
            n_paths=1,
            T_seconds=plan.T_seconds,
            n_eggs_per_window=plan.n_eggs,
            seed_seq=child,
        )[:, 0, :]
        for child in children
    ]
    return np.asarray((np.stack(sums).astype(np.float64) - 100.0) / np.sqrt(50.0), dtype=np.float64)


def _features(plan: ValidationPlan, z: F64, eggs: npt.NDArray[np.int64]) -> F64:
    """Return the φ-weighted §5.1 features over ``eggs``, in the plan's feature form.

    The network aggregate is computed here, not through ``Window.network_z_series`` as the floor's
    baselines are; a test pins the two equal to 1e-12 on the same trial sums (the ``controls/``
    round, chunk 3, lens 8, L7). Through iisignature each window's feature is
    :func:`~gcpsig.paths.features.subpath_expected_signature`'s, called once a window as before
    amendment 2026-12-10 (sixth entry) (:func:`~gcpsig.paths.polynomial_feature.series_features`).
    """
    net = z[:, :, eggs].sum(axis=2) / np.sqrt(eggs.size)
    raw = series_features(net, tau=plan.sub_window_tau, depth=plan.depth, form=plan.feature_form)
    return phi_weight(raw, c=plan.c_phi, depth=plan.depth)


def _baselines(plan: ValidationPlan, seq: np.random.SeedSequence) -> F64:
    raw, _, _ = _simulate_group(
        rho=0.0,
        n_windows=plan.m_events * plan.n_baseline_per_event,
        T_seconds=plan.T_seconds,
        n_eggs=plan.n_eggs,
        depth=plan.depth,
        seed_seq=seq,
        chunk_size=64,
        with_triples=False,
        sub_window_tau=plan.sub_window_tau,
        feature_form=plan.feature_form,
    )
    return phi_weight(raw, c=plan.c_phi, depth=plan.depth)


def _gate_read(
    plan: ValidationPlan, z: F64, baselines: F64, rng: np.random.Generator
) -> GenuinenessReport:
    """Run the gate's whole roster over one replicate's windows."""
    eggs = np.arange(plan.n_eggs, dtype=np.int64)
    n = baselines.shape[0]
    y_sum, y_squares = baselines.sum(axis=0), float((baselines * baselines).sum())
    x = _features(plan, z, eggs)
    subsets: list[SubsetResult] = []

    def without(family: SubsetFamily, name: str, ids: npt.NDArray[np.int64]) -> None:
        keep = np.ones(plan.m_events, dtype=bool)
        keep[ids] = False
        es = _effect(x[keep], y_sum, y_squares, n)
        subsets.append(SubsetResult(family, name, float((~keep).mean()), es))

    for egg in eggs:
        features = _features(plan, z, eggs[eggs != egg])
        es = _effect(features, y_sum, y_squares, n)
        subsets.append(
            SubsetResult(SubsetFamily.SINGLE_EGG, egg_name(int(egg)), 1.0 / plan.n_eggs, es)
        )
    years = [f"year-{i}" for i in range(plan.n_years)]
    groups = np.array_split(rng.permutation(plan.m_events), plan.n_years)
    for name, ids in zip(years, groups, strict=True):
        without(SubsetFamily.CALENDAR_YEAR, name, ids.astype(np.int64))
    without(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", leverage_decile(x, baselines))
    positions = np.arange(plan.m_events, dtype=np.int64)
    for i, ids in enumerate(np.array_split(positions, N_TERTILES), 1):
        without(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(rng.random((plan.m_events, N_INTEGRITY_METRICS)))
    for i, ids in enumerate(tertiles, 1):
        without(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    without(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    return genuineness_gate(
        tuple(subsets),
        es_full=_effect(x, y_sum, y_squares, n),
        es_floor=plan.es_floor,
        eggs=[egg_name(int(e)) for e in eggs],
        years=years,
    )


def validation_replicate(plan: ValidationPlan, arm: str, replicate: int) -> GenuinenessReport:
    """Return the gate's read of one replicate of one arm, from that arm's own stream.

    Raises
    ------
    KeyError
        If ``arm`` is not one of :data:`VALIDATION_STREAMS`.
    """
    stream = VALIDATION_STREAMS[arm]
    events, baselines, draws = np.random.SeedSequence([plan.seed, stream, replicate]).spawn(3)
    if arm == "uniform":
        z = _event_z(plan, plan.rho, events)
    else:
        z = _event_z(plan, 0.0, events)
        z[:, :, CARRIER_EGG] += plan.carrier_delta_sigma
    return _gate_read(plan, z, _baselines(plan, baselines), np.random.default_rng(draws))


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

#: One replicate's reading: its arm, index, gate verdict, whether the carrier held, and ES_full.
Row = tuple[str, int, str, bool, float]


def _replicate_row(job: tuple[ValidationPlan, str, int]) -> Row:
    plan, arm, replicate = job
    report = validation_replicate(plan, arm, replicate)
    return arm, replicate, report.verdict.value, carrier_triggered(report), report.es_full


def _rows(jobs: list[tuple[ValidationPlan, str, int]], workers: int) -> list[Row]:
    if workers > 1:
        with mp.get_context("fork").Pool(workers) as pool:
            return list(pool.map(_replicate_row, jobs, chunksize=1))
    return [_replicate_row(job) for job in jobs]


def arm_holds(arm: str, rows: Sequence[Row]) -> list[bool]:
    """Return whether each of an arm's replicates held, in the order given.

    A uniform replicate holds when the gate survives; one under the floor is `not_applicable`, not
    a survival. A carrier replicate holds when the gate triggers on the carrier alone.
    """
    if arm == "uniform":
        return [row[2] == GateVerdict.SURVIVED.value for row in rows]
    return [bool(row[3]) for row in rows]


def run_genuineness_validation(
    plan: ValidationPlan, *, workers: int = 1
) -> GenuinenessValidationResult:
    """Run both arms by the two-stage count and read it.

    Each arm runs the first stage. An arm between its cuts runs on to the second, its first stage's
    replicates among them (:func:`read_half`), and ``passed`` needs both arms to pass.
    """
    count = plan.count
    arms = tuple(VALIDATION_STREAMS)
    by_arm: dict[str, list[Row]] = {arm: [] for arm in arms}
    for row in _rows([(plan, arm, r) for arm in arms for r in range(count.first)], workers):
        by_arm[row[0]].append(row)
    due = [a for a in arms if read_half(arm_holds(a, by_arm[a]), count) is HalfReading.RUN_ON]
    for row in _rows(
        [(plan, a, r) for a in due for r in range(count.first, count.second)], workers
    ):
        by_arm[row[0]].append(row)
    readings = {arm: read_half(arm_holds(arm, by_arm[arm]), count) for arm in arms}
    uniform, carrier = by_arm["uniform"], by_arm["carrier"]
    return GenuinenessValidationResult(
        uniform_replicates=len(uniform),
        carrier_replicates=len(carrier),
        uniform_survived=sum(arm_holds("uniform", uniform)),
        uniform_triggered=sum(row[2] == GateVerdict.TRIGGERED.value for row in uniform),
        uniform_not_applicable=sum(row[2] == GateVerdict.NOT_APPLICABLE.value for row in uniform),
        carrier_held=sum(arm_holds("carrier", carrier)),
        uniform_reading=readings["uniform"].value,
        carrier_reading=readings["carrier"].value,
        passed=all(reading is HalfReading.PASSED for reading in readings.values()),
        uniform_verdicts=tuple(row[2] for row in uniform),
        carrier_holds=tuple(bool(row[3]) for row in carrier),
        uniform_es_full=tuple(row[4] for row in uniform),
        carrier_es_full=tuple(row[4] for row in carrier),
        # The cut the gate read each replicate at: a verdict made under the floor reading, before
        # amendment 2026-11-19, second entry, carries none and is not this control's.
        config_echo={
            **asdict(plan),
            "streams": dict(VALIDATION_STREAMS),
            "attenuation_cut": ATTENUATION_CUT,
            # The form the features were computed in and the map's digest (amendment 2026-12-10,
            # sixth entry): the gate refuses a verdict without them or at another digest.
            **feature_form_echo(plan.feature_form, tau=plan.sub_window_tau),
        },
    )


def write_genuineness_validation_verdict(
    result: GenuinenessValidationResult, path: Path, **kwargs: Any
) -> Any:
    """Write the verdict the lock-in gate reads; ``kwargs`` are :func:`write_verdict`'s."""
    return write_verdict(result, path, control_id=CONTROL_ID, **kwargs)
