"""§7.8-D2's era freeze: the merge plan from placements, the freeze record, and Phase 3's admission.

Oracles:

- **the merge rule itself:** :func:`merge_plan` with every group's baseline floor known is
  :func:`gcpsig.controls.runners.era_check.merge_small_epochs` on the same table, and the groups it
  reports owed are the ones that rule asks about, in its order, worked by hand here;
- **the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C)**
  (amendment 2026-12-10, third entry): an epoch where some event has no possible placement within it
  merges as too small to test, decided from the enumeration and never by a draw, and is owed no
  placement; the enumeration's counts and first placements are worked by hand from the fixture's
  dates (a one-day epoch's only shift, 0, overlaps the event's own window; a pool whose every
  candidate is event time gives no baseline); and an epoch one of whose seeded placements cannot be
  drawn merges too, once its placements are all recorded, the freeze naming the replicate;
- **the freeze's own content:** a record read back is the record written, and a record whose merged
  epochs are not its plan's, or that misses a placement digest, is refused;
- **the decision's re-derivation:** a verdict whose decision is not the one its own p-values give,
  computed again by :func:`era_check_verdict`, is refused, as is each other way it can fail to be
  the registered check's verdict on the committed freeze (one cell each);
- **§6.8.2's placement and the amendment's words** for a group's placement: every moved date in the
  group's span, every baseline in the whole pool, and the record a placement is written as reads
  back as the same contrast.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest

import gcpsig.controls.runners.shuffled_event as se
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners.era_check import (
    NO_PLACEMENT,
    NOT_DRAWN,
    TOO_FEW_BASELINES,
    TOO_FEW_EVENTS,
    MergedEpoch,
    MergeStep,
    merge_small_epochs,
)
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from tests.controls import era_records as er

HEAD = "c" * 40
COUNTS = [("e00", 5), ("e01", 1), ("e02", 4)]


def _placed(table: dict[tuple[str, ...], int]) -> ef.Placed:
    return table.get


def _every(_members: tuple[str, ...]) -> bool:
    """Every group's events each have a placement: the merge rule's three counts alone."""
    return True


def _all_drawn(_members: tuple[str, ...]) -> int | None:
    """Every group's seeded placements were drawn: none gave up."""
    return None


class TestTheMergePlan:
    def test_with_every_floor_known_it_is_the_merge_rule(self) -> None:
        table = {("e00",): 30, ("e02",): 1, ("e00", "e01"): 40, ("e00", "e01", "e02"): 60}
        want = merge_small_epochs(COUNTS, smallest_baselines=lambda g: table[g])
        assert ef.merge_plan(COUNTS, _placed(table), _every, _all_drawn) == want
        assert want == (MergedEpoch(("e00", "e01", "e02"), 10),)
        assert ef.pending_groups(COUNTS, _placed(table), _every, _all_drawn) == ()

    def test_first_every_lone_epoch_the_rule_will_ask_about(self) -> None:
        """e01 has one event, so the rule merges it without asking; e00 and e02 are asked."""
        assert ef.pending_groups(COUNTS, _placed({}), _every, _all_drawn) == (("e00",), ("e02",))

    def test_then_the_merged_group_the_rule_asks_about_next(self) -> None:
        """e00 passes; e01 is too small and joins e00; the rule asks about e00+e01 next."""
        table: dict[tuple[str, ...], int] = {("e00",): 30, ("e02",): 30}
        assert ef.pending_groups(COUNTS, _placed(table), _every, _all_drawn) == (("e00", "e01"),)
        with pytest.raises(ef.PendingGroupsError) as owed:
            ef.merge_plan(COUNTS, _placed(table), _every, _all_drawn)
        assert owed.value.groups == (("e00", "e01"),)

    def test_a_merged_group_is_owed_alone_while_a_lone_epoch_waits(self) -> None:
        """e00 placed and passing, e01 joins it before e02 is reached: the rule's next question
        is e00+e01, and only that group is owed; e02 is asked after it."""
        assert ef.pending_groups(COUNTS, _placed({("e00",): 30}), _every, _all_drawn) == (
            ("e00", "e01"),
        )
        then = {("e00",): 30, ("e00", "e01"): 40}
        assert ef.pending_groups(COUNTS, _placed(then), _every, _all_drawn) == (("e02",),)

    def test_a_lone_epoch_already_placed_is_not_owed_again(self) -> None:
        counts = [("e00", 5), ("e01", 4), ("e02", 4)]
        assert ef.pending_groups(counts, _placed({("e01",): 30}), _every, _all_drawn) == (
            ("e00",),
            ("e02",),
        )

    def test_a_floor_too_small_to_test_merges(self) -> None:
        """e02's sets have one matched baseline: below two, it joins e00+e01."""
        table = {("e00",): 30, ("e02",): 1, ("e00", "e01"): 40}
        assert ef.pending_groups(COUNTS, _placed(table), _every, _all_drawn) == (
            ("e00", "e01", "e02"),
        )


