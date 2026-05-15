r"""Phase 4 enrichment step (chunk 5a): top-``k`` selection, overlap counting, base rate.

The **unblinding** module. Per ``docs/pre_registration.md`` §3.2, this
is the only module in :mod:`gcpsig.anomaly` permitted to import
event-registry-related types — the
:data:`tests/anomaly/test_blinding_boundary.py::_UNBLINDING_MODULE`
sentinel has named ``enrichment`` since chunk 1, and from this commit
forward the blinding test transitions from "at most one importer"
to "exactly one importer" enforcement.

The module itself imports **nothing** from
:mod:`gcpsig.acquisition.registry` directly: the caller is responsible
for turning their event source (an :class:`~gcpsig.acquisition.registry.EventRegistry`
loaded from disk, an in-memory test fixture, or a future Slack-of-the-
fields integration) into a ``Sequence[EventWindow]``. This mirrors
Phase 3 Test E's caller-supplied ``is_nelson_attributed`` classifier
pattern (``docs/phase3_diagnostics.md`` 2026-05-13): the analysis
module declares the shape it consumes; loading and adapter concerns
belong outside.

Scope of this chunk
-------------------
- :class:`EventWindow` — frozen dataclass; an event identifier plus
  a single time interval. Multi-window events (e.g. #351 "World
  Earth Healing Day", eleven 1-hour windows) produce eleven
  ``EventWindow`` entries with the same ``event_id``.
- :data:`TOP_K_WINDOWS` — locked ``k = 500`` per pre-reg Appendix A.
  Distinct from :data:`gcpsig.anomaly.K_NEIGHBORS = 50`; the pre-reg
  reuses the symbol ``k`` for two different parameters and the code
  must not.
- :func:`select_top_k` — slice a ranked DataFrame to the first
  ``top_k`` rows. Pure.
- :func:`count_event_overlaps` — count distinct events overlapping
  any window in the input slice. Pure.
- :func:`compute_base_rate` — expected per-event overlap fraction
  across the full archive. Pure.
- :class:`EnrichmentObservation` — frozen dataclass; structured
  output of :func:`compute_enrichment_observation`.
- :func:`compute_enrichment_observation` — public composition.

Block-bootstrap inference, p-value, and the §7.4 Outcome-6 verdict
are deferred to chunk 5b. This chunk produces the *observed*
enrichment statistic and the precision figure, suitable for both
eyeballing and as input to chunk 5b's bootstrap.

Overlap semantics
-----------------
An anomaly window ``[window_start, window_start + window_seconds)``
and an event window ``[event.start, event.end)`` overlap iff their
half-open intervals intersect, i.e.

    ``window_start < event.end AND window_end > event.start``

Both inequalities strict. Boundary cases — where the anomaly
window's end equals an event's start (or vice versa) — do *not*
overlap. This matches the half-open-interval convention used
throughout the project.

References
----------
- ``docs/pre_registration.md`` §6.6 (top-``k = 500``, overlap
  definition, precision-at-``k`` decision rule); Appendix A rows
  "Enrichment top-k" (``500``) and "Enrichment precision multiplier"
  (``10×``).
- ``docs/phase4_diagnostics.md`` chunk-5a entry.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.anomaly.scan import WINDOW_SECONDS

__all__ = [
    "TOP_K_WINDOWS",
    "EnrichmentObservation",
    "EventWindow",
    "compute_base_rate",
    "compute_enrichment_observation",
    "count_event_overlaps",
    "from_event_registry",
    "select_top_k",
]

#: Number of top-ranked anomaly windows considered by the enrichment
#: test. Locked at pre-reg Appendix A row "Enrichment top-k" (``500``).
#:
#: Distinct from :data:`gcpsig.anomaly.K_NEIGHBORS` (= 50), which is
#: the kNN-Mean's nearest-neighbour count. The pre-reg reuses the
#: symbol ``k`` for two different parameters; the code names them
#: distinctly so a reader cannot confuse them. See
#: ``docs/phase4_diagnostics.md`` chunk-5a entry, "Naming distinction"
#: paragraph.
TOP_K_WINDOWS: Final[int] = 500


@dataclass(frozen=True)
class EventWindow:
    """One time interval associated with a registry event.

    Multi-window events produce multiple ``EventWindow`` entries
    sharing the same ``event_id``; the enrichment functions group
    by ``event_id`` so the union of intervals is treated as the
    event's effective overlap region.

    Attributes
    ----------
    event_id
        Numeric identifier matching the registry's ``Num`` column.
    start, end
        UTC-aware :class:`pandas.Timestamp` bounds of the event
        window. Half-open ``[start, end)``: an anomaly window whose
        end equals ``start`` does *not* overlap.

    Raises
    ------
    ValueError
        If ``start`` or ``end`` is not UTC-aware, or if
        ``start >= end``.
    """

    event_id: int
    start: pd.Timestamp
    end: pd.Timestamp

    def __post_init__(self) -> None:
        """Validate that ``start`` and ``end`` are tz-aware and well-ordered."""
        if self.start.tzinfo is None:
            raise ValueError(
                f"EventWindow.start must be tz-aware; got naive {self.start.isoformat()}"
            )
        if self.end.tzinfo is None:
            raise ValueError(f"EventWindow.end must be tz-aware; got naive {self.end.isoformat()}")
        if self.start >= self.end:
            raise ValueError(
                f"EventWindow.start ({self.start.isoformat()}) must be strictly "
                f"before end ({self.end.isoformat()})"
            )


@dataclass(frozen=True)
class EnrichmentObservation:
    """Structured observed enrichment statistic; chunk 5b consumes this.

    Attributes
    ----------
    n_events_overlapping
        Number of distinct events with at least one
        :class:`EventWindow` overlapping any anomaly window in the
        top-``k`` slice.
    n_events_total
        Number of distinct events represented in the input
        ``events`` sequence (i.e. distinct ``event_id`` values).
    top_k
        The ``k`` actually applied. Equals
        ``min(top_k_argument, len(ranked))``.
    base_rate
        Average per-event overlap probability across the full
        archive: ``Σ_e c_e / (n_events × n_windows)`` where ``c_e``
        is the number of distinct anomaly windows that any of
        event ``e``'s intervals overlap.
    expected_overlap_count
        Expected number of event-window overlap *pairs* in a
        uniformly-random selection of ``top_k`` windows from the
        full archive: ``n_events × top_k × base_rate``. Reported
        for audit alongside the multiplier; not used in the
        decision rule directly.
    precision_at_k
        ``n_events_overlapping / top_k``. Units: distinct events
        per top-``k`` window. ``0.0`` when ``top_k == 0``.
    precision_multiplier
        ``precision_at_k / base_rate``. The pre-reg's §6.6
        decision rule requires ``precision_multiplier ≥ 10`` for
        enrichment to be declared (alongside the chunk-5b
        bootstrap ``p < 0.01``). ``0.0`` when ``base_rate == 0``
        — see the chunk-5a diagnostics' "0/0 convention" paragraph
        for the rationale.
    n_inf_in_top_k
        Count of top-``k`` rows with score ``+∞``. Surfaced as a
        diagnostic — a value close to ``top_k`` flags that the
        scan saturated heavily and the score scale may be telling
        a coarser story than the rank order implies.
    """

    n_events_overlapping: int
    n_events_total: int
    top_k: int
    base_rate: float
    expected_overlap_count: float
    precision_at_k: float
    precision_multiplier: float
    n_inf_in_top_k: int


def select_top_k(
    ranked: pd.DataFrame,
    *,
    top_k: int = TOP_K_WINDOWS,
) -> pd.DataFrame:
    """Return the first ``top_k`` rows of a ranked DataFrame.

    Trusts the chunk-4 ranking contract: the input is assumed
    sorted by ``rank`` ascending (which the chunk-4
    :func:`gcpsig.anomaly.run_rank` guarantees). This function
    does *not* re-validate that invariant — chunks do not
    re-validate upstream contracts. If a caller passes an
    unsorted frame, the slice is "first ``top_k`` rows", not
    "rows with rank ≤ ``top_k``".

    Parameters
    ----------
    ranked
        DataFrame with at least a ``rank`` column. Other columns
        pass through unchanged.
    top_k
        Number of leading rows to take. Defaults to
        :data:`TOP_K_WINDOWS`. ``top_k < 0`` raises
        :class:`ValueError`; ``top_k > len(ranked)`` returns the
        whole frame (no padding, no error). Frames shorter than
        ``top_k`` are a configuration warning (e.g. an archive
        with fewer than 500 scoring windows) but not the
        ranking step's responsibility to surface.

    Returns
    -------
    pandas.DataFrame
        New DataFrame (defensive copy) of length
        ``min(top_k, len(ranked))``. The input is not mutated.

    Raises
    ------
    ValueError
        If ``top_k < 0``.
    """
    if top_k < 0:
        raise ValueError(f"top_k must be non-negative; got {top_k}")
    return ranked.iloc[:top_k].copy()


def count_event_overlaps(
    top_k_windows: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    window_seconds: int = WINDOW_SECONDS,
) -> int:
    """Count distinct events with at least one overlap into the top-``k`` slice.

    Implements pre-reg §6.6's headline statistic: "number of
    registered events whose registry-specified window overlaps any
    top-``k`` window". Multi-interval events count once: if any of
    an event's :class:`EventWindow` entries overlaps any anomaly
    window in ``top_k_windows``, that event contributes ``1`` to the
    count regardless of how many intervals or anomaly windows
    matched.

    Parameters
    ----------
    top_k_windows
        Top-``k`` slice from :func:`select_top_k`. Must have a
        ``window_start`` column of UTC-aware
        ``datetime64[ns, UTC]``.
    events
        Sequence of :class:`EventWindow`. Events with multiple
        intervals appear as multiple entries sharing ``event_id``.
    window_seconds
        Duration of each anomaly window. Defaults to
        :data:`gcpsig.anomaly.WINDOW_SECONDS` (= 900).

    Returns
    -------
    int
        Count of distinct ``event_id`` values with at least one
        overlap.
    """
    if top_k_windows.empty or len(events) == 0:
        return 0
    anomaly_starts = top_k_windows["window_start"]
    anomaly_ends = anomaly_starts + pd.Timedelta(seconds=window_seconds)
    seen: set[int] = set()
    for ew in events:
        if ew.event_id in seen:
            # We already know this event overlaps at least once; any
            # additional interval is irrelevant to the distinct count.
            continue
        # Half-open intersection: strict inequalities both ways.
        if ((anomaly_starts < ew.end) & (anomaly_ends > ew.start)).any():
            seen.add(ew.event_id)
    return len(seen)


def compute_base_rate(
    scan_result: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    window_seconds: int = WINDOW_SECONDS,
) -> float:
    """Compute the expected per-event overlap probability across the full archive.

    For each distinct event ``e``, let ``c_e`` be the number of
    distinct anomaly windows in ``scan_result`` that any of event
    ``e``'s intervals overlap. The base rate is::

        base_rate = (Σ_e c_e) / (n_events × n_windows)

    — the average over events of the per-event single-window overlap
    probability. Used in chunk 5b's enrichment decision rule
    (precision-at-``k`` ≥ 10 × base rate, pre-reg §6.6).

    Parameters
    ----------
    scan_result
        Full scan output (chunk 3) — every anomaly window the
        ranking was computed over. Must have a ``window_start``
        column. Empty input returns ``0.0``.
    events
        Sequence of :class:`EventWindow`. Empty input returns
        ``0.0``.
    window_seconds
        Anomaly-window duration. Defaults to
        :data:`gcpsig.anomaly.WINDOW_SECONDS`.

    Returns
    -------
    float
        Average per-event overlap probability in ``[0, 1]``.
        ``0.0`` when either input is empty.

    Notes
    -----
    Pure function; inputs are not mutated. The grouping-by-``event_id``
    step ensures multi-interval events are not double-counted.
    """
    if scan_result.empty or len(events) == 0:
        return 0.0
    grouped = _group_event_windows(events)
    n_events = len(grouped)
    n_windows = len(scan_result)
    if n_events == 0:
        return 0.0
    anomaly_starts = scan_result["window_start"]
    anomaly_ends = anomaly_starts + pd.Timedelta(seconds=window_seconds)
    total_distinct_windows = 0
    for intervals in grouped.values():
        # For this event, the set of anomaly windows it overlaps is the
        # union of overlaps across its intervals.
        per_event_mask: npt.NDArray[np.bool_] = np.zeros(n_windows, dtype=bool)
        for iv in intervals:
            per_event_mask |= ((anomaly_starts < iv.end) & (anomaly_ends > iv.start)).to_numpy()
        total_distinct_windows += int(per_event_mask.sum())
    return float(total_distinct_windows / (n_events * n_windows))


def compute_enrichment_observation(
    ranked: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    top_k: int = TOP_K_WINDOWS,
    window_seconds: int = WINDOW_SECONDS,
) -> EnrichmentObservation:
    """Compute the observed enrichment statistic, base rate, and precision.

    Composes :func:`select_top_k`, :func:`count_event_overlaps`, and
    :func:`compute_base_rate` into the structured
    :class:`EnrichmentObservation` that chunk 5b's block bootstrap
    consumes.

    Parameters
    ----------
    ranked
        Chunk-4 ranked DataFrame with columns ``rank``,
        ``window_start``, ``score``.
    events
        Sequence of :class:`EventWindow` from the caller's adapter
        (e.g. a :class:`~gcpsig.acquisition.registry.EventRegistry`
        flattened into one entry per ``(event, window)`` pair).
    top_k
        Number of top-ranked windows to score against. Defaults to
        :data:`TOP_K_WINDOWS`.
    window_seconds
        Anomaly-window duration. Defaults to
        :data:`gcpsig.anomaly.WINDOW_SECONDS`.

    Returns
    -------
    EnrichmentObservation

    Notes
    -----
    Treats the input ``ranked`` frame as **both** the source of the
    top-``k`` slice *and* the "full archive" denominator for the
    base-rate computation. This matches the pre-reg's wording —
    base rate is "events overlapping any 900 s window across the
    full archive" — under the assumption that ``ranked`` is the
    output of :func:`gcpsig.anomaly.run_rank` applied to the
    chunk-3 :attr:`ScanResult.scores`, i.e. every scoring window
    in the date range. If a future supplementary analysis ranks a
    proper subset, the base rate is computed over that subset (the
    statistically right move — comparing apples to apples within
    whatever frame the caller passed).

    The 0/0 case (empty events, or events with no archive
    overlap) returns ``base_rate = 0.0`` and
    ``precision_multiplier = 0.0`` rather than ``NaN``. The
    convention is documented in
    ``docs/phase4_diagnostics.md`` chunk-5a entry — chunk-5b's
    decision rule ``precision_multiplier ≥ 10`` then evaluates as
    ``0 ≥ 10 → False`` (no enrichment), which is the
    methodologically right behaviour for "no events to test".
    """
    if top_k < 0:
        raise ValueError(f"top_k must be non-negative; got {top_k}")
    top_k_slice = select_top_k(ranked, top_k=top_k)
    actual_top_k = len(top_k_slice)

    grouped = _group_event_windows(events)
    n_events_total = len(grouped)

    n_events_overlapping = count_event_overlaps(top_k_slice, events, window_seconds=window_seconds)
    base_rate = compute_base_rate(ranked, events, window_seconds=window_seconds)

    expected_overlap_count = float(n_events_total * actual_top_k * base_rate)
    precision_at_k = float(n_events_overlapping / actual_top_k) if actual_top_k > 0 else 0.0
    precision_multiplier = float(precision_at_k / base_rate) if base_rate > 0.0 else 0.0

    n_inf_in_top_k = int(np.isinf(top_k_slice["score"].to_numpy()).sum()) if actual_top_k > 0 else 0

    return EnrichmentObservation(
        n_events_overlapping=int(n_events_overlapping),
        n_events_total=int(n_events_total),
        top_k=int(actual_top_k),
        base_rate=float(base_rate),
        expected_overlap_count=float(expected_overlap_count),
        precision_at_k=float(precision_at_k),
        precision_multiplier=float(precision_multiplier),
        n_inf_in_top_k=int(n_inf_in_top_k),
    )


def _group_event_windows(events: Sequence[EventWindow]) -> dict[int, list[EventWindow]]:
    """Group ``EventWindow`` entries by ``event_id``, preserving insertion order."""
    grouped: dict[int, list[EventWindow]] = {}
    for ew in events:
        grouped.setdefault(ew.event_id, []).append(ew)
    return grouped


def from_event_registry(
    registry: EventRegistry,
    *,
    include_excluded: bool = False,
) -> list[EventWindow]:
    """Adapter: flatten an :class:`EventRegistry` into ``Sequence[EventWindow]``.

    Default common-case conversion: each non-excluded event contributes
    one :class:`EventWindow` per element of its ``windows`` tuple.
    Multi-window events (e.g. #351 "World Earth Healing Day", eleven
    1-hour windows) expand into multiple entries sharing the same
    ``event_id``; the enrichment functions then group by ``event_id``
    so the union of intervals is treated as the event's effective
    overlap region.

    Parameters
    ----------
    registry
        Source :class:`~gcpsig.acquisition.registry.EventRegistry`.
    include_excluded
        If ``False`` (default), events with ``is_excluded == True``
        are skipped — this matches the pre-reg's §4.2 inclusion
        criteria for the main analysis. If ``True``, every event is
        emitted regardless of inclusion status, which is useful for
        diagnostics / supplementary analyses that want the full set.

    Returns
    -------
    list[EventWindow]
        One entry per ``(event, window)`` pair. Order follows
        ``registry.events`` order, with each event's intervals
        emitted in their source order. The list is the default
        adapter; callers needing different filtering / time-zone
        handling / event-id remapping can write their own and pass
        the result to :func:`compute_enrichment_observation` instead.

    Notes
    -----
    This function exists primarily so the chunk-5a unblinding module
    has a *direct* dependency on
    :mod:`gcpsig.acquisition.registry`, which is what
    ``tests/anomaly/test_blinding_boundary.py::test_enrichment_is_the_only_unblinder``
    detects to enforce the "exactly one importer" invariant from
    chunk 5a forward. Callers who already have an
    ``EventRegistry`` instance get a useful default adapter; callers
    constructing :class:`EventWindow` sequences from other sources
    (e.g. an in-memory test fixture, a Phase 5 supplementary
    analysis) bypass this function entirely. The callable pattern
    is preserved.
    """
    out: list[EventWindow] = []
    for event in registry.events:
        if event.is_excluded and not include_excluded:
            continue
        for start_dt, end_dt in event.windows:
            out.append(
                EventWindow(
                    event_id=event.id,
                    start=pd.Timestamp(start_dt),
                    end=pd.Timestamp(end_dt),
                )
            )
    return out
