"""§6.8.6's gate on a rejection the second window rule carries.

Oracles: the rule's own test for a half's statistic; blocks left out by hand; and effects built so
the gate's answer is known — carried by one year's events, carried by one egg, spread over every
event, and under the floor.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls import period_gate as pg
from gcpsig.controls.genuineness import GateVerdict, GenuinenessReport, SubsetFamily
from gcpsig.paths.features import N_CHANNELS, sign_flip_odd_mask
from gcpsig.supervised import period_rule as pr

DEPTH = 3
DIM = sum(N_CHANNELS**n for n in range(1, DEPTH + 1))
GROUPS = pr.feature_groups(DEPTH)
N = 40
#: Ten calendar years, four events each: one year is 10% of the events, the admissible share.
YEARS = [2000 + b // 4 for b in range(N)]
EGGS = ("egg-1", "egg-2", "egg-3")


def _features(
    carriers: npt.NDArray[np.bool_], size: float, seed: int
) -> list[npt.NDArray[np.float64]]:
    """Events whose features are shifted on the sign-keeping coordinates where ``carriers`` says."""
    rng = np.random.default_rng(seed)
    keep = ~sign_flip_odd_mask(depth=DEPTH, n_channels=N_CHANNELS)
    out = []
    for b in range(N):
        f = rng.standard_normal((6, 2, DIM))
        if carriers[b]:
            f[0] += size * keep
        out.append(f)
    return out


def _block(carriers: npt.NDArray[np.bool_], size: float, seed: int = 1) -> pr.BlockSums:
    return pr.block_sums(_features(carriers, size, seed), GROUPS)


def _gate(
    block: pr.BlockSums,
    floor: float,
    without_egg: dict[str, tuple[pr.BlockSums, float]] | None = None,
) -> GenuinenessReport:
    eggs = without_egg if without_egg is not None else dict.fromkeys(EGGS, (block, 1 / 3))
    return pg.period_gate(
        block,
        "keep",
        depth=DEPTH,
        floor=floor,
        years=YEARS,
        active_eggs=[30] * N,
        integrity=np.zeros((N, 3)),
        without_egg=eggs,
    )


def test_a_halfs_statistic_is_the_rules_own() -> None:
    block = _block(np.ones(N, dtype=bool), 0.5)
    result = pr.run_period_test(
        block, depth=DEPTH, n_permutations=99, seed=1, exploratory_reason="unit test"
    )
    assert pg.half_statistic(block, "keep", depth=DEPTH) == pytest.approx(result.statistic_keep)
    assert pg.half_statistic(block, "flip", depth=DEPTH) == pytest.approx(result.statistic_flip)


def test_leaving_blocks_out_drops_exactly_them() -> None:
    block = _block(np.zeros(N, dtype=bool), 0.0)
    out = pg.without_blocks(block, np.asarray([0, 5], dtype=np.int64))
    np.testing.assert_array_equal(out.sums, np.delete(block.sums, [0, 5], axis=0))
    np.testing.assert_array_equal(out.n_tiles, np.delete(block.n_tiles, [0, 5]))
    with pytest.raises(ValueError):
        pg.without_blocks(block, np.arange(N - 1, dtype=np.int64))


def test_count_tertiles_run_fewest_first_and_keep_ties_in_event_order() -> None:
    tertiles = pg.count_tertiles([30, 10, 20, 10, 40, 20])
    assert [t.tolist() for t in tertiles] == [[1, 3], [2, 5], [0, 4]]


def test_an_effect_carried_by_one_years_events_triggers_on_that_year() -> None:
    carriers = np.asarray([y == 2003 for y in YEARS])
    block = _block(carriers, 3.0)
    report = _gate(block, floor=1e-6)
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is not None
    assert report.triggering_subset.name == "year-2003"


def test_an_effect_spread_over_every_event_survives() -> None:
    block = _block(np.ones(N, dtype=bool), 1.0)
    assert _gate(block, floor=1e-6).verdict is GateVerdict.SURVIVED


def test_an_effect_under_the_floor_is_not_applicable() -> None:
    block = _block(np.ones(N, dtype=bool), 1.0)
    full = pg.half_statistic(block, "keep", depth=DEPTH)
    assert _gate(block, floor=2 * full).verdict is GateVerdict.NOT_APPLICABLE


def test_an_egg_whose_removal_takes_the_effect_triggers_on_that_egg() -> None:
    carried = _block(np.ones(N, dtype=bool), 1.0)
    null = _block(np.zeros(N, dtype=bool), 0.0)
    eggs = {"egg-1": (carried, 0.05), "egg-2": (null, 0.05), "egg-3": (carried, 0.05)}
    report = _gate(carried, floor=1e-6, without_egg=eggs)
    assert report.verdict is GateVerdict.TRIGGERED
    subset = report.triggering_subset
    assert subset is not None
    assert (subset.family, subset.name) == (SubsetFamily.SINGLE_EGG, "egg-2")


def test_inputs_short_of_one_entry_a_block_are_refused() -> None:
    block = _block(np.zeros(N, dtype=bool), 0.0)
    with pytest.raises(ValueError):
        pg.period_gate(
            block,
            "keep",
            depth=DEPTH,
            floor=1e-6,
            years=YEARS[:-1],
            active_eggs=[30] * N,
            integrity=np.zeros((N, 3)),
            without_egg=dict.fromkeys(EGGS, (block, 1 / 3)),
        )


def test_the_gate_reads_the_carrying_halfs_full_statistic_against_the_floor() -> None:
    """Just under the full statistic the gate applies; just over, it does not."""
    block = _block(np.ones(N, dtype=bool), 1.0)
    full = pg.half_statistic(block, "keep", depth=DEPTH)
    under = _gate(block, floor=0.9 * full)
    assert under.es_full == full
    assert under.verdict is GateVerdict.SURVIVED
    assert _gate(block, floor=1.1 * full).verdict is GateVerdict.NOT_APPLICABLE


def test_a_leave_out_leaving_one_event_reads_as_none_of_the_effect_left() -> None:
    """Three events, two in 2000: leaving 2000 out leaves one, which has no statistic."""
    rng = np.random.default_rng(3)
    block = pr.block_sums([rng.standard_normal((6, 1, DIM)) for _ in range(3)], GROUPS)
    report = pg.period_gate(
        block,
        "keep",
        depth=DEPTH,
        floor=1e-9,
        years=[2000, 2000, 2001],
        active_eggs=[30, 30, 30],
        integrity=np.zeros((3, 3)),
        without_egg={"egg-1": (block, 0.05)},
    )
    by_name = {s.name: s for s in report.subsets}
    assert by_name["year-2000"].es_without == 0.0
    assert by_name["year-2001"].es_without == pytest.approx(
        pg.half_statistic(pg.without_blocks(block, np.asarray([2])), "keep", depth=DEPTH)
    )


class TestTheLeverageDecile:
    """§6.8.6, the period paragraph (amendment 2026-11-25): "ES_full and ES_without_s are the
    carrying half's statistic … The leverage decile is the tenth of events whose removal changes
    the statistic most", an event's leverage read as the central rule's is, the exact change on
    removing it (ES_full − ES_without), the highest first.

    Oracle: each event's ES_without by hand, the rule's own ``statistic_keep``
    (:func:`~gcpsig.supervised.period_rule.run_period_test`) on blocks built again from every
    other event's features, and the decile sorted from those. The case (round 12, I4): every
    event's own schedule shifted a little on the sign-keeping coordinates, and six events with a
    large, noisy excursion on the sign-flipping ones, which the whole feature reads and the keep
    half does not. Choosing on the whole feature's mean tile, as the gate did until 2026-12-09,
    gives another decile, so the case can tell them apart (checked below, not assumed).
    """

    FLIP = np.concatenate(GROUPS[1::2])
    KEEP = np.concatenate(GROUPS[0::2])

    @pytest.fixture(scope="class")
    def features(self) -> list[npt.NDArray[np.float64]]:
        rng = np.random.default_rng(11)
        out = []
        for b in range(N):
            tiles = int(rng.integers(1, 5))
            f = rng.standard_normal((6, tiles, DIM))
            f[0][:, self.KEEP] += 0.3
            if b < 6:
                f[0][:, self.FLIP] += rng.normal(0.0, 4.0, size=(tiles, self.FLIP.size))
            out.append(f)
        return out

    @staticmethod
    def _keep_statistic(features: list[npt.NDArray[np.float64]]) -> float:
        block = pr.block_sums(features, GROUPS)
        result = pr.run_period_test(
            block, depth=DEPTH, n_permutations=9, seed=0, exploratory_reason="unit test"
        )
        return float(result.statistic_keep)

    @pytest.fixture(scope="class")
    def by_hand(self, features: list[npt.NDArray[np.float64]]) -> tuple[list[int], float]:
        """The decile by hand, and the keep half's statistic without it."""
        full = self._keep_statistic(features)
        leverage = [full - self._keep_statistic(features[:b] + features[b + 1 :]) for b in range(N)]
        decile = sorted(range(N), key=lambda b: (-leverage[b], b))[: N // 10]
        rest = [f for b, f in enumerate(features) if b not in decile]
        return decile, self._keep_statistic(rest)

    def test_the_decile_is_the_events_whose_removal_lowers_the_halfs_statistic_most(
        self, features: list[npt.NDArray[np.float64]], by_hand: tuple[list[int], float]
    ) -> None:
        block = pr.block_sums(features, GROUPS)
        decile, _ = by_hand
        assert pg.period_leverage_decile(block, "keep", depth=DEPTH).tolist() == decile

    def test_the_gate_reports_the_halfs_decile(
        self, features: list[npt.NDArray[np.float64]], by_hand: tuple[list[int], float]
    ) -> None:
        """Through ``period_gate``: the leverage-decile row's ES_without is the keep half's
        statistic without the decile by hand, not without the whole feature's decile."""
        from gcpsig.controls.genuineness import leverage_decile

        block = pr.block_sums(features, GROUPS)
        decile, es_without = by_hand
        means = block.schedule_means()
        whole = leverage_decile(means[:, 0, :], means[:, 1:, :].reshape(-1, DIM)).tolist()
        assert sorted(whole) != sorted(decile), "the case tells the two deciles apart"
        es_whole = pg.half_statistic(
            pg.without_blocks(block, np.asarray(whole)), "keep", depth=DEPTH
        )
        assert es_whole != pytest.approx(es_without, rel=1e-6)
        (row,) = [s for s in _gate(block, floor=1e-9).subsets if s.name == "leverage-decile"]
        assert row.family is SubsetFamily.LEVERAGE_DECILE
        assert row.event_window_share == len(decile) / N
        assert row.es_without == pytest.approx(es_without, rel=1e-9)

    def test_fewer_than_three_events_are_refused(self) -> None:
        rng = np.random.default_rng(4)
        block = pr.block_sums([rng.standard_normal((6, 1, DIM)) for _ in range(2)], GROUPS)
        with pytest.raises(ValueError):
            pg.period_leverage_decile(block, "keep", depth=DEPTH)
