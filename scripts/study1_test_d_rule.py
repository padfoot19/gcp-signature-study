"""A candidate reading of Test D, confirmed or refused on replicates that did not suggest it.

**Why.** The tree-under-effect run (``docs/phase6_diagnostics.md`` 2026-11-16, second entry) found
that §6.4's criterion reads fragile on every rejection of the effect §6.8.7's anchor defines: 0 of
394 at ρ_w and 0 of 400 at twice it. Four of its twelve windows hold none of an effect inside the
analysed window, and at the claimed size the p-value's band is drawn again at each of thirteen
readings. The owner asked for a reading with power and, on 2026-11-16, approved this run before
any amendment. The candidate was read off the tree run's own rows, which therefore cannot confirm
it.

**The candidate.** Test A's result is robust when its p stays under 0.05 in at least 6 of the 8
perturbations whose window shares a second with the analysed one: the start shifts of ±1 and ±5
minutes and the four duration changes. The shifts of ±15 and ±30 minutes move a 900-s window
wholly off itself; they would be reported and gate nothing.

Three other readings are made of the same rows. They are named here so that they are comparisons
and not later choices, and they decide nothing:

- p under 0.05 in at least 7 of the 13 windows, the unperturbed one counted;
- p under 0.05 under each of the four smallest perturbations, ±1 minute and ±25%;
- §6.4's criterion as registered then: one p band under all 12 (until amendment 2026-11-18).

**Design.** Four cells at the tree run's geometry, floors, 450 events and replicate
(``study1_tree_power.run_replicate``), under this run's own seed:

- ``window_1``, 400 replicates: ρ_w in the analysed 900 s and nowhere else. The cell the candidate
  must pass.
- ``edge_1`` and ``edge_3``, 200 each: the same total, and three times it, in the first 60 s of the
  analysed window and nowhere else. A start shift of one minute removes it, and so does either
  shortened window. This is the result Test D exists to refuse, one that depends on where the
  boundary was put (the proposal's event-window criticism, after May & Spottiswoode 2002). The
  cells the candidate must refuse.
- ``null``, 4,000: no effect. About one in twenty rejects at 0.05, and Test D runs on those.

Test C runs only where it decides §7.2's class. Its p is read against the 400 null-cell AUCs of the
tree run, which the plan carries: one shared null at the same geometry (amendment 2026-11-14,
third entry).

**Reading, fixed here before any replicate.** Under the candidate:

1. *Power.* ``window_1``'s share of positive verdicts, strong rejection or suggestive
   confirmation, is at least 0.80, the protocol's target.
2. *The artefact.* In each ``edge`` cell, at least 0.90 of Test A's rejections read fragile.
3. *The null,* reported and not a criterion: the share of the null cell's rejections that read
   robust, and the cell's share of positive verdicts. Test A's level bounds a false positive
   whatever Test D reads.

The candidate is confirmed when 1 and 2 hold, on the shares themselves. Each is given with its
Wilson interval. Confirmed or not, this run changes no rule: §6.4 moves only by a dated amendment,
which is the owner's decision.

**The instrument.** The null cell's Test A must hold its level. The records are refused if its
count of rejections at 0.05 has an exact two-sided binomial p under 0.001 against 0.05. The tree
run asked that a 95% interval contain 0.05, which a sound instrument fails one time in twenty.

**Modelling choices** beyond the tree run's, which its docstring states.

- *The edge is 60 s,* the smallest shift §6.4 makes. An effect confined to a minute that lies two
  minutes or more inside the window survives ±1 minute and ±25%, and every reading here calls it
  robust. No cell tests that: it is what robust to the boundary means.
- *The edge's size.* Its correlation is ρ_w·T/60 on those seconds, the window shape's total. A
  workstation check of one replicate at each size (2026-11-16, three baselines an event) read
  Test A's MMD² at 5.7×10⁻⁴ and 6.0×10⁻³, beside the window shape's 4.6×10⁻⁴ at ρ_w, with the
  burst in five of the thirteen windows and the other eight at p from 0.19 to 0.98.
- *The tasks' order.* Four quarters, each holding a quarter of every cell's blocks with the long
  ones first, so that a pack of one quarter fills a node (the job file).

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_test_d_rule.py plan --calendar calendar.json --tree-plan tree_plan.json \
        --tree-records tree_records/ --out plan.json
    python scripts/study1_test_d_rule.py count --plan plan.json
    python scripts/study1_test_d_rule.py task --plan plan.json --index 0 --out records/
    python scripts/study1_test_d_rule.py compose --plan plan.json --records records/ --out rule.json

``plan --pilot N`` writes a plan of N replicates a cell, and ``count`` prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §6.4, §7.1, §7.2.
- ``docs/phase6_diagnostics.md`` 2026-11-16, second entry (the run that suggested the candidate).
- ``docs/phase6_diagnostics.md`` 2026-11-17 (this measurement's result: the criteria were met).
- ``scripts/study1_tree_power.py`` (the replicate, the 450 events, the reading of a row).
- May, E. C. & Spottiswoode, S. J. P. (2002), as ``docs/proposal_v2.tex`` cites them for the
  event-window criticism.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_tree_power as tree

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_scan_run import write_exclusive

Row = Mapping[str, Any]
Rule = Callable[[Row], bool]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111603
#: Shape and multiple of each cell, as ``study1_tree_power.rho_profile`` reads them.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("window_1", "window", 1.0),
    ("edge_1", "edge", 1.0),
    ("edge_3", "edge", 3.0),
)
REPLICATES: Final[Mapping[str, int]] = {
    "null": 4_000,
    "window_1": 400,
    "edge_1": 200,
    "edge_3": 200,
}
#: The parts the task table is ordered in: one pack of the job file each.
QUARTERS: Final[int] = 4
#: The level a perturbed window is read at: §7.1's marginal cut, under which Test D runs at all.
ALPHA: Final[float] = tree.ALPHA
#: The candidate: this many of the overlapping perturbations keep p under ``ALPHA``.
PRIMARY: Final[str] = "six_of_eight"
PRIMARY_NEED: Final[int] = 6
N_OVERLAPPING: Final[int] = 8
#: The first comparison: this many of the 13 windows, the unperturbed one counted.
MAJORITY_NEED: Final[int] = 7
#: The second comparison: §6.4's four smallest perturbations, each of which must keep p under it.
SMALL: Final[tuple[str, ...]] = ("start-60s", "start+60s", "duration*0.75", "duration*1.25")
#: Criterion 1's share of positive verdicts and criterion 2's share of fragile rejections.
POWER_TARGET: Final[float] = tree.TARGET
FRAGILE_TARGET: Final[float] = 0.90
#: The instrument's check: the exact binomial p under which the null cell is off its level.
LEVEL_CHECK_P: Final[float] = 0.001
#: What a replicate is computed under, taken from the tree run's own record of it.
_SHARED: Final[tuple[str, ...]] = (
    "cv_seed",
    "c_phi",
    "effect_threshold",
    "auc_floor",
    "p5_floor",
    "alpha",
    "reach",
    "block",
    "locus_b",
    "geometry",
    "perturbations",
    "calendar_sha256",
    "profiles",
)


@dataclass(frozen=True)
class Spec:
    """One confirmation run: what it draws, which reading is its candidate, and how that is read.

    Every step takes one and reads the run's seed, cells and candidate from it and from nowhere
    else. The default is this file's run, :data:`FIRST`. ``cells`` holds the null cell first.
    ``parts`` is the number of packs the task table is ordered in, written to the plan as
    ``quarters``. ``primary`` names one of :func:`rules`. ``criteria`` takes the candidate's
    summaries by cell and returns the reading, which holds the key ``confirmed``. ``declared`` is
    whatever else the plan states, so that a plan read under other criteria is refused.

    Two more are for a run that draws worlds beyond this file's. ``worlds`` gives a cell what
    its replicate is drawn under where that is not the plan's geometry: ``n_eggs``, ``missing``
    and ``c_leading``, as ``study1_tree_power.run_replicate`` takes them. ``composer`` composes
    the records in place of :func:`compose`, with its arguments.
    """

    driver: str
    seed: int
    cells: tuple[tuple[str, str, float], ...]
    replicates: Mapping[str, int]
    parts: int
    primary: str
    criteria: Callable[[Mapping[str, Mapping[str, Any]]], dict[str, Any]]
    declared: Mapping[str, Any] = field(default_factory=dict)
    worlds: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    composer: Callable[[Path, Mapping[str, Any], Spec], dict[str, Any]] | None = None


def overlapping(geometry: tree.Geometry) -> tuple[str, ...]:
    """Return the perturbations whose window shares a second with the analysed one."""
    first, end = tree.REACH, tree.REACH + geometry.T_seconds
    return tuple(
        label
        for label, (start, duration) in tree.perturbed_spans(geometry).items()
        if start < end and start + duration > first
    )


def rules(geometry: tree.Geometry) -> dict[str, Rule]:
    """Return the four readings of a row's twelve contrasts, the candidate first.

    Raises
    ------
    ValueError
        If the geometry's overlapping perturbations are not the eight the candidate counts.
    """
    inside = overlapping(geometry)
    if len(inside) != N_OVERLAPPING or not set(SMALL) <= set(inside):
        raise ValueError(f"the candidate counts {N_OVERLAPPING} overlapping windows, not {inside}")

    def six_of_eight(row: Row) -> bool:
        return bool(sum(row["test_d"][label][0] < ALPHA for label in inside) >= PRIMARY_NEED)

    def seven_of_thirteen(row: Row) -> bool:
        kept = sum(p < ALPHA for p, _ in row["test_d"].values())
        return bool(int(row["test_a_p"] < ALPHA) + kept >= MAJORITY_NEED)

    def four_small(row: Row) -> bool:
        return all(row["test_d"][label][0] < ALPHA for label in SMALL)

    return {
        PRIMARY: six_of_eight,
        "seven_of_thirteen": seven_of_thirteen,
        "four_small": four_small,
        "registered": tree.is_robust,
    }


def _fragile(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Return the share of a cell's rejections that the reading calls fragile."""
    robust = summary["test_d"]["robust_given_rejection"]
    fragile: dict[str, Any] = tree._rate(robust["n"] - robust["count"], robust["n"])
    return fragile


