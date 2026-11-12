"""The share-tolerance measurement's driver: its windows, its arms and its rule.

The design is ``docs/preregistration_design_notes.md`` 2026-11-12. A thinned window's oracle is
the share of complete sub-paths the design states for it, read by the production flags. An arm's
oracle is the design's sentence for it, checked on the arrays Test A is handed. The rule is checked
against hand-built tables, one cell of the rule at a time.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.paths.features import window_feature

_PATH = Path(__file__).parents[3] / "scripts" / "study1_share_tolerance.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_share_tolerance", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


st = _load()

#: Small enough to run in a second: 12 sub-windows of 15 s, so the blocks are 1, 3 and 6 of 12.
TINY = st.Geometry(m_events=20, n_baseline_per_event=2, T_seconds=180, n_eggs=4, depth=4, B=20)


class TestTheArms:
    def test_the_design_s_nine(self) -> None:
        arms = {arm.name: arm for arm in st.arms()}
        assert len(arms) == 9
        assert (arms["reference"].block, arms["reference"].events, arms["reference"].baselines) == (
            0,
            0.0,
            0.0,
        )
        for block in (1, 3, 6):
            events, baselines = (
                arms[f"events thinned {block}/60"],
                arms[f"baselines thinned {block}/60"],
            )
            assert (events.block, events.events, events.baselines) == (block, 1.0, 0.0)
            assert (baselines.block, baselines.events, baselines.baselines) == (block, 0.0, 1.0)
        for share, name in (
            (0.05, "5% of events thinned 6/60"),
            (0.20, "20% of events thinned 6/60"),
        ):
            assert (arms[name].block, arms[name].events, arms[name].baselines) == (6, share, 0.0)

    def test_the_four_statistics(self) -> None:
        assert st.statistics() == ("linear/tau3", "linear/tau15", "rbf/tau3", "rbf/tau15")


class TestAThinnedWindow:
    """A block of b sub-windows of 15 s leaves the share 1 − b/60 at both scales, exactly."""

    @pytest.mark.parametrize("first", [0, 7, 54])
    @pytest.mark.parametrize("block", [0, 1, 3, 6])
    def test_its_share_of_complete_sub_paths_is_the_arm_s(self, block: int, first: int) -> None:
        x = np.random.default_rng(1).binomial(200, 0.5, size=(900, 5)).astype(np.float32)
        window = st.thinned_window(x, block=block, first=first)
        assert st.shares(window) == ((60 - block) / 60, (60 - block) / 60)
        # Every egg is silent over the block and nowhere else.
        silent = ~window.valid_mask.any(axis=1)
        assert np.flatnonzero(silent).tolist() == list(range(15 * first, 15 * (first + block)))
        assert window.valid_mask[~silent].all()

    def test_the_blocks_are_nested(self) -> None:
        x = np.random.default_rng(2).binomial(200, 0.5, size=(900, 5)).astype(np.float32)
        gone = [
            set(np.flatnonzero(~st.thinned_window(x, block=b, first=20).valid_mask.any(axis=1)))
            for b in (1, 3, 6)
        ]
        assert gone[0] < gone[1] < gone[2]

    def test_the_trials_outside_the_block_are_the_window_s_own(self) -> None:
        x = np.random.default_rng(3).binomial(200, 0.5, size=(900, 5)).astype(np.float32)
        window = st.thinned_window(x, block=3, first=10)
        np.testing.assert_array_equal(window.trial_sums[window.valid_mask], x[window.valid_mask])
        assert np.isnan(window.trial_sums[~window.valid_mask]).all()


class TestTheDraws:
    def test_a_group_s_features_are_each_window_s_own_under_each_block(self) -> None:
        """Oracle: the design's draw, redone here: a window's trials, then where its blocks start."""
        seed = np.random.SeedSequence(5)
        features = st.group_features(seed, 3, geometry=TINY)
        assert set(features) == {(b, tau) for b in (0, 1, 3, 6) for tau in (3, 15)}
        for i, child in enumerate(np.random.SeedSequence(5).spawn(3)):
            rng = np.random.default_rng(child)
            x = rng.binomial(200, 0.5, size=(180, 4)).astype(np.float32)
            first = int(rng.integers(0, 12 - 6 + 1))
            for block in (0, 3):
                window = st.thinned_window(x, block=block, first=first)
                for tau in (3, 15):
                    np.testing.assert_array_equal(
                        features[block, tau][i], window_feature(window, tau=tau, depth=4)
                    )
        # Thinning changes the feature; a group whose arms were all the whole window would not.
        assert not np.array_equal(features[0, 15], features[6, 15])

    def test_a_window_too_short_for_the_blocks_is_refused(self) -> None:
        short = st.Geometry(m_events=2, n_baseline_per_event=1, T_seconds=90, n_eggs=3, depth=4)
        with pytest.raises(ValueError):
            st.group_features(np.random.SeedSequence(0), 2, geometry=short)


class TestAReplicate:
    @staticmethod
    def _spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
        calls: list[dict[str, Any]] = []

        def test_a(x: Any, y: Any, **kwargs: Any) -> Any:
            calls.append({"x": np.array(x), "y": np.array(y), **kwargs})
            return SimpleNamespace(p_value=0.5)

        monkeypatch.setattr(st, "run_test_a_on_features", test_a)
        return calls

    def test_each_arm_hands_test_a_the_design_s_windows(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = self._spy(monkeypatch)
        row = st.run_replicate(4, geometry=TINY, seed=11)
        ev_seq, bl_seq, _ = np.random.SeedSequence(11, spawn_key=(4,)).spawn(3)
        events = st.group_features(ev_seq, 20, geometry=TINY)
        baselines = st.group_features(bl_seq, 40, geometry=TINY)
        by_cell = {}
        order = [
            (arm, kernel, tau)
            for arm in st.arms()
            for kernel in ("linear", "rbf")
            for tau in (3, 15)
        ]
        assert len(calls) == len(order) == 36
        for (arm, kernel, tau), call in zip(order, calls, strict=True):
            assert (call["kernel"], call["depth"], call["c_phi"], call["B"]) == (kernel, 4, 0.5, 20)
            by_cell[arm.name, kernel, tau] = call
        for tau in (3, 15):
            ref = by_cell["reference", "linear", tau]
            np.testing.assert_array_equal(ref["x"], events[0, tau])
            np.testing.assert_array_equal(ref["y"], baselines[0, tau])
            thin_events = by_cell["events thinned 3/60", "rbf", tau]
            np.testing.assert_array_equal(thin_events["x"], events[3, tau])
            np.testing.assert_array_equal(thin_events["y"], baselines[0, tau])
            thin_baselines = by_cell["baselines thinned 6/60", "linear", tau]
            np.testing.assert_array_equal(thin_baselines["x"], events[0, tau])
            np.testing.assert_array_equal(thin_baselines["y"], baselines[6, tau])
            # 5% of 20 events is the first one; 20% is the first four.
            for name, n_thin in (
                ("5% of events thinned 6/60", 1),
                ("20% of events thinned 6/60", 4),
            ):
                some = by_cell[name, "linear", tau]
                np.testing.assert_array_equal(some["x"][:n_thin], events[6, tau][:n_thin])
                np.testing.assert_array_equal(some["x"][n_thin:], events[0, tau][n_thin:])
                np.testing.assert_array_equal(some["y"], baselines[0, tau])
        # One permutation seed for every arm, so two arms differ by their windows alone.
        assert len({call["seed"] for call in calls}) == 1
        assert set(row["p"]) == {arm.name for arm in st.arms()}
        assert set(row["p"]["reference"]) == set(st.statistics())

    def test_it_is_its_seed_and_its_index(self) -> None:
        a = st.run_replicate(0, geometry=TINY, seed=3)["p"]
        assert a == st.run_replicate(0, geometry=TINY, seed=3)["p"]
        assert a != st.run_replicate(1, geometry=TINY, seed=3)["p"]
        assert all(0 < p <= 1 for cells in a.values() for p in cells.values())


def _table(**rates: float) -> dict[str, dict[str, dict[str, Any]]]:
    """Every cell at 0.05, but the arms named, whose ``rbf/tau15`` cell takes the rate given."""
    table = {arm.name: {s: {"p_below_0_05": 0.05} for s in st.statistics()} for arm in st.arms()}
    for key, rate in rates.items():
        group, block = key.split("_")
        name = "reference" if group == "reference" else f"{group} thinned {block}/60"
        table[name]["rbf/tau15"]["p_below_0_05"] = rate
    return table


class TestTheRule:
    """Design note 2026-11-12: hold at 0.08; the bound; ±0.10 at 6/60, ±0.05 at 3/60, else the owner."""

    def test_every_block_holding_gives_a_tenth(self) -> None:
        rule = st.apply_rule(_table())
        assert (rule["bound_block"], rule["tolerance"]) == (6, "±0.10")
        assert rule["reference_holds"] and all(rule["holds_at_block"].values())

    def test_the_hold_is_closed_at_0_08(self) -> None:
        assert st.apply_rule(_table(events_6=0.08))["bound_block"] == 6
        assert st.apply_rule(_table(events_6=0.085))["bound_block"] == 3

    @pytest.mark.parametrize("group", ["events", "baselines"])
    def test_one_statistic_failing_in_one_direction_fails_the_block(self, group: str) -> None:
        rule = st.apply_rule(_table(**{f"{group}_6": 0.3}))
        assert (rule["bound_block"], rule["tolerance"]) == (3, "±0.05")
        assert rule["holds_at_block"] == {"1": True, "3": True, "6": False}

    def test_a_bound_under_a_twentieth_goes_to_the_owner(self) -> None:
        one = st.apply_rule(_table(events_3=0.3, events_6=0.9))
        none = st.apply_rule(_table(baselines_1=0.3, events_3=0.5, events_6=0.9))
        assert (one["bound_block"], none["bound_block"]) == (1, 0)
        for rule in (one, none):
            assert rule["tolerance"] not in ("±0.10", "±0.05") and "owner" in rule["tolerance"]

    def test_a_block_holds_only_if_every_smaller_one_does(self) -> None:
        rule = st.apply_rule(_table(events_1=0.3))
        assert rule["holds_at_block"] == {"1": False, "3": True, "6": True}
        assert rule["bound_block"] == 0

    def test_the_prevalence_arms_are_read_beside_it(self) -> None:
        table = _table(events_6=0.9)
        table["20% of events thinned 6/60"]["linear/tau15"]["p_below_0_05"] = 0.2
        rule = st.apply_rule(table)
        assert rule["prevalence_holds"] == {"5%": True, "20%": False}
        assert not st.apply_rule(_table(reference_0=0.2))["reference_holds"]


def _write_set(records: Path, n: int, *, commit: str = "abc1234") -> None:
    """Write ``n`` records: every p is 0.5, but replicate 0's, which is 0.01 in every cell."""
    records.mkdir(parents=True, exist_ok=True)
    for r in range(n):
        p = {arm.name: dict.fromkeys(st.statistics(), 0.01 if r == 0 else 0.5) for arm in st.arms()}
        doc = {
            "design": st.design_record(st.REGISTERED, n),
            "replicate": {"r": r, "p": p, "seconds": 2.0},
            "provenance": {"git_head": commit},
        }
        (records / f"{st.record_name(r)}.json").write_text(json.dumps(doc))


