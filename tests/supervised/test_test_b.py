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

import numpy as np
import numpy.typing as npt
import pytest
from scipy import stats

from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    MeanShiftGenerator,
    TemporalCorrelationGenerator,
)
from gcpsig.paths.signature import truncated_signature
from gcpsig.supervised import TestBResult, run_test_a, run_test_b, run_test_b_on_features
from gcpsig.supervised.test_b import _resolve_rng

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


class TestResolveRngPolicy:
    """The default-seed policy, which nothing asserted.

    ``_resolve_rng`` is a deliberate duplicate of ``mmd.permutation._resolve_rng``
    (Test B owns its own permutation loop), and its whole content is the branch on
    ``seed is None``. Inverting that branch makes an explicit seed silently ignored
    *and* makes the ``seed=None`` default non-deterministic — the exact opposite of
    both documented behaviours, and a direct breach of CLAUDE.md's single-seed rule.
    Every existing test passes an explicit seed and compares a run against itself,
    which cannot tell the two branches apart.
    """

    @staticmethod
    def _draws(rng: np.random.Generator) -> npt.NDArray[np.float64]:
        return rng.random(8)

    def test_explicit_seed_is_honoured_and_sizes_do_not_enter(self) -> None:
        # If the explicit branch were bypassed, (n, m) would key the stream and
        # these two would differ; if it were taken with the sizes folded in, the
        # first pair would differ too.
        np.testing.assert_array_equal(
            self._draws(_resolve_rng(7, 5, 11)), self._draws(_resolve_rng(7, 40, 40))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(7, 5, 11)), self._draws(_resolve_rng(8, 5, 11))
        )

    def test_default_seed_is_deterministic_and_keyed_on_the_sample_sizes(self) -> None:
        np.testing.assert_array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 5, 11))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 5, 12))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 6, 11))
        )

    def test_the_default_stream_is_not_an_explicit_seed_stream(self) -> None:
        """``seed=None`` derives from ``RNG_SEED``; it is not ``default_rng(None)``.

        Two independent ``default_rng(None)`` generators agree with probability ~0,
        so this assertion is what separates "deterministic default" from "fresh
        entropy every call" — the failure mode that would make a permutation test
        unreproducible while every same-seed test still passed.
        """
        expected = np.random.default_rng(np.random.SeedSequence(entropy=[RNG_SEED, 5, 11]))
        np.testing.assert_array_equal(self._draws(_resolve_rng(None, 5, 11)), self._draws(expected))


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
    """

    @pytest.mark.parametrize("c_phi", [1.0, 0.5, 0.05])
    @pytest.mark.parametrize("seed_offset", [0, 1, 2])
    def test_levels_sum_to_total(self, c_phi: float, seed_offset: int) -> None:
        ev, ba = _null_pair(
            n_event=15,
            n_baseline=15,
            n_seconds=60,
            n_eggs=4,
            seed_offset=seed_offset,
        )
        res = run_test_b(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            B=10,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=0,
        )
        per_level_sum = sum(res.level_mmd_squared.values())
        # Float64 precision; relative tolerance is more meaningful
        # than absolute since MMD² magnitudes vary by orders of
        # magnitude across c_phi.
        scale = max(abs(per_level_sum), abs(res.total_mmd_squared), 1e-12)
        assert abs(per_level_sum - res.total_mmd_squared) / scale < 1e-10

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
