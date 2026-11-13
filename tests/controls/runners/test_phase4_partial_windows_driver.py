"""The partial-window measurement's driver: its feature, its outages and its bins.

The design is ``docs/preregistration_design_notes.md`` 2026-11-13. The feature's oracle is
production's :func:`gcpsig.paths.features.window_feature` on a real :class:`Window` with an outage:
the driver's mean over complete sub-paths, mapped through the exact span, must equal it. With every
second reported, the masked block sums must equal the archives' own
:func:`gcpsig.controls.phase4_knn_archives.monomial_block_sums`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from gcpsig.controls.phase4_knn_archives import feature_span, monomial_block_sums
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.features import window_feature
from gcpsig.paths.window import Window

_PATH = Path(__file__).parents[3] / "scripts" / "study1_phase4_partial_windows.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_partial_windows", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pw = _load()


def _window(valid: np.ndarray) -> Window:
    trial_sums = BinomialNullGenerator().generate(900, valid.shape[1], seed=5).astype(np.float32)
    trial_sums[~valid] = np.nan
    return Window(
        t_start=datetime(2001, 3, 4, tzinfo=timezone.utc),
        duration_seconds=900,
        egg_ids=tuple(range(1, valid.shape[1] + 1)),
        trial_sums=trial_sums,
        valid_mask=valid,
    )


class TestTheFeatureIsProductions:
    @pytest.mark.parametrize(
        "outage",
        [(), ((100, 161),), ((0, 1), (450, 452), (899, 900)), ((30, 870),)],
        ids=["complete", "one-minute", "scattered", "most-of-it"],
    )
    def test_the_masked_mean_is_window_feature(self, outage: tuple[tuple[int, int], ...]) -> None:
        valid = np.ones((900, 4), dtype=bool)
        for a, b in outage:
            valid[a:b] = False
        valid[200, 1] = False  # a single egg missing leaves the second reported
        window = _window(valid)
        expected = window_feature(window, tau=3, depth=5)
        x = np.asarray(window.network_z_series(), dtype=np.float64)
        sums, counts = pw.masked_block_sums(x, window.reported_seconds())
        span = feature_span()
        z = (sums @ span.projection).sum(axis=0) / counts.sum()
        np.testing.assert_allclose(span.coef[0] + z @ span.basis, expected, rtol=1e-9, atol=1e-12)
        assert counts.sum() < 300 or not outage

    def test_with_every_second_reported_the_sums_are_the_archives(self) -> None:
        x = np.random.default_rng(1).standard_normal(1_800)
        sums, counts = pw.masked_block_sums(x, np.ones(1_800, dtype=bool))
        np.testing.assert_allclose(sums, monomial_block_sums(x), rtol=1e-12, atol=1e-12)
        assert counts.tolist() == [100] * 6


class TestTheOutages:
    def test_an_episode_clipped_at_a_chunk_edge(self) -> None:
        starts, ends = np.array([5, 18]), np.array([8, 30])
        mask = pw.reported_mask(10, 20, starts, ends)
        assert mask.tolist() == [True] * 8 + [False] * 2

    def test_durations_lie_in_the_registered_range(self) -> None:
        starts, ends = pw.draw_episodes(np.random.default_rng(2), 10**9, 5_000)
        durations = ends - starts
        lo, hi = pw.DURATION_RANGE
        assert durations.min() >= lo and durations.max() <= hi
        assert np.all(np.diff(starts) >= 0)


class TestTheBins:
    def test_each_share_lands_in_its_bin(self) -> None:
        shares = np.array([1.0, 0.9, 0.8999, 2 / 3, 0.5, 1 / 3, 0.1, 0.05, 1 / 300])
        assert pw.bin_of(shares).tolist() == [0, 1, 2, 2, 3, 4, 5, 6, 6]


class TestATinyArchive:
    def test_it_scores_and_bins_every_window(self) -> None:
        geometry = pw.Geometry(start="2000-01-01", n_days=8, n_episodes=40)
        row = pw.run_archive(0, geometry=geometry, seed=11)
        assert sum(int(cell["n"]) for cell in row["by_bin"].values()) == row["n_scored"]
        assert row["by_bin"]["1"]["n"] > 0
        assert row["corpus_size"] >= 50

    def test_compose_refuses_a_missing_or_foreign_record(self, tmp_path: Path) -> None:
        geometry = pw.Geometry(start="2000-01-01", n_days=8, n_episodes=40)
        with pytest.raises(ValueError):
            pw.compose(tmp_path, geometry=geometry, n=1)
        (tmp_path / f"{pw.record_name(0)}.json").write_text(
            json.dumps({"design": {"other": 1}, "archive": {"r": 0}, "provenance": {}}),
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            pw.compose(tmp_path, geometry=geometry, n=1)
