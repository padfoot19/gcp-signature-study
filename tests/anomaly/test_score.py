"""Tests for ``gcpsig.anomaly.score`` (Phase 4 chunk 2).

Cover:

- API: construction validation, locked ``K_NEIGHBORS = 50`` default,
  shape contracts.
- **kNN-Mean correctness**: the score equals the mean of the ``k``
  smallest entries of the per-corpus-point variance-norm distance
  vector returned independently by chunk 1's ``score_query``.
- **Mahalanobis cross-check**: on a full-rank Gaussian corpus the
  scorer agrees with the mean of the ``k`` smallest squared
  pseudo-inverse Mahalanobis distances computed via
  :func:`numpy.linalg.pinv` — the load-bearing identity test of
  chunk 1, extended through the aggregation.
- **``+∞`` propagation**: any ``+∞`` among the ``k`` nearest
  saturates the mean (the boundary case driven via monkeypatching
  to keep the test independent of corpus construction).
- **``+∞`` fully saturated**: rank-deficient corpus + query in the
  excluded direction → every variance-norm distance is ``+∞`` →
  score is ``+∞``.
- **Relative dispersion decreases with k**: the coefficient of
  variation of the score across queries is appreciably smaller at
  ``k = 50`` than at ``k = 1`` — the kNN-Mean property that
  motivates the ``k`` lift in the first place (kNN-D would have no
  such property). CV rather than absolute variance because the
  score magnitude grows with ``k`` (the ``k``-th order statistic of
  squared Mahalanobis distance grows roughly as ``k^{2/m}``); CV
  cancels the scale and reflects "how concentrated the score is
  around its typical value", which is the framing the chunk-1
  rationale invokes.
- **Self-scoring**: scoring a corpus member produces a finite score
  where rank 1 is the member itself at distance 0.
- **Batch == single**: ``score_batch`` and the per-row ``score``
  agree exactly.
- **Reproducibility**: deterministic outputs across re-runs with
  the same inputs.
"""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.anomaly import score as score_module
from gcpsig.anomaly.score import (
    K_NEIGHBORS,
    KNNAnomalyScorer,
)
from gcpsig.anomaly.variance_norm import (
    fit_variance_norm,
    score_query,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _gaussian_corpus(
    *,
    n: int,
    m: int,
    seed: int,
) -> npt.NDArray[np.float64]:
    """Anisotropic Gaussian corpus, matching the chunk-1 test helper."""
    rng = np.random.default_rng(seed)
    a = rng.standard_normal((m, m))
    offset = rng.standard_normal(m)
    return rng.standard_normal((n, m)) @ a + offset


# ---------------------------------------------------------------------------
# API and contract
# ---------------------------------------------------------------------------


class TestApi:
    def test_k_neighbors_is_locked_constant(self) -> None:
        # docs/pre_registration.md Appendix A row "Anomaly scan k-NN".
        assert K_NEIGHBORS == 50

    def test_default_k_is_k_neighbors(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=0))
        scorer = KNNAnomalyScorer(state)
        assert scorer.k == K_NEIGHBORS

    def test_scorer_is_frozen(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=1))
        scorer = KNNAnomalyScorer(state, k=10)
        with pytest.raises(AttributeError):
            scorer.k = 99  # type: ignore[misc]

    def test_score_returns_python_float(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=2))
        scorer = KNNAnomalyScorer(state, k=5)
        out = scorer.score(np.zeros(4))
        assert isinstance(out, float)

    def test_score_batch_shape_and_dtype(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=3))
        scorer = KNNAnomalyScorer(state, k=5)
        queries = np.zeros((7, 4))
        out = scorer.score_batch(queries)
        assert out.shape == (7,)
        assert out.dtype == np.float64


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_k_below_one_rejected(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=10))
        with pytest.raises(ValueError, match="k must be >= 1"):
            KNNAnomalyScorer(state, k=0)

    def test_k_above_corpus_size_rejected(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=11))
        with pytest.raises(ValueError, match=r"exceeds state\.n_corpus"):
            KNNAnomalyScorer(state, k=21)

    def test_k_equal_to_corpus_size_accepted(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=12))
        scorer = KNNAnomalyScorer(state, k=20)
        out = scorer.score(np.zeros(4))
        assert np.isfinite(out)

    def test_default_k_rejected_for_tiny_corpus(self) -> None:
        # n=10 < default K_NEIGHBORS=50.
        state = fit_variance_norm(_gaussian_corpus(n=10, m=4, seed=13))
        with pytest.raises(ValueError, match=r"exceeds state\.n_corpus"):
            KNNAnomalyScorer(state)

    def test_score_batch_rejects_wrong_inner_dim(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=14))
        scorer = KNNAnomalyScorer(state, k=5)
        with pytest.raises(ValueError, match=r"state\.feature_dim"):
            scorer.score_batch(np.zeros((3, 5)))

    def test_score_batch_rejects_1d_input(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=200, m=4, seed=15))
        scorer = KNNAnomalyScorer(state, k=5)
        with pytest.raises(ValueError, match="must be 2-D"):
            scorer.score_batch(np.zeros(4))


