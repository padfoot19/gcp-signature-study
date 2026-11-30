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

A replicate costs about 0.7 to 0.8 core-hours (six schedules of 23,235 tiles' §5.1 features, and
the engine's Test A at M = 465), so a task is one replicate on one core
(``scripts/hpc/lockin/study1_period_reading.pbs``, packed into Atlas's parallel queue by
``scripts/hpc/pack_parallel.pbs``). Task k draws replicate ``k mod 800`` of point
``("window_xi0", "window_rho_star", "window_rho_w", "field_xi0")[k // 800]``.

Steps
-----
- ``plan --event-set-verdict FILE --calendar FILE --out DIR``: the run's c (the event-set verdict's
  §9.1 selection), N (its ``config_echo.n_eggs``), ρ* (its ``rho_star_final``) and M (its
  ``config_echo.m_events``, which must be the calendar's accepted events), and the pinned main-set
  calendar, written once to ``DIR/plan.json``. The period rule reads the calendar's events it
  admits (:func:`gcpsig.controls.runners.period_floors.admitted_calendar`, as the period floors'
  driver reads them); the plan records the events it leaves to the central rule, on the registered
  calendar #223. ``--provisional`` in place of the verdict plans a dry run at c = 0.5, N = 30 and
  the recorded ρ* = 4.11e-4, which the gate reads as not this run's unless the event-set verdict
  selects them.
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

Usage::

    python scripts/study1_period_reading.py plan --event-set-verdict E --calendar C --out DIR
    python scripts/study1_period_reading.py packs --out DIR --packs 4
    python scripts/study1_period_reading.py run --task 0 --out DIR
    python scripts/study1_period_reading.py compose --out DIR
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
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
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

    The calendar loader refuses any file but the pinned one; the events the period rule admits are
    :func:`~gcpsig.controls.runners.period_floors.admitted_calendar`'s, its registered time the
    calendar's events and those its calendar step rejected.
    """
    calendar = load_main_set_calendar(path)
    _events, rejected = load_calendar(path)
    return reading.event_layouts(calendar, rejected=rejected)


def _layouts(doc: dict[str, Any]) -> tuple[reading.EventLayout, ...]:
    """Return the events from the pinned calendar the plan names, refusing one that moved."""
    path = Path(doc["calendar"])
    echo = doc["echo"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != echo["calendar_sha256"]:
        raise ValueError(f"{path} is not the calendar the plan was written on")
    layouts, left = layouts_of(path)
    admitted = sum(layout.tiles is not None for layout in layouts)
    if (len(layouts), admitted, left) != (echo["m_events"], echo["period_events"], echo["left"]):
        raise ValueError(
            f"the calendar gives {len(layouts)} events, {admitted} the period rule reads, {left} "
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
    """Fix the run's c, N, ρ*, events and calendar, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    calendar = Path(args.calendar).resolve()
    layouts, left = layouts_of(calendar)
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
                f"calendar's {len(layouts)} events"
            )
        basis = f"the event-set verdict {Path(args.event_set_verdict).resolve()}"
    plan = reading.ReadingPlan(
        c_phi=c_phi,
        n_eggs=n_eggs,
        rho_star=rho_star,
        m_events=len(layouts),
        period_events=admitted,
        calendar_sha256=hashlib.sha256(calendar.read_bytes()).hexdigest(),
        left=left,
    )
    doc = {
        "control_id": reading.CONTROL_ID,
        "echo": reading.plan_echo(plan),
        "calendar": str(calendar),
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


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--event-set-verdict")
    p.add_argument("--provisional", action="store_true")
    p.add_argument("--calendar", required=True)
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
