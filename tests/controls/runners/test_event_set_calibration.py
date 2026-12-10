"""Tests for the §6.8.7/§9.1/§9.2 event-set calibration engine.

The load-bearing tests are the **exact-equality** checks of the fast
permutation paths against the reference implementations
(:func:`gcpsig.mmd.permutation_test` with
:func:`gcpsig.mmd.linear_mmd_squared` / :func:`gcpsig.mmd.rbf_mmd_squared`,
and :func:`gcpsig.network.phase5.run_phase5`): the fast paths draw the
identical permutation index streams, so their permutation distributions
must match draw-by-draw, not merely statistically.
"""

from __future__ import annotations

import functools
import inspect
import json
import math
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import numpy.typing as npt
import pytest
from scipy.stats import norm

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    PHASE5_FLOOR_C_PHI,
    LevelPermResult,
    ReplicateOutcome,
    _aggregate_point,
    _median_shares,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
    interpolate_crossing,
    run_bracket_curve,
    run_c_selection,
    run_event_set_calibration,
    run_generator_battery,
    run_outcome8_verdict_discrimination,
    run_test_c_auc_floor,
    run_threshold_batch,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_windows
from gcpsig.mmd import linear_mmd_squared, permutation_test, rbf_mmd_squared
from gcpsig.network.phase5 import run_phase5
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.signature import _level_offsets, phi_scaled_signature, truncated_signature
from gcpsig.paths.transforms import z_score
from gcpsig.supervised.level_locus import in_level_share_region, level_share_region_rate
from gcpsig.supervised.test_b import run_test_b_on_features

_RNG = np.random.default_rng(20260710)


def _assert_p_equal_up_to_ties(
    fast_p: float,
    ref_p: float,
    fast_dist: npt.NDArray[np.float64],
    fast_obs: float,
    B: int,
) -> None:
    """Assert p-value equality, tolerating boundary-tie float noise.

    When a permutation draw reproduces the original partition (probability
    ≈ B / C(n+m, n) — non-negligible only at unit-test sizes, impossible at
    the production geometry), its statistic ties the observed value up to
    summation-order float noise, and the ``≥`` comparison can differ
    between the fast sufficient-sums arithmetic and the reference Gram
    arithmetic by exactly that tie's count. With zero boundary ties the
    p-values must match exactly.
    """
    n_tie = int(np.sum(np.abs(fast_dist - fast_obs) <= 1e-9 * max(abs(fast_obs), 1e-300)))
    assert abs(fast_p - ref_p) <= n_tie / (B + 1.0) + 1e-15


def _random_paths(n: int, points: int = 40, channels: int = 4) -> list[npt.NDArray[np.float64]]:
    return [_RNG.standard_normal((points, channels)).cumsum(axis=0) for _ in range(n)]


def _stack_raw(paths: list[npt.NDArray[np.float64]], depth: int) -> npt.NDArray[np.float64]:
    return np.vstack([truncated_signature(p, depth)[None, :] for p in paths])


class TestScaleLevels:
    @pytest.mark.parametrize("c", [1.0, 1.5, 3.0])
    def test_matches_phi_scaled_signature(self, c: float) -> None:
        paths = _random_paths(3)
        raw = _stack_raw(paths, depth=4)
        scaled = scale_levels(raw, c, d=4, depth=4)
        for i, p in enumerate(paths):
            np.testing.assert_allclose(
                scaled[i], phi_scaled_signature(p, 4, c), rtol=1e-12, atol=0.0
            )


class TestFastLinearLevelPermutation:
    def test_matches_reference_single_block(self) -> None:
        X = _RNG.standard_normal((6, 7)) + 0.4
        Y = _RNG.standard_normal((9, 7))
        seed, B = 1234, 300
        fast = fast_linear_level_permutation_test(X, Y, offsets=[(0, 7)], B=B, seed=seed)
        ref = permutation_test(X, Y, linear_mmd_squared, B=B, seed=seed)
        packaged = fast.as_permutation_result(1.0)
        np.testing.assert_allclose(
            packaged.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            packaged.p_value, ref.p_value, packaged.permutation_distribution, packaged.observed, B
        )
        assert packaged.observed == pytest.approx(ref.observed, rel=1e-9)

    @pytest.mark.parametrize("c", [1.0, 2.0])
    def test_matches_reference_on_scaled_signatures(self, c: float) -> None:
        depth = 4
        ev = _random_paths(5)
        bl = _random_paths(7)
        X_raw = _stack_raw(ev, depth)
        Y_raw = _stack_raw(bl, depth)
        offsets = _level_offsets(4, depth)
        seed, B = 77, 250
        fast = fast_linear_level_permutation_test(X_raw, Y_raw, offsets=offsets, B=B, seed=seed)
        ref = permutation_test(
            scale_levels(X_raw, c, d=4, depth=depth),
            scale_levels(Y_raw, c, d=4, depth=depth),
            linear_mmd_squared,
            B=B,
            seed=seed,
        )
        packaged = fast.as_permutation_result(c)
        np.testing.assert_allclose(
            packaged.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            packaged.p_value, ref.p_value, packaged.permutation_distribution, packaged.observed, B
        )

    def test_level_additivity(self) -> None:
        depth = 5
        X_raw = _stack_raw(_random_paths(4), depth)
        Y_raw = _stack_raw(_random_paths(6), depth)
        offsets = _level_offsets(4, depth)
        fast = fast_linear_level_permutation_test(X_raw, Y_raw, offsets=offsets, B=5, seed=0)
        assert float(fast.level_observed.sum()) == pytest.approx(
            linear_mmd_squared(X_raw, Y_raw), rel=1e-9
        )

    def test_rejects_bad_offsets(self) -> None:
        X = _RNG.standard_normal((4, 6))
        Y = _RNG.standard_normal((4, 6))
        with pytest.raises(ValueError):
            fast_linear_level_permutation_test(X, Y, offsets=[(0, 5)], B=10, seed=0)


class TestTheFastPathIsProductionTestB:
    """The linear fast path is production Test B, level by level and draw by draw.

    §9.2's share distributions (``_median_shares``), §7.6's lock check
    (``level_locus.level_share_region_rate`` over ``level_mmds_per_replicate``) and the Test-B
    arm of the 2026-10-10 null-rate measurement all read this fast path as Test B. The tests
    above pin it to Test A's engine on the summed statistic only, at depth 4 and c ≥ 1; until
    2026-11-12 nothing in CI compared it with Test B, and a change to Test B's index stream
    passed every file that reads Test B (review, ``supervised/`` chunk 1, R1).

    **Oracle:** :func:`gcpsig.supervised.test_b.run_test_b_on_features`, the production Test B,
    on the same features: the claim under test is that the fast path stands in for it. Sub-path
    features (§5.1, τ_s = 3, L = 5), the c the §7.6 cuts are read at (0.5), unequal groups, an
    effect so the level shares are not the zero-total convention, and both seed routes: an
    explicit seed, and ``seed=None``, where both must take the shared rule's stream. At
    production geometry (450 against 4,500, N = 30, T = 900) the per-level statistics agree with
    an 80-bit reference to 1.4e-11 and the p-values are identical (``docs/optimization_ledger.md``
    row 18).
    """

    _B = 300
    _C = 0.5
    _DEPTH = 5

    @classmethod
    def _features(cls) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        rng = np.random.default_rng(20_261_112)
        X = np.vstack(
            [
                subpath_expected_signature(1.3 * rng.standard_normal(60), tau=3, depth=cls._DEPTH)
                for _ in range(12)
            ]
        )
        Y = np.vstack(
            [
                subpath_expected_signature(rng.standard_normal(60), tau=3, depth=cls._DEPTH)
                for _ in range(36)
            ]
        )
        return X, Y

    @pytest.mark.parametrize("seed", [7, None])
    def test_levels_p_values_and_shares_match(self, seed: int | None) -> None:
        X, Y = self._features()
        B, c = self._B, self._C
        fast = fast_linear_level_permutation_test(
            X, Y, offsets=_level_offsets(4, self._DEPTH), B=B, seed=seed
        )
        test_b = run_test_b_on_features(
            X,
            Y,
            depth=self._DEPTH,
            T_seconds=60,
            c_phi=c,
            B=B,
            seed=seed,
            tau=3,
            exploratory_reason="unit test: the §9 fast path against production Test B",
        )
        levels = range(1, self._DEPTH + 1)
        w = np.asarray([c ** (2 * n) for n in levels])
        obs, perm = fast.level_observed * w, fast.level_permuted * w
        np.testing.assert_allclose([test_b.level_mmd_squared[n] for n in levels], obs, rtol=1e-9)

        # The p-values are compared exactly, so the fixture must hold no near-tie a rounding
        # difference could flip; checked, not assumed.
        gap = np.min(np.abs(perm - obs) / np.abs(obs))
        assert gap > 1e-6, f"a permuted level statistic sits {gap:.1e} from the observed"
        # Test B's family-wise p is single-step maxT on standardised levels (amendment 2026-11-13).
        mu, sd = perm.mean(axis=0), perm.std(axis=0, ddof=1)
        z_obs, z_perm = (obs - mu) / sd, (perm - mu) / sd
        perm_max = z_perm.max(axis=1)
        assert np.min(np.abs(perm_max[:, None] - z_obs)) > 1e-6

        unadjusted = (1 + (perm >= obs).sum(axis=0)) / (B + 1)
        family_wise = (1 + (perm_max[:, None] >= z_obs).sum(axis=0)) / (B + 1)
        assert [test_b.level_p_values_unadjusted[n] for n in levels] == unadjusted.tolist()
        assert [test_b.level_p_values[n] for n in levels] == family_wise.tolist()
        assert test_b.max_statistic_p_value == family_wise.min()
        # Not a constant: the fixture must resolve the p-values, or equality says little.
        assert len(set(unadjusted.tolist())) > 1

        assert obs.sum() > 0.0
        np.testing.assert_allclose(
            [test_b.level_share[n] for n in levels], obs / obs.sum(), rtol=1e-9
        )
        assert level_share_region_rate([fast.level_observed.tolist()]) == (
            int(in_level_share_region(test_b)),
            1,
        )


class TestFastPathGuardBoundaries:
    """Both fast paths validate their inputs, and every boundary was free.

    The equivalence tests above are the load-bearing ones and they are strong — the
    permutation streams match the reference draw-by-draw. But they all pass comfortably
    legal inputs, so the guards around them were never approached from either side:
    ``B >= 1`` could become ``B >= 2``, ``n >= 2 and m >= 2`` could become ``n >= 2 or
    m >= 2``, and nothing would fail. The ``or`` matters most — under ``and`` a sample
    of one is accepted whenever the *other* sample is large enough, and the unbiased
    MMD² estimator divides by ``n(n-1)``.
    """

    @staticmethod
    def _ok(rows: int, cols: int = 3) -> npt.NDArray[np.float64]:
        return _RNG.standard_normal((rows, cols))

    @pytest.mark.parametrize(
        "call",
        [
            lambda x, y, b: fast_rbf_permutation_test(x, y, B=b, seed=0),
            lambda x, y, b: fast_linear_level_permutation_test(x, y, offsets=[(0, 3)], B=b, seed=0),
        ],
        ids=["rbf", "linear"],
    )
    def test_one_permutation_is_legal_and_zero_is_not(self, call: Any) -> None:
        x, y = self._ok(4), self._ok(4)
        assert call(x, y, 1) is not None
        with pytest.raises(ValueError, match="B must be"):
            call(x, y, 0)

    @pytest.mark.parametrize(
        "call",
        [
            lambda x, y: fast_rbf_permutation_test(x, y, B=4, seed=0),
            lambda x, y: fast_linear_level_permutation_test(x, y, offsets=[(0, 3)], B=4, seed=0),
        ],
        ids=["rbf", "linear"],
    )
    def test_two_rows_is_the_smallest_legal_sample_on_each_side(self, call: Any) -> None:
        assert call(self._ok(2), self._ok(2)) is not None
        # Each side is checked independently: a singleton is refused even when the
        # other sample is comfortably large, which is what the `or` buys.
        with pytest.raises(ValueError, match="n ≥ 2 and m ≥ 2"):
            call(self._ok(1), self._ok(9))
        with pytest.raises(ValueError, match="n ≥ 2 and m ≥ 2"):
            call(self._ok(9), self._ok(1))

    def test_each_shape_condition_is_checked_independently(self) -> None:
        """The linear path's shape guard is a three-way ``or``; under ``and`` it is dead."""
        good = self._ok(4)
        with pytest.raises(ValueError, match="2-D with equal feature dim"):
            fast_linear_level_permutation_test(
                _RNG.standard_normal(4), good, offsets=[(0, 3)], B=4, seed=0
            )
        with pytest.raises(ValueError, match="2-D with equal feature dim"):
            fast_linear_level_permutation_test(
                good, _RNG.standard_normal(4), offsets=[(0, 3)], B=4, seed=0
            )
        with pytest.raises(ValueError, match="2-D with equal feature dim"):
            fast_linear_level_permutation_test(
                good, self._ok(4, cols=5), offsets=[(0, 3)], B=4, seed=0
            )

    def test_a_permutation_tying_the_observed_counts_toward_the_p_value(self) -> None:
        """The ``(1 + #{null >= obs}) / (B + 1)`` convention, at the tie.

        Ties need a fixture built for them. Merely reusing the same *composition* is not
        enough — a permutation that picks the same multiset in a different order sums the
        Gram blocks in a different order and lands an ulp away, so the equality never
        fires. Two identical two-row samples are small enough that draws reproduce the
        observed index set exactly, and 38 of the 60 below do.

        Under ``>`` instead of ``>=`` all 38 are discarded and the p-value for two
        *identical* samples falls from 1.0 to 0.38 — the most anti-conservative
        direction a p-value can move, and undetectable by any of the equivalence tests
        above because the reference implementation would have to be mutated in step.
        """
        identical = np.array([[0.0], [1.0]])
        b = 60
        res = fast_rbf_permutation_test(identical, identical.copy(), B=b, seed=0)
        ties = int(np.sum(res.permutation_distribution == res.observed))
        assert ties > 0, "fixture must actually produce ties, or this proves nothing"
        n_ge = int(np.sum(res.permutation_distribution >= res.observed))
        assert res.p_value == pytest.approx((1 + n_ge) / (b + 1))
        assert res.p_value == pytest.approx(1.0), (
            "two identical samples: every draw ties, so nothing exceeds the observed"
        )


class TestFastRbfPermutation:
    def test_matches_reference(self) -> None:
        X = _RNG.standard_normal((6, 3)) + 0.6
        Y = _RNG.standard_normal((9, 3))
        seed, B = 4321, 300

        def _ref_stat(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
            return rbf_mmd_squared(x, y)

        fast = fast_rbf_permutation_test(X, Y, B=B, seed=seed, perm_chunk=64)
        ref = permutation_test(X, Y, _ref_stat, B=B, seed=seed)
        np.testing.assert_allclose(
            fast.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            fast.p_value, ref.p_value, fast.permutation_distribution, fast.observed, B
        )
        assert fast.observed == pytest.approx(ref.observed, rel=1e-9)


class TestPhase5SetLevelEquality:
    def test_joint_and_summaries_match_run_phase5(self) -> None:
        """The replicate's Phase-5 fast paths reproduce run_phase5 exactly."""
        from gcpsig.network.phase5 import _child_seeds, _standardise_pooled

        seed_seq = np.random.SeedSequence([9, 9, 9])
        ev_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.5,
            n_paths=5,
            T_seconds=60,
            n_eggs_per_window=4,
            seed_seq=seed_seq.spawn(1)[0],
        )
        bl_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.0,
            n_paths=6,
            T_seconds=60,
            n_eggs_per_window=4,
            seed_seq=seed_seq.spawn(1)[0],
        )
        B, p5_seed = 200, 3131
        ref = run_phase5(
            ev_windows,
            bl_windows,
            B=B,
            seed=p5_seed,
            exploratory_reason="unit test — reference for the fast-path equality check, "
            "not a reported Phase-5 verdict",
        )

        ev_triples = np.vstack(
            [
                np.asarray(
                    matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                    dtype=np.float64,
                )
                for w in ev_windows
            ]
        )
        bl_triples = np.vstack(
            [
                np.asarray(
                    matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                    dtype=np.float64,
                )
                for w in bl_windows
            ]
        )
        seeds = _child_seeds(p5_seed, 5)
        for col, ref_test in enumerate(
            (ref.offdiagonal_mean, ref.spectral_radius, ref.participation_ratio)
        ):
            fast = fast_linear_level_permutation_test(
                ev_triples[:, col : col + 1],
                bl_triples[:, col : col + 1],
                offsets=[(0, 1)],
                B=B,
                seed=seeds[col],
            )
            packaged = fast.as_permutation_result(1.0)
            _assert_p_equal_up_to_ties(
                packaged.p_value,
                ref_test.headline.p_value,
                packaged.permutation_distribution,
                packaged.observed,
                B,
            )
        ev_std, bl_std = _standardise_pooled(ev_triples, bl_triples)
        fast_joint = fast_rbf_permutation_test(ev_std, bl_std, B=B, seed=seeds[3])
        _assert_p_equal_up_to_ties(
            fast_joint.p_value,
            ref.joint_headline.p_value,
            fast_joint.permutation_distribution,
            fast_joint.observed,
            B,
        )
        assert fast_joint.observed == pytest.approx(ref.joint_headline.observed, rel=1e-9)


def _outcome(
    test_a_p: float,
    p5_joint_p: float | None,
    summary_ps: tuple[float, float, float] = (0.5, 0.5, 0.5),
) -> ReplicateOutcome:
    """A ReplicateOutcome carrying only the fields `_aggregate_point` reads for the table."""
    return ReplicateOutcome(
        test_a_p=test_a_p,
        test_a_mmd=0.1,
        level_mmds=(0.05, 0.05),
        p5_joint_p=p5_joint_p,
        p5_joint_mmd=0.2,
        p5_summary_ps=summary_ps,
    )


class TestAgreementTable:
    """The 2x2 agreement counts, driven by chosen p-values rather than by a run.

    `_aggregate_point` was reachable only through the full calibration, which always
    produces a well-separated grid — so the three ``and`` conjunctions that build the
    table, the arithmetic that fills its last cell, and the strictness of ``p < alpha``
    were all free. Every one of those mutations keeps the counts non-negative and
    plausible-looking, which is the problem: the table is *reported*, so a wrong cell
    reads as a finding about Test A and Phase 5 disagreeing.
    """

    ALPHA = 0.05

    def test_the_table_matches_a_hand_specified_case(self) -> None:
        outcomes = [
            _outcome(0.01, 0.01),  # both reject
            _outcome(0.01, 0.01),  # both reject
            _outcome(0.01, 0.90),  # Test A only
            _outcome(0.90, 0.01),  # Phase 5 only
            _outcome(0.90, 0.90),  # neither
            _outcome(0.90, 0.90),  # neither
        ]
        r = _aggregate_point(0.3, outcomes, alpha=self.ALPHA, with_phase5=True)
        assert (r.n_both_reject, r.n_test_a_only, r.n_phase5_only, r.n_neither) == (2, 1, 1, 2)

    def test_the_four_cells_partition_the_replicates(self) -> None:
        """``n_neither`` is a subtraction, so it is the cell that can go quietly wrong."""
        outcomes = [
            _outcome(a, p)
            for a in (0.01, 0.90)
            for p in (0.01, 0.90)
            for _ in range(3)  # 12 replicates, 3 in each cell
        ]
        r = _aggregate_point(0.3, outcomes, alpha=self.ALPHA, with_phase5=True)
        cells = (r.n_both_reject, r.n_test_a_only, r.n_phase5_only, r.n_neither)
        assert cells == (3, 3, 3, 3)
        assert sum(cells) == r.n_replicates == 12

    def test_rejection_is_strict_at_alpha(self) -> None:
        """``p == alpha`` is not a rejection, on either arm or in the summary powers."""
        outcomes = [_outcome(self.ALPHA, self.ALPHA) for _ in range(4)]
        r = _aggregate_point(0.3, outcomes, alpha=self.ALPHA, with_phase5=True)
        assert r.test_a_power == 0.0
        assert r.phase5_joint_power == 0.0
        assert (r.n_both_reject, r.n_test_a_only, r.n_phase5_only, r.n_neither) == (0, 0, 0, 4)
        summary = _aggregate_point(
            0.3, [_outcome(0.9, 0.9)] * 4, alpha=0.5, with_phase5=True
        ).phase5_summary_powers
        assert summary == (0.0, 0.0, 0.0), "summary p == alpha must not count as a rejection"

    def test_the_summary_powers_count_p_below_alpha(self) -> None:
        """Direction, not just the boundary — equality at alpha hides an inverted test.

        The case above sits every summary p exactly on alpha, where ``<`` and ``>`` agree.
        Split summaries put each of the three components on a different side.
        """
        outcomes = [_outcome(0.9, 0.9, summary_ps=(0.01, 0.99, 0.01)) for _ in range(4)]
        r = _aggregate_point(0.3, outcomes, alpha=self.ALPHA, with_phase5=True)
        assert r.phase5_summary_powers == (1.0, 0.0, 1.0)

    def test_a_missing_phase5_p_value_is_not_a_rejection(self) -> None:
        """The ``is not None and`` guard: under ``or``, a missing p-value rejects."""
        outcomes = [_outcome(0.01, None), _outcome(0.90, None)]
        r = _aggregate_point(0.3, outcomes, alpha=self.ALPHA, with_phase5=True)
        assert r.phase5_joint_power == 0.0
        assert (r.n_both_reject, r.n_test_a_only, r.n_phase5_only, r.n_neither) == (0, 1, 0, 1)


