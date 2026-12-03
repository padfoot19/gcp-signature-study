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

from itertools import combinations

import numpy as np
import pytest
from scipy.stats import binom

from gcpsig.alternatives import mask_family as mf
from gcpsig.alternatives.attribution import MaskFamily
from gcpsig.mmd.permutation import ProtocolViolationError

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
            [block], seed=5, n_permutations=19_999, exploratory_reason=REASON, n_boot=200
        )
        # Exactly the labellings with both deterministic labels on eggs 1 and 2 reach T: 1 of 6.
        assert got.p_value == pytest.approx(1 / 6, abs=0.01)

    def test_a_deterministic_excess_fires_and_reads_magnitude_only(self) -> None:
        rng = np.random.default_rng(11)
        got = mf.run_mask_family_test(
            _random_blocks(rng, 30, boost_det=0.6),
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
            _random_blocks(rng, 30, boost_mind=0.6),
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
                _random_blocks(rng, 8),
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
            mf.run_mask_family_test([_hand_block()], seed=1, n_permutations=999)

    def test_a_level_off_0_1_is_refused(self) -> None:
        with pytest.raises(ValueError):
            mf.run_mask_family_test(
                [_hand_block()], seed=1, n_permutations=99, exploratory_reason=REASON, alpha=1.0
            )

    def test_an_event_set_with_no_mindsong_pair_is_refused(self) -> None:
        fams = (ORION, PEAR)
        w = _window((1, 2), fams, {(0, 1): 0.2})
        with pytest.raises(ValueError):
            mf.run_mask_family_test(
                [mf.EventBlock(1, (w,), (w,))],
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
            _random_blocks(rng, 6, boost_det=0.2),
            seed=3,
            n_permutations=97,
            exploratory_reason=REASON,
            n_boot=10,
        )
        b = got.p_value * 98 - 1
        assert b == pytest.approx(round(b), abs=1e-9) and 0 <= round(b) <= 97

    def test_it_fires_at_p_equal_to_alpha(self) -> None:
        """B = 19 and a strong effect: no relabelling reaches T, so p = 1/20 = 0.05 exactly."""
        rng = np.random.default_rng(32)
        got = mf.run_mask_family_test(
            _random_blocks(rng, 30, boost_det=0.8),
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
