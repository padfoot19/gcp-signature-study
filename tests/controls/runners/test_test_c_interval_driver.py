"""The Test C interval measurement's driver: its draws, its candidates and its rule.

The replicate's oracle is the production floor stage: at the same seed and arm slot the driver must
draw what ``run_test_c_auc_floor`` draws and get its AUC, or the intervals measured are not Test C's.
DeLong's variance is checked against its structural components computed by brute force, and the
intervals and the rule against hand arithmetic. The design is
``docs/preregistration_design_notes.md`` 2026-11-09.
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

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.event_set_calibration import run_test_c_auc_floor
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE
from gcpsig.supervised.test_c import _summary_ci, nested_cv_out_of_fold

_PATH = Path(__file__).parents[3] / "scripts" / "study1_test_c_interval.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_test_c_interval", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tc = _load()

#: Small enough to run in seconds, with every fold of the 5 x 5 CV holding both classes.
TINY = tc.Geometry(m_events=10, n_baseline_per_event=2, T_seconds=30, n_eggs=4, depth=4)

#: t(0.975, 4), the two-sided 95 % critical value at 4 degrees of freedom (standard table value).
T_CRIT_4_DF = 2.776445


class TestTheReplicateIsTestC:
    @pytest.mark.parametrize("arm", ["effect", "null"])
    def test_it_draws_and_scores_as_the_floor_stage_does(self, arm: str) -> None:
        """Oracle: ``run_test_c_auc_floor`` at the same seed and slot. Its AUC is the fold mean.

        In the driver's form: through iisignature, as the measurement was made and as its draws
        (``_simulate_group``'s default) still compute; the floor stage's own default is the
        polynomial form since amendment 2026-12-10 (sixth entry) (s1-measure-pins)."""
        row = tc.run_replicate(
            tc.replicate_spec(arm, 0, geometry=TINY, seed=RNG_SEED), geometry=TINY
        )
        floor = run_test_c_auc_floor(
            rho=tc.ARMS[arm],
            c_phi=tc.C_PHI,
            n_replicates=1,
            m_events=TINY.m_events,
            n_baseline_per_event=TINY.n_baseline_per_event,
            T_seconds=TINY.T_seconds,
            n_eggs=TINY.n_eggs,
            depth=TINY.depth,
            seed=RNG_SEED,
            chunk_size=TINY.chunk_size,
            sub_window_tau=TINY.sub_window_tau,
            feature_form=FEATURE_FORM_IISIGNATURE,
        )
        assert float(np.mean(row["fold_aucs"])) == floor.aucs[0]
        assert len(row["fold_aucs"]) == TINY.n_outer_folds

    def test_the_arms_differ_only_in_the_event_group_s_rho(self) -> None:
        null, effect = (tc.replicate_spec(a, 3, geometry=TINY, seed=7) for a in ("null", "effect"))
        assert (null.rho, effect.rho) == (0.0, tc.RHO_STAR)
        assert replace(null, rho=effect.rho) == effect


class TestDeLong:
    def test_it_is_the_structural_components_computed_by_brute_force(self) -> None:
        """Oracle: DeLong et al. (1988)'s definition, by an explicit double loop, ties included."""
        rng = np.random.default_rng(3)
        labels = np.array([1] * 23 + [0] * 31)
        scores = np.round(rng.normal(size=labels.size) + 0.4 * labels, 1)  # rounding makes ties
        pos, neg = scores[labels == 1], scores[labels == 0]
        psi = np.array([[1.0 if x > y else 0.5 if x == y else 0.0 for y in neg] for x in pos])
        v10, v01 = psi.mean(axis=1), psi.mean(axis=0)
        expected = np.var(v10, ddof=1) / pos.size + np.var(v01, ddof=1) / neg.size
        auc, var = tc.delong_variance(labels, scores)
        assert auc == pytest.approx(roc_auc_score(labels, scores), abs=1e-12)
        assert var == pytest.approx(expected, rel=1e-12)

    @pytest.mark.parametrize(
        ("labels", "scores"),
        [
            (np.array([1, 0, 0]), np.array([0.1, 0.2, 0.3])),  # one positive
            (np.array([1, 1, 0, 0]), np.array([0.1, 0.2, 0.3])),
            (np.array([1, 2, 0, 0]), np.array([0.1, 0.2, 0.3, 0.4])),
        ],
    )
    def test_what_has_no_variance_is_refused(self, labels: Any, scores: Any) -> None:
        with pytest.raises(ValueError):
            tc.delong_variance(labels, scores)


class TestTheCandidates:
    FOLDS = np.array([[0.50, 0.52, 0.48, 0.55, 0.45]])

    def test_the_fold_intervals_by_hand(self) -> None:
        """Oracle: mean ± t·sd/√K, and the same with sd·√(1/K + 1/(K − 1)), from a table t."""
        mean = 0.5
        sd = math.sqrt(sum((v - mean) ** 2 for v in self.FOLDS[0]) / 4)
        got = tc.fold_intervals(self.FOLDS)
        naive = T_CRIT_4_DF * sd / math.sqrt(5)
        corrected = T_CRIT_4_DF * sd * math.sqrt(1 / 5 + 1 / 4)
        np.testing.assert_allclose(got["per_fold_t"][0], [mean - naive, mean + naive], atol=1e-6)
        np.testing.assert_allclose(
            got["nadeau_bengio"][0], [mean - corrected, mean + corrected], atol=1e-6
        )

    def test_the_per_fold_interval_is_test_c_s_own(self) -> None:
        """The measured interval must be the one Test C reports, clip apart."""
        _, (lo, hi) = _summary_ci(self.FOLDS[0])
        np.testing.assert_allclose(tc.fold_intervals(self.FOLDS)["per_fold_t"][0], [lo, hi])

    def test_the_shift_interval_by_hand(self) -> None:
        """Oracle: numpy's linear quantiles of 0.400, 0.401, ..., 0.600 are 0.405 and 0.595."""
        null = np.linspace(0.4, 0.6, 201)
        got = tc.perm_shift_interval(np.array([0.55]), null, leave_one_out=False)
        np.testing.assert_allclose(got[0], [0.55 - 0.095, 0.55 + 0.095], atol=1e-12)

    def test_the_shift_leaves_a_null_replicate_out_of_its_own_null(self) -> None:
        null = np.array([0.0, 0.5, 0.5, 0.5, 1.0])
        got = tc.perm_shift_interval(null, null, leave_one_out=True)
        lo_q, hi_q = np.quantile([0.5, 0.5, 0.5, 1.0], [0.025, 0.975])
        np.testing.assert_allclose(got[0], [0.0 - (hi_q - 0.5), 0.0 - (lo_q - 0.5)])

    def test_coverage_counts_each_side(self) -> None:
        intervals = np.array([[0.4, 0.6], [0.51, 0.7], [0.3, 0.49], [0.45, 0.55]])
        got = tc._coverage(intervals, np.full(4, 0.5))
        assert (got["coverage"], got["below"], got["above"]) == (0.5, 1, 1)
        assert got["wholly_above_0_5"] == 0.25
        assert got["median_half_width"] == pytest.approx(0.095)  # of 0.10, 0.095, 0.095, 0.05


def _table(**coverages: tuple[float, float, float]) -> dict[str, dict[str, Any]]:
    """Candidates with (null coverage, effect coverage, effect median half-width)."""
    return {
        name: {
            "null": {"coverage": null},
            "effect": {"coverage": effect, "median_half_width": width},
        }
        for name, (null, effect, width) in coverages.items()
    }


class TestTheRule:
    def test_nothing_in_the_band_leads_nothing(self) -> None:
        assert tc.apply_rule(_table(a=(0.90, 0.95, 0.01), b=(0.97, 0.95, 0.01)))["leader"] is None

    def test_the_band_is_closed(self) -> None:
        got = tc.apply_rule(_table(a=(0.94, 0.90, 0.01), b=(0.96, 0.80, 0.01), c=(0.939, 0.95, 0)))
        assert got["eligible"] == ["a", "b"]
        assert got["leader"] == "a"

    def test_the_effect_coverage_nearest_the_level_leads(self) -> None:
        got = tc.apply_rule(_table(a=(0.95, 0.90, 0.01), b=(0.95, 0.97, 0.03)))
        assert got["leader"] == "b"

    def test_a_tie_goes_to_the_narrower(self) -> None:
        got = tc.apply_rule(_table(a=(0.95, 0.947, 0.03), b=(0.95, 0.952, 0.02)))
        assert got["tied"] == ["a", "b"]
        assert got["leader"] == "b"


def _row(r: int, folds: list[float]) -> dict[str, Any]:
    return {
        "r": r,
        "fold_aucs": folds,
        "pooled_auc": float(np.mean(folds)),
        "delong_var": 4e-4,
        "seconds": 1.0,
    }


def _write_set(records: Path, n_per_arm: int, *, commit: str = "abc1234") -> None:
    records.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    for task in tc.tasks(n_per_arm):
        centre = 0.5 if task.arm == "null" else 0.56
        rows = [
            _row(r, list(np.round(centre + 0.02 * rng.standard_normal(5), 4)))
            for r in range(task.first, task.first + task.count)
        ]
        doc = {
            "task": asdict(task),
            "design": tc.design_record(tc.REGISTERED, n_per_arm),
            "replicates": rows,
            "provenance": {"git_head": commit},
        }
        (records / f"{task.name}.json").write_text(json.dumps(doc))


class TestTheTableAndTheRecords:
    def test_the_plan(self) -> None:
        table = tc.tasks(tc.N_PER_ARM)
        assert len(table) == 2 * tc.N_PER_ARM // tc.BLOCK == 200
        assert [t.arm for t in table[:1] + table[-1:]] == ["null", "effect"]
        assert table[-1].name == "effect_00990" and table[-1].count == tc.BLOCK

    def test_a_complete_set_composes(self, tmp_path: Path) -> None:
        _write_set(tmp_path, 25)
        doc = tc.compose(tmp_path, n_per_arm=25)
        assert set(doc["candidates"]) == set(tc.CANDIDATES)
        assert doc["commit"] == "abc1234"
        null = doc["candidates"]["per_fold_t"]["null"]
        assert 0 <= null["coverage"] <= 1 and null["below"] + null["above"] <= 25

    def test_under_the_effect_an_interval_is_read_against_the_arm_s_own_mean(
        self, tmp_path: Path
    ) -> None:
        """Oracle: the design's effect target, the estimator's mean over the other replicates. Every
        effect replicate here has the folds 0.54 to 0.58, mean 0.56, so each interval covers it and
        lies above 0.5: read against 0.5 the coverage would be 0. The pooled AUC is set apart, at
        0.6, so each candidate's own estimator is the one read."""
        _write_set(tmp_path, 25)
        for path in tmp_path.glob("effect_*.json"):
            doc = json.loads(path.read_text())
            doc["replicates"] = [
                _row(row["r"], [0.55, 0.57, 0.56, 0.54, 0.58]) | {"pooled_auc": 0.6}
                for row in doc["replicates"]
            ]
            path.write_text(json.dumps(doc))
        effect = tc.compose(tmp_path, n_per_arm=25)["candidates"]["per_fold_t"]["effect"]
        assert effect["coverage"] == 1.0
        assert effect["wholly_above_0_5"] == 1.0
        assert effect["estimate_mean"] == pytest.approx(0.56)
        # DeLong's interval is read against the pooled AUC's own mean, 0.6, which the fold
        # intervals do not cover.
        candidates = tc.compose(tmp_path, n_per_arm=25)["candidates"]
        assert candidates["delong_pooled"]["effect"]["estimate_mean"] == pytest.approx(0.6)
        assert candidates["delong_pooled"]["effect"]["coverage"] == 1.0

    @pytest.mark.parametrize("damage", ["missing", "stray", "design", "commit", "numbering"])
    def test_a_damaged_set_is_refused(self, tmp_path: Path, damage: str) -> None:
        _write_set(tmp_path, 25)
        first = tmp_path / "null_00000.json"
        doc = json.loads(first.read_text())
        if damage == "missing":
            first.unlink()
        elif damage == "stray":
            (tmp_path / "null_99999.json").write_text("{}")
        elif damage == "design":
            doc["design"]["seed"] += 1
            first.write_text(json.dumps(doc))
        elif damage == "commit":
            doc["provenance"]["git_head"] = "def5678"
            first.write_text(json.dumps(doc))
        else:
            doc["replicates"][0]["r"] = 1
            first.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            tc.compose(tmp_path, n_per_arm=25)

    def test_a_recorded_task_is_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "null_00000.json"
        path.write_text("kept")
        monkeypatch.setattr(sys, "argv", ["x", "task", "--index", "0", "--out", str(tmp_path)])
        assert tc.main() == 0
        assert path.read_text() == "kept"
        assert "skipped" in capsys.readouterr().out


def _write_tier2(
    records: Path,
    core: Path,
    *,
    n_replicates: int = 3,
    n_permutations: int = 200,
    commit: str = "abc1234",
    spread: float = 0.04,
) -> None:
    """Write a tier-2 set whose replicates are ``core``'s first effect replicates.

    Every replicate's permutation AUCs are evenly spaced over 0.5 ± ``spread``, in an order that
    mixes the two blocks.
    """
    records.mkdir(parents=True, exist_ok=True)
    perms = np.linspace(0.5 - spread, 0.5 + spread, n_permutations)
    perms = np.concatenate([perms[::2], perms[1::2]])
    for task in tc.tier2_tasks(n_replicates, n_permutations):
        block = json.loads(
            (core / f"effect_{task.replicate // tc.BLOCK * tc.BLOCK:05d}.json").read_text()
        )
        folds = block["replicates"][task.replicate % tc.BLOCK]["fold_aucs"]
        doc = {
            "task": asdict(task),
            "design": tc.tier2_design_record(tc.REGISTERED, n_replicates, n_permutations),
            "observed_fold_aucs": folds,
            "perm_aucs": list(perms[task.first : task.first + task.count]),
            "seconds_per_permutation": 1.0,
            "provenance": {"git_head": commit},
        }
        (records / f"{task.name}.json").write_text(json.dumps(doc))


class TestTier2:
    """The permutation shift on each replicate's own label permutations.

    ``docs/preregistration_design_notes.md`` 2026-11-12. Oracles: the core tier's own replicate
    for the redraw, the design's stated stream for a permutation, and hand arithmetic for the
    interval, the target and the reading.
    """

    def test_the_table_is_every_replicate_s_thousand_permutations_once(self) -> None:
        table = tc.tier2_tasks()
        assert len(table) == 1_000 == len({t.name for t in table})
        for r in (0, 99):
            blocks = [t for t in table if t.replicate == r]
            covered = [k for t in blocks for k in range(t.first, t.first + t.count)]
            assert covered == list(range(1_000))
        assert table[-1].name == "tier2_099_0900"

    def test_a_task_redraws_the_core_replicate_and_permutes_its_labels(self) -> None:
        task = tc.Tier2Task(replicate=1, first=3, count=2)
        record = tc.run_tier2_task(
            task, geometry=TINY, n_replicates=2, n_permutations=5, seed=RNG_SEED
        )
        spec = tc.replicate_spec("effect", 1, geometry=TINY, seed=RNG_SEED)
        # The redraw is the core tier's replicate: the same fold AUCs, to the bit.
        assert record["observed_fold_aucs"] == tc.run_replicate(spec, geometry=TINY)["fold_aucs"]
        # A permutation is the design's: its own stream, the counts kept, Test C's own fits.
        features, y, cv_seed = tc.replicate_draws(spec)
        expected = []
        for k in (3, 4):
            stream = np.random.SeedSequence(RNG_SEED, spawn_key=(2, 1, k))
            permuted = np.random.default_rng(stream).permutation(y)
            assert int(permuted.sum()) == TINY.m_events and not np.array_equal(permuted, y)
            folds = nested_cv_out_of_fold(features, permuted, seed=cv_seed)
            expected.append(float(np.mean([roc_auc_score(a, b) for a, b in folds])))
        assert record["perm_aucs"] == expected
        assert expected[0] != expected[1]
        assert record["design"]["n_permutations"] == 5 and record["task"] == asdict(task)

    def test_the_interval_the_target_and_the_stand_in_by_hand(self, tmp_path: Path) -> None:
        """Permutation AUCs evenly spaced over 0.5 ± 0.006: their 2.5% and 97.5% quantiles are
        0.5 ∓ 0.0057, so the interval is the AUC ± 0.0057. That is narrow enough for some of the
        ten replicates to miss the target, so the target read is the one checked."""
        _write_set(tmp_path / "core", 25)
        _write_tier2(tmp_path / "tier2", tmp_path / "core", n_replicates=10, spread=0.006)
        doc = tc.compose_tier2(
            tmp_path / "tier2", tmp_path / "core", n_per_arm=25, n_replicates=10, n_permutations=200
        )
        table = doc["tier2"]
        assert table["own_null"]["median_half_width"] == pytest.approx(0.0057)
        assert table["own_null_centre_less_0_5"] == pytest.approx(0.0, abs=1e-12)
        assert table["largest_fold_auc_difference_from_core"] == 0.0
        # The target is the mean of the core tier's other effect replicates, as in the core tier.
        core, _ = tc.read_records(tmp_path / "core", geometry=tc.REGISTERED, n_per_arm=25)
        means = np.array([np.mean(row["fold_aucs"]) for row in core["effect"]])
        off = [means[r] - (means.sum() - means[r]) / 24 for r in range(10)]
        inside = sum(abs(d) <= 0.0057 for d in off)
        assert 0 < inside < 10  # the case is live: against its own AUC every interval covers
        assert table["own_null"]["coverage"] == pytest.approx(inside / 10)
        # An interval wholly below its target is an AUC more than the half-width under it.
        assert table["own_null"]["below"] == sum(d < -0.0057 for d in off)
        assert table["own_null"]["above"] == sum(d > 0.0057 for d in off)
        # The stand-in beside it is the core tier's interval for the same replicates.
        null = np.array([np.mean(row["fold_aucs"]) for row in core["null"]])
        stand_in = tc.perm_shift_interval(means[:10], null, leave_one_out=False)
        assert table["stand_in"]["median_half_width"] == pytest.approx(
            float(np.median((stand_in[:, 1] - stand_in[:, 0]) / 2))
        )
        assert doc["commit"] == doc["core_commit"] == "abc1234"

    @pytest.mark.parametrize(("spread", "width_holds"), [(0.04, None), (0.2, False)])
    def test_the_reading_needs_the_width_within_a_tenth_of_the_stand_in_s(
        self, tmp_path: Path, spread: float, width_holds: bool | None
    ) -> None:
        _write_set(tmp_path / "core", 25)
        _write_tier2(tmp_path / "tier2", tmp_path / "core", spread=spread)
        table = tc.compose_tier2(
            tmp_path / "tier2", tmp_path / "core", n_per_arm=25, n_replicates=3, n_permutations=200
        )["tier2"]
        ratio = table["half_width_ratio"]["median"]
        reading = table["reading"]
        assert reading["width_holds"] == (0.90 <= ratio <= 1.10)
        lo, hi = table["own_null"]["wilson_95"]
        assert reading["coverage_holds"] == (lo <= 0.95 <= hi)
        assert reading["confirmed"] == (reading["width_holds"] and reading["coverage_holds"])
        if width_holds is not None:
            assert reading["width_holds"] is width_holds and not reading["confirmed"]

    @pytest.mark.parametrize(("shift", "refused"), [(1e-5, False), (0.01, True)])
    def test_a_redraw_that_is_not_the_core_replicate_is_refused(
        self, tmp_path: Path, shift: float, refused: bool
    ) -> None:
        """A changed order of two scores moves a fold AUC by about 10⁻⁵; another draw by 10⁻²."""
        _write_set(tmp_path / "core", 25)
        _write_tier2(tmp_path / "tier2", tmp_path / "core")
        for path in (tmp_path / "tier2").glob("tier2_001_*.json"):
            doc = json.loads(path.read_text())
            doc["observed_fold_aucs"][0] += shift
            path.write_text(json.dumps(doc))
        kwargs = {"n_per_arm": 25, "n_replicates": 3, "n_permutations": 200}
        if refused:
            with pytest.raises(ValueError):
                tc.compose_tier2(tmp_path / "tier2", tmp_path / "core", **kwargs)
        else:
            table = tc.compose_tier2(tmp_path / "tier2", tmp_path / "core", **kwargs)["tier2"]
            assert table["largest_fold_auc_difference_from_core"] == pytest.approx(shift)

    @pytest.mark.parametrize("damage", ["missing", "stray", "design", "commit", "count", "blocks"])
    def test_a_damaged_set_is_refused(self, tmp_path: Path, damage: str) -> None:
        _write_set(tmp_path / "core", 25)
        _write_tier2(tmp_path / "tier2", tmp_path / "core")
        # "blocks" damages a replicate's second block: its first is the core tier's replicate, so
        # only the blocks' agreement can refuse permutations run on another draw.
        first = (
            tmp_path
            / "tier2"
            / ("tier2_000_0100.json" if damage == "blocks" else "tier2_000_0000.json")
        )
        doc = json.loads(first.read_text())
        if damage == "missing":
            first.unlink()
        elif damage == "stray":
            (tmp_path / "tier2" / "tier2_999_0000.json").write_text("{}")
        elif damage == "design":
            doc["design"]["seed"] += 1
        elif damage == "commit":
            doc["provenance"]["git_head"] = "def5678"
        elif damage == "count":
            doc["perm_aucs"] = doc["perm_aucs"][:-1]
        else:
            doc["observed_fold_aucs"] = [0.5] * 5
        if damage not in ("missing", "stray"):
            first.write_text(json.dumps(doc))
        with pytest.raises(ValueError):
            tc.compose_tier2(
                tmp_path / "tier2",
                tmp_path / "core",
                n_per_arm=25,
                n_replicates=3,
                n_permutations=200,
            )

    def test_a_recorded_task_is_skipped(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "tier2_000_0000.json"
        path.write_text("kept")
        monkeypatch.setattr(
            sys, "argv", ["x", "tier2-task", "--index", "0", "--out", str(tmp_path)]
        )
        assert tc.main() == 0
        assert path.read_text() == "kept"
        assert "skipped" in capsys.readouterr().out
