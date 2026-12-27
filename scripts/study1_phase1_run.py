r"""Run Study 1's Phase 1 after registration: fetch the §4.1 span, clean it, and run §11's checks.

Why this exists
---------------
The registry's ``s1-archive-span``: "Phase 1 has no driver. ``download_archive`` has no production
caller anywhere." This is the driver, one step per call. The steps and the order in which the
protocol lets each touch the archive are :mod:`gcpsig.acquisition.phase1_run`, tested there and in
``tests/acquisition/test_phase1_run_driver.py``; this is its command line, with the commit each
record names.

The order (the Lock-in clause), refused by machine before a step reads a byte:

- §11's check 1 (``check-published``) reads GCP's two published pages and no archive file, and
  "is run before this document is registered": no order holds it, and it runs in a draft;
- the tuning set's files after the registration commit R (``fetch --span tuning``,
  ``clean --span tuning``);
- the main set's files after the calibration commit K (``fetch --span main``, with the OSF update
  that filed K named);
- the main set's first read after K is its pseudorandom clone's build (the Phase-4 driver's
  ``clone`` step), so the whole span's cleaning (``clean --span archive``) refuses until that
  clone's cleaned archive is labelled built at this commit, or at one differing from it by the era
  freeze alone (``--clone-archive``), and the clone was drawn from exactly the main-set days the
  fetch manifest records as fetched. Those days are read from the clone's own label in its raw
  directory (the Phase-4 job's ``CLONE_RAW``) at the path recorded when it was built, so that
  directory is kept there, on this host, until the whole span is cleaned under both arms;
- §11's reproduction (``reproduce``) runs after K, on the whole span's cleaning, which waits for
  the clone (amendment 2026-11-29, eighth entry; its failure holds the real-archive Phases 3–5).
- §6.6's day-of-year diagnostic (``day-of-year``) runs after K and after the reproduction, held as
  the real runs of Phases 3–5 are (the Phase-1 hold, which ends on §11's three conditions:
  :mod:`gcpsig.acquisition.failure_disclosed`), on the cleaning the verdict names.

A refusal by the order, or by the hold, exits 3; any other refusal exits 1.

Steps
-----
- ``check-published``: §11's check 1 on the pinned registry and results-page snapshots, each
  refused unless it is the pinned one, before registration (review round 11, B3): GCP's published
  per-event values number 500 and compose to 7.310 within 0.002. Its record is written once under
  ``--out``, whether the check passes or fails, says whether the step ran before registration, and
  is read back; a record that does not read exits 1.
- ``fetch``: every day of the span not yet fetched, one request a day, each outcome appended to
  the raw directory's manifest (a fetched day with its sha256); resumable. Prints the span's
  completeness: which days are missing, and why. Runs on a login node (Atlas's compute nodes have
  no internet).
- ``clean``: the span's fetched files, each checked against its sha256, cleaned into a new, empty
  directory, with a record listing what was read and written. ``--arm error_list`` cleans the whole
  span a second time, into a directory of its own, under §8's error-list arm (GCP's list with the
  exclusions errors.html's prose states beyond it, amendment 2026-11-05, third entry), the archive
  the Phase-3 and Phase-5 drivers take as ``--error-list``; the default, ``primary``, is GCP's list
  alone.
- ``reproduce``: §11's two checks on the whole span's cleaned archive, the pinned registry and
  results-page snapshots, each event's window coverage reported; the verdict written once and
  read back. A verdict that does not read exits 1. The verdict names the error-list arm's cleaning
  (``--error-list``, made by ``clean --arm error_list`` before this step) beside the one the checks
  read, so the arm's runs are held to it as the primary's are; the checks do not read it.
- ``day-of-year``: §6.6's day-of-year diagnostic, "a label-free Phase-1 profile" of the archive
  by calendar date, reported alongside the headline and deciding nothing (the owner's decision of
  2026-12-06, ``docs/preregistration_design_notes.md`` fourth entry, item 1). It runs after K, at
  the reproduction's commit, on a reproduced verdict (``--phase1-verdict``, the Phase-1 hold, exit
  3 otherwise), and reads the whole span's primary cleaning, the one that verdict names
  (``--archive``), on the main set's days; A_W is K's ``day_of_year.fixed_date_unit``
  (``--registered``, the repository's own by default). Its record is written once under ``--out``,
  and the main-set outcome composer reads it beside §6.6.
- ``status``: the lock state, the fetch's completeness, the cleaning, the verdict. Reads no trial
  value.

``clean`` and ``day-of-year`` take ``--workers N``, the processes the registered functions are
called on (:mod:`gcpsig.controls.many_core_archive`): the files written are the same at any N.

Usage::

    python scripts/study1_phase1_run.py check-published --registry REG.html \
        --published RESULTS.html --out CHECK1_OUT
    python scripts/study1_phase1_run.py fetch --raw RAW --span tuning
    python scripts/study1_phase1_run.py clean --raw RAW --out TUNING_ARCHIVE --span tuning
    python scripts/study1_phase1_run.py fetch --raw RAW --span main --k-osf-update OSF_REF
    python scripts/study1_phase1_run.py clean --raw RAW --out ARCHIVE --span archive \
        --clone-archive CLONE_ARCHIVE
    python scripts/study1_phase1_run.py clean --raw RAW --out ERROR_LIST_ARCHIVE --span archive \
        --clone-archive CLONE_ARCHIVE --arm error_list
    python scripts/study1_phase1_run.py reproduce --archive ARCHIVE \
        --error-list ERROR_LIST_ARCHIVE --registry REG.html --published RESULTS.html --out OUT
    python scripts/study1_phase1_run.py day-of-year --archive ARCHIVE \
        --phase1-verdict OUT/phase1_reproduction.json --out OUT
    python scripts/study1_phase1_run.py status --raw RAW --archive ARCHIVE --out OUT

The cluster job is ``scripts/hpc/phase1/study1_phase1_run.pbs`` (``clean``, ``reproduce`` and
``day_of_year``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from gcpsig.acquisition.download import DEFAULT_RATE_LIMIT_BPS
from gcpsig.acquisition.failure_disclosed import released_with_the_failure_disclosed
from gcpsig.acquisition.phase1_run import (
    CHECK_PUBLISHED_FILE,
    CLEAN_ARMS,
    CLEAN_SPANS,
    DAY_OF_YEAR_FILE,
    FETCH_SPANS,
    VERDICT_FILE,
    ContactOrderError,
    LockState,
    check_published,
    clean_span,
    day_of_year_diagnostic,
    fetch_span,
    read_check_published,
    read_lock_state,
    read_phase1_verdict,
    reproduce,
    run_status,
)
from gcpsig.controls.days_left_out import listed_days_left_out, said
from gcpsig.controls.many_core_archive import phase1_on_many_cores
from gcpsig.controls.runners._verdict import read_verdict_envelope, start_state, unmoved
from gcpsig.registered import DEFAULT_REGISTERED_PATH

#: The repository this driver sits in, whose lock state each step reads.
_REPO = Path(__file__).resolve().parents[1]
#: The refusals the library raises other than by the order; each exits 1 with its message.
_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError)
#: The exit status of a step the contact order refuses.
ORDER_REFUSED = 3


def _start() -> tuple[str, LockState]:
    """Return the commit the records will name and the lock state, or exit if they cannot be read."""
    try:
        commit = start_state(Path(__file__))
        return commit, read_lock_state(_REPO, driver=Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _end_check(commit: str) -> None:
    """Refuse a record whose code moved since the step started (:func:`unmoved`)."""
    unmoved(commit, Path(__file__))


def _print_completeness(report: dict[str, Any]) -> None:
    print(json.dumps({k: v for k, v in report.items() if k != "missing"}, indent=1))
    for row in report["missing"]:
        print(f"  missing {row['day']}: {row['status']} -- {row['why']}")


def cmd_check_published(args: argparse.Namespace) -> int:
    """Run §11's check 1 on the two pinned snapshots, before registration; write its record once."""
    commit, state = _start()
    out = Path(args.out)
    check_published(
        Path(args.registry),
        Path(args.published),
        out,
        state=state,
        git_head=commit,
        notes=args.notes,
        before_record=lambda: _end_check(commit),
    )
    try:
        reading = read_check_published(read_verdict_envelope(out / CHECK_PUBLISHED_FILE))
    except ValueError as exc:
        raise SystemExit(f"the record was written and does not read: {exc}") from None
    print(
        f"wrote {out / CHECK_PUBLISHED_FILE}: check 1 passed={reading.passed} on {reading.count} "
        f"published values, composition {reading.composition}; run before registration: "
        f"{reading.before_registration}"
    )
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    """Fetch the span's days not yet fetched, and print its completeness."""
    commit, state = _start()
    report = fetch_span(
        Path(args.raw),
        args.span,
        state=state,
        git_head=commit,
        osf_k_update=args.k_osf_update,
        rate_limit_bps=args.rate_limit_bps,
        before_record=lambda: _end_check(commit),
    )
    _print_completeness(report)
    return 0


