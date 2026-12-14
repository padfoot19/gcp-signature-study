"""The §6.9 battery on the period rule's windows (``gcpsig.alternatives.period_battery``).

Oracles: :func:`gcpsig.supervised.period_rule.group_statistics` on the blocks themselves, repeated
or dropped, for the resampled statistic; :func:`gcpsig.supervised.period_rule.run_period_test`'s
carrying statistic for a stratum that holds every block; the production bootstrap counts for the
paired intervals; :func:`gcpsig.network.period.period_phase5_test` for the joint timing
statistic, and the additivity of the linear statistic over coordinates for the per-metric ones.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives.device_family import restrict_to_family
from gcpsig.alternatives.population_density import window_mean_squares
from gcpsig.alternatives.stratified import bootstrap_counts
from gcpsig.alternatives.timing_archive import data_handling_feature, from_window
from gcpsig.controls.period_gate import half_statistic
from gcpsig.eventset.index import build_archive_index
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.period import period_phase5_test
from gcpsig.paths.features import window_feature
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3 import period as pp

F64 = npt.NDArray[np.float64]
DEPTH = 2
DIM = 4 + 16
GROUPS = pr.feature_groups(DEPTH)
REASON = "unit test of the period battery"


def _features(n_blocks: int, seed: int, shift: float = 0.0) -> list[F64]:
    rng = np.random.default_rng(seed)
    out = []
    for b in range(n_blocks):
        f = rng.standard_normal((6, 1 + b % 4, DIM))
        f[0] += shift
        out.append(f)
    return out


def _block(n_blocks: int = 9, seed: int = 0, shift: float = 0.0) -> pr.BlockSums:
    return pr.block_sums(_features(n_blocks, seed, shift), GROUPS)


def _rows(block: pr.BlockSums, idx: list[int]) -> pr.BlockSums:
    i = np.asarray(idx, dtype=np.int64)
    return pr.BlockSums(sums=block.sums[i], squares=block.squares[i], n_tiles=block.n_tiles[i])


def _observed(block: pr.BlockSums) -> F64:
    n = block.sums.shape[0]
    out: F64 = pr.group_statistics(block, GROUPS, np.zeros((1, n), dtype=np.int64))[0]
    return out


class TestTheResampledStatistic:
    def test_every_block_once_is_the_observed_statistic(self) -> None:
        block = _block()
        got = pb.resampled_group_statistics(block, GROUPS, np.ones((1, 9)))[0]
        np.testing.assert_allclose(got, _observed(block), rtol=1e-12, atol=1e-15)

    def test_a_block_drawn_twice_is_that_block_repeated(self) -> None:
        block = _block()
        counts = np.ones((1, 9))
        counts[0, 2], counts[0, 5] = 2.0, 0.0
        got = pb.resampled_group_statistics(block, GROUPS, counts)[0]
        want = _observed(_rows(block, [0, 1, 2, 2, 3, 4, 6, 7, 8]))
        np.testing.assert_allclose(got, want, rtol=1e-11, atol=1e-15)

    def test_each_row_is_its_own_resample(self) -> None:
        block = _block()
        counts = bootstrap_counts(9, 4, 3)
        got = pb.resampled_group_statistics(block, GROUPS, counts)
        for r in range(4):
            idx = [b for b in range(9) for _ in range(int(counts[r, b]))]
            np.testing.assert_allclose(got[r], _observed(_rows(block, idx)), rtol=1e-11, atol=1e-15)

    def test_a_half_sums_its_groups_and_fewer_than_two_blocks_read_nan(self) -> None:
        block = _block()
        counts = np.ones((3, 9))
        counts[1] = 0.0
        counts[1, 4] = 3.0
        keep = pb.resampled_half(block, "keep", counts, depth=DEPTH)
        flip = pb.resampled_half(block, "flip", counts, depth=DEPTH)
        observed = _observed(block)
        assert keep[0] == pytest.approx(observed[0::2].sum(), rel=1e-12)
        assert flip[0] == pytest.approx(observed[1::2].sum(), rel=1e-12)
        assert np.isnan(keep[1]) and np.isnan(flip[1])
        assert keep[0] == pytest.approx(half_statistic(block, "keep", depth=DEPTH), rel=1e-12)

    def test_bad_counts_and_an_unknown_half_are_refused(self) -> None:
        block = _block()
        with pytest.raises(ValueError):
            pb.resampled_group_statistics(block, GROUPS, np.ones((1, 8)))
        with pytest.raises(ValueError):
            pb.resampled_group_statistics(block, GROUPS, -np.ones((1, 9)))
        with pytest.raises(ValueError):
            pb.resampled_half(block, "whole", np.ones((1, 9)), depth=DEPTH)  # type: ignore[arg-type]


class TestTheStratifiedReading:
    def test_a_stratum_of_every_block_reads_the_rules_carrying_statistic(self) -> None:
        block = _block(seed=1, shift=0.2)
        result = pr.run_period_test(
            block, depth=DEPTH, n_permutations=50, seed=1, exploratory_reason=REASON
        )
        whole = pb.PeriodStratum("all", tuple(range(9)), block)
        got = pb.period_stratum_statistic(whole, result.carrying_half, depth=DEPTH)
        assert got == pytest.approx(result.carrying_statistic, rel=1e-12)

    def test_a_stratum_under_two_blocks_has_no_statistic(self) -> None:
        one = pb.PeriodStratum("one", (3,), _rows(_block(), [3]))
        assert pb.period_stratum_statistic(one, "keep", depth=DEPTH) is None

    def test_the_intervals_are_the_paired_bootstraps_over_blocks(self) -> None:
        block = _block(n_blocks=40, seed=2)
        a = pb.PeriodStratum("a", tuple(range(0, 40, 2)), _rows(block, list(range(0, 40, 2))))
        b = pb.PeriodStratum("b", tuple(range(1, 40, 2)), _rows(block, list(range(1, 40, 2))))
        result = pb.run_period_stratified_test(
            [a, b],
            40,
            control_id="§6.9.3",
            half="keep",
            c_phi=0.5,
            seed=7,
            depth=DEPTH,
            n_boot=300,
            min_events=10,
        )
        counts = bootstrap_counts(40, 300, 7)
        ra = pb.resampled_half(a.blocks, "keep", counts[:, list(a.positions)], depth=DEPTH)
        rb = pb.resampled_half(b.blocks, "keep", counts[:, list(b.positions)], depth=DEPTH)
        assert result.mmd2_interval["a"] == pytest.approx(tuple(np.percentile(ra, (2.5, 97.5))))
        pair = result.pairs[0]
        assert pair.interval == pytest.approx(tuple(np.percentile(ra - rb, (2.5, 97.5))))
        assert result.contributing_events == {"a": 20, "b": 20}
        assert result.baselines == "shadow_schedules"
        assert "blocks" in result.criterion["interval"]

    def test_an_effect_in_one_stratum_alone_reads_consistent(self) -> None:
        feats = _features(80, seed=3)
        for b in range(0, 80, 2):
            feats[b][0] += 0.6
        block = pr.block_sums(feats, GROUPS)
        even, odd = list(range(0, 80, 2)), list(range(1, 80, 2))
        strata = [
            pb.PeriodStratum("with", tuple(even), _rows(block, even)),
            pb.PeriodStratum("without", tuple(odd), _rows(block, odd)),
        ]
        result = pb.run_period_stratified_test(
            strata,
            80,
            control_id="§6.9.1",
            half="keep",
            c_phi=0.5,
            seed=1,
            depth=DEPTH,
            n_boot=400,
            min_events=30,
        )
        assert result.verdict == "consistent" and result.rejected
        assert result.pairs[0].interval is not None and result.pairs[0].interval[0] > 0.0

    def test_a_stratum_under_the_minimum_is_underpowered(self) -> None:
        block = _block(n_blocks=40, seed=4)
        strata = [
            pb.PeriodStratum("big", tuple(range(35)), _rows(block, list(range(35)))),
            pb.PeriodStratum("small", tuple(range(35, 40)), _rows(block, list(range(35, 40)))),
        ]
        result = pb.run_period_stratified_test(
            strata,
            40,
            control_id="§6.9.1",
            half="flip",
            c_phi=0.5,
            seed=1,
            depth=DEPTH,
            n_boot=100,
            min_events=30,
        )
        assert result.verdict == "underpowered" and result.pairs[0].interval is None

    def test_malformed_strata_are_refused(self) -> None:
        block = _block()
        good = pb.PeriodStratum("a", (0, 1), _rows(block, [0, 1]))
        for strata in (
            [good, pb.PeriodStratum("a", (2, 3), _rows(block, [2, 3]))],
            [pb.PeriodStratum("r", (1, 1), _rows(block, [1, 1]))],
            [pb.PeriodStratum("o", (8, 9), _rows(block, [7, 8]))],
            [pb.PeriodStratum("w", (0, 1, 2), _rows(block, [0, 1]))],
        ):
            with pytest.raises(ValueError):
                pb.run_period_stratified_test(
                    strata,
                    9,
                    control_id="x",
                    half="keep",
                    c_phi=0.5,
                    seed=1,
                    depth=DEPTH,
                    n_boot=10,
                )

    def test_a_categorys_stratum_is_its_events_blocks(self) -> None:
        block = _block()
        ids = [11, 12, 13, 14, 15, 16, 17, 18, 19]
        coding = {11: "x", 13: "y", 14: "x", 19: "x"}
        strata = pb.category_period_strata(ids, block, coding, ("x", "y", "z"))
        assert [s.positions for s in strata] == [(0, 3, 8), (2,), ()]
        np.testing.assert_array_equal(strata[0].blocks.sums, block.sums[[0, 3, 8]])
        np.testing.assert_array_equal(strata[0].blocks.n_tiles, block.n_tiles[[0, 3, 8]])
        with pytest.raises(ValueError):
            pb.category_period_strata(ids[:-1], block, coding, ("x",))


class TestAStratumWhoseBootstrapCannotBeRead:
    """Amendment 2026-12-08, twenty-third entry, on the period rule's windows ("on either window
    rule"): a period stratum's rows are its blocks, and a resample drawing fewer than two of them
    leaves the carrying half's statistic undefined. Oracles: the distinct blocks each resample
    draws, counted by hand on production's draws; the ``nan`` rows of :func:`pb.resampled_half`,
    the rule's own reading of an undefined replicate; each stratum's statistic taken apart by
    :func:`pb.period_stratum_statistic`."""

    def test_the_short_resamples_are_the_ones_the_half_reads_nan(self) -> None:
        block = _block()
        counts = np.ones((5, 9))
        counts[1] = 0.0
        counts[1, 4] = 3.0  # one block, drawn three times
        counts[2] = 0.0
        counts[2, 4] = 1.0  # one block, once
        counts[3] = 0.0  # none
        counts[4] = 0.0
        counts[4, 4] = counts[4, 7] = 1.0  # two blocks, once each
        undefined = np.isnan(pb.resampled_half(block, "keep", counts, depth=DEPTH))
        assert undefined.tolist() == [False, True, True, True, False]
        assert pb.short_block_resamples(counts) == 3

    def test_a_stratum_at_the_minimum_drawn_in_fewer_than_two_blocks_is_read_under_it(
        self,
    ) -> None:
        block = _block(n_blocks=12, seed=4)
        wide = pb.PeriodStratum("wide", tuple(range(10)), _rows(block, list(range(10))))
        pair = pb.PeriodStratum("pair", (10, 11), _rows(block, [10, 11]))
        result = pb.run_period_stratified_test(
            [wide, pair],
            12,
            control_id="§6.9.1",
            half="keep",
            c_phi=0.5,
            seed=9,
            depth=DEPTH,
            n_boot=300,
            min_events=2,
        )
        counts = bootstrap_counts(12, 300, 9)
        short = int(np.count_nonzero((counts[:, 10:] > 0).sum(axis=1) < 2))
        assert 0 < short < 300
        assert int(np.count_nonzero((counts[:, :10] > 0).sum(axis=1) < 2)) == 0
        assert result.contributing_events == {"wide": 10, "pair": 2}
        assert result.unreadable == {"pair": short}
        (p,) = result.pairs
        assert (p.status, p.interval, p.excludes_zero) == ("underpowered", None, None)
        apart = {s.name: pb.period_stratum_statistic(s, "keep", depth=DEPTH) for s in (wide, pair)}
        assert p.delta == pytest.approx(apart["wide"] - apart["pair"], rel=1e-12)  # type: ignore[operator]
        assert result.mmd2_interval["wide"] is not None and result.mmd2_interval["pair"] is None
        assert (result.verdict, result.rejected) == ("underpowered", False)


def _vectors(n_blocks: int, seed: int, shift: float = 0.0) -> list[F64]:
    rng = np.random.default_rng(seed)
    out = []
    for b in range(n_blocks):
        v = rng.random((6, 1 + b % 3, 3)) * [0.05, 0.001, 0.01]
        v[0, :, 0] += shift
        out.append(v)
    return out


class TestTheTimingReading:
    def test_the_joint_statistic_is_the_block_tests_on_the_same_vectors(self) -> None:
        v = _vectors(20, seed=5)
        got = pb.run_period_timing_test(v, n_permutations=99, seed=1, exploratory_reason=REASON)
        want = period_phase5_test(v, n_permutations=99, seed=1, exploratory_reason=REASON)
        assert got.joint_statistic == pytest.approx(want.statistic, rel=1e-12)
        assert got.joint_p == want.p

    def test_the_metrics_add_to_the_joint_statistic(self) -> None:
        got = pb.run_period_timing_test(
            _vectors(20, seed=6), n_permutations=99, seed=2, exploratory_reason=REASON
        )
        assert sum(got.per_metric_statistic) == pytest.approx(got.joint_statistic, rel=1e-10)
        assert all(0.0 < p <= 1.0 for p in got.per_metric_p)

    def test_missingness_at_the_events_alone_reads_consistent(self) -> None:
        got = pb.run_period_timing_test(
            _vectors(60, seed=7, shift=0.02), n_permutations=199, seed=3, exploratory_reason=REASON
        )
        assert got.rejected and got.joint_p < 0.05 and got.per_metric_p[0] < 0.05
        assert got.verdict.startswith("consistent")

    def test_each_metric_s_p_is_reported_in_its_own_slot(self) -> None:
        """§6.9.4's Reporting: a p for each metric, each on its own coordinate. Oracle: Phipson &
        Smyth's (1 + #{T* ≥ T})/(B + 1) on a set built so each p is known exactly. No trial
        missing and no churn: coordinates 0 and 2 are zero on every tile of every schedule, so
        every draw ties the observed and their p is (1 + B)/(B + 1) = 1. The out-of-bound rate
        (coordinate 1) is 1 on the event schedule's tiles and 0 on the shadows': only the observed
        draw puts every 1 on the event side, a draw reaching it must pick schedule 0 in all twelve
        blocks (6⁻¹² a draw), so its p is 1/(B + 1). The joint p is the second's too, so a slot
        holding the joint p, or another metric's, reads wrong (end mutation campaign,
        ``period_battery.py:926``)."""
        vectors = []
        for b in range(12):
            v = np.zeros((6, 1 + b % 3, 3))
            v[0, :, 1] = 1.0
            vectors.append(v)
        got = pb.run_period_timing_test(
            vectors, n_permutations=199, seed=11, exploratory_reason=REASON
        )
        assert got.per_metric_p == (1.0, 1 / 200, 1.0)
        assert got.joint_p == 1 / 200

    def test_its_means_are_the_tile_weighted_means(self) -> None:
        v = _vectors(5, seed=8)
        got = pb.run_period_timing_test(v, n_permutations=19, seed=1, exploratory_reason=REASON)
        w = [b.shape[1] ** -0.5 for b in v]
        tiles = sum(wi * b.shape[1] for wi, b in zip(w, v, strict=True))
        event = sum(wi * b[0].sum(axis=0) for wi, b in zip(w, v, strict=True)) / tiles
        shadow = sum(wi * b[1:].sum(axis=(0, 1)) for wi, b in zip(w, v, strict=True)) / (5 * tiles)
        np.testing.assert_allclose(got.event_metric_means, event, rtol=1e-12)
        np.testing.assert_allclose(got.shadow_metric_means, shadow, rtol=1e-12)

    def test_too_few_blocks_and_too_few_permutations_are_refused(self) -> None:
        with pytest.raises(ValueError):
            pb.run_period_timing_test(_vectors(1, 1), n_permutations=9, exploratory_reason=REASON)
        with pytest.raises(ProtocolViolationError):
            pb.run_period_timing_test(_vectors(3, 1), n_permutations=9)


# --- the tiles, from a synthetic archive -------------------------------------------------------

FIRST, LAST = date(2007, 1, 22), date(2007, 5, 6)
TAU = 3
EGGS = (1, 2, 3, 4)


def _event(i: int, start: datetime, seconds: int) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(seconds=seconds - 1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


EVENTS = (
    _event(1, datetime(2007, 3, 5, 12, tzinfo=UTC), 900),
    _event(2, datetime(2007, 3, 7, 9, tzinfo=UTC), 1_800),
    _event(3, datetime(2007, 3, 13, 18, tzinfo=UTC), 900),
)


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Four eggs, hours 08:00-20:00 of every day; egg 4 reports only before March."""
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(11)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    lo, hi = 8 * 3_600, 20 * 3_600
    while day <= LAST:
        valid = rng.random((hi - lo, len(EGGS))) < 0.97
        if day >= date(2007, 3, 1):
            valid[:, 3] = False
        t, e = np.nonzero(valid)
        seconds = pd.date_range(
            pd.Timestamp(day, tz="UTC") + pd.Timedelta(seconds=lo), periods=hi - lo, freq="s"
        )
        trials = rng.binomial(200, 0.5, size=t.size).astype(np.float32)
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(seconds[t]),
                    "egg_id": np.asarray(EGGS, dtype=np.int32)[e],
                    "trial_sum": trials,
                    "out_of_bound": trials >= 116,
                    "rotten": np.zeros(t.size, dtype=bool),
                },
                schema=PARQUET_SCHEMA,
            )
        )
        day += timedelta(days=1)
    writer.close()
    registry = EventRegistry(events=EVENTS)
    index = build_archive_index(d, FIRST, LAST)
    blocks = pp.prepare_period_blocks(
        d, registry, [1, 2, 3], index=index, first_day=FIRST, last_day=LAST, tau=TAU
    )
    return {"dir": d, "blocks": blocks}


