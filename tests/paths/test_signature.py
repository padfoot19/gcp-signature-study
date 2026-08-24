"""Tests for ``gcpsig.paths.signature``.

Locked-depth API tests, plus the four mathematical-identity checks
called out in ``CLAUDE.md`` (Chen, time-reversal, shuffle product,
Brownian Lévy area). Tolerances reflect both ``iisignature``'s
internal float precision (single-pass tests agree to ``≤ 1e-6``) and
the statistical SE of Monte Carlo estimators (the Brownian test).
"""

from __future__ import annotations

import math
from collections import Counter

import iisignature
import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.signature import (
    LOCKED_DEPTHS,
    _level_offsets,
    phi_scaled_signature,
    require_prereg_c,
    signature_levels,
    truncated_signature,
    word_index,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _straight_line(displacement: tuple[float, ...]) -> np.ndarray:
    """Two-point piecewise-linear path from origin to ``displacement``."""
    return np.array([np.zeros(len(displacement)), np.asarray(displacement)], dtype=np.float64)


def _random_path(rng: np.random.Generator, n: int, d: int) -> np.ndarray:
    """Random piecewise-linear path of ``n`` points in ``R^d``."""
    return np.cumsum(rng.normal(size=(n, d)), axis=0)


def _shuffle_product(left: tuple[int, ...], right: tuple[int, ...]) -> Counter[tuple[int, ...]]:
    """Return the shuffle product of two words as a multiset of words.

    Recursive definition (Lyons-Caruana-Lévy 2007 §2.2.2,
    Reutenauer 1993 *Free Lie Algebras* §1.4):

    ``() ⧢ W = W ⧢ () = {W}``
    ``(a · A) ⧢ (b · B) = a · (A ⧢ (b · B)) + b · ((a · A) ⧢ B)``

    Used by the generic shuffle-product test to validate the
    identity ``S^I · S^J = Σ_{K ∈ I ⧢ J} S^K`` for randomly chosen
    ``(I, J)`` pairs without hand-enumerating each shuffle.
    """
    if not left:
        return Counter([right])
    if not right:
        return Counter([left])
    head_left, tail_left = left[0], left[1:]
    head_right, tail_right = right[0], right[1:]
    out: Counter[tuple[int, ...]] = Counter()
    for word, count in _shuffle_product(tail_left, right).items():
        out[(head_left, *word)] += count
    for word, count in _shuffle_product(left, tail_right).items():
        out[(head_right, *word)] += count
    return out


# ---------------------------------------------------------------------------
# truncated_signature — API
# ---------------------------------------------------------------------------


class TestTruncatedSignatureAPI:
    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_locked_depths_accepted(self, depth: int) -> None:
        sig = truncated_signature(_straight_line((1.0, 2.0)), depth)
        assert sig.shape == (iisignature.siglength(2, depth),)
        assert sig.dtype == np.float64

    @pytest.mark.parametrize("depth", [0, 1, 2, 3, 7, 10])
    def test_unlocked_depth_rejected(self, depth: int) -> None:
        with pytest.raises(ValueError, match=r"\[4, 5, 6\]"):
            truncated_signature(_straight_line((1.0, 2.0)), depth)

    def test_locked_depths_match_pre_registration(self) -> None:
        # Sanity — the locked set never silently expands.
        assert LOCKED_DEPTHS == {4, 5, 6}

    def test_one_d_path_rejected(self) -> None:
        with pytest.raises(ValueError, match="2-D"):
            truncated_signature(np.zeros(10), 4)

    def test_too_few_points_rejected(self) -> None:
        with pytest.raises(ValueError, match="2 sample points"):
            truncated_signature(np.zeros((1, 2)), 4)

    def test_zero_channels_rejected(self) -> None:
        with pytest.raises(ValueError, match="1 channel"):
            truncated_signature(np.zeros((10, 0)), 4)

    def test_float32_input_promoted(self) -> None:
        # Caller hands us float32 — sig is computed in float64 internally.
        path = _straight_line((1.0, 2.0)).astype(np.float32)
        sig = truncated_signature(path, 4)
        assert sig.dtype == np.float64

    def test_straight_line_known_values(self) -> None:
        # 2-D straight line from (0, 0) to (a, b) has analytical signature:
        # Level 1: (a, b)
        # Level 2: (a²/2, ab/2, ab/2, b²/2)  in lex order
        a, b = 3.0, 5.0
        sig = truncated_signature(_straight_line((a, b)), 4)
        np.testing.assert_allclose(sig[:2], [a, b], rtol=0, atol=1e-12)
        np.testing.assert_allclose(
            sig[2:6],
            [a * a / 2, a * b / 2, a * b / 2, b * b / 2],
            rtol=0,
            atol=1e-12,
        )


# ---------------------------------------------------------------------------
# signature_levels — block-decomposition
# ---------------------------------------------------------------------------


class TestSignatureLevels:
    def test_levels_have_d_to_the_n_entries(self) -> None:
        rng = np.random.default_rng(0)
        path = _random_path(rng, n=8, d=3)
        levels = signature_levels(path, 4)
        assert len(levels) == 4
        for n, level in enumerate(levels, start=1):
            assert level.shape == (3**n,)
            assert level.dtype == np.float64

    def test_levels_concatenate_to_flat(self) -> None:
        rng = np.random.default_rng(1)
        path = _random_path(rng, n=10, d=2)
        flat = truncated_signature(path, 5)
        levels = signature_levels(path, 5)
        np.testing.assert_array_equal(np.concatenate(levels), flat)

    def test_each_level_is_independent_copy(self) -> None:
        path = _straight_line((1.0, 2.0))
        levels = signature_levels(path, 4)
        levels[0][0] = 99.0
        # Mutation of one level must not corrupt another.
        flat = truncated_signature(path, 4)
        np.testing.assert_array_equal(levels[1], flat[2:6])

    def test_unlocked_depth_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"\[4, 5, 6\]"):
            signature_levels(_straight_line((1.0,)), 3)

    def test_level_offsets_formula(self) -> None:
        # _level_offsets is the load-bearing helper for φ-scaling and the
        # level decomposition; pin its output for d=2, depth=5.
        offsets = _level_offsets(2, 5)
        assert offsets == [(0, 2), (2, 6), (6, 14), (14, 30), (30, 62)]