def cmd_clean(args: argparse.Namespace) -> int:
    """Clean the span's fetched files into a new directory, with its record."""
    commit, state = _start()
    with listed_days_left_out() as left, phase1_on_many_cores(args.workers) as pools:
        record = clean_span(
            Path(args.raw),
            Path(args.out),
            args.span,
            state=state,
            git_head=commit,
            clone_archive=Path(args.clone_archive) if args.clone_archive else None,
            before_record=lambda: _end_check(commit),
            arm=args.arm,
        )
    for pool in pools:
        print(pool.log())
    print(said(left))
    print(
        f"cleaned {len(record['raw_sha256'])} daily files of the {record['span']} span "
        f"({record['first_day']} to {record['last_day']}) under the {record['arm']} arm's list "
        f"into {args.out}: "
        f"{len(record['parquet_sha256'])} parquet files; {record['out_of_bound_disclosure']}; "
        f"{record['counts']['leap_seconds_dropped']} leap-second records dropped"
    )
    return 0


def cmd_reproduce(args: argparse.Namespace) -> int:
    """Run §11's two checks, write the verdict once, and read it back."""
    commit, state = _start()
    out = Path(args.out)
    reproduce(
        Path(args.archive),
        Path(args.registry),
        Path(args.published),
        out,
        error_list_archive=Path(args.error_list),
        state=state,
        git_head=commit,
        notes=args.notes,
        before_record=lambda: _end_check(commit),
    )
    try:
        reading = read_phase1_verdict(read_verdict_envelope(out / VERDICT_FILE))
    except ValueError as exc:
        raise SystemExit(f"the verdict was written and does not read: {exc}") from None
    print(
        f"wrote {out / VERDICT_FILE}: reproduced={reading.reproduced} (check 1 "
        f"{reading.published_record_passed}, check 2 {reading.pipeline_passed}); "
        f"{reading.n_compared} events compared, {reading.n_left_out} left out; compared on part "
        f"of their registered window: {list(reading.partly_covered_compared)}"
    )
    return 0


