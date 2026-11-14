"""Test B's family-wise p-values: the shared per-level counts, and §10's Bonferroni fallback.

Oracles: hand counts on small permutation tables (the formulas §6.2 and amendment 2026-11-13
state), ``min(1, L·p)`` for Bonferroni (§10), and ``run_test_b_on_features``'s own result, which
must agree with the shared function it now calls.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from gcpsig.supervised.test_b import (
    FAMILY_WISE_CONTROLS,
    bonferroni_level_p_values,
    level_permutation_p_values,
    run_test_b_on_features,
)

from .conftest import SUB_FLOOR_TEST


class TestLevelPermutationPValues:
    def test_hand_counts(self) -> None:
        # Two levels, four permutations. Level 1's permuted values reach 3.0 twice; level 2's
        # reach 0.5 once. Standardised: level 1 mean 2.5, SD 1.29; level 2 mean 0.25, SD 0.25.
        perm = np.array([[1.0, 0.0], [2.0, 0.5], [3.0, 0.25], [4.0, 0.25]])
        obs = np.array([3.0, 0.5])
        unadjusted, adjusted = level_permutation_p_values(obs, perm)
        assert unadjusted == {1: (1 + 2) / 5, 2: (1 + 1) / 5}
        mu, sd = perm.mean(axis=0), perm.std(axis=0, ddof=1)
        z_perm, z_obs = (perm - mu) / sd, (obs - mu) / sd
        z_max = z_perm.max(axis=1)
        assert adjusted == {n + 1: (1 + int(np.sum(z_max >= z_obs[n]))) / 5 for n in range(2)}
        # The adjustment never makes a level's p smaller than its unadjusted one.
        assert all(adjusted[n] >= unadjusted[n] for n in (1, 2))

    @pytest.mark.parametrize(
        ("obs", "perm"),
        [
            (np.zeros(2), np.zeros(3)),
            (np.zeros(3), np.zeros((4, 2))),
            (np.zeros(2), np.zeros((0, 2))),
        ],
    )
    def test_shapes_that_cannot_be_a_permutation_table_are_refused(
        self, obs: np.ndarray, perm: np.ndarray
    ) -> None:
        with pytest.raises(ValueError):
            level_permutation_p_values(obs, perm)


class TestBonferroni:
    def test_it_multiplies_by_the_level_count_and_caps_at_one(self) -> None:
        assert bonferroni_level_p_values({1: 0.004, 2: 0.03, 3: 0.5}) == {
            1: pytest.approx(0.012),
            2: pytest.approx(0.09),
            3: 1.0,
        }
        with pytest.raises(ValueError):
            bonferroni_level_p_values({})


class TestTheResult:
    @pytest.fixture(scope="class")
    def result(self):  # type: ignore[no-untyped-def]
        rng = np.random.default_rng(3)
        dim = sum(4**n for n in range(1, 5))
        events = rng.standard_normal((12, dim)) * 0.1 + 0.03
        baselines = rng.standard_normal((40, dim)) * 0.1
        return run_test_b_on_features(
            events,
            baselines,
            depth=4,
            T_seconds=60,
            c_phi=0.5,
            B=199,
            seed=11,
            exploratory_reason=SUB_FLOOR_TEST,
        )

    def test_bonferroni_reads_the_unadjusted_p_values(self, result) -> None:  # type: ignore[no-untyped-def]
        unadjusted = result.level_p_values_unadjusted
        assert result.level_p_values_bonferroni == {
            n: min(1.0, 4 * p) for n, p in unadjusted.items()
        }
        assert result.bonferroni_p_value == min(1.0, 4 * min(unadjusted.values()))

    def test_the_family_wise_p_is_the_registered_controls(self, result) -> None:  # type: ignore[no-untyped-def]
        assert set(FAMILY_WISE_CONTROLS) == {"max_statistic", "bonferroni"}
        assert result.family_wise_p_value("max_statistic") == result.max_statistic_p_value
        assert result.family_wise_p_value("bonferroni") == result.bonferroni_p_value
        with pytest.raises(ValueError):
            result.family_wise_p_value("minP")  # type: ignore[arg-type,unused-ignore]

    def test_the_two_can_disagree(self, result) -> None:  # type: ignore[no-untyped-def]
        """A result whose maxT p and Bonferroni p straddle 0.05, so the switch is not a no-op."""
        moved = replace(
            result,
            level_p_values={1: 0.03, 2: 0.6, 3: 0.6, 4: 0.6},
            level_p_values_unadjusted={1: 0.02, 2: 0.5, 3: 0.5, 4: 0.5},
        )
        assert moved.family_wise_p_value("max_statistic") == 0.03
        assert moved.family_wise_p_value("bonferroni") == pytest.approx(0.08)
