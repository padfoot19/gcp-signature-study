"""The bootstrap floor's re-measurement harness (``scripts/study1_bootstrap_floor.py``).

Oracles:

- **The pre-merge code at ``f2ffaa8b``**, read from git and loaded as a module of its own: the local
  per-replicate form must be its ``event_bootstrap_statistics`` to the bit.
- **Production's own entry points**: the constant form's interval must be
  ``event_bootstrap_interval``'s wherever that function reports one.
- **The unbiased estimator on explicitly resampled rows** (``linear_mmd_squared`` of the rows
  ``default_rng(seed).integers(0, n, size=n)`` draws in turn) for the uncorrected form, and
  ``np.cov``'s trace at divisor n − 1, over n, for the one constant between it and production's.
- **The pre-registered geometry, as literals** (T = 900 s, N = 30 eggs, τ_s = 3, L = 5, §9's
  binomial null at ρ = 0) for the production-shaped features.
- **Amendment 2026-09-07, Decision 1**, read from ``docs/amendments.md`` itself, for the recorded
  rates and the floor its criterion gives on them.
- **Hand arithmetic** for the counts, and the Wilson interval's closed form at k = 0.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners.event_set_calibration import _simulate_group
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.bootstrap import event_bootstrap_interval, event_bootstrap_statistics
from gcpsig.paths.features import phi_weight
from gcpsig.paths.signature import LOCKED_PHI_C_GRID

_ROOT = Path(__file__).resolve().parents[2]
_PATH = _ROOT / "scripts" / "study1_bootstrap_floor.py"
_PRE_MERGE = "f2ffaa8b"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_bootstrap_floor", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


bf = _load()


def _pre_merge_module(tmp_path: Path) -> ModuleType:
    """``gcpsig.mmd.bootstrap`` as it stood at ``f2ffaa8b``, loaded under a name of its own."""
    done = subprocess.run(
        ["git", "-C", str(_ROOT), "show", f"{_PRE_MERGE}:src/gcpsig/mmd/bootstrap.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip(f"{_PRE_MERGE} is not in this checkout's history")
    path = tmp_path / "bootstrap_f2ffaa8b.py"
    path.write_text(done.stdout, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("bootstrap_f2ffaa8b", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sample(n: int, m: int, d: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """A null-like pair with a common offset, so the Gram's large mean term is exercised."""
    rng = np.random.default_rng(seed)
    return rng.standard_normal((n, d)) + 1.3, rng.standard_normal((m, d)) + 1.3


class TestThePerReplicateFormIsThePreMergeCode:
    @pytest.mark.parametrize(("n", "m", "d"), [(4, 40, 9), (7, 70, 30), (20, 200, 64)])
    def test_it_is_f2ffaa8b_to_the_bit(self, tmp_path: Path, n: int, m: int, d: int) -> None:
        """Odd n included: a bulk draw of the counts would differ from the per-replicate one there."""
        old = _pre_merge_module(tmp_path)
        x, y = _sample(n, m, d, seed=n)
        expected = old.event_bootstrap_statistics(x, y, n_boot=300, seed=11)
        _, per_replicate = bf.per_replicate_form(x, y, n_boot=300, seed=11)
        assert np.array_equal(per_replicate, expected)

    def test_the_oracle_is_not_today_s_code(self, tmp_path: Path) -> None:
        """The module read from git is the retired form: at n = 4 its replicates are not today's."""
        old = _pre_merge_module(tmp_path)
        x, y = _sample(4, 40, 9, seed=4)
        then = old.event_bootstrap_statistics(x, y, n_boot=300, seed=11)
        now = event_bootstrap_statistics(x, y, n_boot=300, seed=11)
        assert not np.allclose(then, now, rtol=1e-6, atol=0.0)


