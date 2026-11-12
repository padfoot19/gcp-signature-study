r"""Measure candidate intervals for Test C's AUC under the complete null and the §9.2 injection.

Why this exists
---------------
Test C's 95 % AUC interval, the per-fold t-interval over the five outer folds, contained 0.5 on
83.5 % of 480 complete-null replicates (``docs/phase6_diagnostics.md`` 2026-11-09). Amendment
2026-11-09 (decision 2) replaces it before lock by a construction the owner chooses on a measured
comparison. The design, the candidates and the decision rule are
``docs/preregistration_design_notes.md`` 2026-11-09, fixed before any replicate. It moves no
registered value; the choice is the owner's, as its own amendment.

What it runs
------------
Two arms at the §9 geometry, :data:`N_PER_ARM` replicates each, through the draws
``event_set_calibration.run_test_c_auc_floor`` makes:

- **null**, the binomial null in both groups;
- **effect**, generator (ii) at :data:`RHO_STAR` in the event group, §6.3's ρ*.

Each replicate runs Test C's nested 5 × 5 CV once (``test_c.nested_cv_out_of_fold``) and keeps the
five fold AUCs, the pooled out-of-fold AUC and that AUC's DeLong variance. ``compose`` builds the
candidates from them: the per-fold t-interval Test C reports; the same with the Nadeau–Bengio
corrected variance; DeLong's interval on the pooled scores; and the permutation-shift interval,
here with the null arm's AUCs standing in for each replicate's label permutations.

The steps
---------
``plan`` prints the task table, ``task`` runs one block of :data:`BLOCK` replicates into one record,
and ``compose`` reads the complete set. A task already recorded is skipped, so a failed pack is
resubmitted as is.

Tier 2
------
The core tier's rule read the permutation shift as the leader, with the null arm's AUCs standing
in for each replicate's label permutations. Tier 2 reads the interval on each replicate's own
(``docs/preregistration_design_notes.md`` 2026-11-12): the effect arm's replicates 0 to 99 are
redrawn, and each has its 4,950 labels permuted 1,000 times, the full nested CV run again on each.
``tier2-plan``, ``tier2-task`` and ``tier2-compose`` are its steps; the composition reads the core
tier's records too, for the target and for the stand-in interval beside it.

Usage::

    python scripts/study1_test_c_interval.py plan
    python scripts/study1_test_c_interval.py task --index 0 --out DIR/records
    python scripts/study1_test_c_interval.py compose --records DIR/records --out DIR/intervals.json
    python scripts/study1_test_c_interval.py tier2-task --index 0 --out DIR/tier2
    python scripts/study1_test_c_interval.py tier2-compose --records DIR/tier2 \
        --core-records DIR/records --out DIR/tier2.json

References
----------
- ``docs/phase6_diagnostics.md`` 2026-11-12 (the core tier's result).
- ``docs/preregistration_design_notes.md`` 2026-11-09; ``docs/amendments.md`` 2026-11-09;
  ``docs/pre_registration.md`` §6.3, §7.1.
- Bengio, Y. and Grandvalet, Y. (2004). No unbiased estimator of the variance of K-fold
  cross-validation. *JMLR* 5, 1089–1105.
- Nadeau, C. and Bengio, Y. (2003). Inference for the generalization error. *Machine Learning* 52,
  239–281.
- DeLong, E. R., DeLong, D. M. and Clarke-Pearson, D. L. (1988). Comparing the areas under two or
  more correlated receiver operating characteristic curves: a nonparametric approach. *Biometrics*
  44, 837–845.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import stats
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score

from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_TESTC_FLOOR,
    _N_CHANNELS,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    _replicate_seed_seq,
    _ReplicateSpec,
    _simulate_group,
    wilson_ci,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.test_c import N_INNER_FOLDS, N_OUTER_FOLDS, nested_cv_out_of_fold

#: Fixed in the design before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026110901
#: §6.3's ρ*, the §9.2 80 %-power crossing at c = 0.5 (provisional pre-lock, 4.11×10⁻⁴).
RHO_STAR: Final[float] = 4.11e-4
#: The arms and the event group's ρ in each.
ARMS: Final[dict[str, float]] = {"null": 0.0, "effect": RHO_STAR}
#: The design's c. Test C reads no c, but the draws do, through the replicate seed.
C_PHI: Final[float] = 0.5
N_PER_ARM: Final[int] = 1_000
#: Replicates in one task: about 30 min at the 176 core-seconds one replicate took on the workstation.
BLOCK: Final[int] = 10
#: The interval's level, and the design's band for a calibrated one's null coverage of 0.5.
LEVEL: Final[float] = 0.95
NULL_BAND: Final[tuple[float, float]] = (0.94, 0.96)
#: Two effect coverages this close are a tie, broken by the narrower interval (the design's rule).
TIE: Final[float] = 0.005
CANDIDATES: Final[tuple[str, ...]] = ("per_fold_t", "nadeau_bengio", "delong_pooled", "perm_shift")

#: Tier 2 (design note 2026-11-12): which replicates, how many label permutations each, and how
#: many a task. Permutation k of replicate r draws from ``SeedSequence(SEED, (TIER2_STREAM, r, k))``.
TIER2_ARM: Final[str] = "effect"
TIER2_REPLICATES: Final[int] = 100
TIER2_PERMUTATIONS: Final[int] = 1_000
TIER2_BLOCK: Final[int] = 100
TIER2_STREAM: Final[int] = 2
#: The reading's band for the own-null half-width over the stand-in's (the design's).
TIER2_RATIO_BAND: Final[tuple[float, float]] = (0.90, 1.10)
#: A redrawn replicate's fold AUCs against the core tier's record of it. One pair of scores
#: changing order moves a fold AUC by about 10^-5 and another draw moves it by about 10^-2, so
#: this separates the same replicate on another node from another replicate.
TIER2_SAME_REPLICATE: Final[float] = 1e-3


@dataclass(frozen=True)
class Geometry:
    """What a replicate is run at; the defaults are §9's."""

    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = DEFAULT_T_SECONDS
    n_eggs: int = DEFAULT_N_CAL
    depth: int = DEFAULT_DEPTH
    sub_window_tau: int = SUBPATH_TAU_HEADLINE
    chunk_size: int = DEFAULT_CHUNK_SIZE
    n_outer_folds: int = N_OUTER_FOLDS
    n_inner_folds: int = N_INNER_FOLDS


