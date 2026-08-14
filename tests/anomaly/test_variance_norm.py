"""Tests for ``gcpsig.anomaly.variance_norm``.

Cover:

- API: shape and contract validation, frozen state, locked threshold
  constants.
- **Numerical-zero branch**: a corpus point scored against itself
  returns ``0`` within ``1e-12``.
- **Mahalanobis equivalence**: on a full-rank Gaussian corpus the
  in-subspace branch agrees with the independent pseudo-inverse
  quadratic form computed directly from the centred Gram matrix.
- **Out-of-subspace branch**: a rank-deficient corpus and a query
  with mass in the excluded direction returns ``+∞`` for every
  corpus point.
- **Centring**: the stored mean equals the empirical row mean of the
  raw corpus (not zero, not the query mean).
- **Reproducibility**: two fits on the same input produce byte-
  identical state.
- **Smoke / contract**: shapes, ndim, threshold rejection.

The Mahalanobis-equivalence test is the load-bearing correctness
check — it cross-references the variance norm against an
independent quadratic-form computation derived from
``np.linalg.pinv``.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.anomaly import variance_norm
from gcpsig.anomaly.variance_norm import (
    SUBSPACE_THRESHOLD,
    SVD_RCOND_FACTOR,
    ZERO_TOLERANCE,
    VarianceNormState,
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
    mu: np.ndarray | None = None,
    cov_sqrt: np.ndarray | None = None,
) -> np.ndarray:
    """Sample ``n`` rows of an anisotropic Gaussian for the equivalence test."""
    rng = np.random.default_rng(seed)
    if mu is None:
        mu = rng.standard_normal(m)
    if cov_sqrt is None:
        cov_sqrt = rng.standard_normal((m, m))
    return rng.standard_normal((n, m)) @ cov_sqrt + mu


# ---------------------------------------------------------------------------
# API and contract
# ---------------------------------------------------------------------------


class TestApi:
    def test_thresholds_are_locked_constants(self) -> None:
        # Pre-registered numerical pins; changing these is a code-review
        # decision per docs/phase4_diagnostics.md.
        assert ZERO_TOLERANCE == 1e-15
        assert SUBSPACE_THRESHOLD == 1e-3
        assert SVD_RCOND_FACTOR == float(np.finfo(np.float64).eps)

    def test_default_rcond_consumes_public_svd_rcond_factor(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The public ``SVD_RCOND_FACTOR`` must be the one ``fit_variance_norm``
        consults when ``rcond=None`` — not a local shadow.

        Pushing the factor to ``1.0`` makes the default rcond
        ``max(n, m) * 1.0 = max(n, m)``, so the truncation tolerance
        ``rcond * sigma_max`` exceeds every singular value and the
        numerical rank collapses to zero. If a future refactor
        reintroduces a private constant inside the function body, this
        monkeypatch would no longer take effect and the fit would
        succeed — failing the test. The point is the structural
        property ("public constant drives the default"), not the
        numerical value (which is already locked above).
        """
        monkeypatch.setattr(variance_norm, "SVD_RCOND_FACTOR", 1.0)
        with pytest.raises(ValueError, match="numerical rank 0"):
            fit_variance_norm(_gaussian_corpus(n=30, m=4, seed=2026))

    def test_state_is_frozen(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=50, m=4, seed=0))
        with pytest.raises(AttributeError):
            state.numerical_rank = 99  # type: ignore[misc]

    def test_state_shapes(self) -> None:
        n, m = 60, 5
        state = fit_variance_norm(_gaussian_corpus(n=n, m=m, seed=1))
        assert isinstance(state, VarianceNormState)
        assert state.n_corpus == n
        assert state.feature_dim == m
        assert state.mean.shape == (m,)
        assert state.centred_corpus.shape == (n, m)
        k = state.numerical_rank
        assert 1 <= k <= min(n, m)
        assert state.right_singular_vectors.shape == (m, k)
        assert state.singular_values.shape == (k,)
        assert state.mean.dtype == np.float64
        assert state.centred_corpus.dtype == np.float64
        assert state.right_singular_vectors.dtype == np.float64
        assert state.singular_values.dtype == np.float64

    def test_score_query_returns_length_n_vector(self) -> None:
        rng = np.random.default_rng(2)
        n, m = 40, 3
        state = fit_variance_norm(_gaussian_corpus(n=n, m=m, seed=2))
        distances = score_query(state, rng.standard_normal(m))
        assert distances.shape == (n,)
        assert distances.dtype == np.float64

    def test_singular_values_strictly_positive(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=40, m=3, seed=3))
        assert np.all(state.singular_values > 0.0)

    def test_right_singular_vectors_orthonormal(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=80, m=5, seed=4))
        V = state.right_singular_vectors  # noqa: N806
        gram = V.T @ V
        np.testing.assert_allclose(gram, np.eye(state.numerical_rank), atol=1e-12)


