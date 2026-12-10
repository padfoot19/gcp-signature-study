"""§9.4's period reading: §6.9.4's per-cell arm's top is read on the tile's whole null share.

Amendment 2026-12-11 (second entry), on ``scripts/study1_period_battery_calibration.py``: "On the
period reading, which matches no baseline, the range ends at §4.2's bar, read on a tile's whole
null share, the arm and the battery's 1% cell background together: (0, 0.29/0.99], about 0.2929,
where 1 − (1 − m)(0.99) reaches 0.30", and "The code. ... the per-cell top is read on the tile's
whole null share, (0.30 − b_cell)/(1 − b_cell), from the run's own background, so the two cannot
drift apart. A design run without background keeps 0.30, as recorded."

Oracles, by class:

- **The lock's top**: the decided text's 0.29/0.99 and the identity 1 − (1 − top)(1 − b) = 0.30,
  read where the lock's sizing is built: the lock-in driver's period design
  (``scripts/study1_battery_lockin.py``, ``period_step_design``) and the ``task --part size`` and
  ``size`` steps through ``main``, whose draws a spy records.
- **A design run**: the harness's grid as it stood at ``5283a3c1``, copied here
  (:data:`_GRID_RANGE_AT_5283A3C1`, :func:`_grid_at_5283a3c1`), and every file the design and the
  two sizing steps write, compared byte for byte both ways through ``main`` (the pattern of
  ``test_period_battery_sizing_reads.py``). This pins a byte-identity on the machine it runs on: it
  is a change-detector against the old grid, paired with the exact equalities of the grids.
- **Through the harness**: production's tile admission (``period_rule.tile_passes``, as
  ``kept_block`` reads it) on tiles the harness draws. At the top a tile's expected null share is
  the bar exactly, so a tile passes about half the time; at 0.30 under the 1% background its cells
  are null at 0.307, and the exact binomial gives P(pass) = 2.8 × 10⁻³ at 37 eggs
  (``docs/alternatives_diagnostics.md`` 2026-12-11, whose probe this follows).
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised import period_rule as pr
from tests.controls.runners.test_period_battery_calibration_driver import (
    _fresh,
    _geometry,
    driver,
)

cal = driver.cal
_HEAD = "abc1234"
#: The lock plan's background (amendment 2026-12-09, tenth entry): 1% of cells, 1% of eggs.
_LOCK_BACKGROUND = cal.Background(0.01, 0.01)
_TOP = 0.29 / 0.99

#: ``GRID_RANGE`` at ``5283a3c1``, the commit before this change, copied here.
_GRID_RANGE_AT_5283A3C1: dict[str, tuple[float, float]] = {
    "family": (1e-3, 4.0),
    "population": (2e-4, 1.0),
    "category": (1e-6, 0.5),
    "missing_cell": (1e-3, 0.30),
    "missing_outage": (5e-3, 0.95),
}


def _grid_at_5283a3c1(kind: str, background: Any = None) -> list[float]:
    """``grid`` at ``5283a3c1``: 12 log-spaced points of the kind's range; it read no background."""
    lo, hi = _GRID_RANGE_AT_5283A3C1[kind]
    return [float(v) for v in np.geomspace(lo, hi, 12)]


def _small() -> Any:
    """Three events of the driver tests' geometry, a tile each: both families, all categories."""
    g = _geometry()
    return driver.PeriodGeometry(
        cal.Geometry(g.geometry.name, g.geometry.events[:3], g.geometry.log_population),
        (1, 1, 1),
    )


def _run(argv: list[str], monkeypatch: pytest.MonkeyPatch) -> int:
    """Run one step through ``main`` as a fresh process would."""
    _fresh(monkeypatch, driver)
    monkeypatch.setattr(sys, "argv", ["study1_period_battery_calibration.py", *argv])
    return int(driver.main())


