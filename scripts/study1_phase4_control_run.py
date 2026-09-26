r"""Run the §6.8.5 control's production arrays (item 4 of 2026-09-26): one task per array index.

The orchestration — the task table, one task, the response fit, the composition — is
``gcpsig.controls.phase4_control_run`` and is tested there; this is its command line, plus the
provenance a cluster record needs (commit, host, wall time, peak memory).

Every subcommand reads the main-set calendar the sizing job built (``docs/phase4_diagnostics.md``
2026-09-26, second and third entries) and refuses any other: ``CALENDAR_SHA256`` pins the file's
bytes, which carry the registry snapshot's sha256.

Usage::

    python scripts/study1_phase4_control_run.py plan --stage 1
    python scripts/study1_phase4_control_run.py task --stage 1 --index I \
        --calendar C --out DIR --workers 12
    python scripts/study1_phase4_control_run.py fit-response --calendar C --out DIR
    python scripts/study1_phase4_control_run.py task --stage 2 --index I \
        --calendar C --out DIR --workers 12
    python scripts/study1_phase4_control_run.py compose --calendar C --out DIR --verdict V

A task whose record exists is skipped, so an array can be resubmitted after a partial failure.
``fit-response`` writes ``DIR/response.json``; stage 2 and ``compose`` read it from there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import (
    compose,
    fit_response,
    load_calendar,
    plan_record,
    production_plan,
    run_task,
    tasks,
    write_record,
)
from gcpsig.controls.phase4_fields import StructureResponse
from gcpsig.controls.runners.phase4_enrichment_control import (
    write_phase4_enrichment_control_verdict,
)

#: The main-set calendar of 2026-09-26 (444 events, 3 Include-rejected), as the sizing job wrote it.
CALENDAR_SHA256 = "0a387eb875165d83994c1035e9e40e3c72717a3abe085da030212c846d1849e3"
_ROOT = Path(__file__).resolve().parents[1]
_RESPONSE = "response.json"


def _calendar(path: str) -> list[EventWindow]:
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != CALENDAR_SHA256:
        raise SystemExit(f"FATAL: calendar sha256 {sha} is not the pinned {CALENDAR_SHA256}")
    events, _rejected = load_calendar(Path(path))
    return events


def _head() -> str | None:
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else None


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


def cmd_task(args: argparse.Namespace) -> int:
    """Run one task of a stage and write its record, unless it is recorded already."""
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
    record: dict[str, Any] = run_task(task, plan, events, response=response, workers=args.workers)
    kb = 1024**2
    record["provenance"] = {
        "git_head": _head(),
        "host": os.uname().nodename,
        "started": started.isoformat(),
        "wall_s": time.perf_counter() - t0,
        "workers": args.workers,
        "peak_rss_self_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / kb,
        "peak_rss_worker_gb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / kb,
    }
    path = write_record(record, out)
    print(f"{task.name}: {len(record['values'])} values in {record['provenance']['wall_s']:.0f} s")
    print(f"wrote {path}")
    return 0


def cmd_fit_response(args: argparse.Namespace) -> int:
    """Fit the second-order response from stage 1's designed archives, once."""
    _calendar(args.calendar)
    plan = production_plan()
    out = Path(args.out)
    response = fit_response(out, plan)
    doc = {"response": asdict(response), "plan": plan_record(plan), "git_head": _head()}
    with (out / _RESPONSE).open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    print(json.dumps(doc["response"], indent=1))
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the verdict from every record in the output directory."""
    events = _calendar(args.calendar)
    out = Path(args.out)
    response = _read_response(out) if (out / _RESPONSE).exists() else None
    result = compose(out, production_plan(), events, response=response)
    write_phase4_enrichment_control_verdict(
        result, args.verdict, git_commit=_head(), repo_root=_ROOT, notes=args.notes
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
    c.set_defaults(fn=cmd_compose)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
