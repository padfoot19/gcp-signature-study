r"""Measure what the 17-event replication set can detect, and how often it would confirm (§7.3).

Why this exists
---------------
§4.3 holds 2015 out as the replication set. On the pinned registry it holds 17 accepted events
(amendment 2026-11-14), against 448 in the main set. §7.3 reads it one way only: a strong rejection
on the main set stands only if the replication set reaches at least suggestive confirmation, and a
null or inconclusive main is reopened if it does. §4.3's note says a quiet replication set "may
simply lack power", and no measurement said how much it has. The owner asked for one on 2026-11-14.
It gates nothing and moves no registered value.

*Afterwards.* On this measurement the owner removed the replication set and §7.3's rule: 2015 is
part of the main set since amendment 2026-11-15. Everything below describes the protocol as it
stood when the run was made, and the script still reproduces its records.

What it runs
------------
The §6.8.7 synthetic set through ``event_set_calibration``'s own replicate, at the replication
set's size: 17 event windows against 170 baseline windows (§4.5's ten an event), T = 900 s,
τ_s = 3, depth 5, B = 10,000, c = 0.5, generator (ii) uniform in the window. Three arms:

- **R**, N = 30 eggs, the calibration's count: the null (1,900 replicates), the main set's
  recorded 80% point ρ\* (800), and 1, 2, 3, 4, 5, 6 and 8 times ρ_w(30, 900 s) (800 each).
- **E10** and **E65**, N = 10 and N = 65 eggs, at 2 and 4 times their own ρ_w(N, 900 s), 400
  replicates each, Test A only. They ask whether power in units of ρ_w depends on the egg count,
  which 2015's network is not known to share with the calibration.

17 events with ten baselines each is the most the replication set can hold: §4.2's bar and §4.5's
matching can only remove events or baselines.

On every R replicate whose Test A is marginal (§7.1), the features are re-derived from the
replicate's seeds, checked to reproduce its Test A p and MMD² exactly, and given to:

- **Test B** (``run_test_b_on_features``), on Test A's permutation seed, as production calls the
  two with one seed;
- **Test C**'s nested 5 × 5 AUC at L = 5 (the full signature, production's CV seed), when Test B
  is not a clean rejection.

Elsewhere neither can change what §7.3 reads. A clean Test A is at least suggestive confirmation
whatever B and C say, and a Test A that is neither clean nor marginal is neither.

The reading (fixed before any replicate)
----------------------------------------
Zones are §7.1's (``zone_of``) at the provisional pre-lock values of
``docs/phase6_diagnostics.md`` 2026-08-24: c = 0.5, the §9.2 threshold 2.587×10⁻⁴ and the Test-C
AUC floor 0.540. The verdict is production ``combined_verdict`` with Test D robust, and "confirms"
is §7.3's rule: a strong rejection on the main set stands beside that verdict. The run read it
through production ``final_verdict``, which the amendment removed; :data:`AT_LEAST_SUGGESTIVE`
holds the same two verdicts here.

Per point:

- Test A's power at α = 0.05, the §6.8.7 criterion, with its 95% Wilson interval;
- the rates of p < 0.005, of a clean rejection, of a marginal zone and of p ≥ 0.20;
- **confirms, lower**: Test C never a clean rejection;
- **confirms, upper**: Test C a clean rejection wherever its AUC exceeds its floor.

Test C's label-permutation p costs 10,000 nested cross-validations a replicate and is not run, so
the two readings bracket what §7.3 would read with Test D robust. Test D is not simulated. A
fragile Test D takes a confirmation away, so both readings are upper bounds on that count.

The 80% crossings are the registered ρ\* rule (``interpolate_crossing``) on R's positive points,
with the pointwise band of the Wilson bounds. Each egg-count point stands beside R's point at the
same multiple of ρ_w, with the unpaired standard error of the difference.

The steps
---------
``plan`` prints the task table, ``task`` runs one block of replicates into one record, and
``compose`` reads a complete set of records into the reported table. A task already recorded is
skipped, so an interrupted run is restarted as is. ``--pilot N`` runs N replicates a point, which
times the run; its records are refused by a composition of the real one.

Usage::

    python scripts/study1_replication_power.py plan
    python scripts/study1_replication_power.py task --index 0 --out DIR/records
    python scripts/study1_replication_power.py compose --records DIR/records --out DIR/table.json

References
----------
- ``docs/pre_registration.md`` §4.3, §6.8.7, §7.1, §7.2, §7.3.
- ``docs/amendments.md`` 2026-11-14 (the 17 events), 2026-07-29 (§4.3's asymmetry note), and
  2026-11-15 (the replication set and §7.3 removed on this measurement).
- ``docs/phase6_diagnostics.md`` 2026-08-24 (the main set's curve and the provisional values) and
  2026-11-14 (this measurement).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_CURVE,
    _N_CHANNELS,
    CURVE_REPLICATE_FLOOR,
    DEFAULT_DEPTH,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    SELECTION_REPLICATE_FLOOR,
    ReplicateOutcome,
    _curve_specs,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    _simulate_group,
    fast_linear_level_permutation_test,
    interpolate_crossing,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import DEFAULT_ALPHA_REJECTION, DEFAULT_TARGET_POWER
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.test_b import run_test_b_on_features
from gcpsig.supervised.test_c import (
    N_INNER_FOLDS,
    N_OUTER_FOLDS,
    _design,
    _per_fold_auc_via_nested_cv,
)

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111401
#: The provisional selected c (``docs/phase6_diagnostics.md`` 2026-08-24).
C_PHI: Final[float] = 0.5
#: The provisional §9.2 threshold, the clean-rejection floor of Tests A and B (same entry).
EFFECT_THRESHOLD: Final[float] = 2.587e-4
#: The provisional Test-C AUC floor (same entry).
AUC_FLOOR: Final[float] = 0.540
#: The main set's recorded 80% point at 450 events and c = 0.5 (same entry).
RHO_STAR_MAIN: Final[float] = 4.114e-4
#: The replication set's accepted events on the pinned registry (§4.3, amendment 2026-11-14).
M_EVENTS: Final[int] = 17
#: R's points above the main set's ρ*, as multiples of ρ_w(30, 900 s). A 66-replicate pilot under
#: another seed put Test A's power at 0.15 at 1 and at 1.00 at 8.
MULTIPLES: Final[tuple[float, ...]] = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0)
#: The egg-count arms' counts, either side of the calibration's 30, and their multiples of ρ_w(N).
EGG_COUNTS: Final[tuple[int, ...]] = (10, 65)
EGG_MULTIPLES: Final[tuple[float, ...]] = (2.0, 4.0)
#: Replicates a point: the null at the Type-I floor, R's other points at the curve's, and the
#: egg-count arms at half that, enough to see a difference of ten points of power.
NULL_REPLICATES: Final[int] = SELECTION_REPLICATE_FLOOR
CURVE_REPLICATES: Final[int] = CURVE_REPLICATE_FLOOR
EGG_REPLICATES: Final[int] = 400
#: Replicates in one task, about a minute to five at 1 to 6 core-seconds a replicate.
BLOCK: Final[int] = 50
#: §7.1's weak-p bound: at or above it a test is quiet.
QUIET_P: Final[float] = 0.20
#: §7.1's clean-rejection p.
CLEAN_P: Final[float] = 0.005
#: §7.3's "at least suggestive confirmation", as the rule stood when this was run: the replication
#: verdicts beside which a strong rejection on the main set stood, and which reopened a null one.
#: Production held it in ``combination.final_verdict`` until amendment 2026-11-15 removed the rule
#: on this measurement; the run's records were read through that function at ``218adb7``.
AT_LEAST_SUGGESTIVE: Final[frozenset[Verdict]] = frozenset(
    {Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION}
)

Row = Mapping[str, Any]


@dataclass(frozen=True)
class Geometry:
    """What every replicate is run at; the defaults are the replication set's."""

    m_events: int = M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = DEFAULT_T_SECONDS
    depth: int = DEFAULT_DEPTH
    B: int = B_PREREG
    sub_window_tau: int = SUBPATH_TAU_HEADLINE
    chunk_size: int = 500
    #: Why Test B runs below B = 10,000, which its own guard refuses without a reason. ``None``
    #: for the measurement; a test's small geometry names one.
    exploratory_reason: str | None = None


