"""Type-I uniformity and rank-symmetry calibration of the harness.

These are the **load-bearing** calibration tests for
``gcpsig.mmd``. Without them, downstream pre-registered tests
inherit a calibration we have not verified — and the entire
analysis hinges on the permutation p-value being uniform under
the null.

Coverage:

- **Type-I K-S uniformity** (``test_type_one_p_values_uniform``):
  for ``n_pairs`` independently sampled (X, Y) pairs from the
  same Gaussian, the empirical p-values of the linear and RBF
  MMD permutation tests should be uniform on [0, 1] under
  K-S at α = 0.05.
- **Rank symmetry** (``TestRankSymmetry``): a second view of the
  same property on an independent seed tree — the rank of the
  observed statistic within the permutation distribution should be
  uniform across null pairs.

  **It is not a defence against off-by-one bugs in the p-value
  formula, and this docstring claimed it was until 2026-08-27.**
  Two defects sat behind that claim. The test recomputed
  ``(1 + n_ge) / (B + 1)`` from the returned distribution and never
  read ``res.p_value``, so no change to the reported field could
  reach it; that half is fixed and it now reads the field. But the
  claim is unachievable even so — an off-by-one shifts every
  p-value by ``1/(B + 1)`` = 0.002 at ``B = 500``, and a K-S test
  over 100 pairs cannot resolve a 0.002 shift. Seeing it this way
  would need of order 460,000 pairs. Both mutants,
  ``n_ge / (B + 1)`` and ``(1 + n_ge) / B``, still pass after the
  field fix. Measured, not argued.

  The off-by-one **is** covered — by
  ``TestPermutationResultDataclass::test_fields_and_p_value_formula``,
  which asserts the exact arithmetic on one run. That is the right
  instrument for an exact-arithmetic claim; a distributional test is
  the wrong shape for it at any practical sample size.

Both tests are unit-test scale (``B = 1000`` rather than the
production ``B = 10_000``) so they run in a few seconds while
still discriminating clear miscalibration. The pre-registered
Phase 6 control (``docs/pre_registration.md`` §6.8.1) re-runs
the same K-S check at production ``B``.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import linear_mmd_squared, rbf_mmd_squared

#: Per-pair permutation count (unit-test scale; the production
#: Phase 6 control uses ``B = B_PREREG`` per Appendix A).
B_UNIT: int = 1000

#: Number of independent (X, Y) null pairs used to assemble the
#: empirical p-value distribution.
N_PAIRS: int = 200

#: K-S test rejection level for *this* unit-test calibration.
#:
#: Set to 0.01 rather than the pre-registration's α = 0.05 (cf.
#: ``docs/pre_registration.md`` §6.8.1). Rationale: under the
#: hypothesis that the harness is correctly calibrated, the K-S
#: p-value is itself U[0, 1], so an α = 0.05 unit test rejects a
#: correctly calibrated harness 1 time in 20 by chance — too
#: flaky for a CI gate. α = 0.01 gives a 1-in-100 spurious
#: rejection rate, while still catching gross miscalibration
#: (the K-S threshold at this α and N = 200 is ≈ 0.115 — but
#: see ``TAIL_BOUND_LEVEL`` for what it cannot catch). The
#: pre-registered Phase 6 control re-runs at α = 0.05 with
#: production ``B = 10_000`` and far more null pairs, where the
#: false-positive rate is offset by overwhelming statistical
#: power.
KS_ALPHA: float = 0.01

#: One-sided binomial ceiling on the α = 0.05 rejection count over ``N_PAIRS`` null pairs.
#:
#: **The K-S test cannot see the failure that matters, and until 2026-09-01 nothing else
#: checked it.** K-S is a *bulk* statistic; its maximum for this fixture sits nowhere near the
#: left tail. Deform the null so every p ≤ 0.10 is halved — which doubles the α = 0.05
#: rejection rate exactly — and the statistic does not move at all. Measured:
#:
#:     baseline              D = 0.0592  ks_p = 0.4666  Type-I@0.05 = 0.035
#:     all p ≤ 0.10 halved   D = 0.0592  ks_p = 0.4666  Type-I@0.05 = 0.075
#:     all p ≤ 0.10 / 3      D = 0.0592  ks_p = 0.4666  Type-I@0.05 = 0.075
#:
#: Byte-identical K-S, more than doubled Type-I. The line above used to claim the K-S
#: threshold sat "well below the threshold a real bug would produce"; that clause is gone,
#: because for the one deformation the protocol depends on it is false. Found by the
#: test-vacuity lens, 2026-09-01.
#:
#: **One-sided on purpose.** The permutation p-value is super-uniform by construction, so a
#: rejection rate *below* nominal is not a defect and must not fail a gate.
#:
#: The level is chosen from CI-flakiness *before* looking at where the fixtures land — the same
#: reasoning ``KS_ALPHA`` uses, and the order matters: picking it afterwards would be choosing
#: a cut to fit the number it judges. At 0.999 a correctly calibrated harness trips this about
#: once in 1,000 runs; ``binom.ppf(0.999, 200, 0.05) = 21``, first failing at ≈ 2.2× nominal.
#: That is the resolution N = 200 buys; N = 500 would buy 1.5×.
#:
#: **Where the fixtures actually sit, recorded rather than tuned to.** linear 17/200, RBF
#: 13/200. Pooled over five parent seeds the linear arm gives 63/1000 = 0.063 against a
#: nominal 0.050 (one-sided binomial p = 0.038) — mildly elevated and *not resolved by this
#: fixture*, whose geometry (n = m = 20, d = 3, B = 1,000) is far from production. The
#: pre-registered figure is §9's, measured at 0.043–0.050 over 2,000 replicates at the locked
#: geometry, and that one is clean. Disclosed here so a later red run is read against a
#: recorded baseline rather than a fresh surprise.
TAIL_BOUND_LEVEL: float = 0.999

#: Nominal per-test level whose empirical rejection rate ``TAIL_BOUND_LEVEL`` guards.
TAIL_ALPHA: float = 0.05


def _assert_tail_rate_within_bound(p_vals: np.ndarray, label: str) -> None:
    """Assert the α = 0.05 rejection rate is within its one-sided binomial ceiling.

    This is the check the K-S assertions cannot make. It costs nothing extra: it reads the
    p-values already collected.
    """
    n_pairs = int(p_vals.size)
    n_rej = int((p_vals <= TAIL_ALPHA).sum())
    ceiling = int(stats.binom.ppf(TAIL_BOUND_LEVEL, n_pairs, TAIL_ALPHA))
    assert n_rej <= ceiling, (
        f"{label}: Type-I at alpha={TAIL_ALPHA} is {n_rej}/{n_pairs} = {n_rej / n_pairs:.3f}, "
        f"above the one-sided binomial ceiling {ceiling} at level {TAIL_BOUND_LEVEL}. "
        f"A K-S test would not see this — see TAIL_BOUND_LEVEL."
    )


def _null_p_values(
    *,
    statistic_func: object,
    n_pairs: int,
    B: int,
    n: int = 20,
    m: int = 20,
    d: int = 3,
    parent_seed: int = 100_000,
) -> np.ndarray:
    """Return ``n_pairs`` null p-values from independent Gaussian pairs.

    Each (pair-seed, harness-seed) combination is unique, so the
    p-values are independent draws from whatever distribution the
    harness assigns under H₀.
    """
    parent = np.random.SeedSequence(parent_seed)
    pair_seeds = parent.spawn(n_pairs)
    p_vals = np.empty(n_pairs)
    for k, ss in enumerate(pair_seeds):
        sub = ss.spawn(2)
        rng = np.random.default_rng(sub[0])
        X = rng.normal(size=(n, d))
        Y = rng.normal(size=(m, d))
        harness_seed = int(sub[1].generate_state(1, dtype=np.uint32)[0])
        res = permutation_test(X, Y, statistic_func, B=B, seed=harness_seed)  # type: ignore[arg-type]
        p_vals[k] = res.p_value
    return p_vals


class TestTypeIUniformity:
    """K-S uniformity of permutation p-values under the null."""

    def test_linear_kernel_uniform(self) -> None:
        p_vals = _null_p_values(
            statistic_func=linear_mmd_squared,
            n_pairs=N_PAIRS,
            B=B_UNIT,
            parent_seed=100_000,
        )
        _assert_tail_rate_within_bound(p_vals, "linear-kernel null")
        ks_stat, ks_p = stats.kstest(p_vals, "uniform")
        assert ks_p > KS_ALPHA, (
            f"Linear-kernel null p-values reject uniformity: "
            f"K-S stat={ks_stat:.4f}, K-S p={ks_p:.4f} "
            f"({N_PAIRS} pairs, B={B_UNIT})"
        )

    @pytest.mark.slow  # 46.6 s measured — 55% of tests/mmd on its own
    def test_rbf_kernel_uniform(self) -> None:
        p_vals = _null_p_values(
            statistic_func=rbf_mmd_squared,
            n_pairs=N_PAIRS,
            B=B_UNIT,
            parent_seed=200_000,
        )
        _assert_tail_rate_within_bound(p_vals, "RBF-kernel null")
        ks_stat, ks_p = stats.kstest(p_vals, "uniform")
        assert ks_p > KS_ALPHA, (
            f"RBF-kernel null p-values reject uniformity: "
            f"K-S stat={ks_stat:.4f}, K-S p={ks_p:.4f} "
            f"({N_PAIRS} pairs, B={B_UNIT})"
        )


class TestRankSymmetry:
    """Observed-rank uniformity within the permutation distribution.

    For each null pair, the observed statistic's rank within the
    ``B + 1`` values ``{T_obs, T_perm[1], …, T_perm[B]}`` is a
    discrete uniform on ``{1, …, B + 1}`` under exchangeability.
    Across many pairs, the rank-percentiles ``rank / (B + 1)``
    should look uniform on ``(0, 1]``.
    """

    def test_rank_percentiles_uniform(self) -> None:
        n_pairs = 100
        B = 500
        parent = np.random.SeedSequence(300_000)
        pair_seeds = parent.spawn(n_pairs)
        ranks = np.empty(n_pairs)
        for k, ss in enumerate(pair_seeds):
            sub = ss.spawn(2)
            rng = np.random.default_rng(sub[0])
            X = rng.normal(size=(20, 3))
            Y = rng.normal(size=(20, 3))
            harness_seed = int(sub[1].generate_state(1, dtype=np.uint32)[0])
            res = permutation_test(X, Y, linear_mmd_squared, B=B, seed=harness_seed)
            # Read the REPORTED p-value, not a local re-derivation of it.
            #
            # Until 2026-08-27 this line recomputed `(1 + n_ge) / (B + 1)` from
            # `res.permutation_distribution` — its own copy of the formula under test — and
            # never touched `res.p_value`. The module docstring sells this class as "a
            # defence against off-by-one bugs in the p-value formula", and it could not
            # detect one: mutating the harness to `n_ge / (B + 1)` or `(1 + n_ge) / B` left
            # it green, because the mutated field was never read. The off-by-one is covered
            # by `test_fields_and_p_value_formula`; this test's own stated purpose was not.
            # `docs/testing_instructions.md` §2.1. Found by `/code-review xhigh`.
            ranks[k] = res.p_value

        _assert_tail_rate_within_bound(ranks, "rank-percentile")
        ks_stat, ks_p = stats.kstest(ranks, "uniform")
        assert ks_p > KS_ALPHA, (
            f"Observed-rank percentiles reject uniformity: K-S stat={ks_stat:.4f}, K-S p={ks_p:.4f}"
        )


class TestProductionBPermutation:
    """Smoke test the harness still calibrates correctly at production ``B``.

    Uses ``B = B_PREREG = 10_000`` on a small number of pairs
    (10 pairs × 10k permutations ≈ 100k statistic evaluations).

    **Unmarked since 2026-08-27, having carried ``@pytest.mark.slow`` on a 2.9 s runtime.**
    The mark was justified by predicted *work* — the 100k evaluations above — not by measured
    time, and the linear statistic on 20x3 samples is cheap enough that the prediction did not
    materialise. Meanwhile ``test_rbf_kernel_uniform`` (46.6 s) and
    ``TestPowerMonotonicity[rbf]`` (17.0 s) ran unmarked, so ``-m "not slow"`` deselected the
    2.9 s test and kept 64 s of expensive ones — the marker actively misinformed the
    selection it exists to serve. The registered meaning is "tests that take more than a few
    seconds", which is a claim about the clock; marks now follow ``--durations``.
    The K-S p-value ceiling is loose (we have only 10 pairs)
    but a gross miscalibration would still surface.
    """

    def test_production_b_does_not_collapse(self) -> None:
        from gcpsig.mmd.permutation import B_PREREG

        n_pairs = 10
        parent = np.random.SeedSequence(400_000)
        pair_seeds = parent.spawn(n_pairs)
        p_vals = np.empty(n_pairs)
        for k, ss in enumerate(pair_seeds):
            sub = ss.spawn(2)
            rng = np.random.default_rng(sub[0])
            X = rng.normal(size=(15, 3))
            Y = rng.normal(size=(15, 3))
            harness_seed = int(sub[1].generate_state(1, dtype=np.uint32)[0])
            res = permutation_test(X, Y, linear_mmd_squared, B=B_PREREG, seed=harness_seed)
            p_vals[k] = res.p_value
        # 10 pairs is too few for a strong K-S call, so we settle
        # for a weaker but still-meaningful check: the empirical
        # p-values span more than a small slice of [0, 1] and
        # contain both small and large values (no degenerate
        # collapse to either tail).
        # The claim above is a SPAN, so assert the span. `min < 0.5 < max` says only that one
        # value falls on each side of 0.5 — every p-value could sit in a 1e-6 window around it,
        # i.e. total loss of power with Type-I identically zero, and both would hold. Measured
        # 2026-09-01: collapsing the distribution to `0.5 + (p - 0.5) * 2**-20` left the old
        # pair passing. Found by the test-vacuity lens.
        assert p_vals.max() - p_vals.min() > 0.5, (
            f"production-B p-values span only {p_vals.max() - p_vals.min():.3g}"
        )
