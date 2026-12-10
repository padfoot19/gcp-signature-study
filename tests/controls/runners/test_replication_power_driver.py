"""The replication-set power measurement's driver: its design, draws, companions and reading.

Test A's oracle is the curve runner itself: the driver's blocks must reproduce
``run_bracket_curve`` at the same seed, or the 17-event curve is not the main set's curve at
another size. Test C's is production's public entry. The reading's oracle is §7.2's table and
§7.3's rule, worked by hand on hand-built rows, and arithmetic for the rates and crossings.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners.event_set_calibration import run_bracket_curve, wilson_ci
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.test_c import run_test_c_on_features

_PATH = Path(__file__).parents[3] / "scripts" / "study1_replication_power.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_replication_power", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_replication_power"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


driver = _load()

#: Eight events leave every inner fold of Test C's nested CV an event; B = 200 reaches p < 0.005.
TINY = driver.Geometry(
    m_events=8,
    n_baseline_per_event=2,
    T_seconds=60,
    depth=4,
    B=200,
    sub_window_tau=3,
    exploratory_reason="a unit test's small geometry",
)
SEED = 7
#: At this seed the 12 replicates at ρ = 0.1 hold every zone the driver branches on.
TINY_ARMS = (
    driver.Arm("R", 4, True, (driver.Point("null", 0.0, 3), driver.Point("x1", 0.1, 12))),
    driver.Arm("E6", 6, False, (driver.Point("x1", 0.1, 4),)),
)


def _zone(row: dict[str, Any]) -> Zone:
    zone: Zone = driver.mmd_zone(row["test_a_p"], row["test_a_mmd"])
    return zone


@pytest.fixture(scope="module")
def tiny_block() -> dict[str, Any]:
    """R's 12 replicates at ρ = 0.1 on the small geometry, through the driver's own task."""
    record: dict[str, Any] = driver.run_task(
        driver.PowerTask("R", 1, 0, 12),
        arms=TINY_ARMS,
        geometry=TINY,
        git_head="abc1234",
        seed=SEED,
    )
    return record


class TestTheDesign:
    def test_the_fixed_values(self) -> None:
        """Oracle: the script's "What it runs" and "The reading", fixed before any replicate."""
        assert driver.SEED == 2026111401
        assert (driver.C_PHI, driver.EFFECT_THRESHOLD, driver.AUC_FLOOR) == (0.5, 2.587e-4, 0.540)
        assert driver.RHO_STAR_MAIN == 4.114e-4
        geometry = driver.REGISTERED
        assert (geometry.m_events, geometry.n_baseline_per_event) == (17, 10)
        assert (geometry.T_seconds, geometry.depth, geometry.sub_window_tau) == (900, 5, 3)
        assert geometry.B == 10_000
        assert geometry.exploratory_reason is None

    def test_r_is_the_null_the_main_set_s_point_and_seven_multiples(self) -> None:
        """Oracle: ρ_w(30, 900 s) from the anchor, times the multiples the docstring names."""
        arm = driver.design_arms()[0]
        rho_w = rho_window_equivalent(30, 900.0)
        assert (arm.name, arm.n_eggs, arm.companions) == ("R", 30, True)
        assert [p.label for p in arm.points] == [
            "null",
            "rho_star_main",
            *(f"x{m}" for m in (1, 2, 3, 4, 5, 6, 8)),
        ]
        assert [p.rho for p in arm.points] == [
            0.0,
            4.114e-4,
            *(m * rho_w for m in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0)),
        ]
        assert [p.n_replicates for p in arm.points] == [1900, *([800] * 8)]
        assert [p.rho for p in arm.points] == sorted(p.rho for p in arm.points)

    @pytest.mark.parametrize(("index", "n_eggs"), [(1, 10), (2, 65)])
    def test_an_egg_arm_sits_at_its_own_rho_w(self, index: int, n_eggs: int) -> None:
        """Oracle: the anchor at that egg count. An arm at R's ρ would test another effect size."""
        arm = driver.design_arms()[index]
        rho_w = rho_window_equivalent(n_eggs, 900.0)
        assert (arm.name, arm.n_eggs, arm.companions) == (f"E{n_eggs}", n_eggs, False)
        assert [(p.label, p.rho, p.n_replicates) for p in arm.points] == [
            ("x2", 2.0 * rho_w, 400),
            ("x4", 4.0 * rho_w, 400),
        ]

    def test_the_table_holds_every_replicate_once(self) -> None:
        arms = driver.design_arms()
        table = driver.tasks(arms)
        assert len({t.name for t in table}) == len(table)
        assert sum(t.count for t in table) == 1900 + 8 * 800 + 4 * 400
        for arm in arms:
            for index, point in enumerate(arm.points):
                blocks = [t for t in table if (t.arm, t.point) == (arm.name, index)]
                reps = [r for t in blocks for r in range(t.first, t.first + t.count)]
                assert reps == list(range(point.n_replicates))

    def test_a_pilot_gives_every_point_its_count(self) -> None:
        arms = driver.design_arms(pilot=3)
        assert {p.n_replicates for arm in arms for p in arm.points} == {3}
        assert [(a.name, [p.rho for p in a.points]) for a in arms] == [
            (a.name, [p.rho for p in a.points]) for a in driver.design_arms()
        ]

    @pytest.mark.parametrize("pilot", [0, -1])
    def test_a_pilot_of_no_replicates_is_refused(self, pilot: int) -> None:
        with pytest.raises(ValueError):
            driver.design_arms(pilot=pilot)


