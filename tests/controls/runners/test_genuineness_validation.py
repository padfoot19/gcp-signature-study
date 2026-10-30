"""Tests for §6.8.6's gate-validation at the lock-in gate's level.

The verdict's read is the same two rules as the small control's, on a plan shrunk so a replicate
takes a second. The geometry's constants are pinned against Appendix A's row.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import GateVerdict, SubsetFamily
from gcpsig.controls.genuineness_control import CARRIER_EGG, carrier_triggered, egg_name
from gcpsig.controls.runners import genuineness_validation as module
from gcpsig.controls.runners.genuineness_validation import (
    VALIDATION_STREAMS,
    ValidationPlan,
    run_genuineness_validation,
    validation_replicate,
    write_genuineness_validation_verdict,
)

#: Small enough to run, with effects far above the floor: 3 replicates of 24 windows of 12 eggs.
TINY = ValidationPlan(
    es_floor=1.0,
    c_phi=0.5,
    rho=0.3,
    carrier_delta_sigma=6.0,
    n_replicates=2,
    pass_count=2,
    m_events=24,
    n_baseline_per_event=1,
    T_seconds=60,
    n_eggs=12,
    n_years=4,
)


def _floor() -> float:
    """A floor both arms' effects clear on these seeds, and their subsets' mostly do not."""
    return 0.5 * min(
        validation_replicate(TINY, "uniform", 0).es_full,
        validation_replicate(TINY, "carrier", 0).es_full,
    )


class TestTheRegisteredRead:
    def test_the_plan_defaults_are_appendix_a_s(self) -> None:
        """Oracle: Appendix A's row, and §9.2's geometry."""
        plan = ValidationPlan(es_floor=2.5866e-4, c_phi=0.5)
        assert (plan.n_replicates, plan.pass_count) == (200, 190)
        assert plan.rho == 2.0 * rho_window_equivalent(30, 900.0)
        assert plan.carrier_delta_sigma == 0.1
        assert (plan.m_events, plan.n_baseline_per_event) == (450, 10)
        assert (plan.T_seconds, plan.n_eggs, plan.depth, plan.sub_window_tau) == (900, 30, 5, 3)
        assert plan.n_years == 15
        assert plan.seed == RNG_SEED

    def test_each_arm_has_its_own_stream(self) -> None:
        """Oracle: §11. Two arms on one stream would share their baselines and draws."""
        assert set(VALIDATION_STREAMS) == {"uniform", "carrier"}
        assert len(set(VALIDATION_STREAMS.values())) == 2


class TestAReplicate:
    def test_the_uniform_arm_runs_the_whole_roster(self) -> None:
        """Oracle: §6.8.6's pre-named subsets, each family at its size."""
        report = validation_replicate(TINY, "uniform", 0)
        counts = {f: sum(s.family is f for s in report.subsets) for f in SubsetFamily}
        assert counts == {
            SubsetFamily.SINGLE_EGG: 12,
            SubsetFamily.CALENDAR_YEAR: 4,
            SubsetFamily.COUNT_TERTILE: 3,
            SubsetFamily.INTEGRITY_TERTILE: 3,
            SubsetFamily.LEVERAGE_DECILE: 1,
            SubsetFamily.INTEGRITY_SLIVER: 1,
        }
        assert report.es_floor == TINY.es_floor

    def test_the_uniform_arm_survives_and_the_carrier_triggers_on_its_egg(self) -> None:
        """Oracle: the two arms' construction, at effects far above the floor."""
        plan = replace(TINY, es_floor=_floor())
        uniform = validation_replicate(plan, "uniform", 0)
        assert uniform.verdict is GateVerdict.SURVIVED
        carrier = validation_replicate(plan, "carrier", 0)
        assert carrier.verdict is GateVerdict.TRIGGERED
        assert carrier_triggered(carrier)

    def test_the_shift_is_on_the_carrier_alone(self) -> None:
        """Oracle: §6.8.6, one carrier egg. Removing it collapses the effect, another does not."""
        report = validation_replicate(TINY, "carrier", 0)
        eggs = {s.name: s.es_without for s in report.subsets if s.family is SubsetFamily.SINGLE_EGG}
        carrier = eggs.pop(egg_name(CARRIER_EGG))
        assert carrier < 0.2 * report.es_full
        assert min(eggs.values()) > 0.5 * report.es_full

    def test_a_replicate_is_fixed_by_its_seed_and_stream(self) -> None:
        """Oracle: the §11 key. Replicates and arms draw apart; a re-run draws the same."""
        first = validation_replicate(TINY, "uniform", 0).es_full
        assert validation_replicate(TINY, "uniform", 0).es_full == first
        assert validation_replicate(TINY, "uniform", 1).es_full != first
        assert validation_replicate(replace(TINY, seed=1), "uniform", 0).es_full != first

    def test_the_arms_draw_on_their_own_streams(self) -> None:
        """Oracle: §11. With no effect in either arm, only the stream can tell them apart."""
        null = replace(TINY, rho=0.0, carrier_delta_sigma=0.0)
        uniform = validation_replicate(null, "uniform", 0).es_full
        assert validation_replicate(null, "carrier", 0).es_full != uniform

    def test_an_arm_off_the_table_is_refused(self) -> None:
        with pytest.raises(KeyError):
            validation_replicate(TINY, "other", 0)


