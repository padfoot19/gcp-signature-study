"""Tests for :mod:`gcpsig.controls.runners.power_sweep`."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

import pytest

import gcpsig.controls.runners.power_sweep as ps
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_C_GRID,
    DEFAULT_INJECTION,
    DEFAULT_MAGNITUDE_GRID,
    PowerSweepResult,
    _check_synthetic_injection,
    _compute_effect_size_threshold,
    _interp_threshold_crossing,
    _paired_se_of_difference,
    _run_cell,
    _run_phase5_cell,
    _se_of_difference,
    _select_c_with_tie_break,
    run_power_sweep,
    write_power_sweep_verdict,
)

# ---------------------------------------------------------------------------
# §9.1 selection logic on constructed deterministic grids
# ---------------------------------------------------------------------------


class TestStandardErrorOfTheDifference:
    """The width of the §9.1 tie band, checked against its closed form.

    `_se_of_difference` had no test of its own. It is not an internal detail: it sets
    how wide the 2-SE band around the argmax is, and therefore which ``c`` values count
    as tied — and the tie rule returns the *smallest* tied ``c``, so the band's width
    decides which ``c`` the rule selects. Since the 2026-09-24 amendment the production §9.1
    selection (``run_c_selection``) uses the *paired* band (``TestThePairedTieBand``); this
    independent one serves the legacy sweep, whose c cells use independent seeds. All three
    of its square roots could be deleted without a single test failing.

    The expected values here are computed from the binomial form in the docstring, not
    recorded from a run.
    """

    def test_matches_the_binomial_closed_form(self) -> None:
        # p = 0.5, n = 100: each SE is sqrt(0.25/100) = 0.05, well above the floor.
        assert _se_of_difference(0.5, 0.5, 100) == pytest.approx(0.05 * math.sqrt(2.0))
        # Asymmetric: sqrt(0.25/100) = 0.05 against sqrt(0.16/100) = 0.04.
        assert _se_of_difference(0.5, 0.8, 100) == pytest.approx(math.hypot(0.05, 0.04))

    def test_the_floor_is_one_rejection_at_n(self) -> None:
        """At p̂ ∈ {0, 1} the binomial SE is zero and the floor must take over.

        The floor is one rejection's worth, a per-estimate variance of ``1/n²``. Since reuse lens
        R3 (2026-09-25) it lives in ``_indep_var_num``, which the deciding predicate reads too, so
        this pin and ``test_a_saturated_argmax_ties_through_the_floor_and_not_paired`` guard the
        same expression.
        """
        assert _se_of_difference(1.0, 1.0, 100) == pytest.approx((1.0 / 100.0) * math.sqrt(2.0))
        assert _se_of_difference(0.0, 1.0, 50) == pytest.approx((1.0 / 50.0) * math.sqrt(2.0))

    def test_the_band_width_decides_the_tie_set(self) -> None:
        """The consequence: a wrong band selects a different pre-registered ``c``.

        At n = 200 with the argmax at 0.80, the analytic 2-SE band reaches to roughly
        0.717 — so 0.75 is inside it and 0.65 is not. The band is decided on the counts by
        ``_independent_tied`` (since I5), not by ``_se_of_difference``; a band collapsed to the
        floor drops 0.75 out too, changing the selected ``c`` from 1.0 to 2.0.
        """
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.04, 2.0: 0.04},
            power_at_selection_delta={1.0: 0.75, 1.5: 0.65, 2.0: 0.80},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        assert tie_set == (1.0, 2.0), "0.75 is within 2 SE of 0.80; 0.65 is not"
        assert selected == 1.0


def _paired_outcomes(
    both: int, only_a: int, only_b: int, neither: int
) -> tuple[list[bool], list[bool]]:
    """Two outcome vectors on the same draws, from their four cell counts."""
    a = [True] * both + [True] * only_a + [False] * only_b + [False] * neither
    b = [True] * both + [False] * only_a + [True] * only_b + [False] * neither
    return a, b


class TestThePairedTieBand:
    """§9.1's tie band is the paired SE of the difference (amendment 2026-09-24, finding K5).

    ``run_c_selection`` scores every c on the same draws, and the independent-binomial band the
    code used can tie two c's that the paired band separates. The oracle for every number below is
    the matched-pairs variance ``[(n10 + n01)/n − ((n10 − n01)/n)²] / n`` applied by hand to the
    cell counts, not the function under test.
    """

    def test_against_the_hand_computed_variance(self) -> None:
        a, b = _paired_outcomes(both=2, only_a=1, only_b=1, neither=1)  # n = 5, n10 = n01 = 1
        assert _paired_se_of_difference(a, b) == pytest.approx(math.sqrt((2 / 5) / 5))
        a, b = _paired_outcomes(both=146, only_a=2, only_b=14, neither=38)  # n = 200
        assert _paired_se_of_difference(a, b) == pytest.approx(math.sqrt(16 - 144 / 200) / 200)

    def test_identical_outcomes_have_no_spread_and_it_is_symmetric(self) -> None:
        a, b = _paired_outcomes(both=5, only_a=3, only_b=0, neither=2)
        assert _paired_se_of_difference(a, a) == 0.0
        assert _paired_se_of_difference(a, b) == _paired_se_of_difference(b, a)

    def test_a_saturated_argmax_ties_through_the_floor_and_not_paired(self) -> None:
        """n = 200: c = 2.0 at 1.00 (the argmax), c = 1.0 at 0.98, every c = 1.0 rejection shared.

        One probe, opposite answers from the two bands, each decided at its own boundary. Oracle, by
        hand on the counts (a = 196, b = 200):

        * independent: ``(a − b)²·n = 3200`` against ``4(max(196·4, 200) + max(0, 200)) = 3936``,
          so tied. The floor carries the saturated c = 2.0; without it the bound is 3136, not tied.
        * paired: ``n10 = 0``, ``n01 = 4``, so ``e = −4``, ``d = 4``: ``e²·n = 3200`` against
          ``4(d·n − e²) = 3136``, so not tied. Without the −e² term the bound is 3200, and tied.

        Before reuse lens R3 (2026-09-25) both of those mutations passed every test.
        """
        weak, strong = _paired_outcomes(both=196, only_a=0, only_b=4, neither=0)
        kw: dict[str, Any] = {
            "c_grid": (1.0, 2.0),
            "type_i_by_c": {1.0: 0.04, 2.0: 0.04},
            "power_at_selection_delta": {1.0: 0.98, 2.0: 1.0},
            "n_simulations_per_cell": 200,
            "alpha_type_i": 0.05,
        }
        assert _select_c_with_tie_break(**kw) == (1.0, None, (1.0, 2.0))
        paired = _select_c_with_tie_break(**kw, rejections_by_c={1.0: weak, 2.0: strong})
        assert paired == (2.0, None, (2.0,))

    def test_the_paired_band_separates_what_the_independent_band_ties(self) -> None:
        """n = 200: c = 1.0 at 0.80 (the argmax), c = 0.5 at 0.74, 14 against 2 discordant.

        Independent 2 SE ≈ 0.084 ties them and selects the smaller c = 0.5; paired 2 SE ≈ 0.039
        does not, and selects c = 1.0.
        """
        weak, strong = _paired_outcomes(both=146, only_a=2, only_b=14, neither=38)
        kw: dict[str, Any] = {
            "c_grid": (0.5, 1.0),
            "type_i_by_c": {0.5: 0.04, 1.0: 0.04},
            "power_at_selection_delta": {0.5: sum(weak) / 200, 1.0: sum(strong) / 200},
            "n_simulations_per_cell": 200,
            "alpha_type_i": 0.05,
        }
        assert _select_c_with_tie_break(**kw) == (0.5, None, (0.5, 1.0))
        paired = _select_c_with_tie_break(**kw, rejections_by_c={0.5: weak, 1.0: strong})
        assert paired == (1.0, None, (1.0,))

    def test_outcomes_that_are_not_the_powers_are_refused(self) -> None:
        weak, strong = _paired_outcomes(both=146, only_a=2, only_b=14, neither=38)
        with pytest.raises(ValueError):
            _select_c_with_tie_break(
                c_grid=(0.5, 1.0),
                type_i_by_c={0.5: 0.04, 1.0: 0.04},
                power_at_selection_delta={0.5: 0.80, 1.0: 0.74},  # swapped
                n_simulations_per_cell=200,
                alpha_type_i=0.05,
                rejections_by_c={0.5: weak, 1.0: strong},
            )

    def test_a_c_with_no_decisions_is_refused(self) -> None:
        """A missing c raised a bare KeyError, not the documented ValueError (claims lens)."""
        weak, _ = _paired_outcomes(both=146, only_a=2, only_b=14, neither=38)
        with pytest.raises(ValueError):
            _select_c_with_tie_break(
                c_grid=(0.5, 1.0),
                type_i_by_c={0.5: 0.04, 1.0: 0.04},
                power_at_selection_delta={0.5: 0.74, 1.0: 0.80},
                n_simulations_per_cell=200,
                alpha_type_i=0.05,
                rejections_by_c={0.5: weak},
            )

    def test_a_type_i_exactly_at_alpha_is_admitted(self) -> None:
        """A rate of exactly α is admitted (amendment 2026-09-24, finding K1; since amendment
        2026-11-28, second entry, because the one-sided exact binomial test cannot reject it).

        The recorded selection rests on this cell: c = 0.5's Type-I is 100 of 2,000, exactly
        0.05 in floating point, and it is the unique maximum.
        """
        assert 100 / 2000 == 0.05
        selected, reason, _ = _select_c_with_tie_break(
            c_grid=(0.5, 1.0),
            type_i_by_c={0.5: 100 / 2000, 1.0: 0.043},
            power_at_selection_delta={0.5: 0.918, 1.0: 0.8175},
            n_simulations_per_cell=2000,
            alpha_type_i=0.05,
        )
        assert (selected, reason) == (0.5, None)


class TestTheTypeIGateIsABinomialTest:
    """§9.1's gate (amendment 2026-11-28, second entry): a c is excluded only when the one-sided
    exact binomial test of its null rejections against Binomial(n, 0.05) rejects at 0.05.

    Oracle: the cut computed here from the binomial distribution itself, by summing its pmf,
    not by calling the test the code calls.
    """

    @staticmethod
    def _cut(n: int) -> int:
        """The smallest k with P(X >= k) < 0.05 under Binomial(n, 0.05), by the pmf."""
        from math import comb

        tail = 1.0
        for k in range(n + 1):
            if tail < 0.05:
                return k
            tail -= comb(n, k) * 0.05**k * 0.95 ** (n - k)
        raise AssertionError("no cut")

    def _admitted(self, k: int, n: int) -> bool:
        selected, _, _ = _select_c_with_tie_break(
            c_grid=(0.5, 1.0),
            type_i_by_c={0.5: k / n, 1.0: 0.04},
            power_at_selection_delta={0.5: 0.95, 1.0: 0.60},
            n_simulations_per_cell=n,
            alpha_type_i=0.05,
        )
        return selected == 0.5

    @pytest.mark.parametrize("n", [200, 1900, 2000])
    def test_the_cut_is_the_binomial_tail(self, n: int) -> None:
        k = self._cut(n)
        assert self._admitted(k - 1, n) and not self._admitted(k, n)

    def test_the_registered_floor_cuts_at_112_and_200_at_16(self) -> None:
        """The figures the amendment and Appendix A state."""
        assert (self._cut(1900), self._cut(200)) == (112, 16)

    def test_a_rate_above_alpha_and_not_shown_above_it_is_admitted(self) -> None:
        """110 of 2,000 is 0.055: excluded under the literal 'at or below 0.05', admitted now."""
        assert 110 / 2000 > 0.05
        assert self._admitted(110, 2000)

    def test_a_rate_that_is_no_count_is_refused(self) -> None:
        with pytest.raises(ValueError):
            _select_c_with_tie_break(
                c_grid=(1.0,),
                type_i_by_c={1.0: 0.0512345},
                power_at_selection_delta={1.0: 0.9},
                n_simulations_per_cell=2000,
                alpha_type_i=0.05,
            )

    def test_the_uninformative_bound_stays_alpha(self) -> None:
        """The selection-fail rule reads power against 0.05, unchanged by the amendment."""
        selected, reason, _ = _select_c_with_tie_break(
            c_grid=(1.0,),
            type_i_by_c={1.0: 0.04},
            power_at_selection_delta={1.0: 0.05},
            n_simulations_per_cell=2000,
            alpha_type_i=0.05,
        )
        assert selected is None and reason is not None and "uninformative" in reason


class TestSelectionLogic:
    def test_unambiguous_argmax(self) -> None:
        # c=2.0 has power 0.90 well above the others. Type-I OK for all.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.03},
            power_at_selection_delta={1.0: 0.40, 1.5: 0.50, 2.0: 0.90, 3.0: 0.55},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert selected == 2.0
        assert reason is None
        assert tie_set == (2.0,)

    def test_all_fail_type_i(self) -> None:
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 2.0),
            type_i_by_c={1.0: 0.08, 2.0: 0.12},
            power_at_selection_delta={1.0: 0.90, 2.0: 0.95},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert selected is None
        assert reason is not None
        assert "Type-I" in reason
        assert tie_set == ()

    def test_tie_break_picks_smallest_c(self) -> None:
        # c=1.0 (0.80) and c=1.5 (0.78) sit within 2 SE of the argmax c=2.0 (0.81): the SE of
        # the difference at n=200 is ≈ 0.040, so 2 SE ≈ 0.079. (This said "SE ≈ 0.028;
        # 2 SE ≈ 0.057", a single proportion's SE, and that 1.5 "sits between" — it does not.)
        # c=1.5's Type-I is exactly 0.05, so this case also relies on `<=`; the boundary is
        # pinned deliberately by TestThePairedTieBand.test_a_type_i_exactly_at_alpha_is_admitted.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.04},
            power_at_selection_delta={1.0: 0.80, 1.5: 0.78, 2.0: 0.81, 3.0: 0.40},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        # The argmax is 2.0 (0.81). 1.0 (0.80) and 1.5 (0.78) are within
        # 2 SE of it; 3.0 (0.40) is not. Tied set is {1.0, 1.5, 2.0}.
        assert selected == 1.0
        assert tie_set == (1.0, 1.5, 2.0)

    def test_some_c_fail_type_i(self) -> None:
        # c=3.0 has the highest power but violates Type-I; selection
        # must drop it and pick the next-best surviving c.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.10},
            power_at_selection_delta={1.0: 0.40, 1.5: 0.55, 2.0: 0.85, 3.0: 0.99},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        assert selected == 2.0
        assert 3.0 not in tie_set


# ---------------------------------------------------------------------------
# §9.2 effect-size threshold
# ---------------------------------------------------------------------------


class TestTieBandWidthIsTwoStandardErrors:
    """The literal ``2.0`` in the §9.1 tie rule, which nothing had pinned.

    ``TestStandardErrorOfTheDifference`` pins the *shape* of the standard error and shows
    that a wrong SE picks a different c, but its fixture (0.75 and 0.65 against an argmax
    of 0.80) clears both bands by a wide margin: 0.75 is inside 2 SE and inside 2.2 SE,
    0.65 is outside both. So the multiplier itself was free, and it is the pre-registered
    half of the rule — §9.1 says *two* standard errors, and the tie set decides which ``c``
    the rule selects.

    The fixture puts one candidate in the gap between the two bands. Both powers sit
    exactly on the ``k / 200`` lattice, and the assertions below check that the fixture
    lands where it is claimed to before relying on it.
    """

    def test_a_candidate_just_outside_two_se_is_not_tied(self) -> None:
        n = 200
        p, p_max = 0.71, 0.80
        se = _se_of_difference(p, p_max, n)
        gap = abs(p - p_max)
        assert 2.0 * se < gap <= 2.2 * se, "fixture must sit between the 2.0 and 2.2 bands"
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 2.0),
            type_i_by_c={1.0: 0.04, 2.0: 0.04},
            power_at_selection_delta={1.0: p, 2.0: p_max},
            n_simulations_per_cell=n,
            alpha_type_i=0.05,
        )
        assert reason is None
        assert tie_set == (2.0,), "0.71 is more than 2 SE below 0.80"
        assert selected == 2.0, "a wider band would tie c=1.0 in and select it instead"


class TestEffectSizeThreshold:
    def test_threshold_interpolated_between_grid_points(self) -> None:
        # Power crosses 0.80 between δ=0.1 (power 0.50) and δ=0.3 (power 0.95).
        # Linear interp: fraction = (0.80 - 0.50) / (0.95 - 0.50) = 0.667.
        # MMD² at δ=0.1 = 0.05, at δ=0.3 = 0.30 → threshold ≈ 0.05 + 0.667*0.25.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.20, 0.50, 0.95, 0.99],
            mean_mmds_at_c=[0.001, 0.01, 0.05, 0.30, 0.80],
            target_power=0.80,
        )
        assert threshold is not None
        assert reason is None
        expected = 0.05 + ((0.80 - 0.50) / (0.95 - 0.50)) * (0.30 - 0.05)
        assert math.isclose(threshold, expected, rel_tol=1e-9)

    def test_threshold_extrapolation_guard(self) -> None:
        # Power never reaches 0.80 in the grid.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.04, 0.10, 0.30, 0.60, 0.70],
            mean_mmds_at_c=[0.001, 0.01, 0.05, 0.30, 0.80],
            target_power=0.80,
        )
        assert threshold is None
        assert reason is not None
        assert "never reaches" in reason

    def test_threshold_at_smallest_delta(self) -> None:
        # First grid point already above 0.80 — no interpolation.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.1, 0.3],
            powers_at_c=[0.95, 0.99],
            mean_mmds_at_c=[0.05, 0.30],
            target_power=0.80,
        )
        assert threshold == 0.05
        assert reason is None

    def test_a_curve_that_reaches_the_target_exactly_still_yields_a_threshold(self) -> None:
        """Both comparisons against ``target_power``, at equality.

        Power lives on the ``k / n_simulations`` lattice, so a cell landing exactly on
        an 0.80 target is ordinary — 16 of 20 simulations rejecting. Every fixture above
        clears or misses the target strictly, which leaves two independent spellings
        free: the extrapolation guard (``all(p < target)``, which under ``<=`` declares a
        curve that *reaches* the target to have never reached it) and the crossing scan
        (``p >= target``, which under ``>`` walks off the end into the branch the source
        itself labels a logic error). Both turn a successful §9.2 threshold into "no
        threshold", which the aggregator reads as a calibration failure.
        """
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.1, 0.3],
            powers_at_c=[0.50, 0.80],
            mean_mmds_at_c=[0.05, 0.30],
            target_power=0.80,
        )
        assert reason is None
        assert threshold == pytest.approx(0.30), "the crossing sits on the second point"


class TestInterpThresholdCrossing:
    """The interpolation itself, reached only through the callers above until now.

    `_compute_effect_size_threshold` exercises this indirectly on grids whose crossing
    sits comfortably between two points, so the endpoint conventions — what happens at
    a value *exactly* on target, and at the first grid point — were unconstrained.
    Expected values are computed by hand from the linear form, not recorded.
    """

    def test_interpolates_linearly_between_the_bracketing_points(self) -> None:
        # Crossing 0.25 between (1.0, 0.0) and (2.0, 1.0) sits a quarter of the way.
        assert _interp_threshold_crossing([1.0, 2.0], [0.0, 1.0], 0.25) == pytest.approx(1.25)
        # Asymmetric spacing: (10, 0.2) to (30, 0.6), target 0.5 → 3/4 of the way.
        assert _interp_threshold_crossing([10.0, 30.0], [0.2, 0.6], 0.5) == pytest.approx(25.0)

    def test_a_value_exactly_on_target_counts_as_reaching_it(self) -> None:
        # `y >= target`, so the second point lands the crossing exactly on its own x.
        assert _interp_threshold_crossing([1.0, 2.0], [0.0, 0.5], 0.5) == pytest.approx(2.0)

    def test_the_first_grid_point_is_returned_without_extrapolating(self) -> None:
        """Already above target at the floor: report the floor, never extrapolate below."""
        assert _interp_threshold_crossing([4.0, 8.0], [0.9, 0.95], 0.5) == 4.0

    def test_never_reaching_target_returns_none(self) -> None:
        assert _interp_threshold_crossing([1.0, 2.0, 3.0], [0.1, 0.2, 0.3], 0.9) is None

    # The `y == y_prev` guard can never fire: the loop returns at the *first* index
    # where `y >= target`, so every earlier point is strictly below it, giving
    # `y_prev < target <= y`. That also proves the division below it is never by zero.
    # The branch is dead, but the *condition* is still live — inverting it to `!=` makes
    # it always true and returns `x_prev` instead of interpolating, which the cases above
    # catch. Dead code and an untestable mutant are not the same thing.


# ---------------------------------------------------------------------------
# §6.8.3 synthetic-injection verdict
# ---------------------------------------------------------------------------


class TestSyntheticInjection:
    def test_passes_when_monotonic_and_powerful(self) -> None:
        passed, reason, monotonic, p_at = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.20, 0.50, 0.95, 0.99],
            monotonic_tolerance=0.05,
            n_simulations=100,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is True
        assert reason is None
        assert monotonic is True
        assert p_at == 0.99

    def test_fails_when_not_monotonic(self) -> None:
        passed, reason, monotonic, _ = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.60, 0.40, 0.30, 0.99],
            monotonic_tolerance=0.05,
            n_simulations=100,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is False
        assert monotonic is False
        assert reason is not None
        assert "monotonic" in reason

    def test_fails_when_power_at_target_too_low(self) -> None:
        passed, reason, monotonic, p_at = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.5],
            powers_at_c=[0.05, 0.60],
            monotonic_tolerance=0.05,
            n_simulations=100,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is False
        assert monotonic is True
        assert reason is not None
        assert "target_power" in reason
        assert p_at == 0.60

    def test_a_drop_of_exactly_the_tolerance_is_still_monotone(self) -> None:
        """``nxt < prev - tol`` is strict: a drop landing *on* the tolerance passes.

        The §6.8.3 rule is non-decreasing *within* the tolerance, so the tolerance is
        inclusive; under ``<=`` a curve that drops by exactly the allowance is declared
        non-monotonic and the whole synthetic-injection gate fails. The three fixtures
        above drop by far more or not at all.

        All three numbers are dyadic (0.75, 0.5, 0.25), so ``prev - tol`` is exact and
        the comparison is not decided by representation error — with 0.80/0.75/0.05 it
        would be, and the test would pass for the wrong reason.
        """
        powers = [0.75, 0.5]
        tol = 0.25
        assert powers[1] == powers[0] - tol, "fixture must land exactly on the tolerance"
        passed, _, monotonic, _ = _check_synthetic_injection(
            sorted_deltas=[0.1, 0.5],
            powers_at_c=powers,
            monotonic_tolerance=tol,
            n_simulations=100,
            target_delta_sigma=0.5,
            target_power=0.5,
        )
        assert monotonic is True
        assert passed is True

    def test_a_non_dyadic_step_of_exactly_the_tolerance_is_monotone(self) -> None:
        """0.14 → 0.09 at n = 200 is 28 → 18, a step of exactly 0.05 × 200 (reuse lens R1).

        The dyadic case above cannot tell exact arithmetic from floating point; this one can, since
        ``0.14 − 0.05`` rounds to 0.09000000000000001.
        """
        _, _, monotonic, _ = _check_synthetic_injection(
            sorted_deltas=[0.1, 0.5],
            powers_at_c=[0.14, 0.09],
            monotonic_tolerance=0.05,
            n_simulations=200,
            target_delta_sigma=0.5,
            target_power=0.05,
        )
        assert monotonic is True

    def test_power_exactly_at_the_target_passes(self) -> None:
        """``p_at_target >= target_power`` at equality — the §6.8.3 power criterion.

        The passing fixture above sits at 0.99 against a 0.80 target, where ``>=`` and
        ``>`` agree. On the ``k / n_simulations`` lattice the equality case is the one
        that decides marginal runs, and under ``>`` a curve that exactly meets the
        pre-registered floor is reported as failing it.
        """
        passed, reason, _, p_at = _check_synthetic_injection(
            sorted_deltas=[0.1, 0.5],
            powers_at_c=[0.20, 0.80],
            monotonic_tolerance=0.05,
            n_simulations=100,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert p_at == 0.80
        assert passed is True
        assert reason is None


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


class TestRunPowerSweepValidation:
    #: Small, fast arguments. These tests ran at the production defaults (T = 900, B = 10,000, 200
    #: simulations), so a guard that was moved or deleted turned the test into a full sweep, an
    #: hours-long hang rather than a failure (vacuity lens incident P13, 2026-09-25).
    FAST: ClassVar[dict[str, Any]] = {
        "depth": 4,
        "T_seconds": 20,
        "B": 10,
        "n_simulations_per_cell": 1,
        "n_event_paths": 2,
        "n_baseline_paths": 2,
        "n_eggs_per_window": 2,
        "seed": 5,
    }

    def test_selection_magnitude_must_be_in_grid(self) -> None:
        with pytest.raises(ValueError, match="selection_magnitude"):
            run_power_sweep(
                **self.FAST,
                c_grid=(1.0,),
                magnitude_grid=(0.05, 0.5),
                selection_magnitude=0.1,
                target_magnitude=0.5,
            )

    def test_target_magnitude_must_be_in_grid_before_any_cell_runs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The target's guard, which no test reached (cr1 replay at HEAD, survivor at :561).

        Without it an off-grid target raised ``KeyError`` at the lookup, after the whole grid had
        run. Oracle: a ``ValueError`` with no cell started.
        """
        started: list[int] = []
        monkeypatch.setattr(ps, "_run_cell", lambda **_: started.append(1))
        with pytest.raises(ValueError):
            run_power_sweep(
                **self.FAST,
                c_grid=(1.0,),
                magnitude_grid=(0.05, 0.5),
                selection_magnitude=0.5,
                target_magnitude=0.1,
            )
        assert started == []

    @pytest.mark.parametrize(
        ("kw", "next_stage"),
        [
            ({"c_grid": ()}, "_select_c_with_tie_break"),
            ({"magnitude_grid": ()}, "_require_in_grid"),
        ],
    )
    def test_an_empty_grid_is_refused_by_its_own_guard(
        self, monkeypatch: pytest.MonkeyPatch, kw: dict[str, Any], next_stage: str
    ) -> None:
        """The empty-grid guards, located by ordering rather than by their message.

        Without them the next stage raises the same ``ValueError``: ``max()`` of an empty sequence
        in the selection, or the grid lookup. These were pinned with ``match=``, which CLAUDE.md
        forbids for prose and which the type-only spelling would make vacuous (vacuity lens V8,
        2026-09-25). The spy shows the stage after the guard was never reached.
        """
        real = getattr(ps, next_stage)
        reached: list[str] = []

        def spy(*a: Any, **k: Any) -> Any:
            reached.append(next_stage)
            return real(*a, **k)

        monkeypatch.setattr(ps, next_stage, spy)
        with pytest.raises(ValueError):
            run_power_sweep(**{**self.FAST, **kw})
        assert reached == []

    def test_small_sample_sizes_rejected(self) -> None:
        with pytest.raises(ValueError, match=">= 2"):
            run_power_sweep(**{**self.FAST, "n_event_paths": 1})

    def test_rho_out_of_range_rejected(self) -> None:
        # Under the default generator (ii), magnitudes are inter-egg ρ ∈ [0, 1).
        with pytest.raises(ValueError, match=r"\[0, 1\)"):
            run_power_sweep(
                **self.FAST,
                c_grid=(1.0,),
                magnitude_grid=(0.1, 1.5),
                selection_magnitude=0.1,
                target_magnitude=0.1,
            )

    def test_invalid_injection_rejected(self) -> None:
        with pytest.raises(ValueError, match="injection must be"):
            run_power_sweep(**self.FAST, injection="bogus")  # type: ignore[arg-type]