REGISTERED: Final[Geometry] = Geometry()


@dataclass(frozen=True)
class Point:
    """One injected correlation of one arm."""

    label: str
    rho: float
    n_replicates: int


@dataclass(frozen=True)
class Arm:
    """One egg count's points; ``companions`` says whether Tests B and C are read beside Test A."""

    name: str
    n_eggs: int
    companions: bool
    points: tuple[Point, ...]


def _multiple_label(multiple: float) -> str:
    return f"x{multiple:g}"


def design_arms(geometry: Geometry = REGISTERED, *, pilot: int | None = None) -> tuple[Arm, ...]:
    """Return the design's arms; ``pilot`` gives every point that many replicates.

    Raises
    ------
    ValueError
        If ``pilot`` is given and is not positive.
    """
    if pilot is not None and pilot < 1:
        raise ValueError(f"a pilot runs at least one replicate a point; got {pilot}")

    def count(n: int) -> int:
        return n if pilot is None else pilot

    duration = float(geometry.T_seconds)
    rho_w = rho_window_equivalent(DEFAULT_N_CAL, duration)
    main = (
        Point("null", 0.0, count(NULL_REPLICATES)),
        Point("rho_star_main", RHO_STAR_MAIN, count(CURVE_REPLICATES)),
        *(Point(_multiple_label(m), m * rho_w, count(CURVE_REPLICATES)) for m in MULTIPLES),
    )
    eggs = tuple(
        Arm(
            f"E{n}",
            n,
            False,
            tuple(
                Point(
                    _multiple_label(m),
                    m * rho_window_equivalent(n, duration),
                    count(EGG_REPLICATES),
                )
                for m in EGG_MULTIPLES
            ),
        )
        for n in EGG_COUNTS
    )
    return (Arm("R", DEFAULT_N_CAL, True, main), *eggs)


