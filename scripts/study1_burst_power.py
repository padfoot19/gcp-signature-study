r"""Measure set-level power against §6.8.7's burst family and Test 3's fluctuation.

Why this exists
---------------
Every power figure in the protocol is measured on injections uniform in time within the window.
§6.8.7's disclosure owes what that condition costs, in either direction: at the same per-window
mean correlation, does delivering it unevenly change set-level Test A or Phase 5 power? The design
is ``docs/preregistration_design_notes.md`` 2026-10-30, fixed before any code or replicate and
adopted by the owner (amendment 2026-10-30, second and third entries). It gates nothing, and moves
no registered value.

What it runs
------------
Five arms on the registered 11-point grid, at 800 replicates a point, 44,000 in all, at the uniform
curve's geometry through ``event_set_calibration``'s own replicate:

- **U**, generator (ii), the control;
- **L**, **M** and **S**, one burst of 600, 60 and 3 s carrying the same mean;
- **F**, the zero-mean AR(1) fluctuation reproducing Test 3's lag-1 figure.

Every arm draws replicate r at point ρ from one seed, so L, M and S are paired with U: the burst
generator makes generator (ii)'s draws in its order. ``_ReplicateSpec`` says injection arms take
distinct ``arm`` slots, which is what they do when they are different controls. Here pairing is the
point, so all five take the curve's slot, under this measurement's own seed.

F's clipped seconds are not in the replicate's output, so each block re-derives them from the
replicate's window seeds (:func:`window_seeds`).

The steps
---------
``plan`` prints the task table, ``task`` runs one block of replicates into one record, and
``compose`` reads a complete set of records into the reported table. A task already recorded is
skipped, so a failed pack is resubmitted as is. ``--replicates 5`` is the design's pilot, which
times the run before any budget is spent; its records are refused by a composition of the real one.

Usage::

    python scripts/study1_burst_power.py plan
    python scripts/study1_burst_power.py task --index 0 --out DIR/records
    python scripts/study1_burst_power.py compose --records DIR/records --out DIR/burst_power.json

References
----------
- ``docs/preregistration_design_notes.md`` 2026-10-30; ``docs/amendments.md`` 2026-10-30, second
  and third entries; ``docs/pre_registration.md`` §6.8.7, §7.8 D3(b).
- Bancel, P. A. (2015). Test 3, the lag-1 figure the fluctuation reproduces.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.controls.anchor import bracket_grid
from gcpsig.controls.calibration_utils import MONOTONE_TOLERANCE, monotone_within
from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_CURVE,
    CURVE_REPLICATE_FLOOR,
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    EVENT_SET_INJECTION,
    GridPointResult,
    ReplicateOutcome,
    _aggregate_point,
    _curve_specs,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    interpolate_crossing,
)
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_ALPHA_REJECTION,
    DEFAULT_TARGET_POWER,
    FLUCTUATION_PHI,
    FLUCTUATION_SIGMA,
    Injection,
    _paired_se_of_difference,
)
from gcpsig.controls.synthetic import FluctuatingInterEggCorrelationGenerator
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE

#: The arms, by the design's letters.
ARMS: Final[dict[str, Injection]] = {
    "U": EVENT_SET_INJECTION,
    "L": "burst_600",
    "M": "burst_60",
    "S": "burst_3",
    "F": "fluctuation",
}
#: The arms sharing U's draws, whose differences from it are paired.
PAIRED_ARMS: Final[tuple[str, ...]] = ("L", "M", "S")
#: Fixed in the design before any code, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026103001
#: The design's c: the uniform curve's, whatever §9.1 locks.
C_PHI: Final[float] = 0.5
#: Replicates in one task: 16 min to 1.7 h at the recorded 95–313 core-seconds a replicate.
BLOCK: Final[int] = 20


@dataclass(frozen=True)
class Geometry:
    """What a replicate is run at; the defaults are the uniform curve's."""

    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = DEFAULT_T_SECONDS
    n_eggs: int = DEFAULT_N_CAL
    depth: int = DEFAULT_DEPTH
    B: int = B_PREREG
    sub_window_tau: int = SUBPATH_TAU_HEADLINE
    chunk_size: int = 500


