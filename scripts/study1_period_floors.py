r"""Find §9.2's period floors at lock: the search, the crossing, the final runs, and their verdict.

Why this exists
---------------
K's writer reads §9.2's four period floors (``floors.period_keep``, ``period_flip``,
``period_test_c_auc``, ``period_phase5``) from a lock-in verdict, and none had a producer. The
owner decided on 2026-11-30 how each reading's 80%-power point is found (amendment 2026-11-30,
first entry); the construction, the schedule of runs, the composition and the gate's audit are
:mod:`gcpsig.controls.runners.period_floors`. This is its command line, with the commit every
record names. It runs after the registration commit R, from a clone pinned at R, after the
event-set calibration has selected c and before K; it reads no archive file.

Steps
-----
- ``plan --event-set-verdict FILE --registry FILE --out DIR``: the run's c (the event-set
  verdict's §9.1 selection) and N (its ``config_echo.n_eggs``), and the pinned registry snapshot,
  written once to ``DIR/plan.json``. The sets read the main-set events the archive's period rule
  reads, at the positions it keeps, each tile once, through the archive's own code with every day
  held (:func:`gcpsig.controls.runners.period_floors.registry_read_once_tiles`; amendment
  2026-12-08, twenty-ninth entry, and 2026-12-09, seventh entry); the plan records the events it
  leaves to the central rule, on the pinned snapshot #223 for its weeks and 52 by the read-once
  pass, 414 of the 467 read. ``--provisional`` in place of the verdict plans a dry run at c = 0.5
  and N = 30, whose verdict the gate refuses unless the event-set verdict selects them. The plan
  read Phase 4's calendar (``--calendar``) until that entry was built.
- ``due --out DIR``: the runs now due by the rule, from the records so far.
- ``run --name NAME --out DIR`` (or ``--index K``, the K-th run due): one due run's sets not yet recorded at this commit, each appended
  as it finishes to ``DIR/<NAME>.jsonl`` as ``{"git_commit", "plan_sha256", "record"}``.
  Resumable. ``--sets`` limits the sets for a timing pilot only.
- ``compose --out DIR``: every run's records at this commit, composed by the rule; the verdict
  written once to ``DIR/period_floors.json`` and read back as the gate reads it.
- ``status --out DIR``: each run's recorded sets.

Every record line names the plan it was drawn under by the plan file's sha256, as the period
arm's and the period reading's drivers do: a set is read at the plan's c and N, and neither its
record nor its seed names them. ``due``, ``run`` (and so its resume) and ``compose`` refuse a line
of another plan, so a plan re-made in the same ``DIR`` (a provisional pilot's directory planned
again at the selected c) cannot resume on, or compose, the earlier plan's sets under the new c
(round 6, I1). A plan re-made with the same bytes is the same plan.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.
runners._verdict.unmoved`). A refusal exits 1.

The job is ``scripts/hpc/lockin/study1_period_floors.pbs``, pinned at R.

Usage::

    python scripts/study1_period_floors.py plan --event-set-verdict V --registry R --out DIR
    python scripts/study1_period_floors.py due --out DIR
    python scripts/study1_period_floors.py run --name search_spread_+0 --workers 36 --out DIR
    python scripts/study1_period_floors.py compose --out DIR
"""

from __future__ import annotations

import os

# One BLAS thread per worker; the job exports these too.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.event_set_calibration import CONTROL_ID as EVENT_SET_CONTROL_ID
from gcpsig.controls.runners.event_set_calibration import DEFAULT_N_CAL
from gcpsig.controls.runners.phase4_enrichment_control import load_calendar, load_main_set_calendar

VERDICT_FILE = "period_floors.json"
PLAN_FILE = "plan.json"
#: A dry run's c and N, the provisional floors' (``docs/phase3_diagnostics.md`` 2026-11-23).
PROVISIONAL_C = 0.5

_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def read_lines(path: Path) -> list[dict[str, Any]]:
    """Return a run file's finished lines; an unfinished last line is not read.

    Raises
    ------
    ValueError
        If a finished line is not a JSON object with ``git_commit``, ``plan_sha256`` and
        ``record``.
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    finished = text if text.endswith("\n") else text[: text.rfind("\n") + 1]
    out = []
    for number, line in enumerate(finished.splitlines(), start=1):
        try:
            doc = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError(f"{path}:{number} is not a JSON line") from None
        if not isinstance(doc, dict) or set(doc) != {"git_commit", "plan_sha256", "record"}:
            raise ValueError(f"{path}:{number} is not a record line")
        out.append(doc)
    return out


def _plan_doc(out: Path) -> tuple[dict[str, Any], str]:
    """Return the plan file's document and its digest, which every record line names."""
    raw = (out / PLAN_FILE).read_bytes()
    plan = json.loads(raw)
    if not isinstance(plan, dict) or plan.get("control_id") != pf.CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a period-floors plan")
    return plan, hashlib.sha256(raw).hexdigest()