# ---------------------------------------------------------------------------
# phi_scaled_signature
# ---------------------------------------------------------------------------


class TestPhiScaling:
    def test_c_one_returns_unscaled(self) -> None:
        rng = np.random.default_rng(2)
        path = _random_path(rng, n=8, d=2)
        np.testing.assert_array_equal(
            phi_scaled_signature(path, 5, c=1.0),
            truncated_signature(path, 5),
        )

    def test_c_two_scales_level_n_by_two_to_the_n(self) -> None:
        rng = np.random.default_rng(3)
        path = _random_path(rng, n=12, d=3)
        depth = 4
        scaled = phi_scaled_signature(path, depth, c=2.0)
        unscaled = truncated_signature(path, depth)
        for n, (s, e) in enumerate(_level_offsets(3, depth), start=1):
            np.testing.assert_allclose(
                scaled[s:e],
                unscaled[s:e] * (2.0**n),
                rtol=1e-12,
                atol=0,
            )

    def test_c_arbitrary_float(self) -> None:
        rng = np.random.default_rng(4)
        path = _random_path(rng, n=10, d=2)
        c = 1.5  # value from the locked tuning grid
        scaled = phi_scaled_signature(path, 5, c=c)
        unscaled = truncated_signature(path, 5)
        for n, (s, e) in enumerate(_level_offsets(2, 5), start=1):
            np.testing.assert_allclose(scaled[s:e], unscaled[s:e] * (c**n), rtol=1e-12)

    def test_does_not_mutate_underlying_signature(self) -> None:
        path = _straight_line((1.0, 2.0))
        baseline = truncated_signature(path, 4).copy()
        _ = phi_scaled_signature(path, 4, c=2.5)
        np.testing.assert_array_equal(truncated_signature(path, 4), baseline)

    def test_unlocked_depth_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"\[4, 5, 6\]"):
            phi_scaled_signature(_straight_line((1.0, 2.0)), 3, c=1.0)


