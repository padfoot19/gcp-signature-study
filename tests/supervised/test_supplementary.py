"""Tests for ``gcpsig.supervised.supplementary`` — §7.8's A2, C1, C2 and B1 on Test A's statistic.

Oracles, named per test:

- **Test A's, Test B's and the period rule's own statistics** (:func:`run_test_a_on_features`,
  :func:`run_test_b_on_features`, :func:`run_period_test`): C1's contributions sum to them, and
  the pooled readings of C2 and B1 are them.
- **The battery's own stratification** (:mod:`gcpsig.alternatives.stratified`,
  :mod:`gcpsig.alternatives.event_category`): a stratum is §6.9.3's restriction, computed there.
- **Gretton et al. (2012), eq. 3, written out here** for one event's row and one scan position.
- **§5.1's feature** (:func:`window_feature`): the scan's sub-paths average to it.
- **Planted effects** with known structure, for what each analysis is for: an outlier event
  (C1), a bidirectional push (C2), an effect in one origin type (B1), a burst (A2).

Every fixture is synthetic; nothing reads the archive.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.alternatives.event_category import CATEGORIES, UNCLASSIFIABLE, category_contrasts
from gcpsig.alternatives.stratified import StratumContrast, stratum_mmd2
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    BurstInterEggCorrelationGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
)
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.features import phi_weight, stack_window_features, window_feature
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.paths.window import Window
from gcpsig.supervised import supplementary as sp
from gcpsig.supervised.period_rule import BlockSums, block_sums, feature_groups, run_period_test
from gcpsig.supervised.supplementary import (
    ORIGIN_TYPES,
    VALENCE_LABELS,
    VALENCE_UNASSIGNED,
    PeriodContrast,
    headline_contrast,
    origin_type_stratification,
    per_category_level1,
    per_event_contributions,
    run_sub_window_scan,
    sub_window_profile,
    subpath_signatures,
)
from gcpsig.supervised.test_a import run_test_a_on_features
from gcpsig.supervised.test_b import run_test_b_on_features

F64 = npt.NDArray[np.float64]
D = truncated_signature_dim(4, 5)
C = 0.5
_REASON = "unit test: the observed statistic only"
_T0 = datetime(2002, 3, 4, tzinfo=timezone.utc)


def _central(
    n_events: int = 12, per_event: int = 3, seed: int = 1, scale: float = 0.1
) -> StratumContrast:
    rng = np.random.default_rng(seed)
    ids = tuple(range(100, 100 + n_events))
    owners = tuple(e for e in ids for _ in range(per_event))
    return StratumContrast(
        name="pooled",
        event_ids=ids,
        baseline_event_ids=owners,
        events=rng.standard_normal((n_events, D)) * scale,
        baselines=rng.standard_normal((len(owners), D)) * scale,
    )


def _period_features(n_blocks: int = 8, seed: int = 2) -> list[F64]:
    """Each block's (6, tiles, D) raw tile features, blocks of one to four tiles."""
    rng = np.random.default_rng(seed)
    return [rng.standard_normal((6, 1 + b % 4, D)) * 0.1 for b in range(n_blocks)]


def _period(half: Any = "keep", n_blocks: int = 8, seed: int = 2) -> PeriodContrast:
    sums = block_sums(_period_features(n_blocks, seed), feature_groups(5))
    return PeriodContrast(tuple(range(200, 200 + n_blocks)), sums, half)


def _period_result(contrast: PeriodContrast) -> Any:
    return run_period_test(
        contrast.sums.at_c(C, depth=5),
        depth=5,
        n_permutations=20,
        seed=1,
        exploratory_reason=_REASON,
    )


def _test_a(contrast: StratumContrast) -> float:
    result = run_test_a_on_features(
        contrast.events,
        contrast.baselines,
        depth=5,
        T_seconds=900,
        c_phi=C,
        kernel="linear",
        B=10,
        seed=1,
        exploratory_reason=_REASON,
    )
    return float(result.mmd_squared)


# ---------------------------------------------------------------------------
# The reading
# ---------------------------------------------------------------------------


