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

from gcpsig.controls.phase4_knn_archives import monomial_block_sums
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.features import window_feature
from gcpsig.paths.polynomial_feature import feature_span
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


# ------------------------------------------------------------------------------------- stage 2
# The design is the 2026-11-13 stage-2 note. The full rule's positions are checked against
# production's own ``enrichment._event_grid_indices``; the outage models against their definitions;
# the rule against hand-built tables.

import pandas as pd  # noqa: E402

from gcpsig.anomaly.enrichment import (  # noqa: E402
    EventWindow,
    _event_grid_indices,
    build_aggregate_score_field,
)
from gcpsig.controls.phase4_fields import ControlGrid, score_frame  # noqa: E402


def _grid(start: str, n_days: int) -> ControlGrid:
    return ControlGrid(
        start=datetime.fromisoformat(start).replace(tzinfo=timezone.utc), n_days=n_days
    )


def _ev(i: int, start: str, end: str) -> EventWindow:
    return EventWindow(i, pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"))


class TestStage2Geometry:
    def test_headline_positions_are_production_s_full_rule_windows(self) -> None:
        grid = _grid("2003-03-01", 10)
        events = [
            _ev(1, "2003-03-02 00:00:00", "2003-03-02 01:00:00"),
            _ev(2, "2003-03-03 10:07:13", "2003-03-03 10:21:59"),
            _ev(3, "2003-03-09 23:50:00", "2003-03-11 00:00:00"),  # runs past the span's end
        ]
        scores = np.random.default_rng(0).random(grid.n_windows)
        keep = np.ones(grid.n_windows, dtype=bool)
        field = build_aggregate_score_field(
            score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
        )
        expected = np.unique(np.concatenate([_event_grid_indices([e], field) for e in events]))
        np.testing.assert_array_equal(pw.headline_positions(grid, events), expected)

    @pytest.mark.parametrize(
        ("share", "count"),
        [(0.0, 1), (1 / 3, 100), (0.5, 150), (2 / 3, 200), (0.9, 270), (1.0, 300)],
    )
    def test_each_floor_s_count_of_complete_sub_paths(self, share: float, count: int) -> None:
        assert pw.floor_count(share) == count


class TestStage2Models:
    def test_era_episodes_fall_in_years_with_headline_events(self) -> None:
        grid = _grid("2000-12-20", 30)
        headline = [_ev(1, "2001-01-05 12:00", "2001-01-05 13:00")]
        rng = np.random.default_rng(3)
        starts, _ = pw.model_episodes("B", rng, grid, headline, np.arange(5, dtype=np.int64))
        first_2001 = int((datetime(2001, 1, 1, tzinfo=timezone.utc) - grid.start).total_seconds())
        assert starts.size == pw.EPISODES_PER_ARCHIVE
        assert starts.min() >= first_2001, "a year with no headline event has weight 0"

    def test_coincident_episodes_sit_in_chosen_headline_windows(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(pw, "EPISODES_PER_ARCHIVE", 0)
        grid = _grid("2004-05-01", 30)
        positions = np.arange(1_000, 3_000, dtype=np.int64)
        starts, ends = pw.model_episodes("C2", np.random.default_rng(4), grid, [], positions)
        assert starts.size == round(0.02 * positions.size)
        window = (starts // pw.STRIDE_SECONDS).astype(np.int64)
        # Each episode starts within 900 s of a chosen position's start and ends inside its window.
        inside = [
            any(
                p * 300 <= a < p * 300 + 900 and b <= p * 300 + 900
                for p in positions[(positions >= w - 2) & (positions <= w)]
            )
            for a, b, w in zip(starts, ends, window, strict=True)
        ]
        assert all(inside)
        durations = ends - starts
        assert durations.min() >= 1 and durations.max() <= pw.COINCIDENT_DURATION[1]

    def test_an_unknown_model_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pw.model_episodes(
                "D", np.random.default_rng(0), _grid("2004-05-01", 8), [], np.arange(3)
            )


class TestStage2Archive:
    def test_a_tiny_archive_reads_every_floor(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(pw, "EPISODES_PER_ARCHIVE", 40)
        geometry = pw.Geometry(start="2005-03-01", n_days=21, n_episodes=40)
        events = [
            _ev(10, "2005-03-04 06:00", "2005-03-04 08:00"),
            _ev(11, "2005-03-12 14:00", "2005-03-12 15:30"),
            _ev(12, "2005-03-18 01:00", "2005-03-18 04:00"),
        ]
        row = pw.run_stage2_archive("C2", 0, events=events, geometry=geometry, seed=5)
        assert list(row["floors"]) == [name for name, _ in pw.FLOORS]
        scored = [row["floors"][name]["n_scored"] for name, _ in pw.FLOORS]
        assert scored == sorted(scored, reverse=True), "a stricter floor scores no more windows"
        assert all(0.0 <= cell["p"] <= 1.0 for cell in row["floors"].values())


def _cell(t_full: float, t_central: float) -> dict[str, float]:
    return {"mean_t_full": t_full, "mean_t_central": t_central}


def _stage2_table(shifts: dict[str, dict[str, float]]) -> dict[str, dict[str, dict[str, float]]]:
    return {
        model: {name: _cell(shifts[model].get(name, 0.0), 0.0) for name, _ in pw.FLOORS}
        for model in pw.MODELS
    }


class TestStage2Rule:
    def test_the_least_strict_floor_holding_under_b_and_c_is_recommended(self) -> None:
        shifts = {
            "A": {},
            "B": {"none": 0.3},
            "C0.5": {"none": 0.4, "1/3": 0.2},
            "C2": {"none": 1.1, "1/3": 0.6, "1/2": 0.3, "2/3": 0.16},
        }
        reading = pw.stage2_rule(_stage2_table(shifts))
        assert reading["recommended_floor"] == "0.9"
        assert reading["model_a_all_hold"] is True

    def test_the_bar_is_inclusive_and_model_a_is_checked(self) -> None:
        shifts = {"A": {"none": 0.2}, "B": {}, "C0.5": {}, "C2": {"none": 0.15}}
        reading = pw.stage2_rule(_stage2_table(shifts))
        assert reading["recommended_floor"] == "none"
        assert reading["model_a_all_hold"] is False

    def test_no_floor_holding_recommends_nothing(self) -> None:
        shifts = {"A": {}, "B": {}, "C0.5": {}, "C2": dict.fromkeys([n for n, _ in pw.FLOORS], 0.5)}
        assert pw.stage2_rule(_stage2_table(shifts))["recommended_floor"] is None

    def test_compose_refuses_a_missing_record(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            pw.stage2_compose(tmp_path, n_per_model=1)


class TestAFloorAdmitsByItsCount:
    @pytest.mark.parametrize("share", [1 / 3, 0.9, 1.0])
    def test_scored_windows_are_the_kept_ones_at_or_above_the_floor(self, share: float) -> None:
        geometry = pw.Geometry(start="2005-03-01", n_days=10, n_episodes=60)
        grid = geometry.grid()
        rng = np.random.default_rng(9)
        block_z, counts = pw.simulate_archive(geometry, rng)
        keep = pw.production_keep_mask(grid.n_windows, rng)
        field = pw.floor_field(grid, block_z, counts, keep, pw.floor_count(share))
        n_fit = grid.n_windows - 2
        per_window = counts[:n_fit] + counts[1 : n_fit + 1] + counts[2 : n_fit + 2]
        expected = int(np.sum(keep[:n_fit] & (per_window >= pw.floor_count(share))))
        assert field.n_windows_scored == expected
        assert expected < int(np.sum(keep[:n_fit] & (per_window > 0))), "the fixture must bite"


def test_stage_2_reads_the_main_set_and_stage_1_its_recorded_span() -> None:
    """Amendment 2026-11-15 folded 2015 into the main set; the owner re-pointed stage 2 at it the
    same day. Stage 1's records were run on 2000–2014 and are read on that span."""
    from gcpsig.config import MAIN_SET

    stage2 = pw.STAGE2_GEOMETRY.grid()
    assert stage2.start.date() == MAIN_SET[0]
    assert stage2.n_days == (MAIN_SET[1] - MAIN_SET[0]).days + 1 == 5_844
    assert pw.STAGE1_GEOMETRY.n_days == 5_479
    # A record carries its geometry, so a stage-1-span record cannot compose into stage 2.
    assert pw.stage2_design_record(pw.STAGE2_GEOMETRY, 1) != pw.stage2_design_record(
        pw.STAGE1_GEOMETRY, 1
    )
