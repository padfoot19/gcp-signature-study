r"""Run §6.8.7's period reading at lock: one replicate a task, four points of 800, and its verdict.

Why this exists
---------------
§6.8.7 as amended 2026-11-30 (third entry) reports, gating nothing, the power of Test A's decision
p (§5.3: twice the smaller of the central rule's p and the period rule's pair, at most 1) at ξ₀, ρ*
and ρ_w on the window placement the central curve uses, and at ξ₀ on a field placement, 800
replicates a point, and writes a verdict of its own. This is its command line; the construction,
the task table, the composition and the gate's audit are
:mod:`gcpsig.controls.runners.period_reading`. It runs after the registration commit R, from a
clone pinned at R, after the event-set calibration has selected c and found ρ* and before K. It
reads no archive file.

A replicate costs about 0.6 core-hours (six schedules of 17,958 kept tiles' §5.1 features, and
the engine's Test A at M = 467; ``scripts/hpc/lockin/study1_period_reading.pbs``'s COST), so a task
is one replicate on one core
(``scripts/hpc/lockin/study1_period_reading.pbs``, packed into Atlas's parallel queue by
``scripts/hpc/pack_parallel.pbs``). Task k draws replicate ``k mod 800`` of point
``("window_xi0", "window_rho_star", "window_rho_w", "field_xi0")[k // 800]``.

Steps
-----
- ``plan --event-set-verdict FILE --registry FILE --out DIR``: the run's c (the event-set verdict's
  §9.1 selection), N (its ``config_echo.n_eggs``), ρ* (its ``rho_star_final``) and M (its
  ``config_echo.m_events``, which must be the events the run reads), and the pinned registry
  snapshot, written once to ``DIR/plan.json``. Both rules read one event set (amendment
  2026-12-08, twenty-ninth entry): the main-set windows Test A reads at T = 900 s, 467 on the
  pinned snapshot, through the archive's code with every day held (:func:`gcpsig.controls.
  runners.period_reading.registry_event_layouts`). The period rule reads those it admits, at the
  positions it keeps, each tile once (:func:`gcpsig.controls.runners.period_floors.
  registry_read_once_positions`, as the period floors' driver reads them; amendment 2026-12-09,
  seventh entry); the plan records the events it leaves to the central rule, on the pinned
  snapshot #223 for its weeks and 52 by the read-once pass. ``--provisional`` in place of the
  verdict plans a dry run at c = 0.5, N = 30 and the recorded ρ* = 4.11e-4, which the gate reads
  as not this run's unless the event-set verdict selects them. The plan read the main-set
  calendar's 465 events (``--calendar``) until that entry was built, and was refused against the
  verdict's M of 467; the dated pilot still reads the calendar.
- ``due --out DIR``: the tasks now due, from the records so far.
- ``packs --out DIR --packs N``: the due tasks dealt into N lines, a pack file for
  ``pack_parallel.pbs``; ``--pilot`` deals only the pilot's, the first two replicates of each point.
- ``run --task K --out DIR``: one due task's replicate, written once to
  ``DIR/records/<point>_<replicate>.json`` as ``{"git_commit", "plan_sha256", "record"}``. A task
  already recorded is skipped; one not due is refused.
- ``compose --out DIR``: every record at this commit and plan composed; the verdict written once to
  ``DIR/period_reading.json`` and read back as the gate reads it.
- ``status --out DIR``: each point's recorded replicates, and what is due.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before it writes (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.
runners._verdict.unmoved`). A refusal exits 1.

The dated pilot (measurement mode)
----------------------------------
The owner's decision of 2026-12-03 (``docs/preregistration_design_notes.md`` 2026-12-03): before R,
the same construction on two replicates a point, at the pilot's own seed
(:data:`~gcpsig.controls.runners.period_reading.MEASUREMENT_SEED`), to measure Atlas's time and
memory a task and to check that a replicate runs end to end and that the verdict's audit reads its
record. Its steps keep to a directory of their own, whose plan the lock-in steps refuse, as the
pilot's steps refuse a lock-in plan (``scripts/hpc/calibration/study1_period_reading_pilot.pbs``):

- ``measure-plan --calendar FILE --out DIR``: c = 0.5, N = 30 and the recorded ρ* = 4.11e-4 (the
  dry run's) on the pinned calendar, at the pilot's seed; written once to ``DIR/plan.json`` under
  the pilot's id. The pilot is a dated measurement on the calendar (``docs/phase6_diagnostics.md``
  2026-12-05), which amendment 2026-12-08 (twenty-ninth entry) lists unmeasured and does not
  repeat, so its steps read the calendar it was made on.
- ``measure-packs --out DIR --packs N``: the pilot's tasks not yet recorded (eight in all), dealt
  into N lines.
- ``measure-run --task K --out DIR``: pilot task K (``MEASUREMENT_TASKS[K]``), its record written
  once to ``DIR/records/<point>_<replicate>.json`` with its seed, commit and cost: wall time and
  peak memory (:func:`~gcpsig.controls.runners._verdict.run_provenance`).
- ``measure-summary --out DIR``: every task's record read by the verdict's audit and summarised,
  written once to ``DIR/pilot_summary.json`` under the pilot's id, never the reading's control id.
  Two replicates a point learn no power, and the summary is no verdict.

Usage::

    python scripts/study1_period_reading.py plan --event-set-verdict E --registry R --out DIR
    python scripts/study1_period_reading.py packs --out DIR --packs 4
    python scripts/study1_period_reading.py run --task 0 --out DIR
    python scripts/study1_period_reading.py compose --out DIR
    python scripts/study1_period_reading.py measure-plan --calendar C --out PILOT
    python scripts/study1_period_reading.py measure-run --task 0 --out PILOT
    python scripts/study1_period_reading.py measure-summary --out PILOT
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

from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
    run_provenance,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID as EVENT_SET_CONTROL_ID
from gcpsig.controls.runners.event_set_calibration import DEFAULT_N_CAL
from gcpsig.controls.runners.phase4_enrichment_control import (
    load_calendar,
    load_main_set_calendar,
)

PLAN_FILE = "plan.json"
RECORDS = "records"
#: A dry run's c, N and ρ*: §9.1's provisional selection and §9.2's provisional final ρ*
#: (``docs/pre_registration.md`` §9.1–§9.2, the 2026-08-24 re-run).
PROVISIONAL = {"c_phi": 0.5, "rho_star": 4.11e-4}

_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _plan_doc(out: Path) -> tuple[dict[str, Any], str]:
    """Return the plan file's document and its digest, which every record names."""
    raw = (out / PLAN_FILE).read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("control_id") != reading.CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a plan of {reading.CONTROL_ID}")
    return doc, hashlib.sha256(raw).hexdigest()


