"""Phase 3's reports: §8's arms table, the exclusions and counts, the echo, S and Test D's curve.

Oracles: S's definition, ``mean_t z_net(t)²``, on whole-window signatures of known series, and
on the period rule's tiles the mean z_net² over the seconds some egg reports (amendment
2026-12-08, eighth entry), computed from the series itself; a direct permutation count on the
same draws; ``run_test_a_on_features`` on the same rows (an arm or
stratum adds nothing to the test); and §8's reading of each arm-headline pairing.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.transforms import lift_to_path
from gcpsig.supervised.period_rule import BlockSums, PeriodResult
from gcpsig.supervised.phase3 import reports as rp
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.period import PeriodBlocks
from gcpsig.supervised.phase3.run import Phase3Config
from gcpsig.supervised.test_a import run_test_a_on_features

DIM6 = sum(4**n for n in range(1, 7))
DIM5 = sum(4**n for n in range(1, 6))
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=200,
    exploratory_reason="unit test",
)


def _contrast(arm: str = "primary", n_e: int = 12, per: int = 4, seed: int = 0) -> ContrastFeatures:
    rng = np.random.default_rng(seed)
    events = rng.standard_normal((n_e, DIM6)) * 0.1 + 0.02
    baselines = rng.standard_normal((n_e * per, DIM6)) * 0.1
    return ContrastFeatures(
        duration_seconds=900,
        tau=3,
        arm=arm,
        event_ids=tuple(range(n_e)),
        baseline_event_ids=tuple(i // per for i in range(n_e * per)),
        events=events,
        baselines=baselines,
        echo_event_rows=tuple(range(n_e - 2)),
        echo_baseline_rows=tuple(range(n_e * per - 3)),
        echo_events=events[: n_e - 2],
        echo_baselines=baselines[: n_e * per - 3],
    )


class TestTheNetworkVariance:
    def test_it_is_mean_z_squared_read_off_the_whole_window_signature(self) -> None:
        rng = np.random.default_rng(1)
        series = [rng.standard_normal(60) * s for s in (0.5, 1.0, 2.0)]
        rows = np.vstack([truncated_signature(lift_to_path(z, T=60.0), 6) for z in series])
        np.testing.assert_allclose(
            rp.window_netvar(rows, T_seconds=60), [np.mean(z**2) for z in series], rtol=1e-12
        )

    def test_rows_too_short_or_a_non_positive_t_are_refused(self) -> None:
        with pytest.raises(ValueError):
            rp.window_netvar(np.zeros((2, 10)), T_seconds=60)
        with pytest.raises(ValueError):
            rp.window_netvar(np.zeros((2, DIM6)), T_seconds=0)


def _netvar_rows(values: np.ndarray, T: int) -> np.ndarray:
    rows = np.zeros((values.size, DIM6))
    rows[:, 4 + 1 * 4 + 3] = values * T  # S^(S_lead, S_lag); S^(S_lag, S_lead) left at 0
    return rows


class TestTheSignedShift:
    def test_the_statistic_and_both_p_values_are_one_streams_counts(self) -> None:
        x, y = np.array([1.3, 1.1, 1.4, 1.2]), np.array([1.0, 0.9, 1.1, 1.0, 0.95, 1.05])
        out = rp.signed_shift(
            _netvar_rows(x, 900),
            _netvar_rows(y, 900),
            T_seconds=900,
            B=500,
            seed=9,
            exploratory_reason="unit test",
        )
        assert out.statistic == pytest.approx(x.mean() - y.mean())
        pooled, rng = np.concatenate([x, y]), np.random.default_rng(9)
        perm = []
        for _ in range(500):
            idx = rng.permutation(10)
            perm.append(pooled[idx[:4]].mean() - pooled[idx[4:]].mean())
        perm_a = np.asarray(perm)
        assert out.p_excess == pytest.approx((1 + np.sum(perm_a >= out.statistic - 1e-12)) / 501)
        assert out.p_deficit == pytest.approx((1 + np.sum(perm_a <= out.statistic + 1e-12)) / 501)
        assert out.direction == "excess" and (out.n_events, out.n_baselines) == (4, 6)

    def test_the_direction_reading(self) -> None:
        high, low = np.full(6, 2.0) + np.arange(6) * 1e-3, np.full(12, 1.0) + np.arange(12) * 1e-3
        kw: dict[str, Any] = {
            "T_seconds": 900,
            "B": 400,
            "seed": 3,
            "exploratory_reason": "unit test",
        }
        deficit = rp.signed_shift(
            _netvar_rows(low[:6], 900), _netvar_rows(high.repeat(2), 900), **kw
        )
        assert deficit.statistic < 0 and deficit.direction == "deficit"
        # Events drawn from the baselines' own values: S = 0, neither tail small.
        same = np.array([1.0, 1.1, 0.9, 1.05, 0.95, 1.0])
        flat = rp.signed_shift(_netvar_rows(same, 900), _netvar_rows(np.tile(same, 2), 900), **kw)
        assert flat.direction == "indeterminate"

    @pytest.mark.parametrize(
        ("odd", "rest", "small_tail"), [(1.0, 101.0, "p_deficit"), (199.0, 99.0, "p_excess")]
    )
    def test_s_at_zero_is_neither_direction_whichever_tail_is_small(
        self, odd: float, rest: float, small_tail: str
    ) -> None:
        """§7.4 Outcome 8's rule, as ``shift_direction`` quotes it: "Deficit when S < 0 and its p is
        below alpha, excess when S > 0 and its p is, else indeterminate". S = 0 is neither, however
        small one tail's p. Oracle: S is exactly 0 by construction. Every netvar is an integer, so
        each mean is exact: two event windows at 100, against 99 baselines at ``rest`` and one at
        ``odd``, whose mean is 10,000/100 = 100. A permuted S has the sign of its two windows' sum
        less 200, so only a pair holding the odd baseline (about 2 draws in 102), or the two 100s
        (exactly 0), lands on the other side of 0: that tail's p is near 0.02, and is asserted
        below 0.05 first, so the case reaches the rule's boundary."""
        baselines = np.r_[np.full(99, rest), odd]
        out = rp.signed_shift(
            _netvar_rows(np.full(2, 100.0), 900),
            _netvar_rows(baselines, 900),
            T_seconds=900,
            B=999,
            seed=5,
            exploratory_reason="unit test",
        )
        assert out.statistic == 0.0 and getattr(out, small_tail) < rp.ARMS_ALPHA
        assert out.direction == "indeterminate"

    @pytest.mark.parametrize(
        ("statistic", "p_excess", "p_deficit"),
        [
            (float("nan"), 0.5, 0.5),
            (float("inf"), 0.01, 1.0),
            (float("-inf"), 1.0, 0.01),
            (1.0, float("nan"), 0.5),
            (1.0, 0.5, float("nan")),
            (1.0, -0.1, 0.5),
            (1.0, 1.5, 0.5),
            (-1.0, 0.5, -0.1),
            (-1.0, 0.5, 1.5),
        ],
    )
    def test_a_statistic_or_p_that_is_none_is_refused_and_not_read_as_a_direction(
        self, statistic: float, p_excess: float, p_deficit: float
    ) -> None:
        """Until 2026-12-15 a NaN read ``indeterminate`` and p = −0.1 read ``excess``."""
        with pytest.raises(ValueError):
            rp.shift_direction(statistic, p_excess, p_deficit)

    def test_the_direction_at_the_ends_of_a_p_s_range(self) -> None:
        assert rp.shift_direction(1.0, 0.0, 1.0) == "excess"
        assert rp.shift_direction(-1.0, 1.0, 0.0) == "deficit"
        assert rp.shift_direction(1.0, 1.0, 0.0) == "indeterminate"

    def test_a_window_whose_netvar_is_no_number_is_refused(self) -> None:
        """Through :func:`rp.signed_shift`: one NaN row makes S NaN. Mirror: without it S is read."""
        kw: dict[str, Any] = {"T_seconds": 900, "B": 99, "seed": 2, "exploratory_reason": "t"}
        events, baselines = np.array([1.5, 1.25]), np.array([1.0, 0.5, 1.25, 0.75])
        rp.signed_shift(_netvar_rows(events, 900), _netvar_rows(baselines, 900), **kw)
        broken = np.array([1.5, np.nan])
        with pytest.raises(ValueError):
            rp.signed_shift(_netvar_rows(broken, 900), _netvar_rows(baselines, 900), **kw)

    def test_one_window_a_side_is_read(self) -> None:
        """The one refusal the docstring states is a group with no window; with one window a side
        the label permutation is still defined, and S is read. Oracle: S = x̄ − ȳ on dyadic netvars,
        each mean exact (3.5 / 4 = 0.875)."""
        one, four = np.array([1.5]), np.array([1.0, 0.5, 1.25, 0.75])
        kw: dict[str, Any] = {"T_seconds": 900, "B": 99, "seed": 2, "exploratory_reason": "t"}
        events_one = rp.signed_shift(_netvar_rows(one, 900), _netvar_rows(four, 900), **kw)
        assert (events_one.n_events, events_one.n_baselines) == (1, 4)
        assert events_one.statistic == 1.5 - 0.875
        baselines_one = rp.signed_shift(_netvar_rows(four, 900), _netvar_rows(one, 900), **kw)
        assert (baselines_one.n_events, baselines_one.n_baselines) == (4, 1)
        assert baselines_one.statistic == 0.875 - 1.5

    @pytest.mark.parametrize(("n", "m"), [(0, 4), (4, 0)])
    def test_a_side_with_no_window_is_a_value_error(self, n: int, m: int) -> None:
        """The docstring's refusal, by its type: ``ValueError`` if either group has no window (the
        record step's ``except ValueError`` reads it as a clean refusal). Without the guard an
        empty side divides by its zero count."""
        with pytest.raises(ValueError):
            rp.signed_shift(
                _netvar_rows(np.ones(n), 900),
                _netvar_rows(np.ones(m), 900),
                T_seconds=900,
                B=99,
                seed=0,
                exploratory_reason="unit test",
            )

    def test_b_below_the_floor_needs_its_reason(self) -> None:
        rows = _netvar_rows(np.ones(4), 900)
        with pytest.raises(ProtocolViolationError):
            rp.signed_shift(rows, rows, T_seconds=900, B=100, seed=0)

    def test_its_seed_is_its_own_stream(self) -> None:
        assert rp.signed_shift_seed(CONFIG) == rp.signed_shift_seed(CONFIG)
        assert rp.SIGNED_SHIFT_STREAM not in (6_301, 7_101, 7_201)


