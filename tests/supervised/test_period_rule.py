"""§5.3's second window rule: tiles, shadows, the kept positions, the statistic and its readings.

Oracles, by part:

- **Tiles**: §5.3's centring worked by hand on inclusive registry ends, for windows longer than,
  equal to and shorter than a tile.
- **Shadows**: tiles placed by hand against the main set's ends, a registered window and a missing
  day, each on both sides of its boundary; events built so their admissible weeks are known.
- **Kept positions**: cells built to pass or fail §4.2's bar and §5.1's sub-path by construction.
- **The statistic**: with every event's tiles equal, production's own unbiased linear MMD²
  (:func:`gcpsig.mmd.linear_mmd_squared`) over the stacked tiles; with them unequal, the weighted
  estimator written out pair by pair; a permuted row against the observed statistic of the same
  block with its schedules relabelled by hand.
- **The readings**: effects planted on one half's coordinates, so the half that must carry is known;
  the pair and the combination worked by hand, ties included.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.eventset.index import WindowCells
from gcpsig.eventset.matching import Occupancy
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.features import N_CHANNELS, sign_flip_odd_mask
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised import period_rule as pr

DEPTH = 3
DIM = sum(N_CHANNELS**n for n in range(1, DEPTH + 1))
GROUPS = pr.feature_groups(DEPTH)
WEEK = timedelta(weeks=1)
REASON = "unit test of the period rule"


def _t(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _s(t: datetime) -> int:
    return int(t.timestamp())


# ---------------------------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------------------------


def test_an_hour_inclusive_of_its_end_holds_four_tiles_from_its_start() -> None:
    start = _t("2006-03-01T10:00:00")
    got = pr.schedule_tile_starts([(start, _t("2006-03-01T10:59:59"))])
    assert got == tuple(start + timedelta(seconds=900 * i) for i in range(4))


def test_a_longer_window_centres_its_whole_tiles() -> None:
    """3,900 s (10:00:00 to 11:04:59): four tiles from ⌊3,900/2⌋ − ⌊3,600/2⌋ = 150 s in."""
    got = pr.schedule_tile_starts([(_t("2006-03-01T10:00:00"), _t("2006-03-01T11:04:59"))])
    assert got[0] == _t("2006-03-01T10:02:30") and len(got) == 4


def test_a_short_window_holds_one_tile_reaching_past_it() -> None:
    """600 s: one tile from 300 − 450 = −150 s."""
    got = pr.schedule_tile_starts([(_t("2006-03-01T10:00:00"), _t("2006-03-01T10:09:59"))])
    assert got == (_t("2006-03-01T09:57:30"),)


def test_a_schedule_takes_its_windows_in_start_order() -> None:
    late = (_t("2006-03-02T10:00:00"), _t("2006-03-02T10:14:59"))
    early = (_t("2006-03-01T10:00:00"), _t("2006-03-01T10:14:59"))
    assert pr.schedule_tile_starts([late, early]) == (early[0], late[0])


@pytest.mark.parametrize(
    "windows",
    [
        [],
        [(_t("2006-03-01T10:00:00"), _t("2006-03-01T09:00:00"))],
        [(datetime(2006, 3, 1, 10), datetime(2006, 3, 1, 11))],
    ],
)
def test_a_schedule_without_a_proper_window_is_refused(
    windows: list[tuple[datetime, datetime]],
) -> None:
    with pytest.raises(ValueError):
        pr.schedule_tile_starts(windows)


# ---------------------------------------------------------------------------------------------
# Shadows
# ---------------------------------------------------------------------------------------------


class _AllDays:
    def __contains__(self, item: object) -> bool:
        return True


ALL = _AllDays()


def test_candidate_weeks_run_nearest_first_the_earlier_first() -> None:
    assert pr.candidate_weeks(2) == (-1, 1, -2, 2)
    assert len(pr.candidate_weeks()) == 12


def test_a_tile_must_read_only_main_set_days() -> None:
    free = Occupancy()
    assert pr.tile_admissible(_t("2000-01-01T00:00:00"), occupancy=free, held_days=ALL)
    assert not pr.tile_admissible(_t("1999-12-31T23:59:59"), occupancy=free, held_days=ALL)
    assert pr.tile_admissible(_t("2015-12-31T23:45:00"), occupancy=free, held_days=ALL)
    assert not pr.tile_admissible(_t("2015-12-31T23:45:01"), occupancy=free, held_days=ALL)


def test_a_tile_must_share_no_second_with_registered_time() -> None:
    t = _t("2006-03-01T10:00:00")
    occupied = Occupancy([(_s(t), _s(t) + 3_600)])
    assert not pr.tile_admissible(t + timedelta(seconds=3_599), occupancy=occupied, held_days=ALL)
    assert pr.tile_admissible(t + timedelta(seconds=3_600), occupancy=occupied, held_days=ALL)
    assert pr.tile_admissible(t - timedelta(seconds=900), occupancy=occupied, held_days=ALL)
    assert not pr.tile_admissible(t - timedelta(seconds=899), occupancy=occupied, held_days=ALL)


def test_a_tile_must_read_only_days_the_archive_holds() -> None:
    held = {date(2008, 7, 18), date(2008, 7, 20)}
    free = Occupancy()
    assert pr.tile_admissible(_t("2008-07-18T23:45:00"), occupancy=free, held_days=held)
    assert not pr.tile_admissible(_t("2008-07-18T23:45:01"), occupancy=free, held_days=held)
    assert pr.tile_admissible(_t("2008-07-20T00:00:00"), occupancy=free, held_days=held)


def test_an_event_at_the_main_sets_start_takes_its_five_later_weeks() -> None:
    start = _t("2000-01-03T12:00:00")
    tiles = pr.schedule_tile_starts([(start, start + timedelta(seconds=3_599))])
    free = Occupancy([(_s(start), _s(start) + 3_600)])
    assert pr.shadow_weeks(tiles, occupancy=free, held_days=ALL) == (1, 2, 3, 4, 5)


def test_another_event_a_week_later_moves_the_choice_on() -> None:
    start = _t("2006-03-01T10:00:00")
    tiles = pr.schedule_tile_starts([(start, start + timedelta(seconds=899))])
    other = start + WEEK + timedelta(seconds=600)
    occupied = Occupancy([(_s(start), _s(start) + 900), (_s(other), _s(other) + 60)])
    assert pr.shadow_weeks(tiles, occupancy=occupied, held_days=ALL) == (-1, -2, 2, -3, 3)


def test_an_event_with_four_admissible_weeks_leaves_the_rule() -> None:
    start = _t("2006-03-01T10:00:00")
    tiles = pr.schedule_tile_starts([(start, start + timedelta(seconds=899))])
    blocked = [start + k * WEEK for k in (-6, -5, -4, -3, 3, 4, 5, 6)]
    occupied = Occupancy([(_s(b), _s(b) + 900) for b in (start, *blocked)])
    assert pr.admissible_weeks(tiles, occupancy=occupied, held_days=ALL) == (-1, 1, -2, 2)
    assert pr.shadow_weeks(tiles, occupancy=occupied, held_days=ALL) is None


def test_a_weekly_event_admits_no_week_within_six() -> None:
    """Event #223's shape: the same hour on seven Saturdays."""
    start = _t("2006-07-29T12:30:00")
    windows = [(start + k * WEEK, start + k * WEEK + timedelta(seconds=3_599)) for k in range(7)]
    occupied = Occupancy([(_s(a), _s(b) + 1) for a, b in windows])
    tiles = pr.schedule_tile_starts(windows)
    assert pr.admissible_weeks(tiles, occupancy=occupied, held_days=ALL) == ()
    assert pr.shadow_weeks(tiles, occupancy=occupied, held_days=ALL) is None


