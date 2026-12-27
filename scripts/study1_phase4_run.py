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

The order (the Lock-in clause, §6.8 item 5 (a-iv)): "The first read of the main set's files after K
builds a pseudorandom clone of the main set and pushes it through the Phase-4 scan. The real scan's
result is read after it." The clone's run is this driver's steps on the clone's cleaned archive
(``--pseudorandom-clone``), and the real run's ``compose`` refuses until the clone's verdict is
recorded, at this commit, on the main set and the registered calendar
(``s1-phase4-pseudorandom-arms``).

Steps
-----
- ``clone``: clone the main set's daily files from ``--raw`` into ``--clone`` (§6.8.1's
  construction, replicate 0), clean the clone into ``--archive`` as the archive is cleaned, and
  label that directory (:func:`gcpsig.controls.phase4_run.build_main_set_clone`).
- ``fit``: check the run's inputs as the runner does — a real run (``--real``) and the clone's
  (``--pseudorandom-clone``) read the main set and the pinned main-set calendar, and are refused
  before the fit otherwise; a real run refuses an archive labelled a clone, and the clone's run
  refuses one that is not the main-set clone's; a real run is held until it is given a Phase-1
  verdict at this commit on an archive covering the main set, with the release beside it on §11's
  three conditions (:mod:`gcpsig.acquisition.failure_disclosed`; amendment 2026-12-27, second entry)
  (``--phase1-verdict``, the Phase-1 hold), and reads only Phase 1's primary cleaning of the whole
  span at this commit, by its clean record (``scripts/study1_phase1_run.py clean --span archive``),
  and that record the one the Phase-1 verdict names by sha256 (``clean_record_sha256``) — then fit the scorer on the 10% holdout and write the fit and its record. ``--synthetic-stand-in`` makes a dry run on a synthetic archive, any span
  and calendar; one of the three is required.
- ``blocks``: print the scan array's table.
- ``scan --index K``: one block of chunks, each saved with its record as it finishes; a resubmitted
  block scans only what is missing. A real run's archive must still hold the clean record its fit
  read, by sha256.
- ``compose``: the fit's and every chunk's record must name this commit and the fit's archive (for a
  real run, still holding the clean record its fit read, by sha256); the
  §6.6 test, its three sensitivity arms, Outcome 5's Q and the seasonal amplitude are run on the
  chunks' field, and the verdict is written once. A real run's ``compose`` takes the clone's run
  directory (``--clone-run``) and refuses before reading a score unless its verdict admits it; its
  verdict names the Phase-1 verdict its fit was released on (``phase1_verdict``, 2026-12-06), and a
  fit record naming none is refused before the write. A clone run's verdict also carries its Q
  against 18.42 and (c)'s diurnality. A real or a clone
  verdict is then read back as its reader reads it
  (:func:`gcpsig.controls.phase4_run.read_phase4_verdict`, :func:`~gcpsig.controls.phase4_run.
  read_clone_verdict`), and a verdict that does not read exits 1.
- ``status``: the run's progress.

Processes
---------
``clone`` and ``fit`` take ``--workers N``, the processes the registered functions are called on
(:mod:`gcpsig.controls.many_core_archive`, :mod:`gcpsig.controls.many_core_scan`). ``scan``'s
``--workers`` is the scan's own: the chunks it scans at once, each in a process forked from the
fit's. Its ``--read-by-day`` has each process decode a day's rows once, not once a window. The files
written are the same at any N, with ``--read-by-day`` and without; the log says how many processes
there were, and the records' ``workers`` is what the registered code writes, 1 for a fit.

The span defaults to the main set, :data:`gcpsig.config.MAIN_SET` (2000–2015 since amendment
2026-11-15); ``--first`` and ``--last`` set another for a dry run, which a real or clone run refuses.

Usage::

    python scripts/study1_phase4_run.py clone --raw RAW --clone CR --archive CA
    python scripts/study1_phase4_run.py fit --archive CA --calendar C --out COUT --pseudorandom-clone
    python scripts/study1_phase4_run.py scan --index K --archive CA --out COUT --workers 12
    python scripts/study1_phase4_run.py compose --calendar C --out COUT
    python scripts/study1_phase4_run.py fit --archive A --calendar C --out OUT --real \
        --clone-archive CA --phase1-verdict P1OUT/phase1_reproduction.json
    python scripts/study1_phase4_run.py blocks --out OUT
    python scripts/study1_phase4_run.py scan --index K --archive A --out OUT --workers 12
    python scripts/study1_phase4_run.py compose --calendar C --out OUT --clone-run COUT
    python scripts/study1_phase4_run.py status --out OUT

