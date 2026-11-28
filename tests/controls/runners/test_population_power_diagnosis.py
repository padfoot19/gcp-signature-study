"""Tests for ``scripts/study1_population_power_diagnosis.py`` — §6.9.2's power, diagnosed.

Oracles: the arithmetic of a mean and a standard deviation; the stage-one records a rebuild must
reproduce.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_PATH = Path(__file__).parents[3] / "scripts" / "study1_population_power_diagnosis.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_population_power_diagnosis", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_population_power_diagnosis"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()


def _period(betas: list[float], verdicts: list[str]) -> list[dict[str, Any]]:
    return [
        {"replicate": r, "verdict": v, "beta": b, "magnitude": 2.67e-4}
        for r, (b, v) in enumerate(zip(betas, verdicts, strict=True))
    ]


def test_the_summary_is_the_mean_and_sd_and_their_errors() -> None:
    s = driver.summary([1.0, 2.0, 3.0, 4.0])
    assert s["mean"] == 2.5 and s["sd"] == pytest.approx(1.2909944)
    assert s["mean_se"] == pytest.approx(1.2909944 / 2) and s["z"] == pytest.approx(2.5 / 1.2909944)
    assert s["sd_se"] == pytest.approx(1.2909944 / 6**0.5)


def test_the_reading_s_ratios_and_powers() -> None:
    period = _period(
        [2e-4, 3e-4, 2.5e-4, 3.5e-4], ["consistent", "consistent", "not_supported", "consistent"]
    )
    stage_one = {r["replicate"]: r["verdict"] for r in period}
    central = [
        {"population_slope": b, "population_density": "consistent"} for b in (1.5e-3, 2.5e-3, 2e-3)
    ]
    out = driver.compose(period, stage_one, central)
    assert out["period"]["power"] == 0.75 and out["central"]["power"] == 1.0
    assert out["signal_ratio"] == pytest.approx(2e-3 / 2.75e-4)
    assert out["noise_ratio"] == pytest.approx(out["central"]["sd"] / out["period"]["sd"])
    assert out["magnitude_ratio"] == pytest.approx(1.92e-3 / 2.67e-4)
    assert out["z_ratio"] == pytest.approx(out["period"]["z"] / out["central"]["z"])


def test_a_rebuild_that_does_not_reproduce_stage_one_is_refused() -> None:
    period = _period([2e-4, 3e-4, 2.5e-4], ["consistent", "not_supported", "consistent"])
    stage_one = {0: "consistent", 1: "consistent", 2: "consistent"}
    central = [{"population_slope": b, "population_density": "consistent"} for b in (1e-3, 2e-3)]
    with pytest.raises(ValueError):
        driver.compose(period, stage_one, central)


def test_the_cell_is_the_battery_s_population_cell() -> None:
    cell = driver.population_cell()
    assert cell.name == "population" and cell in driver.pbat.POWER_CELLS