@dataclass(frozen=True)
class PowerTask:
    """One block of replicates of one arm at one point."""

    arm: str
    point: int
    first: int
    count: int

    @property
    def name(self) -> str:
        """The task's record's file stem."""
        return f"{self.arm}_{self.point:02d}_{self.first:05d}"


def tasks(arms: Sequence[Arm]) -> list[PowerTask]:
    """Return the task table, in the fixed order ``--index`` reads."""
    return [
        PowerTask(arm.name, index, first, min(BLOCK, point.n_replicates - first))
        for arm in arms
        for index, point in enumerate(arm.points)
        for first in range(0, point.n_replicates, BLOCK)
    ]


def design_record(arms: Sequence[Arm], geometry: Geometry, *, seed: int = SEED) -> dict[str, Any]:
    """Return what a record ran under, as JSON reads it, which a composition refuses to mix."""
    record = {
        "seed": seed,
        "c_phi": C_PHI,
        "effect_threshold": EFFECT_THRESHOLD,
        "auc_floor": AUC_FLOOR,
        "cv_seed": RNG_SEED,
        "geometry": asdict(geometry),
        "arms": [asdict(arm) for arm in arms],
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def _arm(arms: Sequence[Arm], name: str) -> Arm:
    for arm in arms:
        if arm.name == name:
            return arm
    raise ValueError(f"no arm named {name!r}")


def replicate_specs(
    task: PowerTask, *, arms: Sequence[Arm], geometry: Geometry, seed: int = SEED
) -> list[_ReplicateSpec]:
    """Return the task's replicates, the curve runner's own specs at this arm's egg count."""
    arm = _arm(arms, task.arm)
    specs = _curve_specs(
        master_seed=seed,
        arm=_ARM_CURVE,
        grid=(arm.points[task.point].rho,),
        c_phi=C_PHI,
        n_replicates=task.first + task.count,
        m_events=geometry.m_events,
        n_baseline_per_event=geometry.n_baseline_per_event,
        T_seconds=geometry.T_seconds,
        n_eggs=arm.n_eggs,
        depth=geometry.depth,
        B=geometry.B,
        chunk_size=geometry.chunk_size,
        with_phase5=False,
        sub_window_tau=geometry.sub_window_tau,
    )
    return specs[task.first :]


def mmd_zone(p_value: float, mmd: float) -> Zone:
    """Return §7.1's zone for Test A or Test B at the provisional threshold.

    Test A is zoned on its headline p and MMD², Test B on its max-statistic p and the total MMD²,
    against one threshold (§7.2's table). At p ≥ 0.20 this reads a clean null whatever the event
    bootstrap would say. That cell and the tension cell are both no rejection, and nothing here
    tells them apart.
    """
    return zone_of(
        p_value,
        effect_exceeds_threshold=bool(mmd > EFFECT_THRESHOLD),
        effect_ci_excludes_null=False,
    )


def replicate_features(
    spec: _ReplicateSpec,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], int]:
    """Return a replicate's event and baseline features and its Test A permutation seed.

    The replicate's own walk, in ``_run_replicate``'s order: its first child seeds the event group,
    its second the baselines, its third Test A. :func:`companion_readings` checks the result
    against the replicate's own Test A before anything reads it.
    """
    event_seq, baseline_seq, test_a_seq, _ = _replicate_seed_seq(spec).spawn(4)
    events, _, _ = _simulate_group(
        rho=spec.rho,
        n_windows=spec.m_events,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=event_seq,
        chunk_size=spec.chunk_size,
        with_triples=False,
        sub_window_tau=spec.sub_window_tau,
        injection=spec.injection,
    )
    baselines, _, _ = _simulate_group(
        rho=0.0,
        n_windows=spec.m_events * spec.n_baseline_per_event,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=baseline_seq,
        chunk_size=spec.chunk_size,
        with_triples=False,
        sub_window_tau=spec.sub_window_tau,
    )
    return events, baselines, int(test_a_seq.generate_state(1, dtype=np.uint32)[0])


