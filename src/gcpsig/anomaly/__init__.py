"""Phase 4 — unsupervised anomaly scan over the GCP archive.

Per ``docs/pre_registration.md`` §3.2, this package is **structurally
blinded** to the event registry: every module under
``src/gcpsig/anomaly/`` is required, by a CI-enforced AST test, to have
no direct or transitive import path that reaches
``gcpsig.acquisition.registry``. The single exception
is ``enrichment.py``, the explicit unblinding
module that joins event labels onto the finalised anomaly scores
for the §6.6 enrichment test.

Surface
-------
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
- :class:`EventWindow`, :func:`from_event_registry`: the event-window
  type and its registry adapter, in the **unblinding** module
  :mod:`gcpsig.anomaly.enrichment`, which also holds the §6.6
  event-aggregated enrichment test (imported from there directly).

The top-``k`` enrichment test and its §9.3 block bootstrap were
re-exported here until 2026-10-08, when their code was removed
(amendment 2026-10-08, fifth entry); the §6.6 test that replaced them
is :func:`gcpsig.anomaly.enrichment.aggregate_enrichment`.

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
        EventWindow,
        from_event_registry,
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
    "EventWindow": ("enrichment", "EventWindow"),
    "HOLDOUT_FRACTION": ("scan", "HOLDOUT_FRACTION"),
    "HoldoutFit": ("scan", "HoldoutFit"),
    "KNNAnomalyScorer": ("score", "KNNAnomalyScorer"),
    "K_NEIGHBORS": ("score", "K_NEIGHBORS"),
    "STRIDE_SECONDS": ("scan", "STRIDE_SECONDS"),
    "SUBSPACE_THRESHOLD": ("variance_norm", "SUBSPACE_THRESHOLD"),
    "SVD_RCOND_FACTOR": ("variance_norm", "SVD_RCOND_FACTOR"),
    "ScanResult": ("scan", "ScanResult"),
    "VarianceNormState": ("variance_norm", "VarianceNormState"),
    "WINDOW_SECONDS": ("scan", "WINDOW_SECONDS"),
    "ZERO_TOLERANCE": ("variance_norm", "ZERO_TOLERANCE"),
    "fit_holdout_scorer": ("scan", "fit_holdout_scorer"),
    "fit_variance_norm": ("variance_norm", "fit_variance_norm"),
    "from_event_registry": ("enrichment", "from_event_registry"),
    "run_rank": ("rank", "run_rank"),
    "run_scan": ("scan", "run_scan"),
    "score_query": ("variance_norm", "score_query"),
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
    "HOLDOUT_FRACTION",
    "K_NEIGHBORS",
    "STRIDE_SECONDS",
    "SUBSPACE_THRESHOLD",
    "SVD_RCOND_FACTOR",
    "WINDOW_SECONDS",
    "ZERO_TOLERANCE",
    "EventWindow",
    "HoldoutFit",
    "KNNAnomalyScorer",
    "ScanResult",
    "VarianceNormState",
    "fit_holdout_scorer",
    "fit_variance_norm",
    "from_event_registry",
    "run_rank",
    "run_scan",
    "score_query",
]