# ---------------------------------------------------------------------------
# Validation errors
# ---------------------------------------------------------------------------


class TestValidation:
    def test_fit_rejects_1d_corpus(self) -> None:
        with pytest.raises(ValueError, match="must be 2-D"):
            fit_variance_norm(np.zeros(10))

    def test_fit_rejects_single_row_corpus(self) -> None:
        with pytest.raises(ValueError, match="at least 2 streams"):
            fit_variance_norm(np.zeros((1, 5)))

    def test_fit_rejects_zero_feature_dim(self) -> None:
        with pytest.raises(ValueError, match="at least 1 feature"):
            fit_variance_norm(np.zeros((5, 0)))

    def test_fit_rejects_non_finite_corpus(self) -> None:
        bad = _gaussian_corpus(n=10, m=3, seed=5).copy()
        bad[0, 0] = np.nan
        with pytest.raises(ValueError, match="non-finite"):
            fit_variance_norm(bad)

    def test_fit_rejects_zero_rank_corpus(self) -> None:
        # All rows identical → centred matrix is exactly zero, no SVD
        # direction survives truncation.
        with pytest.raises(ValueError, match="numerical rank 0"):
            fit_variance_norm(np.ones((5, 4)))

    def test_score_rejects_wrong_feature_dim(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=6))
        with pytest.raises(ValueError, match="does not match"):
            score_query(state, np.zeros(5))

    def test_score_rejects_non_1d_query(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=7))
        with pytest.raises(ValueError, match="must be 1-D"):
            score_query(state, np.zeros((2, 4)))

    def test_score_rejects_non_finite_query(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=8))
        bad = np.zeros(4)
        bad[1] = np.inf
        with pytest.raises(ValueError, match="non-finite"):
            score_query(state, bad)

    def test_score_rejects_non_positive_subspace_threshold(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=9))
        with pytest.raises(ValueError, match="subspace_threshold"):
            score_query(state, np.zeros(4), subspace_threshold=0.0)

    def test_score_rejects_non_positive_zero_tolerance(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=20, m=4, seed=10))
        with pytest.raises(ValueError, match="zero_tolerance"):
            score_query(state, np.zeros(4), zero_tolerance=-1e-15)


# ---------------------------------------------------------------------------
# Centring
# ---------------------------------------------------------------------------


class TestCentring:
    def test_stored_mean_equals_empirical_row_mean(self) -> None:
        # Non-zero-mean corpus so the test would fail if mean were
        # accidentally set to zero or to the query mean.
        rng = np.random.default_rng(100)
        n, m = 30, 5
        offset = np.array([3.0, -2.0, 7.0, 0.5, -1.5])
        corpus = rng.standard_normal((n, m)) + offset
        state = fit_variance_norm(corpus)
        np.testing.assert_allclose(state.mean, corpus.mean(axis=0), atol=1e-14)
        # Stored centred corpus is corpus minus stored mean (not zero,
        # not centred-via-query).
        np.testing.assert_allclose(state.centred_corpus, corpus - state.mean[None, :], atol=1e-14)

    def test_centred_corpus_has_near_zero_column_means(self) -> None:
        state = fit_variance_norm(_gaussian_corpus(n=50, m=4, seed=11))
        np.testing.assert_allclose(
            state.centred_corpus.mean(axis=0),
            np.zeros(state.feature_dim),
            atol=1e-13,
        )


