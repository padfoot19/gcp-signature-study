"""Tests for ``gcpsig.supervised.test_b`` (Test B).

Cover:

- API: dataclass shape; locked-depth and locked-window-size
  validation; minimum-sample-size validation.
- Reproducibility.
- **Algebraic identity** (load-bearing): the sum of per-level
  unbiased linear MMD² equals the full-feature linear MMD²
  computed by Test A on the same data.
- Per-level null uniformity.
- Max-statistic FWER calibration: under the null, the
  family-wise error rate at α = 0.05 is ≤ 0.05.
- XOR-ablation (Phase 6 §6.8.4 in synthetic form): pure
  marginal bias → level-1 rejects; pure AR(1) → some level ≥ 2
  rejects. The literal pre-reg also asks for "level-1 null on
  (ii)", but the AR(1) cumsum has inflated variance which
  level-1 picks up; this divergence from the idealised XOR is
  documented in ``docs/phase3_diagnostics.md`` and the test
  asserts only the literal "detects" claims.
- Test A / Test B agreement: same data → same total.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
import pytest
from scipy import stats

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    MeanShiftGenerator,
    TemporalCorrelationGenerator,
)
from gcpsig.mmd import permutation as mmd_permutation
from gcpsig.paths.features import sign_flip_odd_mask, subpath_expected_signature
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.transforms import lift_to_path
from gcpsig.supervised import TestBResult, run_test_a, run_test_b, run_test_b_on_features
from gcpsig.supervised import test_b as test_b_module

from .conftest import SUB_FLOOR_TEST, make_paths_from_generator


def _raw_features(paths: list[npt.NDArray[np.float64]], *, depth: int) -> npt.NDArray[np.float64]:
    """Stack raw (c = 1) whole-window signatures — the features entry's input."""
    return np.vstack([truncated_signature(p, depth)[None, :] for p in paths])


def _null_pair(
    *,
    n_event: int,
    n_baseline: int,
    n_seconds: int,
    n_eggs: int,
    seed_offset: int,
) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
    null = BinomialNullGenerator()
    ev = make_paths_from_generator(
        null,
        n_paths=n_event,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=10_000 + seed_offset,
    )
    ba = make_paths_from_generator(
        null,
        n_paths=n_baseline,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=20_000 + seed_offset,
    )
    return ev, ba


class TestNonFiniteStatisticIsRefused:
    """A non-finite level statistic is refused, not reported as the smallest p (review, chunk 3, I1).

    Oracle: `nan >= nan` is False for every permutation, so a NaN level MMD² returns
    p = 1/(B + 1) at that level, the floor. A non-finite c_phi produced one at every level, and
    §6.8.4 passed on substrates carrying nothing. `mmd.permutation.permutation_test` has refused
    this since 2026-08-27; Test B had no guard.
    """

    @staticmethod
    def _count_level_builds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
        import gcpsig.supervised.test_b as tb
        from gcpsig.paths.features import phi_weight_levels

        calls: list[str] = []
        real_phi, real_stack = phi_weight_levels, tb._stack_level_features

        def phi(*args: Any, **kwargs: Any) -> Any:
            calls.append("phi_weight_levels")
            return real_phi(*args, **kwargs)

        def stack(*args: Any, **kwargs: Any) -> Any:
            calls.append("_stack_level_features")
            return real_stack(*args, **kwargs)

        monkeypatch.setattr(tb, "phi_weight_levels", phi)
        monkeypatch.setattr(tb, "_stack_level_features", stack)
        return calls

    @pytest.mark.parametrize("entry", ["features", "paths"])
    @pytest.mark.parametrize("c_phi", [float("nan"), float("inf"), float("-inf"), 0.0, -0.5])
    def test_a_c_not_positive_and_finite_is_refused_before_any_level_is_built(
        self, monkeypatch: pytest.MonkeyPatch, entry: str, c_phi: float
    ) -> None:
        """At both entries, and before the levels are built — ordering, not wording (§2.6).

        Asserting only ``ValueError`` could not tell the entry guard from the statistic guard
        downstream, which raises the same class: deleting ``_require_valid_c`` (``_require_finite_c`` until chunk 1, I4) at either entry
        left NaN green, and ±inf failed only on a NumPy warning escalated by
        ``filterwarnings = error`` (vacuity lens V2, mutants P1, P2).
        """
        calls = self._count_level_builds(monkeypatch)
        ev, ba = _null_pair(n_event=4, n_baseline=4, n_seconds=60, n_eggs=3, seed_offset=7)
        kwargs: dict[str, Any] = {
            "depth": 4, "T_seconds": 60, "c_phi": c_phi, "B": 20,
            "exploratory_reason": SUB_FLOOR_TEST, "seed": 0,
        }  # fmt: skip
        features = (_raw_features(ev, depth=4), _raw_features(ba, depth=4))
        assert calls == []  # _raw_features builds no Test-B level
        with pytest.raises(ValueError):
            if entry == "features":
                run_test_b_on_features(*features, **kwargs)
            else:
                run_test_b(ev, ba, **kwargs)
        assert calls == []

    def test_a_nan_feature_raises_and_a_finite_one_does_not(self) -> None:
        ev, ba = _null_pair(n_event=4, n_baseline=4, n_seconds=60, n_eggs=3, seed_offset=8)
        event = _raw_features(ev, depth=4)
        kwargs: dict[str, Any] = {
            "depth": 4,
            "T_seconds": 60,
            "c_phi": 1.0,
            "B": 20,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 0,
        }
        run_test_b_on_features(event, _raw_features(ba, depth=4), **kwargs)
        event[0, 0] = np.nan
        with pytest.raises(ValueError):
            run_test_b_on_features(event, _raw_features(ba, depth=4), **kwargs)


