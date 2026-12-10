"""§7.7's Bonferroni fallback: each primary battery test read at the level the fallback sets.

Oracles:
- the divisor rule against §7.7's text: α/4 = 0.0125 for a base Outcome 1, 4, 6 or 12 under the
  fallback, α for a base Outcome 8 (§6.9.9 alone) and for every base without it;
- §6.9.1's and §6.9.3's intervals against ``np.percentile`` of the same replicates at
  (100·α/2, 100 − 100·α/2), and a pair planted to exclude zero at 95% and not at 98.75%;
- §6.9.2's slope interval against :func:`ols_slope` at the same level on the same units;
- §6.9.4's period reading: the same joint p at either level, rejected below the level read;
- at α = 0.05, each result exactly the default call's: the fallback's parameter changes nothing
  where it is not used.
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
import pytest

from gcpsig.alternatives import attribution as at
from gcpsig.alternatives import device_family, event_category
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives import population_density as pd_
from gcpsig.alternatives import stratified as st
from gcpsig.supervised.outcome import BaseOutcome

REASON = "unit test of the fallback's levels"
FOUR = (
    BaseOutcome.STRONG_CONFIRMATION,
    BaseOutcome.LOCALISED_TO_CORRELATION,
    BaseOutcome.AGGREGATE_WITHOUT_COORDINATION,
    BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR,
)
EIGHT = BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE


class TestTheDivisor:
    @pytest.mark.parametrize("base", FOUR)
    def test_the_four_engaged_tests_read_at_a_quarter_of_alpha_under_the_fallback(
        self, base: BaseOutcome
    ) -> None:
        assert at.per_test_alpha(base, fallback_adopted=True) == 0.0125
        assert at.per_test_alpha(base, fallback_adopted=False) == 0.05

    def test_a_base_outcome_8_engages_one_test_and_needs_no_correction(self) -> None:
        assert at.per_test_alpha(EIGHT, fallback_adopted=True) == 0.05

    def test_an_outcome_the_battery_does_not_modify_or_a_level_off_0_1_is_refused(self) -> None:
        modified = {*FOUR, EIGHT}
        other = next(b for b in BaseOutcome if b not in modified)
        with pytest.raises(ValueError):
            at.per_test_alpha(other, fallback_adopted=True)
        with pytest.raises(ValueError):
            at.per_test_alpha(FOUR[0], fallback_adopted=False, alpha=1.0)


def _compose(replicates: dict[str, Any], alpha: float | None = None) -> st.StratifiedResult:
    kwargs: dict[str, Any] = {} if alpha is None else {"alpha": alpha}
    return st.compose_stratified(
        list(replicates),
        dict.fromkeys(replicates, 40),
        {name: float(np.mean(r)) for name, r in replicates.items()},
        replicates,
        short_resamples=dict.fromkeys(replicates, 0),
        control_id="§6.9.1",
        min_events=30,
        n_boot=20_000,
        depth=5,
        c_phi=0.5,
        baselines="matched",
        tie_corrected=False,
        resampled="events",
        **kwargs,
    )


class TestTheStratifiedIntervals:
    REPLICATES: ClassVar[dict[str, Any]] = {
        "a": np.random.default_rng(1).normal(1.0, 0.45, 20_000),
        "b": np.zeros(20_000),
    }

    def test_the_percentiles_at_0_05_are_exactly_2_5_and_97_5(self) -> None:
        assert st.interval_percentiles(0.05) == st.CI_PERCENTILES == (2.5, 97.5)
        assert st.interval_percentiles(0.0125) == (0.625, 99.375)

    def test_at_the_fallback_level_the_interval_is_the_same_replicates_at_98_75(self) -> None:
        got = _compose(self.REPLICATES, alpha=0.0125)
        diff = self.REPLICATES["a"] - self.REPLICATES["b"]
        want = (float(np.percentile(diff, 0.625)), float(np.percentile(diff, 99.375)))
        assert got.pairs[0].interval == want and got.alpha == 0.0125
        assert "0.625 to 99.375" in got.criterion["interval"]

    def test_a_pair_consistent_at_95_reads_not_supported_at_98_75(self) -> None:
        assert _compose(self.REPLICATES, alpha=0.05).verdict == "consistent"
        assert _compose(self.REPLICATES, alpha=0.0125).verdict == "not_supported"

    def test_at_0_05_the_result_is_the_default_call_s(self) -> None:
        a, b = _compose(self.REPLICATES), _compose(self.REPLICATES, alpha=0.05)
        assert a.pairs == b.pairs and a.mmd2_interval == b.mmd2_interval
        assert a.criterion == b.criterion and a.criterion["interval"].startswith(
            "percentile, 2.5 to 97.5"
        )

    def test_a_level_off_0_1_is_refused(self) -> None:
        with pytest.raises(ValueError):
            _compose(self.REPLICATES, alpha=0.0)


class TestTheWrappersPassTheLevel:
    """The call sites: each wrapper hands its level to the statistic it calls."""

    def test_device_family_and_event_category_pass_alpha_through(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[float] = []

        def capture(*a: Any, **kw: Any) -> Any:
            seen.append(kw["alpha"])
            return None

        monkeypatch.setattr(device_family, "run_stratified_test", capture)
        device_family.run_device_family_test([], [], depth=5, c_phi=0.5, seed=1, alpha=0.0125)
        monkeypatch.setattr(event_category, "run_stratified_test", capture)
        event_category.run_event_category_test([], [], depth=5, c_phi=0.5, seed=1, alpha=0.0125)
        assert seen == [0.0125, 0.0125]

    def test_the_central_reading_passes_alpha_to_its_composition(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[float] = []

        def capture(*a: Any, **kw: Any) -> Any:
            seen.append(kw["alpha"])
            return None

        monkeypatch.setattr(st, "paired_bootstrap", lambda *a, **kw: {})
        monkeypatch.setattr(st, "compose_stratified", capture)
        st.run_stratified_test(
            [], [], control_id="§6.9.1", depth=5, c_phi=0.5, seed=1, alpha=0.0125
        )
        assert seen == [0.0125]

    def test_the_period_reading_passes_alpha_to_its_composition(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[float] = []

        def capture(*a: Any, **kw: Any) -> Any:
            seen.append(kw["alpha"])
            return None

        monkeypatch.setattr(pb, "compose_stratified", capture)
        pb.run_period_stratified_test(
            [], 3, control_id="§6.9.1", half="keep", c_phi=0.5, seed=1, n_boot=10, alpha=0.0125
        )
        assert seen == [0.0125]


def _effects(slope: float, seed: int) -> tuple[dict[int, pd_.EggEffect], dict[int, float]]:
    rng = np.random.default_rng(seed)
    population = {egg: float(rng.uniform(4.0, 7.5)) for egg in range(30)}
    effects = {
        egg: pd_.EggEffect(
            egg, slope * population[egg] + float(rng.standard_normal()) * 0.01, 40, 400
        )
        for egg in range(30)
    }
    return effects, population


class TestThePopulationSlope:
    def test_the_interval_at_the_fallback_level_is_ols_slope_s_there(self) -> None:
        effects, population = _effects(0.004, 3)
        got = pd_.run_population_density_test(effects, {100.0: population}, alpha=0.0125)
        eggs = sorted(effects)
        want = pd_.ols_slope(
            np.asarray([population[e] for e in eggs]),
            np.asarray([effects[e].delta for e in eggs]),
            alpha=0.0125,
        )
        assert got.slope is not None and got.slope.interval == want.interval and got.alpha == 0.0125

    def test_a_slope_consistent_at_0_05_reads_not_supported_at_0_0125(self) -> None:
        """A planted slope between the two levels' cut: found on a fixed grid, at a fixed seed."""
        for slope in np.linspace(0.0005, 0.006, 45):
            effects, population = _effects(float(slope), 3)
            at_05 = pd_.run_population_density_test(effects, {100.0: population})
            at_0125 = pd_.run_population_density_test(effects, {100.0: population}, alpha=0.0125)
            if at_05.verdict == "consistent" and at_0125.verdict == "not_supported":
                assert at_05.alpha == 0.05
                return
        raise AssertionError("no planted slope lies between the two levels' cut")

    def test_at_0_05_the_result_is_the_default_call_s(self) -> None:
        effects, population = _effects(0.004, 4)
        a = pd_.run_population_density_test(effects, {100.0: population})
        b = pd_.run_population_density_test(effects, {100.0: population}, alpha=0.05)
        assert a == b


