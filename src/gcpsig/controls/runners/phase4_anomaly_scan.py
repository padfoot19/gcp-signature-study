r"""Phase 6 sibling runner for the §6.6 anomaly scan: scan, then the event-aggregated test.

Wires the Phase 4 library into a single end-to-end pipeline producing a verdict file with the
established envelope shape (:mod:`gcpsig.controls.runners._verdict`) and a ``synthetic_stand_in``
flag. The lock-in gate reads the flag the other way round from the §6.8 controls': a §6.8.2 verdict
must be real to lock, while a real Phase-4 verdict is a main-set run, which the Lock-in clause
allows only after lock-in, so the gate refuses one and admits only a declared dry run (amendment
2026-10-02).

Pipeline (executed by :func:`run_phase4_anomaly_scan`)
------------------------------------------------------
1. **Validate the archive path.** ``archive_dir`` must exist.
2. **Fit the holdout scorer** (:func:`gcpsig.anomaly.fit_holdout_scorer`) — the 10% holdout is
   fit-only and never scored.
3. **Run the sliding-window scan** (:func:`gcpsig.anomaly.run_scan`).
4. **Run the §6.6 test** (as amended 2026-09-25, fifth and seventh entries, and 2026-09-26, second
   entry): :func:`~gcpsig.anomaly.enrichment.build_aggregate_score_field` on the scan's scores and
   span, :func:`~gcpsig.anomaly.enrichment.aggregate_event_arms` on the events, and
   :func:`~gcpsig.anomaly.enrichment.aggregate_enrichment` on each arm — the headline set, built
   from the events the registry's Include column does not reject, and its three sensitivity arms:
   all of those events, the headline without Peace Day, and the headline rule with the Include
   column ignored, where a window two events register identically is read once, by the first in
   registry order (§4.2's read-once rule; the owner's decision of 2026-12-09, item 2 (a)), and the
   events read through another are reported (``include_ignored_read_once``). In every arm a scored
   window over §4.2's null-trial bar on its own cells is not read for an event, at its own times
   or at any shift (amendment 2026-12-08, twenty-seventh entry; the owner's decision of 2026-12-09,
   item 6 (a)); the field must carry the scan's reading of it (:func:`require_null_bar`).
5. **Pack the result.** The verdict zone is the headline arm's: ``"enriched"`` when its p is below
   :data:`~gcpsig.anomaly.enrichment.AGGREGATE_P_THRESHOLD`, ``"not_enriched"`` otherwise. The three
   sensitivity arms are reported and decide nothing.

Step 1's input checks are :func:`check_phase4_inputs`, and steps 4 and 5 are
:func:`compose_phase4_anomaly_scan`. The real run does not call this runner: a full-archive scan is
about 560 core-hours, so it fits once and scans in date-range chunks
(:mod:`gcpsig.controls.phase4_run`, ``scripts/study1_phase4_run.py``), and composes its chunks'
field through the same two functions, so its verdict is the one this runner would write (tested on
a small archive; split out 2026-11-28 for ``s1-phase4-run-driver``).

What changed on 2026-09-25
--------------------------
The runner computed the top-``k`` enrichment verdict against a block bootstrap, and required the
§9.3 block-length calibration verdict as a precondition. Both are retired by the fifth entry: the
test is the event-aggregated statistic, and its null — every whole-day calendar shift, enumerated
exactly; every whole-week shift since amendment 2026-10-10 — needs no block length. The zones ``not_enriched_low_precision`` (no effect-size bar
survives) and ``descriptive_only`` (no block length to reach 23 h) no longer exist. A calibration
failure of Phase 4's null is the §6.8 item 5 control's Type-I arm, which the lock-in aggregator
reads directly.

The scan geometry is no longer a runner argument: the aggregate's standardisation is derived from
the locked 900-s window and 300-s stride (:data:`~gcpsig.anomaly.enrichment.WINDOW_LAG_CORRELATIONS`),
so an override would mis-standardise it silently.

Production-defaults discipline (per ``phase6_diagnostics.md`` 2026-05-14)
------------------------------------------------------------------------
Every runner kwarg but the inputs has a pre-reg-locked default. Production calls pass only
``archive_dir``, the date range, ``events``, ``rejected_events``, ``holdout_cache_dir`` and
``synthetic_stand_in``. Any other override
surfaces in ``config_echo``, and the lock-in aggregator refuses it on a dry run's verdict: its
``PREREGISTERED_DEFAULTS`` row holds every audited constant of the echo (added 2026-09-25 — the
docstring said from chunk 6 that the aggregator consumed this table, and it had no row). The real
run's verdict comes after lock-in, and the gate refuses one present at lock-in (amendment
2026-10-02). A real run (``synthetic_stand_in=False``) is refused before the fit unless it reads
Phase 4's registered inputs, the main set and the registered calendar. The post-lock assembly's
audit of a real verdict's echo is :func:`gcpsig.controls.phase4_run.read_phase4_verdict`
(``docs/commitment_registry.yaml``, ``s1-phase4-run-driver``).

References
----------
- ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth and seventh entries, 2026-09-26,
  second entry, and 2026-10-02), §6.8 item 5, Appendix A, the Lock-in clause.
- ``docs/phase4_diagnostics.md`` 2026-09-25 (second entry: the aggregate built and verified). Its
  2026-05-16 entry designed the top-``k`` runner retired that day.
- ``docs/phase6_diagnostics.md`` 2026-05-14 (the ``synthetic_stand_in`` discipline, which Phase 4
  reads inverted since amendment 2026-10-02).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import pandas as pd

# The scan module itself, not its functions: the runner calls ``fit_holdout_scorer`` and
# ``run_scan`` through it, so a test can substitute the scan and run the §6.6 test for real.
from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    NEW_YEAR_EXCLUSION_DATES,
    PEACE_DAY_EXCLUSION_DATES,
    SEASONAL_HARMONICS,
    STRUCTURE_MAX_LAG_DAYS,
    STRUCTURE_Q_BAND,
    TROPICAL_YEAR_DAYS,
    WINDOW_LAG_CORRELATIONS,
    AggregateEnrichment,
    AggregateEventArms,
    AggregateScoreField,
    EventWindow,
    ReadOnceEvent,
    aggregate_enrichment,
    aggregate_event_arms,
    aggregate_span_days,
    build_aggregate_score_field,
    cross_day_structure,
    empty_days,
    has_scored_event,
    read_identical_windows_once,
    seasonal_amplitude,
)
from gcpsig.anomaly.scan import HOLDOUT_FRACTION, NULL_BAR_COLUMN, STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.anomaly.score import K_NEIGHBORS
from gcpsig.anomaly.variance_norm import SUBSPACE_THRESHOLD, SVD_RCOND_FACTOR, ZERO_TOLERANCE
from gcpsig.config import MAIN_SET as MAIN_SET
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_CALENDAR_SHA256 as PHASE4_CALENDAR_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_REJECTED_SHA256 as PHASE4_REJECTED_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import events_digest

# The Phase 4 library is imported at module level. Until 2026-10-02 it was imported inside the
# functions, with five of its constants re-typed here, to break an import cycle through an eagerly
# importing ``controls.runners.__init__``; the package has imported lazily since ``e404ddb``, so the
# cycle did not exist (review, controls/runners chunk 6, C5).

#: Verdict-file control identifier for the Phase 4 anomaly scan.
#:
#: Distinct from the §-prefixed Phase 6 control IDs (``"§6.8.1"``, …): Phase 4 is the §6.6 protocol,
#: not a §6.8 control, and the unique name keeps the audit table unambiguous.
CONTROL_ID: Final[str] = "phase4_anomaly_scan"

#: The event arms, in the order the verdict reports them. The headline decides; the others do not.
ARMS: Final[tuple[str, ...]] = (
    "headline",
    "all_events",
    "headline_minus_peace_day",
    "include_ignored",
)

#: The registered values of the audited constants a Phase-4 verdict's ``config_echo`` carries: the
#: scan's, the §6.6 aggregate's and Outcome 5's, each read from its one owner and written as the echo
#: writes it. One list for the two audits that read it: the lock-in gate's Phase-4 row
#: (``aggregator.PREREGISTERED_DEFAULTS``, on a dry run) and the post-lock reading of the real verdict
#: (:func:`gcpsig.controls.phase4_run.read_phase4_verdict`). It was the aggregator's own row until
#: 2026-11-28, when the post-lock reading needed it from a module that does not reach the calibration
#: anchor (§7.8-D3), as the aggregator does. The values the pre-registration states are pinned apart
#: from this table, in ``TestConfigEchoAuditTable``.
PREREGISTERED_ECHO: Final[dict[str, Any]] = {
    "seed": int(RNG_SEED),
    "zero_tolerance": float(ZERO_TOLERANCE),
    "subspace_threshold": float(SUBSPACE_THRESHOLD),
    "svd_rcond_factor": float(SVD_RCOND_FACTOR),
    "k_neighbors": int(K_NEIGHBORS),
    "window_seconds": int(WINDOW_SECONDS),
    "stride_seconds": int(STRIDE_SECONDS),
    "holdout_fraction": float(HOLDOUT_FRACTION),
    "aggregate_p_threshold": float(AGGREGATE_P_THRESHOLD),
    "seasonal_harmonics": [int(h) for h in SEASONAL_HARMONICS],
    "tropical_year_days": float(TROPICAL_YEAR_DAYS),
    "window_lag_correlations": [float(r) for r in WINDOW_LAG_CORRELATIONS],
    "new_year_exclusion_dates": [list(d) for d in NEW_YEAR_EXCLUSION_DATES],
    "peace_day_exclusion_dates": [list(d) for d in PEACE_DAY_EXCLUSION_DATES],
    # Outcome 5's criterion (§7.4, amendment 2026-09-26, third entry).
    "structure_max_lag_days": int(STRUCTURE_MAX_LAG_DAYS),
    "structure_q_band": float(STRUCTURE_Q_BAND),
}

#: Maps the verdict zone to the lock-in aggregator's severity tier. ``None`` means "clean — emit no
#: finding". Both zones are clean outcomes of a calibrated test: the retired zones that carried a
#: WARNING (``not_enriched_low_precision``, ``descriptive_only``) have no counterpart.
VERDICT_ZONE_SEVERITY: Final[dict[str, str | None]] = {
    "enriched": None,
    "not_enriched": None,
}


@dataclass(frozen=True)
class Phase4AnomalyScanResult:
    """Output of :func:`run_phase4_anomaly_scan`.

    Designed to flow through :func:`dataclasses.asdict` into the verdict envelope's ``result``
    field; the arms' arrays become lists there.

    Attributes
    ----------
    verdict_zone
        ``"enriched"`` if the headline arm's p is below the §6.6 threshold, else
        ``"not_enriched"``.
    aggregate
        :class:`~gcpsig.anomaly.enrichment.AggregateEnrichment` for each of :data:`ARMS`. The
        Peace-Day arm is ``None`` when none of its events has a scored window at its own times —
        every headline event touches 20-22 September, or none of the rest was scored — since an arm
        that decides nothing must not stop the headline's verdict.
    synthetic_stand_in
        ``True`` if the runner consumed a synthetic pseudo-archive; ``False`` for the real GCP
        archive. The real run is the first main-set analysis, which the Lock-in clause allows only
        after lock-in, so the lock-in gate refuses a verdict that is not a declared stand-in and
        audits a stand-in's constants as a dry run of the runner (amendment 2026-10-02).
    config_echo
        The consumed runner arguments, the pipeline's counts, and the audit table of locked
        constants — the scan's and the aggregate's.
    passed
        ``verdict_zone == "enriched"`` — the §6.6 success case.
    severity
        Mapped via :data:`VERDICT_ZONE_SEVERITY`; ``None`` for both zones.
    structure_q
        Outcome 5's statistic: the Box–Pierce Q of the field's de-seasonalised daily means over
        one week of day lags (§7.4, amendment 2026-09-26, third entry). ``None`` when the span is
        too short to read the lags.
    event_independent_anomalies
        Outcome 5's criterion — ``structure_q`` above the band and the headline not enriched — the
        outcome assembly's ``phase4_event_independent_anomalies``. ``False`` whenever the headline is
        enriched; otherwise ``None`` when ``structure_q`` is.
    structure_empty_days
        The days with no scored window, which ``structure_q`` leaves out; reported beside it
        (amendment 2026-10-21, fourth entry).
    seasonal_amplitude
        Half the range of the harmonic the de-seasonalisation removed; reported, and not counted
        by Outcome 5.
    include_ignored_read_once
        The events sensitivity arm (iii) reads once, through an earlier event registering the same
        windows (:func:`~gcpsig.anomaly.enrichment.read_identical_windows_once`; §4.2's read-once
        rule, the owner's decision of 2026-12-09, item 2 (a)). On the registered calendar, #116
        through #115. The other arms read the Include column, which rejects the second of each
        such pair on the pinned registry, and are not reached by the decision.
    """

    verdict_zone: str
    aggregate: dict[str, AggregateEnrichment | None]
    synthetic_stand_in: bool
    config_echo: dict[str, Any] = field(default_factory=dict)
    passed: bool = False
    severity: str | None = None
    structure_q: float | None = None
    event_independent_anomalies: bool | None = None
    seasonal_amplitude: float | None = None
    structure_empty_days: int | None = None
    include_ignored_read_once: tuple[ReadOnceEvent, ...] = ()


def run_phase4_anomaly_scan(
    *,
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    holdout_cache_dir: Path | str,
    synthetic_stand_in: bool,
    holdout_fraction: float = HOLDOUT_FRACTION,
    k_neighbors: int = K_NEIGHBORS,
    seed: int = RNG_SEED,
) -> Phase4AnomalyScanResult:
    r"""Run the Phase 4 scan and the §6.6 event-aggregated test end-to-end.

    See the module docstring for the pipeline. Besides the inputs (the archive, the span, the two event
    lists and the holdout cache), ``synthetic_stand_in`` is the only kwarg without a default: the
    post-lock run passes ``False``; tests and dry runs pass ``True``.

    Parameters
    ----------
    archive_dir
        Directory containing the ``{YYYY}.parquet`` files (real cleaned archive or synthetic
        pseudo-archive).
    start_date, end_date
        The scan's span, half-open. The §6.6 test needs a UTC-midnight start and two or more whole
        days, since its null shifts the calendar by whole weeks around the span padded to whole
        weeks. A real run reads the main set
        (§4.3; amendment 2026-10-02): ``MAIN_SET``'s first day to the day after its last.
    events
        One :class:`EventWindow` per registered window of every main-set event the registry's
        Include column does not reject: Phase 4's registered calendar (amendment 2026-10-02,
        third entry), whose digest is ``PHASE4_CALENDAR_SHA256``. Read it as the ``events`` of
        the main-set calendar file through
        :func:`gcpsig.controls.phase4_control_run.load_main_set_calendar`, which checks the file's
        bytes and this digest. The file is built by ``scripts/study1_phase4_control_sizing.py
        calendar``, which applies the registry's window overrides before
        :func:`gcpsig.anomaly.from_event_registry`; without them event #351, eleven headline
        windows, is a parse error and drops out, and the digest differs (review, chunk 6, round 8,
        L1). The runner forms the headline set and its sensitivity arms itself.
    rejected_events
        The windows of the events the Include column rejects, for sensitivity arm (iii) — the
        headline rule with the Include column ignored (§6.6, amendment 2026-09-26, second entry):
        the same file's ``rejected`` list (:func:`gcpsig.controls.phase4_control_run.load_calendar`),
        whose digest a real run must match (``PHASE4_REJECTED_SHA256``: #66, #81 and #116).
        Required, with no default, so no caller can drop the arm silently; a dry run may pass
        ``()``.
    holdout_cache_dir
        Directory for the holdout cache. Created if absent.
    synthetic_stand_in
        ``True`` for synthetic / dry-run; ``False`` for the real archive. **Required**.
    holdout_fraction, k_neighbors, seed
        Pre-reg defaults; production calls don't override these. Any override surfaces in
        ``config_echo``.

    Returns
    -------
    Phase4AnomalyScanResult

    Raises
    ------
    TypeError
        If ``synthetic_stand_in`` is not a ``bool``: it is the lock-in gate's only evidence that a
        verdict is a dry run, and the string ``"False"`` echoed ``True`` (review, chunk 6, I2).
    FileNotFoundError
        If ``archive_dir`` does not exist.
    ValueError
        If ``events`` and ``rejected_events`` share an event id, if the span is not a UTC-midnight
        start of two or more whole days, if a real run's span is not the main set or its accepted
        or rejected events are not the registered ones (review, chunk 6, round 8, L1 and LB1), or
        if the headline set is
        empty — all before the fit and the scan (review, chunk 6, I5); if the headline has no event
        with a scored window at its own times; or if a kwarg violates the Phase 4 library's
        validation.
    """
    check_phase4_inputs(
        start_date=start_date,
        end_date=end_date,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=synthetic_stand_in,
    )
    archive_path = Path(archive_dir)
    if not archive_path.is_dir():
        raise FileNotFoundError(
            f"archive_dir does not exist: {archive_path}; pass a path to "
            f"a directory containing {{YYYY}}.parquet files"
        )

    fit = scan_module.fit_holdout_scorer(
        archive_path,
        start_date,
        end_date,
        holdout_cache_dir=holdout_cache_dir,
        seed=seed,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
    )
    scan = scan_module.run_scan(
        archive_path,
        start_date,
        end_date,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
    )
    score_field = build_aggregate_score_field(scan.scores, start_date=start_date, end_date=end_date)
    return compose_phase4_anomaly_scan(
        score_field,
        start_date=start_date,
        end_date=end_date,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=synthetic_stand_in,
        archive_dir=str(archive_path),
        holdout_size=len(fit.holdout_window_starts),
        n_skipped=scan.n_skipped_windows,
        n_partial=scan.n_partial_windows,
        n_holdout_skipped=fit.n_holdout_skipped_windows,
        n_holdout_partial=fit.n_holdout_partial_windows,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
        seed=seed,
    )


def require_null_bar(score_field: AggregateScoreField) -> None:
    """Refuse a score field whose scan carried no reading of §4.2's null-trial bar.

    §4.2's bar governs Phases 3-5. In Phase 4 it is read on each scored window a rule sums for an
    event, at the event's own times and at every whole-week shift, on that window's own cells
    (amendment 2026-12-08, twenty-seventh entry, decided by the owner on 2026-12-09, item 6 (a)).
    The scan records it beside each score (:data:`~gcpsig.anomaly.scan.NULL_BAR_COLUMN`); a field
    built from scores without it
    (:attr:`~gcpsig.anomaly.enrichment.AggregateScoreField.over_null_bar` ``None``) would read every
    scored window, so no Phase-4 verdict, dry, clone, real or §8 arm, is composed from one.

    Raises
    ------
    ValueError
        If ``score_field.over_null_bar`` is ``None``.
    """
    if score_field.over_null_bar is None:
        raise ValueError(
            "the score field carries no reading of §4.2's null-trial bar: its scores have no "
            f"{NULL_BAR_COLUMN!r} column, so every scored window would be read for an event"
        )


def check_phase4_inputs(
    *,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    synthetic_stand_in: bool,
) -> AggregateEventArms:
    """Refuse a Phase-4 run's inputs before anything is computed from them; return its event arms.

    The runner's entry checks, applied by :func:`run_phase4_anomaly_scan` before the fit and by
    :func:`compose_phase4_anomaly_scan` before the verdict, so the chunked run
    (:mod:`gcpsig.controls.phase4_run`) applies them at its fit and again at its composition. A real
    run (``synthetic_stand_in=False``) reads Phase 4's registered inputs: the main set (§4.3,
    amendment 2026-10-02), the registered calendar (``PHASE4_CALENDAR_SHA256``) and its three
    Include-rejected events (``PHASE4_REJECTED_SHA256``). A dry run reads any span and calendar.

    Raises
    ------
    TypeError
        If ``synthetic_stand_in`` is not a ``bool``.
    ValueError
        If the two event lists share an event id; the span is not a UTC-midnight start of two or
        more whole days; a real run's span is not the main set, or its accepted or rejected events
        are not the registered ones; or the headline set is empty.
    """
    if type(synthetic_stand_in) is not bool:
        raise TypeError(
            f"synthetic_stand_in must be a bool; got {type(synthetic_stand_in).__name__} "
            f"{synthetic_stand_in!r}"
        )
    shared = {e.event_id for e in events} & {e.event_id for e in rejected_events}
    if shared:
        raise ValueError(
            f"events and rejected_events share event ids {sorted(shared)[:5]}; an event is either "
            "accepted or rejected by the Include column"
        )

    aggregate_span_days(start_date, end_date)
    # A real run reads Phase 4's registered inputs, checked before the ~560-core-hour fit: the
    # documented recipe had read a calendar one event short, and nothing compared it (round 8, L1).
    if not synthetic_stand_in:
        main_start = datetime.combine(MAIN_SET[0], time(), tzinfo=timezone.utc)
        main_end = datetime.combine(MAIN_SET[1] + timedelta(days=1), time(), tzinfo=timezone.utc)
        if (start_date, end_date) != (main_start, main_end):
            raise ValueError(
                f"a real Phase-4 run reads the main set [{main_start}, {main_end}); "
                f"got [{start_date}, {end_date})"
            )
        digest = events_digest(events)
        if digest != PHASE4_CALENDAR_SHA256:
            raise ValueError(
                f"a real Phase-4 run reads the registered calendar {PHASE4_CALENDAR_SHA256}; "
                f"its events are {digest}"
            )
        rejected = events_digest(rejected_events)
        if rejected != PHASE4_REJECTED_SHA256:
            raise ValueError(
                f"a real Phase-4 run reads the registered rejected events "
                f"{PHASE4_REJECTED_SHA256} for arm (iii); they are {rejected}"
            )
    arms = aggregate_event_arms(events)
    if not arms.headline:
        raise ValueError("the headline set is empty: every event touches 29 December - 4 January")
    return arms


def compose_phase4_anomaly_scan(
    score_field: AggregateScoreField,
    *,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    synthetic_stand_in: bool,
    archive_dir: str,
    holdout_size: int,
    n_skipped: int,
    n_partial: int,
    n_holdout_skipped: int,
    n_holdout_partial: int,
    holdout_fraction: float = HOLDOUT_FRACTION,
    k_neighbors: int = K_NEIGHBORS,
    seed: int = RNG_SEED,
    pseudorandom_clone: bool = False,
) -> Phase4AnomalyScanResult:
    r"""Run the §6.6 test on a scan's score field and pack the Phase-4 result.

    Steps 4 and 5 of :func:`run_phase4_anomaly_scan`, which calls this on its one-process scan; the
    chunked run (:func:`gcpsig.controls.phase4_run.compose_run`) calls it on the field it forms from
    its chunks, so the two paths share every step after the field. The inputs are checked again
    (:func:`check_phase4_inputs`), so no path composes a real verdict off the main set or on another
    calendar, and the field must be the span's.

    ``pseudorandom_clone`` marks the scan of the main set's pseudorandom clone, which §6.8 item 5
    (a-iv) pushes through the real scan after K and before the real scan's result is read
    (:func:`gcpsig.controls.phase4_run.compose_clone_run`). Such a run reads the main set and the
    registered calendar, so it is checked as a real run (``synthetic_stand_in=False``), and the
    echo's ``pseudorandom_clone`` is then what tells the two apart: the real run's reading refuses
    an echo that does not say ``False``.

    Parameters
    ----------
    score_field
        :func:`~gcpsig.anomaly.enrichment.build_aggregate_score_field` of the scan's scores over
        ``[start_date, end_date)``.
    start_date, end_date, events, rejected_events, synthetic_stand_in
        As for :func:`run_phase4_anomaly_scan`.
    archive_dir
        The archive the scan read, as echoed.
    holdout_size
        Windows the variance-norm holdout drew (fit-only, never scored).
    n_skipped, n_partial
        The scan's two unscored counts: windows with no feature, and windows with some complete
        sub-paths but not all (amendment 2026-11-27, second entry). The scan never reads a holdout
        window, so these are the windows outside the holdout.
    n_holdout_skipped, n_holdout_partial
        The holdout's two, counted where the fit reads each holdout window's feature
        (:attr:`~gcpsig.anomaly.scan.HoldoutFit.n_holdout_skipped_windows` and
        ``n_holdout_partial_windows``). §6.6 reports the counts over the whole grid, so the echo's
        ``n_skipped`` and ``n_partial`` are the sums, and its ``n_holdout_skipped`` and
        ``n_holdout_partial`` the holdout's share (:func:`unscored_counts`; review round 13, K2:
        the holdout's share was reported nowhere).
    holdout_fraction, k_neighbors, seed
        The values the fit used, echoed.
    pseudorandom_clone
        Whether the scan read the main set's pseudorandom clone; echoed.

    Returns
    -------
    Phase4AnomalyScanResult

    Raises
    ------
    TypeError
        As :func:`check_phase4_inputs`, or if ``pseudorandom_clone`` is not a ``bool``.
    ValueError
        As :func:`check_phase4_inputs`; if ``pseudorandom_clone`` and ``synthetic_stand_in`` are
        both set (a clone run reads the main set and the registered calendar, a dry run neither);
        or if the field is not the span's, carries no reading of §4.2's null-trial bar
        (:func:`require_null_bar`), or the headline has no event with a scored window at its own
        times that is not over the bar.
    """
    if type(pseudorandom_clone) is not bool:
        raise TypeError(
            f"pseudorandom_clone must be a bool; got {type(pseudorandom_clone).__name__} "
            f"{pseudorandom_clone!r}"
        )
    if pseudorandom_clone and synthetic_stand_in is True:
        raise ValueError(
            "a pseudorandom-clone run reads the main set and the registered calendar, as a real run "
            "does; it is not a dry run"
        )
    arms = check_phase4_inputs(
        start_date=start_date,
        end_date=end_date,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=synthetic_stand_in,
    )
    days = aggregate_span_days(start_date, end_date)
    if score_field.start != pd.Timestamp(start_date).tz_convert("UTC") or (
        score_field.n_days != days
    ):
        raise ValueError(
            f"the score field covers {score_field.n_days} days from {score_field.start}, not the "
            f"span's {days} from {start_date.isoformat()}"
        )
    require_null_bar(score_field)
    # The headline is computed first, so a headline with no scored event raises before anything
    # else. The all-events arm contains it, so only the Peace-Day arm can lack a scored event while
    # the headline has one; an arm that decides nothing must not be able to block the verdict, so it
    # is reported absent. It raised when its events existed but none was scored (review, chunk 6, I4).
    headline = aggregate_enrichment(score_field, arms.headline)
    include_ignored, read_once = read_identical_windows_once([*events, *rejected_events])
    aggregate: dict[str, AggregateEnrichment | None] = {
        "headline": headline,
        "all_events": aggregate_enrichment(score_field, arms.all_events),
        "headline_minus_peace_day": (
            aggregate_enrichment(score_field, arms.headline_minus_peace_day)
            if has_scored_event(score_field, arms.headline_minus_peace_day)
            else None
        ),
        # (iii): the headline rule on the unfiltered registry, a window two events register
        # identically read once, by the first in registry order (item 2 (a)). It contains the
        # headline, so it is never empty when the headline is not.
        "include_ignored": aggregate_enrichment(
            score_field, aggregate_event_arms(include_ignored).headline
        ),
    }
    zone = "enriched" if headline.significant else "not_enriched"
    structure_q = cross_day_structure(score_field)
    # Outcome 5 is "Q above the band and the headline not enriched": an enriched headline decides
    # it False whatever Q is, so it reads "unread" only when it is not decided (review, chunk 6, I8).
    event_independent = (
        False
        if zone == "enriched"
        else (None if structure_q is None else structure_q > STRUCTURE_Q_BAND)
    )

    config_echo = _build_config_echo(
        archive_dir=archive_dir,
        start_date=start_date,
        end_date=end_date,
        synthetic_stand_in=synthetic_stand_in,
        pseudorandom_clone=pseudorandom_clone,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
        seed=seed,
        holdout_size=holdout_size,
        n_scored=score_field.n_windows_scored,
        counts=unscored_counts(
            n_skipped=n_skipped,
            n_partial=n_partial,
            n_holdout_skipped=n_holdout_skipped,
            n_holdout_partial=n_holdout_partial,
        ),
        calendar_sha256=events_digest(events),
        rejected_sha256=events_digest(rejected_events),
    )
    return Phase4AnomalyScanResult(
        verdict_zone=zone,
        aggregate=aggregate,
        synthetic_stand_in=synthetic_stand_in,
        config_echo=config_echo,
        passed=zone == "enriched",
        severity=VERDICT_ZONE_SEVERITY[zone],
        structure_q=structure_q,
        event_independent_anomalies=event_independent,
        seasonal_amplitude=seasonal_amplitude(score_field),
        structure_empty_days=empty_days(score_field),
        include_ignored_read_once=read_once,
    )


def write_phase4_anomaly_scan_verdict(
    result: Phase4AnomalyScanResult,
    path: Path | str,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: datetime | None = None,
    git_commit: str | None = None,
    repo_root: Path | None = None,
    extra: Mapping[str, Any] | None = None,
) -> VerdictPayload:
    r"""Write a :class:`Phase4AnomalyScanResult` to disk via the Phase 6 envelope.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` with
    ``control_id = :data:`CONTROL_ID`` (= ``"phase4_anomaly_scan"``).
    Mirrors the §6.8 verdict writers. (It also mirrored
    ``gcpsig.anomaly.write_enrichment_verdict``, the replaced top-``k``
    test's writer, until that was removed, amendment 2026-10-08, fifth
    entry.)

    Parameters
    ----------
    result
        :class:`Phase4AnomalyScanResult` from
        :func:`run_phase4_anomaly_scan`.
    path
        Destination file path; parent directory must exist.
    allow_overwrite
        Forwarded to :func:`write_verdict`. Refuses to overwrite
        unless ``True``. Production runs against the real archive
        should leave this at ``False`` so the verdict file's git
        diff is a deliberate operator action.
    notes
        Free-text human-readable context recorded verbatim in the
        envelope.
    timestamp, git_commit, repo_root
        Test injection hooks forwarded to :func:`write_verdict`.
    extra
        Forwarded to :func:`write_verdict`: fields beside the envelope's. Only the real chunked
        run's writer passes one, the Phase-1 verdict it was released on
        (:func:`gcpsig.controls.phase4_run.write_run_verdict`); the result is the same either way.

    Returns
    -------
    VerdictPayload
        The on-disk envelope (also returned so the caller can log
        it without re-reading).
    """
    return write_verdict(
        result,
        Path(path),
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
        extra=extra,
    )


def unscored_counts(
    *, n_skipped: int, n_partial: int, n_holdout_skipped: int, n_holdout_partial: int
) -> dict[str, int]:
    """Return §6.6's two unscored counts over the whole grid, and the holdout's share of each.

    §6.6 item 1: a window with no complete sub-path "is not scored, it does not enter the holdout
    corpus, and the count of such windows is reported"; one with an incomplete sub-path "is treated
    the same way", and §6.6 "reports the two counts apart". The count is the grid's: the holdout's
    windows are drawn from it and left out of the corpus by the same rule. ``n_skipped`` and
    ``n_partial`` are the scan's, outside the holdout; ``n_holdout_skipped`` and
    ``n_holdout_partial`` the fit's, inside it. Each composer's echo takes its counts from here, so
    the sum is made once (review round 13, K2: the echo reported the scan's alone, about 10% short).
    """
    return {
        "n_skipped": int(n_skipped) + int(n_holdout_skipped),
        "n_partial": int(n_partial) + int(n_holdout_partial),
        "n_holdout_skipped": int(n_holdout_skipped),
        "n_holdout_partial": int(n_holdout_partial),
    }


def _build_config_echo(
    *,
    archive_dir: str,
    start_date: datetime,
    end_date: datetime,
    synthetic_stand_in: bool,
    pseudorandom_clone: bool,
    holdout_fraction: float,
    k_neighbors: int,
    seed: int,
    holdout_size: int,
    n_scored: int,
    counts: Mapping[str, int],
    calendar_sha256: str,
    rejected_sha256: str,
) -> dict[str, Any]:
    """Assemble the runner's ``config_echo`` dict.

    ``calendar_sha256`` and ``rejected_sha256`` are ``events_digest`` of the accepted and the
    Include-rejected events the run read. The run reads the registered calendar (amendment
    2026-10-02, third entry), and the split decides the headline: every event passed as accepted
    gave a byte-identical echo and a different zone (review, chunk 6, S1). The post-lock assembly
    checks the first against the register; the dry-run audit cannot, since a dry run reads
    synthetic events.

    The consumed runner arguments, the pipeline's counts (holdout size, scored windows, and the two
    unscored counts over the whole grid with the holdout's share of each, ``counts``, from
    :func:`unscored_counts`), and the audit table of locked constants: the scan's (zero tolerance, subspace threshold, SVD
    rcond, kNN count, window, stride, holdout fraction) and the §6.6 aggregate's (p-threshold,
    harmonics, year length, lag correlations, both exclusion date lists), and Outcome 5's lags and
    band, each read from its one source.
    """
    return {
        # Inputs and execution metadata.
        "archive_dir": archive_dir,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "synthetic_stand_in": bool(synthetic_stand_in),
        # The main set's pseudorandom clone through the scan (§6.8 item 5 (a-iv)), or not.
        "pseudorandom_clone": bool(pseudorandom_clone),
        "seed": int(seed),
        # Pipeline summary counts.
        "holdout_size": int(holdout_size),
        "n_scored": int(n_scored),
        # §6.6's two unscored counts, the whole grid's, and the holdout's share of each (K2).
        "n_skipped": int(counts["n_skipped"]),
        "n_partial": int(counts["n_partial"]),
        "n_holdout_skipped": int(counts["n_holdout_skipped"]),
        "n_holdout_partial": int(counts["n_holdout_partial"]),
        # The calendar the run read (S1).
        "calendar_sha256": calendar_sha256,
        "rejected_sha256": rejected_sha256,
        # The scan's locked constants.
        "zero_tolerance": float(ZERO_TOLERANCE),
        "subspace_threshold": float(SUBSPACE_THRESHOLD),
        "svd_rcond_factor": float(SVD_RCOND_FACTOR),
        "k_neighbors": int(k_neighbors),
        "window_seconds": int(WINDOW_SECONDS),
        "stride_seconds": int(STRIDE_SECONDS),
        "holdout_fraction": float(holdout_fraction),
        # The §6.6 aggregate's locked constants.
        "aggregate_p_threshold": float(AGGREGATE_P_THRESHOLD),
        "seasonal_harmonics": [int(h) for h in SEASONAL_HARMONICS],
        "tropical_year_days": float(TROPICAL_YEAR_DAYS),
        "window_lag_correlations": [float(r) for r in WINDOW_LAG_CORRELATIONS],
        "new_year_exclusion_dates": [list(d) for d in NEW_YEAR_EXCLUSION_DATES],
        "peace_day_exclusion_dates": [list(d) for d in PEACE_DAY_EXCLUSION_DATES],
        # Outcome 5's criterion (§7.4, amendment 2026-09-26, third entry).
        "structure_max_lag_days": int(STRUCTURE_MAX_LAG_DAYS),
        "structure_q_band": float(STRUCTURE_Q_BAND),
    }