# ---------------------------------------------------------------------------------------------
# Kept positions
# ---------------------------------------------------------------------------------------------


def _cells(*, valid_share: float = 1.0, reported: bool = True) -> WindowCells:
    eggs = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
    return WindowCells(
        duration_seconds=900,
        active_egg_ids=eggs,
        valid_cells=round(900 * len(eggs) * valid_share),
        reported=np.full(900, reported, dtype=bool),
    )


def test_a_position_one_shadow_fails_leaves_the_whole_block() -> None:
    good, over_bar, no_subpath = _cells(), _cells(valid_share=0.6), _cells(reported=False)
    block = [[good, good, good] for _ in range(6)]
    block[3][1] = over_bar
    block[5][2] = no_subpath
    assert pr.kept_positions(block, tau=3).tolist() == [True, False, False]


def test_a_tile_at_the_null_bar_passes_and_one_past_it_does_not() -> None:
    """§4.2: more than 30% null fails, so exactly 70% valid passes."""
    assert pr.tile_passes(_cells(valid_share=0.7), tau=3)
    assert not pr.tile_passes(_cells(valid_share=0.69), tau=3)


def test_a_block_that_is_not_six_schedules_of_one_length_is_refused() -> None:
    with pytest.raises(ValueError):
        pr.kept_positions([[_cells()]] * 5, tau=3)
    with pytest.raises(ValueError):
        pr.kept_positions([[_cells()]] * 5 + [[_cells(), _cells()]], tau=3)