def _plan(doc: dict[str, Any]) -> reading.ReadingPlan:
    return reading.plan_of(doc["echo"])


def layouts_of(path: Path) -> tuple[tuple[reading.EventLayout, ...], dict[str, str]]:
    """Return the pinned calendar's events as both rules read them, and those the period rule leaves.

    The calendar loader refuses any file but the pinned one; the events the period rule reads, and
    their positions, are :func:`~gcpsig.controls.runners.period_floors.read_once_positions`', its
    registered time the calendar's events and those its calendar step rejected, each tile read
    once (amendment 2026-12-09, seventh entry).
    """
    calendar = load_main_set_calendar(path)
    _events, rejected = load_calendar(path)
    return reading.event_layouts(calendar, rejected=rejected)


def registry_layouts_of(
    path: Path,
) -> tuple[tuple[reading.EventLayout, ...], dict[str, str], str]:
    """Return the main-set events both rules read, those the period rule leaves, and the sha.

    The pinned registry snapshot (:func:`~gcpsig.controls.runners.period_floors.
    load_pinned_registry`) read through the archive's code, every day held (:func:`~gcpsig.controls.
    runners.period_reading.registry_event_layouts`; amendment 2026-12-08, twenty-ninth entry): the
    467 main-set windows Test A reads, 414 of them the period rule's.
    """
    registry, sha = pf.load_pinned_registry(path)
    layouts, left = reading.registry_event_layouts(registry)
    return layouts, left, sha


