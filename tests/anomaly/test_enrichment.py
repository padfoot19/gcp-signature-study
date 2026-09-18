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

import json
import warnings as _stdlib_warnings
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path as _Path

import numpy as np
import pandas as pd
import pytest
import yaml as _yaml

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.anomaly import (
    BLOCK_LENGTH_CAP_SECONDS,
    BOOTSTRAP_P_THRESHOLD,
    EVENT_ODDS_RATIO_THRESHOLD,
    N_BOOTSTRAP_RESAMPLES,
    TOP_K_WINDOWS,
    WINDOW_SECONDS,
    CalibrationPendingError,
    EnrichmentObservation,
    EnrichmentVerdict,
    EventWindow,
    ScanResult,
    bootstrap_enrichment_null,
    compute_base_rate,
    compute_enrichment_observation,
    compute_enrichment_verdict,
    count_event_overlaps,
    event_odds_ratio,
    from_event_registry,
    run_rank,
    select_top_k,
    write_enrichment_verdict,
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
        include_hedged=False,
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
        # The retired precision multiplier (precision / per-event base rate) is gone: a random
        # ranking puts it at about the number of events (amendment 2026-09-19).
        assert not hasattr(obs, "precision_multiplier")
        # expected_overlap_count = n_events_total × top_k × base_rate
        assert np.isclose(obs.expected_overlap_count, 1 * 10 * expected_base_rate)

    def test_empty_events_zero_division_returns_zero(self) -> None:
        ranked = _ranked_df(n=20)
        obs = compute_enrichment_observation(ranked, events=[], top_k=10)
        assert obs.n_events_total == 0
        assert obs.n_events_overlapping == 0
        assert obs.base_rate == 0.0
        assert obs.precision_at_k == 0.0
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

    def test_end_to_end_enrichment_with_default_adapter(self) -> None:
        registry = self._registry_with_event_25_and_351()
        events = from_event_registry(registry, include_excluded=False)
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


# ===========================================================================
# Chunk 5b: bootstrap inference, decision rule, verdict
# ===========================================================================


# ---------------------------------------------------------------------------
# Helpers (chunk 5b)
# ---------------------------------------------------------------------------


def _scan_result_df(
    *, n: int, scores: np.ndarray | None = None, stride_seconds: int = 300
) -> pd.DataFrame:
    """A chunk-3-shaped scan_result DataFrame.

    Unlike ``_ranked_df`` (which is chunk-4-shaped, with a ``rank``
    column), the bootstrap primitive consumes the time-ordered
    ``ScanResult.scores`` shape: ``window_start`` and ``score`` only.
    Default scores are ``arange(n)`` so the top-k under the unshuffled
    series is the *last* ``top_k`` indices — a useful pattern for
    constructing known-overlap tests.
    """
    base = datetime(2000, 1, 1, tzinfo=timezone.utc)
    timestamps = [base + timedelta(seconds=i * stride_seconds) for i in range(n)]
    if scores is None:
        scores = np.arange(n, dtype=np.float64)
    return pd.DataFrame(
        {
            "window_start": pd.to_datetime(timestamps, utc=True),
            "score": np.asarray(scores, dtype=np.float64),
        }
    )


def _write_config_with_block_length(path: _Path, *, block_length_seconds: int) -> None:
    """Tiny YAML fixture under ``phase4.bootstrap.block_length_seconds``."""
    payload = {"phase4": {"bootstrap": {"block_length_seconds": block_length_seconds}}}
    path.write_text(_yaml.safe_dump(payload), encoding="utf-8")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestChunk5bConstants:
    def test_n_bootstrap_resamples(self) -> None:
        # Pre-reg Appendix A row "Permutation count" (B = 10,000).
        assert N_BOOTSTRAP_RESAMPLES == 10_000

    def test_bootstrap_p_threshold(self) -> None:
        # Pre-reg §6.6 decision criterion.
        assert BOOTSTRAP_P_THRESHOLD == 0.01

    def test_event_odds_ratio_threshold(self) -> None:
        # Pre-reg Appendix A row "Enrichment event-hit odds ratio" (amendment 2026-09-19).
        assert EVENT_ODDS_RATIO_THRESHOLD == 10.0

    def test_block_length_cap_seconds(self) -> None:
        # 23 h = one-hour slack below the §9.3 24-hour cap.
        assert BLOCK_LENGTH_CAP_SECONDS == 23 * 3600


# ---------------------------------------------------------------------------
# Bootstrap primitive
# ---------------------------------------------------------------------------


class TestBootstrapPrimitive:
    def test_returns_length_n_resamples_int_array(self) -> None:
        scan = _scan_result_df(n=200)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            )
        ]
        out = bootstrap_enrichment_null(
            scan, events, block_length=10, n_resamples=50, top_k=20, seed=1
        )
        assert out.shape == (50,)
        assert out.dtype == np.int64

    def test_events_not_resampled_under_shuffle_or_extension(self) -> None:
        """Per-resample score series is identical across runs that differ
        only in event order or event ID (events don't enter the resampling).

        Verified indirectly: for two event sequences that differ only in
        order, the per-resample overlap counts are equal element-wise
        (because the score series is deterministic given the seed, and
        the events-overlap mask is symmetric under reorder).
        """
        scan = _scan_result_df(n=200)
        # Event set A
        events_a = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            ),
            EventWindow(
                event_id=2, start=_ts("2000-01-01T01:00:00"), end=_ts("2000-01-01T01:30:00")
            ),
        ]
        # Same events, reverse order
        events_b = list(reversed(events_a))
        counts_a = bootstrap_enrichment_null(
            scan, events_a, block_length=5, n_resamples=100, top_k=20, seed=2
        )
        counts_b = bootstrap_enrichment_null(
            scan, events_b, block_length=5, n_resamples=100, top_k=20, seed=2
        )
        np.testing.assert_array_equal(counts_a, counts_b)

    def test_block_starts_in_valid_range(self) -> None:
        """All sampled blocks start in ``[0, N - block_length]``; no circular wrap.

        Verified by exercising a deterministic small case and checking
        that the resampled values are all drawn from the score range —
        if a wrap-around bug occurred, indices outside ``[0, N)`` would
        either error or produce known-impossible values.

        Block length 30 of 100 (= 30 %) crosses the 10 % warning
        threshold; we suppress the resulting :class:`UserWarning`
        for this specific test because the *boundary correctness*
        is what's being verified, not the warning behaviour (that
        is in :meth:`test_block_ratio_warning_emitted`).
        """
        scan = _scan_result_df(n=100, scores=np.arange(100, dtype=np.float64))
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            out = bootstrap_enrichment_null(
                scan,
                events=[
                    EventWindow(
                        event_id=1,
                        start=_ts("2099-01-01T00:00:00"),
                        end=_ts("2099-01-01T00:01:00"),
                    )
                ],
                block_length=30,
                n_resamples=100,
                top_k=10,
                seed=3,
            )
        # No exception → block indices stayed in range. The far-future
        # event guarantees zero overlap regardless of the score series.
        assert out.shape == (100,)
        assert (out == 0).all()

    def test_block_ratio_warning_emitted(self) -> None:
        """``block_length / N > 0.10`` raises ``UserWarning``; inference continues."""
        scan = _scan_result_df(n=100)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T00:01:00")
            )
        ]
        with _stdlib_warnings.catch_warnings(record=True) as caught:
            _stdlib_warnings.simplefilter("always")
            out = bootstrap_enrichment_null(
                scan, events, block_length=50, n_resamples=10, top_k=5, seed=4
            )
        warnings_about_ratio = [w for w in caught if "block_length" in str(w.message)]
        assert warnings_about_ratio, f"expected a UserWarning; got {caught}"
        # And the inference still ran:
        assert out.shape == (10,)

    def test_block_ratio_no_warning_under_threshold(self) -> None:
        """At the boundary ``block_length / N ≤ 0.10``, no warning fires."""
        # 10% exactly: 10 of 100. The implementation warns on *>*, so
        # this should be silent.
        scan = _scan_result_df(n=100)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T00:01:00")
            )
        ]
        with _stdlib_warnings.catch_warnings(record=True) as caught:
            _stdlib_warnings.simplefilter("always")
            bootstrap_enrichment_null(scan, events, block_length=10, n_resamples=5, top_k=5, seed=5)
        assert not [w for w in caught if "block_length" in str(w.message)], (
            f"unexpected warning: {[str(w.message) for w in caught]}"
        )

    def test_determinism(self) -> None:
        scan = _scan_result_df(n=200)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:05:00"), end=_ts("2000-01-01T00:20:00")
            )
        ]
        out_a = bootstrap_enrichment_null(
            scan, events, block_length=10, n_resamples=100, top_k=30, seed=42
        )
        out_b = bootstrap_enrichment_null(
            scan, events, block_length=10, n_resamples=100, top_k=30, seed=42
        )
        np.testing.assert_array_equal(out_a, out_b)

    def test_empty_scan_returns_zeros(self) -> None:
        empty = pd.DataFrame(
            {
                "window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "score": pd.Series(dtype=np.float64),
            }
        )
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        out = bootstrap_enrichment_null(
            empty, events, block_length=1, n_resamples=10, top_k=5, seed=1
        )
        assert out.shape == (10,)
        assert (out == 0).all()

    def test_empty_events_returns_zeros(self) -> None:
        scan = _scan_result_df(n=100)
        out = bootstrap_enrichment_null(scan, [], block_length=5, n_resamples=10, top_k=5, seed=1)
        assert (out == 0).all()

    def test_block_length_validation(self) -> None:
        scan = _scan_result_df(n=100)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        with pytest.raises(ValueError, match="block_length must be positive"):
            bootstrap_enrichment_null(scan, events, block_length=0, n_resamples=10)
        with pytest.raises(ValueError, match="exceeds series length"):
            bootstrap_enrichment_null(scan, events, block_length=200, n_resamples=10)

    def test_n_resamples_must_be_positive(self) -> None:
        scan = _scan_result_df(n=100)
        with pytest.raises(ValueError, match="n_resamples"):
            bootstrap_enrichment_null(scan, [], block_length=5, n_resamples=0)

    def test_null_behaviour_on_iid_scores(self) -> None:
        """On i.i.d. (block-length-1) scores, the mean bootstrap count is sensible.

        Construct a scan_result with i.i.d. uniform scores and an event
        that overlaps roughly 5% of windows. With block_length=1 and
        top_k=50 out of N=1000, the expected count under the null is
        approximately ``5% × 50 = 2.5`` (1 event × probability of any
        of its overlap-windows landing in top-50 = 1 - (1 - 0.05)^50 ≈
        0.92). With one event, the bootstrap count is either 0 or 1,
        so the mean is ≈ 0.92.

        This is a loose Monte-Carlo sanity check, not a calibration
        test. The point is that the bootstrap's mean overlap rate
        tracks the analytical null and is not catastrophically off
        (e.g. mean = 0 or mean = 1 across all resamples).
        """
        rng = np.random.default_rng(123)
        n = 1000
        scan = _scan_result_df(n=n, scores=rng.standard_normal(n))
        base_ts = datetime(2000, 1, 1, tzinfo=timezone.utc)
        # Event covers 50 anomaly windows worth of time (= 50 × 300 s
        # stride window + the 900 s window length).
        events = [
            EventWindow(
                event_id=1,
                start=pd.Timestamp(base_ts + timedelta(seconds=300)),
                end=pd.Timestamp(base_ts + timedelta(seconds=300 + 50 * 300)),
            )
        ]
        counts = bootstrap_enrichment_null(
            scan, events, block_length=1, n_resamples=500, top_k=50, seed=2026
        )
        # With ~50/1000 = 5% windows overlapping the event, top-50
        # uniformly random has high probability of at least one hit;
        # the bootstrap mean should sit between 0.5 and 1.0.
        mean_count = float(counts.mean())
        assert 0.5 < mean_count <= 1.0, (
            f"bootstrap mean overlap count {mean_count} not in (0.5, 1.0]; "
            "the bootstrap may not be doing what it should on i.i.d. data"
        )


