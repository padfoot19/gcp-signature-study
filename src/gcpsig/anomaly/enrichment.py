r"""Phase 4 enrichment step: the §6.6 event-aggregated test, and the top-``k`` test it replaced.

**Current state (amendment 2026-09-25, fifth and seventh entries).** §6.6's enrichment test is the
event-aggregated statistic: :func:`build_aggregate_score_field` turns the scan's scores into
de-seasonalised normal scores without reading any event, :func:`aggregate_event_arms` forms the
headline event set and its two sensitivity arms, and :func:`aggregate_enrichment` computes ``T`` and
its exact whole-day-shift p-value. Verified against a brute-force transcription of §6.6
(``tests/anomaly/test_enrichment_aggregate.py``) and, at production scale on the real calendar,
against the construction the synthetic measurements ran (``docs/phase4_diagnostics.md`` 2026-09-25,
second entry). **Not yet wired:** no production caller reaches it.

**The top-``k`` API below implements the test the amendment replaced** — the count of events among
the 500 highest-scoring windows against a block bootstrap, with an event-hit-odds bar, which had no
power at the reported size. It stays until its callers (the §6.8 item 5 control and the lock-in
aggregator) are re-wired, and should not gain new ones. The history that follows is that module's.

Phase 4 enrichment step (chunk 5a): top-``k`` selection, overlap counting, base rate.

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

Block-bootstrap inference, p-value, and the §7.4 Outcome-5 verdict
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
  definition, the decision rule); Appendix A rows "Enrichment top-k"
  (``500``) and "Enrichment event-hit odds ratio" (``10×``, amendment
  2026-09-19 — it was a precision multiplier that could not bind).
- ``docs/phase4_diagnostics.md`` chunk-5a entry; 2026-09-19 (the
  multiplier measured under a random ranking, and the odds ratio).
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd
import yaml
from scipy.special import ndtri

from gcpsig.acquisition.registry import EventRegistry, check_include_status_consistency
from gcpsig.anomaly.rank import run_rank
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict

__all__ = [
    "AGGREGATE_P_THRESHOLD",
    "BLOCK_LENGTH_CAP_SECONDS",
    "BOOTSTRAP_P_THRESHOLD",
    "EVENT_ODDS_RATIO_THRESHOLD",
    "NEW_YEAR_EXCLUSION_DATES",
    "N_BOOTSTRAP_RESAMPLES",
    "PEACE_DAY_EXCLUSION_DATES",
    "SEASONAL_HARMONICS",
    "STRUCTURE_MAX_LAG_DAYS",
    "STRUCTURE_Q_BAND",
    "TOP_K_WINDOWS",
    "TROPICAL_YEAR_DAYS",
    "WINDOWS_PER_DAY",
    "WINDOW_LAG_CORRELATIONS",
    "AggregateEnrichment",
    "AggregateEventArms",
    "AggregateScoreField",
    "CalibrationPendingError",
    "EnrichmentObservation",
    "EnrichmentVerdict",
    "EventWindow",
    "VerdictZone",
    "aggregate_enrichment",
    "aggregate_event_arms",
    "aggregate_span_days",
    "bootstrap_enrichment_null",
    "box_pierce",
    "build_aggregate_score_field",
    "compute_base_rate",
    "compute_enrichment_observation",
    "compute_enrichment_verdict",
    "count_event_overlaps",
    "cross_day_structure",
    "daily_means",
    "event_odds_ratio",
    "from_event_registry",
    "has_scored_event",
    "seasonal_amplitude",
    "select_top_k",
    "write_enrichment_verdict",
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
        full archive: ``n_events × top_k × base_rate`` — the linear
        approximation to the chance hit count, which overstates it once
        events are long enough to be hit more than once. Reported for
        audit; the decision uses the bootstrap's own mean
        (:attr:`EnrichmentVerdict.null_mean_overlap_count`).
    precision_at_k
        ``n_events_overlapping / top_k``. Units: distinct events
        per top-``k`` window. ``0.0`` when ``top_k == 0``. Descriptive:
        not part of the decision rule since amendment 2026-09-19.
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
    overlap) returns ``base_rate = 0.0`` rather than ``NaN``
    (``docs/phase4_diagnostics.md`` chunk-5a entry). The decision's
    effect-size bar no longer reads it: it is the event-hit odds ratio
    computed with the bootstrap in :func:`compute_enrichment_verdict`
    (amendment 2026-09-19).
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

    n_inf_in_top_k = int(np.isinf(top_k_slice["score"].to_numpy()).sum()) if actual_top_k > 0 else 0

    return EnrichmentObservation(
        n_events_overlapping=int(n_events_overlapping),
        n_events_total=int(n_events_total),
        top_k=int(actual_top_k),
        base_rate=float(base_rate),
        expected_overlap_count=float(expected_overlap_count),
        precision_at_k=float(precision_at_k),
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
    include_excluded: bool,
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
        Whether events GCP marked ``No`` enter the contrast. **Required, no
        default — explicit at the call site**, matching
        ``phase4_anomaly_scan``'s ``synthetic_stand_in``.

        *Default removed 2026-09-10.* It was ``False``, so the Phase-4
        contrast silently inherited **GCP's own event curation** — and §4.2
        does not authorise that (the word "Include" occurs in it zero times,
        measured). An unregistered event-set decision on the primary contrast
        is exactly the analytical flexibility this project is defending
        against: post-hoc event curation is one of the four critiques
        ``CLAUDE.md`` names. There is no production caller yet
        (``phase4_anomaly_scan`` takes ``events`` from its caller and only
        mentions this function in prose), so making the choice explicit
        before one exists costs nothing and is the pre-registration
        discipline working rather than being retrofitted.

        **Neither value is the registered answer, because there is no
        registered answer yet.** The fork is written up in
        ``docs/preregistration_design_notes.md`` and registered as
        ``s1-phase4-event-set-curation``. The asymmetry that makes it a real
        question: ``reproduce_stouffer_z`` **must** honour the Include column,
        because §11 asks it to reproduce GCP's *published* Z = 7.31 — that is
        a reproduction, not our analysis. Phase 4's pitch is
        label-independence, and there the same filter is a selection.

        If ``False``, events whose ``include_status`` is
        ``"rejected"`` are skipped. (This read ``is_excluded`` until
        2026-09-09, review finding S3 — the convenience copy rather
        than the field ``EventRecord`` names authoritative.) The
        verdict is derived from **GCP's own
        ``Include`` column**, not from a pre-registered rule: §4.2 does
        not contain the word "Include" (measured), and its fourth bullet
        — "events without a clearly-specified start time, end time, or
        analysis recipe ... are excluded" — is implemented nowhere.
        Honouring GCP's curation column may well be right, but it is an
        unregistered event-set decision on the primary contrast, and
        post-hoc event curation is one of the four critiques ``CLAUDE.md``
        names. Filed as ``s1-unspecified-event-exclusion``.

        *(Attribution corrected 2026-09-09, review finding K3: this read
        "this matches the pre-reg's §4.2 inclusion criteria for the main
        analysis".)* If ``True``, every event is emitted regardless of
        inclusion status, which is the label-independent reading and is
        also what diagnostics / supplementary analyses want.

    Returns
    -------
    list[EventWindow]
        One entry per ``(event, window)`` pair, each converted from the
        registry's **closed** ``[start, end]`` to this module's half-open
        ``[start, end + 1s)`` (review finding S5, 2026-09-09). Order follows
        ``registry.events`` order — which is id-ascending once
        ``apply_window_overrides`` has run, not source order (finding S8) —
        with each event's intervals emitted in the order the record holds. The list is the default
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
    # S3, 2026-09-09: this filtered on `is_excluded`, the convenience copy. `EventRecord`
    # names `include_status` authoritative and `is_excluded` explicitly NOT an invariant of
    # the type — `_event_from_json` reads it straight from the file. Chunk 1's S4 closed the
    # divergence in `validate.py` and did not sweep the other consumer, which is this one:
    # the sole unblinder, feeding the §6.6 enrichment statistic and Outcome 5. Measured on
    # one hand-curated sidecar with two rows, `reproduce_stouffer_z` REFUSED to run while
    # this adapter silently emitted the COMPLEMENT of the intended event set. The guard
    # is now ONE function both consumers call (finding R4), so they cannot drift apart.
    check_include_status_consistency(registry.events)

    out: list[EventWindow] = []
    for event in registry.events:
        if event.include_status == "rejected" and not include_excluded:
            continue
        for start_dt, end_dt in event.windows:
            # S5, 2026-09-09: the registry's window end is INCLUSIVE — `validate.py:747`
            # selects `(ts >= start) & (ts <= end)`, and `registry._check_window_order`
            # argues the point in as many words, allowing `start == end` as a legitimate
            # one-second event. `EventWindow` is half-open. Passing `end` through unchanged
            # dropped every event's final archived second from the overlap region, and a
            # one-second event raised `start must be strictly before end`, killing the
            # adapter for the WHOLE event set rather than that one row.
            #
            # The half-open image of the closed interval `[s, e]` at the archive's
            # one-second resolution is `[s, e + 1s)`.
            out.append(
                EventWindow(
                    event_id=event.id,
                    start=pd.Timestamp(start_dt),
                    end=pd.Timestamp(end_dt) + pd.Timedelta(seconds=1),
                )
            )
    return out


# ---------------------------------------------------------------------------
# Chunk 5b: block-bootstrap inference, decision rule, verdict
# ---------------------------------------------------------------------------


#: Bootstrap resample count locked at pre-reg Appendix A (``B = 10,000``).
N_BOOTSTRAP_RESAMPLES: Final[int] = 10_000

#: P-value threshold for the §6.6 enrichment decision rule.
BOOTSTRAP_P_THRESHOLD: Final[float] = 0.01

#: Effect-size bar of the §6.6 enrichment decision rule (pre-reg Appendix A row "Enrichment
#: event-hit odds ratio", ``10×``): the odds that an event is hit by the top-``k`` must be at
#: least this multiple of the chance odds, chance being the mean hit count under the same block
#: bootstrap the p-value uses (amendment 2026-09-19).
#:
#: It replaced a "precision multiplier" — precision-at-``k`` over the *per-event* base rate —
#: that a random ranking puts at about the number of events (≈ 450 at the production geometry,
#: measured, ``docs/phase4_diagnostics.md`` 2026-09-19), so the bar could never bind.
EVENT_ODDS_RATIO_THRESHOLD: Final[float] = 10.0

#: Block-length seconds at or beyond which the verdict is downgraded to
#: ``descriptive_only`` per pre-reg §10's "Phase 4 block bootstrap fails
#: calibration" contingency. ``23 hours`` leaves one hour of slack below
#: the §9.3 24-hour cap so a calibration that happened to land just under
#: the cap is treated as suspicious rather than as a clean rejection.
BLOCK_LENGTH_CAP_SECONDS: Final[int] = 23 * 3600

#: Block-to-series length ratio above which the moving-block-bootstrap
#: edge effects become methodologically meaningful. Above this ratio a
#: ``UserWarning`` is emitted (not raised — the inference proceeds, but
#: the operator should consider whether the series is too short for
#: reliable bootstrap inference).
_BLOCK_RATIO_WARN_THRESHOLD: Final[float] = 0.10

#: Default config path for the §9.3-calibrated block length. Read when
#: :func:`compute_enrichment_verdict` is called without an explicit
#: ``block_length_seconds`` argument and without an explicit
#: ``config_path`` override. Relative to repository root.
DEFAULT_CONFIG_PATH: Final[Path] = Path("configs/registered.yaml")

#: YAML key path for the block length, nested as
#: ``phase4 -> bootstrap -> block_length_seconds``.
_CONFIG_BLOCK_LENGTH_KEY: Final[tuple[str, ...]] = (
    "phase4",
    "bootstrap",
    "block_length_seconds",
)


#: The five verdict-zone names — see ``docs/phase4_diagnostics.md``
#: chunk-5b entry, "Five-zone verdict taxonomy" paragraph.
#:
#: ``calibration_pending`` never appears as the zone of a returned
#: :class:`EnrichmentVerdict`: that case raises
#: :class:`CalibrationPendingError` before a verdict is built. It is
#: included in the literal for documentation completeness so a future
#: re-routing chunk (e.g. a runner that catches the exception and
#: writes a descriptive verdict instead) has a canonical name to use.
VerdictZone = Literal[
    "enriched",
    "not_enriched_low_p",
    "not_enriched_low_precision",
    "descriptive_only",
    "calibration_pending",
]


class CalibrationPendingError(RuntimeError):
    """Raised when the §9.3 block length is unavailable.

    The caller passed no explicit ``block_length_seconds`` and the
    config file at the expected path either does not exist or does
    not contain the
    ``phase4.bootstrap.block_length_seconds`` key. §9.3 and its runner were
    retired by amendment 2026-09-25 (fifth entry), and this top-``k`` API
    implements the test that amendment replaced: the §6.6 test is
    :func:`aggregate_enrichment`, which needs no block length.
    """


@dataclass(frozen=True)
class EnrichmentVerdict:
    """Phase 4 enrichment verdict — observation + inference + decision.

    Composes the chunk-5a :class:`EnrichmentObservation` with the
    chunk-5b inferential layer: bootstrap p-value, block-length
    provenance, resample count, and the named verdict zone. The
    enclosing :class:`EnrichmentObservation` is exposed verbatim so
    a reviewer can audit numerator and denominator of every reported
    quantity without re-parsing.

    Attributes
    ----------
    observation
        Chunk-5a :class:`EnrichmentObservation`. Verbatim, no
        rewriting.
    p_value
        One-sided bootstrap p-value for the null hypothesis "the
        observed overlap count could arise under the score series'
        autocorrelation structure with random alignment to events".
        Computed with the Phipson & Smyth (2010) ``(1 + #ge) / (B + 1)``
        correction so the minimum achievable value is
        ``1 / (n_bootstrap_resamples + 1)``.
    block_length_seconds
        The §9.3 block length actually applied. Sourced either from
        an explicit argument (tests / supplementary analyses) or from
        the config file (production).
    n_bootstrap_resamples
        Number of moving-block-bootstrap resamples drawn. Defaults
        to :data:`N_BOOTSTRAP_RESAMPLES` (= 10,000) per pre-reg
        Appendix A; smaller values are allowed in tests but recorded
        so the lock-in audit catches non-default production runs.
    null_mean_overlap_count
        Mean of the bootstrap distribution of the event-hit count — the chance count under the
        same null the p-value uses, exact where ``expected_overlap_count`` is a linear
        approximation.
    event_odds_ratio
        :func:`event_odds_ratio` of the observed and chance hit counts: the §6.6 effect-size bar
        is ``≥ EVENT_ODDS_RATIO_THRESHOLD`` (amendment 2026-09-19). ``inf`` when every event is
        hit and chance does not hit them all — written to JSON as ``Infinity``, which Python's
        reader accepts.
    verdict_zone
        One of the four returnable :class:`VerdictZone` values
        (``"calibration_pending"`` never appears here — that case
        raises :class:`CalibrationPendingError` and no verdict is
        built).
    config_echo
        Parameters consumed by the run, recorded verbatim for the
        lock-in audit. Includes ``block_length_seconds``,
        ``top_k``, ``n_bootstrap_resamples``, ``window_seconds``,
        ``stride_seconds``, ``seed``, and ``config_source``
        (``"explicit"``, ``"config_file"``, or ``"default"``).
    """

    observation: EnrichmentObservation
    p_value: float
    block_length_seconds: int
    n_bootstrap_resamples: int
    null_mean_overlap_count: float
    event_odds_ratio: float
    verdict_zone: VerdictZone
    config_echo: dict[str, Any] = field(default_factory=dict)


def bootstrap_enrichment_null(
    scan_result: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    block_length: int,
    top_k: int = TOP_K_WINDOWS,
    window_seconds: int = WINDOW_SECONDS,
    n_resamples: int = N_BOOTSTRAP_RESAMPLES,
    seed: int = RNG_SEED,
) -> npt.NDArray[np.int64]:
    r"""Sample the enrichment null via moving block bootstrap (Künsch 1989).

    The bootstrap holds **event windows fixed** and resamples the
    score series. For each resample:

    1. Pick ``ceil(N / block_length)`` block starts uniformly with
       replacement from ``[0, N − block_length]``.
    2. Concatenate the corresponding length-``block_length`` slices
       of the score series; truncate to exactly ``N``.
    3. Find the indices of the top ``top_k`` resampled scores.
    4. Count distinct events with at least one
       :class:`EventWindow` interval overlapping any of those top-``k``
       window positions.

    The returned array of overlap counts is the empirical null
    distribution against which the chunk-5a observed count is
    compared.

    Parameters
    ----------
    scan_result
        Chunk-3 scan output with columns ``window_start`` and
        ``score``. The window_start column is interpreted in
        time-order (chunk-3 guarantees ascending strict).
    events
        Sequence of :class:`EventWindow`. Events held fixed; only
        the score series moves.
    block_length
        Block length in **window positions** (number of consecutive
        rows in ``scan_result``). Convert from seconds at the call
        site via ``block_length // stride_seconds``. The function
        warns when ``block_length / len(scan_result) >
        _BLOCK_RATIO_WARN_THRESHOLD`` (default 10 %) — bootstrap
        edge effects become meaningful past that ratio.
    top_k
        Number of top-scored windows considered per resample.
        Defaults to :data:`TOP_K_WINDOWS`.
    window_seconds
        Anomaly-window duration; forwarded to the overlap
        computation. Defaults to :data:`WINDOW_SECONDS`.
    n_resamples
        Number of bootstrap resamples. Defaults to
        :data:`N_BOOTSTRAP_RESAMPLES`.
    seed
        Parent seed. Per-resample RNGs are spawned via
        :class:`numpy.random.SeedSequence` so adding more resamples
        does not perturb the seeds of existing ones, matching the
        chunk-3 holdout-draw precedent.

    Returns
    -------
    np.ndarray of int64, shape ``(n_resamples,)``
        Overlap count per resample. Equal to
        ``np.zeros(n_resamples, dtype=int64)`` when ``scan_result``
        is empty or ``events`` contains no distinct event IDs.

    Raises
    ------
    ValueError
        If ``block_length`` is non-positive, exceeds the score series
        length, or if ``n_resamples`` is non-positive.

    Warns
    -----
    UserWarning
        If ``block_length / len(scan_result) > 0.10``. Inference
        proceeds; the operator is advised that the series is short
        relative to the chosen block length.

    Notes
    -----
    Performance: the per-resample inner loop is vectorised
    (``np.repeat`` + ``np.tile`` build the block-index array;
    ``np.argpartition`` finds top-``k`` in ``O(N)``; the overlap
    count is a single ``(n_events, n_windows)`` bool matmul).
    Precomputing the per-event overlap masks once outside the loop
    avoids the dominant cost. On the 6-day synthetic fixture
    (~1700 windows, default ``B = 10,000``) the bootstrap completes
    in ~30-60 seconds; tests use small ``n_resamples`` (200) for
    speed and one end-to-end determinism test verifies a larger ``B``
    runs to completion.
    """
    n_resamples = int(n_resamples)
    if n_resamples <= 0:
        raise ValueError(f"n_resamples must be positive; got {n_resamples}")
    if scan_result.empty:
        return np.zeros(n_resamples, dtype=np.int64)

    n_windows = len(scan_result)
    if block_length <= 0:
        raise ValueError(f"block_length must be positive; got {block_length}")
    if block_length > n_windows:
        raise ValueError(f"block_length={block_length} exceeds series length n_windows={n_windows}")
    if block_length / n_windows > _BLOCK_RATIO_WARN_THRESHOLD:
        warnings.warn(
            f"block_length={block_length} is more than "
            f"{_BLOCK_RATIO_WARN_THRESHOLD:.0%} of series length "
            f"{n_windows}; moving-block-bootstrap edge effects may be "
            "meaningful. Consider whether the series is too short for "
            "reliable inference.",
            UserWarning,
            stacklevel=2,
        )

    scores = scan_result["score"].to_numpy(dtype=np.float64, copy=False)
    window_starts = scan_result["window_start"]
    anomaly_ends = window_starts + pd.Timedelta(seconds=window_seconds)

    grouped = _group_event_windows(events)
    if not grouped:
        return np.zeros(n_resamples, dtype=np.int64)
    n_events = len(grouped)
    event_masks: npt.NDArray[np.bool_] = np.zeros((n_events, n_windows), dtype=bool)
    for i, intervals in enumerate(grouped.values()):
        per_event = np.zeros(n_windows, dtype=bool)
        for iv in intervals:
            per_event |= ((window_starts < iv.end) & (anomaly_ends > iv.start)).to_numpy()
        event_masks[i] = per_event

    n_blocks_needed = -(-n_windows // block_length)  # ceil(n_windows / block_length)
    max_start_inclusive = n_windows - block_length  # block starts in [0, max_start_inclusive]
    within_block = np.arange(block_length, dtype=np.int64)

    seed_seq = np.random.SeedSequence(int(seed))
    child_seeds = seed_seq.spawn(n_resamples)

    actual_top_k = min(top_k, n_windows)
    counts = np.empty(n_resamples, dtype=np.int64)
    for b in range(n_resamples):
        sub_rng = np.random.default_rng(child_seeds[b])
        starts = sub_rng.integers(0, max_start_inclusive + 1, size=n_blocks_needed)
        # Vectorised block-index expansion: each start s contributes
        # the indices [s, s+1, ..., s+L-1]; total length n_blocks * L,
        # truncated to n_windows.
        block_indices = (np.repeat(starts, block_length) + np.tile(within_block, n_blocks_needed))[
            :n_windows
        ]
        resampled = scores[block_indices]
        if actual_top_k >= n_windows:
            top_k_mask = np.ones(n_windows, dtype=bool)
        else:
            # argpartition on -resampled places the indices of the
            # top_k largest values in the first top_k positions
            # (in arbitrary order — fine for mask construction).
            top_k_idx = np.argpartition(-resampled, actual_top_k - 1)[:actual_top_k]
            top_k_mask = np.zeros(n_windows, dtype=bool)
            top_k_mask[top_k_idx] = True
        # Overlap count: how many of the n_events distinct events have
        # any of their archive-overlapping windows landing in this
        # resample's top-k.
        counts[b] = int((event_masks & top_k_mask[np.newaxis, :]).any(axis=1).sum())
    return counts


def _bootstrap_p_value(observed: int, bootstrap_counts: npt.NDArray[np.int64]) -> float:
    """One-sided empirical p-value with the Phipson & Smyth (2010) correction.

    ``(1 + #{count_perm >= observed}) / (len(bootstrap_counts) + 1)``.
    Right-tailed: the alternative is "enrichment" (more overlap than
    null). Minimum achievable value is ``1 / (B + 1)``, exceeded by
    no resample.
    """
    n_ge = int((bootstrap_counts >= observed).sum())
    return float((1 + n_ge) / (bootstrap_counts.size + 1))


def _load_block_length_from_config(config_path: Path) -> int:
    """Read ``phase4.bootstrap.block_length_seconds`` from a YAML config.

    Raises :class:`CalibrationPendingError` if the file is missing or
    the key is absent; the production caller chains this with the
    "no explicit ``block_length_seconds``" branch in
    :func:`compute_enrichment_verdict`.
    """
    if not config_path.is_file():
        raise CalibrationPendingError(
            f"§9.3 block-length calibration is unavailable: config file "
            f"{config_path} does not exist. §9.3 was retired by amendment "
            f"2026-09-25 (fifth entry); this top-k API implements the replaced "
            f"test, and the §6.6 test is aggregate_enrichment."
        )
    try:
        loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:  # pragma: no cover - malformed yaml is operator error
        raise CalibrationPendingError(
            f"§9.3 block-length calibration is unavailable: config file "
            f"{config_path} is not valid YAML ({exc})"
        ) from exc
    if not isinstance(loaded, dict):
        raise CalibrationPendingError(
            f"§9.3 block-length calibration is unavailable: config file "
            f"{config_path} is not a YAML mapping"
        )
    cursor: Any = loaded
    for key in _CONFIG_BLOCK_LENGTH_KEY:
        if not isinstance(cursor, dict) or key not in cursor:
            raise CalibrationPendingError(
                f"§9.3 block-length calibration is unavailable: config key "
                f"{'.'.join(_CONFIG_BLOCK_LENGTH_KEY)} missing from "
                f"{config_path}. §9.3 was retired by amendment 2026-09-25 (fifth "
                f"entry); the §6.6 test is aggregate_enrichment."
            )
        cursor = cursor[key]
    if not isinstance(cursor, int) or isinstance(cursor, bool):
        raise CalibrationPendingError(
            f"config key {'.'.join(_CONFIG_BLOCK_LENGTH_KEY)} in {config_path} "
            f"must be an integer (seconds); got {type(cursor).__name__}"
        )
    if cursor <= 0:
        raise CalibrationPendingError(
            f"config key {'.'.join(_CONFIG_BLOCK_LENGTH_KEY)} in {config_path} "
            f"must be positive; got {cursor}"
        )
    return int(cursor)


def event_odds_ratio(n_hit: int, n_events: int, null_mean: float) -> float:
    r"""Return the odds that an event is hit, relative to the chance odds.

    .. math::

       \mathrm{OR} = \frac{n / (M - n)}{\bar c / (M - \bar c)},

    with ``n`` the events the top-``k`` hits, ``M`` the events, ``c̄`` the chance hit count.

    Why odds (amendment 2026-09-19): §6.6 asks for an effect "an order of magnitude above
    chance". While chance hits few events the odds ratio *is* the ratio ``n / c̄`` to within a
    few events; once events are long enough that chance hits a sizeable share of them, "10×
    chance" in the ratio sense exceeds the number of events and cannot be met, while the odds
    ratio stays attainable. Measured at the production geometry (450 events, top 500): the hits
    needed are 8 / 50 / 223 / 342 for 900-s / 3-h / 24-h / 72-h events, against 7 / 55 / 400 /
    1,082 for the ratio (``docs/phase4_diagnostics.md`` 2026-09-19).

    Conventions: ``0.0`` when there are no events or chance already hits every one (no excess is
    possible); ``inf`` when every event is hit and chance does not hit them all; ``inf`` when
    ``c̄ = 0`` and ``n > 0``, ``0.0`` when both are zero.

    Raises
    ------
    ValueError
        If ``n_hit`` is outside ``[0, n_events]`` or ``null_mean`` is negative.
    """
    if n_events <= 0:
        return 0.0
    if not 0 <= n_hit <= n_events:
        raise ValueError(f"n_hit must lie in [0, {n_events}]; got {n_hit}")
    if null_mean < 0.0:
        raise ValueError(f"null_mean must be non-negative; got {null_mean}")
    if null_mean >= n_events:
        return 0.0
    if n_hit == n_events:
        return float("inf")
    if null_mean == 0.0:
        return float("inf") if n_hit > 0 else 0.0
    return float((n_hit / (n_events - n_hit)) / (null_mean / (n_events - null_mean)))


def _classify_verdict_zone(
    *,
    p_value: float,
    event_odds_ratio: float,
    block_length_seconds: int,
) -> VerdictZone:
    """Map (p, event-hit odds ratio, block_length_seconds) to a verdict zone.

    Precedence:

    1. Block length at or beyond the §9.3 cap → ``descriptive_only``
       regardless of ``p`` or the odds ratio (the inference is
       computed and reported, but the decision rule does not apply
       per pre-reg §10).
    2. ``p < 0.01 AND odds ratio ≥ 10`` → ``enriched``.
    3. ``p < 0.01 AND odds ratio < 10`` → ``not_enriched_low_precision`` — the name kept from
       the retired precision multiplier; the zone is "detected, below the effect-size bar".
    4. Otherwise → ``not_enriched_low_p``.
    """
    if block_length_seconds >= BLOCK_LENGTH_CAP_SECONDS:
        return "descriptive_only"
    if p_value < BOOTSTRAP_P_THRESHOLD:
        if event_odds_ratio >= EVENT_ODDS_RATIO_THRESHOLD:
            return "enriched"
        return "not_enriched_low_precision"
    return "not_enriched_low_p"


def compute_enrichment_verdict(
    scan_result: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    block_length_seconds: int | None = None,
    config_path: Path | str | None = None,
    top_k: int = TOP_K_WINDOWS,
    window_seconds: int = WINDOW_SECONDS,
    stride_seconds: int = STRIDE_SECONDS,
    n_resamples: int = N_BOOTSTRAP_RESAMPLES,
    seed: int = RNG_SEED,
) -> EnrichmentVerdict:
    r"""Compute the chunk-5a observation plus chunk-5b inference and verdict.

    Orchestrates the full Phase 4 analysis pipeline. Flow:

    1. Source ``block_length_seconds`` from the explicit argument, or
       from ``config_path`` / :data:`DEFAULT_CONFIG_PATH` under the
       ``phase4.bootstrap.block_length_seconds`` key. Raises
       :class:`CalibrationPendingError` if unavailable.
    2. Run :func:`gcpsig.anomaly.run_rank` on the scan output and
       :func:`compute_enrichment_observation` on the ranked frame.
    3. Run :func:`bootstrap_enrichment_null` for the empirical null.
    4. Compute the p-value with Phipson & Smyth's ``(1 + #ge) / (B + 1)``
       correction.
    5. Classify the verdict zone via :func:`_classify_verdict_zone`.

    Parameters
    ----------
    scan_result
        Chunk-3 :attr:`gcpsig.anomaly.ScanResult.scores` DataFrame.
    events
        Sequence of :class:`EventWindow`.
    block_length_seconds
        Override for the §9.3 block length (in seconds). ``None``
        triggers the config-file path; production runs pass ``None``
        so the audited config is the single source of truth.
    config_path
        Path to the config file. ``None`` uses
        :data:`DEFAULT_CONFIG_PATH`.
    top_k, window_seconds, stride_seconds, n_resamples, seed
        Production-defaults; do not override in production runs.
        ``config_echo`` records the values consumed.

    Returns
    -------
    EnrichmentVerdict

    Raises
    ------
    CalibrationPendingError
        If ``block_length_seconds`` is ``None`` and the config-file
        path does not yield a valid block length.

    Notes
    -----
    Pure: inputs are not mutated; the verdict carries no
    construction-time timestamp (envelope timestamps are added by
    :func:`write_enrichment_verdict` at write time). Two calls with
    identical inputs return equal :class:`EnrichmentVerdict`
    instances; the same scan_result + events + seed produces a
    byte-identical bootstrap-counts array.
    """
    if block_length_seconds is not None:
        if block_length_seconds <= 0:
            raise ValueError(f"block_length_seconds must be positive; got {block_length_seconds}")
        config_source = "explicit"
        config_file_for_echo: str | None = None
    else:
        resolved_config = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
        block_length_seconds = _load_block_length_from_config(resolved_config)
        config_source = "config_file"
        config_file_for_echo = str(resolved_config)

    block_length_windows = max(1, block_length_seconds // stride_seconds)

    ranked = run_rank(scan_result)
    observation = compute_enrichment_observation(
        ranked, events, top_k=top_k, window_seconds=window_seconds
    )

    bootstrap_counts = bootstrap_enrichment_null(
        scan_result,
        events,
        block_length=block_length_windows,
        top_k=top_k,
        window_seconds=window_seconds,
        n_resamples=n_resamples,
        seed=seed,
    )
    p_value = _bootstrap_p_value(observation.n_events_overlapping, bootstrap_counts)
    null_mean = float(np.mean(bootstrap_counts)) if bootstrap_counts.size else 0.0
    odds_ratio = event_odds_ratio(
        observation.n_events_overlapping, observation.n_events_total, null_mean
    )

    verdict_zone = _classify_verdict_zone(
        p_value=p_value,
        event_odds_ratio=odds_ratio,
        block_length_seconds=block_length_seconds,
    )

    config_echo: dict[str, Any] = {
        "block_length_seconds": int(block_length_seconds),
        "block_length_windows": int(block_length_windows),
        "top_k": int(top_k),
        "window_seconds": int(window_seconds),
        "stride_seconds": int(stride_seconds),
        "n_bootstrap_resamples": int(n_resamples),
        "seed": int(seed),
        "config_source": config_source,
        "config_file": config_file_for_echo,
        "bootstrap_p_threshold": BOOTSTRAP_P_THRESHOLD,
        "event_odds_ratio_threshold": EVENT_ODDS_RATIO_THRESHOLD,
        "block_length_cap_seconds": BLOCK_LENGTH_CAP_SECONDS,
    }

    return EnrichmentVerdict(
        observation=observation,
        p_value=float(p_value),
        block_length_seconds=int(block_length_seconds),
        n_bootstrap_resamples=int(n_resamples),
        null_mean_overlap_count=null_mean,
        event_odds_ratio=odds_ratio,
        verdict_zone=verdict_zone,
        config_echo=config_echo,
    )


def write_enrichment_verdict(
    verdict: EnrichmentVerdict,
    path: Path | str,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: datetime | None = None,
    git_commit: str | None = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    r"""Write an :class:`EnrichmentVerdict` to disk via the Phase 6 verdict envelope.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` with
    ``control_id = "phase4_enrichment"``. The wrapper exists so the
    Phase 6 chunk-6 sibling runner has a one-line call site and so
    the ``control_id`` string is owned by this module rather than
    by every caller.

    Parameters
    ----------
    verdict
        :class:`EnrichmentVerdict` from :func:`compute_enrichment_verdict`.
    path
        Destination file path. The parent directory must exist.
    allow_overwrite
        Forwarded to :func:`write_verdict`. Refuses to overwrite an
        existing verdict file unless ``True``.
    notes
        Free-text human-readable context, recorded verbatim in the
        envelope.
    timestamp, git_commit, repo_root
        Test injection hooks forwarded to :func:`write_verdict`.

    Returns
    -------
    VerdictPayload
        The on-disk envelope (also returned so the caller can
        log it without re-reading).
    """
    return write_verdict(
        verdict,
        Path(path),
        control_id="phase4_enrichment",
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


# =============================================================================================
# The event-aggregated test — §6.6 as amended 2026-09-25 (fifth entry)
# =============================================================================================

_SECONDS_PER_DAY: Final[int] = 86_400
_NS_PER_SECOND: Final[int] = 1_000_000_000


def _lag_correlations(window_seconds: int, stride_seconds: int) -> tuple[float, ...]:
    """Return the correlation of two windows' normal scores at each stride lag that overlaps.

    Two scan windows ``L`` strides apart share ``window_seconds - L * stride_seconds`` seconds, and
    the correlation of their scores under the §6.6 standardisation is that share of the window —
    "the seconds that overlapping windows share". Derived from the scan's own geometry rather than
    retyped, so the standardisation cannot drift from the windows it standardises.
    """
    out: list[float] = []
    lag = 1
    while window_seconds - lag * stride_seconds > 0:
        out.append((window_seconds - lag * stride_seconds) / window_seconds)
        lag += 1
    return tuple(out)


#: Scan windows per UTC day at the locked stride — the unit of a whole-day calendar shift.
WINDOWS_PER_DAY: Final[int] = _SECONDS_PER_DAY // STRIDE_SECONDS

#: Correlations of two windows' normal scores one and two strides apart: (2/3, 1/3) at 900/300 s.
WINDOW_LAG_CORRELATIONS: Final[tuple[float, ...]] = _lag_correlations(
    WINDOW_SECONDS, STRIDE_SECONDS
)

#: Year length, in days, of the label-free harmonic de-seasonalisation (the tropical year).
TROPICAL_YEAR_DAYS: Final[float] = 365.2425

#: Harmonics of the year removed on day means: annual and semiannual.
SEASONAL_HARMONICS: Final[tuple[int, ...]] = (1, 2)

#: The §6.6 decision threshold: p < 0.01, with no effect-size conjunct. Appendix A row
#: "Enrichment p-threshold".
AGGREGATE_P_THRESHOLD: Final[float] = 0.01

#: The headline exclusion: every event whose run touches one of these UTC calendar dates
#: (month, day) — within three days of 1 January. §6.6, Appendix A "Phase-4 headline event
#: exclusion".
NEW_YEAR_EXCLUSION_DATES: Final[tuple[tuple[int, int], ...]] = (
    (12, 29),
    (12, 30),
    (12, 31),
    (1, 1),
    (1, 2),
    (1, 3),
    (1, 4),
)

#: The second sensitivity arm also excludes runs touching these dates: the International Day of
#: Peace, the one other recurring registration that beats chance. §6.6, Appendix A.
PEACE_DAY_EXCLUSION_DATES: Final[tuple[tuple[int, int], ...]] = ((9, 20), (9, 21), (9, 22))

if _SECONDS_PER_DAY % STRIDE_SECONDS:
    raise RuntimeError("the scan stride must divide a day for whole-day calendar shifts")


@dataclass(frozen=True, eq=False)
class AggregateScoreField:
    """The label-free half of the test: every grid window's de-seasonalised normal score.

    Built by :func:`build_aggregate_score_field` from the scan's scores alone, before any event is
    read. The grid is every ``STRIDE_SECONDS`` position from ``start`` for ``n_days`` UTC days; a
    position the scan did not score — a fit-only holdout window, a window with no active egg, or one
    of the last positions whose window would overrun the span — is absent.

    Attributes
    ----------
    start
        UTC midnight at which the grid starts.
    n_days
        Days in the grid; ``n_days - 1`` whole-day shifts form the null.
    normal_scores
        ``Phi^-1((n - r + 1/2) / n)`` for the window of rank ``r`` among the ``n`` scored windows
        (rank 1 most anomalous), ``NaN`` where absent. Before de-seasonalisation.
    values
        The normal scores with their day's fitted harmonic removed, ``0.0`` where absent.
    present
        Whether each grid position was scored.
    n_windows_scored
        ``present.sum()``.
    """

    start: pd.Timestamp
    n_days: int
    normal_scores: npt.NDArray[np.float64]
    values: npt.NDArray[np.float64]
    present: npt.NDArray[np.bool_]
    n_windows_scored: int
    _prefix_values: npt.NDArray[np.float64] = field(repr=False)
    _prefix_present: npt.NDArray[np.int64] = field(repr=False)
    _prefix_pairs: tuple[npt.NDArray[np.int64], ...] = field(repr=False)

    @property
    def n_grid_windows(self) -> int:
        """Return the number of grid positions, scored or not."""
        return self.n_days * WINDOWS_PER_DAY


@dataclass(frozen=True, eq=False)
class AggregateEnrichment:
    """The §6.6 event-aggregated test's result for one event set.

    Attributes
    ----------
    statistic
        ``T = sum_e z_e / sqrt(M)`` at the events' own times.
    p_value
        ``(1 + #{shifts with T >= statistic}) / (1 + #shifts with a statistic)`` — Phipson & Smyth
        over the exact whole-day-shift null.
    significant
        ``p_value < AGGREGATE_P_THRESHOLD`` (strict).
    n_events
        ``M``: events with at least one scored window at their own times.
    n_events_empty
        Events with no scored window at their own times, dropped from ``T``.
    event_ids, event_z, event_sd
        The ``M`` events in ``event_id`` order, their ``z_e``, and the null standard deviation each
        sum was divided by.
    null_statistics
        ``T`` at every shift that left at least one event a scored window, in shift order
        ``1 .. n_days - 1``.
    n_shifts
        ``n_days - 1``.
    n_shifts_without_events
        Shifts at which no event had a scored window; they have no statistic and leave the null.
    n_windows_scored, n_grid_windows
        From the score field.
    """

    statistic: float
    p_value: float
    significant: bool
    n_events: int
    n_events_empty: int
    event_ids: tuple[int, ...]
    event_z: npt.NDArray[np.float64]
    event_sd: npt.NDArray[np.float64]
    null_statistics: npt.NDArray[np.float64]
    n_shifts: int
    n_shifts_without_events: int
    n_windows_scored: int
    n_grid_windows: int


@dataclass(frozen=True)
class AggregateEventArms:
    """The §6.6 event sets: the headline and its two sensitivity arms.

    Attributes
    ----------
    headline
        Every event except those whose run touches 29 December - 4 January.
    all_events
        Every event — a sensitivity arm, deciding nothing.
    headline_minus_peace_day
        The headline set, also excluding runs touching 20-22 September — a sensitivity arm,
        deciding nothing.
    """

    headline: tuple[EventWindow, ...]
    all_events: tuple[EventWindow, ...]
    headline_minus_peace_day: tuple[EventWindow, ...]


def _utc_midnight(value: datetime, name: str) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        raise ValueError(f"{name} must be tz-aware; got naive {ts.isoformat()}")
    ts = ts.tz_convert("UTC")
    if ts != ts.normalize():
        raise ValueError(f"{name} must fall on a UTC midnight; got {ts.isoformat()}")
    return ts


def aggregate_span_days(start_date: datetime, end_date: datetime) -> int:
    """Return the whole UTC days of a span the §6.6 aggregate accepts, refusing any other span.

    The rule :func:`build_aggregate_score_field` applies, factored out so a caller can apply it
    before an expensive scan: the Phase-4 runner refused a bad span only after the fit and the
    scan, about 560 core-hours in at production (review, controls/runners chunk 6, I5).

    Raises
    ------
    ValueError
        If either end is naive, ``start_date`` is not a UTC midnight, or the span is not two or
        more whole days.
    """
    start = _utc_midnight(start_date, "start_date")
    end_ts = pd.Timestamp(end_date)
    if end_ts.tzinfo is None:
        raise ValueError(f"end_date must be tz-aware; got naive {end_ts.isoformat()}")
    span_ns = end_ts.tz_convert("UTC").value - start.value
    day_ns = _SECONDS_PER_DAY * _NS_PER_SECOND
    if span_ns % day_ns or span_ns // day_ns < 2:
        raise ValueError(
            f"the span must be two or more whole days; got {span_ns / day_ns:g} days "
            f"from {start.isoformat()}"
        )
    return int(span_ns // day_ns)


def _harmonic_design(days: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
    phase = (days + 0.5) / TROPICAL_YEAR_DAYS
    cols: list[npt.NDArray[np.float64]] = [np.ones(days.size)]
    for h in SEASONAL_HARMONICS:
        cols += [np.cos(2.0 * np.pi * h * phase), np.sin(2.0 * np.pi * h * phase)]
    return np.column_stack(cols)


def _deseasonalise(
    values: npt.NDArray[np.float64], day: npt.NDArray[np.int64], n_days: int
) -> npt.NDArray[np.float64]:
    """Remove each value's day's fitted annual + semiannual harmonic, fitted on day means.

    Ordinary least squares over the days that have at least one value; days with none do not enter
    the fit. Label-free: it reads the calendar, never the event registry.
    """
    counts = np.bincount(day, minlength=n_days)
    sums = np.bincount(day, weights=values, minlength=n_days)
    days = np.flatnonzero(counts)
    beta, *_ = np.linalg.lstsq(_harmonic_design(days), sums[days] / counts[days], rcond=None)
    fitted = _harmonic_design(np.arange(n_days, dtype=np.int64)) @ beta
    out: npt.NDArray[np.float64] = values - fitted[day]
    return out


def build_aggregate_score_field(
    scores: pd.DataFrame, *, start_date: datetime, end_date: datetime
) -> AggregateScoreField:
    r"""Build the label-free score field the §6.6 aggregate reads.

    Implements the first two steps of §6.6 as amended 2026-09-25 (fifth entry): the scan's scores
    become normal scores from the ranking alone, and each has its day's fitted annual + semiannual
    harmonic removed. No event is read.

    Parameters
    ----------
    scores
        The scan's output, :attr:`gcpsig.anomaly.scan.ScanResult.scores` — columns ``window_start``
        (UTC-aware) and ``score``; a ranked frame from :func:`gcpsig.anomaly.run_rank` also serves.
        Every ``window_start`` must lie on the grid.
    start_date, end_date
        The scan's span: UTC-aware, ``start_date`` a UTC midnight, and at least two whole days.

    Returns
    -------
    AggregateScoreField

    Raises
    ------
    ValueError
        If the span is naive, not on a UTC midnight, not whole days or shorter than two days; if a
        ``window_start`` is off the stride grid, outside the span, or repeated; and — through
        :func:`gcpsig.anomaly.run_rank` — if a column is missing or a score is ``NaN``.

    Notes
    -----
    The ranking is :func:`gcpsig.anomaly.run_rank`'s, so ties — saturated ``+inf`` windows — go to
    the earlier window, which receives the higher normal score. For distinct scores the formula is
    the one the synthetic measurements used (``docs/phase4_diagnostics.md`` 2026-09-20).

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry).
    - ``docs/phase4_diagnostics.md`` 2026-09-19 (second entry: the harmonic de-seasonalisation),
      2026-09-20, 2026-09-23 and 2026-09-25.
    - Hazen, A. (1914). Storage to be provided in impounding reservoirs for municipal water supply.
      *Transactions of the ASCE* 77, 1539–1640 — the plotting position (r − ½)/n behind the normal
      scores Φ⁻¹((n − r + ½)/n); Beasley, T. M., Erickson, S. & Allison, D. B. (2009). Rank-based
      inverse normal transformations are increasingly used, but are they merited? *Behavior
      Genetics* 39, 580–595, for the family (Blom, Tukey, van der Waerden, rankit) it belongs to.
      The de-seasonalisation is ordinary least squares on day means with an annual and a
      semiannual harmonic (``docs/test_provenance_audit.md`` §12.1).
    """
    start = _utc_midnight(start_date, "start_date")
    n_days = aggregate_span_days(start_date, end_date)
    n_grid = n_days * WINDOWS_PER_DAY

    ranked = run_rank(scores)
    if len(ranked) and ranked["window_start"].dt.tz is None:
        raise ValueError("window_start must be tz-aware")
    # asi8 is in the index's own unit, and pandas infers microseconds from datetime objects —
    # the scan's output is datetime64[us, UTC] — so fix nanoseconds before any arithmetic.
    offset = (
        pd.DatetimeIndex(ranked["window_start"])
        .tz_convert(None)
        .as_unit("ns")
        .to_numpy()
        .astype(np.int64)
        - start.value
    )
    stride_ns = STRIDE_SECONDS * _NS_PER_SECOND
    if np.any(offset % stride_ns):
        raise ValueError(f"every window_start must lie on the {STRIDE_SECONDS}-s grid from start")
    idx = offset // stride_ns
    if np.any((idx < 0) | (idx >= n_grid)):
        raise ValueError(f"every window_start must lie within the {n_days}-day span")
    if np.unique(idx).size != idx.size:
        raise ValueError("window_start values must be unique")

    n = idx.size
    rank = ranked["rank"].to_numpy(dtype=np.float64)
    normal = ndtri((n - rank + 0.5) / n) if n else np.empty(0)
    day = idx // WINDOWS_PER_DAY
    deseasonalised = _deseasonalise(normal, day, n_days) if n else np.empty(0)

    normal_grid = np.full(n_grid, np.nan)
    values = np.zeros(n_grid)
    present = np.zeros(n_grid, dtype=bool)
    normal_grid[idx] = normal
    values[idx] = deseasonalised
    present[idx] = True
    pairs = tuple(
        np.concatenate([[0], np.cumsum(present & np.roll(present, -lag), dtype=np.int64)])
        for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
    )
    return AggregateScoreField(
        start=start,
        n_days=int(n_days),
        normal_scores=normal_grid,
        values=values,
        present=present,
        n_windows_scored=int(n),
        _prefix_values=np.concatenate([[0.0], np.cumsum(values)]),
        _prefix_present=np.concatenate([[0], np.cumsum(present, dtype=np.int64)]),
        _prefix_pairs=pairs,
    )


def _runs(indices: npt.NDArray[np.int64]) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Split sorted unique indices into contiguous runs: ``(starts, lengths)``."""
    if indices.size == 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)
    breaks = np.flatnonzero(np.diff(indices) > 1) + 1
    first = np.concatenate([[0], breaks])
    last = np.concatenate([breaks, [indices.size]])
    return indices[first], (last - first).astype(np.int64)


def _circular_run_sums(
    prefix: npt.NDArray[Any],
    starts: npt.NDArray[np.int64],
    lengths: npt.NDArray[np.int64],
    offsets: npt.NDArray[np.int64],
) -> npt.NDArray[np.float64]:
    """Sum a circular grid over every run moved by every offset: shape ``(offsets, runs)``."""
    n = prefix.size - 1
    a = (starts[None, :] + offsets[:, None]) % n
    e = a + lengths[None, :]
    wrap = e > n
    straight = prefix[np.minimum(e, n)] - prefix[a]
    wrapped = prefix[n] - prefix[a] + prefix[np.where(wrap, e - n, 0)]
    out: npt.NDArray[np.float64] = np.where(wrap, wrapped, straight).astype(np.float64)
    return out


def _event_grid_indices(
    windows: list[EventWindow], field: AggregateScoreField
) -> npt.NDArray[np.int64]:
    """Grid positions whose window overlaps any of an event's intervals, clipped to the grid.

    Window ``w`` covers ``[w * stride, w * stride + window)`` from the grid's start and overlaps a
    half-open ``[s, t)`` iff ``w * stride < t`` and ``w * stride + window > s``.
    """
    stride_ns = STRIDE_SECONDS * _NS_PER_SECOND
    window_ns = WINDOW_SECONDS * _NS_PER_SECOND
    parts = []
    for ew in windows:
        s = ew.start.value - field.start.value
        t = ew.end.value - field.start.value
        lo = max(0, (s - window_ns) // stride_ns + 1)
        hi = min(field.n_grid_windows - 1, (t - 1) // stride_ns)
        if lo <= hi:
            parts.append(np.arange(lo, hi + 1, dtype=np.int64))
    if not parts:
        return np.empty(0, dtype=np.int64)
    return np.unique(np.concatenate(parts))


def has_scored_event(field: AggregateScoreField, events: Sequence[EventWindow]) -> bool:
    """Report whether any event has a scored window at its own times.

    Exactly the condition :func:`aggregate_enrichment` needs to define ``T`` at the observed
    position, so a caller can tell an arm it may skip from one it may not without catching the
    aggregate's ``ValueError`` (review, controls/runners chunk 6, I4).
    """
    return any(
        bool(field.present[_event_grid_indices(windows, field)].any())
        for windows in _group_event_windows(events).values()
    )


def _shift_p_value(observed: float, null: npt.NDArray[np.float64]) -> float:
    """Return ``(1 + #{null >= observed}) / (1 + null.size)`` — ties count against the observed.

    References
    ----------
    - Phipson, B. & Smyth, G. K. (2010). Permutation p-values should never be zero. *Statistical
      Applications in Genetics and Molecular Biology* 9(1), Article 39.
    """
    return float((1 + np.count_nonzero(null >= observed)) / (1 + null.size))


def aggregate_enrichment(
    field: AggregateScoreField, events: Sequence[EventWindow]
) -> AggregateEnrichment:
    r"""Run the §6.6 event-aggregated test on one event set.

    Implements §6.6 as amended 2026-09-25 (fifth entry). Each event's de-seasonalised scores are
    summed over every scored window that overlaps its registered windows and divided by that sum's
    null standard deviation, ``sqrt(n + 2 sum_L rho_L p_L)`` for its ``n`` scored windows and ``p_L``
    scored pairs ``L`` strides apart (:data:`WINDOW_LAG_CORRELATIONS`). Across the ``M`` events with
    a scored window, ``T = sum z_e / sqrt(M)``. The null recomputes ``T`` with the event calendar
    shifted rigidly by every whole day across the grid, circularly — all ``n_days - 1`` shifts,
    enumerated exactly — and the decision is ``p < 0.01``.

    An event with no scored window at a given position — at its own times, or where a shift puts
    it — is dropped at that position, and ``M`` counts the rest; a shift that leaves no event a
    scored window has no statistic and leaves the null.

    Parameters
    ----------
    field
        From :func:`build_aggregate_score_field`.
    events
        The event set: one entry per registered window; entries sharing an ``event_id`` form one
        event. Use :func:`aggregate_event_arms` for the headline and its sensitivity arms.

    Returns
    -------
    AggregateEnrichment

    Raises
    ------
    ValueError
        If no event has a scored window at its own times, so ``T`` is undefined.

    Notes
    -----
    The grid is treated as a circle, as the null's shifts are: windows at the two ends of the span
    count as one and two strides apart when a shifted event wraps across them. That touches only
    the shifted statistics of events that wrap, and it is how the synthetic measurements
    standardised them (``docs/phase4_diagnostics.md`` 2026-09-20).

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry), §6.8 item 5, §7.4
      Outcome 13; ``docs/amendments.md`` 2026-09-25 (fifth entry).
    - ``docs/phase4_diagnostics.md`` 2026-09-20 (the route and its power), 2026-09-23 (the
      exclusion), 2026-09-25 (the era calibration).
    - Lemercier, M., et al. (2025), arXiv:2511.08855 — label-free signature scores combined over
      groups of windows; Magnani, E., Sesia, M. & Solari, A. (2023), arXiv:2308.05534 — combining
      per-unit evidence from a label-free score. The route the owner commissioned the search for.
    - Phipson & Smyth (2010), for the p-value (:func:`_shift_p_value`).
    """
    grouped = _group_event_windows(events)
    ids = sorted(grouped)
    run_start, run_len, run_event = [], [], []
    pair_runs: list[tuple[list[npt.NDArray[np.int64]], list[npt.NDArray[np.int64]], list[int]]] = [
        ([], [], []) for _ in WINDOW_LAG_CORRELATIONS
    ]
    for e, eid in enumerate(ids):
        idx = _event_grid_indices(grouped[eid], field)
        s, n = _runs(idx)
        run_start.append(s)
        run_len.append(n)
        run_event += [e] * s.size
        for lag, (ps, pn, pe) in enumerate(pair_runs, start=1):
            a, b = _runs(idx[np.isin(idx + lag, idx)])
            ps.append(a)
            pn.append(b)
            pe += [e] * a.size

    n_ev = len(ids)
    offsets = np.arange(field.n_days, dtype=np.int64) * WINDOWS_PER_DAY

    def per_event(
        prefix: npt.NDArray[Any],
        starts: list[npt.NDArray[np.int64]],
        lengths: list[npt.NDArray[np.int64]],
        owner: list[int],
    ) -> npt.NDArray[np.float64]:
        out = np.zeros((offsets.size, n_ev))
        if owner:
            sums = _circular_run_sums(
                prefix, np.concatenate(starts), np.concatenate(lengths), offsets
            )
            indicator = np.zeros((len(owner), n_ev))
            indicator[np.arange(len(owner)), owner] = 1.0
            out = sums @ indicator
        return out

    total = per_event(field._prefix_values, run_start, run_len, run_event)
    count = per_event(field._prefix_present, run_start, run_len, run_event)
    var = count.copy()
    for rho, prefix, (ps, pn, pe) in zip(
        WINDOW_LAG_CORRELATIONS, field._prefix_pairs, pair_runs, strict=True
    ):
        var += 2.0 * rho * per_event(prefix, ps, pn, pe)
    has = count >= 1
    sd = np.sqrt(np.where(has, var, 1.0))
    z = np.where(has, total / sd, 0.0)
    m = has.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.where(m > 0, z.sum(axis=1) / np.sqrt(m), np.nan)

    if m[0] == 0:
        raise ValueError("no event has a scored window at its own times, so T is undefined")
    null_all = t[1:]
    null = null_all[~np.isnan(null_all)]
    observed = float(t[0])
    p = _shift_p_value(observed, null)
    keep = has[0]
    return AggregateEnrichment(
        statistic=observed,
        p_value=p,
        significant=p < AGGREGATE_P_THRESHOLD,
        n_events=int(m[0]),
        n_events_empty=int(n_ev - m[0]),
        event_ids=tuple(eid for eid, k in zip(ids, keep, strict=True) if k),
        event_z=z[0, keep],
        event_sd=sd[0, keep],
        null_statistics=null,
        n_shifts=int(field.n_days - 1),
        n_shifts_without_events=int(np.isnan(null_all).sum()),
        n_windows_scored=field.n_windows_scored,
        n_grid_windows=field.n_grid_windows,
    )


def _touches(windows: list[EventWindow], dates: frozenset[tuple[int, int]]) -> bool:
    """Whether any interval covers a UTC calendar date in ``dates`` (half-open at its end)."""
    one_ns = pd.Timedelta(1, "ns")
    for ew in windows:
        day = ew.start.tz_convert("UTC").normalize()
        last = (ew.end.tz_convert("UTC") - one_ns).normalize()
        while day <= last:
            if (day.month, day.day) in dates:
                return True
            day += pd.Timedelta(days=1)
    return False


def aggregate_event_arms(events: Sequence[EventWindow]) -> AggregateEventArms:
    """Split an event set into the §6.6 headline set and its two sensitivity arms.

    An event leaves a set whole — every one of its windows — if any of them touches an excluded UTC
    calendar date. The rule reads event dates only, never an outcome.

    Parameters
    ----------
    events
        One entry per registered window, as for :func:`aggregate_enrichment`.

    Returns
    -------
    AggregateEventArms

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry); Appendix A rows
      "Phase-4 headline event exclusion" and "Phase-4 sensitivity arms".
    - ``docs/preregistration_design_notes.md`` 2026-09-21 (why the recurring New-Year registrations
      are excluded) and 2026-09-25 (the date lists).
    """
    grouped = _group_event_windows(events)
    new_year = frozenset(NEW_YEAR_EXCLUSION_DATES)
    peace = frozenset(PEACE_DAY_EXCLUSION_DATES)
    drop_ny = {eid for eid, ws in grouped.items() if _touches(ws, new_year)}
    drop_peace = {eid for eid, ws in grouped.items() if _touches(ws, peace)}
    return AggregateEventArms(
        headline=tuple(e for e in events if e.event_id not in drop_ny),
        all_events=tuple(events),
        headline_minus_peace_day=tuple(e for e in events if e.event_id not in drop_ny | drop_peace),
    )


# ------------------------------------------------------------------ structure across days (Outcome 5)

#: Day lags the cross-day structure statistic reads: one week.
STRUCTURE_MAX_LAG_DAYS: Final[int] = 7

#: The 99th percentile of the single-field statistic on a stationary field with the scan's geometry,
#: measured on the production score path over 2,000 fields (χ²₇'s is 18.48;
#: ``docs/phase4_diagnostics.md`` 2026-09-26). Outcome 5's criterion (§7.4, amendment 2026-09-26,
#: third entry), and the single-replicate band of §6.8.5 (a-iv).
STRUCTURE_Q_BAND: Final[float] = 18.42


def daily_means(field: AggregateScoreField) -> npt.NDArray[np.float64]:
    """Each day's mean de-seasonalised normal score over its scored windows; NaN if it has none."""
    values = np.where(field.present, field.values, 0.0).reshape(field.n_days, WINDOWS_PER_DAY)
    counts = field.present.reshape(field.n_days, WINDOWS_PER_DAY).sum(axis=1)
    out: npt.NDArray[np.float64] = np.full(field.n_days, np.nan)
    has = counts > 0
    out[has] = values[has].sum(axis=1) / counts[has]
    return out


def box_pierce(daily: npt.NDArray[np.float64], max_lag: int = STRUCTURE_MAX_LAG_DAYS) -> float:
    """Box–Pierce Q = D · Σ_{l=1..max_lag} r_l² of a daily series, NaN days left out of each sum.

    ``r_l`` is the lag-l autocorrelation about the series' mean. For independent days each ``r_l``
    is noise of order 1/√D and Q is close to χ² on ``max_lag`` degrees of freedom; days that
    resemble their neighbours — persistent structure — make Q large.

    Raises
    ------
    ValueError
        If fewer than ``max_lag + 2`` days have a value, or they do not vary.

    References
    ----------
    Box, G. E. P. & Pierce, D. A. (1970). Distribution of residual autocorrelations in
    autoregressive-integrated moving average time series models. *JASA* 65, 1509–1526.
    """
    finite = np.isfinite(daily)
    d = int(finite.sum())
    if d < max_lag + 2:
        raise ValueError(f"{d} days with a value cannot carry {max_lag} lags")
    x = np.where(finite, daily - daily[finite].mean(), np.nan)
    denom = float(np.nansum(x * x))
    if denom == 0.0:
        raise ValueError("the daily series does not vary")
    q = 0.0
    for lag in range(1, max_lag + 1):
        q += (float(np.nansum(x[lag:] * x[:-lag])) / denom) ** 2
    return d * q


def cross_day_structure(field: AggregateScoreField) -> float | None:
    """Outcome 5's statistic on a score field: Q over :data:`STRUCTURE_MAX_LAG_DAYS` day lags.

    ``None`` when too few days carry scores to read the lags — a span far shorter than any
    production run.
    """
    try:
        return box_pierce(daily_means(field))
    except ValueError:
        return None


def seasonal_amplitude(field: AggregateScoreField) -> float:
    """Half the range of the fitted annual + semiannual harmonic, in normal-score units.

    The harmonic the de-seasonalisation removed, recovered as each scored day's mean of
    ``normal_scores - values``; reported with Outcome 5, which does not count it.
    """
    fitted = np.where(field.present, field.normal_scores - field.values, 0.0).reshape(
        field.n_days, WINDOWS_PER_DAY
    )
    counts = field.present.reshape(field.n_days, WINDOWS_PER_DAY).sum(axis=1)
    has = counts > 0
    if not has.any():
        return 0.0
    per_day = fitted[has].sum(axis=1) / counts[has]
    return float((per_day.max() - per_day.min()) / 2.0)