def _vectors(n_blocks: int, seed: int, shift: float) -> list[Any]:
    rng = np.random.default_rng(seed)
    out = []
    for b in range(n_blocks):
        v = rng.random((6, 1 + b % 3, 3)) * [0.05, 0.001, 0.01]
        v[0, :, 0] += shift
        out.append(v)
    return out


class TestTheTimingLevel:
    def test_the_same_p_rejects_below_the_level_read(self) -> None:
        """A planted shift whose p lies between 0.0125 and 0.05 on 199 draws (a fixed grid)."""
        for shift in np.linspace(0.0, 0.02, 41):
            v = _vectors(30, 8, float(shift))
            a = pb.run_period_timing_test(v, n_permutations=199, seed=1, exploratory_reason=REASON)
            if 0.0125 < a.joint_p < 0.05:
                b = pb.run_period_timing_test(
                    v, n_permutations=199, seed=1, exploratory_reason=REASON, alpha=0.0125
                )
                assert b.joint_p == a.joint_p
                assert a.rejected and not b.rejected and (a.alpha, b.alpha) == (0.05, 0.0125)
                return
        raise AssertionError("no planted shift gave a p between the two levels")

    def test_a_level_off_0_1_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pb.run_period_timing_test(
                _vectors(5, 1, 0.0), n_permutations=99, seed=1, exploratory_reason=REASON, alpha=0.0
            )
