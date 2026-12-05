"""The shared battery (``gcpsig.alternatives.battery_eval``), on windows built here.

The harnesses' records through it are pinned byte for byte against their own before the move
(48 records, sorted and in key order; the commit that moved it records the measurement). Here, the
paths the archive runner relies on and the calibration never takes, each against its rule:

- §6.9.4's p is the caller's: never asked for where every window is artefact-free (p = 1, every
  permutation ties), asked for once otherwise, and read at both levels against that one p.
- A target stratum's reader runs on that stratum only.
- :func:`add_event` gathers the views it is told to, and no other.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np

import gcpsig.alternatives.battery_eval as be
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.paths.window import Window

EGGS = tuple(range(1, 13))
FAMILY = {e: FAMILIES[(e - 1) // 4] for e in EGGS}
T0 = datetime(2005, 1, 1, tzinfo=UTC)


def _window(rng: np.random.Generator, t: datetime, *, gap: bool = False) -> Window:
    sums = rng.binomial(200, 0.5, size=(60, len(EGGS))).astype(np.float32)
    valid = np.ones(sums.shape, dtype=bool)
    if gap:
        valid[5, 0] = False
    return Window(
        t_start=t,
        duration_seconds=60,
        egg_ids=EGGS,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=EGGS,
    )


def _data(*, gap: bool = False, views: frozenset[str] = be.ALL_VIEWS) -> be.BatteryData:
    rng = np.random.default_rng(1)
    data = be.new_battery_data()
    for k in range(40):
        t = T0 + timedelta(days=k)
        event = _window(rng, t, gap=gap and k == 0)
        baselines = [_window(rng, t + timedelta(hours=h)) for h in (1, 2)]
        be.add_event(
            data, k, t, event, baselines, lambda egg, when: FAMILY[egg], tau=3, depth=5, views=views
        )
    return data


def _evaluate(data: be.BatteryData, timing_p: Any, **kw: Any) -> dict[str, Any]:
    return be.evaluate_central(
        data,
        coding={k: CATEGORIES[k % 3] for k in range(40)},
        site_of=lambda egg, when: None,
        log_population={100.0: {}},
        c_phi=0.5,
        boot_seed=3,
        timing_p=timing_p,
        depth=5,
        n_boot=200,
        **kw,
    )


class TestSection694sP:
    def test_it_is_never_asked_for_where_every_window_is_artefact_free(self) -> None:
        def never(data: be.BatteryData) -> float:
            raise AssertionError("asked for a p every permutation would tie")

        record = _evaluate(_data(), never)
        assert (record["timing_archive"], record["timing_p"]) == ("not_supported", 1.0)

    def test_it_is_asked_for_once_and_read_at_both_levels(self) -> None:
        asked: list[be.BatteryData] = []

        def p(data: be.BatteryData) -> float:
            asked.append(data)
            return 0.03

        data = _data(gap=True)
        record = _evaluate(data, p)
        assert asked == [data]
        assert record["timing_p"] == 0.03
        assert record["levels"]["0.05"]["timing_archive"] == "consistent"
        assert record["levels"]["0.0125"]["timing_archive"] == "not_supported"


def test_a_target_s_reader_runs_on_that_stratum_only() -> None:
    seen: list[str] = []

    def read(stratum: Any) -> dict[str, float]:
        seen.append(stratum.name)
        return {"p": 0.5, "mmd2": 0.0}

    record = _evaluate(_data(), lambda d: 1.0, target=be.Target("device_family", "Orion", read))
    assert seen == ["Orion"] and record["target"] == {"stratum": "Orion", "p": 0.5, "mmd2": 0.0}
    assert "target" not in _evaluate(_data(), lambda d: 1.0)


def test_add_event_gathers_the_views_it_is_told_to_and_no_other() -> None:
    data = _data(views=frozenset({"squares"}))
    assert len(data.event_ids) == 40 and len(data.baseline_owners) == 80
    assert len(data.squares) == 40 * 3
    assert data.network_events == [] and data.artefact_events == []
    assert all(not v["ids"] for v in data.families.values())
    full = _data()
    assert len(full.network_events) == 40 and len(full.network_baselines) == 80
    assert len(full.artefact_events) == 40 and len(full.artefact_baselines) == 80
    assert sum(len(v["ids"]) for v in full.families.values()) == 40 * len(FAMILIES)
