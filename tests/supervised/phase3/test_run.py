"""Tests for ``gcpsig.supervised.phase3.run`` — the tests on the contrasts, the zones and verdict.

Oracles: each test's own entry point called directly on the same matrices (the driver must add
nothing to a test); §7.1's zone table as ``combination.zone_of`` implements it, with the inputs
the pre-registration names (amendment 2026-11-14, second entry: Tests A and B read their
interval one-sided); and §7.6 through ``outcome.locus_for``.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.mmd.bootstrap import event_bootstrap_interval
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.features import phi_weight
from gcpsig.supervised.combination import Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import classify_level_locus
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import (
    LOCUS_C,
    Phase3Config,
    bootstrap_seed,
    effect_interval,
    headline_test_b,
    headline_test_c,
    phase3_verdict,
    run_test_a_grid,
    zone_test_a,
    zone_test_b,
    zone_test_c,
)
from gcpsig.supervised.test_a import TestAResult, run_test_a_on_features

DIM6 = sum(4**n for n in range(1, 7))
CONFIG = Phase3Config(
    c_phi=0.5, effect_threshold=1e-3, auc_floor=0.54, B=200, exploratory_reason="unit test"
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
    ],
)
def test_a_config_no_registry_could_hold_is_refused(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        Phase3Config(**{"c_phi": 0.5, "effect_threshold": 1e-3, "auc_floor": 0.54, **bad})  # type: ignore[arg-type]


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
    @pytest.fixture(scope="class")
    def headline(self, contrasts: dict[int, ContrastFeatures]) -> TestAResult:
        events, baselines = contrasts[900].at_depth(5)
        return run_test_a_on_features(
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
        self, headline: TestAResult, p: float, mmd: float, interval: tuple[float, float], zone: Zone
    ) -> None:
        assert zone_test_a(replace(headline, p_value=p, mmd_squared=mmd), interval, CONFIG) is zone

    def test_test_b_reads_its_maxt_p_and_the_total(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        result = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        for threshold in (result.total_mmd_squared - 1e-9, result.total_mmd_squared + 1e-9):
            config = replace(CONFIG, effect_threshold=threshold)
            for interval in ((1e-4, 1e-3), (-1e-3, -1e-4)):
                assert zone_test_b(result, interval, config) is zone_of(
                    result.max_statistic_p_value,
                    effect_exceeds_threshold=result.total_mmd_squared > threshold,
                    effect_ci_excludes_null=interval[0] > 0,
                )

    def test_test_b_reads_the_registered_family_wise_control(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        """§10's fallback: K registers the control and the zone follows it (amendment 2026-11-14,
        third entry). A result whose maxT p is marginal and whose Bonferroni p is not."""
        result = headline_test_b(contrasts[900], CONFIG, c_phi=0.5)
        moved = replace(
            result,
            level_p_values={1: 0.03, 2: 0.6, 3: 0.6, 4: 0.6, 5: 0.6},
            level_p_values_unadjusted={1: 0.02, 2: 0.5, 3: 0.5, 4: 0.5, 5: 0.5},
        )
        interval = (1e-4, 1e-3)
        effect = moved.total_mmd_squared > CONFIG.effect_threshold
        by_max = zone_test_b(moved, interval, CONFIG)
        by_bonferroni = zone_test_b(
            moved, interval, replace(CONFIG, test_b_family_wise="bonferroni")
        )
        assert by_max is zone_of(
            0.03, effect_exceeds_threshold=effect, effect_ci_excludes_null=True
        )
        assert by_bonferroni is zone_of(
            0.1, effect_exceeds_threshold=effect, effect_ci_excludes_null=True
        )
        assert by_max is not by_bonferroni

    def test_test_c_reads_its_permutation_p_its_floor_and_the_chosen_interval(
        self, contrasts: dict[int, ContrastFeatures]
    ) -> None:
        result = headline_test_c(contrasts[900], CONFIG)
        high = replace(result, full_signature_auc=0.6)
        low = replace(result, full_signature_auc=0.52)
        assert (
            zone_test_c(high, label_permutation_p=0.001, auc_interval=(0.4, 0.7), config=CONFIG)
            is Zone.CLEAN_REJECTION
        )
        assert (
            zone_test_c(low, label_permutation_p=0.001, auc_interval=(0.4, 0.7), config=CONFIG)
            is Zone.MARGINAL
        )
        assert (
            zone_test_c(low, label_permutation_p=0.5, auc_interval=(0.51, 0.6), config=CONFIG)
            is Zone.POWER_ESTIMATION_TENSION
        )
        assert (
            zone_test_c(low, label_permutation_p=0.5, auc_interval=(0.4, 0.49), config=CONFIG)
            is Zone.CLEAN_NULL
        )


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
        Phase3Config(c_phi=0.5, effect_threshold=1e-3, auc_floor=0.54, B=200)
    assert Phase3Config(c_phi=0.5, effect_threshold=1e-3, auc_floor=0.54).B == 10_000
