"""The §5.1 sub-path feature in one signature call a window: the per-sub-path loop, to the byte.

``subpath_expected_signature`` lifted and signed each complete sub-path in a Python loop until
2026-12-10 (300 ``iisignature.sig`` calls a 900-s tile at τ_s = 3). It now lifts them together
(:func:`gcpsig.paths.transforms.lift_to_paths`), signs them in one call
(:func:`gcpsig.paths.signature.truncated_signatures`) and sums the rows in sub-path order. The
change is claimed **byte-identical** (``docs/optimization_ledger.md`` row 28), and these tests are
that claim's evidence.

**Oracle.** :func:`_reference`, the loop as it stood at ``8ed661db`` (``src/gcpsig/paths/
features.py``), copied here with ``lift_to_path``'s body of that commit written out
(:func:`_reference_lift`), so it calls none of the code under test: only ``cumulative_sum``,
``time_augment``, ``lead_lag`` and ``truncated_signature``, which the change leaves as they were.
Every comparison is ``tobytes()`` equality, not a tolerance; the claim class is byte-identical.

**What it rests on.** iisignature running the single-path routine on each path of a stack, which
the equality measures and :class:`TestTheVersionTheEqualityWasEstablishedOn` ties to the version
it was measured on. A numpy that summed or cumulated in another order would fail the equalities;
:class:`TestTheEqualityCanSeeAnOrder` shows the fixtures are not ones where every order agrees.

Through the harnesses' own entry points (:class:`TestThroughTheHarnesses`), "before" is the same
entry point with the reference substituted at the one call site every harness reaches,
``gcpsig.paths.features.subpath_expected_signature``, and a spy shows the substitute ran.

References
----------
- ``docs/phase2_diagnostics.md`` 2026-12-10 (second entry), ``docs/optimization_ledger.md`` row 28.
- ``docs/testing_instructions.md`` §2.5 (the call site), §3 (an independent reference).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import iisignature
import numpy as np
import numpy.typing as npt
import pandas as pd
import pytest

from gcpsig.acquisition.clean import clean_archive
from gcpsig.alternatives import period_battery as pb
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.runners import genuineness_validation_period as gv
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners import period_reading as reading
from gcpsig.paths import features
from gcpsig.paths.features import NoCompleteSubpathError, complete_subpaths
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE
from gcpsig.paths.signature import truncated_signature, truncated_signatures
from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    lift_to_path,
    lift_to_paths,
    network_average,
    time_augment,
    z_score,
)
from gcpsig.paths.window import Window, build_window

F64 = npt.NDArray[np.float64]

#: The iisignature the byte-equality was established on (2026-12-10).
ESTABLISHED_ON = "0.24"


# --------------------------------------------------------------------------- the reference


def _reference_lift(z_series: Any, *, T: float) -> F64:  # noqa: N803
    """``lift_to_path`` as it stood at ``8ed661db``: its three steps, written out."""
    arr = np.asarray(z_series, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"z_series must be 1-D (n_seconds,); got ndim={arr.ndim}")
    from_origin = np.concatenate(([0.0], cumulative_sum(arr)))
    return lead_lag(time_augment(from_origin, T=T))


def _reference(
    net_z: Any, *, tau: int, depth: int, reported: npt.NDArray[np.bool_] | None = None
) -> F64:
    """``subpath_expected_signature`` as it stood at ``8ed661db``: the per-sub-path loop."""
    n_seconds = int(net_z.shape[0])
    if tau < 2:
        raise ValueError(f"tau must be ≥ 2 (a 1-second slice is not a path); got {tau}")
    m = n_seconds // tau
    if m < 1:
        raise ValueError(f"no complete sub-window fits: tau={tau} > T={n_seconds}")
    keep: npt.NDArray[np.bool_] | None = None
    if reported is not None:
        if np.shape(reported) != (n_seconds,):
            raise ValueError(
                f"reported has shape {np.shape(reported)}; the series has {n_seconds} seconds"
            )
        keep = complete_subpaths(reported, tau=tau)
    total: F64 | None = None
    kept = 0
    for j in range(m):
        if keep is not None and not keep[j]:
            continue
        kept += 1
        segment = net_z[j * tau : (j + 1) * tau]
        path = _reference_lift(segment, T=float(tau))
        sig = truncated_signature(path, depth)
        total = sig if total is None else total + sig
    if total is None:
        raise NoCompleteSubpathError(
            f"none of the {m} sub-windows of {tau} s has a reporting egg in every second"
        )
    return np.asarray(total / kept, dtype=np.float64)


def _same(a: Any, b: Any) -> bool:
    """Byte equality of two float64 arrays, shape and dtype included."""
    x, y = np.asarray(a), np.asarray(b)
    return x.shape == y.shape and x.dtype == y.dtype and x.tobytes() == y.tobytes()


# --------------------------------------------------------------------------- the draws


def _network(
    draw: str, n_eggs: int, n_seconds: int, gaps: str, seed: int
) -> tuple[F64, npt.NDArray[np.bool_]]:
    """Return a network z-series and its reported seconds, as a window builds them.

    ``draw`` is ``binomial`` (integer trial sums, GCP's null) or ``gaussian`` (continuous trial
    sums at three times the null's SD). ``gaps``: ``none``; ``cells``, 3% of the cells null; or
    ``seconds``, those and 2% of the seconds null on every egg, so some seconds no egg reports.
    The series goes through production's ``z_score`` and ``network_average``.
    """
    rng = np.random.default_rng(seed)
    if draw == "binomial":
        trials = rng.binomial(200, 0.5, size=(n_seconds, n_eggs)).astype(np.float64)
    else:
        trials = 100.0 + 3.0 * np.sqrt(50.0) * rng.standard_normal((n_seconds, n_eggs))
    valid = np.ones((n_seconds, n_eggs), dtype=bool)
    if gaps in ("cells", "seconds"):
        valid &= rng.random((n_seconds, n_eggs)) >= 0.03
    if gaps == "seconds":
        valid[rng.random(n_seconds) < 0.02, :] = False
    trials[~valid] = np.nan
    net = network_average(z_score(trials), valid)
    return net, np.asarray(valid.any(axis=1), dtype=bool)


DRAWS = ("binomial", "gaussian")
EGGS = (10, 30, 65)
SCALES = ((3, 5), (3, 6), (15, 5), (3, 4))
GAPS = ("none", "cells", "seconds")


# --------------------------------------------------------------------------- the tests


class TestTheVersionTheEqualityWasEstablishedOn:
    def test_iisignature_is_the_version_the_equality_was_measured_on(self) -> None:
        """Byte identity across a stack rests on iisignature running its single-path routine on
        each path of it: measured on 0.24, and a new version re-opens it (ledger rows 20, 25,
        28). This fails first, so the equalities below are re-measured, not assumed."""
        assert iisignature.__version__ == ESTABLISHED_ON


class TestTheBatchedFeatureIsTheLoop:
    @pytest.mark.parametrize("gaps", GAPS)
    @pytest.mark.parametrize(("tau", "depth"), SCALES)
    @pytest.mark.parametrize("n_eggs", EGGS)
    @pytest.mark.parametrize("draw", DRAWS)
    def test_a_window_reads_the_loops_feature_to_the_byte(
        self, draw: str, n_eggs: int, tau: int, depth: int, gaps: str
    ) -> None:
        seed = 1000 * EGGS.index(n_eggs) + 100 * SCALES.index((tau, depth)) + GAPS.index(gaps)
        net, reported = _network(draw, n_eggs, 900, gaps, seed + DRAWS.index(draw))
        with_mask = features.subpath_expected_signature(
            net, tau=tau, depth=depth, reported=reported
        )
        assert _same(with_mask, _reference(net, tau=tau, depth=depth, reported=reported))
        bare = features.subpath_expected_signature(net, tau=tau, depth=depth)
        assert _same(bare, _reference(net, tau=tau, depth=depth))
        if gaps == "seconds":
            # The mask left sub-windows out, so the two are different means.
            assert not _same(with_mask, bare)

    @pytest.mark.parametrize(("tau", "depth"), SCALES)
    @pytest.mark.parametrize("n_seconds", [902, 1_000, 61])
    def test_a_window_tau_does_not_divide_reads_the_loops_feature(
        self, n_seconds: int, tau: int, depth: int
    ) -> None:
        """The trailing ``T mod τ`` seconds belong to no sub-window, unreported or not."""
        net, reported = _network("gaussian", 30, n_seconds, "seconds", n_seconds + tau)
        assert n_seconds % tau != 0
        reported[-1] = False
        got = features.subpath_expected_signature(net, tau=tau, depth=depth, reported=reported)
        assert _same(got, _reference(net, tau=tau, depth=depth, reported=reported))

    @pytest.mark.parametrize(("tau", "depth"), SCALES)
    @pytest.mark.parametrize("only", [0, 7, -1])
    def test_a_mask_that_keeps_one_sub_path_reads_that_sub_path(
        self, only: int, tau: int, depth: int
    ) -> None:
        net, _ = _network("binomial", 65, 900, "none", 77 + only)
        m = 900 // tau
        j = only % m
        reported = np.zeros(900, dtype=bool)
        reported[j * tau : (j + 1) * tau] = True
        got = features.subpath_expected_signature(net, tau=tau, depth=depth, reported=reported)
        assert _same(got, _reference(net, tau=tau, depth=depth, reported=reported))
        # One kept sub-path: the mean is its signature divided by one.
        alone = truncated_signature(_reference_lift(net[j * tau : (j + 1) * tau], T=tau), depth)
        assert _same(got, alone / 1)

    def test_a_float32_series_reads_the_loops_feature(self) -> None:
        """A caller's float32 series is cast as the loop cast each slice of it."""
        net, reported = _network("gaussian", 10, 900, "seconds", 5)
        net32 = net.astype(np.float32)
        got = features.subpath_expected_signature(
            net32,  # type: ignore[arg-type]  # a caller's float32, which the function casts
            tau=3,
            depth=5,
            reported=reported,
        )
        assert _same(got, _reference(net32, tau=3, depth=5, reported=reported))

    def test_a_series_holding_nan_reads_the_loops_feature(self) -> None:
        """No §5.1 series holds a NaN (``z_score`` imputes 0), but neither form refuses one, and
        both carry it to the same bytes."""
        net, _ = _network("gaussian", 10, 300, "none", 6)
        net[40] = np.nan
        got = features.subpath_expected_signature(net, tau=3, depth=5)
        assert _same(got, _reference(net, tau=3, depth=5))


def _raised(fn: Callable[[], Any]) -> type[BaseException]:
    try:
        fn()
    except Exception as exc:
        return type(exc)
    raise AssertionError("no exception")


class TestTheRefusalsAreTheLoops:
    """Each input the loop refused is refused with the same exception type, exactly.

    :class:`NoCompleteSubpathError` subclasses ``ValueError``, so ``pytest.raises(ValueError)``
    would not tell them apart; the types are compared with ``is``. The order matters where both
    could apply: a bad depth with no complete sub-path is the sub-path's refusal (the loop never
    reached a signature), with one it is the depth's.
    """

    @staticmethod
    def _cases() -> Iterator[tuple[str, Any, dict[str, Any]]]:
        net, _ = _network("binomial", 10, 60, "none", 9)
        none = np.zeros(60, dtype=bool)
        one = none.copy()
        one[3:6] = True
        yield "tau one", net, {"tau": 1, "depth": 5}
        yield "tau above T", net, {"tau": 61, "depth": 5}
        yield "mask too short", net, {"tau": 3, "depth": 5, "reported": np.ones(59, dtype=bool)}
        yield "mask not boolean", net, {"tau": 3, "depth": 5, "reported": np.ones(60, dtype=int)}
        yield "no complete sub-path", net, {"tau": 3, "depth": 5, "reported": none}
        yield "bad depth, one sub-path", net, {"tau": 3, "depth": 3, "reported": one}
        yield "bad depth, none", net, {"tau": 3, "depth": 3, "reported": none}
        yield "bad depth, unmasked", net, {"tau": 3, "depth": 7}
        yield "two-dimensional, one column", net[:, None], {"tau": 3, "depth": 5}
        yield "two-dimensional, none kept", net[:, None], {"tau": 3, "depth": 5, "reported": none}
        yield "two-dimensional, wide", np.stack([net, net], axis=1), {"tau": 3, "depth": 5}

    @pytest.mark.parametrize("case", range(11))
    def test_the_same_input_raises_the_same_type(self, case: int) -> None:
        name, net, kwargs = list(self._cases())[case]
        want = _raised(lambda: _reference(net, **kwargs))
        got = _raised(lambda: features.subpath_expected_signature(net, **kwargs))
        assert got is want, name

    def test_the_cases_reach_both_types(self) -> None:
        """The table holds the sub-path refusal and plain ``ValueError`` both, so the comparison
        above can tell a guard moved."""
        kinds = {_raised(partial(_reference, n, **kw)) for _, n, kw in self._cases()}
        assert kinds == {ValueError, NoCompleteSubpathError}


class TestTheLift:
    @pytest.mark.parametrize(("k", "n"), [(1, 1), (1, 3), (5, 3), (300, 3), (60, 15), (2, 900)])
    def test_each_row_is_the_loops_lift_to_the_byte(self, k: int, n: int) -> None:
        rows = np.random.default_rng(k * 1000 + n).standard_normal((k, n)) * 7.0
        batch = lift_to_paths(rows, T=float(n))
        assert batch.shape == (k, 2 * n + 1, 4)
        for i in range(k):
            assert _same(batch[i], _reference_lift(rows[i], T=float(n)))

    @pytest.mark.parametrize("n", [0, 1, 3, 900])
    def test_lift_to_path_is_the_loops_lift_to_the_byte(self, n: int) -> None:
        """``lift_to_path`` routes through ``lift_to_paths``; every path it lifts is unchanged."""
        z = np.random.default_rng(n).standard_normal(n)
        assert _same(lift_to_path(z, T=float(max(n, 1))), _reference_lift(z, T=float(max(n, 1))))

    def test_the_origin_restart_is_in_the_batched_lift(self) -> None:
        """Each row starts at the origin: its first point is (0, 0, 0, 0) whatever the row's first
        value, so all ``n`` increments enter (amendment 2026-08-19)."""
        rows = np.asarray([[5.0, 1.0, 2.0], [-3.0, 0.5, 0.5]])
        batch = lift_to_paths(rows, T=3.0)
        assert np.array_equal(batch[:, 0, :], np.zeros((2, 4)))
        assert np.array_equal(batch[:, -1, 1], rows.sum(axis=1))

    @pytest.mark.parametrize(
        ("rows", "T"), [(np.zeros(3), 3.0), (np.zeros((1, 1, 3)), 3.0), (np.zeros((2, 3)), 0.0)]
    )
    def test_the_lift_refuses_what_it_cannot_lift(self, rows: Any, T: float) -> None:  # noqa: N803
        with pytest.raises(ValueError):
            lift_to_paths(rows, T=T)


class TestTheSignatures:
    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_each_row_is_truncated_signature_of_its_path(self, depth: int) -> None:
        paths = np.random.default_rng(depth).standard_normal((40, 7, 4))
        batch = truncated_signatures(paths, depth)
        for i in range(40):
            assert _same(batch[i], truncated_signature(paths[i], depth))

    @pytest.mark.parametrize(
        ("paths", "depth"),
        [
            (np.zeros((2, 7, 4)), 3),
            (np.zeros((7, 4)), 5),
            (np.zeros((0, 7, 4)), 5),
            (np.zeros((2, 1, 4)), 5),
            (np.zeros((2, 7, 0)), 5),
        ],
    )
    def test_the_stack_refuses_what_truncated_signature_refuses(
        self, paths: Any, depth: int
    ) -> None:
        with pytest.raises(ValueError):
            truncated_signatures(paths, depth)


class TestTheEqualityCanSeeAnOrder:
    """The fixtures are not ones where any order of summation gives the same bytes.

    The claim is the loop's order to the byte. Summed pairwise instead (numpy's order for a
    contiguous reduction), the same signatures give other bytes on these draws, so the byte
    comparisons above would fail an implementation that summed in that order. Measured, not
    assumed: on integer-valued draws every order could agree.
    """

    @staticmethod
    def _pairwise(rows: F64) -> F64:
        if rows.shape[0] == 1:
            return np.asarray(rows[0])
        half = rows.shape[0] // 2
        return np.asarray(
            TestTheEqualityCanSeeAnOrder._pairwise(rows[:half])
            + (TestTheEqualityCanSeeAnOrder._pairwise(rows[half:]))
        )

    @pytest.mark.parametrize("draw", DRAWS)
    def test_a_pairwise_sum_reads_other_bytes(self, draw: str) -> None:
        net, _ = _network(draw, 30, 900, "none", 3)
        sigs = np.stack(
            [
                truncated_signature(_reference_lift(net[j * 3 : (j + 1) * 3], T=3.0), 5)
                for j in range(300)
            ]
        )
        pairwise = self._pairwise(sigs) / 300
        assert not _same(pairwise, _reference(net, tau=3, depth=5))
        assert np.allclose(pairwise, _reference(net, tau=3, depth=5), rtol=1e-12, atol=0.0)


# --------------------------------------------------------------------------- the harnesses


class _Spy:
    """The reference, counting its calls, put where every harness reads the feature."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, *args: Any, **kwargs: Any) -> F64:
        self.calls += 1
        return _reference(*args, **kwargs)


@pytest.fixture
def before(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[], Any]], tuple[Any, int]]:
    """Run an entry point with the reference at ``features.subpath_expected_signature``."""

    def run(entry: Callable[[], Any]) -> tuple[Any, int]:
        spy = _Spy()
        with monkeypatch.context() as patch:
            patch.setattr(features, "subpath_expected_signature", spy)
            out = entry()
        return out, spy.calls

    return run


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


#: Ten events, one to four tiles: the floors' set calendar (``tests/controls/runners/
#: test_period_floors.py``), enough for Test C's five folds.
_FLOORS_CALENDAR = [
    _w(1, "2010-03-01 10:00:00", 3_600),
    _w(2, "2010-04-01 12:00:00", 600),
    _w(3, "2010-05-01 08:00:00", 900),
    _w(3, "2010-05-01 20:00:00", 900),
    *(_w(10 + i, f"2011-0{1 + i % 9}-1{i} 09:00:00", 900) for i in range(7)),
]


def _blocks_bytes(blocks: Any) -> list[bytes]:
    return [
        part
        for b in (blocks if isinstance(blocks, list) else [blocks])
        for part in (b.sums.tobytes(), b.squares.tobytes(), np.asarray(b.n_tiles).tobytes())
    ]


class TestThroughTheHarnesses:
    """Each harness's entry point, before (the reference in place) and after, equal to the byte."""

    @pytest.mark.parametrize("injection", ["spread", "push"])
    def test_the_floors_set_reads_the_same_record(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]], injection: str
    ) -> None:
        def entry() -> dict[str, Any]:
            return pf.run_set(
                pf.event_tiles(_FLOORS_CALENDAR),
                injection,
                3.0,
                c_phi=0.5,
                n_eggs=8,
                seed=np.random.SeedSequence(41),
                n_permutations=99,
                exploratory_reason="the batched feature's equality test",
                # The batching is iisignature's; the lock-in's form is the polynomial one
                # (amendment 2026-12-10, sixth entry).
                feature_form=FEATURE_FORM_IISIGNATURE,
            )

        old, calls = before(entry)
        assert calls > 0
        assert entry() == old

    def test_the_floors_tile_readings_are_the_same(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]]
    ) -> None:
        trials = np.random.default_rng(42).binomial(200, 0.5, (3, 900, 12)).astype(np.float32)
        trials[1, 100:400, :5] = np.nan

        def entry() -> tuple[F64, F64]:
            return pf.tile_readings(trials, depth=5, tau=3)

        (f_old, t_old), calls = before(entry)
        assert calls == 3
        f_new, t_new = entry()
        assert _same(f_new, f_old) and _same(t_new, t_old)

    def test_the_genuineness_blocks_are_the_same(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]]
    ) -> None:
        rng = np.random.default_rng(43)
        schedules = [rng.binomial(200, 0.5, (2, 900, 5)).astype(np.float32) for _ in range(6)]

        def entry() -> list[Any]:
            return gv.event_block_sums(schedules)

        old, calls = before(entry)
        assert calls == 6 * 2 * (1 + 5)
        assert _blocks_bytes(entry()) == _blocks_bytes(old)

    @pytest.mark.parametrize("placement", ["window", "field"])
    def test_the_period_readings_block_is_the_same(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]], placement: str
    ) -> None:
        layouts, _ = reading.event_layouts(_FLOORS_CALENDAR, rejected=[])
        layout = next(lay for lay in layouts if lay.event_id == 1)
        central = np.random.default_rng(44).binomial(200, 0.5, (900, 4)).astype(np.float32)

        def entry() -> Any:
            return reading.event_block(
                layout, central, placement, 0.05, 4, np.random.SeedSequence(45)
            )

        old, calls = before(entry)
        assert calls > 0
        assert _blocks_bytes(entry()) == _blocks_bytes(old)

    def test_the_batterys_tile_reading_is_the_same(
        self, before: Callable[[Callable[[], Any]], tuple[Any, int]]
    ) -> None:
        rng = np.random.default_rng(46)
        trials = rng.binomial(200, 0.5, (900, 9)).astype(np.float32)
        valid = rng.random((900, 9)) >= 0.05
        valid[300:310, :] = False
        trials[~valid] = np.nan
        window = Window(
            t_start=datetime(2006, 3, 1, tzinfo=UTC),
            duration_seconds=900,
            egg_ids=tuple(range(1, 10)),
            trial_sums=trials,
            valid_mask=valid,
            out_of_bound=np.zeros((900, 9), dtype=bool),
            roster_egg_ids=tuple(range(1, 10)),
        )

        def family_of(egg: int, when: datetime) -> str:
            return "Mindsong" if egg <= 4 else "Orion"

        def entry() -> pb.TileReading:
            return pb.read_tile(window, family_of, tau=3, min_eggs=3)

        old, calls = before(entry)
        assert calls == 3
        new = entry()
        assert old.network is not None and _same(new.network, old.network)
        assert set(new.family) == set(old.family) == {"Mindsong", "Orion"}
        assert all(_same(new.family[f], old.family[f]) for f in old.family)
        assert new.failed == old.failed
        assert new.squares == old.squares
        assert _same(new.metrics, old.metrics)
        assert (new.out_of_bound, new.silent) == (old.out_of_bound, old.silent)