class TestTheConstantFormIsProductions:
    @pytest.mark.parametrize("n", [8, 12])
    def test_its_interval_is_event_bootstrap_interval_where_that_reports_one(self, n: int) -> None:
        x, y = _sample(n, 10 * n, 16, seed=n)
        read = bf.read_intervals(x, y, n_boot=500, seed=3)
        assert tuple(read["constant"]) == event_bootstrap_interval(x, y, n_boot=500, seed=3)

    @pytest.mark.parametrize("n", [4, 5, 20])
    def test_the_constant_between_it_and_the_uncorrected_is_the_samples_trace(self, n: int) -> None:
        """Oracle: ``tr(Σ̂_X)/n`` at divisor n − 1, by ``np.cov`` (the module docstring's constant)."""
        x, y = _sample(n, 10 * n, 16, seed=100 + n)
        read = bf.read_intervals(x, y, n_boot=200, seed=5)
        expected = float(np.trace(np.cov(x, rowvar=False, ddof=1))) / n
        assert read["shift"] == pytest.approx(expected, rel=1e-10)

    @pytest.mark.parametrize("n", [4, 7])
    def test_the_uncorrected_replicates_are_the_estimator_on_the_resampled_rows(
        self, n: int
    ) -> None:
        x, y = _sample(n, 10 * n, 12, seed=200 + n)
        uncorrected, _ = bf.per_replicate_form(x, y, n_boot=150, seed=9)
        draws = np.random.default_rng(9)
        expected = [
            float(linear_mmd_squared(x[draws.integers(0, n, size=n)], y)) for _ in range(150)
        ]
        np.testing.assert_allclose(uncorrected, expected, rtol=1e-9, atol=1e-12)


class TestTheResampleGuard:
    """The guard through the real entry point: a replicate whose production call drew other
    resamples is refused. Mirror: the unpatched replicate passes."""

    def test_production_on_other_resamples_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def shifted(x: Any, y: Any, *, n_boot: int, seed: int) -> np.ndarray:
            return np.asarray(event_bootstrap_statistics(x, y, n_boot=n_boot, seed=seed + 1))

        monkeypatch.setattr(bf, "event_bootstrap_statistics", shifted)
        with pytest.raises(bf.ResampleMismatchError):
            bf.replicate_record("gaussian", 4, 0, n_boot=200)

    def test_the_same_resamples_pass(self) -> None:
        record = bf.replicate_record("gaussian", 4, 0, n_boot=200)
        assert [r["c"] for r in record["readings"]] == [None]

    def test_rounding_passes_and_returns_the_constant(self) -> None:
        u = np.linspace(-1.0, 2.0, 50)
        assert bf.same_resamples_shift(u, u - 0.25) == pytest.approx(0.25, rel=1e-12)


class TestTheDraws:
    def test_each_key_has_its_own_streams_and_the_same_key_the_same(self) -> None:
        keys = [(m, n, r) for m in bf.MODELS for n in bf.N_GRID for r in range(3)]
        boots = [bf.replicate_seeds(*k)[2] for k in keys]
        assert len(set(boots)) == len(keys)
        assert (
            bf.replicate_seeds("production", 8, 2)[2] == bf.replicate_seeds("production", 8, 2)[2]
        )

    def test_the_gaussian_rows_are_n_events_against_ten_n_baselines_at_d_1364(self) -> None:
        events, baselines, _ = bf.replicate_seeds("gaussian", 6, 0)
        x, y = bf.draw_features("gaussian", 6, events, baselines)
        assert x.shape == (6, 1364) and y.shape == (60, 1364)

    def test_the_production_rows_are_section_9_null_windows_at_the_main_set_geometry(
        self,
    ) -> None:
        """Oracle: §9's draw at ρ = 0 with the registered geometry written as literals, T = 900 s,
        N = 30 eggs, τ_s = 3, L = 5 (Appendix A; §9's main-set geometry)."""
        seq = np.random.SeedSequence(7)
        got = bf.null_windows(3, seq)
        expected, _, _ = _simulate_group(
            rho=0.0,
            n_windows=3,
            T_seconds=900,
            n_eggs=30,
            depth=5,
            seed_seq=np.random.SeedSequence(7),
            chunk_size=2,
            with_triples=False,
            sub_window_tau=3,
        )
        assert got.shape == (3, 1364)
        assert np.array_equal(got, expected)

    def test_a_production_replicate_is_read_at_every_registered_c_on_one_draw(self) -> None:
        """Each c's reading is the raw rows φ-weighted at that c, on the replicate's one seed."""
        record = bf.replicate_record("production", 4, 1, n_boot=100)
        assert [r["c"] for r in record["readings"]] == list(LOCKED_PHI_C_GRID)
        events, baselines, boot = bf.replicate_seeds("production", 4, 1)
        assert record["boot_seed"] == boot
        x, y = bf.draw_features("production", 4, events, baselines)
        at_half = bf.read_intervals(
            phi_weight(x, c=0.5, depth=5), phi_weight(y, c=0.5, depth=5), n_boot=100, seed=boot
        )
        (reading,) = [r for r in record["readings"] if r["c"] == 0.5]
        assert reading == {"c": 0.5, **at_half}