# ---------------------------------------------------------------------------
# P-value formula
# ---------------------------------------------------------------------------


class TestPValueFormula:
    def test_formula_matches_hand_computed(self) -> None:
        from gcpsig.anomaly.enrichment import _bootstrap_p_value

        counts = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9], dtype=np.int64)
        # observed = 7: counts >= 7 are {7, 8, 9} → 3.
        # (1 + 3) / (10 + 1) = 4/11.
        assert _bootstrap_p_value(7, counts) == pytest.approx(4 / 11)

    def test_extreme_observed_returns_minimum_p(self) -> None:
        """Observed exceeds all bootstrap counts → p = 1 / (B + 1)."""
        from gcpsig.anomaly.enrichment import _bootstrap_p_value

        counts = np.array([0, 1, 2, 3, 4], dtype=np.int64)
        observed = 10
        p = _bootstrap_p_value(observed, counts)
        assert p == pytest.approx(1 / 6)

    def test_observed_equal_to_max_is_not_minimum(self) -> None:
        """Phipson & Smyth's +1 correction means equality counts as ≥."""
        from gcpsig.anomaly.enrichment import _bootstrap_p_value

        counts = np.array([0, 1, 2], dtype=np.int64)
        observed = 2  # one count is ≥ observed.
        p = _bootstrap_p_value(observed, counts)
        assert p == pytest.approx(2 / 4)