class TestTheRun:
    def test_it_counts_each_arm_and_reads_the_rule(self) -> None:
        """Oracle: the replicates read one by one."""
        plan = replace(TINY, es_floor=_floor())
        result = run_genuineness_validation(plan)
        uniform = [validation_replicate(plan, "uniform", r) for r in range(2)]
        carrier = [validation_replicate(plan, "carrier", r) for r in range(2)]
        survived = sum(r.verdict is GateVerdict.SURVIVED for r in uniform)
        held = sum(carrier_triggered(r) for r in carrier)
        assert result.uniform_survived == survived and result.carrier_held == held
        assert result.passed is (survived >= 2 and held >= 2)
        assert result.uniform_es_full == tuple(r.es_full for r in uniform)
        assert (
            result.uniform_survived + result.uniform_triggered + (result.uniform_not_applicable)
            == 2
        )

    def test_both_arms_must_hold(self) -> None:
        """Oracle: §6.8.6's two halves. With no shift the uniform arm survives and the carrier
        arm cannot hold, so the run fails on that arm alone."""
        plan = replace(TINY, es_floor=_floor(), carrier_delta_sigma=0.0)
        result = run_genuineness_validation(plan)
        assert result.uniform_survived == 2 and result.carrier_held == 0
        assert not result.passed

    def test_a_replicate_below_the_floor_does_not_count_as_a_survival(self) -> None:
        """Oracle: §6.8.6: not applicable is neither a trigger nor a survival."""
        result = run_genuineness_validation(replace(TINY, es_floor=1e12, n_replicates=1))
        assert result.uniform_survived == 0 and result.uniform_not_applicable == 1
        assert not result.passed

    def test_workers_do_not_change_the_counts(self) -> None:
        """Oracle: the serial run. Each replicate's stream is its own."""
        serial = run_genuineness_validation(TINY)
        pooled = run_genuineness_validation(TINY, workers=2)
        assert serial == pooled

    def test_the_verdict_round_trips_with_its_echo(self, tmp_path: Path) -> None:
        """Oracle: the fields the lock-in gate reads, written under the control's id."""
        result = run_genuineness_validation(replace(TINY, n_replicates=1, pass_count=1))
        path = tmp_path / "verdict.json"
        write_genuineness_validation_verdict(result, path, git_commit="abc1234")
        doc = json.loads(path.read_text())
        assert doc["control_id"] == module.CONTROL_ID == "§6.8.6"
        assert doc["result"]["uniform_survived"] == result.uniform_survived
        echo = doc["result"]["config_echo"]
        assert echo["streams"] == VALIDATION_STREAMS
        assert (echo["es_floor"], echo["c_phi"]) == (TINY.es_floor, TINY.c_phi)
        assert np.isfinite(doc["result"]["uniform_es_full"]).all()