REGISTERED: Final[Geometry] = Geometry()


@dataclass(frozen=True)
class IntervalTask:
    """One block of replicates of one arm."""

    arm: str
    first: int
    count: int

    @property
    def name(self) -> str:
        """The task's record's file stem."""
        return f"{self.arm}_{self.first:05d}"


def tasks(n_per_arm: int) -> list[IntervalTask]:
    """Return the task table, in the fixed order ``--index`` reads."""
    return [
        IntervalTask(arm, first, min(BLOCK, n_per_arm - first))
        for arm in ARMS
        for first in range(0, n_per_arm, BLOCK)
    ]


def design_record(geometry: Geometry, n_per_arm: int, *, seed: int = SEED) -> dict[str, Any]:
    """Return what a record ran under, which a composition refuses to mix."""
    return {
        "seed": seed,
        "c_phi": C_PHI,
        "arms": dict(ARMS),
        "n_per_arm": n_per_arm,
        "geometry": asdict(geometry),
    }


def delong_variance(
    labels: npt.NDArray[np.int_], scores: npt.NDArray[np.float64]
) -> tuple[float, float]:
    """Return the AUC of ``scores`` for ``labels`` and DeLong's variance of it.

    The structural components by midranks: a positive's is the share of negatives it outranks, a
    tie counting half, and a negative's the share of positives that outrank it. The variance is
    each component's sample variance over its class size, summed (DeLong et al. 1988).

    Raises
    ------
    ValueError
        If the two arrays differ in length or a class has fewer than two members.
    """
    y = np.asarray(labels)
    s = np.asarray(scores, dtype=np.float64)
    if y.shape != s.shape or y.ndim != 1:
        raise ValueError(f"labels and scores must be equal 1-D arrays; got {y.shape}, {s.shape}")
    pos, neg = s[y == 1], s[y == 0]
    m, n = pos.size, neg.size
    if m < 2 or n < 2 or m + n != y.size:
        raise ValueError(f"need two classes of at least 2, labelled 0 and 1; got {m} and {n}")
    all_ranks = rankdata(np.concatenate([pos, neg]))
    v10 = (all_ranks[:m] - rankdata(pos)) / n
    v01 = 1.0 - (all_ranks[m:] - rankdata(neg)) / m
    auc = float(np.mean(v10))
    return auc, float(np.var(v10, ddof=1) / m + np.var(v01, ddof=1) / n)


