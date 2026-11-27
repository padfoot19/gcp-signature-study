"""The Phase 5 coverage measurement's driver (``scripts/study1_phase5_coverage.py``).

Each oracle is named: production's own Phase 5 functions for what the driver says it reads as
production reads it, permutation invariance for the null table's placing of gaps, an exact
binomial sum for the level line, and the full task table composed from fake records.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.network.period import tile_triple
from gcpsig.network.phase5 import _child_seeds, _standardise_pooled, run_phase5
from gcpsig.paths.window import Window

_PATH = Path(__file__).parents[3] / "scripts" / "study1_phase5_coverage.py"

F64 = npt.NDArray[np.float64]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase5_coverage", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase5_coverage"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
T = driver.T


def _window(z: F64, valid: npt.NDArray[np.bool_]) -> Window:
    trial_sums = np.where(valid, 100.0 + math.sqrt(50.0) * z, np.nan)
    return Window(
        t_start=datetime(2006, 3, 1, tzinfo=UTC),
        duration_seconds=T,
        egg_ids=tuple(range(1, z.shape[1] + 1)),
        trial_sums=trial_sums,
        valid_mask=valid,
    )


def _trivial_table() -> dict[str, Any]:
    return {f"{n}:{s}": [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]] for n, s in driver.table_keys()}


def test_a_windows_triple_is_production_s_tile_triple_with_a_gap() -> None:
    rng = np.random.default_rng(1)
    z = rng.standard_normal((T, 8))
    valid = driver.gap_mask(rng, 8, 45)
    # The driver measures the registered triple against its candidates: production's, read so.
    registered = tile_triple(_window(z, valid), null_draws=None, exploratory_reason="the oracle")
    np.testing.assert_allclose(driver.triple(z, valid), registered, rtol=1e-10, atol=1e-13)


def test_a_gap_is_every_egg_missing_one_run_of_seconds() -> None:
    valid = driver.gap_mask(np.random.default_rng(2), 5, 90)
    missing = np.flatnonzero(~valid[:, 0])
    assert missing.size == 90 and np.all(np.diff(missing) == 1)
    assert np.array_equal(valid, np.repeat(valid[:, :1], 5, axis=1))
    assert driver.gap_mask(np.random.default_rng(2), 5, 0).all()


def test_the_joint_p_is_run_phase5s_joint_headline() -> None:
    rng = np.random.default_rng(3)
    events = [_window(rng.standard_normal((T, 6)), np.ones((T, 6), bool)) for _ in range(6)]
    bases = [_window(rng.standard_normal((T, 6)), np.ones((T, 6), bool)) for _ in range(12)]
    result = run_phase5(
        events, bases, B=driver.B_CENTRAL, seed=17, exploratory_reason="the driver's oracle"
    )
    x = np.asarray([tile_triple(w) for w in events])
    y = np.asarray([tile_triple(w) for w in bases])
    statistic, p = driver.joint_p(x, y, _child_seeds(17, 5)[3])
    assert p == result.joint_headline.p_value
    assert statistic == pytest.approx(result.joint_headline.observed, rel=1e-12)


def test_one_key_for_every_window_makes_the_standardised_reading_the_registered_one() -> None:
    rng = np.random.default_rng(4)
    x = rng.standard_normal((20, 3)) * [0.01, 0.1, 0.5] + [0.0, 1.3, 29.0]
    y = rng.standard_normal((40, 3)) * [0.01, 0.1, 0.5] + [0.0, 1.3, 29.0]
    table = {"30:900": [[0.001, 1.2, 28.5], [0.02, 0.3, 0.4]]}
    sx = np.asarray([driver.standardise(r, (30, 900), table) for r in x])
    sy = np.asarray([driver.standardise(r, (30, 900), table) for r in y])
    for a, b in zip(_standardise_pooled(sx, sy), _standardise_pooled(x, y), strict=True):
        np.testing.assert_allclose(a, b, rtol=1e-10, atol=1e-12)
    assert driver.joint_p(sx, sy, 5)[1] == driver.joint_p(x, y, 5)[1]


def test_the_null_tables_placing_of_the_gap_does_not_matter() -> None:
    """Permuting the seconds of a window leaves its triple: the table's key is the count."""
    rng = np.random.default_rng(5)
    z = rng.standard_normal((T, 7))
    valid = np.ones((T, 7), bool)
    valid[800:] = False
    order = rng.permutation(T)
    np.testing.assert_allclose(
        driver.triple(z, valid), driver.triple(z[order], valid[order]), rtol=1e-10, atol=1e-13
    )


