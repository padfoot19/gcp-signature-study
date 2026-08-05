"""Equivalence of the §5.1 features entries with the path-based API.

The features entries (`run_test_a_on_features`, `run_test_b_on_features`;
amendment 2026-07-11) apply the c^n level weighting to precomputed raw
(c = 1) feature matrices. On *whole-window* signatures — where the raw
feature is exactly `truncated_signature(path)` — they must reproduce the
path-based `run_test_a` / `run_test_b` bit for bit (same seed → same
permutation stream → identical statistics). This pins the weighting +
plumbing without re-deriving the numerics.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.synthetic import BinomialNullGenerator, InterEggCorrelationGenerator
from gcpsig.paths.features import stack_window_features, subpath_expected_signature
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.window import Window
from gcpsig.supervised import (
    KernelName,
    run_test_a,
    run_test_a_on_features,
    run_test_b,
    run_test_b_on_features,
)

from .conftest import SUB_FLOOR_TEST, make_paths_from_generator


def _whole_window_raw(paths: list[npt.NDArray[np.float64]], depth: int) -> npt.NDArray[np.float64]:
    """Stack raw (c = 1) whole-window signatures — the m = 1 feature."""
    return np.vstack([truncated_signature(p, depth)[None, :] for p in paths])


def _event_baseline_paths(
    depth: int = 4,
) -> tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]:
    event = make_paths_from_generator(
        InterEggCorrelationGenerator(rho=0.5), n_paths=8, n_seconds=60, n_eggs=6, seed=11
    )
    baseline = make_paths_from_generator(
        BinomialNullGenerator(), n_paths=8, n_seconds=60, n_eggs=6, seed=22
    )
    return event, baseline


class TestTestAFeaturesEntry:
    @pytest.mark.parametrize("c_phi", [1.0, 0.5, 2.0])
    @pytest.mark.parametrize("kernel", ["linear", "rbf"])
    def test_matches_path_api(self, c_phi: float, kernel: KernelName) -> None:
        event, baseline = _event_baseline_paths(depth=4)
        via_paths = run_test_a(
            event,
            baseline,
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            kernel=kernel,
            B=400,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=7,
        )
        via_features = run_test_a_on_features(
            _whole_window_raw(event, 4),
            _whole_window_raw(baseline, 4),
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            kernel=kernel,
            B=400,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=7,
        )
        assert via_features.mmd_squared == pytest.approx(via_paths.mmd_squared, rel=1e-12)
        assert via_features.p_value == via_paths.p_value
        np.testing.assert_allclose(
            via_features.permutation_distribution,
            via_paths.permutation_distribution,
            rtol=1e-12,
            atol=1e-14,
        )
        assert via_features.n_event_paths == via_paths.n_event_paths

    def test_rejects_wrong_dimension(self) -> None:
        bad = np.zeros((8, 100))
        with pytest.raises(ValueError):
            run_test_a_on_features(
                bad,
                bad,
                depth=4,
                T_seconds=60,
                c_phi=1.0,
                kernel="linear",
                B=10,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_rejects_bad_depth(self) -> None:
        event, baseline = _event_baseline_paths(depth=4)
        with pytest.raises(ValueError):
            run_test_a_on_features(
                _whole_window_raw(event, 4),
                _whole_window_raw(baseline, 4),
                depth=3,
                T_seconds=60,
                c_phi=1.0,
                kernel="linear",
                B=10,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )


class TestTestBFeaturesEntry:
    @pytest.mark.parametrize("c_phi", [1.0, 0.5, 2.0])
    def test_matches_path_api(self, c_phi: float) -> None:
        event, baseline = _event_baseline_paths(depth=4)
        via_paths = run_test_b(
            event,
            baseline,
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            B=400,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=9,
        )
        via_features = run_test_b_on_features(
            _whole_window_raw(event, 4),
            _whole_window_raw(baseline, 4),
            depth=4,
            T_seconds=60,
            c_phi=c_phi,
            B=400,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=9,
        )
        assert via_features.level_mmd_squared == via_paths.level_mmd_squared
        assert via_features.total_mmd_squared == pytest.approx(
            via_paths.total_mmd_squared, rel=1e-12
        )
        assert via_features.level_p_values == via_paths.level_p_values
        assert via_features.level_p_values_unadjusted == via_paths.level_p_values_unadjusted
        assert via_features.level_share == via_paths.level_share


class TestStackWindowFeatures:
    def _window(self, seed: int, n_seconds: int = 60, n_eggs: int = 4) -> Window:
        from datetime import datetime, timezone

        rng = np.random.default_rng(seed)
        trial_sums = rng.binomial(200, 0.5, size=(n_seconds, n_eggs)).astype(np.float32)
        return Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=n_seconds,
            egg_ids=tuple(range(1, n_eggs + 1)),
            trial_sums=trial_sums,
            valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
        )

    def test_shape_and_per_row_match(self) -> None:
        windows = [self._window(s) for s in (1, 2, 3)]
        stacked = stack_window_features(windows, tau=3, depth=5)
        assert stacked.shape == (3, 1364)
        for i, w in enumerate(windows):
            np.testing.assert_allclose(
                stacked[i],
                subpath_expected_signature(w.network_z_series(), tau=3, depth=5),
                rtol=1e-12,
            )

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValueError):
            stack_window_features([], tau=3, depth=5)
