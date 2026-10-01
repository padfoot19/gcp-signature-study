"""Tests for the §7.8-D2 era-uniformity harness.

The load-bearing test is the check of the block-restricted fast path
against a brute-force reference, to 1e-12 absolute (measured 1.3e-15; the
two paths agree to ULP, not bit for bit — this said "exact-equality",
review chunk 5, claims C8), that redraws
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

from collections.abc import Mapping, Sequence

import numpy as np
import pytest

import gcpsig.controls.runners.era_uniformity as era_mod
from gcpsig.controls.runners.era_uniformity import (
    ERA_CHECK_REPLICATE_FLOOR,
    EpochReplicate,
    EraCheckResult,
    block_restricted_level_permutation_test,
    era_imbalance_audit,
    run_era_check,
    run_era_uniformity_check,
    synthetic_epoch_replicates,
)
from gcpsig.controls.runners.uniformity import NULL_CONTROL_REPLICATE_FLOOR
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError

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

    # Left alive knowingly: the three mutants on ``if n_workers <= 1``. That branch picks
    # serial execution over a process pool and the runner is worker-invariant by design —
    # the test above asserts it — so every perturbation of the threshold changes only how
    # long the control takes, never what it reports. They are equivalent mutants.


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


def _check(reps: Mapping[str, Sequence[EpochReplicate]], seed: int) -> EraCheckResult:
    """The real check at the same geometry; B = 99 is below the floor, so it carries a reason."""
    return run_era_check(
        reps, c_phi=0.5, depth=4, T_seconds=30, B=99, seed=seed, exploratory_reason="unit test"
    )


class _FakeTestA:
    """Stands in for Test A: records each call and returns the next scripted p-value."""

    def __init__(self, p_values: list[float]) -> None:
        self.p_values = list(p_values)
        self.calls: list[dict[str, object]] = []

    def __call__(self, event: np.ndarray, baseline: np.ndarray, **kwargs: object) -> object:
        self.calls.append({"event": event, "baseline": baseline, **kwargs})

        class _R:
            p_value = self.p_values[len(self.calls) - 1]

        return _R()


def _tiny_replicates(n: int) -> list[EpochReplicate]:
    """Feature-shaped placeholders; only a spy ever scores them."""
    return [
        EpochReplicate(
            event_features=np.full((2, 340), float(i)), baseline_features=np.zeros((4, 340))
        )
        for i in range(n)
    ]


class TestEraCheckVerdict:
    """The check's verdict on the two regimes it exists to separate, at seeds with margin.

    Oracle: §7.8-D2's premise. Within an epoch whose baselines share the events' era the null
    holds, so Test A's p-values are uniform; an epoch whose baselines come from another era's law
    is the imbalance the check must catch. The matched case is one seed with margin (K–S 0.91 and
    0.78, no rejection in 40), not a size claim — the check's own size is the two-part rule's.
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
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check({"e": _tiny_replicates(n)}, c_phi=0.5)
        (v,) = result.epochs
        assert not v.ks.passed and v.type_i.passed
        assert not v.passed and result.adopt_era_augmented_match

    def test_a_rate_failure_alone_fails_the_epoch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Uniform quantiles with six moved below 0.05: 16 of 200, the rate's failing count."""
        n = NULL_CONTROL_REPLICATE_FLOOR
        p = [(i + 0.5) / n for i in range(n)]
        p[100:106] = [0.01, 0.015, 0.02, 0.025, 0.03, 0.035]
        fake = _FakeTestA(p)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check({"e": _tiny_replicates(n)}, c_phi=0.5)
        (v,) = result.epochs
        assert v.ks.passed and v.type_i.count == 16 and not v.type_i.passed
        assert not v.passed and result.adopt_era_augmented_match

    def test_alpha_reaches_the_ks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """U(0.1, 1) quantiles: the K-S p is 0.028, so it fails at 0.05 and passes at 0.01."""
        n = NULL_CONTROL_REPLICATE_FLOOR
        p = [0.1 + 0.9 * (i + 0.5) / n for i in range(n)]
        for alpha, passes in ((0.05, False), (0.01, True)):
            monkeypatch.setattr(era_mod, "run_test_a_on_features", _FakeTestA(p))
            result = run_era_check({"e": _tiny_replicates(n)}, c_phi=0.5, alpha=alpha)
            assert 0.01 < result.epochs[0].ks.p_value < 0.05
            assert result.epochs[0].type_i.passed
            assert result.passed is passes
            assert result.config_echo["alpha"] == alpha


