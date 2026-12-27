r"""Run §7.8-D2's era check on the main set: the freeze from metadata, then 200 sets an epoch.

Why this exists
---------------
§7.8-D2 commits mitigation (i), a measured era-uniformity check run after registration and before
the first headline run, and (ii), the era-augmented §4.5 match, adopted mechanically if any epoch
fails. Amendment 2026-12-05 (second entry) fixed its epochs (each main-set daily file's header
roster, cut into E epochs at least disagreement, E ten by rule since amendment 2026-12-08, seventh
entry; it was §9.5's), its placement (each pseudo-event
moved within its epoch, its baselines drawn from the whole main set) and its timing (the epochs
and the merge plan written with their inputs' hashes and committed before Phase 1 computes any
statistic of a trial value). This is its command line. The construction is
:mod:`gcpsig.controls.era_freeze`; the verdict is :mod:`gcpsig.controls.runners.era_check`.

Steps
-----
- ``plan --raw DIR --processed DIR --registry FILE --out OUT --real``: the run's E and c (K's
  ``configs/registered.yaml``, or ``--registered FILE``; a real run refuses any E but
  :data:`~gcpsig.eventset.epochs.ERA_EPOCH_COUNT`, ten by rule), the registry (a real run's must
  be the pinned snapshot), the fetch's raw directory and the cleaned archive's directory, written once
  to ``OUT/plan.json``. It reads no archive file. ``--synthetic-stand-in`` plans a dry run on a
  synthetic archive in production's format instead, which takes ``--epochs`` and may take
  ``--c-phi``, a narrower span (``--first``, ``--last``), and fewer replicates or permutations
  with an ``--exploratory-reason``. A dry run's verdict releases nothing: every reader refuses it
  (below).
- ``cut --out OUT``: every main-set day's header roster, read from the fetch (nine lines a file,
  no trial value), each file checked against the fetch manifest's sha256 first; the cut at E;
  each epoch's registered events. Writes ``rosters.json`` and ``cut.json`` once.
- ``place --task K --tasks N --workers W --out OUT``: what the merge rule needs next
  (:func:`gcpsig.controls.era_freeze.pending_groups`). First each owed group's enumeration: every
  event's possible placements within the group, its §4.5 baseline among the tests
  (:func:`gcpsig.controls.era_freeze.group_shifts`), written once to ``OUT/shifts/<group>`` by
  whichever task makes it first, and checked equal by any other. A group where some event has none
  merges as too small to test and is owed no placement. Then the others' placements, 200 a group,
  each §6.8.2's placement within the group's span, matched by §4.5 on the whole main set, on the
  cleaned archive's valid-cell index; a placement whose draw gives up is recorded as not drawn
  (:func:`gcpsig.controls.era_freeze.group_placement_record`), and its group merges as too small
  to test (both the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case
  (option C), amendment 2026-12-10, third entry). With ``--workers`` above 1 the index is built a
  year to a process (:func:`gcpsig.supervised.phase3.many_core.index_by_year`). Resumable; ``--pilot M`` draws only M
  of this task's placements, for a timing pilot. When it reports nothing pending, run ``merge``;
  when ``merge`` exits 4, run ``place`` again.
- ``merge --out OUT``: D2's merge rule on the enumerations and the placements' baseline floors;
  the freeze written once to ``OUT/freeze.json`` with its inputs' hashes and each merge the rule
  made, with why. Exits 4 while enumerations or placements are owed. **Then commit it** as
  ``configs/era_freeze.json`` (:data:`gcpsig.controls.era_freeze.FREEZE_REL`), before Phase 1
  computes any statistic of a trial value (§11's reproduction included) and before any window
  feature is built.
- ``run --task K --tasks N --workers W --out OUT``: each epoch's 200 replicates, the placements'
  features built and scored by Test A at B = 10,000. A real run refuses unless HEAD commits the
  freeze byte for byte as ``OUT/freeze.json``, every placement group is the one the freeze names
  by digest, and the archive is the one whose index the freeze read, by its parquet's sha256s.
  It computes Test A on the real archive after §11's check 2, so a real run waits for §11's hold as
  the real Phases 3-5 do (``--phase1-verdict FILE``, the release beside it; amendment 2026-12-27,
  second entry), and exits 3 while it stands, before it reads the archive.
- ``compose --out OUT``: the verdict, written once to ``OUT/era_check.json`` and read back as its
  readers read it (:func:`gcpsig.controls.era_freeze.era_verdict_failures`); a real run's that
  does not read back exits 1. The verdict carries E′, the freeze's epoch count after the merge
  (``merged_epoch_count``), and a clean archive's adoption probability at it,
  1 − (1 − 0.0924)^E′ (``clean_adoption_rate``), the pair the write-up reports (amendment
  2026-12-08, seventh entry); the rate decides nothing and no reader reads it.
- ``status --out OUT``: what is recorded.

**Who reads the verdict.** Four real runs, each through ``--era-verdict`` and one admission
(:func:`gcpsig.controls.era_freeze.admit_era_verdict`): Phase 3
(``scripts/study1_phase3_run.py``), Phase 5 (``scripts/study1_phase5_run.py``; amendment
2026-12-06, fourth entry), §7.8's supplementaries (``scripts/study1_supplementaries_run.py``) and
§6.9's battery (``scripts/study1_battery_run.py``), the last two because they rebuild Phase 3's
and Phase 5's §4.5 matches. Each refuses a dry run's verdict, as it refuses one that is missing,
unregistered, on another freeze, composed at another commit, at another c or E, on another
archive, or whose decision its own p-values do not give, exiting 3 before its first archive read.
A dry run of any of the four takes no era verdict, and refuses one given (exit 1). Each real run
records the decision it was released on (``era_check``), and the main-set composer
(``scripts/study1_outcome.py``) cross-checks the records, not the verdict file: a real record that
names no decision, Phase 3's and Phase 5's naming different ones
(:func:`gcpsig.controls.era_freeze.era_record_failures`), or the supplementaries' or the battery's
naming one that is not Phase 3's (:func:`gcpsig.supervised.main_set_outcome.era_tie_failures`) is
refused.

**The order.** Every step that reads an archive file (``cut``, ``place``, ``merge``, ``run``)
reads the main set, which the Lock-in clause allows only after K: a real run refuses before its
first read, exiting 3, unless the pre-registration records R, the step's commit contains R and K,
K descends from R, and ``src/`` and this driver are R's
(:func:`gcpsig.acquisition.phase1_run.require_contact`). ``place`` reads the whole span's cleaned
archive, cleaned at this commit (:func:`gcpsig.acquisition.phase1_run.read_clean_record`). A dry run
takes neither.

**Seeds.** A placement's is :func:`gcpsig.controls.era_freeze.placement_seed` (RNG_SEED, stream
7_823, the group's label, the replicate); a replicate's Test-A permutations are
:func:`gcpsig.controls.runners.era_check.era_check_seed` (RNG_SEED, salt 7_821, the epoch's label,
the replicate). A record is the same whichever task writes it.

Every step that records refuses a tree that cannot vouch for a run, and checks that nothing moved
before each record (:func:`gcpsig.controls.runners._verdict.start_state`,
:func:`~gcpsig.controls.runners._verdict.unmoved`). Any other refusal exits 1.

The job is ``scripts/hpc/lockin/study1_era_check.pbs``; its header prices each step.

Usage::

    python scripts/study1_era_check.py plan --raw RAW --processed CLEAN --registry R --out OUT \
        --real
    python scripts/study1_era_check.py cut --out OUT
    python scripts/study1_era_check.py place --task 0 --tasks 4 --workers 24 --out OUT
    python scripts/study1_era_check.py merge --out OUT
    git add configs/era_freeze.json && git commit   # OUT/freeze.json, byte for byte
    python scripts/study1_era_check.py run --task 0 --tasks 4 --workers 24 --out OUT \
        --phase1-verdict P1OUT/phase1_reproduction.json
    python scripts/study1_era_check.py compose --out OUT

References
----------
- ``docs/pre_registration.md`` §7.8-D2, §9.5 (retired), §10; ``docs/amendments.md`` 2026-12-05
  (second entry), 2026-10-01 (second, fourth, fifth and seventh entries), 2026-11-29 (tenth
  entry), 2026-12-08 (seventh entry).
- The owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C), amendment
  2026-12-10, third entry: an epoch where some event has no possible placement, or one of whose
  seeded placements cannot be drawn, merges as too small to test.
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
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import gcpsig.controls.era_freeze as ef
import gcpsig.controls.runners.null_control_records as store
from gcpsig.acquisition.phase1_run import (
    CLEAN_RECORD,
    REGISTRY_SNAPSHOT_SHA256,
    Contact,
    ContactOrderError,
    Phase1HoldError,
    _parquet_digests,
    read_clean_record,
    read_lock_state,
    require_contact,
)
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.config import MAIN_SET
from gcpsig.controls.days_left_out import listed_days_left_out, said
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.era_check import (
    ERA_CHECK_ID,
    NO_PLACEMENT,
    NOT_DRAWN,
    check_epoch_replicate,
    epoch_replicate_p,
    era_check_verdict,
    pool_era_shares,
)
from gcpsig.eventset.epochs import ERA_EPOCH_COUNT, ERA_EPOCH_COUNTS, EpochCut, RosterEpochs
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError, require_prereg_permutations
from gcpsig.registered import DEFAULT_REGISTERED_PATH, load_registered
from gcpsig.supervised.phase3.driver import admit_archive_run
from gcpsig.supervised.phase3.many_core import index_by_year

_REPO = Path(__file__).resolve().parents[1]
PLAN_FILE = store.PLAN_FILE
ROSTERS_FILE = "rosters.json"
CUT_FILE = "cut.json"
FREEZE_FILE = "freeze.json"
VERDICT_FILE = "era_check.json"
PLACEMENTS = "placements"
SHIFTS = "shifts"
REPLICATES = "replicates"
#: A dry run's c when none is given: the pre-registration's provisional value.
PROVISIONAL_C = 0.5
#: The exit of a refusal by the Lock-in clause's order, as the other lock-in drivers exit.
ORDER_REFUSED = 3
#: ``merge``'s exit while the merge rule needs placements not yet drawn.
PENDING = 4
REAL, STAND_IN = ef.REAL, ef.STAND_IN

_REFUSED = (
    ValueError,
    TypeError,
    FileExistsError,
    FileNotFoundError,
    RuntimeError,
    KeyError,
    ProtocolViolationError,
)


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(path: Path) -> dict[str, Any]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path} is not a JSON object")
    return doc


def _write_once(path: Path, doc: dict[str, Any], commit: str | None) -> None:
    if commit is not None:
        unmoved(commit, Path(__file__))
    write_exclusive(path, (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def _plan(out: Path) -> dict[str, Any]:
    plan = _read(out / PLAN_FILE)
    if plan.get("control_id") != ERA_CHECK_ID:
        raise ValueError(f"{out / PLAN_FILE} is not an era-check plan")
    return plan


def _span(plan: dict[str, Any]) -> tuple[date, date]:
    return date.fromisoformat(plan["first"]), date.fromisoformat(plan["last"])


def admit_main_contact() -> dict[str, Any]:
    """Refuse a real run's read of the main set unless the Lock-in clause allows it (after K).

    Returns the lock state the run was admitted under, which every record carries.

    Raises
    ------
    ContactOrderError
        If R or K is missing from the step's history, K does not descend from R, or ``src/`` or
        this driver are not R's.
    """
    state = read_lock_state(_REPO, driver=Path(__file__))
    require_contact(state, Contact.MAIN)
    return state.as_record()


def _contact(plan: dict[str, Any]) -> dict[str, Any] | None:
    """Admit a real step by the Lock-in clause's order, exiting 3 if it refuses; a dry run: None."""
    if plan["kind"] != REAL:
        return None
    try:
        return admit_main_contact()
    except ContactOrderError as refused:
        print(f"refused by the Lock-in clause's order: {refused}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None


def _in_span(planned: Sequence[PlannedWindow], first: date, last: date) -> list[PlannedWindow]:
    """Return the planned T-windows starting in the run's span.

    A real run's span is the main set, so it keeps them all; a dry run's narrower span its own.
    """
    return [w for w in planned if first <= w.t_start.date() <= last]


def _registry(plan: dict[str, Any]) -> tuple[EventRegistry, list[PlannedWindow]]:
    path = Path(plan["registry"])
    if _sha256(path) != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    registry = load_event_registry(path)
    return registry, _in_span(ef.main_set_plan(registry), *_span(plan))


# ------------------------------------------------------------------------------------------ plan


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the run's E, c, registry, archive, span and counts, once; read no archive file."""
    out = Path(args.out)
    kind = REAL if args.real else STAND_IN
    registered: dict[str, Any] | None = None
    if kind == REAL:
        dry_only = {
            "--epochs": args.epochs,
            "--c-phi": args.c_phi,
            "--first": args.first,
            "--last": args.last,
            "--replicates": args.replicates,
            "--permutations": args.permutations,
            "--exploratory-reason": args.exploratory_reason,
        }
        given = [flag for flag, value in dry_only.items() if value is not None]
        if given:
            raise ValueError(
                f"a real run reads E and c from K's registered.yaml, over the whole main set, at "
                f"200 replicates and B = 10,000; only a dry run takes {given}"
            )
        path = Path(args.registered).resolve()
        values = load_registered(path)
        epochs, c_phi = values.era_check.epoch_count, values.c_phi
        if epochs != ERA_EPOCH_COUNT:
            # E is ten by rule (amendment 2026-12-08, seventh entry); a file holding another is not
            # K's, and a check cut at it would be admitted by consumers reading the same file.
            raise ValueError(
                f"{path} holds E = {epochs}: a real era check is cut at E = {ERA_EPOCH_COUNT}, ten "
                "by rule (amendment 2026-12-08, seventh entry); only a dry run takes another"
            )
        registered = {"path": str(path), "sha256": _sha256(path)}
        first, last = MAIN_SET
    else:
        if args.epochs is None:
            raise ValueError("a dry run names its E (--epochs); a real run reads K's")
        epochs = int(args.epochs)
        c_phi = PROVISIONAL_C if args.c_phi is None else float(args.c_phi)
        first = date.fromisoformat(args.first) if args.first else MAIN_SET[0]
        last = date.fromisoformat(args.last) if args.last else MAIN_SET[1]
    if epochs not in ERA_EPOCH_COUNTS:
        raise ValueError(f"E = {epochs} is not on §7.8-D2's grid {list(ERA_EPOCH_COUNTS)}")
    if not MAIN_SET[0] <= first <= last <= MAIN_SET[1]:
        raise ValueError(f"the span {first} .. {last} is not inside the main set {MAIN_SET}")
    replicates = ef.PLACEMENTS_PER_EPOCH if args.replicates is None else int(args.replicates)
    n_permutations = B_PREREG if args.permutations is None else int(args.permutations)
    reason = args.exploratory_reason
    if reason is not None and not reason.strip():
        raise ValueError("an --exploratory-reason says why the run is off the floors; it is blank")
    require_prereg_permutations(
        n_permutations, context="§7.8-D2's era check", exploratory_reason=reason
    )
    if replicates < ef.PLACEMENTS_PER_EPOCH and reason is None:
        raise ProtocolViolationError(
            f"{replicates} replicates an epoch is below D2's floor of {ef.PLACEMENTS_PER_EPOCH}; "
            "a dry run below it names an --exploratory-reason"
        )
    registry_path = Path(args.registry).resolve()
    if kind == REAL and _sha256(registry_path) != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(f"{registry_path} is not the pinned registry snapshot")
    registry = load_event_registry(registry_path)
    planned = _in_span(ef.main_set_plan(registry), first, last)
    plan = {
        "control_id": ERA_CHECK_ID,
        "kind": kind,
        "epochs": epochs,
        "c_phi": c_phi,
        "registered": registered,
        "registry": str(registry_path),
        "registry_sha256": _sha256(registry_path),
        "raw": str(Path(args.raw).resolve()),
        "processed": str(Path(args.processed).resolve()),
        "first": first.isoformat(),
        "last": last.isoformat(),
        "replicates": replicates,
        "n_permutations": n_permutations,
        "n_events": len(planned),
        "window_sharing": ef.main_set_window_sharing(registry),
        "exploratory_reason": reason,
    }
    out.mkdir(parents=True, exist_ok=True)
    _write_once(out / PLAN_FILE, plan, None)
    print(f"planned a {kind} run: E = {epochs}, c = {c_phi}, {len(planned)} main-set events")
    return 0


# ------------------------------------------------------------------------------------------- cut


def cmd_cut(args: argparse.Namespace) -> int:
    """Read every day's header roster and cut the main set into E epochs; write both once."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    contact = _contact(plan)
    first, last = _span(plan)
    with listed_days_left_out() as left:
        rosters = ef.read_header_rosters(plan["raw"], first_day=first, last_day=last)
    print(said(left))
    cut = ef.cut_main_set(rosters, int(plan["epochs"]))
    calendar = RosterEpochs.from_cut(cut)
    _, planned = _registry(plan)
    events = ef.events_by_epoch(planned, calendar)
    record = rosters.as_record()
    _write_once(out / ROSTERS_FILE, {**record, "git_commit": commit, "contact": contact}, commit)
    doc = {
        "git_commit": commit,
        "contact": contact,
        "rosters_sha256": record["rosters_sha256"],
        "epoch_count": cut.n_epochs,
        "tie_rule": cut.tie_rule,
        "disagreement": cut.disagreement,
        "optimum_unique": cut.optimum_unique,
        "days_with_file": cut.days_with_file,
        "epochs": calendar.as_record(),
        "event_counts": {label: len(events[label]) for label in calendar.labels},
    }
    _write_once(out / CUT_FILE, doc, commit)
    shown = ", ".join(f"{k} {v}" for k, v in doc["event_counts"].items())
    print(
        f"cut {cut.days_with_file} days with a file into {cut.n_epochs} epochs, disagreement "
        f"{cut.disagreement}{'' if cut.optimum_unique else ' (a tie, broken earliest)'}: {shown}"
    )
    return 0


def _cut(out: Path) -> tuple[dict[str, Any], RosterEpochs, list[tuple[str, int]]]:
    doc = _read(out / CUT_FILE)
    rosters = _read(out / ROSTERS_FILE)
    if rosters.get("rosters_sha256") != doc["rosters_sha256"]:
        raise ValueError("rosters.json is not the table the cut was made on")
    calendar = RosterEpochs.from_record(doc["epochs"])
    counts = [(label, int(doc["event_counts"][label])) for label in calendar.labels]
    return doc, calendar, counts


# ------------------------------------------------------------------------------------ placements


def _placement_dir(label: str) -> str:
    return f"{PLACEMENTS}/{label}"


def _draws(out: Path, commit: str, replicates: int) -> tuple[ef.Placed, ef.Undrawn]:
    """Return a group's placements at ``commit`` as the merge rule reads them.

    The fewest matched baselines among the placements drawn, ``None`` until every replicate is
    recorded (:data:`gcpsig.controls.era_freeze.Placed`); and the first replicate that could not
    be drawn, ``None`` where every one was (:data:`gcpsig.controls.era_freeze.Undrawn`). The first
    is the lowest replicate, read once all are recorded, so it does not depend on which task drew
    which.
    """

    @cache
    def read(members: tuple[str, ...]) -> tuple[int, int | None] | None:
        directory = _placement_dir(ef.group_label(members))
        if store.recorded_by_commit(out, directory, replicates).get(commit, 0) < replicates:
            return None
        records = store.read_records(out, directory, replicates, commit)
        drawn = [r for r in records if not ef.is_not_drawn(r)]
        undrawn = [int(r["replicate"]) for r in records if ef.is_not_drawn(r)]
        return min((ef.set_baselines(r) for r in drawn), default=0), min(undrawn, default=None)

    def placed(members: tuple[str, ...]) -> int | None:
        held = read(members)
        return None if held is None else held[0]

    def first_undrawn(members: tuple[str, ...]) -> int | None:
        held = read(members)
        return None if held is None else held[1]

    return placed, first_undrawn


def _shifts_dir(label: str) -> str:
    return f"{SHIFTS}/{label}"


def _placeable(
    out: Path, commit: str, read: dict[tuple[str, ...], dict[str, Any]] | None = None
) -> ef.Placeable:
    """Return whether every event of a group has a placement, by its enumeration at ``commit``.

    ``None`` where the group's enumeration is not recorded (:func:`gcpsig.controls.era_freeze.
    group_shifts`, written by ``place``). Each record read is kept in ``read``, by group.
    """

    def placeable(members: tuple[str, ...]) -> bool | None:
        record = _shifts(out, commit, members)
        if record is None:
            return None
        if read is not None:
            read[members] = record
        return not ef.events_without_a_place(record)

    return placeable


def _shifts(out: Path, commit: str, members: tuple[str, ...]) -> dict[str, Any] | None:
    """Return a group's recorded enumeration at ``commit``, or ``None``."""
    directory = _shifts_dir(ef.group_label(members))
    if not store.recorded(out, directory, 0, commit):
        return None
    (record,) = store.read_records(out, directory, 1, commit)
    if record.get("group") != ef.group_label(members):
        raise ValueError(f"{directory} records the enumeration of {record.get('group')!r}")
    return record


def _write_shifts(
    out: Path, record: dict[str, Any], *, commit: str, contact: dict[str, Any] | None
) -> None:
    """Write a group's enumeration once; another task's, written first, must be the same."""
    directory = _shifts_dir(record["group"])
    try:
        store.write_record(
            out,
            directory,
            record,
            commit=commit,
            contact=contact,
            unmoved=lambda: unmoved(commit, Path(__file__)),
        )
    except FileExistsError:
        (held,) = store.read_records(out, directory, 1, commit)
        if held != record:
            raise ValueError(
                f"{directory} holds another enumeration than this task's: it is not deterministic"
            ) from None


_WORKER: dict[str, Any] = {}


def _place_one(unit: tuple[tuple[str, ...], int]) -> dict[str, Any]:
    members, replicate = unit
    w = _WORKER
    return ef.group_placement_record(
        w["registry"],
        w["planned"],
        w["calendar"],
        members,
        index=w["index"],
        pool=w["pool"],
        replicate=replicate,
    )


def _pool_map(fn: Any, units: Sequence[Any], workers: int, write: Any) -> None:
    if workers <= 1:
        for unit in units:
            write(fn(unit))
        return
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = [pool.submit(fn, unit) for unit in units]
        for future in as_completed(futures):
            write(future.result())


def cmd_place(args: argparse.Namespace) -> int:
    """Make the enumerations the merge rule needs next, and this task's share of its placements."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    if not 0 <= args.task < args.tasks:
        raise ValueError(f"--task {args.task} is outside 0 .. {args.tasks - 1}")
    _, calendar, counts = _cut(out)
    replicates = int(plan["replicates"])
    placeable = _placeable(out, commit)
    placed, undrawn = _draws(out, commit, replicates)
    pending = ef.pending_groups(counts, placed, placeable, undrawn)
    if not pending:
        print("no placement is owed: the merge plan is decided; run merge")
        return 0
    first, last = _span(plan)

    @cache
    def archive() -> tuple[dict[str, Any] | None, EventRegistry, list[PlannedWindow], Any]:
        """Read the run's admission, the cleaning's check, the registry and the index, once."""
        contact = _contact(plan)
        if plan["kind"] == REAL:
            read_clean_record(Path(plan["processed"]), span="archive", git_head=commit)
        registry, planned = _registry(plan)
        index = (
            build_archive_index(plan["processed"], first, last)
            if args.workers == 1
            else index_by_year(plan["processed"], first, last, workers=args.workers)
        )
        return contact, registry, planned, index

    # Each owed group's enumeration first: a group where some event has no placement merges as too
    # small to test and is owed none (the owner's decision of 2026-12-10 on round 7's I1 and set
    # F's joint case (option C), amendment 2026-12-10, third entry). Every task makes the same
    # enumeration, so the partition below is every task's.
    known: dict[tuple[str, ...], bool] = {}
    for group in pending:
        held = placeable(group)
        if held is None:
            contact, registry, planned, index = archive()
            shifts = ef.group_shifts(
                registry, planned, calendar, group, index=index, pool=(first, last)
            )
            record = ef.shifts_record(group, shifts)
            _write_shifts(out, record, commit=commit, contact=contact)
            held = not ef.events_without_a_place(record)
            least = min((n for _, n, _ in shifts), default=0)
            print(
                f"{ef.group_label(group)}: {len(shifts)} events, the fewest placements {least}"
                + ("" if held else f"; no placement for {ef.events_without_a_place(record)}")
            )
        known[group] = held
    drawn = [g for g in pending if known[g]]
    units = [(g, r) for g in drawn for r in range(replicates)]
    mine = [u for k, u in enumerate(units) if k % args.tasks == args.task]
    todo = [
        (g, r)
        for g, r in mine
        if not store.recorded(out, _placement_dir(ef.group_label(g)), r, commit)
    ]
    if args.pilot is not None:
        todo = todo[: args.pilot]
    owed = [ef.group_label(g) for g in drawn]
    print(f"owed {owed}; task {args.task} of {args.tasks}: {len(todo)} placements to draw")
    if not todo:
        return 0
    contact, registry, planned, index = archive()
    _WORKER.update(
        registry=registry, planned=planned, calendar=calendar, pool=(first, last), index=index
    )
    started = time.monotonic()

    def write(record: dict[str, Any]) -> None:
        store.write_record(
            out,
            _placement_dir(record["group"]),
            record,
            commit=commit,
            contact=contact,
            unmoved=lambda: unmoved(commit, Path(__file__)),
        )
        elapsed = time.monotonic() - started
        how = "not drawn" if ef.is_not_drawn(record) else "drawn"
        print(f"{record['group']} {record['replicate']}: {how} at {elapsed:.0f} s", flush=True)

    _pool_map(_place_one, todo, args.workers, write)
    return 0


# ----------------------------------------------------------------------------------------- merge


def _group_digest(out: Path, label: str, replicates: int) -> str:
    """Return the digest of a group's placements, the same wherever they were drawn."""
    directory = _placement_dir(label)
    return ef.group_digest([store.bytes_without_plan(out, directory, r) for r in range(replicates)])


def cmd_merge(args: argparse.Namespace) -> int:
    """Apply the merge rule; write the freeze once with its inputs' hashes, or name what is owed."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    cut_doc, calendar, counts = _cut(out)
    replicates = int(plan["replicates"])
    placed, undrawn = _draws(out, commit, replicates)
    enumerations: dict[tuple[str, ...], dict[str, Any]] = {}
    try:
        merged, steps = ef.merge_decision(
            counts, placed, _placeable(out, commit, enumerations), undrawn
        )
    except ef.PendingGroupsError as owed:
        print(
            f"enumerations or placements owed for {[ef.group_label(g) for g in owed.groups]}: "
            "run place again",
            file=sys.stderr,
        )
        return PENDING
    contact = _contact(plan)
    smallest = {m.label: placed(m.members) for m in merged}
    # Which events had no placement, for each merge made for that (amendment 2026-12-10, third
    # entry): the rule read the group's enumeration to make it.
    without_a_place = {
        ef.group_label(step.members): ef.events_without_a_place(enumerations[step.members])
        for step in steps
        if step.reason == NO_PLACEMENT
    }
    # The first replicate that could not be drawn, for each merge made for that (amendment
    # 2026-12-10, third entry).
    not_drawn = {
        ef.group_label(step.members): undrawn(step.members)
        for step in steps
        if step.reason == NOT_DRAWN
    }
    processed = Path(plan["processed"])
    clean: dict[str, Any] | None = None
    if plan["kind"] == REAL:
        record = read_clean_record(processed, span="archive", git_head=commit)
        clean = {"git_head": record["git_head"], "sha256": _sha256(processed / CLEAN_RECORD)}
    rosters = _read(out / ROSTERS_FILE)
    freeze = ef.freeze_record(
        kind=plan["kind"],
        git_commit=commit,
        lock_state=contact,
        rosters=rosters,
        cut=_cut_of(cut_doc, calendar),
        calendar=calendar,
        event_counts=dict(counts),
        plan=merged,
        merges=steps,
        without_a_place=without_a_place,
        not_drawn={k: int(v) for k, v in not_drawn.items() if v is not None},
        smallest={k: int(v) for k, v in smallest.items() if v is not None},
        placements={
            m.label: {
                "replicates": replicates,
                "git_commit": commit,
                "sha256": _group_digest(out, m.label, replicates),
            }
            for m in merged
        },
        inputs={
            "registered": plan["registered"],
            "registry_sha256": plan["registry_sha256"],
            "clean_record": clean,
            "parquet_sha256": _parquet_digests(processed),
        },
    )
    unmoved(commit, Path(__file__))
    write_exclusive(out / FREEZE_FILE, ef.freeze_bytes(freeze))
    print(
        f"froze {len(merged)} epochs from {calendar.labels}: "
        f"{[(m.label, m.n_events) for m in merged]}, merging "
        f"{[(ef.group_label(s.members), s.reason, ef.group_label(s.into)) for s in steps]}. "
        f"Commit {out / FREEZE_FILE} as {ef.FREEZE_REL}, byte for byte, before Phase 1 computes "
        "any statistic"
    )
    return 0


def _cut_of(doc: dict[str, Any], calendar: RosterEpochs) -> EpochCut:
    return EpochCut(
        first_day=calendar.first_day,
        last_day=calendar.last_day,
        starts=calendar.starts,
        disagreement=int(doc["disagreement"]),
        optimum_unique=bool(doc["optimum_unique"]),
        tie_rule=str(doc["tie_rule"]),
        days_with_file=int(doc["days_with_file"]),
    )


# ------------------------------------------------------------------------------------------- run


def _freeze(out: Path, plan: dict[str, Any]) -> ef.Freeze:
    """Return the freeze the run reads: a real run's is HEAD's, byte for byte OUT's.

    Raises
    ------
    ValueError
        If a real run's HEAD does not commit the freeze OUT holds, a placement group is not the
        one the freeze names, or the archive is not the one whose index it read.
    FileNotFoundError
        If HEAD commits no freeze.
    """
    data = (out / FREEZE_FILE).read_bytes()
    if plan["kind"] == REAL and ef.committed_freeze(_REPO) != data:
        raise ValueError(f"HEAD's {ef.FREEZE_REL} is not {out / FREEZE_FILE}, byte for byte")
    freeze = ef.read_freeze(data)
    if freeze.doc["kind"] != plan["kind"]:
        raise ValueError(f"the freeze is a {freeze.doc['kind']} run's, the plan a {plan['kind']}")
    for label, held in freeze.doc["placements"].items():
        if _group_digest(out, label, int(held["replicates"])) != held["sha256"]:
            raise ValueError(f"the placements of {label} are not the ones the freeze names")
    if freeze.doc["inputs"]["parquet_sha256"] != _parquet_digests(Path(plan["processed"])):
        raise ValueError("the archive is not the cleaned archive the freeze read its index from")
    return freeze


def _run_one(unit: tuple[str, int]) -> dict[str, Any]:
    label, replicate = unit
    w = _WORKER
    plan, freeze = w["plan"], w["freeze"]
    path = store.record_path(w["out"], _placement_dir(label), replicate)
    record = json.loads(path.read_text(encoding="utf-8"))["record"]
    rep = ef.epoch_replicate(plan["processed"], record)
    n_events = {m.label: m.n_events for m in freeze.plan}[label]
    check_epoch_replicate(rep, where=f"epoch {label!r}, replicate {replicate}", n_events=n_events)
    p = epoch_replicate_p(
        rep,
        epoch=label,
        replicate=replicate,
        c_phi=float(plan["c_phi"]),
        B=int(plan["n_permutations"]),
        exploratory_reason=plan["exploratory_reason"],
    )
    events, pools = ef.era_audit(record, freeze.merged)
    shares = pool_era_shares(events, pools)
    return {
        "replicate": replicate,
        "epoch": label,
        "p": p,
        "n_events": len(rep.event_features),
        "n_baselines": len(rep.baseline_features),
        "era_shares": list(shares),
        "era_share_mean": float(sum(shares) / len(shares)),
    }


def _replicate_dir(label: str) -> str:
    return f"{REPLICATES}/{label}"


def cmd_run(args: argparse.Namespace) -> int:
    """Score this task's replicates not yet recorded at this commit."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    if not 0 <= args.task < args.tasks:
        raise ValueError(f"--task {args.task} is outside 0 .. {args.tasks - 1}")
    contact = _contact(plan)
    try:
        admit_archive_run(
            args.phase1_verdict, synthetic_stand_in=plan["kind"] != REAL, git_head=commit
        )
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    freeze = _freeze(out, plan)
    replicates = int(plan["replicates"])
    units = [(m.label, r) for m in freeze.plan for r in range(replicates)]
    mine = [u for k, u in enumerate(units) if k % args.tasks == args.task]
    todo = [(lab, r) for lab, r in mine if not store.recorded(out, _replicate_dir(lab), r, commit)]
    if args.pilot is not None:
        todo = todo[: args.pilot]
    print(
        f"task {args.task} of {args.tasks}: {len(mine) - len(todo)} recorded, {len(todo)} to score"
    )
    if not todo:
        return 0
    _WORKER.update(plan=plan, freeze=freeze, out=out)
    started = time.monotonic()

    def write(record: dict[str, Any]) -> None:
        store.write_record(
            out,
            _replicate_dir(record["epoch"]),
            record,
            commit=commit,
            contact=contact,
            unmoved=lambda: unmoved(commit, Path(__file__)),
        )
        elapsed = time.monotonic() - started
        print(f"{record['epoch']} {record['replicate']}: p = {record['p']:.4f} at {elapsed:.0f} s")

    _pool_map(_run_one, todo, args.workers, write)
    return 0


# --------------------------------------------------------------------------------------- compose


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose every epoch's replicates into the verdict, write it once, and read it back."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    _contact(plan)
    freeze = _freeze(out, plan)
    replicates = int(plan["replicates"])
    p_values: dict[str, list[float]] = {}
    shares: dict[str, list[float]] = {}
    for m in freeze.plan:
        records = store.read_records(out, _replicate_dir(m.label), replicates, commit)
        p_values[m.label] = [float(r["p"]) for r in records]
        shares[m.label] = [float(r["era_share_mean"]) for r in records]
    check = era_check_verdict(
        p_values,
        plan=freeze.plan,
        c_phi=float(plan["c_phi"]),
        B=int(plan["n_permutations"]),
        exploratory_reason=plan["exploratory_reason"],
    )
    result = ef.EraCheckRun(
        kind=plan["kind"],
        freeze_sha256=freeze.sha256,
        check=check,
        audit=ef.audit_summary(shares),
        merged_epoch_count=len(freeze.plan),
    )
    unmoved(commit, Path(__file__))
    path = out / VERDICT_FILE
    write_verdict(result, path, control_id=ERA_CHECK_ID, notes=args.notes, git_commit=commit)
    failures = ef.era_verdict_failures(read_verdict_envelope(path), freeze)
    if plan["kind"] == REAL and failures:
        print("the verdict does not read back: " + "; ".join(failures), file=sys.stderr)
        return 1
    if plan["kind"] != REAL:
        print(
            "a dry run's verdict: Phases 3 and 5, the supplementaries and the battery refuse it ("
            + "; ".join(failures)
            + ")"
        )
    print(
        f"wrote {path}: {'every epoch passes' if check.passed else 'FAILS in ' + str(check.failing_epochs)}"
        f"; the era-augmented match is {'ADOPTED' if check.adopt_era_augmented_match else 'not adopted'}"
        f" ({plan['kind']})"
    )
    # Reported beside E′, deciding nothing (amendment 2026-12-08, seventh entry).
    print(
        f"E' = {result.merged_epoch_count} epochs after the merge; a clean archive adopts the "
        f"era-augmented match there with probability {result.clean_adoption_rate:.3f} "
        "(1 - (1 - 0.0924)^E', the analytic rate)"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print what is recorded, by step."""
    out = Path(args.out)
    plan = _plan(out)
    doc: dict[str, Any] = {"kind": plan["kind"], "epochs": plan["epochs"]}
    for name in (ROSTERS_FILE, CUT_FILE, FREEZE_FILE, VERDICT_FILE):
        doc[name] = (out / name).exists()
    for top in (PLACEMENTS, REPLICATES):
        folder = out / top
        doc[top] = (
            {
                d.name: store.recorded_by_commit(out, f"{top}/{d.name}", int(plan["replicates"]))
                for d in sorted(folder.iterdir())
                if d.is_dir()
            }
            if folder.exists()
            else {}
        )
    print(json.dumps(doc, indent=1))
    return 0


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    kind = p.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="the main set, after K")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    p.add_argument("--raw", required=True)
    p.add_argument("--processed", required=True)
    p.add_argument("--registry", required=True)
    p.add_argument("--registered", default=str(DEFAULT_REGISTERED_PATH))
    p.add_argument("--out", required=True)
    p.add_argument("--epochs", type=int, default=None)
    p.add_argument("--c-phi", type=float, default=None)
    p.add_argument("--first", default=None)
    p.add_argument("--last", default=None)
    p.add_argument("--replicates", type=int, default=None)
    p.add_argument("--permutations", type=int, default=None)
    p.add_argument("--exploratory-reason", default=None)
    p.set_defaults(fn=cmd_plan)
    c = sub.add_parser("cut")
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_cut)
    for name, fn in (("place", cmd_place), ("run", cmd_run)):
        s = sub.add_parser(name)
        s.add_argument("--task", type=int, default=0)
        s.add_argument("--tasks", type=int, default=1)
        s.add_argument("--workers", type=int, default=1)
        s.add_argument("--pilot", type=int, default=None)
        s.add_argument("--out", required=True)
        if name == "run":
            s.add_argument(
                "--phase1-verdict",
                type=Path,
                default=None,
                help="a real run's: the Phase-1 verdict at this commit, its release beside it",
            )
        s.set_defaults(fn=fn)
    m = sub.add_parser("merge")
    m.add_argument("--out", required=True)
    m.set_defaults(fn=cmd_merge)
    k = sub.add_parser("compose")
    k.add_argument("--out", required=True)
    k.add_argument("--notes", default="")
    k.set_defaults(fn=cmd_compose)
    t = sub.add_parser("status")
    t.add_argument("--out", required=True)
    t.set_defaults(fn=cmd_status)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; the Lock-in clause's refusal and §11's exit 3, others 1."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