#: The period rule's sub-path scale (§5.3: τ_s* = 3) and a short tile, so a block's features are
#: quick to build: S's reading does not depend on the tile's length.
TAU, TILE = 3, 60


def _tile_feature(z: np.ndarray, reported: np.ndarray) -> np.ndarray:
    """A tile's §5.1 feature, as :func:`gcpsig.paths.features.window_feature` builds it."""
    return subpath_expected_signature(z, tau=TAU, depth=5, reported=reported)


def _direct_netvar(z: np.ndarray, reported: np.ndarray) -> float:
    """By hand: the mean z_net² over the seconds some egg reports (amendment 2026-12-08, eighth
    entry), typed as a loop over the seconds."""
    total, count = 0.0, 0
    for value, some in zip(z, reported, strict=True):
        if some:
            total, count = total + float(value) ** 2, count + 1
    return total / count


def _blocks(sums: BlockSums, netvars: np.ndarray | None) -> PeriodBlocks:
    """The rule's blocks around ``sums``, with the fields S does not read filled."""
    n = sums.sums.shape[0]
    return PeriodBlocks(
        event_ids=tuple(range(1, n + 1)),
        weeks=tuple((-1, 1, -2, 2, -3) for _ in range(n)),
        tile_starts=tuple(() for _ in range(n)),
        kept=tuple(np.ones(int(t), dtype=bool) for t in sums.n_tiles),
        sums=sums,
        netvars=netvars,
    )


