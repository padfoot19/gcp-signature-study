r"""§7.8-D2's era freeze and the era check's real-archive replicates.

Amendment 2026-12-05 (second entry) fixes how the era check's epochs are frozen and how its
pseudo-events are drawn. This module is that construction, read from metadata alone:

1. **The header rosters and the cut** (:func:`read_header_rosters`, :func:`cut_main_set`). Each
   main-set day's roster is the eggs its daily file's type-12 header lists, less §4.2's removals
   (:mod:`gcpsig.acquisition.header_roster`). A day with no file has none and counts nothing. The
   days are cut into E epochs at least disagreement (:func:`gcpsig.eventset.epochs.cut_epochs`), E
   read from ``configs/registered.yaml``: ten, by §7.8-D2's rule (amendment 2026-12-08, seventh
   entry; it was §9.5's, which that entry retires).
2. **The placements** (:func:`draw_group_placement`). Each candidate epoch's 200 pseudo-event
   sets are §6.8.2's construction (:func:`gcpsig.controls.runners.shuffled_event.draw_placement`):
   each of the epoch's registered events moved by whole days within the epoch's span, matched by
   §4.5 on the whole main set (the pool span), and drawn again where either of its draws finds no
   baseline. They read the cleaned archive's valid-cell index for null-ness alone (amendment
   2026-10-01, fifth entry) and no trial value.
3. **The merge plan** (:func:`merge_plan`). D2's merge rule (:func:`gcpsig.controls.runners.
   era_check.merge_small_epochs`), its baseline floors read from those placements: an epoch is
   tested alone when every one of its 200 sets has at least two matched baselines and 45 distinct
   labelings. Before its placements are drawn, each epoch's events' possible placements are
   enumerated (:func:`group_shifts`, the placement's own tests for each event alone, its §4.5
   baseline among them), and an epoch where some event has none is too small to test and merges
   without a placement, as one with fewer than two events does; its placements, which no draw can
   make, are never owed. An epoch one of whose seeded placements cannot be drawn
   (:func:`group_placement_record`) is too small to test too, its events placeable alone but not
   all together, or not in the draw's order. Both are the owner's decision of 2026-12-10 on round
   7's I1 and set F's joint case (option C), amendment 2026-12-10, third entry. The rule may ask
   about a merged epoch the enumerations and placements do not yet hold; the freeze then names it
   (:func:`pending_groups`), and its enumeration and placements are made next.
4. **The freeze record** (:func:`freeze_record`), written with its inputs' hashes: the fetch
   manifest and each header file, the error list, E's file, the registry, the cleaned archive's
   parquet, and each placement group's records; and each merge the rule made, with why (and, for
   an epoch with an event that has no placement, which events). It is committed
   (:data:`FREEZE_REL`) before Phase 1 computes any statistic of a trial value and before any
   window feature is built.

Then, from the committed freeze, each replicate's features are built (:func:`epoch_replicate`)
and scored by Test A (:func:`gcpsig.controls.runners.era_check.epoch_replicate_p`), and the
verdict is composed (:func:`gcpsig.controls.runners.era_check.era_check_verdict`). Phases 3 and 5
read it (:func:`admit_era_verdict`) and apply the era-augmented match when it adopts it, in every
§4.5 match each makes (amendment 2026-12-06, fourth entry), and so do §7.8's supplementaries and
§6.9's battery, which rebuild those matches; each refuses a dry run's verdict. Each record carries
what it read, and the main-set composer refuses Phase 3's and Phase 5's records that read
different verdicts or freezes (:func:`era_record_failures`), and the supplementaries' or the
battery's that did not read Phase 3's
(:func:`gcpsig.supervised.main_set_outcome.era_tie_failures`).

**A registered event's epoch** is the epoch holding its headline T-window's first second
(:data:`gcpsig.eventset.epochs.WINDOW_EPOCH_RULE`): the main set's planned T = 900 s windows
(:func:`gcpsig.eventset.plan.plan_event_windows`), which is the set §6.8.2's placement moves. An
event the archive does not admit is still counted, as §6.8.2 counts it: its pseudo-event is
redrawn until admitted. OPEN for the owner (Phase 3's admitted set is the alternative).

References
----------
- ``docs/pre_registration.md`` §4.5, §6.7, §6.8.2, §7.8-D2, §9.5 (retired), §10, as amended
  2026-12-05 (second entry), 2026-12-06 (fourth entry) and 2026-12-08 (seventh entry).
- ``docs/amendments.md`` 2026-10-01 (fourth, fifth and seventh entries), 2026-11-29 (tenth entry),
  2026-12-06 (fourth entry: the era match reaches Phase 5).
- The owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C), amendment
  2026-12-10, third entry: an epoch where some event has no possible placement, or one of whose
  seeded placements cannot be drawn, merges as too small to test.
- ``docs/phase3_diagnostics.md`` 2026-11-14: §4.5's match, about 50 s a window on the archive.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np

import gcpsig.controls.runners.shuffled_event as se
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.clean import _load_rotten_egg_spec
from gcpsig.acquisition.header_roster import day_roster, read_header_roster
from gcpsig.acquisition.phase1_run import (
    CLEAN_ARMS,
    FETCH_MANIFEST,
    _day_file,
    _parquet_digests,
    _sha256,
    completeness_report,
    read_manifest,
)
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.audit.post_lock_freeze import ERA_FREEZE_REL
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.era_check import (
    ERA_CHECK_ID,
    ERA_CHECK_REPLICATE_FLOOR,
    MERGE_REASONS,
    MIN_EPOCH_EVENTS,
    NO_PLACEMENT,
    NOT_DRAWN,
    EpochReplicate,
    EraCheckResult,
    MergedEpoch,
    MergeStep,
    clean_adoption_rate,
    era_check_verdict,
    merge_with_reasons,
)
from gcpsig.eventset.epochs import (
    ERA_EPOCH_COUNT,
    MERGED_SEPARATOR,
    WINDOW_EPOCH_RULE,
    DayRoster,
    EpochCut,
    RosterEpochs,
    cut_epochs,
    day_span,
    epoch_labels,
)
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.phase3.features import WindowSource, contrast_feature_matrices
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_T

#: Where the freeze is committed, relative to the repository's root: the one file the era check's
#: commit chain lets a run's commit add to the commit its Phase-1 artefacts were made at
#: (:func:`gcpsig.audit.post_lock_freeze.commit_chain_failures`, which holds the path).
FREEZE_REL: Final[str] = ERA_FREEZE_REL
#: The freeze record's form: 2 since 2026-12-10, when it gained ``merges``, each merge the rule
#: made and why (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case
#: (option C), amendment 2026-12-10, third entry).
FREEZE_SCHEMA: Final[int] = 2
#: Pseudo-event sets an epoch is tested on: §6.8.1/§6.8.2's floor, which D2 applies per epoch.
PLACEMENTS_PER_EPOCH: Final[int] = ERA_CHECK_REPLICATE_FLOOR
#: The placements' seed stream, apart from every other that starts at ``RNG_SEED`` (§6.8.2's lock-in
#: run is 6_821, Phase 3's matching 7_201, the era check's Test-A salt 7_821).
ERA_PLACEMENT_STREAM: Final[int] = 7_823
#: The §4.2 list a whole day's removal is read from: the primary arm's, GCP's published list.
ERROR_LIST: Final[Path] = CLEAN_ARMS["primary"]

REAL, STAND_IN = "real", "synthetic_stand_in"


class EraCheckHoldError(RuntimeError):
    """A real run making a §4.5 match without a valid era verdict: the run is held (§7.8-D2, §10).

    Phase 3's, Phase 5's, the supplementaries' or the battery's (:func:`admit_era_verdict`).
    """


class PendingGroupsError(LookupError):
    """The merge rule asked about epochs whose placements are not yet drawn."""

    def __init__(self, groups: tuple[tuple[str, ...], ...]) -> None:
        super().__init__(f"placements owed for {[MERGED_SEPARATOR.join(g) for g in groups]}")
        self.groups = groups


def _digest(doc: Any) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------------- rosters


@dataclass(frozen=True)
class HeaderRosters:
    """Each day's header roster over a span, with the inputs it was read from."""

    first_day: date
    last_day: date
    #: One per day of the span: the roster, or ``None`` for a day with no file.
    rosters: tuple[DayRoster, ...]
    #: The inputs' hashes: the fetch manifest, the header files, the error list.
    inputs: dict[str, Any]

    def as_record(self) -> dict[str, Any]:
        """Return the rosters as ``rosters.json`` holds them, with their own digest."""
        table = [None if r is None else sorted(r) for r in self.rosters]
        return {
            "first_day": self.first_day.isoformat(),
            "last_day": self.last_day.isoformat(),
            "rosters": table,
            "inputs": self.inputs,
            "rosters_sha256": _digest(table),
        }