class TestRunPowerSweepGuardBoundaries:
    """The same guards, located rather than merely triggered.

    Every rejection test above uses a value far outside the bound — ``n_event_paths=1``
    against a floor of 2, ``ρ = 1.5`` against a ceiling of 1 — which proves the guard
    fires but not *where*. A floor that had crept to 3, or a ceiling that had loosened
    to 1.1, refuses those same inputs and nothing fails; and no test ever passed the
    smallest legal value, so every floor could also have been tightened by one.

    The technique is the one ``TestOutcome8ControlGuardBoundaries`` uses: the guards run
    in declaration order, so a value that is legal for the guard under test is shown
    legal by the call reaching the *next* guard and failing there with a different
    message. That separates "this guard accepted it" from "the whole call happened to
    succeed", and costs no simulation — every case below raises before the first cell.
    """

    @staticmethod
    def _run(**over: Any) -> PowerSweepResult:
        kwargs: dict[str, Any] = {
            "c_grid": (1.0,),
            "magnitude_grid": (0.05, 0.5),
            "selection_magnitude": 0.5,
            "target_magnitude": 0.5,
            "depth": 4,
            "T_seconds": 30,
            "B": 10,
        }
        kwargs.update(over)
        return run_power_sweep(**kwargs)

    def test_one_simulation_per_cell_is_legal_and_zero_is_not(self) -> None:
        """``n_simulations_per_cell >= 1``: one cell of one simulation is a legal sweep.

        Tightened to ``>= 2`` it is refused; loosened to ``>= 0`` an empty cell reaches
        ``_run_cell`` and the rejection rate is a division by zero.
        """
        with pytest.raises(ValueError, match="n_event_paths and n_baseline_paths"):
            self._run(n_simulations_per_cell=1, n_event_paths=1)
        with pytest.raises(ValueError, match="n_simulations_per_cell must be"):
            self._run(n_simulations_per_cell=0, n_event_paths=1)

    def test_two_paths_a_side_is_the_smallest_legal_sample(self) -> None:
        """``>= 2`` on each side — the unbiased MMD² denominator ``n(n-1)``.

        Both operands are set to the boundary at once, so either half tightening to
        ``> 2`` fires.
        """
        with pytest.raises(ValueError, match="n_eggs_per_window"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=0)

    def test_two_eggs_is_the_floor_and_one_is_refused_at_entry(self) -> None:
        """``n_eggs_per_window >= 2``, the same floor as the Outcome-8 control.

        This pinned 1 as legal "because this sweep also runs the mean-shift arm". But the sweep
        always runs its Phase-5 arm too, which needs two eggs, and at 1 it failed only after every
        Phase-3 cell had run (seams lens S7, 2026-09-24). Two passes this guard and reaches the
        next one; one is refused here.
        """
        with pytest.raises(ValueError, match="alpha_rejection and alpha_type_i"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, alpha_rejection=1.5)
        with pytest.raises(ValueError, match="n_eggs_per_window must be"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=1, alpha_rejection=1.5)

    @pytest.mark.parametrize("alpha", ["alpha_rejection", "alpha_type_i"])
    def test_each_alpha_is_bounded_just_above_one(self, alpha: str) -> None:
        """1.05, not 1.5 — and each α checked on its own.

        A ceiling that had loosened to 1.1 still refuses 1.5, so only the tightest value
        on the wrong side locates it. The two αs share one ``or``: under ``and`` an
        out-of-range α passes whenever the *other* one is fine, which is every
        production call. ``target_power`` is set out of range too, so the ``and`` mutant
        and the loosened ceiling both fall through to the next guard and are named by
        its message instead of this one.
        """
        with pytest.raises(ValueError, match="alpha_rejection and alpha_type_i"):
            self._run(**{alpha: 1.05}, target_power=1.05)

    def test_target_power_is_inclusive_at_one_and_bounded_just_above(self) -> None:
        """``0 < target_power <= 1``: "every simulation rejects" is a legal, strict target."""
        with pytest.raises(ValueError, match="target_power must lie"):
            self._run(target_power=1.05, monotonic_tolerance=-1.0)
        with pytest.raises(ValueError, match="monotonic_tolerance must be"):
            self._run(target_power=1.0, monotonic_tolerance=-1.0)

    def test_a_zero_monotonic_tolerance_is_legal(self) -> None:
        """``>= 0``: zero tolerance is the strictest §6.8.3 rule, not an invalid one."""
        with pytest.raises(ValueError, match=r"\[0, 1\)"):
            self._run(monotonic_tolerance=0.0, magnitude_grid=(0.05, 1.05), target_magnitude=0.05)

    def test_the_correlation_ceiling_is_located_just_above_one(self) -> None:
        """ρ ∈ [0, 1) with 1.05 rather than 1.5, and 0.0 shown legal on the other side.

        ``selection_magnitude`` is left off the grid so a loosened ceiling falls through
        to the in-grid check and is named by that message instead.
        """
        with pytest.raises(ValueError, match=r"\[0, 1\)"):
            self._run(magnitude_grid=(0.1, 1.05), selection_magnitude=0.7, target_magnitude=0.1)
        with pytest.raises(ValueError, match="selection_magnitude"):
            self._run(magnitude_grid=(0.0, 0.1), selection_magnitude=0.7, target_magnitude=0.1)


