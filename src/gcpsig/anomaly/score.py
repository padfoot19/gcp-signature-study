r"""k-NN-Mean anomaly scorer wrapping :mod:`gcpsig.anomaly.variance_norm`.

Aggregates the per-corpus-point variance-norm distances from
:func:`gcpsig.anomaly.variance_norm.score_query` into a single scalar
anomaly score per query, using the arithmetic mean of the
:math:`k` smallest distances. This is the
**Angiulli & Pizzuti (2002) kNN-Mean** formulation, chosen over the
Ramaswamy (2000) kNN-D (distance to the :math:`k`-th nearest) for
the reason recorded in ``docs/phase4_diagnostics.md`` (2026-05-15
chunk 2): kNN-Mean genuinely averages over a neighbourhood, so the
score variance decreases as :math:`k` grows, matching the chunk-1
rationale for the ``k = 50`` lift away from Shao 2023's vanilla
``k = 1`` default. kNN-D would deviate from Shao's default for a
reason its formulation does not support.

Scope of this chunk (pre-registration §6.6, Appendix A row
"Anomaly scan k-NN", ``k = 50``)
-------------------------------------------------------------
- :data:`K_NEIGHBORS` — the locked default ``k`` (= 50).
- :class:`KNNAnomalyScorer` — frozen pairing of a fitted
  :class:`gcpsig.anomaly.variance_norm.VarianceNormState` with a
  ``k`` value; exposes :meth:`KNNAnomalyScorer.score` for a single
  query and :meth:`KNNAnomalyScorer.score_batch` for a stack of
  queries. The batched form is what the chunk-3 sliding-window scan
  driver will consume.

Deliberately **not** in this chunk: the sliding-window scan driver,
ranking, enrichment / block bootstrap, Phase 6 controls runner,
holdout-vs-corpus exclusion discipline. The scorer is generic — it
scores any query against any fitted state. Self-scoring (query
happens to be a corpus member) is well-defined and is the small
piece of evidence the chunk-3 driver will rely on when it has to
score windows that overlap the holdout corpus.

Squared distances
-----------------
The mean is of Shao's *squared* variance-norm distances — his conformance distance
(Def. 3.2) is ``p(y − x, y − x)``, a squared norm — where Angiulli & Pizzuti (2002) sum metric
distances. For ``k > 1`` the two could rank queries differently. Measured at production geometry
(a corpus of 157,651, ``k = 50``): rank correlation 1.00000, the top 1% shared at 0.995, and AUC
equal to four decimals in three effect cells, so the squared form was kept and registered
(``docs/pre_registration.md`` §6.6 step 2, amendment 2026-10-22; ``docs/phase4_diagnostics.md``
2026-10-22; the ``scripts/`` round, chunk 2, lens 6, F2).

Out-of-subspace saturation
--------------------------
The variance-norm primitive returns ``+∞`` for a query that excites
a direction the corpus column span does not cover (Shao 2023
Theorem 3.1 case 2, not a numerical artefact). Under kNN-Mean any
``+∞`` among the :math:`k` smallest distances saturates the mean
to ``+∞`` by IEEE arithmetic — :func:`numpy.mean` of a sequence
containing ``+∞`` returns ``+∞``. No special-case branch is needed.
This is cleaner than kNN-D's saturation behaviour, where the score
is ``+∞`` iff the :math:`k`-th nearest itself is ``+∞`` — an
ordinal rather than aggregative criterion.

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 anomaly scan),
  Appendix A row "Anomaly scan k-NN" (``k = 50`` lock).
- ``docs/papers/shao_2023_sigmahaknn.pdf`` §5.1.1 Algorithm 1 step 4
  (the vanilla ``k = 1`` form).
- Angiulli, F., & Pizzuti, C. (2002), "Fast outlier detection in
  high dimensional spaces", *PKDD* (kNN-Mean — adopted).
- Ramaswamy, S., Rastogi, R., & Shim, K. (2000), "Efficient
  algorithms for mining outliers from large data sets", *SIGMOD*
  (kNN-D — considered but not adopted).
- ``docs/phase4_diagnostics.md`` (kNN-Mean vs kNN-D decision and
  the four-constant audit-table note).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.anomaly.variance_norm import (
    SUBSPACE_THRESHOLD,
    ZERO_TOLERANCE,
    VarianceNormState,
    score_query,
)

__all__ = [
    "K_NEIGHBORS",
    "KNNAnomalyScorer",
]

#: Locked number of nearest neighbours in the kNN-Mean aggregation
#: (``docs/pre_registration.md`` Appendix A row "Anomaly scan k-NN").
#: Exposed publicly so the Phase 6 chunk-6 sibling runner can record
#: it in the ``config_echo`` audit table alongside
#: :data:`gcpsig.anomaly.variance_norm.ZERO_TOLERANCE`,
#: :data:`gcpsig.anomaly.variance_norm.SUBSPACE_THRESHOLD`, and
#: :data:`gcpsig.anomaly.variance_norm.SVD_RCOND_FACTOR` — the four
#: numerical constants governing Phase 4's label-free modules.
K_NEIGHBORS: Final[int] = 50


def _knn_mean(distances: npt.NDArray[np.float64], k: int) -> float:
    """Return the arithmetic mean of the ``k`` smallest entries of ``distances``.

    Uses :func:`numpy.partition` to locate the ``k`` smallest values in
    ``O(n)`` time without a full sort — sort order *within* the ``k``
    smallest is irrelevant for the mean.

    ``+∞`` entries propagate through the mean by IEEE arithmetic: if
    any of the ``k`` smallest is ``+∞`` the returned value is
    ``+∞``. ``NaN`` is not handled because the variance-norm primitive
    cannot produce it (its branch values are ``0``, finite positives,
    or ``+∞``); a caller that mixes external inputs is responsible for
    upstream filtering.

    Parameters
    ----------
    distances
        1-D non-negative ``float64`` array of length ``n``. The
        :func:`gcpsig.anomaly.variance_norm.score_query` output shape.
    k
        Positive integer with ``1 ≤ k ≤ n``.

    Returns
    -------
    float
        Mean of the ``k`` smallest entries.

    Raises
    ------
    ValueError
        If ``distances`` is not 1-D, or ``k`` is outside ``[1, n]``.
    """
    if distances.ndim != 1:
        raise ValueError(f"distances must be 1-D; got ndim={distances.ndim}")
    n = distances.shape[0]
    if k < 1:
        raise ValueError(f"k must be >= 1; got {k}")
    if k > n:
        raise ValueError(f"k={k} exceeds distance-vector length n={n}")
    if k == n:
        return float(distances.mean())
    # np.partition guarantees the first k entries hold the k smallest
    # values (in arbitrary order — fine for a mean).
    partitioned = np.partition(distances, k - 1)
    return float(partitioned[:k].mean())


@dataclass(frozen=True, eq=False)
class KNNAnomalyScorer:
    r"""k-NN-Mean anomaly scorer over a fitted :class:`VarianceNormState`.

    Pair the fit-time state from
    :func:`gcpsig.anomaly.variance_norm.fit_variance_norm` with a
    locked ``k`` value to obtain a callable scoring object. The same
    instance can score any number of queries against the same corpus
    via :meth:`score` (single query) or :meth:`score_batch`
    (vectorised over queries).

    Attributes
    ----------
    state
        Fitted variance-norm state. The corpus is captured implicitly
        via ``state.centred_corpus``; the scorer does not re-fit.
    k
        Number of nearest neighbours over which the mean is taken.
        Defaults to :data:`K_NEIGHBORS`. Must satisfy
        ``1 ≤ k ≤ state.n_corpus``.

    Raises
    ------
    ValueError
        If ``k`` is outside ``[1, state.n_corpus]``.

    Notes
    -----
    ``frozen=True`` makes the pair (state, k) immutable so the chunk-3
    scan driver can cache one scorer across the whole archive scan
    without worrying about mutation. ``eq=False`` because the state's
    NumPy fields are not comparable with the default dataclass
    ``__eq__``; identity-based equality (the default ``object.__eq__``)
    is enough for the scan driver.

    Examples
    --------
    >>> import numpy as np  # doctest: +SKIP
    >>> from gcpsig.anomaly import fit_variance_norm, KNNAnomalyScorer
    >>> rng = np.random.default_rng(0)  # doctest: +SKIP
    >>> corpus = rng.standard_normal((200, 8))  # doctest: +SKIP
    >>> state = fit_variance_norm(corpus)  # doctest: +SKIP
    >>> scorer = KNNAnomalyScorer(state, k=50)  # doctest: +SKIP
    >>> float(scorer.score(rng.standard_normal(8)))  # doctest: +SKIP
    """

    state: VarianceNormState
    k: int = K_NEIGHBORS

    def __post_init__(self) -> None:
        """Validate ``k`` against the corpus size at construction time."""
        if self.k < 1:
            raise ValueError(f"k must be >= 1; got {self.k}")
        if self.k > self.state.n_corpus:
            raise ValueError(
                f"k={self.k} exceeds state.n_corpus={self.state.n_corpus}; "
                "the kNN-Mean is undefined when the corpus has fewer than "
                "k points"
            )

    def score(
        self,
        query: npt.NDArray[np.floating[Any]],
        *,
        subspace_threshold: float = SUBSPACE_THRESHOLD,
        zero_tolerance: float = ZERO_TOLERANCE,
    ) -> float:
        r"""Score a single query as the mean of its ``k`` nearest distances.

        Parameters
        ----------
        query
            Query signature of shape ``(state.feature_dim,)``. Coerced
            to ``float64`` inside :func:`score_query`.
        subspace_threshold
            Forwarded to :func:`gcpsig.anomaly.variance_norm.score_query`.
            Defaults to
            :data:`gcpsig.anomaly.variance_norm.SUBSPACE_THRESHOLD`.
        zero_tolerance
            Forwarded to :func:`gcpsig.anomaly.variance_norm.score_query`.
            Defaults to
            :data:`gcpsig.anomaly.variance_norm.ZERO_TOLERANCE`.

        Returns
        -------
        float
            Mean of the ``self.k`` smallest variance-norm distances from
            the query to the corpus. ``+∞`` iff any of the ``k`` nearest
            is out of the corpus column span.
        """
        distances = score_query(
            self.state,
            query,
            subspace_threshold=subspace_threshold,
            zero_tolerance=zero_tolerance,
        )
        return _knn_mean(distances, self.k)

    def score_batch(
        self,
        queries: npt.NDArray[np.floating[Any]],
        *,
        subspace_threshold: float = SUBSPACE_THRESHOLD,
        zero_tolerance: float = ZERO_TOLERANCE,
    ) -> npt.NDArray[np.float64]:
        r"""Score a stack of queries; returns one anomaly score per row.

        Parameters
        ----------
        queries
            2-D array of shape ``(n_queries, state.feature_dim)``. Each
            row is one query signature.
        subspace_threshold
            Forwarded per-query to
            :func:`gcpsig.anomaly.variance_norm.score_query`.
        zero_tolerance
            Forwarded per-query to
            :func:`gcpsig.anomaly.variance_norm.score_query`.

        Returns
        -------
        np.ndarray of float64, shape ``(n_queries,)``
            ``out[i] = self.score(queries[i])`` element-wise. ``+∞``
            entries propagate naturally from the underlying
            variance-norm branches.

        Raises
        ------
        ValueError
            If ``queries`` is not 2-D or has the wrong second dimension.

        Notes
        -----
        Implementation loops in Python over rows. ``score_query`` is
        vectorised over the ``n_corpus`` corpus points, which is the
        inner dimension; vectorising the outer ``n_queries`` loop
        would require either an ``(n_queries, n_corpus)`` distance
        matrix (memory-heavy at archive scale) or a re-implementation
        of the three-branch logic with broadcasting. Chunk 3's scan
        driver will batch in fixed-size chunks at the driver level
        rather than here, so the per-row loop is the right granularity
        for chunk 2.
        """
        q = np.ascontiguousarray(queries, dtype=np.float64)
        if q.ndim != 2:
            raise ValueError(f"queries must be 2-D (n_queries, feature_dim); got ndim={q.ndim}")
        if q.shape[1] != self.state.feature_dim:
            raise ValueError(
                f"queries.shape[1]={q.shape[1]} does not match "
                f"state.feature_dim={self.state.feature_dim}"
            )
        out = np.empty(q.shape[0], dtype=np.float64)
        for i in range(q.shape[0]):
            out[i] = self.score(
                q[i],
                subspace_threshold=subspace_threshold,
                zero_tolerance=zero_tolerance,
            )
        return out
