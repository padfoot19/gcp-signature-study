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

from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    LevelPermResult,
    ReplicateOutcome,
    _aggregate_point,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
    interpolate_crossing,
    run_bracket_curve,
    run_c_selection,
    run_event_set_calibration,
    run_test_c_auc_floor,
    run_threshold_batch,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_windows
from gcpsig.mmd import linear_mmd_squared, permutation_test, rbf_mmd_squared
from gcpsig.network.phase5 import run_phase5
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.signature import _level_offsets, phi_scaled_signature, truncated_signature
from gcpsig.paths.transforms import z_score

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
        ref = run_phase5(ev_windows, bl_windows, B=B, seed=p5_seed)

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
        pulled toward 1/2 by the ``z²/2n`` continuity term, which is exactly the part of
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

    # Left alive knowingly: scaling the ``1.0`` in ``min(1.0, centre + half)``. The
    # Wilson upper bound is analytically at most 1 — at k = n it is exactly 1 — so that
    # clamp only ever absorbs floating-point error, and no input distinguishes a ceiling
    # of 1.0 from one of 1.1 by more than an ulp. It is a defensive clamp, not a rule.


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


_TINY: dict[str, Any] = {
    "m_events": 4,
    "n_baseline_per_event": 2,
    "T_seconds": 60,
    "n_eggs": 4,
    "depth": 4,
    "B": 100,
    "chunk_size": 3,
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

    ``monotonic`` goes straight into the §6.8.3 acceptance decision (``run_event_set_
    calibration`` ANDs it into ``gate_power_at_rho_w_passed``) and every curve above
    happens to be increasing, so both the comparison and its tolerance were free.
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
            **_TINY,
        )
        powers = [pt.test_a_power for pt in r.points]
        assert powers[0] == powers[1], "fixture must be flat, or this proves nothing"
        assert r.monotonic

    def test_a_drop_of_exactly_the_tolerance_is_still_monotone(self) -> None:
        """The tolerance is inclusive — ``nxt >= prev - tol`` — which is the §6.8.3 rule.

        Power lives on the ``k / n_replicates`` lattice, so a drop can land exactly on
        the tolerance: four replicates give quarters, and a 0.25 → 0.00 step against a
        tolerance of 0.25 sits on the line. Both numbers are dyadic, so ``prev - tol``
        is exact and the comparison is not decided by rounding.
        """
        kwargs: dict[str, Any] = {
            "c_phi": 1.0,
            "grid": [1e-4, 1.5e-4],
            "n_replicates": 4,
            "with_phase5": False,
            "seed": 5,
            "n_workers": 1,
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
            chunk_size=64,  # one chunk, so the reference needs a single spawn
            with_phase5=True,
        )
        out = _run_replicate(spec)

        ev_seq, bl_seq, _ta_seq, p5_seq = _replicate_seed_seq(spec).spawn(4)
        common: dict[str, Any] = {
            "injection": "inter_egg_correlation",
            "T_seconds": self.T,
            "n_eggs_per_window": self.N_EGGS,
        }
        ev_windows = _generate_windows(
            magnitude=self.RHO, n_paths=self.M, seed_seq=ev_seq.spawn(1)[0], **common
        )
        bl_windows = _generate_windows(
            magnitude=0.0, n_paths=self.M * self.K, seed_seq=bl_seq.spawn(1)[0], **common
        )
        ref = run_phase5(
            ev_windows,
            bl_windows,
            depth=4,
            B=self.B,
            seed=int(p5_seq.generate_state(1, dtype=np.uint32)[0]),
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
            lambda **kw: run_c_selection(rho_selection=0.5, c_grid=[1.0], n_replicates=2, **kw),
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


class TestOrchestrator:
    def test_end_to_end_tiny(self) -> None:
        result = run_event_set_calibration(
            grid=[1e-4, 0.8],
            c_grid=[1.0, 2.0],
            n_replicates_curve=3,
            n_replicates_selection=3,
            n_replicates_threshold=3,
            alpha=0.2,
            alpha_type_i=0.6,
            target_power=0.5,
            seed=3,
            n_workers=1,
            **_TINY,
        )
        assert result.pass1_curve.rho_star is not None
        assert result.selection.selected_c is not None
        assert result.rho_star_final is not None
        assert result.threshold is not None
        # ρ_w(4, 60) is not a grid point in this tiny grid → gate is None.
        assert result.power_at_rho_w is None
        assert result.gate_power_at_rho_w_passed is None


class TestTestCFloor:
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
        assert DEFAULT_M_EVENTS == 450  # §6.8.7: nominal M of the 512-event scrape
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
        from gcpsig.controls.runners.event_set_calibration import (
            run_outcome8_verdict_discrimination,
        )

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