def _period_blocks(
    tiles: list[int], *, excess: float, seed: int, hole: bool = True
) -> tuple[PeriodBlocks, np.ndarray]:
    """Blocks of six schedules of z series, the event's scaled by ``1 + excess``; with ``hole``,
    each schedule's first tile has seconds 7–11 unreported and placeholder zeros there, as the
    whole-window path holds them, so second 6 is reported in a sub-path that is not complete. Each tile's netvar is the series' own, by :func:`_direct_netvar`, summed as
    :func:`gcpsig.supervised.phase3.period.prepare_period_blocks` sums it. Returns the blocks and,
    built directly, each schedule's mean tile netvar ``(blocks, 6)``."""
    rng = np.random.default_rng(seed)
    sums, netvar_sums, rows = [], [], []
    for n in tiles:
        block_sums, block_netvars, block_rows = [], [], []
        for j in range(6):
            feats, netvars = [], []
            for k in range(n):
                z = rng.standard_normal(TILE) * ((1.0 + excess) if j == 0 else 1.0)
                reported = np.ones(TILE, dtype=bool)
                if hole and k == 0:
                    reported[7:12] = False
                    z[7:12] = 0.0
                feats.append(_tile_feature(z, reported))
                netvars.append(_direct_netvar(z, reported))
            block_sums.append(np.sum(feats, axis=0))
            block_netvars.append(np.sum(netvars))
            block_rows.append(np.mean(netvars))
        sums.append(block_sums)
        netvar_sums.append(block_netvars)
        rows.append(block_rows)
    block_sums_all = BlockSums(
        sums=np.asarray(sums),
        squares=np.zeros((len(tiles), 6, 10)),
        n_tiles=np.asarray(tiles, dtype=np.int64),
    )
    return _blocks(block_sums_all, np.asarray(netvar_sums)), np.asarray(rows)