def read_header_rosters(
    raw_dir: Path | str, *, first_day: date, last_day: date, error_list: Path = ERROR_LIST
) -> HeaderRosters:
    """Read every day's header roster over a span from the fetch, checking each file first.

    A fetched day's file is checked against the manifest's sha256, then its header alone is read
    (:func:`gcpsig.acquisition.header_roster.read_header_roster`). A day the archive does not hold
    (one of the measured gaps the cleaning passes, :func:`gcpsig.acquisition.phase1_run.
    completeness_report`) has no roster.

    Raises
    ------
    ValueError
        If a day of the span is unrequested, failed or absent other than as the archive's measured
        gaps, a file's sha256 is not the manifest's, or a header is malformed.
    """
    raw = Path(raw_dir)
    days = day_span(first_day, last_day)
    report = completeness_report(raw, "main")
    blocking = [
        m
        for m in report["missing"]
        if not m["passable"] and first_day <= date.fromisoformat(m["day"]) <= last_day
    ]
    if blocking:
        shown = ", ".join(f"{m['day']} ({m['status']})" for m in blocking[:10])
        raise ValueError(f"the fetch does not hold the span's headers: {shown}")
    manifest = read_manifest(raw)
    periods = _load_rotten_egg_spec(error_list)
    rosters: list[DayRoster] = []
    raw_sha: dict[str, str] = {}
    for day in days:
        rec = manifest.get(day)
        if rec is None or rec.status != "fetched" or rec.sha256 is None:
            rosters.append(None)
            continue
        path = _day_file(raw, day)
        if _sha256(path) != rec.sha256:
            raise ValueError(f"{path.name}: its sha256 is not the fetch manifest's")
        raw_sha[day.isoformat()] = rec.sha256
        rosters.append(day_roster(read_header_roster(path), day, periods=periods))
    inputs = {
        "fetch_manifest_sha256": _sha256(raw / FETCH_MANIFEST),
        "header_files_sha256": _digest(raw_sha),
        "days_with_file": len(raw_sha),
        "days_without_file": [
            d.isoformat() for d, r in zip(days, rosters, strict=True) if r is None
        ],
        "error_list": {"path": str(error_list), "sha256": _sha256(Path(error_list))},
        "unsynchronised_eggs": sorted(UNSYNCHRONISED_EGGS),
    }
    return HeaderRosters(first_day, last_day, tuple(rosters), inputs)


def rosters_from_record(doc: Mapping[str, Any]) -> HeaderRosters:
    """Return the rosters :meth:`HeaderRosters.as_record` wrote, checking their digest.

    Raises
    ------
    ValueError
        If the table is not the one its digest names.
    """
    table = doc["rosters"]
    if _digest(table) != doc.get("rosters_sha256"):
        raise ValueError("the roster table is not the one its digest names")
    return HeaderRosters(
        first_day=date.fromisoformat(doc["first_day"]),
        last_day=date.fromisoformat(doc["last_day"]),
        rosters=tuple(None if r is None else frozenset(int(e) for e in r) for r in table),
        inputs=dict(doc["inputs"]),
    )


