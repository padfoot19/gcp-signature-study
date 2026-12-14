"""§6.9.9's mask-family coordinate (amendment 2026-12-03).

Oracles:
- a pair's excess and the class means against values computed by hand on a four-egg block;
- the vectorised statistic under any relabelling against :func:`magnitude_statistic`'s per-pair
  loop on the relabelled block, an implementation of its own;
- the permutation p on one block of two deterministic and two Mindsong eggs, whose six distinct
  labellings are enumerable: the observed one alone maximal gives p near 1/6;
- the size under an exchangeable null against the binomial at α = 0.05;
- the verdict against §6.9.9's two tiers with the sign tier gated.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import combinations
from types import SimpleNamespace
from typing import Any, cast

import numpy as np
import pytest
from scipy.stats import binom

from gcpsig.alternatives import mask_family as mf
from gcpsig.alternatives.attribution import MaskFamily
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.inputs import CentralWindows
from gcpsig.network.phase5 import registered_triple
from gcpsig.network.statistics import matrix_summary_triple
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3.period import PeriodBlocks

REASON = "unit test of §6.9.9"
PEAR, ORION, MIND, OTHER = "PEAR_portable", "Orion", "Mindsong", "other"


def _corr(n: int, pairs: dict[tuple[int, int], float]) -> np.ndarray:
    m = np.eye(n)
    for (i, j), r in pairs.items():
        m[i, j] = m[j, i] = r
    return m


def _window(
    eggs: tuple[int, ...], fams: tuple[str, ...], pairs: dict[tuple[int, int], float]
) -> mf.PairWindow:
    return mf.PairWindow(eggs=eggs, corr=_corr(len(eggs), pairs), families=fams)


def _hand_block() -> mf.EventBlock:
    """Eggs 1 PEAR, 2 Orion, 3 Mindsong, 4 another family."""
    event = _window(
        (1, 2, 3, 4),
        (PEAR, ORION, MIND, OTHER),
        {(0, 1): 0.3, (0, 2): 0.1, (1, 2): 0.2, (0, 3): 0.5},
    )
    base_a = _window((1, 2, 3), (PEAR, ORION, MIND), {(0, 1): 0.1, (0, 2): 0.0, (1, 2): 0.2})
    base_b = _window((1, 2), (PEAR, ORION), {(0, 1): 0.2})
    return mf.EventBlock(event_id=7, windows=(event,), baselines=(base_a, base_b))


class TestTheExcess:
    def test_each_pair_s_excess_is_its_event_mean_less_its_baseline_mean(self) -> None:
        got = mf.block_excess(_hand_block())
        assert got.eggs == (1, 2, 3, 4) and got.labels == (PEAR, ORION, MIND, OTHER)
        # 1-2: 0.09 - (0.01 + 0.04) / 2; 1-3: 0.01 - 0; 2-3: 0.04 - 0.04.
        assert got.excess[0, 1] == pytest.approx(0.065) and got.excess[1, 0] == got.excess[0, 1]
        assert got.excess[0, 2] == pytest.approx(0.01)
        assert got.excess[1, 2] == pytest.approx(0.0)
        # Egg 4 has no baseline, so its pairs are not read.
        assert np.isnan(got.excess[0, 3]) and np.isnan(got.excess[2, 3])

    def test_the_class_means_and_the_statistic(self) -> None:
        got = mf.magnitude_statistic([mf.block_excess(_hand_block())])
        assert got["means"]["deterministic"] == pytest.approx(0.065)
        assert got["means"]["deterministic_cross"] == pytest.approx(0.065)
        assert got["means"]["deterministic_same"] is None
        assert got["means"]["any_mindsong"] == pytest.approx(0.005)
        assert got["statistic"] == pytest.approx(0.06)
        assert got["pairs"] == {
            "deterministic": 1,
            "any_mindsong": 2,
            "deterministic_same": 0,
            "deterministic_cross": 1,
        }

    def test_an_event_of_several_windows_reads_its_mean_r2_over_them(self) -> None:
        """The period carrier's case: an event read in two windows (its kept tiles,
        :func:`mf.period_excesses`), where the central carrier has one. By hand from §6.9.9's
        definition (amendment 2026-12-03), every pair at r = 0.6 and 0.2 in the event windows and
        0.1 and 0.3 in the baselines: (0.36 + 0.04)/2 − (0.01 + 0.09)/2 = 0.15 (end mutation
        campaign, ``mask_family.py:199``: no fixture had two event windows)."""
        fams = (PEAR, PEAR, PEAR)
        every = {(0, 1): 1.0, (0, 2): 1.0, (1, 2): 1.0}

        def every_pair_at(r: float) -> mf.PairWindow:
            return _window((1, 2, 3), fams, {pair: r * v for pair, v in every.items()})

        event = (every_pair_at(0.6), every_pair_at(0.2))
        got = mf.block_excess(mf.EventBlock(1, event, (every_pair_at(0.1), every_pair_at(0.3))))
        off = ~np.eye(3, dtype=bool)
        np.testing.assert_allclose(got.excess[off], 0.15, rtol=1e-14)

    def test_a_window_where_an_egg_changed_device_is_not_read_for_its_pairs(self) -> None:
        block = _hand_block()
        changed = _window((1, 2), (PEAR, MIND), {(0, 1): 0.9})
        moved = mf.EventBlock(7, block.windows, (*block.baselines, changed))
        assert mf.block_excess(moved).excess[0, 1] == pytest.approx(0.065)

    def test_a_standing_family_difference_cancels(self) -> None:
        """The same M_b at the event and its baselines: deterministic pairs high, Mindsong low."""
        pairs = {(0, 1): 0.6, (0, 2): 0.05, (1, 2): 0.05}
        fams = (PEAR, ORION, MIND)
        w = _window((1, 2, 3), fams, pairs)
        got = mf.magnitude_statistic([mf.block_excess(mf.EventBlock(1, (w,), (w, w)))])
        assert got["statistic"] == pytest.approx(0.0, abs=1e-15)

    def test_the_classes(self) -> None:
        assert mf.pair_class(PEAR, PEAR) == "deterministic_same"
        assert mf.pair_class(ORION, ORION) == "deterministic_same"
        assert mf.pair_class(PEAR, ORION) == "deterministic_cross"
        assert mf.pair_class(MIND, ORION) == mf.pair_class(MIND, MIND) == "any_mindsong"
        assert mf.pair_class(OTHER, PEAR) is None and mf.pair_class(MIND, OTHER) is None


def _random_blocks(
    rng: np.random.Generator, n_events: int, *, boost_det: float = 0.0, boost_mind: float = 0.0
) -> list[mf.EventBlock]:
    """Events of 8 eggs (3 Orion, 1 PEAR, 3 Mindsong, 1 other), M_b from independent series.

    ``boost_det`` adds a shared factor to the deterministic eggs in the event window only; the
    loadings' signs alternate, as generator (v)'s do.
    """
    fams = (ORION, ORION, ORION, PEAR, MIND, MIND, MIND, OTHER)
    eggs = tuple(range(1, 9))
    out = []
    for e in range(n_events):

        def window(boost_d: float, boost_m: float) -> mf.PairWindow:
            x = rng.standard_normal((120, 8))
            g = rng.standard_normal(120)
            for k, f in enumerate(fams):
                load = boost_d if f in mf.DETERMINISTIC_FAMILIES else boost_m if f == MIND else 0
                x[:, k] += (1 if k % 2 == 0 else -1) * load * g
            return mf.PairWindow(eggs, np.asarray(np.corrcoef(x, rowvar=False)), fams)

        out.append(
            mf.EventBlock(
                e, (window(boost_det, boost_mind),), tuple(window(0, 0) for _ in range(3))
            )
        )
    return out


def _random_excesses(rng: np.random.Generator, n_events: int, **kw: float) -> list[mf.BlockExcess]:
    return [mf.block_excess(b) for b in _random_blocks(rng, n_events, **kw)]


class TestTheStatisticUnderRelabelling:
    def test_the_vectorised_statistic_is_the_loop_s_on_each_relabelled_block(self) -> None:
        rng = np.random.default_rng(3)
        excess = [mf.block_excess(b) for b in _random_blocks(rng, 6, boost_det=0.4)]
        prepared = mf._prepared(excess)
        for _ in range(20):
            perms = [rng.permutation(len(b.labels)) for b in excess]
            relabelled = [
                mf.BlockExcess(b.event_id, b.eggs, tuple(b.labels[k] for k in p), b.excess)
                for b, p in zip(excess, perms, strict=True)
            ]
            want = mf.magnitude_statistic(relabelled)["statistic"]
            codes = [c[p][None, :] for (_, _, c), p in zip(prepared, perms, strict=True)]
            got = mf._statistics(prepared, codes)[0]
            assert got == pytest.approx(want, rel=1e-12, abs=1e-15)


class TestTheTest:
    def test_one_block_s_six_labellings_give_p_near_a_sixth(self) -> None:
        """Two Orion, two Mindsong; only the Orion pair carries excess, so the observed
        labelling is the one of six with both Orion labels on that pair."""
        fams = (ORION, ORION, MIND, MIND)
        event = _window((1, 2, 3, 4), fams, {(0, 1): 0.5, (2, 3): 0.1, (0, 2): 0.1})
        base = _window((1, 2, 3, 4), fams, {(0, 1): 0.1, (2, 3): 0.1, (0, 2): 0.1})
        block = mf.EventBlock(1, (event,), (base,))
        got = mf.run_mask_family_test(
            [mf.block_excess(block)],
            seed=5,
            n_permutations=19_999,
            exploratory_reason=REASON,
            n_boot=200,
        )
        # Exactly the labellings with both deterministic labels on eggs 1 and 2 reach T: 1 of 6.
        assert got.p_value == pytest.approx(1 / 6, abs=0.01)

    def test_a_deterministic_excess_fires_and_reads_magnitude_only(self) -> None:
        rng = np.random.default_rng(11)
        got = mf.run_mask_family_test(
            _random_excesses(rng, 30, boost_det=0.6),
            seed=1,
            n_permutations=999,
            exploratory_reason=REASON,
            n_boot=500,
        )
        assert got.magnitude_fires and got.p_value < 0.01
        assert got.verdict is MaskFamily.MAGNITUDE_ONLY and got.sign_tier == mf.SIGN_TIER_GATED
        lo, hi = got.statistic_interval
        assert lo <= got.statistic <= hi and lo > 0

    def test_a_mindsong_excess_does_not_fire(self) -> None:
        """One-sided: a larger any-Mindsong excess reads p near 1."""
        rng = np.random.default_rng(12)
        got = mf.run_mask_family_test(
            _random_excesses(rng, 30, boost_mind=0.6),
            seed=2,
            n_permutations=999,
            exploratory_reason=REASON,
            n_boot=200,
        )
        assert got.p_value > 0.9 and got.verdict is MaskFamily.NOT_SUPPORTED

    def test_its_size_under_an_exchangeable_null(self) -> None:
        """300 null sets at B = 199: the rejection count inside Binomial(300, 0.05)'s 99.9% range."""
        rng = np.random.default_rng(21)
        fires = sum(
            mf.run_mask_family_test(
                _random_excesses(rng, 8),
                seed=int(rng.integers(1 << 31)),
                n_permutations=199,
                exploratory_reason=REASON,
                n_boot=10,
            ).magnitude_fires
            for _ in range(300)
        )
        lo, hi = binom.ppf(0.0005, 300, 0.05), binom.ppf(0.9995, 300, 0.05)
        assert lo <= fires <= hi