def full_signature_auc(
    events: npt.NDArray[np.float64], baselines: npt.NDArray[np.float64], *, depth: int
) -> float:
    """Return Test C's observed AUC at the full signature, as ``run_test_c_on_features`` reports it.

    The mean over the outer folds of the nested 5 × 5 cross-validation, at production's CV seed.
    The per-level AUCs that function also fits are not read here and not fitted.
    """
    design, labels, _ = _design(
        events, baselines, depth=depth, n_channels=_N_CHANNELS, n_folds=N_OUTER_FOLDS
    )
    folds = _per_fold_auc_via_nested_cv(
        design, labels, n_outer_folds=N_OUTER_FOLDS, n_inner_folds=N_INNER_FOLDS, seed=RNG_SEED
    )
    return float(np.mean(folds))


def companion_readings(
    spec: _ReplicateSpec, outcome: ReplicateOutcome, *, exploratory_reason: str | None = None
) -> dict[str, Any]:
    """Return Test B's reading on a replicate and, unless B is a clean rejection, Test C's AUC.

    Raises
    ------
    RuntimeError
        If the re-derived features do not reproduce the replicate's Test A p and MMD² exactly.
    """
    events, baselines, seed = replicate_features(spec)
    again = fast_linear_level_permutation_test(
        events,
        baselines,
        offsets=_level_offsets(_N_CHANNELS, spec.depth),
        B=spec.B,
        seed=seed,
    ).as_permutation_result(spec.c_phi)
    if (again.p_value, again.observed) != (outcome.test_a_p, outcome.test_a_mmd):
        raise RuntimeError(
            f"replicate {spec.replicate} at rho = {spec.rho}: the re-derived features give Test A "
            f"({again.p_value}, {again.observed}), not the replicate's "
            f"({outcome.test_a_p}, {outcome.test_a_mmd})"
        )
    test_b = run_test_b_on_features(
        events,
        baselines,
        depth=spec.depth,
        T_seconds=spec.T_seconds,
        c_phi=spec.c_phi,
        B=spec.B,
        seed=seed,
        exploratory_reason=exploratory_reason,
        tau=spec.sub_window_tau,
    )
    reading = {
        "max_statistic_p": float(test_b.max_statistic_p_value),
        "total_mmd": float(test_b.total_mmd_squared),
    }
    auc: float | None = None
    if mmd_zone(reading["max_statistic_p"], reading["total_mmd"]) is not Zone.CLEAN_REJECTION:
        auc = full_signature_auc(events, baselines, depth=spec.depth)
    return {"test_b": reading, "test_c_auc": auc}


