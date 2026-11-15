"""Tests for ``gcpsig.supervised.test_a`` (Test A).

Cover:

- API: dataclass shape; locked-depth and locked-window-size
  validation; kernel-name validation.
- Reproducibility: same seed → same permutation distribution.
- Null uniformity (smaller scale, K-S).
- Signal rejection at δ = 0.5 σ across seeds.
- Power monotonicity in δ.
- Linear vs RBF qualitative agreement under signal.
- Production-B smoke test (slow, marked).
"""

from __future__ import annotations

import itertools

import numpy as np
import numpy.typing as npt
import pytest
from scipy import stats

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MeanShiftGenerator,
)
from gcpsig.mmd import B_PREREG
from gcpsig.supervised import TestAResult, run_test_a

from .conftest import SUB_FLOOR_TEST, make_paths_from_generator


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


def _signal_pair(
    *,
    delta: float,
    n_event: int,
    n_baseline: int,
    n_seconds: int,
    n_eggs: int,
    seed_offset: int,
) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
    ev = make_paths_from_generator(
        MeanShiftGenerator(delta_sigma=delta),
        n_paths=n_event,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=30_000 + seed_offset,
    )
    ba = make_paths_from_generator(
        BinomialNullGenerator(),
        n_paths=n_baseline,
        n_seconds=n_seconds,
        n_eggs=n_eggs,
        seed=40_000 + seed_offset,
    )
    return ev, ba