# ---------------------------------------------------------------------------
# Numerical-zero branch
# ---------------------------------------------------------------------------


class TestZeroBranch:
    def test_query_equal_to_corpus_point_returns_zero(self) -> None:
        rng = np.random.default_rng(200)
        n, m = 50, 6
        corpus = rng.standard_normal((n, m))
        state = fit_variance_norm(corpus)
        for i in (0, 17, n - 1):
            distances = score_query(state, corpus[i])
            assert distances[i] == 0.0, (
                f"score_query(state, corpus[{i}])[{i}] should be exactly 0; got {distances[i]}"
            )
            # Other corpus points are at distinct random positions; their
            # variance norms should be strictly positive (and finite for
            # this full-rank corpus).
            others = np.delete(distances, i)
            assert np.all(others > 0.0)
            assert np.all(np.isfinite(others))

    def test_within_tolerance_of_corpus_point_returns_zero(self) -> None:
        # A query that differs from corpus[i] by sub-tolerance noise
        # should still trigger the zero branch.
        rng = np.random.default_rng(201)
        corpus = rng.standard_normal((25, 4))
        state = fit_variance_norm(corpus)
        i = 7
        # ‖noise‖₂ ≈ 2e-16 < ZERO_TOLERANCE = 1e-15.
        noise = rng.standard_normal(4) * 1e-16
        distances = score_query(state, corpus[i] + noise)
        assert distances[i] == 0.0


# ---------------------------------------------------------------------------
# Mahalanobis equivalence (load-bearing correctness check)
# ---------------------------------------------------------------------------


class TestMahalanobisEquivalence:
    """Cross-reference against an independent ``pinv``-based formulation.

    For a full-rank Gaussian corpus with ``n ≫ m`` the SVD truncation
    discards nothing, and Shao 2023's variance norm reduces exactly to
    the squared Mahalanobis-like quadratic form

        ``d(z) = z^T (X̃^T X̃)^† z``

    where ``X̃ = X − μ`` is the centred corpus. We compute the RHS
    independently via :func:`numpy.linalg.pinv` and assert agreement.
    """

    def test_full_rank_gaussian_corpus_matches_pinv_quadratic_form(self) -> None:
        rng = np.random.default_rng(300)
        n, m = 400, 6
        # Random anisotropic covariance (non-isotropic, non-axis-aligned).
        a = rng.standard_normal((m, m))
        offset = rng.standard_normal(m)
        corpus = rng.standard_normal((n, m)) @ a + offset

        state = fit_variance_norm(corpus)
        # Pre-condition: n ≫ m → SVD keeps all m directions.
        assert state.numerical_rank == m, (
            f"sanity: expected full rank m={m} for n=400 Gaussian corpus; "
            f"got numerical_rank={state.numerical_rank}"
        )

        centred = corpus - corpus.mean(axis=0)
        gram_pinv = np.linalg.pinv(centred.T @ centred)

        # Query well inside the corpus's typical scale.
        query = rng.standard_normal(m) @ a + offset
        distances = score_query(state, query)

        # Spot-check 25 evenly-spaced corpus indices.
        for i in np.linspace(0, n - 1, 25, dtype=int):
            z = corpus[i] - query
            expected = float(z @ gram_pinv @ z)
            assert np.isclose(distances[i], expected, rtol=1e-9, atol=1e-12), (
                f"corpus[{i}] variance norm {distances[i]:.6e} differs from "
                f"pinv quadratic form {expected:.6e}"
            )

    def test_query_far_from_corpus_yields_larger_distance(self) -> None:
        # Sanity-direction check on top of the analytical equivalence:
        # the variance norm of a query far outside the corpus's typical
        # scale exceeds the variance norm of a query inside it.
        rng = np.random.default_rng(301)
        corpus = rng.standard_normal((300, 4))
        state = fit_variance_norm(corpus)
        near = rng.standard_normal(4) * 0.5
        far = rng.standard_normal(4) * 50.0
        d_near = score_query(state, near)
        d_far = score_query(state, far)
        # Compare medians to be robust to the corpus-point nearest neighbour.
        assert np.median(d_far) > np.median(d_near)