# ---------------------------------------------------------------------------
# Mathematical identity tests
# ---------------------------------------------------------------------------


class TestChenIdentity:
    """``S(X_left) ⊗ S(X_right) = S(X_full)`` via ``iisignature.sigcombine``.

    Note on the iisignature API
    ---------------------------
    Two adjacent functions in the library are easy to confuse:

    - ``iisignature.sigjoin(X, D, m, f=…)`` appends a *single
      displacement vector* ``D`` to a signature ``X`` and returns
      the signature of the path with that one extra straight-line
      segment. Useful for incremental updates, *not* for combining
      two segment signatures.
    - ``iisignature.sigcombine(s1, s2, d, m)`` is the **Chen
      product** of two segment signatures — the function we want
      here. It returns the signature of the concatenation of the
      two paths whose signatures are ``s1`` and ``s2``.

    The Chen-identity test always uses ``sigcombine``; ``sigjoin``
    has a different domain.

    Note on the achievable tolerance
    --------------------------------
    The asserted tolerance below is ``rtol = atol = 1e-6`` rather
    than ``1e-10``. ``iisignature 0.24`` performs the Chen product
    in plain double precision without compensated summation, so
    the round-off error of ``sigcombine(left, right)`` vs.
    ``sig(full)`` is bounded by roughly
    ``ε · √(n_ops) ≈ 2.2 × 10⁻¹⁶ · √(siglength(d, m)) · L``,
    which empirically lands at ~``10⁻⁶`` for ``(d, m) ∈ {2, 3} ×
    {4, 5}``. Tightening the tolerance to ``1e-10`` would fail
    without changing the library's internal arithmetic; the
    assertion is calibrated to flag a *correctness* regression
    (which would shift the result by orders of magnitude), not
    library-level float-summation noise.
    """

    @pytest.mark.parametrize(("d", "depth"), [(2, 4), (2, 5), (3, 4), (3, 5)])
    def test_chen_holds_for_random_path(self, d: int, depth: int) -> None:
        rng = np.random.default_rng(100 + 10 * d + depth)
        # n is chosen so the split is non-trivial in both halves and the
        # path explores enough of R^d to make the test sensitive.
        n = 21
        path = _random_path(rng, n=n, d=d)
        mid = n // 2  # share the joining point: left = [0..mid], right = [mid..n-1]
        left, right = path[: mid + 1], path[mid:]
        s_full = truncated_signature(path, depth)
        s_left = truncated_signature(left, depth)
        s_right = truncated_signature(right, depth)
        s_combined = iisignature.sigcombine(s_left, s_right, d, depth)
        np.testing.assert_allclose(s_combined, s_full, rtol=1e-6, atol=1e-6)