# ---------------------------------------------------------------------------------------------
# The groups and the statistic
# ---------------------------------------------------------------------------------------------


def test_the_groups_are_each_levels_two_halves_and_cover_every_coordinate_once() -> None:
    odd = sign_flip_odd_mask(depth=DEPTH, n_channels=N_CHANNELS)
    flat = np.concatenate(GROUPS)
    assert sorted(flat.tolist()) == list(range(DIM))
    for n, (first, end) in enumerate(_level_offsets(N_CHANNELS, DEPTH)):
        keep, flip = GROUPS[2 * n], GROUPS[2 * n + 1]
        assert set(keep.tolist()) | set(flip.tolist()) == set(range(first, end))
        assert not odd[keep].any() and odd[flip].all()


def _blocks(tiles: list[int], rng: np.random.Generator) -> list[npt.NDArray[np.float64]]:
    return [rng.standard_normal((6, n, DIM)) for n in tiles]


def _whole(block: pr.BlockSums, choices: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
    return np.asarray(pr.group_statistics(block, GROUPS, choices).sum(axis=1), dtype=np.float64)


def test_with_equal_tiles_the_statistic_is_the_unbiased_linear_mmd_over_the_stacked_tiles() -> None:
    rng = np.random.default_rng(1)
    feats = _blocks([3, 3, 3, 3], rng)
    x = np.concatenate([f[0] for f in feats])
    y = np.concatenate([f[j] for f in feats for j in range(1, 6)])
    got = _whole(pr.block_sums(feats, GROUPS), np.zeros((1, 4), dtype=np.int64))[0]
    assert got == pytest.approx(linear_mmd_squared(x, y), rel=1e-10)


def _weighted_by_pairs(x: list[npt.NDArray[np.float64]], y: list[npt.NDArray[np.float64]]) -> float:
    """The weighted estimator pair by pair: a tile of an event with n tiles weighs n ** −½."""

    def sample(
        blocks: list[npt.NDArray[np.float64]],
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        rows = np.concatenate(blocks)
        w = np.concatenate([np.full(len(b), len(b) ** -0.5) for b in blocks])
        return rows, w / w.sum()

    xs, a = sample(x)
    ys, b = sample(y)

    def within(rows: npt.NDArray[np.float64], wts: npt.NDArray[np.float64]) -> float:
        total = 0.0
        for i in range(len(rows)):
            for j in range(len(rows)):
                if i != j:
                    total += float(wts[i] * wts[j]) * float(rows[i] @ rows[j])
        return total / (1.0 - float(wts @ wts))

    cross = sum(
        float(a[i] * b[j]) * float(xs[i] @ ys[j]) for i in range(len(xs)) for j in range(len(ys))
    )
    return within(xs, a) + within(ys, b) - 2.0 * cross


def test_with_unequal_tiles_the_statistic_is_the_weighted_estimator_pair_by_pair() -> None:
    rng = np.random.default_rng(2)
    feats = _blocks([1, 2, 4], rng)
    x = [f[0] for f in feats]
    y = [f[j] for f in feats for j in range(1, 6)]
    got = _whole(pr.block_sums(feats, GROUPS), np.zeros((1, 3), dtype=np.int64))[0]
    assert got == pytest.approx(_weighted_by_pairs(x, y), rel=1e-10)


def test_a_permuted_row_is_the_statistic_of_the_relabelled_blocks() -> None:
    rng = np.random.default_rng(3)
    feats = _blocks([1, 2, 4, 3], rng)
    choice = np.asarray([[2, 0, 5, 1]], dtype=np.int64)
    relabelled = []
    for f, j in zip(feats, choice[0], strict=True):
        order = [int(j), *(i for i in range(6) if i != j)]
        relabelled.append(f[order])
    permuted = pr.group_statistics(pr.block_sums(feats, GROUPS), GROUPS, choice)[0]
    direct = pr.group_statistics(
        pr.block_sums(relabelled, GROUPS), GROUPS, np.zeros((1, 4), dtype=np.int64)
    )[0]
    np.testing.assert_allclose(permuted, direct, rtol=1e-10, atol=1e-14)


def test_the_halves_add_to_the_statistic_on_every_coordinate() -> None:
    rng = np.random.default_rng(4)
    feats = _blocks([2, 3, 1], rng)
    whole_group = (np.arange(DIM, dtype=np.intp),)
    by_groups = _whole(pr.block_sums(feats, GROUPS), np.zeros((1, 3), dtype=np.int64))[0]
    one = pr.group_statistics(
        pr.block_sums(feats, whole_group), whole_group, np.zeros((1, 3), dtype=np.int64)
    )[0, 0]
    assert by_groups == pytest.approx(one, rel=1e-10)


def test_block_sums_refuses_blocks_that_are_not_six_schedules_of_one_width() -> None:
    rng = np.random.default_rng(5)
    with pytest.raises(ValueError):
        pr.block_sums([rng.standard_normal((5, 2, DIM))], GROUPS)
    with pytest.raises(ValueError):
        pr.block_sums(
            [rng.standard_normal((6, 2, DIM)), rng.standard_normal((6, 2, DIM - 1))], GROUPS
        )
    with pytest.raises(ValueError):
        pr.block_sums([], GROUPS)


def test_a_choice_naming_no_schedule_is_refused() -> None:
    block = pr.block_sums(_blocks([1, 1], np.random.default_rng(6)), GROUPS)
    with pytest.raises(ValueError):
        pr.group_statistics(block, GROUPS, np.asarray([[0, 6]], dtype=np.int64))


# ---------------------------------------------------------------------------------------------
# The readings
# ---------------------------------------------------------------------------------------------


def _planted(half: str, size: float, seed: int, n_blocks: int = 40) -> pr.BlockSums:
    """Events whose features are shifted on one half's coordinates only."""
    rng = np.random.default_rng(seed)
    odd = sign_flip_odd_mask(depth=DEPTH, n_channels=N_CHANNELS)
    shift = np.where(odd, 1.0, 0.0) if half == "flip" else np.where(odd, 0.0, 1.0)
    feats = _blocks([int(n) for n in rng.integers(1, 5, size=n_blocks)], rng)
    for f in feats:
        f[0] += size * shift
    return pr.block_sums(feats, GROUPS)


@pytest.mark.parametrize("half", ["keep", "flip"])
def test_an_effect_on_one_halfs_coordinates_is_carried_by_that_half(half: str) -> None:
    result = pr.run_period_test(
        _planted(half, 0.8, seed=7),
        depth=DEPTH,
        n_permutations=199,
        seed=11,
        exploratory_reason=REASON,
    )
    assert result.carrying_half == half
    carried, other = (
        (result.p_keep, result.p_flip) if half == "keep" else (result.p_flip, result.p_keep)
    )
    assert carried == pytest.approx(1 / 200) and other > 0.05
    assert result.p_pair == pytest.approx(2 / 200)
    assert result.carrying_statistic == (
        result.statistic_keep if half == "keep" else result.statistic_flip
    )
    assert result.interval[0] > 0.0


def test_the_result_reads_its_halves_whole_and_levels_off_one_set_of_permutations() -> None:
    block = _planted("keep", 0.0, seed=8)
    result = pr.run_period_test(
        block, depth=DEPTH, n_permutations=199, seed=12, exploratory_reason=REASON
    )
    rng = np.random.default_rng(12)
    observed = pr.group_statistics(block, GROUPS, np.zeros((1, 40), dtype=np.int64))[0]
    permuted = pr.group_statistics(block, GROUPS, pr.draw_choices(40, 199, rng))
    keep = permuted[:, 0::2].sum(axis=1)
    assert result.statistic_keep == pytest.approx(observed[0::2].sum())
    assert result.p_keep == (1 + int(np.sum(keep >= observed[0::2].sum()))) / 200
    whole = permuted.sum(axis=1)
    assert result.p_whole == (1 + int(np.sum(whole >= observed.sum()))) / 200
    assert result.statistic_whole == pytest.approx(result.statistic_keep + result.statistic_flip)
    assert sum(result.level_statistics) == pytest.approx(result.statistic_whole)
    assert len(result.level_statistics) == DEPTH
    carried = keep if result.carrying_half == "keep" else permuted[:, 1::2].sum(axis=1)
    s = result.carrying_statistic
    lo, hi = np.percentile(carried, [2.5, 97.5])
    assert result.interval == pytest.approx((s - hi, s - lo))
    assert 0.0 < result.test_b_p <= 1.0


def test_without_a_seed_the_permutations_are_keyed_on_the_fixed_seed() -> None:
    block = _planted("keep", 0.0, seed=9)
    one = pr.run_period_test(block, depth=DEPTH, n_permutations=99, exploratory_reason=REASON)
    two = pr.run_period_test(block, depth=DEPTH, n_permutations=99, exploratory_reason=REASON)
    assert one == two


def test_fewer_than_the_registered_permutations_are_refused_without_a_reason() -> None:
    with pytest.raises(ProtocolViolationError):
        pr.run_period_test(_planted("keep", 0.0, seed=10), depth=DEPTH, n_permutations=199)


def test_features_of_another_depth_or_a_single_block_are_refused() -> None:
    with pytest.raises(ValueError):
        pr.run_period_test(
            _planted("keep", 0.0, seed=10),
            depth=DEPTH + 1,
            n_permutations=99,
            exploratory_reason=REASON,
        )
    with pytest.raises(ValueError):
        pr.run_period_test(
            _planted("keep", 0.0, seed=10, n_blocks=1),
            depth=DEPTH,
            n_permutations=99,
            exploratory_reason=REASON,
        )


def test_the_pair_is_twice_the_smaller_half_and_keep_carries_a_tie() -> None:
    assert pr.pair_p(0.01, 0.2) == (0.02, "keep")
    assert pr.pair_p(0.2, 0.01) == (0.02, "flip")
    assert pr.pair_p(0.03, 0.03) == (0.06, "keep")
    assert pr.pair_p(0.7, 0.9) == (1.0, "keep")


def test_the_combination_is_twice_the_smaller_rule_and_central_carries_a_tie() -> None:
    assert pr.combined_p(0.002, 0.3) == (0.004, "central")
    assert pr.combined_p(0.3, 0.002) == (0.004, "period")
    assert pr.combined_p(0.004, 0.004) == (0.008, "central")
    assert pr.combined_p(0.6, 0.8) == (1.0, "central")


@pytest.mark.parametrize("bad", [0.0, -0.1, 1.01, float("nan")])
def test_a_p_outside_zero_one_is_refused(bad: float) -> None:
    with pytest.raises(ValueError):
        pr.pair_p(bad, 0.5)
    with pytest.raises(ValueError):
        pr.combined_p(0.5, bad)


def test_an_event_with_exactly_five_admissible_weeks_takes_them() -> None:
    start = _t("2006-03-01T10:00:00")
    tiles = pr.schedule_tile_starts([(start, start + timedelta(seconds=899))])
    blocked = [start + k * WEEK for k in (-6, -5, -4, 3, 4, 5, 6)]
    occupied = Occupancy([(_s(b), _s(b) + 900) for b in (start, *blocked)])
    assert pr.shadow_weeks(tiles, occupancy=occupied, held_days=ALL) == (-1, 1, -2, 2, -3)


def test_a_permutation_tying_the_observed_statistic_counts_against_it() -> None:
    """Every schedule of a block alike, one tile a block and integer features, so every weight is 1
    and every permutation computes the observed statistic from the same exact sums."""
    rng = np.random.default_rng(13)
    feats = []
    for _ in range(4):
        one = rng.integers(0, 3, size=(1, 1, DIM)).astype(np.float64)
        feats.append(np.repeat(one, 6, axis=0))
    result = pr.run_period_test(
        pr.block_sums(feats, GROUPS),
        depth=DEPTH,
        n_permutations=99,
        seed=1,
        exploratory_reason=REASON,
    )
    assert result.p_keep == 1.0 and result.p_flip == 1.0 and result.p_whole == 1.0


def test_test_b_reads_the_smallest_adjusted_level_p() -> None:
    from gcpsig.supervised.test_b import level_permutation_p_values

    block = _planted("keep", 0.3, seed=14)
    result = pr.run_period_test(
        block, depth=DEPTH, n_permutations=199, seed=15, exploratory_reason=REASON
    )
    observed = pr.group_statistics(block, GROUPS, np.zeros((1, 40), dtype=np.int64))[0]
    permuted = pr.group_statistics(
        block, GROUPS, pr.draw_choices(40, 199, np.random.default_rng(15))
    )
    _, adjusted = level_permutation_p_values(
        observed[0::2] + observed[1::2], permuted[:, 0::2] + permuted[:, 1::2]
    )
    assert result.test_b_p == min(adjusted.values())
    assert len(set(adjusted.values())) > 1


def test_a_non_finite_statistic_is_refused_rather_than_read_as_the_smallest_p() -> None:
    """As :func:`gcpsig.mmd.permutation_test` refuses one: NaN >= NaN is False for every draw."""
    feats = _blocks([1, 2, 1], np.random.default_rng(16))
    feats[1][0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        pr.run_period_test(
            pr.block_sums(feats, GROUPS),
            depth=DEPTH,
            n_permutations=99,
            seed=1,
            exploratory_reason=REASON,
        )


def test_reweighting_the_sums_is_summing_the_phi_weighted_features() -> None:
    """Oracle: production's ``phi_weight`` on each tile, then the sums."""
    from gcpsig.paths.features import phi_weight

    rng = np.random.default_rng(17)
    raw = _blocks([1, 3, 2], rng)
    weighted = [phi_weight(f.reshape(-1, DIM), c=0.5, depth=DEPTH).reshape(f.shape) for f in raw]
    direct = pr.block_sums(weighted, GROUPS)
    reweighted = pr.block_sums(raw, GROUPS).at_c(0.5, depth=DEPTH)
    np.testing.assert_allclose(reweighted.sums, direct.sums, rtol=1e-12)
    np.testing.assert_allclose(reweighted.squares, direct.squares, rtol=1e-12)
    assert reweighted.n_tiles.tolist() == [1, 3, 2]


def test_reweighting_refuses_a_bad_c_or_another_depth() -> None:
    block = pr.block_sums(_blocks([1, 2], np.random.default_rng(18)), GROUPS)
    with pytest.raises(ValueError):
        block.at_c(0.0, depth=DEPTH)
    with pytest.raises(ValueError):
        block.at_c(float("nan"), depth=DEPTH)
    with pytest.raises(ValueError):
        block.at_c(0.5, depth=DEPTH + 1)


def test_a_schedules_mean_is_its_tiles_mean() -> None:
    rng = np.random.default_rng(19)
    raw = _blocks([1, 3], rng)
    means = pr.block_sums(raw, GROUPS).schedule_means()
    for b, f in enumerate(raw):
        np.testing.assert_allclose(means[b], f.mean(axis=1), rtol=1e-12)


def test_the_family_wise_p_follows_the_registered_control() -> None:
    from gcpsig.supervised.test_b import bonferroni_level_p_values, level_permutation_p_values

    block = _planted("keep", 0.3, seed=20)
    result = pr.run_period_test(
        block, depth=DEPTH, n_permutations=199, seed=21, exploratory_reason=REASON
    )
    observed = pr.group_statistics(block, GROUPS, np.zeros((1, 40), dtype=np.int64))[0]
    permuted = pr.group_statistics(
        block, GROUPS, pr.draw_choices(40, 199, np.random.default_rng(21))
    )
    unadjusted, _ = level_permutation_p_values(
        observed[0::2] + observed[1::2], permuted[:, 0::2] + permuted[:, 1::2]
    )
    assert result.level_p_unadjusted == tuple(unadjusted[n] for n in range(1, DEPTH + 1))
    assert result.family_wise_p("max_statistic") == result.test_b_p
    assert result.family_wise_p("bonferroni") == min(bonferroni_level_p_values(unadjusted).values())
    with pytest.raises(ValueError):
        result.family_wise_p("holm")  # type: ignore[arg-type]


def test_the_tuning_sets_controls_admit_its_own_tiles_and_no_main_set_tile() -> None:
    """§6.8.1/§6.8.2 read the tuning set as §5.3 reads the main set (amendment 2026-11-26, 4th)."""
    free = Occupancy()
    tuning = _t("1999-12-31T23:45:00")
    assert pr.tile_admissible(tuning, occupancy=free, held_days=ALL, sample_set="tuning")
    assert not pr.tile_admissible(tuning, occupancy=free, held_days=ALL)
    assert not pr.tile_admissible(
        _t("1999-12-31T23:45:01"), occupancy=free, held_days=ALL, sample_set="tuning"
    )
    assert not pr.tile_admissible(
        _t("2000-01-01T00:00:00"), occupancy=free, held_days=ALL, sample_set="tuning"
    )
    starts = [_t("1999-06-02T12:00:00")]
    weeks = pr.shadow_weeks(starts, occupancy=free, held_days=ALL, sample_set="tuning")
    assert weeks == (-1, 1, -2, 2, -3)
    assert pr.shadow_weeks(starts, occupancy=free, held_days=ALL) is None


# ---------------------------------------------------------------------------------------------
# A second is read once (the owner's decision of 2026-12-09, item 21 (b))
# ---------------------------------------------------------------------------------------------
#
# Oracle: the decision's text ("a tile two or more events share is read by the first event in
# registry order only"; no second's data read twice in one statistic) and interval arithmetic
# worked by hand: two 900-s tiles [t, t + 900) and [u, u + 900) share a second exactly when
# |t − u| < 900. A position taken out leaves the whole block, as §5.3 takes a position out for a
# tile failing a data rule (:func:`gcpsig.supervised.period_rule.kept_positions`).

#: Shadow weeks every hand-built block takes, unless it says otherwise.
SHADOWS = (-1, 1, -2, 2, -3)


def _block(starts: list[datetime], weeks: tuple[int, ...] = SHADOWS) -> list[tuple[datetime, ...]]:
    return [tuple(starts), *(pr.moved(starts, k) for k in weeks)]


def _every(n: int) -> npt.NDArray[np.bool_]:
    return np.ones(n, dtype=bool)


def _quarters(first: str, n: int) -> list[datetime]:
    return [_t(first) + timedelta(seconds=900 * i) for i in range(n)]


def test_two_events_on_the_same_tiles_are_read_by_the_first_in_registry_order() -> None:
    """Two registrations of one occasion: every tile of event 8 is a tile of event 5, in all six
    schedules, so 5 keeps them all and 8 reads none, though 8 is given first."""
    tiles = _quarters("2006-03-01T10:00:00", 3)
    read, shared = pr.read_once([8, 5], [_block(tiles), _block(tiles)], [_every(3), _every(3)])
    assert [r.tolist() for r in read] == [[False] * 3, [True] * 3]
    assert shared == (
        pr.SharedTiles(kept_by=5, event=8, event_tiles=3, shadow_tiles=15, positions=3),
    )


def test_an_hour_apart_the_later_registration_keeps_the_tiles_the_first_does_not_hold() -> None:
    """The New-Year pairs' shape: event 2's schedule is event 1's moved on by an hour, so of its
    six positions the first two share every second with event 1's last two."""
    first = _quarters("2006-12-31T09:30:00", 6)
    later = _quarters("2006-12-31T10:30:00", 6)
    read, shared = pr.read_once([1, 2], [_block(first), _block(later)], [_every(6), _every(6)])
    assert read[0].tolist() == [True] * 6
    assert read[1].tolist() == [False, False, True, True, True, True]
    assert shared == (
        pr.SharedTiles(kept_by=1, event=2, event_tiles=2, shadow_tiles=10, positions=2),
    )


@pytest.mark.parametrize(
    ("offset", "shares"), [(899, True), (900, False), (-899, True), (-900, False)]
)
def test_one_shared_second_is_shared_and_a_tile_end_to_end_is_not(
    offset: int, shares: bool
) -> None:
    """Tiles 899 s apart share one second; 900 s apart, none. On the event schedule and on a
    shadow's: the second block's week −3 shadow sits ``offset`` seconds from the first's +2."""
    a = _quarters("2006-05-10T08:00:00", 1)
    b_start = a[0] + timedelta(weeks=5, seconds=offset)
    b = [b_start]
    # The second's own week −3 is the first's week +2, moved by the offset.
    read, shared = pr.read_once([1, 2], [_block(a), _block(b)], [_every(1), _every(1)])
    assert read[1].tolist() == [not shares]
    assert shared == (
        (pr.SharedTiles(kept_by=1, event=2, event_tiles=0, shadow_tiles=1, positions=1),)
        if shares
        else ()
    )
    read, shared = pr.read_once(
        [1, 2],
        [_block(a), _block([a[0] + timedelta(seconds=offset)])],
        [_every(1), _every(1)],
    )
    assert read[1].tolist() == [not shares]
    assert [(s.event_tiles, s.shadow_tiles) for s in shared] == ([(1, 5)] if shares else [])


def test_a_shadow_week_two_events_take_is_read_by_the_first() -> None:
    """Events 79 and 84's shape, registered whole weeks apart at one clock time: event 2 is five
    weeks after event 1, so its week −3 shadow is event 1's week +2 shadow. Their own tiles share
    nothing; the position goes all the same, every schedule's tile with it."""
    a = _quarters("2006-05-10T08:00:00", 2)
    b = [t + timedelta(weeks=5) for t in a]
    read, shared = pr.read_once([1, 2], [_block(a), _block(b)], [_every(2), _every(2)])
    assert read[1].tolist() == [False, False]
    assert shared == (
        pr.SharedTiles(kept_by=1, event=2, event_tiles=0, shadow_tiles=2, positions=2),
    )


def test_two_shadows_of_one_block_on_the_same_seconds_are_read_at_its_earlier_position() -> None:
    """An event registered on two days a fortnight apart: its week −1 shadow of the later day and
    its week +1 shadow of the earlier day are the same quarter hour (10 May), so the block's
    second position, holding the later, goes, and the event keeps the seconds at its first. Its
    weeks (−1, 1, 4, 5, −4) differ by two weeks in that one pair alone, and none is ±2, which
    would land on its own registered day."""
    a = [_t("2006-05-03T08:00:00"), _t("2006-05-17T08:00:00")]
    read, shared = pr.read_once([7], [_block(a, (-1, 1, 4, 5, -4))], [_every(2)])
    assert read[0].tolist() == [True, False]
    assert shared == (
        pr.SharedTiles(kept_by=7, event=7, event_tiles=0, shadow_tiles=1, positions=1),
    )


def test_a_position_the_data_rules_took_out_reads_nothing_and_keeps_nothing() -> None:
    """Event 1's position fails a data rule, so it reads no second there, and event 2 reads the
    same tiles: read once. And an admitted position taken out by sharing keeps none either."""
    tiles = _quarters("2006-03-01T10:00:00", 2)
    read, shared = pr.read_once(
        [1, 2, 3],
        [_block(tiles), _block(tiles), _block(tiles)],
        [np.asarray([False, True]), _every(2), _every(2)],
    )
    assert [r.tolist() for r in read] == [[False, True], [True, False], [False, False]]
    assert shared == (
        pr.SharedTiles(kept_by=1, event=2, event_tiles=1, shadow_tiles=5, positions=1),
        pr.SharedTiles(kept_by=1, event=3, event_tiles=1, shadow_tiles=5, positions=1),
        pr.SharedTiles(kept_by=2, event=3, event_tiles=1, shadow_tiles=5, positions=1),
    )


def test_tiles_apart_are_all_read() -> None:
    """The mirror case: blocks sharing no second lose nothing and name no pair."""
    a = _quarters("2006-03-01T10:00:00", 4)
    b = _quarters("2006-03-02T10:00:00", 4)
    read, shared = pr.read_once([1, 2], [_block(a), _block(b)], [_every(4), _every(4)])
    assert [r.tolist() for r in read] == [[True] * 4, [True] * 4]
    assert shared == ()


def test_on_a_random_calendar_no_second_is_read_twice_and_no_position_leaves_for_nothing() -> None:
    """A property over 40 blocks placed at random on a quarter-hour grid offset by random seconds,
    each with random weeks and admitted positions, so every kind of sharing occurs. By brute
    force over every pair of read tiles: none share a second. And each admitted position taken
    out has a tile sharing a second with a tile read by an earlier event in registry order, or at
    an earlier position of its own block; each read position is admitted."""
    rng = np.random.default_rng(20261209)
    ids = [int(i) for i in rng.permutation(np.arange(100, 140))]
    schedules, admitted = [], []
    for _ in ids:
        n = int(rng.integers(1, 9))
        first = _t("2006-06-01T00:00:00") + timedelta(
            days=int(rng.integers(0, 40)),
            seconds=900 * int(rng.integers(0, 8)) + int(rng.integers(0, 3)) * 450,
        )
        weeks = tuple(int(k) for k in rng.choice([-3, -2, -1, 1, 2, 3], size=5, replace=False))
        schedules.append(_block(_quarters(first.strftime("%Y-%m-%dT%H:%M:%S"), n), weeks))
        admitted.append(rng.random(n) < 0.8)
    read, shared = pr.read_once(ids, schedules, admitted)
    tiles = [
        (_s(s[i]), ids[b], i)
        for b in range(len(ids))
        for s in schedules[b]
        for i in np.flatnonzero(read[b])
    ]
    assert len(tiles) > 200 and shared, "the calendar must share tiles for the property to bite"
    tiles.sort()
    assert all(b[0] - a[0] >= 900 for a, b in pairwise(tiles))
    for b, event in enumerate(ids):
        assert not (read[b] & ~admitted[b]).any()
        for i in np.flatnonzero(admitted[b] & ~read[b]):
            mine = [_s(s[i]) for s in schedules[b]]
            assert any(
                abs(t - u) < 900 and (owner < event or (owner == event and j < i))
                for t in mine
                for u, owner, j in tiles
            ), (event, i)
    # Each position taken out is counted under every event it shares with, at least one.
    for b, event in enumerate(ids):
        taken = int((admitted[b] & ~read[b]).sum())
        mine = [s.positions for s in shared if s.event == event]
        assert max(mine, default=0) <= taken <= sum(mine), event


@pytest.mark.parametrize(
    "bad",
    [
        lambda b, m: ([1], [b, b], [m, m]),  # lengths disagree
        lambda b, m: ([1, 1], [b, b], [m, m]),  # an event given twice
        lambda b, m: ([1], [b[:5]], [m]),  # five schedules
        lambda b, m: ([1], [b], [np.ones(3, dtype=bool)]),  # a mask of another length
    ],
)
def test_read_once_refuses_blocks_it_cannot_read(bad: object) -> None:
    block = _block(_quarters("2006-03-01T10:00:00", 2))
    args = bad(block, _every(2))  # type: ignore[operator]
    with pytest.raises(ValueError):
        pr.read_once(*args)


def test_read_once_refuses_a_naive_time() -> None:
    naive = [[datetime(2006, 3, 1, 10)]] * 6
    with pytest.raises(ValueError):
        pr.read_once([1], [naive], [_every(1)])