def _row(
    model: str, n: int, r: int, intervals: dict[str, list[float]], **kw: Any
) -> dict[str, Any]:
    return {
        "model": model,
        "n": n,
        "m": 10 * n,
        "replicate": r,
        "n_boot": kw.get("n_boot", bf.N_BOOT),
        "boot_seed": 0,
        "readings": [{"c": kw.get("c"), "shift": 0.0, **intervals}],
        "cpu_s": 1.0,
        "commit": "abc",
    }


class TestTheReading:
    def test_from_above_counts_lower_bounds_over_zero_and_from_below_upper_bounds_under(
        self,
    ) -> None:
        """Hand arithmetic: of four replicates, the constant form's interval lies wholly above 0 in
        one, wholly below in one, and straddles 0 in two (one touching 0, which excludes nothing)."""
        straddle = {f: [-1.0, 1.0] for f in bf.FORMS}
        rows = [
            _row("gaussian", 4, 0, {**straddle, "constant": [0.5, 2.0]}),
            _row("gaussian", 4, 1, {**straddle, "constant": [-2.0, -0.5]}),
            _row("gaussian", 4, 2, {**straddle, "constant": [0.0, 1.0]}),
            _row("gaussian", 4, 3, straddle),
        ]
        (cell,) = bf.summarise(rows, partial=True)["cells"]
        assert cell["replicates"] == 4
        assert (cell["constant"]["above"]["k"], cell["constant"]["below"]["k"]) == (1, 1)
        assert cell["constant"]["above"]["rate"] == 0.25
        assert (cell["uncorrected"]["above"]["k"], cell["per_replicate"]["below"]["k"]) == (0, 0)

    def test_the_wilson_upper_bound_at_no_miss_is_its_closed_form(self) -> None:
        """At k = 0 Wilson's upper bound is z²/(N + z²)."""
        z = 1.959963984540054
        rate = bf._rate(0, 3900)
        assert rate["wilson95"][0] == pytest.approx(0.0, abs=1e-15)
        assert rate["wilson95"][1] == pytest.approx(z * z / (3900 + z * z), rel=1e-12)

    def test_an_incomplete_cell_is_refused_unless_partial(self) -> None:
        rows = [_row("gaussian", 4, 0, {f: [-1.0, 1.0] for f in bf.FORMS})]
        with pytest.raises(ValueError):
            bf.summarise(rows)
        assert bf.summarise(rows, partial=True)["partial"] is True

    def test_a_replicate_twice_is_refused(self) -> None:
        row = _row("gaussian", 4, 0, {f: [-1.0, 1.0] for f in bf.FORMS})
        with pytest.raises(ValueError):
            bf.summarise([row, row], partial=True)

    def test_a_complete_run_at_other_resamples_is_refused(self) -> None:
        """Every cell complete, one replicate read at 9,999 resamples: refused. Mirror: at 10,000
        every cell passes the completeness check."""
        straddle = {f: [-1.0, 1.0] for f in bf.FORMS}
        rows = [
            _row(model, n, r, straddle, c=c)
            for model in bf.MODELS
            for n in bf.N_GRID
            for r in range(bf.N_REPLICATES)
            for c in bf.C_BY_MODEL[model][:1]
        ]
        assert bf.summarise(rows)["partial"] is False
        rows[-1] = {**rows[-1], "n_boot": bf.N_BOOT - 1}
        with pytest.raises(ValueError):
            bf.summarise(rows)