# ---------------------------------------------------------------------------
# Out-of-subspace branch (Theorem 3.1 case 2)
# ---------------------------------------------------------------------------


class TestOutOfSubspaceBranch:
    def test_query_in_excluded_dimension_returns_infinity(self) -> None:
        """Rank-deficient corpus + query exciting the excluded direction → ∞.

        Construct a corpus that is identically zero in the last
        coordinate. The corpus column span has no support in that
        direction. A query with mass in the last coordinate produces
        a difference vector ``z = corpus_i − query`` whose last entry
        is nonzero — and entirely outside the corpus span. Per
        Shao 2023 Theorem 3.1 case 2 the variance norm is genuinely
        infinite, not a numerical artefact.
        """
        rng = np.random.default_rng(400)
        n, m = 30, 5
        corpus = rng.standard_normal((n, m))
        corpus[:, -1] = 0.0  # rank-deficient: last column identically zero

        state = fit_variance_norm(corpus)
        # Sanity-check: the fit detected the rank deficiency.
        assert state.numerical_rank < m, (
            f"sanity: expected numerical_rank < m={m} for the "
            f"rank-deficient corpus; got {state.numerical_rank}"
        )

        # Query with mass in the excluded direction. The first m-1
        # entries are zero so the in-subspace component is small and
        # the residual ratio is dominated by the last coordinate.
        query = np.zeros(m)
        query[-1] = 1.0
        distances = score_query(state, query)
        assert np.all(np.isinf(distances)), (
            f"every corpus point should be at infinite variance norm "
            f"from a query exciting the excluded direction; got "
            f"{distances[:5]} ..."
        )

    def test_query_in_corpus_span_returns_finite(self) -> None:
        """Companion to the previous test: stay in span → finite.

        Same rank-deficient corpus, but the query has zero mass in the
        excluded direction. Every variance norm must be finite.
        """
        rng = np.random.default_rng(401)
        n, m = 30, 5
        corpus = rng.standard_normal((n, m))
        corpus[:, -1] = 0.0
        state = fit_variance_norm(corpus)

        # Query that lives in the (m-1)-dimensional corpus span.
        query = rng.standard_normal(m)
        query[-1] = 0.0
        distances = score_query(state, query)
        assert np.all(np.isfinite(distances)), (
            "query confined to the corpus column span should give "
            f"finite variance norms; got at least one inf in {distances}"
        )


# ---------------------------------------------------------------------------
# Reproducibility (SVD is deterministic)
# ---------------------------------------------------------------------------


class TestReproducibility:
    def test_same_corpus_byte_identical_state(self) -> None:
        corpus = _gaussian_corpus(n=80, m=5, seed=500)
        state_a = fit_variance_norm(corpus)
        state_b = fit_variance_norm(corpus)
        assert state_a.n_corpus == state_b.n_corpus
        assert state_a.feature_dim == state_b.feature_dim
        assert state_a.numerical_rank == state_b.numerical_rank
        assert np.array_equal(state_a.mean, state_b.mean)
        assert np.array_equal(state_a.centred_corpus, state_b.centred_corpus)
        assert np.array_equal(state_a.right_singular_vectors, state_b.right_singular_vectors)
        assert np.array_equal(state_a.singular_values, state_b.singular_values)

    def test_same_corpus_byte_identical_scores(self) -> None:
        rng = np.random.default_rng(501)
        corpus = _gaussian_corpus(n=60, m=4, seed=501)
        query = rng.standard_normal(4)
        d_a = score_query(fit_variance_norm(corpus), query)
        d_b = score_query(fit_variance_norm(corpus), query)
        assert np.array_equal(d_a, d_b)


# ---------------------------------------------------------------------------
# The hoisted kernel against the form it replaced (optimization_ledger row 16)
# ---------------------------------------------------------------------------