class TestAnEpochWithAnEventWithNoPlacement:
    """The owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C),
    amendment 2026-12-10, third entry: an epoch where some event has no possible placement within it
    is too small to test. It merges into the
    preceding epoch (the first into the following one) under the existing rule, re-applied, and is
    decided from the enumeration, so its placements are never asked for. Oracle: the rule's words,
    worked by hand on three epochs, e01 holding two events and no placement for one of them."""

    COUNTS = (("e00", 5), ("e01", 2), ("e02", 4))

    def test_it_merges_into_the_preceding_epoch_and_no_placement_is_asked(self) -> None:
        placeable = {("e00",): True, ("e01",): False, ("e02",): True, ("e00", "e01"): True}
        placed = {("e00",): 30, ("e02",): 30, ("e00", "e01"): 40}
        asked: list[tuple[str, ...]] = []

        def counted(members: tuple[str, ...]) -> int | None:
            asked.append(members)
            return placed.get(members)

        plan, steps = ef.merge_decision(self.COUNTS, counted, placeable.get, _all_drawn)
        assert plan == (MergedEpoch(("e00", "e01"), 7), MergedEpoch(("e02",), 4))
        assert steps == (MergeStep(("e01",), NO_PLACEMENT, ("e00",)),)
        assert ("e01",) not in asked and ("e00", "e01") in asked
        assert ef.merge_plan(self.COUNTS, placed.get, placeable.get, _all_drawn) == plan
        # The mirror: e01 placeable, its own floor read, and nothing merges.
        placeable[("e01",)], placed[("e01",)] = True, 30
        assert ef.merge_decision(self.COUNTS, placed.get, placeable.get, _all_drawn) == (
            tuple(MergedEpoch((label,), n) for label, n in self.COUNTS),
            (),
        )

    def test_the_first_epoch_merges_into_the_following_one(self) -> None:
        placeable = {("e00",): False, ("e00", "e01"): True, ("e02",): True}
        placed = {("e00", "e01"): 40, ("e02",): 30}
        plan, steps = ef.merge_decision(self.COUNTS, placed.get, placeable.get, _all_drawn)
        assert plan == (MergedEpoch(("e00", "e01"), 7), MergedEpoch(("e02",), 4))
        assert steps == (MergeStep(("e00",), NO_PLACEMENT, ("e01",)),)

    def test_the_enumeration_is_owed_first_and_the_placements_only_where_it_finds_them(
        self,
    ) -> None:
        def none(_members: tuple[str, ...]) -> bool | None:
            return None

        assert ef.pending_groups(self.COUNTS, _placed({}), none, _all_drawn) == (
            ("e00",),
            ("e01",),
            ("e02",),
        )
        with pytest.raises(ef.PendingGroupsError):
            ef.merge_plan(self.COUNTS, _placed({}), none, _all_drawn)
        placeable: dict[tuple[str, ...], bool] = {("e00",): True, ("e01",): False, ("e02",): True}
        # e01's enumeration found an event with no placement: no placement of it is owed.
        assert ef.pending_groups(self.COUNTS, _placed({}), placeable.get, _all_drawn) == (
            ("e00",),
            ("e02",),
        )
        placed: dict[tuple[str, ...], int] = {("e00",): 30, ("e02",): 30}
        assert ef.pending_groups(self.COUNTS, _placed(placed), placeable.get, _all_drawn) == (
            ("e00", "e01"),
        )
        placeable[("e00", "e01")] = True
        assert ef.pending_groups(self.COUNTS, _placed(placed), placeable.get, _all_drawn) == (
            ("e00", "e01"),
        )
        placed[("e00", "e01")] = 40
        assert ef.pending_groups(self.COUNTS, _placed(placed), placeable.get, _all_drawn) == ()