def replicate_spec(arm: str, r: int, *, geometry: Geometry, seed: int) -> _ReplicateSpec:
    """Return replicate ``r`` of ``arm``, in the Test C floor stage's arm slot."""
    return _ReplicateSpec(
        master_seed=seed,
        arm=_ARM_TESTC_FLOOR,
        rho=ARMS[arm],
        c_phi=C_PHI,
        replicate=r,
        m_events=geometry.m_events,
        n_baseline_per_event=geometry.n_baseline_per_event,
        T_seconds=geometry.T_seconds,
        n_eggs=geometry.n_eggs,
        depth=geometry.depth,
        B=1,
        chunk_size=geometry.chunk_size,
        with_phase5=False,
        sub_window_tau=geometry.sub_window_tau,
    )


def replicate_draws(
    spec: _ReplicateSpec,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.int_], int]:
    """Draw one replicate as ``run_test_c_auc_floor`` does: its features, labels and CV seed."""
    ev_seq, bl_seq, tc_seq, _ = _replicate_seed_seq(spec).spawn(4)
    groups = []
    for rho, n_windows, seed_seq in (
        (spec.rho, spec.m_events, ev_seq),
        (0.0, spec.m_events * spec.n_baseline_per_event, bl_seq),
    ):
        raw, _, _ = _simulate_group(
            rho=rho,
            n_windows=n_windows,
            T_seconds=spec.T_seconds,
            n_eggs=spec.n_eggs,
            depth=spec.depth,
            seed_seq=seed_seq,
            chunk_size=spec.chunk_size,
            with_triples=False,
            sub_window_tau=spec.sub_window_tau,
        )
        groups.append(raw)
    events, baselines = groups
    if _level_offsets(_N_CHANNELS, spec.depth)[-1][1] != events.shape[1]:
        raise RuntimeError(f"feature width {events.shape[1]} is not depth {spec.depth}'s")
    features = np.vstack([events, baselines])
    y = np.asarray([1] * events.shape[0] + [0] * baselines.shape[0], dtype=np.int_)
    return features, y, int(tc_seq.generate_state(1, dtype=np.uint32)[0])


def run_replicate(spec: _ReplicateSpec, *, geometry: Geometry) -> dict[str, Any]:
    """Draw one replicate as ``run_test_c_auc_floor`` does and run Test C's nested CV on it."""
    clock = time.perf_counter()
    features, y, cv_seed = replicate_draws(spec)
    folds = nested_cv_out_of_fold(
        features,
        y,
        n_outer_folds=geometry.n_outer_folds,
        n_inner_folds=geometry.n_inner_folds,
        seed=cv_seed,
    )
    pooled_auc, pooled_var = delong_variance(
        np.concatenate([labels for labels, _ in folds]),
        np.concatenate([scores for _, scores in folds]),
    )
    return {
        "r": spec.replicate,
        "fold_aucs": [float(roc_auc_score(labels, scores)) for labels, scores in folds],
        "pooled_auc": pooled_auc,
        "delong_var": pooled_var,
        "seconds": time.perf_counter() - clock,
    }


