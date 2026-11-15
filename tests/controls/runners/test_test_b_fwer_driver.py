"""The Test-B family-wise measurement's driver: its procedures, its arms and its rule.

The design is ``docs/preregistration_design_notes.md`` 2026-11-12. Raw maxT's oracle is production
Test B's zone p, Bonferroni's its unadjusted p's, Test A's production Test A, all on the same
features and the same seed. minP's oracle is its definition counted by explicit loops on a small
pass. Standardised maxT is checked by the property that separates it from raw maxT: a level whose
scale is large and which carries nothing does not set its maximum. The rule is checked on
hand-built tables, one clause at a time.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners.event_set_calibration import fast_linear_level_permutation_test
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.signature import LOCKED_PHI_C_GRID, _level_offsets
from gcpsig.supervised.test_a import run_test_a_on_features
from gcpsig.supervised.test_b import run_test_b_on_features

_PATH = Path(__file__).parents[3] / "scripts" / "study1_test_b_fwer.py"
_REASON = "unit test: the Test-B family-wise driver"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_test_b_fwer", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


fw = _load()

#: Small enough to run in seconds.
TINY = fw.Geometry(
    m_events=12, n_baseline_per_event=3, n_eggs=4, T_seconds=60, depth=4, tau=3, B=50, chunk_size=12
)


def _pass(seed: int | None) -> tuple[Any, Any, Any]:
    rng = np.random.default_rng(20_261_112)
    x = np.vstack(
        [
            subpath_expected_signature(1.15 * rng.standard_normal(60), tau=3, depth=5)
            for _ in range(12)
        ]
    )
    y = np.vstack(
        [subpath_expected_signature(rng.standard_normal(60), tau=3, depth=5) for _ in range(36)]
    )
    level = fast_linear_level_permutation_test(x, y, offsets=_level_offsets(4, 5), B=300, seed=seed)
    return x, y, level


def _no_near_tie(obs: Any, perm: Any, w: Any) -> None:
    o, pw = obs * w, perm * w
    assert np.min(np.abs(pw - o) / np.abs(o)) > 1e-6
    assert np.min(np.abs(pw.max(axis=1)[:, None] - o) / np.abs(o)) > 1e-6
    assert np.min(np.abs(pw.sum(axis=1) - o.sum()) / abs(o.sum())) > 1e-6


class TestTheProceduresAgainstProduction:
    """Raw maxT, Bonferroni and Test A read off the pass equal production's on the same draws."""

    @pytest.mark.parametrize(("c", "seed"), [(0.5, 7), (1.0, 7), (0.5, None)])
    def test_standardised_maxt_and_bonferroni_are_test_b_s(
        self, c: float, seed: int | None
    ) -> None:
        x, y, level = _pass(seed)
        obs, perm = level.level_observed, level.level_permuted
        _no_near_tie(obs, perm, fw.level_weights(c, 5))
        p = fw.procedure_p_values(obs, perm, c=c)
        # A weak effect, so no p sits at its floor and the readings a wrong reduction would take
        # differ: at c = 0.5 and seed 7 all five procedures read differently on this fixture.
        assert min(p.values()) > 1 / 301
        if (c, seed) == (0.5, 7):
            assert len(set(p.values())) == 5
        test_b = run_test_b_on_features(
            x,
            y,
            depth=5,
            T_seconds=60,
            c_phi=c,
            B=300,
            seed=seed,
            tau=3,
            exploratory_reason=_REASON,
        )
        # Test B's zone p has been standardised maxT since amendment 2026-11-13; the driver's
        # raw maxT is the reading it replaced, recomputed here from the unadjusted levels' maximum.
        assert p["std_maxT"] == test_b.max_statistic_p_value
        unadjusted = min(test_b.level_p_values_unadjusted.values())
        assert p["bonferroni"] == min(1.0, 5 * unadjusted)

    @pytest.mark.parametrize("c", [0.5, 1.0])
    def test_test_a_is_production_test_a(self, c: float) -> None:
        x, y, level = _pass(7)
        _no_near_tie(level.level_observed, level.level_permuted, fw.level_weights(c, 5))
        p = fw.procedure_p_values(level.level_observed, level.level_permuted, c=c)
        assert p["test_a"] != p["raw_maxT"], "the fixture must separate the sum from the maximum"
        test_a = run_test_a_on_features(
            x,
            y,
            depth=5,
            T_seconds=60,
            c_phi=c,
            kernel="linear",
            B=300,
            seed=7,
            exploratory_reason=_REASON,
        )
        assert p["test_a"] == test_a.p_value


