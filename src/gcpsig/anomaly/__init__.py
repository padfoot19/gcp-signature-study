"""Phase 4 — unsupervised anomaly scan over the GCP archive.

Per ``docs/pre_registration.md`` §3.2, this package is **structurally
blinded** to the event registry: every module under
``src/gcpsig/anomaly/`` is required, by a CI-enforced AST test, to have
no direct or transitive import path that reaches
``gcpsig.acquisition.registry``. The single exception — when it lands
in a later chunk — will be ``enrichment.py``, the explicit unblinding
module that joins event labels onto the finalised anomaly-score
ranking for the §6.6 enrichment test.

Today's surface (Chunk 1)
-------------------------
- :class:`VarianceNormState`, :func:`fit_variance_norm`,
  :func:`score_query`: the SVD-fit-and-score primitive of Shao 2023's
  variance norm. See :mod:`gcpsig.anomaly.variance_norm` and
  ``docs/phase4_diagnostics.md`` for the chunk's design notes.

Deferred to later chunks: :math:`k`-NN aggregation, the sliding-window
scan driver, the ranking step, the enrichment / block-bootstrap test,
and the Phase 6 controls runner.

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 protocol), §3.2 (blinding),
  §7.4 Outcome 6 (event-independent anomaly structure).
- ``CLAUDE.md`` "Do-not list" — structural blinding rule.
"""

from gcpsig.anomaly.variance_norm import (
    SUBSPACE_THRESHOLD,
    SVD_RCOND_FACTOR,
    ZERO_TOLERANCE,
    VarianceNormState,
    fit_variance_norm,
    score_query,
)

__all__ = [
    "SUBSPACE_THRESHOLD",
    "SVD_RCOND_FACTOR",
    "ZERO_TOLERANCE",
    "VarianceNormState",
    "fit_variance_norm",
    "score_query",
]