def _score_query_pre_row16(
    state: VarianceNormState,
    query: npt.NDArray[np.floating],
    *,
    subspace_threshold: float = SUBSPACE_THRESHOLD,
    zero_tolerance: float = ZERO_TOLERANCE,
) -> npt.NDArray[np.float64]:
    """The pre-row-16 kernel, verbatim: everything rebuilt inside the per-query call."""
    centred_query = np.asarray(query, dtype=np.float64) - state.mean
    Z = state.centred_corpus - centred_query  # noqa: N806
    V = state.right_singular_vectors  # noqa: N806
    W = Z @ V  # noqa: N806
    Z_proj = W @ V.T  # noqa: N806
    norms = np.linalg.norm(Z, axis=1)
    residuals = np.linalg.norm(Z - Z_proj, axis=1)
    out = np.array((W * W) @ (1.0 / (state.singular_values**2)), dtype=np.float64, copy=True)
    safe_norms = np.where(norms < zero_tolerance, 1.0, norms)
    out[residuals > subspace_threshold * safe_norms] = np.inf
    out[norms < zero_tolerance] = 0.0
    return out


@pytest.mark.parametrize(
    "corpus_kind", ["generic", "rank_deficient", "near_duplicate_rows", "collinear"]
)
def test_hoisted_kernel_matches_the_form_it_replaced(corpus_kind: str) -> None:
    """Row 16 moved the corpus half of the projection out of the per-query loop.

    Algebraically exact — ``(C − q) @ V = C@V − q@V`` — but it changes the arithmetic, so
    it is checked against the old form over corpora chosen to stress the three branches.
    """
    rng = np.random.default_rng(11)
    n, m = 200, 40
    if corpus_kind == "generic":
        corpus = rng.standard_normal((n, m))
    elif corpus_kind == "rank_deficient":
        corpus = rng.standard_normal((n, m // 4)) @ rng.standard_normal((m // 4, m))
    elif corpus_kind == "near_duplicate_rows":
        corpus = np.repeat(rng.standard_normal((n // 8, m)), 8, axis=0)
        corpus += 1e-9 * rng.standard_normal((n, m))
    else:  # collinear — every row a multiple of one direction
        corpus = np.outer(rng.standard_normal(n), rng.standard_normal(m))
    state = fit_variance_norm(corpus)

    for _ in range(12):
        query = rng.standard_normal(m)
        got, want = score_query(state, query), _score_query_pre_row16(state, query)
        assert np.array_equal(np.isinf(got), np.isinf(want)), "out-of-subspace branch moved"
        assert np.array_equal(got == 0.0, want == 0.0), "zero branch moved"
        finite = np.isfinite(got) & np.isfinite(want)
        if finite.any():
            np.testing.assert_allclose(got[finite], want[finite], rtol=1e-9, atol=1e-12)


def test_hoisted_kernel_matches_when_the_query_sits_on_a_corpus_point() -> None:
    """The case the identity form gets wrong, and the reason for the exact-recompute guard.

    ``‖C−q‖² = ‖C‖² − 2C·q + ‖q‖²`` cancels catastrophically when the query coincides with
    a corpus row, turning a true ~0 into ~sqrt(eps·‖C‖²) — which trips the out-of-subspace
    test and returns +inf where the answer is 0. This regime is exactly where the zero
    branch lives, so it must be checked directly: an adversarial corpus is not enough, the
    QUERY has to be near-coincident.
    """
    rng = np.random.default_rng(12)
    corpus = rng.standard_normal((40, 6)) * 30.0  # large scale => more cancellation
    state = fit_variance_norm(corpus)

    for i in (0, 17, 39):
        for scale in (0.0, 1e-17, 1e-16):
            query = corpus[i] + scale * rng.standard_normal(6)
            got, want = score_query(state, query), _score_query_pre_row16(state, query)
            assert got[i] == 0.0, f"zero branch missed at row {i}, noise {scale}"
            assert np.array_equal(np.isinf(got), np.isinf(want))
            assert np.array_equal(got == 0.0, want == 0.0)
