r"""Run the §7.6 / §7.8-C2 follow-up measurement: one replicate a task, 5,000 tasks, one summary.

Why this exists
---------------
Four reported measurements are owed in one follow-up run, each gating nothing
(:mod:`gcpsig.controls.runners.level_locus_followup`, which holds the construction, the seed, the
task table and the reading rule; ``docs/preregistration_design_notes.md`` 2026-12-05, second entry,
fixes them before any replicate):

- §7.6's directional rate where Test A rejects, at ρ* and at the matching sign-mixed push;
- §7.6's directional rate on a push whose sign is a fair coin for each event window;
- §7.8-C2's lag reading among the replicates §7.6's persistence conjunct removes;
- §7.8-C2's lag reading under the period rule, on the sixteen cells of the 1009207[] verification.

This is its command line. It reads no archive file: the calendar it reads is the registry's.

Steps
-----
- ``plan --calendar FILE --out DIR``: the run's construction and the pinned main-set calendar's
  tiles (the events the period rule admits, :func:`~gcpsig.controls.runners.period_floors.
  admitted_calendar`; on the registered calendar 464 of 465, #223 left), written once to
  ``DIR/plan.json``. Every tile of each: the geometry before amendment 2026-12-09 (seventh entry)'s
  read-once pass, kept as the recorded run measured it
  (:mod:`gcpsig.controls.runners.level_locus_followup`).
- ``packs --out DIR --packs N [--arm central|period]``: the tasks not yet recorded, dealt into N
  lines, a pack file for ``scripts/hpc/pack_parallel.pbs``.
- ``run --task K --out DIR``: task K's replicate, written once to
  ``DIR/records/<arm>_<label>_<replicate>.json`` with the commit, the plan's digest, the seed and
  its cost (wall time and peak memory, :func:`~gcpsig.controls.runners._verdict.run_provenance`). A
  task already recorded exits 0 at once.
- ``summary --out DIR``: every record read, audited and composed by the reading rule; written once
  to ``DIR/followup_summary.json`` under the measurement's own id, never a control's. It refuses
  unless every task is recorded.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before it writes (:func:`~gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.
runners._verdict.unmoved`). A refusal exits 1.

Usage::

    python scripts/study1_level_locus_followup.py plan --calendar C --out DIR
    python scripts/study1_level_locus_followup.py packs --out DIR --packs 4 --arm central
    python scripts/study1_level_locus_followup.py run --task 0 --out DIR
    python scripts/study1_level_locus_followup.py summary --out DIR
"""

from __future__ import annotations

import os

# One BLAS thread a task; the job exports these too.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.controls.runners import level_locus_followup as followup
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import (
    cost_of,
    run_provenance,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    load_calendar,
    load_main_set_calendar,
)

PLAN_FILE = "plan.json"
RECORDS = "records"
#: The keys of a record file.
ROW_KEYS = frozenset({"git_commit", "plan_sha256", "seed", "task", "provenance", "record"})

_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def tiles_of(path: Path) -> tuple[list[int], dict[str, str]]:
    """Return the tile count of each event the period rule admits, in event order, and those it leaves.

    The calendar loader refuses any file but the pinned one; the events admitted are
    :func:`~gcpsig.controls.runners.period_floors.admitted_calendar`'s, its registered time the
    calendar's events and those its calendar step rejected, tiled by
    :func:`~gcpsig.controls.runners.period_floors.event_tiles`.
    """
    calendar = load_main_set_calendar(path)
    _events, rejected = load_calendar(path)
    kept, left = pf.admitted_calendar(calendar, rejected=rejected)
    tiles = [len(t.starts) for t in pf.event_tiles(kept)]
    return tiles, {str(k): str(v) for k, v in sorted(left.items())}


def _plan_doc(out: Path) -> tuple[dict[str, Any], str]:
    """Return the plan's document and its digest, refusing one this code would not write."""
    raw = (out / PLAN_FILE).read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("measurement_id") != followup.MEASUREMENT_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a plan of {followup.MEASUREMENT_ID}")
    echo = doc["echo"]
    expected = followup.plan_echo(
        echo["tile_counts"], calendar_sha256=echo["calendar_sha256"], left=echo["left"]
    )
    if echo != expected:
        raise ValueError(f"{out / PLAN_FILE} fixes another construction than this code's")
    return doc, hashlib.sha256(raw).hexdigest()