class TestTheReading:
    def test_the_carrying_rule_names_the_contrast(self) -> None:
        central, period = _central(), _period()
        assert headline_contrast(central, period, "central") is central
        assert headline_contrast(central, period, "period") is period
        with pytest.raises(ValueError):
            headline_contrast(central, None, "period")

    def test_the_central_reading_ignores_the_carrying_rule(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        central, period = _central(), _period()
        monkeypatch.setattr(sp, "HEADLINE_READING", "central")
        assert headline_contrast(central, period, "period") is central
        monkeypatch.setattr(sp, "HEADLINE_READING", "tiles")
        with pytest.raises(ValueError):
            headline_contrast(central, period, "central")

    def test_a_period_contrast_names_each_block_once(self) -> None:
        sums = _period().sums
        with pytest.raises(ValueError):
            PeriodContrast((1, 2), sums, "keep")
        with pytest.raises(ValueError):
            PeriodContrast((1,) * 8, sums, "keep")
        with pytest.raises(ValueError):
            PeriodContrast(tuple(range(8)), sums, "both")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# C1: the per-event contributions
# ---------------------------------------------------------------------------


class TestPerEventContributions:
    def test_at_the_central_rule_they_sum_to_test_as_statistic(self) -> None:
        """Oracle: Test A's own statistic (§6.1) on the same features at the same c."""
        contrast = _central()
        result = per_event_contributions(contrast, c_phi=C)
        headline = _test_a(contrast)
        assert result.statistic == pytest.approx(headline, rel=1e-12)
        assert sum(result.contributions) == pytest.approx(headline, rel=1e-10)
        assert result.reading == "central rule"

    def test_each_is_the_events_row_of_the_estimator(self) -> None:
        """Oracle: Gretton et al. (2012) eq. 3, written out here with loops. Event i's row is
        ``(1/n)[⟨xᵢ, mean of the other events⟩ − 2⟨xᵢ, ȳ⟩ + T_YY]``, ``T_YY`` the baseline
        pairs' mean inner product over j ≠ j'."""
        contrast = _central(n_events=5, per_event=2, seed=7)
        x = phi_weight(contrast.events, c=C, depth=5)
        y = phi_weight(contrast.baselines, c=C, depth=5)
        n, m = len(x), len(y)
        t_yy = sum(float(y[j] @ y[k]) for j in range(m) for k in range(m) if j != k) / (m * (m - 1))
        expected = {}
        for i in range(n):
            others = sum(x[k] for k in range(n) if k != i) / (n - 1)
            expected[contrast.event_ids[i]] = (
                float(x[i] @ others) - 2.0 * float(x[i] @ y.mean(axis=0)) + t_yy
            ) / n
        result = per_event_contributions(contrast, c_phi=C)
        for event, value in zip(result.event_ids, result.contributions, strict=True):
            assert value == pytest.approx(expected[event], rel=1e-10, abs=1e-15)

    @pytest.mark.parametrize("half", ["keep", "flip"])
    def test_at_the_period_rule_they_sum_to_the_carrying_halfs_statistic(self, half: Any) -> None:
        """Oracle: :func:`run_period_test`'s statistic for the half, on the same sums."""
        contrast = _period(half)
        result = per_event_contributions(contrast, c_phi=C)
        period = _period_result(contrast)
        expected = period.statistic_keep if half == "keep" else period.statistic_flip
        assert result.statistic == pytest.approx(expected, rel=1e-12)
        assert sum(result.contributions) == pytest.approx(expected, rel=1e-9)
        assert result.reading == f"period rule, {half} half"

    @pytest.mark.parametrize("half", ["keep", "flip"])
    def test_at_the_period_rule_each_is_the_events_tiles_rows(self, half: Any) -> None:
        """Oracle: §5.3's weighted estimator written out on the tiles themselves, not their sums.
        A tile of block b weighs aᵢ = n_b^(−½) / Σ_b √n_b among the event tiles and a fifth of
        that among the shadow tiles. Tile i's row is ``aᵢ Σ_{i'≠i} aᵢ'⟨xᵢ, xᵢ'⟩ / (1 − Σa²)
        − 2aᵢ⟨xᵢ, Σ bⱼyⱼ⟩ + aᵢ T_YY``, with ``T_YY = Σ_{j≠j'} bⱼbⱼ'⟨yⱼ, yⱼ'⟩ / (1 − Σb²)``; an
        event's contribution is its tiles' rows. Blocks of one to four tiles, so the event weight
        each block takes of ``T_YY`` is not one share each."""
        features = _period_features(n_blocks=6, seed=21)
        contrast = PeriodContrast(tuple(range(6)), block_sums(features, feature_groups(5)), half)
        columns = np.concatenate(feature_groups(5)[(0 if half == "keep" else 1) :: 2])
        x_rows, y_rows, a, b, owner = [], [], [], [], []
        total = sum(np.sqrt(f.shape[1]) for f in features)
        for block, f in enumerate(features):
            w = f.shape[1] ** -0.5
            weighted = phi_weight(f.reshape(-1, D), c=C, depth=5).reshape(f.shape)[:, :, columns]
            for t in range(f.shape[1]):
                x_rows.append(weighted[0, t])
                a.append(w / total)
                owner.append(block)
                for j in range(1, 6):
                    y_rows.append(weighted[j, t])
                    b.append(w / (5 * total))
        x, y = np.asarray(x_rows), np.asarray(y_rows)
        aw, bw = np.asarray(a), np.asarray(b)
        kxx, kyy = x @ x.T, y @ y.T
        t_yy = (bw @ kyy @ bw - np.sum(bw**2 * np.diag(kyy))) / (1 - np.sum(bw**2))
        rows = (
            aw * (kxx @ aw - aw * np.diag(kxx)) / (1 - np.sum(aw**2))
            - 2 * aw * (x @ (y.T @ bw))
            + aw * t_yy
        )
        expected = {e: float(rows[np.asarray(owner) == e].sum()) for e in range(6)}
        result = per_event_contributions(contrast, c_phi=C)
        for event, value in zip(result.event_ids, result.contributions, strict=True):
            assert value == pytest.approx(expected[event], rel=1e-9, abs=1e-15)

    def test_one_tile_a_block_is_the_central_rule_on_the_same_rows(self) -> None:
        """With one tile a block every tile weighs the same, so the period rule's two halves
        together are the central rule's unweighted statistic on the event tiles against the
        shadow tiles, event by event (the linear kernel adds over coordinates)."""
        rng = np.random.default_rng(5)
        features = [rng.standard_normal((6, 1, D)) * 0.1 for _ in range(7)]
        sums = block_sums(features, feature_groups(5))
        ids = tuple(range(7))
        keep = per_event_contributions(PeriodContrast(ids, sums, "keep"), c_phi=C)
        flip = per_event_contributions(PeriodContrast(ids, sums, "flip"), c_phi=C)
        central = StratumContrast(
            name="pooled",
            event_ids=ids,
            baseline_event_ids=tuple(b for b in ids for _ in range(5)),
            events=np.vstack([f[0, 0] for f in features]),
            baselines=np.vstack([f[j, 0] for f in features for j in range(1, 6)]),
        )
        whole = per_event_contributions(central, c_phi=C)
        by_event = dict(zip(keep.event_ids, keep.contributions, strict=True))
        for event, value in zip(flip.event_ids, flip.contributions, strict=True):
            by_event[event] += value
        for event, value in zip(whole.event_ids, whole.contributions, strict=True):
            assert by_event[event] == pytest.approx(value, rel=1e-9, abs=1e-15)

    def test_a_few_carrying_events_rank_first_and_carry_the_statistic(self) -> None:
        """C1's purpose (§7.8-C1): a rejection carried by a few events shows as a few large
        contributions. Three events of twenty share a shift on every coordinate; the rest are
        null. Each carrying event's row holds its products with the other two. Measured before
        the bounds were set: the three carry 0.990 of the statistic, the third 52 times the
        median."""
        contrast = _central(n_events=20, per_event=4, seed=3)
        events = contrast.events.copy()
        events[[2, 7, 15]] += 0.5
        planted = StratumContrast(
            "pooled", contrast.event_ids, contrast.baseline_event_ids, events, contrast.baselines
        )
        result = per_event_contributions(planted, c_phi=C)
        carriers = {contrast.event_ids[k] for k in (2, 7, 15)}
        assert set(result.event_ids[:3]) == carriers
        assert sum(result.contributions[:3]) > 0.8 * result.statistic
        assert result.contributions[2] > 10 * abs(result.median)

    def test_one_shifted_event_does_not_carry_it(self) -> None:
        """The estimator's property the figure is read under: the unbiased MMD² leaves out each
        event's product with itself, so a shift in one event alone enters neither its own row nor,
        in expectation, the statistic. Had the row held the event's product with itself it would
        be about ‖δ‖²/n² (1.05 of it here). Measured on this seed before the bound was set: the
        row is −0.071 of ‖δ‖²/n² and the statistic 0.018 of it, while the same shift in every
        event gives a statistic of 1.000 ‖δ‖²."""
        contrast = _central(n_events=20, per_event=4, seed=3)
        events = contrast.events.copy()
        events[7] += 0.5
        alone = StratumContrast(
            "pooled", contrast.event_ids, contrast.baseline_event_ids, events, contrast.baselines
        )
        result = per_event_contributions(alone, c_phi=C)
        shift = float(np.sum(phi_weight(np.full((1, D), 0.5), c=C, depth=5) ** 2))
        row = result.contributions[result.event_ids.index(contrast.event_ids[7])]
        assert abs(row) < 0.3 * shift / 20**2
        assert abs(result.statistic) < 0.3 * shift / 20**2

    def test_they_are_ranked_largest_first_ties_by_id(self) -> None:
        contrast = _central(n_events=6, seed=4)
        events = contrast.events.copy()
        events[4] = events[1]  # two identical events: identical rows, identical contributions
        tied = StratumContrast(
            "pooled", contrast.event_ids, contrast.baseline_event_ids, events, contrast.baselines
        )
        result = per_event_contributions(tied, c_phi=C)
        assert list(result.contributions) == sorted(result.contributions, reverse=True)
        a, b = result.event_ids.index(101), result.event_ids.index(104)
        assert result.contributions[a] == result.contributions[b]
        assert a < b
        assert result.smallest == min(result.contributions)
        assert result.median == float(np.median(result.contributions))

    def test_refusals(self) -> None:
        contrast = _central()
        with pytest.raises(ValueError):
            per_event_contributions(contrast, c_phi=0.0)
        doubled = StratumContrast(
            "pooled",
            (*contrast.event_ids[:-1], contrast.event_ids[0]),
            contrast.baseline_event_ids,
            contrast.events,
            contrast.baselines,
        )
        with pytest.raises(ValueError):
            per_event_contributions(doubled, c_phi=C)
        with pytest.raises(ValueError):
            per_event_contributions(_period(n_blocks=1), c_phi=C)


# ---------------------------------------------------------------------------
# C2: the per-category level-1 MMD
# ---------------------------------------------------------------------------


def _codings(ids: tuple[int, ...]) -> tuple[dict[int, str], dict[int, str]]:
    category = {e: (*CATEGORIES, UNCLASSIFIABLE)[k % 4] for k, e in enumerate(ids)}
    valence = {e: (*VALENCE_LABELS, VALENCE_UNASSIGNED)[k % 3] for k, e in enumerate(ids)}
    return category, valence


class TestPerCategoryLevel1:
    def test_the_pooled_reading_is_test_bs_level_1(self) -> None:
        """Oracle: Test B's level-1 statistic on the same features at the same c (§6.2)."""
        contrast = _central(n_events=16)
        category, valence = _codings(contrast.event_ids)
        result = per_category_level1(contrast, category_of=category, valence_of=valence, c_phi=C)
        test_b = run_test_b_on_features(
            contrast.events,
            contrast.baselines,
            depth=5,
            T_seconds=900,
            c_phi=C,
            B=10,
            seed=1,
            exploratory_reason=_REASON,
        )
        assert result.pooled == pytest.approx(test_b.level_mmd_squared[1], rel=1e-12)

    def test_at_the_period_rule_the_pooled_reading_is_its_level_1(self) -> None:
        """Oracle: the period rule's level-1 statistic, both halves (Test B's level, §6.2)."""
        contrast = _period("flip")
        category, valence = _codings(contrast.event_ids)
        result = per_category_level1(contrast, category_of=category, valence_of=valence, c_phi=C)
        assert result.pooled == pytest.approx(
            _period_result(contrast).level_statistics[0], rel=1e-12
        )

    def test_a_category_is_section_6_9_3s_restriction(self) -> None:
        """Oracle: :func:`category_contrasts`, the battery's split, then level 1 of the φ-weighted
        features there: each category's events against their own matched baselines."""
        contrast = _central(n_events=24, per_event=2, seed=9)
        category, valence = _codings(contrast.event_ids)
        result = per_category_level1(contrast, category_of=category, valence_of=valence, c_phi=C)
        strata, counts = category_contrasts(
            contrast.event_ids,
            contrast.baseline_event_ids,
            contrast.events,
            contrast.baselines,
            category,
        )
        assert [s.name for s in result.categories] == list(CATEGORIES)
        for mine, theirs in zip(result.categories, strata, strict=True):
            expected = linear_mmd_squared(
                phi_weight(theirs.events, c=C, depth=5)[:, :4],
                phi_weight(theirs.baselines, c=C, depth=5)[:, :4],
            )
            assert mine.statistic == pytest.approx(expected, rel=1e-12)
            assert mine.n_events == len(theirs.event_ids)
            assert mine.n_baselines == len(theirs.baseline_event_ids)
        assert result.n_unclassifiable == counts[UNCLASSIFIABLE] == 6
        assert [s.name for s in result.valence] == list(VALENCE_LABELS)
        assert result.n_valence_unassigned == 8

    def test_a_bidirectional_push_cancels_pooled_and_not_within(self) -> None:
        """C2's purpose (§7.8-C2): a mean shift of +δ in one category's events and −δ in
        another's cancels in the pooled level-1 statistic and not within either category.
        Synthetic windows at 300 s, eight eggs, δ = 0.15σ per trial, so the network shift is
        0.42σ a second; features by §5.1's own map. Measured before the bound was set: pooled
        −0.071, within 0.718 and 1.014."""
        n, per = 12, 2
        up = MeanShiftGenerator(0.15)
        down = MeanShiftGenerator(-0.15)
        null = BinomialNullGenerator()

        def window(sums: npt.NDArray[np.float32], k: int) -> Window:
            return Window(
                _T0 + timedelta(hours=k), 300, tuple(range(8)), sums, np.ones((300, 8), bool)
            )

        events = [window((up if k % 2 else down).generate(300, 8, seed=k), k) for k in range(n)]
        baselines = [window(null.generate(300, 8, seed=500 + k), 50 + k) for k in range(n * per)]
        ids = tuple(range(n))
        contrast = StratumContrast(
            "pooled",
            ids,
            tuple(e for e in ids for _ in range(per)),
            stack_window_features(events, tau=3, depth=5),
            stack_window_features(baselines, tau=3, depth=5),
        )
        category = {e: CATEGORIES[1] if e % 2 else CATEGORIES[0] for e in ids}
        valence = {e: VALENCE_LABELS[0] if e % 2 else VALENCE_LABELS[1] for e in ids}
        result = per_category_level1(contrast, category_of=category, valence_of=valence, c_phi=C)
        within = [s.statistic for s in result.categories[:2]]
        assert all(w is not None and w > 5 * abs(result.pooled) for w in within)
        assert result.categories[2].statistic is None  # no event of the third category
        assert [s.statistic for s in result.valence] == pytest.approx(within[::-1])

    def test_codings_are_checked(self) -> None:
        contrast = _central(n_events=8)
        category, valence = _codings(contrast.event_ids)
        missing = dict(category)
        del missing[contrast.event_ids[0]]
        with pytest.raises(ValueError):
            per_category_level1(contrast, category_of=missing, valence_of=valence, c_phi=C)
        with pytest.raises(ValueError):
            per_category_level1(
                contrast,
                category_of={**category, contrast.event_ids[0]: "sporting"},
                valence_of=valence,
                c_phi=C,
            )
        with pytest.raises(ValueError):
            per_category_level1(
                contrast,
                category_of=category,
                valence_of={**valence, contrast.event_ids[0]: "neutral"},
                c_phi=C,
            )

    def test_a_stratum_of_one_event_has_no_statistic(self) -> None:
        contrast = _central(n_events=6)
        category = dict.fromkeys(contrast.event_ids, CATEGORIES[0])
        category[contrast.event_ids[0]] = CATEGORIES[1]
        valence = dict.fromkeys(contrast.event_ids, VALENCE_LABELS[0])
        result = per_category_level1(contrast, category_of=category, valence_of=valence, c_phi=C)
        assert result.categories[1].n_events == 1 and result.categories[1].statistic is None
        assert result.categories[0].statistic is not None


# ---------------------------------------------------------------------------
# B1: the origin-type stratification
# ---------------------------------------------------------------------------


class TestOriginTypeStratification:
    def _origin(self, ids: tuple[int, ...]) -> dict[int, str]:
        return {e: ORIGIN_TYPES[k % 2] for k, e in enumerate(ids)}

    def test_at_the_central_rule_a_stratum_is_the_batterys_stratum_mmd2(self) -> None:
        """Oracle: :func:`stratum_mmd2` (§6.9.3's Test A by stratum) on the same split, and
        Test A's statistic for the pooled reading."""
        contrast = _central(n_events=14, per_event=3, seed=11)
        origin = self._origin(contrast.event_ids)
        result = origin_type_stratification(contrast, origin_of=origin, c_phi=C)
        assert result.pooled == pytest.approx(_test_a(contrast), rel=1e-12)
        for stratum in (result.localised, result.diffuse):
            rows = np.asarray([origin[e] == stratum.name for e in contrast.event_ids])
            owners = np.asarray([origin[e] == stratum.name for e in contrast.baseline_event_ids])
            expected = stratum_mmd2(
                StratumContrast(
                    stratum.name,
                    tuple(np.asarray(contrast.event_ids)[rows]),
                    tuple(np.asarray(contrast.baseline_event_ids)[owners]),
                    contrast.events[rows],
                    contrast.baselines[owners],
                ),
                depth=5,
                c_phi=C,
            )
            assert stratum.statistic == expected
        assert result.difference == pytest.approx(
            result.localised.statistic - result.diffuse.statistic  # type: ignore[operator]
        )

    def test_at_the_period_rule_a_stratum_is_the_rule_on_its_blocks(self) -> None:
        """Oracle: :func:`run_period_test` on the stratum's own blocks, the carrying half."""
        contrast = _period("keep", n_blocks=10)
        origin = self._origin(contrast.event_ids)
        result = origin_type_stratification(contrast, origin_of=origin, c_phi=C)
        assert result.pooled == pytest.approx(_period_result(contrast).statistic_keep, rel=1e-12)
        for stratum in (result.localised, result.diffuse):
            rows = np.asarray([origin[e] == stratum.name for e in contrast.event_ids])
            sub = BlockSums(
                contrast.sums.sums[rows], contrast.sums.squares[rows], contrast.sums.n_tiles[rows]
            )
            expected = run_period_test(
                sub.at_c(C, depth=5), depth=5, n_permutations=10, seed=1, exploratory_reason=_REASON
            ).statistic_keep
            assert stratum.statistic == pytest.approx(expected, rel=1e-12)
            assert stratum.n_events == 5 and stratum.n_baselines == 25

    def test_an_effect_in_localised_events_reads_as_a_positive_difference(self) -> None:
        """B1's purpose: an effect present only in one origin type shows in that stratum. Measured
        before the bound was set: localised 0.0102, diffuse −0.00007."""
        contrast = _central(n_events=20, per_event=3, seed=13)
        origin = self._origin(contrast.event_ids)
        events = contrast.events.copy()
        localised = np.asarray([origin[e] == "localised" for e in contrast.event_ids])
        events[localised] += 0.05
        planted = StratumContrast(
            "pooled", contrast.event_ids, contrast.baseline_event_ids, events, contrast.baselines
        )
        result = origin_type_stratification(planted, origin_of=origin, c_phi=C)
        assert result.difference is not None and result.difference > 0
        in_stratum, other = result.localised.statistic, result.diffuse.statistic
        assert in_stratum is not None and other is not None
        assert in_stratum > 5 * abs(other)

    def test_the_coding_is_checked(self) -> None:
        contrast = _central(n_events=6)
        with pytest.raises(ValueError):
            origin_type_stratification(
                contrast, origin_of=dict.fromkeys(contrast.event_ids, "global"), c_phi=C
            )
        with pytest.raises(ValueError):
            origin_type_stratification(contrast, origin_of={}, c_phi=C)

    def test_an_empty_stratum_leaves_the_difference_unread(self) -> None:
        contrast = _central(n_events=6)
        result = origin_type_stratification(
            contrast, origin_of=dict.fromkeys(contrast.event_ids, "diffuse"), c_phi=C
        )
        assert result.localised.statistic is None and result.difference is None
        assert result.diffuse.statistic == pytest.approx(result.pooled)


# ---------------------------------------------------------------------------
# A2: the sub-window scan
# ---------------------------------------------------------------------------


def _window(sums: npt.NDArray[np.floating], k: int, gap: tuple[int, int] | None = None) -> Window:
    arr = np.asarray(sums, dtype=np.float32).copy()
    valid = np.ones(arr.shape, dtype=bool)
    if gap is not None:
        valid[gap[0] : gap[1], :] = False
        arr[gap[0] : gap[1], :] = np.nan
    return Window(_T0 + timedelta(hours=k), arr.shape[0], tuple(range(arr.shape[1])), arr, valid)


def _null(k: int, n_seconds: int = 900, n_eggs: int = 10, **kw: Any) -> Window:
    return _window(BinomialNullGenerator().generate(n_seconds, n_eggs, seed=3000 + k), k, **kw)


class TestTheScanReadsSection51sSubpaths:
    def test_its_subpaths_average_to_test_as_feature(self) -> None:
        """Oracle: §5.1's feature map (:func:`window_feature`), the mean of these rows."""
        window = _null(1, n_seconds=300)
        rows = subpath_signatures(window)
        assert rows is not None and rows.shape == (100, D)
        np.testing.assert_allclose(
            rows.mean(axis=0), window_feature(window, tau=3, depth=5), rtol=1e-12, atol=1e-15
        )

    def test_a_window_with_an_incomplete_subpath_is_not_scanned(self) -> None:
        """§6.6's floor (amendment 2026-11-27, second entry), read for the scan's maximum."""
        assert subpath_signatures(_null(2, n_seconds=300, gap=(10, 11))) is None
        assert sub_window_profile(_null(2, n_seconds=300, gap=(10, 11)), c_phi=C) is None

    def test_each_position_is_the_unbiased_mmd2_of_inside_against_outside(self) -> None:
        """Oracle: Gretton et al. (2012) eq. 3, written out here on the sub-paths in the
        sub-window against the rest, for three positions; 261 positions at 900 s."""
        window = _null(3)
        profile = sub_window_profile(window, c_phi=C)
        rows = subpath_signatures(window)
        assert profile is not None and rows is not None
        assert profile.shape == (261,)
        x = phi_weight(rows, c=C, depth=5)
        for k in (0, 130, 260):
            a, b = x[k : k + 40], np.vstack([x[:k], x[k + 40 :]])
            n, m = len(a), len(b)
            ka, kb, kab = a @ a.T, b @ b.T, a @ b.T
            expected = (
                (ka.sum() - np.trace(ka)) / (n * (n - 1))
                + (kb.sum() - np.trace(kb)) / (m * (m - 1))
                - 2.0 * kab.sum() / (n * m)
            )
            assert profile[k] == pytest.approx(expected, rel=1e-10, abs=1e-16)

    def test_a_window_too_short_to_leave_a_rest_is_refused(self) -> None:
        with pytest.raises(ValueError):
            sub_window_profile(_null(4, n_seconds=123), c_phi=C)


class TestTheScan:
    def _ids(self, n: int, per: int) -> tuple[list[int], list[int]]:
        events = list(range(n))
        return events, [e for e in events for _ in range(per)]

    def test_it_finds_a_burst_and_sets_it_above_the_matched_maxima(self) -> None:
        """A2's purpose: a 60-s burst of inter-egg correlation 0.5 (generator (ii) in one run,
        window mean ρ = 1/30) sits in the event's maximum sub-window, and the events' maxima
        sit above their baselines'. Null baselines, ten eggs. Measured before the bounds were
        set: offsets 729, 321, 318, 231 s against burst starts 775, 312, 337, 279 s, and a
        standardised difference of 95."""
        generator = BurstInterEggCorrelationGenerator(rho=1.0 / 30.0, burst_seconds=60)
        events = [_window(generator.generate(900, 10, seed=k), k) for k in range(4)]
        starts = [int(np.flatnonzero(generator.rho_path(900, 10, seed=k))[0]) for k in range(4)]
        baselines = [_null(10 + k) for k in range(8)]
        ids, owners = self._ids(4, 2)
        result = run_sub_window_scan(
            events, baselines, event_ids=ids, baseline_event_ids=owners, c_phi=C
        )
        assert len(result.events) == 4 and not result.events_left_out
        for scan, start in zip(result.events, starts, strict=True):
            # The maximum sub-window holds the burst: it starts at most 60 s after it and ends
            # after it starts.
            assert start - 120 < scan.offset_seconds <= start + 60
            assert scan.maximum > max(scan.baseline_maxima)
        assert result.standardised_difference is not None and result.standardised_difference > 3

    def test_a_window_long_dispersion_change_raises_it_too(self) -> None:
        """A disclosed property of the matched maxima (``SCAN_REFERENCE``): an effect spread
        evenly over the window that widens the sub-path features' spread raises every position's
        noise, so the maximum, and the events' maxima sit above the baselines' as a burst's do.
        Measured before the bound was set: ρ = 0.3 throughout gave a standardised difference of
        374. The scan is read beside Test A, which reads a window-long effect."""
        generator = InterEggCorrelationGenerator(rho=0.3)
        events = [_window(generator.generate(900, 10, seed=k), k) for k in range(4)]
        baselines = [_null(20 + k) for k in range(8)]
        ids, owners = self._ids(4, 2)
        result = run_sub_window_scan(
            events, baselines, event_ids=ids, baseline_event_ids=owners, c_phi=C
        )
        assert result.standardised_difference is not None
        assert result.standardised_difference > 10

    def test_the_comparison_is_matched_event_by_event(self) -> None:
        """Unequal baselines per event make the matched mean differ from the pooled one; the
        result reads the matched mean, and the difference is the two means'."""
        events = [_null(30 + k, n_seconds=300) for k in range(3)]
        baselines = [_null(40 + k, n_seconds=300) for k in range(6)]
        owners = [0, 1, 1, 2, 2, 2]
        result = run_sub_window_scan(
            events, baselines, event_ids=[0, 1, 2], baseline_event_ids=owners, c_phi=C
        )
        maxima = [float(sub_window_profile(w, c_phi=C).max()) for w in baselines]  # type: ignore[union-attr]
        matched = float(np.mean([maxima[0], np.mean(maxima[1:3]), np.mean(maxima[3:])]))
        assert result.matched_baseline_mean_maximum == pytest.approx(matched)
        assert not np.isclose(matched, np.mean(maxima))
        event_mean = float(np.mean([s.maximum for s in result.events]))
        assert result.event_mean_maximum == pytest.approx(event_mean)
        assert result.difference == pytest.approx(event_mean - matched)
        assert result.baseline_maximum_sd == pytest.approx(np.std(maxima, ddof=1))
        assert result.standardised_difference == pytest.approx(
            (event_mean - matched) / np.std(maxima, ddof=1)
        )
        assert [s.baseline_maxima for s in result.events][1] == pytest.approx(maxima[1:3])

    def test_windows_not_scanned_are_left_out_and_counted(self) -> None:
        events = [
            _null(50, n_seconds=300),
            _null(51, n_seconds=300, gap=(5, 6)),
            _null(52, n_seconds=300),
        ]
        baselines = [
            _null(60, n_seconds=300),
            _null(61, n_seconds=300),
            _null(62, n_seconds=300, gap=(100, 101)),
            _null(63, n_seconds=300),
        ]
        owners = [0, 1, 2, 2]
        result = run_sub_window_scan(
            events, baselines, event_ids=[0, 1, 2], baseline_event_ids=owners, c_phi=C
        )
        assert [s.event_id for s in result.events] == [0, 2]
        assert result.events_left_out == (1,)
        assert result.n_baselines_left_out == 2  # event 1's, and event 2's gapped one
        assert len(result.events[1].baseline_maxima) == 1

    def test_an_event_with_no_scanned_baseline_is_left_out(self) -> None:
        events = [_null(70, n_seconds=300), _null(71, n_seconds=300)]
        baselines = [_null(72, n_seconds=300, gap=(0, 1)), _null(73, n_seconds=300)]
        result = run_sub_window_scan(
            events, baselines, event_ids=[0, 1], baseline_event_ids=[0, 1], c_phi=C
        )
        assert result.events_left_out == (0,)
        assert result.baseline_maximum_sd is None and result.standardised_difference is None

    def test_ids_are_checked(self) -> None:
        events = [_null(80, n_seconds=300)]
        baselines = [_null(81, n_seconds=300)]
        with pytest.raises(ValueError):
            run_sub_window_scan(
                events, baselines, event_ids=[0, 1], baseline_event_ids=[0], c_phi=C
            )
        with pytest.raises(ValueError):
            run_sub_window_scan(events, baselines, event_ids=[0], baseline_event_ids=[5], c_phi=C)
        with pytest.raises(ValueError):
            run_sub_window_scan(events, baselines, event_ids=[0], baseline_event_ids=[], c_phi=C)

    def test_the_result_carries_no_p(self) -> None:
        fields = set(sp.SubWindowScanResult.__dataclass_fields__)
        fields |= set(sp.PerEventContributions.__dataclass_fields__)
        fields |= set(sp.CategoryLevel1.__dataclass_fields__)
        fields |= set(sp.OriginStratification.__dataclass_fields__)
        assert not {f for f in fields if f == "p" or f.startswith("p_") or f.endswith("_p")}