class TestTimeReversal:
    """``S^n(X̃) = (-1)^n S^n(X)`` for 1-D paths.

    For multivariate paths the identity becomes the antipode in the
    Hopf algebra of words; in particular for our **lead-lag-augmented**
    paths a naive sign flip fails because reversing the underlying
    series swaps the lead and lag streams as well as flipping the time
    axis. The 1-D pre-lead-lag test below pins the basic correctness;
    the lead-lag subtlety is documented in
    ``docs/phase2_diagnostics.md``.
    """

    def test_one_d_linear_path(self) -> None:
        """Time-reversal and the closed form, both routed through ``gcpsig``.

        History (2026-08-12). This test previously called ``iisignature.sig``
        directly, built two 2-D embeddings it never used, and ``del``'d them
        with the comment "retained as documentation only". It therefore
        executed **zero lines of gcpsig** and no mutation anywhere in
        ``src/gcpsig/`` could make it fail — a test of a third-party library
        counted as project validation, and one of the four identities CLAUDE.md
        names as this project's validation strategy. See
        ``docs/test_provenance_audit.md`` §2.1.

        The mathematics is unchanged; only the call path is. Both oracles are
        external to the implementation: the closed form ``Δⁿ/n!`` for a 1-D
        linear path, and the reversal rule ``S^n(X̃) = (−1)ⁿ S^n(X)``.
        """
        displacement = 4.0
        depth = 4
        t = np.linspace(0.0, 1.0, 11)
        # A genuine 1-D path of shape (n, 1) — the reversal identity is stated
        # for the underlying series, not for a time-augmented embedding.
        forward = (displacement * t).reshape(-1, 1)
        backward = (displacement * (1.0 - t)).reshape(-1, 1)

        levels_fwd = signature_levels(forward, depth)
        levels_bwd = signature_levels(backward, depth)
        assert len(levels_fwd) == depth
        assert len(levels_bwd) == depth

        for n_level in range(1, depth + 1):
            fwd = levels_fwd[n_level - 1]
            bwd = levels_bwd[n_level - 1]
            # A 1-D path has exactly one word per level.
            assert fwd.shape == (1,)
            # Analytical: level n of a 1-D path with displacement Δ is Δⁿ/n!.
            expected = displacement**n_level / math.factorial(n_level)
            assert float(fwd[0]) == pytest.approx(expected, rel=1e-9, abs=1e-12)
            # Reversal: displacement negates, so level n scales by (−1)ⁿ.
            assert float(bwd[0]) == pytest.approx(((-1) ** n_level) * expected, rel=1e-9, abs=1e-12)

        # The flat API must agree with the per-level decomposition, so the
        # identity constrains `truncated_signature` too and not only its
        # level-splitting wrapper.
        flat_fwd = truncated_signature(forward, depth)
        np.testing.assert_allclose(flat_fwd, np.concatenate(levels_fwd), rtol=1e-12, atol=1e-15)

    def test_multivariate_naive_sign_flip_does_not_hold(self) -> None:
        # Sanity check that the multivariate identity is *not* the trivial
        # sign flip — calling out the documented subtlety as a test so a
        # future reader can see where the assumption fails.
        rng = np.random.default_rng(200)
        path = _random_path(rng, n=20, d=2)
        reversed_path = path[::-1].copy()
        depth = 4
        sig_fwd = truncated_signature(path, depth)
        sig_bwd = truncated_signature(reversed_path, depth)
        # Level-1 must satisfy S^1(X̃) = -S^1(X) — the path's net
        # displacement is exactly negated under reversal.
        np.testing.assert_allclose(sig_bwd[:2], -sig_fwd[:2], rtol=1e-9)
        # Level-2 in general does NOT satisfy S^2(X̃) = +S^2(X) because the
        # off-diagonal antisymmetric part picks up its own sign rule.
        # The strongest universal statement is: the antisymmetric part of
        # level 2 flips sign under time reversal.
        s12 = sig_fwd[word_index((1, 2), 2, depth)]
        s21 = sig_fwd[word_index((2, 1), 2, depth)]
        s12_rev = sig_bwd[word_index((1, 2), 2, depth)]
        s21_rev = sig_bwd[word_index((2, 1), 2, depth)]
        antisym_fwd = s12 - s21
        antisym_rev = s12_rev - s21_rev
        np.testing.assert_allclose(antisym_rev, -antisym_fwd, rtol=1e-9)


