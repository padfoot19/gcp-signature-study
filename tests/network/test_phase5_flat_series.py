"""A stuck egg reads as flat whatever value it is stuck at (§6.7; the owner's decision of 2026-12-09).

§6.7 leaves out of M_b and D² an egg whose series in a window has zero variance. Until the owner's
decision of 2026-12-09 (item 23 (a)), :func:`gcpsig.network.phase5.zero_variance_series` read that
as ``var == 0.0`` on the float64 z-scores, and an egg reporting one trial sum every second of a
900-s window read as zero variance at only 13 of the 41 sums from 80 to 120 (86–88, 93, 94, 97,
100, 103, 106, 107 and 112–114). At the other 28 the float variance is about 1e-30 and the egg
stayed in. The test is now exact: a series is flat when all its values are equal.

Oracles: the decision's text (all values equal is flat; anything else is not); z-scores counted by
hand, (x − 100)/√50 with a null second at 0 (§5.1), so an egg stuck at x ≠ 100 with a null second
holds two values and is not flat; and :func:`gcpsig.network.statistics.correlation_matrix`'s own
refusal, ``var == 0.0`` on the same rows, which every series it refuses must be read as flat
under. Through the real entry points: Phase 5's reading of a window and of a tile
(:func:`gcpsig.network.phase5_run.read_arm`, on ``test_phase5_zero_variance.py``'s archive with
one window altered by hand), the period rule's tile triple (:func:`gcpsig.network.phase5.
registered_triple`) and §7.8-A1's lagged correlation (:func:`gcpsig.network.lagged.lagged_eggs`,
:func:`~gcpsig.network.lagged.lagged_triple`).
"""

from __future__ import annotations

import warnings
from datetime import UTC, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.network import lagged
from gcpsig.network import phase5_run as run
from gcpsig.network.inputs import central_windows
from gcpsig.network.lagged import lag_augmented_triple
from gcpsig.network.phase5 import (
    registered_triple,
    window_without,
    zero_variance_eggs,
    zero_variance_series,
)
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3.run import HEADLINE_T
from tests.network.test_phase5_zero_variance import (
    Change,
    _altered,
    _archive,
    _columns,
    _setup,
    _tile_starts,
)

#: Stuck values the float test read as varying (measured 2026-12-09, re-run for the decision).
MISSED: tuple[float, ...] = (90.0, 95.0, 101.0)
#: Stuck values it read as flat, kept as the case both tests agree on.
CAUGHT: tuple[float, ...] = (100.0, 107.0)


def _stuck(values: dict[int, float], *, nulls: int = 0) -> Change:
    """Each column reports every second at its value, its first ``nulls`` seconds null."""

    def series(column: int) -> npt.NDArray[np.float32]:
        out = np.full(HEADLINE_T, values[column], dtype=np.float32)
        out[:nulls] = np.nan
        return out

    return lambda w: _columns(w, tuple(values), series)


def _nearly_stuck(column: int, value: float) -> Change:
    """The column reports every second at ``value`` but its last, one higher."""

    def series(_column: int) -> npt.NDArray[np.float32]:
        out = np.full(HEADLINE_T, value, dtype=np.float32)
        out[-1] = value + 1.0
        return out

    return lambda w: _columns(w, (column,), series)


def _float_test(z: npt.NDArray[np.float64]) -> npt.NDArray[np.bool_]:
    """The test before the decision, and ``correlation_matrix``'s refusal: ``var == 0.0``."""
    rows = np.ascontiguousarray(np.asarray(z).T, dtype=np.float64)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(rows.var(axis=1) == 0.0, dtype=np.bool_)


