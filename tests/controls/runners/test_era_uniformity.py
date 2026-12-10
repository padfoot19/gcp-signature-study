"""Tests for the §7.8-D2 era-uniformity harness.

The load-bearing test is the check of the block-restricted fast path
against a brute-force reference, to 1e-12 absolute (measured 1.3e-15; the
two paths agree to ULP, not bit for bit — this said "exact-equality",
review chunk 5, claims C8), that redraws
the identical per-block choice stream and computes each permutation's
per-level MMD² directly with :func:`gcpsig.mmd.linear_mmd_squared` —
mirroring the draw-by-draw ethos of
``tests/controls/runners/test_event_set_calibration.py``. Scenario-level
behaviour is asserted at unit-test size on seeds chosen for margin: the check
failing an era-imbalanced epoch and passing matched ones
(``TestEraCheckVerdict``), and the block null staying uniform where the pooled
one does not (``TestBlockRestrictedNullUnderBetweenBlockHeterogeneity``). Their
rates at the validation geometry are measured, in ``docs/phase6_diagnostics.md``
(this said scenario behaviour was "not asserted at unit-test sizes"; review,
chunk 5, linear L7).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pytest

import gcpsig.controls.runners.era_check as check_mod  # run_era_check scores here (moved 2026-12-06)
import gcpsig.controls.runners.era_uniformity as era_mod
from gcpsig.controls.runners.era_uniformity import (
    ERA_CHECK_REPLICATE_FLOOR,
    MIN_EPOCH_EVENTS,
    MIN_PERMUTATION_GROUP,
    MIN_SET_BASELINES,
    EpochReplicate,
    EraCheckResult,
    MergedEpoch,
    block_restricted_level_permutation_test,
    era_imbalance_audit,
    merge_small_epochs,
    permutation_group_size,
    run_era_check,
    run_era_uniformity_check,
    synthetic_epoch_replicates,
)
from gcpsig.controls.runners.uniformity import NULL_CONTROL_REPLICATE_FLOOR
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError
from gcpsig.paths.features import N_CHANNELS, phi_weight

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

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

        # 1e-12 absolute: the paths agree to 1.3e-15 and not bit for bit, so an exact assertion
        # would fail; np.allclose's default rtol of 1e-5 passed a relative error of 5e-6 (C8).
        np.testing.assert_allclose(
            fast.level_observed, _ref_levels(block_starts), rtol=0, atol=1e-12
        )
        ref_rng = np.random.default_rng(seed)
        for b in range(B):
            choices = ref_rng.integers(0, k + 1, size=M)
            np.testing.assert_allclose(
                fast.level_permuted[b], _ref_levels(block_starts + choices), rtol=0, atol=1e-12
            )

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

    def test_the_rows_are_compared_not_the_pool_width(self) -> None:
        """A pool as wide as the event count: comparing the width passed a row mismatch and
        refused a valid audit (cr5, ``era_uniformity.py:225``)."""
        with pytest.raises(ValueError):
            era_imbalance_audit(np.zeros(3, dtype=np.int64), np.zeros((2, 3), dtype=np.int64))
        shares, _ = era_imbalance_audit(
            np.zeros(2, dtype=np.int64), np.zeros((2, 3), dtype=np.int64)
        )
        assert shares.tolist() == [1.0, 1.0]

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
    invariance, era-match share) held. The rate is the harness's output; nothing gates on
    this synthetic harness (it said "Phase 6 gates the real-data analysis on it"; review,
    chunk 5, claims C6).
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

    def test_zero_workers_runs_serially(self) -> None:
        """``n_workers <= 1`` is serial, so 0 is legal; ``>= 1`` or ``== 1`` would hand 0 to the
        process pool, which raises (review, chunk 5, vacuity V7)."""
        serial = run_era_uniformity_check(n_workers=1, **_TINY)  # type: ignore[arg-type]
        assert run_era_uniformity_check(n_workers=0, **_TINY) == serial  # type: ignore[arg-type]

    def test_c_reaches_the_pooled_arm(self) -> None:
        """The pooled p is read at the caller's c (vacuity cut G1: no test saw it)."""
        a = run_era_uniformity_check(n_workers=1, **_TINY)  # type: ignore[arg-type]
        b = run_era_uniformity_check(n_workers=1, **{**_TINY, "c_phi": 2.0})  # type: ignore[arg-type]
        assert a.p_pooled != b.p_pooled

    # Left alive knowingly: ``n_workers < 1`` and ``n_workers <= 2`` on the serial branch. The
    # runner is worker-invariant by design (the test above), so those change only how long the
    # control takes. ``>= 1`` and ``== 1`` are not equivalent: they send 0 to the process pool,
    # which raises (this said all three mutants were equivalent; vacuity V7).


# ---------------------------------------------------------------------------
# The pre-committed per-epoch check (amendment 2026-10-01, second entry; review chunk 5, C4)
# ---------------------------------------------------------------------------


def _epoch_reps(
    era_scales: tuple[float, ...],
    n_replicates: int,
    seed: int,
    baseline_era_weights: tuple[float, ...] | None = None,
    m_events: int = 8,
) -> dict[str, list[EpochReplicate]]:
    """Replicates at a geometry that runs 40 per epoch in about a second (depth 4, the least)."""
    return synthetic_epoch_replicates(
        era_scales=era_scales,
        n_replicates=n_replicates,
        baseline_era_weights=baseline_era_weights,
        m_events=m_events,
        n_baseline_per_event=2,
        T_seconds=30,
        n_eggs=4,
        depth=4,
        seed=seed,
    )


def _plan(reps: Mapping[str, Sequence[EpochReplicate]]) -> tuple[MergedEpoch, ...]:
    """One plan epoch per key, registering its first replicate's event count (2 if empty)."""
    return tuple(
        MergedEpoch(members=(k,), n_events=len(v[0].event_features) if v else 2)
        for k, v in reps.items()
    )


def _run(reps: Mapping[str, Sequence[EpochReplicate]], **kwargs: Any) -> EraCheckResult:
    """``run_era_check`` with the plan its keys and set sizes imply."""
    return run_era_check(reps, plan=_plan(reps), **kwargs)


def _check(reps: Mapping[str, Sequence[EpochReplicate]], seed: int) -> EraCheckResult:
    """The real check at the same geometry; B = 99 is below the floor, so it carries a reason."""
    return run_era_check(
        reps,
        plan=_plan(reps),
        c_phi=0.5,
        depth=4,
        T_seconds=30,
        B=99,
        seed=seed,
        exploratory_reason="unit test",
    )


