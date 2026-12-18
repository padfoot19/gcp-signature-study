r"""Run §6.8.2's shuffled-event control at lock: 200 placements of the tuning events, and their verdict.

Why this exists
---------------
The lock-in gate reads §6.8.2 from a verdict whose two split-level arms it re-derives from the
stored replicates (:mod:`gcpsig.controls.runners.null_control_verdict`), and nothing wrote one on
the tuning archive. Amendment 2026-11-29 (tenth entry) specified the replicate: one placement of
the tuning set's planned events at new dates within the tuning span, time of day kept, read through
production (:func:`gcpsig.controls.runners.shuffled_event.read_placement`), and the 200 placements
re-read the one tuning archive. This is its command line, with the commit every record names. It
runs after the registration commit R, from a clone pinned at R, after the event-set calibration
has selected c and before K.

Steps
-----
- ``plan --event-set-verdict FILE --registry FILE --processed DIR --out DIR --real``: the run's c
  (the event-set verdict's §9.1 selection), the registry (a real run's must be the pinned snapshot,
  :data:`gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`), the tuning archive's directory and the
  tuning set's planned events at the headline T, written once to ``DIR/plan.json``. It reads no
  archive file. ``--synthetic-stand-in`` plans a dry run on a synthetic archive in production's
  format instead; only a dry run may take ``--provisional`` (c = 0.5), a narrower span
  (``--first``, ``--last``), or fewer permutations or Phase-5 null draws with an
  ``--exploratory-reason``. The gate refuses a dry run's verdict.
- ``run --task K --tasks N --out DIR``: the placements p with p mod N = K not yet recorded, each
  read through production and written once to ``DIR/placements/<p>.json`` as
  ``{"git_commit", "record"}``. Resumable. ``--pilot M`` reads only the first M of them, for a
  timing pilot. A placement that fails does not stop the others: each that finishes is recorded,
  and the step then exits with the first failure, by placement (amendment 2026-12-18, first
  entry; before it, one failure discarded every placement still being read).
- ``compose --out DIR``: every placement's record at this commit, composed by
  :func:`gcpsig.controls.runners.null_control_verdict.compose_null_control`; the verdict written
  once to ``DIR/shuffled_event.json`` and read back as the gate re-derives it.
- ``status --out DIR``: the placements recorded.

**The order.** A real run reads the tuning set's trial values, which the Lock-in clause allows only
after R: before it builds the archive's index its run step refuses, exiting 3, unless the
pre-registration records R, the step's commit contains it, and ``src/`` and this driver are R's
(:func:`gcpsig.acquisition.phase1_run.require_contact`). It then reads the tuning archive only as
Phase 1's cleaning of the tuning set, by that cleaning's record (:func:`admit_tuning_archive`),
exiting 1 otherwise. The Phase-1 hold does not apply: it holds the main set's analyses (amendment
2026-11-29, eighth entry). A dry run takes none of these.

**A placement's seeds** are :func:`gcpsig.controls.runners.shuffled_event.lock_in_seeds`: RNG_SEED,
stream 6_821, the placement and each draw's code, so a placement is the same whichever task reads
it, and the run is the same however it is split.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`,
:func:`~gcpsig.controls.runners._verdict.unmoved`). Any other refusal exits 1.

The job is ``scripts/hpc/lockin/study1_shuffled_event_control.pbs``, pinned at R.

Usage::

    python scripts/study1_shuffled_event_control.py plan --event-set-verdict V --registry R \
        --processed DIR --out OUT --real
    python scripts/study1_shuffled_event_control.py run --task 0 --tasks 4 --workers 50 --out OUT
    python scripts/study1_shuffled_event_control.py compose --out OUT

References
----------
- ``docs/pre_registration.md`` §6.8 item 2, Appendix A ("Phase-6 null-control replicates").
- ``docs/amendments.md`` 2026-12-18 (first entry): a placement that cannot hold every event is drawn
  again (:func:`gcpsig.controls.runners.shuffled_event.read_placement`), and a failed placement no
  longer discards the task's others.
- ``docs/phase6_diagnostics.md`` 2026-12-18: the run that stopped, and why.
- ``docs/amendments.md`` 2026-11-26 (fourth entry); 2026-11-29 (eighth and tenth entries).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import gcpsig.controls.runners.null_control_records as store
import gcpsig.controls.runners.shuffled_event as se
from gcpsig.acquisition.phase1_run import (
    REGISTRY_SNAPSHOT_SHA256,
    Contact,
    ContactOrderError,
    read_clean_record,
    read_lock_state,
    require_contact,
)
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.config import TUNING_SET
from gcpsig.controls.phase4_scan_run import write_exclusive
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
    SHUFFLED_EVENT_CONTROL_ID,
)
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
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
VERDICT_FILE = "shuffled_event.json"
RECORDS = "placements"
#: §6.8's floor, the count Appendix A registers.
PLACEMENTS = NULL_CONTROL_REPLICATE_FLOOR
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


def tuning_plan(registry: EventRegistry) -> list[PlannedWindow]:
    """Return the tuning set's planned events at the headline T, in registry order (§4.3, §5.1).

    A window two events register identically is one of them, read once (§4.2; the owner's
    decision of 2026-12-08, item 25 (a)), so it is placed once: 41 on the pinned registry, #44 read
    through #43. Until then #44 was placed beside #43, redrawn off it as a collision.
    """
    return list(plan_event_windows(registry, durations=LOCKED_DURATIONS).of("tuning", HEADLINE_T))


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
    if not isinstance(plan, dict) or plan.get("control_id") != SHUFFLED_EVENT_CONTROL_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a §6.8.2 plan")
    return plan


def _registry(plan: dict[str, Any]) -> tuple[EventRegistry, list[PlannedWindow]]:
    path = Path(plan["registry"])
    if _sha256(path) != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    registry = load_event_registry(path)
    planned = tuning_plan(registry)
    if len(planned) != plan["n_events"]:
        raise ValueError(f"{path} no longer gives the plan's {plan['n_events']} tuning events")
    return registry, planned


def _span(plan: dict[str, Any]) -> tuple[date, date]:
    return date.fromisoformat(plan["first"]), date.fromisoformat(plan["last"])


def record_path(out: Path, placement: int) -> Path:
    """Return where placement ``placement``'s record is written."""
    return store.record_path(out, RECORDS, placement)


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's c, registry, archive, span and counts, once; read no archive file."""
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
        n_permutations, context="§6.8.2's lock-in run", exploratory_reason=reason
    )
    require_null_draws(null_draws, context="§6.8.2's lock-in run", exploratory_reason=reason)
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
    registry = load_event_registry(registry_path)
    planned = tuning_plan(registry)
    plan = {
        "control_id": SHUFFLED_EVENT_CONTROL_ID,
        "kind": kind,
        "c_phi": c_phi,
        "basis": basis,
        "registry": str(registry_path),
        "registry_sha256": _sha256(registry_path),
        "processed": str(Path(args.processed).resolve()),
        "first": first.isoformat(),
        "last": last.isoformat(),
        "placements": PLACEMENTS,
        "n_events": len(planned),
        "window_sharing": tuning_window_sharing(registry),
        "n_permutations": n_permutations,
        "phase5_null_draws": null_draws,
        "exploratory_reason": reason,
    }
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(out / PLAN_FILE, (json.dumps(plan, indent=2) + "\n").encode("utf-8"))
    print(
        f"planned a {kind} run at c = {c_phi}: {len(planned)} tuning events, {PLACEMENTS} placements"
    )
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