class TestTheProceduresByDefinition:
    def test_minp_is_its_definition_counted_by_loops(self) -> None:
        rng = np.random.default_rng(3)
        n_perm, n_levels = 40, 3
        perm = rng.gamma(2.0, size=(n_perm, n_levels)) * np.array([1.0, 50.0, 0.2])
        obs = np.array([5.0, 70.0, 0.9])
        values = np.vstack([obs, perm])
        level_p = np.array(
            [
                [
                    sum(values[k, n] >= values[j, n] for k in range(n_perm + 1)) / (n_perm + 1)
                    for n in range(n_levels)
                ]
                for j in range(n_perm + 1)
            ]
        )
        minima = level_p.min(axis=1)
        expected = (1 + sum(minima[b] <= minima[0] for b in range(1, n_perm + 1))) / (n_perm + 1)
        assert fw.procedure_p_values(obs, perm, c=1.0)["minP"] == pytest.approx(expected, rel=0)

    def test_a_large_empty_level_sets_raw_maxt_and_not_standardised_maxt(self) -> None:
        """Lens 6's Case A: an effect at a small-scale level, beside a level 3,000 times wider that
        carries nothing. Raw maxT follows the wide level and misses; standardised maxT and minP
        put each level on its own null and find it."""
        rng = np.random.default_rng(11)
        n_perm = 400
        scale = np.array([1.0, 3000.0])
        perm = rng.standard_normal((n_perm, 2)) * scale
        obs = np.array([4.0, 0.0])  # four null SDs at level 1; nothing at level 2
        p = fw.procedure_p_values(obs, perm, c=1.0)
        assert p["raw_maxT"] > 0.3
        assert p["std_maxT"] < 0.02
        assert p["minP"] < 0.02

    def test_the_c_invariant_procedures_do_not_move_with_c(self) -> None:
        _, _, level = _pass(7)
        at_one = fw.procedure_p_values(level.level_observed, level.level_permuted, c=1.0)
        raws = set()
        for c in LOCKED_PHI_C_GRID:
            p = fw.procedure_p_values(level.level_observed, level.level_permuted, c=c)
            for name in fw.C_INVARIANT:
                assert abs(p[name] - at_one[name]) <= 1 / 301 + 1e-12
            raws.add(p["raw_maxT"])
        assert len(raws) > 1, "the fixture must show raw maxT moving with c"

    def test_a_permutation_tying_the_observed_counts_against_it(self) -> None:
        perm = np.ones((30, 4))
        p = fw.procedure_p_values(np.ones(4), perm + 0.0, c=0.5)
        assert {p[name] for name in ("raw_maxT", "minP", "bonferroni", "test_a")} == {1.0}


class TestTheArms:
    def test_the_design_note_s_five(self) -> None:
        arms = {arm.name: arm for arm in fw.arms()}
        assert list(arms) == ["null", "i", "ii", "iii", "v"]
        assert arms["null"].magnitude == 0.0
        assert (arms["i"].injection, arms["i"].magnitude) == ("mean_shift", 0.0009)
        assert (arms["ii"].injection, arms["ii"].magnitude) == ("inter_egg_correlation", 4.11e-4)
        assert arms["iii"].injection == "variance_inflation"
        assert arms["iii"].magnitude == pytest.approx(1.011919)
        assert arms["v"].injection == "sign_balanced"
        assert arms["v"].magnitude == pytest.approx(4.886e-3, rel=1e-3)

    def test_a_tiny_replicate_runs_and_reads_every_arm_at_every_c(self) -> None:
        row = fw.run_replicate(0, geometry=TINY)
        assert set(row["arms"]) == {"null", "i", "ii", "iii", "v"}
        for arm in row["arms"].values():
            assert set(arm["p"]) == {f"{c:g}" for c in LOCKED_PHI_C_GRID}
            for name in fw.C_INVARIANT:
                assert len({cell[name] for cell in arm["p"].values()}) == 1


def _cell(n_clean: int, clean: dict[str, int], null_rate: dict[str, float]) -> dict[str, Any]:
    cell: dict[str, Any] = {"n_clean_test_a": n_clean}
    for name in fw.PROCEDURES:
        cell[name] = {
            "p_below_0_005": 0.0,
            "p_below_0_05": null_rate.get(name, 0.05),
            "clean_given_clean_test_a": clean.get(name, n_clean),
        }
    return cell