class TestWilsonInterval:
    """Check the interval against its defining equation, not against its own algebra.

    Containment and the clamps — all the previous test asserted — leave every
    coefficient inside `wilson_ci` free: the ``z²/n``, the ``2n``, the ``4n²`` and the
    leading ``1.0`` can each be perturbed and the interval still brackets ``p̂``.

    The Wilson bounds are *defined* as the two values of ``p`` at which the score
    statistic equals ``z``:

        (p̂ − p)² = z² · p(1 − p) / n

    Asserting that is an independent oracle rather than a restatement of the
    implementation: it comes from the definition of the interval, and the closed form
    in the source is one particular way of solving it. Any change to that algebra
    produces endpoints that no longer satisfy the equation they are meant to solve.
    """

    @pytest.mark.parametrize(("k", "n"), [(8, 10), (1, 20), (17, 40), (150, 300), (3, 7)])
    def test_both_endpoints_solve_the_score_equation(self, k: int, n: int) -> None:
        z = 1.959963984540054
        lo, hi = wilson_ci(k, n, z=z)
        assert 0.0 < lo < hi < 1.0, "fixture must not be clamped, or the equation is void"
        p_hat = k / n
        for bound in (lo, hi):
            assert (p_hat - bound) ** 2 == pytest.approx(z * z * bound * (1.0 - bound) / n)

    def test_the_width_responds_to_the_confidence_level(self) -> None:
        narrow = wilson_ci(8, 10, z=1.0)
        wide = wilson_ci(8, 10, z=2.5)
        assert wide[0] < narrow[0] and narrow[1] < wide[1]

    def test_saturated_counts_clamp_only_the_saturated_end(self) -> None:
        """The free end of a clamped interval was never checked, and it is not trivial.

        At k = 0 the point estimate is 0 but the upper bound is not: the Wilson centre is
        pulled toward 1/2 by the score interval's own ``z²/2n`` term (not a continuity correction), which is exactly the part of
        the formula the clamp assertions cannot see.
        """
        z = 1.959963984540054
        lo, hi = wilson_ci(0, 10, z=z)
        assert lo == pytest.approx(0.0, abs=1e-12)
        assert (0.0 - hi) ** 2 == pytest.approx(z * z * hi * (1.0 - hi) / 10)
        lo_full, hi_full = wilson_ci(10, 10, z=z)
        assert hi_full == pytest.approx(1.0, abs=1e-12)
        assert (1.0 - lo_full) ** 2 == pytest.approx(z * z * lo_full * (1.0 - lo_full) / 10)

    def test_a_single_trial_is_legal_and_an_empty_sample_is_not(self) -> None:
        """``n = 1`` is the boundary, and only the rejected side of it was covered.

        With the guard tested at ``n = 0`` alone, tightening it to ``n <= 1`` refuses a
        perfectly well-defined one-trial interval and nothing fails.
        """
        lo, hi = wilson_ci(1, 1)
        assert 0.0 < lo < 1.0
        assert hi == pytest.approx(1.0)
        assert wilson_ci(0, 1)[0] == pytest.approx(0.0, abs=1e-12)
        with pytest.raises(ValueError, match="n must be"):
            wilson_ci(0, 0)

    def test_the_default_confidence_level_is_95_percent(self) -> None:
        """The ``z`` a production call actually receives, against its definition.

        Every case above passes ``z=`` explicitly, and every *production* call —
        ``test_a_power_ci``, ``phase5_joint_power_ci``, ``rejection_rate_ci`` — passes
        none, so the signature default was the one number in this function nothing
        constrained. It is not a free parameter: the docstring says "95% default", which
        fixes it as the 0.975 standard-normal quantile. ``scipy.stats.norm.ppf`` is an
        independent oracle for that quantile — it knows nothing about this module.
        """
        z_975 = float(norm.ppf(0.975))
        assert wilson_ci(8, 10) == wilson_ci(8, 10, z=z_975)
        # And the default is genuinely two-sided-95, not some neighbouring quantile:
        # a 90% or 99% z would move the interval by far more than the tolerance.
        assert wilson_ci(8, 10) != wilson_ci(8, 10, z=float(norm.ppf(0.95)))

    # Left alive knowingly: scaling the ``1.0`` in ``min(1.0, centre + half)``. The
    # Wilson upper bound is analytically at most 1 — at k = n it is exactly 1 — so that
    # clamp only ever absorbs floating-point error, and no input distinguishes a ceiling
    # of 1.0 from one of 1.1 by more than an ulp. It is a defensive clamp, not a rule.