class TestTheGuards:
    def test_fewer_permutations_need_a_reason(self) -> None:
        with pytest.raises(ProtocolViolationError):
            mf.run_mask_family_test([mf.block_excess(_hand_block())], seed=1, n_permutations=999)

    def test_a_level_off_0_1_is_refused(self) -> None:
        with pytest.raises(ValueError):
            mf.run_mask_family_test(
                [mf.block_excess(_hand_block())],
                seed=1,
                n_permutations=99,
                exploratory_reason=REASON,
                alpha=1.0,
            )

    def test_an_event_set_with_no_mindsong_pair_is_refused(self) -> None:
        fams = (ORION, PEAR)
        w = _window((1, 2), fams, {(0, 1): 0.2})
        with pytest.raises(ValueError):
            mf.run_mask_family_test(
                [mf.block_excess(mf.EventBlock(1, (w,), (w,)))],
                seed=1,
                n_permutations=99,
                exploratory_reason=REASON,
            )

    def test_a_malformed_window_is_refused(self) -> None:
        with pytest.raises(ValueError):
            mf.PairWindow(eggs=(1, 2), corr=np.eye(3), families=(PEAR, ORION))
        with pytest.raises(ValueError):
            mf.PairWindow(eggs=(1, 1), corr=np.eye(2), families=(PEAR, ORION))
        with pytest.raises(ValueError):
            mf.block_excess(mf.EventBlock(1, (), ()))