class TestASeededPlacementThatCannotBeDrawn:
    """The owner's decision of 2026-12-10 on round 7's I1 and set F's joint case (option C),
    amendment 2026-12-10, third entry: an epoch any of whose seeded placements cannot be drawn is
    too small to test, and merges under the existing rule. It is asked once the epoch's placements
    are all recorded, after its enumeration and before its baselines. Oracle: the decision's words,
    worked by hand on three epochs, every epoch's floor 30 so that no other case merges one."""

    COUNTS = (("e00", 5), ("e01", 2), ("e02", 4))
    PLACED: ClassVar[dict[tuple[str, ...], int]] = {
        ("e00",): 30,
        ("e01",): 30,
        ("e02",): 30,
        ("e00", "e01"): 40,
        ("e01", "e02"): 40,
    }

    def test_it_merges_into_the_preceding_epoch(self) -> None:
        undrawn: dict[tuple[str, ...], int] = {("e01",): 7}
        plan, steps = ef.merge_decision(self.COUNTS, self.PLACED.get, _every, undrawn.get)
        assert plan == (MergedEpoch(("e00", "e01"), 7), MergedEpoch(("e02",), 4))
        assert steps == (MergeStep(("e01",), NOT_DRAWN, ("e00",)),)
        # The mirror: every placement of e01 drawn, and nothing merges.
        assert ef.merge_decision(self.COUNTS, self.PLACED.get, _every, _all_drawn) == (
            tuple(MergedEpoch((label,), n) for label, n in self.COUNTS),
            (),
        )

    def test_the_first_epoch_merges_into_the_following_one_whatever_its_replicate(self) -> None:
        """Replicate 0 is a replicate: the first epoch's placement 0 not drawn merges it."""
        undrawn: dict[tuple[str, ...], int] = {("e00",): 0}
        plan, steps = ef.merge_decision(self.COUNTS, self.PLACED.get, _every, undrawn.get)
        assert steps == (MergeStep(("e00",), NOT_DRAWN, ("e01",)),)
        assert plan == (MergedEpoch(("e00", "e01"), 7), MergedEpoch(("e02",), 4))

    def test_it_is_asked_only_once_the_placements_are_all_recorded(self) -> None:
        """Until e01's placements are all recorded the rule cannot know whether each was drawn:
        e01 is owed, and whether its placements were drawn is not read."""
        asked: list[tuple[str, ...]] = []

        def undrawn(members: tuple[str, ...]) -> int | None:
            asked.append(members)
            return None

        placed: dict[tuple[str, ...], int] = {("e00",): 30}
        assert ef.pending_groups(self.COUNTS, placed.get, _every, undrawn) == (("e01",), ("e02",))
        assert asked == [("e00",)]

    def test_an_epoch_with_no_placement_is_not_asked(self) -> None:
        """The enumeration is asked first: an epoch it merges is never asked about its draws."""
        asked: list[tuple[str, ...]] = []

        def undrawn(members: tuple[str, ...]) -> int | None:
            asked.append(members)
            return None

        ef.merge_decision(self.COUNTS, self.PLACED.get, lambda m: m != ("e01",), undrawn)
        assert ("e01",) not in asked and ("e00", "e01") in asked

    def test_the_freeze_records_the_replicate_that_could_not_be_drawn(self) -> None:
        three = er.cut_at(3)["calendar"]
        plan = (MergedEpoch(("e00", "e01"), 8), MergedEpoch(("e02",), 3))
        steps = (MergeStep(("e01",), NOT_DRAWN, ("e00",)),)
        doc = er.freeze_doc(calendar=three, plan=plan, merges=steps, not_drawn={"e01": 0})
        freeze = ef.read_freeze(ef.freeze_bytes(doc))
        assert freeze.doc["merges"] == [
            {"members": ["e01"], "reason": NOT_DRAWN, "into": ["e00"], "replicate_not_drawn": 0}
        ]
        # A merge for a placement that could not be drawn that names no replicate is not written.
        with pytest.raises(ValueError):
            er.freeze_doc(calendar=three, plan=plan, merges=steps)

    def test_a_draw_that_gives_up_is_recorded_and_any_other_error_raised(self) -> None:
        """Set F's shape (d) on e01, 03-10 .. 03-13: events 3 and 4 alone each have one shift,
        both to 03-12 at 10:00 (03-13 holds no cell at 10:00), so no placement of both exists and
        the draw gives up: its record says so. The mirror: with 03-13 whole, event 3 may take
        03-12 or 03-13 and event 4 the other, and the draw is recorded. A pool span that does not
        hold the group's is an error of the call, not a placement, and is raised."""
        registry = er.joint_registry(1)
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, er.JOINT_FIRST, er.JOINT_LAST + timedelta(days=1)),
            last_day=er.SMALL_LAST,
        )
        pool = (er.SMALL_FIRST, er.SMALL_LAST)
        kw: dict[str, Any] = {"pool": pool, "replicate": 0}
        gapped = er.gapped_index(er.JOINT_LAST, 10)
        record = ef.group_placement_record(registry, planned, cal, ("e01",), index=gapped, **kw)
        assert ef.is_not_drawn(record)
        assert (record["group"], record["replicate"]) == ("e01", 0)
        drawn = ef.group_placement_record(
            registry, planned, cal, ("e01",), index=er.full_index(), **kw
        )
        assert not ef.is_not_drawn(drawn)
        assert sorted(e["days"] for e in drawn["events"]) in ([1, 3], [2, 2])
        with pytest.raises(ValueError):
            ef.group_placement_record(
                registry,
                planned,
                cal,
                ("e01",),
                index=gapped,
                pool=(er.JOINT_FIRST + timedelta(days=1), er.SMALL_LAST),
                replicate=0,
            )


def _hour(day: date, hour: int, n: int, *, days: tuple[int, ...] = (0,)) -> EventRecord:
    """Event ``n``: one hour from ``hour`` o'clock UTC, on ``day`` and each day ``days`` after."""
    start = datetime(day.year, day.month, day.day, hour, tzinfo=UTC)
    return dataclasses.replace(
        er._event(n, start),
        windows=tuple(
            (start + timedelta(days=k), start + timedelta(days=k, hours=1, seconds=-1))
            for k in days
        ),
    )


