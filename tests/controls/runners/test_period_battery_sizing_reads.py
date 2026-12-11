"""§9.4's period sizing reads a tile drawn the same at the next grid point once, to the same bytes.

``scripts/study1_period_battery_calibration.py``'s ``run_sizing`` draws every event tile at each of
the 12 grid points of each power cell. A cell injects only its events' tiles, so an event it does
not inject (a category cell's other categories, a family cell's event holding none of the family's
eggs, the population cell's event with no populated egg) is drawn the same at every point, and was
read again at each until 2026-12-10. It is now read once and its reading reused
(``same_window``; ``docs/optimization_ledger.md`` row 30). The claim is byte-identical.

**Oracle.** :func:`_reference_run_sizing`, ``run_sizing`` as it stood at ``8ed661db``, copied here:
every tile drawn and read at every point. It calls only the driver's helpers this change leaves as
they were (``tile_window``, ``_tile``, ``kept_block``, ``_reader``, ``grid``, ``_seed``, ``slot``).
``grid`` has read the design's background since amendment 2026-12-11 (second entry), which moved
the per-cell arm's top under a background; the reference passes it the background ``run_sizing``
does, so both read the same points.

**Through the entry point.** The driver's ``task --part size`` and ``size`` steps through ``main``,
both ways (the reference at ``run_sizing``), every file compared: each record whole but its
``provenance`` (host, start time, wall time and memory, which no two runs share), and the sizing
composition byte for byte.

**The call site** (``docs/testing_instructions.md`` §2.5): the reuse cannot change a number, so the
equalities cannot see it go; a spy on the reads counts them, and a sizing that read every tile
again fails there.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives import period_battery as pb
from tests.controls.runners.test_period_battery_calibration_driver import _fresh, driver

cal = driver.cal

#: §9.4's lock plan's power cells (``battery_lockin.power_cells`` over its three tests), and the
#: plain null.
_CELLS = [
    "family:PEAR_portable",
    "family:Mindsong",
    "family:Orion",
    "population",
    "category:broadcast_synchronous",
    "category:diffuse_onset",
    "category:scheduled_low_broadcast",
    "missing_cell",
    "missing_outage",
    "null",
]
_HEAD = "abc1234"


def _geometry() -> Any:
    """Four events, one or two tiles, built so each kind of cell leaves an event uninjected.

    Event 100 holds only Mindsong eggs (no Orion, no PEAR_portable); 101 Mindsong and Orion; 102
    PEAR_portable and Orion, its eggs unpopulated (x100 = 0, the population cell's no-op); 103 all
    three. Categories cycle through §6.9.3's three, so each category cell injects one or two.
    """
    families = [
        ("Mindsong",) * 8,
        ("Mindsong",) * 4 + ("Orion",) * 4,
        ("PEAR_portable",) * 4 + ("Orion",) * 4,
        ("Mindsong",) * 3 + ("Orion",) * 3 + ("PEAR_portable",) * 2,
    ]
    events = []
    for k in range(4):
        eggs = tuple(range(10 * k + 1, 10 * k + 9))
        events.append(
            cal.EventSpec(
                event_id=100 + k,
                t_start=datetime(2006, 3, 1 + k, 12, tzinfo=UTC),
                eggs=eggs,
                families=families[k],
                units=tuple((e, 1.0 * e, 2.0) for e in eggs),
                category=ec.CATEGORIES[k % 3],
            )
        )
    units = {u: 0.5 + 0.01 * u[0] for e in events if e.event_id != 102 for u in e.units}
    return driver.PeriodGeometry(
        cal.Geometry("main_thinned", tuple(events), {100.0: units, 50.0: units, 200.0: units}),
        (1, 2, 1, 2),
    )


def _design(background: Any) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        _geometry(),
        central_sha256="x" * 64,
        calendar_sha256=None,
        sizing_replicates=2,
        power_replicates=2,
        null_replicates=2,
        c_phi=0.5,
        keep_floor=4.5e-6,
        flip_floor=3.1e-6,
        cells=_CELLS,
        background=background,
    )
    return design


def _reference_run_sizing(
    geometry: Any,
    replicate: int,
    *,
    halves: Any = ("keep",),
    background: Any = None,
) -> dict[str, dict[str, list[float | None]]]:
    """``run_sizing`` at ``8ed661db``: every event tile drawn and read at every grid point."""
    world = cal.NO_BACKGROUND if background is None else background
    read = driver._reader(geometry, battery=False)
    r = driver.SIZING_BASE + replicate
    null = cal.Cell("null")
    accs = {
        (c.name, g): pb.PeriodAccumulator(families=())
        for c in driver.CELLS["power"]
        for g in range(driver.GRID_POINTS)
    }
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = driver._x100(geometry, spec)
        shadows = [
            [
                driver._tile(
                    read,
                    driver.tile_window(
                        spec,
                        null,
                        0.0,
                        x100,
                        driver._seed(driver.SHADOW_SLOT, r, k, i, j),
                        background=world,
                    ),
                )
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        for cell in driver.CELLS["power"]:
            for g, m in enumerate(driver.grid(cell.kind, background)):
                events = [
                    driver._tile(
                        read,
                        driver.tile_window(
                            spec,
                            cell,
                            m,
                            x100,
                            driver._seed(driver.slot(cell), r, k, i, 0),
                            background=world,
                        ),
                    )
                    for i in range(n)
                ]
                kept, _ = driver.kept_block([[events[i], *shadows[i]] for i in range(n)])
                accs[(cell.name, g)].add_block(spec.event_id, kept)
    out: dict[str, dict[str, list[float | None]]] = {h: {} for h in halves}
    for cell in driver.CELLS["power"]:
        values: dict[str, list[float | None]] = {h: [] for h in halves}
        for g in range(driver.GRID_POINTS):
            acc = accs[(cell.name, g)]
            stratum = pb.PeriodStratum(
                "network", tuple(range(len(acc.event_ids))), acc.network(driver.RUN["c_phi"])
            )
            for h in halves:
                values[h].append(pb.period_stratum_statistic(stratum, h, depth=driver.DEPTH))
        for h in halves:
            out[h][cell.name] = values[h]
    return out


_BACKGROUNDS = [None, cal.Background(cell=0.02, outage=0.05)]


def _injects(spec: Any, cell: Any, x100: list[float]) -> bool:
    """Whether the cell's draw of this event depends on its magnitude: the central calibration's
    ``event_trials`` redraws a family's columns, the populated eggs' columns, or a category's
    events; §6.9.4's arms mask every tile at the cell's rate."""
    if cell.kind == "family":
        return cell.stratum in spec.families
    if cell.kind == "population":
        return any(x > 0.0 for x in x100)
    if cell.kind == "category":
        return bool(spec.category == cell.stratum)
    return cell.kind in ("missing_cell", "missing_outage")


class TestTheSizingIsTheSameBytes:
    @pytest.mark.parametrize("background", _BACKGROUNDS)
    def test_each_point_reads_what_reading_every_tile_again_reads(
        self, monkeypatch: pytest.MonkeyPatch, background: Any
    ) -> None:
        driver.configure(_design(background))
        geometry = _geometry()
        for replicate in (0, 1):
            got = driver.run_sizing(
                geometry, replicate, halves=driver.HALVES, background=background
            )
            want = _reference_run_sizing(
                geometry, replicate, halves=driver.HALVES, background=background
            )
            assert json.dumps(got) == json.dumps(want)
            # Not saturated: the points read different statistics.
            assert len({v for cells in got.values() for vs in cells.values() for v in vs}) > 20

    def test_the_geometry_leaves_events_uninjected_by_every_kind_of_cell(self) -> None:
        """The fixture exercises the reuse for each kind of cell it can apply to."""
        driver.configure(_design(None))
        geometry = _geometry()
        left = {
            cell.kind
            for cell in driver.CELLS["power"]
            for spec in geometry.events
            if not _injects(spec, cell, driver._x100(geometry, spec))
        }
        assert left == {"family", "population", "category"}


class TestEachUninjectedTileIsReadOnce:
    @pytest.mark.parametrize("background", _BACKGROUNDS)
    def test_the_reads_are_the_shadows_and_each_injected_tile_at_each_point(
        self, monkeypatch: pytest.MonkeyPatch, background: Any
    ) -> None:
        driver.configure(_design(background))
        geometry = _geometry()
        calls = 0
        real = driver._tile

        def counted(read: Any, window: Any) -> Any:
            nonlocal calls
            calls += 1
            return real(read, window)

        monkeypatch.setattr(driver, "_tile", counted)
        driver.run_sizing(geometry, 0, halves=driver.HALVES, background=background)
        # Oracle: the tiles drawn here, a tile read where it differs from its draw at the cell's
        # previous point, compared by numpy's own array equality (NaN equal to NaN).
        world = cal.NO_BACKGROUND if background is None else background
        r = driver.SIZING_BASE
        want = at_most = 0
        for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
            x100 = driver._x100(geometry, spec)
            want += 5 * n
            at_most += 5 * n
            for cell in driver.CELLS["power"]:
                at_most += n * (driver.GRID_POINTS if _injects(spec, cell, x100) else 1)
                for i in range(n):
                    seq = driver._seed(driver.slot(cell), r, k, i, 0)
                    draws = [
                        driver.tile_window(spec, cell, m, x100, seq, background=world)
                        for m in driver.grid(cell.kind, background)
                    ]
                    want += 1 + sum(
                        not (
                            np.array_equal(a.trial_sums, b.trial_sums, equal_nan=True)
                            and np.array_equal(a.valid_mask, b.valid_mask)
                            and np.array_equal(a.out_of_bound, b.out_of_bound)
                        )
                        for a, b in pairwise(draws)
                    )
        assert calls == want
        # Every uninjected tile is read once; an injected one at most at every point (an arm at
        # its lowest rates can take out the same cells at two points, and is read once there too).
        assert calls <= at_most
        every = sum(
            n * (5 + driver.GRID_POINTS * len(driver.CELLS["power"])) for n in geometry.tiles
        )
        assert at_most < every

    def test_a_window_differing_in_any_field_is_another_window(self) -> None:
        geometry = _geometry()
        spec = geometry.events[1]
        cell = cal.Cell("category", ec.CATEGORIES[0])
        seq = driver._seed(1, 0, 0, 0, 0)
        a = driver.tile_window(spec, cell, 0.1, driver._x100(geometry, spec), seq)
        b = driver.tile_window(spec, cell, 0.4, driver._x100(geometry, spec), seq)
        assert driver.same_window(a, b)
        trials = a.trial_sums.copy()
        trials[0, 0] = np.nextafter(trials[0, 0], np.float32(np.inf))
        assert not driver.same_window(a, replace(a, trial_sums=trials))
        mask = a.valid_mask.copy()
        mask[5, 2] = False
        assert not driver.same_window(a, replace(a, valid_mask=mask))
        assert not driver.same_window(a, replace(a, out_of_bound=None))
        assert not driver.same_window(a, replace(a, t_start=datetime(2006, 3, 9, tzinfo=UTC)))
        assert not driver.same_window(a, replace(a, excluded_eggs=frozenset({3})))
        nan = a.trial_sums.copy()
        nan[1, 1] = np.nan
        assert driver.same_window(replace(a, trial_sums=nan), replace(a, trial_sums=nan.copy()))


class TestThroughMain:
    @staticmethod
    def _run(argv: list[str], monkeypatch: pytest.MonkeyPatch) -> int:
        _fresh(monkeypatch, driver)
        monkeypatch.setattr(sys, "argv", ["study1_period_battery_calibration.py", *argv])
        return int(driver.main())

    def _both_ways(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, background: Any
    ) -> dict[str, Path]:
        plan = tmp_path / "design.json"
        plan.write_text(json.dumps(_design(background)), encoding="utf-8")
        monkeypatch.setattr(driver, "start_state", lambda path: _HEAD)
        monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)
        out: dict[str, Path] = {}
        for way in ("before", "after"):
            with monkeypatch.context() as patch:
                if way == "before":
                    patch.setattr(driver, "run_sizing", _reference_run_sizing)
                records = tmp_path / way / "records"
                for i in range(2):
                    argv = ["task", "--plan", str(plan), "--part", "size", "--index", str(i)]
                    assert self._run([*argv, "--out", str(records)], monkeypatch) == 0
                sized = tmp_path / way / "sized.json"
                argv = ["size", "--plan", str(plan), "--records", str(records), "--out", str(sized)]
                assert self._run(argv, monkeypatch) == 0
            out[way] = tmp_path / way
        return out

    @pytest.mark.parametrize("background", _BACKGROUNDS)
    def test_every_file_the_steps_write_is_the_same(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, background: Any
    ) -> None:
        ways = self._both_ways(tmp_path, monkeypatch, background)
        before, after = ways["before"], ways["after"]
        names = sorted(p.relative_to(before).as_posix() for p in before.rglob("*.json"))
        assert names == sorted(p.relative_to(after).as_posix() for p in after.rglob("*.json"))
        assert names == ["records/size_r0000.json", "records/size_r0001.json", "sized.json"]
        for name in names[:2]:
            old = json.loads((before / name).read_text(encoding="utf-8"))
            new = json.loads((after / name).read_text(encoding="utf-8"))
            assert set(old.pop("provenance")) == set(new.pop("provenance"))
            assert json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)
        assert (after / "sized.json").read_bytes() == (before / "sized.json").read_bytes()