class TestTheSignedShiftOnThePeriodRule:
    """Amendment 2026-12-08 (eighth entry) (the owner's decision of 2026-12-08, item 1 (a)): S read
    on the period rule's tiles, one row a schedule, each its mean tile netvar, with the rule's block
    permutations."""

    def test_a_tiles_netvar_is_the_mean_z_squared_over_the_seconds_some_egg_reports(self) -> None:
        """Amendment 2026-12-08, eighth entry (decided as drafted, 2026-12-09): "its netvar the
        mean of z_net(t)² over the seconds some egg reports". Oracle: the sentence by hand, and on
        a tile with every second reported the echo's netvar off its whole-window signature. The
        tile's §5.1 feature reads only its complete sub-paths, so on a tile with a gap its level-2
        pair is another number: S read it until 2026-12-10 (review round 3)."""
        rng = np.random.default_rng(4)
        z = rng.standard_normal(TILE) * 1.7
        reported = np.ones(TILE, dtype=bool)
        whole = truncated_signature(lift_to_path(z, T=float(TILE)), 5)[None, :]
        got = rp.reported_netvar(z, reported)
        np.testing.assert_allclose(got, rp.window_netvar(whole, T_seconds=TILE)[0], rtol=1e-12)
        np.testing.assert_allclose(got, np.mean(z**2), rtol=1e-12)
        # Seconds 7–11 unreported, zeros in the path: the 55 reported seconds' mean z², not the
        # whole path's 60 with five zeros in it, nor the 54 seconds of the complete sub-paths:
        # second 6 is reported, in the sub-path over seconds 6–8, which is not complete.
        reported[7:12], z[7:12] = False, 0.0
        got = rp.reported_netvar(z, reported)
        reported_only = np.r_[z[:7], z[12:]]
        np.testing.assert_allclose(got, np.mean(reported_only**2), rtol=1e-12)
        assert got == pytest.approx(_direct_netvar(z, reported), rel=1e-12)
        assert not np.isclose(got, np.mean(z**2))
        complete = np.r_[z[:6], z[12:]]
        feature = rp.window_netvar(_tile_feature(z, reported)[None, :], T_seconds=TAU)[0]
        np.testing.assert_allclose(feature, np.mean(complete**2), rtol=1e-12)
        assert not np.isclose(got, feature)

    def test_a_window_with_no_second_reported_or_two_lengths_is_refused(self) -> None:
        with pytest.raises(ValueError):
            rp.reported_netvar(np.zeros(6), np.zeros(6, dtype=bool))
        with pytest.raises(ValueError):
            rp.reported_netvar(np.zeros(6), np.ones(5, dtype=bool))

    def test_the_statistic_and_both_p_values_are_the_block_permutations_counts(self) -> None:
        blocks, rows = _period_blocks([2, 1, 3, 2], excess=0.4, seed=11)
        out = rp.period_signed_shift(blocks, B=300, seed=9, exploratory_reason="unit test")
        assert out.statistic == pytest.approx(rows[:, 0].mean() - rows[:, 1:].mean(), rel=1e-12)
        # The same stream, counted by hand: in each permutation every block names its event.
        rng = np.random.default_rng(9)
        choices = rng.integers(0, 6, size=(300, 4))
        perm = []
        for row in choices:
            event = [rows[b, j] for b, j in enumerate(row)]
            shadows = [rows[b, k] for b, j in enumerate(row) for k in range(6) if k != j]
            perm.append(np.mean(event) - np.mean(shadows))
        perm_a = np.asarray(perm)
        assert out.p_excess == pytest.approx((1 + np.sum(perm_a >= out.statistic - 1e-12)) / 301)
        assert out.p_deficit == pytest.approx((1 + np.sum(perm_a <= out.statistic + 1e-12)) / 301)
        assert (out.n_events, out.n_baselines, out.B, out.rule) == (4, 20, 300, "period")

    def test_the_direction_reads_the_rules_tails(self) -> None:
        kw: dict[str, Any] = {"B": 400, "seed": 3, "exploratory_reason": "unit test"}
        high, _ = _period_blocks([3] * 12, excess=1.0, seed=1)
        low, _ = _period_blocks([3] * 12, excess=-0.5, seed=2)
        assert rp.period_signed_shift(high, **kw).direction == "excess"
        assert rp.period_signed_shift(low, **kw).direction == "deficit"

    def test_one_block_another_schedule_count_no_netvars_or_b_below_the_floor_is_refused(
        self,
    ) -> None:
        blocks, _ = _period_blocks([1, 1], excess=0.0, seed=0, hole=False)
        sums, netvars = blocks.sums, blocks.netvars
        assert netvars is not None
        one = _blocks(
            BlockSums(sums=sums.sums[:1], squares=sums.squares[:1], n_tiles=sums.n_tiles[:1]),
            netvars[:1],
        )
        five = _blocks(
            BlockSums(sums=sums.sums[:, :5], squares=sums.squares[:, :5], n_tiles=sums.n_tiles),
            netvars[:, :5],
        )
        # A calibration's blocks, built without the archive's seconds, hold no netvars.
        unread = _blocks(sums, None)
        for bad in (one, five, unread):
            with pytest.raises(ValueError):
                rp.period_signed_shift(bad, B=100, seed=0, exploratory_reason="unit")
        with pytest.raises(ProtocolViolationError):
            rp.period_signed_shift(blocks, B=100, seed=0)


class TestTheCarryingReadsSOnItsOwnWindows:
    """S reads the rule carrying Test A: the central's echo, or the period rule's tiles."""

    def test_each_carrier_reads_its_own_rule_from_ss_own_stream(self) -> None:
        contrast = _contrast()
        blocks, _ = _period_blocks([2, 1, 2], excess=0.3, seed=5)
        seed = rp.signed_shift_seed(CONFIG)
        central = rp.carrying_signed_shift("central", contrast, blocks, CONFIG)
        assert central == rp.signed_shift(
            contrast.echo_events,
            contrast.echo_baselines,
            T_seconds=900,
            B=CONFIG.B,
            seed=seed,
            exploratory_reason=CONFIG.exploratory_reason,
        )
        assert central.rule == "central"
        period = rp.carrying_signed_shift("period", contrast, blocks, CONFIG)
        assert period == rp.period_signed_shift(
            blocks, B=CONFIG.B, seed=seed, exploratory_reason=CONFIG.exploratory_reason
        )
        assert period.rule == "period" and period != central

    def test_a_carrier_that_is_neither_rule_is_refused(self) -> None:
        blocks, _ = _period_blocks([1, 1], excess=0.0, seed=0, hole=False)
        with pytest.raises(ValueError):
            rp.carrying_signed_shift("both", _contrast(), blocks, CONFIG)  # type: ignore[arg-type]


def _period(p_pair: float, *, half: str = "flip", test_b_p: float = 0.04) -> PeriodResult:
    """A period reading on an arm: only the fields the arm's rows read are other than filler."""
    return PeriodResult(
        statistic_keep=1e-6,
        statistic_flip=3e-6,
        p_keep=0.5,
        p_flip=p_pair / 2,
        p_pair=p_pair,
        carrying_half=half,  # type: ignore[arg-type]
        statistic_whole=4e-6,
        p_whole=0.3,
        level_statistics=(0.0,) * 5,
        test_b_p=test_b_p,
        level_p_unadjusted=(0.5, 0.01, 0.5, 0.5, 0.5),
        interval=(0.0, 1.0),
        n_blocks=7,
        n_permutations=200,
    )