# ---------------------------------------------------------------------------
# End-to-end small sweep (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestEndToEndSmallSweep:
    """A real run of the joint runner on a small grid.

    Marked slow: even with B=400 and 12 simulations per cell, each
    Test A call runs B+1 unbiased MMD² evaluations. To keep the test
    under a minute we additionally reduce ``T_seconds`` to the
    shortest locked window (60 s) and ``depth`` to 4 (smallest locked
    depth). The runner's logic does not depend on these choices.
    """

    def test_runs_end_to_end_and_rates_look_sensible(self) -> None:
        # Default injection is generator (ii) — inter-egg correlation. ρ = 0.7
        # inflates the network variance ~3.8× at N=5, which the network-path
        # Test A detects strongly (matching the ρ used in the Phase-5 battery).
        result = run_power_sweep(
            depth=4,
            T_seconds=60,
            c_grid=(1.0, 2.0),
            magnitude_grid=(0.0, 0.7),
            n_simulations_per_cell=12,
            B=400,
            n_event_paths=20,
            n_baseline_paths=20,
            selection_magnitude=0.7,
            target_magnitude=0.7,
            # The §9.1 Type-I constraint is unresolvable at the pre-reg 0.05 with
            # only 12 sims (1/12 ≈ 0.083 > 0.05 is well within MC noise of a
            # 0.05 true rate). Relax it here so selection succeeds — this test
            # validates wiring, not the production Type-I calibration.
            alpha_type_i=0.20,
            seed=20_260_513,
        )
        assert result.injection == "inter_egg_correlation"
        # Shape / coverage of the Phase-3 simulation grid.
        assert set(result.simulation_grid.keys()) == {
            (1.0, 0.0),
            (1.0, 0.7),
            (2.0, 0.0),
            (2.0, 0.7),
        }
        assert set(result.type_i_by_c.keys()) == {1.0, 2.0}
        for c in (1.0, 2.0):
            # ρ = 0 → null rejection rate (≤ 2× alpha target).
            assert result.simulation_grid[(c, 0.0)] <= 0.20, (
                f"c={c}: rho=0 rejection rate {result.simulation_grid[(c, 0.0)]} "
                "should be near alpha=0.05"
            )
            # Type-I is read from the ρ = 0 cell: the same number, not a second bound on it
            # (this restated the line above as `<= 0.25`; linear lens cut list, 2026-09-25).
            assert result.type_i_by_c[c] == result.simulation_grid[(c, 0.0)]
            # ρ = 0.7 on n=20-vs-20 paths should reject most of the time.
            assert result.simulation_grid[(c, 0.7)] >= 0.50, (
                f"c={c}: rho=0.7 rejection rate {result.simulation_grid[(c, 0.7)]} should be high"
            )
        # §9.1 selection must succeed (Type-I is fine, power is high).
        assert result.selection_failed is False
        assert result.selected_c in (1.0, 2.0)
        assert set(result.mean_mmd_grid.keys()) == set(result.simulation_grid.keys())
        # --- Phase-5 arm (M_b primary, no c dimension) ---
        assert set(result.phase5_simulation_grid.keys()) == {0.0, 0.7}
        # ρ = 0.7 lifts the M_b off-diagonal, so the Phase-5 rejection rate
        # at ρ=0.7 should exceed the null cell at ρ=0.
        assert result.phase5_simulation_grid[0.7] >= result.phase5_simulation_grid[0.0]
        # Realistic-ρ power is recorded (not gated) for both arms. What it measures, and each
        # gate's verdict, are pinned by TestTheSweepGatesReadTheirOwnCurves: the checks here were
        # a type check and two range checks on a rate, which any value passes (vacuity lens V2).
        assert result.power_at_realistic_rho is not None
        # Echo round-trip.
        assert result.B == 400
        assert result.n_simulations_per_cell == 12