# ---------------------------------------------------------------------------
# CalibrationPendingError / config loading
# ---------------------------------------------------------------------------


class TestCalibrationPendingError:
    def test_missing_config_file_raises(self, tmp_path: _Path) -> None:
        scan = _scan_result_df(n=100)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        with pytest.raises(CalibrationPendingError, match=r"§9\.3"):
            compute_enrichment_verdict(
                scan,
                events,
                block_length_seconds=None,
                config_path=tmp_path / "does_not_exist.yaml",
                n_resamples=10,
                top_k=10,
            )

    def test_present_config_missing_key_raises(self, tmp_path: _Path) -> None:
        config_path = tmp_path / "registered.yaml"
        config_path.write_text(_yaml.safe_dump({"phase4": {"unrelated": 1}}), encoding="utf-8")
        scan = _scan_result_df(n=100)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:00:00"), end=_ts("2000-01-01T01:00:00")
            )
        ]
        with pytest.raises(CalibrationPendingError, match="block_length_seconds"):
            compute_enrichment_verdict(
                scan,
                events,
                block_length_seconds=None,
                config_path=config_path,
                n_resamples=10,
                top_k=10,
            )

    def test_non_integer_config_value_raises(self, tmp_path: _Path) -> None:
        config_path = tmp_path / "registered.yaml"
        config_path.write_text(
            _yaml.safe_dump({"phase4": {"bootstrap": {"block_length_seconds": "twelve"}}}),
            encoding="utf-8",
        )
        with pytest.raises(CalibrationPendingError, match="integer"):
            compute_enrichment_verdict(
                _scan_result_df(n=100),
                [],
                block_length_seconds=None,
                config_path=config_path,
                n_resamples=10,
                top_k=10,
            )


# ---------------------------------------------------------------------------
# Block-length sourcing: explicit vs config
# ---------------------------------------------------------------------------


class TestBlockLengthSourcing:
    def test_explicit_block_length_used(self, tmp_path: _Path) -> None:
        scan = _scan_result_df(n=200)
        verdict = compute_enrichment_verdict(
            scan,
            events=[],
            block_length_seconds=600,
            n_resamples=10,
            top_k=10,
        )
        assert verdict.block_length_seconds == 600
        assert verdict.config_echo["block_length_seconds"] == 600
        assert verdict.config_echo["config_source"] == "explicit"
        assert verdict.config_echo["config_file"] is None

    def test_config_block_length_used(self, tmp_path: _Path) -> None:
        config_path = tmp_path / "registered.yaml"
        _write_config_with_block_length(config_path, block_length_seconds=900)
        scan = _scan_result_df(n=200)
        verdict = compute_enrichment_verdict(
            scan,
            events=[],
            block_length_seconds=None,
            config_path=config_path,
            n_resamples=10,
            top_k=10,
        )
        assert verdict.block_length_seconds == 900
        assert verdict.config_echo["config_source"] == "config_file"
        assert verdict.config_echo["config_file"] == str(config_path)

    def test_explicit_negative_block_length_rejected(self) -> None:
        with pytest.raises(ValueError, match="block_length_seconds must be positive"):
            compute_enrichment_verdict(
                _scan_result_df(n=100),
                events=[],
                block_length_seconds=-1,
                n_resamples=10,
            )


# ---------------------------------------------------------------------------
# Verdict zone classification
# ---------------------------------------------------------------------------