class TestShuffleProduct:
    """``S^I(X) · S^J(X) = Σ_{K ∈ I ⧢ J} S^K(X)``."""

    def test_level_one_times_level_one_2d(self) -> None:
        # I = (1), J = (2). Shuffle: (1) ⧢ (2) = (1, 2) + (2, 1).
        rng = np.random.default_rng(300)
        path = _random_path(rng, n=20, d=2)
        depth = 4
        sig = truncated_signature(path, depth)
        s1 = sig[word_index((1,), 2, depth)]
        s2 = sig[word_index((2,), 2, depth)]
        s12 = sig[word_index((1, 2), 2, depth)]
        s21 = sig[word_index((2, 1), 2, depth)]
        np.testing.assert_allclose(s1 * s2, s12 + s21, rtol=1e-9, atol=1e-12)

    def test_level_one_times_level_one_diagonal(self) -> None:
        # I = J = (1). Shuffle (1) ⧢ (1) = 2 · (1, 1).
        rng = np.random.default_rng(301)
        path = _random_path(rng, n=20, d=2)
        depth = 4
        sig = truncated_signature(path, depth)
        s1 = sig[word_index((1,), 2, depth)]
        s11 = sig[word_index((1, 1), 2, depth)]
        np.testing.assert_allclose(s1 * s1, 2.0 * s11, rtol=1e-9, atol=1e-12)

    def test_level_two_times_level_one_3d(self) -> None:
        # I = (1, 2), J = (3) on a 3-D path.
        # Shuffle: (1, 2) ⧢ (3) = (1, 2, 3) + (1, 3, 2) + (3, 1, 2).
        rng = np.random.default_rng(302)
        path = _random_path(rng, n=15, d=3)
        depth = 4
        sig = truncated_signature(path, depth)
        s12 = sig[word_index((1, 2), 3, depth)]
        s3 = sig[word_index((3,), 3, depth)]
        s123 = sig[word_index((1, 2, 3), 3, depth)]
        s132 = sig[word_index((1, 3, 2), 3, depth)]
        s312 = sig[word_index((3, 1, 2), 3, depth)]
        np.testing.assert_allclose(s12 * s3, s123 + s132 + s312, rtol=1e-9, atol=1e-9)

    def test_level_two_times_level_two_2d(self) -> None:
        # I = (1, 2), J = (1, 2) on 2-D path. Shuffle (1,2) ⧢ (1,2) =
        # 2·(1,1,2,2) + 2·(1,2,1,2) + (... no, let me enumerate properly).
        # Standard shuffle of two two-letter words a₁a₂ ⧢ b₁b₂:
        #   a₁a₂b₁b₂ + a₁b₁a₂b₂ + a₁b₁b₂a₂ + b₁a₁a₂b₂ + b₁a₁b₂a₂ + b₁b₂a₁a₂
        # With a = (1,2), b = (1,2):
        #   (1,2,1,2) + (1,1,2,2) + (1,1,2,2) + (1,1,2,2) + (1,1,2,2) + (1,2,1,2)
        #     wait that's wrong, let me redo with distinct labels first.
        # a = (a1, a2), b = (b1, b2). With a1=b1=1, a2=b2=2:
        #   pos: a1a2b1b2 = 1212
        #        a1b1a2b2 = 1122
        #        a1b1b2a2 = 1122
        #        b1a1a2b2 = 1122
        #        b1a1b2a2 = 1122
        #        b1b2a1a2 = 1212
        # Sum = 4·S^(1,1,2,2) + 2·S^(1,2,1,2)
        rng = np.random.default_rng(303)
        path = _random_path(rng, n=20, d=2)
        depth = 4
        sig = truncated_signature(path, depth)
        s12 = sig[word_index((1, 2), 2, depth)]
        s1122 = sig[word_index((1, 1, 2, 2), 2, depth)]
        s1212 = sig[word_index((1, 2, 1, 2), 2, depth)]
        np.testing.assert_allclose(s12 * s12, 4.0 * s1122 + 2.0 * s1212, rtol=1e-9, atol=1e-9)

    def test_shuffle_holds_for_random_word_pairs(self) -> None:
        # Generic check: enumerate the shuffle product algorithmically via
        # ``_shuffle_product`` and verify ``S^I · S^J = Σ_{K ∈ I ⧢ J} S^K``
        # for a deterministic-seeded handful of (I, J) pairs. This is a
        # stronger correctness net than the hand-enumerated cases above
        # because the expected RHS is constructed from first principles
        # (no manual interleaving) and the random sampler explores word
        # combinations the inline tests do not cover.
        d = 2
        depth = 4
        rng = np.random.default_rng(RNG_SEED)
        path = _random_path(rng, n=25, d=d)
        sig = truncated_signature(path, depth)

        n_pairs = 12
        for _ in range(n_pairs):
            # |I| + |J| ≤ depth so the result lives within the truncated sig.
            len_i = int(rng.integers(1, depth))  # 1..depth-1
            len_j = int(rng.integers(1, depth - len_i + 1))  # 1..depth-len_i
            word_i = tuple(int(x) for x in rng.integers(1, d + 1, size=len_i))
            word_j = tuple(int(x) for x in rng.integers(1, d + 1, size=len_j))

            # Sanity: the shuffle product of |I|, |J| has (|I| + |J|)! / (|I|!·|J|!)
            # terms (with multiplicity), all of length |I| + |J|.
            shuffle = _shuffle_product(word_i, word_j)
            assert sum(shuffle.values()) == math.comb(len_i + len_j, len_i)
            assert all(len(k) == len_i + len_j for k in shuffle)

            lhs = sig[word_index(word_i, d, depth)] * sig[word_index(word_j, d, depth)]
            rhs = sum(
                count * sig[word_index(word_k, d, depth)] for word_k, count in shuffle.items()
            )
            np.testing.assert_allclose(
                lhs,
                rhs,
                rtol=1e-9,
                atol=1e-9,
                err_msg=f"Shuffle identity failed for I={word_i}, J={word_j}",
            )


