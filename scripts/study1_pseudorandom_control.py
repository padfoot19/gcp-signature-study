r"""Run §6.8.1's pseudorandom control at lock: 200 clones of the tuning archive, and their verdict.

Why this exists
---------------
The lock-in gate reads §6.8.1 from a verdict whose two split-level arms it re-derives from the
stored replicates (:mod:`gcpsig.controls.runners.null_control_verdict`), and nothing wrote one: the
replicate was built (:func:`gcpsig.controls.runners.pseudorandom_substrate.pseudorandom_replicate`,
a clone of the tuning-span archive drawn for the replicate, cleaned as the archive is, Test A and
Phase 5 on the tuning set under both rules), and no driver called it. This is its command line,
the twin of ``scripts/study1_shuffled_event_control.py``, with the commit every record names. It
runs after the registration commit R, from a clone pinned at R, after the event-set calibration
has selected c and before K.

Steps
-----
- ``plan --event-set-verdict FILE --registry FILE --raw DIR --tuning-archive DIR --out DIR
  --real``: the run's c (the event-set verdict's §9.1 selection), the registry (a real run's must
  be the pinned snapshot, :data:`gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`), the
  directory of the tuning span's raw daily files, from which each replicate's clone is drawn, and
  a real run's Phase-1 cleaning of the tuning set, which vouches for those files, written once to
  ``DIR/plan.json``. It reads no archive file. ``--synthetic-stand-in`` plans a dry run on a
  synthetic archive in the raw format instead; only a dry run may take ``--provisional``
  (c = 0.5), a narrower span (``--first``, ``--last``), or fewer permutations or Phase-5 null
  draws with an ``--exploratory-reason``. The gate refuses a dry run's verdict.
- ``run --task K --tasks N --out DIR``: the replicates r with r mod N = K not yet recorded, each
  read by ``pseudorandom_replicate`` and written once to ``DIR/replicates/<r>.json`` as
  ``{"git_commit", "plan_sha256", "contact", "record"}``
  (:mod:`gcpsig.controls.runners.null_control_records`). Resumable. ``--pilot M`` reads only the first M of them, for a timing pilot. Each replicate's
  clone and its cleaned copy are written under a directory of their own in ``--work`` (the
  system's temporary directory by default) and removed when the replicate is read.
- ``compose --out DIR``: every replicate's record at this commit, composed by
  :func:`gcpsig.controls.runners.null_control_verdict.compose_null_control`; the verdict written
  once to ``DIR/pseudorandom.json`` and read back as the gate re-derives it.
- ``status --out DIR``: the replicates recorded.

**The order.** A real run reads the tuning set's files, which the Lock-in clause allows only after
R: before its first replicate reads them, its run step refuses, exiting 3, unless the
pre-registration records R, the step's commit contains it, and ``src/`` and this driver are R's
(:func:`gcpsig.acquisition.phase1_run.require_contact`). It then clones only Phase 1's tuning-set
files: the raw files must be the ones Phase 1's cleaning of the tuning set read (``--tuning-archive``
at the plan), by that cleaning's record and the fetch manifest (:func:`admit_tuning_files`), exiting
1 otherwise. The Phase-1 hold does not apply: it holds the main set's analyses (amendment
2026-11-29, eighth entry). A dry run takes none of these.

**A replicate's seeds** are ``pseudorandom_replicate``'s: the clone's draws on RNG_SEED, the
clone's stream and the replicate (:func:`gcpsig.controls.pseudorandom_clone.clone_archive`), and
its matching and tests on RNG_SEED, streams 6_811 to 6_814 and the replicate, so a replicate is
the same whichever task reads it, and the run is the same however it is split.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`,
:func:`~gcpsig.controls.runners._verdict.unmoved`). Any other refusal exits 1.

The job is ``scripts/hpc/lockin/study1_pseudorandom_control.pbs``, pinned at R.

Usage::

    python scripts/study1_pseudorandom_control.py plan --event-set-verdict V --registry R \
        --raw DIR --tuning-archive TUNING --out OUT --real
    python scripts/study1_pseudorandom_control.py run --task 0 --tasks 4 --workers 50 --out OUT
    python scripts/study1_pseudorandom_control.py compose --out OUT

References
----------
- ``docs/pre_registration.md`` §6.8 item 1, Appendix A ("§6.8.1 substrate", "Phase-6 null-control
  replicates").
- ``docs/amendments.md`` 2026-11-10 (fifth entry); 2026-11-26 (fourth entry); 2026-11-29 (eighth
  entry).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import shutil
import sys
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import gcpsig.controls.runners.null_control_records as store
import gcpsig.controls.runners.pseudorandom_substrate as ps
from gcpsig.acquisition.phase1_run import (
    REGISTRY_SNAPSHOT_SHA256,
    Contact,
    ContactOrderError,
    read_clean_record,
    read_lock_state,
    read_manifest,
    require_contact,
)
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.config import TUNING_SET
from gcpsig.controls.phase4_scan_run import write_exclusive

# The clone builder's own listing of a raw directory, so the files checked are the files it clones.
from gcpsig.controls.pseudorandom_clone import _source_files as clone_sources
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.null_control_verdict import (
    compose_null_control,
    null_control_verdict_failures,
)
from gcpsig.controls.runners.null_stream import (
    NULL_CONTROL_REPLICATE_FLOOR,
    PSEUDORANDOM_CONTROL_ID,
)
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.phase5 import NULL_DRAWS, require_null_draws
from gcpsig.supervised.phase3.run import HEADLINE_T

_REPO = Path(__file__).resolve().parents[1]
#: The event-set verdict's control id, read for the selected c. Typed here, not imported from
#: ``event_set_calibration``, which reaches ``gcpsig.controls.anchor``: this driver reads the real
#: tuning archive, so §7.8-D3's quarantine keeps it off the anchor
#: (``tests/controls/test_anchor_quarantine.py``). A test pins it to the calibration's own id.
EVENT_SET_CONTROL_ID = "§6.8.7+§9.1+§9.2 (event-set)"
PLAN_FILE = store.PLAN_FILE
#: The file the gate reads §6.8.1 from (``tests/controls/runners/test_aggregator.py``'s directory).
VERDICT_FILE = "pseudorandom.json"
RECORDS = "replicates"
#: §6.8's floor, the count Appendix A registers.
REPLICATES = NULL_CONTROL_REPLICATE_FLOOR
#: A dry run's c before the event-set verdict exists.
PROVISIONAL_C = 0.5
#: The exit of a refusal by the Lock-in clause's order, as the Phase-1 and Phase-5 drivers exit.
ORDER_REFUSED = 3
REAL, STAND_IN = "real", "synthetic_stand_in"

_REFUSED = (ValueError, TypeError, FileExistsError, FileNotFoundError, RuntimeError, KeyError)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def n_tuning_events(registry: EventRegistry) -> int:
    """Return the tuning set's planned events at the headline T (§4.3, §5.1), the replicate's.

    A window two events register identically is one of them, read once (§4.2; the owner's
    decision of 2026-12-08, item 25 (a)): 41 on the pinned registry, #44 read through #43.
    """
    return len(plan_event_windows(registry, durations=LOCKED_DURATIONS).of("tuning", HEADLINE_T))


def tuning_window_sharing(registry: EventRegistry) -> dict[str, Any]:
    """Return what the run states of the tuning set's shared windows at the headline T.

    Each event read once through an earlier one registering the same windows, and each pair of
    windows partly overlapping (:meth:`gcpsig.eventset.plan.EventWindowPlan.window_sharing`; §4.2,
    the owner's decision of 2026-12-08, item 25 (a)). The plan and the verdict's echo carry it.
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    return plan.window_sharing("tuning", (HEADLINE_T,))


def _plan(out: Path) -> dict[str, Any]:
    plan = json.loads((out / PLAN_FILE).read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("control_id") != PSEUDORANDOM_CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a §6.8.1 plan")
    return plan


def _registry(plan: dict[str, Any]) -> EventRegistry:
    path = Path(plan["registry"])
    if _sha256(path) != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    registry = load_event_registry(path)
    if n_tuning_events(registry) != plan["n_events"]:
        raise ValueError(f"{path} no longer gives the plan's {plan['n_events']} tuning events")
    return registry


def _span(plan: dict[str, Any]) -> tuple[date, date]:
    return date.fromisoformat(plan["first"]), date.fromisoformat(plan["last"])


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's c, registry, raw archive, span and counts, once; read no archive file."""
    out = Path(args.out)
    kind = REAL if args.real else STAND_IN
    narrowed = args.first is not None or args.last is not None
    fewer = args.permutations is not None or args.null_draws is not None
    if kind == REAL and (args.provisional or narrowed or fewer or args.exploratory_reason):
        raise ValueError(
            "a real run reads the whole tuning span at the event-set verdict's c, B = 10,000 and "
            "the registered null draws; only a dry run may change them"
        )
    first = date.fromisoformat(args.first) if args.first else TUNING_SET[0]
    last = date.fromisoformat(args.last) if args.last else TUNING_SET[1]
    if not TUNING_SET[0] <= first <= last <= TUNING_SET[1]:
        raise ValueError(f"the span {first} .. {last} is not inside the tuning set {TUNING_SET}")
    n_permutations = B_PREREG if args.permutations is None else int(args.permutations)
    null_draws = NULL_DRAWS if args.null_draws is None else int(args.null_draws)
    reason = args.exploratory_reason
    require_prereg_permutations(
        n_permutations, context="§6.8.1's lock-in run", exploratory_reason=reason
    )
    require_null_draws(null_draws, context="§6.8.1's lock-in run", exploratory_reason=reason)
    if args.provisional:
        c_phi, basis = PROVISIONAL_C, "provisional (a dry run)"
    else:
        envelope = read_verdict_envelope(Path(args.event_set_verdict))
        if envelope.get("control_id") != EVENT_SET_CONTROL_ID:
            raise ValueError(f"{args.event_set_verdict} is not the event-set verdict")
        c_phi = float(envelope["result"]["selection"]["selected_c"])
        basis = f"the event-set verdict {Path(args.event_set_verdict).resolve()}"
    registry_path = Path(args.registry).resolve()
    if kind == REAL and _sha256(registry_path) != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(f"{registry_path} is not the pinned registry snapshot")
    if kind == REAL and not args.tuning_archive:
        raise ValueError(
            "a real run's raw files are Phase 1's fetch of the tuning set, read through Phase 1's "
            "cleaning of it; name that cleaning (--tuning-archive)"
        )
    registry = load_event_registry(registry_path)
    n_events = n_tuning_events(registry)
    plan = {
        "control_id": PSEUDORANDOM_CONTROL_ID,
        "kind": kind,
        "c_phi": c_phi,
        "basis": basis,
        "registry": str(registry_path),
        "registry_sha256": _sha256(registry_path),
        "raw": str(Path(args.raw).resolve()),
        "tuning_archive": (
            str(Path(args.tuning_archive).resolve()) if args.tuning_archive else None
        ),
        "first": first.isoformat(),
        "last": last.isoformat(),
        "replicates": REPLICATES,
        "n_events": n_events,
        "window_sharing": tuning_window_sharing(registry),
        "n_permutations": n_permutations,
        "phase5_null_draws": null_draws,
        "exploratory_reason": reason,
    }
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(out / PLAN_FILE, (json.dumps(plan, indent=2) + "\n").encode("utf-8"))
    print(f"planned a {kind} run at c = {c_phi}: {n_events} tuning events, {REPLICATES} replicates")
    return 0


def admit_tuning_contact() -> dict[str, Any]:
    """Refuse a real run's first read of the tuning set unless the Lock-in clause allows it.

    Returns the lock state the run was admitted under, which every record carries.

    Raises
    ------
    ContactOrderError
        If the pre-registration records no R, the step's commit does not contain it, or ``src/``
        or this driver are not R's.
    """
    state = read_lock_state(_REPO, driver=Path(__file__))
    require_contact(state, Contact.TUNING)
    return state.as_record()


def admit_tuning_files(plan: dict[str, Any], commit: str) -> None:
    """Refuse a real run's raw directory unless its tuning-span files are Phase 1's, as cleaned.

    Phase 1's cleaning of the tuning set is read by its record
    (:func:`gcpsig.acquisition.phase1_run.read_clean_record`: complete, of the tuning span and the
    primary arm, under §4.2's list as it stands, made at this commit, its parquet the parquet it
    lists). The daily files the clone builder would clone from the raw directory, listed as it
    lists them, must then be exactly the files that cleaning read, by day and sha256, and the
    fetch manifest in the raw directory must still record each as fetched with that sha256. So a
    directory Phase 1 did not fetch, a day missing or added, or a file changed since, is refused
    before the first clone (review round 11, O-S2 = F-S-C).

    Raises
    ------
    ValueError
        As :func:`~gcpsig.acquisition.phase1_run.read_clean_record` refuses, or if the raw files
        are not the cleaning's or the manifest's.
    """
    record = read_clean_record(Path(plan["tuning_archive"]), span="tuning", git_head=commit)
    raw = Path(plan["raw"])
    first, last = _span(plan)
    listed = {day.isoformat(): _sha256(path) for day, path in clone_sources(raw, first, last)}
    if listed != record.get("raw_sha256"):
        raise ValueError(
            f"the tuning-span daily files in {raw} are not the ones Phase 1's cleaning of the "
            f"tuning set read ({plan['tuning_archive']}), by day and sha256"
        )
    manifest = read_manifest(raw)
    recorded = {
        day.isoformat(): rec.sha256
        for day, rec in manifest.items()
        if rec.status == "fetched" and first <= day <= last
    }
    if listed != recorded:
        raise ValueError(f"the tuning-span daily files in {raw} are not its fetch manifest's")


_WORKER: dict[str, Any] = {}


def _one(replicate: int) -> dict[str, Any]:
    w = _WORKER
    plan = w["plan"]
    first, last = _span(plan)
    # A directory of this attempt's own: a replicate killed mid-read leaves one behind, and no
    # later attempt, in this task or another, can then find its clone's directories taken.
    work = Path(tempfile.mkdtemp(prefix=f"s681-r{replicate:03d}-", dir=w["work"]))
    try:
        result = ps.pseudorandom_replicate(
            plan["raw"],
            work,
            w["registry"],
            replicate=replicate,
            c_phi=float(plan["c_phi"]),
            n_permutations=int(plan["n_permutations"]),
            first_day=first,
            last_day=last,
            exploratory_reason=plan["exploratory_reason"],
            phase5_null_draws=int(plan["phase5_null_draws"]),
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return asdict(result)


def cmd_run(args: argparse.Namespace) -> int:
    """Read this task's replicates not yet recorded at this commit."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    if not 0 <= args.task < args.tasks:
        raise ValueError(f"--task {args.task} is outside 0 .. {args.tasks - 1}")
    mine = [r for r in range(int(plan["replicates"])) if r % args.tasks == args.task]
    todo = [r for r in mine if not store.recorded(out, RECORDS, r, commit)]
    if args.pilot is not None:
        todo = todo[: args.pilot]
    print(
        f"task {args.task} of {args.tasks}: {len(mine) - len(todo)} recorded, {len(todo)} to read"
    )
    if not todo:
        return 0
    contact = None
    if plan["kind"] == REAL:
        try:
            contact = admit_tuning_contact()
        except ContactOrderError as refused:
            print(f"refused by the Lock-in clause's order: {refused}", file=sys.stderr)
            raise SystemExit(ORDER_REFUSED) from None
        admit_tuning_files(plan, commit)
    work = Path(args.work) if args.work else Path(tempfile.gettempdir())
    work.mkdir(parents=True, exist_ok=True)
    _WORKER.update(plan=plan, registry=_registry(plan), work=work)
    started = time.monotonic()

    def write(record: dict[str, Any]) -> None:
        store.write_record(
            out,
            RECORDS,
            record,
            commit=commit,
            contact=contact,
            unmoved=lambda: unmoved(commit, Path(__file__)),
        )
        elapsed = time.monotonic() - started
        print(f"replicate {record['replicate']}: recorded at {elapsed:.0f} s", flush=True)

    if args.workers <= 1:
        for r in todo:
            write(_one(r))
    else:
        context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(max_workers=args.workers, mp_context=context) as pool:
            futures = [pool.submit(_one, r) for r in todo]
            for future in as_completed(futures):
                write(future.result())
    return 0


def read_records(out: Path, plan: dict[str, Any], commit: str) -> list[ps.SubstrateReplicate]:
    """Return every replicate's record at ``commit``, in replicate order.

    Raises
    ------
    ValueError
        As :func:`gcpsig.controls.runners.null_control_records.read_records` raises.
    """
    records = store.read_records(out, RECORDS, int(plan["replicates"]), commit)
    return [ps.SubstrateReplicate(**record) for record in records]


def lock_in_echo(plan: dict[str, Any]) -> dict[str, Any]:
    """Return the verdict's echo: the registered construction, with what this run read."""
    echo = ps.lock_in_echo(c_phi=float(plan["c_phi"]))
    first, last = _span(plan)
    echo.update(
        synthetic_stand_in=plan["kind"] != REAL,
        B=int(plan["n_permutations"]),
        phase5_null_draws=int(plan["phase5_null_draws"]),
        n_events=int(plan["n_events"]),
        window_sharing=plan["window_sharing"],
        registry_sha256=plan["registry_sha256"],
        span={"start": first.isoformat(), "end": last.isoformat()},
    )
    if plan["exploratory_reason"]:
        echo["exploratory_reason"] = plan["exploratory_reason"]
    return echo


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every replicate into the verdict, write it once, and read it back as the gate does."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    verdict = compose_null_control(read_records(out, plan, commit), config_echo=lock_in_echo(plan))
    unmoved(commit, Path(__file__))
    path = out / VERDICT_FILE
    write_verdict(
        verdict, path, control_id=PSEUDORANDOM_CONTROL_ID, notes=args.notes, git_commit=commit
    )
    failures = null_control_verdict_failures(
        read_verdict_envelope(path), control_id=PSEUDORANDOM_CONTROL_ID
    )
    if failures:
        print("the verdict does not read back: " + "; ".join(failures), file=sys.stderr)
        return 1
    print(
        f"wrote {path}: Test-A arm {'passes' if verdict.passed else 'FAILS'}, "
        f"Phase-5 arm {'passes' if verdict.phase5_passed else 'FAILS'} ({plan['kind']})"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print how many replicates are recorded, by commit."""
    out = Path(args.out)
    plan = _plan(out)
    commits = store.recorded_by_commit(out, RECORDS, int(plan["replicates"]))
    print(json.dumps({"kind": plan["kind"], "replicates": plan["replicates"], "recorded": commits}))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--event-set-verdict")
    source.add_argument("--provisional", action="store_true")
    kind = p.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the tuning archive, after R")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    p.add_argument("--registry", required=True)
    p.add_argument("--raw", required=True, help="the tuning span's raw daily files")
    p.add_argument(
        "--tuning-archive",
        default=None,
        help="a real run's: Phase 1's cleaning of the tuning set, whose record vouches for --raw",
    )
    p.add_argument("--out", required=True)
    p.add_argument("--first", default=None)
    p.add_argument("--last", default=None)
    p.add_argument("--permutations", type=int, default=None)
    p.add_argument("--null-draws", type=int, default=None)
    p.add_argument("--exploratory-reason", default=None)
    p.set_defaults(fn=cmd_plan)
    r = sub.add_parser("run")
    r.add_argument("--task", type=int, default=0)
    r.add_argument("--tasks", type=int, default=1)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--pilot", type=int, default=None)
    r.add_argument("--work", default=None, help="where clones are drawn; the temporary directory")
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("compose")
    c.add_argument("--out", required=True)
    c.add_argument("--notes", default="")
    c.set_defaults(fn=cmd_compose)
    t = sub.add_parser("status")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; the Lock-in clause's refusal exits 3, any other 1."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