def criteria(cells: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Return the docstring's reading of the candidate's summaries, cell by cell."""
    power = cells["window_1"]["positive"]
    artefact = {}
    for name, shape, _ in CELLS:
        if shape == "edge":
            fragile = _fragile(cells[name])
            artefact[name] = {
                "fragile_given_rejection": fragile,
                "target": FRAGILE_TARGET,
                "met": fragile["rate"] is not None and fragile["rate"] >= FRAGILE_TARGET,
            }
    null = cells[CELLS[0][0]]
    power_met = power["rate"] >= POWER_TARGET
    return {
        "power": {"cell": "window_1", "positive": power, "target": POWER_TARGET, "met": power_met},
        "artefact": artefact,
        "null": {
            "robust_given_rejection": null["test_d"]["robust_given_rejection"],
            "positive": null["positive"],
        },
        "confirmed": power_met and all(cell["met"] for cell in artefact.values()),
    }


#: This file's run: the candidate of 2026-11-16 and the reading fixed in the docstring.
FIRST: Final[Spec] = Spec(
    driver=Path(__file__).stem,
    seed=SEED,
    cells=CELLS,
    replicates=REPLICATES,
    parts=QUARTERS,
    primary=PRIMARY,
    criteria=criteria,
)


def tasks(
    replicates: Mapping[str, int] | None = None, *, spec: Spec = FIRST
) -> list[tree.TreeTask]:
    """Return the task table: every cell's blocks, in parts with the effect cells first.

    ``replicates`` defaults to the run's own counts.
    """
    counts = spec.replicates if replicates is None else replicates
    blocks = {
        name: [
            tree.TreeTask(cell=name, first=first, count=min(tree.BLOCK, counts[name] - first))
            for first in range(0, counts[name], tree.BLOCK)
        ]
        for name, _, _ in spec.cells
    }
    null = spec.cells[0][0]
    order = sorted((name for name, _, _ in spec.cells), key=lambda name: name == null)
    return [
        task
        for part in range(spec.parts)
        for name in order
        for task in blocks[name][part :: spec.parts]
    ]


def null_pool(
    tree_design: Mapping[str, Any],
    tree_records: Path,
    *,
    profiles: Sequence[tree.EventProfile],
    geometry: tree.Geometry,
) -> dict[str, Any]:
    """Return the tree run's null-cell AUCs, with what they were computed under.

    Raises
    ------
    ValueError
        If the tree run's records are incomplete or foreign (``study1_tree_power.read_records``),
        or it ran at another geometry or on other events than this run's ``profiles`` and
        ``geometry``.
    """
    tree_profiles, tree_geometry, _ = tree.read_design(tree_design)
    if tree_geometry != geometry or tuple(tree_profiles) != tuple(profiles):
        raise ValueError("the tree run's geometry or events are not this run's")
    rows, commit, _ = tree.read_records(tree_records, tree_design)
    aucs = [row["test_c_auc"] for row in rows[tree.CELLS[0][0]]]
    if not aucs or any(auc is None for auc in aucs):
        raise ValueError("the tree run's null cell does not hold an AUC on every replicate")
    return {
        "aucs": [float(auc) for auc in aucs],
        "design_sha256": tree.design_digest(tree_design),
        "commit": commit,
    }


def design_record(
    profiles: Sequence[tree.EventProfile],
    geometry: tree.Geometry,
    *,
    replicates: Mapping[str, int],
    calendar_sha256: str | None,
    null: Mapping[str, Any],
    spec: Spec = FIRST,
) -> dict[str, Any]:
    """Return what every record of a run is computed and read under, as JSON reads it.

    Raises
    ------
    ValueError
        If the run declares a key this record already holds.
    """
    base = tree.design_record(profiles, geometry, n_replicates=0, calendar_sha256=calendar_sha256)
    record = {
        "driver": spec.driver,
        "seed": spec.seed,
        "cells": [list(cell) for cell in spec.cells],
        "replicates": {name: int(replicates[name]) for name, _, _ in spec.cells},
        "quarters": spec.parts,
        "edge_seconds": tree.EDGE_SECONDS,
        "rules": {
            "primary": spec.primary,
            "alpha": ALPHA,
            "overlapping": list(overlapping(geometry)),
            "primary_need": PRIMARY_NEED,
            "majority_need": MAJORITY_NEED,
            "small": list(SMALL),
        },
        "criteria": {
            "power_target": POWER_TARGET,
            "fragile_target": FRAGILE_TARGET,
            "level_check_p": LEVEL_CHECK_P,
        },
        "null": dict(null),
        **{key: base[key] for key in _SHARED},
    }
    if set(spec.declared) & set(record):
        raise ValueError(f"the run declares {sorted(set(spec.declared) & set(record))} again")
    record.update(spec.declared)
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def read_design(
    design: Mapping[str, Any], *, spec: Spec = FIRST
) -> tuple[tuple[tree.EventProfile, ...], tree.Geometry, dict[str, int], list[float]]:
    """Return a plan's profiles, geometry, replicate counts and null AUCs.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own contents under ``spec``.
    """
    try:
        geometry = tree.Geometry(**design["geometry"])
        profiles = tuple(
            tree.EventProfile(
                event_id=int(p["event_id"]),
                year=int(p["year"]),
                registered_seconds=int(p["registered_seconds"]),
                segments=tuple((int(a), int(b)) for a, b in p["segments"]),
            )
            for p in design["profiles"]
        )
        replicates = {name: int(design["replicates"][name]) for name, _, _ in spec.cells}
        null = design["null"]
        aucs = [float(auc) for auc in null["aucs"]]
        expected = design_record(
            profiles,
            geometry,
            replicates=replicates,
            calendar_sha256=design["calendar_sha256"],
            null=null,
            spec=spec,
        )
    except (KeyError, TypeError, ValueError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design):
        raise ValueError("the plan was not written by this code at this seed")
    if len(profiles) != geometry.m_events or min(replicates.values()) < 1 or not aucs:
        raise ValueError("the plan's events, replicates or null AUCs are not a run's")
    return profiles, geometry, replicates, aucs


def run_task(
    task: tree.TreeTask,
    design: Mapping[str, Any],
    *,
    git_head: str | None = None,
    spec: Spec = FIRST,
) -> dict[str, Any]:
    """Run one block and return its record.

    Raises
    ------
    ValueError
        If the run gives the block's cell a world this function does not pass on.
    """
    profiles, geometry, _, _ = read_design(design, spec=spec)
    world = dict(spec.worlds.get(task.cell, {}))
    if "n_eggs" in world:
        geometry = replace(geometry, n_eggs=int(world.pop("n_eggs")))
    if not set(world) <= {"missing", "c_leading"}:
        raise ValueError(f"the world of {task.cell} holds {sorted(world)}")
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    cell = [name for name, _, _ in spec.cells].index(task.cell)
    rows = [
        tree.run_replicate(
            cell,
            replicate,
            profiles=profiles,
            geometry=geometry,
            seed=spec.seed,
            cells=spec.cells,
            unconditional_c=False,
            **world,
        )
        for replicate in range(task.first, task.first + task.count)
    ]
    return {
        "task": asdict(task),
        "design_sha256": tree.design_digest(design),
        "replicates": rows,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def compose(records: Path, design: Mapping[str, Any], *, spec: Spec = FIRST) -> dict[str, Any]:
    """Compose the records into the result, with the instrument's check.

    Raises
    ------
    ValueError
        If the run's candidate is not one of :func:`rules`, the records are incomplete or foreign
        (``study1_tree_power.read_table``), or the null cell's Test A is off its level: its count
        of rejections at 0.05 has an exact two-sided binomial p under ``LEVEL_CHECK_P`` against
        0.05.
    """
    if spec.composer is not None:
        return spec.composer(records, design, spec)
    _, geometry, replicates, null_aucs = read_design(design, spec=spec)
    readers = rules(geometry)
    if spec.primary not in readers:
        raise ValueError(f"the candidate {spec.primary!r} is not one of {sorted(readers)}")
    rows, commit, peak = tree.read_table(
        records, tasks(replicates, spec=spec), tree.design_digest(design)
    )
    readings = {
        rule: {
            name: tree.cell_summary(rows[name], null_aucs, null_cell=False, robust=robust)
            for name, _, _ in spec.cells
        }
        for rule, robust in readers.items()
    }
    level = readings[spec.primary][spec.cells[0][0]]["test_a"]["rejects_at_alpha"]
    level_p = float(binomtest(level["count"], level["n"], ALPHA).pvalue)
    if level_p < LEVEL_CHECK_P:
        raise ValueError(
            f"the null cell's Test A rejects {level['count']} of {level['n']} at {ALPHA}: "
            f"binomial p = {level_p:.2g}"
        )
    return {
        "commit": commit,
        "design_sha256": tree.design_digest(design),
        "seed": design["seed"],
        "replicates": replicates,
        "rho_w": rho_window_equivalent(geometry.n_eggs, float(geometry.T_seconds)),
        "null_auc_count": len(null_aucs),
        "null_level_binomial_p": level_p,
        "peak_rss_gb": peak,
        "primary": spec.primary,
        "criteria": spec.criteria(readings[spec.primary]),
        "cells": readings[spec.primary],
        "comparisons": {
            rule: {
                name: {
                    "positive": summary["positive"],
                    "verdicts": summary["verdicts"],
                    "robust_given_rejection": summary["test_d"]["robust_given_rejection"],
                    "fragile_given_rejection": _fragile(summary),
                    "outcomes_enriched": summary["outcomes_enriched"],
                }
                for name, summary in by_cell.items()
            }
            for rule, by_cell in readings.items()
            if rule != spec.primary
        },
    }


def main(
    spec: Spec = FIRST, *, description: str | None = None, files: Sequence[Path] | None = None
) -> int:
    """Write the plan, count its tasks, run one, or compose the records.

    ``files`` are the driver files a task's record answers for: each must be at one commit before
    the task and unmoved after it. The default is this file and the tree driver.
    """
    drivers = (Path(__file__), Path(tree.__file__)) if files is None else tuple(files)
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n")[0] if description is None else description
    )
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--tree-plan", type=Path, required=True)
    plan.add_argument("--tree-records", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, required=True)
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        if args.pilot is not None and args.pilot < 1:
            sys.exit("refused: a pilot needs at least one replicate a cell")
        replicates = (
            dict(spec.replicates)
            if args.pilot is None
            else {name: args.pilot for name, _, _ in spec.cells}
        )
        try:
            calendar = load_main_set_calendar(args.calendar)
            profiles = tree.event_profiles(calendar, tree.REGISTERED)
            tree_design = json.loads(args.tree_plan.read_text(encoding="utf-8"))
            null = null_pool(
                tree_design, args.tree_records, profiles=profiles, geometry=tree.REGISTERED
            )
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        design = design_record(
            profiles,
            tree.REGISTERED,
            replicates=replicates,
            calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
            null=null,
            spec=spec,
        )
        write_exclusive(args.out, json.dumps(design, indent=1).encode("utf-8"))
        table = tasks(replicates, spec=spec)
        print(
            f"{len(table)} tasks, {sum(t.count for t in table)} replicates, "
            f"{len(null['aucs'])} null AUCs, design {tree.design_digest(design)} -> {args.out}"
        )
        return 0

    design = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        _, _, replicates, _ = read_design(design, spec=spec)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if args.step == "count":
        print(len(tasks(replicates, spec=spec)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, design, spec=spec)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        verdict = "confirmed" if doc["criteria"]["confirmed"] else "not confirmed"
        headline = doc.get("headline") or f"the candidate is {verdict}"
        print(f"composed at {doc['commit']}: {headline} -> {args.out}")
        return 0

    table = tasks(replicates, spec=spec)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    # The replicate is the tree measurement's, so every driver file must be the commit's.
    try:
        commits = {start_state(driver) for driver in drivers}
        if len(commits) != 1:
            raise RuntimeError(f"the driver files name commits {sorted(commits)}")
        (commit,) = commits
        record = run_task(target, design, git_head=commit, spec=spec)
        for driver in drivers:
            unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