class TestApi:
    def test_result_dataclass_shape(self) -> None:
        ev, ba = _null_pair(n_event=15, n_baseline=15, n_seconds=60, n_eggs=4, seed_offset=0)
        res = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=1,
        )
        assert isinstance(res, TestBResult)
        assert res.B == 200
        assert res.depth == 4
        assert set(res.level_mmd_squared.keys()) == {1, 2, 3, 4}
        assert set(res.level_p_values.keys()) == {1, 2, 3, 4}
        assert set(res.level_p_values_unadjusted.keys()) == {1, 2, 3, 4}
        assert set(res.level_share.keys()) == {1, 2, 3, 4}
        assert res.permutation_distribution_max.shape == (200,)
        assert res.n_event_paths == 15
        assert res.n_baseline_paths == 15

    def test_locked_depth_rejected(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=1)
        with pytest.raises(ValueError, match="depth must be one of"):
            run_test_b(
                ev,
                ba,
                depth=3,
                T_seconds=60,
                c_phi=0.05,
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_locked_window_size_rejected(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=2)
        with pytest.raises(ValueError, match="T_seconds must be one of"):
            run_test_b(
                ev,
                ba,
                depth=4,
                T_seconds=120,
                c_phi=0.05,
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_minimum_sample_size(self) -> None:
        ev, ba = _null_pair(n_event=1, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=3)
        with pytest.raises(ValueError, match="at least 2 paths"):
            run_test_b(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )


class TestPermutationCountFloor:
    """``B >= 1`` located from both sides, on both entry points.

    ``require_prereg_permutations`` runs first and enforces the pre-registered
    ``B >= 10,000`` — so the ``B < 1`` guard behind it is reachable only on a
    declared sub-floor run, and it is the *only* thing standing between an
    exploratory call and ``B = 0``, whose p-value is ``(1 + 0) / (0 + 1) = 1``
    for every level: a permutation test with no permutations, reported as if it
    had run. No test passed ``B = 0`` or ``B = 1``, so the guard could have moved
    to ``B < 0`` (accepting zero) or ``B < 2`` (rejecting the smallest legal
    value) unnoticed. CLAUDE.md's do-not list names B specifically.
    """

    @pytest.mark.parametrize("entry", ["paths", "features"])
    def test_zero_permutations_rejected(self, entry: str) -> None:
        ev, ba = _null_pair(n_event=4, n_baseline=4, n_seconds=30, n_eggs=3, seed_offset=41)
        with pytest.raises(ValueError, match="B must be ≥ 1"):
            if entry == "paths":
                run_test_b(
                    ev,
                    ba,
                    depth=4,
                    T_seconds=60,
                    c_phi=1.0,
                    B=0,
                    exploratory_reason=SUB_FLOOR_TEST,
                    seed=0,
                )
            else:
                run_test_b_on_features(
                    _raw_features(ev, depth=4),
                    _raw_features(ba, depth=4),
                    depth=4,
                    T_seconds=60,
                    c_phi=1.0,
                    B=0,
                    exploratory_reason=SUB_FLOOR_TEST,
                    seed=0,
                )

    @pytest.mark.parametrize("entry", ["paths", "features"])
    def test_one_permutation_accepted(self, entry: str) -> None:
        ev, ba = _null_pair(n_event=4, n_baseline=4, n_seconds=30, n_eggs=3, seed_offset=42)
        if entry == "paths":
            res = run_test_b(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=1.0,
                B=1,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )
        else:
            res = run_test_b_on_features(
                _raw_features(ev, depth=4),
                _raw_features(ba, depth=4),
                depth=4,
                T_seconds=60,
                c_phi=1.0,
                B=1,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )
        assert res.B == 1
        assert res.permutation_distribution_max.shape == (1,)
        # The p-value lattice at B = 1 has exactly two points, 1/2 and 2/2.
        assert set(res.level_p_values.values()) <= {0.5, 1.0}


class TestTestBDrawsFromTheSharedSeedRule:
    """Test B's permutation stream comes from ``mmd.permutation``'s seed rule, not a copy.

    Test B kept a byte-identical copy of the rule until 2026-11-12. A change to the shared
    rule then moved Test A and the §9 fast path and left Test B behind, with every test green
    (review, ``supervised/`` chunk 1, R2). The rule's own policy is pinned where it lives,
    ``tests/mmd/test_permutation.py::TestResolveRngPolicy``; that Test B and the fast path draw
    the same stream at ``seed=None`` is pinned behaviourally in
    ``tests/controls/runners/test_event_set_calibration.py::TestTheFastPathIsProductionTestB``.
    """

    def test_test_b_has_no_seed_rule_of_its_own(self) -> None:
        # Read through the module's namespace: the name is an import there, not an export.
        assert vars(test_b_module)["_resolve_rng"] is mmd_permutation._resolve_rng


class TestReproducibility:
    def test_same_seed_byte_identical(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=10)
        r1 = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        r2 = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        np.testing.assert_array_equal(
            r1.permutation_distribution_max, r2.permutation_distribution_max
        )
        assert r1.total_mmd_squared == r2.total_mmd_squared
        assert r1.level_p_values == r2.level_p_values


class TestAlgebraicIdentity:
    """Load-bearing: ``Σ_n MMD²_(n) == MMD²_total`` on the same data.

    With the linear kernel, the truncated-signature MMD² decomposes
    additively across levels:

        MMD²_{≤L}(P, Q) = Σ_n MMD²_(n)(P, Q).

    This is the algebraic property the pre-registration §6.2
    explicitly relies on. A failure here would invalidate Test B's
    interpretation entirely, so the test is run multiple times.

    The right-hand side is Test A's statistic, computed on the stacked features. Test B's own
    ``total_mmd_squared`` is the sum of its levels by definition, so comparing the levels with it
    compared a sum with itself: a level weighted 1.1× too heavily passed all nine cases (review,
    ``supervised/`` chunk 1, C4).
    """

    @pytest.mark.parametrize("c_phi", [1.0, 0.5, 0.05])
    @pytest.mark.parametrize("seed_offset", [0, 1, 2])
    def test_levels_sum_to_test_a_s_statistic(self, c_phi: float, seed_offset: int) -> None:
        ev, ba = _null_pair(
            n_event=15,
            n_baseline=15,
            n_seconds=60,
            n_eggs=4,
            seed_offset=seed_offset,
        )
        kw: dict[str, Any] = {
            "depth": 4,
            "T_seconds": 60,
            "c_phi": c_phi,
            "B": 10,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 0,
        }
        res = run_test_b(ev, ba, **kw)
        whole = run_test_a(ev, ba, kernel="linear", **kw).mmd_squared
        per_level_sum = sum(res.level_mmd_squared.values())
        # Float64 precision; relative tolerance is more meaningful
        # than absolute since MMD² magnitudes vary by orders of
        # magnitude across c_phi.
        scale = max(abs(per_level_sum), abs(whole), 1e-12)
        assert abs(per_level_sum - whole) / scale < 1e-10

    @pytest.mark.parametrize("c_phi", [1.0, 0.5, 0.05])
    def test_total_matches_test_a(self, c_phi: float) -> None:
        ev, ba = _null_pair(n_event=15, n_baseline=15, n_seconds=60, n_eggs=4, seed_offset=99)
        ra = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            kernel="linear",
            B=10,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=0,
        )
        rb = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            B=10,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=0,
        )
        scale = max(abs(ra.mmd_squared), abs(rb.total_mmd_squared), 1e-12)
        assert abs(ra.mmd_squared - rb.total_mmd_squared) / scale < 1e-10, (
            f"Test A linear MMD² ({ra.mmd_squared}) != Test B total "
            f"({rb.total_mmd_squared}) at c_phi={c_phi}"
        )


