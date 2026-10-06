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
    classify_level_locus,
    in_correlation_region,
    in_directional_region,
    in_level_share_region,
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