class _FakeTestA:
    """Stands in for the era check's Test A engine: records each call, returns the next scripted p.

    The engine is :func:`gcpsig.mmd.permutation.linear_sum_permutation_test`, which
    ``era_check.epoch_replicate_p`` calls with the φ-weighted features, ``B`` and the replicate's
    seed (the owner's decision of 2026-12-06; ``docs/optimization_ledger.md`` row 26). Until then
    these tests spied on ``run_test_a_on_features``, which took the raw features and the
    configuration as keywords.
    """

    def __init__(self, p_values: list[float]) -> None:
        self.p_values = list(p_values)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, X: np.ndarray, Y: np.ndarray, B: int, *, seed: int | None = None) -> object:
        self.calls.append({"X": X, "Y": Y, "B": B, "seed": seed})

        class _R:
            p_value = self.p_values[len(self.calls) - 1]

        return _R()


def _tiny_replicates(n: int, depth: int = 5, window_seconds: int = 900) -> list[EpochReplicate]:
    """Feature-shaped placeholders at ``depth``'s dimension; only a spy ever scores them.

    2 events against 8 baselines: 45 distinct labelings, exactly the group floor.
    """
    dim = sum(4**k for k in range(1, depth + 1))
    return [
        EpochReplicate(
            event_features=np.full((2, dim), float(i)),
            baseline_features=np.zeros((8, dim)),
            sub_window_tau=3,
            window_seconds=window_seconds,
        )
        for i in range(n)
    ]


class TestEraCheckVerdict:
    """The check's verdict on the two regimes it exists to separate, at seeds with margin.

    Oracle: §7.8-D2's premise. Within an epoch whose baselines share the events' era the null
    holds, so Test A's p-values are uniform; an epoch whose baselines come from another era's law
    is the imbalance the check must catch. The matched case is one seed with margin (K–S 0.94 and
    0.83, no rejection in 40; seeds keyed on epoch labels since invariants I3), not a size claim —
    the check's own size is the two-part rule's.
    """

    def test_matched_epochs_pass(self) -> None:
        result = _check(_epoch_reps((1.6, 1.0), n_replicates=40, seed=3), seed=3)
        assert [v.epoch for v in result.epochs] == ["epoch_0", "epoch_1"]
        assert all(v.passed for v in result.epochs)
        assert result.passed and result.failing_epochs == ()
        assert result.adopt_era_augmented_match is False

    def test_an_era_imbalanced_epoch_fails_and_the_match_is_adopted(self) -> None:
        """Epoch 0's events are at scale 1.6, its baselines all from epoch 1's law (1.0)."""
        reps = _epoch_reps((1.6, 1.0), n_replicates=40, seed=1, baseline_era_weights=(0.0, 1.0))
        result = _check(reps, seed=1)
        bad, good = result.epochs
        assert bad.epoch == "epoch_0" and not bad.passed
        assert not bad.ks.passed and not bad.type_i.passed, "both conjuncts fire at this size"
        assert bad.type_i.count >= 20
        assert good.passed, "epoch 1 is matched under these weights"
        assert result.failing_epochs == ("epoch_0",)
        assert result.passed is False and result.adopt_era_augmented_match is True


class TestEraCheckRule:
    """Each conjunct of the per-epoch rule can fail an epoch on its own (oracle: §6.8.1/§6.8.2)."""

    def test_a_ks_failure_alone_fails_the_epoch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """All p-values in [0.5, 1): the K–S fails, and none is below 0.05."""
        n = NULL_CONTROL_REPLICATE_FLOOR
        fake = _FakeTestA([0.5 + 0.5 * (i + 0.5) / n for i in range(n)])
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run({"e": _tiny_replicates(n)}, c_phi=0.5)
        (v,) = result.epochs
        assert not v.ks.passed and v.type_i.passed
        assert not v.passed and result.adopt_era_augmented_match

    def test_a_rate_failure_alone_fails_the_epoch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Uniform quantiles with six moved below 0.05: 16 of 200, the rate's failing count."""
        n = NULL_CONTROL_REPLICATE_FLOOR
        p = [(i + 0.5) / n for i in range(n)]
        p[100:106] = [0.01, 0.015, 0.02, 0.025, 0.03, 0.035]
        fake = _FakeTestA(p)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run({"e": _tiny_replicates(n)}, c_phi=0.5)
        (v,) = result.epochs
        assert v.ks.passed and v.type_i.count == 16 and not v.type_i.passed
        assert not v.passed and result.adopt_era_augmented_match

    def test_alpha_reaches_the_ks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """U(0.1, 1) quantiles: the K-S p is 0.028, so it fails at 0.05 and passes at 0.01."""
        n = NULL_CONTROL_REPLICATE_FLOOR
        p = [0.1 + 0.9 * (i + 0.5) / n for i in range(n)]
        for alpha, passes in ((0.05, False), (0.01, True)):
            monkeypatch.setattr(check_mod, "linear_sum_permutation_test", _FakeTestA(p))
            # 0.01 is off the registered 0.05, so it needs a reason (linear L1).
            reason = None if alpha == 0.05 else "alpha probe"
            result = _run(
                {"e": _tiny_replicates(n)}, c_phi=0.5, alpha=alpha, exploratory_reason=reason
            )
            assert 0.01 < result.epochs[0].ks.p_value < 0.05
            assert result.epochs[0].type_i.passed
            assert result.passed is passes
            assert result.config_echo["alpha"] == alpha