REGISTERED: Final[Geometry] = Geometry()


def registered_grid() -> tuple[float, ...]:
    """Return the registered 11-point grid, the uniform curve's own points."""
    return tuple(bracket_grid(n_eggs=DEFAULT_N_CAL, T_w_seconds=float(DEFAULT_T_SECONDS)))


@dataclass(frozen=True)
class BurstTask:
    """One block of replicates of one arm at one grid point."""

    arm: str
    point: int
    first: int
    count: int

    @property
    def name(self) -> str:
        """The task's record's file stem."""
        return f"{self.arm}_{self.point:02d}_{self.first:05d}"


def tasks(n_replicates: int, n_points: int) -> list[BurstTask]:
    """Return the task table, in the fixed order ``--index`` reads."""
    return [
        BurstTask(arm, point, first, min(BLOCK, n_replicates - first))
        for arm in ARMS
        for point in range(n_points)
        for first in range(0, n_replicates, BLOCK)
    ]


def design_record(
    geometry: Geometry, grid: Sequence[float], n_replicates: int, *, seed: int = SEED
) -> dict[str, Any]:
    """Return what a record ran under, which a composition refuses to mix."""
    return {
        "seed": seed,
        "c_phi": C_PHI,
        "grid": list(grid),
        "n_replicates": n_replicates,
        "geometry": asdict(geometry),
    }


def replicate_specs(
    task: BurstTask, *, geometry: Geometry, grid: Sequence[float], seed: int = SEED
) -> list[_ReplicateSpec]:
    """Return the task's replicates, the curve runner's own specs at this arm's injection."""
    specs = _curve_specs(
        master_seed=seed,
        arm=_ARM_CURVE,
        grid=(grid[task.point],),
        c_phi=C_PHI,
        n_replicates=task.first + task.count,
        m_events=geometry.m_events,
        n_baseline_per_event=geometry.n_baseline_per_event,
        T_seconds=geometry.T_seconds,
        n_eggs=geometry.n_eggs,
        depth=geometry.depth,
        B=geometry.B,
        chunk_size=geometry.chunk_size,
        with_phase5=True,
        sub_window_tau=geometry.sub_window_tau,
        injection=ARMS[task.arm],
    )
    return specs[task.first :]


def window_seeds(spec: _ReplicateSpec) -> list[int]:
    """Return the seed each event window's generator draws from, in window order.

    The replicate's own walk: its first child seeds the event group, ``_simulate_group`` spawns one
    child a window, and ``_generate_window_trial_sums`` one a path, whose first word is the seed.
    A test pins this against the seeds the generator is called with.
    """
    events = _replicate_seed_seq(spec).spawn(4)[0]
    return [
        int(window.spawn(1)[0].generate_state(1, dtype=np.uint32)[0])
        for window in events.spawn(spec.m_events)
    ]


def clipped_seconds(spec: _ReplicateSpec) -> int:
    """Return how many of a fluctuation replicate's event seconds were clipped (design, arm F)."""
    generator = FluctuatingInterEggCorrelationGenerator(
        rho=spec.rho, sigma=FLUCTUATION_SIGMA, phi=FLUCTUATION_PHI
    )
    return sum(
        generator.clipped_seconds(spec.T_seconds, spec.n_eggs, seed=seed)
        for seed in window_seeds(spec)
    )