def test_the_null_moments_are_the_draws_mean_and_sd() -> None:
    a = driver.null_moments(6, 850, 30, np.random.default_rng(6))
    rng = np.random.default_rng(6)
    valid = np.ones((T, 6), bool)
    valid[850:] = False
    rows = np.asarray([driver.triple(rng.standard_normal((T, 6)), valid) for _ in range(30)])
    np.testing.assert_array_equal(a[0], rows.mean(axis=0))
    np.testing.assert_array_equal(a[1], rows.std(axis=0, ddof=1))


def test_reported_seconds_only_is_the_registered_triple_without_gaps() -> None:
    rng = np.random.default_rng(7)
    z = rng.standard_normal((T, 6))
    full = np.ones((T, 6), bool)
    np.testing.assert_allclose(
        driver.reported_only(z, full), driver.triple(z, full), rtol=1e-10, atol=1e-13
    )


def test_the_table_holds_every_key_every_cell_reads() -> None:
    table = _trivial_table()
    for cell in driver.cells_of("central"):
        driver.central_windows(cell, 0, 3, table)
    for cell in driver.cells_of("period"):
        driver.period_blocks(cell, 0, [1, 2], table)
    assert (20, 900) in driver.table_keys() and (65, 900) in driver.table_keys()
    assert (28, 900) in driver.table_keys() and (30, 810) in driver.table_keys()


def test_equal_count_keeps_the_blocks_whose_six_schedules_carry_one_count() -> None:
    blocks = [np.full((6, 1, 3), float(i)) for i in range(3)]
    kept = driver.equal_count(blocks, [(30,) * 6, (29, 30, 30, 30, 30, 30), (28,) * 6])
    assert [float(b[0, 0, 0]) for b in kept] == [0.0, 2.0]


def test_an_event_side_shortfall_reaches_only_the_event_schedule() -> None:
    cell = next(c for c in driver.CELLS if c.name == "p_short_1")
    _, counts = driver.period_blocks(cell, 0, [1, 1], _trivial_table())
    assert counts == [(29, 30, 30, 30, 30, 30)] * 2
    blocks, _ = driver.period_blocks(cell, 0, [1], _trivial_table())
    assert driver.period_p(driver.equal_count(blocks["registered"], counts[:1]), 1) is None


def _fake_records(design: dict[str, Any], out: Path, *, reject_first: int) -> None:
    for task in driver.task_table(design):
        cells = {}
        for cell in driver.cells_of(task.rule):
            cells[cell.name] = {
                name: {
                    "statistic": 1.0,
                    "p": 0.01 if task.replicate < reject_first else 0.5,
                    "blocks": 465,
                }
                for name in driver.CONSTRUCTIONS[task.rule]
            }
        doc = {
            "task": {"rule": task.rule, "replicate": task.replicate},
            "design_sha256": driver.design_digest(design),
            "set": {
                "rule": task.rule,
                "replicate": task.replicate,
                "cells": cells,
                "seconds": dict.fromkeys(cells, 1.0),
            },
            "provenance": {"git_head": "abc1234"},
        }
        (out / f"{task.name}.json").write_text(json.dumps(doc), encoding="utf-8")


def test_the_real_task_table_composes_and_reads_its_level_lines(tmp_path: Path) -> None:
    design = driver.design_record(
        [24] * 465,
        replicates={"central": driver.REPLICATES, "period": driver.REPLICATES},
        calendar_sha256=None,
        table=_trivial_table(),
    )
    table = driver.task_table(design)
    assert len(table) == 2 * driver.REPLICATES
    assert [t.rule for t in table[: driver.REPLICATES]] == ["central"] * driver.REPLICATES
    _fake_records(design, tmp_path, reject_first=30)
    doc = driver.compose(tmp_path, design)
    # 30 rejections in 400 at 0.05: the upper tail P(X >= 30), summed exactly.
    tail = sum(math.comb(400, k) * 0.05**k * 0.95 ** (400 - k) for k in range(30, 401))
    entry = doc["cells"]["c_gap_45"]["standardised"]
    assert entry["rejects"]["0.05"]["count"] == 30
    assert entry["level"]["upper_tail"] == pytest.approx(tail, rel=1e-9)
    assert entry["level"]["held"] is (tail >= 0.01)
    assert "level" not in doc["cells"]["c_effect_0.35"]["registered"]
    assert set(doc["level"]) == {
        f"{c.name}/{n}" for c in driver.CELLS if c.null for n in driver.CONSTRUCTIONS[c.rule]
    }
    (tmp_path / "period_r0003.json").unlink()
    with pytest.raises(ValueError):
        driver.compose(tmp_path, design)


