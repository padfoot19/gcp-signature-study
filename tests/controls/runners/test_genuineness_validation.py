"""Tests for §6.8.6's gate-validation at the lock-in gate's level.

The verdict's read is the same two rules as the small control's, on a plan shrunk so a replicate
takes a second. The geometry's constants are pinned against Appendix A's row.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import (
    N_INTEGRITY_METRICS,
    GateVerdict,
    SubsetFamily,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.genuineness_control import CARRIER_EGG, carrier_triggered, egg_name
from gcpsig.controls.runners import aggregator
from gcpsig.controls.runners import genuineness_validation as module
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE
from gcpsig.controls.runners.event_set_calibration import EVENT_SET_INJECTION
from gcpsig.controls.runners.genuineness_validation import (
    VALIDATION_STREAMS,
    ValidationPlan,
    run_genuineness_validation,
    validation_replicate,
    write_genuineness_validation_verdict,
)
from gcpsig.controls.runners.power_sweep import (
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.mmd.statistic import unbiased_mmd_squared_from_grams
from gcpsig.paths.features import phi_weight, stack_window_features

_DRIVER = Path(__file__).parents[3] / "scripts" / "study1_genuineness_validation.py"

#: Small enough to run, with effects far above the floor: 2 replicates of 24 windows of 12 eggs.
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
    """A floor both arms' effects clear on these seeds, as nearly all their subsets do (47 of 48)."""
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
        # The main set's calendar years, 2000–2015 (15, to 2014, until amendment 2026-11-15).
        assert plan.n_years == 16
        assert plan.seed == RNG_SEED

    def test_the_read_s_tau_is_the_headline_s(self) -> None:
        """Oracle: ``SUBPATH_TAU_HEADLINE``, the τ_s* the floor is measured at. The lock-in row
        compared the runner's τ with the runner's own literal 3, so a τ_s* moved by amendment left
        both at 3 beside a floor at the new τ (the ``controls/`` round, chunk 3, lens 8, L1). Every
        row of the lock-in gate's table reads the one definition."""
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        (tau,) = [
            n
            for n in tree.body
            if isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "SUB_WINDOW_TAU"
        ]
        assert tau.value is not None and ast.unparse(tau.value) == "SUBPATH_TAU_HEADLINE"
        table = ast.parse(Path(aggregator.__file__).read_text(encoding="utf-8"))
        reads = [
            ast.unparse(value)
            for node in ast.walk(table)
            if isinstance(node, ast.Dict)
            for key, value in zip(node.keys, node.values, strict=True)
            if isinstance(key, ast.Constant) and key.value == "sub_window_tau"
        ]
        assert len(reads) >= 4 and all(r == "int(SUBPATH_TAU_HEADLINE)" for r in reads), reads

    def test_the_features_are_the_floor_s_path(self) -> None:
        """Oracle: the bridge the floor's baselines take, ``Window.network_z_series`` through
        ``stack_window_features``, on the same trial sums. The runner aggregates its eggs itself, so
        a change to that path would not have reached the gate's validation (lens 8, L7)."""
        plan = ValidationPlan(es_floor=2.587e-4, c_phi=0.5, m_events=4)
        mine = module._features(
            plan,
            module._event_z(plan, plan.rho, np.random.SeedSequence([1, 2, 3])),
            np.arange(plan.n_eggs, dtype=np.int64),
        )
        sums = np.concatenate(
            [
                _generate_window_trial_sums(
                    injection=EVENT_SET_INJECTION,
                    magnitude=plan.rho,
                    n_paths=1,
                    T_seconds=plan.T_seconds,
                    n_eggs_per_window=plan.n_eggs,
                    seed_seq=child,
                )
                for child in np.random.SeedSequence([1, 2, 3]).spawn(plan.m_events)
            ],
            axis=1,
        )
        raw = stack_window_features(_windows_from_trial_sums(sums), tau=3, depth=5)
        np.testing.assert_allclose(
            np.asarray(mine, dtype=np.float64),
            np.asarray(phi_weight(raw, c=plan.c_phi, depth=plan.depth), dtype=np.float64),
            rtol=1e-12,
            atol=0,
        )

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


