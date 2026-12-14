"""§9.4's central harness under the owner's decision of 2026-12-09, option 1, and amendment
2026-12-09, fourth entry.

Every window carries a background of missingness, each event's baselines are matched by §4.5's
data criteria, and every window is admitted as the archive run admits it
(``scripts/study1_battery_calibration.py``, model choices 4 to 7).

Oracles, named per test: a verbatim copy of the harness's draw at ``0fe13c8d``, before the
decision (byte-identity of the design runs' model, and of the matched model at background
``(0, 0)``); the background's own mechanism (a cell knocked out with probability ``b_cell``, an
egg silent with probability ``b_outage``); §4.5's tolerances as the pre-registration states them
(criterion 3, ±2 active eggs inclusive; criterion 5, ±0.10 inclusive); production's rule for an
event short of ten ("Fewer than ten are all used and flagged, and none leaves the window
unmatched", ``gcpsig.eventset.matching``; ``supervised.phase3.driver._with_baselines``); the
shared battery's rule that §6.9.4 runs where a window misses a trial
(``battery_eval.evaluate_central``); and, for the pools, a count by hand of §4.5's
criteria 1, 2 and 4 on one planted event.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.device_family as df
from gcpsig.eventset.index import WindowCells

_PATH = Path(__file__).parents[2] / "scripts" / "study1_battery_calibration.py"


def _load() -> ModuleType:
    # One module object per process, whoever loads it first (as the ranges and lock-in tests do).
    # ``tests/controls/runners/test_polynomial_feature_harnesses.py`` imports this file's ``bc``, so
    # a loader that replaced the registered module left ``bc`` unregistered, and a fork pool, which
    # pickles ``bc._worker_value`` by name, refused it: the end mutation campaign ran the
    # controls/runners tests first and scored eight mutants killed by that PicklingError (2026-12-14).
    if "study1_battery_calibration" in sys.modules:
        return sys.modules["study1_battery_calibration"]
    spec = importlib.util.spec_from_file_location("study1_battery_calibration", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_battery_calibration"] = module
    spec.loader.exec_module(module)
    return module


bc = _load()
T0 = datetime(2005, 1, 1, tzinfo=UTC)
FAMILIES = ("PEAR_portable",) * 4 + ("Mindsong",) * 4 + ("Orion",) * 4
EGGS = tuple(range(1, 13))
UNITS = tuple((e, 10.0 + e, 20.0) for e in EGGS)
SECONDS = 60
#: A geometry §4.5's pools are kept for: the gate geometry's name, so its events are the main set's.
NAME = "main_thinned"


def _geometry(n_events: int = 4) -> Any:
    cats = bc.assign_categories(list(range(n_events)), 5)
    events = tuple(
        bc.EventSpec(i, T0 + timedelta(days=i), EGGS, FAMILIES, UNITS, cats[i])
        for i in range(n_events)
    )
    logpop = {r: {u: 5.0 + 0.1 * u[0] for u in UNITS} for r in bc.RADII_KM}
    return bc.Geometry(NAME, events, logpop)


def _matched(geometry: Any, cell: float = 0.0, outage: float = 0.0, pool: int = 200) -> Any:
    pools = {"tuning": {}, "main": {e.event_id: pool for e in geometry.events}}
    return bc.Model(bc.Background(cell, outage), pools)


# ---------------------------------------------------------------------------
# The oracle: the harness's draw at 0fe13c8d, verbatim but for its module prefix
# ---------------------------------------------------------------------------


def _old_mask_window(window: Any, cell: Any, rate: float, seq: np.random.SeedSequence) -> Any:
    rng = np.random.default_rng(seq)
    n = window.trial_sums.shape[1]
    arm = bc.ARM[cell.kind]
    silent = rng.random((n,)) < (rate if arm == "outage" else 0.0)
    knock = rng.random(window.trial_sums.shape) < (rate if arm == "cell" else 0.0)
    keep = ~silent
    valid = ~knock[:, keep]
    sums = np.where(valid, window.trial_sums[:, keep], np.nan).astype(np.float32)
    return bc.Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=tuple(e for e, k in zip(window.egg_ids, keep, strict=True) if k),
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=window.roster_egg_ids,
    )


def _old_simulate(
    geometry: Any,
    geometry_slot: int,
    cell: Any,
    magnitude: float,
    replicate: int,
    *,
    views: frozenset[str] = frozenset({"network", "families", "squares", "artefacts"}),
    t_seconds: int = bc.T_SECONDS,
    min_family_eggs: int = df.MIN_FAMILY_EGGS,
) -> Any:
    family_of = geometry.family_of()
    x_map = geometry.log_population.get(100.0, {})
    data = be.new_battery_data()
    slot = bc.cell_slot(cell)
    for k, spec in enumerate(geometry.events):
        x100 = [x_map.get(u, 0.0) if u is not None else 0.0 for u in spec.units]
        windows = []
        for w in range(1 + bc.BASELINES_PER_EVENT):
            seq = bc._seed(geometry_slot, slot, replicate, k, w)
            draw, mask = bc._child(seq, 0), bc._child(seq, 1)
            if w == 0:
                sums = bc.event_trials(spec, cell, magnitude, x100, draw, t_seconds)
                window = bc.make_window(spec, sums, t_seconds)
                if cell.kind in bc.ARM:
                    window = _old_mask_window(window, cell, magnitude, mask)
            else:
                sums = bc.event_trials(spec, bc.Cell("null"), 0.0, x100, draw, t_seconds)
                window = bc.make_window(spec, sums, t_seconds)
                if cell.kind in bc.NULL_MISSING_KINDS:
                    window = _old_mask_window(window, cell, magnitude, mask)
            windows.append(window)
        event, baselines = windows[0], windows[1:]
        if cell.kind in bc.NULL_MISSING_KINDS:
            kept = [b for b in baselines if bc.has_subpath(b)]
            data.baselines_dropped += len(baselines) - len(kept)
            baselines = kept
            windows = [event, *baselines]
        if cell.kind in bc.ARM and (not bc.has_subpath(event) or not baselines):
            data.dropped.append(spec.event_id)
            continue
        be.add_event(
            data,
            spec.event_id,
            event,
            baselines,
            family_of,
            tau=bc.TAU,
            depth=bc.DEPTH,
            min_family_eggs=min_family_eggs,
            views=views,
        )
    return data


def _same(a: Any, b: Any) -> bool:
    """Whether two values are equal to the bit: arrays by dtype and content, NaN where NaN."""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        a, b = np.asarray(a), np.asarray(b)
        return a.dtype == b.dtype and a.shape == b.shape and np.array_equal(a, b, equal_nan=True)
    if hasattr(a, "__dataclass_fields__"):
        return type(a) is type(b) and all(
            _same(getattr(a, f.name), getattr(b, f.name)) for f in fields(a)
        )
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list | tuple):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def _battery_same(new: Any, old: Any) -> bool:
    """Whether a replicate reads as the old draw's on every field the battery reads."""
    return all(_same(getattr(new, f.name), getattr(old, f.name)) for f in fields(be.BatteryData))


