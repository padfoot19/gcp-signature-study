r"""Run the §6.8.5 control's production arrays (item 4 of 2026-09-26): one task per array index.

The orchestration — the task table, one task, the response fit, the composition — is
``gcpsig.controls.phase4_control_run`` and is tested there; this is its command line, plus the
provenance a cluster record needs (commit, host, wall time, peak memory).

Every subcommand but ``plan`` reads the main-set calendar the sizing job built (``docs/phase4_diagnostics.md``
2026-09-26, second and third entries) and refuses any other: ``MAIN_SET_CALENDAR_SHA256`` pins
the file's bytes, which carry the registry snapshot's sha256.

Usage::

    python scripts/study1_phase4_control_run.py plan --stage 1
    python scripts/study1_phase4_control_run.py task --stage 1 --index I \
        --calendar C --out DIR --workers 12
    python scripts/study1_phase4_control_run.py fit-response --calendar C --out DIR
    python scripts/study1_phase4_control_run.py task --stage 2 --index I \
        --calendar C --out DIR --workers 12
    python scripts/study1_phase4_control_run.py compose --calendar C --out DIR --verdict V \
        --record-logs LOGS [--scan-dir S --fidelity-commit F [--recall-commit R]]

A task whose record exists is skipped, so an array can be resubmitted after a partial failure.
``task --fields DIR`` keeps every kNN archive's field in ``DIR`` as its ranks, one ``.npy`` an
archive (amendment 2026-10-10, second entry).
``fit-response`` writes ``DIR/response.json``; stage 2 reads it from there, and ``compose``
re-fits it from stage 1's statistics and refuses a file that differs (amendment 2026-10-02, sixth
entry). Each composed part names its computing commit (fourth entry): ``--record-logs`` is the
task jobs' PBS log directory, required while any record's ``git_head`` is null, as all of stage 1's
are. ``compose`` reads the scan parts' commits from their emission, fit and per-chunk records in
``--scan-dir`` (block records for a scan made before 2026-10-21); ``--fidelity-commit`` and ``--recall-commit``, if given, must agree with them (the ``scripts/`` round, lens 1, K2: a typed commit had been recorded as read from
a log).
``compose --scan-dir`` adds (a-iv) and (c) from ``scripts/study1_phase4_scan_run.py``'s chunks, and
scan recall once the recall replicate has any chunk (it refuses a partial one).
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import (
    attest_commits_from_logs,
    compose,
    fit_response,
    load_main_set_calendar,
    plan_record,
    production_plan,
    run_provenance,
    run_task,
    start_state,
    tasks,
    unmoved,
    write_record,
)
from gcpsig.controls.phase4_fields import StructureResponse
from gcpsig.controls.phase4_scan_run import (
    RECALL_REPLICATE,
    fidelity_and_diurnality,
    load_replicate_field,
    recall_from_field,
    replicate_dir,
    write_exclusive,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    write_phase4_enrichment_control_verdict,
)

_RESPONSE = "response.json"


def _calendar(path: str) -> list[EventWindow]:
    try:
        return load_main_set_calendar(Path(path))
    except ValueError as err:
        raise SystemExit(f"FATAL: {err}") from err


def _read_response(out: Path) -> StructureResponse:
    doc = json.loads((out / _RESPONSE).read_text(encoding="utf-8"))
    if doc["plan"] != plan_record(production_plan()):
        raise SystemExit(f"FATAL: {out / _RESPONSE} was fitted under another plan")
    return StructureResponse(**doc["response"])


def cmd_plan(args: argparse.Namespace) -> int:
    """Print the stage's task table: the array index, the task, its replicate count."""
    table = tasks(production_plan(), args.stage)
    for i, task in enumerate(table):
        print(f"{i:3d}  {task.name:<36} {task.count}")
    print(f"stage {args.stage}: {len(table)} tasks, array indices 0-{len(table) - 1}")
    return 0