# ---------------------------------------------------------------------------
# The per-cell counting rules (the numbers every grid above is made of)
# ---------------------------------------------------------------------------


class TestCellRejectionCounting:
    """``_run_cell`` and ``_run_phase5_cell`` turn p-values into the rejection rates
    that every power grid, every Type-I column and every threshold crossing in this
    module is built from — and nothing read either rule back. The sweeps above assert
    that a strong injection has high power and a null has low power, which is true
    whatever the counter starts at and whichever way the comparison at ``alpha`` falls.

    Both rules are pinned here against a hand-computed answer rather than a recorded
    one, by choosing ``alpha`` so the outcome is forced: below every attainable
    p-value the rate must be exactly 0, above 1 it must be exactly 1.
    """

    CELL: ClassVar[dict[str, Any]] = {
        "injection": "inter_egg_correlation",
        "depth": 4,
        "T_seconds": 40,
        "B": 20,
        "n_event_paths": 6,
        "n_baseline_paths": 6,
        "n_eggs_per_window": 8,
        "n_simulations": 1,
        "master_seed": 5,
    }

    def test_rejection_is_strict_at_alpha(self) -> None:
        """``p < alpha``, at a p-value that sits exactly on alpha.

        The Phipson–Smyth lattice ``(1 + k) / (B + 1)`` has a floor knowable without running
        anything: ``k >= 0``, so the smallest p-value any permutation test here can return is
        ``1 / (B + 1)``, reached when no draw matches the observed. A well-separated injection
        reaches it, and the run at ``2 / (B + 1)`` below proves this one does — otherwise the
        strict case would be vacuous. At ``alpha = 1 / (B + 1)`` the two spellings disagree.
        ``<`` is §7.1's convention ("p < 0.05") and the conservative side: its level at such an
        alpha is below alpha, where ``<=`` would have level exactly alpha. Such alphas are not
        rare — 0.05 is one at B = 19, 199 and 9,999. (This said no fixed alpha lands on the
        lattice by accident and that ``<=`` is anti-conservative; conformance lens, 2026-09-25.)
        """
        floor = 1.0 / (20 + 1.0)
        strong: dict[str, Any] = dict(self.CELL, c=1.0, magnitude_event=0.9, magnitude_baseline=0.0)
        assert _run_cell(alpha_rejection=2.0 * floor, **strong).rejection_rate == 1.0, (
            "fixture must actually sit on the lattice floor, or the next case is vacuous"
        )
        assert _run_cell(alpha_rejection=floor, **strong).rejection_rate == 0.0

    def test_the_rate_is_the_fraction_of_rejections(self) -> None:
        """The counter's zero point: ``n_reject`` starts empty and ends at n.

        With ``alpha`` above 1 every simulation rejects and the rate is exactly 1.0;
        with ``alpha`` below the lattice floor none does and it is exactly 0.0. Any
        offset in the count shows up immediately at both ends.
        """
        cell: dict[str, Any] = dict(
            self.CELL, c=1.0, magnitude_event=0.2, magnitude_baseline=0.0, n_simulations=3
        )
        assert _run_cell(alpha_rejection=1.5, **cell).rejection_rate == 1.0
        assert _run_cell(alpha_rejection=1e-9, **cell).rejection_rate == 0.0

    def test_the_mean_mmd_accumulates_with_the_right_sign(self) -> None:
        """``mmd_sum += ...`` — the §9.2 threshold is read straight off this number.

        ``mean_mmd_squared`` is the y-axis of the effect-size interpolation: the
        pre-registered clean-rejection threshold *is* an interpolated value from
        ``mean_mmd_grid``. Nothing read it back — the sweeps assert the grid's *keys*
        and the rejection rates, never a value — so the accumulator could subtract and
        the only symptom would be a negative threshold in the verdict JSON.

        A well-separated pair has a strictly positive unbiased MMD², which is the
        oracle here; under subtraction the mean is its negation.
        """
        strong: dict[str, Any] = dict(self.CELL, c=1.0, magnitude_event=0.9, magnitude_baseline=0.0)
        assert _run_cell(alpha_rejection=0.05, **strong).mean_mmd_squared > 0.0

    def test_phase5_rejection_is_strict_at_alpha(self) -> None:
        """``p < alpha`` in the Phase-5 cell, at a p-value sitting exactly on alpha.

        The counters test below forces its answer with an alpha above 1 and one below
        the lattice floor, where ``<`` and ``<=`` cannot disagree. The floor itself,
        ``1 / (B + 1)``, is where they do: a strong injection drives all four p-values
        onto it, and the run at twice the floor proves this fixture does.
        """
        floor = 1.0 / (20 + 1.0)
        cell: dict[str, Any] = {
            "injection": "inter_egg_correlation",
            "magnitude": 0.9,
            "depth": 4,
            "T_seconds": 40,
            "B": 20,
            "n_event_paths": 6,
            "n_baseline_paths": 6,
            "n_eggs_per_window": 8,
            "n_simulations": 1,
            "master_seed": 5,
        }
        at_floor = _run_phase5_cell(alpha_rejection=2.0 * floor, **cell)
        assert all(rate == 1.0 for rate in at_floor.values()), (
            "fixture must put every summary on the lattice floor, or this proves nothing"
        )
        strict = _run_phase5_cell(alpha_rejection=floor, **cell)
        assert all(rate == 0.0 for rate in strict.values())

    def test_every_phase5_summary_counter_starts_at_zero(self) -> None:
        """Four independent counters, and only the aggregate behaviour was ever checked.

        ``_run_phase5_cell`` returns one rate per M_b summary plus the joint, and the
        Outcome-8 discrimination reads the per-summary entries individually. Each is
        seeded from its own literal ``0`` in the counts dict, so one of them can carry a
        constant offset while the other three and the joint stay right — and a rate of
        ``1/n`` under a null reads as an ordinary Monte-Carlo fluctuation, not a bug.
        """
        cell: dict[str, Any] = {
            "injection": "inter_egg_correlation",
            "magnitude": 0.0,
            "depth": 4,
            "T_seconds": 40,
            "B": 20,
            "n_event_paths": 4,
            "n_baseline_paths": 4,
            "n_eggs_per_window": 4,
            "n_simulations": 2,
            "master_seed": 5,
        }
        keys = {"offdiagonal_mean", "spectral_radius", "participation_ratio", "joint"}
        none_reject = _run_phase5_cell(alpha_rejection=1e-9, **cell)
        assert set(none_reject) == keys
        assert all(rate == 0.0 for rate in none_reject.values())
        all_reject = _run_phase5_cell(alpha_rejection=1.5, **cell)
        assert all(rate == 1.0 for rate in all_reject.values())