def test_every_pair_is_counted_once() -> None:
    """The quadratic forms' halving: a block's pair count is the number of unordered pairs."""
    rng = np.random.default_rng(4)
    b = mf.block_excess(_random_blocks(rng, 1)[0])
    values, read, codes = mf._prepared([b])[0]
    _, c_det, _, c_mind = mf._class_means(values, read, codes[None, :])
    det = [k for k, f in enumerate(b.labels) if f in mf.DETERMINISTIC_FAMILIES]
    valid = [k for k, f in enumerate(b.labels) if f != OTHER]
    n_det = len(list(combinations(det, 2)))
    assert c_det[0] == n_det and c_mind[0] == len(list(combinations(valid, 2))) - n_det


class TestTheExactReading:
    def test_p_is_one_plus_the_exceedances_over_b_plus_one(self) -> None:
        """Its lattice: (b + 1)/(B + 1) for an integer b, never b / B."""
        rng = np.random.default_rng(31)
        got = mf.run_mask_family_test(
            _random_excesses(rng, 6, boost_det=0.2),
            seed=3,
            n_permutations=97,
            exploratory_reason=REASON,
            n_boot=10,
        )
        b = got.p_value * 98 - 1
        assert b == pytest.approx(round(b), abs=1e-9) and 0 <= round(b) <= 97

    def test_every_relabelling_tying_gives_p_exactly_one(self) -> None:
        """Two events whose eggs share one family each (all PEAR at one, all Mindsong at the
        other): every relabelling within an event reproduces its labels, so every T* is T and
        Good's (1 + #{T* ≥ T})/(B + 1) is (1 + B)/(B + 1) = 1 exactly. A loop that drew B − 1 or
        B + 1 relabellings over the same denominator reads 20/21 or 22/21 (end mutation campaign,
        ``mask_family.py:372``)."""
        pear = _window((1, 2, 3), (PEAR,) * 3, {(0, 1): 0.5, (0, 2): 0.4, (1, 2): 0.3})
        pear_base = _window((1, 2, 3), (PEAR,) * 3, {(0, 1): 0.1, (0, 2): 0.2, (1, 2): 0.1})
        mind = _window((4, 5, 6), (MIND,) * 3, {(0, 1): 0.2, (0, 2): 0.1, (1, 2): 0.3})
        mind_base = _window((4, 5, 6), (MIND,) * 3, {(0, 1): 0.3, (0, 2): 0.1, (1, 2): 0.2})
        got = mf.run_mask_family_test(
            [
                mf.block_excess(mf.EventBlock(1, (pear,), (pear_base,))),
                mf.block_excess(mf.EventBlock(2, (mind,), (mind_base,))),
            ],
            seed=6,
            n_permutations=20,
            exploratory_reason=REASON,
            n_boot=10,
        )
        assert (got.n_permutations, got.p_value) == (20, 1.0)
        assert not got.magnitude_fires and got.verdict is MaskFamily.NOT_SUPPORTED

    def test_it_fires_at_p_equal_to_alpha(self) -> None:
        """B = 19 and a strong effect: no relabelling reaches T, so p = 1/20 = 0.05 exactly."""
        rng = np.random.default_rng(32)
        got = mf.run_mask_family_test(
            _random_excesses(rng, 30, boost_det=0.8),
            seed=4,
            n_permutations=19,
            exploratory_reason=REASON,
            n_boot=10,
        )
        assert got.p_value == pytest.approx(0.05) and got.magnitude_fires