def _admitted(path: Path) -> tuple[tuple[pf.EventTiles, ...], dict[int, str]]:
    """Return the pinned calendar's events the period rule reads, at its kept tiles, and who leaves.

    :func:`~gcpsig.controls.runners.period_floors.read_once_tiles`: the geometry the floors were
    sized on before amendment 2026-12-08 (twenty-ninth entry), which the [G-2] check
    (``scripts/study1_polynomial_feature_check.py``) still reads, as its pilots did. The run reads
    :func:`registry_events`.
    """
    calendar = load_main_set_calendar(path)
    _events_again, rejected = load_calendar(path)
    return pf.read_once_tiles(calendar, rejected=rejected)


def registry_events(path: Path) -> tuple[tuple[pf.EventTiles, ...], dict[int, str], str]:
    """Return the events the archive's period rule reads, at its kept tiles, who leaves, and why.

    The pinned registry snapshot (:func:`~gcpsig.controls.runners.period_floors.
    load_pinned_registry`) read through the archive's code, every day held (:func:`~gcpsig.controls.
    runners.period_floors.registry_read_once_tiles`): the geometry the floors are drawn on
    (amendment 2026-12-08, twenty-ninth entry; amendment 2026-12-09, seventh entry).
    """
    registry, sha = pf.load_pinned_registry(path)
    events, left = pf.registry_read_once_tiles(registry)
    return events, left, sha


