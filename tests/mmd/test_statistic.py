"""Tests for ``gcpsig.mmd.statistic`` (unbiased MMD² estimators).

Cover:

- API: shape validation; rejection of ``n < 2`` or ``m < 2``.
- Numerical correctness: the estimator equals
  ``‖μ_X − μ_Y‖²`` plus a known unbiased correction for the
  linear kernel — so we can derive the expected value on a small
  hand-checked sample.
- Identical samples: ``MMD²_u(X, X)`` is approximately 0 in
  expectation; for a fixed sample its value is small but not
  zero (unbiased on a single sample).
- Linear-kernel polarisation identity: cross check via the
  closed form for the unbiased estimator.
- RBF kernel matches a direct from-Gram-matrices computation.
- Edge cases: singleton dimension, zero-variance feature,
  unequal sample sizes.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.mmd.kernels import rbf_gram
from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import (
    linear_mmd_squared,
    rbf_mmd_squared,
    unbiased_mmd_squared_from_grams,
)
from gcpsig.paths.signature import LOCKED_PHI_C_GRID


def _unbiased_linear_mmd_brute(
    X: npt.NDArray[np.floating[Any]],
    Y: npt.NDArray[np.floating[Any]],
) -> float:
    """Direct double-loop implementation, used as a reference."""
    n, m = int(X.shape[0]), int(Y.shape[0])
    sxx = 0.0
    for i in range(n):
        for j in range(n):
            if i != j:
                sxx += float(X[i] @ X[j])
    syy = 0.0
    for i in range(m):
        for j in range(m):
            if i != j:
                syy += float(Y[i] @ Y[j])
    sxy = 0.0
    for i in range(n):
        for j in range(m):
            sxy += float(X[i] @ Y[j])
    return sxx / (n * (n - 1)) + syy / (m * (m - 1)) - 2.0 * sxy / (n * m)


class TestLinearMmdSquared:
    def test_matches_brute_force(self) -> None:
        rng = np.random.default_rng(10)
        X = rng.normal(size=(6, 3))
        Y = rng.normal(loc=0.5, size=(5, 3))
        expected = _unbiased_linear_mmd_brute(X, Y)
        got = linear_mmd_squared(X, Y)
        assert got == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_unbiased_under_null(self) -> None:
        # Average of MMD²_u over many same-distribution pairs ≈ 0.
        rng = np.random.default_rng(11)
        n_pairs = 400
        vals = np.empty(n_pairs)
        for k in range(n_pairs):
            X = rng.normal(size=(20, 4))
            Y = rng.normal(size=(20, 4))
            vals[k] = linear_mmd_squared(X, Y)
        # SE of the mean is well below 0.05; mean should be near 0.
        assert abs(vals.mean()) < 0.05

    def test_positive_under_strong_signal(self) -> None:
        rng = np.random.default_rng(12)
        X = rng.normal(loc=0.0, size=(40, 4))
        Y = rng.normal(loc=2.0, size=(40, 4))
        # Population MMD² with linear kernel is ‖0 − μ_Y‖² = 4·4 = 16
        # in d=4 with shift 2. The unbiased estimator should be ≫ 0.
        assert linear_mmd_squared(X, Y) > 5.0

    def test_can_be_negative_under_null(self) -> None:
        # Unbiased estimator of a non-negative quantity → negative
        # values are valid and expected in finite samples; this
        # documents that the API does not clip.
        rng = np.random.default_rng(13)
        seen_negative = False
        for _ in range(50):
            X = rng.normal(size=(15, 2))
            Y = rng.normal(size=(15, 2))
            if linear_mmd_squared(X, Y) < 0:
                seen_negative = True
                break
        assert seen_negative

    def test_rejects_small_samples(self) -> None:
        X = np.zeros((1, 3))
        Y = np.zeros((5, 3))
        with pytest.raises(ValueError, match="n ≥ 2 and m ≥ 2"):
            linear_mmd_squared(X, Y)

    def test_rejects_a_small_second_sample_too(self) -> None:
        """The ``m < 2`` half of the same guard, which the test above cannot reach.

        Measured 2026-08-27, with `__pycache__` cleared between runs: with this test
        removed, mutating the guard to ``n < 2 or m < 1`` passes all 25 remaining tests.
        Only the ``n`` half was exercised, by a fixture that happens to put the small sample
        first. With the ``m`` half dead, ``m = 1`` divides by ``m(m-1) = 0``.

        The cache note is not incidental — the first run of this measurement reported both
        halves untested, which was an artefact of a stale ``.pyc``; see
        ``docs/testing_instructions.md`` §6.
        """
        with pytest.raises(ValueError, match="n ≥ 2 and m ≥ 2"):
            linear_mmd_squared(np.zeros((5, 3)), np.zeros((1, 3)))

    def test_a_non_square_gram_block_is_rejected(self) -> None:
        """`_off_diagonal_sum`'s squareness guard, through its public caller (§2.5).

        Three mutants made that guard unable to fire (``shape[0] != shape[0]``,
        ``shape[1] != shape[1]``, ``shape[-1] != shape[1]``) and all three survived, because
        every fixture built its Grams from `linear_gram(X, X)` and so was square by
        construction. `unbiased_mmd_squared_from_grams` exists precisely so callers can
        supply their own blocks — Test B's max-statistic permutation reuses a level Gram —
        so a caller-supplied non-square block is the reachable case. With the guard dead,
        ``np.trace`` happily sums the main diagonal of a rectangle and the estimator returns
        a number rather than raising.
        """
        with pytest.raises(ValueError, match="must be square"):
            unbiased_mmd_squared_from_grams(np.ones((3, 4)), np.ones((3, 3)), np.ones((3, 3)))

    def test_a_non_square_second_gram_block_is_rejected_too(self) -> None:
        """The ``K_yy`` side of the same guard — symmetric, and separately reachable.

        The 2026-08-27 review first adjudicated the ``shape[0]`` reads on both blocks as
        *equivalent mutants* — "the matrix is already proven square, so ``shape[0]`` and
        ``shape[1]`` cannot differ" — and that was **wrong**. Squareness is proven by
        `_off_diagonal_sum`, which runs *after* both shapes are read, so a non-square block
        reaches those lines. The ``K_xx`` test above killed its pair immediately, which is
        what showed the adjudication was wrong; this test closes the ``K_yy`` half.
        """
        with pytest.raises(ValueError, match="must be square"):
            unbiased_mmd_squared_from_grams(np.ones((3, 3)), np.ones((3, 4)), np.ones((3, 3)))

    def test_rejects_dimension_mismatch(self) -> None:
        X = np.zeros((5, 3))
        Y = np.zeros((5, 4))
        with pytest.raises(ValueError, match="share feature dimension"):
            linear_mmd_squared(X, Y)

    def test_unequal_sample_sizes(self) -> None:
        rng = np.random.default_rng(14)
        X = rng.normal(size=(7, 3))
        Y = rng.normal(size=(13, 3))
        # Just verify it runs and matches the brute-force.
        expected = _unbiased_linear_mmd_brute(X, Y)
        assert linear_mmd_squared(X, Y) == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_singleton_feature_dimension(self) -> None:
        X = np.array([[1.0], [2.0], [3.0], [4.0]])
        Y = np.array([[5.0], [6.0], [7.0], [8.0]])
        expected = _unbiased_linear_mmd_brute(X, Y)
        assert linear_mmd_squared(X, Y) == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_zero_variance_feature_handled(self) -> None:
        # A constant column adds the same constant to every inner
        # product, which shifts both ``sum_xx``/``n(n-1)`` and
        # the cross term by the same amount; the MMD² is invariant.
        rng = np.random.default_rng(15)
        Xv = rng.normal(size=(20, 3))
        Yv = rng.normal(size=(20, 3))
        const = np.full((20, 1), 7.0)
        Xc = np.hstack([Xv, const])
        Yc = np.hstack([Yv, const])
        v_plain = linear_mmd_squared(Xv, Yv)
        v_with_const = linear_mmd_squared(Xc, Yc)
        # Adding a shared constant column shifts inner products by
        # a constant ``c²``; the unbiased estimator subtracts it
        # exactly through the cross term, so values match.
        assert v_with_const == pytest.approx(v_plain, abs=1e-10)


class TestNoCancellationAtProductionScale:
    """Guard the *premise* of the cancellation disclosure, not its conclusion.

    `unbiased_mmd_squared_from_grams` forms `term_xx + term_yy - term_xy`, which loses
    precision when the features carry a common offset μ: all three terms are O(‖μ‖²) while
    the answer is O(‖μx−μy‖²). The site is disclosed rather than changed, because the
    production regime sits five orders of magnitude below where it matters — real §5.1
    features measure ‖S‖ ≈ 9–13.

    That disclosure rests entirely on the feature scale, which is not a law of nature: a
    change to the normalisation, a dropped standardisation, or an un-centred Study-2 feature
    map would move it. So the test asserts the *premise*. If it starts failing, the right
    response is not to widen the tolerance — it is to apply pooled centring, which is exact
    in ℝ and measured at ~3e-15 relative error regardless of offset.

    Found by `/code-review xhigh` 2026-08-27, which correctly identified this as a second
    cancellation site distinct from the one `docs/optimization_ledger.md` catalogues.
    """

    @staticmethod
    def _pooled_centred(X: npt.NDArray[np.float64], Y: npt.NDArray[np.float64]) -> float:
        """Same value in exact arithmetic — linear MMD²_u is translation-invariant."""
        pooled = np.vstack([X, Y]).mean(axis=0)
        return linear_mmd_squared(X - pooled, Y - pooled)

    def test_agreement_at_the_real_feature_scale(self) -> None:
        """At ‖μ‖ ≈ 10 the two forms must agree far better than any decision needs."""
        rng = np.random.default_rng(21)
        d, n = 200, 40
        mu = np.full(d, 10.0 / np.sqrt(d))
        X = rng.normal(size=(n, d)) * 0.05 + mu
        Y = rng.normal(size=(n, d)) * 0.05 + mu
        direct = linear_mmd_squared(X, Y)
        centred = self._pooled_centred(X, Y)
        rel = abs(direct - centred) / abs(centred)
        assert rel < 1e-8, (
            f"cancellation at production scale is {rel:.2e}, far above the ~1e-12 measured "
            "on 2026-08-27 — the feature scale has moved and pooled centring is now owed"
        )

    def test_the_production_feature_scale_is_still_small(self) -> None:
        """Read the REAL feature map, which is what the disclosure's premise is about.

        The comment in `statistic.py` promises this class "fails if the feature scale ever
        moves far enough for this to matter". Until 2026-09-01 nothing here could deliver
        that: every test synthesised its own features at a hard-coded ``10.0/sqrt(d)`` and
        imported nothing from `gcpsig.paths`, so a renormalisation that pushed the real
        ‖S‖ to 1e6 — the exact scenario named — would leave them all green. Found by the
        `review-claims` lens (C2).

        This one builds features through the actual §5.1 map and φ-weights them at the
        locked c = 0.5, so the promise is kept by construction. Measured baseline:
        ‖pooled mean‖ = 1.70 (`docs/phase2_diagnostics.md` 2026-09-01). The bound is set
        four orders above that and two below the ‖μ‖ = 1e6 at which the p-value flips —
        wide enough not to be noise-sensitive, tight enough to fire long before the
        cancellation bites.
        """
        from gcpsig.controls.synthetic import BinomialNullGenerator
        from gcpsig.paths.features import (
            SUBPATH_TAU_HEADLINE,
            phi_weight_levels,
            subpath_expected_signature,
        )

        gen = BinomialNullGenerator()
        rows = []
        for seed in range(8):
            z = np.asarray(gen.generate(n_seconds=900, n_eggs=30, seed=seed), dtype=float)
            net = (z.sum(axis=1) - 30 * 100.0) / np.sqrt(30 * 50.0)
            rows.append(subpath_expected_signature(net, tau=SUBPATH_TAU_HEADLINE, depth=5))
        weighted = np.hstack(
            [
                np.asarray(a)
                for a in phi_weight_levels(np.vstack(rows), c=0.5, n_channels=4, depth=5)
            ]
        )
        pooled = float(np.linalg.norm(weighted.mean(axis=0)))
        assert pooled < 1e4, (
            f"the production feature scale has moved: ‖pooled mean‖ = {pooled:.3g}, against a "
            "2026-09-01 baseline of 1.70. The cancellation in unbiased_mmd_squared_from_grams "
            "is disclosed rather than fixed ON THE PREMISE that this stays small — pooled "
            "centring is now owed. See statistic.py and docs/phase2_diagnostics.md."
        )

    def test_the_guard_has_power(self) -> None:
        """It must be able to fail: at ‖μ‖ = 1e6 the two forms genuinely diverge.

        `docs/testing_instructions.md` §2.7 — state what the run would look like if the
        hypothesis were true. Without this, `rel < 1e-8` could be passing because the
        quantity is trivially zero rather than because the regime is safe.
        """
        rng = np.random.default_rng(22)
        d, n = 200, 40
        mu = np.full(d, 1e6 / np.sqrt(d))
        X = rng.normal(size=(n, d)) * 0.05 + mu
        Y = rng.normal(size=(n, d)) * 0.05 + mu
        rel = abs(linear_mmd_squared(X, Y) - self._pooled_centred(X, Y)) / abs(
            self._pooled_centred(X, Y)
        )
        assert rel > 1e-8, f"the comparison cannot detect cancellation at all; got {rel:.2e}"


class TestRbfMmdSquared:
    def test_matches_from_gram_matrix_path(self) -> None:
        rng = np.random.default_rng(20)
        X = rng.normal(size=(8, 3))
        Y = rng.normal(size=(8, 3))
        sigma = 1.7
        K_xx = rbf_gram(X, X, sigma)
        K_yy = rbf_gram(Y, Y, sigma)
        K_xy = rbf_gram(X, Y, sigma)
        expected = unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)
        got = rbf_mmd_squared(X, Y, sigma=sigma)
        assert got == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_default_sigma_uses_median_heuristic(self) -> None:
        # When sigma is None, the value should equal the value
        # obtained by computing the median heuristic externally and
        # passing it in explicitly.
        from gcpsig.mmd.kernels import median_heuristic_sigma

        rng = np.random.default_rng(21)
        X = rng.normal(size=(12, 4))
        Y = rng.normal(loc=0.3, size=(12, 4))
        sigma = median_heuristic_sigma(X, Y)
        v_default = rbf_mmd_squared(X, Y)
        v_explicit = rbf_mmd_squared(X, Y, sigma=sigma)
        assert v_default == pytest.approx(v_explicit, rel=1e-12, abs=1e-12)

    def test_positive_under_strong_signal(self) -> None:
        rng = np.random.default_rng(22)
        X = rng.normal(loc=0.0, size=(60, 3))
        Y = rng.normal(loc=2.0, size=(60, 3))
        v = rbf_mmd_squared(X, Y)
        # RBF MMD² is bounded in [0, 2]; for a well-separated pair
        # at default sigma it is comfortably positive.
        assert v > 0.05

    def test_rejects_nonpositive_explicit_sigma(self) -> None:
        X = np.zeros((4, 2))
        Y = np.zeros((4, 2))
        with pytest.raises(ValueError, match="sigma must be a positive"):
            rbf_mmd_squared(X, Y, sigma=0.0)


class TestLinearAndRbfQualitativeAgreement:
    def test_both_kernels_reject_strong_signal(self) -> None:
        """Run the permutation test the name promises, not just the sign of MMD².

        The body asserted only ``MMD² > 0``, which is the expected sign at *any* non-zero
        mean shift and is not a test decision. Measured 2026-09-01: at δ = 0.05 — where
        neither kernel rejects (p = 0.259 linear, 0.369 RBF) — the old assertions still
        passed, so a test named for rejection under a strong signal was green on a signal
        that is neither. `docs/testing_instructions.md` §2.1. Found by the test-vacuity lens.
        """
        rng = np.random.default_rng(30)
        X = rng.normal(loc=0.0, size=(60, 3))
        Y = rng.normal(loc=1.5, size=(60, 3))
        assert linear_mmd_squared(X, Y) > 0.0
        assert rbf_mmd_squared(X, Y) > 0.0
        p_lin = permutation_test(X, Y, linear_mmd_squared, B=999, seed=0).p_value
        p_rbf = permutation_test(X, Y, rbf_mmd_squared, B=999, seed=1).p_value
        assert p_lin < 0.01, f"linear kernel failed to reject a strong signal: p={p_lin}"
        assert p_rbf < 0.01, f"RBF kernel failed to reject a strong signal: p={p_rbf}"


class TestAldenPhiMmdEquivalence:
    r"""Our construction *is* the cited paper's φ-MMD — the reconciliation, tested.

    ``docs/pre_registration.md`` §6.1 specifies φ-scaling **at the feature
    level** (weight signature level ``n`` by ``c^n``) followed by a vanilla
    unbiased MMD on the weighted vector. Alden, Horvath & Issa (2025) §2.4 / §3
    instead define the φ-MMD as a level-*additive* sum of weighted
    contributions, ``MMD²_φ = Σ_n φ(n) · Γ_n``. These are different formulas,
    and ``docs/phase3_diagnostics.md`` §"φ-MMD vs. linear-kernel-on-φ-features"
    reconciles them in prose: for the **linear kernel** they coincide when
    ``φ(n) = c^{2n}``, because the inner product squares the feature weight.

    That reconciliation is what licenses citing Alden for a construction we do
    not implement literally, and it was argued rather than checked. Nothing
    tested it: ``TestPhiScaling`` pins the feature weight as ``c^n`` and
    ``TestAlgebraicIdentity`` pins ``Σ_n MMD²_(n) = MMD²_total``, but additivity
    holds for *any* self-consistent weighting, so both would survive a coherent
    misreading of the paper. This computes Alden's side of the identity
    independently — per-level unbiased MMD² on **raw** level blocks, weighted by
    ``c^{2n}`` — and requires it to equal ours to float precision.

    **What it does not establish:** that ``c^n`` is the right feature weight
    (that is ``TestPhiScaling``'s job, against the pre-registration), nor
    anything about the RBF kernel, where the two formulations genuinely differ
    and the pre-registration takes ours. The headline test is the linear-kernel
    one, which is exactly where the equivalence holds.

    References
    ----------
    Alden, Horvath, Issa (2025), arXiv:2506.01718, §2.4, §3.
    """

    @staticmethod
    def _raw_level_blocks(
        rng: np.random.Generator, *, n_rows: int, n_channels: int, depth: int
    ) -> list[npt.NDArray[np.float64]]:
        """Raw (unweighted) per-level feature blocks, level n having ``d^n`` columns."""
        return [rng.normal(size=(n_rows, n_channels**n)) for n in range(1, depth + 1)]

    # Imported, not transcribed. The literal list here read [0.25, 0.5, 1.0, 1.5, 3.0] until
    # 2026-09-01 while claiming to be "the locked φ grid" — c = 2.0 was never exercised, and
    # nothing held the comment to account. This project has a track record with exactly that:
    # a stale hand-copy of this grid survived a month in CLAUDE.md, and Study 2 once copied
    # superseded values from it and "failed confidently, not loudly". Found by the
    # test-vacuity lens; the constant is now the single source.
    @pytest.mark.parametrize("c", LOCKED_PHI_C_GRID)
    @pytest.mark.parametrize("depth", [4, 5])
    def test_linear_mmd_on_phi_features_equals_level_additive_phi_mmd(
        self, c: float, depth: int
    ) -> None:
        rng = np.random.default_rng(20 + depth)
        n_channels = 2  # small, so depth 5 stays cheap; the identity is dimension-free
        x_levels = self._raw_level_blocks(rng, n_rows=9, n_channels=n_channels, depth=depth)
        y_levels = self._raw_level_blocks(rng, n_rows=7, n_channels=n_channels, depth=depth)

        # Ours: concatenate raw levels, weight level n by c^n, one vanilla MMD.
        X = np.hstack([blk * (c**n) for n, blk in enumerate(x_levels, start=1)])
        Y = np.hstack([blk * (c**n) for n, blk in enumerate(y_levels, start=1)])
        ours = linear_mmd_squared(X, Y)

        # Alden's: per-level MMD² on the *raw* blocks, weighted by phi(n) = c^{2n}.
        theirs = sum(
            (c ** (2 * n)) * linear_mmd_squared(xb, yb)
            for n, (xb, yb) in enumerate(zip(x_levels, y_levels, strict=True), start=1)
        )

        scale = max(abs(ours), abs(theirs), 1e-12)
        assert abs(ours - theirs) / scale < 1e-10, (
            f"feature-level c^n and level-additive phi(n)=c^{{2n}} disagree at "
            f"c={c}, depth={depth}: {ours} vs {theirs}"
        )

    def test_the_squaring_is_load_bearing(self) -> None:
        """``φ(n) = c^n`` (unsquared) must *not* reproduce our statistic.

        Without this the test above would pass for the wrong reason if the
        exponent relation were a no-op — it is only informative at ``c != 1``,
        and this states that directly.
        """
        rng = np.random.default_rng(77)
        depth, n_channels, c = 4, 2, 0.5
        x_levels = self._raw_level_blocks(rng, n_rows=9, n_channels=n_channels, depth=depth)
        y_levels = self._raw_level_blocks(rng, n_rows=7, n_channels=n_channels, depth=depth)
        X = np.hstack([blk * (c**n) for n, blk in enumerate(x_levels, start=1)])
        Y = np.hstack([blk * (c**n) for n, blk in enumerate(y_levels, start=1)])
        ours = linear_mmd_squared(X, Y)
        unsquared = sum(
            (c**n) * linear_mmd_squared(xb, yb)
            for n, (xb, yb) in enumerate(zip(x_levels, y_levels, strict=True), start=1)
        )
        assert abs(ours - unsquared) / max(abs(ours), abs(unsquared)) > 1e-3