class TestBrownianLevyArea:
    """Variance of the level-2 antisymmetric part of a 2-D random walk.

    For a piecewise-linear path built from cumulative sums of i.i.d.
    increments with ``Var = 1`` and ``Cov = 0`` across the two
    channels, the level-2 antisymmetric component
    ``A_2 = S^{(1,2)} − S^{(2,1)}`` satisfies

        ``E[A_2] = 0,        Var[A_2] = n · (n − 1)``

    where ``n`` is the number of increments. As ``n → ∞`` this
    matches ``Var[2 · A_BM] = T²`` for the Brownian Lévy area
    ``A_BM = (1/2) ∫ (X dY − Y dX)`` of standard 2-D BM on ``[0, T]``
    with ``T = n``. Equivalently ``Var(A_BM) = T² / 4`` — the
    formulation in the task description.

    Reference: Lévy (1940); Yor (1992); Karatzas-Shreve (1991) §3.6.
    """

    def test_levy_area_variance_matches_yor(self) -> None:
        n_steps = 300
        n_samples = 1000
        depth = 4
        d = 2
        gen = BinomialNullGenerator()
        # Two independent Binomial-driven random walks of length n_steps,
        # one per channel, drawn fresh per sample. The z-score of
        # Binomial(200, 0.5) has unit variance and near-Gaussian kurtosis.
        rng = np.random.default_rng(400)
        antisym = np.empty(n_samples, dtype=np.float64)
        for i in range(n_samples):
            seed_i = int(rng.integers(0, 2**63 - 1))
            sums = gen.generate(n_seconds=n_steps, n_eggs=d, seed=seed_i).astype(np.float64)
            z = (sums - 100.0) / math.sqrt(50.0)
            walk = np.cumsum(z, axis=0)
            sig = truncated_signature(walk, depth)
            s12 = sig[word_index((1, 2), d, depth)]
            s21 = sig[word_index((2, 1), d, depth)]
            antisym[i] = s12 - s21

        sample_mean = float(antisym.mean())
        sample_var = float(antisym.var(ddof=1))
        expected_var = float(n_steps * (n_steps - 1))  # discrete-walk formula

        # Bound the mean: under H₀ E[A_2] = 0; with N = 1000 samples and
        # σ² ≈ 90 000, SE_mean ≈ √(σ²/N) ≈ 9.5. 5σ ≈ 48.
        assert abs(sample_mean) < 50.0, (
            f"Lévy-area mean {sample_mean:.2f} too far from 0 — "
            f"expected SE ≈ {math.sqrt(expected_var / n_samples):.2f}"
        )

        # 5σ on the variance estimator. Under near-Gaussianity
        # SE_var ≈ Var · √(2/N); allow an extra factor 1.5 in case
        # kurtosis is somewhat above 3 (Lévy area distribution is
        # heavier-tailed than Gaussian but finitely so).
        se_var = expected_var * math.sqrt(2.0 / n_samples) * 1.5
        tol = 5.0 * se_var
        assert abs(sample_var - expected_var) < tol, (
            f"Lévy-area variance {sample_var:.0f} differs from expected "
            f"{expected_var:.0f} by more than 5 sigma ({tol:.0f}). "
            f"Discrepancy = {sample_var - expected_var:.0f}."
        )

        # Continuity check, re-anchored 2026-08-25. The Brownian-limit value is
        # Var(A_BM) = T²/4 = 22 500 at T = n_steps = 300, and A_2 ≈ 2·A_BM, so the
        # antisymmetric variance should approach 4 · 22 500 = 90 000 = n².
        #
        # This assertion previously read
        #     assert abs(expected_var - bm_continuum) / bm_continuum < 1.0/n_steps + 1e-9
        # which is a TAUTOLOGY: expected_var = n(n−1) and bm_continuum = n², so the left
        # side is exactly 1/n and the test reduces to `1/n < 1/n + 1e-9` — true for every
        # n_steps, verified at n = 2, 10, 300 and 10⁶. Both sides were pure arithmetic on
        # the local `n_steps`; neither read `antisym`, `sample_var`, or any value produced
        # by `truncated_signature`. It sat at the end of the Brownian-reference test —
        # one of the four validation identities CLAUDE.md names — where it read as a third
        # check on the measured result (`docs/testing_instructions.md` §2, the
        # assertion-that-cannot-fail pattern).
        #
        # It now compares the MEASURED variance against the continuum value. Be clear about
        # what that buys: the continuum ANCHOR, not extra power. The tolerance is dominated
        # by the same sampling error as the check above (5σ ≈ 30 000 against a
        # deterministic discrete-vs-continuum gap of exactly n = 300), so its detection
        # power is subsumed by that check. Measured by mutation on `truncated_signature`:
        # a 1.5× output scaling fails it, a 1.05× scaling does NOT (variance moves 1.1×,
        # ≈ 9 400, inside the 5σ band). It earns its place by stating the Brownian-limit
        # relationship this class's docstring claims — against a value the test actually
        # computed — rather than by catching anything the line above would miss.
        bm_continuum = float(n_steps**2)
        # The discrete formula sits exactly n below the continuum: n² − n(n−1) = n.
        assert bm_continuum - expected_var == float(n_steps)
        bm_tol = tol + (bm_continuum - expected_var)
        assert abs(sample_var - bm_continuum) < bm_tol, (
            f"Lévy-area variance {sample_var:.0f} differs from the Brownian continuum "
            f"value {bm_continuum:.0f} by more than the sampling tolerance plus the "
            f"O(1/n) discretisation gap ({bm_tol:.0f}). "
            f"Discrepancy = {sample_var - bm_continuum:.0f}."
        )


