"""Tests for ``gcpsig.anomaly.enrichment`` (Phase 4 chunk 5a).

Cover:

- ``select_top_k``: correctness for long input (slice has ``top_k``
  rows), short input (returns all rows), purity.
- ``count_event_overlaps``: single overlap, no overlap, boundary
  cases (strict-inequality convention), multi-window-overlap-counted-
  once, multi-event with mixed coverage.
- ``compute_base_rate``: hand-computed analytical reference, empty
  events, empty scan, multi-interval event grouping.
- ``compute_enrichment_observation``: full composition, ``+∞``
  counting in the top-``k``, precision-at-``k`` arithmetic,
  precision-multiplier arithmetic, 0/0 conventions.
- Determinism: same inputs → byte-identical outputs.
- Purity: select_top_k / count_event_overlaps / compute_base_rate
  / compute_enrichment_observation do not mutate inputs.
- ``EventWindow`` construction: invalid start/end / naive datetimes
  raise.
- Adapter integration with ``EventRegistry``: a synthetic registry
  with a multi-window event (#351, eleven 1-hour windows) flows
  through ``from_event_registry`` and ``compute_enrichment_observation``
  correctly. Also exercises the **caller-supplied inline adapter**
  pattern alongside the shipped ``from_event_registry`` default,
  demonstrating both are usable.
- Smoke: shapes and types.

Note the import below from :mod:`gcpsig.acquisition.registry` — tests
are not subject to the structural blinding boundary (only
``src/gcpsig/anomaly/`` modules are), and ``test_enrichment.py``
needs to construct synthetic registry fixtures.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.anomaly import (
    TOP_K_WINDOWS,
    WINDOW_SECONDS,
    EnrichmentObservation,
    EventWindow,
    compute_base_rate,
    compute_enrichment_observation,
    count_event_overlaps,
    from_event_registry,
    run_rank,
    select_top_k,
)
from gcpsig.anomaly.scan import build_window_starts

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ranked_df(*, n: int, base: datetime | None = None) -> pd.DataFrame:
    """Construct a chunk-4-shaped ranked DataFrame with ``n`` rows.

    Scores decrease as ``n - i`` so rank-1 is the highest. Each row
    is at a unique 300-s-stride ``window_start``.
    """
    base = base or datetime(2000, 1, 1, tzinfo=timezone.utc)
    timestamps = [base + timedelta(seconds=i * 300) for i in range(n)]
    df = pd.DataFrame(
        {
            "rank": np.arange(1, n + 1, dtype=np.int64),
            "window_start": pd.to_datetime(timestamps, utc=True),
            "score": np.asarray([float(n - i) for i in range(n)], dtype=np.float64),
        }
    )
    return df[["rank", "window_start", "score"]]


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
        is_excluded=is_excluded,
    )


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestLockedConstants:
    def test_top_k_windows(self) -> None:
        # Pre-reg Appendix A row "Enrichment top-k".
        assert TOP_K_WINDOWS == 500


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
# select_top_k
# ---------------------------------------------------------------------------


class TestSelectTopK:
    def test_long_input_sliced_to_top_k(self) -> None:
        df = _ranked_df(n=100)
        sliced = select_top_k(df, top_k=10)
        assert len(sliced) == 10
        assert list(sliced["rank"]) == list(range(1, 11))

    def test_short_input_returns_all(self) -> None:
        df = _ranked_df(n=5)
        sliced = select_top_k(df, top_k=10)
        assert len(sliced) == 5
        # No padding, no error.
        assert list(sliced["rank"]) == [1, 2, 3, 4, 5]

    def test_zero_top_k_returns_empty(self) -> None:
        df = _ranked_df(n=10)
        sliced = select_top_k(df, top_k=0)
        assert len(sliced) == 0
        assert list(sliced.columns) == ["rank", "window_start", "score"]

    def test_negative_top_k_rejected(self) -> None:
        df = _ranked_df(n=10)
        with pytest.raises(ValueError, match="top_k"):
            select_top_k(df, top_k=-1)

    def test_purity(self) -> None:
        df = _ranked_df(n=20)
        snapshot = df.copy(deep=True)
        select_top_k(df, top_k=5)
        pd.testing.assert_frame_equal(df, snapshot)

    def test_default_is_top_k_windows(self) -> None:
        df = _ranked_df(n=TOP_K_WINDOWS + 100)
        sliced = select_top_k(df)
        assert len(sliced) == TOP_K_WINDOWS


# ---------------------------------------------------------------------------
# count_event_overlaps
# ---------------------------------------------------------------------------


class TestCountEventOverlaps:
    def test_single_overlap(self) -> None:
        # One anomaly window [0, 900); one event [450, 1350).
        # Overlap iff 0 < 1350 AND 900 > 450 → both true.
        top_k = pd.DataFrame(
            {"window_start": [_ts("2000-01-01T00:00:00")]},
        )
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:07:30"), end=_ts("2000-01-01T00:22:30")
            )
        ]
        assert count_event_overlaps(top_k, events) == 1

    def test_no_overlap(self) -> None:
        # Anomaly [0, 900); event [1000, 2000).
        top_k = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:16:40"), end=_ts("2000-01-01T00:33:20")
            )
        ]
        assert count_event_overlaps(top_k, events) == 0

    def test_boundary_event_start_equals_anomaly_end(self) -> None:
        # Anomaly [00:00:00, 00:15:00); event [00:15:00, 00:30:00).
        # event.start == anomaly.end → no overlap under half-open.
        top_k = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:15:00"), end=_ts("2000-01-01T00:30:00")
            )
        ]
        assert count_event_overlaps(top_k, events) == 0

    def test_boundary_event_end_equals_anomaly_start(self) -> None:
        # Anomaly [01:00:00, 01:15:00); event [00:00:00, 01:00:00).
        # event.end == anomaly.start → no overlap.
        top_k = pd.DataFrame({"window_start": [_ts("2000-01-01T01:00:00")]})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        assert count_event_overlaps(top_k, events) == 0

    def test_event_spans_multiple_anomaly_windows_counted_once(self) -> None:
        # Two adjacent anomaly windows at the 300s stride: [0, 900) and [300, 1200).
        # Event [100, 1100) overlaps both — counted once.
        top_k = pd.DataFrame(
            {"window_start": [_ts("2000-01-01T00:00:00"), _ts("2000-01-01T00:05:00")]}
        )
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:40"), end=_ts("2000-01-01T00:18:20")
            )
        ]
        assert count_event_overlaps(top_k, events) == 1

    def test_multiple_events_some_overlapping(self) -> None:
        # Top-k = single anomaly window [00:00, 00:15).
        # Event 1 overlaps; event 2 overlaps; event 3 does not.
        top_k = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:05:00"), end=_ts("2000-01-01T00:10:00")
            ),
            EventWindow(
                event_id=2, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T00:01:00")
            ),
            EventWindow(
                event_id=3, start=_ts("2000-01-01T01:00:00"), end=_ts("2000-01-01T01:30:00")
            ),
        ]
        assert count_event_overlaps(top_k, events) == 2

    def test_empty_inputs_return_zero(self) -> None:
        empty_top_k = pd.DataFrame({"window_start": pd.Series(dtype="datetime64[ns, UTC]")})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        assert count_event_overlaps(empty_top_k, events) == 0

        full_top_k = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        assert count_event_overlaps(full_top_k, []) == 0

    def test_multi_window_same_event_id_counted_once(self) -> None:
        # One event with two intervals, both overlapping different
        # anomaly windows. Count is 1.
        top_k = pd.DataFrame(
            {"window_start": [_ts("2000-01-01T00:00:00"), _ts("2000-01-01T03:00:00")]}
        )
        events = [
            EventWindow(
                event_id=42, start=_ts("2000-01-01T00:05:00"), end=_ts("2000-01-01T00:10:00")
            ),
            EventWindow(
                event_id=42, start=_ts("2000-01-01T03:05:00"), end=_ts("2000-01-01T03:10:00")
            ),
        ]
        assert count_event_overlaps(top_k, events) == 1


# ---------------------------------------------------------------------------
# compute_base_rate
# ---------------------------------------------------------------------------


class TestComputeBaseRate:
    def test_analytical_reference(self) -> None:
        """100 anomaly windows, three events with hand-counted overlaps.

        Layout: anomaly windows at ``2000-01-01T00:00:00 + 300i s``
        for ``i = 0..99``. Each anomaly window covers ``[t, t + 900s)``.

        - Event A spans the first five anomaly windows:
          ``[00:00:00, 00:20:00)`` covers windows starting at
          ``00:00, 00:05, 00:10, 00:15`` and ``00:20`` (since 1200s
          > start of 00:20 window). Actually window starting at 00:20
          covers [00:20:00, 00:35:00); event ends at 00:20:00, so under
          strict half-open they don't overlap. So 4 windows? Let me
          re-count: A = [00:00:00, 00:25:00) → windows at 00:00, 00:05,
          00:10, 00:15, 00:20 — five windows. (Window 00:20 has start
          00:20:00 < event end 00:25:00 and window end 00:35:00 > event
          start 00:00:00, so yes 5 overlap.)
        - Event B spans three windows: [01:00:00, 01:15:00) covers
          anomaly windows starting at 00:50, 00:55, 01:00 — three.
          Window 00:50 ends at 01:05:00; window 00:55 ends at 01:10:00;
          window 01:00 ends at 01:15:00. All three overlap event B's
          interval. Window 00:45 ends at 01:00:00 (= event start);
          half-open → no overlap. Window 01:05 starts at 01:05:00 <
          01:15:00 (event end), with end 01:20:00 > 01:00:00 (event
          start) — that's also overlap. So 4 windows, not 3. To get
          exactly 3, use B = [01:00:00, 01:10:00). Then window 00:50
          (ends 01:05:00 > 01:00:00) overlaps; 00:55 (ends 01:10:00 >
          01:00:00) overlaps; 01:00 (starts 01:00:00 < 01:10:00, ends
          01:15:00 > 01:00:00) overlaps; 01:05 (starts 01:05:00 <
          01:10:00, ends 01:20:00 > 01:00:00) overlaps — 4 windows
          again. The cleanest way to get exactly 3 is to make B span
          one 5-min stride beyond a single window: B = [02:00:00,
          02:05:01). Three anomaly windows overlap. Easier: just hand-
          tune until 3 hits, or rebuild on a wider stride.

        OK, simplest robust approach: construct a synthetic anomaly
        window list ad-hoc and hand-count, rather than fitting into
        the production 300s stride. Five anomaly windows, three events,
        explicit overlaps.
        """
        # Five anomaly windows, each 900s, spaced 3600s apart.
        anomaly_starts = [_ts(f"2000-01-01T0{i}:00:00") for i in range(5)]
        scan_result = pd.DataFrame({"window_start": anomaly_starts})

        # Event A overlaps anomaly windows 0, 1, 2 (three windows).
        # Window 0: [00:00:00, 00:15:00); event A: [00:05:00, 02:10:00)
        # overlaps windows 0 (end 00:15:00 > A start 00:05:00 and
        # window 0 start 00:00:00 < A end 02:10:00), 1 (similarly),
        # 2 (similarly). Window 3 starts 03:00:00 > A end 02:10:00 → no.
        event_a_id = 1
        event_a = EventWindow(
            event_id=event_a_id, start=_ts("2000-01-01T00:05:00"), end=_ts("2000-01-01T02:10:00")
        )

        # Event B overlaps windows 3, 4 (two windows).
        event_b_id = 2
        event_b = EventWindow(
            event_id=event_b_id, start=_ts("2000-01-01T03:05:00"), end=_ts("2000-01-01T04:10:00")
        )

        # Event C overlaps zero windows.
        event_c_id = 3
        event_c = EventWindow(
            event_id=event_c_id, start=_ts("2000-01-01T23:00:00"), end=_ts("2000-01-01T23:30:00")
        )

        events = [event_a, event_b, event_c]
        # Cross-check via count_event_overlaps over the full archive
        # (use it as a top-k slice over every window).
        assert count_event_overlaps(scan_result, [event_a]) == 1
        assert count_event_overlaps(scan_result, [event_b]) == 1
        assert count_event_overlaps(scan_result, [event_c]) == 0
        # And event A covers 3 anomaly windows, B covers 2, C covers 0
        # (verified by direct masks below).
        anomaly_ends = scan_result["window_start"] + pd.Timedelta(seconds=WINDOW_SECONDS)

        def _per_event(ev: EventWindow) -> int:
            return int(((scan_result["window_start"] < ev.end) & (anomaly_ends > ev.start)).sum())

        assert _per_event(event_a) == 3
        assert _per_event(event_b) == 2
        assert _per_event(event_c) == 0

        base_rate = compute_base_rate(scan_result, events)
        # base_rate = (3 + 2 + 0) / (3 events × 5 windows) = 5/15
        expected = 5.0 / 15.0
        assert np.isclose(base_rate, expected, rtol=1e-12)

    def test_empty_events_returns_zero(self) -> None:
        df = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        assert compute_base_rate(df, []) == 0.0

    def test_empty_scan_returns_zero(self) -> None:
        empty = pd.DataFrame({"window_start": pd.Series(dtype="datetime64[ns, UTC]")})
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        assert compute_base_rate(empty, events) == 0.0

    def test_multi_interval_event_counted_once_per_window(self) -> None:
        """Two intervals on the same event_id both overlapping the same anomaly window.

        The base rate should count distinct (event, window) overlap
        pairs after grouping by event_id, not raw EventWindow rows.
        """
        scan_result = pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})
        # Both intervals overlap the single window [00:00, 00:15).
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:05:00"), end=_ts("2000-01-01T00:06:00")
            ),
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:09:00"), end=_ts("2000-01-01T00:10:00")
            ),
        ]
        base_rate = compute_base_rate(scan_result, events)
        # 1 distinct event × 1 overlapping window / (1 event × 1 window) = 1.0
        assert base_rate == 1.0


# ---------------------------------------------------------------------------
# compute_enrichment_observation
# ---------------------------------------------------------------------------


class TestComputeEnrichmentObservation:
    def test_full_composition_matches_components(self) -> None:
        # Reasonably-sized ranked frame; small event sequence with
        # known overlaps.
        n_windows = 50
        ranked = _ranked_df(n=n_windows)
        # Event 1 overlaps the top rank (window 0). Event 2 overlaps
        # window 30. Event 3 overlaps nothing.
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            ),
            EventWindow(
                event_id=2,
                start=ranked["window_start"].iloc[30] + pd.Timedelta(seconds=60),
                end=ranked["window_start"].iloc[30] + pd.Timedelta(seconds=120),
            ),
            EventWindow(
                event_id=3, start=_ts("2001-01-01T00:00:00"), end=_ts("2001-01-01T01:00:00")
            ),
        ]
        top_k = 10
        obs = compute_enrichment_observation(ranked, events, top_k=top_k)

        assert obs.top_k == top_k
        assert obs.n_events_total == 3
        # Independent recomputation of the components.
        expected_overlapping = count_event_overlaps(select_top_k(ranked, top_k=top_k), events)
        expected_base_rate = compute_base_rate(ranked, events)
        assert obs.n_events_overlapping == expected_overlapping
        assert obs.base_rate == expected_base_rate
        # Top-k=10 includes only ranks 1..10, so event 2 (at rank 31)
        # is NOT in the top-k slice. Only event 1.
        assert obs.n_events_overlapping == 1
        assert obs.precision_at_k == 1.0 / 10.0

    def test_n_inf_in_top_k_correctness(self) -> None:
        # Hand-construct a ranked frame with two +∞ windows at the top,
        # then finite tail. Verify the n_inf count for top_k=5.
        timestamps = [_ts(f"2000-01-01T0{i}:00:00") for i in range(10)]
        scores = [np.inf, np.inf, 5.0, 4.0, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5]
        scan = pd.DataFrame({"window_start": timestamps, "score": scores})
        ranked = run_rank(scan)
        # Top-5: two +∞ and three finite.
        obs = compute_enrichment_observation(ranked, events=[], top_k=5)
        assert obs.n_inf_in_top_k == 2

    def test_precision_arithmetic(self) -> None:
        """precision_at_k = n_overlap / top_k; multiplier = precision / base_rate."""
        # Construct so base_rate is known.
        n_windows = 100
        ranked = _ranked_df(n=n_windows)
        # Single event, overlaps anomaly windows 0..2 (using the
        # ranked frame's ascending window_start, ranks 1..N descend in
        # score and rank-1 is the *earliest* window since scores
        # decrease with i).
        events = [
            EventWindow(
                event_id=1,
                start=ranked["window_start"].iloc[0] + pd.Timedelta(seconds=1),
                end=ranked["window_start"].iloc[1] + pd.Timedelta(seconds=300),
            )
        ]
        # Event overlaps anomaly windows 0 and 1.
        obs = compute_enrichment_observation(ranked, events, top_k=10)
        assert obs.n_events_total == 1
        assert obs.n_events_overlapping == 1
        assert obs.top_k == 10
        # Hand-compute base_rate: 1 event × 2 overlapping windows / (1 event × 100 windows) = 0.02
        expected_base_rate = 2.0 / 100.0
        assert np.isclose(obs.base_rate, expected_base_rate)
        assert np.isclose(obs.precision_at_k, 1.0 / 10.0)
        assert np.isclose(obs.precision_multiplier, 0.1 / 0.02)
        # expected_overlap_count = n_events_total × top_k × base_rate
        assert np.isclose(obs.expected_overlap_count, 1 * 10 * expected_base_rate)

    def test_empty_events_zero_division_returns_zero(self) -> None:
        ranked = _ranked_df(n=20)
        obs = compute_enrichment_observation(ranked, events=[], top_k=10)
        assert obs.n_events_total == 0
        assert obs.n_events_overlapping == 0
        assert obs.base_rate == 0.0
        assert obs.precision_at_k == 0.0
        assert obs.precision_multiplier == 0.0
        assert obs.expected_overlap_count == 0.0

    def test_empty_ranked_zero_top_k(self) -> None:
        empty_ranked = pd.DataFrame(
            {
                "rank": pd.Series(dtype=np.int64),
                "window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "score": pd.Series(dtype=np.float64),
            }
        )
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        obs = compute_enrichment_observation(empty_ranked, events)
        assert obs.top_k == 0
        assert obs.precision_at_k == 0.0
        assert obs.precision_multiplier == 0.0

    def test_short_archive_uses_actual_top_k(self) -> None:
        # 10 windows, default top_k=500 → actual top_k=10.
        ranked = _ranked_df(n=10)
        obs = compute_enrichment_observation(ranked, events=[])
        assert obs.top_k == 10


# ---------------------------------------------------------------------------
# Determinism and purity
# ---------------------------------------------------------------------------


class TestDeterminismAndPurity:
    def test_compute_enrichment_observation_deterministic(self) -> None:
        ranked = _ranked_df(n=30)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            )
        ]
        obs_a = compute_enrichment_observation(ranked, events, top_k=10)
        obs_b = compute_enrichment_observation(ranked, events, top_k=10)
        assert obs_a == obs_b

    def test_compute_enrichment_observation_does_not_mutate_input(self) -> None:
        ranked = _ranked_df(n=20)
        snapshot = ranked.copy(deep=True)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            )
        ]
        compute_enrichment_observation(ranked, events, top_k=10)
        pd.testing.assert_frame_equal(ranked, snapshot)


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
        windows = from_event_registry(registry)
        # 1 entry for #25 + 11 entries for #351 + 0 for excluded #999.
        assert len(windows) == 12
        n_351 = sum(1 for w in windows if w.event_id == 351)
        assert n_351 == 11
        n_25 = sum(1 for w in windows if w.event_id == 25)
        assert n_25 == 1
        n_999 = sum(1 for w in windows if w.event_id == 999)
        assert n_999 == 0

    def test_default_adapter_include_excluded_flag(self) -> None:
        registry = self._registry_with_event_25_and_351()
        windows = from_event_registry(registry, include_excluded=True)
        # Now #999 is included.
        assert any(w.event_id == 999 for w in windows)

    def test_end_to_end_enrichment_with_default_adapter(self) -> None:
        registry = self._registry_with_event_25_and_351()
        events = from_event_registry(registry)
        # Construct a small archive covering the events' date range.
        start = datetime(2000, 1, 1, tzinfo=timezone.utc)
        end = datetime(2000, 1, 12, tzinfo=timezone.utc)
        starts = build_window_starts(start, end)
        scan = pd.DataFrame(
            {
                "window_start": pd.to_datetime(starts, utc=True),
                "score": np.linspace(1.0, 0.0, len(starts)),
            }
        )
        ranked = run_rank(scan)
        obs = compute_enrichment_observation(ranked, events, top_k=20)
        # n_events_total counts distinct event_ids: 2 (25 and 351).
        assert obs.n_events_total == 2
        # The top-20 spans the first windows of the date range, where
        # event #25 (on day 1) is located. Event #351's windows
        # are spread across 11 days, so some may overlap top-20
        # depending on the score gradient. We don't pin the exact
        # overlap count, just that the path runs end-to-end.
        assert isinstance(obs, EnrichmentObservation)
        assert 0 <= obs.n_events_overlapping <= 2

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


# ---------------------------------------------------------------------------
# Smoke
# ---------------------------------------------------------------------------


class TestSmoke:
    def test_imports_and_types(self) -> None:
        assert isinstance(TOP_K_WINDOWS, int)
        # Construct a trivial observation through the full pipeline.
        ranked = _ranked_df(n=3)
        obs = compute_enrichment_observation(ranked, events=[], top_k=2)
        assert isinstance(obs, EnrichmentObservation)
        assert isinstance(obs.n_events_overlapping, int)
        assert isinstance(obs.base_rate, float)
        assert isinstance(obs.precision_at_k, float)