class TestTheRecords:
    def test_a_complete_set_composes_to_its_rates(self, tmp_path: Path) -> None:
        _write_set(tmp_path, 20)
        doc = st.compose(tmp_path, n_replicates=20)
        cell = doc["rates"]["events thinned 6/60"]["rbf/tau15"]
        # One replicate of twenty is below 0.05, and none below 0.005.
        assert cell["p_below_0_05"] == 1 / 20
        assert cell["p_below_0_005"] == 0.0
        assert cell["wilson_95"][0] < 0.05 < cell["wilson_95"][1]
        assert doc["commit"] == "abc1234"
        assert doc["rule"]["tolerance"] == "±0.10"
        assert doc["seconds_per_replicate"] == 2.0

    @pytest.mark.parametrize("damage", ["missing", "stray", "design", "commit", "numbering"])
    def test_a_damaged_set_is_refused(self, tmp_path: Path, damage: str) -> None:
        _write_set(tmp_path, 5)
        first = tmp_path / "replicate_0000.json"
        doc = json.loads(first.read_text())
        if damage == "missing":
            first.unlink()
        elif damage == "stray":
            (tmp_path / "replicate_9999.json").write_text("{}")
        elif damage == "design":
            doc["design"]["seed"] += 1
        elif damage == "commit":
            doc["provenance"]["git_head"] = "def5678"
        else:
            doc["replicate"]["r"] = 1
        if damage not in ("missing", "stray"):
            first.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            st.compose(tmp_path, n_replicates=5)

    def test_a_recorded_task_is_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "replicate_0000.json"
        path.write_text("kept")
        monkeypatch.setattr(sys, "argv", ["x", "task", "--index", "0", "--out", str(tmp_path)])
        assert st.main() == 0
        assert path.read_text() == "kept"
        assert "skipped" in capsys.readouterr().out
