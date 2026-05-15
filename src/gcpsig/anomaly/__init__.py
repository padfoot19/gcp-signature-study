"""Phase 4 — unsupervised anomaly scan over the GCP archive.

Per ``docs/pre_registration.md`` §3.2, this package is **structurally
blinded** to the event registry: every module under
``src/gcpsig/anomaly/`` is required, by a CI-enforced AST test, to have
no direct or transitive import path that reaches
``gcpsig.acquisition.registry``. The single exception — when it lands
in a later chunk — will be ``enrichment.py``, the explicit unblinding
module that joins event labels onto the finalised anomaly-score
ranking for the §6.6 enrichment test.

Today's surface (Chunks 1–5a)
-----------------------------
- :class:`VarianceNormState`, :func:`fit_variance_norm`,
  :func:`score_query`: the SVD-fit-and-score primitive of Shao 2023's
  variance norm (chunk 1). See :mod:`gcpsig.anomaly.variance_norm`.
- :class:`KNNAnomalyScorer`, :data:`K_NEIGHBORS`: the kNN-Mean
  aggregator that turns the per-corpus-point distance vector into a
  scalar anomaly score (chunk 2). See :mod:`gcpsig.anomaly.score`.
- :func:`fit_holdout_scorer`, :func:`run_scan`,
  :class:`HoldoutFit`, :class:`ScanResult`, :data:`WINDOW_SECONDS`,
  :data:`STRIDE_SECONDS`, :data:`HOLDOUT_FRACTION`: the sliding-
  window scan driver with content-addressed holdout cache (chunk 3).
  See :mod:`gcpsig.anomaly.scan`.
- :func:`run_rank`: descending sort on score with deterministic
  tie-break on ``window_start`` ascending (chunk 4). See
  :mod:`gcpsig.anomaly.rank`.
- :class:`EventWindow`, :data:`TOP_K_WINDOWS`,
  :func:`select_top_k`, :func:`count_event_overlaps`,
  :func:`compute_base_rate`, :class:`EnrichmentObservation`,
  :func:`compute_enrichment_observation`: top-``k`` selection,
  event-window overlap counting, base rate, and the structured
  enrichment observation (chunk 5a — the **unblinding step**).
  See :mod:`gcpsig.anomaly.enrichment`.

Deferred to later chunks: the block-bootstrap inference, p-value,
and §7.4 Outcome-6 verdict (chunk 5b); the Phase 6 controls runner
(chunk 6).

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 protocol), §3.2 (blinding),
  §7.4 Outcome 6 (event-independent anomaly structure).
- ``CLAUDE.md`` "Do-not list" — structural blinding rule.
"""

from gcpsig.anomaly.enrichment import (
    BLOCK_LENGTH_CAP_SECONDS,
    BOOTSTRAP_P_THRESHOLD,
    N_BOOTSTRAP_RESAMPLES,
    PRECISION_MULTIPLIER_THRESHOLD,
    TOP_K_WINDOWS,
    CalibrationPendingError,
    EnrichmentObservation,
    EnrichmentVerdict,
    EventWindow,
    VerdictZone,
    bootstrap_enrichment_null,
    compute_base_rate,
    compute_enrichment_observation,
    compute_enrichment_verdict,
    count_event_overlaps,
    from_event_registry,
    select_top_k,
    write_enrichment_verdict,
)
from gcpsig.anomaly.rank import run_rank
from gcpsig.anomaly.scan import (
    HOLDOUT_FRACTION,
    STRIDE_SECONDS,
    WINDOW_SECONDS,
    HoldoutFit,
    ScanResult,
    fit_holdout_scorer,
    run_scan,
)
from gcpsig.anomaly.score import K_NEIGHBORS, KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import (
    SUBSPACE_THRESHOLD,
    SVD_RCOND_FACTOR,
    ZERO_TOLERANCE,
    VarianceNormState,
    fit_variance_norm,
    score_query,
)

__all__ = [
    "BLOCK_LENGTH_CAP_SECONDS",
    "BOOTSTRAP_P_THRESHOLD",
    "HOLDOUT_FRACTION",
    "K_NEIGHBORS",
    "N_BOOTSTRAP_RESAMPLES",
    "PRECISION_MULTIPLIER_THRESHOLD",
    "STRIDE_SECONDS",
    "SUBSPACE_THRESHOLD",
    "SVD_RCOND_FACTOR",
    "TOP_K_WINDOWS",
    "WINDOW_SECONDS",
    "ZERO_TOLERANCE",
    "CalibrationPendingError",
    "EnrichmentObservation",
    "EnrichmentVerdict",
    "EventWindow",
    "HoldoutFit",
    "KNNAnomalyScorer",
    "ScanResult",
    "VarianceNormState",
    "VerdictZone",
    "bootstrap_enrichment_null",
    "compute_base_rate",
    "compute_enrichment_observation",
    "compute_enrichment_verdict",
    "count_event_overlaps",
    "fit_holdout_scorer",
    "fit_variance_norm",
    "from_event_registry",
    "run_rank",
    "run_scan",
    "score_query",
    "select_top_k",
    "write_enrichment_verdict",
]
