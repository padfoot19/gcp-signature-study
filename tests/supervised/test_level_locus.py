"""Tests for ``gcpsig.supervised.level_locus`` — the §7.6 level-locus rule.

Oracle: the decision table in ``docs/preregistration_design_notes.md`` 2026-09-17 and
2026-09-18, quoted here so the expected values can be checked without re-deriving them:

    correlation  := level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15 ∧ persistence share < 0.5
                    (c = 0.5, L = 5)
    directional  := odd_share ≥ 0.5
    level-share  := level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15   (the 2026-08-24 region)
    directional ∧ level-share → neither, whatever the persistence share (amendment 2026-10-01,
                                fourth entry: the tie-break read the adopted correlation region)
    correlation only → correlation;  directional only → directional
    total MMD² ≤ 0 → neither

Boundaries are probed with exactly-representable offsets (``2**-20``), not ``1e-9``, per
``docs/testing_instructions.md`` §6.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.level_locus import (
    CORRELATION_LEVEL2_MIN,
    CORRELATION_LEVEL5_MAX,
    DIRECTIONAL_ODD_SHARE_MIN,
    PERSISTENCE_SHARE_MAX,
    LevelLocus,
    LocusQuantities,
    classify_level_locus,
    in_correlation_region,
    in_directional_region,
    in_level_share_region,
    level_share_region_rate,
)
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features

from .conftest import SUB_FLOOR_TEST

EPS = 2.0**-20


def _result(
    *,
    l2: float = 0.0,
    l5: float = 0.0,
    odd: float = 0.0,
    persistence: float = 0.0,
    total: float = 1.0,
    depth: int = 5,
    c_phi: float = 0.5,
    sub_window_tau: int | None = 3,
) -> TestBResult:
    shares = dict.fromkeys(range(1, depth + 1), 0.0)
    shares[2] = l2
    if depth >= 5:
        shares[5] = l5
    return TestBResult(
        level_mmd_squared={n: shares[n] * total for n in shares},
        level_p_values=dict.fromkeys(shares, 1.0),
        level_p_values_unadjusted=dict.fromkeys(shares, 1.0),
        total_mmd_squared=total,
        level_share=shares,
        level_share_unscaled=shares,
        level_mmd_squared_odd=dict.fromkeys(shares, 0.0),
        odd_share=odd,
        odd_share_unscaled=odd,
        level2_contemporaneous_excess=1.0 - persistence,
        level2_persistent_excess=persistence,
        persistence_share=persistence,
        lag_excess={},
        lag_excess_covariance=np.empty((0, 0)),
        lag_decay_ratio=float("nan"),
        permutation_distribution_max=np.zeros(1),
        B=1,
        depth=depth,
        T_seconds=900,
        c_phi=c_phi,
        n_event_paths=2,
        n_baseline_paths=2,
        sub_window_tau=sub_window_tau,
    )


class TestDecisionTable:
    def test_the_thresholds_are_the_ones_the_design_note_fixes(self) -> None:
        assert (
            CORRELATION_LEVEL2_MIN,
            CORRELATION_LEVEL5_MAX,
            PERSISTENCE_SHARE_MAX,
            DIRECTIONAL_ODD_SHARE_MIN,
        ) == (0.25, 0.15, 0.5, 0.5)

    def test_a_correlational_profile_that_persists_is_not_correlation(self) -> None:
        # The sign-mixed push (π = 2/3) and within-egg temporal correlation (π = 1) carry the
        # coherence level profile and read "correlation" under the 2026-08-24 rule.
        assert (
            classify_level_locus(_result(l2=0.49, l5=0.04, persistence=0.668)) is LevelLocus.NEITHER
        )
        assert (
            classify_level_locus(_result(l2=0.48, l5=0.05, persistence=1.0)) is LevelLocus.NEITHER
        )
        # Mildly persistent inter-egg correlation (shared factor AR 0.2, π = 0.23) keeps the label.
        assert (
            classify_level_locus(_result(l2=0.47, l5=0.05, persistence=0.233))
            is LevelLocus.CORRELATION
        )

    def test_a_correlational_profile_with_no_sign_breaking_part_is_correlation(self) -> None:
        assert classify_level_locus(_result(l2=0.46, l5=0.05, odd=0.0)) is LevelLocus.CORRELATION

    def test_a_mostly_sign_breaking_difference_is_directional_whatever_the_level_profile(
        self,
    ) -> None:
        # The GCP-scale shift profile that the retired level-5 cut routed to "neither":
        # shares [0.43, 0.11, 0.35, 0.05, 0.07], odd share ≈ 1.
        assert classify_level_locus(_result(l2=0.11, l5=0.07, odd=0.9999)) is LevelLocus.DIRECTIONAL
        # The 1σ profile the retired cut was calibrated on still reads directional.
        assert (
            classify_level_locus(_result(l2=0.001, l5=0.855, odd=0.855)) is LevelLocus.DIRECTIONAL
        )

    def test_a_profile_both_regions_claim_is_neither(self) -> None:
        assert classify_level_locus(_result(l2=0.27, l5=0.06, odd=0.52)) is LevelLocus.NEITHER

    def test_the_tie_break_reads_the_level_share_region_not_the_adopted_one(self) -> None:
        """A persistent profile the conjunct removed still abstains when it is also directional.

        Review I2 (chunk 5): the tie-break read the adopted correlation region, so this profile —
        level shares in the 2026-08-24 region, π ≥ 0.5, odd ≥ 0.5 — read DIRECTIONAL, where both
        verified rules read neither. The measured case: within-egg AR 0.02, shares
        [0.633, 0.252, 0.118, 0.003, −0.006], odd 0.882, π 0.879.
        """
        persistent = _result(l2=0.252, l5=-0.006, odd=0.882, persistence=0.879)
        assert not in_correlation_region(persistent) and in_directional_region(persistent)
        assert in_level_share_region(persistent)
        assert classify_level_locus(persistent) is LevelLocus.NEITHER
        # The same odd share outside the level-share region is directional.
        assert (
            classify_level_locus(_result(l2=0.24, l5=-0.006, odd=0.882, persistence=0.879))
            is LevelLocus.DIRECTIONAL
        )

    def test_the_level_share_region_is_the_correlation_region_without_the_conjunct(self) -> None:
        for persistence in (0.0, 0.49, 0.5, 1.0):
            r = _result(l2=0.3, l5=0.1, persistence=persistence)
            assert in_level_share_region(r)
            assert in_correlation_region(r) is (persistence < PERSISTENCE_SHARE_MAX)
        assert not in_level_share_region(_result(l2=0.25 - EPS, l5=0.1))
        assert not in_level_share_region(_result(l2=0.3, l5=0.15 + EPS))
        assert not in_level_share_region(_result(l2=0.3, l5=0.1, total=0.0))

    def test_a_profile_neither_region_claims_is_neither(self) -> None:
        assert classify_level_locus(_result(l2=0.20, l5=0.30, odd=0.30)) is LevelLocus.NEITHER

    def test_a_non_positive_total_is_neither_even_with_directional_numbers(self) -> None:
        assert (
            classify_level_locus(_result(l2=0.0, l5=0.0, odd=0.9, total=0.0)) is LevelLocus.NEITHER
        )
        assert (
            classify_level_locus(_result(l2=0.46, l5=0.05, odd=0.0, total=-1e-6))
            is LevelLocus.NEITHER
        )


class TestBoundaries:
    """Each bound is inclusive, and moves by one representable step."""

    def test_level2_bound(self) -> None:
        at = _result(l2=CORRELATION_LEVEL2_MIN, l5=0.05)
        below = _result(l2=CORRELATION_LEVEL2_MIN - EPS, l5=0.05)
        assert classify_level_locus(at) is LevelLocus.CORRELATION
        assert classify_level_locus(below) is LevelLocus.NEITHER

    def test_level5_bound(self) -> None:
        at = _result(l2=0.46, l5=CORRELATION_LEVEL5_MAX)
        above = _result(l2=0.46, l5=CORRELATION_LEVEL5_MAX + EPS)
        assert classify_level_locus(at) is LevelLocus.CORRELATION
        assert classify_level_locus(above) is LevelLocus.NEITHER

    def test_odd_share_bound(self) -> None:
        at = _result(l2=0.1, l5=0.1, odd=DIRECTIONAL_ODD_SHARE_MIN)
        below = _result(l2=0.1, l5=0.1, odd=DIRECTIONAL_ODD_SHARE_MIN - EPS)
        assert classify_level_locus(at) is LevelLocus.DIRECTIONAL
        assert classify_level_locus(below) is LevelLocus.NEITHER

    def test_persistence_bound_is_strict(self) -> None:
        """ "The fresh-each-second part is the majority": exactly half persistent is not."""
        at = _result(l2=0.46, l5=0.05, persistence=PERSISTENCE_SHARE_MAX)
        below = _result(l2=0.46, l5=0.05, persistence=PERSISTENCE_SHARE_MAX - EPS)
        assert classify_level_locus(at) is LevelLocus.NEITHER
        assert classify_level_locus(below) is LevelLocus.CORRELATION

    def test_the_tie_break_turns_on_the_same_odd_share_bound(self) -> None:
        both = _result(l2=0.46, l5=0.05, odd=DIRECTIONAL_ODD_SHARE_MIN)
        only_correlation = _result(l2=0.46, l5=0.05, odd=DIRECTIONAL_ODD_SHARE_MIN - EPS)
        assert classify_level_locus(both) is LevelLocus.NEITHER
        assert classify_level_locus(only_correlation) is LevelLocus.CORRELATION


class TestRefusals:
    def test_rejects_a_depth_the_cuts_are_not_defined_at(self) -> None:
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, depth=6))
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, depth=4))

    def test_rejects_a_c_the_cuts_are_not_defined_at(self) -> None:
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, c_phi=1.0))

    @pytest.mark.parametrize("tau", [15, None])
    def test_rejects_a_sub_path_scale_the_cuts_are_not_defined_at(self, tau: int | None) -> None:
        """K5 (chunk 5; amendment 2026-10-01, second entry): §7.6 reads the headline τ_s = 3 only.

        Oracle: the persistence conjunct is defined on 3-second sub-paths and every cut was
        measured at τ_s = 3. A τ_s = 15 result read "directional" with no refusal; one whose τ_s
        was never named cannot be told from it.
        """
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, sub_window_tau=tau))
        for predicate in (in_correlation_region, in_directional_region):
            with pytest.raises(ValueError):
                predicate(_result(l2=0.46, l5=0.05, sub_window_tau=tau))

    def test_rejects_a_result_without_a_sign_flip_split(self) -> None:
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, odd=float("nan")))

    def test_rejects_a_result_without_a_persistence_split(self) -> None:
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, persistence=float("nan")))

    @pytest.mark.parametrize("predicate", [in_correlation_region, in_directional_region])
    def test_each_region_predicate_refuses_on_its_own(self, predicate: object) -> None:
        """The predicates are entry points too — the verifications read them directly."""
        assert callable(predicate)
        with pytest.raises(ValueError):
            predicate(_result(l2=0.46, l5=0.05, c_phi=1.0))
        with pytest.raises(ValueError):
            predicate(_result(l2=0.46, l5=0.05, persistence=float("nan")))

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("which", ["total", "level 2", "level 5", "odd", "persistence"])
    def test_rejects_a_quantity_that_is_not_finite(self, which: str, bad: float) -> None:
        """Until 2026-12-15 a NaN total or share read ``neither``, and an infinite total was read
        as a positive one, through the rule and each region predicate alike. Mirror: the same
        result, finite, reads ``correlation``."""
        clean = _result(l2=0.46, l5=0.05)
        assert classify_level_locus(clean) is LevelLocus.CORRELATION
        broken = {
            "total": dataclasses.replace(clean, total_mmd_squared=bad),
            "level 2": dataclasses.replace(clean, level_share={**clean.level_share, 2: bad}),
            "level 5": dataclasses.replace(clean, level_share={**clean.level_share, 5: bad}),
            "odd": dataclasses.replace(clean, odd_share=bad),
            "persistence": dataclasses.replace(clean, persistence_share=bad),
        }[which]
        for read in (classify_level_locus, in_correlation_region, in_directional_region):
            with pytest.raises(ValueError):
                read(broken)

    def test_the_refusal_is_not_a_rejection_of_everything(self) -> None:
        """Mirror case (§2.6): a result at the defined point classifies rather than raising."""
        classify_level_locus(_result(l2=0.46, l5=0.05))


def _rows(
    rng: np.random.Generator, n: int, *, scale: float = 1.0, shift: float = 0.0
) -> npt.NDArray[np.float64]:
    return np.vstack(
        [
            subpath_expected_signature(scale * rng.standard_normal(300) + shift, tau=3, depth=5)
            for _ in range(n)
        ]
    )


class TestThroughTheRealEntryPoint:
    """Test B's split, read by the rule, on §5.1 features — the path the verification takes.

    Probabilistic, fixed-seed; margins measured before the assertions were written (five
    seeds): coherence ``|odd_share| ≤ 0.021`` with level-2 share 0.33–0.41; a shift of 0.1
    per second ``odd_share ≥ 0.990`` with level-5 share 0.05–0.09.
    """

    def test_a_consistent_shift_is_directional_and_the_retired_cut_would_have_missed_it(
        self,
    ) -> None:
        rng = np.random.default_rng(0)
        base = _rows(rng, 40)
        _ = _rows(rng, 40, scale=np.sqrt(1.5))
        shifted = _rows(rng, 40, shift=0.1)
        res = run_test_b_on_features(
            shifted,
            base,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            tau=3,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert classify_level_locus(res) is LevelLocus.DIRECTIONAL
        retired = res.level_share[5] >= 0.45 and res.level_share[2] <= 0.10
        assert not retired

    def test_within_egg_temporal_correlation_loses_the_correlation_label(self) -> None:
        """AR(1) at φ = 0.2 on the network series: correlational profile, π̂ near 1."""
        rng = np.random.default_rng(0)
        base = _rows(rng, 40)
        rows = []
        for _ in range(40):
            e = rng.standard_normal(300)
            x = np.empty(300)
            x[0] = e[0]
            for t in range(1, 300):
                x[t] = 0.2 * x[t - 1] + np.sqrt(1 - 0.04) * e[t]
            rows.append(subpath_expected_signature(x, tau=3, depth=5))
        res = run_test_b_on_features(
            np.vstack(rows),
            base,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            tau=3,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert res.level_share[2] >= 0.25 and res.level_share[5] <= 0.15  # the old rule's region
        assert res.persistence_share > 0.9
        assert classify_level_locus(res) is LevelLocus.NEITHER

    def test_inter_egg_style_coherence_is_correlation(self) -> None:
        rng = np.random.default_rng(0)
        base = _rows(rng, 40)
        coherent = _rows(rng, 40, scale=np.sqrt(1.5))
        res = run_test_b_on_features(
            coherent,
            base,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            tau=3,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert classify_level_locus(res) is LevelLocus.CORRELATION

    def test_the_rule_reads_the_split_test_b_computed(self) -> None:
        """Replacing only the split flips the verdict — the rule is wired to the field."""
        rng = np.random.default_rng(0)
        base = _rows(rng, 40)
        coherent = _rows(rng, 40, scale=np.sqrt(1.5))
        res = run_test_b_on_features(
            coherent,
            base,
            depth=5,
            T_seconds=300,
            c_phi=0.5,
            tau=3,
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        forged = dataclasses.replace(res, odd_share=0.9)
        assert classify_level_locus(forged) is LevelLocus.NEITHER


class TestTheLockCheck:
    """§7.6's lock check (amendment 2026-10-06): the in-region count of §9.2(e)'s replicates."""

    def test_the_floor_is_the_registered_eighty_percent(self) -> None:
        from gcpsig.supervised.level_locus import LEVEL_SHARE_LOCK_MIN_RATE

        assert LEVEL_SHARE_LOCK_MIN_RATE == 0.80

    def test_a_replicate_is_read_at_c_05(self) -> None:
        """Oracle: weighting level n by 0.5^(2n). This row's shares are (0, 0.485, 0.082, 0.392,
        0.041) at c = 0.5, inside the region, and level 2 = 0.05 at c = 1, outside it."""
        from gcpsig.supervised.level_locus import level_share_region_rate

        assert level_share_region_rate([[0.0, 7.5e-6, 5.1e-6, 97.0e-6, 41.0e-6]]) == (1, 1)

    @pytest.mark.parametrize(
        ("row", "inside"),
        [
            # Scaled (0.5, 0.25, 0.25, 0, 0): level 2 exactly 0.25 is inside.
            ([2.0, 4.0, 16.0, 0.0, 0.0], True),
            # Level 2 just under 0.25.
            ([2.0, 3.99, 16.0, 0.0, 0.0], False),
            # Scaled (0, 0.625, 0.25, 0, 0.125): level 5 at 0.125 is inside the 0.15 cut, so a
            # tighter cut is told apart.
            ([0.0, 10.0, 16.0, 0.0, 128.0], True),
            # Scaled (0, 0.5, 0, 0, 0.125): level 2 is 0.8, level 5 is 0.2, outside on level 5 alone.
            ([0.0, 8.0, 0.0, 0.0, 128.0], False),
            # A total at or below zero defines no share.
            ([0.0, -1.0e-6, 0.0, 0.0, 0.0], False),
            ([0.0, 0.0, 0.0, 0.0, 0.0], False),
        ],
        ids=[
            "level2_at_the_cut",
            "level2_under",
            "level5_inside",
            "level5_over",
            "negative_total",
            "zero_total",
        ],
    )
    def test_the_region_by_hand(self, row: list[float], inside: bool) -> None:
        from gcpsig.supervised.level_locus import level_share_region_rate

        assert level_share_region_rate([row]) == (int(inside), 1)

    @pytest.mark.parametrize(
        "rows",
        [
            [],
            [[1.0, 1.0, 1.0, 1.0]],
            [[1.0, 1.0, float("inf"), 1.0, 1.0]],
            [[1.0, True, 1.0, 1.0, 1.0]],
        ],
        ids=["empty", "four_levels", "infinite", "a_bool"],
    )
    def test_unreadable_rows_are_refused(self, rows: list[list[Any]]) -> None:
        from gcpsig.supervised.level_locus import level_share_region_rate

        with pytest.raises(ValueError):
            level_share_region_rate(rows)


# ------------------------------------------------- the 2026-12-05 refactor: one copy of the rule
#
# The oracle for TestTheRuleIsOneCopy: the functions as they stood at 46a23cc, before §7.6's rule
# was factored into LocusQuantities, copied with the module's constants written out at their
# values there (each pinned by TestDecisionTable, TestRefusals and TestTheLockCheck), so the
# oracle shares no code and no name with what it checks.

_OLD_DEPTH = 5
_OLD_C = 0.5
_OLD_TAU = 3
_OLD_LEVEL2_MIN = 0.25
_OLD_LEVEL5_MAX = 0.15
_OLD_PERSISTENCE_MAX = 0.5
_OLD_ODD_MIN = 0.5


def _old_require_readable(result: TestBResult) -> None:
    if result.depth != _OLD_DEPTH:
        raise ValueError(f"§7.6 reads the L = {_OLD_DEPTH} decomposition; got depth={result.depth}")
    if result.c_phi != _OLD_C:
        raise ValueError(
            f"§7.6 is read at c = {_OLD_C}, where its cuts were derived; got c_phi={result.c_phi}"
        )
    if result.sub_window_tau != _OLD_TAU:
        raise ValueError(
            f"§7.6 is read at the headline τ_s = {_OLD_TAU}; got "
            f"sub_window_tau={result.sub_window_tau} (pass Test B its tau)"
        )
    if math.isnan(result.odd_share) or math.isnan(result.persistence_share):
        raise ValueError(
            "result carries no sign-flip or persistence split — its features are not the §5.1 lift"
        )


def _old_in_level_share_region(result: TestBResult) -> bool:
    _old_require_readable(result)
    return (
        result.total_mmd_squared > 0.0
        and result.level_share[2] >= _OLD_LEVEL2_MIN
        and result.level_share[5] <= _OLD_LEVEL5_MAX
    )


def _old_in_correlation_region(result: TestBResult) -> bool:
    return _old_in_level_share_region(result) and result.persistence_share < _OLD_PERSISTENCE_MAX


def _old_in_directional_region(result: TestBResult) -> bool:
    _old_require_readable(result)
    return result.total_mmd_squared > 0.0 and result.odd_share >= _OLD_ODD_MIN


def _old_classify_level_locus(result: TestBResult) -> LevelLocus:
    directional = _old_in_directional_region(result)
    if directional and _old_in_level_share_region(result):
        return LevelLocus.NEITHER
    if _old_in_correlation_region(result):
        return LevelLocus.CORRELATION
    if directional:
        return LevelLocus.DIRECTIONAL
    return LevelLocus.NEITHER


def _old_level_share_region_rate(level_mmds_unscaled: Sequence[Sequence[float]]) -> tuple[int, int]:
    if not level_mmds_unscaled:
        raise ValueError("no replicate: §7.6's lock check reads §9.2(e)'s per-replicate shares")
    weights = [_OLD_C ** (2 * n) for n in range(1, _OLD_DEPTH + 1)]
    k = 0
    for row in level_mmds_unscaled:
        values = list(row)
        if len(values) != _OLD_DEPTH or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in values
        ):
            raise ValueError(f"a replicate is not {_OLD_DEPTH} finite level MMD² values: {row!r}")
        scaled = [v * w for v, w in zip(values, weights, strict=False)]
        total = math.fsum(scaled)
        if (
            total > 0.0
            and scaled[1] / total >= _OLD_LEVEL2_MIN
            and scaled[4] / total <= _OLD_LEVEL5_MAX
        ):
            k += 1
    return k, len(level_mmds_unscaled)


#: Each entry point's old path and new path: the refactor must change the outcome of none.
_PAIRS: tuple[tuple[str, Callable[[TestBResult], object], Callable[[TestBResult], object]], ...] = (
    ("classify_level_locus", _old_classify_level_locus, classify_level_locus),
    ("in_level_share_region", _old_in_level_share_region, in_level_share_region),
    ("in_correlation_region", _old_in_correlation_region, in_correlation_region),
    ("in_directional_region", _old_in_directional_region, in_directional_region),
)

Outcome = tuple[str, type, object]


def _outcome(f: Callable[[Any], object], arg: object) -> Outcome:
    """What a call does: its value with its exact type, or the type of what it raised."""
    try:
        value = f(arg)
    except Exception as refused:
        return ("raised", type(refused), None)
    return ("returned", type(value), value)


def _same(new: Outcome, old: Outcome) -> bool:
    """Whether two outcomes agree: one kind, one exact type, and an equal value.

    NaN compares unequal to itself, so a value is read by identity first (the paths return the
    module's enum members and the interpreter's booleans).
    """
    return new[:2] == old[:2] and (new[2] is old[2] or new[2] == old[2])


def _full(
    *,
    shares: dict[int, Any],
    total: Any = 1.0,
    odd: Any = 0.0,
    persistence: Any = 0.0,
    depth: int = 5,
    c_phi: float = 0.5,
    tau: int | None = 3,
) -> TestBResult:
    """A Test-B result with each field §7.6 reads set as given; the rest are inert."""
    return dataclasses.replace(
        _result(depth=depth, c_phi=c_phi, sub_window_tau=tau),
        total_mmd_squared=total,
        level_share=shares,
        odd_share=odd,
        persistence_share=persistence,
    )


def _shares(l2: Any, l5: Any, rest: float = 0.1) -> dict[int, Any]:
    return {1: rest, 2: l2, 3: rest, 4: rest, 5: l5}


#: Hand-built cases on every cut's boundary, each also one representable step to either side.
_BOUNDARY_CASES: dict[str, TestBResult] = {
    **{
        f"level2_{name}": _full(shares=_shares(0.25 + d, 0.05))
        for name, d in (("at_the_cut", 0.0), ("under", -EPS), ("over", EPS))
    },
    **{
        f"level5_{name}": _full(shares=_shares(0.4, 0.15 + d))
        for name, d in (("at_the_cut", 0.0), ("under", -EPS), ("over", EPS))
    },
    **{
        f"persistence_{name}": _full(shares=_shares(0.4, 0.05), persistence=0.5 + d)
        for name, d in (("at_the_cut", 0.0), ("under", -EPS), ("over", EPS))
    },
    **{
        f"odd_{name}": _full(shares=_shares(0.1, 0.1), odd=0.5 + d)
        for name, d in (("at_the_cut", 0.0), ("under", -EPS), ("over", EPS))
    },
    **{
        f"total_{name}": _full(shares=_shares(0.4, 0.05), odd=0.9, total=t)
        for name, t in (("zero", 0.0), ("negative_zero", -0.0), ("tiny", 5e-324), ("below", -EPS))
    },
    # The tie-break: the directional and level-share regions both hold, at each persistence share.
    **{
        f"tie_break_persistence_{name}": _full(shares=_shares(0.4, 0.05), odd=0.5, persistence=p)
        for name, p in (("fresh", 0.1), ("at_the_cut", 0.5), ("persistent", 0.9))
    },
    "tie_break_every_cut_on_its_boundary": _full(shares=_shares(0.25, 0.15), odd=0.5),
    "directional_one_step_outside_the_level_share_region": _full(
        shares=_shares(0.25 - EPS, 0.05), odd=0.9, persistence=0.9
    ),
    # What _require_readable refuses, and what it lets through.
    "nan_odd_share": _full(shares=_shares(0.4, 0.05), odd=math.nan),
    "nan_persistence_share": _full(shares=_shares(0.4, 0.05), persistence=math.nan),
    "depth_4": _full(shares={1: 0.5, 2: 0.4, 3: 0.05, 4: 0.05}, depth=4),
    "depth_6": _full(shares={**_shares(0.4, 0.05), 6: 0.0}, depth=6),
    "c_at_1": _full(shares=_shares(0.4, 0.05), c_phi=1.0),
    "c_one_step_off": _full(shares=_shares(0.4, 0.05), c_phi=0.5 + EPS),
    "tau_15": _full(shares=_shares(0.4, 0.05), tau=15),
    "tau_unnamed": _full(shares=_shares(0.4, 0.05), tau=None),
    "nan_level_share": _full(shares=_shares(math.nan, 0.05)),
    "nan_total": _full(shares=_shares(0.4, 0.05), odd=0.9, total=math.nan),
    "infinite_total": _full(shares=_shares(0.4, 0.05), total=math.inf),
    # A level the cuts read is missing: the order of the reads decides whether a path raises.
    "no_level_2_directional": _full(shares={1: 0.5, 3: 0.2, 4: 0.2, 5: 0.1}, odd=0.9),
    "no_level_2_not_directional": _full(shares={1: 0.5, 3: 0.2, 4: 0.2, 5: 0.1}),
    "no_level_5": _full(shares={1: 0.5, 2: 0.3, 3: 0.1, 4: 0.1}),
    "no_level_2_zero_total": _full(shares={1: 0.5, 3: 0.2, 4: 0.2, 5: 0.1}, total=0.0),
    # numpy scalars, whose comparisons return numpy booleans: each path's return type is kept.
    "numpy_scalars": _full(
        shares={n: np.float64(v) for n, v in _shares(0.4, 0.05).items()},
        total=np.float64(1.0),
        odd=np.float64(0.2),
        persistence=np.float64(0.3),
    ),
    "numpy_scalars_directional": _full(
        shares={n: np.float64(v) for n, v in _shares(0.1, 0.05).items()},
        total=np.float64(1.0),
        odd=np.float64(0.7),
        persistence=np.float64(0.3),
    ),
}


def _random_results(count: int, seed: int) -> list[TestBResult]:
    """``count`` Test-B results whose §7.6 fields are drawn half the time from a cut's boundary.

    Each cut share is the cut, one step either side of it, or uniform over a range wider than
    [0, 1]; the total is positive, zero, negative or NaN; and about one result in eleven is at a
    point ``_require_readable`` refuses, so the refusals are compared too.
    """
    rng = np.random.default_rng(seed)

    def near(cut: float, low: float, high: float) -> float:
        if rng.random() < 0.5:
            return float(cut + rng.choice([-EPS, 0.0, EPS]))
        return float(rng.uniform(low, high))

    out = []
    for _ in range(count):
        shares = {level: float(rng.uniform(-0.1, 1.0)) for level in range(1, 6)}
        shares[2] = near(0.25, -0.1, 1.0)
        shares[5] = near(0.15, -0.1, 1.0)
        total = float(rng.choice([1.0, 0.0, -1e-6, math.nan, rng.uniform(1e-9, 1.0)]))
        odd = math.nan if rng.random() < 0.02 else near(0.5, -0.2, 1.2)
        persistence = math.nan if rng.random() < 0.02 else near(0.5, 0.0, 1.0)
        depth, c_phi, tau = 5, 0.5, 3
        draw = rng.random()
        if draw < 0.03:
            depth = int(rng.choice([4, 6]))
            shares = {level: shares.get(level, 0.0) for level in range(1, depth + 1)}
        elif draw < 0.06:
            c_phi = float(rng.choice([1.0, 0.25]))
        elif draw < 0.09:
            tau = 15
        out.append(
            _full(
                shares=shares,
                total=total,
                odd=odd,
                persistence=persistence,
                depth=depth,
                c_phi=c_phi,
                tau=tau,
            )
        )
    return out


#: Lock-check rows by hand: each cut exactly, one step off it, and each refusal.
_RATE_ROWS: dict[str, list[list[Any]]] = {
    # Scaled (0.5, 0.25, 0.25, 0, 0) on a total of 1: level 2 exactly on its cut.
    "level2_at_the_cut": [[2.0, 4.0, 16.0, 0.0, 0.0]],
    "level2_under": [[2.0, 4.0 - 2.0**-18, 16.0, 0.0, 0.0]],
    # Scaled (0, 0.85, 0, 0, 0.15): fsum gives a total of exactly 1, so level 5 is on its cut.
    "level5_at_the_cut": [[0.0, 13.6, 0.0, 0.0, 153.6]],
    "level5_over": [[0.0, 13.6, 0.0, 0.0, 153.6 + 2.0**-40]],
    "level5_outside": [[0.0, 8.0, 0.0, 0.0, 128.0]],
    "negative_total": [[0.0, -1.0e-6, 0.0, 0.0, 0.0]],
    "zero_total": [[0.0, 0.0, 0.0, 0.0, 0.0]],
    "integers": [[1, 2, 3, 4, 5]],
    "several_rows": [[2.0, 4.0, 16.0, 0.0, 0.0], [0.0, 8.0, 0.0, 0.0, 128.0], [0.0] * 5],
    "empty": [],
    "four_levels": [[1.0, 1.0, 1.0, 1.0]],
    "infinite": [[1.0, 1.0, float("inf"), 1.0, 1.0]],
    "nan": [[1.0, float("nan"), 1.0, 1.0, 1.0]],
    "a_bool": [[1.0, True, 1.0, 1.0, 1.0]],
}


def _is_finite(result: TestBResult) -> bool:
    """Whether every quantity §7.6 reads off ``result`` is a finite number."""
    read = (result.total_mmd_squared, result.odd_share, result.persistence_share)
    return all(math.isfinite(v) for v in (*read, *result.level_share.values()))


def _as_before(old: Callable[[Any], object], result: TestBResult) -> Outcome:
    """The old function's outcome, but a ``ValueError`` where it read a quantity not finite.

    The one change since the refactor (2026-12-15, the owner's decision): the old functions read a
    NaN total as ``neither`` and an infinite one as positive.
    """
    outcome = _outcome(old, result)
    if outcome[0] == "returned" and not _is_finite(result):
        return ("raised", ValueError, None)
    return outcome


class TestTheRuleIsOneCopy:
    """The 2026-12-05 refactor: §7.6's rule moved into LocusQuantities, its behaviour unchanged.

    Oracle: the pre-refactor functions (``_old_*`` above), copied from 46a23cc. Each entry point's
    outcome on one input — its value with its exact type, or the type of its exception — must be
    the old one's, except that a quantity that is not finite is refused since 2026-12-15
    (:func:`_as_before`). A refusal is compared by type, not message.
    """

    @pytest.mark.parametrize("case", sorted(_BOUNDARY_CASES))
    def test_every_cut_s_boundary_reads_as_it_did(self, case: str) -> None:
        result = _BOUNDARY_CASES[case]
        for name, old, new in _PAIRS:
            assert _same(_outcome(new, result), _as_before(old, result)), name

    def test_the_boundary_cases_reach_every_reading_and_refusal(self) -> None:
        """Not saturated: the hand-built cases give each locus, and both kinds of refusal."""
        outcomes = [_outcome(_old_classify_level_locus, r) for r in _BOUNDARY_CASES.values()]
        assert {o[2] for o in outcomes if o[0] == "returned"} == set(LevelLocus)
        assert {o[1] for o in outcomes if o[0] == "raised"} == {ValueError, KeyError}

    def test_seeded_random_results_read_as_they_did(self) -> None:
        seen: dict[str, set[object]] = {name: set() for name, _, _ in _PAIRS}
        for result in _random_results(20_000, seed=20261205):
            for name, old, new in _PAIRS:
                outcome = _outcome(new, result)
                assert _same(outcome, _as_before(old, result)), (name, result)
                seen[name].add(outcome[2] if outcome[0] == "returned" else outcome[1])
        # Not saturated: every reading and the refusal occur, at every entry point.
        assert seen["classify_level_locus"] == {*LevelLocus, ValueError}
        for name in ("in_level_share_region", "in_correlation_region", "in_directional_region"):
            assert seen[name] == {True, False, ValueError}, name

    def test_the_quantities_alone_read_as_the_result_they_came_from(self) -> None:
        """LocusQuantities built from the four numbers alone, with no result, reads as the result."""
        read = set()
        for result in _random_results(5_000, seed=7):
            old = _outcome(_old_classify_level_locus, result)
            if old[0] == "raised":
                continue
            quantities = LocusQuantities(
                total_mmd_squared=result.total_mmd_squared,
                level_share=dict(result.level_share),
                odd_share=result.odd_share,
                persistence_share=result.persistence_share,
            )
            assert quantities.locus() is old[2]
            read.add(old[2])
        assert read == set(LevelLocus)

    @pytest.mark.parametrize("case", sorted(_RATE_ROWS))
    def test_the_lock_check_counts_as_it_did_by_hand(self, case: str) -> None:
        rows = _RATE_ROWS[case]
        assert _same(
            _outcome(level_share_region_rate, rows), _outcome(_old_level_share_region_rate, rows)
        )

    def test_the_lock_check_s_cuts_are_on_their_boundaries(self) -> None:
        """The rows named for a cut sit on it: the old count reads them inside, one step off out."""
        assert _old_level_share_region_rate(_RATE_ROWS["level2_at_the_cut"]) == (1, 1)
        assert _old_level_share_region_rate(_RATE_ROWS["level2_under"]) == (0, 1)
        assert _old_level_share_region_rate(_RATE_ROWS["level5_at_the_cut"]) == (1, 1)
        assert _old_level_share_region_rate(_RATE_ROWS["level5_over"]) == (0, 1)

    def test_the_lock_check_counts_seeded_random_replicates_as_it_did(self) -> None:
        rng = np.random.default_rng(31)
        counts = set()
        for _ in range(2_000):
            rows = [list(rng.uniform(-2e-5, 2e-4, size=5)) for _ in range(int(rng.integers(1, 6)))]
            new = _outcome(level_share_region_rate, rows)
            assert _same(new, _outcome(_old_level_share_region_rate, rows))
            assert new[0] == "returned" and isinstance(new[2], tuple)
            counts.add(new[2][0])
        # Not saturated: replicates in the region and out of it.
        assert len(counts) > 2
