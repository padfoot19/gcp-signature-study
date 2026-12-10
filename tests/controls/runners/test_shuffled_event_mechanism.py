"""Tests for ``scripts/study1_shuffled_event_mechanism.py`` — §6.8.2's archive effect, diagnosed.

Oracles: D's definition at one event, where it is that event's gap norm, and the fixed set's and
pool's sizes against the held days; the rank correlation's sign on rows whose offset is planted.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.plan import PlannedWindow

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

_PATH = Path(__file__).parents[3] / "scripts" / "study1_shuffled_event_mechanism.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_shuffled_event_mechanism", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_shuffled_event_mechanism"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()
FIVE, SIX = (1, 2, 3, 4, 5), (1, 2, 3, 4, 5, 6)


def _rosters() -> dict[date, tuple[int, ...]]:
    """1999-01-01 to 06-30 held: eggs 1 to 5, and egg 6 too from 1 April."""
    out: dict[date, tuple[int, ...]] = {}
    day = date(1999, 1, 1)
    while day <= date(1999, 6, 30):
        out[day] = SIX if day >= date(1999, 4, 1) else FIVE
        day += timedelta(days=1)
    return out


def _small() -> tuple[EventRegistry, list[PlannedWindow]]:
    start = datetime(1999, 2, 10, 9, tzinfo=UTC)
    event = EventRecord(
        id=1,
        asterisk=False,
        description="e1",
        windows=((start, start + timedelta(hours=1) - timedelta(seconds=1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )
    planned = PlannedWindow(
        event_id=1,
        duration_seconds=900,
        t_start=start + timedelta(minutes=22, seconds=30),
        sample_set="tuning",
        sub_duration=False,
        include_rejected=False,
    )
    return EventRegistry(events=(event,)), [planned]


def _design() -> dict[str, Any]:
    _, planned = _small()
    rosters = _rosters()
    study_plan = {
        "rosters": {d.isoformat(): list(e) for d, e in rosters.items()},
        "missing": [],
        "planned": [
            {
                "event_id": w.event_id,
                "t_start": w.t_start.isoformat(),
                "duration": w.duration_seconds,
                "sub_duration": False,
                "include_rejected": False,
            }
            for w in planned[:1]
        ],
        "archives": 2,
    }
    return {"seed": driver.SEED, "pool_per_day": driver.POOL_PER_DAY, "study": study_plan}


def test_d_is_the_squared_norm_of_the_events_mean_gap(monkeypatch: pytest.MonkeyPatch) -> None:
    registry, _ = _small()
    design = _design()
    out = driver.archive_offset(design, registry, 0)
    assert len(out["event_gap_norms"]) == 1
    assert out["D"] == pytest.approx(
        out["event_gap_norms"][0], rel=1e-12
    )  # one event: D is its gap
    fixed, pool = out["sizes"][0]
    held = len(design["study"]["rosters"])
    assert 0 < fixed <= held and pool == pytest.approx(driver.POOL_PER_DAY * fixed, rel=0.1)


def test_another_archive_has_its_own_offset() -> None:
    registry, _ = _small()
    a, b = (driver.archive_offset(_design(), registry, k)["D"] for k in (0, 1))
    assert a != b and a > 0 and b > 0


def _rows(central: float, keep: float) -> list[dict[str, float]]:
    rng = np.random.default_rng(int(central * 1000))
    return [
        {
            "central": float(np.clip(central + rng.normal(0, 0.01), 0.001, 1.0)),
            "keep": float(np.clip(keep + rng.normal(0, 0.2), 0.001, 1.0)),
            "flip": float(rng.uniform(0.001, 1.0)),
        }
        for _ in range(200)
    ]


def test_a_planted_offset_is_read_negatively_and_the_control_is_not() -> None:
    """Archives with larger D get smaller central p-values; the keep half's do not move."""
    d = np.linspace(0.1, 1.0, 30)
    offsets = [{"D": float(x)} for x in d]
    archives = [_rows(central=0.9 - 0.8 * x, keep=0.5) for x in d]
    out = driver.compose(offsets, archives)
    assert out["streams"]["central"]["spearman"] < -0.9 and out["supported"]
    assert abs(out["streams"]["keep"]["spearman"]) < 0.5