class TestTheDraws:
    def test_a_block_is_its_arm_s_replicates(self) -> None:
        specs = driver.replicate_specs(
            driver.PowerTask("E6", 0, 2, 2), arms=TINY_ARMS, geometry=TINY, seed=SEED
        )
        assert [s.replicate for s in specs] == [2, 3]
        assert {(s.rho, s.n_eggs, s.m_events, s.B) for s in specs} == {(0.1, 6, 8, 200)}
        assert {(s.master_seed, s.arm, s.c_phi) for s in specs} == {(SEED, esc._ARM_CURVE, 0.5)}

    def test_test_a_reproduces_run_bracket_curve(self, tiny_block: dict[str, Any]) -> None:
        """Oracle: the runner the main set's curve was measured with, at this seed and geometry,
        and in its form: through iisignature, as every curve measured before amendment 2026-12-10
        (sixth entry) was, and as this dated measurement's driver still computes."""
        curve = run_bracket_curve(
            c_phi=driver.C_PHI,
            grid=(0.1,),
            feature_form=FEATURE_FORM_IISIGNATURE,
            n_replicates=12,
            m_events=TINY.m_events,
            n_baseline_per_event=TINY.n_baseline_per_event,
            T_seconds=TINY.T_seconds,
            n_eggs=4,
            depth=TINY.depth,
            B=TINY.B,
            with_phase5=False,
            seed=SEED,
            sub_window_tau=TINY.sub_window_tau,
        )
        rows = tiny_block["replicates"]
        arm = TINY_ARMS[0]
        summary = driver.point_summary(arm.points[1], rows, arm=arm, rho_w=0.1)
        assert summary["power"]["rate"] == curve.points[0].test_a_power
        assert summary["median_mmd"] == curve.points[0].median_test_a_mmd
        assert 0.0 < summary["power"]["rate"] < 1.0, "the block must hold both outcomes"