class TestVerdictFlagsOnBothBranches:
    """The §10 booleans, from a real sweep, on both sides of the §9.1 selection.

    ``phi_scaling_passed``, ``effect_size_threshold_passed``, ``synthetic_injection_passed``
    and the ``monotonic`` entry in the criterion are what the aggregator reads to decide
    whether Phase 6 passed. Two things were missing. The success flag was only ever
    asserted on a *hand-constructed* ``PowerSweepResult`` in the verdict tests, never on
    one a run produced — so the line that computes it from the threshold could be
    inverted and only an end-to-end run would notice. And the whole ``else`` branch —
    the four flags a §9.1 selection failure hard-codes to ``False`` — had never executed
    at all: no test has ever made the selection fail.

    Both branches are reached here in hundredths of a second, by choosing α rather than
    by growing the geometry: an ``alpha_rejection`` of 0.99 makes the null cell reject
    every time, so no c can satisfy a 0.001 Type-I constraint and selection fails; a
    moderate α with a strong injection separates cleanly and it succeeds.
    """

    BASE: ClassVar[dict[str, Any]] = {
        "depth": 4,
        "T_seconds": 20,
        "c_grid": (1.0,),
        "magnitude_grid": (0.0, 0.9),
        "selection_magnitude": 0.9,
        "target_magnitude": 0.9,
        "n_simulations_per_cell": 1,
        "B": 10,
        "n_event_paths": 2,
        "n_baseline_paths": 2,
        "n_eggs_per_window": 2,
        "realistic_rho": 0.0,
        "seed": 5,
    }

    def test_a_successful_sweep_reports_its_threshold_as_passed(self) -> None:
        result = run_power_sweep(
            alpha_rejection=0.5, alpha_type_i=0.9, target_power=0.5, **self.BASE
        )
        assert result.selection_failed is False
        assert result.effect_size_threshold_for_clean_rejection is not None
        assert result.effect_size_threshold_passed is True
        assert result.synthetic_injection_passed is True
        assert result.criterion["synthetic_injection"]["monotonic"] is True

    def test_a_failed_selection_fails_every_downstream_gate(self) -> None:
        """No c selected ⇒ no threshold, no injection verdict, no monotonicity claim.

        Each of the four is a separate hard-coded ``False``. Flipping any one of them
        reports a gate as *passed* on a run where §9.1 never chose a φ-scaling — the
        single most consequential direction a calibration flag can move, and invisible
        to every other test because the branch is unreachable from a healthy sweep.
        """
        result = run_power_sweep(alpha_rejection=0.99, alpha_type_i=0.001, **self.BASE)
        assert result.type_i_by_c[1.0] > 0.001, "fixture must violate the Type-I constraint"
        assert result.selection_failed is True
        assert result.selected_c is None
        assert result.phi_scaling_passed is False
        assert result.effect_size_threshold_passed is False
        assert result.synthetic_injection_passed is False
        assert result.criterion["synthetic_injection"]["monotonic"] is False


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_grid(self) -> None:
        kwargs: dict[str, object] = {
            "depth": 4,
            "T_seconds": 60,
            "c_grid": (1.0,),
            "magnitude_grid": (0.0, 0.5),
            "n_simulations_per_cell": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "selection_magnitude": 0.5,
            "target_magnitude": 0.5,
            "seed": 42,
        }
        a = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        b = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        assert a.simulation_grid == b.simulation_grid
        assert a.type_i_by_c == b.type_i_by_c
        assert a.mean_mmd_grid == b.mean_mmd_grid
        # The Phase-5 arm is deterministic under the same seed too.
        assert a.phase5_simulation_grid == b.phase5_simulation_grid
        assert a.phase5_power_at_realistic_rho == b.phase5_power_at_realistic_rho