class TestNullUniformity:
    def test_per_level_p_values_under_null(self) -> None:
        # 50 null pairs; verify each level's unadjusted p is roughly
        # uniform. We use a permissive K-S threshold (α = 0.005 across
        # 4 levels with 50 samples) since the per-level p has only
        # B + 1 = 201 distinct values; the broader load-bearing
        # K-S calibration is in tests/mmd/test_calibration.py.
        n_pairs = 50
        per_level_pvals: dict[int, list[float]] = {1: [], 2: [], 3: [], 4: []}
        for k in range(n_pairs):
            ev, ba = _null_pair(
                n_event=12,
                n_baseline=12,
                n_seconds=60,
                n_eggs=4,
                seed_offset=200 + k,
            )
            res = run_test_b(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=200,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=300 + k,
            )
            for n in (1, 2, 3, 4):
                per_level_pvals[n].append(res.level_p_values_unadjusted[n])
        for n in (1, 2, 3, 4):
            arr = np.asarray(per_level_pvals[n])
            ks_stat, ks_p = stats.kstest(arr, "uniform")
            assert ks_p > 0.005, (
                f"Level-{n} unadjusted p-values reject uniformity: "
                f"K-S stat={ks_stat:.4f}, K-S p={ks_p:.4f}"
            )


class TestFwerCalibration:
    """Under the null, the family-wise error rate must be ≤ α."""

    def test_max_statistic_fwer_at_or_below_alpha(self) -> None:
        n_pairs = 60
        alpha = 0.05
        n_family_reject = 0
        for k in range(n_pairs):
            ev, ba = _null_pair(
                n_event=12,
                n_baseline=12,
                n_seconds=60,
                n_eggs=4,
                seed_offset=400 + k,
            )
            res = run_test_b(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                B=200,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=500 + k,
            )
            # Family rejection: any level's FWER-adjusted p ≤ α.
            if any(p <= alpha for p in res.level_p_values.values()):
                n_family_reject += 1
        family_rate = n_family_reject / n_pairs
        # Allow some slack for the Monte-Carlo finite-sample SE
        # (sqrt(α(1-α)/N) ≈ 0.028 at α = 0.05, N = 60 → upper 95%
        # band ≈ 0.10). A genuinely calibrated FWER would centre on
        # α = 0.05; we reject only if the empirical rate exceeds 2σ
        # above α.
        assert family_rate <= 0.12, (
            f"FWER rate {family_rate:.3f} exceeds 2-sigma band above alpha=0.05"
        )


class TestTheZonePIsTheStandardisedMaxStatisticP:
    """§7.2 zones Test B on one p: the single-step max-statistic p across levels, on standardised
    level statistics (chunk 1, K1; amendment 2026-11-13).

    Oracle: the amendment's definition written out here, on the per-level statistics of the §9
    fast path at the same seed, which ``TestTheFastPathIsProductionTestB`` pins to Test B level by
    level. Each level is centred and scaled by its B permuted values' mean and SD (ddof = 1); the
    zone p is ``(1 + #{max_k Z_perm[b, k] >= max_n Z_obs[n]}) / (B + 1)`` and level n's adjusted p
    counts the same maxima against ``Z_obs[n]``.
    """

    _B = 300

    @staticmethod
    def _features(scale: float) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        rng = np.random.default_rng(20_261_113)
        x = np.vstack(
            [
                subpath_expected_signature(scale * rng.standard_normal(60), tau=3, depth=5)
                for _ in range(12)
            ]
        )
        y = np.vstack(
            [subpath_expected_signature(rng.standard_normal(60), tau=3, depth=5) for _ in range(36)]
        )
        return x, y

    def _run(self, x: npt.NDArray[np.float64], y: npt.NDArray[np.float64], c: float) -> TestBResult:
        return run_test_b_on_features(
            x,
            y,
            depth=5,
            T_seconds=60,
            c_phi=c,
            B=self._B,
            seed=7,
            tau=3,
            exploratory_reason=SUB_FLOOR_TEST,
        )

    @pytest.mark.parametrize("c", [0.5, 1.0])
    def test_it_is_the_standardised_max_statistic_p(self, c: float) -> None:
        from gcpsig.controls.runners.event_set_calibration import (
            fast_linear_level_permutation_test,
        )
        from gcpsig.paths.signature import _level_offsets

        x, y = self._features(1.15)
        res = self._run(x, y, c)
        level = fast_linear_level_permutation_test(
            x, y, offsets=_level_offsets(4, 5), B=self._B, seed=7
        )
        w = np.array([c ** (2 * n) for n in range(1, 6)])
        obs, perm = level.level_observed * w, level.level_permuted * w
        mu, sd = perm.mean(axis=0), perm.std(axis=0, ddof=1)
        z_obs, z_perm = (obs - mu) / sd, (perm - mu) / sd
        maxima = z_perm.max(axis=1)
        # Exact comparison needs no near-tie between a maximum and an observed value; checked.
        assert np.min(np.abs(maxima[:, None] - z_obs)) > 1e-6
        adjusted = (1 + (maxima[:, None] >= z_obs).sum(axis=0)) / (self._B + 1)
        assert [res.level_p_values[n] for n in range(1, 6)] == adjusted.tolist()
        assert res.max_statistic_p_value == adjusted.min()
        # The fixture separates the reading this replaced: the raw c-weighted maximum's adjusted
        # p's differ at some level.
        raw = (1 + (perm.max(axis=1)[:, None] >= obs).sum(axis=0)) / (self._B + 1)
        assert raw.tolist() != adjusted.tolist()

    def test_the_zone_p_does_not_move_with_c(self) -> None:
        """The property that decided it: on the raw statistics this sample's zone p moved with c
        alone (lens 6, F1). Standardised, it agrees across §9.1's grid to within one count, the
        most a rescaled near-tie can move in floating point."""
        x, y = self._features(1.15)
        zone = [self._run(x, y, c).max_statistic_p_value for c in (0.25, 0.5, 1.0, 2.0, 3.0)]
        assert max(zone) - min(zone) <= 1 / (self._B + 1) + 1e-12