class TestTheEnumeration:
    """:func:`ef.group_shifts`: each event's shifts within a group and its first placement, the
    placement's own tests for it alone, its §4.5 baseline among them (amendment 2026-12-10, third
    entry: decided by enumeration, not by a draw). Oracle: counts and first shifts worked by hand
    from the dates, each case isolating one test. The pool is the whole small main set, where every
    shift's T-window has candidates on other weeks, except where a case narrows it."""

    @staticmethod
    def _shifts(
        registry: EventRegistry,
        cal: RosterEpochs,
        members: tuple[str, ...],
        index: ArchiveIndex,
        pool: tuple[date, date] = (er.SMALL_FIRST, er.SMALL_LAST),
    ) -> list[tuple[int, int, int | None]]:
        planned = ef.main_set_plan(registry)
        return ef.group_shifts(registry, planned, cal, members, index=index, pool=pool)

    def test_a_one_day_epoch_has_none_its_own_window_refuses_its_only_shift(self) -> None:
        """e01 is 2001-01-20 alone: the one whole-day shift, 0, leaves event 1 on its own registered
        window. Merged with the 19 days before it, every shift but 0 places it: 19."""
        registry = EventRegistry(events=(_hour(date(2001, 1, 20), 3, 1),))
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, date(2001, 1, 20), date(2001, 1, 21)),
            last_day=er.SMALL_LAST,
        )
        index = er.full_index()
        assert self._shifts(registry, cal, ("e01",), index) == [(1, 0, None)]
        assert self._shifts(registry, cal, ("e00", "e01"), index) == [(1, 19, -19)]

    def test_another_event_s_window_refuses_the_shift_onto_it(self) -> None:
        """Events 1 and 2 at 03:00 on 01-10 and 01-12; the group is those three days. Each has one
        shift onto 01-11: the other two days hold its own window and the other's."""
        registry = EventRegistry(
            events=(_hour(date(2001, 1, 10), 3, 1), _hour(date(2001, 1, 12), 3, 2))
        )
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, date(2001, 1, 10), date(2001, 1, 13)),
            last_day=er.SMALL_LAST,
        )
        assert self._shifts(registry, cal, ("e01",), er.full_index()) == [(1, 1, 1), (2, 1, -1)]

    def test_a_day_the_archive_does_not_admit_refuses_the_shift_onto_it(self) -> None:
        """The same 20 days as the first case, the index holding no cell before 01-15: the five
        days from 01-15 to 01-19 are left, so five shifts (0 is the event's own window)."""
        registry = EventRegistry(events=(_hour(date(2001, 1, 20), 3, 1),))
        cal = RosterEpochs(
            labels=("e00", "e01"),
            starts=(er.SMALL_FIRST, date(2001, 1, 21)),
            last_day=er.SMALL_LAST,
        )
        full = er.full_index()
        ragged = ArchiveIndex(
            first_day=full.first_day,
            last_day=full.last_day,
            days={d: c for d, c in full.days.items() if d >= date(2001, 1, 15)},
        )
        assert self._shifts(registry, cal, ("e00",), full) == [(1, 19, -19)]
        assert self._shifts(registry, cal, ("e00",), ragged) == [(1, 5, -5)]

    def test_a_schedule_longer_than_the_group_has_none(self) -> None:
        """Event 1's schedule is two windows two days apart, three days in all; a two-day group
        cannot hold it at any shift, and is counted as none, not refused. Three days hold it at
        one shift, 0, its own windows: none either; four days hold it at one other."""
        registry = EventRegistry(events=(_hour(date(2001, 1, 10), 3, 1, days=(0, 2)),))

        def cal(last: date) -> RosterEpochs:
            return RosterEpochs(
                labels=("e00", "e01", "e02"),
                starts=(er.SMALL_FIRST, date(2001, 1, 10), last + timedelta(days=1)),
                last_day=er.SMALL_LAST,
            )

        index = er.full_index()
        assert self._shifts(registry, cal(date(2001, 1, 11)), ("e01",), index) == [(1, 0, None)]
        assert self._shifts(registry, cal(date(2001, 1, 12)), ("e01",), index) == [(1, 0, None)]
        assert self._shifts(registry, cal(date(2001, 1, 13)), ("e01",), index) == [(1, 1, 1)]

    def test_a_shift_with_no_baseline_is_not_a_placement(self) -> None:
        """Event 1 runs 10:00 to 12:59 on 01-10, its T-window in the middle, from 11:22:30. The
        group is 01-10 .. 01-13, and its shifts 1, 2 and 3 are clear and admitted (0 is its own
        window). With the group's four days as the pool, a candidate must fall on the T-window's
        weekday, so on its own day, and within an hour of it, so inside the event's own three
        hours, which are event time: no shift has a baseline, and the event has no placement. With
        the whole main set as the pool, other weeks hold candidates, and shift 1 places it."""
        registry = EventRegistry(events=(er._event(1, datetime(2001, 1, 10, 10, tzinfo=UTC), 3),))
        (window,) = ef.main_set_plan(registry)
        assert window.t_start == datetime(2001, 1, 10, 11, 22, 30, tzinfo=UTC)
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, date(2001, 1, 10), date(2001, 1, 14)),
            last_day=er.SMALL_LAST,
        )
        index = er.full_index()
        own = (date(2001, 1, 10), date(2001, 1, 13))
        alone = self._shifts(registry, cal, ("e01",), index, pool=own)
        assert alone == [(1, 3, None)]
        # The record names it as an event with no placement, though it has shifts.
        assert ef.events_without_a_place(ef.shifts_record(("e01",), alone)) == [1]
        whole = self._shifts(registry, cal, ("e01",), index)
        assert whole == [(1, 3, 1)]
        assert ef.events_without_a_place(ef.shifts_record(("e01",), whole)) == []

    def test_every_shift_a_placement_draws_is_one_it_counts(self) -> None:
        """The enumeration reads the draw's own rules: on the ragged index, every event's drawn
        shift over 20 replicates is among the shifts :func:`se.admissible_shifts` lists for it."""
        registry = er.small_registry()
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(labels=("e00",), starts=(er.SMALL_FIRST,), last_day=er.SMALL_LAST)
        full = er.full_index()
        ragged = ArchiveIndex(
            first_day=full.first_day,
            last_day=full.last_day,
            days={d: c for d, c in full.days.items() if (d - full.first_day).days % 3},
        )
        allowed = {
            w.event_id: set(
                se.admissible_shifts(
                    registry,
                    w,
                    index=ragged,
                    first_day=er.SMALL_FIRST,
                    last_day=er.SMALL_LAST,
                    tau=3,
                )
            )
            for w in planned
        }
        refused = 0
        for r in range(20):
            placement = ef.draw_group_placement(
                registry,
                planned,
                cal,
                ("e00",),
                index=ragged,
                pool=(er.SMALL_FIRST, er.SMALL_LAST),
                replicate=r,
            )
            for e in placement.events:
                assert e.days in allowed[e.event_id]
            refused += placement.redraws["admission"]
        assert refused > 0  # the ragged days were drawn, and refused, so the rule was exercised


