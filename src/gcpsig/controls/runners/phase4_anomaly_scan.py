r"""Phase 6 sibling runner for the §6.6 anomaly scan: scan, then the event-aggregated test.

Wires the Phase 4 library into a single end-to-end pipeline producing a verdict file with the
established envelope shape (:mod:`gcpsig.controls.runners._verdict`) and the
``synthetic_stand_in`` discipline established by
:func:`gcpsig.controls.runners.run_shuffled_event_control`.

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
   column ignored.
5. **Pack the result.** The verdict zone is the headline arm's: ``"enriched"`` when its p is below
   :data:`~gcpsig.anomaly.enrichment.AGGREGATE_P_THRESHOLD`, ``"not_enriched"`` otherwise. The three
   sensitivity arms are reported and decide nothing.

What changed on 2026-09-25
--------------------------
The runner computed the top-``k`` enrichment verdict against a block bootstrap, and required the
§9.3 block-length calibration verdict as a precondition. Both are retired by the fifth entry: the
test is the event-aggregated statistic, and its null — every whole-day calendar shift, enumerated
exactly — needs no block length. The zones ``not_enriched_low_precision`` (no effect-size bar
survives) and ``descriptive_only`` (no block length to reach 23 h) no longer exist. A calibration
failure of Phase 4's null is the §6.8 item 5 control's Type-I arm, which the lock-in aggregator
reads directly.

The scan geometry is no longer a runner argument: the aggregate's standardisation is derived from
the locked 900-s window and 300-s stride (:data:`~gcpsig.anomaly.enrichment.WINDOW_LAG_CORRELATIONS`),
so an override would mis-standardise it silently.

Production-defaults discipline (per ``phase6_diagnostics.md`` 2026-05-14)
------------------------------------------------------------------------
Every runner kwarg has a pre-reg-locked default. Production calls pass only ``archive_dir``, the
date range, ``events``, ``holdout_cache_dir`` and ``synthetic_stand_in``. Any other override
surfaces in ``config_echo``, and the lock-in aggregator refuses it on a dry run's verdict: its
``PREREGISTERED_DEFAULTS`` row holds every audited constant of the echo (added 2026-09-25 — the
docstring said from chunk 6 that the aggregator consumed this table, and it had no row). The real
run's verdict comes after lock-in, and the gate refuses one present at lock-in (amendment
2026-10-02); auditing it, its span included, is owed by the post-lock outcome assembly
(``docs/commitment_registry.yaml``, ``s1-phase4-run-driver`` and ``s1-phase4-run-span``).

References
----------
- ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth and seventh entries), §6.8 item 5,
  Appendix A.
- ``docs/phase4_diagnostics.md`` chunk-6 entry (the runner's design), 2026-09-25 (second entry: the
  aggregate built and verified).
- ``docs/phase6_diagnostics.md`` 2026-05-14 (``synthetic_stand_in`` discipline and lock-in audit).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict

if TYPE_CHECKING:
    # Type-checking-only imports of the Phase 4 library. These would form a circular import at
    # runtime because ``gcpsig.anomaly.enrichment`` imports
    # :func:`gcpsig.controls.runners._verdict.write_verdict`, which triggers
    # ``gcpsig.controls.runners.__init__`` to run, which eagerly imports this runner — and at that
    # point ``enrichment`` is still mid-load. Runtime imports are deferred to the function bodies
    # below; see the chunk-6 diagnostics' "Circular-import resolution" paragraph.
    from collections.abc import Sequence
    from datetime import datetime

    from gcpsig.anomaly.enrichment import AggregateEnrichment, EventWindow


# Pre-reg-locked kwarg defaults, hardcoded here to break the circular import described above. Each
# value's canonical source is named in the comment; ``TestPreregConstantsInSync`` pins each
# redeclaration against its source so drift surfaces as a test failure.
_DEFAULT_HOLDOUT_FRACTION: Final[float] = 0.10  # gcpsig.anomaly.HOLDOUT_FRACTION
_DEFAULT_K_NEIGHBORS: Final[int] = 50  # gcpsig.anomaly.K_NEIGHBORS

# Audit-table constants that are not runner kwargs, hardcoded for the same reason. The ``np.finfo``
# call avoids hardcoding a literal for the float64 machine epsilon.
_ZERO_TOLERANCE: Final[float] = 1e-15  # gcpsig.anomaly.ZERO_TOLERANCE
_SUBSPACE_THRESHOLD: Final[float] = 1e-3  # gcpsig.anomaly.SUBSPACE_THRESHOLD
_SVD_RCOND_FACTOR: Final[float] = float(np.finfo(np.float64).eps)  # SVD_RCOND_FACTOR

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
        Peace-Day arm is ``None`` when it holds no event — every headline event touches
        20-22 September — since an arm that decides nothing must not stop the headline's verdict.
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
        outcome assembly's ``phase4_event_independent_anomalies``. ``None`` when ``structure_q`` is.
    seasonal_amplitude
        Half the range of the harmonic the de-seasonalisation removed; reported, and not counted
        by Outcome 5.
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


def run_phase4_anomaly_scan(
    *,
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    holdout_cache_dir: Path | str,
    synthetic_stand_in: bool,
    holdout_fraction: float = _DEFAULT_HOLDOUT_FRACTION,
    k_neighbors: int = _DEFAULT_K_NEIGHBORS,
    seed: int = RNG_SEED,
) -> Phase4AnomalyScanResult:
    r"""Run the Phase 4 scan and the §6.6 event-aggregated test end-to-end.

    See the module docstring for the pipeline. ``synthetic_stand_in`` is the only kwarg without a
    default: production calls pass ``False``; tests and dry runs pass ``True``.

    Parameters
    ----------
    archive_dir
        Directory containing the ``{YYYY}.parquet`` files (real cleaned archive or synthetic
        pseudo-archive).
    start_date, end_date
        The scan's span, half-open. The §6.6 test needs a UTC-midnight start and two or more whole
        days, since its null shifts the calendar by whole days.
    events
        One :class:`EventWindow` per registered window of every event the registry's Include column
        does not reject — :func:`gcpsig.anomaly.from_event_registry` with
        ``include_excluded=False``. The runner forms the headline set and its sensitivity arms
        itself.
    rejected_events
        The windows of the events the Include column rejects, for sensitivity arm (iii) — the
        headline rule with the Include column ignored (§6.6, amendment 2026-09-26, second entry).
        Required, with no default, so no caller can drop the arm silently; pass ``()`` only when
        the registry rejects none.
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
    FileNotFoundError
        If ``archive_dir`` does not exist.
    ValueError
        If ``events`` and ``rejected_events`` share an event id, if the span is not a UTC-midnight
        start of two or more whole days, if the headline set — or
        a sensitivity arm that holds events — has no event with a scored window at its own times,
        or if a kwarg violates the Phase 4 library's validation.
    """
    # Runtime imports of the Phase 4 library. See the TYPE_CHECKING block for the rationale.
    from gcpsig.anomaly.enrichment import (
        STRUCTURE_Q_BAND,
        aggregate_enrichment,
        aggregate_event_arms,
        build_aggregate_score_field,
        cross_day_structure,
        seasonal_amplitude,
    )
    from gcpsig.anomaly.scan import (
        STRIDE_SECONDS,
        WINDOW_SECONDS,
        fit_holdout_scorer,
        run_scan,
    )

    shared = {e.event_id for e in events} & {e.event_id for e in rejected_events}
    if shared:
        raise ValueError(
            f"events and rejected_events share event ids {sorted(shared)[:5]}; an event is either "
            "accepted or rejected by the Include column"
        )

    archive_path = Path(archive_dir)
    if not archive_path.is_dir():
        raise FileNotFoundError(
            f"archive_dir does not exist: {archive_path}; pass a path to "
            f"a directory containing {{YYYY}}.parquet files"
        )

    fit = fit_holdout_scorer(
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
    scan = run_scan(
        archive_path,
        start_date,
        end_date,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
    )
    score_field = build_aggregate_score_field(scan.scores, start_date=start_date, end_date=end_date)
    arms = aggregate_event_arms(events)
    # The headline is computed first, so a headline with no event raises before anything else. The
    # all-events arm contains it, so only the Peace-Day arm can be empty while the headline is not;
    # an arm that decides nothing must not be able to block the verdict, so it is reported absent.
    headline = aggregate_enrichment(score_field, arms.headline)
    aggregate: dict[str, AggregateEnrichment | None] = {
        "headline": headline,
        "all_events": aggregate_enrichment(score_field, arms.all_events),
        "headline_minus_peace_day": (
            aggregate_enrichment(score_field, arms.headline_minus_peace_day)
            if arms.headline_minus_peace_day
            else None
        ),
        # (iii): the headline rule on the unfiltered registry. It contains the headline, so it is
        # never empty when the headline is not.
        "include_ignored": aggregate_enrichment(
            score_field, aggregate_event_arms([*events, *rejected_events]).headline
        ),
    }
    zone = "enriched" if headline.significant else "not_enriched"
    structure_q = cross_day_structure(score_field)
    event_independent = (
        None if structure_q is None else structure_q > STRUCTURE_Q_BAND and zone == "not_enriched"
    )

    config_echo = _build_config_echo(
        archive_dir=str(archive_path),
        start_date=start_date,
        end_date=end_date,
        synthetic_stand_in=synthetic_stand_in,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
        seed=seed,
        holdout_size=len(fit.holdout_window_starts),
        n_scored=len(scan.scores),
        n_skipped=scan.n_skipped_windows,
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
) -> VerdictPayload:
    r"""Write a :class:`Phase4AnomalyScanResult` to disk via the Phase 6 envelope.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` with
    ``control_id = :data:`CONTROL_ID`` (= ``"phase4_anomaly_scan"``).
    Mirrors :func:`gcpsig.anomaly.write_enrichment_verdict` and the
    §6.8 / §9.3 verdict writers.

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
    )