# ---------------------------------------------------------------------------
# kNN-Mean correctness (against an independent partition + mean)
# ---------------------------------------------------------------------------


class TestKnnMeanCorrectness:
    @pytest.mark.parametrize("k", [1, 3, 5, 10, 25])
    def test_score_matches_mean_of_k_smallest_distances(self, k: int) -> None:
        """The scorer's output equals the kNN-Mean of ``score_query``.

        Reproduces the aggregation independently from the per-
        corpus-point distance vector. Any deviation would point at
        the partition / mean step.
        """
        rng = np.random.default_rng(100 + k)
        corpus = rng.standard_normal((200, 5))
        state = fit_variance_norm(corpus)
        query = rng.standard_normal(5)

        scorer = KNNAnomalyScorer(state, k=k)
        observed = scorer.score(query)

        distances = score_query(state, query)
        sorted_distances = np.sort(distances)
        expected = float(sorted_distances[:k].mean())

        assert np.isclose(observed, expected, rtol=1e-12, atol=0.0)

    def test_k_equal_to_n_is_simple_mean(self) -> None:
        rng = np.random.default_rng(200)
        corpus = rng.standard_normal((30, 4))
        state = fit_variance_norm(corpus)
        query = rng.standard_normal(4)
        scorer = KNNAnomalyScorer(state, k=30)
        observed = scorer.score(query)
        expected = float(score_query(state, query).mean())
        assert np.isclose(observed, expected, rtol=1e-12, atol=0.0)


# ---------------------------------------------------------------------------
# Mahalanobis cross-check through the aggregation
# ---------------------------------------------------------------------------


class TestMahalanobisCrossCheck:
    def test_full_rank_gaussian_corpus_matches_pinv_knn_mean(self) -> None:
        """Independent ``pinv``-based reference, extended through kNN-Mean.

        Mirrors chunk 1's load-bearing equivalence test but compares
        the *aggregated* score, not per-point distances. The scorer
        must agree with: take chunk 1's pinv quadratic form, sort,
        average the ``k`` smallest.
        """
        rng = np.random.default_rng(300)
        n, m, k = 400, 6, 25
        a = rng.standard_normal((m, m))
        offset = rng.standard_normal(m)
        corpus = rng.standard_normal((n, m)) @ a + offset

        state = fit_variance_norm(corpus)
        assert state.numerical_rank == m, "sanity: corpus should be full-rank for this test"

        centred = corpus - corpus.mean(axis=0)
        gram_pinv = np.linalg.pinv(centred.T @ centred)

        query = rng.standard_normal(m) @ a + offset
        pinv_distances = np.array(
            [float((corpus[i] - query) @ gram_pinv @ (corpus[i] - query)) for i in range(n)]
        )
        expected = float(np.sort(pinv_distances)[:k].mean())

        scorer = KNNAnomalyScorer(state, k=k)
        observed = scorer.score(query)
        assert np.isclose(observed, expected, rtol=1e-9, atol=1e-12)


# ---------------------------------------------------------------------------
# Out-of-subspace (+inf) saturation
# ---------------------------------------------------------------------------


