"""Phase 5's reading of the second window rule: tile triples, the block statistic, the combination.

Oracles: Phase 5's own window summary for a tile's triple; the standardisation's defining moments;
with every event's tiles equal, production's unbiased linear MMD² over the stacked standardised
triples; the p recounted off the same draws; and the combination worked by hand.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network import period as np5
from gcpsig.network.phase5 import _summarise_window
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr

REASON = "unit test of Phase 5's period reading"


def _blocks(tiles: list[int], seed: int, shift: float = 0.0) -> list[npt.NDArray[np.float64]]:
    rng = np.random.default_rng(seed)
    out = []
    for n in tiles:
        b = rng.standard_normal((6, n, 3)) * np.asarray([0.01, 0.5, 0.2]) + np.asarray(
            [0.0, 1.2, 5.0]
        )
        b[0, :, 0] += shift
        out.append(b)
    return out


def test_a_tiles_triple_is_phase_5s_window_summary() -> None:
    trial_sums = BinomialNullGenerator().generate(900, 8, seed=3)
    window = Window(
        t_start=datetime(2006, 3, 1, tzinfo=UTC),
        duration_seconds=900,
        egg_ids=tuple(range(1, 9)),
        trial_sums=trial_sums,
        valid_mask=np.ones((900, 8), dtype=bool),
    )
    np.testing.assert_array_equal(np5.tile_triple(window), _summarise_window(window).primary_triple)


def test_the_triples_are_standardised_over_every_tile_of_the_set() -> None:
    blocks = np5.standardised_blocks(_blocks([1, 3, 2], seed=1))
    pooled = np.concatenate([b.reshape(-1, 3) for b in blocks])
    np.testing.assert_allclose(pooled.mean(axis=0), 0.0, atol=1e-12)
    np.testing.assert_allclose(pooled.std(axis=0), 1.0, rtol=1e-12)


def test_a_coordinate_with_no_spread_passes_through_unscaled() -> None:
    raw = _blocks([1, 2], seed=2)
    for b in raw:
        b[:, :, 2] = 7.0
    blocks = np5.standardised_blocks(raw)
    assert all(np.all(b[:, :, 2] == 0.0) for b in blocks)


def test_a_block_that_is_not_six_schedules_of_triples_is_refused() -> None:
    with pytest.raises(ValueError):
        np5.standardised_blocks([np.zeros((5, 1, 3))])
    with pytest.raises(ValueError):
        np5.standardised_blocks([np.zeros((6, 1, 4))])


def test_with_equal_tiles_the_statistic_is_the_unbiased_linear_mmd_on_standardised_triples() -> (
    None
):
    raw = _blocks([2, 2, 2, 2, 2], seed=4, shift=0.003)
    z = np5.standardised_blocks(raw)
    x = np.concatenate([b[0] for b in z])
    y = np.concatenate([b[j] for b in z for j in range(1, 6)])
    result = np5.period_phase5_test(raw, n_permutations=99, seed=5, exploratory_reason=REASON)
    assert result.statistic == pytest.approx(linear_mmd_squared(x, y), rel=1e-10)


def test_the_p_counts_the_draws_reaching_the_statistic() -> None:
    raw = _blocks([1, 2, 3, 1, 2, 1], seed=6, shift=0.004)
    result = np5.period_phase5_test(raw, n_permutations=199, seed=7, exploratory_reason=REASON)
    block = pr.block_sums(np5.standardised_blocks(raw), (np.arange(3, dtype=np.intp),))
    draws = pr.draw_choices(6, 199, np.random.default_rng(7))
    permuted = pr.group_statistics(block, (np.arange(3, dtype=np.intp),), draws)[:, 0]
    assert result.p == (1 + int(np.sum(permuted >= result.statistic))) / 200
    assert (result.n_blocks, result.n_permutations) == (6, 199)


def test_an_effect_on_the_event_tiles_is_found() -> None:
    raw = _blocks([2] * 30, seed=8, shift=0.02)
    assert (
        np5.period_phase5_test(raw, n_permutations=199, seed=9, exploratory_reason=REASON).p
        == 1 / 200
    )


def test_without_a_seed_the_draws_are_keyed_on_the_fixed_seed() -> None:
    raw = _blocks([1, 2, 1], seed=10)
    one = np5.period_phase5_test(raw, n_permutations=99, exploratory_reason=REASON)
    assert one == np5.period_phase5_test(raw, n_permutations=99, exploratory_reason=REASON)


def test_too_few_permutations_one_block_or_a_nan_is_refused() -> None:
    with pytest.raises(ProtocolViolationError):
        np5.period_phase5_test(_blocks([1, 1], seed=11), n_permutations=99)
    with pytest.raises(ValueError):
        np5.period_phase5_test(_blocks([1], seed=11), n_permutations=99, exploratory_reason=REASON)
    raw = _blocks([1, 2], seed=12)
    raw[1][0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        np5.period_phase5_test(raw, n_permutations=99, seed=1, exploratory_reason=REASON)


@pytest.mark.parametrize(
    ("central_p", "period_p", "carrier", "statistic", "floor"),
    [
        (0.002, 0.3, "central", 3e-3, 2.239e-3),
        (0.3, 0.002, "period", 2e-3, 1.437e-3),
        (0.01, 0.01, "central", 3e-3, 2.239e-3),
    ],
)
def test_the_combination_reads_the_smaller_p_reading_against_its_own_floor(
    central_p: float, period_p: float, carrier: str, statistic: float, floor: float
) -> None:
    period = np5.PeriodPhase5Result(
        statistic=2e-3, p=period_p, n_blocks=400, n_permutations=10_000, interval=(-1e-3, 5e-3)
    )
    reading = np5.phase5_two_rules(central_p, 3e-3, 2.239e-3, period, 1.437e-3)
    assert reading.p == min(1.0, 2 * min(central_p, period_p))
    assert (reading.carrier, reading.statistic, reading.floor) == (carrier, statistic, floor)


def test_a_draw_tying_the_statistic_counts_against_it() -> None:
    """Every schedule of a block alike, one tile a block, and each coordinate an equal number of
    +1 and −1, so its pooled mean is exactly 0 and its SD exactly 1: every draw computes the
    observed statistic from the same exact sums."""
    rows = ([1, 1, 1], [-1, -1, -1], [1, -1, 1], [-1, 1, -1])
    raw = [np.repeat(np.asarray(r, dtype=np.float64).reshape(1, 1, 3), 6, axis=0) for r in rows]
    result = np5.period_phase5_test(raw, n_permutations=99, seed=1, exploratory_reason=REASON)
    assert result.p == 1.0


class TestTheIntervals:
    """§7.1's interval under the two window rules (amendment 2026-11-29, sixth entry)."""

    def test_the_period_interval_is_the_permutation_shift_on_its_own_draws(self) -> None:
        """Oracle: the same draws taken again through the rule's own helpers, at the same seed."""
        raw = _blocks([6] * 30, seed=4)
        r = np5.period_phase5_test(raw, n_permutations=499, seed=17, exploratory_reason=REASON)
        block = pr.block_sums(np5.standardised_blocks(raw), np5._ALL)
        draws = pr.draw_choices(block.sums.shape[0], 499, np.random.default_rng(17))
        permuted = pr.group_statistics(block, np5._ALL, draws)[:, 0]
        q_lo, q_hi = np.percentile(permuted, [2.5, 97.5])
        assert r.interval == (r.statistic - q_hi, r.statistic - q_lo)

    def test_a_strong_effect_lies_wholly_above_zero_and_a_null_does_not(self) -> None:
        strong = np5.period_phase5_test(
            _blocks([6] * 30, seed=5, shift=0.05),
            n_permutations=499,
            seed=1,
            exploratory_reason=REASON,
        )
        null = np5.period_phase5_test(
            _blocks([6] * 30, seed=6), n_permutations=499, seed=1, exploratory_reason=REASON
        )
        assert strong.p < 0.025 and strong.interval[0] > 0.0
        assert null.interval[0] <= 0.0 <= null.interval[1]

    @pytest.mark.parametrize(
        ("central_p", "period_p", "expected"),
        [(0.3, 0.5, (0.001, 0.009)), (0.5, 0.3, (-2e-3, 6e-3))],
    )
    def test_the_reading_carries_its_carrying_readings_interval(
        self, central_p: float, period_p: float, expected: tuple[float, float]
    ) -> None:
        period = np5.PeriodPhase5Result(
            statistic=2e-3, p=period_p, n_blocks=400, n_permutations=10_000, interval=(-2e-3, 6e-3)
        )
        reading = np5.phase5_two_rules(
            central_p, 3e-3, 2.239e-3, period, 1.437e-3, central_interval=(0.001, 0.009)
        )
        assert reading.interval == expected
        assert reading.interval_excludes_null == (expected[0] > 0.0)

    def test_an_interval_that_is_missing_cannot_be_read(self) -> None:
        period = np5.PeriodPhase5Result(
            statistic=2e-3, p=0.9, n_blocks=400, n_permutations=10_000, interval=(-1e-3, 5e-3)
        )
        for central_interval in (None, (None, None)):
            reading = np5.phase5_two_rules(
                0.3, 3e-3, 2.239e-3, period, 1.437e-3, central_interval=central_interval
            )
            with pytest.raises(ValueError):
                _ = reading.interval_excludes_null