def _tile_counts(doc: dict[str, Any]) -> list[int]:
    """Return the plan's tile counts, refusing a calendar that moved since the plan."""
    path = Path(doc["calendar"])
    echo = doc["echo"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != echo["calendar_sha256"]:
        raise ValueError(f"{path} is not the calendar the plan was written on")
    tiles, left = tiles_of(path)
    if (tiles, left) != (echo["tile_counts"], echo["left"]):
        raise ValueError("the calendar's tiles are not the plan's")
    return tiles


def record_name(task: int) -> str:
    """Return task ``task``'s record file name: ``<arm>_<label>_<replicate>.json``."""
    cell, replicate = followup.task_of(task)
    return f"{cell.arm}_{cell.label}_{replicate:04d}.json"


def load_rows(out: Path, commit: str, plan_sha: str) -> dict[int, dict[str, Any]]:
    """Return every recorded task's row, by task, refusing one of another commit, plan or task.

    Raises
    ------
    ValueError
        If a record file is malformed, names another commit, plan or seed, or its name is not its
        own task's.
    """
    rows: dict[int, dict[str, Any]] = {}
    for path in sorted((out / RECORDS).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or set(doc) != ROW_KEYS:
            raise ValueError(f"{path.name} is not a record file")
        if doc["git_commit"] != commit:
            raise ValueError(f"{path.name}: a record of {doc['git_commit']}, not {commit}")
        if doc["plan_sha256"] != plan_sha:
            raise ValueError(f"{path.name}: a record of another plan")
        if doc["seed"] != followup.SEED:
            raise ValueError(f"{path.name}: drawn at seed {doc['seed']}, not {followup.SEED}")
        task = doc["task"]
        if type(task) is not int or path.name != record_name(task):
            raise ValueError(f"{path.name} holds task {task!r}'s record")
        rows[task] = doc
    return rows


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's construction and the calendar's tiles, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    calendar = Path(args.calendar).resolve()
    tiles, left = tiles_of(calendar)
    echo = followup.plan_echo(
        tiles, calendar_sha256=hashlib.sha256(calendar.read_bytes()).hexdigest(), left=left
    )
    doc = {"measurement_id": followup.MEASUREMENT_ID, "echo": echo, "calendar": str(calendar)}
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(
        f"planned at seed {followup.SEED}: {echo['n_tasks']} tasks, {len(tiles)} period events "
        f"({sum(tiles)} tiles), {len(left)} left to the central rule"
    )
    return 0


def _due(out: Path, commit: str) -> list[int]:
    _doc, plan_sha = _plan_doc(out)
    done = load_rows(out, commit, plan_sha)
    return [k for k in range(followup.n_tasks()) if k not in done]


def cmd_packs(args: argparse.Namespace) -> int:
    """Print the tasks not yet recorded, of one arm or both, dealt into ``--packs`` lines."""
    due = _due(Path(args.out), _start())
    if args.arm is not None:
        due = [k for k in due if followup.task_of(k)[0].arm == args.arm]
    if not due:
        raise ValueError("no task is due")
    if args.packs < 1:
        raise ValueError(f"--packs is at least 1; got {args.packs}")
    lines = [due[i :: args.packs] for i in range(min(args.packs, len(due)))]
    print("\n".join(" ".join(str(k) for k in line) for line in lines))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Draw one task's replicate and write its record, its seed and its cost, once."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    cell, replicate = followup.task_of(args.task)
    path = out / RECORDS / record_name(args.task)
    if path.exists():
        print(f"task {args.task} ({cell.key} {replicate}): recorded already")
        return 0
    load_rows(out, commit, plan_sha)
    tiles = _tile_counts(doc)
    print(f"task {args.task}: {cell.key} replicate {replicate}", flush=True)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    record = followup.run_task(args.task, tiles)
    wall = time.perf_counter() - clock
    failures = followup.record_failures(record, cell, replicate)
    if failures:
        raise ValueError(f"task {args.task}'s record does not read: {failures}")
    unmoved(commit, Path(__file__))
    row = {
        "git_commit": commit,
        "plan_sha256": plan_sha,
        "seed": followup.SEED,
        "task": args.task,
        "provenance": run_provenance(started=started, wall_s=wall, workers=1, git_head=commit),
        "record": record,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(row, handle)
    print(
        f"task {args.task}: {wall:.0f} s, peak {row['provenance']['peak_rss_self_gb']:.2f} GB; "
        f"locus {record['locus']}, lag reading {record['reading']}"
    )
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    """Compose every record by the reading rule and write the summary once."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    _tile_counts(doc)
    rows = load_rows(out, commit, plan_sha)
    missing = [k for k in range(followup.n_tasks()) if k not in rows]
    if missing:
        raise ValueError(f"{len(missing)} tasks are not recorded, the first {missing[:5]}")
    by_key: dict[str, list[dict[str, Any]]] = {c.key: [] for c in followup.measurement_plan()}
    for task in range(followup.n_tasks()):
        cell, _replicate = followup.task_of(task)
        by_key[cell.key].append(rows[task]["record"])
    cost = {
        arm: arm_cost([rows[k]["provenance"] for k in rows if followup.task_of(k)[0].arm == arm])
        for arm in followup.ARM_CODE
    }
    summary = followup.summarise(by_key, cost=cost)
    unmoved(commit, Path(__file__))
    path = out / followup.SUMMARY_FILE
    write_verdict(
        summary, path, control_id=followup.MEASUREMENT_ID, notes=args.notes, git_commit=commit
    )
    for label, rates in summary.conditional_specificity.items():
        h = rates["headline"]
        print(f"{label}: directional {h['k']} of {h['n']} where Test A rejects (c = {h['c']})")
    print(f"wrote {path}: a dated measurement, not a verdict")
    return 0


def arm_cost(provenances: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Return an arm's cost: :func:`~gcpsig.controls.runners._verdict.cost_of`, and its core-hours.

    One task holds one core (the job exports one BLAS thread), so an arm's core-hours are its
    tasks' wall time summed.
    """
    return {
        **cost_of(provenances),
        "core_hours": sum(float(p["wall_s"]) for p in provenances) / 3600,
    }


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--calendar", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_plan)
    k = sub.add_parser("packs")
    k.add_argument("--out", required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--arm", choices=sorted(followup.ARM_CODE), default=None)
    k.set_defaults(fn=cmd_packs)
    r = sub.add_parser("run")
    r.add_argument("--task", type=int, required=True)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summary")
    s.add_argument("--out", required=True)
    s.add_argument("--notes", default="")
    s.set_defaults(fn=cmd_summary)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; a refusal exits 1 with its reason."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
