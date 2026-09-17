"""Tests for ``gcpsig.supervised.level_locus`` — the §7.6 level-locus rule.

Oracle: the decision table in ``docs/preregistration_design_notes.md`` 2026-09-17, quoted here
so the expected values can be checked without re-deriving them:

    correlation  := level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15   (c = 0.5, L = 5)
    directional  := odd_share ≥ 0.5
    both         → neither;  correlation only → correlation;  directional only → directional
    total MMD² ≤ 0 → neither

Boundaries are probed with exactly-representable offsets (``2**-20``), not ``1e-9``, per
``docs/testing_instructions.md`` §6.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.level_locus import (
    CORRELATION_LEVEL2_MIN,
    CORRELATION_LEVEL5_MAX,
    DIRECTIONAL_ODD_SHARE_MIN,
    LevelLocus,
    classify_level_locus,
)
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features

from .conftest import SUB_FLOOR_TEST

EPS = 2.0**-20


def _result(
    *,
    l2: float = 0.0,
    l5: float = 0.0,
    odd: float = 0.0,
    total: float = 1.0,
    depth: int = 5,
    c_phi: float = 0.5,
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
        permutation_distribution_max=np.zeros(1),
        B=1,
        depth=depth,
        T_seconds=900,
        c_phi=c_phi,
        n_event_paths=2,
        n_baseline_paths=2,
    )


class TestDecisionTable:
    def test_the_thresholds_are_the_ones_the_design_note_fixes(self) -> None:
        assert (CORRELATION_LEVEL2_MIN, CORRELATION_LEVEL5_MAX, DIRECTIONAL_ODD_SHARE_MIN) == (
            0.25,
            0.15,
            0.5,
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

    def test_rejects_a_result_without_a_sign_flip_split(self) -> None:
        with pytest.raises(ValueError):
            classify_level_locus(_result(l2=0.46, l5=0.05, odd=float("nan")))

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
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        assert classify_level_locus(res) is LevelLocus.DIRECTIONAL
        retired = res.level_share[5] >= 0.45 and res.level_share[2] <= 0.10
        assert not retired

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
            B=1,
            seed=0,
            exploratory_reason=SUB_FLOOR_TEST,
        )
        forged = dataclasses.replace(res, odd_share=0.9)
        assert classify_level_locus(forged) is LevelLocus.NEITHER