class TestTheFeatureIsTheSharedOne:
    """R1 (chunk 4): the §5.1 feature behind §9 is read through the shared Window bridge.

    ``_simulate_group`` composed the feature itself — ``z_score``, ``network_average``,
    ``subpath_expected_signature`` — beside the bridge the primary analysis reads
    (``paths.features.stack_window_features`` over ``Window.network_z_series``). The two were
    byte-identical, and a change at the canonical site moved the primary's set-level MMD² 125-fold
    while the calibration's did not, every test green. Oracle: level 1 of the §5.1 feature is
    (Δt, ΔX/m, Δt, ΔX/m), so doubling the network series doubles its two value channels and leaves
    the two time channels; the engine must follow the bridge.
    """

    def test_the_engine_follows_the_shared_bridge(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from gcpsig.controls.runners.event_set_calibration import _simulate_group
        from gcpsig.paths.window import Window

        kwargs: dict[str, Any] = {
            "rho": 0.02,
            "n_windows": 3,
            "T_seconds": 60,
            "n_eggs": 4,
            "depth": 4,
            "chunk_size": 2,
            "with_triples": False,
            "sub_window_tau": 3,
        }
        base, _, _ = _simulate_group(seed_seq=np.random.SeedSequence(5), **kwargs)
        real = Window.network_z_series
        monkeypatch.setattr(Window, "network_z_series", lambda self: 2.0 * real(self))
        moved, _, _ = _simulate_group(seed_seq=np.random.SeedSequence(5), **kwargs)
        np.testing.assert_allclose(moved[:, [1, 3]], 2.0 * base[:, [1, 3]], rtol=1e-12)
        np.testing.assert_array_equal(moved[:, [0, 2]], base[:, [0, 2]])
        assert not np.array_equal(moved[:, [1, 3]], base[:, [1, 3]])


class TestHelpers:
    def test_interpolate_crossing_midpoint(self) -> None:
        rho, at_floor = interpolate_crossing([1e-4, 1e-2], [0.3, 0.9], target=0.6)
        assert not at_floor
        assert rho == pytest.approx(10 ** (-4 + 0.5 * 2), rel=1e-9)  # log-linear midpoint

    def test_interpolate_crossing_never(self) -> None:
        assert interpolate_crossing([1e-4, 1e-3], [0.1, 0.2], target=0.8) == (None, False)

    def test_interpolate_crossing_at_floor(self) -> None:
        rho, at_floor = interpolate_crossing([1e-4, 1e-3], [0.9, 0.95], target=0.8)
        assert at_floor
        assert rho == pytest.approx(1e-4)

    def test_a_strict_crossing_reads_a_point_on_the_target_as_below_it(self) -> None:
        """I3 (chunk 4): §6.8(v)(b) calls a Test-A rate "at or below the 0.10 bar" null.

        Oracle: the per-window twin's strict rule, ``power_sweep._interp_threshold_crossing``,
        and log-linear interpolation between the last point not above and the first above.
        """
        rhos, powers = [1e-4, 1e-3, 1e-2], [0.10, 0.10, 0.30]
        assert interpolate_crossing(rhos, powers, target=0.10) == (1e-4, True)
        rho, at_floor = interpolate_crossing(rhos, powers, target=0.10, strict=True)
        assert not at_floor
        assert rho == pytest.approx(1e-3)  # fraction 0 of the way from 1e-3 to 1e-2
        assert interpolate_crossing(rhos, [0.10] * 3, target=0.10, strict=True) == (None, False)


class TestInterpolateCrossingEdges:
    """The crossing's guard, its equality cases and the bracket it interpolates over.

    The three cases above are the happy path and they are blind in three ways that
    matter for ρ\\*. The midpoint fixture puts the target *exactly* half way between the
    two powers, so ``frac`` is 0.5 whatever expression computes it, bar a bracket that reads
    the same point twice (which divides by zero: the equal-powers fallback it once took was
    unreachable on a real crossing and was removed in round 8 of chunk 4). The
    at-floor fixture clears the target strictly, so ``>=`` and ``>`` agree there. And
    the length/emptiness guard was never called at all.

    ρ\\* is the §9.1 selection point and the §9.2 threshold's injection magnitude, so a
    crossing computed off the wrong bracket is not a cosmetic error.
    """

    def test_the_guard_rejects_an_empty_curve_and_a_length_mismatch(self) -> None:
        """``!= or not rhos`` — under ``and`` neither case raises, both then IndexError."""
        with pytest.raises(ValueError, match="equal-length and non-empty"):
            interpolate_crossing([], [], target=0.8)
        with pytest.raises(ValueError, match="equal-length and non-empty"):
            interpolate_crossing([1e-4, 1e-3], [0.5], target=0.8)

    def test_meeting_the_target_exactly_at_the_floor_reports_the_floor(self) -> None:
        """``powers[0] >= target`` at equality — the ``at_grid_floor`` flag, not ρ\\*.

        Power lives on the ``k / n_replicates`` lattice, so a first grid point sitting
        exactly on an 0.80 target is the ordinary case, not a contrived one. Under ``>``
        the crossing falls through to the interpolation branch, which returns the *same*
        ρ (a zero-length interpolation) with ``at_grid_floor = False`` — so the value
        agrees and only the flag lies. That flag is the whole "the true crossing lies at
        or below the floor — reported, not extrapolated" disclosure.
        """
        rho, at_floor = interpolate_crossing([1e-4, 1e-3], [0.8, 0.9], target=0.8)
        assert rho == pytest.approx(1e-4)
        assert at_floor is True

    def test_meeting_the_target_exactly_at_the_top_rung_is_still_a_crossing(self) -> None:
        """``powers[i] >= target`` inside the scan, at the last grid point.

        The floor case above returns before the loop, so the loop's own comparison needs
        its own equality fixture — and it has to be the *top* rung, because anywhere else
        the crossing lands on that grid point whichever way the comparison falls. At the
        top there is nothing after it: under ``>`` the curve is reported as never having
        reached the target at all, which in ``run_event_set_calibration`` is the failure record
        that abandons the whole §9.2 deliverable rather than a ρ\\*.
        """
        rho, at_floor = interpolate_crossing([1e-4, 1e-3, 1e-2], [0.2, 0.5, 0.8], target=0.8)
        assert at_floor is False
        assert rho == pytest.approx(1e-2, rel=1e-12), "the crossing is the top rung itself"

    def test_the_bracket_is_the_two_points_that_straddle_the_target(self) -> None:
        """A crossing that is *not* at the midpoint, on a grid with a third point.

        Two misreadings of the bracket are separated here: reading ``powers[i]`` instead of
        ``powers[i - 1]`` (which makes the two ends equal and now divides by zero; it took an
        equal-powers fallback to 0.5, removed in round 8 of chunk 4 as unreachable), and
        reading ``powers[i - 2]`` (which on a 2-point grid is again the upper end, but on this
        one is the *last* point).

        The expected value is the log-linear interpolant computed by hand:
        ``frac = (0.35 - 0.20) / (0.80 - 0.20) = 0.25`` between decades -4 and -2, i.e.
        ``10 ** -3.5`` — deliberately not the midpoint ``10 ** -3``.
        """
        rho, at_floor = interpolate_crossing([1e-4, 1e-2, 1e-1], [0.2, 0.8, 0.95], target=0.35)
        assert at_floor is False
        assert rho == pytest.approx(10**-3.5, rel=1e-12)
        assert rho != pytest.approx(10**-3.0, rel=1e-3), "must not be the log midpoint"


class TestMedianShares:
    """The §7.6 level-share convention, on the helper that implements it.

    ``median_level_shares`` (per grid point) and ``median_level_shares_scaled`` /
    ``_unscaled`` (per threshold batch) are the Test-B decomposition this module owes
    §7.6, and every existing assertion about them is a *length* check — which is how
    ``axis=0`` survived: the tiny fixtures use ``depth = 4`` with 4 replicates, so a
    median taken across levels instead of across replicates returns a tuple of exactly
    the same length. The fixture below is deliberately 5 replicates × 2 levels so the
    two axes cannot be confused, and its per-level medians differ from its means.

    Rows are chosen to exercise the ``totals > 0`` convention from both sides and at the
    boundary: a positive row, a second positive row with a different split, a negative
    row (the unbiased MMD² estimator can go negative under the null), a row summing to
    exactly zero, and a lopsided positive row.
    """

    ROWS = np.asarray(
        [
            [1.0, 3.0],  # shares (0.25, 0.75)
            [2.0, 2.0],  # shares (0.50, 0.50)
            [-1.0, -1.0],  # total < 0  -> (0, 0) by the Test-B convention
            [0.0, 0.0],  # total == 0  -> (0, 0); under `>=` this divides by zero
            [9.0, 1.0],  # shares (0.90, 0.10)
        ]
    )

    def test_the_shares_are_per_level_medians_over_replicates(self) -> None:
        """Hand-computed column medians of the five share rows, not a recorded tuple.

        The five level-1 shares are (0.25, 0.50, 0, 0, 0.90) → median 0.25; level-2 are
        (0.75, 0.50, 0, 0, 0.10) → median 0.10. The means would be (0.33, 0.27), and a
        median across levels would return five numbers instead of two.
        """
        shares = _median_shares(self.ROWS)[0]
        assert len(shares) == 2, "one share per level, not one per replicate"
        assert shares == pytest.approx((0.25, 0.10))

    def test_a_positive_row_is_normalised_to_shares(self) -> None:
        """Shares sum to 1 — the property that separates a quotient from a product."""
        single = _median_shares(np.asarray([[1.0, 3.0]]))[0]
        assert sum(single) == pytest.approx(1.0)
        assert single == pytest.approx((0.25, 0.75))

    def test_a_non_positive_total_gives_zero_shares_rather_than_a_division(self) -> None:
        """``totals > 0.0``, at the boundary the negative rows cannot locate.

        The convention (inherited from ``gcpsig.supervised.test_b``) is that a replicate
        whose total MMD² is ≤ 0 contributes all-zero shares. Loosened to ``>= 0.0`` the
        exactly-zero row is divided by its own zero total, which yields ``nan`` shares —
        and a ``nan`` median poisons the whole reported tuple. A row of negatives alone
        cannot see that: it is refused by both spellings.
        """
        zero_and_positive = np.asarray([[0.0, 0.0], [1.0, 3.0]])
        shares = _median_shares(zero_and_positive)[0]
        assert all(np.isfinite(s) for s in shares)
        assert shares == pytest.approx((0.125, 0.375))  # median of (0, 0.25), (0, 0.75)


_TINY: dict[str, Any] = {
    "m_events": 4,
    "n_baseline_per_event": 2,
    "T_seconds": 60,
    "n_eggs": 4,
    "depth": 4,
    "B": 100,
    "chunk_size": 3,
}

#: Still small, but separated enough that every replicate's Test-A p-value lands on the
#: Phipson–Smyth lattice floor ``1 / (B + 1)`` — the only place a fixed alpha can sit
#: exactly on a permutation p-value, and therefore the only place the strictness of
#: ``p < alpha`` is visible. ``_TINY`` is too small for that: at 4 event windows against
#: 8 baselines the whole permutation distribution is coarse.
_BIG: dict[str, Any] = {
    "m_events": 8,
    "n_baseline_per_event": 3,
    "T_seconds": 60,
    "n_eggs": 6,
    "depth": 4,
    "B": 100,
    "chunk_size": 4,
}


class TestBracketCurve:
    def test_deterministic_and_worker_invariant(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": True,
            "seed": 5,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b

    def test_power_separates_null_from_strong_injection(self) -> None:
        result = run_bracket_curve(
            grid=[1e-4, 0.8],
            n_replicates=4,
            with_phase5=True,
            seed=11,
            n_workers=1,
            **_TINY,
        )
        weak, strong = result.points
        assert strong.test_a_power >= weak.test_a_power
        assert strong.test_a_power == 1.0  # ρ=0.8 at N=4/T=60 is a huge effect
        # Routing counts partition the replicates.
        assert (
            strong.n_both_reject is not None
            and strong.n_test_a_only is not None
            and strong.n_phase5_only is not None
            and strong.n_neither is not None
        )
        assert (
            strong.n_both_reject + strong.n_test_a_only + strong.n_phase5_only + strong.n_neither
            == strong.n_replicates
        )


class TestBracketCurveVerdictFields:
    """``monotonic`` and the replicate-count guard: two reported things nobody read.

    ``monotonic`` is ANDed into the producer's ``gate_power_at_rho_w_passed`` (a report since
    chunk 2's R1: the lock-in gate re-derives both from the curve's points), and every curve
    above happens to be increasing, so both the comparison and its tolerance were free.
    """

    def test_a_flat_curve_is_monotone_at_zero_tolerance(self) -> None:
        """Non-decreasing, not increasing: equal successive powers must pass.

        With ``monotonic_tolerance = 0.0`` the rule reduces to ``nxt >= prev``, and a
        flat stretch is the only input where ``>=`` and ``>`` disagree. Two adjacent
        sub-detection rungs give exactly that, and the powers are asserted equal so the
        fixture cannot silently become an increasing one.
        """
        r = run_bracket_curve(
            c_phi=1.0,
            grid=[1e-4, 1.5e-4],
            n_replicates=4,
            with_phase5=False,
            seed=7,
            n_workers=1,
            monotonic_tolerance=0.0,
            # The whole-window echo, which this fixture's seed was tuned on; the default has
            # been τ_s* since chunk 4's K8, and the rule under test is construction-blind.
            sub_window_tau=None,
            **_TINY,
        )
        powers = [pt.test_a_power for pt in r.points]
        assert powers[0] == powers[1], "fixture must be flat, or this proves nothing"
        assert r.monotonic

    def test_a_drop_of_exactly_the_tolerance_is_still_monotone(self) -> None:
        """The tolerance is inclusive — a step down of exactly the tolerance is monotone — the §6.8.3 rule.

        Power lives on the ``k / n_replicates`` lattice, so a drop can land exactly on
        the tolerance: four replicates give quarters, and a 0.25 → 0.00 step against a
        tolerance of 0.25 sits on the line. The curve passes its count, so ``monotone_within``
        decides on the counts (one of four against one of four), exactly; the values are
        dyadic too, so the float form it falls back to without a count would agree.

        The seed is a *fixture*, not a result: it selects a curve with the drop this test
        needs to see. It was re-tuned from 5 to 1 when the 2026-08-24 origin-restart
        amendment reached the whole-window echo this curve runs on (``sub_window_tau=None``,
        passed explicitly since chunk 4's K8 made τ_s* the default) and seed 5 went flat at 0.0. The
        ``powers[1] == powers[0] - 0.25`` assertion below is what keeps the re-tune
        honest: it fails loudly rather than letting the test pass vacuously on a curve
        that no longer drops.
        """
        kwargs: dict[str, Any] = {
            "c_phi": 1.0,
            "grid": [1e-4, 1.5e-4],
            "n_replicates": 4,
            "with_phase5": False,
            "seed": 1,
            "n_workers": 1,
            "sub_window_tau": None,
            **_TINY,
        }
        powers = [
            pt.test_a_power for pt in run_bracket_curve(monotonic_tolerance=0.0, **kwargs).points
        ]
        assert powers[1] == powers[0] - 0.25, "fixture must drop by exactly one quarter"
        assert not run_bracket_curve(monotonic_tolerance=0.0, **kwargs).monotonic
        assert run_bracket_curve(monotonic_tolerance=0.25, **kwargs).monotonic

    def test_one_replicate_is_legal_and_zero_is_not(self) -> None:
        """Only the accepted side of ``n_replicates >= 1`` was ever exercised.

        Loosened to ``>= 0`` the curve divides by an empty replicate list; the guard is
        what turns that into a message.
        """
        r = run_bracket_curve(
            c_phi=1.0, grid=[0.8], n_replicates=1, with_phase5=False, seed=5, n_workers=1, **_TINY
        )
        assert r.points[0].n_replicates == 1
        with pytest.raises(ValueError, match="n_replicates must be"):
            run_bracket_curve(
                c_phi=1.0,
                grid=[0.8],
                n_replicates=0,
                with_phase5=False,
                seed=5,
                n_workers=1,
                **_TINY,
            )


class TestCurveLookupsAndCrossings:
    """``power_at`` and ``phase5_rho_star`` — two read-outs only ever seen empty.

    ``power_at`` is how ``run_event_set_calibration`` reads the §6.8.3 gate
    (``power_at_rho_w``) and the anchor power (``power_at_xi0``), and the only existing
    assertion about it is ``is None`` in the orchestrator test, where ρ_w is not a grid
    point. A lookup that *never matches anything* passes that test perfectly — and so
    does one that matches a neighbour, since nothing ever asks for a near-miss.
    ``phase5_rho_star`` is in the same position: it is the Phase-5 80%-power crossing
    the Outcome-8 discussion contrasts against, and no test has read it non-``None``.
    """

    KW: ClassVar[dict[str, Any]] = {
        "grid": [1e-4, 0.8],
        "n_replicates": 4,
        "with_phase5": True,
        "seed": 11,
        "n_workers": 1,
        "target_power": 0.5,
        **_TINY,
    }

    def test_a_grid_point_is_found_and_a_near_miss_is_not(self) -> None:
        """An exact hit returns the point's power; one part in 10⁶ away returns None.

        The docstring calls this a lookup "at an exact grid point", and the guard is a
        *relative* 1e-12 band around it. Both halves need a fixture: with only the
        never-matches case covered, the subtraction could become an addition (nothing
        ever matches) and with only the hit case covered the band could widen by twelve
        orders of magnitude (a neighbour matches) — and the §6.8.3 gate would be read
        off the wrong rung, or silently skipped as "not in the grid".
        """
        curve = run_bracket_curve(**self.KW)
        weak, strong = curve.points
        assert curve.power_at(1e-4) == weak.test_a_power
        assert curve.power_at(0.8) == strong.test_a_power
        assert curve.power_at(1e-4) is not None, "the hit path must return a value"
        assert curve.power_at(1e-4 * (1.0 + 1e-6)) is None
        assert curve.power_at(0.5) is None, "a magnitude absent from the grid"

    def test_the_phase5_crossing_is_the_crossing_of_the_phase5_powers(self) -> None:
        """``all(p is not None)`` — inverted, the Phase-5 crossing is never computed.

        With the Phase-5 arm on, every point carries a float joint power, so the guard
        is always true and its inversion is always false: ``phase5_rho_star`` silently
        stays ``None`` for every curve. The value is checked against
        ``interpolate_crossing`` applied to the curve's own reported Phase-5 powers —
        the same rule the Test-A crossing already goes through.
        """
        curve = run_bracket_curve(**self.KW)
        p5_powers = [pt.phase5_joint_power for pt in curve.points]
        assert all(p is not None for p in p5_powers), "fixture must run the Phase-5 arm"
        expected, _ = interpolate_crossing(
            [pt.rho for pt in curve.points],
            [float(p) for p in p5_powers if p is not None],
            target=float(self.KW["target_power"]),
        )
        assert expected is not None, "fixture must cross the target, or this proves nothing"
        assert curve.phase5_rho_star == pytest.approx(expected)


class TestPhase5ArmInsideTheReplicate:
    """The replicate's Phase-5 arm against ``run_phase5``, end to end.

    ``TestPhase5SetLevelEquality`` proves the *ingredients* match — but it rebuilds the
    call itself, with its own literal child-seed index and its own summary ordering, so
    it cannot see the engine using a different index or packing the three summaries in
    a different order. The module docstring makes the stronger claim ("the Phase-5
    joint replicates ``run_phase5``'s seed derivation so its p-values match the
    reference run exactly"), and that claim is what this checks: the same windows fed
    to the reference must give the same four p-values, in the same slots.

    The fixture is chosen so the three summary p-values are **pairwise distinct**. At
    a stronger injection all three sit on the lattice floor together, and a fixture
    where every value is equal cannot tell an ordering from a permutation of it — which
    is exactly how the ordering came to be untested.
    """

    SEED, RHO, M, K, T, N_EGGS, B = 29, 0.02, 5, 2, 60, 6, 200

    def test_the_replicate_reproduces_run_phase5_exactly(self) -> None:
        spec = _ReplicateSpec(
            master_seed=self.SEED,
            arm=1,
            rho=self.RHO,
            c_phi=1.0,
            replicate=0,
            m_events=self.M,
            n_baseline_per_event=self.K,
            T_seconds=self.T,
            n_eggs=self.N_EGGS,
            depth=4,
            B=self.B,
            chunk_size=64,
            with_phase5=True,
        )
        out = _run_replicate(spec)

        ev_seq, bl_seq, _ta_seq, p5_seq = _replicate_seed_seq(spec).spawn(4)
        common: dict[str, Any] = {
            "injection": "inter_egg_correlation",
            "T_seconds": self.T,
            "n_eggs_per_window": self.N_EGGS,
        }

        # Mirror `_simulate_group`'s seeding exactly: one child per window, drawn one
        # window at a time. That is a deliberate coupling — this test's whole subject is
        # whether the engine's derivation matches the reference's, so the reference has
        # to be built the way the engine builds it. It moved with the 2026-08-21
        # per-window seeding amendment, and it is *supposed* to fail if the derivation
        # changes again without the reference following. `chunk_size` is now irrelevant
        # to the result (see TestChunkSizeIsAMemoryKnob) and is left only as geometry.
        def _windows(magnitude: float, n: int, seq: np.random.SeedSequence) -> list[Any]:
            children = seq.spawn(n)
            out_windows: list[Any] = []
            for child in children:
                out_windows.extend(
                    _generate_windows(magnitude=magnitude, n_paths=1, seed_seq=child, **common)
                )
            return out_windows

        ev_windows = _windows(self.RHO, self.M, ev_seq)
        bl_windows = _windows(0.0, self.M * self.K, bl_seq)
        ref = run_phase5(
            ev_windows,
            bl_windows,
            depth=4,
            B=self.B,
            seed=int(p5_seq.generate_state(1, dtype=np.uint32)[0]),
            exploratory_reason="unit test — reference for the fast-path equality check, "
            "not a reported Phase-5 verdict",
        )

        ref_summaries = (
            ref.offdiagonal_mean.headline.p_value,
            ref.spectral_radius.headline.p_value,
            ref.participation_ratio.headline.p_value,
        )
        assert len(set(ref_summaries)) == 3, "fixture must separate the three summaries"
        assert out.p5_summary_ps == ref_summaries
        assert out.p5_joint_p == ref.joint_headline.p_value
        assert out.p5_joint_mmd == pytest.approx(ref.joint_headline.observed, rel=1e-9)


class TestSelectionAndThreshold:
    def test_selection_runs_and_reports_all_cs(self) -> None:
        sel = run_c_selection(
            rho_selection=0.5,
            c_grid=[1.0, 2.0],
            n_replicates=4,
            alpha_type_i=0.6,
            seed=7,
            n_workers=1,
            **_TINY,
        )
        assert set(sel.power_by_c) == {1.0, 2.0}
        assert set(sel.type_i_by_c) == {1.0, 2.0}
        assert not sel.selection_failed
        assert sel.selected_c in (1.0, 2.0)
        # §9.1 reports the power AND its standard error at every c (finding K6), and keeps each
        # replicate's decision per c, from which the paired tie band is computed (finding K5).
        for c in (1.0, 2.0):
            flags = sel.power_rejections_by_c[c]
            assert len(flags) == 4
            assert sel.power_by_c[c] == sum(flags) / 4
            p = sel.power_by_c[c]
            assert sel.power_se_by_c[c] == pytest.approx(math.sqrt(p * (1 - p) / 4))

    def test_the_tie_band_is_computed_from_the_paired_decisions(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every c is scored on the same draws, and the tie rule must be told so (K5).

        Without ``rejections_by_c`` it falls back to the independent band, which ties more readily
        and can select a different c; nothing else in the result would show it.
        """
        from gcpsig.controls.runners.power_sweep import _select_c_with_tie_break as real

        seen: dict[str, Any] = {}

        def spy(**kwargs: Any) -> Any:
            seen.update(kwargs)
            return real(**kwargs)

        monkeypatch.setattr(
            "gcpsig.controls.runners.event_set_calibration._select_c_with_tie_break", spy
        )
        sel = run_c_selection(
            rho_selection=0.5,
            c_grid=[1.0, 2.0],
            n_replicates=4,
            alpha_type_i=0.6,
            seed=7,
            n_workers=1,
            **_TINY,
        )
        assert seen["rejections_by_c"] == sel.power_rejections_by_c

    def test_a_selection_that_cannot_reject_fails(self) -> None:
        """I4 (amendment 2026-09-24): at B = 19 no p-value can fall below 0.05.

        Every power and Type-I rate was 0.0, and the selection still "succeeded" with the smallest
        c. It now fails as uninformative.
        """
        sel = run_c_selection(
            rho_selection=0.6, B=19, c_grid=(0.25, 0.5, 1.0, 2.0), n_replicates=6, m_events=4,
            n_baseline_per_event=2, T_seconds=30, n_eggs=4, depth=4, seed=11,
        )  # fmt: skip
        assert sel.selection_failed and sel.selected_c is None

    @pytest.mark.parametrize("bad", [0.0, float("inf")])
    def test_a_non_positive_c_is_refused(self, bad: float) -> None:
        with pytest.raises(ValueError):
            run_c_selection(rho_selection=0.5, c_grid=[bad, 1.0], n_replicates=2, **_TINY)

    def test_a_failed_selection_skips_the_c_stages_and_exits_non_zero(self, tmp_path: Path) -> None:
        """Seams lens S4: a failed §9.1 selection read as a missing stage in the driver.

        ``--stage all`` said "run the selection stage first", and a selection-only run printed
        ``selected_c=None`` and "done." with exit 0. A failed selection is now a reported finding,
        like a missing ρ*: the c-dependent stages are skipped and the run exits non-zero. (This was
        named for the Phase-5 floor still running; since S5 the writer discards a floor measured
        after a failed selection, so its file was pinned for nothing — chunk 4, linear LC8.)
        """
        import json
        import subprocess
        import sys

        repo = Path(__file__).resolve().parents[3]
        out = tmp_path / "cal"
        out.mkdir()
        (out / "curve_pass1_c1.json").write_text(
            json.dumps(
                {
                    "stage": "curve",
                    "config": {},
                    "result": {"rho_star": 4.59e-4, "phase5_rho_star": None},
                }
            )
        )
        (out / "selection.json").write_text(
            json.dumps(
                {
                    "stage": "selection",
                    "config": {},
                    "result": {
                        "selected_c": None,
                        "tie_set": [],
                        "selection_failed": True,
                        "selection_failure_reason": "uninformative selection",
                    },
                }
            )
        )
        proc = subprocess.run(
            [sys.executable, "scripts/study1_event_set_calibration.py", "--stage", "all",
             "--out-dir", str(out)],
            cwd=repo, capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
        assert proc.returncode != 0, proc.stdout[-2000:]
        # A crash also exits non-zero; the failure must be the reported one (linear lens cut list).
        assert "Traceback" not in proc.stderr, proc.stderr[-2000:]
        assert not (out / "threshold.json").exists()
        assert not (out / "curve_final.json").exists()
        # L6 (linear lens, 2026-09-25): a selection-only run exited 0 and printed "done.".
        sel_only = subprocess.run(
            [sys.executable, "scripts/study1_event_set_calibration.py", "--stage", "selection",
             "--out-dir", str(out)],
            cwd=repo, capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
        assert sel_only.returncode != 0, sel_only.stdout[-2000:]
        assert "Traceback" not in sel_only.stderr, sel_only.stderr[-2000:]
        assert "done." not in sel_only.stdout

    def test_the_phase5_floor_stage_alone_reads_the_curve_all_reads(self, tmp_path: Path) -> None:
        """L1 (linear lens, 2026-09-25): ``--stage phase5-floor`` alone read the pass-1 curve's ρ*_P5.

        ``--stage all`` reads the final curve's, which is the recorded floor's source (2.239e-3 at
        2.714e-4). Run alone, the stage measured at 3.04e-4, so the record could not be re-derived
        by its own command. The two curves here carry different ρ*_P5, and the file records which.
        """
        import json
        import subprocess
        import sys

        repo = Path(__file__).resolve().parents[3]
        out = tmp_path / "cal"
        out.mkdir()

        def put(name: str, result: dict[str, Any]) -> None:
            (out / name).write_text(json.dumps({"stage": name, "config": {}, "result": result}))

        put("curve_pass1_c1.json", {"rho_star": 0.5, "phase5_rho_star": 0.5})
        put("curve_final.json", {"rho_star": 0.6, "phase5_rho_star": 0.6})
        put("selection.json", {"selected_c": 0.5, "tie_set": [0.5], "selection_failed": False,
                               "selection_failure_reason": None})  # fmt: skip
        proc = subprocess.run(
            [sys.executable, "scripts/study1_event_set_calibration.py", "--stage", "phase5-floor",
             "--out-dir", str(out), "--m-events", "4", "--n-baseline", "2", "--n-eggs", "4",
             "--t-seconds", "60", "--b", "20", "--n-replicates-phase5-floor", "1",
             "--workers", "1"],
            cwd=repo, capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
        assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
        floor = json.loads((out / "phase5_floor.json").read_text())
        # Its own flag, not the threshold's it borrowed (amendment 2026-09-25, eighth entry).
        assert floor["result"]["config_echo"]["n_replicates"] == 1
        assert floor["config"]["source_curve"] == "curve_final.json"
        assert floor["config"]["source_phase5_rho_star"] == 0.6
        assert floor["result"]["config_echo"]["grid"] == [0.6]
        # Drawn at c = 1, not the selection's 0.5 (LA1, chunk 4, linear): the seed reads c.
        assert floor["result"]["c_phi"] == PHASE5_FLOOR_C_PHI

    def test_threshold_batch_reports_shares_both_ways(self) -> None:
        batch = run_threshold_batch(
            rho=0.6,
            c_phi=2.0,
            n_replicates=4,
            seed=13,
            n_workers=1,
            **_TINY,
        )
        assert batch.median_mmd > 0.0
        assert len(batch.median_level_shares_scaled) == 4
        assert len(batch.median_level_shares_unscaled) == 4
        # Scaled and unscaled shares differ when c ≠ 1 (c-dependence made visible).
        assert batch.median_level_shares_scaled != batch.median_level_shares_unscaled
        assert batch.mmd_iqr[0] <= batch.median_mmd <= batch.mmd_iqr[1]

    def test_the_two_share_reports_are_the_same_numbers_at_c_equal_one(self) -> None:
        """The §7.6 dual report: at c = 1 the "unscaled" column *is* the scaled one.

        ``median_level_shares_unscaled`` exists to satisfy the 2026-07-07 obligation to
        report the level shares at c = 1 alongside the c-scaled ones, and the only
        existing assertion about it is that the two columns *differ* at c = 2 — which
        stays true if the unscaled weights are computed at any c other than the scaled
        one. Pinning the c = 1 case instead fixes what "unscaled" means: the two must
        coincide exactly when the scaling is the identity.
        """
        batch = run_threshold_batch(
            rho=0.6, c_phi=1.0, n_replicates=2, seed=13, n_workers=1, **_TINY
        )
        assert batch.median_level_shares_scaled == batch.median_level_shares_unscaled

    def test_the_scaled_shares_follow_the_c_squared_n_law(self) -> None:
        """Scaled vs unscaled shares, against the φ-scaling law rather than each other.

        Level n of the signature is multiplied by cⁿ, so its MMD² is multiplied by c²ⁿ:
        the scaled share vector is the unscaled one reweighted by ``c^{2n}`` and
        renormalised. That law is the module's own documented premise (it is why one
        permutation pass serves every c) and it is an oracle *independent* of the line
        that applies the weights — under a division the reweighting runs the other way
        and the top level, which carries essentially the whole vector here, collapses.

        One replicate, so the median is the row itself and the law can be applied
        elementwise without commuting a median through a nonlinear map.
        """
        c = 2.0
        batch = run_threshold_batch(rho=0.6, c_phi=c, n_replicates=1, seed=13, n_workers=1, **_TINY)
        unscaled = np.asarray(batch.median_level_shares_unscaled)
        assert sum(unscaled) == pytest.approx(1.0), "fixture must have a positive total"
        weights = np.asarray([c ** (2 * (n + 1)) for n in range(len(unscaled))])
        expected = unscaled * weights / float((unscaled * weights).sum())
        np.testing.assert_allclose(batch.median_level_shares_scaled, expected, rtol=1e-9)

    def test_the_per_replicate_rows_are_the_distributions_behind_the_medians(self) -> None:
        """§9.2(e) asks for the level-share distributions; only their medians were kept (K7).

        Oracle: the shares' definition, each replicate's per-level MMD² over its total (0.0 when
        the total is ≤ 0, Test B's convention), and their median per level: the rows must
        reproduce the reported unscaled and c-scaled medians, and there is one row per replicate.
        """
        c = 0.5
        batch = run_threshold_batch(rho=0.6, c_phi=c, n_replicates=5, seed=13, n_workers=1, **_TINY)
        rows = np.asarray(batch.level_mmds_per_replicate)
        assert rows.shape == (5, len(batch.median_level_shares_unscaled))

        def median_shares(weights: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
            weighted = rows * weights
            totals = weighted.sum(axis=1, keepdims=True)
            shares = np.where(totals > 0, weighted / np.where(totals > 0, totals, 1.0), 0.0)
            return np.asarray(np.median(shares, axis=0))

        depth = rows.shape[1]
        np.testing.assert_allclose(
            batch.median_level_shares_unscaled, median_shares(np.ones(depth)), rtol=1e-12
        )
        scaled = np.asarray([c ** (2 * (n + 1)) for n in range(depth)])
        np.testing.assert_allclose(
            batch.median_level_shares_scaled, median_shares(scaled), rtol=1e-12
        )

    def test_the_c05_column_is_at_c_05_whatever_c_runs(self) -> None:
        """§7.6 is read, and its cuts were set, at c = 0.5 whatever c §9.1 selects (amendment
        2026-10-06): a threshold run at c = 1 still reports the c = 0.5 shares.

        Oracle: the shares' definition at weights 0.5^(2n), on the recorded rows, with the degenerate
        count (total ≤ 0) of that column.
        """
        batch = run_threshold_batch(
            rho=0.6, c_phi=1.0, n_replicates=5, seed=13, n_workers=1, **_TINY
        )
        rows = np.asarray(batch.level_mmds_per_replicate)
        depth = rows.shape[1]
        weighted = rows * np.asarray([0.5 ** (2 * (n + 1)) for n in range(depth)])
        totals = weighted.sum(axis=1, keepdims=True)
        shares = np.where(totals > 0, weighted / np.where(totals > 0, totals, 1.0), 0.0)
        np.testing.assert_allclose(
            batch.median_level_shares_c05, np.median(shares, axis=0), rtol=1e-12
        )
        assert batch.n_degenerate_shares_c05 == int((totals[:, 0] <= 0).sum())
        assert batch.median_level_shares_c05 != batch.median_level_shares_scaled

    def test_each_share_column_carries_its_own_degenerate_count(self) -> None:
        """C1 (chunk 4): a total can change sign between the c-scaled and c = 1 columns.

        Oracle: the degenerate count's definition, a replicate whose total MMD² is ≤ 0, applied to
        the recorded rows at each column's weights. The field said the count was identical for both
        columns; at this seed the two differ (10 against 12), so the c = 1 column had been
        published with a count not its own.
        """
        c = 0.5
        batch = run_threshold_batch(
            rho=1e-3, c_phi=c, n_replicates=20, m_events=10, n_baseline_per_event=3,
            T_seconds=60, n_eggs=6, depth=4, B=19, seed=2, n_workers=1,
        )  # fmt: skip
        rows = np.asarray(batch.level_mmds_per_replicate)
        weights = np.asarray([c ** (2 * (n + 1)) for n in range(rows.shape[1])])
        scaled = int(((rows * weights).sum(axis=1) <= 0).sum())
        unscaled = int((rows.sum(axis=1) <= 0).sum())
        assert scaled != unscaled, "fixture must separate the two columns"
        assert (batch.n_degenerate_shares, batch.n_degenerate_shares_unscaled) == (scaled, unscaled)

    def test_the_reported_iqr_is_the_quartile_pair(self) -> None:
        """``mmd_iqr`` against the percentile definition, on a two-replicate batch.

        The existing check is ``q25 <= median <= q75``, which any pair of percentiles
        straddling the median satisfies. With two replicates the batch's own numbers
        pin the pair exactly: the replicate seeds depend on the replicate *index*, so
        the one-replicate run reproduces the two-replicate run's first replicate, and
        the median of the pair recovers the second. Both quartiles are then linear
        interpolations at a quarter and three quarters of the interval — the numpy
        "linear" percentile convention, computed here from the definition.
        """
        kw: dict[str, Any] = {"rho": 0.6, "c_phi": 2.0, "seed": 13, "n_workers": 1, **_TINY}
        first = run_threshold_batch(n_replicates=1, **kw).median_mmd
        pair = run_threshold_batch(n_replicates=2, **kw)
        second = 2.0 * pair.median_mmd - first  # median of two values is their mean
        lo, hi = sorted((first, second))
        assert lo < hi, "the two replicates must differ, or the quartiles are degenerate"
        assert pair.mmd_iqr == pytest.approx((lo + 0.25 * (hi - lo), lo + 0.75 * (hi - lo)))

    def test_the_threshold_batch_counts_rejections_strictly_below_alpha(self) -> None:
        """``rejection_rate`` — the one §9.2 batch field no test had read back.

        ``run_threshold_batch`` re-implements the rejection rule that ``_aggregate_point``
        and ``run_c_selection`` each spell out separately, and its own copy was free in
        all three ways at once: the increment, the direction, and the strictness. A rate
        that reads 0.0 for every batch looks like an ordinary "the threshold injection
        does not reject at α" finding.

        The fixture puts every replicate exactly on the Phipson–Smyth lattice floor
        ``1 / (B + 1)``, which is knowable without running anything and is checked
        below before it is relied on. At ``alpha = 1 / (B + 1)`` the strict and
        non-strict spellings disagree, and ``<=`` is the anti-conservative one.
        """
        floor = 1.0 / (_BIG["B"] + 1.0)
        kw: dict[str, Any] = {
            "rho": 0.9,
            "c_phi": 1.0,
            "n_replicates": 4,
            "seed": 13,
            "n_workers": 1,
            **_BIG,
        }
        assert run_threshold_batch(alpha=2.0 * floor, **kw).rejection_rate == 1.0, (
            "fixture must sit on the lattice floor, or the strict case below is vacuous"
        )
        assert run_threshold_batch(alpha=floor, **kw).rejection_rate == 0.0
        assert run_threshold_batch(alpha=1.5, **kw).rejection_rate == 1.0

    def test_the_per_c_rates_count_actual_rejections(self) -> None:
        """``rejections[c] += 1`` — the increment nothing read back.

        ``power_by_c`` and ``type_i_by_c`` are the §9.1 selection's two inputs: the
        constrained argmax picks c by comparing them. Zero the increment and every
        rate reads 0.0 — a perfectly plausible-looking column, and one that makes the
        Type-I constraint vacuously satisfied for every c.

        ``alpha`` forces the answer without a fixture search. Every p-value lies in
        ``[1 / (B + 1), 1]``, so above 1 all replicates reject and both rates are
        exactly 1.0; below the lattice floor none does and both are exactly 0.0. The
        two runs bracket the counter from each side, so an offset in either direction
        shows.
        """
        common: dict[str, Any] = {
            "rho_selection": 0.5,
            "c_grid": [1.0, 2.0],
            "n_replicates": 2,
            "alpha_type_i": 1.0,
            "seed": 7,
            "n_workers": 1,
            **_TINY,
        }
        every = run_c_selection(alpha=1.5, **common)
        assert dict(every.power_by_c) == {1.0: 1.0, 2.0: 1.0}
        assert dict(every.type_i_by_c) == {1.0: 1.0, 2.0: 1.0}
        none = run_c_selection(alpha=1.0 / (_TINY["B"] + 1.0), **common)
        assert dict(none.power_by_c) == {1.0: 0.0, 2.0: 0.0}
        assert dict(none.type_i_by_c) == {1.0: 0.0, 2.0: 0.0}

    @pytest.mark.parametrize(
        "runner",
        [
            # rho = 0.02 with 4 replicates, not 0.5 with 2. At rho = 0.5 the effect is
            # overwhelming: power pins at 1.0 and Type-I at 0.0 for every seed, so the
            # whole result object is seed-independent and the final assertion below
            # cannot fail. The saturation surfaced when the 2026-08-21 per-window
            # seeding moved the draws, but the fixture had no resolution either way.
            lambda **kw: run_c_selection(rho_selection=0.02, c_grid=[1.0], n_replicates=4, **kw),
            lambda **kw: run_threshold_batch(rho=0.6, c_phi=1.0, n_replicates=2, **kw),
        ],
        ids=["selection", "threshold"],
    )
    def test_the_default_seed_is_the_project_seed_and_an_explicit_one_is_used(
        self, runner: Any
    ) -> None:
        """``RNG_SEED if seed is None else seed``, from both branches.

        Every existing call passes an explicit seed, so the ``is None`` test was never
        taken and inverting it would go unnoticed here — while in production, where the
        scripts call these runners without a seed, it raises. ``CLAUDE.md`` makes
        ``gcpsig.config.RNG_SEED`` the single source of truth for the default, so the
        two calls below must agree, and a different seed must not.
        """
        base: dict[str, Any] = {"n_workers": 1, **_TINY}
        implicit = runner(**base)
        explicit = runner(seed=RNG_SEED, **base)
        assert implicit == explicit
        assert runner(seed=RNG_SEED + 1, **base) != explicit


class TestReplicateLevelDecomposition:
    """``level_mmds`` against ``test_a_mmd``, inside one replicate.

    A replicate reports the Test-A statistic twice: once as the scalar ``test_a_mmd``
    (the weighted sum ``level_observed @ w``) and once as the per-level vector
    ``level_mmds`` (the elementwise product ``level_observed * w``). The two are the
    same numbers, so their sum is an identity the code must satisfy — and it is the only
    thing that constrains the elementwise line, because the vector's only consumer is
    ``_median_shares``, which *renormalises* and so cannot tell a product from a
    quotient by scale alone. At c = 1 the weights are all 1 and the two spellings
    coincide; every existing curve runs at c = 1.
    """

    @pytest.mark.parametrize("c", [0.5, 1.0, 2.0])
    def test_the_level_vector_sums_to_the_reported_statistic(self, c: float) -> None:
        spec = _ReplicateSpec(
            master_seed=5,
            arm=1,
            rho=0.6,
            c_phi=c,
            replicate=0,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            B=100,
            chunk_size=3,
            with_phase5=False,
        )
        out = _run_replicate(spec)
        assert len(out.level_mmds) == spec.depth
        assert sum(out.level_mmds) == pytest.approx(out.test_a_mmd, rel=1e-9)


class TestOrchestrator:
    def test_end_to_end_tiny(self) -> None:
        # A grid strong enough that the selection is informative: every replicate rejects at every
        # c, so power is 1.0 and the tie still goes to the smallest c. It was [1e-4, 0.8], where the
        # pass-1 crossing fell between the points and the tiny harness never rejected, and the
        # selection "passed" on powers of 0.0 until uninformative selections were made to fail
        # (amendment 2026-09-24, invariants lens I4).
        result = run_event_set_calibration(
            grid=[0.5, 0.9],
            c_grid=[1.0, 2.0],
            n_replicates_curve=3,
            n_replicates_selection=3,
            n_replicates_threshold=3,
            alpha=0.2,
            alpha_type_i=0.6,
            target_power=0.5,
            seed=3,
            n_replicates_testc=0,  # four events: under the Test-C floor's 5 folds
            n_workers=1,
            **_TINY,
        )
        assert result.pass1_curve.rho_star is not None
        assert result.selection is not None and result.selection.selected_c is not None
        assert result.rho_star_final is not None
        assert result.threshold is not None
        # ρ_w(4, 60) is not a grid point in this tiny grid → gate is None.
        assert result.power_at_rho_w is None
        assert result.gate_power_at_rho_w_passed is None

    def test_the_final_curve_is_measured_at_the_selected_c(self) -> None:
        """The pass-1 reuse branch, from the side where reuse is *wrong*.

        When §9.1 selects c = 1 the orchestrator reuses the pass-1 curve, because that
        curve already is the c = 1 curve — a pure optimisation, and one that makes the
        branch invisible: re-running would produce a byte-identical result, so most
        mutations of the test simply pay for a second curve. The branch only has
        consequences when the selected c is *not* 1, and no test had ever selected one:
        the existing end-to-end case offers ``c_grid = [1.0, 2.0]`` and the tie rule
        returns the smallest tied c, which is 1.0.

        ``c_grid = [0.5, 1.0]`` selects 0.5 instead — the case the 2026-07-11 amendment
        expects in production, since the informative coordinates sit at levels 2/4 and
        the grid was extended below 1 for exactly that reason. Dropping the ``abs`` (so
        every c below 1 reads as "equal to 1") or inverting the comparison both then
        hand back the c = 1 curve while the §9.2 threshold is computed at c = 0.5.
        """
        result = run_event_set_calibration(
            grid=[0.5, 0.9],  # informative: power 1.0 at every c (see test_end_to_end_tiny)
            c_grid=[0.5, 1.0],
            n_replicates_curve=3,
            n_replicates_selection=3,
            n_replicates_threshold=3,
            alpha=0.2,
            alpha_type_i=0.6,
            target_power=0.5,
            seed=3,
            n_workers=1,
            sub_window_tau=None,  # the fixture's seed was tuned on the whole-window echo
            n_replicates_testc=0,
            **_TINY,
        )
        assert result.selection is not None and result.final_curve is not None
        assert result.selection.selected_c == 0.5, "fixture must select a c below 1"
        assert result.pass1_curve.c_phi == 1.0
        assert result.final_curve.c_phi == 0.5
        assert result.threshold is not None and result.threshold.c_phi == 0.5


class TestTestCFloor:
    FLOOR_KW: ClassVar[dict[str, Any]] = {
        "rho": 0.8,
        "c_phi": 1.0,
        "n_replicates": 1,
        # 8, not 4. At m_events = 4 the 2-fold AUC has too few attainable values and
        # saturates at exactly 0.5, so two different seeds return the same result and
        # the "an explicit seed is actually used" assertion below cannot fail. That is
        # a fixture with no resolution, not a passing test — it surfaced when the
        # 2026-08-21 per-window seeding moved the draws onto the degenerate point.
        "m_events": 8,
        "n_baseline_per_event": 1,
        "T_seconds": 40,
        "n_eggs": 4,
        "depth": 4,
        "chunk_size": 4,
        "n_outer_folds": 2,
        "n_inner_folds": 2,
    }

    def test_reports_median_auc(self) -> None:
        floor = run_test_c_auc_floor(
            rho=0.6,
            c_phi=1.0,
            n_replicates=2,
            m_events=8,
            n_baseline_per_event=1,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            seed=17,
            chunk_size=4,
        )
        assert len(floor.aucs) == 2
        assert 0.0 <= floor.median_auc <= 1.0

    def test_the_default_seed_is_the_project_seed_and_an_explicit_one_is_used(self) -> None:
        """``RNG_SEED if seed is None else seed``, in the one arm that lacked the check.

        The same two-branch test exists for the selection and threshold runners; the
        Test-C floor was left out, and it is the arm most likely to be invoked without a
        seed, since it takes no permutation budget and reads as a one-off diagnostic.
        Inverted, an explicit seed is silently ignored (every run collapses onto
        ``RNG_SEED``) and an unseeded run raises ``int(None)``.
        """
        implicit = run_test_c_auc_floor(**self.FLOOR_KW)
        assert implicit == run_test_c_auc_floor(seed=RNG_SEED, **self.FLOOR_KW)
        assert implicit != run_test_c_auc_floor(seed=RNG_SEED + 1, **self.FLOOR_KW)

    def test_the_c_seeds_the_draws_and_is_recorded(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """LA1 (chunk 4, linear; amendment 2026-09-30, second entry): Test C reads no c; the seed does.

        Oracle: the replicate seed carries ``round(c · 1e6)`` (the module's seeding scheme), so one
        seed at c = 0.5 and c = 1 simulates different windows, and one c twice the same ones. Test C
        is stubbed to return a sum of its inputs, so the check reads the draws, not a classifier
        whose AUC could tie. The record names the c the draws were seeded at, which the lock-in gate
        checks against the §9.1-selected c.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        monkeypatch.setattr(
            esc,
            "run_test_c_on_features",
            lambda X, Y, **_: SimpleNamespace(full_signature_auc=float(X.sum() + Y.sum())),
        )
        kw = {k: v for k, v in self.FLOOR_KW.items() if k != "c_phi"}
        half, again, one = (run_test_c_auc_floor(c_phi=c, seed=5, **kw) for c in (0.5, 0.5, 1.0))
        assert half.aucs == again.aucs
        assert half.aucs != one.aucs
        assert (half.c_phi, one.c_phi) == (0.5, 1.0)


class TestLevelPermResultApi:
    def test_statistic_at_c_consistency(self) -> None:
        obs = np.asarray([1.0, 2.0, 3.0])
        perm = np.ones((4, 3))
        res = LevelPermResult(level_observed=obs, level_permuted=perm, n=4, m=4, B=4)
        # c = 1 → plain sum; c = 2 → 4·1 + 16·2 + 64·3.
        assert res.statistic_at_c(1.0) == pytest.approx(6.0)
        assert res.statistic_at_c(2.0) == pytest.approx(4 + 32 + 192)

    def test_p_value_at_c_counts_the_tie_and_divides_by_b_plus_one(self) -> None:
        """``p_value_at_c`` is a second, independent copy of the Phipson–Smyth rule.

        ``TestFastPathGuardBoundaries`` pins the ``>=`` and the ``(1 + k) / (B + 1)``
        of ``fast_rbf_permutation_test``, and ``as_permutation_result`` is covered by
        the reference-equality tests — but this method spells the same two lines out
        again, and it is the one the Phase-5 per-summary arm and the whole §9.1 c-scan
        call. Both were free.

        Constructed rather than run: three permutations, one below the observed, one
        tying it exactly, one above. The count is then arithmetic, not a recording —
        ``(1 + 2) / (3 + 1)``. Dropping the tie gives 0.50, and any drift in the
        numerator shows up directly.
        """
        res = LevelPermResult(
            level_observed=np.asarray([1.0, 2.0]),
            level_permuted=np.asarray([[1.0, 2.0], [0.0, 0.0], [3.0, 4.0]]),
            n=5,
            m=5,
            B=3,
        )
        # c = 1: observed 3.0 against draws [3.0, 0.0, 7.0] — one tie, one above.
        assert res.statistic_at_c(1.0) == 3.0
        assert res.p_value_at_c(1.0) == pytest.approx(3.0 / 4.0)
        # c = 2 rescales both sides by the same level weights, so the ordering — and
        # therefore the count — is unchanged: the tie is a property of the partition.
        assert res.statistic_at_c(2.0) == 4.0 * 1.0 + 16.0 * 2.0
        assert res.p_value_at_c(2.0) == pytest.approx(3.0 / 4.0)
        # The two spellings of the same rule must agree.
        assert res.p_value_at_c(1.0) == res.as_permutation_result(1.0).p_value

    def test_a_p_value_can_reach_one_but_never_exceed_it(self) -> None:
        """Every draw at or above the observed → p = 1 exactly, the maximum.

        The numerator's leading ``1.0`` is what makes the smallest attainable p-value
        ``1 / (B + 1)`` rather than 0; inflate it and the p-value at total agreement
        leaves the unit interval, which no range assertion elsewhere would catch
        because every other fixture sits well inside it.
        """
        res = LevelPermResult(
            level_observed=np.asarray([1.0]),
            level_permuted=np.asarray([[1.0], [2.0], [3.0], [4.0]]),
            n=3,
            m=3,
            B=4,
        )
        assert res.p_value_at_c(1.0) == 1.0
        floor = LevelPermResult(
            level_observed=np.asarray([9.0]),
            level_permuted=np.asarray([[1.0], [2.0], [3.0], [4.0]]),
            n=3,
            m=3,
            B=4,
        )
        assert floor.p_value_at_c(1.0) == pytest.approx(1.0 / 5.0)


class TestPreRegisteredCalibrationGeometry:
    """The §6.8.7 defaults, and the seeding scheme's one structural requirement.

    The module's ``DEFAULT_*`` constants are the geometry the §9.1/§9.2 calibration
    actually runs at, and `scripts/study1_event_set_calibration.py` hands them straight
    to ``argparse`` as CLI defaults — so a production run inherits them without any
    caller naming a value. Nothing pinned them: every test here passes ``_TINY``
    explicitly, which is exactly why the defaults were invisible.
    """

    def test_the_geometry_matches_the_pre_registration(self) -> None:
        """Pre-reg §6.8.7 / the §12 constants table fix each of these.

        N_cal is the one with a stated reason — "era-typical" active-egg count, quoted
        in §7.8-D3 as an instrument constant read off archive metadata — so it is the
        assertion that survives a legitimate amendment of the others.
        """
        assert DEFAULT_N_CAL == 30  # §6.8.7: "N_cal = 30 (era-typical)"
        # §6.8.7: M = 467, the main-set windows Test A reads (the owner's decision of 2026-12-08,
        # item 20 (a), amendment 2026-12-08, twenty-ninth entry; "M = 465, the main-set calendar's
        # accepted events" from amendment 2026-11-30, third entry, and the nominal 450 of the
        # 512-event scrape before).
        assert DEFAULT_M_EVENTS == 467
        assert DEFAULT_N_BASELINE_PER_EVENT == 10  # §4.5 matched baselines per event
        assert DEFAULT_T_SECONDS == 900  # §6.1 headline window duration
        assert DEFAULT_DEPTH == 5  # §6.1 headline truncation depth L = 5

    def test_the_arm_slots_are_pairwise_distinct(self) -> None:
        """Two arms sharing a slot silently share their draws.

        The slot values themselves are arbitrary — only their distinctness is a
        requirement, and it is the one the module docstring's seeding scheme rests on:
        the per-replicate ``SeedSequence`` is ``[master, ARM_SLOT, ρ, c, replicate]``,
        so a collision makes two arms measured at the same (ρ, c, replicate) *the same
        simulation*. The Type-I column and the threshold batch would then be estimated
        on identical draws while reading as independent, and nothing about the numbers
        would look wrong.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        slots = {
            name: getattr(esc, name)
            for name in dir(esc)
            if name.startswith("_ARM_") and isinstance(getattr(esc, name), int)
        }
        assert len(slots) >= 7, "every arm must be represented, or this proves nothing"
        assert len(set(slots.values())) == len(slots), f"colliding arm slots: {slots}"

    def test_no_arm_slot_is_one_a_script_takes(self) -> None:
        """The scripts seed through the same ``[master, ARM_SLOT, ρ, c, replicate]`` scheme, so a
        slot one of them passes is a collision too; the module reserved theirs in a comment, which
        named three of the four (the ``scripts/`` round, chunk 3, lens 7, V7). Oracle: the
        scripts' own integer ``arm=`` arguments, to a spec or a runner, read with ``ast``."""
        import ast

        from gcpsig.controls.runners import event_set_calibration as esc

        ours = {
            getattr(esc, name)
            for name in dir(esc)
            if name.startswith("_ARM_") and isinstance(getattr(esc, name), int)
        }
        theirs: set[tuple[str, int]] = set()
        for path in sorted((Path(__file__).resolve().parents[3] / "scripts").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            constants = {
                target.id: node.value.value
                for node in tree.body
                if isinstance(node, (ast.Assign, ast.AnnAssign))
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, int)
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
                if isinstance(target, ast.Name)
            }
            for kw in ast.walk(tree):
                if isinstance(kw, ast.keyword) and kw.arg == "arm":
                    if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int):
                        theirs.add((path.name, kw.value.value))
                    elif isinstance(kw.value, ast.Name) and kw.value.id in constants:
                        theirs.add((path.name, constants[kw.value.id]))
        assert len(theirs) >= 4, f"the scripts' slots were not read: {theirs}"
        taken = sorted((name, slot) for name, slot in theirs if slot in ours)
        assert not taken, f"slots the module also uses: {taken}"


class TestSubpathFeatureIntegration:
    """Construction unit tests live in tests/paths/test_features.py; this
    class covers the engine's τ_s plumbing (the canonical function is
    gcpsig.paths.features.subpath_expected_signature)."""

    def test_curve_runs_with_tau_and_is_deterministic(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": False,
            "seed": 21,
            "sub_window_tau": 15,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b
        assert a.config_echo["sub_window_tau"] == 15
        weak, strong = a.points
        assert strong.test_a_power >= weak.test_a_power


class TestOutcome8VerdictArm:
    """§6.8(v) verdict-level control (Pass-3 finding 9 re-pointing).

    Power/routing assertions at production geometry belong to the
    calibration run (results checkpoint + docs/phase6_diagnostics.md);
    these tests cover the injection plumbing and the wrapper's
    window-bound logic at tiny geometry.
    """

    def test_sign_balanced_injection_threads_and_is_deterministic(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": True,
            "seed": 31,
            "injection": "sign_balanced",
            "sub_window_tau": 15,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b
        assert a.config_echo["injection"] == "sign_balanced"
        weak, strong = a.points
        # (v) at ρ = 0.8, N = 4: the factor cancels in the aggregate but the
        # M_b spectrum carries λ_max = 1 + ρ(N−1); Phase 5 must outrun Test A.
        assert strong.phase5_joint_power is not None and weak.phase5_joint_power is not None
        assert strong.phase5_joint_power >= weak.phase5_joint_power
        counts = (
            strong.n_both_reject,
            strong.n_test_a_only,
            strong.n_phase5_only,
            strong.n_neither,
        )
        assert all(c is not None for c in counts)
        assert sum(c for c in counts if c is not None) == strong.n_replicates

    def test_default_injection_is_generator_ii(self) -> None:
        # The injection field must default to (ii) so every pre-existing arm
        # (curve/selection/threshold/floors) is byte-identical to the
        # pre-extension engine.
        kwargs: dict[str, object] = {
            "grid": [0.8],
            "n_replicates": 2,
            "with_phase5": False,
            "seed": 5,
            **_TINY,
        }
        default = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        explicit = run_bracket_curve(
            n_workers=1,
            injection="inter_egg_correlation",
            **kwargs,  # type: ignore[arg-type]
        )
        assert default.points == explicit.points
        assert default.config_echo["injection"] == "inter_egg_correlation"

    def test_wrapper_reports_bounds_and_routing_schema(self) -> None:
        result = run_outcome8_verdict_discrimination(
            c_phi=0.5,
            grid=[1e-4, 0.8],
            dual_c1_grid=[0.8],
            n_replicates=2,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            B=100,
            chunk_size=3,
            seed=17,
            n_workers=1,
            sub_window_tau=15,
        )
        assert result.curve.config_echo["injection"] == "sign_balanced"
        assert result.curve.c_phi == 0.5
        assert result.dual_c1 is not None and result.dual_c1.c_phi == 1.0
        # Bounds are either absent or drawn from within the grid span.
        for bound in (result.detection_rho, result.deflation_rho):
            assert bound is None or 1e-4 <= bound <= 0.8
        # clean_window_exists is consistent with its definition.
        expected = result.detection_rho is not None and (
            result.deflation_rho is None or result.deflation_rho > result.detection_rho
        )
        assert result.clean_window_exists == expected
        # ρ_w(4, 60 s) is not a grid member here → no routing tuple.
        assert result.routing_at_rho_w is None
        assert result.config_echo["c_phi"] == 0.5

    def test_the_routing_table_and_the_window_verdict_when_rho_w_is_on_the_grid(self) -> None:
        """The two Outcome-8 read-outs, from the side that populates them.

        Everything the wrapper exists to report — the {1, 8} routing counts at ρ_w and
        the ``clean_window_exists`` verdict — has only ever been observed *absent*: the
        case above passes a grid that excludes ρ_w, so the lookup returns ``None``, and
        that is exactly what a lookup which can never match anything returns too. Same
        for the verdict: a rule that is False for every input agrees with the real one
        on every fixture where the window happens to be empty.

        Here ρ_w *is* a grid point (multiplying it by 1.0 is exact, which is how the
        production grid ``ρ_w × (0.2, 0.5, 1, 3, …)`` contains it), and the two
        thresholds are set so the detection pole lands strictly below the invisibility
        pole: Phase 5 crosses a 0.3 target before Test A reaches 0.7 visibility, so a
        clean window exists. Both are the *reported* outcome of the §6.8(v) control —
        the production run found the window absent, and a control that can only ever
        report "absent" is not evidence of anything.
        """
        rho_w = rho_window_equivalent(4, 60.0)
        result = run_outcome8_verdict_discrimination(
            c_phi=0.5,
            grid=[rho_w, 0.8],
            dual_c1_grid=[0.8],
            n_replicates=2,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            B=100,
            chunk_size=3,
            seed=17,
            n_workers=1,
            target_power=0.3,
            deflation_visibility=0.7,
        )
        assert result.routing_at_rho_w is not None
        assert sum(result.routing_at_rho_w) == 2, "the four cells partition the replicates"
        at_rho_w = result.curve.points[0]
        assert at_rho_w.rho == rho_w
        assert result.routing_at_rho_w == (
            at_rho_w.n_both_reject,
            at_rho_w.n_test_a_only,
            at_rho_w.n_phase5_only,
            at_rho_w.n_neither,
        )
        # Detection below invisibility ⇒ a clean Outcome-8 window.
        assert result.detection_rho is not None
        assert result.deflation_rho is None or result.deflation_rho > result.detection_rho
        assert result.clean_window_exists is True
        # Informative by the registered reading (K3): one point at 2 of 2 is significant against
        # Binomial(2, 0.05) at 0.05/2. Reaching the 0.3 target is not the rule; this said it was.
        assert result.harness_informative is True

    def test_one_replicate_is_legal_and_zero_is_not(self) -> None:
        """The wrapper's own ``n_replicates >= 1`` guard, at its boundary.

        ``run_bracket_curve`` repeats this guard downstream with the same message, so
        loosening the wrapper's copy changes nothing observable — but tightening it to
        ``>= 2`` refuses a perfectly legal single-replicate run, and nothing here had
        ever asked for one.
        """
        rho_w = rho_window_equivalent(4, 60.0)
        kwargs: dict[str, Any] = {
            "c_phi": 0.5,
            "grid": [rho_w, 0.8],
            "dual_c1_grid": [0.8],
            "m_events": 4,
            "n_baseline_per_event": 2,
            "T_seconds": 60,
            "n_eggs": 4,
            "depth": 4,
            "B": 100,
            "chunk_size": 3,
            "seed": 17,
            "n_workers": 1,
        }
        single = run_outcome8_verdict_discrimination(n_replicates=1, **kwargs)
        assert single.curve.points[0].n_replicates == 1
        with pytest.raises(ValueError, match="n_replicates must be"):
            run_outcome8_verdict_discrimination(n_replicates=0, **kwargs)


class TestTheSetLevelOutcome8TwinCarriesThePerWindowGuards:
    """Reuse lens R2 (2026-09-25): round 4 gave the per-window §6.8(v) control a
    ``harness_informative`` flag and it already had ``phase5_monotonic``; the set-level twin, whose
    absent window §7.4 records as binding, had neither.
    """

    _KW: ClassVar[dict[str, Any]] = {
        "c_phi": 0.5,
        "grid": [1e-4, 0.8],
        "dual_c1_grid": [0.8],
        "n_replicates": 2,
        "m_events": 4,
        "n_baseline_per_event": 2,
        "T_seconds": 60,
        "n_eggs": 4,
        "depth": 4,
        "chunk_size": 3,
        "seed": 17,
        "n_workers": 1,
    }

    def test_an_odd_egg_count_is_refused_at_entry(self) -> None:
        """F2 (conformance lens, 2026-09-25): the per-window twin's guard, at the set-level entry."""
        with pytest.raises(ValueError):
            run_outcome8_verdict_discrimination(B=100, **{**self._KW, "n_eggs": 5})

    def test_a_harness_that_cannot_reject_says_so(self) -> None:
        """At B = 19 no permutation p-value falls below 1/20 = alpha, so nothing can reject.

        The window then reads "absent", as the recorded production run's does; the flag is what
        tells the two apart.
        """
        dead = run_outcome8_verdict_discrimination(B=19, **self._KW)
        assert all(pt.phase5_joint_power == 0.0 for pt in dead.curve.points)
        assert dead.clean_window_exists is False
        assert dead.harness_informative is False

    @staticmethod
    def _stub_curve(
        monkeypatch: pytest.MonkeyPatch, p5: list[float], test_a_monotone: bool
    ) -> None:
        import gcpsig.controls.runners.event_set_calibration as esc

        def run(*, c_phi: float, grid: Any, **_: Any) -> Any:
            pts = [
                SimpleNamespace(rho=r, test_a_power=0.0, phase5_joint_power=q, n_both_reject=None)
                for r, q in zip(grid, p5, strict=True)
            ]
            return SimpleNamespace(points=pts, monotonic=test_a_monotone, c_phi=c_phi)

        monkeypatch.setattr(esc, "run_bracket_curve", run)

    _STUBBED: ClassVar[dict[str, Any]] = {
        "c_phi": 0.5,
        "grid": [1e-4, 0.8],
        "dual_c1_grid": [],
        "m_events": 4,
        "n_baseline_per_event": 2,
        "T_seconds": 60,
        "n_eggs": 4,
        "depth": 4,
        "chunk_size": 3,
        "seed": 17,
        "n_workers": 1,
        "B": 100,
    }

    @pytest.mark.parametrize(
        ("p5", "n", "tol", "test_a_monotone", "expected"),
        [
            ([1.0, 0.5], 2, 0.03, True, False),  # falls, though Test A's curve is monotone
            ([0.5, 1.0], 2, 0.03, False, True),  # the mirror
            ([0.5, 0.4], 20, 0.10, False, True),  # 10 -> 8, exactly 0.10 x 20: the caller's tol
            ([0.14, 0.09], 200, 0.05, False, True),  # 28 -> 18: exact on the counts
        ],
    )
    def test_phase5_monotonic_is_decided_on_the_phase5_curve(
        self,
        monkeypatch: pytest.MonkeyPatch,
        p5: list[float],
        n: int,
        tol: float,
        test_a_monotone: bool,
        expected: bool,
    ) -> None:
        """V3 (vacuity lens, 2026-09-25): the spy test below had a rising curve at every tolerance.

        So ``phase5_monotonic`` equal to Test A's ``curve.monotonic``, or to ``True``, or decided
        at the registered tolerance instead of the caller's, all passed. The curve is stubbed so
        Phase 5's verdict and Test A's disagree.
        """
        self._stub_curve(monkeypatch, p5, test_a_monotone)
        r = run_outcome8_verdict_discrimination(
            **self._STUBBED, n_replicates=n, monotonic_tolerance=tol
        )
        assert r.phase5_monotonic is expected

    @pytest.mark.parametrize(("p5", "expected"), [([0.1, 5 / 20], False), ([0.1, 6 / 20], True)])
    def test_harness_informative_is_located_at_the_callers_alpha(
        self, monkeypatch: pytest.MonkeyPatch, p5: list[float], expected: bool
    ) -> None:
        """V4, and K3 (chunk 4): at alpha 0.1 and 20 replicates on 2 points, 6 of 20 is the first
        count significant against Binomial(20, 0.1) at 0.05 / 2; 5 of 20 is not (amendment
        2026-09-28). It read "exceeds alpha", so 3 of 20 was live."""
        self._stub_curve(monkeypatch, p5, True)
        r = run_outcome8_verdict_discrimination(**self._STUBBED, n_replicates=20, alpha=0.1)
        assert r.harness_informative is expected

    def test_phase5_monotonicity_is_the_registered_rule_on_the_replicate_counts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.calibration_utils import monotone_within as real

        calls: list[tuple[list[float], float, int | None]] = []

        def spy(powers: Sequence[float], *, tolerance: float, n: int | None = None) -> bool:
            calls.append(([float(x) for x in powers], tolerance, n))
            return real(powers, tolerance=tolerance, n=n)

        monkeypatch.setattr("gcpsig.controls.runners.event_set_calibration.monotone_within", spy)
        result = run_outcome8_verdict_discrimination(B=100, monotonic_tolerance=0.03, **self._KW)
        p5 = [float(pt.phase5_joint_power) for pt in result.curve.points]  # type: ignore[arg-type]
        assert (p5, 0.03, 2) in calls
        assert result.phase5_monotonic == real(p5, tolerance=0.03, n=2)
        assert result.config_echo["monotonic_tolerance"] == 0.03


class TestTheSetLevelEntriesRefuseBeforeAnyReplicate:
    """Round 8 (linear lens, 2026-09-25): a grid out of order (L4) and a bad tolerance (L7)."""

    @staticmethod
    def _spy_replicates(monkeypatch: pytest.MonkeyPatch) -> list[int]:
        import gcpsig.controls.runners.event_set_calibration as esc

        ran: list[int] = []

        def spy(specs: Any, n_workers: int) -> Any:
            ran.append(len(specs))
            raise AssertionError("no replicate may run before the refusal")

        monkeypatch.setattr(esc, "_run_replicates", spy)
        return ran

    @pytest.mark.parametrize("grid", [[0.8, 1e-4], [1e-4, 1e-4]])
    def test_a_grid_not_strictly_ascending_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, grid: list[float]
    ) -> None:
        """L4: reversed, the set-level Outcome-8 control read Phase 5 as not monotone and its
        detection bound as at the floor, on the same curve. The per-window twin sorts its grid."""
        ran = self._spy_replicates(monkeypatch)
        with pytest.raises(ValueError):
            run_bracket_curve(c_phi=1.0, grid=grid, n_replicates=2, seed=5, n_workers=1, **_TINY)
        with pytest.raises(ValueError):
            run_outcome8_verdict_discrimination(
                c_phi=0.5, grid=grid, dual_c1_grid=[], n_replicates=2, seed=5, n_workers=1,
                **_TINY,
            )  # fmt: skip
        assert ran == []

    @pytest.mark.parametrize("bad", [-0.05, float("nan"), float("inf")])
    def test_a_bad_tolerance_is_refused(self, monkeypatch: pytest.MonkeyPatch, bad: float) -> None:
        """L7: a negative tolerance failed only after the whole curve (200 replicates, measured)."""
        ran = self._spy_replicates(monkeypatch)
        with pytest.raises(ValueError):
            run_bracket_curve(
                c_phi=1.0, grid=[1e-4, 0.8], n_replicates=2, seed=5, n_workers=1,
                monotonic_tolerance=bad, **_TINY,
            )  # fmt: skip
        with pytest.raises(ValueError):
            run_outcome8_verdict_discrimination(
                c_phi=0.5, grid=[1e-4, 0.8], dual_c1_grid=[], n_replicates=2, seed=5,
                n_workers=1, monotonic_tolerance=bad, **_TINY,
            )  # fmt: skip
        assert ran == []


class TestTheEchoRecordsTheResolvedSeed:
    def test_a_default_seed_is_echoed_as_the_seed_it_resolves_to(self) -> None:
        """The echoes said ``None`` for the default seed; the lock-in audit checks it against
        ``RNG_SEED`` (chunk-2 review finding K7, 2026-09-25). The draws are unchanged."""
        from gcpsig.controls.runners.event_set_calibration import run_event_set_calibration

        full = run_event_set_calibration(
            grid=[0.5, 0.9], c_grid=[1.0, 2.0], n_replicates_curve=3, n_replicates_selection=3,
            n_replicates_threshold=3, alpha=0.05, alpha_type_i=0.6, target_power=0.5,
            n_workers=1, n_replicates_testc=0, **_TINY,
        )  # fmt: skip
        assert full.config_echo["seed"] == RNG_SEED
        o8 = run_outcome8_verdict_discrimination(
            c_phi=0.5, grid=[1e-4, 0.8], dual_c1_grid=[], n_replicates=2, n_workers=1, **_TINY
        )
        assert o8.config_echo["seed"] == RNG_SEED


class TestTheMonotoneRuleIsTheRegisteredOne:
    """Reuse lens R1 (2026-09-25): §6.8.3's monotone tolerance had three copies.

    The one that decided the recorded PASS (``run_bracket_curve``'s literal) was neither audited
    nor recorded; setting it to 0.02 turned the recorded "monotone" false with 318 tests green.
    """

    def test_every_default_names_the_registered_constant(self) -> None:
        """Each default's *source text* names the constant; a re-typed 0.05 is how the copies drifted.

        This checked object identity (``is``). CPython merges equal float constants within one
        module, so a literal 0.05 re-typed in ``calibration_utils.py`` beside the constant passed;
        the other pins held only because their defaults live in other modules (vacuity lens V7,
        2026-09-25). The source is read with ``ast``, not matched as text.
        """
        import ast
        import textwrap

        import gcpsig.controls.calibration_utils as cu
        import gcpsig.controls.runners.power_sweep as ps

        def default_expr(fn: Any, name: str) -> str:
            node = ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
            assert isinstance(node, ast.FunctionDef)
            a = node.args
            pos = a.posonlyargs + a.args
            pairs = list(zip(pos[len(pos) - len(a.defaults) :], a.defaults, strict=True))
            pairs += [(k, d) for k, d in zip(a.kwonlyargs, a.kw_defaults, strict=True) if d]
            return next(ast.unparse(d) for arg, d in pairs if arg.arg == name)

        def assigned(mod: Any, name: str) -> str:
            for node in ast.parse(inspect.getsource(mod)).body:
                if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name:
                    assert node.value is not None
                    return ast.unparse(node.value)
            raise KeyError(name)

        assert assigned(ps, "DEFAULT_MONOTONIC_TOLERANCE") == "MONOTONE_TOLERANCE"
        assert default_expr(run_bracket_curve, "monotonic_tolerance") == "MONOTONE_TOLERANCE"
        assert (
            default_expr(run_outcome8_verdict_discrimination, "monotonic_tolerance")
            == "MONOTONE_TOLERANCE"
        )
        assert default_expr(ps.run_power_sweep, "monotonic_tolerance") == (
            "DEFAULT_MONOTONIC_TOLERANCE"
        )
        assert default_expr(ps.run_outcome8_control, "monotonic_tolerance") == (
            "DEFAULT_MONOTONIC_TOLERANCE"
        )
        assert default_expr(cu.PowerCurveResult.is_monotonic_increasing, "tolerance") == (
            "MONOTONE_TOLERANCE"
        )
        assert default_expr(cu.monotone_within, "tolerance") == "MONOTONE_TOLERANCE"

    def test_the_curve_decides_on_its_counts_and_records_its_tolerance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The curve JSON behind the recorded PASS carries no tolerance; a new one does."""
        from gcpsig.controls.calibration_utils import monotone_within as real

        calls: list[tuple[list[float], float, int | None]] = []

        def spy(powers: Sequence[float], *, tolerance: float, n: int | None = None) -> bool:
            calls.append(([float(x) for x in powers], tolerance, n))
            return real(powers, tolerance=tolerance, n=n)

        monkeypatch.setattr("gcpsig.controls.runners.event_set_calibration.monotone_within", spy)
        r = run_bracket_curve(
            c_phi=1.0,
            grid=[1e-4, 1.5e-4],
            n_replicates=4,
            with_phase5=False,
            seed=7,
            n_workers=1,
            monotonic_tolerance=0.03,
            **_TINY,
        )
        assert calls == [([pt.test_a_power for pt in r.points], 0.03, 4)]
        assert r.config_echo["monotonic_tolerance"] == 0.03


class TestChunkSizeIsAMemoryKnob:
    """`chunk_size` must not reach a number. Until 2026-08-21 it did.

    The module's determinism claim reads "Same tuple ⇒ byte-identical replicate,
    independent of ``n_workers``" — true, and the wrong reassurance. ``n_workers`` was
    safe; ``chunk_size`` was not, and it is the parameter a reader would change for
    memory on a large run. Measured before the fix, at one seed and one geometry:
    checksums 300435 / 46200 / 43865 / 22315 at chunk sizes 3 / 4 / 7 / 500. Not a
    perturbation — different numbers entirely.

    Two couplings caused it, and both are pinned here. `_simulate_group` spawned its
    seeds *per chunk*, so the chunk count decided every child stream; and the null
    cells' flat draw asks for ``count * n_eggs`` columns at once, so a window's values
    depended on how many windows shared its batch. The null arm is therefore not a
    duplicate of the relational one — it is the arm that exercises the second coupling.

    Nothing in the suite could see this: every calibration test fixes one chunk size,
    so the parameter was free.
    """

    GEOMETRY: ClassVar[dict[str, int]] = {"n_windows": 12, "T_seconds": 60, "n_eggs": 6, "depth": 4}

    @pytest.mark.parametrize("rho", [1e-3, 0.0], ids=["relational", "null"])
    def test_chunk_size_is_a_memory_knob_not_a_seeding_parameter(self, rho: float) -> None:
        from gcpsig.controls.runners.event_set_calibration import _simulate_group

        def run(chunk_size: int) -> np.ndarray:
            feats, _, _ = _simulate_group(
                rho=rho,
                seed_seq=np.random.SeedSequence(20260821),
                chunk_size=chunk_size,
                with_triples=False,
                **self.GEOMETRY,  # type: ignore[arg-type]
            )
            return feats

        # 1 and 12 straddle the window count: every window its own chunk, and all in one.
        reference = run(1)
        assert np.isfinite(reference).all() and reference.any(), "fixture must produce signal"
        for chunk_size in (3, 4, 7, 12, 500):
            np.testing.assert_array_equal(
                run(chunk_size),
                reference,
                err_msg=f"chunk_size={chunk_size} changed the output; it is a memory knob",
            )

    def test_the_triples_arm_is_chunk_invariant_too(self) -> None:
        """Phase-5 M_b summaries are computed in the same chunk pass, so they inherit it."""
        from gcpsig.controls.runners.event_set_calibration import _simulate_group

        def run(chunk_size: int) -> np.ndarray:
            _, triples, _ = _simulate_group(
                rho=1e-3,
                seed_seq=np.random.SeedSequence(4242),
                chunk_size=chunk_size,
                with_triples=True,
                **self.GEOMETRY,  # type: ignore[arg-type]
            )
            assert triples is not None
            return triples

        np.testing.assert_array_equal(run(5), run(1))
        np.testing.assert_array_equal(run(500), run(1))


class TestDegenerateShareCount:
    """The count `_median_shares` now returns alongside the profile.

    A replicate whose total MMD² is ≤ 0 contributes an all-zero share vector to the median.
    That convention is inherited from `gcpsig.supervised.test_b` and is retained — changing
    it would move recorded numbers. What changed on 2026-08-25 is that the count is
    **returned rather than discarded**, so a caller cannot report a share profile without
    also reporting how many replicates contributed nothing but zeros to it.

    Measured at the §9.2 threshold operating point the rate is 1% and the medians move only
    in the fourth decimal; at a weak cell (80 vs 80 windows) the sibling harness ran 36%
    degenerate with a level-5 share range of [−3.66, 14.20]. The rate is a property of the
    operating point, not of the code, which is exactly why it has to be reported rather than
    assumed small (`docs/phase6_diagnostics.md` 2026-08-25).
    """

    def test_counts_every_non_positive_total(self) -> None:
        rows = np.asarray(
            [
                [1.0, 3.0],  # total  4.0  → contributes a real profile
                [-2.0, 1.0],  # total -1.0  → degenerate
                [0.0, 0.0],  # total  0.0  → degenerate (the boundary is `> 0`, not `>=`)
                [2.0, 2.0],  # total  4.0
            ],
            dtype=np.float64,
        )
        shares, n_degenerate = _median_shares(rows)
        assert n_degenerate == 2
        assert len(shares) == 2

    def test_reports_zero_when_every_replicate_is_healthy(self) -> None:
        """The other side: a count that is always non-zero would be as useless as none."""
        rows = np.asarray([[1.0, 3.0], [2.0, 2.0]], dtype=np.float64)
        assert _median_shares(rows)[1] == 0

    def test_the_zero_rows_are_still_pooled_into_the_median(self) -> None:
        """Pinning the convention, so a future reader does not "fix" it and move a number.

        Three healthy rows at share (0.25, 0.75) and two degenerate rows give a median of
        (0.25, 0.75) — the zeros are in the sample and drag the median toward 0 as soon as
        they are the majority. Dropping them here would change the §9.2 correlational
        profile the pre-registration records.
        """
        rows = np.asarray(
            [[1.0, 3.0], [1.0, 3.0], [1.0, 3.0], [-1.0, 0.0], [-1.0, 0.0]], dtype=np.float64
        )
        shares, n_degenerate = _median_shares(rows)
        assert n_degenerate == 2
        assert shares == pytest.approx((0.25, 0.75))

        majority_degenerate = np.asarray([[1.0, 3.0], [-1.0, 0.0], [-1.0, 0.0]], dtype=np.float64)
        pooled, n_deg = _median_shares(majority_degenerate)
        assert n_deg == 2
        assert pooled == pytest.approx((0.0, 0.0)), "zeros must still dominate the median"


class TestReplicateDefaultsAreTheResolutionFloors:
    """The producers and the driver default to the resolution rule's floors, which the gate enforces.

    They defaulted to 200 for the §9.1 selection and 100 for the curves, and nothing checked either:
    the record's selection ran at 2,000 only because a flag said so, and a 200-replicate Type-I arm
    had once selected the wrong c (amendment 2026-08-24; review finding I1; amendment 2026-09-25,
    eighth entry). The expected values are literals: 100 × 0.95/0.05, 2 / 0.05², 100 × 0.9/0.1 and
    100 × 0.8/0.2.
    """

    def test_the_producer_defaults(self) -> None:
        import inspect

        from gcpsig.controls.runners import event_set_calibration as esc

        def default(func: Any, name: str) -> Any:
            return inspect.signature(func).parameters[name].default

        assert default(esc.run_c_selection, "n_replicates") == 1_900
        assert default(esc.run_bracket_curve, "n_replicates") == 800
        assert default(esc.run_outcome8_verdict_discrimination, "n_replicates") == 900
        assert default(esc.run_event_set_calibration, "n_replicates_selection") == 1_900
        assert default(esc.run_event_set_calibration, "n_replicates_curve") == 800

    def test_the_driver_defaults(self) -> None:
        import importlib.util

        repo = Path(__file__).resolve().parents[3]
        spec = importlib.util.spec_from_file_location(
            "study1_event_set_calibration", repo / "scripts" / "study1_event_set_calibration.py"
        )
        assert spec is not None and spec.loader is not None
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        args = driver._parser().parse_args(["--stage", "all"])
        assert args.n_replicates_selection == 1_900
        assert args.n_replicates_curve == 800
        assert args.n_replicates_o8 == 900
        assert args.n_replicates_phase5_floor == 400


class TestTheStagesEchoWhatTheyRan:
    """The selection, the threshold and the Test-C floor record their geometry and seed.

    They recorded only B, so a selection re-run at another seed or M could not be told from the
    registered one at lock-in (review finding S2; amendment 2026-09-25, ninth entry).
    """

    def test_each_stage_echoes_its_geometry_and_resolved_seed(self) -> None:
        from gcpsig.controls.runners import event_set_calibration as esc

        common = {**_TINY, "seed": None, "n_workers": 1}
        expected = {
            "m_events": _TINY["m_events"],
            "n_baseline_per_event": _TINY["n_baseline_per_event"],
            "T_seconds": _TINY["T_seconds"],
            "n_eggs": _TINY["n_eggs"],
            "depth": _TINY["depth"],
            "seed": RNG_SEED,
            # The registered τ_s*, the producers' default since chunk 4's K8 (it was None).
            "sub_window_tau": 3,
        }
        sel = esc.run_c_selection(rho_selection=0.5, c_grid=[1.0], n_replicates=2, **common)
        thr = esc.run_threshold_batch(rho=0.5, c_phi=1.0, n_replicates=2, **common)
        assert {k: sel.config_echo[k] for k in expected} == expected
        assert sel.config_echo["n_replicates"] == 2
        assert {k: thr.config_echo[k] for k in expected} == expected
        assert thr.config_echo["n_replicates"] == 2

    def test_a_phase5_point_records_the_quartiles_of_its_median(self) -> None:
        """The §6.7 floor is a median; the resolution rule reads its spread (S5)."""
        from gcpsig.controls.runners import event_set_calibration as esc

        curve = esc.run_bracket_curve(
            c_phi=1.0, grid=[0.5], n_replicates=4, with_phase5=True, seed=3, n_workers=1, **_TINY
        )
        point = curve.points[0]
        assert point.phase5_joint_mmd_iqr is not None and point.median_phase5_joint_mmd is not None
        q1, q3 = point.phase5_joint_mmd_iqr
        assert q1 <= point.median_phase5_joint_mmd <= q3

    def test_the_outcome8_grids_are_the_registered_multiples_of_rho_w(self) -> None:
        """The grids the 2026-08-24 run used, registered by amendment 2026-09-25, ninth entry (S4)."""
        from gcpsig.controls.runners import event_set_calibration as esc

        assert esc.OUTCOME8_GRID_MULTIPLES == (0.2, 0.5, 1.0, 3.0, 9.0, 27.0, 81.0)
        assert esc.OUTCOME8_DUAL_C1_MULTIPLES == (1.0, 27.0)


def _must_not_run(calls: list[int]) -> Callable[..., Any]:
    """A stand-in for a producer that a refusal must come before: it records the call and fails.

    It returned ``None``, so a dropped refusal died by an ``AttributeError`` on that ``None``, not
    by the test's own oracle (chunk 4, linear pass C).
    """

    def ran(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(1)
        raise AssertionError("a replicate ran before the refusal")

    return ran


def _load_driver() -> Any:
    import importlib.util

    repo = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "study1_event_set_calibration_k2", repo / "scripts" / "study1_event_set_calibration.py"
    )
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


class TestTheVerdictWriters:
    """K2 (chunk 4, 2026-09-28): the event-set and set-level §6.8(v) verdicts had no writer.

    The orchestrator never measured the two §9 floors, so its verdict was refused at every
    argument, and the driver's stages carried no provenance. Oracles: the gate's own floor and
    linkage checks; JSON round-trip identity; and the staged driver's assembled verdict against the
    in-process orchestrator on the same arguments, which build it by one rule.
    """

    _GEO: ClassVar[dict[str, Any]] = {
        "m_events": 8, "n_baseline_per_event": 1, "T_seconds": 60, "n_eggs": 4, "depth": 5,
        "B": 100, "seed": 3, "n_workers": 1, "sub_window_tau": 3,
    }  # fmt: skip
    _ORCH: ClassVar[dict[str, Any]] = {
        "grid": [0.5, 0.9], "c_grid": [0.5, 1.0], "n_replicates_curve": 3,
        "n_replicates_selection": 3, "n_replicates_threshold": 3,
        "n_replicates_phase5_floor": 3, "n_replicates_testc": 2,
        # Three replicates put Type-I on {0, 1/3, …}; the orchestrator tests' 0.6 lets a c pass.
        "alpha_type_i": 0.6,
    }  # fmt: skip

    def _orchestrated(self) -> Any:
        return run_event_set_calibration(**self._ORCH, **self._GEO)

    def test_a_phase5_that_never_crosses_draws_no_floor_and_one_testc_replicate_runs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No ρ*_P5 means no Phase-5 floor stage; a Test-C floor of one replicate is still drawn.

        The fixture's Phase 5 does cross, so its ρ*_P5 is removed from the curves the orchestrator
        reads; the floor stage is the only run at the floor's arm. ``n_replicates_testc = 1`` sits
        on the stage's boundary. Both cells survived the chunk-4 campaign (cr4b).
        """
        import dataclasses

        import gcpsig.controls.runners.event_set_calibration as esc

        real = esc.run_bracket_curve
        arms: list[int] = []

        def no_phase5_crossing(**kw: Any) -> Any:
            arms.append(kw.get("arm", 1))
            return dataclasses.replace(real(**kw), phase5_rho_star=None)

        monkeypatch.setattr(esc, "run_bracket_curve", no_phase5_crossing)
        result = run_event_set_calibration(**{**self._ORCH, "n_replicates_testc": 1}, **self._GEO)
        assert result.phase5_floor is None
        assert esc._ARM_PHASE5_FLOOR not in arms
        assert result.testc_floor is not None and result.testc_floor.n_replicates == 1

    def test_the_selection_records_each_powers_binomial_standard_error(self) -> None:
        selection = self._orchestrated().selection
        n = self._ORCH["n_replicates_selection"]
        for c, p in selection.power_by_c.items():
            assert selection.power_se_by_c[c] == pytest.approx(math.sqrt(p * (1 - p) / n))

    @pytest.mark.parametrize(
        ("power", "monotonic", "gate"),
        [(0.80, True, True), (0.79, True, False), (0.85, False, False)],
        ids=["at_the_target", "just_below", "not_monotone"],
    )
    def test_the_6_8_3_gate_reads_power_at_rho_w_against_the_target(
        self, power: float, monotonic: bool, gate: bool
    ) -> None:
        """§6.8.3: power at ρ_w at least the target and the curve monotone. The target itself
        passes; the campaign's ``>=`` → ``>`` and ``and`` → ``or`` survived (cr4b)."""
        import dataclasses

        from gcpsig.controls.runners.event_set_calibration import assemble_event_set_result

        good = self._orchestrated()
        echo = good.config_echo
        rho_w = rho_window_equivalent(int(echo["n_eggs"]), float(echo["T_seconds"]))
        point = dataclasses.replace(good.final_curve.points[0], rho=rho_w, test_a_power=power)
        final = dataclasses.replace(good.final_curve, points=(point,), monotonic=monotonic)
        result = assemble_event_set_result(
            pass1=good.pass1_curve,
            selection=good.selection,
            final_curve=final,
            threshold=None,
            phase5_floor=None,
            testc_floor=None,
            config_echo=echo,
        )
        assert result.power_at_rho_w == power
        assert result.gate_power_at_rho_w_passed is gate

    def test_the_orchestrator_measures_both_floors_and_the_gate_accepts_them(self) -> None:
        import dataclasses

        from gcpsig.controls.runners import aggregator

        result = self._orchestrated()
        assert result.phase5_floor is not None and result.testc_floor is not None
        loaded = json.loads(json.dumps(dataclasses.asdict(result)))
        assert [
            f for f in aggregator._floor_failures(loaded) if "replicates" not in f
        ] == []  # the tiny counts are under the floors; nothing else is refused
        # The two-point test grid is not the registered 11-point one; every other linkage holds.
        assert [
            f for f in aggregator._event_set_linkage_failures(loaded) if "registered" not in f
        ] == []

    def test_each_floor_is_drawn_at_its_registered_c(self) -> None:
        """LA1 (chunk 4, linear; amendment 2026-09-30, second entry): each floor's seed reads a c.

        Oracle: §6.8 draws the Test-C floor at the §9.1-selected c and the Phase-5 floor at c = 1
        (:data:`PHASE5_FLOOR_C_PHI`), and the lock-in gate checks each record against its own. The
        fixture selects c = 0.5, so the two differ and a floor drawn at the other's c is seen.
        """
        result = self._orchestrated()
        assert result.selection is not None and result.selection.selected_c == 0.5, "fixture"
        assert result.testc_floor is not None and result.testc_floor.c_phi == 0.5
        assert result.phase5_floor is not None
        assert result.phase5_floor.c_phi == PHASE5_FLOOR_C_PHI == 1.0

    def test_a_result_survives_the_json_round_trip(self) -> None:
        import dataclasses

        from gcpsig.controls.runners.event_set_calibration import (
            EventSetCalibrationResult,
            rebuild_result,
        )

        result = self._orchestrated()
        loaded = json.loads(json.dumps(dataclasses.asdict(result)))
        assert rebuild_result(EventSetCalibrationResult, loaded) == result

    def test_a_negative_test_c_count_is_refused_before_any_curve(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """0 opts out of the Test-C floor; below 0 is not a count."""
        from gcpsig.controls.runners import event_set_calibration as esc

        calls: list[int] = []
        monkeypatch.setattr(esc, "run_bracket_curve", _must_not_run(calls))
        with pytest.raises(ValueError):
            run_event_set_calibration(**{**self._ORCH, "n_replicates_testc": -1}, **self._GEO)
        assert calls == []

    def test_rebuild_refuses_a_record_missing_a_required_field(self) -> None:
        from gcpsig.controls.runners.event_set_calibration import TestCFloorResult, rebuild_result

        with pytest.raises(ValueError):
            rebuild_result(TestCFloorResult, {"rho": 0.1, "c_phi": 1.0, "n_replicates": 2})

    @staticmethod
    def _failing_selection(**kwargs: Any) -> Any:
        """The real §9.1 selection, recorded as failed: the branch a real run reaches by chance."""
        import dataclasses

        real = run_c_selection(**{**kwargs, "alpha_type_i": 0.6})
        return dataclasses.replace(
            real, selected_c=None, selection_failed=True, selection_failure_reason="forced"
        )

    def test_a_failed_calibration_returns_its_failure_record(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """S5 (chunk 4): a failed §9.1 raised, and the lock-in record read "verdict missing".

        Oracle: §10's documented failure, recorded as far as it ran — pass 1 and the failed
        selection, and nothing that needs a selected c.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        monkeypatch.setattr(esc, "run_c_selection", self._failing_selection)
        result = run_event_set_calibration(**self._ORCH, **self._GEO)
        assert result.selection is not None and result.selection.selected_c is None
        assert result.pass1_curve.rho_star is not None
        assert (result.final_curve, result.threshold, result.phase5_floor, result.testc_floor) == (
            None,
            None,
            None,
            None,
        )
        assert (
            result.rho_star_final,
            result.power_at_rho_w,
            result.gate_power_at_rho_w_passed,
        ) == (
            None,
            None,
            None,
        )

    def test_a_pass1_without_rho_star_returns_pass1_alone(self) -> None:
        """S5: ρ* undefined — the selection never runs, and the record says so."""
        result = run_event_set_calibration(**{**self._ORCH, "grid": [1e-9, 2e-9]}, **self._GEO)
        assert result.pass1_curve.rho_star is None
        assert result.selection is None and result.final_curve is None

    def test_the_staged_driver_writes_the_orchestrators_failure_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """S5: the driver wrote nothing on a failed selection; now the same record as in-process."""
        import dataclasses

        from gcpsig.controls.runners import event_set_calibration as esc

        driver = _load_driver()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(driver, "run_c_selection", self._failing_selection)
        base = self._BASE(tmp_path)
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "all", *base])
        with pytest.raises(SystemExit):
            driver.main()  # a failed selection exits non-zero, as before
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "write-verdicts", *base])
        driver.main()
        envelope = json.loads((tmp_path / "verdicts" / "event_set.json").read_text())
        monkeypatch.setattr(esc, "run_c_selection", self._failing_selection)
        expected = json.loads(json.dumps(dataclasses.asdict(self._orchestrated())))
        assert envelope["result"] == expected
        assert envelope["result"]["final_curve"] is None

    @pytest.mark.parametrize(
        "cell",
        [
            "selection_without_rho_star",
            "no_selection_with_rho_star",
            "final_without_selected_c",
            "selected_c_without_final",
            "threshold_without_final",
            "phase5_floor_without_final",
            "testc_floor_without_final",
        ],
    )
    def test_assembly_refuses_stages_that_are_not_one_run(self, cell: str) -> None:
        """S5: a failure record carries only what ran, and a success record everything.

        Each cell breaks one condition alone (chunk 4, linear LC7): the selection without ρ* was
        a successful one, which the successful-selection-needs-a-final-curve check refused as
        well, and the one floor cell supplied a threshold, so neither floor was ever refused.
        """
        import dataclasses

        from gcpsig.controls.runners.event_set_calibration import assemble_event_set_result

        good = self._orchestrated()
        assert good.selection is not None and good.final_curve is not None
        failed = dataclasses.replace(good.selection, selected_c=None, selection_failed=True)
        no_rho = dataclasses.replace(good.pass1_curve, rho_star=None)
        parts: dict[str, Any] = {
            "pass1": good.pass1_curve,
            "selection": good.selection,
            "final_curve": good.final_curve,
            "threshold": None,
            "phase5_floor": None,
            "testc_floor": None,
            "config_echo": good.config_echo,
        }
        changes = {
            "selection_without_rho_star": {
                "pass1": no_rho,
                "selection": failed,
                "final_curve": None,
            },
            "no_selection_with_rho_star": {"selection": None, "final_curve": None},
            "final_without_selected_c": {"selection": failed},
            "selected_c_without_final": {"final_curve": None},
            **{
                f"{name}_without_final": {
                    "selection": failed,
                    "final_curve": None,
                    name: getattr(good, name),
                }
                for name in ("threshold", "phase5_floor", "testc_floor")
            },
        }[cell]
        assert None not in (good.threshold, good.phase5_floor, good.testc_floor), "fixture"
        with pytest.raises(ValueError):
            assemble_event_set_result(**{**parts, **changes})

    def test_rebuild_refuses_any_key_set_but_the_classs_own(self) -> None:
        """I5 (chunk 4): a checkpoint from older code was rebuilt with its new fields defaulted.

        Oracle: a record's keys are exactly its class's fields. A threshold checkpoint written before
        ``n_degenerate_shares_unscaled`` existed was rebuilt with 0 beside per-replicate rows showing
        one, and stamped with a commit that never computed it; an unknown key was dropped.
        """
        import dataclasses

        from gcpsig.controls.runners.event_set_calibration import (
            ThresholdBatchResult,
            rebuild_result,
        )

        threshold = self._orchestrated().threshold
        assert threshold is not None
        record = json.loads(json.dumps(dataclasses.asdict(threshold)))
        assert rebuild_result(ThresholdBatchResult, record) == threshold
        defaulted = [
            f.name
            for f in dataclasses.fields(ThresholdBatchResult)
            if f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING
        ]
        assert "n_degenerate_shares_unscaled" in defaulted
        for name in defaulted:
            with pytest.raises(ValueError):
                rebuild_result(ThresholdBatchResult, {k: v for k, v in record.items() if k != name})
        with pytest.raises(ValueError):
            rebuild_result(ThresholdBatchResult, {**record, "from_newer_code": 1})

    def test_write_verdicts_refuses_a_writer_at_other_code(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """I5 (chunk 4): the writer assembles with its own code and stamps the stages' commit.

        So it must run at that commit, clean, or it vouches for code that computed nothing.
        """
        driver = _load_driver()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(
            driver, "run_c_selection", functools.partial(run_c_selection, alpha_type_i=0.6)
        )
        base = self._BASE(tmp_path)
        for stage in ("all", "testc-floor"):
            monkeypatch.setattr(sys, "argv", ["driver", "--stage", stage, *base])
            driver.main()
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "write-verdicts", *base])
        for writer in (("b" * 40, False), ("a" * 40, True), ("a" * 40, None)):
            monkeypatch.setattr(driver, "_source_state", lambda w=writer: w)
            with pytest.raises(SystemExit):
                driver.main()
            assert not (tmp_path / "verdicts" / "event_set.json").exists()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        driver.main()
        assert (tmp_path / "verdicts" / "event_set.json").exists()

    def test_the_driver_refuses_a_foreign_gcpsig(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """I6 (chunk 4): the driver read its own repository while another checkout's code ran.

        Through the real ``_source_state``: a repository mismatch refuses before any stage, and
        otherwise the state is the imported code's (``_verdict.source_state``).
        """
        driver = _load_driver()
        seen: list[Any] = []

        def state(**kwargs: Any) -> tuple[str, bool]:
            seen.append(kwargs)
            return ("c" * 40, False)

        monkeypatch.setattr(driver, "source_state", state)
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: None)
        assert driver._source_state() == ("c" * 40, False)
        # S6: the driver's own file is read for dirt too; it assembles and stamps what it records.
        assert [Path(p).name for p in seen[0]["also"]] == ["study1_event_set_calibration.py"]
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: "elsewhere")
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "curve", *self._BASE(tmp_path)])
        with pytest.raises(SystemExit):
            driver.main()
        assert not (tmp_path / "curve_pass1_c1.json").exists()

    def test_a_pass1_curve_without_rho_star_exits_non_zero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """I8 (chunk 4): a missing ρ* printed "done." and exited 0; a failed selection exits 1."""
        driver = _load_driver()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        # Far below the edge: three replicates all rejecting at α 0.05 is a 1-in-8,000 draw.
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (1e-9, 2e-9))
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "all", *self._BASE(tmp_path)])
        with pytest.raises(SystemExit) as exited:
            driver.main()
        assert exited.value.code not in (0, None)
        assert (
            json.loads((tmp_path / "curve_pass1_c1.json").read_text())["result"]["rho_star"] is None
        )

    @pytest.mark.parametrize("n", [0, -1])
    def test_a_count_below_one_is_refused_at_every_producer(
        self, n: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """I8 (chunk 4): the same degenerate count raised four different ways, or returned NaN.

        ``run_c_selection`` divided by zero, ``run_threshold_batch`` raised numpy's ``AxisError``
        (in the orchestrator only after pass 1, the selection and the final curve had run), and
        ``run_test_c_auc_floor`` returned an empty AUC tuple with a NaN median.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        tiny = {k: v for k, v in self._GEO.items() if k != "n_workers"}
        with pytest.raises(ValueError):
            esc.run_c_selection(rho_selection=0.5, n_replicates=n, **tiny)
        with pytest.raises(ValueError):
            esc.run_threshold_batch(rho=0.5, c_phi=1.0, n_replicates=n, **tiny)
        with pytest.raises(ValueError):
            esc.run_test_c_auc_floor(
                rho=0.5, c_phi=1.0, n_replicates=n, **{k: v for k, v in tiny.items() if k != "B"}
            )
        calls: list[int] = []
        monkeypatch.setattr(esc, "run_bracket_curve", _must_not_run(calls))
        for name in (
            "n_replicates_curve",
            "n_replicates_selection",
            "n_replicates_threshold",
            "n_replicates_phase5_floor",
        ):
            with pytest.raises(ValueError):
                run_event_set_calibration(**{**self._ORCH, name: n}, **self._GEO)
        assert calls == []

    @pytest.mark.parametrize(
        "grid", [(), (0.5, 0.5), (0.5, math.nan), (0.0, 1.0), (1.0, math.inf), (-0.5, 1.0)]
    )
    def test_a_bad_c_grid_is_refused_before_any_replicate(
        self, grid: tuple[float, ...], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Carried (chunk 4, linear): the orchestrator checked its grid only after pass 1.

        A repeated c was not refused at all: both selection arms ran in full and the tie-break
        failed. Oracle: every entry refuses before any replicate runs.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        with pytest.raises(ValueError):
            esc.validate_c_grid(grid)
        calls: list[int] = []
        monkeypatch.setattr(esc, "_run_replicates_level", _must_not_run(calls))
        monkeypatch.setattr(esc, "run_bracket_curve", _must_not_run(calls))
        tiny = {k: v for k, v in self._GEO.items() if k != "n_workers"}
        with pytest.raises(ValueError):
            esc.run_c_selection(rho_selection=0.5, c_grid=grid, n_replicates=3, **tiny)
        with pytest.raises(ValueError):
            run_event_set_calibration(**{**self._ORCH, "c_grid": grid}, **self._GEO)
        assert calls == []
        assert esc.validate_c_grid((0.5, 1.0)) == (0.5, 1.0)

    @pytest.mark.parametrize(
        ("stages", "ok"),
        [
            ({"a": {"git_commit": "c" * 40, "git_dirty": False}}, True),
            ({"a": {"git_commit": "c" * 40, "git_dirty": False},
              "b": {"git_commit": "d" * 40, "git_dirty": False}}, False),
            ({"a": {"git_commit": "c" * 40, "git_dirty": True}}, False),
            ({"a": {"git_commit": "c" * 40, "git_dirty": None}}, False),
            ({"a": {"git_commit": "unknown", "git_dirty": False}}, False),
            ({"a": {"git_dirty": False}}, False),
        ],
    )  # fmt: skip
    def test_stages_must_share_one_clean_commit(
        self, stages: dict[str, dict[str, Any]], ok: bool
    ) -> None:
        from gcpsig.controls.runners.event_set_calibration import stages_commit

        if ok:
            assert stages_commit(stages) == "c" * 40
        else:
            with pytest.raises(ValueError):
                stages_commit(stages)

    def test_the_staged_driver_writes_the_orchestrators_verdict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        driver = _load_driver()
        commit = "a" * 40
        monkeypatch.setattr(driver, "_source_state", lambda: (commit, False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(
            driver, "run_c_selection", functools.partial(run_c_selection, alpha_type_i=0.6)
        )
        base = [
            "--out-dir", str(tmp_path), "--seed", "3", "--workers", "1", "--b", "100",
            "--m-events", "8", "--n-baseline", "1", "--n-eggs", "4", "--t-seconds", "60",
            "--n-replicates-curve", "3", "--n-replicates-selection", "3",
            "--n-replicates-threshold", "3", "--n-replicates-phase5-floor", "3",
            "--n-replicates-testc", "2", "--c-grid", "0.5,1.0", "--tau", "3",
        ]  # fmt: skip
        for stage in ("all", "testc-floor", "write-verdicts"):
            monkeypatch.setattr(sys, "argv", ["driver", "--stage", stage, *base])
            driver.main()
        envelope = json.loads((tmp_path / "verdicts" / "event_set.json").read_text())
        assert envelope["git_commit"] == commit
        assert envelope["control_id"] == "§6.8.7+§9.1+§9.2 (event-set)"
        import dataclasses

        expected = json.loads(json.dumps(dataclasses.asdict(self._orchestrated())))
        assert envelope["result"] == expected

    @pytest.mark.parametrize("writer", ["a" * 40, "b" * 40])
    def test_the_driver_refuses_stages_from_two_commits(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, writer: str
    ) -> None:
        """K2: pass 1 at A, the Test-C floor at B; neither writer may stamp the mix.

        At B the writer-state check refuses on its own, so the writer runs at A too, where only
        ``stages_commit`` over every stage refuses (chunk 4, linear LC3).
        """
        driver = _load_driver()
        commits = iter(["a" * 40] * 50 + ["b" * 40] * 50)
        monkeypatch.setattr(driver, "_source_state", lambda: (next(commits), False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(
            driver, "run_c_selection", functools.partial(run_c_selection, alpha_type_i=0.6)
        )
        base = [
            "--out-dir", str(tmp_path), "--seed", "3", "--workers", "1", "--b", "100",
            "--m-events", "8", "--n-baseline", "1", "--n-eggs", "4", "--t-seconds", "60",
            "--n-replicates-curve", "3", "--n-replicates-selection", "3",
            "--n-replicates-threshold", "3", "--n-replicates-phase5-floor", "3",
            "--n-replicates-testc", "2", "--c-grid", "0.5,1.0", "--tau", "3",
        ]  # fmt: skip
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "all", *base])
        driver.main()
        commits = iter(["b" * 40] * 50)
        monkeypatch.setattr(driver, "_source_state", lambda: (next(commits), False))
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "testc-floor", *base])
        driver.main()
        monkeypatch.setattr(driver, "_source_state", lambda: (writer, False))
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "write-verdicts", *base])
        with pytest.raises(SystemExit):
            driver.main()
        assert not (tmp_path / "verdicts" / "event_set.json").exists()

    def test_a_stage_refuses_when_the_source_moves_while_it_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """C5 (chunk 4): the commit was read at write time, after the stage had run.

        A commit landing mid-stage then stamped the stage with code it never ran, clean, and the
        writer accepted it. The process's start state is recorded, and a stage whose source moved
        writes nothing.
        """
        driver = _load_driver()
        states = iter([("a" * 40, False)] + [("b" * 40, False)] * 20)
        monkeypatch.setattr(driver, "_source_state", lambda: next(states))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "curve", *self._BASE(tmp_path)])
        with pytest.raises(SystemExit):
            driver.main()
        assert not (tmp_path / "curve_pass1_c1.json").exists()

    def test_a_skipped_phase5_floor_is_assembled_as_undefined(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """C8 (chunk 4): the skip sentinel carried no commit, so the writer refused it as such.

        With provenance on the sentinel, the verdict is written with no Phase-5 floor. Where Phase 5
        never crosses, that floor is undefined, not missing, and the gate accepts it (I2; amendment
        2026-09-28, fourth entry). This said the gate refuses it, which held only because the
        tamper left the curve's points crossing (chunk 4, linear LC6); the points now agree.
        """
        driver = _load_driver()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(
            driver, "run_c_selection", functools.partial(run_c_selection, alpha_type_i=0.6)
        )
        base = self._BASE(tmp_path)
        monkeypatch.setattr(sys, "argv", ["driver", "--stage", "all", *base])
        driver.main()
        final = tmp_path / (
            "curve_final.json"
            if (tmp_path / "curve_final.json").exists()
            else "curve_pass1_c1.json"
        )
        doc = json.loads(final.read_text())
        doc["result"]["phase5_rho_star"] = None  # Phase 5 never crosses, at any point
        for point in doc["result"]["points"]:
            point["phase5_joint_power"] = 0.0
        final.write_text(json.dumps(doc))
        (tmp_path / "phase5_floor.json").unlink()
        for stage in ("phase5-floor", "testc-floor", "write-verdicts"):
            monkeypatch.setattr(sys, "argv", ["driver", "--stage", stage, *base])
            driver.main()
        result = json.loads((tmp_path / "verdicts" / "event_set.json").read_text())["result"]
        assert result["phase5_floor"] is None
        from gcpsig.controls.runners import aggregator

        assert aggregator._phase5_floor_undefined(result)
        assert aggregator._floor_failures(result) == []

    def _staged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
        """The driver on the tiny geometry, its §6.8(v) stage on a two-point grid."""
        from gcpsig.controls.runners import event_set_calibration as esc

        driver = _load_driver()
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (0.5, 0.9))
        monkeypatch.setattr(
            driver, "run_c_selection", functools.partial(run_c_selection, alpha_type_i=0.6)
        )
        monkeypatch.setattr(
            driver,
            "run_outcome8_verdict_discrimination",
            functools.partial(
                esc.run_outcome8_verdict_discrimination, grid=[0.5, 0.9], dual_c1_grid=[0.9]
            ),
        )
        return driver

    def _run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *stages: str
    ) -> None:
        for stage in stages:
            argv = ["driver", "--stage", stage, *self._BASE(tmp_path), "--n-replicates-o8", "3"]
            monkeypatch.setattr(sys, "argv", argv)
            driver.main()

    def test_write_verdicts_is_re_run_to_add_the_outcome8_verdict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LB3 (chunk 4, linear): the documented recovery raised before the §6.8(v) verdict.

        The event-set verdict was written first and refused on a re-run, so running o8-verdict
        after write-verdicts and writing again never wrote the §6.8(v) verdict, and a missing one
        demotes Outcome 8. Oracle: the re-run keeps the identical event-set verdict byte for byte
        and adds the §6.8(v) one; a different verdict already there is refused before either
        target is written.
        """
        driver = self._staged(tmp_path, monkeypatch)
        verdicts = tmp_path / "verdicts"
        self._run(driver, monkeypatch, tmp_path, "all", "testc-floor", "write-verdicts")
        first = (verdicts / "event_set.json").read_bytes()
        assert not (verdicts / "outcome8_set.json").exists()
        self._run(driver, monkeypatch, tmp_path, "o8-verdict", "write-verdicts")
        assert (verdicts / "event_set.json").read_bytes() == first
        assert (verdicts / "outcome8_set.json").exists()
        # A different verdict at either target refuses both: the old writer wrote the event-set
        # verdict before it looked at the §6.8(v) one.
        o8_first = (verdicts / "outcome8_set.json").read_bytes()
        tampered = json.loads(o8_first)
        tampered["result"]["clean_window_exists"] = not tampered["result"]["clean_window_exists"]
        (verdicts / "outcome8_set.json").write_text(json.dumps(tampered))
        (verdicts / "event_set.json").unlink()
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "write-verdicts")
        assert not (verdicts / "event_set.json").exists()
        assert json.loads((verdicts / "outcome8_set.json").read_text()) == tampered

    def test_a_phase5_floor_off_another_curve_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LB4 (chunk 4, linear): a floor run before the selection read pass 1 and was kept.

        With a ρ* and no selection the stage refuses, as ``threshold`` does. A floor whose recorded
        source is not the final curve is refused on resume and by the writer. The fixture selects
        c = 0.5, so the final curve is not pass 1.
        """
        driver = self._staged(tmp_path, monkeypatch)
        self._run(driver, monkeypatch, tmp_path, "curve")
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "phase5-floor")
        assert not (tmp_path / "phase5_floor.json").exists()
        self._run(driver, monkeypatch, tmp_path, "all", "testc-floor")
        assert (tmp_path / "curve_final.json").exists(), "fixture: a selected c other than 1"
        floor_path = tmp_path / "phase5_floor.json"
        floor = json.loads(floor_path.read_text())
        assert floor["config"]["source_curve"] == "curve_final.json"
        floor["config"]["source_curve"] = "curve_pass1_c1.json"
        floor_path.write_text(json.dumps(floor))
        for stage in ("all", "write-verdicts"):
            with pytest.raises(SystemExit):
                self._run(driver, monkeypatch, tmp_path, stage)
        assert not (tmp_path / "verdicts" / "event_set.json").exists()

    #: A successful selection left from an earlier run: the case in which the refusals below
    #: decide anything. Without it every c-stage already exits through ``_selected_c``.
    _STALE_SELECTION: ClassVar[dict[str, Any]] = {
        "stage": "selection",
        "config": {},
        "result": {
            "selected_c": 0.5,
            "tie_set": [0.5],
            "selection_failed": False,
            "selection_failure_reason": None,
        },
    }

    @pytest.mark.parametrize(
        "stage", ["selection", "final-curve", "threshold", "testc-floor", "o8-verdict"]
    )
    def test_no_c_stage_runs_on_a_pass1_without_rho_star(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
    ) -> None:
        """LB5 (chunk 4, linear): ``selection`` with no ρ* printed "done." and exited 0.

        Oracle: I8's rule, a missing ρ* is a failed calibration and exits non-zero, for every stage
        that needs a selected c — and nothing runs. With no selection on disk the other stages
        exited through ``_selected_c`` anyway, so the test pinned only the exit code; a stale
        selection is where the refusal decides (chunk 4, linear LC2).
        """
        driver = self._staged(tmp_path, monkeypatch)
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (1e-9, 2e-9))
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "curve")  # I8: exits, having written pass 1
        (tmp_path / "selection.json").write_text(json.dumps(self._STALE_SELECTION))
        with pytest.raises(SystemExit) as exited:
            self._run(driver, monkeypatch, tmp_path, stage)
        assert exited.value.code not in (0, None)
        assert {p.name for p in tmp_path.iterdir()} == {"curve_pass1_c1.json", "selection.json"}

    def test_the_verdict_echoes_the_grid_the_selection_ran_on(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LB7 (chunk 4, linear): the echo was pass 1's --c-grid flag, which pass 1 never reads."""
        driver = self._staged(tmp_path, monkeypatch)
        monkeypatch.setattr(
            sys,
            "argv",
            ["driver", "--stage", "curve", *self._BASE(tmp_path), "--c-grid", "0.5,2.0"],
        )
        driver.main()
        self._run(driver, monkeypatch, tmp_path, "all", "testc-floor", "write-verdicts")
        result = json.loads((tmp_path / "verdicts" / "event_set.json").read_text())["result"]
        assert result["config_echo"]["c_grid"] == result["selection"]["c_grid"] == [0.5, 1.0]

    @pytest.mark.parametrize("grid", ["0.5,0.5", "0.5,nan", "0.5,-1", "0.5,"])
    def test_a_bad_c_grid_is_refused_before_any_stage(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, grid: str
    ) -> None:
        """Carried (chunk 4): a bad grid was refused only after pass 1 had run and been written.

        A repeated c ran both selection arms in full and failed inside the tie-break.
        """
        driver = self._staged(tmp_path, monkeypatch)
        monkeypatch.setattr(
            sys, "argv", ["driver", "--stage", "all", *self._BASE(tmp_path), "--c-grid", grid]
        )
        with pytest.raises(SystemExit):
            driver.main()
        assert not (tmp_path / "curve_pass1_c1.json").exists()

    @pytest.mark.parametrize(
        "stage", ["selection", "final-curve", "threshold", "phase5-floor", "testc-floor"]
    )
    def test_a_stage_without_the_pass1_curve_says_so(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
    ) -> None:
        """It raised a bare ``FileNotFoundError`` (chunk 4, linear, cut list).

        With a stale selection on disk, so the other stages cannot exit through ``_selected_c``
        instead, and nothing may run (chunk 4, linear LC2).
        """
        driver = self._staged(tmp_path, monkeypatch)
        (tmp_path / "selection.json").write_text(json.dumps(self._STALE_SELECTION))
        with pytest.raises(SystemExit) as exited:
            self._run(driver, monkeypatch, tmp_path, stage)
        assert exited.value.code not in (0, None)
        assert {p.name for p in tmp_path.iterdir()} == {"selection.json"}

    def test_the_staged_driver_writes_the_orchestrators_no_rho_star_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LC1 (chunk 4, linear): the pass-1-alone failure record had no driver test.

        S5 made both failure paths write their record, and only the failed selection was driven
        through ``write-verdicts``. Without the no-ρ* branch the writer fell through to
        ``_selected_c`` and refused, and the gate read "missing" in place of the recorded reason.
        Oracle: the orchestrator's record on the same arguments.
        """
        import dataclasses

        driver = self._staged(tmp_path, monkeypatch)
        monkeypatch.setattr(driver, "bracket_grid", lambda **_: (1e-9, 2e-9))
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "all")
        self._run(driver, monkeypatch, tmp_path, "write-verdicts")
        result = json.loads((tmp_path / "verdicts" / "event_set.json").read_text())["result"]
        expected = run_event_set_calibration(**{**self._ORCH, "grid": [1e-9, 2e-9]}, **self._GEO)
        assert result == json.loads(json.dumps(dataclasses.asdict(expected)))
        assert result["selection"] is None and result["pass1_curve"]["rho_star"] is None

    def test_a_dirty_outcome8_stage_is_refused_before_either_verdict(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LC4 (chunk 4, linear): K2's clean-commit rule was driven on the event-set stages only.

        The §6.8(v) envelope carries no dirty flag, so a dirty stage stamped as clean is invisible
        at the gate. Oracle: K2/I5's rule for every stage, checked before either target is written.
        """
        driver = self._staged(tmp_path, monkeypatch)
        self._run(driver, monkeypatch, tmp_path, "all", "testc-floor")
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, True))
        self._run(driver, monkeypatch, tmp_path, "o8-verdict")
        assert json.loads((tmp_path / "o8_verdict.json").read_text())["git_dirty"] is True
        monkeypatch.setattr(driver, "_source_state", lambda: ("a" * 40, False))
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "write-verdicts")
        assert not (tmp_path / "verdicts" / "event_set.json").exists()
        assert not (tmp_path / "verdicts" / "outcome8_set.json").exists()

    def test_a_verdict_stamped_at_another_commit_is_refused_not_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LC5 (chunk 4, linear): LB3's test tampered the result, never the commit.

        Stages re-run at a new commit are deterministic, so only the commit differs. Oracle:
        ``_needs_writing``'s own rule — kept only from the same result at the same commit.
        """
        driver = self._staged(tmp_path, monkeypatch)
        self._run(driver, monkeypatch, tmp_path, "all", "testc-floor", "write-verdicts")
        path = tmp_path / "verdicts" / "event_set.json"
        first = path.read_bytes()
        for checkpoint in tmp_path.glob("*.json"):
            doc = json.loads(checkpoint.read_text())
            doc["git_commit"] = "b" * 40
            checkpoint.write_text(json.dumps(doc))
        monkeypatch.setattr(driver, "_source_state", lambda: ("b" * 40, False))
        with pytest.raises(SystemExit):
            self._run(driver, monkeypatch, tmp_path, "write-verdicts")
        assert path.read_bytes() == first

    def test_a_skipped_phase5_floor_is_recomputed_once_its_curve_crosses(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The skip is re-checked, not permanent (``/code-review max`` 2026-08-25).

        No test held it conditional; made permanent, it survived the file (chunk 4, linear pass C
        cut list). Oracle: the stage's own rule — a skip stands only while the curve has no ρ*_P5.
        """
        driver = self._staged(tmp_path, monkeypatch)
        self._run(driver, monkeypatch, tmp_path, "all")
        final = tmp_path / "curve_final.json"
        assert final.exists(), "fixture: a selected c other than 1"
        original = final.read_text()
        doc = json.loads(original)
        doc["result"]["phase5_rho_star"] = None
        final.write_text(json.dumps(doc))
        floor = tmp_path / "phase5_floor.json"
        floor.unlink()
        self._run(driver, monkeypatch, tmp_path, "phase5-floor")
        assert json.loads(floor.read_text())["skipped_because"] is not None
        final.write_text(original)
        self._run(driver, monkeypatch, tmp_path, "phase5-floor")
        recomputed = json.loads(floor.read_text())
        assert recomputed.get("skipped_because") is None and recomputed["result"] is not None

    @staticmethod
    def _BASE(tmp_path: Path) -> list[str]:  # noqa: N802
        return [
            "--out-dir", str(tmp_path), "--seed", "3", "--workers", "1", "--b", "100",
            "--m-events", "8", "--n-baseline", "1", "--n-eggs", "4", "--t-seconds", "60",
            "--n-replicates-curve", "3", "--n-replicates-selection", "3",
            "--n-replicates-threshold", "3", "--n-replicates-phase5-floor", "3",
            "--n-replicates-testc", "2", "--c-grid", "0.5,1.0", "--tau", "3",
        ]  # fmt: skip

    @pytest.mark.parametrize(
        ("writer", "control_id"),
        [
            ("write_event_set_verdict", "§6.8.7+§9.1+§9.2 (event-set)"),
            ("write_outcome8_verdict", "§6.8(v) (event-set)"),
        ],
    )
    def test_each_writer_files_its_id_and_stamps_the_given_commit(
        self, tmp_path: Path, writer: str, control_id: str
    ) -> None:
        import dataclasses

        from gcpsig.controls.runners import event_set_calibration as esc

        result: Any = (
            self._orchestrated()
            if writer == "write_event_set_verdict"
            else run_outcome8_verdict_discrimination(
                c_phi=0.5,
                grid=[1e-4, 0.8],
                dual_c1_grid=[0.8],
                n_replicates=2,
                seed=17,
                n_workers=1,
                **_TINY,
            )
        )
        assert dataclasses.is_dataclass(result)
        getattr(esc, writer)(result, tmp_path / "v.json", git_commit="e" * 40)
        envelope = json.loads((tmp_path / "v.json").read_text())
        assert (envelope["control_id"], envelope["git_commit"]) == (control_id, "e" * 40)