class TestAPermutationTyingTheObservedCountsAgainstIt:
    """Phipson and Smyth (2010): the observed statistic is one of the permutation outcomes.

    Test B runs its own loop, so the engine's tie-rule pin (``test_provenance_audit.md`` §12.2)
    does not reach it. Counting ties strictly (``>``) passed every file that reads Test B
    (review, ``supervised/`` chunk 1, lens 6, F2).

    Oracle: §6.1 step 5, ``(1 + #{MMD²_perm ≥ MMD²_obs}) / (B + 1)``. Every window carries the
    same feature vector, so every permutation's statistic equals the observed one exactly at every
    level, and every p is ``(1 + B) / (B + 1) = 1``. The strict count gives ``1 / (B + 1)``.
    """

    def test_every_p_is_one_when_every_permutation_ties(self) -> None:
        dim = sum(4**n for n in range(1, 5))
        same = np.ones((6, dim))
        res = run_test_b_on_features(
            same,
            same.copy(),
            depth=4,
            T_seconds=60,
            c_phi=1.0,
            B=99,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert set(res.level_mmd_squared.values()) == {0.0}, "the fixture must tie exactly"
        assert set(res.level_p_values_unadjusted.values()) == {1.0}
        assert set(res.level_p_values.values()) == {1.0}
        assert res.max_statistic_p_value == 1.0


class TestXorAblation:
    """Phase 6 §6.8.4 in synthetic form — directional claims only.

    The pre-registration's literal claim is "level-1 MMD detects (i)
    but is null on (ii); level-2+ MMD detects (ii)". The unit tests
    in this class assert **only the directional "detects" half** of
    each claim:

    - ``test_marginal_bias_detected_at_level_one`` asserts
      ``level-1 unadj p < 0.05`` and makes **no claim** about
      whether levels 2+ also reject under marginal bias.
    - ``test_temporal_correlation_detected_at_higher_levels``
      asserts ``min over levels 2–4 of unadj p < 0.05`` and makes
      **no claim** about whether level 1 also rejects under AR(1).

    The strict "null on the other levels" half of each claim is
    **not tested here**. It does not robustly hold under our
    path-construction pipeline for two reasons documented in
    ``docs/phase3_diagnostics.md``: marginal-bias contamination of
    higher signature levels via the cumsum drift, and AR(1)
    cumsum-variance inflation at level 1. Both are faithful
    behaviours of the truncated-signature representation — they
    are not bugs. The Phase 6 production §6.8.4 control thresholds
    need empirical recalibration during §9.2 tuning-set
    calibration; that re-evaluation is tracked in
    ``docs/phase6_diagnostics.md``.
    """

    def test_marginal_bias_detected_at_level_one(self) -> None:
        ev = make_paths_from_generator(
            MarginalBiasGenerator(p_offset=0.05),
            n_paths=25,
            n_seconds=60,
            n_eggs=5,
            seed=600,
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=25,
            n_seconds=60,
            n_eggs=5,
            seed=601,
        )
        res = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=500,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=602,
        )
        assert res.level_p_values_unadjusted[1] < 0.05, (
            f"Marginal bias not detected at level 1: "
            f"p={res.level_p_values_unadjusted[1]:.4f}; "
            f"per-level p={res.level_p_values_unadjusted}"
        )

    def test_temporal_correlation_detected_at_higher_levels(self) -> None:
        ev = make_paths_from_generator(
            TemporalCorrelationGenerator(rho=0.5),
            n_paths=25,
            n_seconds=60,
            n_eggs=5,
            seed=700,
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(),
            n_paths=25,
            n_seconds=60,
            n_eggs=5,
            seed=701,
        )
        res = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=500,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=702,
        )
        higher_level_p = min(res.level_p_values_unadjusted[n] for n in (2, 3, 4))
        assert higher_level_p < 0.05, (
            f"AR(1) temporal correlation not detected at any level ≥ 2: "
            f"per-level p={res.level_p_values_unadjusted}"
        )


class TestDualCLevelShares:
    """§7.6: "Every Test B output reports the shares ... at both the locked c and c = 1".

    That sentence has been in the present indicative since 2026-07-07 and was false of this
    object until 2026-09-01: `TestBResult` carried one `level_share` and one `c_phi`. The
    amendment that created the obligation named the target explicitly — "wiring the
    unscaled-share column into the Test B result object is a §9-time reporting task" — and
    §9 ran on 2026-08-24. Found by the commitments lens.

    Why it matters for the decision and not just the paperwork: §7.6 records that at c = 1
    the correlational cell's level-5 share reaches 0.6146, *above* the directional cut. The
    c = 1 column is the disclosure that stops a c-artifact reading as a mechanism.
    """

    def test_at_c_equals_one_the_two_columns_agree(self) -> None:
        """The identity that anchors the reconstruction: at c = 1 there is nothing to undo."""
        rng = np.random.default_rng(11)
        sizes = [4, 16, 64, 256, 1024]
        X = np.hstack([rng.normal(size=(20, n)) for n in sizes])
        Y = np.hstack([rng.normal(size=(20, n)) for n in sizes])
        Y[:, :4] += 0.5
        r = run_test_b_on_features(
            X,
            Y,
            depth=5,
            T_seconds=900,
            c_phi=1.0,
            B=200,
            seed=3,
            exploratory_reason="unit test — dual-c share identity",
        )
        for n in range(1, 6):
            assert r.level_share_unscaled[n] == pytest.approx(r.level_share[n], abs=1e-12)

    def test_at_the_locked_c_the_columns_differ_and_match_a_direct_run(self) -> None:
        """The unscaled column must equal a real c = 1 run, not merely differ from c = 0.5.

        This is the assertion with content: reconstructing by dividing out c^{2n} is only
        valid because MMD²_n(c) = c^{2n}·MMD²_n(1) exactly for the linear kernel. The check
        is against an independently computed c = 1 run on the same features, so a wrong
        exponent cannot pass.
        """
        rng = np.random.default_rng(12)
        sizes = [4, 16, 64, 256, 1024]
        X = np.hstack([rng.normal(size=(24, n)) for n in sizes])
        Y = np.hstack([rng.normal(size=(24, n)) for n in sizes])
        Y[:, :4] += 0.6
        common = {
            "depth": 5,
            "T_seconds": 900,
            "B": 200,
            "seed": 5,
            "exploratory_reason": "unit test — dual-c share reconstruction",
        }
        scaled = run_test_b_on_features(X, Y, c_phi=0.5, **common)  # type: ignore[arg-type]
        direct = run_test_b_on_features(X, Y, c_phi=1.0, **common)  # type: ignore[arg-type]
        for n in range(1, 6):
            assert scaled.level_share_unscaled[n] == pytest.approx(
                direct.level_share[n], rel=1e-9
            ), (
                f"level {n}: reconstruction {scaled.level_share_unscaled[n]} vs direct {direct.level_share[n]}"
            )
        assert scaled.level_share != scaled.level_share_unscaled, (
            "at c = 0.5 the two columns must differ, or the fixture proves nothing"
        )