def _table(
    worst: dict[str, int], *, n: int = 40, null: dict[str, float] | None = None
) -> dict[str, dict[str, dict[str, Any]]]:
    """Every generator cell reads every procedure clean but one, (ii) at c = 3, given ``worst``."""
    table: dict[str, dict[str, dict[str, Any]]] = {"null": {}}
    for c in LOCKED_PHI_C_GRID:
        table["null"][f"{c:g}"] = _cell(0, {}, null or {})
    for arm, c in product(fw.GENERATOR_ARMS, LOCKED_PHI_C_GRID):
        clean = worst if (arm, c) == ("ii", 3.0) else {}
        table.setdefault(arm, {})[f"{c:g}"] = _cell(n, clean, {})
    return table


class TestTheRule:
    def test_the_highest_worst_cell_leads(self) -> None:
        reading = fw.apply_rule(
            _table({"raw_maxT": 5, "std_maxT": 30, "minP": 38, "bonferroni": 36})
        )
        assert reading["leader"] == "minP"
        assert reading["worst"]["raw_maxT"] == {
            "share": 5 / 40,
            "arm": "ii",
            "c": "3",
            "cells_read": 24,
        }
        assert reading["recommendation"] == "minP"

    def test_standardised_maxt_is_recommended_within_the_margin(self) -> None:
        reading = fw.apply_rule(
            _table({"raw_maxT": 5, "std_maxT": 37, "minP": 38, "bonferroni": 36})
        )
        assert (reading["leader"], reading["recommendation"]) == ("minP", "std_maxT")
        outside = fw.apply_rule(
            _table({"raw_maxT": 5, "std_maxT": 36, "minP": 38, "bonferroni": 36})
        )
        assert outside["recommendation"] == "minP"

    def test_a_procedure_over_the_null_bar_is_not_eligible(self) -> None:
        reading = fw.apply_rule(
            _table({"raw_maxT": 5, "std_maxT": 30, "minP": 38}, null={"minP": 0.085})
        )
        assert reading["eligible"]["minP"] is False
        assert reading["leader"] == "bonferroni"

    def test_raw_maxt_leading_keeps_it(self) -> None:
        reading = fw.apply_rule(
            _table({"raw_maxT": 40, "std_maxT": 30, "minP": 31, "bonferroni": 30})
        )
        assert reading["recommendation"] == "raw_maxT"

    def test_a_cell_with_too_few_clean_test_a_is_not_read(self) -> None:
        table = _table({"raw_maxT": 0, "std_maxT": 0, "minP": 0, "bonferroni": 0}, n=40)
        table["ii"]["3"]["n_clean_test_a"] = fw.MIN_CLEAN_A - 1
        reading = fw.apply_rule(table)
        assert reading["worst"]["raw_maxT"]["share"] == 1.0
        assert reading["worst"]["raw_maxT"]["cells_read"] == 23


class TestTheRecords:
    def _write(self, out: Path, r: int, *, commit: str = "abc", design: Any = None) -> None:
        doc = {
            "design": design if design is not None else fw.design_record(TINY, 2),
            "replicate": {"r": r},
            "provenance": {"git_head": commit},
        }
        (out / f"{fw.record_name(r)}.json").write_text(json.dumps(doc), encoding="utf-8")

    def test_a_complete_set_names_one_commit(self, tmp_path: Path) -> None:
        for r in range(2):
            self._write(tmp_path, r)
        rows, commit = fw.read_records(tmp_path, geometry=TINY, n_replicates=2)
        assert [row["r"] for row in rows] == [0, 1] and commit == "abc"

    @pytest.mark.parametrize("fault", ["missing", "stray", "design", "two commits"])
    def test_a_faulty_set_is_refused(self, tmp_path: Path, fault: str) -> None:
        self._write(tmp_path, 0)
        if fault != "missing":
            self._write(
                tmp_path,
                1,
                commit="def" if fault == "two commits" else "abc",
                design={"other": 1} if fault == "design" else None,
            )
        if fault == "stray":
            self._write(tmp_path, 7)
        with pytest.raises(ValueError):
            fw.read_records(tmp_path, geometry=TINY, n_replicates=2)