class TestTheFreezeRecord:
    def test_it_reads_back_as_written(self) -> None:
        data = er.freeze_bytes()
        freeze = ef.read_freeze(data)
        assert freeze.plan == er.PLAN
        assert freeze.calendar == er.CALENDAR
        assert freeze.merged == er.CALENDAR.merged([m.members for m in er.PLAN])
        assert freeze.doc["epoch_count"] == er.EPOCH_COUNT
        assert ef.freeze_bytes(freeze.doc) == data

    def _tampered(self, change: Any) -> bytes:
        doc = er.freeze_doc()
        change(doc)
        return ef.freeze_bytes(doc)

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d.update(schema=1),
            lambda d: d.pop("plan"),
            lambda d: d["placements"].pop("e00"),
            lambda d: d.update(merged_epochs=er.CALENDAR.as_record()),
            lambda d: d.pop("merges"),
            lambda d: d.pop("epoch_count"),
            lambda d: d.update(epoch_count=9),
            lambda d: d.update(epoch_count=True),
            lambda d: d.update(epoch_count="10"),
            lambda d: d.update(merges=[]),
            lambda d: d["merges"][0].update(reason="a reason of its own"),
            lambda d: d["merges"][0].update(into=["e00"]),
            lambda d: d["merges"][0].update(members=["e03"]),
        ],
        ids=[
            "schema",
            "no-plan",
            "no-placement-digest",
            "merged-not-the-plan-s",
            "no-merges",
            "no-e",
            "e-not-its-epochs-count",
            "e-a-bool",
            "e-a-string",
            "merges-not-giving-the-plan",
            "a-reason-not-the-rule-s",
            "into-not-its-neighbour",
            "an-epoch-not-held",
        ],
    )
    def test_a_record_that_is_not_whole_is_refused(self, change: Any) -> None:
        with pytest.raises(ValueError):
            ef.read_freeze(self._tampered(change))

    def test_it_records_each_merge_and_why(self) -> None:
        """Each merge the rule made, in order, with its reason, as :func:`ef.merge_decision`
        returns it (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case
        (option C), amendment 2026-12-10, third entry: the freeze records why each epoch merged)."""
        merges = ef.read_freeze(er.freeze_bytes()).doc["merges"]
        assert merges[:2] == [
            {"members": ["e02"], "reason": TOO_FEW_BASELINES, "into": ["e01"]},
            {"members": ["e03"], "reason": TOO_FEW_EVENTS, "into": ["e01", "e02"]},
        ]
        assert len(merges) == 8 and merges[-1]["into"] == [f"e0{k}" for k in range(1, 9)]
        # By hand on a cut of three epochs.
        three = er.cut_at(3)["calendar"]
        plan = (MergedEpoch(("e00", "e01"), 8), MergedEpoch(("e02",), 3))
        steps = (MergeStep(("e01",), NO_PLACEMENT, ("e00",)),)
        doc = er.freeze_doc(
            calendar=three, plan=plan, merges=steps, without_a_place={"e01": [3, 4]}
        )
        freeze = ef.read_freeze(ef.freeze_bytes(doc))
        assert freeze.doc["merges"] == [
            {
                "members": ["e01"],
                "reason": NO_PLACEMENT,
                "into": ["e00"],
                "events_without_a_place": [3, 4],
            }
        ]
        assert [m.label for m in freeze.plan] == ["e00+e01", "e02"]
        # A merge for an event with no placement that names none is not written.
        with pytest.raises(ValueError):
            er.freeze_doc(calendar=three, plan=plan, merges=steps)
        # Nor does a chain of merges the rule would not make read, though it gives the plan: e01
        # into the following epoch, where the rule merges it into the preceding one.
        whole = (MergedEpoch(("e00", "e01", "e02"), 11),)
        wrong = (
            MergeStep(("e01",), TOO_FEW_EVENTS, ("e02",)),
            MergeStep(("e00",), TOO_FEW_EVENTS, ("e01", "e02")),
        )
        with pytest.raises(ValueError):
            ef.read_freeze(ef.freeze_bytes(er.freeze_doc(calendar=three, plan=whole, merges=wrong)))
        # The mirror: e01 into e00, then the first epoch, e00+e01, into the following one, reads.
        right = (
            MergeStep(("e01",), TOO_FEW_EVENTS, ("e00",)),
            MergeStep(("e00", "e01"), TOO_FEW_EVENTS, ("e02",)),
        )
        assert (
            ef.read_freeze(
                ef.freeze_bytes(er.freeze_doc(calendar=three, plan=whole, merges=right))
            ).plan
            == whole
        )