def test_an_interval_that_is_not_an_interval_cannot_be_read() -> None:
    """The same refusals as Tests A and B's reader: NaN, or its ends out of order."""
    for interval in ((float("nan"), 1.0), (2e-3, 1e-3)):
        period = np5.PeriodPhase5Result(
            statistic=2e-3, p=0.9, n_blocks=400, n_permutations=10_000, interval=interval
        )
        reading = np5.phase5_two_rules(0.95, 3e-3, 2.239e-3, period, 1.437e-3)
        assert reading.carrier == "period"
        with pytest.raises(ValueError):
            _ = reading.interval_excludes_null


class TestOneReadingAlone:
    """§6.7 (amendment 2026-12-07, second entry): "With one of the two readings not run, Phase 5
    is read by the other alone, its p not doubled". Oracle: the sentence, the reading's own p,
    statistic, floor and interval read back unchanged."""

    @pytest.mark.parametrize("p", [0.002, 0.3, 0.6, 1.0])
    def test_the_central_reading_alone_is_its_own_p_against_its_own_floor(self, p: float) -> None:
        reading = np5.phase5_central_alone(p, 3e-3, 2.239e-3, (1e-3, 5e-3))
        assert (reading.p, reading.carrier) == (p, "central")
        assert (reading.statistic, reading.floor, reading.interval) == (
            3e-3,
            2.239e-3,
            (1e-3, 5e-3),
        )
        assert reading.p != min(1.0, 2 * p) or p == 1.0  # not doubled

    @pytest.mark.parametrize("p", [0.002, 0.3, 0.6, 1.0])
    def test_the_period_reading_alone_is_its_own_p_against_its_own_floor(self, p: float) -> None:
        period = np5.PeriodPhase5Result(
            statistic=2e-3, p=p, n_blocks=400, n_permutations=10_000, interval=(-2e-3, 6e-3)
        )
        reading = np5.phase5_period_alone(period, 1.437e-3)
        assert (reading.p, reading.carrier) == (p, "period")
        assert (reading.statistic, reading.floor, reading.interval) == (
            2e-3,
            1.437e-3,
            (-2e-3, 6e-3),
        )

    @pytest.mark.parametrize("p", [0.0, -0.1, 1.0000001, float("nan")])
    def test_a_p_outside_0_to_1_is_refused(self, p: float) -> None:
        with pytest.raises(ValueError):
            np5.phase5_central_alone(p, 3e-3, 2.239e-3)
        period = np5.PeriodPhase5Result(
            statistic=2e-3, p=p, n_blocks=400, n_permutations=10_000, interval=(-2e-3, 6e-3)
        )
        with pytest.raises(ValueError):
            np5.phase5_period_alone(period, 1.437e-3)