def admit_tuning_archive(plan: dict[str, Any], commit: str) -> None:
    """Refuse a real run's tuning archive unless it is Phase 1's cleaning of the tuning set.

    The directory the plan names must hold Phase 1's record of its cleaning
    (:func:`gcpsig.acquisition.phase1_run.read_clean_record`): complete, of the tuning span and
    the primary arm, under §4.2's list as it stands, made at this commit (the run and Phase 1's
    cleaning are both pinned at R), its parquet the parquet the record lists. So a directory Phase
    1 did not make, or a cleaning of another span, list or commit, is refused before the first
    read (review round 11, O-S2 = F-S-C).

    Raises
    ------
    ValueError
        As :func:`~gcpsig.acquisition.phase1_run.read_clean_record` refuses.
    """
    read_clean_record(Path(plan["processed"]), span="tuning", git_head=commit)


_WORKER: dict[str, Any] = {}


def _one(placement: int) -> dict[str, Any]:
    w = _WORKER
    plan = w["plan"]
    first, last = _span(plan)
    replicate = se.read_placement(
        w["registry"],
        w["planned"],
        index=w["index"],
        processed_dir=plan["processed"],
        seed_of=se.lock_in_seeds(placement),
        c_phi=float(plan["c_phi"]),
        replicate=placement,
        n_permutations=int(plan["n_permutations"]),
        exploratory_reason=plan["exploratory_reason"],
        phase5_null_draws=int(plan["phase5_null_draws"]),
        first_day=first,
        last_day=last,
    )
    return asdict(replicate)