def cmd_day_of_year(args: argparse.Namespace) -> int:
    """Run §6.6's day-of-year diagnostic on the released whole-span cleaning; write its record."""
    commit, state = _start()
    out = Path(args.out)
    with released_with_the_failure_disclosed(), phase1_on_many_cores(args.workers) as pools:
        result = day_of_year_diagnostic(
            Path(args.archive),
            out,
            phase1_verdict=Path(args.phase1_verdict),
            registered_path=Path(args.registered),
            state=state,
            git_head=commit,
            notes=args.notes,
            before_record=lambda: _end_check(commit),
        )
    for pool in pools:
        print(pool.log())
    departure = result.departure
    print(
        f"wrote {out / DAY_OF_YEAR_FILE}: the window's departure {departure['estimate']:.4g} "
        f"fixed-date units, 95% interval {departure['interval']}, read {departure['readings']} "
        f"(deciding nothing, §6.6); {departure['window_days']} window days against "
        f"{departure['baseline_days']}; {len(result.days_unreported)} main-set days unreported"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print what is recorded."""
    try:
        state: LockState | None = read_lock_state(_REPO, driver=Path(__file__))
    except RuntimeError:
        state = None
    with listed_days_left_out():
        status = run_status(
            raw_dir=Path(args.raw) if args.raw else None,
            archive_dir=Path(args.archive) if args.archive else None,
            out_dir=Path(args.out) if args.out else None,
            state=state,
        )
    print(json.dumps(status, indent=1, default=str))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check-published")
    p.add_argument("--registry", required=True, help="the pinned pred_formal.html snapshot")
    p.add_argument("--published", required=True, help="the pinned results.html snapshot")
    p.add_argument("--out", required=True, help="where its record is written, once")
    p.add_argument("--notes", default="")
    p.set_defaults(fn=cmd_check_published)
    f = sub.add_parser("fetch")
    f.add_argument("--raw", required=True, help="the raw directory: daily files and the manifest")
    f.add_argument("--span", required=True, choices=FETCH_SPANS)
    f.add_argument(
        "--k-osf-update",
        default=None,
        help="the main set's: the OSF update that filed K's hash (recorded, not verified)",
    )
    f.add_argument("--rate-limit-bps", type=int, default=DEFAULT_RATE_LIMIT_BPS)
    f.set_defaults(fn=cmd_fetch)
    c = sub.add_parser("clean")
    c.add_argument("--raw", required=True)
    c.add_argument("--out", required=True, help="a new or empty directory")
    c.add_argument("--span", required=True, choices=CLEAN_SPANS)
    c.add_argument(
        "--clone-archive",
        default=None,
        help=(
            "the whole span's: the main-set clone's cleaned archive, built at this commit from the "
            "main set as fetched, its raw directory still where it was built"
        ),
    )
    c.add_argument(
        "--arm",
        default="primary",
        choices=tuple(CLEAN_ARMS),
        help="the error list: GCP's alone (primary), or §8's error-list arm (the whole span only)",
    )
    c.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to clean the years on; the files are the same at any",
    )
    c.set_defaults(fn=cmd_clean)
    r = sub.add_parser("reproduce")
    r.add_argument("--archive", required=True, help="the whole span's cleaned archive")
    r.add_argument(
        "--error-list",
        required=True,
        help="the whole span's cleaning under §8's error-list arm (clean --arm error_list), named "
        "in the verdict beside the archive the checks read",
    )
    r.add_argument("--registry", required=True, help="the pinned pred_formal.html snapshot")
    r.add_argument("--published", required=True, help="the pinned results.html snapshot")
    r.add_argument("--out", required=True)
    r.add_argument("--notes", default="")
    r.set_defaults(fn=cmd_reproduce)
    d = sub.add_parser("day-of-year")
    d.add_argument(
        "--archive", required=True, help="the whole span's primary cleaning, the verdict's"
    )
    d.add_argument(
        "--phase1-verdict",
        required=True,
        help="the reproduced Phase-1 verdict (reproduce's), which releases the step and names the "
        "cleaning it reads",
    )
    d.add_argument("--out", required=True, help="where its record is written, once")
    d.add_argument(
        "--registered",
        default=str(DEFAULT_REGISTERED_PATH),
        help="K's configs/registered.yaml, whose day_of_year.fixed_date_unit is A_W",
    )
    d.add_argument("--notes", default="")
    d.add_argument(
        "--workers",
        type=int,
        default=1,
        help="processes to read the days on; the record is the same at any",
    )
    d.set_defaults(fn=cmd_day_of_year)
    s = sub.add_parser("status")
    s.add_argument("--raw", default=None)
    s.add_argument("--archive", default=None)
    s.add_argument("--out", default=None)
    s.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step: an order or hold refusal exits 3, any other refusal 1."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except ContactOrderError as exc:
        print(f"refused by the contact order: {exc}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except _REFUSED as exc:
        raise SystemExit(f"refused: {type(exc).__name__}: {exc}") from None


if __name__ == "__main__":
    raise SystemExit(main())