class TestVerdictZone:
    """Drive each of the four returnable zones via constructed inputs.

    Uses the internal ``_classify_verdict_zone`` directly so we don't
    have to engineer scan_result + events to reach each branch under
    the full pipeline. The end-to-end coverage is in
    :class:`TestEndToEndChunk5b` below.
    """

    def test_enriched(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        zone = _classify_verdict_zone(
            p_value=0.005,
            event_odds_ratio=15.0,
            block_length_seconds=3600,
        )
        assert zone == "enriched"

    def test_not_enriched_low_precision(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        # p < 0.01 but the event-hit odds ratio < 10.
        zone = _classify_verdict_zone(
            p_value=0.005,
            event_odds_ratio=5.0,
            block_length_seconds=3600,
        )
        assert zone == "not_enriched_low_precision"

    def test_not_enriched_low_p(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        zone = _classify_verdict_zone(
            p_value=0.5,
            event_odds_ratio=20.0,
            block_length_seconds=3600,
        )
        assert zone == "not_enriched_low_p"

    def test_descriptive_only_overrides_p_and_precision(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        # Even with very-significant inputs, a cap-or-beyond block
        # length downgrades to descriptive.
        zone = _classify_verdict_zone(
            p_value=0.0001,
            event_odds_ratio=100.0,
            block_length_seconds=BLOCK_LENGTH_CAP_SECONDS + 1,
        )
        assert zone == "descriptive_only"

    def test_descriptive_only_at_exact_cap(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        # Cap is inclusive (≥), so equality triggers.
        zone = _classify_verdict_zone(
            p_value=0.5,
            event_odds_ratio=1.0,
            block_length_seconds=BLOCK_LENGTH_CAP_SECONDS,
        )
        assert zone == "descriptive_only"


# ---------------------------------------------------------------------------
# Verdict-zone end-to-end
# ---------------------------------------------------------------------------


class TestVerdictZoneEndToEnd:
    def test_descriptive_only_via_block_length_at_cap(self) -> None:
        """Pass ``block_length_seconds = BLOCK_LENGTH_CAP_SECONDS + 1``;
        verify zone is ``descriptive_only`` regardless of the p-value.

        A cap-or-beyond block length is, by definition, a large
        fraction of any reasonable scoring archive — so the 10 %
        block-to-series warning fires alongside the descriptive
        verdict. That co-firing is expected (the descriptive verdict
        is the §10 contingency the warning advises), so we suppress
        the warning to focus on the zone classification.
        """
        scan = _scan_result_df(n=500)
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            verdict = compute_enrichment_verdict(
                scan,
                events=[],
                block_length_seconds=BLOCK_LENGTH_CAP_SECONDS + 1,
                n_resamples=10,
                top_k=10,
                window_seconds=900,
                stride_seconds=300,
            )
        # block_length_windows = (23*3600+1) // 300 = 276 → 276 / 500
        # = 0.55, large fraction of series. Inference still runs and
        # the zone is descriptive_only regardless.
        assert verdict.verdict_zone == "descriptive_only"
        # P-value is still reported.
        assert 0.0 < verdict.p_value <= 1.0

    def test_calibration_pending_zone_never_returned(self, tmp_path: _Path) -> None:
        """``calibration_pending`` is raised, not returned.

        Confirms the type-system invariant: code that handles an
        :class:`EnrichmentVerdict` need only branch over the four
        returnable zones.
        """
        with pytest.raises(CalibrationPendingError):
            compute_enrichment_verdict(
                _scan_result_df(n=100),
                events=[],
                block_length_seconds=None,
                config_path=tmp_path / "nope.yaml",
                n_resamples=10,
                top_k=10,
            )


# ---------------------------------------------------------------------------
# Verdict envelope
# ---------------------------------------------------------------------------


class TestVerdictEnvelope:
    def test_write_envelope_round_trip(self, tmp_path: _Path) -> None:
        scan = _scan_result_df(n=200)
        verdict = compute_enrichment_verdict(
            scan,
            events=[],
            block_length_seconds=600,
            n_resamples=10,
            top_k=10,
        )
        path = tmp_path / "phase4_enrichment.json"
        from datetime import datetime as _datetime
        from datetime import timezone as _timezone

        write_enrichment_verdict(
            verdict,
            path,
            allow_overwrite=False,
            notes="unit test",
            timestamp=_datetime(2026, 5, 15, 12, 0, 0, tzinfo=_timezone.utc),
            git_commit="abcdef1234567890",
        )
        payload = json.loads(path.read_text())
        # Envelope fields.
        assert payload["schema_version"] == "1"
        assert payload["control_id"] == "phase4_enrichment"
        assert payload["timestamp"].startswith("2026-05-15T12:00:00")
        assert payload["git_commit"] == "abcdef1234567890"
        assert payload["notes"] == "unit test"
        # Result body carries the EnrichmentVerdict structure.
        assert payload["result"]["block_length_seconds"] == 600
        assert payload["result"]["verdict_zone"] == verdict.verdict_zone
        assert "observation" in payload["result"]
        assert payload["result"]["observation"]["top_k"] == 10

    def test_write_refuses_overwrite(self, tmp_path: _Path) -> None:
        scan = _scan_result_df(n=200)
        verdict = compute_enrichment_verdict(
            scan,
            events=[],
            block_length_seconds=600,
            n_resamples=10,
            top_k=10,
        )
        path = tmp_path / "phase4_enrichment.json"
        from datetime import datetime as _datetime
        from datetime import timezone as _timezone

        write_enrichment_verdict(
            verdict,
            path,
            timestamp=_datetime(2026, 5, 15, 12, 0, 0, tzinfo=_timezone.utc),
            git_commit="abc",
        )
        # Second write without allow_overwrite raises.
        with pytest.raises(FileExistsError):
            write_enrichment_verdict(
                verdict,
                path,
                timestamp=_datetime(2026, 5, 15, 12, 1, 0, tzinfo=_timezone.utc),
                git_commit="abc",
            )

    def test_write_allows_overwrite_with_flag(self, tmp_path: _Path) -> None:
        scan = _scan_result_df(n=200)
        verdict = compute_enrichment_verdict(
            scan,
            events=[],
            block_length_seconds=600,
            n_resamples=10,
            top_k=10,
        )
        path = tmp_path / "phase4_enrichment.json"
        from datetime import datetime as _datetime
        from datetime import timezone as _timezone

        write_enrichment_verdict(
            verdict,
            path,
            timestamp=_datetime(2026, 5, 15, 12, 0, 0, tzinfo=_timezone.utc),
            git_commit="abc",
        )
        # Second write with the flag succeeds.
        write_enrichment_verdict(
            verdict,
            path,
            allow_overwrite=True,
            timestamp=_datetime(2026, 5, 15, 12, 1, 0, tzinfo=_timezone.utc),
            git_commit="def",
        )
        payload = json.loads(path.read_text())
        # New timestamp present.
        assert payload["timestamp"].startswith("2026-05-15T12:01:00")
        assert payload["git_commit"] == "def"


# ---------------------------------------------------------------------------
# End-to-end determinism and integration
# ---------------------------------------------------------------------------


class TestEndToEndChunk5b:
    def test_compute_enrichment_verdict_is_deterministic(self) -> None:
        scan = _scan_result_df(n=300)
        events = [
            EventWindow(
                event_id=1, start=_ts("2000-01-01T00:01:00"), end=_ts("2000-01-01T00:02:00")
            )
        ]
        v_a = compute_enrichment_verdict(
            scan, events, block_length_seconds=600, n_resamples=200, top_k=30, seed=11
        )
        v_b = compute_enrichment_verdict(
            scan, events, block_length_seconds=600, n_resamples=200, top_k=30, seed=11
        )
        # Equality on the full structure: observation + p_value +
        # block_length + n_resamples + verdict_zone + config_echo.
        assert v_a == v_b

    def test_empty_events_produces_sensible_verdict(
        self,
        synthetic_null_scan_result: ScanResult,
    ) -> None:
        """End-to-end against the chunk-3 synthetic-null scan result.

        Empty event sequence — all bootstrap counts are 0, observed
        count is 0, p-value is ``1 / (B + 1)`` (Phipson & Smyth's
        minimum), zone is ``not_enriched_low_p``.

        Block length is a defensible synthetic value (900 s = one
        anomaly-window duration; not a §9.3 calibrated number).
        """
        verdict = compute_enrichment_verdict(
            synthetic_null_scan_result.scores,
            events=[],
            block_length_seconds=900,
            n_resamples=200,
            top_k=20,
            seed=12,
        )
        assert verdict.observation.n_events_overlapping == 0
        assert verdict.observation.n_events_total == 0
        # With observed = 0 and all bootstrap counts = 0, all counts
        # are ≥ observed → (1 + B) / (B + 1) = 1.0.
        assert verdict.p_value == 1.0
        # Zone: p ≥ 0.01 → not_enriched_low_p.
        assert verdict.verdict_zone == "not_enriched_low_p"

    def test_integration_with_registry_adapter(self, tmp_path: _Path) -> None:
        """End-to-end with ``from_event_registry`` adapter.

        Builds a synthetic registry with one event, runs the full
        verdict pipeline against a small scan_result, asserts the
        verdict carries sensible shape.
        """
        # Reuse TestRegistryAdapter's synthetic registry construction.
        registry_test = TestRegistryAdapter()
        registry = registry_test._registry_with_event_25_and_351()
        events = from_event_registry(registry, include_excluded=False)
        scan = _scan_result_df(n=500)
        verdict = compute_enrichment_verdict(
            scan,
            events,
            block_length_seconds=600,
            n_resamples=100,
            top_k=20,
            seed=13,
        )
        assert isinstance(verdict, EnrichmentVerdict)
        # Two distinct event_ids in the registry (25 and 351, after
        # filtering out the excluded #999).
        assert verdict.observation.n_events_total == 2
        # Verdict zone is one of the four returnable values.
        assert verdict.verdict_zone in {
            "enriched",
            "not_enriched_low_p",
            "not_enriched_low_precision",
            "descriptive_only",
        }

    def test_smoke_shapes_and_types(self) -> None:
        scan = _scan_result_df(n=100)
        verdict = compute_enrichment_verdict(
            scan, events=[], block_length_seconds=600, n_resamples=10, top_k=10
        )
        assert isinstance(verdict, EnrichmentVerdict)
        assert isinstance(verdict.observation, EnrichmentObservation)
        assert isinstance(verdict.p_value, float)
        assert isinstance(verdict.block_length_seconds, int)
        assert isinstance(verdict.n_bootstrap_resamples, int)
        assert isinstance(verdict.verdict_zone, str)
        assert isinstance(verdict.config_echo, dict)


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions
#
# Everything below was added while adjudicating surviving mutants in
# ``src/gcpsig/anomaly/enrichment.py``. Each class names, in its
# docstring, the thing the pre-existing fixtures could not see.
# ---------------------------------------------------------------------------


class TestHalfOpenBoundaryAwayFromCountEventOverlaps:
    """The strict half-open overlap rule, at the two other places it is written.

    ``TestCountEventOverlaps`` pins the boundary convention for
    :func:`count_event_overlaps` (``test_boundary_event_start_equals_anomaly_end``
    and its mirror). The *same* two inequalities are re-written by hand in
    :func:`compute_base_rate` and again inside
    :func:`bootstrap_enrichment_null`, and neither copy was exercised at
    the boundary: ``TestComputeBaseRate.test_analytical_reference``
    hand-counts with a ``_per_event`` helper that repeats the
    implementation's own expression (so it moves with a mutated copy),
    and every bootstrap fixture places its events strictly inside or
    strictly outside a window.

    Relaxing either copy to ``<=`` / ``>=`` would make an event whose
    interval merely *abuts* an anomaly window count as an overlap —
    inflating both the base rate and the bootstrap null. The module
    docstring ("Both inequalities strict") and ``docs/pre_registration.md``
    §6.6 fix the convention.
    """

    @staticmethod
    def _one_window_scan() -> pd.DataFrame:
        # Single anomaly window [00:00:00, 00:15:00) at the default
        # WINDOW_SECONDS = 900.
        return pd.DataFrame({"window_start": [_ts("2000-01-01T00:00:00")]})

    def test_base_rate_event_start_equals_anomaly_end(self) -> None:
        scan = self._one_window_scan()
        abutting = EventWindow(
            event_id=1,
            start=_ts("2000-01-01T00:15:00"),  # == window end
            end=_ts("2000-01-01T00:20:00"),
        )
        assert compute_base_rate(scan, [abutting]) == 0.0
        # Sanity: nudging the event one second earlier does overlap, so
        # the 0.0 above is the boundary rule and not a dead fixture.
        overlapping = EventWindow(
            event_id=1,
            start=_ts("2000-01-01T00:14:59"),
            end=_ts("2000-01-01T00:20:00"),
        )
        assert compute_base_rate(scan, [overlapping]) == 1.0

    def test_base_rate_event_end_equals_anomaly_start(self) -> None:
        scan = self._one_window_scan()
        abutting = EventWindow(
            event_id=1,
            start=_ts("1999-12-31T23:50:00"),
            end=_ts("2000-01-01T00:00:00"),  # == window start
        )
        assert compute_base_rate(scan, [abutting]) == 0.0
        overlapping = EventWindow(
            event_id=1,
            start=_ts("1999-12-31T23:50:00"),
            end=_ts("2000-01-01T00:00:01"),
        )
        assert compute_base_rate(scan, [overlapping]) == 1.0

    def test_bootstrap_event_start_equals_anomaly_end(self) -> None:
        scan = _scan_result_df(n=6)  # 300 s stride, scores = arange(6)
        # Window 5 = [00:25:00, 00:40:00); the event starts exactly at
        # its end and lies past every other window's end.
        abutting = EventWindow(
            event_id=1,
            start=_ts("2000-01-01T00:40:00"),
            end=_ts("2000-01-01T00:50:00"),
        )
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            counts = bootstrap_enrichment_null(
                scan, [abutting], block_length=6, n_resamples=8, top_k=1, seed=101
            )
        assert (counts == 0).all(), f"abutting event counted as an overlap: {counts}"

    def test_bootstrap_event_end_equals_anomaly_start(self) -> None:
        scan = _scan_result_df(n=6)
        # Window 5 starts at 00:25:00; the event ends exactly there.
        # It *does* overlap the earlier windows, but those never reach
        # the top-1 slice (scores are arange, so window 5 is the top).
        abutting = EventWindow(
            event_id=1,
            start=_ts("2000-01-01T00:10:00"),
            end=_ts("2000-01-01T00:25:00"),
        )
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            counts = bootstrap_enrichment_null(
                scan, [abutting], block_length=6, n_resamples=8, top_k=1, seed=102
            )
        assert (counts == 0).all(), f"abutting event counted as an overlap: {counts}"


class TestBlockIndexConstruction:
    """The moving-block index array, pinned by a degenerate-but-legal fixture.

    ``test_block_starts_in_valid_range`` claims to verify "no circular
    wrap", but its event sits in 2099 and can never overlap anything, so
    ``(out == 0).all()`` holds for *any* index array — including one full
    of negative indices, which numpy silently wraps rather than raising.
    Nothing else in the suite constrains how ``block_indices`` is built,
    so the sampled start range and the ``repeat + tile`` expansion were
    both free to move.

    The fixture here removes the randomness instead of averaging over it:
    when ``block_length == len(scan_result)`` there is exactly one legal
    block decomposition (a single block starting at 0), so *every*
    resample must reproduce the observed series, and therefore the
    observed top-``k`` overlap count, exactly. That makes the identity
    ``counts[b] == count_event_overlaps(top-k rows, events)`` an
    inference-level property of the moving-block bootstrap rather than a
    recorded output.
    """

    # Windows are [300 i, 300 i + 900) seconds from 2000-01-01T00:00:00Z.
    # Event A's instant (1500 s) lies in windows {3, 4, 5};
    # event C's instant (2100 s) lies in windows {5, 6, 7}.
    _N = 8

    @staticmethod
    def _events() -> list[EventWindow]:
        return [
            EventWindow(
                event_id=1,
                start=_ts("2000-01-01T00:25:00"),
                end=_ts("2000-01-01T00:25:01"),
            ),
            EventWindow(
                event_id=3,
                start=_ts("2000-01-01T00:35:00"),
                end=_ts("2000-01-01T00:35:01"),
            ),
        ]

    def test_full_length_block_is_the_identity_resample(self) -> None:
        scan = _scan_result_df(n=self._N)  # scores = arange(8)
        events = self._events()
        # Independent oracle: the top-3 rows of the *unresampled* series
        # are positions 5, 6, 7, and count_event_overlaps is separately
        # pinned (including at the half-open boundary).
        expected = count_event_overlaps(scan.iloc[[5, 6, 7]], events)
        assert expected == 2, "fixture drifted: expected both events in the top-3 slice"
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            counts = bootstrap_enrichment_null(
                scan,
                events,
                block_length=self._N,
                n_resamples=40,
                top_k=3,
                seed=2026,
            )
        assert (counts == expected).all(), (
            f"with block_length == series length the only legal resample is the "
            f"identity, so every count must be {expected}; got {np.unique(counts)}"
        )

    def test_top_k_one_below_series_length_is_a_legal_configuration(self) -> None:
        """``top_k = N - 1`` must select the N-1 highest-scoring windows.

        This is the tightest ``top_k`` that still takes the
        ``argpartition`` branch (``top_k = N`` short-circuits to an
        all-true mask), and it is the only value at which an off-by-one
        in the pivot index becomes observable rather than merely
        probable: the pivot has to stay inside ``[0, N)``.
        """
        scan = _scan_result_df(n=self._N)
        events = self._events()
        expected = count_event_overlaps(scan.iloc[1:], events)
        with _stdlib_warnings.catch_warnings():
            _stdlib_warnings.simplefilter("ignore", UserWarning)
            counts = bootstrap_enrichment_null(
                scan,
                events,
                block_length=self._N,
                n_resamples=8,
                top_k=self._N - 1,
                seed=2027,
            )
        assert (counts == expected).all(), (
            f"top_k = N - 1 must select every window but the lowest-scoring one; "
            f"expected {expected}, got {np.unique(counts)}"
        )


class TestConfigBlockLengthBounds:
    """The config-file block length at its two decisive values.

    ``TestCalibrationPendingError`` covers a missing file, a missing key
    and a non-integer value, but never a value that is an integer and
    *not* positive. So ``cursor <= 0`` could relax to ``cursor < 0``
    (letting a calibrated block length of zero through, where it is
    silently rounded up to one window by ``max(1, ...)`` in
    :func:`compute_enrichment_verdict` rather than reported as a
    calibration failure), or tighten to ``cursor <= 1`` (rejecting a
    legal one-second block length), with nothing noticing either way.
    """

    def test_zero_block_length_in_config_is_a_calibration_failure(self, tmp_path: _Path) -> None:
        config_path = tmp_path / "registered.yaml"
        _write_config_with_block_length(config_path, block_length_seconds=0)
        with pytest.raises(CalibrationPendingError, match="must be positive"):
            compute_enrichment_verdict(
                _scan_result_df(n=40),
                events=[],
                block_length_seconds=None,
                config_path=config_path,
                n_resamples=5,
                top_k=5,
            )

    def test_smallest_positive_block_length_in_config_is_accepted(self, tmp_path: _Path) -> None:
        config_path = tmp_path / "registered.yaml"
        _write_config_with_block_length(config_path, block_length_seconds=1)
        verdict = compute_enrichment_verdict(
            _scan_result_df(n=40),
            events=[],
            block_length_seconds=None,
            config_path=config_path,
            n_resamples=5,
            top_k=5,
        )
        assert verdict.block_length_seconds == 1
        assert verdict.config_echo["config_source"] == "config_file"


class TestVerdictZoneThresholdInclusivity:
    """The event-hit odds ratio exactly at the pre-registered threshold.

    ``TestVerdictZone`` drives the effect-size branch from 15.0 (above) and
    5.0 (below); neither locates the comparison, so ``>=`` could weaken
    to ``>``. The pre-registration states the rule as "odds **≥** 10 × the
    chance odds" (§6.6 and Appendix A row "Enrichment event-hit odds ratio",
    amendment 2026-09-19), so equality must return ``enriched``. The sibling cap comparison already has its
    equality case (``test_descriptive_only_at_exact_cap``); this is the
    missing half of that pair.

    Written against the symbol rather than the literal so it survives a
    legitimate amendment to the threshold's *value*; the value itself is
    pinned literally by
    :meth:`TestChunk5bConstants.test_event_odds_ratio_threshold`.
    """

    def test_enriched_at_exact_precision_threshold(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        zone = _classify_verdict_zone(
            p_value=0.005,
            event_odds_ratio=EVENT_ODDS_RATIO_THRESHOLD,
            block_length_seconds=3600,
        )
        assert zone == "enriched"

    def test_just_below_threshold_is_low_precision(self) -> None:
        from gcpsig.anomaly.enrichment import _classify_verdict_zone

        zone = _classify_verdict_zone(
            p_value=0.005,
            event_odds_ratio=np.nextafter(EVENT_ODDS_RATIO_THRESHOLD, 0.0),
            block_length_seconds=3600,
        )
        assert zone == "not_enriched_low_precision"


# ---------------------------------------------------------------------------
# The event-hit odds ratio (amendment 2026-09-19)
# ---------------------------------------------------------------------------


class TestEventOddsRatio:
    """The §6.6 effect-size bar: event-hit odds against the chance odds.

    Oracles: hand arithmetic for the pure function; for the verdict, a random ranking, where the
    observed hit count *is* a draw from chance by construction. The retired precision multiplier
    is measured alongside on the same rankings, because what it did there is the defect.
    """

    def test_known_value(self) -> None:
        # (20 / 80) / (5 / 95) = 0.25 / 0.0526315... = 4.75
        assert event_odds_ratio(20, 100, 5.0) == pytest.approx(4.75, rel=1e-12)

    def test_it_is_the_plain_ratio_when_chance_is_small(self) -> None:
        # M = 10,000, chance 2: (20/9980) / (2/9998) = 10.018...
        assert event_odds_ratio(20, 10_000, 2.0) == pytest.approx(20 / 2, rel=0.002)

    def test_it_stays_attainable_when_chance_is_large(self) -> None:
        """24-h events at the production geometry: chance hits 40 of 450. The plain ratio would
        need 400 hits; the odds ratio reaches 10 at 223 (docs/phase4_diagnostics.md 2026-09-19)."""
        assert event_odds_ratio(223, 450, 40.0) >= 10.0
        assert event_odds_ratio(222, 450, 40.0) < 10.0

    @pytest.mark.parametrize(
        ("n_hit", "n_events", "null_mean", "expected"),
        [
            (0, 0, 0.0, 0.0),  # no events
            (5, 10, 10.0, 0.0),  # chance already hits every event
            (10, 10, 12.0, 0.0),  # ... even when every event is hit
            (10, 10, 3.0, float("inf")),  # every event hit, chance does not
            (3, 10, 0.0, float("inf")),  # chance hits none, some hit
            (0, 10, 0.0, 0.0),  # nothing either way
        ],
    )
    def test_conventions(
        self, n_hit: int, n_events: int, null_mean: float, expected: float
    ) -> None:
        assert event_odds_ratio(n_hit, n_events, null_mean) == expected

    @pytest.mark.parametrize(("n_hit", "null_mean"), [(-1, 1.0), (11, 1.0), (5, -0.5)])
    def test_rejects_impossible_inputs(self, n_hit: int, null_mean: float) -> None:
        with pytest.raises(ValueError):
            event_odds_ratio(n_hit, 10, null_mean)

    @staticmethod
    def _archive(
        rng: np.random.Generator,
        *,
        n: int,
        n_events: int,
        length: int,
        scores: np.ndarray | None = None,
    ) -> tuple[pd.DataFrame, list[EventWindow], list[int]]:
        scan = _scan_result_df(n=n, scores=rng.standard_normal(n) if scores is None else scores)
        starts = scan["window_start"]
        slots = rng.choice(n // length, size=n_events, replace=False) * length
        events = [
            EventWindow(
                event_id=i,
                start=starts.iloc[s] + pd.Timedelta(seconds=1),
                end=starts.iloc[s + length - 1] + pd.Timedelta(seconds=1),
            )
            for i, s in enumerate(slots)
        ]
        return scan, events, [int(x) for x in slots]

    def test_a_random_ranking_sits_at_chance_and_the_retired_multiplier_did_not(self) -> None:
        rng = np.random.default_rng(20260919)
        odds, retired = [], []
        for _ in range(12):
            scan, events, _ = self._archive(rng, n=3_000, n_events=30, length=12)
            v = compute_enrichment_verdict(
                scan,
                events,
                block_length_seconds=900,
                n_resamples=200,
                top_k=60,
                seed=int(rng.integers(1 << 30)),
            )
            odds.append(v.event_odds_ratio)
            retired.append(v.observation.precision_at_k / v.observation.base_rate)
        # Chance by construction: the odds ratio averages about 1 ...
        assert 0.6 < float(np.mean(odds)) < 1.5
        # ... while the retired multiplier averaged about the number of events, clearing its 10×
        # bar on a ranking that carries no signal at all.
        assert float(np.mean(retired)) > 15.0

    def test_detected_but_below_the_bar_is_not_enriched(self) -> None:
        """The defect, end to end: long events, a ranking that hits more of them than chance (the
        bootstrap rejects) but not an order of magnitude more in odds. Under the retired
        multiplier this verdict read ``enriched``."""
        rng = np.random.default_rng(7)
        n, length = 2_000, 20
        scores = rng.standard_normal(n)
        scan, events, slots = self._archive(rng, n=n, n_events=40, length=length, scores=scores)
        # Lift the first window of 24 events into the top 40: well above chance, below 10× odds.
        first = slots[:24]
        scores = scores.copy()
        scores[first] = 10.0 + rng.random(len(first))
        scan = scan.assign(score=scores)
        v = compute_enrichment_verdict(
            scan, events, block_length_seconds=900, n_resamples=200, top_k=40, seed=3
        )
        assert v.p_value < BOOTSTRAP_P_THRESHOLD
        assert v.event_odds_ratio < EVENT_ODDS_RATIO_THRESHOLD
        assert v.verdict_zone == "not_enriched_low_precision"
        retired = v.observation.precision_at_k / v.observation.base_rate
        assert retired >= 10.0  # what the old rule would have read as "enriched"


class TestTheChanceCountIsTheBootstrapMean:
    """The odds ratio's chance count is the mean of the verdict's own bootstrap null.

    Oracle: an independent call to the public :func:`bootstrap_enrichment_null` with the verdict's
    arguments and seed, which reproduces its counts exactly. The linear approximation
    ``expected_overlap_count`` is a different quantity — it overstates chance once events are long
    enough to be hit more than once, which would make the bar silently harder — and substituting
    it passed every other test (mutation replay, 2026-09-19); the geometry below separates them.
    """

    def test_it_is_the_bootstrap_mean_and_not_the_linear_approximation(self) -> None:
        rng = np.random.default_rng(11)
        n, length = 2_000, 20
        scan = _scan_result_df(n=n, scores=rng.standard_normal(n))
        starts = scan["window_start"]
        slots = rng.choice(n // length, size=40, replace=False) * length
        events = [
            EventWindow(
                event_id=i,
                start=starts.iloc[s] + pd.Timedelta(seconds=1),
                end=starts.iloc[s + length - 1] + pd.Timedelta(seconds=1),
            )
            for i, s in enumerate(slots)
        ]
        v = compute_enrichment_verdict(
            scan, events, block_length_seconds=900, n_resamples=300, top_k=40, seed=5
        )
        counts = bootstrap_enrichment_null(
            scan, events, block_length=3, top_k=40, window_seconds=900, n_resamples=300, seed=5
        )
        assert v.null_mean_overlap_count == pytest.approx(float(np.mean(counts)), rel=1e-12)
        # The two notions of "chance" differ here by more than a hit, so the check has power.
        assert v.observation.expected_overlap_count - v.null_mean_overlap_count > 1.0
