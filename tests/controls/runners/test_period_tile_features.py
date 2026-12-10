"""The period arms of §6.8.6 and §6.8.7 read the tile features without the floors' triples.

Until 2026-12-10 ``genuineness_validation_period.event_block_sums`` and
``period_reading.event_block`` called ``period_floors.tile_readings`` and kept its ``[0]``: every
tile's registered M_b triple was computed and thrown away (``docs/optimization_ledger.md`` row 29,
its cost in ``docs/phase2_diagnostics.md`` 2026-12-10, second entry). Both now call
``period_floors.tile_features``, which ``tile_readings`` calls too, so the floors' features and
the arms' are one function's.

**Oracle.** :func:`_before`, ``tile_readings`` as it stood at ``8ed661db``, copied here: the tiles
as all-valid windows (``power_sweep._windows_from_trial_sums``), production's
``stack_window_features``, and the triples by ``registered_triple``. Every comparison is
``tobytes()`` equality (claim class byte-identical).

**The call sites** (``docs/testing_instructions.md`` §2.5): with ``registered_triple`` made to raise
where the floors read it, the two arms still run and ``tile_readings`` does not, so an arm put back
on ``tile_readings(...)[0]`` fails here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.network.phase5 import registered_triple
from gcpsig.paths.features import stack_window_features
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

F64 = npt.NDArray[np.float64]


def _before(trials: Any, *, depth: int, tau: int) -> tuple[F64, F64]:
    """``period_floors.tile_readings`` at ``8ed661db``."""
    windows = _windows_from_trial_sums(np.ascontiguousarray(trials.transpose(1, 0, 2)))
    features = np.asarray(stack_window_features(windows, tau=tau, depth=depth), dtype=np.float64)
    triples = np.stack([registered_triple(w) for w in windows])
    return features, triples


def _same(a: Any, b: Any) -> bool:
    x, y = np.asarray(a), np.asarray(b)
    return x.shape == y.shape and x.dtype == y.dtype and x.tobytes() == y.tobytes()


def _trials(seed: int, tiles: int, eggs: int) -> Any:
    return np.random.default_rng(seed).binomial(200, 0.5, (tiles, 900, eggs)).astype(np.float32)


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


#: Event 1 of three tiles, the window its middle one; event 2 of two.
_CALENDAR = [_w(1, "2010-03-01 10:00:00", 2_700), _w(2, "2010-04-01 12:00:00", 1_800)]


def _blocks_bytes(blocks: Any) -> list[bytes]:
    return [
        part
        for b in (blocks if isinstance(blocks, list) else [blocks])
        for part in (b.sums.tobytes(), b.squares.tobytes(), np.asarray(b.n_tiles).tobytes())
    ]


class TestTheFeaturesAreTheFloors:
    @pytest.mark.parametrize(
        ("tiles", "eggs", "depth", "tau"), [(1, 4, 5, 3), (3, 12, 5, 3), (2, 30, 6, 15)]
    )
    def test_tile_features_is_the_floors_features_to_the_byte(
        self, tiles: int, eggs: int, depth: int, tau: int
    ) -> None:
        trials = _trials(tiles * eggs, tiles, eggs)
        want, triples = _before(trials, depth=depth, tau=tau)
        assert _same(pf.tile_features(trials, depth=depth, tau=tau), want)
        got_f, got_t = pf.tile_readings(trials, depth=depth, tau=tau)
        assert _same(got_f, want) and _same(got_t, triples)


@pytest.fixture
def before(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[], Any]], tuple[Any, int]]:
    """Run an entry point with each arm's feature call as it stood: the floors' readings' ``[0]``."""

    def run(entry: Callable[[], Any]) -> tuple[Any, int]:
        calls = 0

        def tile_readings_first(trials: Any, *, depth: int, tau: int, feature_form: str) -> F64:
            # The arms pass their form since amendment 2026-12-10 (sixth entry); called at their
            # default it is iisignature, the form the oracle computes.
            assert feature_form == FEATURE_FORM_IISIGNATURE
            nonlocal calls
            calls += 1
            return _before(trials, depth=depth, tau=tau)[0]

        with monkeypatch.context() as patch:
            patch.setattr(pf, "tile_features", tile_readings_first)
            out = entry()
        return out, calls

    return run


def _no_triples(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*args: Any, **kwargs: Any) -> F64:
        raise AssertionError("a registered triple was computed")

    monkeypatch.setattr(pf, "registered_triple", refused)


class TestTheGenuinenessArm:
    @staticmethod
    def _schedules() -> list[Any]:
        return [_trials(50 + j, 2, 5) for j in range(6)]

    def test_its_blocks_are_the_same_bytes(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]]
    ) -> None:
        schedules = self._schedules()
        old, calls = before(lambda: gv.event_block_sums(schedules))
        assert calls == 6 * (1 + 5)
        assert _blocks_bytes(gv.event_block_sums(schedules)) == _blocks_bytes(old)

    def test_it_computes_no_triple(self, monkeypatch: pytest.MonkeyPatch) -> None:
        schedules = self._schedules()
        _no_triples(monkeypatch)
        with pytest.raises(AssertionError):
            pf.tile_readings(schedules[0], depth=5, tau=3)
        assert len(gv.event_block_sums(schedules)) == 1 + 5


class TestThePeriodReadingArm:
    @staticmethod
    def _entry(placement: str) -> Callable[[], Any]:
        layouts, _ = reading.event_layouts(_CALENDAR, rejected=[])
        layout = next(lay for lay in layouts if lay.event_id == 1)
        central = np.random.default_rng(60).binomial(200, 0.5, (900, 4)).astype(np.float32)
        return lambda: reading.event_block(
            layout, central, placement, 0.05, 4, np.random.SeedSequence(61)
        )

    @pytest.mark.parametrize("placement", ["window", "field"])
    def test_its_block_is_the_same_bytes(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]], placement: str
    ) -> None:
        old, calls = before(self._entry(placement))
        assert calls == 6
        assert _blocks_bytes(self._entry(placement)()) == _blocks_bytes(old)

    def test_it_computes_no_triple(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _no_triples(monkeypatch)
        with pytest.raises(AssertionError):
            pf.tile_readings(_trials(62, 1, 4), depth=5, tau=3)
        assert self._entry("window")().sums.shape == (1, 6, 1364)
