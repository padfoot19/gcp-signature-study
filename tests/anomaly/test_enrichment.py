"""Tests for ``gcpsig.anomaly.enrichment``'s event-window type and registry adapter.

Cover:

- ``EventWindow`` construction: invalid start/end / naive datetimes raise.
- Adapter integration with ``EventRegistry``: a synthetic registry with a multi-window event (#351,
  eleven 1-hour windows) flows through ``from_event_registry`` and into §6.6's event sets
  (``aggregate_event_arms``). Also exercises the **caller-supplied inline adapter** pattern
  alongside the shipped ``from_event_registry`` default, demonstrating both are usable.

The §6.6 aggregate test itself is tested in ``test_enrichment_aggregate.py``. Until 2026-10-08 this
file also tested the top-``k`` enrichment test and its §9.3 block bootstrap; their code was removed
then (amendment 2026-10-08, fifth entry), and ``test_retired_enrichment_api.py`` pins the absence.

Note the import below from :mod:`gcpsig.acquisition.registry` — tests are not subject to the
structural blinding boundary (only ``src/gcpsig/anomaly/`` modules are), and this file needs to
construct synthetic registry fixtures.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.anomaly import EventWindow, from_event_registry
from gcpsig.anomaly.enrichment import aggregate_event_arms

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ts(t_iso: str) -> pd.Timestamp:
    """Concise tz-aware UTC timestamp from ISO string."""
    return pd.Timestamp(t_iso, tz="UTC")


def _event_record(
    *,
    event_id: int,
    windows: Sequence[tuple[datetime, datetime]],
    is_excluded: bool = False,
) -> EventRecord:
    """Build a synthetic :class:`EventRecord` for adapter tests."""
    return EventRecord(
        id=event_id,
        asterisk=False,
        description=f"test event {event_id}",
        windows=tuple(windows),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="rejected" if is_excluded else "accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=is_excluded,
    )


# ---------------------------------------------------------------------------
# EventWindow construction
# ---------------------------------------------------------------------------


class TestEventWindowValidation:
    def test_construct_valid(self) -> None:
        ew = EventWindow(
            event_id=42, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
        )
        assert ew.event_id == 42

    def test_start_equals_end_rejected(self) -> None:
        with pytest.raises(ValueError, match="strictly before"):
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T00:00:00")
            )

    def test_start_after_end_rejected(self) -> None:
        with pytest.raises(ValueError, match="strictly before"):
            EventWindow(
                event_id=1, start=_ts("2000-01-01T01:00:00"), end=_ts("2000-01-01T00:00:00")
            )

    def test_naive_start_rejected(self) -> None:
        naive = pd.Timestamp("2000-01-01T00:00:00")
        with pytest.raises(ValueError, match="tz-aware"):
            EventWindow(event_id=1, start=naive, end=_ts("2000-01-01T01:00:00"))

    def test_naive_end_rejected(self) -> None:
        naive = pd.Timestamp("2000-01-01T01:00:00")
        with pytest.raises(ValueError, match="tz-aware"):
            EventWindow(event_id=1, start=_ts("2000-01-01T00:00:00"), end=naive)


# ---------------------------------------------------------------------------
# Registry adapter integration
# ---------------------------------------------------------------------------


class TestRegistryAdapter:
    """Demonstrate the callable pattern with a synthetic ``EventRegistry``.

    Two adapter routes are exercised:
    (a) the shipped ``from_event_registry`` default
        (handles multi-window expansion and the
        ``is_excluded`` filter);
    (b) a caller-supplied inline adapter that omits ``is_excluded``
        events and applies a custom event-id remapping, demonstrating
        that the callable pattern lets callers override every aspect
        of the conversion.
    """

    def _registry_with_event_25_and_351(self) -> EventRegistry:
        """Synthetic registry: event #25 (single window) and #351 (eleven 1-hour)."""
        ev25 = _event_record(
            event_id=25,
            windows=[
                (
                    datetime(2000, 1, 1, 0, 0, tzinfo=timezone.utc),
                    datetime(2000, 1, 1, 1, 0, tzinfo=timezone.utc),
                ),
            ],
        )
        # Event #351: eleven 1-hour windows (one per day).
        ev351_windows = [
            (
                datetime(2000, 1, 1, 12, 0, tzinfo=timezone.utc) + timedelta(days=d),
                datetime(2000, 1, 1, 13, 0, tzinfo=timezone.utc) + timedelta(days=d),
            )
            for d in range(11)
        ]
        ev351 = _event_record(event_id=351, windows=ev351_windows)
        # Excluded event #999 — should be dropped by the default adapter.
        ev999 = _event_record(
            event_id=999,
            windows=[
                (
                    datetime(2000, 1, 5, 0, 0, tzinfo=timezone.utc),
                    datetime(2000, 1, 5, 1, 0, tzinfo=timezone.utc),
                ),
            ],
            is_excluded=True,
        )
        return EventRegistry(events=(ev25, ev351, ev999))

    def test_default_adapter_expands_multi_window_event(self) -> None:
        registry = self._registry_with_event_25_and_351()
        windows = from_event_registry(registry, include_excluded=False)
        # 1 entry for #25 + 11 entries for #351 + 0 for excluded #999.
        assert len(windows) == 12
        n_351 = sum(1 for w in windows if w.event_id == 351)
        assert n_351 == 11
        n_25 = sum(1 for w in windows if w.event_id == 25)
        assert n_25 == 1
        n_999 = sum(1 for w in windows if w.event_id == 999)
        assert n_999 == 0

    def test_adapter_filters_on_include_status_and_refuses_a_disagreeing_snapshot(
        self,
    ) -> None:
        """S3 — this adapter filtered on `is_excluded`, the convenience copy.

        `EventRecord` names `include_status` authoritative and `is_excluded` explicitly NOT
        an invariant of the type: `_event_from_json` reads it straight from the file, so a
        hand-curated sidecar can carry a record where the two disagree. Chunk 1's S4 closed
        that in `validate.py` and did not sweep the other consumer — this one, the sole
        unblinder, feeding the §6.6 enrichment statistic and Outcome 5.

        Measured before the fix on one sidecar with two rows: `reproduce_stouffer_z` refused
        to run at all, while this adapter silently emitted the COMPLEMENT of the intended
        event set. Both consumers must now fail the same way on the same input.
        """
        window = [
            (
                datetime(2000, 1, 1, 0, 0, tzinfo=timezone.utc),
                datetime(2000, 1, 1, 1, 0, tzinfo=timezone.utc),
            )
        ]
        # Rejected on the authoritative field, but the copy says otherwise.
        rejected_but_flagged_included = replace(
            _event_record(event_id=1, windows=window), include_status="rejected"
        )
        assert rejected_but_flagged_included.is_excluded is False

        with pytest.raises(ValueError, match="disagreeing"):
            from_event_registry(
                EventRegistry(events=(rejected_but_flagged_included,)), include_excluded=False
            )

        # A consistent snapshot still filters on the authoritative field.
        consistent = _event_record(event_id=1, windows=window, is_excluded=True)
        assert (
            from_event_registry(EventRegistry(events=(consistent,)), include_excluded=False) == []
        )
        assert (
            len(from_event_registry(EventRegistry(events=(consistent,)), include_excluded=True))
            == 1
        )

    def test_adapter_converts_the_registry_s_closed_window_to_a_half_open_one(self) -> None:
        """S5 — the registry's end is inclusive; `EventWindow` is half-open.

        `validate.py` selects `(ts >= start) & (ts <= end)` and `registry._check_window_order`
        argues the inclusive reading in as many words, deliberately allowing `start == end`
        as a one-second event. Passing `end` through unchanged dropped every event's final
        archived second from the overlap region, and a one-second event raised "start must
        be strictly before end", killing the adapter for the WHOLE event set rather than
        that one row.

        The oracle is `validate.py`'s own selection rule: the seconds `EventWindow` covers
        must be exactly the seconds the closed interval selects.
        """
        start = datetime(2000, 1, 1, 4, 0, 0, tzinfo=timezone.utc)
        end = datetime(2000, 1, 1, 4, 19, 59, tzinfo=timezone.utc)  # #48's 20-minute epoch
        (converted,) = from_event_registry(
            EventRegistry(events=(_event_record(event_id=48, windows=[(start, end)]),)),
            include_excluded=False,
        )

        seconds = pd.date_range(start, end, freq="1s", tz="UTC")
        closed_start, closed_end = pd.Timestamp(start), pd.Timestamp(end)
        closed_selection = seconds[(seconds >= closed_start) & (seconds <= closed_end)]
        half_open_selection = seconds[(seconds >= converted.start) & (seconds < converted.end)]
        assert len(closed_selection) == 1200
        assert list(half_open_selection) == list(closed_selection)

        # A one-second event is legitimate and must not abort the adapter.
        one_second = datetime(2001, 9, 11, 12, 0, 0, tzinfo=timezone.utc)
        registry = EventRegistry(
            events=(
                _event_record(event_id=1, windows=[(start, end)]),
                _event_record(event_id=2, windows=[(one_second, one_second)]),
            )
        )
        emitted = from_event_registry(registry, include_excluded=False)
        assert [w.event_id for w in emitted] == [1, 2]
        assert emitted[1].end - emitted[1].start == pd.Timedelta(seconds=1)

    def test_default_adapter_include_excluded_flag(self) -> None:
        registry = self._registry_with_event_25_and_351()
        windows = from_event_registry(registry, include_excluded=True)
        # Now #999 is included.
        assert any(w.event_id == 999 for w in windows)

    def test_the_adapter_composes_into_the_aggregate_event_arms(self) -> None:
        """The adapter's output feeds §6.6's event sets, grouped by ``event_id``.

        Oracle: §6.6's headline drops every event whose run touches 29 December - 4 January, and an
        event leaves **whole**. Both included events touch 1 January, so the headline is empty,
        and #351's seven windows from 5 January on leave with it. That only happens if the adapter
        gives all eleven windows one ``event_id``. With the excluded #999 (5 January) kept, the
        headline is exactly its one window. (This test fed the top-``k`` observation until that
        test's code was removed, amendment 2026-10-08, fifth entry.)
        """
        registry = self._registry_with_event_25_and_351()
        events = from_event_registry(registry, include_excluded=False)
        arms = aggregate_event_arms(events)
        assert len(events) == 12
        assert arms.all_events == tuple(events)
        assert arms.headline == ()
        assert sum(w.start.day >= 5 for w in events if w.event_id == 351) == 7

        kept = from_event_registry(registry, include_excluded=True)
        headline = aggregate_event_arms(kept).headline
        assert [w.event_id for w in headline] == [999]

    def test_inline_adapter_pattern(self) -> None:
        """Caller-supplied adapter that does something different from the default.

        Demonstrates the callable pattern: the caller can write any
        adapter that produces ``Sequence[EventWindow]``. Here, the
        adapter (a) keeps excluded events, (b) remaps event IDs to
        an offset namespace. Neither of these is in the default
        adapter; the point is that the analysis module doesn't care
        about the caller's adapter logic, only the consumed shape.
        """
        registry = self._registry_with_event_25_and_351()

        def remapping_adapter(reg: EventRegistry, *, offset: int) -> list[EventWindow]:
            out: list[EventWindow] = []
            for event in reg.events:
                # Note: keeping excluded events here too.
                for start_dt, end_dt in event.windows:
                    out.append(
                        EventWindow(
                            event_id=event.id + offset,
                            start=pd.Timestamp(start_dt),
                            end=pd.Timestamp(end_dt),
                        )
                    )
            return out

        events = remapping_adapter(registry, offset=10_000)
        # 1 (#25) + 11 (#351) + 1 (#999, kept) = 13 entries.
        assert len(events) == 13
        # All event_ids are offset.
        assert all(w.event_id >= 10_000 for w in events)
        # 3 distinct event_ids.
        assert len({w.event_id for w in events}) == 3

    def test_excluded_event_record_field_works(self) -> None:
        """Defensive: confirm the synthetic ``EventRecord`` fixture works.

        Uses ``dataclasses.replace`` to ensure the synthetic event
        constructor mirrors the production ``EventRecord`` shape.
        """
        ev = _event_record(
            event_id=42,
            windows=[
                (
                    datetime(2000, 1, 1, 0, 0, tzinfo=timezone.utc),
                    datetime(2000, 1, 1, 1, 0, tzinfo=timezone.utc),
                )
            ],
        )
        updated = replace(ev, description="renamed")
        assert updated.description == "renamed"
        assert updated.id == 42
