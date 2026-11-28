r"""Run Study 1's §6.6 Phase-4 scan on the main set after lock-in: fit once, scan in chunks, compose.

Why this exists
---------------
The registry's ``s1-phase4-run-driver``: after lock-in the Phase-4 run scores the real main-set
archive and writes the verdict the outcome assembly reads. A full-archive scan was priced at about
560 core-hours (``docs/phase4_diagnostics.md`` 2026-09-26, third entry), so it cannot run in the
one process :func:`gcpsig.controls.runners.phase4_anomaly_scan.run_phase4_anomaly_scan` uses: it
fits the scorer once, scans the main set as an array of date-range blocks on that one fit, and
composes the chunks' field through the runner's own composition. The orchestration is
:mod:`gcpsig.controls.phase4_run` and is tested there; this is its command line, with the provenance
a cluster record needs.

Steps
-----
- ``fit``: check the run's inputs as the runner does — a real run (``--real``) reads the main set
  and the pinned main-set calendar, and is refused before the fit otherwise — then fit the scorer
  on the 10% holdout and write the fit and its record. ``--synthetic-stand-in`` makes a dry run on a
  synthetic archive, any span and calendar; one of the two is required.
- ``blocks``: print the scan array's table.
- ``scan --index K``: one block of chunks, each saved with its record as it finishes; a resubmitted
  block scans only what is missing.
- ``compose``: the fit's and every chunk's record must name this commit and the fit's archive; the
  §6.6 test, its three sensitivity arms, Outcome 5's Q and the seasonal amplitude are run on the
  chunks' field, and the verdict is written once. A real verdict is then read back as the post-lock
  assembly reads it (:func:`gcpsig.controls.phase4_run.read_phase4_verdict`), and a verdict that
  does not read exits 1.
- ``status``: the run's progress.

The span defaults to the main set, :data:`gcpsig.config.MAIN_SET` (2000–2015 since amendment
2026-11-15); ``--first`` and ``--last`` set another for a dry run, which a real run refuses.

Usage::

    python scripts/study1_phase4_run.py fit --archive A --calendar C --out OUT --real
    python scripts/study1_phase4_run.py blocks --out OUT
    python scripts/study1_phase4_run.py scan --index K --archive A --out OUT --workers 12
    python scripts/study1_phase4_run.py compose --calendar C --out OUT
    python scripts/study1_phase4_run.py status --out OUT

What this does not do: it cannot tell which archive it read (the archive is a path, recorded and
compared between steps), and it does not enforce the Lock-in clause's order, the main-set clone's
scan before the real scan's result is read, since that scan has no record yet
(``s1-phase4-pseudorandom-arms``).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from gcpsig.config import MAIN_SET
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_run import (
    VERDICT_FILE,
    Phase4RunPlan,
    compose_run,
    fit_run,
    load_run_calendar,
    plan_from_record,
    read_fit_record,
    read_phase4_verdict,
    run_status,
    scan_block,
    write_run_verdict,
)
from gcpsig.controls.phase4_scan_run import CHUNKS_PER_BLOCK, SCAN_CHUNK_DAYS
from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, unmoved

#: The refusals the library raises; each exits with its message and status 1.
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError)


def _start() -> str:
    """Return the commit the records will name, or exit if the code cannot vouch for a run."""
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _end_check(commit: str) -> None:
    """Refuse a record whose code moved since the step started (:func:`unmoved`)."""
    unmoved(commit, Path(__file__))


def _grid(first: str, last: str) -> ControlGrid:
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    return ControlGrid(datetime(a.year, a.month, a.day, tzinfo=timezone.utc), (b - a).days + 1)


def cmd_fit(args: argparse.Namespace) -> int:
    """Check the inputs, fit the scorer once, and write the fit and its record."""
    commit = _start()
    stand_in = bool(args.synthetic_stand_in)
    plan = Phase4RunPlan(
        grid=_grid(args.first, args.last),
        synthetic_stand_in=stand_in,
        chunk_days=args.chunk_days,
        per_block=args.per_block,
    )
    events, rejected = load_run_calendar(Path(args.calendar), synthetic_stand_in=stand_in)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    doc = fit_run(
        Path(args.archive),
        out,
        plan,
        events,
        rejected,
        git_head=commit,
        before_record=lambda: _end_check(commit),
    )
    print(
        f"fitted on {doc['n_holdout_signatures_fit']} of {doc['n_holdout']} holdout windows; "
        f"{len(plan.blocks())} scan blocks, array indices 0-{len(plan.blocks()) - 1}"
    )
    return 0


def cmd_blocks(args: argparse.Namespace) -> int:
    """Print the scan array's table: index and chunks."""
    blocks = plan_from_record(read_fit_record(Path(args.out))).blocks()
    for i, b in enumerate(blocks):
        print(f"{i:3d}  chunks {b.chunks[0].index}-{b.chunks[-1].index}")
    print(f"{len(blocks)} blocks, array indices 0-{len(blocks) - 1}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    """Scan one block's chunks not yet recorded, saving each as it finishes."""
    commit = _start()
    doc = scan_block(
        Path(args.archive),
        Path(args.out),
        args.index,
        workers=args.workers,
        git_head=commit,
        before_record=lambda: _end_check(commit),
    )
    print(f"block {args.index}: scanned chunks {doc['chunks_scanned']}")
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the chunks into the §6.6 verdict, write it once, and read a real one back."""
    commit = _start()
    out = Path(args.out)
    plan = plan_from_record(read_fit_record(out))
    events, rejected = load_run_calendar(
        Path(args.calendar), synthetic_stand_in=plan.synthetic_stand_in
    )
    result = compose_run(out, events, rejected, git_head=commit)
    _end_check(commit)
    write_run_verdict(result, out, git_commit=commit, notes=args.notes)
    headline = result.aggregate["headline"]
    p = headline.p_value if headline is not None else float("nan")  # the headline always reads
    print(
        f"wrote {out / VERDICT_FILE}: {result.verdict_zone}, p = {p:.6g}, "
        f"Q = {result.structure_q}, unscored {result.config_echo['n_skipped']} with no feature "
        f"and {result.config_echo['n_partial']} partial"
    )
    if plan.synthetic_stand_in:
        print("a dry run: the lock-in gate audits it; the post-lock reading refuses it")
        return 0
    try:
        reading = read_phase4_verdict(read_verdict_envelope(out / VERDICT_FILE))
    except ValueError as exc:
        raise SystemExit(f"the verdict was written and does not read: {exc}") from None
    print(
        f"reads: enrichment={reading.enrichment}, "
        f"event_independent_anomalies={reading.event_independent_anomalies}"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print the run's progress."""
    print(json.dumps(run_status(Path(args.out)), indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--archive", required=True)
    f.add_argument("--calendar", required=True)
    f.add_argument("--out", required=True)
    kind = f.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the real archive, after lock-in")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    f.add_argument("--first", default=MAIN_SET[0].isoformat())
    f.add_argument("--last", default=MAIN_SET[1].isoformat())
    f.add_argument("--chunk-days", type=int, default=SCAN_CHUNK_DAYS)
    f.add_argument("--per-block", type=int, default=CHUNKS_PER_BLOCK)
    f.set_defaults(fn=cmd_fit)
    b = sub.add_parser("blocks")
    b.add_argument("--out", required=True)
    b.set_defaults(fn=cmd_blocks)
    s = sub.add_parser("scan")
    s.add_argument("--index", type=int, required=True)
    s.add_argument("--archive", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--workers", type=int, default=1)
    s.set_defaults(fn=cmd_scan)
    c = sub.add_parser("compose")
    c.add_argument("--calendar", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    t = sub.add_parser("status")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; a refusal exits 1 with its reason."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        raise SystemExit(f"refused: {type(exc).__name__}: {exc}") from None


if __name__ == "__main__":
    raise SystemExit(main())
