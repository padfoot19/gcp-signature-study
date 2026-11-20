"""§6.9.1 device-family stratification: a family's window, its contrast, and the verdict's file.

Oracles, by part:

- **A family's window**: the columns counted by hand on a window whose eggs' families are given.
- **A family's contrast**: production's §5.1 feature of a window built by hand from those columns.
- **What leaves a contrast**: §6.9.1's four-egg rule, and a window whose family eggs report in no
  complete sub-path, each counted by hand.
- **The verdict**: the shared statistic's, under §6.9.1's control id.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives import device_family as df
from gcpsig.alternatives.stratified import StratumContrast
from gcpsig.paths.features import window_feature
from gcpsig.paths.window import Window

T0 = datetime(2001, 1, 16, 12, 0, tzinfo=timezone.utc)
#: Eggs 1 and 2 are Mindsong, 10 to 14 Orion, 20 a PEAR and 99 unassignable.
EGGS = (1, 2, 10, 11, 12, 13, 14, 20, 99)
SECONDS = 60


def _family(egg: int, when: datetime) -> str:
    if egg in (1, 2):
        return "Mindsong"
    if egg in (10, 11, 12, 13, 14):
        return "Orion"
    return "PEAR_portable" if egg == 20 else "other"


def _window(seed: int, *, start: datetime = T0, eggs: tuple[int, ...] = EGGS) -> Window:
    rng = np.random.default_rng(seed)
    sums = rng.binomial(200, 0.5, size=(SECONDS, len(eggs))).astype(np.float32)
    return Window(
        t_start=start,
        duration_seconds=SECONDS,
        egg_ids=eggs,
        trial_sums=sums,
        valid_mask=np.ones(sums.shape, dtype=np.bool_),
        roster_egg_ids=eggs,
    )


def test_the_families_and_the_four_egg_rule_are_section_6_9_1_s() -> None:
    assert df.CONTROL_ID == "§6.9.1"
    assert df.FAMILIES == ("PEAR_portable", "Mindsong", "Orion") and df.OTHER == "other"
    assert df.MIN_FAMILY_EGGS == 4


def test_a_family_s_window_holds_its_eggs_columns_and_nothing_else() -> None:
    window = _window(1)
    orion = df.restrict_to_family(window, "Orion", _family)
    assert orion is not None
    assert orion.egg_ids == (10, 11, 12, 13, 14) and orion.roster_egg_ids == (10, 11, 12, 13, 14)
    assert np.array_equal(orion.trial_sums, window.trial_sums[:, 2:7])
    assert np.array_equal(orion.valid_mask, window.valid_mask[:, 2:7])
    assert (orion.t_start, orion.duration_seconds, orion.parquet_dir) == (T0, SECONDS, None)


def test_a_window_with_fewer_than_four_eggs_of_a_family_has_no_family_window() -> None:
    window = _window(2)
    assert df.restrict_to_family(window, "Mindsong", _family) is None  # two eggs
    assert df.restrict_to_family(window, "PEAR_portable", _family) is None  # one
    assert df.restrict_to_family(window, "Mindsong", _family, min_eggs=2) is not None
    four = _window(3, eggs=(10, 11, 12, 13))
    assert df.restrict_to_family(four, "Orion", _family) is not None


def test_an_egg_s_family_is_read_at_the_window_s_start() -> None:
    # GCP's error list: egg 2000 ran a Mindsong unit from 2001-01-16 13:53:59 for 14.5 hours.
    change = datetime(2001, 1, 16, 13, 53, 59, tzinfo=timezone.utc)

    def family(egg: int, when: datetime) -> str:
        return "Mindsong" if egg == 2000 and when >= change else "Orion"

    eggs = (10, 11, 12, 2000)
    before = df.restrict_to_family(_window(4, eggs=eggs), "Orion", family)
    after = df.restrict_to_family(_window(4, start=change, eggs=eggs), "Orion", family)
    assert before is not None and before.egg_ids == eggs
    assert after is None  # three Orion eggs are left


def test_a_family_s_contrast_holds_production_s_feature_of_its_eggs_alone() -> None:
    events = [(7, _window(10)), (8, _window(11)), (9, _window(12, eggs=(1, 2, 10, 11, 12)))]
    baselines = [
        (7, _window(20)),
        (7, _window(21)),
        (9, _window(22)),
        (9, _window(23, eggs=(1, 2, 20))),
    ]
    contrasts, exclusions = df.family_contrasts(events, baselines, _family, tau=3, depth=4)
    by_name = {c.name: c for c in contrasts}
    assert [c.name for c in contrasts] == list(df.FAMILIES)
    orion = by_name["Orion"]
    # Event 9's window has three Orion eggs, and so has no Orion row; nor has its last baseline.
    assert orion.event_ids == (7, 8) and orion.baseline_event_ids == (7, 7, 9)
    for row, (_, window) in zip(orion.events, events[:2], strict=True):
        by_hand = Window(
            t_start=T0,
            duration_seconds=SECONDS,
            egg_ids=(10, 11, 12, 13, 14),
            trial_sums=np.ascontiguousarray(window.trial_sums[:, 2:7]),
            valid_mask=np.ones((SECONDS, 5), dtype=np.bool_),
        )
        assert np.array_equal(row, window_feature(by_hand, tau=3, depth=4))
    assert exclusions["Orion"] == df.FamilyExclusions((9,), (), 1)
    # No window has four Mindsong eggs or four PEARs: both contrasts are empty, of the right width.
    for name in ("Mindsong", "PEAR_portable"):
        assert by_name[name].events.shape == (0, 340) and by_name[name].baselines.shape == (0, 340)
        assert exclusions[name] == df.FamilyExclusions((7, 8, 9), (), 4)


def test_a_window_whose_family_eggs_leave_no_complete_sub_path_is_left_out_and_counted() -> None:
    silent = _window(30)
    mask = silent.valid_mask.copy()
    mask[1::3, 2:7] = False  # no Orion egg reports in one second of every 3-second sub-window
    silent = Window(
        t_start=T0,
        duration_seconds=SECONDS,
        egg_ids=EGGS,
        trial_sums=np.where(mask, silent.trial_sums, np.nan).astype(np.float32),
        valid_mask=mask,
    )
    contrasts, exclusions = df.family_contrasts(
        [(1, _window(31)), (2, silent)], [(1, silent), (1, _window(32))], _family, tau=3, depth=4
    )
    orion = contrasts[2]
    assert orion.event_ids == (1,) and orion.baseline_event_ids == (1,)
    assert exclusions["Orion"] == df.FamilyExclusions((), (2,), 1)


def _strata(shift: float) -> tuple[list[StratumContrast], list[int]]:
    rng = np.random.default_rng(40)
    events = list(range(96))
    strata = []
    for i, name in enumerate(df.FAMILIES):
        ids = events[i::3]
        strata.append(
            StratumContrast(
                name=name,
                event_ids=tuple(ids),
                baseline_event_ids=tuple(e for e in ids for _ in range(2)),
                events=rng.standard_normal((32, 20)) + (shift if name == "Orion" else 0.0),
                baselines=rng.standard_normal((64, 20)),
            )
        )
    return strata, events


def test_the_test_reads_the_shared_statistic_under_section_6_9_1_s_name(tmp_path: Path) -> None:
    strata, events = _strata(1.0)
    result = df.run_device_family_test(strata, events, depth=2, c_phi=0.5, seed=3, n_boot=300)
    assert result.control_id == "§6.9.1" and result.verdict == "consistent"
    assert (result.baselines, result.tie_corrected, result.min_events) == ("matched", False, 30)
    quiet, _ = _strata(0.0)
    assert df.run_device_family_test(
        quiet, events, depth=2, c_phi=0.5, seed=3, n_boot=300
    ).verdict == ("not_supported")
    path = tmp_path / "device_family.json"
    df.write_device_family_verdict(
        result, path, git_commit="abcd", timestamp=datetime(2026, 11, 20, tzinfo=timezone.utc)
    )
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["control_id"] == "§6.9.1" and loaded["result"]["verdict"] == "consistent"
    assert loaded["result"]["contributing_events"] == dict.fromkeys(df.FAMILIES, 32)
    assert len(loaded["result"]["pairs"]) == 3
    with pytest.raises(FileExistsError):
        df.write_device_family_verdict(result, path, git_commit="abcd")


def test_another_control_s_result_is_not_written_as_section_6_9_1_s(tmp_path: Path) -> None:
    from dataclasses import replace

    strata, events = _strata(0.0)
    result = df.run_device_family_test(strata, events, depth=2, c_phi=0.5, seed=3, n_boot=100)
    with pytest.raises(ValueError):
        df.write_device_family_verdict(replace(result, control_id="§6.9.3"), tmp_path / "v.json")
    assert not (tmp_path / "v.json").exists()
    assert T0 + timedelta(0) == T0
