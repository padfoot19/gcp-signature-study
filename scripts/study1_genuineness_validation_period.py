r"""Run §6.8.6's period arm at lock: one replicate a task, the two-stage count, and its verdict.

Why this exists
---------------
§10's §6.8.6 row reads two arms since amendment 2026-11-30 (third entry): a failure of either half
of either arm, or either verdict missing, demotes Outcomes 1, 4, 6, 7 and 12. This is the period
arm's command line; the construction, the task table, the count, the composition and the gate's
audit are :mod:`gcpsig.controls.runners.genuineness_validation_period`. It runs after the
registration commit R, from a clone pinned at R, after §9.2's period floors' verdict and before K.
It reads no archive file.

A replicate costs about 13 to 20 core-hours, so a task is one replicate on one core
(``scripts/hpc/lockin/study1_genuineness_validation_period.pbs``, packed into Atlas's parallel
queue by ``scripts/hpc/pack_parallel.pbs``). Task k draws replicate ``k mod 1,900`` of half
``("uniform", "carrier")[k // 1,900]``; the first stage is tasks 0–199 and 1,900–2,099.

Steps
-----
- ``plan --period-floors-verdict FILE --event-set-verdict FILE --registry FILE --out DIR``: the
  floors, c, N, events and registry snapshot the run reads, from the period floors' verdict,
  checked against the event-set verdict's c and N and against the pinned registry snapshot;
  written once to ``DIR/plan.json``. The events are the main-set events the archive's period rule
  reads, at the positions it keeps, through the archive's code with every day held
  (:func:`gcpsig.controls.runners.period_floors.registry_read_once_tiles`, as the floors' driver
  reads them; amendment 2026-12-08, twenty-ninth entry, and 2026-12-09, seventh entry): on the
  pinned snapshot 414 of the 467, #223 and the 52 the read-once pass empties left to the central
  rule. ``--provisional`` in place of the two verdicts plans a dry run at §9.2's provisional
  floors, c = 0.5 and N = 30, whose verdict the gate refuses. The plan read the main-set calendar
  (``--calendar``) until that entry was built; the dated pilot still does.
- ``due --out DIR``: the tasks now due by the count, from the records so far.
- ``packs --out DIR --packs N``: the due tasks dealt into N lines, a pack file for
  ``pack_parallel.pbs``; ``--pilot`` deals only the pilot's, the first two replicates of each half.
- ``run --task K --out DIR``: one due task's replicate, written once to
  ``DIR/records/<half>_<replicate>.json`` as ``{"git_commit", "plan_sha256", "record"}``. A task
  already recorded is skipped; one not due is refused.
- ``compose --out DIR``: every record at this commit and plan composed by the count; the verdict
  written once to ``DIR/genuineness_validation_period.json`` and read back as the gate reads it.
- ``status --out DIR``: each half's recorded replicates, its first stage, and what is due.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before it writes (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.
runners._verdict.unmoved`). A refusal exits 1.

The dated pilot (measurement mode)
----------------------------------
The owner's decision of 2026-12-03 (``docs/preregistration_design_notes.md`` 2026-12-03): before R,
the same construction on two replicates a half, at the pilot's own seed
(:data:`~gcpsig.controls.runners.genuineness_validation_period.MEASUREMENT_SEED`), to measure
Atlas's time and memory a task and to check that a replicate runs end to end and that the gate's
audit reads its record. Its steps keep to a directory of their own, whose plan the lock-in steps
refuse, as the pilot's steps refuse a lock-in plan
(``scripts/hpc/calibration/study1_genuineness_validation_period_pilot.pbs``):

- ``measure-plan --calendar FILE --out DIR``: §9.2's provisional floors, c = 0.5 and N = 30 on the
  pinned calendar's admitted events, at the pilot's seed; written once to ``DIR/plan.json`` under
  the pilot's id. The pilot is a dated measurement on the calendar (``docs/phase6_diagnostics.md``
  2026-12-05), which amendment 2026-12-08 (twenty-ninth entry) lists unmeasured and does not
  repeat, so its steps read the calendar it was made on.
- ``measure-packs --out DIR --packs N``: the pilot's tasks not yet recorded (four in all), dealt
  into N lines.
- ``measure-run --task K --out DIR``: pilot task K (``MEASUREMENT_TASKS[K]``), its record written
  once to ``DIR/records/<half>_<replicate>.json`` with its seed, commit and cost: wall time and
  peak memory (:func:`~gcpsig.controls.runners._verdict.run_provenance`).
- ``measure-summary --out DIR``: every task's record read by the gate's audit and summarised,
  written once to ``DIR/pilot_summary.json`` under the pilot's id, never the arm's control id. Two
  replicates a half learn no pass rate, and the summary is no verdict.

Usage::

    python scripts/study1_genuineness_validation_period.py plan --period-floors-verdict F \\
        --event-set-verdict E --registry R --out DIR
    python scripts/study1_genuineness_validation_period.py packs --out DIR --packs 4
    python scripts/study1_genuineness_validation_period.py run --task 0 --out DIR
    python scripts/study1_genuineness_validation_period.py compose --out DIR
    python scripts/study1_genuineness_validation_period.py measure-plan --calendar C --out PILOT
    python scripts/study1_genuineness_validation_period.py measure-run --task 0 --out PILOT
    python scripts/study1_genuineness_validation_period.py measure-summary --out PILOT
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

from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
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
#: A dry run's floors, c and N: §9.2's provisional period floors (``docs/phase3_diagnostics.md``
#: 2026-11-23, third entry), read at c = 0.5 and thirty eggs.
PROVISIONAL = {"floor_keep": 4.528e-6, "floor_flip": 7.403e-6, "c_phi": 0.5}
#: The pilot's replicates of each half: the first stage's first two.
PILOT_REPLICATES = (0, 1)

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
    if not isinstance(doc, dict) or doc.get("control_id") != gv.CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a plan of {gv.CONTROL_ID}")
    return doc, hashlib.sha256(raw).hexdigest()


def _plan(doc: dict[str, Any]) -> gv.PeriodValidationPlan:
    return gv.plan_of(doc["echo"])


def admitted(path: Path) -> tuple[tuple[pf.EventTiles, ...], tuple[int, ...], dict[str, str]]:
    """Return the pinned calendar's events the period rule reads, and those it leaves.

    The events come tiled at the positions the rule keeps, with their years; the rule is
    :func:`~gcpsig.controls.runners.period_floors.read_once_tiles` (amendment 2026-12-09, seventh
    entry). On the registered calendar #223 leaves for its weeks, and 50 events the read-once pass
    empties. The geometry before amendment 2026-12-08 (twenty-ninth entry): the dated pilot's and
    the [G-2] check's (``scripts/study1_polynomial_feature_check.py``); the run reads
    :func:`registry_admitted`.
    """
    calendar = load_main_set_calendar(path)
    _events_again, rejected = load_calendar(path)
    events, left = pf.read_once_tiles(calendar, rejected=rejected)
    return events, gv.event_years(calendar, events), {str(k): str(v) for k, v in left.items()}


def registry_admitted(
    path: Path,
) -> tuple[tuple[pf.EventTiles, ...], tuple[int, ...], dict[str, str], str]:
    """Return the events the archive's period rule reads, those it leaves, and the registry's sha.

    The pinned registry snapshot (:func:`~gcpsig.controls.runners.period_floors.
    load_pinned_registry`) through the archive's code, every day held, as the period floors' driver
    reads it (:func:`~gcpsig.controls.runners.period_floors.registry_read_once_tiles`; amendment
    2026-12-08, twenty-ninth entry), each event tiled at the positions the rule keeps, with its year
    as production's gate reads it (:func:`~gcpsig.controls.runners.genuineness_validation_period.
    registry_event_years`). On the pinned snapshot #223 leaves for its weeks, and 52 events the
    read-once pass empties.
    """
    registry, sha = pf.load_pinned_registry(path)
    events, left = pf.registry_read_once_tiles(registry)
    years = gv.registry_event_years(registry, events)
    return events, years, {str(k): str(v) for k, v in left.items()}, sha


def _events(doc: dict[str, Any]) -> tuple[tuple[pf.EventTiles, ...], tuple[int, ...]]:
    """Return the events and their years from the file the plan names.

    A lock-in plan (:data:`~gcpsig.controls.runners.genuineness_validation_period.CONTROL_ID`)
    names the pinned registry snapshot (:func:`registry_admitted`), the pilot's the calendar it was
    measured on (:func:`admitted`). A file that no longer gives the plan's events, or leaves
    others, is refused.
    """
    echo = doc["echo"]
    if doc["control_id"] == gv.CONTROL_ID:
        path = Path(doc["registry"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != echo["registry_sha256"]:
            raise ValueError(f"{path} is not the registry the plan was written on")
        events, years, left, _sha = registry_admitted(path)
    else:
        path = Path(doc["calendar"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != echo["calendar_sha256"]:
            raise ValueError(f"{path} is not the calendar the plan was written on")
        events, years, left = admitted(path)
    if len(events) != echo["m_events"] or left != echo["left"]:
        raise ValueError(
            f"{path} gives {len(events)} events, {left} left, not the plan's "
            f"{echo['m_events']}, {echo['left']}"
        )
    return events, years


def load_records(out: Path, commit: str, plan_sha: str) -> dict[str, list[dict[str, Any]]]:
    """Return every recorded replicate, by half, refusing one of another commit or plan.

    Raises
    ------
    ValueError
        If a record file is malformed, names another commit or plan, or its name is not its own
        half and replicate.
    """
    by_half: dict[str, list[dict[str, Any]]] = {half: [] for half in gv.HALVES}
    for path in sorted((out / RECORDS).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or set(doc) != {"git_commit", "plan_sha256", "record"}:
            raise ValueError(f"{path.name} is not a record file")
        if doc["git_commit"] != commit:
            raise ValueError(f"{path.name}: a record of {doc['git_commit']}, not {commit}")
        if doc["plan_sha256"] != plan_sha:
            raise ValueError(f"{path.name}: a record of another plan")
        record = doc["record"]
        if path.name != _record_name(record["half"], int(record["replicate"])):
            raise ValueError(f"{path.name} holds another task's record")
        by_half[record["half"]].append(record)
    return by_half


def _record_name(half: str, replicate: int) -> str:
    return f"{half}_{replicate:04d}.json"


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's floors, c, N and events, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    registry = Path(args.registry).resolve()
    events, _years, left, sha = registry_admitted(registry)
    if args.provisional:
        plan = gv.PeriodValidationPlan(
            floor_keep=PROVISIONAL["floor_keep"],
            floor_flip=PROVISIONAL["floor_flip"],
            c_phi=PROVISIONAL["c_phi"],
            n_eggs=DEFAULT_N_CAL,
            m_events=len(events),
            registry_sha256=sha,
            left=left,
        )
        basis = "provisional (a dry run, which the gate refuses)"
    else:
        floors_doc = read_verdict_envelope(Path(args.period_floors_verdict))
        if floors_doc.get("control_id") != pf.CONTROL_ID:
            raise ValueError(f"{args.period_floors_verdict} is not the period floors' verdict")
        result = floors_doc["result"]
        echo, floors = result["config_echo"], result.get("floors")
        if not isinstance(floors, dict) or result.get("passed") is not True:
            raise ValueError("the period floors' verdict did not pass: it registers no floor")
        event_set = read_verdict_envelope(Path(args.event_set_verdict))
        if event_set.get("control_id") != EVENT_SET_CONTROL_ID:
            raise ValueError(f"{args.event_set_verdict} is not the event-set verdict")
        selected = (
            float(event_set["result"]["selection"]["selected_c"]),
            int(event_set["result"]["config_echo"]["n_eggs"]),
        )
        if (float(echo["c_phi"]), int(echo["n_eggs"])) != selected:
            raise ValueError(
                f"the period floors ran at c, N = {echo['c_phi']}, {echo['n_eggs']}, not the "
                f"event-set verdict's {selected}"
            )
        if (
            echo.get("registry_sha256") != sha
            or int(echo["m_events"]) != len(events)
            or echo.get("left") != left
        ):
            raise ValueError(
                f"the registry ({sha[:12]}…, {len(events)} events, {left} left) is not the period "
                f"floors' ({str(echo.get('registry_sha256'))[:12]}…, {echo['m_events']} events, "
                f"{echo.get('left')} left)"
            )
        plan = gv.PeriodValidationPlan(
            floor_keep=float(floors["period_keep"]),
            floor_flip=float(floors["period_flip"]),
            c_phi=float(echo["c_phi"]),
            n_eggs=int(echo["n_eggs"]),
            m_events=len(events),
            registry_sha256=sha,
            left=left,
        )
        basis = (
            f"the period floors' verdict {Path(args.period_floors_verdict).resolve()} and the "
            f"event-set verdict {Path(args.event_set_verdict).resolve()}"
        )
    doc = {
        "control_id": gv.CONTROL_ID,
        "echo": gv.plan_echo(plan),
        "registry": str(registry),
        "basis": basis,
    }
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(
        f"planned at floors {plan.floor_keep:.4g} (keep), {plan.floor_flip:.4g} (flip), "
        f"c = {plan.c_phi}, N = {plan.n_eggs}, {len(events)} events ({basis})"
    )
    return 0


def _due(out: Path, commit: str) -> tuple[list[int], dict[str, list[dict[str, Any]]]]:
    doc, plan_sha = _plan_doc(out)
    records = load_records(out, commit, plan_sha)
    return gv.due_tasks(records, _plan(doc).count), records


def cmd_due(args: argparse.Namespace) -> int:
    """Print the tasks due now."""
    due, _ = _due(Path(args.out), _start())
    print(json.dumps({"due": len(due), "tasks": due}))
    return 0


def cmd_packs(args: argparse.Namespace) -> int:
    """Print the due tasks dealt into ``--packs`` lines, a pack file for ``pack_parallel.pbs``."""
    due, _ = _due(Path(args.out), _start())
    if args.pilot:
        pilot = {gv.task_index(h, r) for h in gv.HALVES for r in PILOT_REPLICATES}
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
    half, replicate = gv.task_of(args.task, plan.count)
    path = out / RECORDS / _record_name(half, replicate)
    if path.exists():
        print(f"task {args.task} ({half} {replicate}): recorded already")
        return 0
    due = gv.due_tasks(load_records(out, commit, plan_sha), plan.count)
    if args.task not in due:
        raise ValueError(f"task {args.task} ({half} {replicate}) is not due by the count")
    events, years = _events(doc)
    print(f"task {args.task}: {half} replicate {replicate}, {len(events)} events", flush=True)
    record = gv.run_replicate(events, years, half, replicate, plan)
    unmoved(commit, Path(__file__))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        json.dump({"git_commit": commit, "plan_sha256": plan_sha, "record": record}, handle)
    print(
        f"task {args.task}: carried by {record['carrying_half']}, {record['verdict']}, "
        f"held {record['held']}"
    )
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every record into the verdict, write it once, and read it back as the gate does."""
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    plan = _plan(doc)
    _, years = _events(doc)
    result = gv.compose_period_validation(
        load_records(out, commit, plan_sha), plan=plan, years=years
    )
    unmoved(commit, Path(__file__))
    path = out / gv.VERDICT_FILE
    write_verdict(result, path, control_id=gv.CONTROL_ID, notes=args.notes, git_commit=commit)
    failures = gv.period_validation_verdict_failures(
        read_verdict_envelope(path),
        c_phi=plan.c_phi,
        n_eggs=plan.n_eggs,
        floors={"period_keep": plan.floor_keep, "period_flip": plan.floor_flip},
        m_events=plan.m_events,
        registry_sha256=plan.registry_sha256,
        calendar_sha256=plan.calendar_sha256,
        left=plan.left,
    )
    if failures:
        raise SystemExit(f"the verdict was written and does not read: {failures}")
    for half, read in result.halves.items():
        print(f"{half}: held {read.held} of {read.replicates}, {read.reading}")
    print(f"wrote {path}: passed {result.passed}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each half's recorded replicates, its first stage, and the tasks due."""
    out = Path(args.out)
    doc, plan_sha = _plan_doc(out)
    count = _plan(doc).count
    records = load_records(out, _start(), plan_sha)
    status: dict[str, Any] = {}
    for half, rows in records.items():
        first = [bool(r["held"]) for r in rows if int(r["replicate"]) < count.first]
        status[half] = {"recorded": len(rows), "first_stage_held": sum(first), "of": len(first)}
    status["due"] = len(gv.due_tasks(records, count))
    status["verdict"] = int((out / gv.VERDICT_FILE).is_file())
    print(json.dumps(status, indent=1))
    return 0


# ---------------------------------------------------------------------------
# The dated pilot (measurement mode; the owner's decision of 2026-12-03)
# ---------------------------------------------------------------------------


def _measure_plan_doc(out: Path) -> tuple[dict[str, Any], str]:
    """Return the pilot's plan document and its digest, refusing a lock-in plan or another seed's."""
    raw = (out / PLAN_FILE).read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("control_id") != gv.MEASUREMENT_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a plan of the pilot ({gv.MEASUREMENT_ID})")
    if doc["echo"].get("seed") != gv.MEASUREMENT_SEED:
        raise ValueError(f"{out / PLAN_FILE} is not at the pilot's seed {gv.MEASUREMENT_SEED}")
    return doc, hashlib.sha256(raw).hexdigest()


def load_measurement_rows(out: Path, commit: str, plan_sha: str) -> list[dict[str, Any]]:
    """Return every recorded pilot task, refusing one of another commit or plan.

    Raises
    ------
    ValueError
        If a record file is not a pilot row (:data:`~gcpsig.controls.runners.
        genuineness_validation_period.MEASUREMENT_ROW_KEYS`), names another commit or plan, or its
        name is not its task's half and replicate.
    """
    rows: list[dict[str, Any]] = []
    for path in sorted((out / RECORDS).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or set(doc) != gv.MEASUREMENT_ROW_KEYS:
            raise ValueError(f"{path.name} is not a pilot task's record file")
        if doc["git_commit"] != commit:
            raise ValueError(f"{path.name}: a record of {doc['git_commit']}, not {commit}")
        if doc["plan_sha256"] != plan_sha:
            raise ValueError(f"{path.name}: a record of another plan")
        if path.name != _record_name(*gv.measurement_task(doc["task"])):
            raise ValueError(f"{path.name} holds another task's record")
        rows.append(doc)
    return rows


def cmd_measure_plan(args: argparse.Namespace) -> int:
    """Fix the pilot's floors, c, N, events and calendar, at its own seed, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    calendar = Path(args.calendar).resolve()
    events, _years, left = admitted(calendar)
    plan = gv.PeriodValidationPlan(
        floor_keep=PROVISIONAL["floor_keep"],
        floor_flip=PROVISIONAL["floor_flip"],
        c_phi=PROVISIONAL["c_phi"],
        n_eggs=DEFAULT_N_CAL,
        m_events=len(events),
        calendar_sha256=hashlib.sha256(calendar.read_bytes()).hexdigest(),
        left=left,
        seed=gv.MEASUREMENT_SEED,
    )
    doc = {
        "control_id": gv.MEASUREMENT_ID,
        "echo": gv.plan_echo(plan),
        "calendar": str(calendar),
        "basis": (
            "§9.2's provisional period floors, c = 0.5 and N = 30, at the pilot's own seed: a "
            "dated measurement before R, gating nothing"
        ),
    }
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
    print(
        f"pilot planned at seed {plan.seed}: floors {plan.floor_keep:.4g} (keep), "
        f"{plan.floor_flip:.4g} (flip), c = {plan.c_phi}, N = {plan.n_eggs}, {len(events)} events, "
        f"{len(gv.MEASUREMENT_TASKS)} tasks"
    )
    return 0


def cmd_measure_packs(args: argparse.Namespace) -> int:
    """Print the pilot's tasks not yet recorded, dealt into ``--packs`` lines."""
    out = Path(args.out)
    _doc, plan_sha = _measure_plan_doc(out)
    done = {row["task"] for row in load_measurement_rows(out, _start(), plan_sha)}
    due = [k for k in range(len(gv.MEASUREMENT_TASKS)) if k not in done]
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
    half, replicate = gv.measurement_task(args.task)
    path = out / RECORDS / _record_name(half, replicate)
    if path.exists():
        print(f"pilot task {args.task} ({half} {replicate}): recorded already")
        return 0
    load_measurement_rows(out, commit, plan_sha)
    events, years = _events(doc)
    print(f"pilot task {args.task}: {half} replicate {replicate}, {len(events)} events", flush=True)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    record = gv.run_replicate(events, years, half, replicate, plan)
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
        f"GB; carried by {record['carrying_half']}, {record['verdict']}, held {record['held']}"
    )
    return 0


def cmd_measure_summary(args: argparse.Namespace) -> int:
    """Summarise every pilot task, read by the gate's audit, and write the summary once.

    It is written under the pilot's id, never the arm's control id: the lock-in gate refuses it.
    """
    commit = _start()
    out = Path(args.out)
    doc, plan_sha = _measure_plan_doc(out)
    plan = _plan(doc)
    _, years = _events(doc)
    summary = gv.summarise_pilot(
        load_measurement_rows(out, commit, plan_sha), plan=plan, years=years
    )
    unmoved(commit, Path(__file__))
    path = out / gv.MEASUREMENT_FILE
    write_verdict(summary, path, control_id=gv.MEASUREMENT_ID, notes=args.notes, git_commit=commit)
    for task in summary.tasks:
        cost = task["provenance"]
        print(
            f"task {task['task']} ({task['half']} {task['replicate']}): {cost['wall_s']:.0f} s, "
            f"peak {cost['peak_rss_self_gb']:.2f} GB on {cost['host']}; {task['verdict']}"
        )
    print(f"the gate's audit: {len(summary.record_failures)} failures; held {summary.held}")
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
    p.add_argument("--period-floors-verdict")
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
    if args.cmd == "plan" and args.provisional == bool(
        args.period_floors_verdict or args.event_set_verdict
    ):
        print("refused: plan from both verdicts, or --provisional alone", file=sys.stderr)
        return 1
    if (
        args.cmd == "plan"
        and not args.provisional
        and not (args.period_floors_verdict and args.event_set_verdict)
    ):
        print("refused: plan needs both verdicts", file=sys.stderr)
        return 1
    try:
        return int(args.fn(args))
    except _REFUSED as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