def run_task(
    task: IntervalTask,
    *,
    geometry: Geometry,
    n_per_arm: int,
    git_head: str | None = None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Run one block and return its record."""
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    rows = [
        run_replicate(replicate_spec(task.arm, r, geometry=geometry, seed=seed), geometry=geometry)
        for r in range(task.first, task.first + task.count)
    ]
    return {
        "task": asdict(task),
        "design": design_record(geometry, n_per_arm, seed=seed),
        "replicates": rows,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(
    records: Path, *, geometry: Geometry, n_per_arm: int, seed: int = SEED
) -> tuple[dict[str, list[dict[str, Any]]], str]:
    """Return each arm's replicates in order, and the one commit the records name.

    Raises
    ------
    ValueError
        If a task of the table has no record, a record is off the table or holds another design,
        task or count of replicates, or the records name more than one commit.
    """
    expected = design_record(geometry, n_per_arm, seed=seed)
    table = tasks(n_per_arm)
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    names = {t.name for t in table}
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    arms: dict[str, list[dict[str, Any]]] = {arm: [] for arm in ARMS}
    commits = set()
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design") != expected:
            raise ValueError(f"{task.name} ran under another task or design")
        rows = doc.get("replicates")
        wanted = list(range(task.first, task.first + task.count))
        if not (isinstance(rows, list) and [row.get("r") for row in rows] == wanted):
            raise ValueError(f"{task.name} does not hold replicates {wanted[0]} to {wanted[-1]}")
        arms[task.arm].extend(rows)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return arms, str(commits.pop())


def fold_intervals(fold_aucs: npt.NDArray[np.float64]) -> dict[str, npt.NDArray[np.float64]]:
    """Return the per-fold t-interval and its Nadeau–Bengio-corrected twin, ``(replicates, 2)``.

    ``fold_aucs`` is ``(replicates, K)``. The first is Test C's own (``test_c._summary_ci``, without
    its clip to [0, 1]); the second scales the fold variance by K(1/K + n_test/n_train), with
    n_test/n_train = 1/(K − 1) for K folds.
    """
    k = fold_aucs.shape[1]
    mean = fold_aucs.mean(axis=1)
    sd = fold_aucs.std(axis=1, ddof=1)
    tcrit = float(stats.t.ppf(0.5 + LEVEL / 2, df=k - 1))
    naive = tcrit * sd / math.sqrt(k)
    corrected = tcrit * sd * math.sqrt(1.0 / k + 1.0 / (k - 1))
    return {
        "per_fold_t": np.column_stack([mean - naive, mean + naive]),
        "nadeau_bengio": np.column_stack([mean - corrected, mean + corrected]),
    }


def perm_shift_interval(
    auc: npt.NDArray[np.float64], null_aucs: npt.NDArray[np.float64], *, leave_one_out: bool
) -> npt.NDArray[np.float64]:
    """Return ``auc`` less the null's spread about 0.5: [AUC − (q_hi − 0.5), AUC − (q_lo − 0.5)].

    The null's quantiles stand in for each replicate's label permutations. With ``leave_one_out``,
    ``auc`` are the null arm's own values and each is left out of its own null.
    """
    lo_q, hi_q = (1 - LEVEL) / 2, 1 - (1 - LEVEL) / 2
    out = np.empty((auc.size, 2))
    for i, value in enumerate(auc):
        pool = np.delete(null_aucs, i) if leave_one_out else null_aucs
        q_lo, q_hi = np.quantile(pool, [lo_q, hi_q])
        out[i] = (value - (q_hi - 0.5), value - (q_lo - 0.5))
    return out


def _coverage(
    intervals: npt.NDArray[np.float64], target: npt.NDArray[np.float64]
) -> dict[str, Any]:
    inside = (intervals[:, 0] <= target) & (target <= intervals[:, 1])
    k, n = int(inside.sum()), int(inside.size)
    lo, hi = wilson_ci(k, n)
    return {
        "coverage": k / n,
        "wilson_95": [lo, hi],
        "below": int(np.sum(intervals[:, 1] < target)),
        "above": int(np.sum(intervals[:, 0] > target)),
        "median_half_width": float(np.median((intervals[:, 1] - intervals[:, 0]) / 2)),
        "wholly_above_0_5": float(np.mean(intervals[:, 0] > 0.5)),
    }


def _leave_one_out_mean(values: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    return np.asarray((values.sum() - values) / (values.size - 1), dtype=np.float64)


def candidate_table(arms: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """Return each candidate's coverage under each arm.

    Under the null the target is 0.5. Under the effect it is the estimator's own mean over the
    other effect replicates: the fold mean for the fold intervals and the shift, the pooled AUC for
    DeLong's.
    """
    out: dict[str, dict[str, Any]] = {name: {} for name in CANDIDATES}
    null_mean = np.array([np.mean(row["fold_aucs"]) for row in arms["null"]])
    for arm, rows in arms.items():
        folds = np.array([row["fold_aucs"] for row in rows], dtype=np.float64)
        mean = folds.mean(axis=1)
        pooled = np.array([row["pooled_auc"] for row in rows])
        z = float(stats.norm.ppf(0.5 + LEVEL / 2))
        half = z * np.sqrt(np.array([row["delong_var"] for row in rows]))
        intervals = fold_intervals(folds) | {
            "delong_pooled": np.column_stack([pooled - half, pooled + half]),
            "perm_shift": perm_shift_interval(mean, null_mean, leave_one_out=arm == "null"),
        }
        for name in CANDIDATES:
            estimate = pooled if name == "delong_pooled" else mean
            target = np.full(estimate.size, 0.5) if arm == "null" else _leave_one_out_mean(estimate)
            out[name][arm] = _coverage(intervals[name], target)
            out[name][arm]["estimate_mean"] = float(estimate.mean())
            out[name][arm]["estimate_sd"] = float(estimate.std(ddof=1))
    return out


def apply_rule(table: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Apply the design's decision rule, fixed before any replicate (design note 2026-11-09).

    Eligible: null coverage of 0.5 inside :data:`NULL_BAND`. Of those, the effect coverage nearest
    :data:`LEVEL`; within :data:`TIE` of it, the narrowest median effect interval. The owner
    chooses; this reports what the rule reads.
    """
    eligible = [
        name
        for name, arms in table.items()
        if NULL_BAND[0] <= arms["null"]["coverage"] <= NULL_BAND[1]
    ]
    if not eligible:
        return {"eligible": [], "leader": None}
    gap = {name: abs(table[name]["effect"]["coverage"] - LEVEL) for name in eligible}
    best = min(gap.values())
    tied = [name for name in eligible if gap[name] <= best + TIE]
    leader = min(tied, key=lambda name: table[name]["effect"]["median_half_width"])
    return {"eligible": sorted(eligible), "tied": sorted(tied), "leader": leader}