def _all(egg: int, when: datetime) -> str:
    return "Mindsong"


def _split(egg: int, when: datetime) -> str:
    return "Mindsong" if egg in (1, 2) else "Orion"


class TestTheTilesFromTheArchive:
    def test_the_kept_tiles_are_each_kept_positions_six_schedules(
        self, archive: dict[str, Any]
    ) -> None:
        blocks = archive["blocks"]
        seen = list(pb.kept_tiles(blocks, archive["dir"]))
        assert [b for b, _ in seen] == [b for b, keep in enumerate(blocks.kept) for k in keep if k]
        b, windows = seen[0]
        starts = blocks.tile_starts[b]
        want = [starts[0], *(pr.moved(starts, k)[0] for k in blocks.weeks[b])]
        assert [w.t_start for w in windows] == want
        assert all(w.duration_seconds == 900 for w in windows)

    def test_a_position_the_rule_did_not_keep_yields_no_tiles(
        self, archive: dict[str, Any]
    ) -> None:
        from dataclasses import replace

        blocks = archive["blocks"]
        two = next(b for b, k in enumerate(blocks.kept) if k.size == 2 and k.all())
        kept = list(blocks.kept)
        kept[two] = np.asarray([False, True])
        seen = [
            (b, w[0].t_start)
            for b, w in pb.kept_tiles(replace(blocks, kept=tuple(kept)), archive["dir"])
        ]
        assert [t for b, t in seen if b == two] == [blocks.tile_starts[two][1]]

    def test_one_family_of_every_egg_is_the_rules_own_blocks(self, archive: dict[str, Any]) -> None:
        blocks = archive["blocks"]
        strata, left = pb.family_period_strata(
            blocks, archive["dir"], _all, c_phi=0.5, tau=TAU, min_eggs=1
        )
        whole = next(s for s in strata if s.name == "Mindsong")
        at_c = blocks.sums.at_c(0.5, depth=5)
        assert whole.positions == tuple(range(len(blocks.event_ids)))
        np.testing.assert_allclose(whole.blocks.sums, at_c.sums, rtol=1e-12, atol=1e-15)
        np.testing.assert_allclose(whole.blocks.squares, at_c.squares, rtol=1e-12, atol=1e-15)
        result = pr.run_period_test(
            at_c, depth=5, n_permutations=20, seed=1, exploratory_reason=REASON
        )
        got = pb.period_stratum_statistic(whole, result.carrying_half, depth=5)
        assert got == pytest.approx(result.carrying_statistic, rel=1e-12)
        orion = next(s for s in strata if s.name == "Orion")
        assert orion.positions == () and left["Orion"].events_left == blocks.event_ids

    def test_a_familys_sums_are_its_eggs_tiles_built_directly(
        self, archive: dict[str, Any]
    ) -> None:
        blocks = archive["blocks"]
        strata, left = pb.family_period_strata(
            blocks, archive["dir"], _split, c_phi=0.5, tau=TAU, min_eggs=2
        )
        mindsong = next(s for s in strata if s.name == "Mindsong")
        want: dict[int, Any] = {}
        for b, windows in pb.kept_tiles(blocks, archive["dir"]):
            restricted = [restrict_to_family(w, "Mindsong", _split, min_eggs=2) for w in windows]
            assert all(r is not None for r in restricted)
            rows = [window_feature(r, tau=TAU, depth=5) for r in restricted if r is not None]
            want[b] = want.get(b, 0.0) + np.stack(rows)
        raw = np.asarray([want[b] for b in mindsong.positions])
        weights = pr.BlockSums(
            sums=raw,
            squares=np.zeros((raw.shape[0], 6, 10)),
            n_tiles=mindsong.blocks.n_tiles,
        ).at_c(0.5, depth=5)
        np.testing.assert_allclose(mindsong.blocks.sums, weights.sums, rtol=1e-12, atol=1e-15)
        # Egg 4 is Orion's second egg only before March: every event's tile is after, so Orion is
        # under the minimum at every position.
        orion = next(s for s in strata if s.name == "Orion")
        assert orion.positions == ()
        assert left["Orion"].positions_under_minimum == sum(int(k.sum()) for k in blocks.kept)

    def test_an_eggs_delta_is_its_tile_weighted_event_mean_less_its_shadow_mean(
        self, archive: dict[str, Any]
    ) -> None:
        blocks = archive["blocks"]

        def site(egg: int, when: datetime) -> tuple[int, float, float] | None:
            return None if egg == 3 else (egg, 1.0, 2.0)

        effects, unsited = pb.period_site_effects(blocks, archive["dir"], site)
        weights = blocks.sums.n_tiles**-0.5
        acc: dict[tuple[str, int], list[float]] = {}
        for b, windows in pb.kept_tiles(blocks, archive["dir"]):
            for j, w in enumerate(windows):
                for egg, value in window_mean_squares(w).items():
                    if egg == 1:
                        arm = "e" if j == 0 else "s"
                        acc.setdefault((arm, b), []).append(value)
        num = {a: sum(weights[b] * sum(v) for (x, b), v in acc.items() if x == a) for a in "es"}
        den = {a: sum(weights[b] * len(v) for (x, b), v in acc.items() if x == a) for a in "es"}
        effect = effects[(1, 1.0, 2.0)]
        assert effect.delta == pytest.approx(num["e"] / den["e"] - num["s"] / den["s"], rel=1e-12)
        assert effect.event_windows == len(blocks.event_ids)
        assert (3, 1.0, 2.0) not in effects and unsited[3] > 0

    def test_the_timing_vectors_are_each_tiles_metrics(self, archive: dict[str, Any]) -> None:
        blocks = archive["blocks"]
        vectors = pb.period_timing_vectors(blocks, archive["dir"])
        assert [v.shape for v in vectors] == [(6, int(k.sum()), 3) for k in blocks.kept]
        b, windows = next(pb.kept_tiles(blocks, archive["dir"]))
        np.testing.assert_array_equal(
            vectors[b][:, 0, :], np.stack([data_handling_feature(from_window(w)) for w in windows])
        )
        assert vectors[b][:, 0, 1].max() > 0.0  # the fixture's flagged trials reach the metric
        result = pb.run_period_timing_test(
            vectors, n_permutations=19, seed=1, exploratory_reason=REASON
        )
        assert result.n_blocks == len(blocks.event_ids)