class TestTheArms:
    """§8's arms under both window rules (amendment 2026-11-26, second entry)."""

    def test_an_arm_row_is_the_tests_own_run_where_the_central_window_carries(self) -> None:
        arm = _contrast("out_of_bound_excluded", seed=4)
        rows = rp.arm_rows_two_rules(
            arm,
            _period(1.0),
            CONFIG,
            headline_p={"A": 0.001, "B": 0.001, "C": 0.001},
            test_c=(0.6, 0.3, 0.55, 0.9),
        )
        direct = run_test_a_on_features(
            arm.events[:, :DIM5],
            arm.baselines[:, :DIM5],
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=None,
            exploratory_reason="unit test",
        )
        assert [r.test for r in rows] == ["A", "B", "C"]
        assert [r.carrier for r in rows] == ["central"] * 3
        assert rows[0].statistic == direct.mmd_squared
        assert rows[0].p_value == min(1.0, 2.0 * direct.p_value)
        assert (rows[0].n_events, rows[0].n_baselines) == (12, 48)
        assert (rows[2].statistic, rows[2].p_value) == (0.6, 0.6)
        assert rows[2].reading.startswith("does not reject where the headline does")

    def test_where_the_period_pair_is_smaller_the_period_rule_carries_each_row(self) -> None:
        arm = _contrast("error_list", seed=4)
        period = _period(0.004, test_b_p=0.03)
        rows = rp.arm_rows_two_rules(
            arm,
            period,
            CONFIG,
            headline_p={"A": 0.5, "B": 0.5, "C": 0.5},
            test_c=(0.6, 0.3, 0.7, 0.002),
        )
        assert [r.carrier for r in rows] == ["period"] * 3
        assert (rows[0].statistic, rows[0].p_value) == (3e-6, 0.008)
        assert (rows[0].n_events, rows[0].n_baselines) == (7, 35)
        assert (rows[1].statistic, rows[1].p_value) == (3e-6, 0.03)
        assert (rows[2].statistic, rows[2].p_value) == (0.7, 0.004)
        assert rows[0].reading.startswith("rejects where the headline does not")

    def test_test_b_reads_the_registered_family_wise_control_on_the_period_rule(self) -> None:
        from dataclasses import replace

        rows = rp.arm_rows_two_rules(
            _contrast("error_list", seed=4),
            _period(0.004, test_b_p=0.03),
            replace(CONFIG, test_b_family_wise="bonferroni"),
            headline_p={"A": 0.5, "B": 0.5, "C": 0.5},
        )
        assert rows[1].p_value == pytest.approx(0.05)
        assert [r.test for r in rows] == ["A", "B"]

    @pytest.mark.parametrize(
        ("arm_p", "headline_p", "start"),
        [
            (0.01, 0.5, "rejects where the headline does not"),
            (0.5, 0.01, "does not reject where the headline does"),
            (0.01, 0.01, "agrees"),
            (0.5, 0.5, "agrees"),
        ],
    )
    def test_section_8s_reading(self, arm_p: float, headline_p: float, start: str) -> None:
        assert rp._reading(arm_p, headline_p).startswith(start)

    def test_the_primary_or_another_t_is_not_an_arm(self) -> None:
        with pytest.raises(ValueError):
            rp.arm_rows_two_rules(
                _contrast(), _period(1.0), CONFIG, headline_p={"A": 0.1, "B": 0.1, "C": 0.1}
            )


#: Ten events, each with the active-egg count set here, and their strata cut by hand from §8's
#: text, "[4, 15), [15, 40) and 40 or more ... fewer than 4 ... enter no stratum": 2 and 3 enter
#: none; 4, 14, 13 and 5 are [4, 15); 15, 39 and 16 are [15, 40); 40 alone is 40 or more.
STRATA_EGGS = {0: 2, 1: 3, 2: 4, 3: 14, 4: 15, 5: 39, 6: 40, 7: 13, 8: 16, 9: 5}
BY_HAND = {"[4, 15)": (2, 3, 7, 9), "[15, 40)": (4, 5, 8), ">= 40": (6,), "under 4": (0, 1)}


def _owned(contrast: ContrastFeatures, baseline_owners: tuple[int, ...]) -> ContrastFeatures:
    """``contrast`` with its baselines' owners replaced, the rows kept."""
    from dataclasses import replace

    return replace(contrast, baseline_event_ids=baseline_owners)