class TestTheFloorCriterion:
    def test_on_the_2026_09_07_rates_it_reads_the_2026_09_07_floor(self) -> None:
        corrected = {n: after for n, (_, after) in bf.RECORDED_2026_09_07.items()}
        uncorrected = {n: before for n, (before, _) in bf.RECORDED_2026_09_07.items()}
        assert bf.floor_under_2026_09_07(corrected) == 8
        assert bf.floor_under_2026_09_07(uncorrected) is None

    def test_a_dip_below_the_nominal_does_not_set_the_floor(self) -> None:
        rates = {4: 0.02, 5: 0.03, 6: 0.02, 8: 0.01}
        assert bf.floor_under_2026_09_07(rates) == 6
        assert bf.first_at_or_below(rates) == 4

    def test_the_nominal_itself_is_at_or_below(self) -> None:
        assert bf.floor_under_2026_09_07({4: 0.025}) == 4
        assert bf.floor_under_2026_09_07({4: 0.025 + 2**-20}) is None

    def test_the_recorded_rates_are_amendment_2026_09_07_s_table(self) -> None:
        """Read from the document, Decision 1's table: n, before, after correction."""
        text = (_ROOT / "docs" / "amendments.md").read_text(encoding="utf-8")
        block = text[text.index("### Decision 1 — the bootstrap resampled") :][:2000]
        rows = re.findall(r"^\| (\d+) \| ([\d.]+)% \| \**([\d.]+)%\** \|$", block, re.M)
        table = {int(n): (round(float(a) / 100, 4), round(float(b) / 100, 4)) for n, a, b in rows}
        assert table == bf.RECORDED_2026_09_07


class TestTheConstants:
    def test_the_grid_the_counts_and_the_seed(self) -> None:
        """3,900 = 100 · 0.975 / 0.025, §6.8's replicate-count rule at p₀ = 0.025."""
        assert bf.N_REPLICATES == 3900
        assert bf.N_BOOT == 10_000
        assert bf.N_GRID == (4, 5, 6, 7, 8, 10, 12, 20)
        assert bf.BASELINES_PER_EVENT == 10
        assert bf.GAUSSIAN_DIM == 4 + 16 + 64 + 256 + 1024
        assert bf.SEED == 2026120901


class TestTheRun:
    def _run(self, out: Path, **kw: Any) -> int:
        args: dict[str, Any] = {
            "workers": 2,
            "replicates": 2,
            "commit": "abc",
            "models": ("gaussian",),
            "n_boot": 50,
        }
        return int(bf.run(out, **{**args, **kw}))

    def test_each_unit_once_and_a_second_run_runs_nothing(self, tmp_path: Path) -> None:
        assert self._run(tmp_path) == 2 * len(bf.N_GRID)
        rows = bf.load_rows(bf.rows_path(tmp_path, "gaussian"))
        assert sorted((r["n"], r["replicate"]) for r in rows) == sorted(
            (n, r) for n in bf.N_GRID for r in range(2)
        )
        assert self._run(tmp_path) == 0

    def test_a_resumed_unit_is_drawn_as_the_first_run_drew_it(self, tmp_path: Path) -> None:
        """A half-written last line is cut, and its unit run again to the same intervals."""
        self._run(tmp_path)
        path = bf.rows_path(tmp_path, "gaussian")
        lines = path.read_text().splitlines()
        last = json.loads(lines[-1])
        path.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:40])
        assert self._run(tmp_path) == 1
        again = bf.load_rows(path)[-1]
        assert {k: v for k, v in again.items() if k != "cpu_s"} == {
            k: v for k, v in last.items() if k != "cpu_s"
        }

    def test_rows_of_another_commit_are_refused(self, tmp_path: Path) -> None:
        self._run(tmp_path, replicates=1)
        with pytest.raises(RuntimeError):
            self._run(tmp_path, commit="def")

    def test_a_line_that_does_not_parse_before_the_last_is_refused(self, tmp_path: Path) -> None:
        path = bf.rows_path(tmp_path, "gaussian")
        path.write_text('{"a": 1}\nnot json\n{"b": 2}\n')
        with pytest.raises(ValueError):
            bf.load_rows(path)