class TestWhatTheRecordsHold:
    """Round 7 (vacuity), chunk 4: values the gate and the reports read, against their definitions.

    Each test here replaces an assertion that could not fail: a median read at n ≤ 2 (where it is
    the mean), a range check, or a seed echo exercised only at ``seed=None``.
    """

    def test_the_threshold_is_the_median_of_the_c_scaled_totals(self) -> None:
        """V1: §9.2's threshold is the median set-level MMD² at (ρ*, c).

        Oracle: the definition, level additivity (MMD²_c = Σ c²ⁿ·MMD²ₙ, pinned by
        ``test_level_additivity``), and type-7 quartiles at n = 5, which are order statistics 2 and
        4. A mean in place of the median, or the total at c = 1, passed every test.
        """
        c = 2.0
        batch = run_threshold_batch(rho=0.6, c_phi=c, n_replicates=5, seed=13, n_workers=1, **_TINY)
        rows = np.asarray(batch.level_mmds_per_replicate)
        totals = rows @ np.asarray([c ** (2 * (n + 1)) for n in range(rows.shape[1])])
        ordered = sorted(float(t) for t in totals)
        assert ordered[2] != pytest.approx(float(np.mean(totals)), rel=1e-6), "fixture"
        assert ordered[2] != pytest.approx(float(np.median(rows.sum(axis=1))), rel=1e-6), "fixture"
        assert batch.median_mmd == pytest.approx(ordered[2], rel=1e-12)
        assert batch.mmd_iqr == pytest.approx((ordered[1], ordered[3]), rel=1e-12)

    def test_an_explicit_seed_is_echoed_as_itself(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """V2: every stage echoed ``RNG_SEED`` correctly only because tests passed ``seed=None``.

        Oracle: what the echo is for. The gate audits each stage's seed against ``RNG_SEED``, so a
        stage re-run at another seed must say so, or it could not be told from the registered run.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        other = RNG_SEED + 1
        common = {**_TINY, "n_workers": 1}
        selection = run_c_selection(
            rho_selection=0.5, c_grid=[1.0], n_replicates=2, seed=other, **common
        )
        threshold = run_threshold_batch(rho=0.5, c_phi=1.0, n_replicates=2, seed=other, **common)
        curve = run_bracket_curve(
            grid=[0.5], n_replicates=2, with_phase5=False, seed=other, **common
        )
        monkeypatch.setattr(esc, "_simulate_group", lambda **kw: (np.zeros((8, 4)), None, None))
        monkeypatch.setattr(
            esc, "run_test_c_on_features", lambda *a, **k: SimpleNamespace(full_signature_auc=0.5)
        )
        floor = run_test_c_auc_floor(
            rho=0.6, c_phi=1.0, n_replicates=1, m_events=8, n_baseline_per_event=1,
            T_seconds=60, n_eggs=4, depth=4, seed=other,
        )  # fmt: skip
        echoed = [r.config_echo["seed"] for r in (selection, threshold, curve, floor)]
        assert echoed == [other] * 4

    def test_a_phase5_point_records_the_median_and_type7_quartiles(self) -> None:
        """V3: the §6.7 floor's median and quartiles were checked by range only (q1 ≤ m ≤ q3).

        Oracle: at n = 5 the median and type-7 quartiles (registered, amendment 2026-09-30) are
        order statistics 3, 2 and 4 — 4, 2 and 8 of {8, 1, 16, 2, 4}. A mean (6.2), a 10/90 pair
        or type-6 quartiles all satisfied the range check.
        """
        mmds = [8.0, 1.0, 16.0, 2.0, 4.0]
        outcomes = [
            ReplicateOutcome(
                test_a_p=0.5, test_a_mmd=1.0, level_mmds=(0.5, 0.5), p5_joint_p=0.5,
                p5_joint_mmd=m, p5_summary_ps=(0.5, 0.5, 0.5),
            )
            for m in mmds
        ]  # fmt: skip
        point = _aggregate_point(0.3, outcomes, alpha=0.05, with_phase5=True)
        assert point.median_phase5_joint_mmd == 4.0
        assert point.phase5_joint_mmd_iqr == (2.0, 8.0)

    def test_the_test_c_floor_reports_the_median_of_its_aucs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """V4: at n = 2 the median is the mean, and the value was checked by range only.

        Oracle: §7.2's floor is the *median* AUC; three stubbed AUCs whose median (0.6) and mean
        (0.667) differ.
        """
        from gcpsig.controls.runners import event_set_calibration as esc

        aucs = iter([0.9, 0.5, 0.6])
        monkeypatch.setattr(esc, "_simulate_group", lambda **kw: (np.zeros((8, 4)), None, None))
        monkeypatch.setattr(
            esc,
            "run_test_c_on_features",
            lambda *a, **k: SimpleNamespace(full_signature_auc=next(aucs)),
        )
        floor = run_test_c_auc_floor(
            rho=0.6, c_phi=1.0, n_replicates=3, m_events=8, n_baseline_per_event=1,
            T_seconds=60, n_eggs=4, depth=4, seed=17,
        )  # fmt: skip
        assert floor.aucs == (0.9, 0.5, 0.6)
        assert floor.median_auc == 0.6

    def test_tau_reaches_the_feature(self) -> None:
        """V7: the τ_s plumbing tests passed with τ hard-coded to 3.

        Oracle: level 1 of the mean sub-path signature is (1, (τ/T)·ΣZ, 1, (τ/T)·ΣZ) when τ divides
        T, so on the same draws at T = 60 the value channels at τ = 15 are exactly 5× those at 3
        and the time channels equal.
        """
        from gcpsig.controls.runners.event_set_calibration import _simulate_group

        kw: dict[str, Any] = {
            "rho": 0.02, "n_windows": 3, "T_seconds": 60, "n_eggs": 4, "depth": 4,
            "chunk_size": 2, "with_triples": False,
        }  # fmt: skip
        f3, _, _ = _simulate_group(seed_seq=np.random.SeedSequence(5), sub_window_tau=3, **kw)
        f15, _, _ = _simulate_group(seed_seq=np.random.SeedSequence(5), sub_window_tau=15, **kw)
        assert np.abs(f3[:, [1, 3]]).min() > 0, "fixture: non-zero level-1 value channels"
        np.testing.assert_allclose(f15[:, [1, 3]], 5.0 * f3[:, [1, 3]], rtol=1e-12)
        np.testing.assert_allclose(f15[:, [0, 2]], f3[:, [0, 2]], rtol=1e-12)


# ---------------------------------------------------------------------------
# The chunk-4 campaign's survivors, closed (cr4b, adjudicated at HEAD 2026-10-02)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "LevelPermResult",
        "ReplicateOutcome",
        "_ReplicateSpec",
        "GridPointResult",
        "BracketCurveResult",
        "SelectionResult",
        "ThresholdBatchResult",
        "TestCFloorResult",
        "EventSetCalibrationResult",
        "Outcome8VerdictResult",
        "Outcome8Window",
        "GeneratorBatteryFlags",
        "GeneratorBatteryResult",
    ],
)
def test_every_result_record_is_frozen(name: str) -> None:
    """The records cross processes and are rebuilt from verdict JSON as values; none may be mutated
    after it is built. Each ``frozen=True`` survived the campaign: nothing assigned to one."""
    import dataclasses

    import gcpsig.controls.runners.event_set_calibration as esc

    cls: Any = getattr(esc, name)
    assert cls.__dataclass_params__.frozen is True
    assert dataclasses.is_dataclass(cls)


def _hand_outcome(
    test_a_p: float, test_a_mmd: float, levels: tuple[float, ...], p5: float, summary: Any, d2: Any
) -> ReplicateOutcome:
    return ReplicateOutcome(
        test_a_p=test_a_p,
        test_a_mmd=test_a_mmd,
        level_mmds=levels,
        p5_joint_p=p5,
        p5_joint_mmd=1.0,
        p5_summary_ps=summary,
        p5_d2_p=d2,
    )


#: Four replicates whose every summary is worked out by hand below.
_FOUR = (
    _hand_outcome(0.01, 1.0, (1.0, 1.0, 2.0), 0.01, (0.01, 0.5, 0.5), 0.01),
    _hand_outcome(0.20, 2.0, (2.0, 1.0, 1.0), 0.01, (0.01, 0.01, 0.5), 0.05),
    _hand_outcome(0.03, 10.0, (1.0, 2.0, 1.0), 0.60, (0.5, 0.5, 0.01), 0.01),
    _hand_outcome(0.50, 3.0, (0.0, 0.0, 0.0), 0.60, (0.5, 0.5, 0.5), 0.60),
)


class TestAggregatePointByHand:
    """One grid point's summaries, read off four hand-built replicates at alpha = 0.05.

    Test A rejects replicates 0 and 2, Phase 5's joint test 0 and 1: one of each routing cell.
    The median Test-A MMD is 2.5 (a mean would read 4.0). Shares per row are (.25, .25, .5),
    (.5, .25, .25), (.25, .5, .25) and zeros for the degenerate last row: medians 0.25 each, one
    degenerate. The summary columns reject 2, 1 and 1 of 4. D⁽²⁾ rejects two of four strictly
    below alpha; the second replicate sits exactly on it.
    """

    def test_with_phase5(self) -> None:
        pt = _aggregate_point(0.1, _FOUR, alpha=0.05, with_phase5=True)
        assert pt.test_a_power == 0.5
        assert pt.median_test_a_mmd == 2.5
        assert pt.median_level_shares == (0.25, 0.25, 0.25)
        assert pt.n_degenerate_shares == 1
        assert pt.phase5_summary_powers == (0.5, 0.25, 0.25)
        assert (pt.n_both_reject, pt.n_test_a_only, pt.n_phase5_only, pt.n_neither) == (1, 1, 1, 1)
        assert pt.phase5_d2_power == 0.5

    def test_without_phase5(self) -> None:
        pt = _aggregate_point(0.1, _FOUR, alpha=0.05, with_phase5=False)
        assert pt.median_test_a_mmd == 2.5
        assert pt.median_level_shares == (0.25, 0.25, 0.25)
        assert pt.n_degenerate_shares == 1

    def test_d2_unrecorded_somewhere_reads_none(self) -> None:
        import dataclasses

        partial = (*_FOUR[:3], dataclasses.replace(_FOUR[3], p5_d2_p=None))
        assert _aggregate_point(0.1, partial, alpha=0.05, with_phase5=True).phase5_d2_power is None


class _ReachedError(Exception):
    """Raised by the spied replicate runner: the entry's guards admitted the call."""


class TestEntryBoundaries:
    """Each entry's smallest admitted input reaches the replicates, and the next one down is
    refused before them. The campaign's guard mutants survived because no test sat on a boundary.
    """

    @pytest.fixture
    def spy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import gcpsig.controls.runners.event_set_calibration as esc

        def reached(*args: Any, **kwargs: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(esc, "_run_replicates", reached)
        monkeypatch.setattr(esc, "_run_replicates_level", reached)

    def _o8(self, **kw: Any) -> Any:
        args = {"c_phi": 0.5, "grid": [1e-4, 0.8], "dual_c1_grid": [], "n_replicates": 2, **_TINY}
        return run_outcome8_verdict_discrimination(**{**args, **kw})

    @pytest.mark.usefixtures("spy")
    def test_outcome8_admits_one_replicate_and_two_eggs(self) -> None:
        with pytest.raises(_ReachedError):
            self._o8(n_replicates=1)
        with pytest.raises(_ReachedError):
            self._o8(n_eggs=2)
        for bad in ({"n_replicates": 0}, {"n_eggs": 1}, {"n_eggs": 3}, {"n_eggs": 0}):
            with pytest.raises(ValueError):
                self._o8(**bad)

    @pytest.mark.usefixtures("spy")
    def test_outcome8_refuses_a_dual_grid_out_of_order_before_the_main_curve(self) -> None:
        """The main curve ran before the dual grid was looked at, had its own check gone."""
        with pytest.raises(ValueError):
            self._o8(dual_c1_grid=[0.8, 1e-4])

    @pytest.mark.usefixtures("spy")
    def test_the_battery_admits_one_replicate_and_two_eggs(self) -> None:
        kw = {"generator": "iv", "c_phi": 0.5, **_TINY}
        with pytest.raises(_ReachedError):
            run_generator_battery(n_replicates=1, **kw)
        with pytest.raises(_ReachedError):
            run_generator_battery(n_replicates=2, **{**kw, "n_eggs": 2})
        for bad in ({"n_replicates": 0}, {"n_replicates": 2, "n_eggs": 1}):
            with pytest.raises(ValueError):
                run_generator_battery(**{**kw, **bad})

    @pytest.mark.usefixtures("spy")
    def test_selection_threshold_and_orchestrator_admit_one_replicate(self) -> None:
        with pytest.raises(_ReachedError):
            run_c_selection(rho_selection=0.5, c_grid=(0.5, 1.0), n_replicates=1, **_TINY)
        with pytest.raises(_ReachedError):
            run_threshold_batch(rho=0.5, c_phi=0.5, n_replicates=1, **_TINY)
        with pytest.raises(ValueError):
            run_threshold_batch(rho=0.5, c_phi=0.5, n_replicates=0, **_TINY)
        with pytest.raises(_ReachedError):
            run_event_set_calibration(
                grid=[0.5, 0.9], c_grid=(0.5, 1.0), n_replicates_curve=1, n_replicates_selection=1,
                n_replicates_threshold=1, n_replicates_phase5_floor=1, n_replicates_testc=1,
                **_TINY,
            )  # fmt: skip


def test_a_rebuilt_pair_of_the_wrong_length_is_refused() -> None:
    """A two-tuple field rebuilt from three values was truncated silently without ``strict``."""
    from gcpsig.controls.runners.event_set_calibration import GridPointResult, rebuild_result

    pt = _aggregate_point(0.1, _FOUR, alpha=0.05, with_phase5=False)
    import dataclasses

    record = json.loads(json.dumps(dataclasses.asdict(pt)))
    assert rebuild_result(GridPointResult, record) == pt
    record["test_a_power_ci"] = [0.1, 0.2, 0.3]
    with pytest.raises(ValueError):
        rebuild_result(GridPointResult, record)
