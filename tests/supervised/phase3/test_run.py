"""Tests for ``gcpsig.supervised.phase3.run`` — the tests on the contrasts, the zones and verdict.

Oracles: each test's own entry point called directly on the same matrices (the driver must add
nothing to a test); §7.1's zone table as ``combination.zone_of`` implements it, with the inputs
the pre-registration names (amendment 2026-11-14, second entry: Tests A and B read their
interval one-sided); and §7.6 through ``outcome.locus_for``.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.mmd.bootstrap import event_bootstrap_interval
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.features import phi_weight
from gcpsig.supervised.combination import Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import classify_level_locus
from gcpsig.supervised.period_rule import PeriodResult
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import (
    LOCUS_C,
    Phase3Config,
    TestAReading,
    bootstrap_seed,
    effect_interval,
    groups_for_test_c,
    headline_test_b,
    headline_test_c,
    locus_input,
    phase3_verdict,
    read_test_a,
    read_test_c_two_rules,
    read_two_rules,
    run_test_a_grid,
    window_robust_two_rules,
    zone_test_a_two_rules,
    zone_test_b_two_rules,
)
from gcpsig.supervised.test_a import TestAResult, run_test_a_on_features
from gcpsig.supervised.test_b import TestBResult

DIM6 = sum(4**n for n in range(1, 7))
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=200,
    exploratory_reason="unit test",
)


def _contrast(
    t: int, tau: int = 3, seed: int = 0, n_e: int = 10, n_b: int = 50
) -> ContrastFeatures:
    rng = np.random.default_rng(seed)
    empty = np.zeros((0, DIM6))
    return ContrastFeatures(
        duration_seconds=t,
        tau=tau,
        arm="primary",
        event_ids=tuple(range(n_e)),
        baseline_event_ids=tuple(i // 5 for i in range(n_b)),
        events=rng.standard_normal((n_e, DIM6)) * 0.1 + 0.02,
        baselines=rng.standard_normal((n_b, DIM6)) * 0.1,
        echo_event_rows=(),
        echo_baseline_rows=(),
        echo_events=empty,
        echo_baselines=empty,
    )


@pytest.fixture(scope="module")
def contrasts() -> dict[int, ContrastFeatures]:
    return {t: _contrast(t, seed=t) for t in (60, 300, 900, 3600)}


@pytest.mark.parametrize(
    "bad",
    [
        {"c_phi": 0.0},
        {"c_phi": float("nan")},
        {"effect_threshold": float("inf")},
        {"auc_floor": 1.5},
        {"B": 0},
        {"test_b_family_wise": "minP"},
        {"period_floor_keep": 0.0},
        {"period_floor_flip": -1e-6},
        {"period_floor_keep": float("nan")},
    ],
)
def test_a_config_no_registry_could_hold_is_refused(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        valid = {
            "c_phi": 0.5,
            "effect_threshold": 1e-3,
            "auc_floor": 0.54,
            "period_floor_keep": 4.528e-6,
            "period_floor_flip": 7.403e-6,
            "period_auc_floor": 0.5241,
        }
        Phase3Config(**{**valid, **bad})  # type: ignore[arg-type]


class TestTestAGrid:
    def test_the_24_cells_are_test_as_own_runs(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        cells = run_test_a_grid(contrasts, CONFIG)
        assert sorted(cells) == sorted(
            (t, d, k) for t in (60, 300, 900, 3600) for d in (4, 5, 6) for k in ("linear", "rbf")
        )
        events, baselines = contrasts[900].at_depth(5)
        direct = run_test_a_on_features(
            events,
            baselines,
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=None,
            exploratory_reason="unit test",
        )
        headline = cells[(900, 5, "linear")]
        assert (headline.mmd_squared, headline.p_value) == (direct.mmd_squared, direct.p_value)

    def test_a_missing_t_or_a_contrast_off_the_headline_scale_is_refused(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        with pytest.raises(ValueError):
            run_test_a_grid({t: c for t, c in contrasts.items() if t != 60}, CONFIG)
        with pytest.raises(ValueError):
            run_test_a_grid({**contrasts, 300: _contrast(300, tau=15)}, CONFIG)
        with pytest.raises(ValueError):
            run_test_a_grid({**contrasts, 300: contrasts[60]}, CONFIG)


class TestZones:
    """§7.1's zone table through the two-rule zoners, on a central-carrying reading.

    Ported 2026-12-06 from the single-rule zoners ``zone_test_a``, ``zone_test_b`` and
    ``zone_test_c``, which only these tests called and which were removed then (the owner's
    decision, unused-code census). Test C's cells are read through
    :func:`read_test_c_two_rules` in :class:`TestTwoWindowRules`; Test B's effect conjunct is
    Test A's carrying statistic under the two rules (§6.2), so the single-rule test of Test B's
    own total has no two-rule counterpart and was not ported.
    """

    @pytest.mark.parametrize(
        ("p", "mmd", "interval", "zone"),
        [
            (0.001, 2e-3, (0.0, 1.0), Zone.CLEAN_REJECTION),
            (0.001, 1e-3, (0.0, 1.0), Zone.MARGINAL),  # "exceeds": equal is not above
            (0.01, 2e-3, (0.0, 1.0), Zone.MARGINAL),
            (0.1, 2e-3, (0.0, 1.0), Zone.INDETERMINATE),
            (0.5, 2e-3, (1e-4, 2e-3), Zone.POWER_ESTIMATION_TENSION),
            (0.5, -1e-3, (-2e-3, -1e-4), Zone.CLEAN_NULL),  # wholly below 0: one-sided
            (0.5, 0.0, (-1e-3, 1e-3), Zone.CLEAN_NULL),
        ],
    )
    def test_test_a_zone(
        self, p: float, mmd: float, interval: tuple[float, float], zone: Zone
    ) -> None:
        reading = TestAReading(p, "central", mmd, CONFIG.effect_threshold, interval)
        assert zone_test_a_two_rules(reading) is zone

    def test_test_b_reads_the_registered_family_wise_control(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        """§10's fallback: K registers the control and the zone follows it (amendment 2026-11-14,
        third entry). A central result whose maxT p is marginal and whose Bonferroni p is not."""
        result = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        moved = replace(
            result,
            level_p_values={1: 0.03, 2: 0.6, 3: 0.6, 4: 0.6, 5: 0.6},
            level_p_values_unadjusted={1: 0.02, 2: 0.5, 3: 0.5, 4: 0.5, 5: 0.5},
        )
        reading = TestAReading(0.002, "central", 2e-3, CONFIG.effect_threshold, (1e-4, 1e-3))
        period = _period(pair=0.3, b_p=0.5)
        by_max = zone_test_b_two_rules(reading, moved, period, CONFIG)
        by_bonferroni = zone_test_b_two_rules(
            reading, moved, period, replace(CONFIG, test_b_family_wise="bonferroni")
        )
        assert by_max is zone_of(0.03, effect_exceeds_threshold=True, effect_ci_excludes_null=True)
        assert by_bonferroni is zone_of(
            0.1, effect_exceeds_threshold=True, effect_ci_excludes_null=True
        )
        assert by_max is not by_bonferroni


def test_the_interval_is_the_event_bootstrap_of_the_headline_at_the_selected_c(
    contrasts: dict[int, ContrastFeatures],
) -> None:
    events, baselines = contrasts[900].at_depth(5)
    config = replace(CONFIG, bootstrap_resamples=400)
    assert effect_interval(contrasts[900], config) == event_bootstrap_interval(
        phi_weight(events, c=0.5, depth=5),
        phi_weight(baselines, c=0.5, depth=5),
        n_boot=400,
        seed=bootstrap_seed(config),
    )
    seed = bootstrap_seed(CONFIG)
    assert seed == bootstrap_seed(CONFIG) and seed != RNG_SEED


class TestVerdictAndLocus:
    def test_no_locus_unless_test_a_rejects(self, contrasts: dict[int, ContrastFeatures]) -> None:
        locus_result = headline_test_b(contrasts[900], CONFIG, c_phi=LOCUS_C)
        out = phase3_verdict(
            Zone.INDETERMINATE,
            Zone.CLEAN_NULL,
            Zone.CLEAN_NULL,
            window_robust=True,
            locus_result=locus_result,
        )
        assert out.locus is None
        assert out.verdict is combined_verdict(
            Zone.INDETERMINATE, Zone.CLEAN_NULL, Zone.CLEAN_NULL, window_robust=True
        )

    @pytest.mark.parametrize("zone", [Zone.CLEAN_REJECTION, Zone.MARGINAL])
    def test_a_rejecting_test_a_reads_section_7_6(
        self, contrasts: dict[int, ContrastFeatures], zone: Zone
    ) -> None:
        locus_result = headline_test_b(contrasts[900], CONFIG, c_phi=LOCUS_C)
        out = phase3_verdict(
            zone, Zone.MARGINAL, Zone.CLEAN_NULL, window_robust=True, locus_result=locus_result
        )
        assert out.locus is classify_level_locus(locus_result)
        with pytest.raises(ValueError):
            phase3_verdict(
                zone, Zone.MARGINAL, Zone.CLEAN_NULL, window_robust=True, locus_result=None
            )


def test_a_reduced_b_needs_its_reason() -> None:
    """B below 10,000 is refused without a stated reason when the driver's configuration is built,
    before any test runs (the verdict layer's own floor guard)."""
    with pytest.raises(ProtocolViolationError):
        Phase3Config(
            c_phi=0.5,
            effect_threshold=1e-3,
            auc_floor=0.54,
            period_floor_keep=4.528e-6,
            period_floor_flip=7.403e-6,
            period_auc_floor=0.5241,
            B=200,
        )
    assert (
        Phase3Config(
            c_phi=0.5,
            effect_threshold=1e-3,
            auc_floor=0.54,
            period_floor_keep=4.528e-6,
            period_floor_flip=7.403e-6,
            period_auc_floor=0.5241,
        ).B
        == 10_000
    )


# ---------------------------------------------------------------------------------------------
# Test A under §5.3's two window rules (amendment 2026-11-25)
# ---------------------------------------------------------------------------------------------


def _period(
    *,
    pair: float,
    half: str = "keep",
    keep: float = 5e-6,
    flip: float = 8e-6,
    b_p: float = 0.01,
    interval: tuple[float, float] = (1e-7, 9e-6),
) -> PeriodResult:
    p_keep, p_flip = (pair / 2, 0.9) if half == "keep" else (0.9, pair / 2)
    return PeriodResult(
        statistic_keep=keep,
        statistic_flip=flip,
        p_keep=p_keep,
        p_flip=p_flip,
        p_pair=pair,
        carrying_half=half,  # type: ignore[arg-type]
        statistic_whole=keep + flip,
        p_whole=0.5,
        level_statistics=(0.0, keep, 0.0, flip, 0.0),
        test_b_p=b_p,
        level_p_unadjusted=(0.9, 0.004, 0.9, 0.3, 0.9),
        interval=interval,
        n_blocks=400,
        n_permutations=200,
    )


class TestTwoWindowRules:
    @pytest.fixture(scope="class")
    def central(self, contrasts: dict[int, ContrastFeatures]) -> TestAResult:
        events, baselines = contrasts[900].at_depth(5)
        result = run_test_a_on_features(
            events,
            baselines,
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=None,
            exploratory_reason="unit test",
        )
        return replace(result, p_value=0.3, mmd_squared=5e-4)

    def test_the_central_rule_carries_its_smaller_p_with_its_own_floor_and_interval(
        self, central: TestAResult
    ) -> None:
        reading = read_test_a(
            replace(central, p_value=0.002), (1e-5, 1e-3), _period(pair=0.3), CONFIG
        )
        assert (reading.p, reading.carrier) == (0.004, "central")
        assert (reading.statistic, reading.floor) == (5e-4, CONFIG.effect_threshold)
        assert reading.interval == (1e-5, 1e-3)

    @pytest.mark.parametrize(
        ("half", "statistic", "floor"), [("keep", 5e-6, 4.528e-6), ("flip", 8e-6, 7.403e-6)]
    )
    def test_the_period_rule_carries_on_its_carrying_halfs_statistic_and_floor(
        self, central: TestAResult, half: str, statistic: float, floor: float
    ) -> None:
        reading = read_test_a(central, (1e-5, 1e-3), _period(pair=0.002, half=half), CONFIG)
        assert (reading.p, reading.carrier) == (0.004, "period")
        assert (reading.statistic, reading.floor) == (statistic, floor)
        assert reading.interval == (1e-7, 9e-6)

    def test_a_tie_goes_to_the_central_rule(self, central: TestAResult) -> None:
        reading = read_test_a(
            replace(central, p_value=0.01), (1e-5, 1e-3), _period(pair=0.01), CONFIG
        )
        assert reading.carrier == "central" and reading.p == 0.02

    @pytest.mark.parametrize(
        ("pair", "keep", "zone"),
        [
            (0.002, 5e-6, Zone.CLEAN_REJECTION),
            (0.002, 4e-6, Zone.MARGINAL),  # under the keeping half's floor, 4.528e-6
            (0.002, 4.528e-6, Zone.MARGINAL),  # at it: "exceeds" is strict
            (0.02, 5e-6, Zone.MARGINAL),
            (0.06, 5e-6, Zone.INDETERMINATE),  # doubled: 0.12
        ],
    )
    def test_the_zone_reads_the_decision_p_and_the_carrying_reading(
        self, central: TestAResult, pair: float, keep: float, zone: Zone
    ) -> None:
        reading = read_test_a(
            replace(central, p_value=0.9), (-1e-5, 1e-3), _period(pair=pair, keep=keep), CONFIG
        )
        assert reading.carrier == "period"
        assert zone_test_a_two_rules(reading) is zone

    @pytest.mark.parametrize(
        ("keep", "zone"),
        [
            (5e-6, Zone.CLEAN_REJECTION),
            (4.528e-6, Zone.MARGINAL),  # at the keeping half's floor: "exceeds" is strict
        ],
    )
    def test_test_bs_effect_conjunct_is_strict_at_the_carrying_floor(
        self,
        central: TestAResult,
        contrasts: dict[int, ContrastFeatures],
        keep: float,
        zone: Zone,
    ) -> None:
        """§6.2: Test B's effect conjunct is Test A's carrying statistic against its floor, and
        §7.1's "exceeds" is strict, as Test A's own zone reads it above (an equal statistic is not
        above). The period rule carries, its family-wise p 0.001 under 0.005, so the conjunct
        alone separates a clean rejection from a marginal one."""
        test_b = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        period = _period(pair=0.002, keep=keep, b_p=0.001)
        reading = read_test_a(replace(central, p_value=0.9), (-1e-5, 1e-3), period, CONFIG)
        assert reading.carrier == "period" and reading.floor == 4.528e-6
        assert zone_test_b_two_rules(reading, test_b, period, CONFIG) is zone

    @staticmethod
    def _identical_events(row: np.ndarray, baselines: np.ndarray) -> ContrastFeatures:
        """A headline contrast whose event rows are all ``row``, at depth 6."""
        n_e = 10
        empty = np.zeros((0, DIM6))
        return ContrastFeatures(
            duration_seconds=900,
            tau=3,
            arm="primary",
            event_ids=tuple(range(n_e)),
            baseline_event_ids=tuple(i % n_e for i in range(len(baselines))),
            events=np.tile(row, (n_e, 1)),
            baselines=baselines,
            echo_event_rows=(),
            echo_baseline_rows=(),
            echo_events=empty,
            echo_baselines=empty,
        )

    @pytest.mark.parametrize("side", ["above", "below"])
    def test_a_point_interval_from_identical_event_rows_is_read(
        self, central: TestAResult, side: str
    ) -> None:
        """§7.1 reads whether the interval lies wholly above 0; a point interval [a, a] does
        exactly when a > 0, and is read, not refused. The event bootstrap gives one where every
        event row is the same: every resample is then the same multiset, and its tie correction,
        ``tr(Σ̂)/n``, is 0. Every value here is dyadic and small (integer baselines, 32 of them, and
        c = 0.5), so every sum the bootstrap forms is exact and the two ends are equal bit for bit,
        whatever order a BLAS kernel sums in.

        Oracle: the unbiased linear MMD² of n identical rows x against Y, by its definition,
        ``‖x‖² + (‖ΣY‖² − Σ‖Y_j‖²)/(m(m − 1)) − 2⟨x, Ȳ⟩ = ‖x − Ȳ‖² − Σ‖Y_j − Ȳ‖²/(m(m − 1))``, on
        the φ-weighted rows. With x = Ȳ it is the negative second term ("below"); with x far from
        Ȳ it is positive ("above"). The zone is then §7.1's at p ≥ 0.20: the tension cell above 0,
        a clean null below it."""
        rng = np.random.default_rng(4)
        baselines = rng.integers(-1, 2, size=(32, DIM6)).astype(np.float64)
        if side == "above":
            row = np.zeros(DIM6)
            row[:4] = (4.0, 2.0, 1.0, 0.5)
        else:
            row = baselines.mean(axis=0)  # a multiple of 1/32: exact
        contrast = self._identical_events(row, baselines)
        config = replace(CONFIG, bootstrap_resamples=400)
        lo, hi = effect_interval(contrast, config)
        x, y = (phi_weight(a, c=0.5, depth=5) for a in contrast.at_depth(5))
        m, y_bar = len(y), y.mean(axis=0)
        mmd2 = float(np.sum((x[0] - y_bar) ** 2) - np.sum((y - y_bar) ** 2) / (m * (m - 1)))
        assert lo == hi and lo == pytest.approx(mmd2, rel=1e-12, abs=1e-12)
        assert (lo > 0.0) is (side == "above")
        reading = read_test_a(
            replace(central, p_value=0.5, mmd_squared=lo), (lo, hi), _period(pair=0.9), CONFIG
        )
        assert reading.carrier == "central" and reading.p == 1.0
        expected = Zone.POWER_ESTIMATION_TENSION if side == "above" else Zone.CLEAN_NULL
        assert zone_test_a_two_rules(reading) is expected

    def test_a_null_the_period_rule_carries_reads_its_own_interval(
        self, central: TestAResult
    ) -> None:
        """The central interval lies above zero and the period one does not: a clean null."""
        period = _period(pair=0.5, interval=(-2e-6, 3e-6))
        reading = read_test_a(replace(central, p_value=0.9), (1e-5, 1e-3), period, CONFIG)
        assert reading.carrier == "period" and reading.p == 1.0
        assert zone_test_a_two_rules(reading) is Zone.CLEAN_NULL

    def test_test_b_reads_the_carrying_rules_family_wise_p(
        self, central: TestAResult, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        test_b = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        period = _period(pair=0.002, b_p=0.001)
        on_period = read_test_a(central, (-1e-5, 1e-3), period, CONFIG)
        assert zone_test_b_two_rules(on_period, test_b, period, CONFIG) is zone_of(
            0.001, effect_exceeds_threshold=True, effect_ci_excludes_null=True
        )
        bonferroni = replace(CONFIG, test_b_family_wise="bonferroni")
        assert zone_test_b_two_rules(on_period, test_b, period, bonferroni) is zone_of(
            0.02, effect_exceeds_threshold=True, effect_ci_excludes_null=True
        )
        # The central rule carrying: its own Test B, not the period rule's 0.5.
        assert test_b.max_statistic_p_value < 0.05  # the premise: the two zones differ
        quiet = _period(pair=0.3, b_p=0.5)
        on_central = read_test_a(replace(central, p_value=0.0001), (-1e-5, 1e-3), quiet, CONFIG)
        assert zone_test_b_two_rules(on_central, test_b, quiet, CONFIG) is zone_of(
            test_b.max_statistic_p_value,
            effect_exceeds_threshold=False,
            effect_ci_excludes_null=False,
        )

    def test_robustness_reads_the_carrying_rules_own_p(self) -> None:
        from types import SimpleNamespace

        central_d = SimpleNamespace(is_robust=False)
        four = {"start-60s": 0.01, "start+60s": 0.02, "duration*0.75": 0.03, "duration*1.25": 0.04}
        assert window_robust_two_rules("period", central_d, four) is True  # type: ignore[arg-type]
        assert window_robust_two_rules("central", central_d, four) is False  # type: ignore[arg-type]
        late = {**four, "duration*1.25": 0.05}
        assert window_robust_two_rules("period", central_d, late) is False  # type: ignore[arg-type]
        assert window_robust_two_rules("central", SimpleNamespace(is_robust=True), late) is True  # type: ignore[arg-type]

    @pytest.mark.parametrize("carrier", ["central", "period"])
    def test_the_composition_reads_tests_a_b_and_d_on_the_carrying_rule(
        self, central: TestAResult, contrasts: dict[int, ContrastFeatures], carrier: str
    ) -> None:
        from types import SimpleNamespace

        test_b = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        period = _period(pair=0.002, b_p=0.001)
        central_a = replace(central, p_value=0.0005 if carrier == "central" else 0.4)
        four_robust = {
            "start-60s": 0.01,
            "start+60s": 0.01,
            "duration*0.75": 0.01,
            "duration*1.25": 0.01,
        }
        central_d = SimpleNamespace(is_robust=False)
        two = read_two_rules(
            central_a,
            (-1e-5, 1e-3),
            test_b,
            central_d,  # type: ignore[arg-type]
            period,
            four_robust,
            CONFIG,
        )
        reading = read_test_a(central_a, (-1e-5, 1e-3), period, CONFIG)
        assert two.reading == reading and reading.carrier == carrier
        assert two.test_a is zone_test_a_two_rules(reading)
        assert two.test_b is zone_test_b_two_rules(reading, test_b, period, CONFIG)
        assert two.window_robust is (carrier == "period")

    def test_the_locus_reads_the_carrying_rules_test_b(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        central_b = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        period_b = headline_test_b(contrasts[300], CONFIG, c_phi=0.5)

        def never() -> TestBResult:
            raise AssertionError("the period locus is read only when the period rule carries")

        assert locus_input("central", central_b, never) is central_b
        assert locus_input("period", central_b, lambda: period_b) is period_b


class TestTestCTwoRules:
    @staticmethod
    def _read(p: float, interval: tuple[float, float]) -> Any:
        from gcpsig.supervised.phase3.record import LabelPermutationRead

        return LabelPermutationRead(p=p, interval=interval)

    def test_only_the_period_contrast_is_grouped(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        central = contrasts[900]
        assert groups_for_test_c(central) is None
        period = replace(central, arm="period")
        assert groups_for_test_c(period) == (period.event_ids, period.baseline_event_ids)

    @pytest.mark.parametrize(
        ("p_central", "p_period", "carrier", "zone"),
        [
            (0.001, 0.3, "central", Zone.CLEAN_REJECTION),  # 0.002; central AUC 0.60 over 0.54
            (0.3, 0.001, "period", Zone.MARGINAL),  # 0.002; period AUC 0.52 under 0.5241
            (0.02, 0.02, "central", Zone.MARGINAL),  # a tie goes to the central reading
            (0.4, 0.5, "central", Zone.CLEAN_NULL),  # 0.8; its interval holds 0.5
            (0.3, 0.6, "central", Zone.POWER_ESTIMATION_TENSION),  # 0.6; its interval lies above
        ],
    )
    def test_the_zone_reads_the_smaller_p_reading_against_its_own_floor(
        self, p_central: float, p_period: float, carrier: str, zone: Zone
    ) -> None:
        central_interval = (0.52, 0.70) if p_central == 0.3 else (0.45, 0.75)
        reading, got = read_test_c_two_rules(
            0.60,
            self._read(p_central, central_interval),
            0.52,
            self._read(p_period, (0.40, 0.56)),
            CONFIG,
        )
        assert reading.interval == (central_interval if carrier == "central" else (0.40, 0.56))
        assert reading.p == min(1.0, 2 * min(p_central, p_period))
        assert reading.carrier == carrier
        assert (reading.auc, reading.floor) == (
            (0.60, 0.54) if carrier == "central" else (0.52, 0.5241)
        )
        assert got is zone

    def test_an_auc_at_its_floor_does_not_exceed_it(self) -> None:
        reading, zone = read_test_c_two_rules(
            0.54, self._read(0.001, (0.5, 0.6)), 0.6, self._read(0.5, (0.4, 0.6)), CONFIG
        )
        assert reading.carrier == "central" and zone is Zone.MARGINAL

    def test_the_period_contrasts_observed_auc_is_read_on_grouped_folds(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        from gcpsig.supervised.test_c import run_test_c_on_features

        base = contrasts[900]
        period = replace(base, arm="period")
        events, baselines = period.at_depth(5)
        grouped = run_test_c_on_features(
            events,
            baselines,
            depth=5,
            seed=CONFIG.test_c_seed,
            groups=(period.event_ids, period.baseline_event_ids),
        )
        got = headline_test_c(period, CONFIG)
        assert got.full_signature_auc == grouped.full_signature_auc
        assert got.full_signature_auc != headline_test_c(base, CONFIG).full_signature_auc

    def test_the_carrying_readings_interval_decides_the_tension_cell(self) -> None:
        """At p ≥ 0.20 the period reading's interval, not the central one, is read."""
        reading, zone = read_test_c_two_rules(
            0.55, self._read(0.9, (0.52, 0.70)), 0.50, self._read(0.3, (0.40, 0.60)), CONFIG
        )
        assert reading.carrier == "period" and reading.interval == (0.40, 0.60)
        assert zone is Zone.CLEAN_NULL