class TestLevelShareIsComputed:
    """Exercise the live share branch — §2.1's single largest coverage cause.

    The audit traced 52 surviving mutants to one fixture: the only test asserting on
    ``level_share`` used data whose ``total_mmd_squared`` was negative, which takes the
    ``else`` at `test_b.py:387` and sets every share to 0.0. The real computation at
    `:381` had never run, so its division could invert, its level index could shift, and
    the guard above it could point the wrong way, all invisibly.

    A negative finite-sample total is the *normal* outcome under H₀ — the unbiased MMD²
    estimator is signed — so reaching the live branch needs a planted effect, not a
    different seed.
    """

    @staticmethod
    def _shifted_pair() -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
        ev = make_paths_from_generator(
            MeanShiftGenerator(delta_sigma=1.5), n_paths=12, n_seconds=60, n_eggs=4, seed=31_000
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(), n_paths=12, n_seconds=60, n_eggs=4, seed=32_000
        )
        return ev, ba

    def test_shares_are_the_per_level_fractions_of_a_positive_total(self) -> None:
        ev, ba = self._shifted_pair()
        res = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=5,
        )
        total = res.total_mmd_squared
        assert total > 0.0, "fixture must reach the live branch, not the H0 else"
        # Keys are 1-based levels; each share is that level's fraction of the total.
        for level in (1, 2, 3, 4):
            assert res.level_share[level] == pytest.approx(
                res.level_mmd_squared[level] / total, rel=1e-12
            )
        assert sum(res.level_share.values()) == pytest.approx(1.0, rel=1e-12)
        assert res.level_share[1] != pytest.approx(res.level_share[4]), (
            "a degenerate fixture with equal shares could not see an index shift"
        )


def _published_unbiased_linear_mmd2(
    x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]
) -> float:
    """Gretton et al. (2012), Lemma 6, for the linear kernel — written out, not imported."""
    m, n = x.shape[0], y.shape[0]
    kxx, kyy, kxy = x @ x.T, y @ y.T, x @ y.T
    return float(
        (kxx.sum() - np.trace(kxx)) / (m * (m - 1))
        + (kyy.sum() - np.trace(kyy)) / (n * (n - 1))
        - 2.0 * kxy.mean()
    )


class TestTheResultRecordsItsSubPathScale:
    """K5 (``controls/runners/`` chunk 5; amendment 2026-10-01, second entry).

    §7.6 reads only the headline τ_s = 3, and the features do not carry their own τ_s, so the
    result records the τ_s the caller names. Oracle: the argument itself, and ``None`` where none
    was named or the whole-window path ran; the decomposition is unchanged by naming it.
    """

    def test_the_named_scale_is_recorded_and_changes_nothing_else(self) -> None:
        rng = np.random.default_rng(31)
        X, Y = _subpath_rows(rng, 8, shift=0.05), _subpath_rows(rng, 8)
        common: dict[str, Any] = {
            "depth": 5, "T_seconds": 900, "c_phi": 0.5, "B": 50, "seed": 2,
            "exploratory_reason": "unit test — the recorded sub-path scale",
        }  # fmt: skip
        named = run_test_b_on_features(X, Y, tau=3, **common)
        unnamed = run_test_b_on_features(X, Y, **common)
        assert (named.sub_window_tau, unnamed.sub_window_tau) == (3, None)
        assert named.level_share == unnamed.level_share
        assert (named.odd_share, named.persistence_share) == (
            unnamed.odd_share,
            unnamed.persistence_share,
        )

    def test_the_whole_window_path_records_none(self) -> None:
        paths = make_paths_from_generator(
            BinomialNullGenerator(), n_paths=4, n_seconds=40, n_eggs=3, seed=1
        )
        res = run_test_b(
            paths[:2], paths[2:], depth=4, T_seconds=900, c_phi=1.0, B=20, seed=1,
            exploratory_reason="unit test — the whole-window path",
        )  # fmt: skip
        assert res.sub_window_tau is None


def _subpath_rows(
    rng: np.random.Generator, n: int, *, scale: float = 1.0, shift: float = 0.0
) -> npt.NDArray[np.float64]:
    """§5.1 sub-path features of ``n`` synthetic 300-s network z-series, N(shift, scale²)."""
    return np.vstack(
        [
            subpath_expected_signature(scale * rng.standard_normal(300) + shift, tau=3, depth=5)
            for _ in range(n)
        ]
    )