class TestTheActiveEggStrata:
    """§8's active-egg strata (amendment 2026-10-08, fourth entry). Oracles: each event's count is
    set here and its stratum cut by hand from §8's text (:data:`BY_HAND`); each stratum's Test A is
    ``run_test_a_on_features`` on the stratum's own event rows and the rows of the baselines
    matched to them, on the seed ``SeedSequence(root_seed, (7401, k))`` derived here."""

    @staticmethod
    def _direct(contrast: ContrastFeatures, events: tuple[int, ...], k: int) -> tuple[Any, int]:
        ev = [i for i, e in enumerate(contrast.event_ids) if e in events]
        bl = [i for i, e in enumerate(contrast.baseline_event_ids) if e in events]
        sequence = np.random.SeedSequence(CONFIG.root_seed, spawn_key=(7_401, k))
        result = run_test_a_on_features(
            contrast.events[ev, :DIM5],
            contrast.baselines[bl, :DIM5],
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=int(sequence.generate_state(1, dtype=np.uint32)[0]),
            exploratory_reason="unit test",
        )
        return result, len(bl)

    def _strata(self) -> rp.ActiveEggStrata:
        return rp.active_egg_strata(
            _contrast(n_e=10, seed=5), CONFIG, active_eggs=STRATA_EGGS, headline_p=0.2
        )

    def test_each_event_is_in_the_stratum_its_own_count_gives(self) -> None:
        strata = self._strata()
        assert [s.label for s in strata.strata] == [
            "active eggs [4, 15)",
            "active eggs [15, 40)",
            "active eggs >= 40",
        ]
        assert [s.event_ids for s in strata.strata] == [
            BY_HAND["[4, 15)"],
            BY_HAND["[15, 40)"],
            BY_HAND[">= 40"],
        ]
        assert strata.below_4 == BY_HAND["under 4"]
        assert strata.active_eggs == tuple(STRATA_EGGS.items())
        assert (strata.rule, strata.tau, strata.headline_p) == ("central", 3, 0.2)

    def test_each_stratum_run_is_test_a_on_its_events_and_their_own_baselines(self) -> None:
        contrast = _contrast(n_e=10, seed=5)
        strata = self._strata()
        for k, key in enumerate(("[4, 15)", "[15, 40)")):
            stratum = strata.strata[k]
            direct, n_baselines = self._direct(contrast, BY_HAND[key], k)
            # Four baselines an event in the fixture: they travel with their events.
            assert n_baselines == 4 * len(BY_HAND[key]) == stratum.n_baselines
            assert (stratum.statistic, stratum.p_value) == (direct.mmd_squared, direct.p_value)
            assert stratum.spawn_key == (7_401, k)
            assert stratum.not_run is None

    def test_each_stratum_draws_its_own_stream(self) -> None:
        """Two strata holding the same rows draw different permutations: a stream shared by count
        (the harness rule, ``SeedSequence([RNG_SEED, n_e, n_b])``) would give them one p."""
        from dataclasses import replace

        contrast = _contrast(n_e=4, seed=6)
        twin = replace(
            contrast,
            events=np.vstack([contrast.events[:2], contrast.events[:2]]),
            baselines=np.vstack([contrast.baselines[:8], contrast.baselines[:8]]),
        )
        strata = rp.active_egg_strata(
            twin, CONFIG, active_eggs={0: 5, 1: 6, 2: 20, 3: 21}, headline_p=0.2
        )
        first, second = strata.strata[0], strata.strata[1]
        assert first.statistic == second.statistic
        assert first.p_value != second.p_value
        assert rp.STRATA_STREAM not in (6_301, 7_101, 7_201, 7_301, 7_601, 7_801)

    def test_a_stratum_of_one_event_is_not_run_and_says_why(self) -> None:
        alone = self._strata().strata[2]
        assert alone.event_ids == BY_HAND[">= 40"]
        assert (alone.statistic, alone.p_value) == (None, None)
        assert alone.not_run == rp.STRATUM_TOO_FEW
        assert alone.n_baselines == 4

    def test_two_events_with_one_baseline_between_them_are_not_run(self) -> None:
        """The unbiased MMD² needs two of each. Events 1 and 2 ([15, 40)) own one baseline
        between them; events 0 and 3 ([4, 15)) own three."""
        contrast = _owned(_contrast(n_e=4, per=1, seed=7), (1, 3, 3, 3))
        strata = rp.active_egg_strata(
            contrast, CONFIG, active_eggs={0: 5, 1: 20, 2: 20, 3: 6}, headline_p=0.2
        )
        short = strata.strata[1]
        assert (short.event_ids, short.n_baselines) == ((1, 2), 1)
        assert (short.statistic, short.p_value, short.not_run) == (None, None, rp.STRATUM_TOO_FEW)
        assert (strata.strata[0].n_baselines, strata.strata[0].not_run) == (3, None)

    def test_an_empty_stratum_is_not_run_with_its_count(self) -> None:
        contrast = _contrast(n_e=6, seed=8)
        eggs = dict.fromkeys(contrast.event_ids, 20)
        strata = rp.active_egg_strata(contrast, CONFIG, active_eggs=eggs, headline_p=0.2)
        assert [s.not_run for s in strata.strata] == [rp.STRATUM_EMPTY, None, rp.STRATUM_EMPTY]
        assert [(len(s.event_ids), s.n_baselines) for s in strata.strata] == [
            (0, 0),
            (6, 24),
            (0, 0),
        ]
        assert strata.below_4 == ()

    def test_the_rows_are_the_strata_run_read_beside_the_headline(self) -> None:
        strata = self._strata()
        rows = strata.rows()
        assert [r.arm for r in rows] == ["active eggs [4, 15)", "active eggs [15, 40)"]
        for row, stratum in zip(rows, strata.strata, strict=False):
            assert (row.statistic, row.p_value) == (stratum.statistic, stratum.p_value)
            assert (row.n_events, row.n_baselines) == (
                len(stratum.event_ids),
                stratum.n_baselines,
            )
            assert (row.test, row.headline_p, row.carrier) == ("A", 0.2, "central")
            assert row.reading == rp.arms_reading(row.p_value, 0.2)
        assert rp.ArmsTable(tuple(rows)).count == 2

    def test_the_record_carries_every_stratum_and_the_count_under_4(self) -> None:
        strata = self._strata()
        record: dict[str, Any] = strata.record()
        assert (record["rule"], record["T_seconds"], record["depth"]) == ("central", 900, 5)
        assert (record["kernel"], record["tau"], record["n_events"]) == ("linear", 3, 10)
        assert record["events"] == [{"event": e, "active_eggs": n} for e, n in STRATA_EGGS.items()]
        assert record["below_4"] == {"n_events": 2, "event_ids": [0, 1]}
        assert record["headline_p"] == 0.2
        by_label = {s["label"]: s for s in record["strata"]}
        top = by_label["active eggs >= 40"]
        assert (top["lower"], top["upper"], top["event_ids"], top["n_events"]) == (40, None, [6], 1)
        assert (top["statistic"], top["p_value"], top["not_run"]) == (
            None,
            None,
            rp.STRATUM_TOO_FEW,
        )
        low = by_label["active eggs [4, 15)"]
        assert (low["lower"], low["upper"], low["n_events"], low["n_baselines"]) == (4, 15, 4, 16)
        assert low["event_ids"] == list(BY_HAND["[4, 15)"])
        assert (low["statistic"], low["p_value"], low["not_run"]) == (
            strata.strata[0].statistic,
            strata.strata[0].p_value,
            None,
        )
        assert low["spawn_key"] == [7_401, 0]
        assert by_label["active eggs [15, 40)"]["spawn_key"] == [7_401, 1]
        assert sum(s["n_events"] for s in record["strata"]) + 2 == record["n_events"]

    def test_another_contrast_or_an_uncounted_event_is_refused(self) -> None:
        from dataclasses import replace

        for contrast in (
            _contrast("out_of_bound_excluded", n_e=10),
            replace(_contrast(n_e=10), duration_seconds=300),
        ):
            with pytest.raises(ValueError):
                rp.active_egg_strata(contrast, CONFIG, active_eggs=STRATA_EGGS, headline_p=0.2)
        with pytest.raises(ValueError):
            rp.active_egg_strata(_contrast(n_e=10), CONFIG, active_eggs={0: 10}, headline_p=0.2)