class TestInfPropagation:
    """``+∞`` propagation through the kNN-Mean.

    The boundary "is there any ``+∞`` among the ``k`` nearest?" is what
    matters. The cleanest way to test it is to monkeypatch
    ``score_query`` in the scorer module to return a chosen distance
    vector; this isolates the aggregation logic from corpus
    construction. ``score.py`` imports ``score_query`` at module top
    so patching ``score_module.score_query`` is what the function body
    actually sees at call time.
    """

    @staticmethod
    def _patch_distances(
        monkeypatch: pytest.MonkeyPatch, distances: npt.NDArray[np.float64]
    ) -> None:
        def fake(_state, _query, **_kwargs):  # type: ignore[no-untyped-def]
            return distances

        monkeypatch.setattr(score_module, "score_query", fake)

    def test_one_inf_among_k_nearest_saturates_score(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # ``+∞`` is the *largest* value in any ordering, so for it to land
        # among the ``k`` smallest distances the corpus must have fewer
        # than ``k`` finite distances below it. Here: only two finite
        # values (1, 2) and the rest ``+∞`` — the 3 smallest are
        # ``[1, 2, +∞]``. Mean → ``+∞`` by IEEE arithmetic.
        distances = np.array(
            [1.0, 2.0, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf],
            dtype=np.float64,
        )
        self._patch_distances(monkeypatch, distances)
        state = fit_variance_norm(_gaussian_corpus(n=10, m=4, seed=400))
        scorer = KNNAnomalyScorer(state, k=3)
        assert np.isinf(scorer.score(np.zeros(4)))

    def test_inf_outside_k_nearest_keeps_score_finite(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Three finite distances strictly smaller than every ``+∞``;
        # the 3 smallest are ``[1, 2, 5]`` and the ``+∞`` at higher
        # rank doesn't enter the mean.
        distances = np.array(
            [1.0, 2.0, 5.0, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf, np.inf],
            dtype=np.float64,
        )
        self._patch_distances(monkeypatch, distances)
        state = fit_variance_norm(_gaussian_corpus(n=10, m=4, seed=401))
        scorer = KNNAnomalyScorer(state, k=3)
        observed = scorer.score(np.zeros(4))
        assert np.isfinite(observed)
        assert np.isclose(observed, (1.0 + 2.0 + 5.0) / 3.0)

    def test_all_k_nearest_inf_saturates_score(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Every entry is +∞; mean is +∞.
        distances = np.full(10, np.inf, dtype=np.float64)
        self._patch_distances(monkeypatch, distances)
        state = fit_variance_norm(_gaussian_corpus(n=10, m=4, seed=402))
        scorer = KNNAnomalyScorer(state, k=3)
        assert np.isinf(scorer.score(np.zeros(4)))

    def test_real_rank_deficient_corpus_excluded_direction_saturates(self) -> None:
        """Companion check using real corpus construction.

        Rank-deficient corpus with the last coordinate identically
        zero; query with mass in the last coordinate excites the
        excluded direction. Every variance-norm distance is ``+∞`` →
        any ``k`` yields ``+∞``. The same construction as chunk 1's
        ``TestOutOfSubspaceBranch::test_query_in_excluded_dimension_returns_infinity``,
        extended through the kNN-Mean.
        """
        rng = np.random.default_rng(410)
        n, m = 30, 5
        corpus = rng.standard_normal((n, m))
        corpus[:, -1] = 0.0
        state = fit_variance_norm(corpus)
        query = np.zeros(m)
        query[-1] = 1.0
        scorer = KNNAnomalyScorer(state, k=10)
        assert np.isinf(scorer.score(query))


# ---------------------------------------------------------------------------
# Variance reduction (the kNN-Mean specific property)
# ---------------------------------------------------------------------------


class TestVarianceReduction:
    """Relative dispersion of the score should decrease with ``k``.

    The chunk-1 diagnostics motivate ``k = 50`` over Shao 2023's
    vanilla ``k = 1`` by "averaging over a small neighbourhood for
    stable ranking." kNN-D (the rejected alternative) would have no
    such property — its score depends on exactly one distance
    regardless of ``k``.

    Why **coefficient of variation** (``std / mean``) and not absolute
    variance: the score magnitude grows fast with ``k`` (the ``k``-th
    order statistic of squared Mahalanobis distance grows roughly as
    ``k^{2/m}``), so absolute variance can grow alongside the mean
    even as relative dispersion shrinks. CV cancels the scale and
    reflects "how concentrated the score is around its typical
    value" — the right framing for the "stable ranking" claim.

    Directional, not a precise inequality: with ``n_queries = 200``
    the Monte-Carlo slack on a CV ratio is wide. The assertion is
    monotone non-increasing with 10% slack, plus an endpoint contrast
    that CV at ``k = 50`` is appreciably smaller than at ``k = 1``.
    """

    def test_coefficient_of_variation_decreases_with_k(self) -> None:
        rng = np.random.default_rng(500)
        n, m, n_queries = 400, 5, 200
        a = rng.standard_normal((m, m))
        offset = rng.standard_normal(m)
        corpus = rng.standard_normal((n, m)) @ a + offset
        # Queries concentrated near the corpus centroid (1/4 of the
        # full corpus scale). Concentrating the queries makes the
        # variance across queries dominated by corpus-side "which
        # k points happen to be closest" noise rather than by
        # location-driven density variation. This isolates the
        # kNN-Mean stability effect — the property the test is meant
        # to pin — from the unrelated density-of-corpus-at-query
        # effect that confounds a wide query distribution. Choice
        # documented in docs/phase4_diagnostics.md (chunk-2 entry).
        queries = (rng.standard_normal((n_queries, m)) * 0.25) @ a + offset

        state = fit_variance_norm(corpus)
        cvs: list[float] = []
        for k in (1, 5, 25, 50):
            scorer = KNNAnomalyScorer(state, k=k)
            scores = scorer.score_batch(queries)
            mean = float(scores.mean())
            std = float(scores.std())
            assert mean > 0, f"sanity: mean score should be positive at k={k}"
            cvs.append(std / mean)

        # Each step is monotone non-increasing within 10% Monte-Carlo
        # slack. Catches a regression that introduces unbounded growth
        # in relative dispersion at high ``k``.
        for prev, curr in pairwise(cvs):
            assert curr <= prev * 1.10, (
                f"coefficient of variation grew from {prev:.4g} to {curr:.4g} "
                f"between adjacent k values; sequence={cvs}"
            )
        # The endpoint contrast is the load-bearing claim: CV at
        # k=50 is appreciably smaller than at k=1.
        assert cvs[-1] < cvs[0] * 0.5, (
            f"CV at k=50 ({cvs[-1]:.4g}) is not appreciably less than "
            f"CV at k=1 ({cvs[0]:.4g}); full sequence={cvs}"
        )


# ---------------------------------------------------------------------------
# Self-scoring
# ---------------------------------------------------------------------------


class TestSelfScoring:
    def test_self_score_includes_zero_at_rank_one(self) -> None:
        """Scoring a corpus member: rank 1 is the member itself (distance 0).

        The chunk-2 scorer is generic — the §6.6 "exclude holdout from
        scoring" discipline lives in the chunk-3 driver, not here. So
        scoring a corpus member must be well-defined.
        """
        rng = np.random.default_rng(600)
        corpus = rng.standard_normal((100, 5))
        state = fit_variance_norm(corpus)
        scorer = KNNAnomalyScorer(state, k=5)
        observed = scorer.score(corpus[42])

        # Reference: include the corpus-member's own zero-distance
        # entry in the k-smallest mean.
        distances = score_query(state, corpus[42])
        # At least one entry should be exactly zero (the member itself).
        assert distances.min() == 0.0
        expected = float(np.sort(distances)[:5].mean())
        assert np.isclose(observed, expected, rtol=1e-12, atol=0.0)
        assert np.isfinite(observed)


# ---------------------------------------------------------------------------
# Batch consistency
# ---------------------------------------------------------------------------


class TestBatchConsistency:
    def test_batch_matches_per_row_single_call(self) -> None:
        rng = np.random.default_rng(700)
        corpus = rng.standard_normal((150, 4))
        queries = rng.standard_normal((8, 4))
        state = fit_variance_norm(corpus)
        scorer = KNNAnomalyScorer(state, k=10)
        batch_scores = scorer.score_batch(queries)
        per_row = np.array([scorer.score(queries[i]) for i in range(queries.shape[0])])
        # IEEE arithmetic is deterministic for the same inputs; byte
        # equality is the right standard here, not isclose.
        assert np.array_equal(batch_scores, per_row)


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


class TestReproducibility:
    def test_same_inputs_byte_identical_scores(self) -> None:
        rng = np.random.default_rng(800)
        corpus = rng.standard_normal((80, 4))
        query = rng.standard_normal(4)
        state_a = fit_variance_norm(corpus)
        state_b = fit_variance_norm(corpus)
        scorer_a = KNNAnomalyScorer(state_a, k=10)
        scorer_b = KNNAnomalyScorer(state_b, k=10)
        assert scorer_a.score(query) == scorer_b.score(query)