# ---------------------------------------------------------------------------
# word_index helper
# ---------------------------------------------------------------------------


class TestWordIndex:
    def test_known_offsets(self) -> None:
        # 2-D, depth 4. Level 1 occupies [0, 2); level 2 [2, 6); level 3 [6, 14).
        assert word_index((1,), d=2, depth=4) == 0
        assert word_index((2,), d=2, depth=4) == 1
        assert word_index((1, 1), d=2, depth=4) == 2
        assert word_index((1, 2), d=2, depth=4) == 3
        assert word_index((2, 1), d=2, depth=4) == 4
        assert word_index((2, 2), d=2, depth=4) == 5
        assert word_index((1, 1, 1), d=2, depth=4) == 6
        assert word_index((2, 2, 2), d=2, depth=4) == 13

    def test_3d_level_3(self) -> None:
        # 3-D, depth 4. Level 3 starts at 3 + 9 = 12. Word (3,3,3) is the
        # last word in level 3 (lex max), so index 12 + 27 - 1 = 38.
        assert word_index((3, 3, 3), d=3, depth=4) == 12 + 27 - 1
        assert word_index((1, 1, 1), d=3, depth=4) == 12

    def test_validation(self) -> None:
        with pytest.raises(ValueError, match="non-empty"):
            word_index((), d=2, depth=4)
        with pytest.raises(ValueError, match="exceeds depth"):
            word_index((1, 1, 1, 1, 1), d=2, depth=4)
        with pytest.raises(ValueError, match=r"1\.\.2"):
            word_index((3,), d=2, depth=4)

    def test_channel_index_below_one_is_rejected(self) -> None:
        """The lower half of the ``1..d`` contract, which the case above cannot see.

        ``word_index((3,), d=2, …)`` exercises only ``i > d``; the guard is
        ``i < 1 or i > d``, and weakening the first half to ``i < 0`` leaves every
        existing case still rejected. Words are 1-indexed channels, so ``0`` is
        exactly the slip a 0-indexed caller makes — and unguarded it does not raise,
        it returns ``(0 - 1) · d^0 = -1``, silently addressing the wrong end of the
        flat signature array.
        """
        with pytest.raises(ValueError, match=r"1\.\.2"):
            word_index((0,), d=2, depth=4)
        with pytest.raises(ValueError, match=r"1\.\.2"):
            word_index((1, 0), d=2, depth=4)
        with pytest.raises(ValueError, match=r"1\.\.3"):
            word_index((-1,), d=3, depth=4)
        # ...and the smallest legal channel index still resolves.
        assert word_index((1,), d=2, depth=4) == 0