class TestEraCheckWiring:
    """What reaches Test A's engine, read off a spy at the production entry point.

    The engine (:func:`gcpsig.mmd.permutation.linear_sum_permutation_test`, linear by
    construction) takes the φ-weighted features, ``B`` and the seed. So c and the depth reach it
    through the weighting, and the reason through the B floor ``epoch_replicate_p`` checks ahead
    of it; T is the result's metadata (``config_echo``).
    """

    @staticmethod
    def _weighted(features: np.ndarray, c: float, depth: int) -> np.ndarray:
        return phi_weight(features, c=c, n_channels=N_CHANNELS, depth=depth)

    def test_test_a_is_called_as_registered(self, monkeypatch: pytest.MonkeyPatch) -> None:
        n = NULL_CONTROL_REPLICATE_FLOOR
        reps = _tiny_replicates(n)
        fake = _FakeTestA([0.5] * n)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run({"e": reps}, c_phi=1.5)
        assert len(fake.calls) == n
        for r, (rep, call) in enumerate(zip(reps, fake.calls, strict=True)):
            assert np.array_equal(call["X"], self._weighted(rep.event_features, 1.5, 5))
            assert np.array_equal(call["Y"], self._weighted(rep.baseline_features, 1.5, 5))
            assert call["B"] == B_PREREG == 10_000
            assert call["seed"] == check_mod.era_check_seed("e", r)
        # The weighting can tell c apart on these features (replicate 0's rows are zero).
        other_c = self._weighted(reps[1].event_features, 0.5, 5)
        assert not np.array_equal(fake.calls[1]["X"], other_c)
        seeds = [call["seed"] for call in fake.calls]
        assert len(set(seeds)) == n, "every replicate draws its own permutations"
        assert result.config_echo["T_seconds"] == 900 and result.config_echo["depth"] == 5
        assert result.epochs[0].p_values == (0.5,) * n

    def test_a_non_default_configuration_reaches_test_a(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The defaults above equal the registered values, so a mutant that ignores them passes."""
        fake = _FakeTestA([0.5] * 3)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run(
            {"a": _tiny_replicates(3, depth=4, window_seconds=30)},
            c_phi=2.0,
            depth=4,
            T_seconds=30,
            B=99,
            exploratory_reason="why",
        )
        reps = _tiny_replicates(3, depth=4, window_seconds=30)
        assert len(fake.calls) == 3, (
            "B = 99 ran: the reason reached the B floor ahead of the engine"
        )
        for rep, call in zip(reps, fake.calls, strict=True):
            assert call["B"] == 99
            assert np.array_equal(call["X"], self._weighted(rep.event_features, 2.0, 4))
            assert np.array_equal(call["Y"], self._weighted(rep.baseline_features, 2.0, 4))
        assert {k: result.config_echo[k] for k in ("c_phi", "depth", "T_seconds", "B")} == {
            "c_phi": 2.0,
            "depth": 4,
            "T_seconds": 30,
            "B": 99,
        }

    def test_the_floor_is_the_null_controls_floor(self) -> None:
        assert ERA_CHECK_REPLICATE_FLOOR == NULL_CONTROL_REPLICATE_FLOOR == 200


class TestEraCheckFloors:
    """Both registered floors, refused through the runner before anything is scored."""

    def test_one_replicate_short_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 400)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        reps = {"a": _tiny_replicates(200), "b": _tiny_replicates(199)}
        with pytest.raises(ProtocolViolationError):
            _run(reps, c_phi=0.5)
        assert fake.calls == [], "refused before epoch 'a' was scored"

    def test_exactly_the_floor_is_accepted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 200)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run({"a": _tiny_replicates(200)}, c_phi=0.5)
        assert result.config_echo["n_replicates_by_epoch"] == {"a": 200}

    def test_a_reason_admits_a_short_epoch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 3)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        result = _run({"a": _tiny_replicates(3)}, c_phi=0.5, exploratory_reason="why")
        assert result.config_echo["exploratory_reason"] == "why"
        assert len(fake.calls) == 3, "the short epoch was scored"

    def test_b_below_the_floor_is_refused_before_scoring(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = _FakeTestA([0.5] * 200)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(ProtocolViolationError):
            _run({"a": _tiny_replicates(200)}, c_phi=0.5, B=B_PREREG - 1)
        assert fake.calls == []

    def test_a_flag_is_not_a_reason(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 4)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(TypeError):
            _run({"a": _tiny_replicates(1)}, c_phi=0.5, exploratory_reason=True)
        assert fake.calls == [], "refused by the runner, not by Test A"

    def test_no_epoch_and_an_empty_epoch_are_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Before scoring: without its guard the empty epoch was caught only by the K-S test's
        own empty-stream refusal, after epoch a had been scored (vacuity V6)."""
        fake = _FakeTestA([0.5] * 4)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(ValueError):
            _run({}, c_phi=0.5, exploratory_reason="t")
        with pytest.raises(ValueError):
            _run({"a": _tiny_replicates(2), "b": []}, c_phi=0.5, exploratory_reason="t")
        assert fake.calls == []


class TestEraCheckDeterminism:
    def test_the_mapping_order_does_not_matter(self) -> None:
        """Given one plan, the mapping's order changes nothing; results follow the plan's order."""
        reps = _epoch_reps((1.6, 1.0), n_replicates=6, seed=5)
        plan = _plan(reps)
        kw: dict[str, Any] = {
            "c_phi": 0.5,
            "depth": 4,
            "T_seconds": 30,
            "B": 99,
            "seed": 7,
            "exploratory_reason": "unit test",
        }
        forward = run_era_check(reps, plan=plan, **kw)
        backward = run_era_check(dict(reversed(list(reps.items()))), plan=plan, **kw)
        assert list(reps) != list(dict(reversed(list(reps.items())))), "the orders must differ"
        assert forward == backward
        assert [v.epoch for v in forward.epochs] == [m.label for m in plan]

    def test_the_seed_is_the_one_used(self) -> None:
        reps = _epoch_reps((1.0,), n_replicates=6, seed=5)
        a, b, c = _check(reps, seed=7), _check(reps, seed=7), _check(reps, seed=8)
        assert a == b
        assert a.epochs[0].p_values != c.epochs[0].p_values

    def test_matched_replicates_share_one_era_and_imbalanced_ones_do_not(self) -> None:
        """The generator's two regimes, read off the windows' variance (scales 4.0 and 1.0).

        Feature 9 is the word (2, 2), the data channel's level-2 diagonal: half the squared
        increment, so its mean scales with the variance. Feature 4, the time channel's, does not.
        Measured: baselines over events 1.21 matched, 0.32 with the baselines from scale 1.0.
        """
        (m0,) = _epoch_reps((4.0, 1.0), n_replicates=1, seed=2, m_events=20)["epoch_0"]
        (x0,) = _epoch_reps(
            (4.0, 1.0), n_replicates=1, seed=2, baseline_era_weights=(0.0, 1.0), m_events=20
        )["epoch_0"]
        assert np.array_equal(m0.event_features, x0.event_features)
        ratio_matched = m0.baseline_features[:, 9].mean() / m0.event_features[:, 9].mean()
        ratio_mixed = x0.baseline_features[:, 9].mean() / x0.event_features[:, 9].mean()
        assert 0.5 < ratio_matched < 2.0
        assert ratio_mixed < 0.5


class TestEraCheckEpochIndependence:
    """Review I3: an epoch's verdict is a function of its own replicates and the master seed."""

    def test_another_epochs_presence_does_not_change_an_epochs_draws(self) -> None:
        reps = _epoch_reps((1.0, 1.0), n_replicates=6, seed=11)
        alone = _check({"b": reps["epoch_1"]}, seed=3)
        both = _check({"a": reps["epoch_0"], "b": reps["epoch_1"]}, seed=3)
        renamed = _check({"zz": reps["epoch_0"], "b": reps["epoch_1"]}, seed=3)
        (b_alone,) = alone.epochs
        b_both = next(v for v in both.epochs if v.epoch == "b")
        b_renamed = next(v for v in renamed.epochs if v.epoch == "b")
        assert b_alone.p_values == b_both.p_values == b_renamed.p_values

    @pytest.mark.parametrize("labels", [("a", 9), (9, 10)], ids=["mixed", "all-int"])
    def test_a_label_that_is_not_a_string_is_refused_before_scoring(
        self, monkeypatch: pytest.MonkeyPatch, labels: tuple[object, object]
    ) -> None:
        """All-integer labels sort without complaint, so only the label check refuses them."""
        fake = _FakeTestA([0.5] * 4)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(TypeError):
            run_era_check(
                {label: _tiny_replicates(2) for label in labels},  # type: ignore[misc]
                plan=tuple(MergedEpoch(members=(str(x),), n_events=2) for x in labels),
                c_phi=0.5,
                exploratory_reason="t",
            )
        assert fake.calls == []


class TestEraCheckInputsRefusedBeforeScoring:
    """Reviews I4 and I6: every malformed input is refused before Test A runs at all.

    The malformed replicate sits in the second epoch, so a refusal that came only from Test A
    would arrive after the first epoch had been scored.
    """

    @pytest.mark.parametrize("alpha", [0.0, -1.0, 1.0, float("nan")])
    def test_alpha_outside_the_unit_interval(
        self, monkeypatch: pytest.MonkeyPatch, alpha: float
    ) -> None:
        fake = _FakeTestA([0.5] * 400)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(ValueError):
            _run({"a": _tiny_replicates(200)}, c_phi=0.5, alpha=alpha)
        assert fake.calls == []

    @pytest.mark.parametrize(
        "event, baseline",
        [
            (np.zeros((1, 1364)), np.zeros((8, 1364))),
            (np.zeros((2, 340)), np.zeros((8, 340))),
            (np.zeros((2, 1364)), np.zeros((8, 340))),
            (np.zeros(1364), np.zeros((8, 1364))),
            (np.full((2, 1364), np.nan), np.zeros((8, 1364))),
            (np.zeros((2, 1364)), np.full((8, 1364), np.inf)),
        ],
        ids=["one-event", "wrong-dim", "mixed-dim", "1-d", "nan", "inf"],
    )
    def test_a_malformed_replicate(
        self, monkeypatch: pytest.MonkeyPatch, event: np.ndarray, baseline: np.ndarray
    ) -> None:
        fake = _FakeTestA([0.5] * 10)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        bad = [
            *_tiny_replicates(2),
            EpochReplicate(
                event_features=event,
                baseline_features=baseline,
                sub_window_tau=3,
                window_seconds=900,
            ),
        ]
        with pytest.raises(ValueError):
            _run({"a": _tiny_replicates(3), "b": bad}, c_phi=0.5, exploratory_reason="t")
        assert fake.calls == []

    # The malformed sets above sit at 2 + 8 baselines, exactly the 45-labeling group floor: at
    # 2 + 4 the floor refused every one of them first, so each named guard could be deleted with
    # the test still green (review, chunk 5, vacuity V5). "one-event" stays masked by the floor
    # (one event admits at most 11 labelings); the event side of the two-row minimum is dominated.

    def test_one_baseline_where_the_group_floor_cannot_see_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """44 events against 1 baseline: C(45, 44) = 45 passes the floor; only the two-row
        minimum refuses it (vacuity V5)."""
        fake = _FakeTestA([0.5] * 10)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        reps = [_rep(44, 8), _rep(44, 1)]
        plan = (MergedEpoch(("a",), 2), MergedEpoch(("b",), 44))
        with pytest.raises(ValueError):
            run_era_check(
                {"a": _tiny_replicates(3), "b": reps}, plan=plan, c_phi=0.5, exploratory_reason="t"
            )
        assert fake.calls == []

    @pytest.mark.parametrize("alpha", [0.0, 1.0])
    def test_alpha_outside_the_unit_interval_with_a_reason(
        self, monkeypatch: pytest.MonkeyPatch, alpha: float
    ) -> None:
        """With a reason the registered-configuration audit is lifted, so only the range guard
        can refuse: without one, alpha = 1.0 was refused as off the registered 0.05 first, and a
        bound of 1.1 passed (cr5, ``era_uniformity.py:773``)."""
        fake = _FakeTestA([0.5] * 400)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        with pytest.raises(ValueError):
            _run({"a": _tiny_replicates(200)}, c_phi=0.5, alpha=alpha, exploratory_reason="t")
        assert fake.calls == []

    @pytest.mark.parametrize("alpha", [0.0, -1.0, 1.0])
    def test_the_scenario_harness_refuses_alpha_too(self, alpha: float) -> None:
        with pytest.raises(ValueError):
            run_era_uniformity_check(**{**_TINY, "alpha": alpha})  # type: ignore[arg-type]


class TestEraCheckMeetsFloors:
    """Review I5: a sub-floor run says so in its result, not only in the echo.

    The spy returns uniform quantiles, which pass both conjuncts, so ``passed`` reads True and
    only ``meets_floors`` tells the runs apart.
    """

    @staticmethod
    def _uniform(n: int) -> list[float]:
        return [(i + 0.5) / n for i in range(n)]

    def test_the_registered_floors_are_met(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            check_mod, "linear_sum_permutation_test", _FakeTestA(self._uniform(200))
        )
        assert _run({"a": _tiny_replicates(200)}, c_phi=0.5).meets_floors is True

    def test_one_replicate_short_with_a_reason_does_not(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            check_mod,
            "linear_sum_permutation_test",
            _FakeTestA(self._uniform(200) + self._uniform(199)),
        )
        r = _run(
            {"a": _tiny_replicates(200), "b": _tiny_replicates(199)},
            c_phi=0.5,
            exploratory_reason="t",
        )
        assert r.passed is True and r.meets_floors is False

    def test_b_one_short_with_a_reason_does_not(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            check_mod, "linear_sum_permutation_test", _FakeTestA(self._uniform(200))
        )
        r = _run({"a": _tiny_replicates(200)}, c_phi=0.5, B=B_PREREG - 1, exploratory_reason="t")
        assert r.passed is True and r.meets_floors is False

    def test_a_reason_alone_does_not_unmeet_them(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            check_mod, "linear_sum_permutation_test", _FakeTestA(self._uniform(200))
        )
        r = _run({"a": _tiny_replicates(200)}, c_phi=0.5, exploratory_reason="t")
        assert r.meets_floors is True


class TestMergeSmallEpochs:
    """§7.8-D2's merge rule (review I6; amendment 2026-10-01, fourth entry), cell by cell.

    Oracle: the rule as written — an epoch with fewer than two registered events merges into the
    preceding epoch, the first into the following one.
    """

    @staticmethod
    def _groups(counts: list[tuple[str, int]]) -> list[tuple[tuple[str, ...], int]]:
        return [(m.members, m.n_events) for m in merge_small_epochs(counts)]

    def test_the_threshold_is_two(self) -> None:
        assert MIN_EPOCH_EVENTS == 2

    def test_no_small_epoch_changes_nothing(self) -> None:
        assert self._groups([("a", 2), ("b", 5)]) == [(("a",), 2), (("b",), 5)]

    def test_exactly_two_events_stands_alone_in_any_position(self) -> None:
        """The boundary from the side that is kept: two events is enough, first or not."""
        assert self._groups([("a", 5), ("b", 2), ("c", 3)]) == [
            (("a",), 5),
            (("b",), 2),
            (("c",), 3),
        ]

    def test_a_small_epoch_merges_into_the_preceding_one(self) -> None:
        assert self._groups([("a", 5), ("b", 1), ("c", 4)]) == [(("a", "b"), 6), (("c",), 4)]
        assert self._groups([("a", 5), ("b", 0)]) == [(("a", "b"), 5)]

    def test_consecutive_small_epochs_all_merge_backwards(self) -> None:
        assert self._groups([("a", 5), ("b", 1), ("c", 1)]) == [(("a", "b", "c"), 7)]

    def test_a_small_first_epoch_merges_into_the_following_one(self) -> None:
        assert self._groups([("a", 1), ("b", 5), ("c", 3)]) == [(("a", "b"), 6), (("c",), 3)]

    def test_two_small_epochs_at_the_start_make_one(self) -> None:
        assert self._groups([("a", 1), ("b", 1), ("c", 3)]) == [(("a", "b"), 2), (("c",), 3)]

    def test_too_few_events_in_all_is_refused(self) -> None:
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 1)])
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 0), ("b", 1)])
        assert self._groups([("a", 2)]) == [(("a",), 2)]

    def test_malformed_input_is_refused(self) -> None:
        with pytest.raises(ValueError):
            merge_small_epochs([])
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 3), ("a", 4)])
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 3), ("b", -1)])
        with pytest.raises(TypeError):
            merge_small_epochs([(9, 3)])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            merge_small_epochs([("a", 3.0)])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            merge_small_epochs([("a", True)])

    def test_the_label_is_the_members_joined(self) -> None:
        assert MergedEpoch(members=("a", "b"), n_events=3).label == "a+b"
        assert MergedEpoch(members=("a",), n_events=3).label == "a"