def run_task(
    task: BurstTask,
    *,
    geometry: Geometry,
    grid: Sequence[float],
    n_replicates: int,
    git_head: str | None = None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Run one block and return its record."""
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    specs = replicate_specs(task, geometry=geometry, grid=grid, seed=seed)
    outcomes = [_run_replicate(spec) for spec in specs]
    return {
        "task": asdict(task),
        "design": design_record(geometry, grid, n_replicates, seed=seed),
        "rho": grid[task.point],
        "outcomes": [asdict(outcome) for outcome in outcomes],
        "clipped_seconds": [clipped_seconds(s) for s in specs] if task.arm == "F" else None,
        "provenance": run_provenance(
            started=started,
            wall_s=time.perf_counter() - clock,
            workers=1,
            git_head=git_head,
        ),
    }


def _outcome(row: Mapping[str, Any]) -> ReplicateOutcome:
    fields = dict(row)
    fields["level_mmds"] = tuple(fields["level_mmds"])
    summary = fields["p5_summary_ps"]
    fields["p5_summary_ps"] = None if summary is None else tuple(summary)
    return ReplicateOutcome(**fields)


def read_records(
    records: Path, *, geometry: Geometry, grid: Sequence[float], n_replicates: int, seed: int = SEED
) -> tuple[dict[tuple[str, int], list[ReplicateOutcome]], dict[int, list[int]], str]:
    """Return each (arm, point)'s outcomes in replicate order, F's clip counts, and the commit.

    Raises
    ------
    ValueError
        If a task of the table has no record, a record is off the table or holds another design or
        another count of replicates, or the records name more than one commit.
    """
    expected = design_record(geometry, grid, n_replicates, seed=seed)
    table = tasks(n_replicates, len(grid))
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    names = {t.name for t in table}
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    outcomes: dict[tuple[str, int], list[ReplicateOutcome]] = {}
    clips: dict[int, list[int]] = {}
    commits = set()
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design") != expected:
            raise ValueError(f"{task.name} ran under another task or design")
        rows = doc.get("outcomes")
        if not (isinstance(rows, list) and len(rows) == task.count):
            raise ValueError(f"{task.name} does not hold its {task.count} replicates")
        outcomes.setdefault((task.arm, task.point), []).extend(_outcome(row) for row in rows)
        if task.arm == "F":
            clips.setdefault(task.point, []).extend(doc["clipped_seconds"])
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return outcomes, clips, str(commits.pop())


def _crossing(
    grid: Sequence[float],
    powers: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    uniform: float | None,
) -> dict[str, Any]:
    """Read the registered ρ* rule on a curve, with its pointwise band (design, "What is reported").

    The band is the rule on the pointwise 95% Wilson bounds: the upper bounds' curve crosses first,
    the lower bounds' last. It is a pointwise band, not a confidence interval for the crossing.
    """
    rho_star, at_floor = interpolate_crossing(grid, powers, target=DEFAULT_TARGET_POWER)
    return {
        "rho_star": rho_star,
        "at_grid_floor": at_floor,
        "pointwise_band": [
            interpolate_crossing(grid, upper, target=DEFAULT_TARGET_POWER)[0],
            interpolate_crossing(grid, lower, target=DEFAULT_TARGET_POWER)[0],
        ],
        "ratio_to_uniform": None if rho_star is None or uniform is None else rho_star / uniform,
    }


def _read(row: GridPointResult, *, phase5: bool) -> tuple[float, tuple[float, float]]:
    """Return one test's power and interval at a point; every replicate here ran Phase 5."""
    if not phase5:
        return row.test_a_power, row.test_a_power_ci
    assert row.phase5_joint_power is not None and row.phase5_joint_power_ci is not None
    return row.phase5_joint_power, row.phase5_joint_power_ci


def _rejections(outcomes: Sequence[ReplicateOutcome], *, phase5: bool) -> list[bool]:
    p_values = [o.p5_joint_p if phase5 else o.test_a_p for o in outcomes]
    return [p is not None and p < DEFAULT_ALPHA_REJECTION for p in p_values]


def _difference(
    arm: str, outcomes: Sequence[ReplicateOutcome], uniform: Sequence[ReplicateOutcome]
) -> dict[str, Any]:
    """Return one point's difference from U on each test, paired where the draws are shared."""
    out: dict[str, Any] = {}
    for label, phase5 in (("test_a", False), ("phase5", True)):
        a, b = _rejections(outcomes, phase5=phase5), _rejections(uniform, phase5=phase5)
        n = len(a)
        p_a, p_b = sum(a) / n, sum(b) / n
        if arm in PAIRED_ARMS:
            se = _paired_se_of_difference(a, b)
        else:
            se = math.sqrt((p_a * (1.0 - p_a) + p_b * (1.0 - p_b)) / n)
        out[label] = {"difference": p_a - p_b, "se": se, "paired": arm in PAIRED_ARMS}
    return out


def compose(
    records: Path,
    *,
    geometry: Geometry = REGISTERED,
    grid: Sequence[float] | None = None,
    n_replicates: int = CURVE_REPLICATE_FLOOR,
    seed: int = SEED,
) -> dict[str, Any]:
    """Read a complete set of records into the design's table.

    For each arm and point, Test-A and Phase-5 joint power with 95% Wilson intervals; for L, M and
    S the paired difference from U, for F the unpaired one and the clipped seconds. Each arm's 80%
    crossing, by the registered ρ* rule, stands beside U's as a ratio, with a pointwise band.
    """
    points = registered_grid() if grid is None else tuple(grid)
    outcomes, clips, commit = read_records(
        records, geometry=geometry, grid=points, n_replicates=n_replicates, seed=seed
    )
    curves = {
        arm: [
            _aggregate_point(
                rho,
                outcomes[arm, i],
                alpha=DEFAULT_ALPHA_REJECTION,
                with_phase5=True,
            )
            for i, rho in enumerate(points)
        ]
        for arm in ARMS
    }

    def crossing_of(arm: str, reference: float | None, *, phase5: bool) -> dict[str, Any]:
        reads = [_read(row, phase5=phase5) for row in curves[arm]]
        return _crossing(
            points,
            [power for power, _ in reads],
            [ci[0] for _, ci in reads],
            [ci[1] for _, ci in reads],
            reference,
        )

    uniform_a = crossing_of("U", None, phase5=False)["rho_star"]
    uniform_p5 = crossing_of("U", None, phase5=True)["rho_star"]
    arms: dict[str, Any] = {}
    for arm in ARMS:
        rows = curves[arm]
        table = []
        for i, row in enumerate(rows):
            entry: dict[str, Any] = asdict(row)
            if arm != "U":
                entry["difference_from_uniform"] = _difference(
                    arm, outcomes[arm, i], outcomes["U", i]
                )
            if arm == "F":
                entry["clipped_seconds"] = sum(clips[i])
            table.append(entry)
        arms[arm] = {
            "injection": ARMS[arm],
            "points": table,
            "test_a_crossing": crossing_of(arm, uniform_a, phase5=False),
            "phase5_crossing": crossing_of(arm, uniform_p5, phase5=True),
            "test_a_monotonic": monotone_within(
                [r.test_a_power for r in rows], tolerance=MONOTONE_TOLERANCE, n=n_replicates
            ),
            "phase5_monotonic": monotone_within(
                [_read(r, phase5=True)[0] for r in rows],
                tolerance=MONOTONE_TOLERANCE,
                n=n_replicates,
            ),
        }
    return {
        "design": design_record(geometry, points, n_replicates, seed=seed),
        "alpha": DEFAULT_ALPHA_REJECTION,
        "target_power": DEFAULT_TARGET_POWER,
        "commit": commit,
        "arms": arms,
    }


def _table(n_replicates: int) -> list[BurstTask]:
    if n_replicates < 1:
        sys.exit(f"refused: --replicates must be positive; got {n_replicates}")
    return tasks(n_replicates, len(registered_grid()))


def main() -> int:
    """Print the plan, run one task, or compose the records."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--replicates", type=int, default=CURVE_REPLICATE_FLOOR)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    task.add_argument("--replicates", type=int, default=CURVE_REPLICATE_FLOOR)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    composed.add_argument("--replicates", type=int, default=CURVE_REPLICATE_FLOOR)
    args = parser.parse_args()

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
            doc = compose(args.records, n_replicates=args.replicates)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {len(doc['arms'])} arms at {doc['commit']} -> {args.out}")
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
        record = run_task(
            target,
            geometry=REGISTERED,
            grid=registered_grid(),
            n_replicates=args.replicates,
            git_head=commit,
        )
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