class TestTheTest:
    def test_every_stuck_trial_sum_reads_flat_where_the_float_test_read_53_of_201(self) -> None:
        """Every sum a trial can take, 0 to 200, held through a 900-s window. The float test read
        53 of the 201 as zero variance; the exact one reads all. The 13 from 80 to 120 are the
        decision's re-run."""
        sums = np.arange(201, dtype=np.float32)
        z = z_score(np.broadcast_to(sums, (900, 201)).copy())
        assert zero_variance_series(z).all()
        old = _float_test(z)
        assert int(old.sum()) == 53
        assert [int(v) for v in sums[80:121][old[80:121]]] == [
            86,
            87,
            88,
            93,
            94,
            97,
            100,
            103,
            106,
            107,
            112,
            113,
            114,
        ]

    def test_every_series_the_refusal_meets_reads_flat_and_nothing_varying_does(self) -> None:
        """The superset ``correlation_matrix`` relies on, on what Phase 5 hands it: z-scores of
        binomial trials with null seconds at 0, stuck columns among them. Mirror: no column that
        holds two values reads flat."""
        rng = np.random.default_rng(23)
        sums = rng.binomial(200, 0.5, size=(900, 300)).astype(np.float32)
        sums[:, :100] = sums[0, :100]
        sums[rng.random(sums.shape) < 0.02] = np.nan
        sums[:, 100:120] = np.nan
        z = z_score(sums)
        flat = zero_variance_series(z)
        assert (flat | ~_float_test(z)).all()
        holds_one = np.asarray([np.unique(z[:, j]).size == 1 for j in range(z.shape[1])])
        np.testing.assert_array_equal(flat, holds_one)
        assert 20 <= int(flat.sum()) < 120

    def test_a_series_with_no_rows_reads_as_not_flat_as_before(self) -> None:
        """No values: the float test's variance is NaN, so no column was flat. Kept so."""
        empty = np.zeros((0, 3), dtype=np.float64)
        np.testing.assert_array_equal(zero_variance_series(empty), [False, False, False])
        np.testing.assert_array_equal(_float_test(empty), [False, False, False])
        assert zero_variance_series(np.zeros((5, 0))).shape == (0,)

    def test_one_row_reads_flat_as_before(self) -> None:
        one = np.asarray([[0.3, -1.2]])
        np.testing.assert_array_equal(zero_variance_series(one), [True, True])
        np.testing.assert_array_equal(_float_test(one), [True, True])


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """``test_phase5_zero_variance.py``'s archive with no egg out of bound; its event at 01:00."""
    setup = _setup(_archive(tmp_path_factory.mktemp("flat"), ()))
    setup["first"] = next(w for w, _ in setup["prepared"].matched if w.t_start.hour == 1)
    setup["order"] = [w.event_id for w, _ in setup["prepared"].matched]
    return setup


class TestPhase5:
    def _read(self, plain: dict[str, Any], change: Change) -> run.Phase5Arm:
        source = run.window_source(plain["archive"])
        return run.read_arm(
            plain["prepared"], plain["config"], _altered(source, plain["first"].t_start, change)
        )

    def _expected(self, plain: dict[str, Any], n: int) -> list[int]:
        out = [0] * len(plain["prepared"].matched)
        out[plain["order"].index(plain["first"].event_id)] = n
        return out

    @pytest.mark.parametrize("values", [MISSED[:2], MISSED[1:], CAUGHT])
    def test_eggs_stuck_at_one_value_are_left_out_of_the_event_s_matrices(
        self, plain: dict[str, Any], values: tuple[float, float]
    ) -> None:
        """Eggs 2 and 3 report every second at one sum each, sums the float test read as varying
        (90, 95, 101) and two it read as flat (100, 107): each pair is left out of the event's
        window, counted there alone, and the record states it. Eggs 1 and 4 remain, so the window
        is read."""
        arm = self._read(plain, _stuck({1: values[0], 2: values[1]}))
        expected = self._expected(plain, 2)
        assert list(arm.central.event_eggs_left_out) == expected
        assert set(arm.central.baseline_eggs_left_out) == {0}
        assert arm.events_left_out == ()
        record = run.phase5_record(run.Phase5Run(primary=arm), plain["prepared"])
        assert record["primary"]["central"]["eggs_left_out"]["event"] == expected

    def test_a_stuck_egg_with_a_null_second_holds_two_values_and_is_read(
        self, plain: dict[str, Any]
    ) -> None:
        """With its first ten seconds null, an egg stuck at 90 holds (90 − 100)/√50 and the
        imputed 0: real variance, so it stays. Stuck at 100 with the same nulls, it holds 0
        alone and is left out."""
        arm = self._read(plain, _stuck({1: 90.0, 2: 101.0}, nulls=10))
        assert set(arm.central.event_eggs_left_out) == {0}
        at_expectation = self._read(plain, _stuck({1: 100.0}, nulls=10))
        assert list(at_expectation.central.event_eggs_left_out) == self._expected(plain, 1)

    def test_an_egg_that_is_not_stuck_is_never_flat(self, plain: dict[str, Any]) -> None:
        """Mirror: an egg at 90 every second but its last, at 91, varies and is read; and the
        archive's own eggs, binomial trials, leave nothing out."""
        arm = self._read(plain, _nearly_stuck(1, 90.0))
        assert set(arm.central.event_eggs_left_out) == {0}
        plain_arm = run.read_arm(
            plain["prepared"], plain["config"], run.window_source(plain["archive"])
        )
        assert set(plain_arm.central.event_eggs_left_out) == {0}
        assert plain_arm.period_eggs_left_out == 0

    def test_three_stuck_eggs_leave_the_window_short_and_out_with_its_event(
        self, plain: dict[str, Any]
    ) -> None:
        """Stuck at 90, 95 and 101, three of the four eggs: the window is left one egg, so it has
        no M_b, and the primary reading leaves it out with its event (amendment 2026-12-06,
        eighth entry). Under the float test all four stayed and the window was read."""
        arm = self._read(plain, _stuck({0: 90.0, 1: 95.0, 2: 101.0}))
        assert arm.events_left_out == (plain["first"].event_id,)

    def test_a_tile_with_a_stuck_egg_leaves_it_out(self, plain: dict[str, Any]) -> None:
        """The period reading's tiles read the same test: a tile that is no central window, egg 3
        stuck at 95 through it, is counted with one egg left out. Mirror: stuck but for its last
        second, nothing is left out."""
        prepared, config, archive = plain["prepared"], plain["config"], plain["archive"]
        source = run.window_source(archive)
        central = central_windows(None, prepared.matched, window_of=source)
        taken = {w.t_start for w in (*central.events, *central.baselines)}
        tile = next(t for t in _tile_starts(prepared) if t not in taken)
        arm = run.read_arm(prepared, config, _altered(source, tile, _stuck({2: 95.0})))
        assert (arm.period_eggs_left_out, arm.period_tiles_with_eggs_left_out) == (1, 1)
        mirror = run.read_arm(prepared, config, _altered(source, tile, _nearly_stuck(2, 95.0)))
        assert (mirror.period_eggs_left_out, mirror.period_tiles_with_eggs_left_out) == (0, 0)

    def test_a_tile_s_triple_is_read_without_the_stuck_egg(self, plain: dict[str, Any]) -> None:
        """The period rule's tile triple (:func:`registered_triple`): with egg 3 stuck at 90 it is
        the triple of the tile with egg 3 taken out by hand. Under the float test egg 3 stayed in,
        a row of correlations about 1e-16."""
        tile = _tile_starts(plain["prepared"])[0]
        built = run.window_source(plain["archive"])(tile, HEADLINE_T)
        stuck = _stuck({2: 90.0})(built)
        assert zero_variance_eggs(stuck) == (stuck.egg_ids[2],)
        np.testing.assert_array_equal(
            registered_triple(stuck), registered_triple(window_without(stuck, (stuck.egg_ids[2],)))
        )