class TestBlockRestrictedRefusesNonFinite:
    """Review I7: a NaN returned p = 1/(B + 1), the smallest attainable, from no information."""

    @pytest.mark.parametrize("where", ["X", "Y"])
    @pytest.mark.parametrize("value", [np.nan, np.inf])
    def test_a_non_finite_coordinate(self, where: str, value: float) -> None:
        X, Y = _RNG.normal(size=(4, 6)), _RNG.normal(size=(8, 6))
        (X if where == "X" else Y)[0, 0] = value
        with pytest.raises(ValueError):
            block_restricted_level_permutation_test(X, Y, offsets=[(0, 6)], B=9)


def _rep(n_event: int, n_baseline: int, *, tau: int = 3) -> EpochReplicate:
    return EpochReplicate(
        event_features=np.zeros((n_event, 1364)),
        baseline_features=np.zeros((n_baseline, 1364)),
        sub_window_tau=tau,
        window_seconds=900,
    )


class TestEraCheckProducerContract:
    """Review S1, S2, S4 (chunk 5, seams): what the check now refuses of its producer.

    Each case is refused before Test A runs. The oracles: §7.8-D2 (Test A at the headline
    τ_s = 3; each set has its epoch's registered event count), §4.5 (10 matched baselines per
    event, a shortfall flagged, not refused), and the §9.1 grid for c.
    """

    @pytest.fixture
    def spy(self, monkeypatch: pytest.MonkeyPatch) -> _FakeTestA:
        fake = _FakeTestA([0.5] * 400)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        return fake

    @staticmethod
    def _call(
        reps: Mapping[str, Sequence[EpochReplicate]], plan: Sequence[MergedEpoch], **kw: Any
    ) -> EraCheckResult:
        return run_era_check(
            reps,
            plan=plan,
            c_phi=kw.pop("c_phi", 0.5),
            exploratory_reason=kw.pop("exploratory_reason", "t"),
            **kw,
        )

    @pytest.mark.parametrize("tau", [15, 300, 2])
    def test_features_off_the_headline_tau_are_refused(self, spy: _FakeTestA, tau: int) -> None:
        """Whole-window features share the dimension and gave the opposite verdict (S1)."""
        plan = (MergedEpoch(("a",), 3),)
        with pytest.raises(ValueError):
            self._call({"a": [_rep(3, 30), _rep(3, 30, tau=tau)]}, plan)
        assert spy.calls == []

    def test_the_tau_is_echoed(self, spy: _FakeTestA) -> None:
        r = self._call({"a": [_rep(3, 30)]}, (MergedEpoch(("a",), 3),))
        assert r.config_echo["sub_window_tau"] == 3
        assert r.config_echo["plan"] == [[["a"], 3]]

    def test_a_set_smaller_than_its_epochs_registered_count_is_refused(
        self, spy: _FakeTestA
    ) -> None:
        """A 2-event set passed where the registered 10 failed, on the same windows (S2)."""
        with pytest.raises(ValueError):
            self._call({"a": [_rep(2, 20)]}, (MergedEpoch(("a",), 10),))
        with pytest.raises(ValueError):
            self._call({"a": [_rep(11, 20)]}, (MergedEpoch(("a",), 10),))
        assert spy.calls == []

    def test_baselines_up_to_ten_per_event_and_no_more(self, spy: _FakeTestA) -> None:
        plan = (MergedEpoch(("a",), 3),)
        assert self._call({"a": [_rep(3, 30)]}, plan).epochs[0].epoch == "a"
        assert self._call({"a": [_rep(3, 9)]}, plan).epochs[0].epoch == "a"  # §4.5 shortfall
        n_calls = len(spy.calls)
        with pytest.raises(ValueError):
            self._call({"a": [_rep(3, 31)]}, plan)
        assert len(spy.calls) == n_calls

    def test_the_epochs_must_be_exactly_the_plans(self, spy: _FakeTestA) -> None:
        """Raw roster labels in place of merged ones, a missing epoch, or an extra one."""
        plan = merge_small_epochs([("e1", 1), ("e2", 40), ("e3", 7)])
        assert [m.label for m in plan] == ["e1+e2", "e3"]
        raw = {"e1": [_rep(2, 4)], "e2": [_rep(2, 4)], "e3": [_rep(7, 4)]}
        for reps in (raw, {"e1+e2": [_rep(41, 4)]}, {**raw, "e1+e2": [_rep(41, 4)]}):
            with pytest.raises(ValueError):
                self._call(reps, plan)
        assert spy.calls == []
        ok = self._call({"e1+e2": [_rep(41, 4)], "e3": [_rep(7, 4)]}, plan)
        assert [v.epoch for v in ok.epochs] == ["e1+e2", "e3"]

    def test_a_plan_that_skipped_the_merge_or_repeats_is_refused(self, spy: _FakeTestA) -> None:
        with pytest.raises(ValueError):
            self._call({"a": [_rep(2, 4)]}, (MergedEpoch(("a",), 1),))
        # At the group floor, so only the repeat guard can refuse it (vacuity V5).
        with pytest.raises(ValueError):
            self._call({"a": [_rep(2, 8)]}, (MergedEpoch(("a",), 2), MergedEpoch(("a",), 2)))
        with pytest.raises(ValueError):
            self._call({"a": [_rep(2, 4)]}, ())
        assert spy.calls == []

    @pytest.mark.parametrize("c", [0.0, -0.5, float("inf"), float("nan")])
    def test_a_degenerate_c_is_refused_even_with_a_reason(self, spy: _FakeTestA, c: float) -> None:
        """At c = 0 every p is 1, and the check adopted the match from no information (S4)."""
        with pytest.raises(ValueError):
            self._call({"a": [_rep(3, 30)]}, (MergedEpoch(("a",), 3),), c_phi=c)
        assert spy.calls == []

    def test_an_off_grid_c_needs_a_reason(self, spy: _FakeTestA) -> None:
        plan = (MergedEpoch(("a",), 3),)
        reps = {"a": [_rep(3, 30)] * ERA_CHECK_REPLICATE_FLOOR}
        with pytest.raises(ValueError):
            run_era_check(reps, plan=plan, c_phi=0.75)
        assert spy.calls == []
        assert self._call(reps, plan, c_phi=0.75).config_echo["c_phi"] == 0.75

    def test_every_grid_c_is_accepted_without_a_reason(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        plan = (MergedEpoch(("a",), 3),)
        reps = {"a": [_rep(3, 30)] * ERA_CHECK_REPLICATE_FLOOR}
        for c in (0.25, 0.5, 1.0, 1.5, 2.0, 3.0):
            monkeypatch.setattr(check_mod, "linear_sum_permutation_test", _FakeTestA([0.5] * 200))
            assert run_era_check(reps, plan=plan, c_phi=c).config_echo["c_phi"] == c

    def test_a_plus_in_a_roster_label_is_refused_by_the_merge(self) -> None:
        """``"a+b"`` alone would collide with the merge of ``a`` and ``b`` (S2)."""
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 1), ("b", 5), ("a+b", 3)])

    def test_results_follow_the_plans_chronological_order(self, spy: _FakeTestA) -> None:
        """The plan is chronological, and labels need not sort that way."""
        plan = (MergedEpoch(("late",), 3), MergedEpoch(("early",), 3))
        r = self._call({"early": [_rep(3, 30)], "late": [_rep(3, 30)]}, plan)
        assert [v.epoch for v in r.epochs] == ["late", "early"]

    def test_synthetic_replicates_record_the_tau_they_were_built_at(self) -> None:
        reps = synthetic_epoch_replicates(
            era_scales=(1.0,),
            n_replicates=1,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=30,
            n_eggs=4,
            depth=4,
            sub_window_tau=15,
            seed=1,
        )
        assert reps["epoch_0"][0].sub_window_tau == 15
        with pytest.raises(ValueError):
            run_era_check(
                reps,
                plan=(MergedEpoch(("epoch_0",), 4),),
                c_phi=0.5,
                depth=4,
                T_seconds=30,
                B=99,
                exploratory_reason="t",
            )