def test_an_egg_s_label_is_its_family_at_the_first_window_that_holds_it() -> None:
    """An egg that changed device during the event keeps its first window's family; its later
    window is not read for its pairs."""
    fams_early, fams_late = (PEAR, ORION, MIND), (PEAR, MIND, MIND)
    early = _window((1, 2, 3), fams_early, {(0, 1): 0.3})
    late = _window((1, 2, 3), fams_late, {(0, 1): 0.9})
    base = _window((1, 2, 3), fams_early, {(0, 1): 0.1})
    got = mf.block_excess(mf.EventBlock(1, (early, late), (base,)))
    assert got.labels == fams_early
    assert got.excess[0, 1] == pytest.approx(0.09 - 0.01)


# ---------------------------------------------------------------------------
# The windows: Phase 5's carrying reading
# ---------------------------------------------------------------------------

T0 = datetime(2005, 6, 1, 12, 0, tzinfo=UTC)
FAM = {1: PEAR, 2: ORION, 3: MIND, 4: MIND, 5: OTHER}


def _win(start: datetime, eggs: tuple[int, ...], seed: int, seconds: int = 120) -> Window:
    rng = np.random.default_rng(seed)
    sums = rng.binomial(200, 0.5, size=(seconds, len(eggs))).astype(np.float32)
    return Window(
        t_start=start,
        duration_seconds=seconds,
        egg_ids=eggs,
        trial_sums=sums,
        valid_mask=np.ones_like(sums, dtype=bool),
    )