def _envelope(tmp_path: Path, data: bytes, **kw: Any) -> dict[str, Any]:
    path = er.write_era_verdict(tmp_path / "era_check.json", data, git_commit=HEAD, **kw)
    doc: dict[str, Any] = json.loads(path.read_text())
    return doc


class TestTheVerdictIsReDerived:
    def test_a_faithful_verdict_has_no_failure(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        assert ef.era_verdict_failures(_envelope(tmp_path, data), ef.read_freeze(data)) == []

    def _fails(self, envelope: dict[str, Any], data: bytes) -> None:
        assert ef.era_verdict_failures(envelope, ef.read_freeze(data)) != []

    def test_a_flipped_decision(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["adopt_era_augmented_match"] = True
        self._fails(env, data)

    def test_p_values_that_do_not_give_the_decision(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["epochs"][0]["p_values"] = [1e-4] * 200
        self._fails(env, data)

    def test_failing_epochs_that_are_not_the_p_values(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data, failing=("e00",))
        env["result"]["check"]["failing_epochs"] = [er.REST]
        self._fails(env, data)

    def test_a_dry_run_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        self._fails(_envelope(tmp_path, data, kind=ef.STAND_IN), data)

    def test_another_freeze_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        other = er.freeze_bytes(parquet={"x.parquet": "9" * 64})
        self._fails(_envelope(tmp_path, other), data)

    def test_an_unregistered_one(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["registered"] = False
        self._fails(env, data)

    def test_a_faithful_verdict_below_the_floors(self, tmp_path: Path) -> None:
        """Fifty replicates an epoch, composed with a reason: the decision is the one its p-values
        give and it records itself unregistered, consistently, so only the registered check
        refuses it."""
        data = er.freeze_bytes()
        plan = ef.read_freeze(data).plan
        env = _envelope(
            tmp_path,
            data,
            p_values=er.era_p_values(plan, n=50),
            exploratory_reason="a sub-floor verdict",
        )
        assert env["result"]["check"]["registered"] is False
        self._fails(env, data)

    def test_another_control_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["control_id"] = "§6.8.2"
        self._fails(env, data)

    def test_a_config_echo_that_cannot_be_read(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        del env["result"]["check"]["config_echo"]["B"]
        self._fails(env, data)


class TestAdmission:
    """:func:`admit_era_verdict`, the library half of the era check's hold (the driver's half is
    ``tests/supervised/phase3/test_era_hold.py``)."""

    def _admit(
        self, tmp_path: Path, verdict: Path | None, data: bytes, **kw: Any
    ) -> ef.EraDecision:
        args: dict[str, Any] = {
            "freeze_bytes_committed": data,
            "git_head": HEAD,
            "processed_dir": tmp_path / "processed",
            "c_phi": 0.5,
            "epoch_count": er.EPOCH_COUNT,
        }
        return ef.admit_era_verdict(verdict, **{**args, **kw})

    def test_a_passing_verdict_releases_without_the_era_match(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        decision = self._admit(tmp_path, path, data)
        assert decision.adopted is False and decision.epochs is None
        assert decision.record["freeze_sha256"] == ef.read_freeze(data).sha256

    def test_a_failing_verdict_releases_with_the_merged_epochs(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD, failing=("e00",))
        decision = self._admit(tmp_path, path, data)
        assert decision.adopted is True
        assert decision.epochs == RosterEpochs(
            labels=("e00", er.REST),
            starts=(date(2000, 1, 1), date(2005, 1, 1)),
            last_day=date(2015, 12, 31),
        )
        assert decision.record["failing_epochs"] == ["e00"]

    @pytest.mark.parametrize(
        "cell",
        [
            "none",
            "absent",
            "other-commit",
            "dry-freeze",
            "archive",
            "c",
            "E",
            "E-not-ten",
            "unreadable-freeze",
            "not-json",
        ],
    )
    def test_each_failure_holds_the_run(self, tmp_path: Path, cell: str) -> None:
        data = er.freeze_bytes()
        path: Path | None = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        kw: dict[str, Any] = {}
        if cell == "none":
            path = None
        elif cell == "absent":
            path = tmp_path / "nothing.json"
        elif cell == "other-commit":
            kw["git_head"] = "d" * 40
        elif cell == "dry-freeze":
            kw["freeze_bytes_committed"] = er.freeze_bytes(kind=ef.STAND_IN)
            path = er.write_era_verdict(
                tmp_path / "w.json", kw["freeze_bytes_committed"], git_commit=HEAD
            )
        elif cell == "archive":
            (tmp_path / "processed").mkdir()
            (tmp_path / "processed" / "2001.parquet").write_bytes(b"not the frozen archive")
        elif cell == "c":
            kw["c_phi"] = 1.0
        elif cell == "E":
            kw["epoch_count"] = er.EPOCH_COUNT - 1
        elif cell == "E-not-ten":
            # The freeze and the caller's K agree, at E = 9: E is ten by rule (amendment
            # 2026-12-08, seventh entry; review round 7's E guard).
            kw["freeze_bytes_committed"] = er.freeze_bytes(**er.cut_at(9))
            path = er.write_era_verdict(
                tmp_path / "w.json", kw["freeze_bytes_committed"], git_commit=HEAD
            )
            kw["epoch_count"] = 9
        elif cell == "unreadable-freeze":
            kw["freeze_bytes_committed"] = b"{not json"
        elif cell == "not-json":
            assert path is not None
            path.write_text("[1, 2]")
        with pytest.raises(ef.EraCheckHoldError):
            self._admit(tmp_path, path, kw.pop("freeze_bytes_committed", data), **kw)

    def test_the_mirror_releases(self, tmp_path: Path) -> None:
        """Each cell's mirror: the same verdict with nothing changed is let through."""
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        assert self._admit(tmp_path, path, data).adopted is False


class TestERateIsReportedAndDecidesNothing:
    """The verdict carries E′ and a clean archive's adoption probability at it, the pair §7.8-D2
    reports (amendment 2026-12-08, seventh entry), and the rate decides nothing: the decision the
    era hold releases a run on is the same whatever rate the verdict carries, or none. Oracle: the
    amendment's formula 1 − (1 − 0.0924)^E′, written out here; this freeze is cut at E = 10 and
    merged to E′ = 2, so a rate at E is told from the rate at E′."""

    def _admit(self, tmp_path: Path, path: Path, data: bytes) -> ef.EraDecision:
        return ef.admit_era_verdict(
            path,
            freeze_bytes_committed=data,
            git_head=HEAD,
            processed_dir=tmp_path / "processed",
            c_phi=0.5,
            epoch_count=er.EPOCH_COUNT,
        )

    def test_the_verdict_carries_e_prime_and_its_rate(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        result = _envelope(tmp_path, data)["result"]
        assert er.EPOCH_COUNT == 10 and len(er.PLAN) == 2
        assert result["merged_epoch_count"] == 2
        assert result["clean_adoption_rate"] == pytest.approx(1 - (1 - 0.0924) ** 2, rel=1e-12)

    def test_the_rate_is_derived_never_passed(self) -> None:
        """A run cannot record a rate for another count: the field is not an argument."""
        with pytest.raises(TypeError):
            ef.EraCheckRun(  # type: ignore[call-arg]
                kind=ef.REAL,
                freeze_sha256="0" * 64,
                check=None,  # type: ignore[arg-type]
                audit={},
                merged_epoch_count=2,
                clean_adoption_rate=0.5,
            )

    @pytest.mark.parametrize("rate", [0.0, 0.5, 1.0, "not a rate", "absent"])
    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["not_adopted", "adopted"])
    def test_the_decision_is_the_same_whatever_rate_it_carries(
        self, tmp_path: Path, failing: tuple[str, ...], rate: object
    ) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD, failing=failing)
        before = self._admit(tmp_path, path, data)
        envelope = json.loads(path.read_text())
        if rate == "absent":
            del envelope["result"]["clean_adoption_rate"]
        else:
            envelope["result"]["clean_adoption_rate"] = rate
        path.write_text(json.dumps(envelope))
        assert ef.era_verdict_failures(envelope, ef.read_freeze(data)) == []
        after = self._admit(tmp_path, path, data)
        assert after.adopted is before.adopted is bool(failing)
        assert after.epochs == before.epochs
        unchanged = [k for k in before.record if k != "sha256"]
        assert {k: after.record[k] for k in unchanged} == {k: before.record[k] for k in unchanged}
        assert after.record["sha256"] != before.record["sha256"]  # the file did change


class TestOneDecisionForPhases3And5:
    """:func:`era_record_failures`, the composer's check that Phase 3's and Phase 5's records took
    one era decision (amendment 2026-12-06, fourth entry; the composer's half is
    ``tests/supervised/test_main_set_outcome.py``). Oracle: the records :func:`admit_era_verdict`
    writes, one per verdict, here on one freeze and two verdicts that differ by their decision."""

    def _record(self, tmp_path: Path, name: str, data: bytes, **kw: Any) -> dict[str, Any]:
        path = er.write_era_verdict(tmp_path / name, data, git_commit=HEAD, **kw)
        return dict(
            ef.admit_era_verdict(
                path,
                freeze_bytes_committed=data,
                git_head=HEAD,
                processed_dir=tmp_path / "processed",
                c_phi=0.5,
                epoch_count=er.EPOCH_COUNT,
            ).record
        )

    def test_one_verdict_read_by_both_agrees_whatever_its_path(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        record = self._record(tmp_path, "a.json", data, failing=("e00",))
        assert ef.era_record_failures(record, {**record, "path": "/elsewhere/era.json"}) == []
        assert ef.era_record_failures(None, None) == []

    def test_another_verdict_freeze_or_decision_is_refused(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        adopts = self._record(tmp_path, "a.json", data, failing=("e00",))
        passes = self._record(tmp_path, "b.json", data)
        assert ef.era_record_failures(adopts, passes)
        assert ef.era_record_failures(adopts, {**adopts, "freeze_sha256": "e" * 64})
        assert ef.era_record_failures(adopts, {**adopts, "sha256": "b" * 64})

    @pytest.mark.parametrize("field", ef.ERA_RECORD_FIELDS)
    def test_a_record_without_a_field_or_with_none_is_refused(
        self, tmp_path: Path, field: str
    ) -> None:
        record = self._record(tmp_path, "a.json", er.freeze_bytes())
        short = {k: v for k, v in record.items() if k != field}
        assert ef.era_record_failures(record, short) and ef.era_record_failures(short, record)
        assert ef.era_record_failures(record, None) and ef.era_record_failures(None, record)


class TestTheCommittedFreeze:
    def test_head_without_one_is_not_found(self, tmp_path: Path) -> None:
        import subprocess

        subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, timeout=60)
        with pytest.raises(FileNotFoundError):
            ef.committed_freeze(tmp_path)


class TestGroups:
    def test_a_group_s_span_and_events(self) -> None:
        planned = ef.main_set_plan(er.small_registry())
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, date(2001, 3, 1), date(2001, 5, 1)),
            last_day=er.SMALL_LAST,
        )
        assert ef.group_span(cal, ("e01", "e02")) == (date(2001, 3, 1), er.SMALL_LAST)
        by_epoch = ef.events_by_epoch(planned, cal)
        assert {k: [w.event_id for w in v] for k, v in by_epoch.items()} == {
            "e00": [1, 2, 3],
            "e01": [4, 5],
            "e02": [6, 7, 8],
        }
        assert [w.event_id for w in ef.group_events(planned, cal, ("e01", "e02"))] == [
            4,
            5,
            6,
            7,
            8,
        ]
        for members in (("e00", "e02"), ("e01", "e00"), ()):
            with pytest.raises(ValueError):
                ef.group_span(cal, members)

    def test_seeds_differ_by_group_and_replicate(self) -> None:
        states = {
            tuple(ef.placement_seed(g, r).generate_state(2))
            for g in ("e00", "e01", "e00+e01")
            for r in range(20)
        }
        assert len(states) == 60


class TestAGroupsPlacement:
    def test_dates_in_the_group_baselines_in_the_pool_and_the_record_reads_back(self) -> None:
        registry = er.small_registry()
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(
            labels=("e00", "e01"), starts=(er.SMALL_FIRST, date(2001, 4, 1)), last_day=er.SMALL_LAST
        )
        index = er.full_index()
        outside = 0
        for r in range(3):
            placement = ef.draw_group_placement(
                registry,
                planned,
                cal,
                ("e00",),
                index=index,
                pool=(er.SMALL_FIRST, er.SMALL_LAST),
                replicate=r,
            )
            record = ef.placement_record(("e00",), r, placement)
            assert record["group"] == "e00" and record["replicate"] == r
            contrast = ef.placement_contrast(record)
            assert [w for w, _ in contrast] == [e.t_window for e in placement.events]
            assert [m for _, m in contrast] == list(placement.test_a)
            assert ef.set_baselines(record) == sum(len(m.baselines) for m in placement.test_a)
            for window, match in contrast:
                assert er.SMALL_FIRST <= window.t_start.date() < date(2001, 4, 1)
                for b in match.baselines:
                    assert er.SMALL_FIRST <= b.date() <= er.SMALL_LAST
                    outside += b.date() >= date(2001, 4, 1)
            assert json.loads(json.dumps(record)) == record
            # Phase 5's matches read back whole too, the exact set's capacities with each
            # criterion lifted included (§4.5, amendment 2026-12-09, sixth entry).
            assert all(m.exact_pool_capacity_without_coverage is not None for m in placement.phase5)
            assert [ef._matched(d) for d in record["phase5"]] == list(placement.phase5)
        assert outside > 0  # the pool reaches past the group: baselines are found there

        # A record frozen before item 20 (a) carries no capacities: it reads back with none, and
        # the rest of each match as written. Mirror: the record above read them back (equality).
        capacities = (
            "pool_capacity",
            "pool_capacity_without_coverage",
            "pool_capacity_without_share",
            "exact_pool_capacity",
        )
        assert all(m.pool_capacity is not None for m in placement.test_a)
        older = json.loads(json.dumps(record))
        for doc in older["test_a"]:
            for key in capacities:
                del doc[key]
        for (_, read), drawn in zip(ef.placement_contrast(older), placement.test_a, strict=True):
            assert all(getattr(read, key) is None for key in capacities)
            assert read == dataclasses.replace(
                drawn,
                pool_capacity=None,
                pool_capacity_without_coverage=None,
                pool_capacity_without_share=None,
                exact_pool_capacity=None,
            )

    def test_the_same_replicate_draws_the_same_placement(self) -> None:
        registry = er.small_registry()
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(labels=("e00",), starts=(er.SMALL_FIRST,), last_day=er.SMALL_LAST)
        draw = [
            ef.placement_record(
                ("e00",),
                1,
                ef.draw_group_placement(
                    registry,
                    planned,
                    cal,
                    ("e00",),
                    index=er.full_index(),
                    pool=(er.SMALL_FIRST, er.SMALL_LAST),
                    replicate=1,
                ),
            )
            for _ in range(2)
        ]
        assert draw[0] == draw[1]

    def test_the_group_digest_is_order_sensitive(self) -> None:
        assert ef.group_digest([b"a", b"b"]) != ef.group_digest([b"b", b"a"])