# --- the accumulator ---------------------------------------------------------------------------


def _reading(
    rng: np.random.Generator, *, network: bool = True, fail: dict[str, str] | None = None
) -> pb.TileReading:
    width = 4 + 16 + 64 + 256 + 1024
    failed = fail or {}
    return pb.TileReading(
        start=datetime(2006, 3, 1, tzinfo=UTC),
        network=rng.standard_normal(width) if network else None,
        network_read=True,
        family={f: rng.standard_normal(width) for f in ("Mindsong", "Orion") if f not in failed},
        failed=failed,
        squares={1: float(rng.random()), 2: float(rng.random())},
        metrics=rng.random(3),
    )


def _net(reading: pb.TileReading) -> F64:
    assert reading.network is not None
    return reading.network


class TestTheAccumulator:
    def test_its_network_sums_are_the_rules_block_sums_of_the_kept_positions(self) -> None:
        rng = np.random.default_rng(1)
        acc = pb.PeriodAccumulator(families=("Mindsong", "Orion"))
        blocks = [[[_reading(rng) for _ in range(6)] for _ in range(n)] for n in (2, 1, 3)]
        # A position whose event tile has no complete sub-path leaves the block.
        blocks[2][1][0] = _reading(rng, network=False)
        for i, positions in enumerate(blocks):
            acc.add_block(100 + i, positions)
        kept = [blocks[0], blocks[1], [blocks[2][0], blocks[2][2]]]
        features = [np.stack([np.stack([_net(r) for r in p]) for p in b], axis=1) for b in kept]
        want = pr.block_sums(features, pr.feature_groups(5)).at_c(0.5, depth=5)
        got = acc.network(0.5)
        np.testing.assert_allclose(got.sums, want.sums, rtol=1e-12, atol=1e-15)
        np.testing.assert_allclose(got.squares, want.squares, rtol=1e-12, atol=1e-15)
        assert got.n_tiles.tolist() == [2, 1, 2] and acc.event_ids == [100, 101, 102]

    def test_a_block_with_no_kept_position_leaves_the_set(self) -> None:
        rng = np.random.default_rng(2)
        acc = pb.PeriodAccumulator(families=("Mindsong",))
        bad = [_reading(rng) for _ in range(6)]
        bad[3] = _reading(rng, network=False)
        acc.add_block(7, [bad])
        acc.add_block(8, [[_reading(rng) for _ in range(6)]])
        assert acc.event_ids == [8] and acc.left == [7]
        assert acc.network(0.5).sums.shape[0] == 1

    def test_a_familys_failure_takes_the_position_out_of_its_block_alone(self) -> None:
        rng = np.random.default_rng(3)
        acc = pb.PeriodAccumulator(families=("Mindsong", "Orion"))
        first = [_reading(rng) for _ in range(6)]
        first[2] = _reading(rng, fail={"Orion": "minimum"})
        first[4] = _reading(rng, fail={"Orion": "subpath"})
        second = [_reading(rng) for _ in range(6)]
        acc.add_block(1, [first, second])
        strata, left = acc.family_strata(0.5)
        by_name = {s.name: s for s in strata}
        assert by_name["Mindsong"].blocks.n_tiles.tolist() == [2]
        assert by_name["Orion"].blocks.n_tiles.tolist() == [1]
        assert left["Orion"].positions_under_minimum == 1
        assert left["Orion"].positions_without_subpath == 0
        orion = np.stack([r.family["Orion"] for r in second])
        np.testing.assert_allclose(
            by_name["Orion"].blocks.sums[0],
            pr.BlockSums(sums=orion[None], squares=np.zeros((1, 6, 10)), n_tiles=np.asarray([1]))
            .at_c(0.5, depth=5)
            .sums[0],
            rtol=1e-12,
        )

    def test_a_reading_is_the_tiles_own_features(self) -> None:
        from gcpsig.controls.synthetic import BinomialNullGenerator
        from gcpsig.paths.window import Window

        trials = BinomialNullGenerator().generate(900, 6, seed=4)
        window = Window(
            t_start=datetime(2006, 3, 1, tzinfo=UTC),
            duration_seconds=900,
            egg_ids=tuple(range(1, 7)),
            trial_sums=trials,
            valid_mask=np.ones((900, 6), dtype=bool),
            out_of_bound=np.zeros((900, 6), dtype=bool),
            roster_egg_ids=tuple(range(1, 7)),
        )
        reading = pb.read_tile(window, _split, tau=TAU, min_eggs=3)
        assert reading.network is not None
        np.testing.assert_array_equal(reading.network, window_feature(window, tau=TAU, depth=5))
        restricted = restrict_to_family(window, "Orion", _split, min_eggs=3)
        assert restricted is not None
        np.testing.assert_array_equal(
            reading.family["Orion"], window_feature(restricted, tau=TAU, depth=5)
        )
        assert reading.failed == {"Mindsong": "minimum", "PEAR_portable": "minimum"}
        assert reading.squares == window_mean_squares(window)
        assert reading.metrics is not None
        np.testing.assert_array_equal(reading.metrics, data_handling_feature(from_window(window)))