class TestThePlanRefuses:
    """Oracle: §6.8.6 reads a positive floor and a locked c. A bad one ran for the whole 45
    core-hours on the pool, where the failure surfaces after every job (lens 3)."""

    @pytest.mark.parametrize("floor", [0.0, -1.0, math.nan, math.inf])
    def test_a_floor_no_gate_could_read(self, floor: float) -> None:
        with pytest.raises(ValueError):
            replace(TINY, es_floor=floor)

    @pytest.mark.parametrize("c", [0.0, -0.5, 7.0, math.nan])
    def test_a_c_off_the_locked_grid(self, c: float) -> None:
        with pytest.raises(ValueError):
            replace(TINY, c_phi=c)

    def test_no_replicates(self) -> None:
        with pytest.raises(ValueError):
            replace(TINY, n_replicates=0, pass_count=0)


class TestTheDriverVouchesForItsVerdict:
    """The docstring's four refusals, through ``main``. §6.8.6's is the one verdict driver no test
    ran, and the lock-in gate reads the commit it stamps (the ``controls/`` round, chunk 3, lens 8
    pass B, L5)."""

    @pytest.fixture
    def run(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
        spec = importlib.util.spec_from_file_location("_driver", _DRIVER)
        assert spec is not None and spec.loader is not None
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        event_set = tmp_path / "event_set.json"
        threshold = {"median_mmd": 2.6e-4, "c_phi": 0.5}
        event_set.write_text(json.dumps({"result": {"threshold": threshold}}))
        out = tmp_path / "out"
        written: list[str] = []
        ran: list[bool] = []

        def go(states: list[tuple[str, bool | None]], mismatch: str | None = None) -> Any:
            calls = iter(states)
            result = SimpleNamespace(
                passed=True,
                uniform_survived=200,
                uniform_triggered=0,
                uniform_not_applicable=0,
                carrier_held=200,
                n_replicates=200,
            )

            def running(plan: Any, workers: int = 1) -> Any:
                ran.append(True)
                return result

            monkeypatch.setattr(driver, "driver_repository_mismatch", lambda root: mismatch)
            monkeypatch.setattr(driver, "source_state", lambda also=(): next(calls))
            monkeypatch.setattr(driver, "run_genuineness_validation", running)
            monkeypatch.setattr(
                driver,
                "write_genuineness_validation_verdict",
                lambda res, path, git_commit: written.append(git_commit),
            )
            argv = ["driver", "--out", str(out), "--event-set", str(event_set)]
            monkeypatch.setattr(sys, "argv", argv)
            return driver.main()

        return SimpleNamespace(go=go, written=written, ran=ran, out=out)

    def test_the_verdict_names_the_commit_at_the_start(self, run: Any) -> None:
        """A third state would be a commit read at the write, which ran nothing it names."""
        assert run.go([("aaaaaaa", False), ("aaaaaaa", False), ("bbbbbbb", False)]) == 0
        assert run.written == ["aaaaaaa"]

    @pytest.mark.parametrize(
        "now", [("bbbbbbb", False), ("aaaaaaa", True)], ids=["a commit", "an uncommitted edit"]
    )
    def test_code_moving_while_it_ran_writes_nothing(self, run: Any, now: Any) -> None:
        with pytest.raises(SystemExit):
            run.go([("aaaaaaa", False), now])
        assert run.ran == [True] and run.written == []

    @pytest.mark.parametrize(
        "start",
        [("aaaaaaa", True), ("aaaaaaa", None), (GIT_COMMIT_UNAVAILABLE, False)],
        ids=["dirty", "another repository", "no commit"],
    )
    def test_a_tree_that_cannot_vouch_runs_nothing(self, run: Any, start: Any) -> None:
        with pytest.raises(SystemExit):
            run.go([start])
        assert run.ran == [] and run.written == []

    def test_a_driver_in_another_repository_runs_nothing(self, run: Any) -> None:
        with pytest.raises(SystemExit):
            run.go([("aaaaaaa", False)], mismatch="the driver is in another repository")
        assert run.ran == []

    def test_an_existing_verdict_runs_nothing(self, run: Any) -> None:
        run.out.mkdir()
        (run.out / "genuineness_validation.json").write_text("{}")
        with pytest.raises(SystemExit):
            run.go([("aaaaaaa", False)])
        assert run.ran == []


class TestTheDriverReadsTheEventSet:
    """Oracle: its one documented exit, ``refused:``. A malformed verdict raised ``KeyError`` or
    ``AttributeError`` past it (lens 3, I8)."""

    @staticmethod
    def _floor_and_c(path: Path) -> tuple[float, float]:
        spec = importlib.util.spec_from_file_location("_driver", _DRIVER)
        assert spec is not None and spec.loader is not None
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        result: tuple[float, float] = driver._floor_and_c(path)
        return result

    def test_it_reads_the_threshold(self, tmp_path: Path) -> None:
        path = tmp_path / "event_set.json"
        threshold = {"median_mmd": 2.5e-4, "c_phi": 0.5}
        path.write_text(json.dumps({"result": {"threshold": threshold}}))
        assert self._floor_and_c(path) == (2.5e-4, 0.5)

    @pytest.mark.parametrize(
        "doc",
        [
            {},
            [],
            {"result": None},
            {"result": []},
            {"result": {}},
            {"result": {"threshold": None}},
            {"result": {"threshold": {}}},
            {"result": {"threshold": {"median_mmd": None, "c_phi": 0.5}}},
            {"result": {"threshold": {"median_mmd": "x", "c_phi": 0.5}}},
        ],
    )
    def test_anything_else_exits_refused(self, tmp_path: Path, doc: Any) -> None:
        path = tmp_path / "event_set.json"
        path.write_text(json.dumps(doc))
        with pytest.raises(SystemExit) as refused:
            self._floor_and_c(path)
        assert str(refused.value).startswith("refused")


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

    @pytest.mark.parametrize(
        ("uniform", "held", "passed"),
        [("survived", True, True), ("triggered", True, False), ("not_applicable", True, False)],
    )
    def test_the_uniform_half_decides_too(
        self, monkeypatch: pytest.MonkeyPatch, uniform: str, held: bool, passed: bool
    ) -> None:
        """Oracle: §6.8.6's two halves, the carrier arm holding. Every run here failed the carrier
        arm whenever the uniform arm failed, so ``passed`` could read the carrier alone (the
        ``controls/`` round, chunk 3, lens 8 pass B, L6)."""

        def row(job: tuple[ValidationPlan, str, int]) -> tuple[str, int, str, bool, float]:
            _, arm, r = job
            return (
                (arm, r, uniform, False, 1.0)
                if arm == "uniform"
                else (arm, r, "triggered", held, 1.0)
            )

        monkeypatch.setattr(module, "_replicate_row", row)
        result = run_genuineness_validation(replace(TINY, es_floor=_floor()))
        assert result.carrier_held == TINY.n_replicates
        assert result.passed is passed

    def test_a_replicate_below_the_floor_does_not_count_as_a_survival(self) -> None:
        """Oracle: §6.8.6: not applicable is neither a trigger nor a survival."""
        result = run_genuineness_validation(
            replace(TINY, es_floor=1e12, n_replicates=1, pass_count=1)
        )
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
        # Every value the lock-in gate audits is echoed, and the gate's cut by its value: a verdict
        # that echoed none would be refused at lock-in with nothing here to say why.
        assert set(aggregator.PREREGISTERED_DEFAULTS[module.CONTROL_ID]) <= set(echo)
        assert echo["attenuation_cut"] == 1.0 / 3.0
        assert np.isfinite(doc["result"]["uniform_es_full"]).all()


class TestTheStatistic:
    """Oracle: the unbiased linear MMD² from its Gram matrices, which the leave-outs must equal."""

    @staticmethod
    def _mmd(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
        return float(unbiased_mmd_squared_from_grams(x @ x.T, y @ y.T, x @ y.T))

    def test_the_effect_is_the_unbiased_mmd(self) -> None:
        rng = np.random.default_rng(4)
        x, y = rng.normal(0.3, 1.0, (9, 5)), rng.normal(0.0, 1.2, (13, 5))
        got = module._effect(x, y.sum(axis=0), float((y * y).sum()), y.shape[0])
        assert got == pytest.approx(self._mmd(x, y), rel=1e-12, abs=1e-15)

    def _replicate(self, arm: str) -> tuple[Any, Any, Any]:
        stream = VALIDATION_STREAMS[arm]
        events, baselines, _ = np.random.SeedSequence([TINY.seed, stream, 0]).spawn(3)
        z = module._event_z(TINY, TINY.rho if arm == "uniform" else 0.0, events)
        if arm == "carrier":
            z[:, :, CARRIER_EGG] += TINY.carrier_delta_sigma
        return z, module._baselines(TINY, baselines), validation_replicate(TINY, arm, 0)

    @pytest.mark.parametrize("arm", ["uniform", "carrier"])
    def test_the_gate_reads_the_whole_set_and_each_leave_out(self, arm: str) -> None:
        """The full ES, a count tertile's and an egg's, each against its own oracle. A shift of
        the wrong sign, a count of baselines read off the wrong axis, or a leave-out that removed
        nothing passed every test here."""
        z, y, report = self._replicate(arm)
        eggs = np.arange(TINY.n_eggs, dtype=np.int64)
        x = module._features(TINY, z, eggs)
        assert report.es_full == pytest.approx(self._mmd(x, y), rel=1e-9)
        by_name = {s.name: s for s in report.subsets}
        third = TINY.m_events // 3
        tertile = by_name["count-tertile-1"]
        assert tertile.event_window_share == pytest.approx(1 / 3)
        assert tertile.es_without == pytest.approx(self._mmd(x[third:], y), rel=1e-9)
        egg = by_name[egg_name(1)]
        assert egg.event_window_share == 1.0 / TINY.n_eggs
        reduced = module._features(TINY, z, eggs[eggs != 1])
        assert egg.es_without == pytest.approx(self._mmd(reduced, y), rel=1e-9)

    @pytest.mark.parametrize("arm", ["uniform", "carrier"])
    def test_each_year_tertile_decile_and_the_sliver_leave_their_own_windows_out(
        self, arm: str
    ) -> None:
        """Oracle: the replicate's own draws rebuilt, a permutation then the metrics, and each
        leave-out recomputed. The test above stops at the two families that are easy to rebuild, and
        a year or the sliver that removed nothing read a share of 0, could not trigger, and raised
        the uniform arm's count in the registered verdict (the ``controls/`` round, chunk 3, lens 8
        pass B, L3)."""
        z, y, report = self._replicate(arm)
        x = module._features(TINY, z, np.arange(TINY.n_eggs, dtype=np.int64))
        _, _, draws = np.random.SeedSequence([TINY.seed, VALIDATION_STREAMS[arm], 0]).spawn(3)
        rng = np.random.default_rng(draws)
        by_name = {s.name: s for s in report.subsets}

        def check(name: str, ids: npt.NDArray[np.int64]) -> None:
            assert ids.size > 0, name
            keep = np.ones(TINY.m_events, dtype=bool)
            keep[ids] = False
            assert by_name[name].event_window_share == pytest.approx(ids.size / TINY.m_events)
            assert by_name[name].es_without == pytest.approx(self._mmd(x[keep], y), rel=1e-9)

        groups = np.array_split(rng.permutation(TINY.m_events), TINY.n_years)
        for i, ids in enumerate(groups):
            check(f"year-{i}", ids)
        check("leverage-decile", leverage_decile(x, y))
        tertiles, sliver = integrity_subsets(rng.random((TINY.m_events, N_INTEGRITY_METRICS)))
        for i, ids in enumerate(tertiles, 1):
            check(f"integrity-tertile-{i}", ids)
        check("integrity-sliver", sliver)

    def test_events_and_baselines_are_one_feature(self) -> None:
        """Oracle: §6.8.6's like-for-like contrast. On the same null draws the event path and the
        baselines' path give the same features, so only the injection separates them."""
        z = module._event_z(TINY, 0.0, np.random.SeedSequence(11))
        events = module._features(TINY, z, np.arange(TINY.n_eggs, dtype=np.int64))
        baselines = module._baselines(TINY, np.random.SeedSequence(11))  # spawn advances a sequence
        np.testing.assert_allclose(events, baselines, rtol=1e-10, atol=1e-14)


class TestTheCounts:
    def test_a_uniform_arm_that_triggers_is_counted_so(self) -> None:
        """A tenth of the effect over a floor near zero: three replicates keep over a third under
        every removal, and the fourth's full ES is noise that a removal takes below zero."""
        plan = replace(TINY, rho=0.1 * TINY.rho, es_floor=1e-12, n_replicates=4)
        result = run_genuineness_validation(plan)
        verdicts = [validation_replicate(plan, "uniform", r).verdict for r in range(4)]
        assert result.uniform_triggered == verdicts.count(GateVerdict.TRIGGERED) == 1
        assert result.uniform_survived == verdicts.count(GateVerdict.SURVIVED) == 3

    def test_more_than_the_pass_count_passes(self) -> None:
        plan = replace(TINY, es_floor=_floor(), pass_count=1)
        result = run_genuineness_validation(plan)
        assert result.uniform_survived == 2 and result.carrier_held == 2
        assert result.passed

    def test_each_arm_s_es_is_its_own(self) -> None:
        result = run_genuineness_validation(TINY)
        carrier = tuple(validation_replicate(TINY, "carrier", r).es_full for r in range(2))
        assert result.carrier_es_full == carrier
