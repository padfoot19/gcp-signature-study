"""The split-level false-block measurement's driver (``scripts/study1_null_streams_size.py``).

Oracles: the period rule's own combination for the decision p; the central window cut from the
event's own draw; the production stream rule for every reading of an arm; a seeded resampling
read twice.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners.uniformity import null_stream_rule
from gcpsig.supervised.period_rule import combined_p

_PATH = Path(__file__).parents[3] / "scripts" / "study1_null_streams_size.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_null_streams_size", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_null_streams_size"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()


def _geometry() -> list[dict[str, Any]]:
    """Two events: one of two tiles in one window, one of one tile."""
    return [
        {
            "eggs": [1, 2, 3, 4],
            "schedule": {
                "event_id": 1,
                "year": 1999,
                "registered_seconds": 1_800,
                "blocks": [{"tiles": 2, "offset": 0, "registered": [0, 1_800]}],
                "central_block": 0,
            },
        },
        {
            "eggs": [5, 6, 7],
            "schedule": {
                "event_id": 2,
                "year": 1999,
                "registered_seconds": 900,
                "blocks": [{"tiles": 1, "offset": 0, "registered": [0, 900]}],
                "central_block": 0,
            },
        },
    ]


def test_a_replicates_combinations_are_the_period_rules() -> None:
    row = driver.run_replicate(_geometry(), 0)
    assert (
        row["combined_a"]
        == combined_p(row["central"], min(1.0, 2 * min(row["keep"], row["flip"])))[0]
    )
    assert row["combined_5"] == combined_p(row["p5_central"], row["p5_period"])[0]
    assert all(0.0 < v <= 1.0 for v in row.values())
    assert driver.run_replicate(_geometry(), 0) == row


def test_the_central_window_is_cut_from_the_events_own_draw() -> None:
    schedule = driver._schedule(_geometry()[0]["schedule"])
    sums = driver._draw(2 * driver.T, 4, driver._seq(0, 0, 0, 0))
    a = schedule.central_first
    assert a == 450
    tiles = driver._tiles(sums, 2)
    np.testing.assert_array_equal(sums[a : a + driver.T][:450], tiles[0][450:])
    np.testing.assert_array_equal(sums[a : a + driver.T][450:], tiles[1][:450])


def _pool(n: int, seed: int, *, bad: str | None = None) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    names = (*driver.TEST_A_STREAMS, "combined_a", *driver.PHASE5_STREAMS, "combined_5")
    pool = {name: rng.uniform(size=n) for name in names}
    if bad is not None:
        pool[bad] = rng.uniform(0.0, 0.2, size=n)
    return pool


def test_each_reading_is_the_stream_rules() -> None:
    cols = {k: v[:200] for k, v in _pool(200, 1, bad="keep").items() if k in driver.TEST_A_STREAMS}
    assert driver._fails("split", cols)
    assert driver._fails("full", cols)
    # The single reading is the central stream's alone, which is calibrated here.
    assert driver._fails("single", cols) is (
        not null_stream_rule(cols["central"], alpha=0.05).passed
    )


def test_the_resampling_is_seeded_and_reads_a_miscalibrated_stream() -> None:
    pool = _pool(2_000, 2)
    a = driver.arm_rates(pool, arms=300, seed=5)
    assert a == driver.arm_rates(pool, arms=300, seed=5)
    bad = driver.arm_rates(_pool(2_000, 2, bad="flip"), arms=100, seed=5)
    assert bad["test_a"]["split"]["rate"] == 1.0 and bad["test_a"]["single"]["rate"] < 0.5


def test_the_composition_reports_rates_halves_and_correlations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = _pool(400, 3)
    rows = [{k: float(v[i]) for k, v in pool.items()} for i in range(400)]
    monkeypatch.setattr(driver, "ARMS_RESAMPLED", 200)
    doc = driver.compose(rows)
    assert doc["replicates"] == 400 and len(doc["rates_by_half"]) == 2
    assert set(doc["rates"]) == {"test_a", "phase5"}
    assert "central~keep" in doc["spearman"]
    assert set(doc["streams"]) == {*driver.TEST_A_STREAMS, *driver.PHASE5_STREAMS}


def test_the_table_is_blocks_of_twenty() -> None:
    table = driver.tasks({"replicates": 2_000})
    assert len(table) == 100 and table[-1].first == 1_980 and table[-1].count == 20
    assert len(driver.tasks({"replicates": 45})) == 3


def test_an_arm_draws_its_replicates_without_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    """A duplicated value in an arm raises its K–S failures, so no arm may hold one."""
    seen: list[np.ndarray] = []

    def spy(read: str, columns: dict[str, np.ndarray]) -> bool:
        seen.append(next(iter(columns.values())))
        return False

    monkeypatch.setattr(driver, "_fails", spy)
    pool = {
        k: np.arange(400, dtype=float) / 400
        for k in (*driver.TEST_A_STREAMS, *driver.PHASE5_STREAMS)
    }
    driver.arm_rates(pool, arms=20, seed=1)
    assert seen and all(len(np.unique(arm)) == driver.ARM_REPLICATES for arm in seen)


def test_a_replication_numbers_its_replicates_from_its_first() -> None:
    table = driver.tasks({"replicates": 2_000, "first_replicate": 2_000})
    assert table[0].first == 2_000 and table[-1].first == 3_980 and len(table) == 100
    assert {t.name for t in table}.isdisjoint({t.name for t in driver.tasks({"replicates": 2_000})})
    plain = driver.design_record([], registry_sha256="a", central_sha256="b", replicates=2_000)
    assert "first_replicate" not in plain


def test_the_flip_halfs_excess_is_read_against_the_exact_binomial() -> None:
    from scipy.stats import binom

    def rows(count: int) -> list[dict[str, float]]:
        return [{"flip": 0.01 if i < count else 0.5} for i in range(2_000)]

    # The smallest count whose one-sided exact tail against Binomial(2000, 0.05) is below 0.05.
    k = min(k for k in range(2_001) if binom.sf(k - 1, 2_000, 0.05) < 0.05)
    assert driver.flip_reading(rows(k))["replicated"]
    assert not driver.flip_reading(rows(k - 1))["replicated"]
    assert driver.flip_reading(rows(116))["rate"] == 0.058


def test_a_pool_refuses_a_record_from_another_design(tmp_path: Path) -> None:
    import json

    design = driver.design_record([], registry_sha256="a", central_sha256="b", replicates=20)
    doc = {
        "task": {"first": 0, "count": 20},
        "design_sha256": "other",
        "replicates": [],
        "provenance": {"git_head": "abc"},
    }
    (tmp_path / "block_00000.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        driver.read_pool(design, tmp_path)
    doc["design_sha256"] = driver.design_digest(design)
    (tmp_path / "block_00000.json").write_text(json.dumps(doc))
    assert driver.read_pool(design, tmp_path)["commit"] == "abc"


def test_phase_5s_construction_moves_its_streams_and_leaves_test_as() -> None:
    """The same draws read Test A alike, and Phase 5 against each window's own null or not."""
    registered = driver.run_replicate(_geometry(), 0)
    standardised = driver.run_replicate(
        _geometry(), 0, null_draws=40, exploratory_reason="a test of the driver"
    )
    for name in ("central", "keep", "flip", "combined_a"):
        assert standardised[name] == registered[name]
    assert (standardised["p5_central"], standardised["p5_period"]) != (
        registered["p5_central"],
        registered["p5_period"],
    )


def test_a_plans_block_and_construction_are_fields_its_first_runs_plans_lack() -> None:
    plain = driver.design_record([], registry_sha256="a", central_sha256="b", replicates=2_000)
    assert "phase5_null_draws" not in plain and "block" not in plain
    new = driver.design_record(
        [],
        registry_sha256="a",
        central_sha256="b",
        replicates=2_000,
        first_replicate=4_000,
        phase5_null_draws=1_000,
        block=5,
    )
    table = driver.tasks(new)
    assert len(table) == 400 and table[0].first == 4_000 and table[0].count == 5
    with pytest.raises(ValueError):
        driver.check_plans([plain, new])
    driver.check_plans([plain, {**plain, "first_replicate": 2_000}])
    with pytest.raises(ValueError):
        driver.check_plans([plain, plain])