class TestSignFlipSplit:
    """The odd/even split of Test B's observed statistic that §7.6's directional region reads.

    Oracles: (1) the published unbiased estimator (Gretton Lemma 6) recomputed independently on
    each column set; (2) the linear kernel's additivity over a partition of coordinates; (3) the
    sign-flip identity of :func:`gcpsig.paths.features.sign_flip_odd_mask`, whose consequence is
    that a direction-free effect has *expected* odd MMD² exactly zero and a consistent shift puts
    nearly all of it there. (3) is probabilistic; the fixtures below are fixed-seed, and their
    margins were measured across five seeds before the thresholds were written: coherence gave
    ``|odd_share| ≤ 0.021``, a 0.1-per-second shift gave ``odd_share ≥ 0.990``.
    """

    def test_each_part_is_the_published_estimator_on_its_own_columns(self) -> None:
        rng = np.random.default_rng(20260917)
        ev, ba = _subpath_rows(rng, 30, shift=0.05, scale=1.1), _subpath_rows(rng, 30)
        c = 0.5
        res = run_test_b_on_features(
            ev, ba, depth=5, T_seconds=300, c_phi=c, B=1, seed=0, exploratory_reason=SUB_FLOOR_TEST
        )
        mask = sign_flip_odd_mask(depth=5)
        start = 0
        for level in range(1, 6):
            end = start + 4**level
            odd = mask[start:end]
            xe, xb = ev[:, start:end] * c**level, ba[:, start:end] * c**level
            odd_part = _published_unbiased_linear_mmd2(xe[:, odd], xb[:, odd])
            even_part = _published_unbiased_linear_mmd2(xe[:, ~odd], xb[:, ~odd])
            assert res.level_mmd_squared_odd[level] == pytest.approx(odd_part, rel=1e-9, abs=1e-15)
            assert odd_part + even_part == pytest.approx(
                res.level_mmd_squared[level], rel=1e-9, abs=1e-15
            )
            # Not saturated: the parts differ at every level, so a swapped or shifted mask moves
            # the first assertion. (Level 1's even part is structurally zero — its even words
            # are the two time channels, identical in every window.)
            assert odd_part != pytest.approx(even_part, rel=1e-3, abs=1e-12)
            start = end
        assert res.odd_share == pytest.approx(
            sum(res.level_mmd_squared_odd.values()) / res.total_mmd_squared, rel=1e-12
        )

    def test_a_direction_free_effect_puts_almost_nothing_on_the_sign_flipping_part(self) -> None:
        rng = np.random.default_rng(0)
        ba = _subpath_rows(rng, 40)
        ev = _subpath_rows(rng, 40, scale=np.sqrt(1.5))
        res = run_test_b_on_features(
            ev,
            ba,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert res.total_mmd_squared > 0.0
        assert abs(res.odd_share) < 0.1
        assert abs(res.odd_share_unscaled) < 0.1

    def test_a_consistent_shift_puts_almost_everything_on_it(self) -> None:
        rng = np.random.default_rng(0)
        ba = _subpath_rows(rng, 40)
        _ = _subpath_rows(rng, 40, scale=np.sqrt(1.5))  # keep the draw order of the case above
        ev = _subpath_rows(rng, 40, shift=0.1)
        res = run_test_b_on_features(
            ev,
            ba,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert res.total_mmd_squared > 0.0
        assert res.odd_share > 0.9
        assert res.odd_share_unscaled > 0.9

    def test_the_unscaled_value_is_what_a_run_at_c_equal_one_reports(self) -> None:
        """Identity: for the linear kernel MMD²_(n)(c) = c^{2n}·MMD²_(n)(1), part by part."""
        rng = np.random.default_rng(11)
        ev, ba = _subpath_rows(rng, 25, shift=0.08), _subpath_rows(rng, 25, scale=1.2)
        kwargs = {"depth": 5, "T_seconds": 300, "B": 1, "seed": 0}
        scaled = run_test_b_on_features(
            ev, ba, c_phi=0.5, exploratory_reason=SUB_FLOOR_TEST, **kwargs
        )
        unscaled = run_test_b_on_features(
            ev, ba, c_phi=1.0, exploratory_reason=SUB_FLOOR_TEST, **kwargs
        )
        assert scaled.odd_share != pytest.approx(unscaled.odd_share, rel=1e-3), (
            "fixture must separate c"
        )
        assert scaled.odd_share_unscaled == pytest.approx(unscaled.odd_share, rel=1e-9)

    def test_zero_when_the_observed_total_is_not_positive(self) -> None:
        """Identical samples: the unbiased total is ≤ 0 by Cauchy–Schwarz, as for ``level_share``."""
        rows = _subpath_rows(np.random.default_rng(3), 12)
        res = run_test_b_on_features(
            rows,
            rows,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert res.total_mmd_squared <= 0.0
        assert res.odd_share == 0.0
        assert res.odd_share_unscaled == 0.0
        assert all(np.isfinite(v) for v in res.level_mmd_squared_odd.values())

    def test_the_path_entry_splits_the_section_5_1_lift_too(self) -> None:
        """The whole-window path entry routes the same split, checked against Lemma 6 directly.

        No claim about the *size* of the share here: on whole-window paths at an even depth a
        large shift's top level is dominated by its even words (the displacement to the fourth
        power), so the share is small — §7.6 reads the L = 5 sub-path decomposition, where the
        top level's leading term is odd.
        """
        ev = make_paths_from_generator(
            MeanShiftGenerator(delta_sigma=1.0), n_paths=12, n_seconds=60, n_eggs=4, seed=41_000
        )
        ba = make_paths_from_generator(
            BinomialNullGenerator(), n_paths=12, n_seconds=60, n_eggs=4, seed=42_000
        )
        c = 0.5
        res = run_test_b(
            ev, ba, depth=4, T_seconds=60, c_phi=c, B=1, seed=0, exploratory_reason=SUB_FLOOR_TEST
        )
        fe, fb = _raw_features(ev, depth=4), _raw_features(ba, depth=4)
        mask = sign_flip_odd_mask(depth=4)
        start = 0
        for level in range(1, 5):
            end = start + 4**level
            odd = mask[start:end]
            expected = _published_unbiased_linear_mmd2(
                fe[:, start:end][:, odd] * c**level, fb[:, start:end][:, odd] * c**level
            )
            assert res.level_mmd_squared_odd[level] == pytest.approx(expected, rel=1e-9)
            start = end

    def test_nan_when_the_features_are_not_the_section_5_1_lift(self) -> None:
        rng = np.random.default_rng(5)
        two_channel = [rng.standard_normal((20, 2)).cumsum(axis=0) for _ in range(16)]
        res = run_test_b(
            two_channel[:8],
            two_channel[8:],
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert all(np.isnan(v) for v in res.level_mmd_squared_odd.values())
        assert np.isnan(res.odd_share) and np.isnan(res.odd_share_unscaled)
        feats = rng.standard_normal((16, 2 + 4 + 8 + 16))
        res_f = run_test_b_on_features(
            feats[:8],
            feats[8:],
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
            n_channels=2,
        )
        assert np.isnan(res_f.odd_share)


def _subpath_moments(z: npt.NDArray[np.float64], tau: int = 3) -> tuple[float, float]:
    """Mean over sub-paths of Σ x_i² and Σ_{i<j} x_i x_j — computed from the series itself."""
    m = z.shape[0] // tau
    steps = z[: m * tau].reshape(m, tau)
    squares = (steps**2).sum(axis=1)
    cross = (steps.sum(axis=1) ** 2 - squares) / 2.0
    return float(squares.mean()), float(cross.mean())


class TestPersistenceSplit:
    """The level-2 persistence split the proposed §7.6 correlation conjunct reads.

    Oracle for the first two tests: the moments themselves, computed from the raw z-series with
    no signature at all — the mean over sub-paths of the squared steps and of the cross-second
    products, differenced between the event and baseline sets. The lead-lag area identity and
    the shuffle identity make the signature coordinates equal to them exactly.

    The probabilistic cases below were measured on five seeds before the thresholds were
    written: a variance-only effect gave persistence share 0.012–0.089; a window-long ±0.4 shift
    gave 0.633–0.689; within-egg AR(1) is covered through the classifier.
    """

    def test_the_parts_are_the_moments_they_name(self) -> None:
        rng = np.random.default_rng(20260917)
        ev_series = [1.2 * rng.standard_normal(300) + (0.3 if i % 2 else -0.3) for i in range(24)]
        bl_series = [rng.standard_normal(300) for _ in range(24)]
        ev = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in ev_series])
        bl = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in bl_series])
        res = run_test_b_on_features(
            ev,
            bl,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        ev_m = np.array([_subpath_moments(z) for z in ev_series]).mean(axis=0)
        bl_m = np.array([_subpath_moments(z) for z in bl_series]).mean(axis=0)
        q, p = ev_m[0] - bl_m[0], 2.0 * (ev_m[1] - bl_m[1])
        # Not saturated: both parts are live, of different sizes, so a swap or a lost c² moves them.
        assert abs(p) > 0.1 and abs(q) > 0.1 and abs(abs(p) - abs(q)) > 0.1
        assert res.level2_contemporaneous_excess == pytest.approx(q, rel=1e-9)
        assert res.level2_persistent_excess == pytest.approx(p, rel=1e-9)
        assert res.persistence_share == pytest.approx(abs(p) / (abs(p) + abs(q)), rel=1e-9)

    def test_the_path_entry_splits_whole_window_paths_the_same_way(self) -> None:
        """A whole-window path is one sub-path of T steps; the identities hold at any length."""
        rng = np.random.default_rng(3)
        ev_series = [1.3 * rng.standard_normal(60) + 0.2 for _ in range(10)]
        bl_series = [rng.standard_normal(60) for _ in range(10)]
        res = run_test_b(
            [lift_to_path(z, T=60.0) for z in ev_series],
            [lift_to_path(z, T=60.0) for z in bl_series],
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        ev_m = np.array([_subpath_moments(z, tau=60) for z in ev_series]).mean(axis=0)
        bl_m = np.array([_subpath_moments(z, tau=60) for z in bl_series]).mean(axis=0)
        assert res.level2_contemporaneous_excess == pytest.approx(ev_m[0] - bl_m[0], rel=1e-9)
        assert res.level2_persistent_excess == pytest.approx(2.0 * (ev_m[1] - bl_m[1]), rel=1e-9)

    def test_a_variance_effect_is_fresh_and_a_window_long_shift_persists(self) -> None:
        rng = np.random.default_rng(0)
        base = _subpath_rows(rng, 40)
        variance = _subpath_rows(rng, 40, scale=np.sqrt(1.5))
        shifted = np.vstack(
            [
                subpath_expected_signature(
                    rng.standard_normal(300) + (0.4 if i < 20 else -0.4), tau=3, depth=5
                )
                for i in range(40)
            ]
        )
        fresh, persistent = (
            run_test_b_on_features(
                ev,
                base,
                depth=5,
                T_seconds=300,
                c_phi=0.5,
                B=1,
                seed=0,
                exploratory_reason=SUB_FLOOR_TEST,
            )
            for ev in (variance, shifted)
        )
        assert fresh.persistence_share < 0.2
        assert 0.55 < persistent.persistence_share < 0.8
        # Both carry the correlational level profile the 2026-08-24 rule reads.
        for res in (fresh, persistent):
            assert res.level_share[2] >= 0.25 and res.level_share[5] <= 0.15

    def test_nan_off_the_section_5_1_lift(self) -> None:
        rng = np.random.default_rng(5)
        feats = rng.standard_normal((16, 2 + 4 + 8 + 16))
        res = run_test_b_on_features(
            feats[:8],
            feats[8:],
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
            n_channels=2,
        )
        assert np.isnan(res.persistence_share)
        assert np.isnan(res.level2_persistent_excess) and np.isnan(
            res.level2_contemporaneous_excess
        )


def _lag_moments(z: npt.NDArray[np.float64], tau: int = 3) -> npt.NDArray[np.float64]:
    """Per-lag mean products over a window's sub-paths — computed from the series itself."""
    m = z.shape[0] // tau
    steps = z[: m * tau].reshape(m, tau)
    return np.array([np.mean(steps[:, : tau - k] * steps[:, k:]) for k in range(tau)])


class TestLagReadout:
    """The per-lag second-moment excesses §7.8-C2's lag reading consumes.

    Oracle: the per-lag moments computed from the raw z-series with no signature at all — the
    mean over sub-paths of ``x_i x_{i+k}`` — differenced between the event and baseline sets, and
    their per-window sample covariance. The readout inverts the quadratic signature coordinates
    exactly, so the two must agree to rounding. A second, independent oracle is the level-2
    persistence split, which reads two *other* coordinates through two identities of their own.
    """

    @staticmethod
    def _sets(
        rng: np.random.Generator,
    ) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
        # A mixed push on inflated variance, plus within-window AR structure on a third of the
        # windows, so all three lags carry distinct, live excesses.
        ev: list[npt.NDArray[np.float64]] = []
        for i in range(30):
            e = rng.standard_normal(301)
            z = 1.1 * e[1:] + (0.6 * e[:-1] if i % 3 == 0 else 0.0) + (0.3 if i % 2 else -0.3)
            ev.append(np.asarray(z, dtype=np.float64))
        bl = [rng.standard_normal(300) for _ in range(30)]
        return ev, bl

    @staticmethod
    def _run(ev: npt.NDArray[np.float64], bl: npt.NDArray[np.float64], **kw: object) -> TestBResult:
        args: dict[str, object] = {
            "depth": 5,
            "T_seconds": 300,
            "c_phi": 0.5,
            "B": 1,
            "seed": 0,
            "exploratory_reason": SUB_FLOOR_TEST,
            "tau": 3,
        }
        args.update(kw)
        return run_test_b_on_features(ev, bl, **args)  # type: ignore[arg-type]

    def test_the_excesses_are_the_per_lag_moments_they_name(self) -> None:
        ev_series, bl_series = self._sets(np.random.default_rng(20260918))
        ev = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in ev_series])
        bl = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in bl_series])
        res = self._run(ev, bl)
        ev_m = np.array([_lag_moments(z) for z in ev_series])
        bl_m = np.array([_lag_moments(z) for z in bl_series])
        diff = ev_m.mean(axis=0) - bl_m.mean(axis=0)
        cov = np.cov(ev_m, rowvar=False) / len(ev_m) + np.cov(bl_m, rowvar=False) / len(bl_m)
        # Not saturated: three live excesses, pairwise distinct, so a swapped key moves them.
        assert np.all(np.abs(diff) > 0.05)
        assert min(abs(diff[0] - diff[1]), abs(diff[1] - diff[2]), abs(diff[0] - diff[2])) > 0.02
        assert sorted(res.lag_excess) == [0, 1, 2]
        np.testing.assert_allclose(
            [res.lag_excess[k] for k in range(3)], diff, rtol=1e-9, atol=1e-12
        )
        np.testing.assert_allclose(res.lag_excess_covariance, cov, rtol=1e-9, atol=1e-14)
        assert res.lag_decay_ratio == pytest.approx(diff[2] / diff[1], rel=1e-9)

    def test_the_covariance_is_the_unpooled_two_sample_form(self) -> None:
        """Unequal sizes and spreads separate it from the pooled form (review, chunk 5, F4).

        Oracle: Welch (1947) / James (1954), ``Cov_e/n_e + Cov_b/n_b``. The pooled
        ``S_p (1/n_e + 1/n_b)`` (Hotelling 1931) equals it when ``n_e == n_b``, the only geometry
        the test above uses, so a pooled covariance passed every test. Here the two differ by
        more than 20% in every lag's SE.
        """
        rng = np.random.default_rng(20261001)
        ev_series = [1.5 * rng.standard_normal(300) + (0.4 if i % 2 else -0.4) for i in range(20)]
        bl_series = [rng.standard_normal(300) for _ in range(80)]
        ev = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in ev_series])
        bl = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in bl_series])
        res = self._run(ev, bl)
        ev_m = np.array([_lag_moments(z) for z in ev_series])
        bl_m = np.array([_lag_moments(z) for z in bl_series])
        welch = np.cov(ev_m, rowvar=False) / 20 + np.cov(bl_m, rowvar=False) / 80
        pooled = (19 * np.cov(ev_m, rowvar=False) + 79 * np.cov(bl_m, rowvar=False)) / 98
        pooled = pooled * (1 / 20 + 1 / 80)
        assert np.all(np.abs(np.sqrt(np.diag(pooled) / np.diag(welch)) - 1) > 0.2)
        np.testing.assert_allclose(res.lag_excess_covariance, welch, rtol=1e-9, atol=1e-14)

    def test_the_readout_does_not_depend_on_c(self) -> None:
        ev_series, bl_series = self._sets(np.random.default_rng(1))
        ev = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in ev_series])
        bl = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in bl_series])
        results = [self._run(ev, bl, c_phi=c) for c in (0.5, 1.0, 2.0)]
        for res in results[1:]:
            for k in range(3):
                assert res.lag_excess[k] == pytest.approx(results[0].lag_excess[k], rel=1e-9)
            np.testing.assert_allclose(
                res.lag_excess_covariance, results[0].lag_excess_covariance, rtol=1e-8
            )

    def test_it_agrees_with_the_level_two_persistence_split(self) -> None:
        """q̂ = 3·γ̂_0 and p̂ = 2·(2γ̂_1 + γ̂_2): two lag-1 pairs and one lag-2 pair."""
        ev_series, bl_series = self._sets(np.random.default_rng(2))
        ev = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in ev_series])
        bl = np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in bl_series])
        res = self._run(ev, bl)
        g = res.lag_excess
        assert res.level2_contemporaneous_excess == pytest.approx(3.0 * g[0], rel=1e-9)
        assert res.level2_persistent_excess == pytest.approx(2.0 * (2.0 * g[1] + g[2]), rel=1e-9)

    def test_empty_without_a_sub_path_scale(self) -> None:
        rng = np.random.default_rng(4)
        res = self._run(_subpath_rows(rng, 6), _subpath_rows(rng, 6), tau=None)
        assert res.lag_excess == {}
        assert res.lag_excess_covariance.shape == (0, 0)
        assert np.isnan(res.lag_decay_ratio)

    def test_the_path_entry_has_no_lag_readout(self) -> None:
        rng = np.random.default_rng(6)
        res = run_test_b(
            [lift_to_path(rng.standard_normal(60), T=60.0) for _ in range(6)],
            [lift_to_path(rng.standard_normal(60), T=60.0) for _ in range(6)],
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert res.lag_excess == {} and np.isnan(res.lag_decay_ratio)

    def test_empty_off_the_section_5_1_lift(self) -> None:
        feats = np.random.default_rng(5).standard_normal((16, 2 + 4 + 8 + 16))
        res = self._run(feats[:8], feats[8:], depth=4, T_seconds=60, n_channels=2)
        assert res.lag_excess == {} and res.lag_excess_covariance.shape == (0, 0)

    def test_an_unresolvable_scale_is_refused_through_the_entry_point(self) -> None:
        """τ_s = 15 features exist (the robustness rung); a lag readout of them does not."""
        rng = np.random.default_rng(7)
        rows = [subpath_expected_signature(rng.standard_normal(300), tau=15, depth=5)]
        feats = np.vstack(rows * 4)
        with pytest.raises(ValueError):
            self._run(feats[:2], feats[2:], tau=15)