def _events(plan: dict[str, Any]) -> tuple[pf.EventTiles, ...]:
    path = Path(plan["registry"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    events, left, _sha = registry_events(path)
    if len(events) != plan["m_events"] or {str(k): v for k, v in left.items()} != plan["left"]:
        raise ValueError(f"{path} no longer gives the plan's events")
    return events


def completed_runs(out: Path, commit: str, plan_sha: str) -> dict[str, list[dict[str, Any]]]:
    """Return every run whose sets are all recorded, each at ``commit`` under the plan ``plan_sha``.

    A partial run is left out, but its lines are checked as a complete run's are.

    Raises
    ------
    ValueError
        If a file holds another commit's line, a line of another plan, a replicate twice, or more
        sets than its stage.
    """
    runs = {}
    for path in sorted(out.glob("*.jsonl")):
        lines = read_lines(path)
        others = sorted({line["git_commit"] for line in lines} - {commit})
        if others:
            raise ValueError(f"{path.name}: records of {others}, not of this commit {commit}")
        if any(line["plan_sha256"] != plan_sha for line in lines):
            raise ValueError(f"{path.name}: records of another plan, not of {PLAN_FILE}")
        records = sorted((line["record"] for line in lines), key=lambda r: r["replicate"])
        replicates = [r["replicate"] for r in records]
        if len(set(replicates)) != len(replicates):
            raise ValueError(f"{path.name}: a replicate recorded twice")
        want = pf.FINAL_SETS if path.stem.startswith("final_") else pf.SEARCH_SETS
        if len(records) > want:
            raise ValueError(f"{path.name}: {len(records)} sets, more than its stage's {want}")
        if len(records) == want:
            runs[path.stem] = records
    return runs


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's c, N and events, once."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    registry = Path(args.registry).resolve()
    events, left, registry_sha = registry_events(registry)
    if args.provisional:
        c_phi, n_eggs, basis = PROVISIONAL_C, DEFAULT_N_CAL, "provisional (a dry run)"
    else:
        envelope = read_verdict_envelope(Path(args.event_set_verdict))
        if envelope.get("control_id") != EVENT_SET_CONTROL_ID:
            raise ValueError(f"{args.event_set_verdict} is not the event-set verdict")
        result = envelope["result"]
        c_phi, n_eggs = (
            float(result["selection"]["selected_c"]),
            int(result["config_echo"]["n_eggs"]),
        )
        basis = f"the event-set verdict {Path(args.event_set_verdict).resolve()}"
    plan = {
        "control_id": pf.CONTROL_ID,
        "c_phi": c_phi,
        "n_eggs": n_eggs,
        "m_events": len(events),
        "left": {str(event_id): why for event_id, why in sorted(left.items())},
        "registry": str(registry),
        "registry_sha256": registry_sha,
        "basis": basis,
        # The form every set computes its tiles' §5.1 feature in (amendment 2026-12-10, sixth
        # entry), fixed with the plan so every task of the run reads the same one.
        "feature_form": pf.DEFAULT_FEATURE_FORM,
    }
    with open(out / PLAN_FILE, "x", encoding="utf-8") as handle:
        json.dump(plan, handle, indent=2)
    print(f"planned at c = {c_phi}, N = {n_eggs}, {len(events)} events ({basis})")
    return 0


def cmd_due(args: argparse.Namespace) -> int:
    """Print the runs due now."""
    out = Path(args.out)
    _doc, plan_sha = _plan_doc(out)
    due = pf.next_runs(completed_runs(out, _start(), plan_sha))
    print(
        json.dumps(
            [{"name": s.name, "multiple": s.multiple, "sets": s.sets} for s in due], indent=1
        )
    )
    return 0


_WORKER: dict[str, Any] = {}


def _init(plan: dict[str, Any]) -> None:
    _WORKER["plan"], _WORKER["events"] = plan, _events(plan)


def _one(spec: pf.RunSpec, replicate: int) -> dict[str, Any]:
    plan = _WORKER["plan"]
    record = pf.run_set(
        _WORKER["events"],
        spec.injection,
        spec.multiple,
        c_phi=float(plan["c_phi"]),
        n_eggs=int(plan["n_eggs"]),
        seed=spec.seed(replicate),
        feature_form=str(plan["feature_form"]),
    )
    return {"replicate": replicate, **record}


def cmd_run(args: argparse.Namespace) -> int:
    """Draw one due run's sets not yet recorded at this commit."""
    commit = _start()
    out = Path(args.out)
    plan, plan_sha = _plan_doc(out)
    due_runs = pf.next_runs(completed_runs(out, commit, plan_sha))
    due = {s.name: s for s in due_runs}
    if args.index is not None:
        if not 0 <= args.index < len(due_runs):
            raise ValueError(f"--index {args.index} is outside the {len(due_runs)} runs due")
        spec = due_runs[args.index]
    elif args.name not in due:
        raise ValueError(f"{args.name} is not due; due: {sorted(due)}")
    else:
        spec = due[args.name]
    sets = spec.sets if args.sets is None else args.sets
    if not 1 <= sets <= spec.sets:
        raise ValueError(f"--sets must lie in 1 .. {spec.sets}")
    path = out / f"{spec.name}.jsonl"
    if path.exists() and not path.read_text(encoding="utf-8").endswith("\n"):
        text = path.read_text(encoding="utf-8")
        path.write_text(text[: text.rfind("\n") + 1], encoding="utf-8")
    done = {line["record"]["replicate"] for line in read_lines(path)}
    todo = [r for r in range(sets) if r not in done]
    print(f"{spec.name}: {len(done)} recorded, {len(todo)} to draw", flush=True)

    def append(record: dict[str, Any]) -> None:
        unmoved(commit, Path(__file__))
        with path.open("a", encoding="utf-8") as handle:
            line = {"git_commit": commit, "plan_sha256": plan_sha, "record": record}
            handle.write(json.dumps(line) + "\n")
            handle.flush()

    if args.workers <= 1:
        _init(plan)
        for r in todo:
            append(_one(spec, r))
    else:
        # Spawned once and never recycled (the 3.11 max_tasks_per_child hang).
        with ProcessPoolExecutor(
            max_workers=args.workers, initializer=_init, initargs=(plan,)
        ) as pool:
            futures = [pool.submit(_one, spec, r) for r in todo]
            for future in as_completed(futures):
                append(future.result())
    print(f"{spec.name}: done", flush=True)
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every run into the verdict, write it once, and read it back as the gate does."""
    commit = _start()
    out = Path(args.out)
    plan, plan_sha = _plan_doc(out)
    verdict = pf.compose_period_floors(
        completed_runs(out, commit, plan_sha),
        c_phi=float(plan["c_phi"]),
        n_eggs=int(plan["n_eggs"]),
        m_events=int(plan["m_events"]),
        registry_sha256=str(plan["registry_sha256"]),
        left={int(k): str(v) for k, v in plan["left"].items()},
    )
    unmoved(commit, Path(__file__))
    path = out / VERDICT_FILE
    write_verdict(verdict, path, control_id=pf.CONTROL_ID, notes=args.notes, git_commit=commit)
    failures = pf.period_floors_verdict_failures(
        read_verdict_envelope(path), c_phi=float(plan["c_phi"]), n_eggs=int(plan["n_eggs"])
    )
    if failures:
        raise SystemExit(f"the verdict was written and does not read: {failures}")
    for inj, result in verdict.injections.items():
        last = result.finals[-1] if result.finals else None
        print(
            f"{inj}: passed {result.passed}, refined {result.refined}, point "
            f"{last.multiple if last else None}, rate {last.rejections if last else 0}/"
            f"{last.sets if last else 0}, {result.failure or 'no failure'}"
        )
    print(f"wrote {path}: floors {verdict.floors}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print each run's recorded sets."""
    out = Path(args.out)
    status: dict[str, Any] = {p.stem: len(read_lines(p)) for p in sorted(out.glob("*.jsonl"))}
    status["verdict"] = int((out / VERDICT_FILE).is_file())
    print(json.dumps(status, indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--event-set-verdict")
    source.add_argument("--provisional", action="store_true")
    p.add_argument("--registry", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_plan)
    d = sub.add_parser("due")
    d.add_argument("--out", required=True)
    d.set_defaults(fn=cmd_due)
    r = sub.add_parser("run")
    which = r.add_mutually_exclusive_group(required=True)
    which.add_argument("--name")
    which.add_argument("--index", type=int, help="the k-th run due, in the rule's order")
    r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--sets", type=int, default=None, help="a timing pilot only")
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
    try:
        return int(args.fn(args))
    except _REFUSED as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