What this does not do: past the fit, it compares the archive by path and by its clean record's
sha256, not by its parquet's (the fit alone hashes them against the record), so a parquet rewritten
between the steps under an unchanged record is not seen. A real run refuses an archive the clone
step labelled, an archive Phase 1's primary cleaning did not write, and one whose cleaning is not
the one the Phase-1 verdict reproduced on. Nor does it check that the clone's build was the first read of
the main set's files after K: only that the clone's scan was recorded before the real one's result.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

from gcpsig.acquisition.failure_disclosed import released_with_the_failure_disclosed
from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly.enrichment import STRUCTURE_Q_BAND
from gcpsig.config import MAIN_SET
from gcpsig.controls.days_left_out import listed_days_left_out, said
from gcpsig.controls.many_core_archive import clone_on_many_cores
from gcpsig.controls.many_core_scan import fit_on_many_cores, stopped_for_good, windows_by_day
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_run import (
    CLONE_VERDICT_FILE,
    VERDICT_FILE,
    Phase4RunPlan,
    build_main_set_clone,
    compose_clone_run,
    compose_run,
    fit_run,
    load_run_calendar,
    plan_from_record,
    read_clone_verdict,
    read_fit_record,
    read_phase4_verdict,
    run_status,
    scan_block,
    write_clone_verdict,
    write_run_verdict,
)
from gcpsig.controls.phase4_scan_run import CHUNKS_PER_BLOCK, SCAN_CHUNK_DAYS
from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, unmoved

#: The refusals the library raises; each exits with its message and status 1.
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError)
#: The exit status of a step the Phase-1 hold refuses (the Phase-1 driver's for an order refusal).
ORDER_REFUSED = 3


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


def cmd_clone(args: argparse.Namespace) -> int:
    """Clone the main set's daily files, clean the clone, and label its cleaned directory."""
    commit = _start()
    with listed_days_left_out() as left, clone_on_many_cores(args.workers) as pools:
        doc = build_main_set_clone(
            Path(args.raw),
            Path(args.clone),
            Path(args.archive),
            git_head=commit,
            before_record=lambda: _end_check(commit),
        )
    for pool in pools:
        print(pool.log())
    print(said(left))
    print(
        f"cloned {doc['n_files']} daily files of {doc['first_day']} to {doc['last_day']} "
        f"(replicate {doc['replicate']}): mean {doc['mean']}, chi2 {doc['chi2']} on "
        f"{doc['n_values']} values; cleaned into {args.archive}, {len(doc['parquet_sha256'])} "
        "parquet files"
    )
    return 0


def cmd_fit(args: argparse.Namespace) -> int:
    """Check the inputs, fit the scorer once, and write the fit and its record."""
    commit = _start()
    stand_in = bool(args.synthetic_stand_in)
    plan = Phase4RunPlan(
        grid=_grid(args.first, args.last),
        synthetic_stand_in=stand_in,
        chunk_days=args.chunk_days,
        per_block=args.per_block,
        pseudorandom_clone=bool(args.pseudorandom_clone),
    )
    events, rejected = load_run_calendar(Path(args.calendar), synthetic_stand_in=stand_in)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with released_with_the_failure_disclosed(), fit_on_many_cores(args.workers) as pools:
        doc = fit_run(
            Path(args.archive),
            out,
            plan,
            events,
            rejected,
            git_head=commit,
            clone_archive=Path(args.clone_archive) if args.clone_archive else None,
            phase1_verdict=Path(args.phase1_verdict) if args.phase1_verdict else None,
            before_record=lambda: _end_check(commit),
        )
    for pool in pools:
        print(pool.log())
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
    by_day = windows_by_day(args.workers, scan_module) if args.read_by_day else None
    with by_day or contextlib.nullcontext() as reads:
        doc = scan_block(
            Path(args.archive),
            Path(args.out),
            args.index,
            workers=args.workers,
            git_head=commit,
            before_record=lambda: _end_check(commit),
        )
    if reads is not None:
        print(reads.log())
    print(f"block {args.index}: scanned chunks {doc['chunks_scanned']}")
    return 0


