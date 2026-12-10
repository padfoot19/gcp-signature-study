"""Amendment 2026-12-10 ([G-2])'s check driver (``scripts/study1_polynomial_feature_check.py``).

The check runs each in-memory harness's replicate in both forms and reads every verdict equal. Its
two instruments must fire, and its comparison must catch what it says it catches; those are what is
tested here. The harnesses' own agreement at their small test geometries is
``test_polynomial_feature_harnesses.py``.

**Oracles.**
- *The comparison*: records planted by hand, each with one known difference.
- *The summary*: rows planted by hand, a harness's 20, one property broken at a time.
- *The instruments*: a toy harness computing its features through the bridges, and one that ignores
  the form it is given; the first must be counted both ways and read equal, the second read as not
  instrumented. The features compared are counted by hand from the windows drawn.
- *The task table*: the amendment's 20 a harness, the XOR ablation's one task of 20 simulations.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import numpy as np
import pytest

from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.paths import polynomial_feature as poly
from gcpsig.paths.features import stack_window_features

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_polynomial_feature_check.py"


def _load() -> ModuleType:
    name = "study1_polynomial_feature_check"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


chk = _load()
II, P = poly.FEATURE_FORM_IISIGNATURE, poly.FEATURE_FORM_POLYNOMIAL


class TestTheComparison:
    BASE: ClassVar[dict[str, Any]] = {
        "rejects": True,
        "carrier": "keep",
        "count": 3,
        "statistic": 2.0e-4,
        "p_keep": 0.04,
        "level_p_values": [0.5, 0.01],
        "subsets": [["a", "b"]],
        "feature_form": "iisignature",
        "provenance": {"host": "x"},
    }

    def _with(self, **changes: Any) -> dict[str, Any]:
        out: dict[str, Any] = json.loads(json.dumps({**self.BASE, **changes}))
        return out

    def test_equal_records_have_no_unequal_leaf(self) -> None:
        c = chk.compare(self.BASE, self._with())
        assert c.unequal == [] and c.floats == 4 and c.floats_unequal == 0
        assert c.p_values == 3 and c.p_values_unequal == 0

    @pytest.mark.parametrize(
        ("change", "path"),
        [
            ({"rejects": False}, ".rejects"),
            ({"carrier": "flip"}, ".carrier"),
            ({"count": 4}, ".count"),
            ({"subsets": [["a", "c"]]}, ".subsets[0][1]"),
            ({"subsets": [["a", "b"], ["c"]]}, ".subsets"),
        ],
    )
    def test_a_verdict_count_or_subset_that_moved_is_unequal(
        self, change: dict[str, Any], path: str
    ) -> None:
        c = chk.compare(self.BASE, self._with(**change))
        assert [u["path"] for u in c.unequal] == [path]

    def test_a_key_only_one_record_has_is_unequal(self) -> None:
        other = self._with()
        del other["carrier"]
        assert [u["path"] for u in chk.compare(self.BASE, other).unequal] == [".carrier"]

    def test_a_statistic_that_moved_is_measured_not_unequal(self) -> None:
        c = chk.compare(self.BASE, self._with(statistic=2.0e-4 * (1 + 1e-12)))
        assert c.unequal == [] and c.floats_unequal == 1
        assert c.max_relative == pytest.approx(1e-12, rel=1e-3)
        assert c.max_relative_at == ".statistic"

    def test_a_p_that_moved_is_counted_with_both_values(self) -> None:
        c = chk.compare(self.BASE, self._with(level_p_values=[0.5, 0.02]))
        assert c.unequal == [] and c.p_values_unequal == 1
        assert c.p_unequal == [{"path": ".level_p_values[1]", "a": 0.01, "b": 0.02}]

    def test_the_form_and_provenance_are_not_compared(self) -> None:
        other = self._with(feature_form="polynomial", provenance={"host": "y"})
        assert chk.compare(self.BASE, other).unequal == []

    def test_a_bool_is_a_verdict_not_a_float_and_nan_strings_are_floats(self) -> None:
        assert chk.compare({"x": 1.0}, {"x": True}).unequal != []
        c = chk.compare({"x": "nan"}, {"x": "nan"})
        assert c.unequal == [] and c.floats == 1 and c.floats_unequal == 0


def _row(harness: str, replicate: int, **changes: Any) -> dict[str, Any]:
    record = {"rejects": True, "statistic": 1.0, "p": 0.02}
    other = {**record, **changes.pop("other", {})}
    row: dict[str, Any] = {
        "harness": harness,
        "replicate": replicate,
        "records": {II: record, P: other},
        "features": {"vectors": 5, "calls": 1, "by_depth": {}},
        "polynomial_run": {"polynomial_rows": 5, "iisignature_calls": 0},
        "wall_s_by_form": {II: 2.0, P: 1.0},
    }
    row.update(changes)
    return row


class TestTheSummary:
    NAME = "directional_cells"

    def _rows(self, n: int = 20, **broken: Any) -> list[dict[str, Any]]:
        rows = [_row(self.NAME, r) for r in range(n)]
        if broken:
            rows[7] = _row(self.NAME, 7, **broken)
        return rows

    def _read(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = chk.summarise(rows)["harnesses"][self.NAME]
        return out

    def test_twenty_equal_instrumented_replicates_read_equal(self) -> None:
        h = self._read(self._rows())
        assert (h["tasks"], h["complete"], h["instrumented"], h["verdicts_equal"]) == (
            20,
            True,
            True,
            True,
        )
        assert h["features"]["vectors"] == 100 and h["wall_s_by_form"][II]["total"] == 40.0

    def test_one_verdict_apart_is_not_equal(self) -> None:
        h = self._read(self._rows(other={"rejects": False}))
        assert h["verdicts_equal"] is False
        assert h["unequal_leaves"] == [{"replicate": 7, "path": ".rejects", "a": True, "b": False}]

    def test_nineteen_replicates_are_not_the_check(self) -> None:
        h = self._read(self._rows(19))
        assert (h["complete"], h["verdicts_equal"]) == (False, False)

    @pytest.mark.parametrize(
        "broken",
        [
            {"features": {"vectors": 0, "calls": 0, "by_depth": {}}},
            {"polynomial_run": {"polynomial_rows": 0, "iisignature_calls": 3}},
        ],
    )
    def test_a_harness_neither_form_reached_is_not_instrumented(
        self, broken: dict[str, Any]
    ) -> None:
        rows = [_row(self.NAME, r, **broken) for r in range(20)]
        h = self._read(rows)
        assert (h["instrumented"], h["verdicts_equal"]) == (False, False)

    def test_a_p_apart_is_reported_and_leaves_the_verdicts_equal(self) -> None:
        h = self._read(self._rows(other={"p": 0.03}))
        assert h["verdicts_equal"] is True
        assert (h["p_values"], h["p_values_unequal"]) == (20, 1)
        assert h["p_unequal"] == [{"replicate": 7, "path": ".p", "a": 0.02, "b": 0.03}]

    def test_the_check_passes_only_when_every_harness_does(self) -> None:
        rows = [_row(h.name, r) for h in chk.HARNESSES for r in range(h.replicates)]
        assert chk.summarise(rows)["every_harness_equal"] is True
        assert chk.summarise(rows[1:])["every_harness_equal"] is False


def test_the_table_is_twenty_replicates_a_harness_and_one_xor_task() -> None:
    table = chk.task_table()
    assert len(table) == 10 * 20 + 1
    for h in chk.HARNESSES:
        assert [r for name, r in table if name == h.name] == list(range(h.replicates))
    assert chk._BY_NAME["xor_ablation"].replicates == 1
    assert len({h.name for h in chk.HARNESSES}) == len(chk.SLOT) == 11
    assert set(chk.SLOT) == {h.name for h in chk.HARNESSES}
    assert len(set(chk.SLOT.values())) == 11


class TestTheInstrumentsFire:
    """Through ``run_one``: a toy harness drawing windows of two durations and computing their
    features through the window bridge in the form it is given."""

    SHAPES = ((60, 3), (300, 2))

    @staticmethod
    def _windows(r: int) -> list[Any]:
        out: list[Any] = []
        for i, (seconds, n) in enumerate(TestTheInstrumentsFire.SHAPES):
            sums = np.random.default_rng([r, i]).binomial(200, 0.5, (seconds, n, 6))
            out.extend(_windows_from_trial_sums(sums.astype(np.float32)))
        return out

    def _harness(self, *, honours_form: bool) -> Any:
        def run(r: int, form: str, inputs: Any) -> dict[str, Any]:
            windows = self._windows(r)
            features = poly.stack_features(
                windows, tau=3, depth=5, form=form if honours_form else II
            )
            return {"rejects": bool(features[0, 1] > 0), "statistic": float(features.sum())}

        return chk.Harness("toy", "§0 toy", run, replicates=1)

    def _run(self, monkeypatch: pytest.MonkeyPatch, *, honours_form: bool) -> dict[str, Any]:
        harness = self._harness(honours_form=honours_form)
        monkeypatch.setattr(chk, "_BY_NAME", {"toy": harness})
        monkeypatch.setattr(chk, "task_table", lambda: [("toy", 0)])
        row: dict[str, Any] = chk.run_one(0, None)
        return row

    def test_a_harness_reaching_the_form_is_compared_and_counted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        row = self._run(monkeypatch, honours_form=True)
        n = sum(k for _, k in self.SHAPES)
        assert row["features"]["vectors"] == n and row["features"]["calls"] == 1
        assert row["polynomial_run"] == {"polynomial_rows": n, "iisignature_calls": 0}
        worst = row["features"]["by_depth"]["5"]
        assert worst["compared"] == n * (4**6 - 4) // 3
        assert 0 < worst["term_scale_relative"] < 1e-11
        assert chk.compare(row["records"][II], row["records"][P]).unequal == []

    def test_a_harness_ignoring_the_form_is_read_as_not_instrumented(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        row = self._run(monkeypatch, honours_form=False)
        assert row["polynomial_run"]["polynomial_rows"] == 0
        assert row["polynomial_run"]["iisignature_calls"] > 0
        assert row["features"]["vectors"] == sum(k for _, k in self.SHAPES)

    def test_the_instruments_leave_the_bridges_as_they_were(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def bridges() -> tuple[Any, ...]:
            return tuple(
                vars(poly)[name]
                for name in (
                    "stack_window_features",
                    "window_feature",
                    "subpath_expected_signature",
                    "polynomial_features",
                )
            )

        before = bridges()
        self._run(monkeypatch, honours_form=True)
        assert bridges() == before
        assert before[0] is stack_window_features
