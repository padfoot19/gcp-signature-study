"""Phase 4 — unsupervised anomaly scan over the GCP archive.

Per ``docs/pre_registration.md`` §3.2, this package is **structurally
blinded** to the event registry: every module under
``src/gcpsig/anomaly/`` is required, by a CI-enforced AST test, to have
no direct or transitive import path that reaches
``gcpsig.acquisition.registry``. The single exception — when it lands
in a later chunk — will be ``enrichment.py``, the explicit unblinding
module that joins event labels onto the finalised anomaly-score
ranking for the §6.6 enrichment test.

Today's surface (Chunks 1–2)
----------------------------
- :class:`VarianceNormState`, :func:`fit_variance_norm`,
  :func:`score_query`: the SVD-fit-and-score primitive of Shao 2023's
  variance norm (chunk 1). See :mod:`gcpsig.anomaly.variance_norm` and
  ``docs/phase4_diagnostics.md`` for that chunk's design notes.
- :class:`KNNAnomalyScorer`, :data:`K_NEIGHBORS`: the kNN-Mean
  aggregator that turns the per-corpus-point distance vector into a
  scalar anomaly score (chunk 2). See :mod:`gcpsig.anomaly.score`.

Deferred to later chunks: the sliding-window scan driver (chunk 3),
the ranking step (chunk 4), the enrichment / block-bootstrap test
(chunk 5), and the Phase 6 controls runner (chunk 6).

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 protocol), §3.2 (blinding),
  §7.4 Outcome 6 (event-independent anomaly structure).
- ``CLAUDE.md`` "Do-not list" — structural blinding rule.
"""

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
    "K_NEIGHBORS",
    "SUBSPACE_THRESHOLD",
    "SVD_RCOND_FACTOR",
    "ZERO_TOLERANCE",
    "KNNAnomalyScorer",
    "VarianceNormState",
    "fit_variance_norm",
    "score_query",
]