def _build_config_echo(
    *,
    archive_dir: str,
    start_date: datetime,
    end_date: datetime,
    synthetic_stand_in: bool,
    holdout_fraction: float,
    k_neighbors: int,
    seed: int,
    holdout_size: int,
    n_scored: int,
    n_skipped: int,
) -> dict[str, Any]:
    """Assemble the runner's ``config_echo`` dict.

    The consumed runner arguments, the pipeline's counts (holdout size, scored and skipped windows),
    and the audit table of locked constants: the scan's (zero tolerance, subspace threshold, SVD
    rcond, kNN count, window, stride, holdout fraction) and the §6.6 aggregate's (p-threshold,
    harmonics, year length, lag correlations, both exclusion date lists), and Outcome 5's lags and
    band. The aggregate's constants
    are read from their one source at runtime rather than retyped.
    """
    from gcpsig.anomaly.enrichment import (
        AGGREGATE_P_THRESHOLD,
        NEW_YEAR_EXCLUSION_DATES,
        PEACE_DAY_EXCLUSION_DATES,
        SEASONAL_HARMONICS,
        STRUCTURE_MAX_LAG_DAYS,
        STRUCTURE_Q_BAND,
        TROPICAL_YEAR_DAYS,
        WINDOW_LAG_CORRELATIONS,
    )
    from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS

    return {
        # Inputs and execution metadata.
        "archive_dir": archive_dir,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "synthetic_stand_in": bool(synthetic_stand_in),
        "seed": int(seed),
        # Pipeline summary counts.
        "holdout_size": int(holdout_size),
        "n_scored": int(n_scored),
        "n_skipped": int(n_skipped),
        # The scan's locked constants.
        "zero_tolerance": float(_ZERO_TOLERANCE),
        "subspace_threshold": float(_SUBSPACE_THRESHOLD),
        "svd_rcond_factor": float(_SVD_RCOND_FACTOR),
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
