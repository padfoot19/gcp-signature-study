"""The burst measurement's driver: the design note's table, seeds and reading.

The uniform arm's oracle is the curve runner itself: the driver's blocks must reproduce
``run_bracket_curve`` at the same seed, or U is not the control it is named. The reading's oracle is
hand-built outcomes with known powers, so the crossing, its band and the differences are checked
against arithmetic. The design is ``docs/preregistration_design_notes.md`` 2026-10-30.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.anchor import bracket_grid
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners.event_set_calibration import (
    CURVE_REPLICATE_FLOOR,
    ReplicateOutcome,
    interpolate_crossing,
    run_bracket_curve,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import BURST_SECONDS
from gcpsig.controls.synthetic import FluctuatingInterEggCorrelationGenerator
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

_PATH = Path(__file__).parents[3] / "scripts" / "study1_burst_power.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_burst_power", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_burst_power"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


driver = _load()

#: Long enough to hold a 600-s burst, at the lowest registered depth; small enough to run.
TINY = driver.Geometry(
    m_events=4, n_baseline_per_event=1, T_seconds=900, n_eggs=4, depth=4, B=20, sub_window_tau=3
)
TINY_GRID = (5.0e-4, 2.0e-3)
SEED = 7


class TestTheDesign:
    def test_the_registered_constants(self) -> None:
        """Oracle: the design note, fixed before any code."""
        assert driver.SEED == 2026103001
        assert driver.C_PHI == 0.5
        assert CURVE_REPLICATE_FLOOR == 800
        assert driver.registered_grid() == tuple(bracket_grid(n_eggs=30, T_w_seconds=900.0))
        assert len(driver.registered_grid()) == 11
        geometry = driver.REGISTERED
        # The registered M, 467 since the owner's decision of 2026-12-08 (item 20 (a)), 465 from
        # amendment 2026-11-30 (third entry). The design note's 450 was the nominal M then, and the
        # recorded run drew at it, at its own commit.
        assert (geometry.m_events, geometry.n_baseline_per_event) == (467, 10)
        assert (geometry.n_eggs, geometry.T_seconds, geometry.depth) == (30, 900, 5)
        assert (geometry.sub_window_tau, geometry.B) == (3, 10_000)

    def test_the_arms(self) -> None:
        assert driver.ARMS["U"] == esc.EVENT_SET_INJECTION
        assert {driver.ARMS[a] for a in driver.PAIRED_ARMS} == set(BURST_SECONDS)
        assert BURST_SECONDS[driver.ARMS["L"]] == 600
        assert BURST_SECONDS[driver.ARMS["M"]] == 60
        assert BURST_SECONDS[driver.ARMS["S"]] == 3
        assert driver.ARMS["F"] == "fluctuation"

    def test_the_table_is_44000_replicates_with_no_gap(self) -> None:
        table = driver.tasks(800, 11)
        assert len({t.name for t in table}) == len(table) == 2200
        assert sum(t.count for t in table) == 44_000
        for arm in driver.ARMS:
            for point in range(11):
                blocks = [t for t in table if (t.arm, t.point) == (arm, point)]
                reps = [r for t in blocks for r in range(t.first, t.first + t.count)]
                assert reps == list(range(800))

    def test_a_short_last_block_keeps_the_table_whole(self) -> None:
        table = driver.tasks(5, 1)
        assert [t.count for t in table] == [5] * 5
        assert [t.count for t in driver.tasks(25, 1) if t.arm == "U"] == [20, 5]


class TestTheDraws:
    def _specs(self, arm: str, first: int = 0, count: int = 3) -> list[Any]:
        task = driver.BurstTask(arm, 1, first, count)
        specs: list[Any] = driver.replicate_specs(task, geometry=TINY, grid=TINY_GRID, seed=SEED)
        return specs

    @pytest.mark.parametrize("arm", ["L", "M", "S", "F"])
    def test_an_arm_differs_from_u_only_in_its_injection(self, arm: str) -> None:
        """Oracle: the design, "arms share each replicate's seed". Pairing rests on this."""
        for spec, control in zip(self._specs(arm), self._specs("U"), strict=True):
            assert spec == replace(control, injection=driver.ARMS[arm])

    def test_a_block_is_the_curve_s_own_replicates(self) -> None:
        specs = self._specs("U", first=2, count=2)
        assert [s.replicate for s in specs] == [2, 3]
        assert {s.rho for s in specs} == {TINY_GRID[1]}

    def test_the_window_seeds_are_the_ones_the_generator_is_called_with(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the replicate itself. The clip count reads these seeds; were the walk wrong it
        would count another draw's clips, with nothing to show for it."""
        spec = self._specs("F")[0]
        called: list[int] = []
        original = FluctuatingInterEggCorrelationGenerator.generate

        def recording(self: Any, n_seconds: int, n_eggs: int, *, seed: int) -> Any:
            called.append(seed)
            return original(self, n_seconds, n_eggs, seed=seed)

        monkeypatch.setattr(FluctuatingInterEggCorrelationGenerator, "generate", recording)
        esc._run_replicate(spec)
        assert called == driver.window_seeds(spec)
        assert len(called) == spec.m_events

    def test_the_clip_count_sums_the_windows(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: a σ large enough to clip, read window by window through the generator."""
        spec = self._specs("F")[0]
        monkeypatch.setattr(driver, "FLUCTUATION_SIGMA", 1.0)
        generator = FluctuatingInterEggCorrelationGenerator(
            rho=spec.rho, sigma=1.0, phi=driver.FLUCTUATION_PHI
        )
        windows = [
            generator.clipped_seconds(spec.T_seconds, spec.n_eggs, seed=seed)
            for seed in driver.window_seeds(spec)
        ]
        assert sum(windows) > 0, "the fixture must clip"
        assert driver.clipped_seconds(spec) == sum(windows)


def _write_run(records: Path, *, grid: tuple[float, ...], n: int, commit: str = "abc1234") -> None:
    for task in driver.tasks(n, len(grid)):
        record = driver.run_task(
            task, geometry=TINY, grid=grid, n_replicates=n, git_head=commit, seed=SEED
        )
        records.mkdir(exist_ok=True)
        (records / f"{task.name}.json").write_text(json.dumps(record))


class TestAgainstTheCurveRunner:
    def test_u_reproduces_run_bracket_curve(self, tmp_path: Path) -> None:
        """Oracle: the runner the uniform curve was measured with, at the same seed and geometry,
        and in its form: through iisignature, as every curve measured before amendment 2026-12-10
        (sixth entry) was, and as this dated measurement's driver still computes. U is the control
        only if it is that curve."""
        _write_run(tmp_path, grid=TINY_GRID, n=3)
        doc = driver.compose(tmp_path, geometry=TINY, grid=TINY_GRID, n_replicates=3, seed=SEED)
        curve = run_bracket_curve(
            c_phi=driver.C_PHI,
            grid=TINY_GRID,
            feature_form=FEATURE_FORM_IISIGNATURE,
            n_replicates=3,
            m_events=TINY.m_events,
            n_baseline_per_event=TINY.n_baseline_per_event,
            T_seconds=TINY.T_seconds,
            n_eggs=TINY.n_eggs,
            depth=TINY.depth,
            B=TINY.B,
            seed=SEED,
            sub_window_tau=TINY.sub_window_tau,
        )
        for ours, theirs in zip(doc["arms"]["U"]["points"], curve.points, strict=True):
            assert ours == asdict(theirs)
        assert doc["arms"]["U"]["test_a_crossing"]["rho_star"] == curve.rho_star
        assert doc["arms"]["U"]["phase5_crossing"]["rho_star"] == curve.phase5_rho_star

    def test_a_burst_arm_reaches_the_statistic(self) -> None:
        """Oracle: the injection. An arm the replicate never read would equal U at every seed."""
        task = driver.BurstTask("L", 0, 0, 1)
        record = driver.run_task(
            task, geometry=TINY, grid=TINY_GRID, n_replicates=1, git_head="abc1234", seed=SEED
        )
        control = driver.run_task(
            replace(task, arm="U"),
            geometry=TINY,
            grid=TINY_GRID,
            n_replicates=1,
            git_head="abc1234",
            seed=SEED,
        )
        assert record["outcomes"] != control["outcomes"], "the arm must reach the statistic"
        assert record["clipped_seconds"] is None


def _hand_record(
    task: Any,
    grid: tuple[float, ...],
    n: int,
    reject: dict[tuple[str, int], int],
    reject_p5: dict[tuple[str, int], int],
    commit: str,
) -> dict[str, Any]:
    """A block whose first ``reject[arm, point]`` replicates reject on Test A, and whose first
    ``reject_p5[arm, point]`` reject on Phase 5, so the two tests cannot be read for each other."""
    rows = []
    for r in range(task.first, task.first + task.count):
        p = 0.01 if r < reject[task.arm, task.point] else 0.5
        p5 = 0.01 if r < reject_p5[task.arm, task.point] else 0.5
        rows.append(
            asdict(
                ReplicateOutcome(
                    test_a_p=p,
                    test_a_mmd=1.0,
                    level_mmds=(0.2, 0.2, 0.2, 0.2, 0.2),
                    p5_joint_p=p5,
                    p5_joint_mmd=1.0,
                    p5_summary_ps=(p5, p5, p5),
                )
            )
        )
    return {
        "task": asdict(task),
        "design": driver.design_record(driver.REGISTERED, grid, n, seed=SEED),
        "rho": grid[task.point],
        "outcomes": rows,
        "clipped_seconds": [2] * task.count if task.arm == "F" else None,
        "provenance": {"git_head": commit},
    }


GRID = (1.0e-4, 1.0e-3, 1.0e-2)
N = 40
#: U crosses in the second interval; L is earlier, M never, F is flat at the top.
REJECT = {
    **{("U", i): k for i, k in enumerate((8, 28, 36))},
    **{("L", i): k for i, k in enumerate((12, 36, 40))},
    **{("M", i): k for i, k in enumerate((0, 8, 16))},
    **{("S", i): k for i, k in enumerate((8, 28, 36))},
    **{("F", i): k for i, k in enumerate((36, 36, 36))},
}
#: Phase 5's own curves: U crosses 2/3 of the way up its last decade, L 1/5.
REJECT_P5 = {
    **{("U", i): k for i, k in enumerate((4, 24, 36))},
    **{("L", i): k for i, k in enumerate((10, 30, 40))},
    **{("M", i): k for i, k in enumerate((0, 4, 8))},
    **{("S", i): k for i, k in enumerate((4, 24, 36))},
    **{("F", i): k for i, k in enumerate((30, 30, 30))},
}


def _hand_run(records: Path, **overrides: Any) -> None:
    records.mkdir(exist_ok=True)
    for task in driver.tasks(N, len(GRID)):
        record = _hand_record(task, GRID, N, REJECT, REJECT_P5, "abc1234")
        (records / f"{task.name}.json").write_text(json.dumps({**record, **overrides}))


def _compose(records: Path) -> dict[str, Any]:
    result: dict[str, Any] = driver.compose(records, grid=GRID, n_replicates=N, seed=SEED)
    return result


class TestTheReading:
    def test_power_and_its_wilson_interval(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        point = _compose(tmp_path)["arms"]["U"]["points"][1]
        assert point["test_a_power"] == 28 / 40
        assert point["test_a_power_ci"] == pytest.approx(wilson_ci(28, 40))
        assert point["phase5_joint_power"] == 24 / 40

    def test_the_crossing_is_the_registered_rule(self, tmp_path: Path) -> None:
        """Oracle: the rule worked by hand. U goes 0.7 to 0.9 over 1e-3 to 1e-2, so 0.8 is halfway
        in log₁₀ρ."""
        _hand_run(tmp_path)
        crossing = _compose(tmp_path)["arms"]["U"]["test_a_crossing"]
        assert crossing["rho_star"] == pytest.approx(10.0**-2.5)
        assert crossing["at_grid_floor"] is False
        assert crossing["ratio_to_uniform"] == 1.0

    def test_each_arm_stands_beside_u_as_a_ratio(self, tmp_path: Path) -> None:
        """Oracle: L goes 0.3 to 0.9 over 1e-4 to 1e-3, so its crossing is 5/6 of a decade up."""
        _hand_run(tmp_path)
        arms = _compose(tmp_path)["arms"]
        expected = 10.0 ** (-4.0 + 5.0 / 6.0)
        assert arms["L"]["test_a_crossing"]["rho_star"] == pytest.approx(expected)
        assert arms["L"]["test_a_crossing"]["ratio_to_uniform"] == pytest.approx(
            expected / 10.0**-2.5
        )

    def test_phase_5_has_its_own_crossing(self, tmp_path: Path) -> None:
        """Oracle: worked by hand. U goes 0.6 to 0.9 over its last decade, L 0.75 to 1.0."""
        _hand_run(tmp_path)
        arms = _compose(tmp_path)["arms"]
        uniform, burst = 10.0 ** (-3.0 + 2.0 / 3.0), 10.0 ** (-3.0 + 0.2)
        assert arms["U"]["phase5_crossing"]["rho_star"] == pytest.approx(uniform)
        assert arms["L"]["phase5_crossing"]["rho_star"] == pytest.approx(burst)
        assert arms["L"]["phase5_crossing"]["ratio_to_uniform"] == pytest.approx(burst / uniform)

    def test_a_curve_that_never_reaches_it_says_so(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        crossing = _compose(tmp_path)["arms"]["M"]["test_a_crossing"]
        assert crossing["rho_star"] is None
        assert crossing["ratio_to_uniform"] is None

    def test_a_curve_above_the_target_at_its_first_point_is_flagged(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        crossing = _compose(tmp_path)["arms"]["F"]["test_a_crossing"]
        assert crossing["rho_star"] == GRID[0]
        assert crossing["at_grid_floor"] is True

    def test_the_band_is_the_rule_on_the_wilson_bounds(self, tmp_path: Path) -> None:
        """Oracle: the design. The upper bounds' curve crosses first, the lower bounds' last."""
        _hand_run(tmp_path)
        arms = _compose(tmp_path)["arms"]
        bounds = [wilson_ci(k, N) for k in (12, 36, 40)]
        lower = [b[0] for b in bounds]
        upper = [b[1] for b in bounds]
        band = arms["L"]["test_a_crossing"]["pointwise_band"]
        assert band == [
            interpolate_crossing(GRID, upper, target=0.80)[0],
            interpolate_crossing(GRID, lower, target=0.80)[0],
        ]
        assert band[0] < band[1], "upper bounds cross first"

    def test_phase_5_s_band_reads_phase_5_s_bounds(self, tmp_path: Path) -> None:
        """Oracle: the same rule on its own intervals; L's reach the target from 30 of 40 up."""
        _hand_run(tmp_path)
        band = _compose(tmp_path)["arms"]["L"]["phase5_crossing"]["pointwise_band"]
        bounds = [wilson_ci(k, N) for k in (10, 30, 40)]
        assert band == [
            interpolate_crossing(GRID, [b[1] for b in bounds], target=0.80)[0],
            interpolate_crossing(GRID, [b[0] for b in bounds], target=0.80)[0],
        ]

    def test_a_band_end_the_bounds_never_reach_says_so(self, tmp_path: Path) -> None:
        """Oracle: U's lower bound tops out at wilson_ci(36, 40)[0] = 0.77, below the target."""
        _hand_run(tmp_path)
        assert _compose(tmp_path)["arms"]["U"]["test_a_crossing"]["pointwise_band"][1] is None

    def test_a_burst_s_difference_is_paired(self, tmp_path: Path) -> None:
        """Oracle: the fixture's rejections nest, so at the first point U's 8 lie inside L's 12: 4
        discordant draws, all one way. The paired variance is [4/40 − (4/40)²]/40."""
        _hand_run(tmp_path)
        difference = _compose(tmp_path)["arms"]["L"]["points"][0]["difference_from_uniform"]
        entry = difference["test_a"]
        assert entry["paired"] is True
        assert entry["difference"] == pytest.approx(4 / 40)
        assert entry["se"] == pytest.approx(math.sqrt((4 / 40 - (4 / 40) ** 2) / 40))
        assert difference["phase5"]["difference"] == pytest.approx(6 / 40)
        assert difference["phase5"]["se"] == pytest.approx(math.sqrt((6 / 40 - (6 / 40) ** 2) / 40))

    def test_f_s_difference_is_not_paired(self, tmp_path: Path) -> None:
        """Oracle: the design, "F is compared with U unpaired"."""
        _hand_run(tmp_path)
        entry = _compose(tmp_path)["arms"]["F"]["points"][0]["difference_from_uniform"]["phase5"]
        assert entry["paired"] is False
        assert entry["difference"] == pytest.approx(30 / 40 - 4 / 40)
        expected = math.sqrt((0.75 * 0.25 + 0.1 * 0.9) / 40)
        assert entry["se"] == pytest.approx(expected)

    def test_u_has_no_difference_from_itself(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        assert "difference_from_uniform" not in _compose(tmp_path)["arms"]["U"]["points"][0]

    def test_only_f_reports_clipped_seconds(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        arms = _compose(tmp_path)["arms"]
        assert arms["F"]["points"][2]["clipped_seconds"] == 2 * N
        assert "clipped_seconds" not in arms["L"]["points"][2]

    def test_the_monotone_flag_reads_the_step_down(self, tmp_path: Path) -> None:
        """Oracle: the registered rule at n = 40. A step of a quarter is past any allowance."""
        test_a, phase5 = dict(REJECT), dict(REJECT_P5)
        test_a["S", 1] = 0
        phase5["M", 1] = 0
        phase5["M", 0] = 8
        for task in driver.tasks(N, len(GRID)):
            (tmp_path / f"{task.name}.json").write_text(
                json.dumps(_hand_record(task, GRID, N, test_a, phase5, "abc1234"))
            )
        arms = _compose(tmp_path)["arms"]
        assert arms["U"]["test_a_monotonic"] is True
        assert arms["U"]["phase5_monotonic"] is True
        assert arms["S"]["test_a_monotonic"] is False
        assert arms["S"]["phase5_monotonic"] is True
        assert arms["M"]["test_a_monotonic"] is True
        assert arms["M"]["phase5_monotonic"] is False


class TestRefusals:
    def test_a_missing_task(self, tmp_path: Path) -> None:
        _hand_run(tmp_path)
        next(tmp_path.glob("L_*.json")).unlink()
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
            {"task": {"arm": "U", "point": 0, "first": 0, "count": 1}},
            {"outcomes": []},
            {"outcomes": None},
        ],
        ids=["other-design", "other-task", "short", "none"],
    )
    def test_a_record_that_is_not_its_task(self, tmp_path: Path, edit: dict[str, Any]) -> None:
        """Read directly: past this check a short block fails later, for another reason."""
        _hand_run(tmp_path)
        path = next(tmp_path.glob("L_*.json"))
        path.write_text(json.dumps({**json.loads(path.read_text()), **edit}))
        with pytest.raises(ValueError):
            driver.read_records(
                tmp_path, geometry=driver.REGISTERED, grid=GRID, n_replicates=N, seed=SEED
            )

    def test_a_pilot_s_records_do_not_compose_as_the_run(self, tmp_path: Path) -> None:
        """Oracle: the driver's rule. 5-replicate records are a timing, not a measurement."""
        _hand_run(tmp_path)
        with pytest.raises(ValueError):
            driver.compose(tmp_path, grid=GRID, n_replicates=N - 1, seed=SEED)

    @pytest.mark.parametrize("second", ["def5678", None])
    def test_records_of_more_than_one_commit(self, tmp_path: Path, second: str | None) -> None:
        _hand_run(tmp_path)
        path = next(tmp_path.glob("L_*.json"))
        path.write_text(
            json.dumps({**json.loads(path.read_text()), "provenance": {"git_head": second}})
        )
        with pytest.raises(ValueError):
            _compose(tmp_path)

    def test_records_naming_no_commit(self, tmp_path: Path) -> None:
        _hand_run(tmp_path, provenance={"git_head": None})
        with pytest.raises(ValueError):
            _compose(tmp_path)


class TestTheCommandLine:
    def _main(self, monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
        monkeypatch.setattr(sys, "argv", ["study1_burst_power.py", *argv])
        result: int = driver.main()
        return result

    def test_plan_prints_the_table(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert self._main(monkeypatch, "plan", "--replicates", "5") == 0
        lines = capsys.readouterr().out.strip().splitlines()
        assert lines[-1] == "55 tasks"
        assert lines[0] == "0 U_00_00000 5"

    def test_a_recorded_task_is_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the PBS header. A failed pack is resubmitted as is, so a task already recorded
        must not run again, nor refuse."""
        (tmp_path / "U_00_00000.json").write_text("{}")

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
        argv = ("task", "--index", "2200", "--out", str(tmp_path), "--replicates", "800")
        with pytest.raises(SystemExit) as refused:
            self._main(monkeypatch, *argv)
        assert str(refused.value).startswith("refused")
        argv = ("task", "--index", "2199", "--out", str(tmp_path), "--replicates", "800")
        assert self._main(monkeypatch, *argv) == 0
        assert seen["git_head"] == seen["unmoved"] == "abc1234"
        assert seen["task"].name == "F_10_00780"
        assert (tmp_path / "F_10_00780.json").exists()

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
        out = tmp_path / "burst_power.json"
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