def cut_main_set(rosters: HeaderRosters, n_epochs: int) -> EpochCut:
    """Cut the span's days into ``n_epochs`` epochs at least disagreement (§7.8-D2)."""
    return cut_epochs(rosters.rosters, first_day=rosters.first_day, n_epochs=n_epochs)


# ---------------------------------------------------------------------------------------- events


def main_set_plan(registry: EventRegistry) -> list[PlannedWindow]:
    """Return the main set's planned events at the headline T, in registry order (§4.3, §5.3).

    A window two events register identically is one of them, read once, as Test A reads it (§4.2;
    the owner's decision of 2026-12-08, item 25 (a)): 467 on the pinned registry, #116 read through
    #115.
    """
    return list(plan_event_windows(registry, durations=LOCKED_DURATIONS).of("main", HEADLINE_T))


def main_set_window_sharing(registry: EventRegistry) -> dict[str, Any]:
    """Return what a record states of the main set's shared headline windows.

    Each event read once through an earlier one registering the same windows, and each pair of
    headline windows partly overlapping (:meth:`gcpsig.eventset.plan.EventWindowPlan.
    window_sharing`; §4.2, the owner's decision of 2026-12-08, item 25 (a)).
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    return plan.window_sharing("main", (HEADLINE_T,))


def events_by_epoch(
    planned: Sequence[PlannedWindow], calendar: RosterEpochs
) -> dict[str, list[PlannedWindow]]:
    """Return each epoch's registered events: the planned T-windows whose first second it holds.

    Raises
    ------
    ValueError
        If a planned window starts outside the calendar's span.
    """
    out: dict[str, list[PlannedWindow]] = {label: [] for label in calendar.labels}
    for window in planned:
        out[calendar.labels[calendar.index_of(window.t_start, rule=WINDOW_EPOCH_RULE)]].append(
            window
        )
    return out


def group_label(members: Sequence[str]) -> str:
    """Return a group of consecutive epochs' label, as :class:`MergedEpoch` joins it."""
    return MERGED_SEPARATOR.join(members)


def group_span(calendar: RosterEpochs, members: Sequence[str]) -> tuple[date, date]:
    """Return the first and last day of consecutive epochs taken together.

    Raises
    ------
    ValueError
        If the members are not consecutive epochs of the calendar, in order.
    """
    positions = [calendar.labels.index(m) for m in members]
    if not positions or positions != list(range(positions[0], positions[0] + len(positions))):
        raise ValueError(f"{list(members)} are not consecutive epochs of {calendar.labels}")
    return calendar.span(members[0])[0], calendar.span(members[-1])[1]


def group_events(
    planned: Sequence[PlannedWindow], calendar: RosterEpochs, members: Sequence[str]
) -> list[PlannedWindow]:
    """Return the registered events of consecutive epochs, in the plan's registry order."""
    first, last = group_span(calendar, members)
    return [w for w in planned if first <= w.t_start.date() <= last]


# ------------------------------------------------------------------------------------ placements


def placement_seed(label: str, replicate: int) -> np.random.SeedSequence:
    """Return the seed of a group's placement: the stream, the group's label and the replicate."""
    key = int.from_bytes(hashlib.blake2b(label.encode(), digest_size=4).digest(), "big")
    return np.random.SeedSequence(RNG_SEED, spawn_key=(ERA_PLACEMENT_STREAM, key, int(replicate)))


def draw_group_placement(
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    calendar: RosterEpochs,
    members: Sequence[str],
    *,
    index: ArchiveIndex,
    pool: tuple[date, date],
    replicate: int,
    rng: np.random.Generator | None = None,
) -> se.Placement:
    """Draw one pseudo-event set of a group of epochs: §6.8.2's placement, dates in the group.

    Each registered event of the group (:func:`group_events`) is moved by whole days within the
    group's span; its §4.5 baselines are drawn from ``pool``, the whole main set; an event with no
    baseline in either draw is drawn again (amendment 2026-12-05, second entry).

    ``rng`` is the draw's stream; ``None``, the era check's, is :func:`placement_seed`'s for the
    group and ``replicate``. §9.5's calibration drew the same placement on synthetic coverage
    from streams of its own, so it never read the real check's; it is retired (amendment
    2026-12-08, seventh entry).
    """
    first, last = group_span(calendar, members)
    if rng is None:
        rng = np.random.default_rng(placement_seed(group_label(members), replicate))
    return se.draw_placement(
        registry,
        group_events(planned, calendar, members),
        index=index,
        first_day=first,
        last_day=last,
        tau=SUBPATH_TAU_HEADLINE,
        rng=rng,
        sample_set="main",
        pool_first_day=pool[0],
        pool_last_day=pool[1],
    )


def group_shifts(
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    calendar: RosterEpochs,
    members: Sequence[str],
    *,
    index: ArchiveIndex,
    pool: tuple[date, date],
) -> list[tuple[int, int, int | None]]:
    """Return each registered event of a group with its shifts and its first placement within it.

    An event's shifts are the whole-day shifts within the group's span that
    :func:`draw_group_placement`'s rules accept for it alone, short of the baseline: its schedule
    inside the span, its registered windows clear of every parsed event's, its T-window admitted on
    ``index`` (:func:`gcpsig.controls.runners.shuffled_event.admissible_shifts`, which shares the
    draw's own predicate). Its first placement is the first of them at which its T-window, the
    event placed alone, has a §4.5 baseline in ``pool``, the whole main set, as the draw matches it
    (:func:`gcpsig.controls.runners.shuffled_event.first_placement`); ``None`` where none has. They
    are enumerated, not drawn, so an event with no placement is known to have none from metadata
    alone (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C),
    amendment 2026-12-10, third entry). The events are :func:`group_events`', in the plan's registry
    order.
    """
    first, last = group_span(calendar, members)
    out: list[tuple[int, int, int | None]] = []
    for window in group_events(planned, calendar, members):
        shifts = se.admissible_shifts(
            registry, window, index=index, first_day=first, last_day=last, tau=SUBPATH_TAU_HEADLINE
        )
        placement = se.first_placement(
            registry,
            window,
            index=index,
            first_day=first,
            last_day=last,
            pool_first_day=pool[0],
            pool_last_day=pool[1],
            tau=SUBPATH_TAU_HEADLINE,
        )
        out.append((window.event_id, len(shifts), placement))
    return out


