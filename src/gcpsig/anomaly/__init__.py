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
and §7.4 Outcome-5 verdict (chunk 5b); the Phase 6 controls runner
(chunk 6).

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 protocol), §3.2 (blinding),
  §7.4 Outcome 5 (event-independent anomaly structure).
- ``CLAUDE.md`` "Do-not list" — structural blinding rule.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
    from gcpsig.anomaly.enrichment import (
        BLOCK_LENGTH_CAP_SECONDS,
        BOOTSTRAP_P_THRESHOLD,
        EVENT_ODDS_RATIO_THRESHOLD,
        N_BOOTSTRAP_RESAMPLES,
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
        event_odds_ratio,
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

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "BLOCK_LENGTH_CAP_SECONDS": ("enrichment", "BLOCK_LENGTH_CAP_SECONDS"),
    "BOOTSTRAP_P_THRESHOLD": ("enrichment", "BOOTSTRAP_P_THRESHOLD"),
    "CalibrationPendingError": ("enrichment", "CalibrationPendingError"),
    "EnrichmentObservation": ("enrichment", "EnrichmentObservation"),
    "EnrichmentVerdict": ("enrichment", "EnrichmentVerdict"),
    "EventWindow": ("enrichment", "EventWindow"),
    "HOLDOUT_FRACTION": ("scan", "HOLDOUT_FRACTION"),
    "HoldoutFit": ("scan", "HoldoutFit"),
    "KNNAnomalyScorer": ("score", "KNNAnomalyScorer"),
    "K_NEIGHBORS": ("score", "K_NEIGHBORS"),
    "N_BOOTSTRAP_RESAMPLES": ("enrichment", "N_BOOTSTRAP_RESAMPLES"),
    "EVENT_ODDS_RATIO_THRESHOLD": ("enrichment", "EVENT_ODDS_RATIO_THRESHOLD"),
    "STRIDE_SECONDS": ("scan", "STRIDE_SECONDS"),
    "SUBSPACE_THRESHOLD": ("variance_norm", "SUBSPACE_THRESHOLD"),
    "SVD_RCOND_FACTOR": ("variance_norm", "SVD_RCOND_FACTOR"),
    "ScanResult": ("scan", "ScanResult"),
    "TOP_K_WINDOWS": ("enrichment", "TOP_K_WINDOWS"),
    "VarianceNormState": ("variance_norm", "VarianceNormState"),
    "VerdictZone": ("enrichment", "VerdictZone"),
    "WINDOW_SECONDS": ("scan", "WINDOW_SECONDS"),
    "ZERO_TOLERANCE": ("variance_norm", "ZERO_TOLERANCE"),
    "bootstrap_enrichment_null": ("enrichment", "bootstrap_enrichment_null"),
    "compute_base_rate": ("enrichment", "compute_base_rate"),
    "compute_enrichment_observation": ("enrichment", "compute_enrichment_observation"),
    "compute_enrichment_verdict": ("enrichment", "compute_enrichment_verdict"),
    "event_odds_ratio": ("enrichment", "event_odds_ratio"),
    "count_event_overlaps": ("enrichment", "count_event_overlaps"),
    "fit_holdout_scorer": ("scan", "fit_holdout_scorer"),
    "fit_variance_norm": ("variance_norm", "fit_variance_norm"),
    "from_event_registry": ("enrichment", "from_event_registry"),
    "run_rank": ("rank", "run_rank"),
    "run_scan": ("scan", "run_scan"),
    "score_query": ("variance_norm", "score_query"),
    "select_top_k": ("enrichment", "select_top_k"),
    "write_enrichment_verdict": ("enrichment", "write_enrichment_verdict"),
}


def __getattr__(name: str) -> Any:
    """Resolve a re-export on first access, then cache it in the module globals (PEP 562)."""
    try:
        module, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(importlib.import_module(f".{module}", __name__), attribute)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Keep tab-completion and ``dir()`` working despite the lazy resolution."""
    return sorted(__all__)


__all__ = [
    "BLOCK_LENGTH_CAP_SECONDS",
    "BOOTSTRAP_P_THRESHOLD",
    "EVENT_ODDS_RATIO_THRESHOLD",
    "HOLDOUT_FRACTION",
    "K_NEIGHBORS",
    "N_BOOTSTRAP_RESAMPLES",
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
    "event_odds_ratio",
    "fit_holdout_scorer",
    "fit_variance_norm",
    "from_event_registry",
    "run_rank",
    "run_scan",
    "score_query",
    "select_top_k",
    "write_enrichment_verdict",
]