def _layouts(doc: dict[str, Any]) -> tuple[reading.EventLayout, ...]:
    """Return the events from the file the plan names, refusing one that moved.

    A lock-in plan (:data:`~gcpsig.controls.runners.period_reading.CONTROL_ID`) names the pinned
    registry snapshot (:func:`registry_layouts_of`), the pilot's the calendar it was measured on
    (:func:`layouts_of`).
    """
    echo = doc["echo"]
    if doc["control_id"] == reading.CONTROL_ID:
        path = Path(doc["registry"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != echo["registry_sha256"]:
            raise ValueError(f"{path} is not the registry the plan was written on")
        layouts, left, _sha = registry_layouts_of(path)
    else:
        path = Path(doc["calendar"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != echo["calendar_sha256"]:
            raise ValueError(f"{path} is not the calendar the plan was written on")
        layouts, left = layouts_of(path)
    admitted = sum(layout.tiles is not None for layout in layouts)
    if (len(layouts), admitted, left) != (echo["m_events"], echo["period_events"], echo["left"]):
        raise ValueError(
            f"{path} gives {len(layouts)} events, {admitted} the period rule reads, {left} "
            f"left, not the plan's {echo['m_events']}, {echo['period_events']}, {echo['left']}"
        )
    return layouts


def _record_name(name: str, replicate: int) -> str:
    return f"{name}_{replicate:04d}.json"


def load_records(out: Path, commit: str, plan_sha: str) -> dict[str, list[dict[str, Any]]]:
    """Return every recorded replicate, by point, refusing one of another commit or plan.

    Raises
    ------
    ValueError
        If a record file is malformed, names another commit or plan, or its name is not its own
        point and replicate.
    """
    by_point: dict[str, list[dict[str, Any]]] = {p.name: [] for p in reading.POINTS}
    for path in sorted((out / RECORDS).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or set(doc) != {"git_commit", "plan_sha256", "record"}:
            raise ValueError(f"{path.name} is not a record file")
        if doc["git_commit"] != commit:
            raise ValueError(f"{path.name}: a record of {doc['git_commit']}, not {commit}")
        if doc["plan_sha256"] != plan_sha:
            raise ValueError(f"{path.name}: a record of another plan")
        record = doc["record"]
        if path.name != _record_name(record["point"], int(record["replicate"])):
            raise ValueError(f"{path.name} holds another task's record")
        by_point[record["point"]].append(record)
    return by_point


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's c, N, ρ* and events, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    registry = Path(args.registry).resolve()
    layouts, left, registry_sha = registry_layouts_of(registry)
    admitted = sum(layout.tiles is not None for layout in layouts)
    if args.provisional:
        c_phi, n_eggs, rho_star = PROVISIONAL["c_phi"], DEFAULT_N_CAL, PROVISIONAL["rho_star"]
        basis = "provisional (a dry run)"
    else:
        envelope = read_verdict_envelope(Path(args.event_set_verdict))
        if envelope.get("control_id") != EVENT_SET_CONTROL_ID:
            raise ValueError(f"{args.event_set_verdict} is not the event-set verdict")
        result = envelope["result"]
        if result.get("selection") is None or result.get("rho_star_final") is None:
            raise ValueError(
                "the event-set verdict selected no c or found no rho*: nothing to read"
            )
        c_phi = float(result["selection"]["selected_c"])
        n_eggs = int(result["config_echo"]["n_eggs"])
        rho_star = float(result["rho_star_final"])
        if int(result["config_echo"]["m_events"]) != len(layouts):
            raise ValueError(
                f"the event-set verdict ran at M = {result['config_echo']['m_events']}, not the "
                f"{len(layouts)} events the run reads"
            )
        basis = f"the event-set verdict {Path(args.event_set_verdict).resolve()}"
    plan = reading.ReadingPlan(
        c_phi=c_phi,
        n_eggs=n_eggs,
        rho_star=rho_star,
        m_events=len(layouts),
        period_events=admitted,
        registry_sha256=registry_sha,
        left=left,
    )
    doc = {
        "control_id": reading.CONTROL_ID,
        "echo": reading.plan_echo(plan),
        "registry": str(registry),
        "basis": basis,
    }
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(
        f"planned at c = {c_phi}, N = {n_eggs}, rho* = {rho_star:.4g}, {len(layouts)} events, "
        f"{admitted} the period rule reads ({basis})"
    )
    return 0


def _due(out: Path, commit: str) -> tuple[list[int], dict[str, list[dict[str, Any]]]]:
    doc, plan_sha = _plan_doc(out)
    records = load_records(out, commit, plan_sha)
    return reading.due_tasks(records, _plan(doc).n_replicates), records


def cmd_due(args: argparse.Namespace) -> int:
    """Print the tasks due now."""
    due, _ = _due(Path(args.out), _start())
    print(json.dumps({"due": len(due), "tasks": due}))
    return 0


def cmd_packs(args: argparse.Namespace) -> int:
    """Print the due tasks dealt into ``--packs`` lines, a pack file for ``pack_parallel.pbs``."""
    out = Path(args.out)
    due, _ = _due(out, _start())
    if args.pilot:
        pilot = set(reading.pilot_tasks(_plan(_plan_doc(out)[0]).n_replicates))
        due = [k for k in due if k in pilot]
    if not due:
        raise ValueError("no task is due")
    if args.packs < 1:
        raise ValueError(f"--packs is at least 1; got {args.packs}")
    lines = [due[i :: args.packs] for i in range(min(args.packs, len(due)))]
    print("\n".join(" ".join(str(k) for k in line) for line in lines))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Draw one due task's replicate and write its record once."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    plan = _plan(doc)
    name, replicate = reading.task_of(args.task, plan.n_replicates)
    path = out / RECORDS / _record_name(name, replicate)
    if path.exists():
        print(f"task {args.task} ({name} {replicate}): recorded already")
        return 0
    due = reading.due_tasks(load_records(out, commit, plan_sha), plan.n_replicates)
    if args.task not in due:
        raise ValueError(f"task {args.task} ({name} {replicate}) is not due")
    layouts = _layouts(doc)
    print(f"task {args.task}: {name} replicate {replicate}, {len(layouts)} events", flush=True)
    record = reading.run_replicate(layouts, name, replicate, plan)
    unmoved(commit, Path(__file__))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        json.dump({"git_commit": commit, "plan_sha256": plan_sha, "record": record}, handle)
    print(
        f"task {args.task}: decision p {record['p_decision']:.4g} carried by {record['carrier']} "
        f"(central {record['p_central']:.4g}, pair {record['p_pair']:.4g})"
    )
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every record into the verdict, write it once, and read it back as the gate does."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    plan = _plan(doc)
    _layouts(doc)
    result = reading.compose_period_reading(load_records(out, commit, plan_sha), plan=plan)
    unmoved(commit, Path(__file__))
    path = out / reading.VERDICT_FILE
    write_verdict(result, path, control_id=reading.CONTROL_ID, notes=args.notes, git_commit=commit)
    envelope = read_verdict_envelope(path)
    failures = reading.period_reading_verdict_failures(
        envelope,
        c_phi=plan.c_phi,
        n_eggs=plan.n_eggs,
        rho_star=plan.rho_star,
        m_events=plan.m_events,
        period_events=plan.period_events,
        registry_sha256=plan.registry_sha256,
        calendar_sha256=plan.calendar_sha256,
        left=plan.left,
    )
    if failures:
        raise SystemExit(f"the verdict was written and does not read: {failures}")
    for name, read in result.points.items():
        print(
            f"{name}: decision {read.decision_rejections}/{read.replicates} "
            f"(central {read.central_rejections}, pair {read.pair_rejections}; "
            f"carried {read.carried_by})"
        )
    print(f"wrote {path}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each point's recorded replicates and the tasks due."""
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    records = load_records(out, _start(), plan_sha)
    status: dict[str, Any] = {name: len(rows) for name, rows in records.items()}
    status["due"] = len(reading.due_tasks(records, _plan(doc).n_replicates))
    status["verdict"] = int((out / reading.VERDICT_FILE).is_file())
    print(json.dumps(status, indent=1))
    return 0


# ---------------------------------------------------------------------------
# The dated pilot (measurement mode; the owner's decision of 2026-12-03)
# ---------------------------------------------------------------------------


def _measure_plan_doc(out: Path) -> tuple[dict[str, Any], str]:
    """Return the pilot's plan document and its digest, refusing a lock-in plan or another seed's."""
    raw = (out / PLAN_FILE).read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("control_id") != reading.MEASUREMENT_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a plan of the pilot ({reading.MEASUREMENT_ID})")
    if doc["echo"].get("seed") != reading.MEASUREMENT_SEED:
        raise ValueError(f"{out / PLAN_FILE} is not at the pilot's seed {reading.MEASUREMENT_SEED}")
    return doc, hashlib.sha256(raw).hexdigest()


def load_measurement_rows(out: Path, commit: str, plan_sha: str) -> list[dict[str, Any]]:
    """Return every recorded pilot task, refusing one of another commit or plan.

    Raises
    ------
    ValueError
        If a record file is not a pilot row (:data:`~gcpsig.controls.runners.period_reading.
        MEASUREMENT_ROW_KEYS`), names another commit or plan, or its name is not its task's point
        and replicate.
    """
    rows: list[dict[str, Any]] = []
    for path in sorted((out / RECORDS).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or set(doc) != reading.MEASUREMENT_ROW_KEYS:
            raise ValueError(f"{path.name} is not a pilot task's record file")
        if doc["git_commit"] != commit:
            raise ValueError(f"{path.name}: a record of {doc['git_commit']}, not {commit}")
        if doc["plan_sha256"] != plan_sha:
            raise ValueError(f"{path.name}: a record of another plan")
        if path.name != _record_name(*reading.measurement_task(doc["task"])):
            raise ValueError(f"{path.name} holds another task's record")
        rows.append(doc)
    return rows


def cmd_measure_plan(args: argparse.Namespace) -> int:
    """Fix the pilot's c, N, ρ*, events and calendar, at its own seed, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    calendar = Path(args.calendar).resolve()
    layouts, left = layouts_of(calendar)
    plan = reading.ReadingPlan(
        c_phi=PROVISIONAL["c_phi"],
        n_eggs=DEFAULT_N_CAL,
        rho_star=PROVISIONAL["rho_star"],
        m_events=len(layouts),
        period_events=sum(layout.tiles is not None for layout in layouts),
        calendar_sha256=hashlib.sha256(calendar.read_bytes()).hexdigest(),
        left=left,
        seed=reading.MEASUREMENT_SEED,
    )
    doc = {
        "control_id": reading.MEASUREMENT_ID,
        "echo": reading.plan_echo(plan),
        "calendar": str(calendar),
        "basis": (
            "§9.1's provisional c = 0.5, N = 30 and the recorded rho* = 4.11e-4, at the pilot's own "
            "seed: a dated measurement before R, gating nothing"
        ),
    }
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(
        f"pilot planned at seed {plan.seed}: c = {plan.c_phi}, N = {plan.n_eggs}, "
        f"rho* = {plan.rho_star:.4g}, {plan.m_events} events, {plan.period_events} the period rule "
        f"reads, {len(reading.MEASUREMENT_TASKS)} tasks"
    )
    return 0


def cmd_measure_packs(args: argparse.Namespace) -> int:
    """Print the pilot's tasks not yet recorded, dealt into ``--packs`` lines."""
    out = Path(args.out)
    _doc, plan_sha = _measure_plan_doc(out)
    done = {row["task"] for row in load_measurement_rows(out, _start(), plan_sha)}
    due = [k for k in range(len(reading.MEASUREMENT_TASKS)) if k not in done]
    if not due:
        raise ValueError("every pilot task is recorded")
    if args.packs < 1:
        raise ValueError(f"--packs is at least 1; got {args.packs}")
    lines = [due[i :: args.packs] for i in range(min(args.packs, len(due)))]
    print("\n".join(" ".join(str(k) for k in line) for line in lines))
    return 0


def cmd_measure_run(args: argparse.Namespace) -> int:
    """Draw one pilot task's replicate and write its record, its seed and its cost, once."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _measure_plan_doc(out)
    plan = _plan(doc)
    name, replicate = reading.measurement_task(args.task)
    path = out / RECORDS / _record_name(name, replicate)
    if path.exists():
        print(f"pilot task {args.task} ({name} {replicate}): recorded already")
        return 0
    load_measurement_rows(out, commit, plan_sha)
    layouts = _layouts(doc)
    print(
        f"pilot task {args.task}: {name} replicate {replicate}, {len(layouts)} events", flush=True
    )
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    record = reading.run_replicate(layouts, name, replicate, plan)
    wall = time.perf_counter() - clock
    unmoved(commit, Path(__file__))
    row = {
        "git_commit": commit,
        "plan_sha256": plan_sha,
        "seed": plan.seed,
        "task": args.task,
        "provenance": run_provenance(started=started, wall_s=wall, workers=1, git_head=commit),
        "record": record,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(row, handle)
    print(
        f"pilot task {args.task}: {wall:.0f} s, peak {row['provenance']['peak_rss_self_gb']:.2f} "
        f"GB; decision p {record['p_decision']:.4g} carried by {record['carrier']}"
    )
    return 0


def cmd_measure_summary(args: argparse.Namespace) -> int:
    """Summarise every pilot task, read by the verdict's audit, and write the summary once.

    It is written under the pilot's id, never the reading's control id: the lock-in gate refuses it.
    """
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _measure_plan_doc(out)
    plan = _plan(doc)
    _layouts(doc)
    summary = reading.summarise_pilot(load_measurement_rows(out, commit, plan_sha), plan=plan)
    unmoved(commit, Path(__file__))
    path = out / reading.MEASUREMENT_FILE
    write_verdict(
        summary, path, control_id=reading.MEASUREMENT_ID, notes=args.notes, git_commit=commit
    )
    for task in summary.tasks:
        cost = task["provenance"]
        print(
            f"task {task['task']} ({task['point']} {task['replicate']}): {cost['wall_s']:.0f} s, "
            f"peak {cost['peak_rss_self_gb']:.2f} GB on {cost['host']}"
        )
    print(f"the verdict's audit: {len(summary.record_failures)} failures")
    print(f"wrote {path}: a dated measurement, not a verdict")
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    mp = sub.add_parser("measure-plan")
    mp.add_argument("--calendar", required=True)
    mp.add_argument("--out", required=True)
    mp.set_defaults(fn=cmd_measure_plan)
    mk = sub.add_parser("measure-packs")
    mk.add_argument("--out", required=True)
    mk.add_argument("--packs", type=int, required=True)
    mk.set_defaults(fn=cmd_measure_packs)
    mr = sub.add_parser("measure-run")
    mr.add_argument("--task", type=int, required=True)
    mr.add_argument("--out", required=True)
    mr.set_defaults(fn=cmd_measure_run)
    ms = sub.add_parser("measure-summary")
    ms.add_argument("--out", required=True)
    ms.add_argument("--notes", default="")
    ms.set_defaults(fn=cmd_measure_summary)
    p = sub.add_parser("plan")
    p.add_argument("--event-set-verdict")
    p.add_argument("--provisional", action="store_true")
    p.add_argument("--registry", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_plan)
    d = sub.add_parser("due")
    d.add_argument("--out", required=True)
    d.set_defaults(fn=cmd_due)
    k = sub.add_parser("packs")
    k.add_argument("--out", required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--pilot", action="store_true")
    k.set_defaults(fn=cmd_packs)
    r = sub.add_parser("run")
    r.add_argument("--task", type=int, required=True)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("compose")
    c.add_argument("--out", required=True)
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    s = sub.add_parser("status")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; a refusal exits 1 with its reason."""
    args = _parser().parse_args(argv)
    if args.cmd == "plan" and args.provisional == bool(args.event_set_verdict):
        print("refused: plan from the event-set verdict, or --provisional alone", file=sys.stderr)
        return 1
    try:
        return int(args.fn(args))
    except _REFUSED as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