def shifts_record(
    members: Sequence[str], shifts: Sequence[tuple[int, int, int | None]]
) -> dict[str, Any]:
    """Return a group's enumeration (:func:`group_shifts`) as its record holds it."""
    return {
        "replicate": 0,
        "group": group_label(members),
        "events": [
            {
                "event_id": int(e),
                "shifts": int(n),
                "first_placement": None if first is None else int(first),
            }
            for e, n, first in shifts
        ],
    }


def events_without_a_place(record: Mapping[str, Any]) -> list[int]:
    """Return the events of an enumeration's record (:func:`shifts_record`) with no placement."""
    return [int(e["event_id"]) for e in record["events"] if e["first_placement"] is None]


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def placement_record(
    members: Sequence[str], replicate: int, placement: se.Placement
) -> dict[str, Any]:
    """Return a placement as its record holds it: each event's moved T-window and both draws."""
    return {
        "replicate": int(replicate),
        "group": group_label(members),
        "events": [
            {
                "event_id": e.event_id,
                "days": e.days,
                "windows": _jsonable(list(e.windows)),
                "t_window": _jsonable(asdict(e.t_window)),
            }
            for e in placement.events
        ],
        "test_a": [_jsonable(asdict(m)) for m in placement.test_a],
        "phase5": [_jsonable(asdict(m)) for m in placement.phase5],
        "redraws": dict(placement.redraws),
    }


def not_drawn_record(members: Sequence[str], replicate: int, why: str) -> dict[str, Any]:
    """Return the record of a group's seeded placement that could not be drawn, and why."""
    return {"replicate": int(replicate), "group": group_label(members), "not_drawn": why}


def is_not_drawn(record: Mapping[str, Any]) -> bool:
    """Whether a placement's record is of one that could not be drawn (:func:`not_drawn_record`)."""
    return "not_drawn" in record


def group_placement_record(
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    calendar: RosterEpochs,
    members: Sequence[str],
    *,
    index: ArchiveIndex,
    pool: tuple[date, date],
    replicate: int,
) -> dict[str, Any]:
    """Draw a group's seeded placement (:func:`draw_group_placement`) and return its record.

    Where the draw gives up (:class:`gcpsig.controls.runners.shuffled_event.
    PlacementNotDrawnError`), the record says so (:func:`not_drawn_record`). The seed is fixed, so
    the same draw gives up again: the group is too small to test (the owner's decision of
    2026-12-10 on round 7's I1 and set F's joint case (option C), amendment 2026-12-10, third
    entry). Any other error is raised.
    """
    try:
        placement = draw_group_placement(
            registry, planned, calendar, members, index=index, pool=pool, replicate=replicate
        )
    except se.PlacementNotDrawnError as gave_up:
        return not_drawn_record(members, replicate, str(gave_up))
    return placement_record(members, replicate, placement)


def _matched(doc: Mapping[str, Any]) -> MatchedWindow:
    return MatchedWindow(
        window_start=datetime.fromisoformat(doc["window_start"]),
        duration_seconds=int(doc["duration_seconds"]),
        tau=int(doc["tau"]),
        baselines=tuple(datetime.fromisoformat(b) for b in doc["baselines"]),
        pool_size=int(doc["pool_size"]),
        pool_size_without_coverage=int(doc["pool_size_without_coverage"]),
        pool_size_without_share=int(doc["pool_size_without_share"]),
        exact_active_set=doc["exact_active_set"],
        exact_pool_size=doc["exact_pool_size"],
        # The pool's capacities, which say why a window is short (the owner's decision of
        # 2026-12-09, item 20 (a)): absent from records frozen before them, read as None there,
        # and a window read so refuses to name a cause rather than guess one.
        pool_capacity=doc.get("pool_capacity"),
        pool_capacity_without_coverage=doc.get("pool_capacity_without_coverage"),
        pool_capacity_without_share=doc.get("pool_capacity_without_share"),
        exact_pool_capacity=doc.get("exact_pool_capacity"),
        # The exact set's capacities with criterion 5, or 6, lifted (§4.5, amendment 2026-12-09,
        # sixth entry; kept since 2026-12-11), read as the four above are.
        exact_pool_capacity_without_coverage=doc.get("exact_pool_capacity_without_coverage"),
        exact_pool_capacity_without_share=doc.get("exact_pool_capacity_without_share"),
    )


def _planned(doc: Mapping[str, Any]) -> PlannedWindow:
    return PlannedWindow(
        event_id=int(doc["event_id"]),
        duration_seconds=int(doc["duration_seconds"]),
        t_start=datetime.fromisoformat(doc["t_start"]),
        sample_set=doc["sample_set"],
        sub_duration=bool(doc["sub_duration"]),
        include_rejected=bool(doc["include_rejected"]),
    )


def placement_contrast(record: Mapping[str, Any]) -> list[tuple[PlannedWindow, MatchedWindow]]:
    """Return a placement record's Test A contrast: each moved T-window with its §4.5 baselines."""
    return [
        (_planned(e["t_window"]), _matched(m))
        for e, m in zip(record["events"], record["test_a"], strict=True)
    ]


def set_baselines(record: Mapping[str, Any]) -> int:
    """Return a pseudo-event set's matched baselines for Test A, over all its events."""
    return sum(len(m["baselines"]) for m in record["test_a"])


def group_digest(record_bytes: Sequence[bytes]) -> str:
    """Return a group's digest: the sha256 of its records' sha256s, in replicate order."""
    return hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in record_bytes)).hexdigest()


# ------------------------------------------------------------------------------------ the merge