def test_the_exclusion_report_counts_what_it_names() -> None:
    t0 = datetime(2005, 3, 1, 12, tzinfo=timezone.utc)

    def planned(event: int, sub: bool) -> PlannedWindow:
        return PlannedWindow(event, 900, t0 + timedelta(days=event), "main", sub, False)

    def matched(n: int, cap: int, cap_wo: int, cap_ws: int) -> MatchedWindow:
        """``n`` baselines; the pool's capacities with every criterion, without 5 and without 6.
        Every candidate count is 121, ten or more, which the reading before item 20 (a) flagged."""
        baselines = tuple(t0 - timedelta(days=i + 1) for i in range(n))
        return MatchedWindow(
            t0,
            900,
            3,
            baselines,
            121,
            121,
            121,
            pool_capacity=cap,
            pool_capacity_without_coverage=cap_wo,
            pool_capacity_without_share=cap_ws,
        )

    pairs = [
        (planned(1, True), matched(10, 40, 40, 40)),
        (planned(2, False), matched(7, 7, 30, 7)),
        (planned(3, False), matched(6, 6, 6, 6)),
        (planned(6, False), matched(5, 5, 5, 25)),
        (planned(7, False), matched(8, 12, 12, 12)),
        (planned(10, False), matched(9, 11, 11, 11)),
        (planned(11, False), matched(3, 10, 10, 10)),
        (planned(12, False), matched(4, 4, 15, 4)),
    ]
    admission = SimpleNamespace(
        excluded=(
            SimpleNamespace(
                event_id=9, duration_seconds=900, tau=15, rule="no_complete_subpath", detail="d"
            ),
        ),
        null_stratum=(planned(8, False),),
    )
    plan_ex = [SimpleNamespace(event=5, duration_seconds=None, rule="reads_two_sets", detail="d")]
    report: dict[str, Any] = rp.exclusion_report(
        plan_ex,  # type: ignore[arg-type]
        [admission],  # type: ignore[list-item]
        pairs,
        [(planned(4, False), 3)],
        [(planned(8, False), 3)],
    )
    assert [e["event"] for e in report["excluded"]] == [5, 9, 4, 8]
    assert report["excluded"][2]["rule"] == "no_matched_baseline"
    assert report["null_stratum_events"] == [8]
    # The stratum's window no candidate matched (round 12, I2): listed by registry id under §4.5's
    # rule, at its T and τ_s, beside the stratum's ids.
    stratum = report["excluded"][3]
    assert (stratum["event"], stratum["duration_seconds"], stratum["tau"], stratum["rule"]) == (
        8,
        900,
        3,
        "no_matched_baseline",
    )
    assert (report["sub_duration_count"], report["short_matches"]) == (1, 7)
    # Each short event by its registry id, with what it drew (amendment 2026-12-08, ninth entry) and
    # why, read from the capacities (item 20 (a)); event 1 drew ten, and event 4, which drew none,
    # is excluded above, not short.

    def entry(
        event: int, drawn: int, c5: bool, c6: bool, order: bool, caps: tuple[int, ...]
    ) -> Any:
        return {
            "event": event,
            "baselines": drawn,
            "because_of_criterion_5": c5,
            "because_of_criterion_6": c6,
            "by_draw_order": order,
            "pool_capacity": caps[0],
            "pool_capacity_without_criterion_5": caps[1],
            "pool_capacity_without_criterion_6": caps[2],
        }

    assert report["short_match_events"] == [
        entry(2, 7, True, False, False, (7, 30, 7)),  # room for thirty without criterion 5
        entry(3, 6, False, False, False, (6, 6, 6)),  # short on the other criteria
        entry(6, 5, False, True, False, (5, 5, 25)),  # room for 25 without criterion 6
        entry(7, 8, False, False, True, (12, 12, 12)),  # room for twelve; the draw found eight
        entry(10, 9, False, False, True, (11, 11, 11)),
        entry(11, 3, False, False, True, (10, 10, 10)),  # room for exactly ten
        entry(12, 4, True, False, False, (4, 15, 4)),
    ]
    # Three counts, each a different number, so none can stand in for another.
    assert report["short_because_of_criterion_5"] == 2  # events 2 and 12
    assert report["short_because_of_criterion_6"] == 1  # event 6
    assert report["short_by_draw_order"] == 3  # events 7, 10 and 11