class TestEraFeaturesAndRuleHaveOneSource:
    """Review R1 and R3 (chunk 5): the era check's feature and its rule are the shared ones."""

    def test_doubling_network_z_series_doubles_level_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle as in ``test_uniformity``: level 1's value channels are linear in the series."""
        from gcpsig.paths.window import Window

        def draw() -> np.ndarray:
            reps = synthetic_epoch_replicates(
                era_scales=(1.0,),
                n_replicates=1,
                m_events=2,
                n_baseline_per_event=1,
                T_seconds=30,
                n_eggs=3,
                depth=4,
                seed=3,
            )
            return reps["epoch_0"][0].event_features

        base = draw()
        real = Window.network_z_series
        monkeypatch.setattr(Window, "network_z_series", lambda self: 2.0 * real(self))
        doubled = draw()
        np.testing.assert_allclose(doubled[:, [1, 3]], 2.0 * base[:, [1, 3]], rtol=1e-12)
        assert not np.allclose(doubled[:, [1, 3]], base[:, [1, 3]])

    def test_each_epoch_is_read_by_the_shared_rule(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A rule that fails every stream fails every epoch, and sees each epoch's p-values."""
        from gcpsig.controls.runners import uniformity

        seen: list[tuple[float, ...]] = []

        def failing_rule(p: Any, *, alpha: float) -> uniformity.NullStreamVerdict:
            seen.append(tuple(p))
            real = uniformity.null_stream_rule(p, alpha=alpha)
            return uniformity.NullStreamVerdict(ks=real.ks, rate=real.rate, passed=False)

        monkeypatch.setattr(check_mod, "null_stream_rule", failing_rule)
        n = NULL_CONTROL_REPLICATE_FLOOR
        monkeypatch.setattr(
            check_mod, "linear_sum_permutation_test", _FakeTestA([(i + 0.5) / n for i in range(n)])
        )
        r = _run({"a": _tiny_replicates(n)}, c_phi=0.5)
        assert r.failing_epochs == ("a",) and r.adopt_era_augmented_match
        assert seen == [r.epochs[0].p_values]


class TestBlockRestrictedNullUnderBetweenBlockHeterogeneity:
    """Review F3 (chunk 5): the property that makes the block null D2-(iii)'s mitigation.

    Oracle: restricted permutation within exchangeability blocks (Good 2005; Winkler et al.
    2015) is exact whatever the blocks' laws. Every member of block i is i.i.d. N(μ_i, I) with
    μ_i drawn N(0, 3²), so exchangeability holds within blocks and fails between them: the block
    null must stay uniform, and the free permutation must not (its p-values pile toward 1). The
    draw-by-draw test above restates the code's own scheme; this one separates the two nulls.
    """

    def test_the_block_null_stays_uniform_where_the_pooled_one_does_not(self) -> None:
        from scipy import stats

        from gcpsig.controls.runners.event_set_calibration import (
            fast_linear_level_permutation_test,
        )

        rng = np.random.default_rng(20261001)
        n_blocks, k, dim, offsets = 20, 4, 6, [(0, 3), (3, 6)]
        block_p, pooled_p = [], []
        for _ in range(150):
            mu = rng.normal(0.0, 3.0, size=(n_blocks, dim))
            X = mu + rng.standard_normal((n_blocks, dim))
            Y = np.repeat(mu, k, axis=0) + rng.standard_normal((n_blocks * k, dim))
            seed = int(rng.integers(2**31))
            block_p.append(
                block_restricted_level_permutation_test(
                    X, Y, offsets=offsets, B=99, seed=seed
                ).p_value_at_c(1.0)
            )
            pooled_p.append(
                fast_linear_level_permutation_test(
                    X, Y, offsets=offsets, B=99, seed=seed
                ).p_value_at_c(1.0)
            )
        assert stats.kstest(block_p, "uniform").pvalue > 0.05
        assert 0.4 < float(np.mean(block_p)) < 0.6
        assert float(np.mean(pooled_p)) > 0.9


class TestThePermutationGroupFloor:
    """Review F1 (chunk 5; amendment 2026-10-01, fifth entry), cell by cell.

    Oracle: the rule as decided — a pseudo-event set needs at least 45 distinct labelings,
    C(n_events + n_baselines, n_events); an epoch whose sets fall short merges, by the same
    direction rule as the event-count floor, until every epoch can be tested.
    """

    def test_the_floor_and_the_count(self) -> None:
        assert MIN_PERMUTATION_GROUP == 45
        assert permutation_group_size(2, 8) == 45
        assert permutation_group_size(2, 7) == 36
        assert permutation_group_size(2, 20) == 231

    def test_the_check_refuses_a_set_below_the_floor(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 10)
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        plan = (MergedEpoch(("a",), 2),)
        with pytest.raises(ValueError):
            run_era_check({"a": [_rep(2, 7)]}, plan=plan, c_phi=0.5, exploratory_reason="t")
        assert fake.calls == []
        r = run_era_check({"a": [_rep(2, 8)]}, plan=plan, c_phi=0.5, exploratory_reason="t")
        assert r.epochs[0].epoch == "a" and len(fake.calls) == 1

    @staticmethod
    def _merge(
        counts: list[tuple[str, int]], baselines: dict[tuple[str, ...], int]
    ) -> list[tuple[tuple[str, ...], int]]:
        plan = merge_small_epochs(counts, smallest_baselines=lambda m: baselines.get(m, 100))
        return [(m.members, m.n_events) for m in plan]

    def test_a_short_matched_epoch_merges_into_the_preceding_one(self) -> None:
        # b has enough events but its sets reach 3 baselines: C(5, 2) = 10 labelings.
        got = self._merge([("a", 5), ("b", 2), ("c", 4)], {("b",): 3})
        assert got == [(("a", "b"), 7), (("c",), 4)]

    def test_a_short_matched_first_epoch_merges_into_the_following_one(self) -> None:
        got = self._merge([("a", 2), ("b", 5)], {("a",): 7})
        assert got == [(("a", "b"), 7)]

    def test_the_rule_reapplies_until_every_epoch_can_be_tested(self) -> None:
        """A merged epoch whose sets still fall short merges again."""
        got = self._merge(
            [("a", 4), ("b", 2), ("c", 4)], {("b",): 2, ("a", "b"): 1, ("a", "b", "c"): 3}
        )
        assert got == [(("a", "b", "c"), 10)]

    def test_exactly_the_floor_stands_alone(self) -> None:
        assert self._merge([("a", 5), ("b", 2)], {("b",): 8}) == [(("a",), 5), (("b",), 2)]

    def test_one_epoch_that_still_cannot_be_tested_is_refused(self) -> None:
        with pytest.raises(ValueError):
            self._merge([("a", 2), ("b", 2)], {("a",): 1, ("b",): 1, ("a", "b"): 2})

    def test_a_bad_baseline_count_is_refused(self) -> None:
        # Two epochs: without the guard a negative count makes C(...) zero and the epoch merges
        # silently; one epoch alone would raise either way.
        with pytest.raises(ValueError):
            merge_small_epochs(
                [("a", 5), ("b", 3)], smallest_baselines=lambda m: -1 if m == ("b",) else 10
            )
        with pytest.raises(TypeError):
            merge_small_epochs([("a", 3)], smallest_baselines=lambda m: 4.0)  # type: ignore[arg-type,return-value]
        with pytest.raises(TypeError):
            merge_small_epochs([("a", 3)], smallest_baselines=lambda m: True)

    def test_a_zero_baseline_count_merges_rather_than_raising(self) -> None:
        """Zero baselines is untestable, not malformed: the epoch merges (cr5,
        ``era_uniformity.py:591``, where ``<= 0`` refused it)."""
        assert self._merge([("a", 5), ("b", 3)], {("b",): 0}) == [(("a", "b"), 8)]

    def test_without_baselines_the_event_count_rule_alone_applies(self) -> None:
        plan = merge_small_epochs([("a", 5), ("b", 2), ("c", 1)])
        assert [(m.members, m.n_events) for m in plan] == [(("a",), 5), (("b", "c"), 3)]


class TestEraCheckRegisteredConfiguration:
    """Review L1 and L2 (chunk 5, linear): α, L, T and the seed were unguarded, and the windows'
    length was never checked. α alone flipped the verdict with ``meets_floors`` true, and 30-s
    windows passed where 900-s ones failed while the echo read T = 900."""

    @pytest.fixture
    def spy(self, monkeypatch: pytest.MonkeyPatch) -> _FakeTestA:
        fake = _FakeTestA([(i % 200 + 0.5) / 200 for i in range(400)])
        monkeypatch.setattr(check_mod, "linear_sum_permutation_test", fake)
        return fake

    @pytest.mark.parametrize(
        "change",
        [{"alpha": 0.01}, {"depth": 4}, {"T_seconds": 300}, {"seed": 20260507}],
        ids=["alpha", "depth", "T", "seed"],
    )
    def test_an_unregistered_setting_needs_a_reason(
        self, spy: _FakeTestA, change: dict[str, Any]
    ) -> None:
        with pytest.raises(ProtocolViolationError):
            _run({"a": _tiny_replicates(200)}, c_phi=0.5, **change)
        assert spy.calls == []

    def test_the_registered_call_is_registered(self, spy: _FakeTestA) -> None:
        r = _run({"a": _tiny_replicates(200)}, c_phi=0.5)
        assert r.registered is True and r.meets_floors is True

    @pytest.mark.parametrize(
        "change",
        [{"alpha": 0.01}, {"seed": 20260507}, {"c_phi": 0.75}, {"B": B_PREREG - 1}],
        ids=["alpha", "seed", "c-off-grid", "B"],
    )
    def test_with_a_reason_it_runs_but_is_not_registered(
        self, spy: _FakeTestA, change: dict[str, Any]
    ) -> None:
        kw: dict[str, Any] = {"c_phi": 0.5, **change}
        r = _run({"a": _tiny_replicates(200)}, exploratory_reason="probe", **kw)
        assert r.registered is False

    def test_a_reason_alone_leaves_a_registered_run_registered(self, spy: _FakeTestA) -> None:
        r = _run({"a": _tiny_replicates(200)}, c_phi=0.5, exploratory_reason="probe")
        assert r.registered is True

    def test_windows_of_another_length_are_refused(self, spy: _FakeTestA) -> None:
        with pytest.raises(ValueError):
            _run({"a": _tiny_replicates(200, window_seconds=30)}, c_phi=0.5)
        assert spy.calls == []

    def test_synthetic_replicates_record_their_window_length(self) -> None:
        reps = synthetic_epoch_replicates(
            era_scales=(1.0,),
            n_replicates=1,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=30,
            n_eggs=4,
            depth=4,
            seed=1,
        )
        assert reps["epoch_0"][0].window_seconds == 30


class TestTheTwoBaselineMergeCell:
    """Review L5 (chunk 5, linear; amendment 2026-10-01, seventh entry): a set with one matched
    baseline is too small to test however many events it has, so its epoch merges."""

    def test_the_constant(self) -> None:
        assert MIN_SET_BASELINES == 2

    def test_a_one_baseline_epoch_merges_though_its_group_passes(self) -> None:
        assert permutation_group_size(44, 1) == 45
        plan = merge_small_epochs(
            [("a", 44), ("b", 5)],
            smallest_baselines=lambda m: 1 if m == ("a",) else 10,
        )
        assert [(m.members, m.n_events) for m in plan] == [(("a", "b"), 49)]

    def test_two_baselines_stand_alone(self) -> None:
        plan = merge_small_epochs(
            [("a", 44), ("b", 5)], smallest_baselines=lambda m: 2 if m == ("a",) else 10
        )
        assert [(m.members, m.n_events) for m in plan] == [(("a",), 44), (("b",), 5)]

    def test_one_epoch_with_one_baseline_is_refused(self) -> None:
        with pytest.raises(ValueError):
            merge_small_epochs([("a", 44)], smallest_baselines=lambda m: 1)


class TestTheCampaignsSurvivorsAtHead:
    """Closures for cr5's survivors in this module (``scripts/hpc/mutation/campaigns/README.md``)."""

    @pytest.mark.parametrize(
        "cls",
        [
            era_mod._EraReplicateSpec,
            era_mod.EraReplicateOutcome,
            era_mod.EraUniformityResult,
            MergedEpoch,
            EpochReplicate,
            era_mod.EpochVerdict,
            EraCheckResult,
        ],
    )
    def test_every_record_is_frozen(self, cls: Any) -> None:
        """A result record a caller could rewrite after the check is not a record."""
        assert cls.__dataclass_params__.frozen

    @pytest.mark.parametrize(
        "kwargs",
        [{"era_scales": ()}, {"era_scales": (1.0, 0.0)}, {"n_replicates": 0}],
        ids=["no_era", "a_zero_scale", "no_replicate"],
    )
    def test_the_synthetic_epochs_refuse_bad_inputs(
        self, kwargs: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Refused before any window is drawn: a zero scale was otherwise refused only later, by
        the variance-inflation generator, which masked the guard (cr5, ``era_uniformity.py:944``)."""

        class _DrawnError(Exception):
            pass

        def drawn(**_: Any) -> Any:
            raise _DrawnError

        monkeypatch.setattr(era_mod, "_era_window_features", drawn)
        base: dict[str, Any] = {
            "era_scales": (1.0,),
            "n_replicates": 1,
            "m_events": 2,
            "n_baseline_per_event": 1,
            "T_seconds": 30,
            "n_eggs": 3,
            "depth": 4,
            "seed": 3,
        }
        with pytest.raises(ValueError):
            synthetic_epoch_replicates(**{**base, **kwargs})

    def test_the_synthetic_epochs_read_the_seed_they_are_given(self) -> None:
        def draw(seed: int) -> np.ndarray:
            reps = synthetic_epoch_replicates(
                era_scales=(1.0,),
                n_replicates=1,
                m_events=2,
                n_baseline_per_event=1,
                T_seconds=30,
                n_eggs=3,
                depth=4,
                seed=seed,
            )
            return reps["epoch_0"][0].event_features

        np.testing.assert_array_equal(draw(3), draw(3))
        assert not np.array_equal(draw(3), draw(4))

    def test_a_unit_scale_era_is_the_binomial_null(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Era scale 1.0 draws the binomial null (integer trial sums); any other scale the
        variance-inflation generator, which at 1.0 gives continuous values instead (cr5,
        ``era_uniformity.py:318``, where the null branch moved to scale 1.1)."""
        used: list[str] = []
        from gcpsig.controls.synthetic import BinomialNullGenerator, VarianceInflationGenerator

        def null() -> Any:
            used.append("null")
            return BinomialNullGenerator()

        def inflated(scale: float) -> Any:
            used.append(f"inflated {scale}")
            return VarianceInflationGenerator(scale)

        monkeypatch.setattr(era_mod, "BinomialNullGenerator", null)
        monkeypatch.setattr(era_mod, "VarianceInflationGenerator", inflated)
        synthetic_epoch_replicates(
            era_scales=(1.0, 1.1),
            n_replicates=1,
            m_events=2,
            n_baseline_per_event=1,
            T_seconds=30,
            n_eggs=3,
            depth=4,
            seed=3,
        )
        # Two eras, each 2 event and 2 baseline windows.
        assert used == ["null"] * 4 + ["inflated 1.1"] * 4

    def test_the_harness_reports_the_mean_era_match_share(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Shares 0.1, 0.2, 0.9: mean 0.4, median 0.2 (cr5, ``era_uniformity.py:457``)."""
        shares = iter((0.1, 0.2, 0.9))

        def outcome(spec: Any) -> Any:
            return era_mod.EraReplicateOutcome(
                p_pooled=0.5, p_block=0.5, mean_era_match_share=next(shares)
            )

        monkeypatch.setattr(era_mod, "_era_replicate", outcome)
        r = run_era_uniformity_check(n_workers=1, **{**_TINY, "n_replicates": 3})  # type: ignore[arg-type]
        assert r.mean_era_match_share == pytest.approx(0.4, abs=1e-15)

    def test_the_harness_defaults_are_the_registered_depth_and_tau(self) -> None:
        import inspect

        from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
        from gcpsig.paths.signature import HEADLINE_DEPTH

        params = inspect.signature(run_era_uniformity_check).parameters
        assert params["depth"].default == HEADLINE_DEPTH == 5
        assert params["sub_window_tau"].default == SUBPATH_TAU_HEADLINE == 3