CELLS_AND_MAGNITUDES = [
    ("null", 0.0),
    ("family:Orion", 0.4),
    ("population", 0.05),
    ("category:diffuse_onset", 0.2),
    ("missing_cell", 0.2),
    ("missing_outage", 0.2),
    ("missing_null_cell~r0.05", 0.05),
    ("missing_null_outage~r0.2", 0.2),
]


class TestTheDesignRunsReproduce:
    """Oracle: the harness's draw at ``0fe13c8d`` (:func:`_old_simulate`)."""

    @pytest.mark.parametrize(("name", "magnitude"), CELLS_AND_MAGNITUDES)
    def test_a_plan_stating_no_model_draws_the_old_replicate(
        self, name: str, magnitude: float
    ) -> None:
        g = _geometry(4)
        cell = bc.Cell.parse(name)
        new = bc.simulate(g, 1, cell, magnitude, 3, t_seconds=SECONDS)
        old = _old_simulate(g, 1, cell, magnitude, 3, t_seconds=SECONDS)
        assert _battery_same(new, old)

    @pytest.mark.parametrize(
        ("name", "magnitude"),
        [c for c in CELLS_AND_MAGNITUDES if not c[0].startswith("missing")],
    )
    def test_a_matched_plan_at_no_background_draws_the_old_replicate(
        self, name: str, magnitude: float
    ) -> None:
        # With no missingness every candidate is admitted and matched, so an event's ten
        # baselines are its first ten draws, the design runs' ten.
        g = _geometry(4)
        cell = bc.Cell.parse(name)
        new = bc.simulate(g, 1, cell, magnitude, 3, t_seconds=SECONDS, model=_matched(g))
        old = _old_simulate(g, 1, cell, magnitude, 3, t_seconds=SECONDS)
        assert _battery_same(new, old)
        assert new.windows["candidates_read"] == 4 * bc.BASELINES_PER_EVENT
        assert new.windows["events_full"] == new.windows["events"] == 4

    def test_the_per_cell_arm_over_the_null_bar_is_where_the_design_runs_differ(self) -> None:
        # Amendment 2026-12-09 (fourth entry): §4.2's bar takes an event window over 30% null out;
        # the old draw kept it.
        g = _geometry(4)
        cell = bc.Cell("missing_cell")
        new = bc.simulate(g, 1, cell, 0.5, 3, t_seconds=SECONDS)
        old = _old_simulate(g, 1, cell, 0.5, 3, t_seconds=SECONDS)
        assert old.dropped == [] and len(old.event_ids) == 4
        assert new.dropped == [0, 1, 2, 3] and new.event_ids == []

    def test_through_run_block_a_plan_without_the_model_writes_the_old_rows(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The step the lock-in's tasks call: the rows of the old draw, but the processor time.
        monkeypatch.setattr(bc, "N_BOOT", 50)
        g = _geometry(5)
        plan = {"geometries": [bc.geometry_to_json(g)], "cells": []}
        sized = {f"{NAME}|missing_null_outage": {"magnitude": 0.05, "status": "fixed"}}
        task = {"geometry": NAME, "cell": "missing_null_outage~r0.05", "first": 0, "last": 2}
        new = bc.run_block(plan, sized, task)

        def old(*args: Any, model: Any = None, **kwargs: Any) -> Any:
            assert model is bc.DESIGN_MODEL
            return _old_simulate(*args, **kwargs)

        monkeypatch.setattr(bc, "simulate", old)
        recorded = bc.run_block(plan, sized, task)
        assert [{k: v for k, v in r.items() if k != "cpu_seconds"} for r in new] == [
            {k: v for k, v in r.items() if k != "cpu_seconds"} for r in recorded
        ]


# ---------------------------------------------------------------------------
# A replicate §6.9.4 cannot read (the coordinator's ruling of 2026-12-09)
# ---------------------------------------------------------------------------


class TestAReplicateSection694CannotRead:
    """A replicate the admission leaves fewer than two windows a side is recorded with §6.9.4
    unread and names no mechanism. Oracles: production's refusal of such a set (for the
    threshold), and the coordinator's ruling that a test that could not be computed is no verdict
    (for the record), against the same cell drawn under the bar, which reads."""

    def test_the_threshold_is_where_production_s_test_refuses(self) -> None:
        import gcpsig.alternatives.timing_archive as ta

        g = _geometry(2)
        data = bc.simulate(
            g,
            0,
            bc.Cell("missing_null_cell", rate=0.2),
            0.2,
            0,
            views=frozenset({"artefacts"}),
            t_seconds=SECONDS,
        )
        n = bc.TIMING_MIN_WINDOWS
        why = "unit test: the refusal of a set too small for the unbiased MMD²"
        with pytest.raises(ValueError):
            ta.run_timing_archive_test(
                data.artefact_events[: n - 1],
                data.artefact_baselines[:n],
                B=50,
                exploratory_reason=why,
            )
        ta.run_timing_archive_test(
            data.artefact_events[:n], data.artefact_baselines[:n], B=50, exploratory_reason=why
        )

    def _rows(self, monkeypatch: pytest.MonkeyPatch, magnitude: float) -> list[dict[str, Any]]:
        monkeypatch.setattr(bc, "N_BOOT", 50)
        g = _geometry(4)
        plan = {"geometries": [bc.geometry_to_json(g)], "cells": []}
        sized = {f"{NAME}|missing_cell": {"magnitude": magnitude, "status": "sized"}}
        task = {"geometry": NAME, "cell": "missing_cell", "first": 0, "last": 1}
        rows: list[dict[str, Any]] = bc.run_block(plan, sized, task)
        return rows

    def test_an_event_set_the_bar_empties_is_recorded_unread_through_run_block(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        under = self._rows(monkeypatch, 0.2)[0]
        over = self._rows(monkeypatch, 0.95)[0]
        assert "timing_unread" not in under and under["timing_archive"] in (
            "consistent",
            "not_supported",
        )
        assert over["events_dropped"] == 4
        assert set(over) == set(under) | {"timing_unread"}
        assert over["timing_unread"] is True
        assert over["timing_archive"] == bc.UNREAD and over["timing_p"] is None
        assert {at["timing_archive"] for at in over["levels"].values()} == {bc.UNREAD}
        assert over["attribution"] == {"rule": None, "outcome": None, "mechanism": None}
        assert over["attributable_fraction"] is None

    def test_one_event_left_is_unread_where_production_would_refuse_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(bc, "N_BOOT", 50)
        g = _geometry(1)
        data = bc.simulate(g, 0, bc.Cell("missing_null_cell", rate=0.2), 0.2, 0, t_seconds=SECONDS)
        assert len(data.artefact_events) == 1
        record = bc.evaluate(data, g, (0, 6, 0))
        assert record["timing_unread"] is True and record["timing_archive"] == bc.UNREAD
        assert record["attribution"]["mechanism"] is None

    def test_the_composition_counts_them_and_reads_them_as_no_detection(self) -> None:
        def row(unread: bool) -> dict[str, Any]:
            matched = {"matched": "not_supported"}
            return {
                "device_family": matched,
                "event_category": matched,
                "population_density": "not_supported",
                "timing_archive": bc.UNREAD if unread else "consistent",
                "attribution": {"mechanism": None if unread else "archive/handling"},
                "network_mmd2": None,
                "cpu_seconds": 1.0,
                **({"timing_unread": True} if unread else {}),
            }

        out = bc.compose({}, {}, {"g|missing_cell": [row(True), row(False), row(True), row(True)]})
        entry = out["g|missing_cell"]
        assert entry["timing_unread"] == 0.75
        assert entry["consistent"]["timing_archive"] == 0.25
        assert entry["mechanism_asserted"] == 0.25
        assert "timing_unread" not in bc.compose({}, {}, {"g|null": [row(False)]})["g|null"]


# ---------------------------------------------------------------------------
# The background reaches every window (model choice 4)
# ---------------------------------------------------------------------------


def _gathered(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, list[Any]]]:
    """Capture each event's window and its baselines as the battery is handed them."""
    held: list[tuple[Any, list[Any]]] = []
    real = be.add_event

    def capture(data: Any, event_id: int, event: Any, baselines: Any, *a: Any, **k: Any) -> None:
        held.append((event, list(baselines)))
        real(data, event_id, event, baselines, *a, **k)

    monkeypatch.setattr(be, "add_event", capture)
    return held


ALL_CELLS = [
    "null",
    "family:Orion",
    "population",
    "category:diffuse_onset",
    "missing_cell",
    "missing_outage",
    "missing_null_cell~r0.01",
    "missing_null_outage~r0.01",
]


class TestTheBackgroundReachesEveryWindow:
    """Oracle: the background's mechanism, a cell knocked out with probability ``b_cell``."""

    @pytest.mark.parametrize("name", ALL_CELLS)
    def test_every_cell_s_events_and_baselines_miss_the_background_s_share(
        self, name: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        held = _gathered(monkeypatch)
        g = _geometry(6)
        cell = bc.Cell.parse(name)
        # The arm's own share is 0, so what is missing is the background's.
        magnitude = 0.0 if cell.kind in bc.ARM or cell.kind in bc.NULL_MISSING_KINDS else 0.1
        if cell.kind in bc.NULL_MISSING_KINDS:
            cell = bc.Cell(cell.kind, rate=0.0)
        data = bc.simulate(
            g,
            0,
            cell,
            magnitude,
            0,
            views=frozenset(),
            t_seconds=SECONDS,
            model=_matched(g, cell=0.2),
        )
        assert len(held) == 6 and data.windows["events_full"] == 6
        events = [e for e, _ in held]
        baselines = [b for _, bs in held for b in bs]
        assert len(baselines) == 6 * bc.BASELINES_PER_EVENT
        for windows in (events, baselines):
            missing = 1.0 - float(np.mean([w.valid_mask.mean() for w in windows]))
            # 0.2 over 720 cells a window; the share's standard error over 6 or 60 windows is
            # below 0.007, and a window the criteria refused is a little further off.
            assert missing == pytest.approx(0.2, abs=0.03)

    def test_an_outage_background_silences_eggs_on_events_and_baselines_kept_on_roster(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        held = _gathered(monkeypatch)
        g = _geometry(6)
        bc.simulate(
            g,
            0,
            bc.Cell("null"),
            0.0,
            0,
            views=frozenset(),
            t_seconds=SECONDS,
            model=_matched(g, outage=0.1),
        )
        windows = [w for e, bs in held for w in (e, *bs)]
        assert all(w.roster_egg_ids == EGGS for w in windows)
        silent = 1.0 - float(np.mean([len(w.egg_ids) / len(EGGS) for w in windows]))
        assert silent == pytest.approx(0.1, abs=0.03)

    def test_the_background_moves_neither_the_trials_nor_the_arm(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Each window's background is drawn on its own stream (child 2): a reported trial is the
        # same whatever the background, and so is the arm's mask.
        held = _gathered(monkeypatch)
        g = _geometry(3)
        cell = bc.Cell("missing_cell")
        # The arm's rate and the background's are small enough that every event matches in both
        # (criterion 5 reads the event's arm against its candidates' background alone).
        for background in (0.0, 0.02):
            bc.simulate(
                g,
                0,
                cell,
                0.05,
                0,
                views=frozenset(),
                t_seconds=SECONDS,
                model=_matched(g, cell=background),
            )
        assert len(held) == 6
        bare, world = held[:3], held[3:]
        for (a, _), (b, _) in zip(bare, world, strict=True):
            assert a.t_start == b.t_start
            # The arm's knocked cells stay knocked, the background only adds, and a trial both
            # report is the same.
            assert np.all(~a.valid_mask <= ~b.valid_mask)
            assert not np.array_equal(a.valid_mask, b.valid_mask)
            both = a.valid_mask & b.valid_mask
            np.testing.assert_array_equal(a.trial_sums[both], b.trial_sums[both])


# ---------------------------------------------------------------------------
# §4.5's data criteria, through the draw (model choice 5)
# ---------------------------------------------------------------------------


def _scripted(monkeypatch: pytest.MonkeyPatch, event: Any, candidates: list[Any]) -> None:
    """Give window 0 the mask ``event`` makes and candidate w the mask ``candidates[w - 1]``.

    Each is a function of the window's shape returning ``(silent, knock)``, or ``None``.
    """

    def scripted(seq: Any, shape: Any, cell: Any, magnitude: float, arm: bool, model: Any) -> Any:
        w = int(seq.entropy[-1])
        maker = event if w == 0 else candidates[(w - 1) % len(candidates)]
        return None if maker is None else maker(shape)

    monkeypatch.setattr(bc, "_missing", scripted)


def _silent(n: int) -> Any:
    def make(shape: Any) -> Any:
        silent = np.zeros(shape[1], dtype=bool)
        silent[:n] = True
        return silent, np.zeros(shape, dtype=bool)

    return make


def _knocked(n: int) -> Any:
    """Knock ``n`` cells out spread so that every second keeps a reporting egg."""

    def make(shape: Any) -> Any:
        seconds, eggs = shape
        order = [((j + 5 * e) % seconds, e) for j in range(seconds) for e in range(eggs)]
        knock = np.zeros(shape, dtype=bool)
        for s, e in order[:n]:
            knock[s, e] = True
        assert knock.any(axis=0).sum() <= eggs and not knock.all(axis=1).any()
        return np.zeros(eggs, dtype=bool), knock

    return make


class TestTheCriteriaThroughTheDraw:
    """Oracle: §4.5's tolerances as the pre-registration states them, read on scripted windows."""

    def test_criterion_3_refuses_three_eggs_apart_and_takes_two(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        held = _gathered(monkeypatch)
        _scripted(monkeypatch, _silent(0), [_silent(3), _silent(2)])
        g = _geometry(2)
        data = bc.simulate(
            g, 0, bc.Cell("null"), 0.0, 0, views=frozenset(), t_seconds=SECONDS, model=_matched(g)
        )
        # Candidates alternate: three silent (refused), two silent (matched), ten of each read.
        assert data.windows["candidates_refused"]["criterion_3"] == 2 * bc.BASELINES_PER_EVENT
        assert all(len(b.egg_ids) == len(EGGS) - 2 for _, bs in held for b in bs)
        assert data.windows["events_full"] == 2

    def test_criterion_5_takes_a_coverage_exactly_a_tenth_apart_and_refuses_one_cell_more(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cells = SECONDS * len(EGGS)  # 720
        held = _gathered(monkeypatch)
        # The event's coverage is 0.9; a candidate at 0.8 is exactly 0.10 away, one at
        # 0.8 − 1/720 is past it.
        _scripted(
            monkeypatch, _knocked(cells // 10), [_knocked(cells // 5 + 1), _knocked(cells // 5)]
        )
        g = _geometry(2)
        data = bc.simulate(
            g, 0, bc.Cell("null"), 0.0, 0, views=frozenset(), t_seconds=SECONDS, model=_matched(g)
        )
        assert data.windows["candidates_refused"]["criterion_5"] == 2 * bc.BASELINES_PER_EVENT
        assert sum(data.windows["candidates_refused"].values()) == 2 * bc.BASELINES_PER_EVENT
        assert all(int((~b.valid_mask).sum()) == cells // 5 for _, bs in held for b in bs)

    def test_the_harness_reads_criterion_3_through_production_s_predicate(self) -> None:
        # The call site's reading at the boundary, for the mutation that turns <= into <.
        target = bc.match_target(WindowCells(SECONDS, EGGS, SECONDS * 12, np.ones(SECONDS, bool)))
        for apart, refused in ((2, None), (3, "criterion_3")):
            eggs = EGGS[apart:]
            cells = WindowCells(SECONDS, eggs, SECONDS * len(eggs), np.ones(SECONDS, bool))
            assert bc.candidate_refusal(target, cells) == refused


# ---------------------------------------------------------------------------
# An event short of ten, or with none (model choice 7)
# ---------------------------------------------------------------------------


class TestAShortOrUnmatchedEvent:
    """Oracle: production's rule, "Fewer than ten are all used and flagged, and none leaves the
    window unmatched" (``eventset.matching``), and the contrast keeps "the windows with at least
    one baseline" (``supervised.phase3.driver._with_baselines``)."""

    def test_an_event_no_candidate_matches_leaves_the_contrast_and_is_counted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _scripted(monkeypatch, _silent(0), [_silent(3)])
        g = _geometry(3)
        data = bc.simulate(
            g,
            0,
            bc.Cell("null"),
            0.0,
            0,
            views=frozenset(),
            t_seconds=SECONDS,
            model=_matched(g, pool=25),
        )
        assert data.dropped == [0, 1, 2] and data.event_ids == []
        assert data.windows["events_unmatched"] == 3
        # Each event's whole pool was read, and no further.
        assert data.windows["candidates_read"] == 3 * 25

    def test_an_event_short_of_ten_keeps_the_baselines_it_has(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        held = _gathered(monkeypatch)
        # One candidate in five matches; a pool of 20 gives four.
        _scripted(monkeypatch, _silent(0), [_silent(0), *[_silent(3)] * 4])
        g = _geometry(2)
        data = bc.simulate(
            g,
            0,
            bc.Cell("null"),
            0.0,
            0,
            views=frozenset(),
            t_seconds=SECONDS,
            model=_matched(g, pool=20),
        )
        assert data.event_ids == [0, 1] and data.dropped == []
        assert [len(bs) for _, bs in held] == [4, 4]
        assert data.windows["events_short"] == 2 and data.windows["events_full"] == 0

    def test_an_event_window_over_the_bar_leaves_before_it_is_matched(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cells = SECONDS * len(EGGS)
        # 31% null: over §4.2's bar. Exactly 30% is admitted.
        over = round(0.31 * cells)
        _scripted(monkeypatch, _knocked(over), [_knocked(over)])
        g = _geometry(2)
        data = bc.simulate(
            g, 0, bc.Cell("null"), 0.0, 0, views=frozenset(), t_seconds=SECONDS, model=_matched(g)
        )
        assert data.windows["events_null_fraction"] == 2 and data.windows["candidates_read"] == 0
        _scripted(monkeypatch, _knocked(3 * cells // 10), [_knocked(3 * cells // 10)])
        at = bc.simulate(
            g, 0, bc.Cell("null"), 0.0, 0, views=frozenset(), t_seconds=SECONDS, model=_matched(g)
        )
        assert at.windows["events_null_fraction"] == 0 and at.windows["events_full"] == 2


# ---------------------------------------------------------------------------
# The missing-data nulls are matched too
# ---------------------------------------------------------------------------


def test_a_missing_data_null_s_baselines_are_matched_against_its_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oracle: criterion 3, read on what the battery is handed: every baseline within ±2 active
    eggs of its event, though the null silences a fifth of each window's eggs independently."""
    held = _gathered(monkeypatch)
    g = _geometry(8)
    data = bc.simulate(
        g,
        0,
        bc.Cell("missing_null_outage", rate=0.25),
        0.25,
        0,
        views=frozenset(),
        t_seconds=SECONDS,
        model=_matched(g),
    )
    assert data.windows["candidates_refused"]["criterion_3"] > 0
    assert held and all(abs(len(b.egg_ids) - len(e.egg_ids)) <= 2 for e, bs in held for b in bs)


# ---------------------------------------------------------------------------
# §6.9.4 runs in the null cell under a background
# ---------------------------------------------------------------------------


class TestSection694RunsInTheNull:
    """Oracle: the shared battery's rule, §6.9.4's p computed where a window misses a trial."""

    def _rows(self, monkeypatch: pytest.MonkeyPatch, model: Any) -> tuple[Any, int]:
        monkeypatch.setattr(bc, "N_BOOT", 50)
        calls = []
        real = bc.timing_joint_linear_p

        def counted(*a: Any, **k: Any) -> float:
            calls.append(1)
            return float(real(*a, **k))

        monkeypatch.setattr(bc, "timing_joint_linear_p", counted)
        g = _geometry(5)
        plan = {"geometries": [bc.geometry_to_json(g)], "cells": [], **bc.model_entries(model)}
        rows = bc.run_block(plan, {}, {"geometry": NAME, "cell": "null", "first": 0, "last": 1})
        return rows[0], len(calls)

    def test_at_no_background_it_is_not_run(self, monkeypatch: pytest.MonkeyPatch) -> None:
        row, calls = self._rows(monkeypatch, _matched(_geometry(5)))
        assert calls == 0 and row["timing_p"] == 1.0 and row["timing_archive"] == "not_supported"

    def test_under_the_gating_background_it_runs_and_its_p_is_read(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The owner's gating background of 2026-12-09, (0.01, 0.01).
        row, calls = self._rows(monkeypatch, _matched(_geometry(5), cell=0.01, outage=0.01))
        assert calls == 1 and 0.0 < row["timing_p"] <= 1.0
        assert row["events_dropped"] == 0
        assert row["windows"]["events"] == 5
        assert row["background"] == {"cell": 0.01, "outage": 0.01}


# ---------------------------------------------------------------------------
# The plan's model, the pools and the matching share
# ---------------------------------------------------------------------------


class TestThePlansModel:
    """Oracle: the decision's terms, a plan states its background and its pools together."""

    def test_neither_reads_the_design_runs_model(self) -> None:
        assert bc.plan_model({}) is bc.DESIGN_MODEL

    @pytest.mark.parametrize(
        "plan",
        [
            {"background": {"cell": 0.0, "outage": 0.0}},
            {"candidate_pools": {"tuning": {}, "main": {}}},
            {
                "background": {"cell": True, "outage": 0.0},
                "candidate_pools": {"tuning": {}, "main": {}},
            },
            {
                "background": {"cell": 1.0, "outage": 0.0},
                "candidate_pools": {"tuning": {}, "main": {}},
            },
            {"background": {"cell": 0.0}, "candidate_pools": {"tuning": {}, "main": {}}},
            {"background": {"cell": 0.0, "outage": 0.0}, "candidate_pools": {"main": {}}},
            {
                "background": {"cell": 0.0, "outage": 0.0},
                "candidate_pools": {"tuning": {}, "main": {"1": -1}},
            },
        ],
    )
    def test_a_plan_stating_it_wrongly_is_refused(self, plan: dict[str, Any]) -> None:
        with pytest.raises(ValueError):
            bc.plan_model(plan)

    def test_a_plan_reads_back_its_model_and_a_record_names_its_pools(self) -> None:
        model = bc.Model(bc.Background(0.01, 0.02), {"tuning": {3: 72}, "main": {45: 1787}})
        plan = json.loads(json.dumps(bc.model_entries(model)))
        assert bc.plan_model(plan) == model
        assert model.pool(NAME, 45) == 1787 and model.pool("tuning", 3) == 72
        with pytest.raises(ValueError):
            model.pool(NAME, 3)
        other = bc.Model(bc.Background(0.01, 0.02), {"tuning": {3: 72}, "main": {45: 1786}})
        assert bc.record_entries(model)["background"] == {"cell": 0.01, "outage": 0.02}
        assert (
            bc.record_entries(model)["candidate_pools_sha256"]
            != bc.record_entries(other)["candidate_pools_sha256"]
        )
        assert bc.record_entries(bc.DESIGN_MODEL) == {}


def test_an_event_s_pool_is_the_disjoint_windows_of_its_season_weekday_and_hour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oracle: criteria 1, 2 and 4 counted by hand on one planted event, none registered beside it.

    A main-set event at noon on a Wednesday: its candidates are the days of its weekday within ±45
    days of its day of the year, in any year 2000 to 2015, each with a ±1 h band of minute starts,
    121 of them, which hold nine disjoint 900-s windows (§4.5; ``eventset.matching``'s capacity).
    """
    import types

    import gcpsig.acquisition.registry as registry
    import gcpsig.eventset.matching as matching
    import gcpsig.eventset.plan as eplan

    t = datetime(2007, 3, 14, 12, tzinfo=UTC)
    windows = {"main": [types.SimpleNamespace(event_id=7, t_start=t)], "tuning": []}
    monkeypatch.setattr(registry, "load_event_registry", lambda path: None)
    monkeypatch.setattr(
        eplan,
        "plan_event_windows",
        lambda reg: types.SimpleNamespace(of=lambda s, duration: windows[s]),
    )
    monkeypatch.setattr(matching, "registered_occupancy", lambda reg: matching.Occupancy(()))

    def near(day: date) -> bool:
        # Calendar days to the nearest date numbered the event's day of the year, that year or
        # either side.
        doy = t.timetuple().tm_yday
        anchors = [
            date(y, 1, 1) + timedelta(days=doy - 1) for y in (day.year - 1, day.year, day.year + 1)
        ]
        return min(abs((day - a).days) for a in anchors) <= 45

    days = [
        date(2000, 1, 1) + timedelta(days=i)
        for i in range((date(2015, 12, 31) - date(2000, 1, 1)).days + 1)
    ]
    qualifying = [d for d in days if d.weekday() == t.weekday() and near(d)]
    pools = bc.candidate_pools(Path("unread"))
    assert pools == {"tuning": {}, "main": {7: 9 * len(qualifying)}}
    assert 1_800 < pools["main"][7] < 1_900


def test_the_matching_share_is_each_power_replicate_s_own() -> None:
    """Oracle: the power task's own replicate at that magnitude, drawn through ``simulate``."""
    g = _geometry(4)
    model = _matched(g, cell=0.01, outage=0.02)
    plan = {"geometries": [bc.geometry_to_json(g)], "cells": [], **bc.model_entries(model)}
    cell = bc.Cell("missing_outage")
    out = bc.matching_shares(plan, NAME, cell, [0.1, 0.4], 3)
    assert out["background"] == {"cell": 0.01, "outage": 0.02}
    for m in (0.1, 0.4):
        got = out["by_magnitude"][repr(m)]
        drawn = [
            bc.simulate(g, 0, cell, m, r, views=frozenset(), model=model).windows for r in range(3)
        ]
        assert got["windows"] == drawn
        assert got["events_full_share_mean"] == pytest.approx(
            np.mean([w["events_full"] / w["events"] for w in drawn])
        )
    # One replicate from ``first``, as the lock-in's ladder tasks read them (amendment 2026-12-09,
    # eleventh entry): replicate 2's own draw, the third of the three above.
    one = bc.matching_shares(plan, NAME, cell, [0.4], 1, first=2)
    assert one["first"] == 2 and one["by_magnitude"]["0.4"]["windows"] == [
        bc.simulate(g, 0, cell, 0.4, 2, views=frozenset(), model=model).windows
    ]
    # A design run's plan matches no baseline, so it has no share to read.
    with pytest.raises(ValueError):
        bc.matching_shares({"geometries": plan["geometries"], "cells": []}, NAME, cell, [0.1], 1)