def compose(
    records: Path, *, geometry: Geometry = REGISTERED, n_per_arm: int = N_PER_ARM
) -> dict[str, Any]:
    """Read a complete set of records into the candidates' table and the rule's reading."""
    arms, commit = read_records(records, geometry=geometry, n_per_arm=n_per_arm)
    table = candidate_table(arms)
    null_sd = table["per_fold_t"]["null"]["estimate_sd"]
    effect_sd = table["per_fold_t"]["effect"]["estimate_sd"]
    return {
        "commit": commit,
        "design": design_record(geometry, n_per_arm),
        "candidates": table,
        "rule": apply_rule(table),
        "effect_to_null_sd": effect_sd / null_sd,
        "seconds_per_replicate": float(
            np.median([row["seconds"] for rows in arms.values() for row in rows])
        ),
    }


@dataclass(frozen=True)
class Tier2Task:
    """One block of label permutations of one effect replicate."""

    replicate: int
    first: int
    count: int

    @property
    def name(self) -> str:
        """The task's record's file stem."""
        return f"tier2_{self.replicate:03d}_{self.first:04d}"


def tier2_tasks(
    n_replicates: int = TIER2_REPLICATES, n_permutations: int = TIER2_PERMUTATIONS
) -> list[Tier2Task]:
    """Return tier 2's task table, in the fixed order ``--index`` reads."""
    return [
        Tier2Task(r, first, min(TIER2_BLOCK, n_permutations - first))
        for r in range(n_replicates)
        for first in range(0, n_permutations, TIER2_BLOCK)
    ]


def tier2_design_record(
    geometry: Geometry, n_replicates: int, n_permutations: int, *, seed: int = SEED
) -> dict[str, Any]:
    """Return what a tier-2 record ran under, which a composition refuses to mix."""
    return {
        "seed": seed,
        "c_phi": C_PHI,
        "arm": TIER2_ARM,
        "rho": ARMS[TIER2_ARM],
        "stream": TIER2_STREAM,
        "n_replicates": n_replicates,
        "n_permutations": n_permutations,
        "geometry": asdict(geometry),
    }


def _fold_mean_auc(folds: list[tuple[npt.NDArray[np.int_], npt.NDArray[np.float64]]]) -> float:
    return float(np.mean([roc_auc_score(labels, scores) for labels, scores in folds]))