#: For a group of consecutive epochs, the fewest matched baselines among its placements drawn, or
#: ``None`` where the group's placements are not all recorded; one that could not be drawn
#: (:func:`not_drawn_record`) is recorded, and holds no baseline to count.
Placed = Callable[[tuple[str, ...]], int | None]
#: For a group of consecutive epochs, whether every registered event of it has a possible placement
#: within it (:func:`group_shifts`), or ``None`` where its enumeration is not yet made.
Placeable = Callable[[tuple[str, ...]], bool | None]
#: For a group of consecutive epochs whose placements are all recorded, the first replicate that
#: could not be drawn (:func:`not_drawn_record`), or ``None`` where every one was drawn.
Undrawn = Callable[[tuple[str, ...]], int | None]


def merge_decision(
    event_counts: Sequence[tuple[str, int]],
    placed: Placed,
    placeable: Placeable,
    undrawn: Undrawn,
) -> tuple[tuple[MergedEpoch, ...], tuple[MergeStep, ...]]:
    """Apply D2's merge rule from each group's enumeration and placements; return each merge too.

    A group is asked first whether each of its events has a possible placement (``placeable``),
    then, once its placements are all recorded (``placed``), whether every one was drawn
    (``undrawn``), and only then for their baseline floor. A group where some event has no
    placement merges as too small to test and is never owed a placement; one with a seeded
    placement that could not be drawn merges too (the owner's decision of 2026-12-10 on round 7's
    I1 and set F's joint case (option C), amendment 2026-12-10, third entry).

    Raises
    ------
    PendingGroupsError
        Naming the groups whose enumeration or placements the rule needs next
        (:func:`pending_groups`).
    ValueError, TypeError
        As :func:`gcpsig.controls.runners.era_check.merge_with_reasons` refuses.
    """

    def owed(members: tuple[str, ...]) -> PendingGroupsError:
        return PendingGroupsError(_pending(event_counts, placed, placeable, members))

    def can_place(members: tuple[str, ...]) -> bool:
        value = placeable(members)
        if value is None:
            raise owed(members)
        return value

    def smallest(members: tuple[str, ...]) -> int:
        value = placed(members)
        if value is None:
            raise owed(members)
        return value

    def every_one_drawn(members: tuple[str, ...]) -> bool:
        smallest(members)  # the placements are all recorded, or they are owed
        return undrawn(members) is None

    return merge_with_reasons(
        event_counts, smallest_baselines=smallest, placeable=can_place, drawn=every_one_drawn
    )


def merge_plan(
    event_counts: Sequence[tuple[str, int]],
    placed: Placed,
    placeable: Placeable,
    undrawn: Undrawn,
) -> tuple[MergedEpoch, ...]:
    """Apply D2's merge rule from each group's enumeration and placements (:func:`merge_decision`).

    Raises
    ------
    PendingGroupsError, ValueError, TypeError
        As :func:`merge_decision` raises.
    """
    plan, _ = merge_decision(event_counts, placed, placeable, undrawn)
    return plan


def _pending(
    event_counts: Sequence[tuple[str, int]],
    placed: Placed,
    placeable: Placeable,
    first: tuple[str, ...],
) -> tuple[tuple[str, ...], ...]:
    """Return the group the rule asked about first and, if one epoch, every lone one owed.

    The rule asks about every epoch alone before any merge unless an earlier one merges first, so
    making each lone epoch's enumeration and placements together costs nothing unless a merge then
    takes it: the placements of an epoch merged before it is asked about are drawn and unused. A
    lone epoch is owed its enumeration until it is made, and then its placements unless the
    enumeration found an event with none.
    """
    if len(first) > 1:
        return (first,)
    lone = tuple(
        (label,)
        for label, n in event_counts
        if n >= MIN_EPOCH_EVENTS and placeable((label,)) is not False and placed((label,)) is None
    )
    return lone if first in lone else (first, *lone)


def pending_groups(
    event_counts: Sequence[tuple[str, int]],
    placed: Placed,
    placeable: Placeable,
    undrawn: Undrawn,
) -> tuple[tuple[str, ...], ...]:
    """Return the groups whose enumeration or placements the rule needs next; empty once decided."""
    try:
        merge_decision(event_counts, placed, placeable, undrawn)
    except PendingGroupsError as owed:
        return owed.groups
    return ()


# ----------------------------------------------------------------------------- the freeze record