class TestTheCompanions:
    def test_they_are_read_exactly_where_test_a_is_marginal(
        self, tiny_block: dict[str, Any]
    ) -> None:
        """Oracle: §7.2's table. B and C move the verdict's rejection only beside a marginal A."""
        rows = tiny_block["replicates"]
        zones = [_zone(row) for row in rows]
        assert {Zone.MARGINAL, Zone.CLEAN_REJECTION, Zone.INDETERMINATE, Zone.CLEAN_NULL} <= set(
            zones
        ), "the block must hold every zone"
        for row, zone in zip(rows, zones, strict=True):
            assert (row["test_b"] is not None) == (zone is Zone.MARGINAL)
            if zone is not Zone.MARGINAL:
                assert row["test_c_auc"] is None

    def test_test_b_ran_on_the_replicate_s_features_at_its_c(
        self, tiny_block: dict[str, Any]
    ) -> None:
        """Oracle: Test B's total MMD² is Test A's statistic at one (depth, c), an identity the
        suite pins (``test_total_matches_test_a``). Other features or another c would break it."""
        marginal = [row for row in tiny_block["replicates"] if row["test_b"] is not None]
        assert marginal
        for row in marginal:
            assert row["test_b"]["total_mmd"] == pytest.approx(row["test_a_mmd"], rel=1e-9, abs=0.0)
            assert 0.0 < row["test_b"]["max_statistic_p"] <= 1.0

    def test_the_auc_is_production_s_full_signature_auc(self) -> None:
        """Oracle: ``run_test_c_on_features``, the entry Phase 3 calls, at production's CV seed."""
        spec = driver.replicate_specs(
            driver.PowerTask("R", 1, 0, 1), arms=TINY_ARMS, geometry=TINY, seed=SEED
        )[0]
        events, baselines, _ = driver.replicate_features(spec)
        production = run_test_c_on_features(events, baselines, depth=TINY.depth, seed=RNG_SEED)
        ours = driver.full_signature_auc(events, baselines, depth=TINY.depth)
        assert ours == production.full_signature_auc
        assert 0.0 <= ours <= 1.0

    def test_a_row_s_auc_is_its_replicate_s(self, tiny_block: dict[str, Any]) -> None:
        """Oracle: production's entry on the replicate's features. A row holding another
        replicate's AUC would differ."""
        specs = driver.replicate_specs(
            driver.PowerTask("R", 1, 0, 12), arms=TINY_ARMS, geometry=TINY, seed=SEED
        )
        read = [
            (spec, row["test_c_auc"])
            for spec, row in zip(specs, tiny_block["replicates"], strict=True)
            if row["test_c_auc"] is not None
        ]
        assert len(read) >= 2
        aucs = set()
        for spec, auc in read:
            events, baselines, _ = driver.replicate_features(spec)
            production = run_test_c_on_features(events, baselines, depth=TINY.depth, seed=RNG_SEED)
            assert auc == production.full_signature_auc
            aucs.add(auc)
        assert len(aucs) > 1, "replicates that share one AUC could not show a swap"

    def test_features_that_are_not_the_replicate_s_are_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through the task: Tests B and C must not read features Test A did not."""
        original = driver._simulate_group

        def shifted(**kwargs: Any) -> Any:
            features, triples, d2 = original(**kwargs)
            return features + 1.0e-3, triples, d2

        monkeypatch.setattr(driver, "_simulate_group", shifted)
        with pytest.raises(RuntimeError):
            driver.run_task(
                driver.PowerTask("R", 1, 0, 12), arms=TINY_ARMS, geometry=TINY, seed=SEED
            )

    def _stub_b(self, monkeypatch: pytest.MonkeyPatch, p_value: float) -> dict[str, Any]:
        seen: dict[str, Any] = {"auc_calls": 0}

        def fake_b(events: Any, baselines: Any, **kwargs: Any) -> SimpleNamespace:
            seen.update(kwargs)
            return SimpleNamespace(max_statistic_p_value=p_value, total_mmd_squared=1.0)

        def fake_auc(events: Any, baselines: Any, *, depth: int) -> float:
            seen["auc_calls"] += 1
            return 0.75

        monkeypatch.setattr(driver, "run_test_b_on_features", fake_b)
        monkeypatch.setattr(driver, "full_signature_auc", fake_auc)
        return seen

    def _marginal_rows(self) -> list[dict[str, Any]]:
        record = driver.run_task(
            driver.PowerTask("R", 1, 0, 12), arms=TINY_ARMS, geometry=TINY, seed=SEED
        )
        return [row for row in record["replicates"] if row["test_b"] is not None]

    def test_a_clean_test_b_spares_test_c(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: §7.2's class P. With B clean, C cannot change the verdict."""
        seen = self._stub_b(monkeypatch, 0.001)
        rows = self._marginal_rows()
        assert rows and all(row["test_c_auc"] is None for row in rows)
        assert seen["auc_calls"] == 0

    def test_test_c_is_read_beside_a_test_b_that_is_not_clean(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen = self._stub_b(monkeypatch, 0.02)
        rows = self._marginal_rows()
        assert rows and all(row["test_c_auc"] == 0.75 for row in rows)
        assert seen["auc_calls"] == len(rows)

    def test_test_b_is_called_at_the_replicate_s_configuration(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the geometry and the design's c. Test B's permutation seed is Test A's, the
        third child of the replicate's seed, as ``_run_replicate`` draws it."""
        seen = self._stub_b(monkeypatch, 0.02)
        rows = self._marginal_rows()
        assert rows
        assert (seen["depth"], seen["T_seconds"], seen["c_phi"]) == (4, 60, 0.5)
        assert (seen["B"], seen["tau"]) == (200, 3)
        assert seen["exploratory_reason"] == TINY.exploratory_reason
        specs = driver.replicate_specs(
            driver.PowerTask("R", 1, 0, 12), arms=TINY_ARMS, geometry=TINY, seed=SEED
        )
        test_a_seeds = {
            int(esc._replicate_seed_seq(s).spawn(4)[2].generate_state(1, dtype=np.uint32)[0])
            for s in specs
        }
        assert seen["seed"] in test_a_seeds

    def test_an_egg_arm_reads_test_a_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def must_not_run(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("an egg-count arm read a companion test")

        monkeypatch.setattr(driver, "companion_readings", must_not_run)
        arms = (replace(TINY_ARMS[0], companions=False),)
        record = driver.run_task(
            driver.PowerTask("R", 1, 0, 12), arms=arms, geometry=TINY, seed=SEED
        )
        zones = [_zone(row) for row in record["replicates"]]
        assert Zone.MARGINAL in zones, "the block must hold a marginal Test A to skip"
        assert all(row["test_b"] is None for row in record["replicates"])


def _row(
    p: float, mmd: float = 1.0, *, b: tuple[float, float] | None = None, auc: float | None = None
) -> dict[str, Any]:
    return {
        "test_a_p": p,
        "test_a_mmd": mmd,
        "level_mmds": [0.2] * 5,
        "test_b": None if b is None else {"max_statistic_p": b[0], "total_mmd": b[1]},
        "test_c_auc": auc,
    }


#: Test A clean; marginal beside a clean B; marginal beside a weak B with a high and a low AUC;
#: indeterminate; quiet.
CLEAN = _row(0.001)
MARGINAL_B_CLEAN = _row(0.02, b=(0.001, 1.0))
MARGINAL_AUC_HIGH = _row(0.02, b=(0.02, 1.0), auc=0.60)
MARGINAL_AUC_LOW = _row(0.02, b=(0.02, 1.0), auc=0.50)
INDETERMINATE = _row(0.10)
QUIET = _row(0.50, -1.0)
#: Rows on the cuts themselves: p at α is not a rejection, p at 0.20 is quiet, p at 0.005 is not
#: below it, and an AUC at its floor is not above it.
AT_ALPHA = _row(0.05)
AT_QUIET = _row(0.20, -1.0)
AT_CLEAN_P = _row(0.005, b=(0.02, 1.0), auc=0.50)
AUC_AT_FLOOR = _row(0.02, b=(0.02, 1.0), auc=0.540)


class TestTheSection73Reading:
    def test_an_effect_at_the_threshold_does_not_exceed_it(self) -> None:
        """Oracle: §7.1, "effect size exceeds the synthetic-injection threshold"."""
        threshold = driver.EFFECT_THRESHOLD
        assert driver.mmd_zone(0.001, threshold) is Zone.MARGINAL
        assert driver.mmd_zone(0.001, math.nextafter(threshold, 1.0)) is Zone.CLEAN_REJECTION

    @pytest.mark.parametrize(
        ("row", "lower", "upper"),
        [
            (CLEAN, True, True),
            (MARGINAL_B_CLEAN, True, True),
            (MARGINAL_AUC_HIGH, False, True),
            (MARGINAL_AUC_LOW, False, False),
            (INDETERMINATE, False, False),
            (QUIET, False, False),
            # p < 0.005 below the effect threshold is marginal (§7.1), and B, on the same total
            # MMD², cannot be clean either.
            (_row(0.001, 1.0e-5, b=(0.001, 1.0e-5), auc=0.90), False, True),
            (_row(0.001, 1.0e-5, b=(0.001, 1.0e-5), auc=0.50), False, False),
            # The cuts themselves: p = 0.005 is not clean, an AUC at its floor does not exceed it,
            # and nor does a total MMD² at its threshold.
            (_row(0.005, b=(0.005, 1.0), auc=0.50), False, False),
            (_row(0.02, b=(0.02, 1.0), auc=0.540), False, False),
            (_row(0.02, b=(0.001, 2.587e-4), auc=0.50), False, False),
        ],
        ids=[
            "a-clean",
            "a-marginal-b-clean",
            "a-marginal-auc-above",
            "a-marginal-auc-below",
            "a-indeterminate",
            "a-quiet",
            "small-effect-auc-above",
            "small-effect-auc-below",
            "p-at-0.005",
            "auc-at-floor",
            "b-effect-at-threshold",
        ],
    )
    def test_confirms_is_section_7_2_s_table_with_test_d_robust(
        self, row: dict[str, Any], lower: bool, upper: bool
    ) -> None:
        """Oracle: §7.2's table by hand. A clean A, or a marginal A beside a clean B or C, is at
        least suggestive confirmation when D is robust; §7.3 lets a strong rejection stand only
        beside one. Every other row is inconclusive or a null."""
        assert driver.confirms(row, c_clean_at_floor=False) is lower
        assert driver.confirms(row, c_clean_at_floor=True) is upper


READING_ARMS = (
    driver.Arm(
        "R",
        30,
        True,
        (
            driver.Point("null", 0.0, 40),
            driver.Point("x1", 1.0e-3, 40),
            driver.Point("x2", 1.0e-2, 40),
        ),
    ),
    driver.Arm("E10", 10, False, (driver.Point("x2", 3.0e-2, 20),)),
)
#: Rows per point: the null rejects twice at 0.05; x1 has 28 of 40 below 0.05; x2 has 36.
READING_ROWS: dict[tuple[str, int], list[dict[str, Any]]] = {
    ("R", 0): [MARGINAL_AUC_LOW] * 2 + [AT_ALPHA] + [INDETERMINATE] * 3 + [QUIET] * 34,
    ("R", 1): (
        [CLEAN] * 12
        + [MARGINAL_B_CLEAN] * 4
        + [MARGINAL_AUC_HIGH] * 8
        + [MARGINAL_AUC_LOW] * 2
        + [AT_CLEAN_P, AUC_AT_FLOOR]
        + [INDETERMINATE] * 2
        + [QUIET] * 9
        + [AT_QUIET]
    ),
    ("R", 2): [CLEAN] * 34 + [MARGINAL_AUC_HIGH] * 2 + [QUIET] * 4,
    ("E10", 0): [CLEAN] * 9 + [_row(0.02)] * 6 + [QUIET] * 5,
}


def _hand_run(records: Path, *, commit: str | None = "abc1234", **overrides: Any) -> None:
    records.mkdir(exist_ok=True)
    for task in driver.tasks(READING_ARMS):
        rows = READING_ROWS[task.arm, task.point][task.first : task.first + task.count]
        record = {
            "task": asdict(task),
            "design": driver.design_record(READING_ARMS, driver.REGISTERED, seed=SEED),
            "rho": 0.0,
            "replicates": rows,
            "provenance": {"git_head": commit},
        }
        (records / f"{task.name}.json").write_text(json.dumps({**record, **overrides}))


def _compose(records: Path) -> dict[str, Any]:
    result: dict[str, Any] = driver.compose(records, arms=READING_ARMS, seed=SEED)
    return result


class TestTheReading:
    def test_the_rates_are_counts_over_the_point_s_replicates(self, tmp_path: Path) -> None:
        """Oracle: the rows above, counted by hand."""
        _hand_run(tmp_path)
        point = _compose(tmp_path)["arms"]["R"]["points"][1]
        assert point["n_replicates"] == 40
        assert point["power"] == {"count": 28, "rate": 0.7, "ci": list(wilson_ci(28, 40))}
        assert point["p_below_0_005"]["count"] == 12
        assert point["clean_rejection"]["count"] == 12
        assert point["marginal"]["count"] == 16
        assert point["quiet"]["count"] == 10
        assert point["test_b_clean_beside_marginal_a"] == 4
        assert point["auc_above_floor_beside_marginal_a"] == 8
        assert point["confirms_lower"] == {"count": 16, "rate": 0.4, "ci": list(wilson_ci(16, 40))}
        assert point["confirms_upper"]["count"] == 24

    def test_the_null_point_reads_its_own_size(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        null = _compose(tmp_path)["arms"]["R"]["points"][0]
        assert (null["label"], null["rho"], null["multiple_of_rho_w"]) == ("null", 0.0, 0.0)
        assert null["power"]["count"] == 2
        assert null["confirms_upper"]["count"] == 0
        assert null["smallest_mmd_at_p_below_0_005"] is None
        assert null["median_mmd"] == -1.0

    def test_a_point_is_placed_in_multiples_of_its_arm_s_rho_w(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        arms = _compose(tmp_path)["arms"]
        assert arms["R"]["rho_w"] == rho_window_equivalent(30, 900.0)
        assert arms["E10"]["rho_w"] == rho_window_equivalent(10, 900.0)
        assert arms["R"]["points"][2]["multiple_of_rho_w"] == pytest.approx(
            1.0e-2 / rho_window_equivalent(30, 900.0)
        )
        assert arms["E10"]["points"][0]["multiple_of_rho_w"] == pytest.approx(
            3.0e-2 / rho_window_equivalent(10, 900.0)
        )

    def test_the_smallest_rejecting_effect_is_reported_beside_the_threshold(
        self, tmp_path: Path
    ) -> None:
        """Oracle: the rows. It is what shows whether the effect floor ever binds."""
        rows = dict(READING_ROWS)
        rows["R", 2] = [CLEAN] * 33 + [_row(0.001, 0.25)] + [MARGINAL_AUC_HIGH] * 2 + [QUIET] * 4
        tmp_path.mkdir(exist_ok=True)
        for task in driver.tasks(READING_ARMS):
            block = rows[task.arm, task.point][task.first : task.first + task.count]
            record = {
                "task": asdict(task),
                "design": driver.design_record(READING_ARMS, driver.REGISTERED, seed=SEED),
                "replicates": block,
                "provenance": {"git_head": "abc1234"},
            }
            (tmp_path / f"{task.name}.json").write_text(json.dumps(record))
        assert _compose(tmp_path)["arms"]["R"]["points"][2]["smallest_mmd_at_p_below_0_005"] == 0.25

    def test_the_crossing_is_the_registered_rule_on_the_positive_points(
        self, tmp_path: Path
    ) -> None:
        """Oracle: the rule worked by hand. Power goes 0.7 to 0.9 over 1e-3 to 1e-2, so 0.8 is
        halfway in log₁₀ρ. The null point has no logarithm and is not on the curve."""
        _hand_run(tmp_path)
        arm = _compose(tmp_path)["arms"]["R"]
        crossing = arm["crossings"]["power"]
        assert crossing["rho"] == pytest.approx(10.0**-2.5)
        assert crossing["multiple_of_rho_w"] == pytest.approx(10.0**-2.5 / arm["rho_w"])
        assert crossing["at_grid_floor"] is False

    def test_each_reading_has_its_own_crossing(self, tmp_path: Path) -> None:
        """Oracle: by hand. Lower goes 16/40 to 34/40 and upper 24/40 to 36/40 over the decade."""
        _hand_run(tmp_path)
        crossings = _compose(tmp_path)["arms"]["R"]["crossings"]
        assert crossings["confirms_lower"]["rho"] == pytest.approx(
            10.0 ** (-3.0 + (0.8 - 0.4) / (0.85 - 0.4))
        )
        assert crossings["confirms_upper"]["rho"] == pytest.approx(
            10.0 ** (-3.0 + (0.8 - 0.6) / (0.9 - 0.6))
        )
        assert crossings["clean_rejection"]["rho"] == pytest.approx(
            10.0 ** (-3.0 + (0.8 - 0.3) / (0.85 - 0.3))
        )

    def test_the_band_is_the_rule_on_the_wilson_bounds(self, tmp_path: Path) -> None:
        """Oracle: the rule by hand on the bounds. The upper bounds' curve crosses first."""
        _hand_run(tmp_path)
        band = _compose(tmp_path)["arms"]["R"]["crossings"]["power"]["pointwise_band"]
        assert wilson_ci(28, 40)[1] >= 0.8, "the upper bounds reach it at the first point"
        assert wilson_ci(36, 40)[0] < 0.8, "the lower bounds never reach it"
        assert band == [1.0e-3, None]

    def test_the_band_s_far_end_is_the_rule_on_the_lower_bounds(self) -> None:
        """Oracle: the rule by hand. The lower bounds go from wilson(28, 40) to wilson(40, 40)."""
        arm = READING_ARMS[0]
        rows = (READING_ROWS["R", 0], READING_ROWS["R", 1], [CLEAN] * 40)
        points = [
            driver.point_summary(point, block, arm=arm, rho_w=1.0)
            for point, block in zip(arm.points, rows, strict=True)
        ]
        lo_1, lo_2 = wilson_ci(28, 40)[0], wilson_ci(40, 40)[0]
        assert lo_1 < 0.8 <= lo_2
        band = driver.crossing(points, "power", rho_w=1.0)["pointwise_band"]
        assert band[1] == pytest.approx(10.0 ** (-3.0 + (0.8 - lo_1) / (lo_2 - lo_1)))
        assert band[0] == 1.0e-3

    def test_a_curve_that_never_reaches_it_says_so(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        arm = READING_ARMS[0]
        points = [
            driver.point_summary(point, [QUIET] * 40, arm=arm, rho_w=1.0) for point in arm.points
        ]
        assert driver.crossing(points, "power", rho_w=1.0) == {
            "rho": None,
            "multiple_of_rho_w": None,
            "at_grid_floor": False,
            "pointwise_band": [None, None],
        }

    def test_an_egg_arm_stands_beside_r_at_the_same_multiple(self, tmp_path: Path) -> None:
        """Oracle: arithmetic. E10's x2 has 15 of 20 below 0.05 against R's 36 of 40, unpaired."""
        _hand_run(tmp_path)
        point = _compose(tmp_path)["arms"]["E10"]["points"][0]
        difference = point["difference_from_R"]["power"]
        assert difference["difference"] == pytest.approx(0.75 - 0.9)
        assert difference["se"] == pytest.approx(math.sqrt(0.75 * 0.25 / 20 + 0.9 * 0.1 / 40))
        assert point["difference_from_R"]["p_below_0_005"]["difference"] == pytest.approx(
            9 / 20 - 34 / 40
        )

    def test_an_egg_arm_has_no_section_7_3_reading(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        arm = _compose(tmp_path)["arms"]["E10"]
        assert "crossings" not in arm
        assert "confirms_lower" not in arm["points"][0]
        assert arm["points"][0]["marginal"]["count"] == 6

    def test_the_table_names_its_design_and_commit(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        doc = _compose(tmp_path)
        assert doc["commit"] == "abc1234"
        assert doc["design"] == driver.design_record(READING_ARMS, driver.REGISTERED, seed=SEED)
        assert (doc["alpha"], doc["target_power"]) == (0.05, 0.8)
        assert doc["design"]["seed"] == SEED
        assert doc["design"]["cv_seed"] == RNG_SEED


def _edit(records: Path, pattern: str, **edit: Any) -> None:
    path = sorted(records.glob(pattern))[0]
    path.write_text(json.dumps({**json.loads(path.read_text()), **edit}))


def _with_row(records: Path, pattern: str, row: dict[str, Any]) -> None:
    path = sorted(records.glob(pattern))[0]
    doc = json.loads(path.read_text())
    doc["replicates"][0] = row
    path.write_text(json.dumps(doc))


class TestRefusals:
    def test_the_hand_run_composes(self, tmp_path: Path) -> None:
        """The control: every refusal below starts from records that compose."""
        _hand_run(tmp_path)
        assert set(_compose(tmp_path)["arms"]) == {"R", "E10"}

    def test_a_missing_task(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        next(tmp_path.glob("E10_*.json")).unlink()
        with pytest.raises(ValueError):
            _compose(tmp_path)

    def test_a_record_off_the_table(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        (tmp_path / "X_00_00000.json").write_text("{}")
        with pytest.raises(ValueError):
            _compose(tmp_path)

    @pytest.mark.parametrize(
        "edit",
        [
            {"design": {"seed": 1}},
            {"task": {"arm": "R", "point": 0, "first": 0, "count": 1}},
            {"replicates": []},
            {"replicates": None},
        ],
        ids=["other-design", "other-task", "short", "none"],
    )
    def test_a_record_that_is_not_its_task(self, tmp_path: Path, edit: dict[str, Any]) -> None:
        _hand_run(tmp_path)
        _edit(tmp_path, "E10_*.json", **edit)
        with pytest.raises(ValueError):
            _compose(tmp_path)

    def test_a_pilot_s_records_do_not_compose_as_the_run(self, tmp_path: Path) -> None:
        """Oracle: the driver's rule. A pilot's records are a timing, not a measurement."""
        _hand_run(tmp_path)
        other = (replace(READING_ARMS[0], points=READING_ARMS[0].points[:2]), READING_ARMS[1])
        with pytest.raises(ValueError):
            driver.compose(tmp_path, arms=other, seed=SEED)

    def test_records_under_another_seed(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        with pytest.raises(ValueError):
            driver.compose(tmp_path, arms=READING_ARMS, seed=SEED + 1)

    @pytest.mark.parametrize("second", ["def5678", None])
    def test_records_of_more_than_one_commit(self, tmp_path: Path, second: str | None) -> None:
        _hand_run(tmp_path)
        _edit(tmp_path, "E10_*.json", provenance={"git_head": second})
        with pytest.raises(ValueError):
            _compose(tmp_path)

    def test_records_naming_no_commit(self, tmp_path: Path) -> None:
        _hand_run(tmp_path, commit=None)
        with pytest.raises(ValueError):
            _compose(tmp_path)

    @pytest.mark.parametrize(
        "row",
        [
            _row(0.02),
            _row(0.02, b=(0.02, 1.0)),
            _row(0.02, b=(0.001, 1.0), auc=0.6),
            _row(0.50, b=(0.02, 1.0), auc=0.6),
            _row(0.001, auc=0.6),
            {**_row(0.02), "test_b": {"max_statistic_p": 0.02}},
            {**_row(0.5), "test_a_p": None},
            {**_row(0.5), "test_a_mmd": float("nan")},
            {**_row(0.5), "test_a_p": True},
            "not a row",
        ],
        ids=[
            "marginal-without-b",
            "weak-b-without-auc",
            "clean-b-with-auc",
            "quiet-with-companions",
            "clean-with-auc",
            "b-short-a-field",
            "no-p",
            "nan-mmd",
            "bool-p",
            "not-a-mapping",
        ],
    )
    def test_a_row_that_does_not_hold_what_its_zone_needs(self, tmp_path: Path, row: Any) -> None:
        """Through compose: a row short a reading would otherwise count as a non-confirmation."""
        _hand_run(tmp_path)
        _with_row(tmp_path, "R_01_*.json", row)
        with pytest.raises(ValueError):
            _compose(tmp_path)

    def test_an_egg_arm_s_row_holding_a_companion(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        _with_row(tmp_path, "E10_*.json", MARGINAL_AUC_HIGH)
        with pytest.raises(ValueError):
            _compose(tmp_path)


class TestTheCommandLine:
    def _main(self, monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
        monkeypatch.setattr(sys, "argv", ["study1_replication_power.py", *argv])
        result: int = driver.main()
        return result

    def test_plan_prints_the_table(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert self._main(monkeypatch, "plan") == 0
        lines = capsys.readouterr().out.strip().splitlines()
        assert lines[0] == "0 R_00_00000 50"
        assert lines[-1] == "198 tasks, 9900 replicates"

    def test_a_pilot_s_plan(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert self._main(monkeypatch, "plan", "--pilot", "5") == 0
        assert capsys.readouterr().out.strip().splitlines()[-1] == "13 tasks, 65 replicates"

    def test_a_pilot_of_no_replicates_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        with pytest.raises(SystemExit) as refused:
            self._main(monkeypatch, "plan", "--pilot", "0")
        assert str(refused.value).startswith("refused")

    def test_a_recorded_task_is_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the docstring. An interrupted run is restarted as is, so a task already
        recorded must not run again, nor refuse."""
        (tmp_path / "R_00_00000.json").write_text("{}")

        def must_not_run(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("a recorded task ran")

        monkeypatch.setattr(driver, "run_task", must_not_run)
        monkeypatch.setattr(driver, "start_state", must_not_run)
        assert self._main(monkeypatch, "task", "--index", "0", "--out", str(tmp_path)) == 0

    def test_a_task_writes_its_record_at_the_start_commit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: dict[str, Any] = {}

        def fake_run(task: Any, **kwargs: Any) -> dict[str, Any]:
            seen.update(kwargs, task=task)
            return {"task": asdict(task)}

        monkeypatch.setattr(driver, "start_state", lambda path: "abc1234")
        monkeypatch.setattr(driver, "unmoved", lambda commit, path: seen.update(unmoved=commit))
        monkeypatch.setattr(driver, "run_task", fake_run)
        with pytest.raises(SystemExit) as refused:
            self._main(monkeypatch, "task", "--index", "198", "--out", str(tmp_path))
        assert str(refused.value).startswith("refused")
        assert self._main(monkeypatch, "task", "--index", "197", "--out", str(tmp_path)) == 0
        assert seen["git_head"] == seen["unmoved"] == "abc1234"
        assert seen["task"].name == "E65_01_00350"
        assert seen["geometry"] == driver.REGISTERED
        assert seen["arms"] == driver.design_arms()
        assert (tmp_path / "E65_01_00350.json").exists()

    def test_code_that_moved_writes_no_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def moved(commit: str, path: Path) -> None:
            raise RuntimeError("HEAD moved")

        monkeypatch.setattr(driver, "start_state", lambda path: "abc1234")
        monkeypatch.setattr(driver, "unmoved", moved)
        monkeypatch.setattr(driver, "run_task", lambda task, **kwargs: {"task": asdict(task)})
        with pytest.raises(SystemExit):
            self._main(monkeypatch, "task", "--index", "0", "--out", str(tmp_path))
        assert not list(tmp_path.glob("*.json"))

    def test_compose_refuses_an_existing_table(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        out = tmp_path / "table.json"
        out.write_text("{}")

        def must_not_run(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("composed over an existing table")

        monkeypatch.setattr(driver, "compose", must_not_run)
        with pytest.raises(SystemExit):
            self._main(monkeypatch, "compose", "--records", str(tmp_path), "--out", str(out))

    def test_compose_turns_an_incomplete_run_into_a_refusal(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with pytest.raises(SystemExit) as refused:
            self._main(
                monkeypatch, "compose", "--records", str(tmp_path), "--out", str(tmp_path / "o")
            )
        assert str(refused.value).startswith("refused")