def run_tier2_task(
    task: Tier2Task,
    *,
    geometry: Geometry,
    n_replicates: int = TIER2_REPLICATES,
    n_permutations: int = TIER2_PERMUTATIONS,
    git_head: str | None = None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Redraw one effect replicate and run the nested CV on a block of its label permutations.

    The labels are permuted with the counts kept, and the fits are Test C's own, on the same
    features and with the replicate's own CV seed: what §6.3's label-permutation p will run. The
    observed fold AUCs are recorded too, so the composition can check the redraw against the core
    tier's record.
    """
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    spec = replicate_spec(TIER2_ARM, task.replicate, geometry=geometry, seed=seed)
    features, y, cv_seed = replicate_draws(spec)
    cv = {
        "n_outer_folds": geometry.n_outer_folds,
        "n_inner_folds": geometry.n_inner_folds,
        "seed": cv_seed,
    }
    observed = nested_cv_out_of_fold(features, y, **cv)
    fits = time.perf_counter()
    perm_aucs = []
    for k in range(task.first, task.first + task.count):
        stream = np.random.SeedSequence(seed, spawn_key=(TIER2_STREAM, task.replicate, k))
        permuted = np.random.default_rng(stream).permutation(y)
        perm_aucs.append(_fold_mean_auc(nested_cv_out_of_fold(features, permuted, **cv)))
    return {
        "task": asdict(task),
        "design": tier2_design_record(geometry, n_replicates, n_permutations, seed=seed),
        "observed_fold_aucs": [float(roc_auc_score(labels, scores)) for labels, scores in observed],
        "perm_aucs": perm_aucs,
        "seconds_per_permutation": (time.perf_counter() - fits) / task.count,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_tier2_records(
    records: Path,
    *,
    geometry: Geometry,
    n_replicates: int,
    n_permutations: int,
    seed: int = SEED,
) -> tuple[list[dict[str, Any]], str]:
    """Return each replicate's observed fold AUCs and permutation AUCs, and the records' commit.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table or holds another design, task or
        count, a replicate's blocks disagree about its observed fold AUCs, or the records name
        more than one commit.
    """
    expected = tier2_design_record(geometry, n_replicates, n_permutations, seed=seed)
    table = tier2_tasks(n_replicates, n_permutations)
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    names = {t.name for t in table}
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    rows: list[dict[str, Any]] = [{"r": r, "perm_aucs": []} for r in range(n_replicates)]
    commits = set()
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design") != expected:
            raise ValueError(f"{task.name} ran under another task or design")
        perms, observed = doc.get("perm_aucs"), doc.get("observed_fold_aucs")
        if not (isinstance(perms, list) and len(perms) == task.count):
            raise ValueError(f"{task.name} does not hold {task.count} permutations")
        row = rows[task.replicate]
        if row.setdefault("observed_fold_aucs", observed) != observed:
            raise ValueError(f"{task.name} redrew another replicate than its other blocks")
        row["perm_aucs"].extend(perms)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop())


def tier2_table(
    rows: list[dict[str, Any]], core: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Return the permutation shift on each replicate's own permutations, beside its stand-in.

    The target is the core tier's: the mean fold-mean AUC of the core tier's other effect
    replicates. The stand-in is the core tier's interval for the same replicate, its null the
    null arm's AUCs.

    Raises
    ------
    ValueError
        If a redrawn replicate's fold AUCs are not the core tier's record of it, to within
        :data:`TIER2_SAME_REPLICATE`.
    """
    effect = np.array([np.mean(row["fold_aucs"]) for row in core[TIER2_ARM]])
    null = np.array([np.mean(row["fold_aucs"]) for row in core["null"]])
    lo_q, hi_q = (1 - LEVEL) / 2, 1 - (1 - LEVEL) / 2
    own = np.empty((len(rows), 2))
    centres, worst = [], 0.0
    for i, row in enumerate(rows):
        recorded = np.asarray(core[TIER2_ARM][row["r"]]["fold_aucs"], dtype=np.float64)
        redrawn = np.asarray(row["observed_fold_aucs"], dtype=np.float64)
        gap = float(np.max(np.abs(redrawn - recorded))) if redrawn.shape == recorded.shape else 1.0
        if gap > TIER2_SAME_REPLICATE:
            raise ValueError(
                f"replicate {row['r']} is not the core tier's: fold AUCs differ by {gap}"
            )
        worst = max(worst, gap)
        perms = np.asarray(row["perm_aucs"], dtype=np.float64)
        q_lo, q_hi = np.quantile(perms, [lo_q, hi_q])
        auc = float(redrawn.mean())
        own[i] = (auc - (q_hi - 0.5), auc - (q_lo - 0.5))
        centres.append(float(perms.mean()) - 0.5)
    index = [row["r"] for row in rows]
    aucs = np.array([np.mean(row["observed_fold_aucs"]) for row in rows])
    target = _leave_one_out_mean(effect)[index]
    stand_in = perm_shift_interval(aucs, null, leave_one_out=False)
    ratio = (own[:, 1] - own[:, 0]) / (stand_in[:, 1] - stand_in[:, 0])
    out: dict[str, Any] = {
        "own_null": _coverage(own, target),
        "stand_in": _coverage(stand_in, target),
        "half_width_ratio": {
            "median": float(np.median(ratio)),
            "p05": float(np.quantile(ratio, 0.05)),
            "p95": float(np.quantile(ratio, 0.95)),
        },
        "agree_wholly_above_0_5": float(np.mean((own[:, 0] > 0.5) == (stand_in[:, 0] > 0.5))),
        "own_null_centre_less_0_5": float(np.mean(centres)),
        "largest_fold_auc_difference_from_core": worst,
    }
    lo, hi = out["own_null"]["wilson_95"]
    covered = bool(lo <= LEVEL <= hi)
    width = bool(TIER2_RATIO_BAND[0] <= out["half_width_ratio"]["median"] <= TIER2_RATIO_BAND[1])
    out["reading"] = {
        "coverage_holds": covered,
        "width_holds": width,
        "confirmed": covered and width,
    }
    return out


def compose_tier2(
    records: Path,
    core_records: Path,
    *,
    geometry: Geometry = REGISTERED,
    n_per_arm: int = N_PER_ARM,
    n_replicates: int = TIER2_REPLICATES,
    n_permutations: int = TIER2_PERMUTATIONS,
) -> dict[str, Any]:
    """Read tier 2's complete records, and the core tier's, into the design's table and reading."""
    core, core_commit = read_records(core_records, geometry=geometry, n_per_arm=n_per_arm)
    rows, commit = read_tier2_records(
        records, geometry=geometry, n_replicates=n_replicates, n_permutations=n_permutations
    )
    return {
        "commit": commit,
        "core_commit": core_commit,
        "design": tier2_design_record(geometry, n_replicates, n_permutations),
        "tier2": tier2_table(rows, core),
    }


def _table(n_per_arm: int) -> list[IntervalTask]:
    if n_per_arm < 3:
        sys.exit(f"refused: --replicates must be at least 3; got {n_per_arm}")
    return tasks(n_per_arm)


def _tier2_main(args: argparse.Namespace) -> int:
    table = tier2_tasks()
    if args.step == "tier2-plan":
        for index, row in enumerate(table):
            print(index, row.name, row.count)
        print(f"{len(table)} tasks")
        return 0
    if args.step == "tier2-compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose_tier2(args.records, args.core_records)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed tier 2 at {doc['commit']} -> {args.out}")
        return 0
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    try:
        commit = start_state(driver)
        record = run_tier2_task(target, geometry=REGISTERED, git_head=commit)
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


def main() -> int:
    """Print the plan, run one task, or compose the records."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--replicates", type=int, default=N_PER_ARM)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    task.add_argument("--replicates", type=int, default=N_PER_ARM)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    composed.add_argument("--replicates", type=int, default=N_PER_ARM)
    steps.add_parser("tier2-plan")
    tier2 = steps.add_parser("tier2-task")
    tier2.add_argument("--index", type=int, required=True)
    tier2.add_argument("--out", type=Path, required=True)
    tier2_composed = steps.add_parser("tier2-compose")
    tier2_composed.add_argument("--records", type=Path, required=True)
    tier2_composed.add_argument("--core-records", type=Path, required=True)
    tier2_composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step.startswith("tier2"):
        return _tier2_main(args)
    if args.step == "plan":
        table = _table(args.replicates)
        for index, row in enumerate(table):
            print(index, row.name, row.count)
        print(f"{len(table)} tasks")
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, n_per_arm=args.replicates)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {len(doc['candidates'])} candidates at {doc['commit']} -> {args.out}")
        return 0

    table = _table(args.replicates)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    try:
        commit = start_state(driver)
        record = run_task(target, geometry=REGISTERED, n_per_arm=args.replicates, git_head=commit)
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