class TestEraCheckWiring:
    """What reaches Test A, read off a spy at the production entry point."""

    def test_test_a_is_called_as_registered(self, monkeypatch: pytest.MonkeyPatch) -> None:
        n = NULL_CONTROL_REPLICATE_FLOOR
        reps = _tiny_replicates(n)
        fake = _FakeTestA([0.5] * n)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check({"e": reps}, c_phi=0.75)
        assert len(fake.calls) == n
        for rep, call in zip(reps, fake.calls, strict=True):
            assert call["event"] is rep.event_features
            assert call["baseline"] is rep.baseline_features
            assert call["kernel"] == "linear"
            assert call["c_phi"] == 0.75
            assert call["B"] == B_PREREG == 10_000
            assert call["depth"] == 5 and call["T_seconds"] == 900
            assert call["exploratory_reason"] is None
        seeds = [call["seed"] for call in fake.calls]
        assert len(set(seeds)) == n, "every replicate draws its own permutations"
        assert result.epochs[0].p_values == (0.5,) * n

    def test_a_non_default_configuration_reaches_test_a(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The defaults above equal the registered values, so a mutant that ignores them passes."""
        fake = _FakeTestA([0.5] * 3)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check(
            {"a": _tiny_replicates(3)},
            c_phi=2.0,
            depth=4,
            T_seconds=30,
            B=99,
            exploratory_reason="why",
        )
        for call in fake.calls:
            assert (call["depth"], call["T_seconds"], call["B"]) == (4, 30, 99)
            assert call["exploratory_reason"] == "why"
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
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        reps = {"a": _tiny_replicates(200), "b": _tiny_replicates(199)}
        with pytest.raises(ProtocolViolationError):
            run_era_check(reps, c_phi=0.5)
        assert fake.calls == [], "refused before epoch 'a' was scored"

    def test_exactly_the_floor_is_accepted(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 200)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check({"a": _tiny_replicates(200)}, c_phi=0.5)
        assert result.config_echo["n_replicates_by_epoch"] == {"a": 200}

    def test_a_reason_admits_a_short_epoch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = _FakeTestA([0.5] * 3)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        result = run_era_check({"a": _tiny_replicates(3)}, c_phi=0.5, exploratory_reason="why")
        assert result.config_echo["exploratory_reason"] == "why"
        assert fake.calls[0]["exploratory_reason"] == "why"

    def test_b_below_the_floor_is_refused_before_scoring(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = _FakeTestA([0.5] * 200)
        monkeypatch.setattr(era_mod, "run_test_a_on_features", fake)
        with pytest.raises(ProtocolViolationError):
            run_era_check({"a": _tiny_replicates(200)}, c_phi=0.5, B=B_PREREG - 1)
        assert fake.calls == []

    def test_a_flag_is_not_a_reason(self) -> None:
        with pytest.raises(TypeError):
            run_era_check({"a": _tiny_replicates(1)}, c_phi=0.5, exploratory_reason=True)  # type: ignore[arg-type]

    def test_no_epoch_and_an_empty_epoch_are_refused(self) -> None:
        with pytest.raises(ValueError):
            run_era_check({}, c_phi=0.5, exploratory_reason="t")
        with pytest.raises(ValueError):
            run_era_check({"a": _tiny_replicates(2), "b": []}, c_phi=0.5, exploratory_reason="t")


class TestEraCheckDeterminism:
    def test_the_mapping_order_does_not_matter(self) -> None:
        reps = _epoch_reps((1.6, 1.0), n_replicates=6, seed=5)
        forward = _check(reps, seed=7)
        backward = _check(dict(reversed(list(reps.items()))), seed=7)
        assert list(reps) != list(dict(reversed(list(reps.items())))), "the orders must differ"
        assert forward == backward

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
