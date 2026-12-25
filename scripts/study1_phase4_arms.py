r"""Run one of §8's arms of Study 1's Phase-4 scan after the primary run: fit, scan in chunks, compose.

Why this exists
---------------
§8 (amendment 2026-11-12, decision 3): the out-of-bound and error-list arms each re-run "Phase 4's
§6.6 enrichment test, with Outcome 5's Box–Pierce Q from the same scan, reported against its band".
An arm is a full-archive scan of its own, priced in ``scripts/hpc/phase4/study1_phase4_arms.pbs``,
so it runs as the primary run does (``scripts/study1_phase4_run.py``): its scorer fitted once, the
main set scanned as an array of date-range blocks on that fit, the chunks composed. The
orchestration is :mod:`gcpsig.controls.phase4_arms` and is tested there; this is its command line.

An arm runs beside the primary run, in its own directory, and reads it: the primary's fit for its
holdout draw (its positions, not its fit: :data:`gcpsig.controls.phase4_arms.ARM_HOLDOUT_FIT`) and
which windows it scores, and the primary's verdict, which the arm's verdict names by sha256 so the
outcome composer ties the two. It waits for what the primary waits for: the Phase-1 hold, and the
main-set clone built (its fit) and scanned (its composition).

Steps
-----
- ``fit --arm ARM``: refuse, before any archive is read, an arm that is not §8's, a primary run that
  is not this run's (real, at this commit, on the pinned calendar, and composed: its verdict reads
  at this commit), a Phase-1 verdict that does not
  release a real run or is not the one that released the primary (``--phase1-verdict``; the hold
  exits 3), a holdout draw that is not the primary's, an archive that is not the arm's (the
  out-of-bound arm's is the primary's, still holding the clean record the primary's fit read, by
  sha256; the error-list arm's is Phase 1's error-list cleaning,
  ``scripts/study1_phase1_run.py clean --arm error_list``), an archive labelled a clone, and a
  main-set clone that is not the one the primary waited for (``--clone-archive``); then fit the
  arm's scorer on the primary's holdout draw and write the fit and its record.
- ``blocks``: print the scan array's table.
- ``scan --index K``: one block of the arm's chunks, each saved with its record as it finishes,
  the archive still holding the clean record the arm's fit read, by sha256.
- ``compose``: refuse before reading a score unless the main-set clone's verdict admits it
  (``--clone-run``), the primary run's verdict reads, at this commit, and the arm's archive still
  holds the clean record its fit read, by sha256; then the arm's §6.6 test and
  Q, its counts the primary's, written once and read back
  (:func:`gcpsig.controls.phase4_arms.read_arm_verdict`).
- ``status``: the arm's progress.

``fit`` takes ``--workers`` and ``scan`` ``--workers`` and ``--read-by-day``, each as the primary
driver's does (``scripts/study1_phase4_run.py``, "Processes").

A window the primary scores and the arm's removal leaves with a sub-path not complete refuses the
arm's run (§8; :class:`gcpsig.controls.phase4_arms.ArmWindowFeatures`), at the fit or a scan block:
the step records the refusal in the arm's directory
(:data:`gcpsig.controls.phase4_arms.ARM_REFUSAL_FILE`, tied to the primary's verdict and read back
by :func:`gcpsig.controls.phase4_arms.read_arm_refusal`), exits :data:`ARM_REFUSED` and names the
window; the arm writes no verdict, and every later step refuses. The outcome composer reads the
record (``scripts/study1_outcome.py --phase4-arm-refusal``) as the arm refused, not as not run. It is
the one refusal that leaves a record: it is the protocol's outcome on these inputs, which a correct
re-run meets again. Every other refusal (status 1 or 3) is of an input, commit, directory or order,
and writes nothing.

Usage::

    python scripts/study1_phase4_arms.py fit --arm out_of_bound_excluded --archive A \
        --calendar C --out OOB --primary-run OUT --clone-archive CA \
        --phase1-verdict P1OUT/phase1_reproduction.json
    python scripts/study1_phase4_arms.py blocks --out OOB
    python scripts/study1_phase4_arms.py scan --index K --archive A --out OOB --workers 12
    python scripts/study1_phase4_arms.py compose --calendar C --out OOB --clone-run COUT
    python scripts/study1_phase4_arms.py fit --arm error_list --archive EL ... --out ELOUT ...
    python scripts/study1_phase4_arms.py status --out OOB

Exit status: 0 the step done; 1 a refusal; 2 a usage error; 3 the Phase-1 hold;
:data:`ARM_REFUSED` §8's refusal of the arm's run.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import gcpsig.controls.phase4_arms as phase4_arms
from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.anomaly.enrichment import AGGREGATE_P_THRESHOLD
from gcpsig.controls.many_core_scan import fit_on_many_cores, stopped_for_good, windows_by_day
from gcpsig.controls.phase4_arms import (
    ARM_REFUSAL_FILE,
    ARM_VERDICT_FILE,
    SECTION_8_ARMS,
    ArmWindowLeftShortError,
    arm_status,
    compose_arm,
    fit_arm,
    read_arm_fit_record,
    read_arm_verdict,
    scan_arm_block,
    write_arm_verdict,
)
from gcpsig.controls.phase4_run import CLONE_VERDICT_FILE, load_run_calendar, plan_from_record
from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, unmoved

#: The refusals the library raises; each exits with its message and status 1.
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError)
#: The exit status of a step the Phase-1 hold refuses (the Phase-4 driver's).
ORDER_REFUSED = 3
#: The exit status of a step §8 refuses: the arm's removal leaves a scored window short, and the
#: refusal is recorded in the arm's directory (``ARM_REFUSAL_FILE``).
ARM_REFUSED = 4


def _start() -> str:
    """Return the commit the records will name, or exit if the code cannot vouch for a run."""
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _end_check(commit: str) -> None:
    """Refuse a record whose code moved since the step started (:func:`unmoved`)."""
    unmoved(commit, Path(__file__))


def cmd_fit(args: argparse.Namespace) -> int:
    """Check the arm's inputs, refit its scorer on the primary's draw, write the fit and record."""
    commit = _start()
    events, rejected = load_run_calendar(Path(args.calendar), synthetic_stand_in=False)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with fit_on_many_cores(args.workers) as pools:
        doc = fit_arm(
            args.arm,
            Path(args.archive),
            out,
            Path(args.primary_run),
            events,
            rejected,
            git_head=commit,
            clone_archive=Path(args.clone_archive) if args.clone_archive else None,
            phase1_verdict=Path(args.phase1_verdict) if args.phase1_verdict else None,
            before_record=lambda: _end_check(commit),
        )
    for pool in pools:
        print(pool.log())
    blocks = plan_from_record(doc).blocks()
    print(
        f"the {doc['arm']} arm fitted on {doc['n_holdout_signatures_fit']} of {doc['n_holdout']} "
        f"holdout windows, the primary's draw {doc['cache_key']}; {len(blocks)} scan blocks, array "
        f"indices 0-{len(blocks) - 1}"
    )
    return 0


def cmd_blocks(args: argparse.Namespace) -> int:
    """Print the scan array's table: index and chunks."""
    blocks = plan_from_record(read_arm_fit_record(Path(args.out))).blocks()
    for i, b in enumerate(blocks):
        print(f"{i:3d}  chunks {b.chunks[0].index}-{b.chunks[-1].index}")
    print(f"{len(blocks)} blocks, array indices 0-{len(blocks) - 1}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    """Scan one block's chunks not yet recorded, on the arm's fit and with its features."""
    commit = _start()
    by_day = windows_by_day(args.workers, phase4_arms) if args.read_by_day else None
    with by_day or contextlib.nullcontext() as reads:
        doc = scan_arm_block(
            Path(args.archive),
            Path(args.out),
            args.index,
            workers=args.workers,
            git_head=commit,
            before_record=lambda: _end_check(commit),
        )
    if reads is not None:
        print(reads.log())
    print(f"the {doc['arm']} arm, block {args.index}: scanned chunks {doc['chunks_scanned']}")
    return 0


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the arm's chunks beside the primary's verdict, write it once, and read it back."""
    commit = _start()
    out = Path(args.out)
    events, rejected = load_run_calendar(Path(args.calendar), synthetic_stand_in=False)
    clone_verdict = (
        None
        if args.clone_run is None
        else read_verdict_envelope(Path(args.clone_run) / CLONE_VERDICT_FILE)
    )
    result = compose_arm(out, events, rejected, git_head=commit, clone_verdict=clone_verdict)
    _end_check(commit)
    write_arm_verdict(result, out, git_commit=commit, notes=args.notes)
    try:
        reading = read_arm_verdict(read_verdict_envelope(out / ARM_VERDICT_FILE))
    except ValueError as exc:
        raise SystemExit(f"the arm's verdict was written and does not read: {exc}") from None
    print(
        f"wrote {out / ARM_VERDICT_FILE}: the {reading.arm} arm, §6.6 min-p = {reading.p_value:.6g} "
        f"(full {reading.full_p_value:.6g}, central {reading.central_p_value:.6g}; decides nothing, "
        f"read at {AGGREGATE_P_THRESHOLD} beside the primary's), Q = {reading.structure_q:.6g} "
        f"against {reading.structure_q_band}; beside the primary verdict "
        f"{reading.primary_verdict_sha256}"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print the arm's progress."""
    print(json.dumps(arm_status(Path(args.out)), indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--arm", required=True, choices=SECTION_8_ARMS)
    f.add_argument("--archive", required=True, help="the arm's archive")
    f.add_argument("--calendar", required=True, help="the pinned main-set calendar")
    f.add_argument("--out", required=True, help="the arm's directory, not the primary run's")
    f.add_argument("--primary-run", required=True, help="the primary Phase-4 run's directory")
    f.add_argument("--clone-archive", default=None, help="the main-set clone's cleaned archive")
    f.add_argument("--phase1-verdict", default=None, help="the verdict that released the primary")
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
    c.add_argument("--clone-run", default=None, help="the main-set clone's run directory")
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    t = sub.add_parser("status")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; the hold exits 3, §8's refusal 4, any other refusal 1."""
    args = _parser().parse_args(argv)
    run = Path(args.out) if args.fn in (cmd_fit, cmd_scan, cmd_compose) else None
    try:
        with stopped_for_good(run):
            return int(args.fn(args))
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except ArmWindowLeftShortError as refused:
        print(
            f"the arm's run is refused (§8): {refused}; recorded in {ARM_REFUSAL_FILE}",
            file=sys.stderr,
        )
        raise SystemExit(ARM_REFUSED) from None
    except _REFUSED as exc:
        raise SystemExit(f"refused: {type(exc).__name__}: {exc}") from None


if __name__ == "__main__":
    raise SystemExit(main())