def _start() -> str:
    """Return the commit the records will name, or exit if the code cannot vouch for a run (R1)."""
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _unmoved(commit: str) -> None:
    """Refuse a write once the code moved since start (the ``scripts/`` round, chunk 3, R1)."""
    try:
        unmoved(commit, Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def cmd_task(args: argparse.Namespace) -> int:
    """Run one task of a stage and write its record, unless it is recorded already."""
    commit = _start()
    events = _calendar(args.calendar)
    plan = production_plan()
    table = tasks(plan, args.stage)
    if not 0 <= args.index < len(table):
        raise SystemExit(
            f"FATAL: index {args.index} outside stage {args.stage}'s 0-{len(table) - 1}"
        )
    task = table[args.index]
    out = Path(args.out)
    if (out / f"{task.name}.json").exists():
        print(f"{task.name}: recorded already; skipping")
        return 0
    response = _read_response(out) if args.stage == 2 else None
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    fields = Path(args.fields) if args.fields else None
    record: dict[str, Any] = run_task(
        task, plan, events, response=response, workers=args.workers, fields_dir=fields
    )
    _unmoved(commit)
    record["provenance"] = run_provenance(
        started=started, wall_s=time.perf_counter() - t0, workers=args.workers, git_head=commit
    )
    path = write_record(record, out)
    print(f"{task.name}: {len(record['values'])} values in {record['provenance']['wall_s']:.0f} s")
    print(f"wrote {path}")
    return 0


def cmd_fit_response(args: argparse.Namespace) -> int:
    """Fit the second-order response from stage 1's designed archives, once."""
    commit = _start()
    _calendar(args.calendar)
    plan = production_plan()
    out = Path(args.out)
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    response = fit_response(out, plan)
    _unmoved(commit)
    doc = {
        "response": asdict(response),
        "plan": plan_record(plan),
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=1, git_head=commit
        ),
    }
    write_exclusive(out / _RESPONSE, json.dumps(doc, indent=1).encode("utf-8"))  # whole or not
    print(json.dumps(doc["response"], indent=1))
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the verdict from every record in the output directory."""
    commit = _start()
    events = _calendar(args.calendar)
    out = Path(args.out)
    response = _read_response(out) if (out / _RESPONSE).exists() else None
    plan = production_plan()
    fidelity, diurnality = (
        fidelity_and_diurnality(Path(args.scan_dir), plan.grid, events)
        if args.scan_dir
        else (None, None)
    )
    recall = None
    if args.scan_dir and any(replicate_dir(Path(args.scan_dir), RECALL_REPLICATE).glob("chunk_*")):
        recall_field = load_replicate_field(Path(args.scan_dir), RECALL_REPLICATE, plan.grid)
        recall = recall_from_field(recall_field, plan.grid, events)
    # Each part names the commit that computed it (amendment 2026-10-02, fourth entry). Records
    # whose git_head is null take it from their job's log; the scan parts from their own records.
    attested = attest_commits_from_logs(Path(args.record_logs)) if args.record_logs else {}
    result = compose(
        out,
        plan,
        events,
        response=response,
        fidelity=fidelity,
        recall=recall,
        diurnality=diurnality,
        attested=attested,
        scan_dir=Path(args.scan_dir) if args.scan_dir else None,
        typed_scan_commits={"fidelity": args.fidelity_commit, "recall": args.recall_commit},
    )
    _unmoved(commit)
    write_phase4_enrichment_control_verdict(
        result, args.verdict, notes=args.notes, git_commit=commit
    )
    print(f"passed={result.passed} stand_in={result.synthetic_stand_in} -> {args.verdict}")
    if result.failure_reason:
        print(f"failure: {result.failure_reason}")
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--stage", type=int, required=True)
    p.set_defaults(fn=cmd_plan)
    t = sub.add_parser("task")
    t.add_argument("--stage", type=int, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--calendar", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--workers", type=int, default=1)
    t.add_argument("--fields", default=None, help="keep each kNN archive's ranks here")
    t.set_defaults(fn=cmd_task)
    f = sub.add_parser("fit-response")
    f.add_argument("--calendar", required=True)
    f.add_argument("--out", required=True)
    f.set_defaults(fn=cmd_fit_response)
    c = sub.add_parser("compose")
    c.add_argument("--calendar", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--verdict", required=True)
    c.add_argument("--notes", default="")
    c.add_argument("--scan-dir", default=None)
    c.add_argument(
        "--record-logs",
        default=None,
        help="the task jobs' PBS logs: attest each null-git_head record's commit from its log",
    )
    c.add_argument("--fidelity-commit", default=None, help="the fidelity scan job's HEAD")
    c.add_argument("--recall-commit", default=None, help="the recall scan job's HEAD")
    c.set_defaults(fn=cmd_compose)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