def _compose_clone(args: argparse.Namespace, commit: str, out: Path) -> int:
    """Compose the clone run: its verdict, with Q against 18.42 and (c), written and read back."""
    if args.clone_run is not None:
        raise ValueError("the clone's own run is composed without --clone-run")
    events, rejected = load_run_calendar(Path(args.calendar), synthetic_stand_in=False)
    result = compose_clone_run(out, events, rejected, git_head=commit)
    _end_check(commit)
    write_clone_verdict(result, out, git_commit=commit, notes=args.notes)
    try:
        reading = read_clone_verdict(read_verdict_envelope(out / CLONE_VERDICT_FILE))
    except ValueError as exc:
        raise SystemExit(f"the clone's verdict was written and does not read: {exc}") from None
    print(
        f"wrote {out / CLONE_VERDICT_FILE}: the main-set clone's Q = {reading.structure_q} "
        f"against {reading.single_band} (above: {reading.q_above_band}), "
        f"{reading.structure_empty_days} days unscored; (c) 24-h ACF {reading.acf_at_period:.4g}, "
        f"time-of-day amplitude {reading.tod_amplitude:.4g}; unscored {reading.n_skipped} with no "
        f"feature and {reading.n_partial} partial; §6.6 p (a null replicate's, gating nothing) "
        + ", ".join(f"{arm} {p}" for arm, p in reading.p_values.items())
    )
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the chunks into the verdict, write it once, and read a real or clone one back.

    A real run's composition reads the clone's verdict from ``--clone-run`` first, and is refused
    without one that admits it (:func:`gcpsig.controls.phase4_run.require_clone_verdict`).
    """
    commit = _start()
    out = Path(args.out)
    plan = plan_from_record(read_fit_record(out))
    if plan.pseudorandom_clone:
        return _compose_clone(args, commit, out)
    events, rejected = load_run_calendar(
        Path(args.calendar), synthetic_stand_in=plan.synthetic_stand_in
    )
    clone_verdict = (
        None
        if args.clone_run is None
        else read_verdict_envelope(Path(args.clone_run) / CLONE_VERDICT_FILE)
    )
    result = compose_run(out, events, rejected, git_head=commit, clone_verdict=clone_verdict)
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
    if clone_verdict is not None:  # a real run's, admitted by compose_run
        clone = read_clone_verdict(clone_verdict)
        print(
            f"Outcome 5's Q = {reading.structure_q:.6g} against {STRUCTURE_Q_BAND}; beside it the "
            f"main-set clone's Q = {clone.structure_q} (above the band: {clone.q_above_band})"
        )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print the run's progress."""
    print(json.dumps(run_status(Path(args.out)), indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("clone")
    k.add_argument("--raw", required=True, help="the main set's raw daily files")
    k.add_argument("--clone", required=True, help="a new directory for the clone's daily files")
    k.add_argument("--archive", required=True, help="a new directory for the cleaned clone")
    k.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to clone the days and clean the years on; the files are the same at any",
    )
    k.set_defaults(fn=cmd_clone)
    f = sub.add_parser("fit")
    f.add_argument("--archive", required=True)
    f.add_argument("--calendar", required=True)
    f.add_argument("--out", required=True)
    kind = f.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the real archive, after lock-in")
    kind.add_argument(
        "--pseudorandom-clone",
        action="store_true",
        help="the main set's clone, after K and before the real result is read",
    )
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    f.add_argument(
        "--clone-archive",
        default=None,
        help="a real run's: the main-set clone's cleaned archive, which must be built first",
    )
    f.add_argument(
        "--phase1-verdict",
        default=None,
        help="a real run's: the Phase-1 verdict file at this commit, its release beside it",
    )
    f.add_argument("--first", default=MAIN_SET[0].isoformat())
    f.add_argument("--last", default=MAIN_SET[1].isoformat())
    f.add_argument("--chunk-days", type=int, default=SCAN_CHUNK_DAYS)
    f.add_argument("--per-block", type=int, default=CHUNKS_PER_BLOCK)
    f.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to read the holdout's windows on; the fit is the same at any",
    )
    f.set_defaults(fn=cmd_fit)
    b = sub.add_parser("blocks")
    b.add_argument("--out", required=True)
    b.set_defaults(fn=cmd_blocks)
    s = sub.add_parser("scan")
    s.add_argument("--index", type=int, required=True)
    s.add_argument("--archive", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--workers", type=int, default=1, help="chunks scanned at once, a process each")
    s.add_argument(
        "--read-by-day",
        action="store_true",
        help="decode each day's rows once a process, not once a window; the scores are the same",
    )
    s.set_defaults(fn=cmd_scan)
    c = sub.add_parser("compose")
    c.add_argument("--calendar", required=True)
    c.add_argument("--out", required=True)
    c.add_argument(
        "--clone-run", default=None, help="a real run's: the main-set clone's run directory"
    )
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    t = sub.add_parser("status")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; the Phase-1 hold's refusal exits 3, any other 1."""
    args = _parser().parse_args(argv)
    run = Path(args.out) if args.fn in (cmd_fit, cmd_scan, cmd_compose) else None
    try:
        with stopped_for_good(run):
            return int(args.fn(args))
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except _REFUSED as exc:
        raise SystemExit(f"refused: {type(exc).__name__}: {exc}") from None


if __name__ == "__main__":
    raise SystemExit(main())