def _size_through_main(
    plan: Path, out: Path, n: int, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    """Run the plan's ``n`` sizing tasks and its ``size`` step through ``main``; return the sizing."""
    records = out / "records"
    for i in range(n):
        argv = ["task", "--plan", str(plan), "--part", "size", "--index", str(i)]
        assert _run([*argv, "--out", str(records)], monkeypatch) == 0
    sized = out / "sized.json"
    argv = ["size", "--plan", str(plan), "--records", str(records), "--out", str(sized)]
    assert _run(argv, monkeypatch) == 0
    doc: dict[str, Any] = json.loads(sized.read_text(encoding="utf-8"))
    return doc


@pytest.fixture(autouse=True)
def _one_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(driver, "start_state", lambda path: _HEAD)
    monkeypatch.setattr(driver, "unmoved", lambda commit, path: None)


class TestTheLocksTopIsTheBarOnTheWholeNullShare:
    def test_the_lock_s_period_design_states_it(self, tmp_path: Path) -> None:
        """The design the lock-in driver writes for the period harness, under the lock plan's
        (0.01, 0.01): its ``grid_range`` ends the per-cell arm at 0.29/0.99, and the harness's grid
        under the background it states ends there too."""
        from tests.controls.runners import test_battery_lockin_driver as lt

        lock = lt._lock(tmp_path)
        lock["plan"]["background"] = _LOCK_BACKGROUND.to_json()
        period = lt.d.period
        design = lt.d.period_step_design(lock, dict(PROVISIONAL_MINIMUMS), _geometry())
        assert period.background_of(design) == _LOCK_BACKGROUND
        low, top = design["grid_range"]["missing_cell"]
        assert low == 1e-3
        assert top == pytest.approx(_TOP, abs=1e-15)
        assert 1.0 - (1.0 - top) * (1.0 - 0.01) == pytest.approx(0.30, abs=1e-15)
        assert period.grid("missing_cell", period.background_of(design))[-1] == top
        # It reads back: the harness writes the same range for the design it is given, or refuses.
        period.read_design(design)

    def test_the_sizing_steps_draw_and_compose_the_arm_on_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``main``: ``task --part size`` draws the per-cell arm's tiles at its grid under
        the design's background, and ``size`` composes its sizing on the same points, so a cell
        the medians do not reach is unreachable at 0.29/0.99. A spy on ``tile_window`` records
        every magnitude the arm was drawn at."""
        design = driver.design_record(
            _geometry(),
            central_sha256="x" * 64,
            calendar_sha256=None,
            sizing_replicates=2,
            cells=["missing_cell"],
            background=_LOCK_BACKGROUND,
        )
        plan = tmp_path / "design.json"
        plan.write_text(json.dumps(design), encoding="utf-8")
        drawn: list[float] = []
        real = driver.tile_window

        def spy(spec: Any, cell: Any, magnitude: float, *args: Any, **kwargs: Any) -> Any:
            if cell.kind == "missing_cell":
                drawn.append(magnitude)
            return real(spec, cell, magnitude, *args, **kwargs)

        monkeypatch.setattr(driver, "tile_window", spy)
        sized = _size_through_main(plan, tmp_path, 2, monkeypatch)
        want = [float(v) for v in np.geomspace(1e-3, _TOP, driver.GRID_POINTS)]
        assert sorted(set(drawn)) == pytest.approx(want, rel=1e-12)
        assert max(drawn) == pytest.approx(_TOP, abs=1e-15)
        cell = sized["cells"]["missing_cell"]
        assert cell["grid"] == pytest.approx(want, rel=1e-12)
        assert cell["grid"][-1] == pytest.approx(_TOP, abs=1e-15)
        if cell["status"] == "unreachable":
            assert cell["magnitude"] == pytest.approx(_TOP, abs=1e-15)

    def test_a_cell_background_that_leaves_the_arm_no_range_is_refused(self) -> None:
        """At a cell rate of (0.30 − 0.001)/0.999, about 0.2993, the top meets the grid's bottom,
        0.001, and above the bar it is negative: no design is written under either (the plan
        step's and the lock-in driver's call), and one just below is."""

        def design(cell: float) -> Any:
            return driver.design_record(
                _geometry(),
                central_sha256="x" * 64,
                calendar_sha256=None,
                background=cal.Background(cell, 0.0),
            )

        for cell in (0.2995, 0.30, 0.40):
            with pytest.raises(ValueError):
                design(cell)
        top = design(0.29)["grid_range"]["missing_cell"][1]
        assert top == pytest.approx(0.01 / 0.71, rel=1e-12)
        assert 1.0 - (1.0 - top) * (1.0 - 0.29) == pytest.approx(0.30, abs=1e-15)


class TestADesignRunIsAsItWas:
    """A design run, with no background, keeps 0.30, as recorded (amendment 2026-12-11, second
    entry): its grids and every file its sizing writes are ``5283a3c1``'s."""

    @pytest.mark.parametrize("background", [None, cal.Background(0.0, 0.02)])
    def test_its_grids_are_5283a3c1_s_to_the_bit(self, background: Any) -> None:
        """Without a cell background, the outage-only background included: a silent egg delivers
        no cell, so it never moves the top."""
        assert driver.cell_top(background) == 0.30
        assert driver.grid_range(background) == _GRID_RANGE_AT_5283A3C1
        for kind in _GRID_RANGE_AT_5283A3C1:
            assert driver.grid(kind, background) == _grid_at_5283a3c1(kind)

    def test_every_file_its_sizing_writes_is_5283a3c1_s(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The design, both sizing records but their ``provenance`` (host, clock and memory, which
        no two runs share), and the sizing composition, byte for byte: once as the harness is, and
        once with ``5283a3c1``'s grid in place of the two this change made background-aware."""

        def write(way: str) -> Path:
            design = driver.design_record(
                _small(), central_sha256="x" * 64, calendar_sha256=None, sizing_replicates=2
            )
            plan = tmp_path / way / "design.json"
            plan.parent.mkdir()
            plan.write_text(json.dumps(design), encoding="utf-8")
            _size_through_main(plan, tmp_path / way, 2, monkeypatch)
            return tmp_path / way

        with monkeypatch.context() as patch:
            patch.setattr(driver, "grid", _grid_at_5283a3c1)
            patch.setattr(driver, "grid_range", lambda background: dict(_GRID_RANGE_AT_5283A3C1))
            before = write("before")
        after = write("after")
        names = sorted(p.relative_to(before).as_posix() for p in before.rglob("*.json"))
        assert names == sorted(p.relative_to(after).as_posix() for p in after.rglob("*.json"))
        assert names == [
            "design.json",
            "records/size_r0000.json",
            "records/size_r0001.json",
            "sized.json",
        ]
        for name in ("design.json", "sized.json"):
            assert (after / name).read_bytes() == (before / name).read_bytes()
        for name in names[1:3]:
            old = json.loads((before / name).read_text(encoding="utf-8"))
            new = json.loads((after / name).read_text(encoding="utf-8"))
            assert set(old.pop("provenance")) == set(new.pop("provenance"))
            assert json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)
        # Not saturated: the arm's points read different statistics, and its grid ends at the bar.
        sized = json.loads((after / "sized.json").read_text(encoding="utf-8"))
        assert sized["cells"]["missing_cell"]["grid"][-1] == 0.30
        assert len(set(sized["cells"]["missing_cell"]["medians"])) > 1


class TestTilesAtTheTopPassAboutHalfTheTime:
    """Through the harness: tiles of 37 eggs drawn by ``tile_window`` at the per-cell arm's top
    under the lock's background, admitted by production's ``period_rule.tile_passes`` as
    ``kept_block`` admits them. Seeds as the 2026-12-11 probe's, ``SeedSequence([20261211, 37,
    i])``, i < 300; it measured 168 of 300 at 0.2929 and 1 of 300 at 0.30."""

    @staticmethod
    def _share(magnitude: float, n_eggs: int = 37, n_tiles: int = 300) -> float:
        spec = cal.EventSpec(
            event_id=1,
            t_start=datetime(2005, 1, 1, tzinfo=UTC),
            eggs=tuple(range(1, n_eggs + 1)),
            families=("other",) * n_eggs,
            units=(None,) * n_eggs,
            category="x",
        )
        cell = cal.Cell("missing_cell")
        passed = 0
        for i in range(n_tiles):
            seq = np.random.SeedSequence([20261211, n_eggs, i])
            window = driver.tile_window(
                spec, cell, magnitude, [0.0] * n_eggs, seq, background=_LOCK_BACKGROUND
            )
            passed += pr.tile_passes(cal.window_cells(window), tau=driver.TAU)
        return passed / n_tiles

    def test_at_the_top_about_half_pass_and_at_0_30_almost_none(self) -> None:
        top = driver.grid("missing_cell", _LOCK_BACKGROUND)[-1]
        assert 0.40 <= self._share(top) <= 0.70
        assert self._share(0.30) < 0.02