def run_task(
    task: PowerTask,
    *,
    arms: Sequence[Arm],
    geometry: Geometry,
    git_head: str | None = None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Run one block and return its record."""
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    arm = _arm(arms, task.arm)
    rows: list[dict[str, Any]] = []
    for spec in replicate_specs(task, arms=arms, geometry=geometry, seed=seed):
        outcome = _run_replicate(spec)
        row: dict[str, Any] = {
            "test_a_p": outcome.test_a_p,
            "test_a_mmd": outcome.test_a_mmd,
            "level_mmds": list(outcome.level_mmds),
            "test_b": None,
            "test_c_auc": None,
        }
        if arm.companions and mmd_zone(outcome.test_a_p, outcome.test_a_mmd) is Zone.MARGINAL:
            row.update(
                companion_readings(spec, outcome, exploratory_reason=geometry.exploratory_reason)
            )
        rows.append(row)
    return {
        "task": asdict(task),
        "design": design_record(arms, geometry, seed=seed),
        "rho": arm.points[task.point].rho,
        "replicates": rows,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def _checked_row(row: object, *, companions: bool, where: str) -> Row:
    """Return a record's row, refusing one that does not hold what its zone needs.

    Raises
    ------
    ValueError
        If the row is not a mapping with Test A's p and MMD², holds a companion reading its arm or
        zone does not take, or lacks one its zone needs.
    """
    if not isinstance(row, Mapping):
        raise ValueError(f"{where}: a replicate is not a mapping")
    for key in ("test_a_p", "test_a_mmd"):
        value = row.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
            raise ValueError(f"{where}: {key} is not a number")
    test_b, auc = row.get("test_b"), row.get("test_c_auc")
    marginal = companions and mmd_zone(row["test_a_p"], row["test_a_mmd"]) is Zone.MARGINAL
    if not marginal:
        if test_b is not None or auc is not None:
            raise ValueError(f"{where}: a companion reading where none is taken")
        return row
    if not isinstance(test_b, Mapping) or set(test_b) != {"max_statistic_p", "total_mmd"}:
        raise ValueError(f"{where}: a marginal Test A without Test B's reading")
    b_clean = mmd_zone(test_b["max_statistic_p"], test_b["total_mmd"]) is Zone.CLEAN_REJECTION
    if b_clean != (auc is None):
        raise ValueError(f"{where}: Test C's AUC is read exactly when Test B is not clean")
    return row


def read_records(
    records: Path, *, arms: Sequence[Arm], geometry: Geometry, seed: int = SEED
) -> tuple[dict[tuple[str, int], list[Row]], str]:
    """Return each (arm, point)'s rows in replicate order, and the commit the records name.

    Raises
    ------
    ValueError
        If a task of the table has no record, a record is off the table or holds another design or
        another count of replicates, a row does not hold what its zone needs, or the records name
        more than one commit.
    """
    expected = design_record(arms, geometry, seed=seed)
    table = tasks(arms)
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    names = {t.name for t in table}
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    rows: dict[tuple[str, int], list[Row]] = {}
    commits = set()
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design") != expected:
            raise ValueError(f"{task.name} ran under another task or design")
        block = doc.get("replicates")
        if not (isinstance(block, list) and len(block) == task.count):
            raise ValueError(f"{task.name} does not hold its {task.count} replicates")
        companions = _arm(arms, task.arm).companions
        rows.setdefault((task.arm, task.point), []).extend(
            _checked_row(row, companions=companions, where=task.name) for row in block
        )
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop())


def confirms(row: Row, *, c_clean_at_floor: bool) -> bool:
    """Return whether §7.3 lets a strong rejection stand beside this replicate, Test D robust.

    ``c_clean_at_floor`` reads Test C as a clean rejection wherever its AUC exceeds its floor,
    the upper reading; without it Test C is never one, the lower reading.
    """
    test_a = mmd_zone(row["test_a_p"], row["test_a_mmd"])
    test_b = test_c = Zone.CLEAN_NULL
    reading = row.get("test_b")
    if reading is not None:
        test_b = mmd_zone(reading["max_statistic_p"], reading["total_mmd"])
        auc = row.get("test_c_auc")
        if c_clean_at_floor and auc is not None and auc > AUC_FLOOR:
            test_c = Zone.CLEAN_REJECTION
    return combined_verdict(test_a, test_b, test_c, window_robust=True) in AT_LEAST_SUGGESTIVE


def _rate(count: int, n: int) -> dict[str, Any]:
    return {"count": count, "rate": count / n, "ci": list(wilson_ci(count, n))}


def point_summary(point: Point, rows: Sequence[Row], *, arm: Arm, rho_w: float) -> dict[str, Any]:
    """Return one point's rates, each with its count and 95% Wilson interval."""
    n = len(rows)
    p_values = [float(row["test_a_p"]) for row in rows]
    mmds = [float(row["test_a_mmd"]) for row in rows]
    zones = [mmd_zone(p, mmd) for p, mmd in zip(p_values, mmds, strict=True)]
    below = [mmd for p, mmd in zip(p_values, mmds, strict=True) if p < CLEAN_P]
    summary: dict[str, Any] = {
        "label": point.label,
        "rho": point.rho,
        "multiple_of_rho_w": point.rho / rho_w,
        "n_replicates": n,
        "power": _rate(sum(p < DEFAULT_ALPHA_REJECTION for p in p_values), n),
        "p_below_0_005": _rate(len(below), n),
        "clean_rejection": _rate(sum(z is Zone.CLEAN_REJECTION for z in zones), n),
        "marginal": _rate(sum(z is Zone.MARGINAL for z in zones), n),
        "quiet": _rate(sum(p >= QUIET_P for p in p_values), n),
        "median_mmd": statistics.median(mmds),
        "smallest_mmd_at_p_below_0_005": min(below) if below else None,
    }
    if arm.companions:
        readings = [row["test_b"] for row in rows if row.get("test_b") is not None]
        summary["test_b_clean_beside_marginal_a"] = sum(
            mmd_zone(b["max_statistic_p"], b["total_mmd"]) is Zone.CLEAN_REJECTION for b in readings
        )
        summary["auc_above_floor_beside_marginal_a"] = sum(
            row.get("test_c_auc") is not None and row["test_c_auc"] > AUC_FLOOR for row in rows
        )
        summary["confirms_lower"] = _rate(
            sum(confirms(row, c_clean_at_floor=False) for row in rows), n
        )
        summary["confirms_upper"] = _rate(
            sum(confirms(row, c_clean_at_floor=True) for row in rows), n
        )
    return summary


def crossing(points: Sequence[Mapping[str, Any]], key: str, *, rho_w: float) -> dict[str, Any]:
    """Read the registered ρ* rule on one rate's curve over the positive points, with its band.

    The band is the rule on the pointwise 95% Wilson bounds: the upper bounds' curve crosses first,
    the lower bounds' last. It is a pointwise band, not a confidence interval for the crossing.
    """
    positive = [point for point in points if point["rho"] > 0.0]
    rhos = [point["rho"] for point in positive]

    def read(values: Sequence[float]) -> tuple[float | None, bool]:
        return interpolate_crossing(rhos, values, target=DEFAULT_TARGET_POWER)

    rho_star, at_floor = read([point[key]["rate"] for point in positive])
    return {
        "rho": rho_star,
        "multiple_of_rho_w": None if rho_star is None else rho_star / rho_w,
        "at_grid_floor": at_floor,
        "pointwise_band": [
            read([point[key]["ci"][1] for point in positive])[0],
            read([point[key]["ci"][0] for point in positive])[0],
        ],
    }


def _difference(ours: Mapping[str, Any], theirs: Mapping[str, Any], key: str) -> dict[str, float]:
    p_a, n_a = ours[key]["rate"], ours["n_replicates"]
    p_b, n_b = theirs[key]["rate"], theirs["n_replicates"]
    return {
        "difference": p_a - p_b,
        "se": math.sqrt(p_a * (1.0 - p_a) / n_a + p_b * (1.0 - p_b) / n_b),
    }


def compose(
    records: Path,
    *,
    arms: Sequence[Arm] | None = None,
    geometry: Geometry = REGISTERED,
    seed: int = SEED,
) -> dict[str, Any]:
    """Read a complete set of records into the design's table.

    Raises
    ------
    ValueError
        As :func:`read_records`.
    """
    design = design_arms(geometry) if arms is None else tuple(arms)
    rows, commit = read_records(records, arms=design, geometry=geometry, seed=seed)
    duration = float(geometry.T_seconds)
    table: dict[str, Any] = {}
    for arm in design:
        rho_w = rho_window_equivalent(arm.n_eggs, duration)
        points = [
            point_summary(point, rows[arm.name, index], arm=arm, rho_w=rho_w)
            for index, point in enumerate(arm.points)
        ]
        entry: dict[str, Any] = {"n_eggs": arm.n_eggs, "rho_w": rho_w, "points": points}
        if arm.companions:
            entry["crossings"] = {
                key: crossing(points, key, rho_w=rho_w)
                for key in ("power", "clean_rejection", "confirms_lower", "confirms_upper")
            }
        table[arm.name] = entry
    reference = {point["label"]: point for point in table[design[0].name]["points"]}
    for arm in design[1:]:
        for point in table[arm.name]["points"]:
            beside = reference.get(point["label"])
            if beside is not None:
                point["difference_from_" + design[0].name] = {
                    key: _difference(point, beside, key) for key in ("power", "p_below_0_005")
                }
    return {
        "design": design_record(design, geometry, seed=seed),
        "alpha": DEFAULT_ALPHA_REJECTION,
        "target_power": DEFAULT_TARGET_POWER,
        "commit": commit,
        "arms": table,
    }


def _arms_asked(args: argparse.Namespace) -> tuple[Arm, ...]:
    try:
        return design_arms(pilot=args.pilot)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")


def main() -> int:
    """Print the plan, run one task, or compose the records."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--pilot", type=int, default=None)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    task.add_argument("--pilot", type=int, default=None)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    composed.add_argument("--pilot", type=int, default=None)
    args = parser.parse_args()
    arms = _arms_asked(args)

    if args.step == "plan":
        table = tasks(arms)
        for index, row in enumerate(table):
            print(index, row.name, row.count)
        print(f"{len(table)} tasks, {sum(row.count for row in table)} replicates")
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, arms=arms)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {len(doc['arms'])} arms at {doc['commit']} -> {args.out}")
        return 0

    table = tasks(arms)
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
        record = run_task(target, arms=arms, geometry=REGISTERED, git_head=commit)
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