def _family_of(calls: list[tuple[int, datetime]] | None = None) -> mf.FamilyOf:
    def family(egg: int, when: datetime) -> str:
        if calls is not None:
            calls.append((egg, when))
        return FAM[egg]

    return family


class TestTheWindows:
    def test_a_window_s_m_b_gives_phase_5_s_own_summaries(self) -> None:
        """Oracle: §6.7's registered triple of the same window."""
        w = _win(T0, (1, 2, 3, 4), seed=1)
        # Null trials, which §6.7 reads at 0 once z-scored: a construction without that step
        # would not give the same summaries.
        w.trial_sums[5:40, 2] = np.nan
        w.valid_mask[5:40, 2] = False
        calls: list[tuple[int, datetime]] = []
        got = mf.pair_window(w, _family_of(calls))
        assert got.pairs_left_out == 0
        summaries = np.asarray(matrix_summary_triple(got.corr), dtype=np.float64)
        assert np.array_equal(summaries, registered_triple(w))
        assert got.families == (PEAR, ORION, MIND, MIND)
        assert calls == [(e, T0) for e in (1, 2, 3, 4)]

    def test_a_window_of_fewer_than_two_eggs_is_not_read(self) -> None:
        got = mf.pair_window(_win(T0, (1,), seed=2), _family_of())
        assert got.eggs == () and got.pairs_left_out == 0
        assert mf.central_excesses(
            CentralWindows((_win(T0, (1,), seed=2),), (_win(T0, (1, 2), seed=3),), (0,), (9,), ()),
            _family_of(),
        ) == mf.PairExcesses((), 0)

    def test_a_constant_egg_is_not_active_in_that_window_and_its_pairs_are_counted(
        self,
    ) -> None:
        """§6.9.9 (amendment 2026-12-06, eighth entry): an egg §6.7 leaves out of a window's M_b
        for zero variance is not active there, and the pairs so left out are counted. Oracle: the
        window with the egg taken out by hand, whose M_b is Phase 5's own (§6.7's registered triple
        of the window, which leaves the egg out too); egg 2 is Orion, eggs 1 and 3 PEAR and
        Mindsong, so both its pairs are read classes. Mirror: the egg varying, nothing is left
        out and its pairs are read."""
        w = _win(T0, (1, 2, 3), seed=3)
        w.trial_sums[:, 1] = 100.0
        got = mf.pair_window(w, _family_of())
        kept = [0, 2]
        without = replace(
            w,
            egg_ids=(1, 3),
            trial_sums=np.ascontiguousarray(w.trial_sums[:, kept]),
            valid_mask=np.ascontiguousarray(w.valid_mask[:, kept]),
            out_of_bound=None if w.out_of_bound is None else w.out_of_bound[:, kept],
            parquet_dir=None,
        )
        want = mf.pair_window(without, _family_of())
        assert got.eggs == (1, 3) and got.families == (PEAR, MIND)
        np.testing.assert_array_equal(got.corr, want.corr)
        assert got.pairs_left_out == 2 and want.pairs_left_out == 0
        np.testing.assert_array_equal(registered_triple(w), registered_triple(without))
        mirror = mf.pair_window(_win(T0, (1, 2, 3), seed=3), _family_of())
        assert mirror.eggs == (1, 2, 3) and mirror.pairs_left_out == 0

    def test_a_pair_of_a_family_this_statistic_does_not_read_is_not_counted(self) -> None:
        """Egg 5 is of another family, so its pairs are never read: its being constant leaves no
        read pair out. Egg 2, constant beside it, leaves its two read pairs out (1–2, 2–3), not
        its pair with egg 5."""
        w = _win(T0, (1, 2, 3, 5), seed=4)
        w.trial_sums[:, 3] = 100.0
        assert mf.pair_window(w, _family_of()).pairs_left_out == 0
        w.trial_sums[:, 1] = 100.0
        assert mf.pair_window(w, _family_of()).pairs_left_out == 2

    def test_the_battery_s_evaluation_reads_the_window_without_the_egg_and_reports_the_pairs(
        self,
    ) -> None:
        """Through the battery's entry (``mask_family_entry`` on ``central_excesses``): the second
        event's window holds a constant egg 4, so its pairs leave that window, are counted in the
        entry, and the test reads the excesses of the windows without it. Oracle: the excesses of
        the same windows with egg 4 taken out of that one window by hand. Mirror: no egg
        constant, and the entry counts no pair."""
        from gcpsig.alternatives import battery_run as br

        flat = _win(T0 + timedelta(days=9), (1, 2, 4), 11)
        flat.trial_sums[:, 2] = 100.0
        events = (_win(T0, (1, 2, 3), 10), flat)
        bases = tuple(_win(T0 + timedelta(days=k), (1, 2, 3, 4), 20 + k) for k in (1, 2, 3))
        got = mf.central_excesses(
            CentralWindows(events, bases, (0, 1, 1), (101, 102), ()), _family_of()
        )
        assert got.pairs_left_out == 2
        by_hand = replace(
            flat,
            egg_ids=(1, 2),
            trial_sums=np.ascontiguousarray(flat.trial_sums[:, :2]),
            valid_mask=np.ascontiguousarray(flat.valid_mask[:, :2]),
        )
        want = mf.central_excesses(
            CentralWindows((events[0], by_hand), bases, (0, 1, 1), (101, 102), ()), _family_of()
        )
        assert want.pairs_left_out == 0
        for g, w_ in zip(got.blocks, want.blocks, strict=True):
            assert (g.event_id, g.eggs, g.labels) == (w_.event_id, w_.eggs, w_.labels)
            assert np.array_equal(g.excess, w_.excess, equal_nan=True)
        entry = br.mask_family_entry(
            got,
            surviving_tests=(),
            seed=1,
            exploratory_reason=REASON,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert entry["pairs_left_out"] == 2
        mirror = mf.central_excesses(
            CentralWindows(
                (events[0], _win(T0 + timedelta(days=9), (1, 2, 4), 11)),
                bases,
                (0, 1, 1),
                (101, 102),
                (),
            ),
            _family_of(),
        )
        assert mirror.pairs_left_out == 0
        entry = br.mask_family_entry(
            mirror,
            surviving_tests=(),
            seed=1,
            exploratory_reason=REASON,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert entry["pairs_left_out"] == 0
        unread = br.mask_family_entry(
            mf.PairExcesses((), 0),
            surviving_tests=(),
            seed=1,
            exploratory_reason=REASON,
            auxiliary="the egg-host file failed",
            phase5_carrier="central",
        )
        assert unread["pairs_left_out"] is None

    def test_an_undefined_statistic_still_reports_the_pairs_left_out(self) -> None:
        """Through the battery's entry: the PEAR egg is constant in both event windows, so no
        event reads the one deterministic pair, the statistic is undefined and the entry reads
        demoted, and its pairs left out are still the windows' count. Oracle: by hand, each event
        window pairs egg 1 with the Orion egg and a Mindsong egg, 2 × 2 = 4, and the test itself
        refuses the excesses. Mirror: no egg constant, and the entry carries a result."""
        from gcpsig.alternatives import battery_run as br

        def flat_pear(window: Window) -> Window:
            window.trial_sums[:, 0] = 100.0
            return window

        events = (
            flat_pear(_win(T0, (1, 2, 3), 10)),
            flat_pear(_win(T0 + timedelta(days=9), (1, 2, 4), 11)),
        )
        bases = tuple(_win(T0 + timedelta(days=k), (1, 2, 3, 4), 20 + k) for k in (1, 2, 3))
        got = mf.central_excesses(
            CentralWindows(events, bases, (0, 1, 1), (101, 102), ()), _family_of()
        )
        assert got.pairs_left_out == 4
        with pytest.raises(ValueError):
            mf.run_mask_family_test(
                got.blocks, seed=1, n_permutations=1_000, exploratory_reason=REASON
            )
        entry = br.mask_family_entry(
            got,
            surviving_tests=(),
            seed=1,
            exploratory_reason=REASON,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert entry["undefined"] and "result" not in entry
        assert entry["pairs_left_out"] == 4
        plain = (_win(T0, (1, 2, 3), 10), _win(T0 + timedelta(days=9), (1, 2, 4), 11))
        mirror = br.mask_family_entry(
            mf.central_excesses(
                CentralWindows(plain, bases, (0, 1, 1), (101, 102), ()), _family_of()
            ),
            surviving_tests=(),
            seed=1,
            exploratory_reason=REASON,
            auxiliary=None,
            phase5_carrier="central",
        )
        assert mirror["undefined"] is None and "result" in mirror
        assert mirror["pairs_left_out"] == 0

    def test_a_correlation_that_is_not_finite_is_not_read(self) -> None:
        """A pair not finite in one baseline is read on the baselines where it is."""
        fams = (PEAR, ORION, MIND)
        event = mf.PairWindow((1, 2, 3), _corr(3, {(0, 1): 0.5, (0, 2): 0.3}), fams)
        broken = mf.PairWindow((1, 2, 3), _corr(3, {(0, 1): float("nan"), (0, 2): 0.1}), fams)
        sound = mf.PairWindow((1, 2, 3), _corr(3, {(0, 1): 0.2, (0, 2): 0.1}), fams)
        got = mf.block_excess(mf.EventBlock(1, (event,), (broken, sound)))
        assert got.excess[0, 1] == pytest.approx(0.25 - 0.04)
        assert got.excess[0, 2] == pytest.approx(0.09 - 0.01)

    def test_each_central_event_reads_its_own_baselines(self) -> None:
        events = (_win(T0, (1, 2, 3), 10), _win(T0 + timedelta(days=9), (1, 2, 4), 11))
        bases = tuple(_win(T0 + timedelta(days=k), (1, 2, 3, 4), 20 + k) for k in (1, 2, 3))
        central = CentralWindows(events, bases, (0, 1, 1), (101, 102), ())
        got = mf.central_excesses(central, _family_of()).blocks
        fam = _family_of()

        def pw(w: Window) -> mf.PairWindow:
            return mf.pair_window(w, fam)

        want = [
            mf.block_excess(mf.EventBlock(101, (pw(events[0]),), (pw(bases[0]),))),
            mf.block_excess(mf.EventBlock(102, (pw(events[1]),), (pw(bases[1]), pw(bases[2])))),
        ]
        for g, w_ in zip(got, want, strict=True):
            assert (g.event_id, g.eggs, g.labels) == (w_.event_id, w_.eggs, w_.labels)
            assert np.array_equal(g.excess, w_.excess, equal_nan=True)

    def test_each_period_event_reads_its_kept_tiles_against_their_shadows(self) -> None:
        starts = (T0, T0 + timedelta(seconds=900), T0 + timedelta(seconds=1800))
        blocks = SimpleNamespace(
            event_ids=(5,),
            tile_starts=(starts,),
            weeks=((-1, 2),),
            kept=(np.array([True, False, True]),),
        )
        asked: list[datetime] = []

        def window_of(start: datetime, seconds: int) -> Window:
            assert seconds == 900
            asked.append(start)
            return _win(start, (1, 2, 3, 4), seed=int(start.timestamp()) % 10_000, seconds=60)

        got = mf.period_excesses(cast(PeriodBlocks, blocks), window_of, _family_of()).blocks
        week = timedelta(weeks=1)
        tiles = [starts[0], starts[2]]
        shadows = [s - week for s in tiles] + [s + 2 * week for s in tiles]
        assert asked == tiles + shadows
        fam = _family_of()
        want = mf.block_excess(
            mf.EventBlock(
                5,
                tuple(mf.pair_window(window_of(t, 900), fam) for t in tiles),
                tuple(mf.pair_window(window_of(t, 900), fam) for t in shadows),
            )
        )
        assert len(got) == 1 and np.array_equal(got[0].excess, want.excess, equal_nan=True)
        # The comparison above is the module against itself. §6.9.9's excess computed apart: each
        # tile's Pearson r by numpy on the raw trial sums (z-scoring an egg leaves r unchanged),
        # squared and averaged over the two kept tiles, less the same over their four shadows.
        # Agreement measured at 7.6e-15 relative (end mutation campaign, ``mask_family.py:199``).

        def r2(t: datetime) -> np.ndarray:
            sums = window_of(t, 900).trial_sums.astype(np.float64)
            return np.asarray(np.corrcoef(sums, rowvar=False) ** 2, dtype=np.float64)

        by_hand = np.mean([r2(t) for t in tiles], axis=0) - np.mean(
            [r2(t) for t in shadows], axis=0
        )
        off = ~np.eye(4, dtype=bool)
        np.testing.assert_allclose(got[0].excess[off], by_hand[off], rtol=1e-12, atol=1e-16)

    def test_the_carrier_picks_the_reading_and_nothing_else_is_read(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[str] = []

        def stand_in(name: str) -> Any:
            def read(*a: Any) -> mf.PairExcesses:
                seen.append(name)
                return mf.PairExcesses((), 0)

            return read

        monkeypatch.setattr(mf, "central_excesses", stand_in("central"))
        monkeypatch.setattr(mf, "period_excesses", stand_in("period"))
        kw: dict[str, Any] = {
            "central": None,
            "period": None,
            "window_of": None,
            "family_of": None,
        }
        mf.carrying_excesses("central", **kw)
        mf.carrying_excesses("period", **kw)
        assert seen == ["central", "period"]
        with pytest.raises(ValueError):
            mf.carrying_excesses("both", **kw)
