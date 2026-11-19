"""§6.8.6's gate-validation at §9.2's geometry: the verdict the lock-in gate requires.

:mod:`gcpsig.controls.genuineness_control` holds the two-sided control on a small synthetic
geometry with a self-scaling floor, which shows the gate discriminates. This reads it where the
gate operates, at the §9.2 floor (amendment 2026-10-30, seventh entry), by the gate's rule: a
removal that leaves under a third of the effect (amendment 2026-11-19, second entry):

- **Uniform arm.** Generator (ii) at 2ρ_w, all eggs and all windows. It must survive in at least
  :data:`PASS_COUNT` of :data:`VALIDATION_REPLICATES`. At §9.2's own magnitude the floor is the
  median effect, so half of replicates would be under it, where the gate has no verdict.
- **Carrier arm.** A generator-(i)-type mean shift of 0.1 SD on one egg, in all windows. It must
  trigger on that egg, with no other egg's removal leaving under a third, in at least as many.

Neither arm has been run under the share reading at this geometry. The nearest measured cells are
an even effect at ρ_w, which triggered in none of 340 rejections at thirty eggs, and one egg at
0.04 and 0.05 SD, caught in 368 of 372 (``docs/phase6_diagnostics.md`` 2026-11-19).

Each replicate runs the whole roster: every egg left out, 15 calendar years, the tertiles, the
leverage decile and the integrity sliver. Its integrity metrics are drawn independently of the
effect, as a uniform effect's are of them. Years are equal random groups of event windows.

Baselines are not re-matched for a leave-out, as the real gate's are: on synthetic null windows the
reduced set's baselines have the same law (``docs/phase6_diagnostics.md`` 2026-10-30). One arm's
replicate cost 4–7 core-minutes there, so a run takes up to about 45 core-hours.

References
----------
- ``docs/pre_registration.md`` §6.8.6, §9.2, §10, §11; ``docs/amendments.md`` 2026-10-30, seventh
  entry, and 2026-11-19, second entry; ``docs/phase6_diagnostics.md`` 2026-10-30 and 2026-11-19.
"""

from __future__ import annotations

import math
import multiprocessing as mp
from collections.abc import Mapping
from dataclasses import asdict, dataclass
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
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight, subpath_expected_signature
from gcpsig.paths.signature import LOCKED_PHI_C_GRID

F64 = npt.NDArray[np.float64]

#: Verdict identifier; §6.8.6's row of the lock-in gate (§10).
CONTROL_ID: Final[str] = "§6.8.6"

#: The registered read: 200 replicates, each arm holding in at least 190 (Appendix A).
VALIDATION_REPLICATES: Final[int] = 200
PASS_COUNT: Final[int] = 190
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
    n_replicates: int = VALIDATION_REPLICATES
    pass_count: int = PASS_COUNT
    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = T_SECONDS
    n_eggs: int = N_EGGS
    depth: int = DEPTH
    sub_window_tau: int = SUB_WINDOW_TAU
    n_years: int = N_YEARS
    seed: int = RNG_SEED

    def __post_init__(self) -> None:
        """Refuse what no replicate could validate, before a run of 45 core-hours writes it.

        Raises
        ------
        ValueError
            If ``es_floor`` is not positive and finite, ``c_phi`` is off the locked grid, or
            there are no replicates to count.
        """
        if not (math.isfinite(self.es_floor) and self.es_floor > 0.0):
            raise ValueError(f"es_floor must be positive and finite; got {self.es_floor}")
        if self.c_phi not in LOCKED_PHI_C_GRID:
            raise ValueError(f"c_phi must be on the locked grid; got {self.c_phi}")
        if self.n_replicates < 1:
            raise ValueError(f"n_replicates must be positive; got {self.n_replicates}")


@dataclass(frozen=True)
class GenuinenessValidationResult:
    """The control's counts and their verdict; the lock-in gate re-derives ``passed`` from them."""

    n_replicates: int
    pass_count: int
    uniform_survived: int
    uniform_triggered: int
    uniform_not_applicable: int
    carrier_held: int
    passed: bool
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
    """Return the φ-weighted §5.1 features over ``eggs``.

    The network aggregate is computed here, not through ``Window.network_z_series`` as the floor's
    baselines are; a test pins the two equal to 1e-12 on the same trial sums (the ``controls/``
    round, chunk 3, lens 8, L7).
    """
    net = z[:, :, eggs].sum(axis=2) / np.sqrt(eggs.size)
    raw = np.stack(
        [
            subpath_expected_signature(window, tau=plan.sub_window_tau, depth=plan.depth)
            for window in net
        ]
    )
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


def _replicate_row(job: tuple[ValidationPlan, str, int]) -> tuple[str, int, str, bool, float]:
    plan, arm, replicate = job
    report = validation_replicate(plan, arm, replicate)
    return arm, replicate, report.verdict.value, carrier_triggered(report), report.es_full


def run_genuineness_validation(
    plan: ValidationPlan, *, workers: int = 1
) -> GenuinenessValidationResult:
    """Run both arms and read the registered rule.

    ``passed`` needs :attr:`ValidationPlan.pass_count` of each arm. A replicate below the floor
    counts against its arm: it is `not_applicable`, not a survival.
    """
    jobs = [(plan, arm, r) for arm in VALIDATION_STREAMS for r in range(plan.n_replicates)]
    if workers > 1:
        with mp.get_context("fork").Pool(workers) as pool:
            rows = pool.map(_replicate_row, jobs, chunksize=1)
    else:
        rows = [_replicate_row(job) for job in jobs]
    uniform = [row for row in rows if row[0] == "uniform"]
    carrier = [row for row in rows if row[0] == "carrier"]
    survived = sum(row[2] == GateVerdict.SURVIVED.value for row in uniform)
    held = sum(row[3] for row in carrier)
    return GenuinenessValidationResult(
        n_replicates=plan.n_replicates,
        pass_count=plan.pass_count,
        uniform_survived=survived,
        uniform_triggered=sum(row[2] == GateVerdict.TRIGGERED.value for row in uniform),
        uniform_not_applicable=sum(row[2] == GateVerdict.NOT_APPLICABLE.value for row in uniform),
        carrier_held=held,
        passed=survived >= plan.pass_count and held >= plan.pass_count,
        uniform_es_full=tuple(row[4] for row in uniform),
        carrier_es_full=tuple(row[4] for row in carrier),
        # The cut the gate read each replicate at: a verdict made under the floor reading, before
        # amendment 2026-11-19, second entry, carries none and is not this control's.
        config_echo={
            **asdict(plan),
            "streams": dict(VALIDATION_STREAMS),
            "attenuation_cut": ATTENUATION_CUT,
        },
    )


def write_genuineness_validation_verdict(
    result: GenuinenessValidationResult, path: Path, **kwargs: Any
) -> Any:
    """Write the verdict the lock-in gate reads; ``kwargs`` are :func:`write_verdict`'s."""
    return write_verdict(result, path, control_id=CONTROL_ID, **kwargs)