class TestApi:
    def test_result_dataclass_shape(self) -> None:
        ev, ba = _null_pair(n_event=15, n_baseline=15, n_seconds=60, n_eggs=4, seed_offset=0)
        res = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=1.0,
            kernel="linear",
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=1,
        )
        assert isinstance(res, TestAResult)
        assert res.B == 200
        assert res.depth == 4
        assert res.T_seconds == 60
        assert res.c_phi == 1.0
        assert res.kernel == "linear"
        assert res.n_event_paths == 15
        assert res.n_baseline_paths == 15
        assert res.permutation_distribution.shape == (200,)
        assert 1.0 / 201.0 <= res.p_value <= 1.0

    def test_locked_depth_rejected(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=1)
        with pytest.raises(ValueError, match="depth must be one of"):
            run_test_a(
                ev,
                ba,
                depth=3,
                T_seconds=60,
                c_phi=1.0,
                kernel="linear",
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_locked_window_size_rejected(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=2)
        with pytest.raises(ValueError, match="T_seconds must be one of"):
            run_test_a(
                ev,
                ba,
                depth=4,
                T_seconds=120,
                c_phi=1.0,
                kernel="linear",
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_unknown_kernel_rejected(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=3)
        with pytest.raises(ValueError, match="kernel must be"):
            run_test_a(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=1.0,
                kernel="laplace",  # type: ignore[arg-type]
                B=50,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_empty_event_paths_rejected(self) -> None:
        _, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=4)
        with pytest.raises(ValueError, match="event_paths must contain"):
            run_test_a(
                [],
                ba,
                depth=4,
                T_seconds=60,
                c_phi=1.0,
                kernel="linear",
                B=10,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )


class TestACThatIsNotPositiveAndFiniteIsRefused:
    """Test A refuses c ≤ 0 and non-finite c at both entries (``supervised/`` chunk 1, I4).

    c = 0 scaled every level to zero, so the statistic was 0 and the p-value 1.0, the cleanest
    null, at a 0.5σ shift; a negative c gave its absolute value's result. Oracle: §9.1's grid,
    whose smallest c is 0.25, and the calibration runners, which refuse both. The paths entry is
    reached through ``run_test_a``; the features entry is the confirmatory one.
    """

    @pytest.mark.parametrize("c_phi", [0.0, -0.5, float("nan"), float("inf")])
    @pytest.mark.parametrize("entry", ["paths", "features"])
    def test_refused(self, c_phi: float, entry: str) -> None:
        from gcpsig.paths.signature import truncated_signature
        from gcpsig.supervised import run_test_a_on_features

        ev, ba = _signal_pair(
            delta=0.5, n_event=6, n_baseline=6, n_seconds=60, n_eggs=4, seed_offset=11
        )
        kw = {
            "depth": 4,
            "T_seconds": 60,
            "c_phi": c_phi,
            "kernel": "linear",
            "B": 20,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 0,
        }
        with pytest.raises(ValueError):
            if entry == "paths":
                run_test_a(ev, ba, **kw)  # type: ignore[arg-type]
            else:
                run_test_a_on_features(
                    np.vstack([truncated_signature(p, 4) for p in ev]),
                    np.vstack([truncated_signature(p, 4) for p in ba]),
                    **kw,  # type: ignore[arg-type]
                )

    def test_the_grid_s_smallest_c_runs(self) -> None:
        ev, ba = _signal_pair(
            delta=0.5, n_event=6, n_baseline=6, n_seconds=60, n_eggs=4, seed_offset=11
        )
        res = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.25,
            kernel="linear",
            B=20,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=0,
        )
        assert res.c_phi == 0.25


class TestReproducibility:
    def test_same_seed_byte_identical(self) -> None:
        ev, ba = _null_pair(n_event=10, n_baseline=10, n_seconds=60, n_eggs=4, seed_offset=10)
        r1 = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=1.0,
            kernel="linear",
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        r2 = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=1.0,
            kernel="linear",
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        np.testing.assert_array_equal(r1.permutation_distribution, r2.permutation_distribution)
        assert r1.mmd_squared == r2.mmd_squared
        assert r1.p_value == r2.p_value


class TestNullUniformity:
    def test_p_values_uniform_under_null(self) -> None:
        n_pairs = 60
        p_vals = np.empty(n_pairs)
        for k in range(n_pairs):
            ev, ba = _null_pair(
                n_event=12,
                n_baseline=12,
                n_seconds=60,
                n_eggs=4,
                seed_offset=100 + k,
            )
            res = run_test_a(
                ev,
                ba,
                depth=4,
                T_seconds=60,
                c_phi=0.05,
                kernel="linear",
                B=300,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=500 + k,
            )
            p_vals[k] = res.p_value
        ks_stat, ks_p = stats.kstest(p_vals, "uniform")
        # 60 pairs is too few for a tight K-S call; we accept α = 0.005
        # and rely on the broader test_calibration.py + Phase 6 control
        # for the load-bearing uniformity test. This case verifies only
        # that there is no gross miscalibration introduced by the
        # signature pipeline relative to the harness.
        assert ks_p > 0.005, f"K-S stat={ks_stat:.4f}, K-S p={ks_p:.4f}"


class TestSignalRejection:
    @pytest.mark.parametrize("seed_offset", [0, 1, 2, 3, 4])
    def test_rejects_under_strong_signal(self, seed_offset: int) -> None:
        ev, ba = _signal_pair(
            delta=0.5,
            n_event=20,
            n_baseline=20,
            n_seconds=60,
            n_eggs=5,
            seed_offset=seed_offset,
        )
        res = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            kernel="linear",
            B=500,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=seed_offset,
        )
        assert res.p_value < 0.05, (
            f"seed_offset={seed_offset}: p={res.p_value:.4f} did not reject; "
            f"MMD²={res.mmd_squared:.6g}"
        )


class TestPowerMonotonicity:
    def test_rejection_rate_nondecreasing_in_delta(self) -> None:
        deltas = [0.0, 0.1, 0.3, 0.5]
        n_pairs = 25
        alpha = 0.05
        rejections = []
        for delta in deltas:
            n_reject = 0
            for k in range(n_pairs):
                ev, ba = _signal_pair(
                    delta=delta,
                    n_event=15,
                    n_baseline=15,
                    n_seconds=60,
                    n_eggs=4,
                    seed_offset=10 * int(delta * 10) + k,
                )
                res = run_test_a(
                    ev,
                    ba,
                    depth=4,
                    T_seconds=60,
                    c_phi=0.05,
                    kernel="linear",
                    B=300,
                    exploratory_reason=SUB_FLOOR_TEST,
                    seed=200 + k,
                )
                if res.p_value <= alpha:
                    n_reject += 1
            rejections.append(n_reject / n_pairs)

        for prev, nxt in itertools.pairwise(rejections):
            assert nxt + 0.10 >= prev, f"non-monotone rejections {rejections} for δ={deltas}"
        assert rejections[0] < 0.30, f"Type-I far above alpha at delta=0: rejections={rejections}"
        assert rejections[-1] > 0.50, f"Underpowered at delta=0.5: rejections={rejections}"