@pytest.fixture(scope="module")
def real_day(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The one real day the repository holds, cleaned as Phase 1 cleans it."""
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "basketdata-1998-08-21.csv"
    raw = tmp_path_factory.mktemp("raw")
    (raw / fixture.name).write_bytes(fixture.read_bytes())
    out = tmp_path_factory.mktemp("processed")
    clean_archive(raw, out)
    return out


class TestOnTheRealDay:
    """``window_feature`` on real windows: what Test A reads on the archive."""

    @pytest.mark.parametrize(
        ("start", "seconds"),
        [("00:00:00", 900), ("06:30:00", 3_600), ("13:07:00", 300), ("22:00:00", 60)],
    )
    @pytest.mark.parametrize("tau", [3, 15])
    def test_a_real_windows_feature_is_the_loops(
        self,
        real_day: Path,
        before: Callable[[Callable[[], Any]], tuple[Any, int]],
        start: str,
        seconds: int,
        tau: int,
    ) -> None:
        t = datetime.fromisoformat(f"1998-08-21T{start}+00:00")
        window = build_window(real_day, t, seconds)

        def entry() -> F64:
            return features.window_feature(window, tau=tau, depth=5)

        old, calls = before(entry)
        assert calls == 1
        assert _same(entry(), old)

    def test_a_real_tile_with_seconds_no_egg_reports_reads_the_loops_feature(
        self, real_day: Path, before: Callable[[Callable[[], Any]], tuple[Any, int]]
    ) -> None:
        """The real day has null cells in every window above (its 28,650 null trials), and no
        second without a reporting egg. One is made here: a real tile with seconds 100-104 and
        451 taken out on every egg, so sub-windows 33, 34 and 150 of 300 leave the mean."""
        real = build_window(real_day, datetime(1998, 8, 21, 4, 0, tzinfo=UTC), 900)
        assert not real.valid_mask.all() and real.reported_seconds().all()
        valid = real.valid_mask.copy()
        valid[[100, 101, 102, 103, 104, 451], :] = False
        trials = real.trial_sums.copy()
        trials[~valid] = np.nan
        tile = Window(
            t_start=real.t_start,
            duration_seconds=900,
            egg_ids=real.egg_ids,
            trial_sums=trials,
            valid_mask=valid,
            out_of_bound=real.out_of_bound,
            roster_egg_ids=real.roster_egg_ids,
        )
        kept = complete_subpaths(tile.reported_seconds(), tau=3)
        assert np.flatnonzero(~kept).tolist() == [33, 34, 150]

        def entry() -> F64:
            return features.window_feature(tile, tau=3, depth=5)

        old, calls = before(entry)
        assert calls == 1
        assert _same(entry(), old)
