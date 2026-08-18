"""Tests for the §7.8-D2 era-uniformity harness.

The load-bearing test is the **exact-equality** check of the
block-restricted fast path against a brute-force reference that redraws
the identical per-block choice stream and computes each permutation's
per-level MMD² directly with :func:`gcpsig.mmd.linear_mmd_squared` —
mirroring the draw-by-draw ethos of
``tests/controls/runners/test_event_set_calibration.py``. Scenario-level
behaviour (the check firing on planted era imbalance, the block null's
regime-2 exactness) is a *measured validation*, recorded in
``docs/phase6_diagnostics.md`` from the validation script — not asserted
at unit-test sizes where power is meaningless.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.controls.runners.era_uniformity import (
    block_restricted_level_permutation_test,
    era_imbalance_audit,
    run_era_uniformity_check,
)
from gcpsig.mmd import linear_mmd_squared

_RNG = np.random.default_rng(20260718)


class TestBlockRestrictedPermutation:
    def test_matches_bruteforce_reference_draw_by_draw(self) -> None:
        M, k, dim = 4, 2, 7
        offsets = [(0, 3), (3, 7)]
        X = _RNG.normal(size=(M, dim))
        Y = _RNG.normal(size=(M * k, dim))
        B, seed = 25, 99
        fast = block_restricted_level_permutation_test(X, Y, offsets=offsets, B=B, seed=seed)

        members = np.empty((M * (k + 1), dim))
        for i in range(M):
            members[i * (k + 1)] = X[i]
            members[i * (k + 1) + 1 : (i + 1) * (k + 1)] = Y[i * k : (i + 1) * k]
        block_starts = np.arange(M) * (k + 1)

        def _ref_levels(event_rows: np.ndarray) -> list[float]:
            mask = np.zeros(members.shape[0], dtype=bool)
            mask[event_rows] = True
            out = []
            for start, end in offsets:
                out.append(
                    float(
                        linear_mmd_squared(
                            members[mask][:, start:end], members[~mask][:, start:end]
                        )
                    )
                )
            return out

        assert np.allclose(fast.level_observed, _ref_levels(block_starts))
        ref_rng = np.random.default_rng(seed)
        for b in range(B):
            choices = ref_rng.integers(0, k + 1, size=M)
            assert np.allclose(fast.level_permuted[b], _ref_levels(block_starts + choices))

    def test_input_validation(self) -> None:
        X = _RNG.normal(size=(4, 6))
        with pytest.raises(ValueError, match="multiple"):
            block_restricted_level_permutation_test(
                X, _RNG.normal(size=(7, 6)), offsets=[(0, 6)], B=5
            )
        with pytest.raises(ValueError, match="tile"):
            block_restricted_level_permutation_test(
                X, _RNG.normal(size=(8, 6)), offsets=[(0, 5)], B=5
            )
        with pytest.raises(ValueError, match="blocks"):
            block_restricted_level_permutation_test(
                _RNG.normal(size=(1, 6)), _RNG.normal(size=(2, 6)), offsets=[(0, 6)], B=5
            )


class TestBlockRestrictedGuardBoundaries:
    """Every size guard on the block-restricted null, from both sides.

    The exactness test above is the load-bearing one, but it runs a single
    comfortable geometry (M = 4, k = 2, B = 25), so none of the four guards was
    ever approached: ``B >= 1`` could become ``B >= 2``, ``n_blocks >= 2`` could
    become ``n_blocks >= 3``, ``k >= 1`` could become ``k >= 2``, and the
    three-way shape ``or`` could become an ``and`` — and nothing would fail.
    ``test_input_validation`` covers the rejected side of two of them and no
    legal side at all, which locates no bound: refusing ``M = 1`` is equally
    consistent with a floor of 2 and a floor of 3.
    """

    @staticmethod
    def _ok(rows: int, cols: int = 6) -> np.ndarray:
        return _RNG.normal(size=(rows, cols))

    def test_the_smallest_legal_geometry_is_accepted(self) -> None:
        """One permutation, two blocks, one baseline per block — all legal."""
        res = block_restricted_level_permutation_test(
            self._ok(2), self._ok(2), offsets=[(0, 3), (3, 6)], B=1, seed=3
        )
        assert res.level_permuted.shape == (1, 2)
        assert res.n == 2 and res.m == 2

    def test_the_tightest_violating_sizes_are_rejected(self) -> None:
        """``B = 0`` and an empty baseline pool (``k = 0``) are the values next door."""
        with pytest.raises(ValueError, match="B must be"):
            block_restricted_level_permutation_test(self._ok(4), self._ok(8), offsets=[(0, 6)], B=0)
        # Y with zero rows divides 4 blocks exactly, so it reaches the k guard.
        with pytest.raises(ValueError, match="at least one baseline"):
            block_restricted_level_permutation_test(
                self._ok(4), np.zeros((0, 6)), offsets=[(0, 6)], B=5
            )

    def test_a_feature_dim_mismatch_is_rejected_on_its_own(self) -> None:
        """The shape guard is a three-way ``or``; under ``and`` only this clause is live.

        Both operands are 2-D here, so the first two clauses are false: an ``and``
        lets the call through to fail later on a broadcast, with a message that says
        nothing about the feature dimension.
        """
        with pytest.raises(ValueError, match="equal feature dim"):
            block_restricted_level_permutation_test(
                self._ok(4), self._ok(8, cols=5), offsets=[(0, 6)], B=5
            )


class TestEraImbalanceAudit:
    def test_shares_hand_computed(self) -> None:
        event_eras = np.array([0, 1, 2], dtype=np.int64)
        baseline_eras = np.array([[0, 0], [1, 0], [0, 1]], dtype=np.int64)
        shares, mean = era_imbalance_audit(event_eras, baseline_eras)
        assert np.allclose(shares, [1.0, 0.5, 0.0])
        assert mean == pytest.approx(0.5)

    def test_shape_validation(self) -> None:
        with pytest.raises(ValueError, match="row mismatch"):
            era_imbalance_audit(np.zeros(3, dtype=np.int64), np.zeros((2, 4), dtype=np.int64))

    def test_each_rank_condition_is_checked_independently(self) -> None:
        """``ndim`` is a two-way ``or``; under ``and`` neither clause can fire alone.

        A 2-D event vector with a 2-D pool passes the row check and then broadcasts
        into a silently wrong ``(M, k)`` share matrix rather than raising — the audit
        would report a number, and the number would be meaningless.
        """
        with pytest.raises(ValueError, match="expected shapes"):
            era_imbalance_audit(np.zeros((3, 1), dtype=np.int64), np.zeros((3, 2), dtype=np.int64))
        with pytest.raises(ValueError, match="expected shapes"):
            era_imbalance_audit(np.zeros(3, dtype=np.int64), np.zeros(3, dtype=np.int64))


_TINY = {
    "era_scales": (1.0, 2.0),
    "c_phi": 0.5,
    "m_events": 4,
    "n_baseline_per_event": 2,
    "T_seconds": 30,
    "n_eggs": 4,
    "depth": 4,
    "sub_window_tau": 3,
    "B": 50,
    "n_replicates": 4,
    "seed": 11,
}


class TestEraUniformityRunner:
    def test_runs_and_is_worker_invariant(self) -> None:
        a = run_era_uniformity_check(n_workers=1, **_TINY)  # type: ignore[arg-type]
        b = run_era_uniformity_check(n_workers=2, **_TINY)  # type: ignore[arg-type]
        assert a == b
        assert len(a.p_pooled) == len(a.p_block) == 4
        assert all(0.0 < p <= 1.0 for p in (*a.p_pooled, *a.p_block))
        # independent uniform assignment over 2 eras → expected share ≈ 0.5,
        # never exactly the era-local 1.0
        assert 0.0 <= a.mean_era_match_share < 1.0

    def test_era_local_blocks_have_full_match_share(self) -> None:
        result = run_era_uniformity_check(
            era_local_blocks=True,
            n_workers=1,
            **_TINY,  # type: ignore[arg-type]
        )
        assert result.mean_era_match_share == 1.0
        assert result.config_echo["era_local_blocks"] is True

    def test_rejects_bad_scenario_parameters(self) -> None:
        with pytest.raises(ValueError, match="era scales"):
            run_era_uniformity_check(era_scales=(1.0, -1.0), c_phi=0.5)
        with pytest.raises(ValueError, match="weight vectors"):
            run_era_uniformity_check(era_scales=(1.0, 1.1), event_era_weights=(1.0,), c_phi=0.5)

    def test_a_zero_era_scale_is_rejected_by_this_guard(self) -> None:
        """``-1.0`` proves the guard fires but not where: ``s < 0`` still rejects it.

        Zero is the value the guard exists for — a variance scale of 0 is a
        degenerate era, not a negative one. Relaxed to ``s < 0.0`` the scenario is
        accepted here and dies much later inside the generator, with a message
        about ``variance_scale`` rather than about the scenario the caller wrote.
        """
        with pytest.raises(ValueError, match="era scales must be positive"):
            run_era_uniformity_check(era_scales=(0.0,), c_phi=0.5)


class TestTypeIRateCounting:
    """The empirical Type-I rate this control exists to report, and its alpha boundary.

    The runner returns both the p-values and the rate computed from them, but nothing
    tied the two together — so the counting rule could double-count, invert, or become
    inclusive at ``alpha`` while every existing assertion (p-values in range, worker
    invariance, era-match share) held. The rate is the control's output: Phase 6 gates
    the real-data analysis on it.
    """

    def test_the_rate_follows_the_returned_p_values(self) -> None:
        r = run_era_uniformity_check(n_workers=1, alpha=0.5, **_TINY)  # type: ignore[arg-type]
        n = len(r.p_pooled)
        assert 0 < sum(p < 0.5 for p in r.p_pooled) < n, "fixture must not be all-or-nothing"
        assert r.type_i_pooled == pytest.approx(sum(p < 0.5 for p in r.p_pooled) / n)
        assert r.type_i_block == pytest.approx(sum(p < 0.5 for p in r.p_block) / n)

    def test_a_p_value_exactly_at_alpha_does_not_reject(self) -> None:
        """Strictness needs a p-value sitting on alpha, which only a second run can give.

        Permutation p-values live on the (1 + k)/(B + 1) lattice, so an arbitrary alpha
        never lands on one. Running once to read the p-values and again with alpha set
        to the largest of them puts exactly one observation on the boundary.
        """
        base = run_era_uniformity_check(n_workers=1, **_TINY)  # type: ignore[arg-type]
        n = len(base.p_pooled)
        # Both arms count independently, so both need their own boundary run — pinning
        # only the pooled one leaves the block arm's comparison free.
        for arm in ("pooled", "block"):
            values: tuple[float, ...] = getattr(base, f"p_{arm}")
            edge = max(values)
            assert values.count(edge) == 1, f"{arm} fixture needs a unique maximum"
            at_edge = run_era_uniformity_check(n_workers=1, alpha=edge, **_TINY)  # type: ignore[arg-type]
            assert getattr(at_edge, f"p_{arm}") == values, "alpha must not feed back into p"
            assert getattr(at_edge, f"type_i_{arm}") == pytest.approx((n - 1) / n)

    def test_a_single_era_and_a_single_replicate_are_legal(self) -> None:
        """Only the rejected side of each size guard was covered."""
        single = {**_TINY, "era_scales": (1.0,), "n_replicates": 1}
        r = run_era_uniformity_check(n_workers=1, **single)  # type: ignore[arg-type]
        assert len(r.p_pooled) == 1
        with pytest.raises(ValueError, match="era_scales is empty"):
            run_era_uniformity_check(**{**_TINY, "era_scales": ()})  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="n_replicates must be"):
            run_era_uniformity_check(**{**_TINY, "n_replicates": 0})  # type: ignore[arg-type]

    def test_the_default_era_weights_are_unity(self) -> None:
        r = run_era_uniformity_check(n_workers=1, **_TINY)  # type: ignore[arg-type]
        assert r.config_echo["event_era_weights"] == [1.0, 1.0]
        assert r.config_echo["baseline_era_weights"] == [1.0, 1.0]

    def test_an_explicit_seed_is_the_one_used(self) -> None:
        """``seed is None`` selects the project default; inverting it ignores the caller."""
        a = run_era_uniformity_check(n_workers=1, **{**_TINY, "seed": 11})  # type: ignore[arg-type]
        b = run_era_uniformity_check(n_workers=1, **{**_TINY, "seed": 12})  # type: ignore[arg-type]
        assert a.p_pooled != b.p_pooled, "two different seeds must not produce one result"

    # Left alive knowingly: the three mutants on ``if n_workers <= 1``. That branch picks
    # serial execution over a process pool and the runner is worker-invariant by design —
    # the test above asserts it — so every perturbation of the threshold changes only how
    # long the control takes, never what it reports. They are equivalent mutants.