def test_thirty_one_rejections_hold_the_level_and_thirty_two_do_not(tmp_path: Path) -> None:
    """At 400 sets the exact tail crosses 0.01 between 31 (0.0114) and 32 (0.0067)."""
    design = driver.design_record(
        [24] * 465,
        replicates={"central": 400, "period": 400},
        calendar_sha256=None,
        table=_trivial_table(),
    )
    _fake_records(design, tmp_path, reject_first=31)
    held = driver.compose(tmp_path, design)["level"]
    assert all(held.values())
    for p in tmp_path.glob("*.json"):
        p.unlink()
    _fake_records(design, tmp_path, reject_first=32)
    assert not any(driver.compose(tmp_path, design)["level"].values())


def test_an_untested_set_is_no_rejection_and_is_counted() -> None:
    cell = next(c for c in driver.CELLS if c.name == "p_short_1")
    rows = [
        {
            "cells": {
                cell.name: {
                    n: {"statistic": None, "p": None, "blocks": 0}
                    for n in driver.CONSTRUCTIONS["period"]
                }
            }
        }
    ] * 3
    entry = driver.cell_summary(rows, cell)["equal_count"]
    assert entry["untested"] == 3 and entry["rejects"]["0.05"]["count"] == 0


def test_a_foreign_plan_is_refused() -> None:
    design = driver.design_record(
        [24] * 465,
        replicates={"central": 2, "period": 2},
        calendar_sha256=None,
        table=_trivial_table(),
    )
    driver.read_design(design)
    tampered = dict(design, B_central=999)
    with pytest.raises(ValueError):
        driver.read_design(tampered)
    short = dict(design, table={k: v for k, v in design["table"].items() if k != "30:900"})
    with pytest.raises(ValueError):
        driver.read_design(short)


def test_the_effect_grid_is_three_multiples_a_rule_with_and_without_a_roster() -> None:
    names = {c.name for c in driver.CELLS if not c.null}
    assert names == {
        *(f"c_effect_{m}" for m in (0.2, 0.35, 0.5)),
        *(f"c_effect_roster_{m}" for m in (0.2, 0.35, 0.5)),
        *(f"p_effect_{m}" for m in (0.25, 0.5, 1.0)),
        *(f"p_effect_roster_{m}" for m in (0.25, 0.5, 1.0)),
    }
    roster = next(c for c in driver.CELLS if c.name == "c_effect_roster_0.2")
    assert roster.roster and roster.multiple == 0.2


def test_only_one_key_effect_cells_read_the_other_constructions_from_the_registered() -> None:
    same = {c.name for c in driver.CELLS if driver._same_as_registered(c)}
    assert same == {f"c_effect_{m}" for m in (0.2, 0.35, 0.5)} | {
        f"p_effect_{m}" for m in (0.25, 0.5, 1.0)
    }


def test_a_one_key_effect_cell_records_its_copy_and_a_null_cell_computes_its_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def fake_period_p(blocks: list[F64], seed: int) -> tuple[float, float]:
        calls.append(len(blocks))
        return 1.0, 0.5

    monkeypatch.setattr(driver, "period_p", fake_period_p)
    monkeypatch.setattr(
        driver,
        "cells_of",
        lambda rule: tuple(c for c in driver.CELLS if c.name in ("p_null", "p_effect_1.0")),
    )
    row = driver.run_set("period", 0, [1, 1], _trivial_table())
    assert len(calls) == 3 + 1
    effect = row["cells"]["p_effect_1.0"]
    assert effect["standardised"]["same_as"] == "registered"
    assert effect["equal_count"]["p"] == effect["registered"]["p"]
    assert "same_as" not in row["cells"]["p_null"]["standardised"]