# ---------------------------------------------------------------------------
# Verdict integration
# ---------------------------------------------------------------------------


def _toy_result() -> PowerSweepResult:
    """A constructed PowerSweepResult — no simulations run."""
    sim_grid = {(1.0, 0.1): 0.30, (1.0, 0.5): 0.85, (2.0, 0.1): 0.80, (2.0, 0.5): 0.95}
    mmd_grid = {(1.0, 0.1): 0.05, (1.0, 0.5): 0.40, (2.0, 0.1): 0.08, (2.0, 0.5): 0.60}
    type_i = {1.0: 0.04, 2.0: 0.06}
    criterion = {
        "name": "legacy per-small-set power sweep (pre-2026-07-10 §9.1/§9.2/§6.8.3 forms)",
        "simulation_grid": {f"c={c},delta={d}": v for (c, d), v in sim_grid.items()},
        "type_i_by_c": {f"c={c}": v for c, v in type_i.items()},
    }
    return PowerSweepResult(
        simulation_grid=sim_grid,
        mean_mmd_grid=mmd_grid,
        type_i_by_c=type_i,
        selected_c=1.0,
        selection_failed=False,
        selection_failure_reason=None,
        tie_set=(1.0,),
        phi_scaling_passed=True,
        effect_size_threshold_for_clean_rejection=0.12,
        effect_size_threshold_passed=True,
        effect_size_failure_reason=None,
        synthetic_injection_passed=True,
        synthetic_injection_failure_reason=None,
        phase5_simulation_grid={0.1: 0.30, 0.5: 0.85},
        phase5_injection_passed=True,
        phase5_injection_failure_reason=None,
        power_at_realistic_rho=0.42,
        phase5_power_at_realistic_rho=0.18,
        injection="inter_egg_correlation",
        criterion=criterion,
        n_simulations_per_cell=20,
        B=500,
        config_echo={"placeholder": True},
    )