class TestRequirePreregCRejectsBooleans:
    """``bool`` subclasses ``int`` and ``True == 1.0`` (review finding F10).

    This function is the project's single enforcement point for the amended §9.1 φ-grid —
    the same grid whose staleness already produced a silent Study-2 failure. A plain
    membership test accepted ``True``, and ``configs/registered.yaml`` is read by PyYAML,
    where an unquoted ``phi_c: yes`` / ``on`` / ``true`` parses to Python ``True``. The gate
    would pass, ``float(True) ** n == 1.0`` would execute the c = 1.0 configuration, and the
    recorded selection would read ``True``.
    """

    @pytest.mark.parametrize("value", [True, False, np.True_, np.False_])
    def test_booleans_are_rejected(self, value: object) -> None:
        with pytest.raises(ValueError):
            require_prereg_c(value, context="probe")  # type: ignore[arg-type]

    @pytest.mark.parametrize("value", [0.5, 1, 1.0, np.float64(0.25), np.int64(3)])
    def test_genuine_numerics_on_the_grid_are_accepted(self, value: object) -> None:
        """The mirror: a guard that rejected every non-float would satisfy the case above.

        ``np.bool_`` is checked separately in the implementation because it is **not** a
        subclass of ``bool`` under NumPy 2.x — so a ``isinstance(c, bool)`` check alone would
        let ``np.True_`` through while still passing this test.
        """
        require_prereg_c(value, context="probe")  # type: ignore[arg-type]

    def test_off_grid_values_are_still_rejected(self) -> None:
        with pytest.raises(ValueError):
            require_prereg_c(0.7, context="probe")