def test_the_exclusion_report_refuses_a_short_window_with_no_capacities() -> None:
    """A short window built without the pool's capacities cannot say why it is short, and the
    report refuses it rather than read a cause from the candidate counts."""
    t0 = datetime(2005, 3, 1, 12, tzinfo=timezone.utc)
    planned = PlannedWindow(1, 900, t0, "main", False, False)
    short = MatchedWindow(t0, 900, 3, (t0 - timedelta(days=1),), 40, 40, 40)
    with pytest.raises(ValueError):
        rp.exclusion_report([], [], [(planned, short)])


def test_the_echo_reports_its_left_out_windows() -> None:
    contrast = _contrast(seed=6)
    report = rp.echo_report(contrast, CONFIG)
    assert report["left_out"] == {"events": 2, "baselines": 3}
    direct = run_test_a_on_features(
        contrast.echo_events[:, :DIM5],
        contrast.echo_baselines[:, :DIM5],
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )
    assert report["test_a"] == {"statistic": direct.mmd_squared, "p_value": direct.p_value}


def _test_d_result(**fields: Any) -> SimpleNamespace:
    """A Test D result over five event windows: the fields ``robustness_curve`` reads."""

    def a(t: int, m: float, p: float) -> SimpleNamespace:
        return SimpleNamespace(T_seconds=t, mmd_squared=m, p_value=p)

    base = {
        "unperturbed_result": a(900, 1e-3, 0.001),
        "perturbation_results": {
            "start+60s": a(900, 9e-4, 0.002),
            "duration*0.5": a(450, 5e-4, 0.03),
        },
        "band_consistency": {"start+60s": True, "duration*0.5": False},
        "n_event_windows": 5,
        "excluded_events": {
            "start+60s": {},
            "duration*0.5": {4: "null_fraction", 1: "no_baseline_match"},
        },
        "baseline_counts": {
            "start+60s": {0: 10, 1: 9, 2: 10, 3: 4, 4: 10},
            "duration*0.5": {0: 10, 1: 0, 2: 7, 3: 10},
        },
    }
    return SimpleNamespace(**{**base, **fields})


#: The registry ids of the five windows, in Test D's order: no id is its own position.
EVENT_IDS = (31, 7, 112, 45, 9)


def test_the_robustness_curve_reads_every_perturbation() -> None:
    """Oracle: :data:`EVENT_IDS` read by position, so position 4 is event 9 and position 1 is
    event 7. Until round 1 (invariants I3) the row read ``{"4": "null_fraction"}``, event 4's key
    for another event's exclusion, and wrote no counts (§6.4: "the excluded events, each with the
    rule that excluded it, and each perturbed window's matched-baseline count")."""
    curve = rp.robustness_curve(_test_d_result(), EVENT_IDS)  # type: ignore[arg-type]
    assert [r["perturbation"] for r in curve] == ["registered", "start+60s", "duration*0.5"]
    assert curve[2] == {
        "perturbation": "duration*0.5",
        "T_seconds": 450,
        "mmd_squared": 5e-4,
        "p_value": 0.03,
        "decides": False,
        "same_band": False,
        "excluded": {"7": "no_baseline_match", "9": "null_fraction"},
        "baseline_counts": {"31": 10, "7": 0, "112": 7, "45": 10},
    }
    assert curve[1]["excluded"] == {}
    assert curve[1]["baseline_counts"] == {"31": 10, "7": 9, "112": 10, "45": 4, "9": 10}
    # The registered row matches nothing of its own: the headline's exclusions are the record's.
    assert (curve[0]["excluded"], curve[0]["baseline_counts"]) == ({}, {})
    # §6.4's criterion reads the four smallest perturbations (amendment 2026-11-18): the curve
    # marks them, and neither the registered row nor a larger perturbation.
    assert [r["decides"] for r in curve] == [False, True, False]


@pytest.mark.parametrize(
    "ids",
    [EVENT_IDS[:4], (*EVENT_IDS, 3), (31, 7, 112, 7, 9)],
    ids=["one_short", "one_over", "a_repeated_id"],
)
def test_the_curve_refuses_ids_that_do_not_name_each_window_once(ids: tuple[int, ...]) -> None:
    """An id list not one distinct id a window would key an exclusion or a count to the wrong
    event, or two events to one key."""
    with pytest.raises(ValueError):
        rp.robustness_curve(_test_d_result(), ids)  # type: ignore[arg-type]


def test_the_curve_refuses_a_position_past_its_windows() -> None:
    result = _test_d_result(excluded_events={"start+60s": {5: "null_fraction"}})
    with pytest.raises(ValueError):
        rp.robustness_curve(result, EVENT_IDS)  # type: ignore[arg-type]


def test_the_null_stratum_reads_test_a_against_its_own_baselines() -> None:
    stratum = _contrast(seed=7, n_e=3)
    report = rp.null_stratum_report(stratum, CONFIG)
    direct = run_test_a_on_features(
        stratum.events[:, :DIM5],
        stratum.baselines[:, :DIM5],
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )
    assert report == {
        "events": [0, 1, 2],
        "n_baselines": 12,
        "test_a": {"statistic": direct.mmd_squared, "p_value": direct.p_value},
    }
    assert rp.null_stratum_report(_contrast(seed=7, n_e=1), CONFIG)["test_a"] is None