def _lagged_window(columns: dict[int, npt.NDArray[np.float32]]) -> Window:
    """Four eggs of binomial trials through 900 s, the given columns replaced."""
    rng = np.random.default_rng(5)
    sums = rng.binomial(200, 0.5, size=(900, 4)).astype(np.float32)
    for column, values in columns.items():
        sums[:, column] = values
    valid = ~np.isnan(sums)
    return Window(
        t_start=datetime(2010, 1, 5, 1, tzinfo=UTC),
        duration_seconds=900,
        egg_ids=(1, 2, 3, 4),
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=(1, 2, 3, 4),
    )


class TestTheLaggedCorrelation:
    """§7.8-A1 reads §6.7's test on the window and on each lag-shifted span (amendment 2026-12-06,
    eighth entry), so it takes the exact test too."""

    def test_an_egg_stuck_over_the_window_is_left_out(self) -> None:
        """Oracle: the triple of the window with egg 3 taken out by hand. Mirror: stuck but for
        its first and last seconds, at 91, it holds two values over every span the lags read
        (each holds second 0 or second 899) and is read."""
        window = _lagged_window({2: np.full(900, 90.0, dtype=np.float32)})
        assert lagged.lagged_eggs(window) == (3,)
        read = lagged.lagged_triple(window, null_draws=20)
        assert read.eggs_left_out == (3,)
        want = lag_augmented_triple(window_without(window, (3,)), null_draws=20)
        np.testing.assert_array_equal(read.triple, want)
        varying = np.full(900, 90.0, dtype=np.float32)
        varying[[0, -1]] = 91.0
        assert lagged.lagged_eggs(_lagged_window({2: varying})) == ()

    def test_an_egg_stuck_only_over_a_lag_shifted_span_is_left_out_there_not_in_m_b(
        self,
    ) -> None:
        """Egg 3 varies through its first 200 seconds, then holds 95: over the window it varies,
        so §6.7 keeps it, but over ``[300, 900)``, the 300-s lag's span, it holds one value. The
        float test read that span's variance as about 1e-30 and kept the egg. Mirror: holding 95
        from second 700 only, every span holds two values."""
        rng = np.random.default_rng(9)
        series = np.full(900, 95.0, dtype=np.float32)
        series[:200] = rng.binomial(200, 0.5, size=200)
        window = _lagged_window({2: series})
        assert zero_variance_eggs(window) == ()
        assert lagged.lagged_eggs(window) == (3,)
        mirror = series.copy()
        mirror[:700] = rng.binomial(200, 0.5, size=700)
        assert lagged.lagged_eggs(_lagged_window({2: mirror})) == ()