class TestVerdictIntegration:
    def test_writes_verdict_with_tuple_keys_stringified(self, tmp_path: Path) -> None:
        path = tmp_path / "power_sweep.json"
        payload = write_power_sweep_verdict(
            _toy_result(),
            path,
            git_commit="deadbeef",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            notes="toy run",
        )
        assert payload.control_id == "§9.1+§9.2+§6.8.3"
        loaded = json.loads(path.read_text())
        # Tuple-keyed fields stringified by _verdict._json_sanitise.
        sim_grid_keys = loaded["result"]["simulation_grid"].keys()
        assert "(1.0, 0.1)" in sim_grid_keys
        assert "(2.0, 0.5)" in sim_grid_keys
        # The type_i_by_c top-level field has float keys; those round to
        # repr-form strings (e.g. "1.0").
        type_i_keys = loaded["result"]["type_i_by_c"].keys()
        assert "1.0" in type_i_keys
        assert "2.0" in type_i_keys

    def test_overwrite_refusal_through_convenience_wrapper(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_power_sweep_verdict(
            _toy_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_power_sweep_verdict(
                _toy_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            )

    def test_failure_state_serialises(self, tmp_path: Path) -> None:
        # §9.1 failure: encode that into a result and verify the verdict
        # output carries enough information for a downstream aggregator to
        # apply §10's demotion logic.
        failing = PowerSweepResult(
            simulation_grid={(1.0, 0.1): 0.90, (1.0, 0.5): 0.99},
            mean_mmd_grid={(1.0, 0.1): 0.10, (1.0, 0.5): 0.50},
            type_i_by_c={1.0: 0.20},  # violates Type-I
            selected_c=None,
            selection_failed=True,
            selection_failure_reason="no c satisfies Type-I <= 0.050; observed 0.200",
            tie_set=(),
            phi_scaling_passed=False,
            effect_size_threshold_for_clean_rejection=None,
            effect_size_threshold_passed=False,
            effect_size_failure_reason="no c selected (§9.1 failure)",
            synthetic_injection_passed=False,
            synthetic_injection_failure_reason="no c selected (§9.1 failure)",
            phase5_simulation_grid={0.1: 0.05, 0.5: 0.07},
            phase5_injection_passed=False,
            phase5_injection_failure_reason="Phase-5 power below target",
            power_at_realistic_rho=None,
            phase5_power_at_realistic_rho=0.05,
            injection="inter_egg_correlation",
            criterion={"name": "§9.1+§9.2+§6.8.3"},
            n_simulations_per_cell=20,
            B=500,
            config_echo={},
        )
        path = tmp_path / "fail.json"
        write_power_sweep_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            notes="all c values violated Type-I",
        )
        loaded = json.loads(path.read_text())
        # All §10-relevant booleans must be present and False, including the
        # new Phase-5 power gate the aggregator's ".phase5" key reads.
        assert loaded["result"]["phi_scaling_passed"] is False
        assert loaded["result"]["effect_size_threshold_passed"] is False
        assert loaded["result"]["synthetic_injection_passed"] is False
        assert loaded["result"]["phase5_injection_passed"] is False
        # The failure reason is visible to the aggregator.
        assert loaded["result"]["selected_c"] is None
        assert "Type-I" in loaded["result"]["selection_failure_reason"]


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestPreRegDefaults:
    def test_the_c_grid_matches_the_pre_registration(self) -> None:
        """§9.1's locked grid, amended 2026-07-11 to extend below 1."""
        assert DEFAULT_C_GRID == (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
        assert DEFAULT_INJECTION == "inter_egg_correlation"  # amendment 2026-06-01 item 4

    def test_the_legacy_magnitude_grid_is_pinned(self) -> None:
        """Not pre-registered: the legacy sweep's own ρ grid, chosen at ``bbf4b70``.

        Pinned so it moves only deliberately; the aggregator audits it as a default. This test
        was named "grids match pre-registration" and called this grid "locked per §6.8.3",
        which has named no ρ grid (claims lens C6, 2026-09-24).
        """
        assert DEFAULT_MAGNITUDE_GRID == (0.05, 0.1, 0.2, 0.35, 0.5)


class TestSyntheticNetworkPathBitIdentity:
    """``_synthetic_network_path`` claims bit-identity with ``Window.network_path``.

    Nothing checked it, and the claim went false on 2026-08-19: the origin-restart
    amendment reached ``paths/features.py`` while this function and both ``Window``
    constructors kept their own copies of the §5.1 lift (amendment 2026-08-24). All four
    now route through :func:`gcpsig.paths.transforms.lift_to_path`; this pins that they
    still do.
    """

    def test_matches_window_network_path_byte_for_byte(self) -> None:
        import numpy as np

        from gcpsig.controls.runners.power_sweep import _synthetic_network_path
        from gcpsig.paths.window import Window

        rng = np.random.default_rng(20260824)
        trial_sums = (rng.normal(size=(120, 5)) * 7.07 + 100.0).astype(np.float32)
        window = Window(
            t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
            duration_seconds=120,
            egg_ids=(1, 2, 3, 4, 5),
            trial_sums=trial_sums,
            valid_mask=np.ones_like(trial_sums, dtype=bool),
        )
        np.testing.assert_array_equal(
            _synthetic_network_path(trial_sums, T=120.0), window.network_path()
        )


# ---------------------------------------------------------------------------
# Round-3 invariants (2026-09-24)
# ---------------------------------------------------------------------------


class TestTheSelectionRuleAtItsEdges:
    """I2, I4 and I5: the §9.1 rule at tied maxima, dead runs and the exact 2-SE boundary."""

    def test_a_c_within_2_se_of_any_maximiser_is_tied(self) -> None:
        """I2 (amendment 2026-09-24): 0.5 and 1.0 share the top power; 0.25 is 0.05 below.

        Against 0.5 (8 discordant) 2 paired SE is 0.031; against 1.0 (18 discordant) it is 0.050.
        Pairing with one chosen maximiser made the answer depend on grid order.
        """
        n = 200
        d25 = [i < 150 for i in range(n)]
        d05 = [i < 160 for i in range(n)]
        d10 = [8 <= i < 168 for i in range(n)]
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(0.25, 0.5, 1.0),
            type_i_by_c={0.25: 0.04, 0.5: 0.04, 1.0: 0.04},
            power_at_selection_delta={0.25: 0.75, 0.5: 0.80, 1.0: 0.80},
            n_simulations_per_cell=n,
            alpha_type_i=0.05,
            rejections_by_c={0.25: d25, 0.5: d05, 1.0: d10},
        )
        assert (selected, reason, tie_set) == (0.25, None, (0.25, 0.5, 1.0))

    def test_a_selection_that_detects_nothing_fails(self) -> None:
        """I4 (amendment 2026-09-24): every power at 0.0 'selected' the smallest c."""
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(0.25, 0.5),
            type_i_by_c={0.25: 0.0, 0.5: 0.0},
            power_at_selection_delta={0.25: 0.0, 0.5: 0.0},
            n_simulations_per_cell=6,
            alpha_type_i=0.05,
        )
        assert selected is None and reason is not None and tie_set == ()

    def test_a_best_power_just_above_the_bound_is_informative(self) -> None:
        selected, reason, _ = _select_c_with_tie_break(
            c_grid=(0.25, 0.5),
            type_i_by_c={0.25: 0.0, 0.5: 0.0},
            power_at_selection_delta={0.25: 0.0, 0.5: 11 / 200},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert (selected, reason) == (0.5, None)

    @pytest.mark.parametrize("both", range(0, 75))
    def test_a_gap_of_exactly_two_paired_se_is_tied(self, both: int) -> None:
        """I5: 8 against 18 discordant of 100 puts the gap at exactly 2 paired SE, whatever the
        concordant count; in floating point 18 of these 75 came out "not tied"."""
        rest = 100 - both - 26
        a = [True] * both + [True] * 8 + [False] * 18 + [False] * rest
        b = [True] * both + [False] * 8 + [True] * 18 + [False] * rest
        selected, _, tie_set = _select_c_with_tie_break(
            c_grid=(0.25, 0.5),
            type_i_by_c={0.25: 0.04, 0.5: 0.04},
            power_at_selection_delta={0.25: sum(a) / 100, 0.5: sum(b) / 100},
            n_simulations_per_cell=100,
            alpha_type_i=0.05,
            rejections_by_c={0.25: a, 0.5: b},
        )
        assert tie_set == (0.25, 0.5) and selected == 0.25

    def test_the_independent_band_is_exact_at_its_boundary_too(self) -> None:
        """I5: at n = 100, 56 against 42 sits exactly on the independent band."""
        selected, _, tie_set = _select_c_with_tie_break(
            c_grid=(0.25, 0.5),
            type_i_by_c={0.25: 0.04, 0.5: 0.04},
            power_at_selection_delta={0.25: 42 / 100, 0.5: 56 / 100},
            n_simulations_per_cell=100,
            alpha_type_i=0.05,
        )
        assert tie_set == (0.25, 0.5) and selected == 0.25


class TestTheCr1SurvivorsAtHead:
    """Chunk 1's campaign survivors, replayed at HEAD and closed here (cr1, 1012464 + local replay)."""

    def test_a_top_power_exactly_at_the_type_i_bound_is_uninformative(self) -> None:
        """§9.1's I4 rule: a top admissible power not *above* the Type-I bound selects nothing.

        At n = 20, 0.05 is one rejection, and both powers sit exactly on the bound. ``<=`` → ``<``
        at the rule survived: every fixture was off the boundary (``power_sweep.py:2111``).
        """
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 2.0),
            type_i_by_c={1.0: 0.05, 2.0: 0.05},
            power_at_selection_delta={1.0: 0.05, 2.0: 0.05},
            n_simulations_per_cell=20,
            alpha_type_i=0.05,
        )
        assert selected is None
        assert reason is not None
        assert tie_set == ()

    @pytest.mark.parametrize(("p1", "p2"), [(0.1234, 0.9876), (0.9876, 0.1234)])
    def test_off_lattice_powers_far_apart_are_not_tied(self, p1: float, p2: float) -> None:
        """The floating-point fallback compares ``|p1 − p2|``: without the ``abs`` a lower first
        power was "tied" to any higher one (``power_sweep.py:2209``, drop-abs)."""
        assert ps._independent_tied(p1, p2, 100) is False

    def test_a_target_off_the_grid_does_not_pass(self) -> None:
        """``_check_synthetic_injection``'s own refusal (``power_sweep.py:2309``, False → True).

        ``run_power_sweep``'s entry guard makes the branch unreachable from there; the function
        is still the §6.8.3 rule's one statement and must not pass a target it cannot read.
        """
        passed, reason, _, p_at = _check_synthetic_injection(
            sorted_deltas=[0.1, 0.5],
            powers_at_c=[0.5, 0.99],
            monotonic_tolerance=0.05,
            n_simulations=100,
            target_delta_sigma=0.3,
            target_power=0.80,
        )
        assert passed is False
        assert reason is not None
        assert p_at is None

    @pytest.mark.parametrize(("event", "baseline"), [(1, 2), (2, 1)])
    def test_one_path_a_side_is_refused_before_any_cell(
        self, monkeypatch: pytest.MonkeyPatch, event: int, baseline: int
    ) -> None:
        """The unbiased MMD² needs two paths a side; ``< 2`` → ``< 1`` at the entry guard
        (``power_sweep.py:537``) let one through to the cells."""
        started: list[int] = []
        monkeypatch.setattr(ps, "_run_cell", lambda **_: started.append(1))
        with pytest.raises(ValueError):
            run_power_sweep(
                c_grid=(1.0,), magnitude_grid=(0.05, 0.5), selection_magnitude=0.5,
                target_magnitude=0.5, n_simulations_per_cell=1, B=10, depth=4, T_seconds=60,
                n_event_paths=event, n_baseline_paths=baseline, seed=5,
            )  # fmt: skip
        assert started == []

    def test_a_cell_outcome_is_frozen(self) -> None:
        """Results are immutable (``:1607``, ``_CellOutcome``'s frozen=True → False)."""
        import dataclasses

        cell = ps._CellOutcome(rejection_rate=0.5, mean_mmd_squared=0.1, n_simulations=2)
        with pytest.raises(dataclasses.FrozenInstanceError):
            cell.rejection_rate = 1.0  # type: ignore[misc]

    def test_the_sweep_result_is_frozen(self) -> None:
        """``PowerSweepResult`` is declared frozen (``:298``); building one needs a full sweep,
        so the declaration is read, which the frozen=False mutant changes."""
        assert PowerSweepResult.__dataclass_params__.frozen is True  # type: ignore[attr-defined]

    def test_empty_paired_outcomes_are_refused(self) -> None:
        """``len(a) != len(b) or not a``: ``or`` → ``and`` let two empty vectors through, and the
        SE then divided by ``n³ = 0`` (``:2160``). A ``ValueError``, not a ``ZeroDivisionError``."""
        with pytest.raises(ValueError):
            _paired_se_of_difference([], [])

    def test_a_curve_exactly_at_the_target_at_the_first_point_is_at_the_floor(self) -> None:
        """Non-strict reaches the target *at* ys[0]; strict needs to pass it (``:1599``, >= → >)."""
        assert ps._at_grid_floor([0.8, 0.9], 0.8) is True
        assert ps._at_grid_floor([0.8, 0.9], 0.8, strict=True) is False

    def test_the_mean_mmd_is_the_sum_over_n(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """§9.2's threshold interpolates ``mean_mmd_squared``; the sign test ran at n = 1, where
        dividing and multiplying agree (``:1685``, / → *). Oracle: the arithmetic mean of
        stubbed statistics 1 and 3 is 2."""
        values = iter([1.0, 3.0])

        def test_a(*args: Any, **kwargs: Any) -> Any:
            from types import SimpleNamespace

            return SimpleNamespace(p_value=0.5, mmd_squared=next(values))

        monkeypatch.setattr(ps, "_run_test_a_unchecked_window_size", test_a)
        cell = _run_cell(
            injection="inter_egg_correlation", c=1.0, magnitude_event=0.0, magnitude_baseline=0.0,
            depth=4, T_seconds=40, B=20, n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=4,
            n_simulations=2, alpha_rejection=0.05, master_seed=5,
        )  # fmt: skip
        assert cell.mean_mmd_squared == 2.0


class TestTheSweepRefusesAtEntry:
    """Refused *at entry*: each case also asserts no cell ran.

    Without that, a later guard raises the same ``ValueError`` at the first cell (``SeedSequence``
    on −1.0, ``round(nan)``), so the tests passed with the guards deleted or moved after the cell
    loop (vacuity lens V6, 2026-09-25). The bad c is second, so the first cell would be legal.
    """

    @staticmethod
    def _spy_cells(monkeypatch: pytest.MonkeyPatch) -> list[float]:
        real = ps._run_cell
        calls: list[float] = []

        def spy(**kw: Any) -> Any:
            calls.append(kw["c"])
            return real(**kw)

        monkeypatch.setattr(ps, "_run_cell", spy)
        return calls

    def test_a_grid_value_it_cannot_look_up_is_refused_before_any_cell(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """I3: `0.3 * 3` passed a 1e-12 guard for 0.9, then raised KeyError after the whole grid."""
        g = 0.3 * 3
        assert g != 0.9
        calls = self._spy_cells(monkeypatch)
        with pytest.raises(ValueError):
            run_power_sweep(
                depth=4,
                T_seconds=20,
                c_grid=(1.0,),
                magnitude_grid=(0.0, 0.9),
                selection_magnitude=g,
                target_magnitude=0.9,
                n_simulations_per_cell=1,
                B=10,
                n_event_paths=2,
                n_baseline_paths=2,
                n_eggs_per_window=2,
                seed=5,
            )
        assert calls == []

    @pytest.mark.parametrize("bad", [-1.0, float("nan"), float("inf")])
    def test_a_bad_monotone_tolerance_is_refused_before_any_cell(
        self, monkeypatch: pytest.MonkeyPatch, bad: float
    ) -> None:
        """L7 (linear lens, 2026-09-25): `< 0.0` admitted NaN and inf; NaN failed after the grid."""
        calls = self._spy_cells(monkeypatch)
        with pytest.raises(ValueError):
            run_power_sweep(
                depth=4, T_seconds=20, c_grid=(1.0,), n_simulations_per_cell=1, B=10,
                n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, seed=5,
                monotonic_tolerance=bad,
            )  # fmt: skip
        assert calls == []

    @pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
    def test_a_non_positive_c_is_refused(self, monkeypatch: pytest.MonkeyPatch, bad: float) -> None:
        """I4: c = 0 zeroes every level weight, so p = 1 always, and it was admitted and won ties."""
        calls = self._spy_cells(monkeypatch)
        with pytest.raises(ValueError):
            run_power_sweep(
                depth=4, T_seconds=20, c_grid=(1.0, bad), n_simulations_per_cell=1, B=10,
                n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, seed=5,
            )  # fmt: skip
        assert calls == []


class TestTheSweepGatesReadTheirOwnCurves:
    """Each §10 gate of the legacy sweep, seen False from a real run (vacuity lens V2, 2026-09-25).

    Every real-run fixture had all three gates True, and the Phase-5 gate was read only by
    ``isinstance(..., bool)``: forcing any gate True, or computing the Phase-5 gate from the
    Phase-3 curve, passed the file. The cells are stubbed so each curve is exact; selection
    succeeds in every case, since the gates are computed only then.
    """

    BASE: ClassVar[dict[str, Any]] = {
        "depth": 4,
        "T_seconds": 20,
        "c_grid": (1.0,),
        "magnitude_grid": (0.0, 0.5, 0.9),
        "selection_magnitude": 0.9,
        "target_magnitude": 0.9,
        "n_simulations_per_cell": 10,
        "B": 10,
        "n_event_paths": 2,
        "n_baseline_paths": 2,
        "n_eggs_per_window": 2,
        "realistic_rho": 0.0,
        "seed": 5,
        "alpha_rejection": 0.05,
        "alpha_type_i": 0.05,
        "target_power": 0.8,
    }
    GOOD: ClassVar[dict[float, float]] = {0.0: 0.0, 0.5: 0.5, 0.9: 0.9}

    @pytest.mark.parametrize(
        ("p3", "p5", "expected"),  # expected: (threshold, Phase-3 injection, Phase-5 injection)
        [
            (GOOD, GOOD, (True, True, True)),
            ({0.0: 0.0, 0.5: 0.3, 0.9: 0.6}, GOOD, (False, False, True)),  # never reaches 0.8
            ({0.0: 0.0, 0.5: 0.9, 0.9: 0.8}, GOOD, (True, False, True)),  # 9 -> 8 of 10
            (GOOD, {0.0: 0.0, 0.5: 0.5, 0.9: 0.6}, (True, True, False)),  # Phase 5 short
            (GOOD, {0.0: 0.0, 0.5: 1.0, 0.9: 0.8}, (True, True, False)),  # Phase 5 falls
        ],
    )
    def test_each_gate_reads_its_own_curve(
        self,
        monkeypatch: pytest.MonkeyPatch,
        p3: dict[float, float],
        p5: dict[float, float],
        expected: tuple[bool, bool, bool],
    ) -> None:
        monkeypatch.setattr(
            ps,
            "_run_cell",
            lambda *, magnitude_event, **_: ps._CellOutcome(
                rejection_rate=p3[magnitude_event],
                mean_mmd_squared=p3[magnitude_event],
                n_simulations=10,
            ),
        )
        monkeypatch.setattr(
            ps,
            "_run_phase5_cell",
            lambda *, magnitude, **_: dict.fromkeys(
                ("joint", "offdiagonal_mean", "spectral_radius", "participation_ratio"),
                p5[magnitude],
            ),
        )
        r = run_power_sweep(**self.BASE)
        assert r.selection_failed is False, "the gates are computed only when a c is selected"
        got = (
            r.effect_size_threshold_passed,
            r.synthetic_injection_passed,
            r.phase5_injection_passed,
        )
        assert got == expected

    @pytest.mark.parametrize("rho", [0.0, 0.9])
    def test_the_realistic_cells_are_run_at_realistic_rho(self, rho: float) -> None:
        """Oracle: a cell is keyed on (seed, c, magnitude, sim) only, so a realistic ρ that is also a
        grid point must reproduce that grid cell exactly. The two grid cells differ, so a cell run at
        the wrong ρ cannot agree by accident.
        """
        r = run_power_sweep(
            depth=4, T_seconds=20, c_grid=(1.0,), magnitude_grid=(0.0, 0.9),
            selection_magnitude=0.9, target_magnitude=0.9, n_simulations_per_cell=1, B=10,
            n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, seed=5,
            alpha_rejection=0.5, alpha_type_i=0.9, target_power=0.5, realistic_rho=rho,
        )  # fmt: skip
        assert r.simulation_grid[(1.0, 0.0)] != r.simulation_grid[(1.0, 0.9)], "cells must differ"
        assert r.phase5_simulation_grid[0.0] != r.phase5_simulation_grid[0.9], "cells must differ"
        assert r.selected_c is not None
        assert r.power_at_realistic_rho == r.simulation_grid[(r.selected_c, rho)]
        assert r.phase5_power_at_realistic_rho == r.phase5_simulation_grid[rho]


def test_the_c_grid_is_echoed_in_sorted_order() -> None:
    """S8: the aggregator audits the echo in order, and the selection does not depend on it."""
    r = run_power_sweep(
        depth=4, T_seconds=20, c_grid=(2.0, 1.0), magnitude_grid=(0.1, 0.5),
        selection_magnitude=0.1, target_magnitude=0.5, n_simulations_per_cell=1, B=10,
        n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, seed=5,
        alpha_rejection=0.5, alpha_type_i=0.9,
    )  # fmt: skip
    assert r.config_echo["c_grid"] == [1.0, 2.0]


def test_a_harness_with_no_replicates_is_not_shown_live() -> None:
    """Without replicates there is no count to test: not live, and not an error. ``n < 1`` read
    ``n < 0`` survived the chunk-4 campaign (cr4b); at n = 0 the binomial test itself raises."""
    from gcpsig.controls.runners.power_sweep import _harness_informative

    assert _harness_informative([0.5, 1.0], 0.05, 0) is False
    assert _harness_informative([0.5, 1.0], 0.05, None) is False
    assert _harness_informative([1.0], 0.05, 900) is True