def freeze_record(
    *,
    kind: str,
    git_commit: str,
    lock_state: Mapping[str, Any] | None,
    rosters: Mapping[str, Any],
    cut: EpochCut,
    calendar: RosterEpochs,
    event_counts: Mapping[str, int],
    plan: Sequence[MergedEpoch],
    merges: Sequence[MergeStep],
    without_a_place: Mapping[str, Sequence[int]],
    not_drawn: Mapping[str, int],
    smallest: Mapping[str, int],
    placements: Mapping[str, Mapping[str, Any]],
    inputs: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the freeze: the epochs, the merge plan and their inputs' hashes (§7.8-D2).

    ``rosters`` is ``rosters.json``'s record (:meth:`HeaderRosters.as_record`); ``merges`` each
    merge the rule made, in order (:func:`merge_decision`), ``without_a_place`` the events with
    no placement of each group that merged for that (:func:`events_without_a_place`), by label, and
    ``not_drawn`` the first seeded placement that could not be drawn of each group that merged for
    that, by label;
    ``placements`` maps each plan epoch's label to its records' count, commit and digest
    (:func:`group_digest`); ``inputs`` the other inputs' hashes (E's file, the registry, the
    cleaned archive's parquet).

    Raises
    ------
    ValueError
        If a merge for an event with no placement names none, or one for a placement that could
        not be drawn names no replicate.
    """
    merged = calendar.merged([m.members for m in plan])
    steps = []
    for step in merges:
        doc = step.as_record()
        if step.reason == NO_PLACEMENT:
            events = list(without_a_place.get(group_label(step.members), ()))
            if not events:
                raise ValueError(
                    f"{group_label(step.members)} merged for an event with no placement, and "
                    "names none"
                )
            doc["events_without_a_place"] = events
        if step.reason == NOT_DRAWN:
            replicate = not_drawn.get(group_label(step.members))
            if replicate is None:
                raise ValueError(
                    f"{group_label(step.members)} merged for a placement that could not be drawn, "
                    "and names no replicate"
                )
            doc["replicate_not_drawn"] = int(replicate)
        steps.append(doc)
    return {
        "what": (
            "§7.8-D2's era freeze (amendment 2026-12-05, second entry): the main set's header "
            "rosters cut into E epochs at least disagreement, and D2's merge plan, read from "
            "metadata alone, committed before Phase 1 computes any statistic of a trial value"
        ),
        "schema": FREEZE_SCHEMA,
        "kind": kind,
        "git_commit": git_commit,
        "lock_state": dict(lock_state) if lock_state is not None else None,
        "span": {"first_day": cut.first_day.isoformat(), "last_day": cut.last_day.isoformat()},
        "epoch_count": cut.n_epochs,
        "tie_rule": cut.tie_rule,
        "window_rule": WINDOW_EPOCH_RULE,
        "cut": {
            "disagreement": cut.disagreement,
            "optimum_unique": cut.optimum_unique,
            "days_with_file": cut.days_with_file,
        },
        "epochs": calendar.as_record(),
        "event_counts": dict(event_counts),
        "plan": [
            {
                "members": list(m.members),
                "n_events": m.n_events,
                "smallest_baselines": int(smallest[m.label]),
            }
            for m in plan
        ],
        "merges": steps,
        "merged_epochs": merged.as_record(),
        "merged_epoch_count": len(plan),
        "placements": {label: dict(v) for label, v in placements.items()},
        "inputs": {
            "rosters_sha256": rosters["rosters_sha256"],
            **dict(rosters["inputs"]),
            **dict(inputs),
        },
    }


def freeze_bytes(record: Mapping[str, Any]) -> bytes:
    """Return the freeze record as it is written and committed."""
    return (json.dumps(record, indent=1, sort_keys=True) + "\n").encode("utf-8")


@dataclass(frozen=True)
class Freeze:
    """A freeze record, read and checked."""

    doc: dict[str, Any]
    sha256: str

    @property
    def plan(self) -> tuple[MergedEpoch, ...]:
        """The merge plan: the epochs the check tests."""
        return tuple(
            MergedEpoch(members=tuple(p["members"]), n_events=int(p["n_events"]))
            for p in self.doc["plan"]
        )

    @property
    def merged(self) -> RosterEpochs:
        """The merged epochs' calendar, which the era-augmented match reads."""
        return RosterEpochs.from_record(self.doc["merged_epochs"])

    @property
    def calendar(self) -> RosterEpochs:
        """The cut's epochs before the merge."""
        return RosterEpochs.from_record(self.doc["epochs"])


def read_freeze(data: bytes) -> Freeze:
    """Read a freeze from its bytes, checking it is whole.

    Raises
    ------
    ValueError
        If it is not a freeze of this form, its epochs are not the E it names, its merged epochs
        are not its plan's members merged,
        its merges, made in order on its epochs, do not give its plan, a merge's reason is not the
        rule's, or a plan epoch has no placement digest.
    """
    doc = json.loads(data.decode("utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != FREEZE_SCHEMA:
        raise ValueError("not an era freeze of this form")
    for key in (
        "kind",
        "git_commit",
        "epoch_count",
        "epochs",
        "plan",
        "merges",
        "merged_epochs",
        "placements",
        "inputs",
    ):
        if key not in doc:
            raise ValueError(f"the freeze has no {key!r}")
    freeze = Freeze(doc=doc, sha256=hashlib.sha256(data).hexdigest())
    e = doc["epoch_count"]
    if isinstance(e, bool) or not isinstance(e, int) or e < 1:
        raise ValueError(f"the freeze's E is {e!r}, not a count of epochs")
    if freeze.calendar.labels != epoch_labels(e):
        raise ValueError(f"the freeze's epochs are not the {e} its E names")
    if freeze.calendar.merged([m.members for m in freeze.plan]) != freeze.merged:
        raise ValueError("the freeze's merged epochs are not its plan's members merged")
    if _replayed(freeze.calendar.labels, doc["merges"]) != [m.members for m in freeze.plan]:
        raise ValueError("the freeze's merges, made in order, do not give its plan")
    missing = [m.label for m in freeze.plan if m.label not in doc["placements"]]
    if missing:
        raise ValueError(f"the freeze has no placement digest for {missing}")
    return freeze


def _replayed(labels: Sequence[str], merges: Sequence[Mapping[str, Any]]) -> list[tuple[str, ...]]:
    """Return the epochs a freeze's merges give, made in order on its epochs.

    Raises
    ------
    ValueError
        If a merge's reason is not the rule's, or it does not join an epoch then held into the
        neighbour the rule names: the preceding one, the first epoch's the following one.
    """
    groups: list[tuple[str, ...]] = [(label,) for label in labels]
    for step in merges:
        if step.get("reason") not in MERGE_REASONS:
            raise ValueError(f"a merge's reason, {step.get('reason')!r}, is not the rule's")
        members, into = tuple(step["members"]), tuple(step["into"])
        if members not in groups:
            raise ValueError(f"the merge of {list(members)} names no epoch then held")
        i = groups.index(members)
        target = i + 1 if i == 0 else i - 1
        if target >= len(groups) or groups[target] != into:
            raise ValueError(f"{list(members)} merges into its neighbour, not into {list(into)}")
        lo, hi = sorted((i, target))
        groups[lo : hi + 1] = [groups[lo] + groups[hi]]
    return groups


def committed_freeze(repo: Path) -> bytes:
    """Return the freeze as HEAD commits it (:data:`FREEZE_REL`).

    Raises
    ------
    FileNotFoundError
        If HEAD commits no freeze, or git cannot be read.
    """
    try:
        out = subprocess.run(
            ["git", "show", f"HEAD:{FREEZE_REL}"],
            cwd=repo,
            capture_output=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise FileNotFoundError(f"git cannot be read at {repo}: {exc}") from exc
    if out.returncode != 0:
        raise FileNotFoundError(f"HEAD at {repo} commits no {FREEZE_REL}")
    return out.stdout


# ----------------------------------------------------------------------------------- replicates


def epoch_replicate(
    processed_dir: Path | str | None,
    record: Mapping[str, Any],
    *,
    window_of: WindowSource | None = None,
) -> EpochReplicate:
    """Build a placement's Test A replicate: its moved T-windows and their baselines' features.

    Through production's feature loop at τ_s = 3, as §6.8.2's replicate reads Test A, each
    window's feature computed at the headline depth alone and no whole-window echo built
    (:func:`gcpsig.supervised.phase3.features.contrast_feature_matrices`): the check reads Test A
    at depth 5 and never the echo. The features are byte-identical to the depth-6 build's leading
    levels, which this read until 2026-12-06 (``docs/optimization_ledger.md`` row 25; the owner's
    decision, ``docs/preregistration_design_notes.md`` 2026-12-06, fifth entry, item 3).
    """
    events, baselines = contrast_feature_matrices(
        processed_dir,
        placement_contrast(record),
        tau=SUBPATH_TAU_HEADLINE,
        depth=HEADLINE_DEPTH,
        window_of=window_of,
    )
    return EpochReplicate(
        event_features=events,
        baseline_features=baselines,
        sub_window_tau=SUBPATH_TAU_HEADLINE,
        window_seconds=HEADLINE_T,
    )


def era_audit(record: Mapping[str, Any], merged: RosterEpochs) -> tuple[list[int], list[list[int]]]:
    """Return each pseudo-event's epoch and each of its baselines' epochs, in the merged calendar.

    D2's per-event era audit (:func:`gcpsig.controls.runners.era_check.pool_era_shares` reads it).
    """
    events, pools = [], []
    for window, match in placement_contrast(record):
        events.append(merged.index_of(window.t_start))
        pools.append([merged.index_of(b) for b in match.baselines])
    return events, pools


# ----------------------------------------------------------------------------------- the verdict


@dataclass(frozen=True)
class EraCheckRun:
    """The era check's verdict as its driver writes it: the decision, the freeze it read, the audit.

    ``audit`` is D2's per-event era audit, by epoch: the mean, least and greatest share of a
    pseudo-event's matched baselines that share its (merged) epoch, over every replicate. It is
    reported, and decides nothing.

    ``merged_epoch_count`` is E′, the freeze's epoch count after the merge, and
    ``clean_adoption_rate`` a clean archive's probability of adopting the era-augmented match at
    it, 1 − (1 − 0.0924)^E′ (:func:`gcpsig.controls.runners.era_check.clean_adoption_rate`),
    computed from E′ here and never passed in, so the record cannot carry a rate for another
    count. The write-up reports the pair (amendment 2026-12-08, seventh entry). The rate is
    reported, and decides nothing: :func:`era_verdict_failures` and :func:`admit_era_verdict` read
    no field of it.
    """

    kind: str
    freeze_sha256: str
    check: EraCheckResult
    audit: dict[str, Any]
    merged_epoch_count: int
    clean_adoption_rate: float = field(init=False)

    def __post_init__(self) -> None:
        """Set the clean adoption rate at E′ (amendment 2026-12-08, seventh entry)."""
        object.__setattr__(
            self, "clean_adoption_rate", clean_adoption_rate(self.merged_epoch_count)
        )


def audit_summary(shares_by_epoch: Mapping[str, Sequence[float]]) -> dict[str, Any]:
    """Return the audit by epoch from each replicate's mean share: mean, least and greatest."""
    return {
        label: {
            "mean_share": float(np.mean(shares)),
            "least": float(np.min(shares)),
            "greatest": float(np.max(shares)),
            "replicates": len(shares),
        }
        for label, shares in shares_by_epoch.items()
    }


# ------------------------------------------------------ the verdict, as its four readers read it


@dataclass(frozen=True)
class EraDecision:
    """What a real run that makes or rebuilds a §4.5 match takes from the era check.

    The run is Phase 3's, Phase 5's, the supplementaries' or the battery's
    (:func:`admit_era_verdict`). Whether to match within epochs, on which epochs, and what its
    record carries (``era_check``).
    """

    adopted: bool
    epochs: RosterEpochs | None
    record: dict[str, Any]


def era_verdict_failures(envelope: Mapping[str, Any], freeze: Freeze) -> list[str]:
    """Return every reason the envelope is not the registered check's verdict on ``freeze``.

    The decision is re-derived from the stored p-values (:func:`era_check_verdict` on the freeze's
    plan, at the configuration the verdict echoes), so a verdict whose decision its own p-values do
    not give is refused, as is one on another freeze, a dry run's, or an unregistered one.
    """
    failures: list[str] = []
    if envelope.get("control_id") != ERA_CHECK_ID:
        return [f"it is not the era check's verdict (control id {envelope.get('control_id')!r})"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    if result.get("kind") != REAL:
        failures.append(f"it is a {result.get('kind')!r} run, not a real one")
    if result.get("freeze_sha256") != freeze.sha256:
        failures.append("it was composed on another freeze than the one HEAD commits")
    check = result.get("check")
    if not isinstance(check, Mapping):
        return [*failures, "it has no check"]
    if check.get("registered") is not True:
        failures.append("its configuration was not the registered one")
    echo = check.get("config_echo") or {}
    p_values = {v["epoch"]: v["p_values"] for v in check.get("epochs", [])}
    try:
        again = era_check_verdict(
            p_values,
            plan=freeze.plan,
            c_phi=float(echo["c_phi"]),
            depth=int(echo["depth"]),
            T_seconds=int(echo["T_seconds"]),
            B=int(echo["B"]),
            alpha=float(echo["alpha"]),
            seed=int(echo["seed"]),
            exploratory_reason=echo.get("exploratory_reason"),
        )
    except (KeyError, TypeError, ValueError, LookupError) as exc:
        return [*failures, f"its decision cannot be re-derived: {exc}"]
    if (
        again.adopt_era_augmented_match is not check.get("adopt_era_augmented_match")
        or list(again.failing_epochs) != list(check.get("failing_epochs", []))
        or again.registered is not check.get("registered")
    ):
        failures.append("its decision is not the one its p-values give")
    return failures


def admit_era_verdict(
    verdict: Path | None,
    *,
    freeze_bytes_committed: bytes,
    git_head: str,
    processed_dir: Path | str,
    c_phi: float,
    epoch_count: int,
) -> EraDecision:
    """Hold a real run making a §4.5 match until it has a valid era verdict; return what it decides.

    Its callers are the four real runs that make or rebuild one: Phase 3's
    (``scripts/study1_phase3_run.py``), Phase 5's (``scripts/study1_phase5_run.py``), §7.8's
    supplementaries' (``scripts/study1_supplementaries_run.py``) and §6.9's battery's
    (``scripts/study1_battery_run.py``), each of which exits 3 on this error. The verdict must be
    the registered check's (:func:`era_verdict_failures`, so a dry run's is refused), composed at
    ``git_head`` on the freeze HEAD commits, at K's c (``c_phi``), on a freeze cut at K's E
    (``epoch_count``) and at :data:`~gcpsig.eventset.epochs.ERA_EPOCH_COUNT`, E being ten by rule
    (amendment 2026-12-08, seventh entry; review round 7's E guard), and the archive the run reads must be the cleaned archive the freeze read
    its index from, by its parquet files' sha256s. When it adopts the era-augmented match, the run
    matches within the freeze's merged epochs: Phase 3's every §4.5 match, and Phase 5's, its
    exact active-egg-set preference and its ±2 fallback both drawn from the event's epoch, and the
    supplementaries' and the battery's rebuilds of both (§6.7, §10; amendment 2026-12-06, fourth
    entry).

    Raises
    ------
    EraCheckHoldError
        If any of that fails: the run waits (fail closed).
    """
    if verdict is None:
        raise EraCheckHoldError(
            "a real run names the era check's verdict (§7.8-D2): none was given"
        )
    path = Path(verdict)
    if not path.is_file():
        raise EraCheckHoldError(f"{path} does not exist: the era check has not run")
    try:
        freeze = read_freeze(freeze_bytes_committed)
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise EraCheckHoldError(f"the era freeze or verdict does not read: {exc}") from None
    failures = (
        era_verdict_failures(envelope, freeze)
        if isinstance(envelope, dict)
        else ["it is not a JSON object"]
    )
    if isinstance(envelope, dict) and envelope.get("git_commit") != git_head:
        failures.append(f"it was composed at {envelope.get('git_commit')!r}, not at {git_head!r}")
    if freeze.doc["kind"] != REAL:
        failures.append("the committed freeze is a dry run's")
    if freeze.doc.get("epoch_count") != epoch_count:
        failures.append(
            f"the freeze is cut at E = {freeze.doc.get('epoch_count')}, K's is {epoch_count}"
        )
    if freeze.doc.get("epoch_count") != ERA_EPOCH_COUNT:
        failures.append(
            f"the freeze is cut at E = {freeze.doc.get('epoch_count')}, not at "
            f"{ERA_EPOCH_COUNT}: E is ten by rule (amendment 2026-12-08, seventh entry)"
        )
    if isinstance(envelope, dict):
        echo = ((envelope.get("result") or {}).get("check") or {}).get("config_echo") or {}
        if echo.get("c_phi") != c_phi:
            failures.append(f"it was scored at c = {echo.get('c_phi')!r}, the run's is {c_phi!r}")
    if freeze.doc["inputs"].get("parquet_sha256") != _parquet_digests(Path(processed_dir)):
        failures.append("the archive is not the cleaned archive the freeze read its index from")
    if failures:
        raise EraCheckHoldError(f"{path} does not release the run: " + "; ".join(failures))
    adopted = bool(envelope["result"]["check"]["adopt_era_augmented_match"])
    return EraDecision(
        adopted=adopted,
        epochs=freeze.merged if adopted else None,
        record={
            "path": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "freeze_sha256": freeze.sha256,
            "adopted": adopted,
            "failing_epochs": list(envelope["result"]["check"]["failing_epochs"]),
            "merged_epochs": freeze.doc["merged_epochs"],
        },
    )


#: The fields of a run's ``era_check`` record (:attr:`EraDecision.record`) that say what it read:
#: the verdict and the freeze by sha256, the decision and its epochs. ``path`` is where the run
#: found the verdict, and two runs reading one verdict may name it by different paths.
ERA_RECORD_FIELDS: Final[tuple[str, ...]] = (
    "sha256",
    "freeze_sha256",
    "adopted",
    "failing_epochs",
    "merged_epochs",
)


def era_record_failures(phase3: object, phase5: object) -> list[str]:
    """Return why Phase 3's and Phase 5's records did not take one era decision; empty if they did.

    Each real run records the decision :func:`admit_era_verdict` released it on (``era_check``),
    and §10 adopts the era match in every §4.5 match the main-set analyses make, Phase 3's and
    Phase 5's (amendment 2026-12-06, fourth entry), so the two must have read one verdict on one
    freeze and taken one decision: each of :data:`ERA_RECORD_FIELDS` held by both, and equal. Two
    records that read none (``None``: a run before the era hold was built) agree; a record that
    read one beside a record that read none does not.
    """
    if phase3 is None and phase5 is None:
        return []
    failures: list[str] = []
    records: list[Mapping[str, Any]] = []
    for phase, record in (("Phase 3", phase3), ("Phase 5", phase5)):
        if not isinstance(record, Mapping):
            failures.append(f"{phase}'s record names no era decision ({record!r})")
        elif missing := [k for k in ERA_RECORD_FIELDS if k not in record]:
            failures.append(f"{phase}'s era decision has no {missing}")
        else:
            records.append(record)
    if failures:
        return failures
    first, second = records
    differ = [k for k in ERA_RECORD_FIELDS if first[k] != second[k]]
    if differ:
        return [f"Phase 3 and Phase 5 read different era decisions: their {differ} differ"]
    return []