class TestLinearRbfAgreement:
    def test_both_kernels_reject_strong_signal(self) -> None:
        ev, ba = _signal_pair(
            delta=0.5,
            n_event=20,
            n_baseline=20,
            n_seconds=60,
            n_eggs=5,
            seed_offset=99,
        )
        r_lin = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            kernel="linear",
            B=500,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=99,
        )
        r_rbf = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            kernel="rbf",
            B=500,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=99,
        )
        assert r_lin.p_value < 0.05, f"linear p={r_lin.p_value}"
        assert r_rbf.p_value < 0.05, f"rbf p={r_rbf.p_value}"


class TestTheRbfBandwidthIsReadOnTheWeightedFeatures:
    """§6.1 step 3: "RBF kernel with σ chosen by median heuristic on the same features".

    The same features are the φ-weighted ones the statistic reads. σ computed before the
    weighting, on the raw c = 1 features, is a natural slip when σ is computed once per feature
    set. Here it gives an MMD² 86 times smaller, and it passed every file that runs Test A's RBF arm
    (review, ``supervised/`` chunk 1, lens 6, F5). The only RBF test asserted p < 0.05 on a 0.5σ
    shift.

    Oracle: the median of SciPy's pairwise distances on the pooled weighted sample, fed to the
    module's own ``rbf_mmd_squared``, so that only the σ the surface chooses is under test. The
    fixture separates the two readings: the weighted and raw medians differ by a factor of about 15.
    """

    def test_sigma_is_the_pooled_weighted_median(self) -> None:
        from scipy.spatial.distance import pdist

        from gcpsig.mmd import rbf_mmd_squared
        from gcpsig.paths.features import phi_weight, subpath_expected_signature
        from gcpsig.supervised.test_a import run_test_a_on_features

        rng = np.random.default_rng(20261112)
        ev = np.vstack(
            [
                subpath_expected_signature(1.15 * rng.standard_normal(300), tau=3, depth=5)
                for _ in range(20)
            ]
        )
        bl = np.vstack(
            [
                subpath_expected_signature(rng.standard_normal(300), tau=3, depth=5)
                for _ in range(20)
            ]
        )
        c = 0.5
        X, Y = phi_weight(ev, c=c, depth=5), phi_weight(bl, c=c, depth=5)
        sigma = float(np.median(pdist(np.vstack([X, Y]))))
        sigma_raw = float(np.median(pdist(np.vstack([ev, bl]))))
        assert sigma_raw > 5 * sigma, "the fixture must separate the two readings"
        result = run_test_a_on_features(
            ev,
            bl,
            depth=5,
            T_seconds=300,
            c_phi=c,
            kernel="rbf",
            B=200,
            seed=1,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert result.mmd_squared == pytest.approx(rbf_mmd_squared(X, Y, sigma=sigma), rel=1e-12)
        assert result.mmd_squared != pytest.approx(rbf_mmd_squared(X, Y, sigma=sigma_raw), rel=1e-3)


@pytest.mark.slow
class TestProductionBSmoke:
    def test_production_b_signal_rejects(self) -> None:
        ev, ba = _signal_pair(
            delta=0.5,
            n_event=20,
            n_baseline=20,
            n_seconds=60,
            n_eggs=5,
            seed_offset=777,
        )
        res = run_test_a(
            ev,
            ba,
            depth=4,
            T_seconds=60,
            c_phi=0.05,
            kernel="linear",
            B=B_PREREG,
            seed=777,
        )
        # Production B = 10_000 should give a strong signal-rejection
        # result on δ = 0.5σ data without flakiness.
        assert res.p_value < 0.005
        assert res.B == B_PREREG