def cmd_run(args: argparse.Namespace) -> int:
    """Read this task's placements not yet recorded at this commit.

    Every placement is read; each that finishes is recorded as it finishes. If any failed, the
    first by placement is raised after the rest are recorded, so a resumed run reads only those
    (amendment 2026-12-18, first entry). A record that cannot be written stops the step at once.
    """
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    if not 0 <= args.task < args.tasks:
        raise ValueError(f"--task {args.task} is outside 0 .. {args.tasks - 1}")
    mine = [p for p in range(int(plan["placements"])) if p % args.tasks == args.task]
    todo = [p for p in mine if not store.recorded(out, RECORDS, p, commit)]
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
        admit_tuning_archive(plan, commit)
    registry, planned = _registry(plan)
    first, last = _span(plan)
    _WORKER.update(
        plan=plan,
        registry=registry,
        planned=planned,
        index=build_archive_index(plan["processed"], first, last),
    )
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
        print(f"placement {record['replicate']}: recorded at {elapsed:.0f} s", flush=True)

    failed: dict[int, Exception] = {}
    if args.workers <= 1:
        for p in todo:
            try:
                record = _one(p)
            except Exception as error:  # raised below, after the rest are recorded
                failed[p] = error
                continue
            write(record)
    else:
        context = multiprocessing.get_context("fork")
        with ProcessPoolExecutor(max_workers=args.workers, mp_context=context) as pool:
            futures = {pool.submit(_one, p): p for p in todo}
            for future in as_completed(futures):
                try:
                    record = future.result()
                except Exception as error:  # raised below, after the rest are recorded
                    failed[futures[future]] = error
                    continue
                write(record)
    for p, failure in sorted(failed.items()):
        print(f"placement {p}: failed, {type(failure).__name__}: {failure}", file=sys.stderr)
    if failed:
        print(f"{len(failed)} of {len(todo)} placements failed; the rest are recorded", flush=True)
        raise failed[min(failed)]
    return 0


def read_records(out: Path, plan: dict[str, Any], commit: str) -> list[se.ShuffledReplicate]:
    """Return every placement's record at ``commit``, in placement order.

    Raises
    ------
    ValueError
        If a placement is unrecorded, recorded at another commit or as another placement, or the
        records directory holds a file no placement names.
    """
    records = store.read_records(out, RECORDS, int(plan["placements"]), commit)
    return [se.ShuffledReplicate(**record) for record in records]


def lock_in_echo(plan: dict[str, Any]) -> dict[str, Any]:
    """Return the verdict's echo: the registered construction, with what this run read."""
    echo = se.lock_in_echo(c_phi=float(plan["c_phi"]), event_dates=_span(plan))
    echo.update(
        synthetic_stand_in=plan["kind"] != REAL,
        B=int(plan["n_permutations"]),
        phase5_null_draws=int(plan["phase5_null_draws"]),
        n_events=int(plan["n_events"]),
        window_sharing=plan["window_sharing"],
        registry_sha256=plan["registry_sha256"],
    )
    if plan["exploratory_reason"]:
        echo["exploratory_reason"] = plan["exploratory_reason"]
    return echo


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every placement into the verdict, write it once, and read it back as the gate does."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    verdict = compose_null_control(read_records(out, plan, commit), config_echo=lock_in_echo(plan))
    unmoved(commit, Path(__file__))
    path = out / VERDICT_FILE
    write_verdict(
        verdict, path, control_id=SHUFFLED_EVENT_CONTROL_ID, notes=args.notes, git_commit=commit
    )
    failures = null_control_verdict_failures(
        read_verdict_envelope(path), control_id=SHUFFLED_EVENT_CONTROL_ID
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
    """Print how many placements are recorded, by commit."""
    out = Path(args.out)
    plan = _plan(out)
    commits = store.recorded_by_commit(out, RECORDS, int(plan["placements"]))
    print(json.dumps({"kind": plan["kind"], "placements": plan["placements"], "recorded": commits}))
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
    p.add_argument("--processed", required=True)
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