def test_a_central_one_key_effect_cell_tests_once_and_a_gap_cell_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def fake_joint_p(x: F64, y: F64, seed: int) -> tuple[float, float]:
        calls.append(len(x))
        return 1.0, 0.5

    monkeypatch.setattr(driver, "joint_p", fake_joint_p)
    monkeypatch.setattr(
        driver,
        "cells_of",
        lambda rule: tuple(c for c in driver.CELLS if c.name in ("c_gap_9", "c_effect_0.2")),
    )
    row = driver.run_set("central", 0, [1, 1], _trivial_table())
    assert len(calls) == 2 + 1
    assert row["cells"]["c_effect_0.2"]["standardised"]["same_as"] == "registered"
    assert "same_as" not in row["cells"]["c_gap_9"]["standardised"]


def test_the_chunks_combine_to_the_draws_mean_and_sd() -> None:
    """Chan's update over uneven chunks against numpy on the rows together."""
    rows = np.random.default_rng(8).standard_normal((1_003, 3)) * [0.002, 0.03, 0.06] + [
        0,
        1.35,
        29,
    ]
    parts = []
    for lo, hi in ((0, 500), (500, 1_000), (1_000, 1_003)):
        chunk = rows[lo:hi]
        parts.append((hi - lo, chunk.mean(axis=0), ((chunk - chunk.mean(axis=0)) ** 2).sum(axis=0)))
    got = driver.combine(parts)
    np.testing.assert_allclose(got[0], rows.mean(axis=0), rtol=1e-12, atol=1e-15)
    np.testing.assert_allclose(got[1], rows.std(axis=0, ddof=1), rtol=1e-10)


def test_a_chunk_is_its_own_draws_moments() -> None:
    size, mean, m2 = driver._chunk(((6, 850), 2, 25))
    rng = np.random.default_rng(np.random.SeedSequence([driver.SEED, 7, 6, 850, 2]))
    valid = np.ones((driver.T, 6), bool)
    valid[850:] = False
    rows = np.asarray([driver.triple(rng.standard_normal((driver.T, 6)), valid) for _ in range(25)])
    assert size == 25
    np.testing.assert_array_equal(mean, rows.mean(axis=0))
    np.testing.assert_allclose(m2, ((rows - rows.mean(axis=0)) ** 2).sum(axis=0), rtol=1e-12)


def test_every_key_one_arm_reads_more_than_the_other_is_drawn_a_million_times() -> None:
    for key in [(30, 900), (30, 891), (30, 855), (30, 810), (29, 900), (28, 900)]:
        assert driver.table_draws(key) == 1_000_000
    shared = driver.shared_keys()
    assert shared == {(n, 900) for n in range(20, 66)} - {(28, 900), (29, 900), (30, 900)}
    jobs = driver.table_jobs()
    assert sum(size for key, _, size in jobs if key == (30, 891)) == 1_000_000
    assert sum(size for key, _, size in jobs if key == (45, 900)) == 4_000


def test_a_shared_key_is_read_only_where_an_event_shares_its_baselines_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In a central roster cell every event reads its baselines' key, so a key's error is common."""
    seen: list[tuple[int, int]] = []

    def recording(raw: F64, key: tuple[int, int], table: Any) -> F64:
        seen.append(key)
        return raw

    monkeypatch.setattr(driver, "standardise", recording)
    cell = next(c for c in driver.CELLS if c.name == "c_effect_roster_0.2")
    driver.central_windows(cell, 0, 20, _trivial_table())
    per_event = [seen[i : i + 1 + driver.CENTRAL_BASELINES] for i in range(0, len(seen), 11)]
    assert len(per_event) == 20 and all(len(set(keys)) == 1 for keys in per_event)
    for cell in driver.CELLS:
        if cell.rule == "central" and cell.roster:
            continue
        seen.clear()
        if cell.rule == "central":
            driver.central_windows(cell, 0, 3, _trivial_table())
        else:
            driver.period_blocks(cell, 0, [1, 1], _trivial_table())
        assert not set(seen) & driver.shared_keys(), cell.name
