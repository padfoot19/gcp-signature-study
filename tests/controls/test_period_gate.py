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
