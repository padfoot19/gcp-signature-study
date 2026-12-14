"""Tests for ``gcpsig.supervised.test_d`` (Test D).

Cover:

- API: result dataclass shape, perturbation labels, factory contract.
- All 12 perturbations are evaluated.
- **Robustness under signal**: uniform mean-shift event archive vs
  null baseline archive. Unperturbed clean-rejects; every
  perturbation also clean-rejects (uniform signal is preserved
  under any window translation or duration scaling).
- **Robustness under null**: null event archive vs null baseline
  archive. The unperturbed run does not clean-reject (p ≥ 0.005); nothing
  is asserted of the perturbations. (This said the unperturbed run is
  indeterminate or clean null and the perturbations stay in its zone;
  review, ``supervised/`` chunk 1, C7.)
- **Where the effect sits**: signal injected only in a narrow
  per-day band. Inside the window it reads robust, though the
  ±900 s and ±1800 s start shifts move the window off it; in the
  window's first minute it reads fragile (amendment 2026-11-18).
- **The criterion**: ``window_robust`` reads the four smallest
  perturbations' p-values against 0.05 and nothing else.
- Reproducibility (same seed → same observed statistic).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MeanShiftGenerator,
    PseudoArchiveEmitter,
)
from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    NoCompleteSubpathError,
    stack_window_features,
)
from gcpsig.paths.window import Window, build_window, exceeds_null_bar
from gcpsig.supervised import (
    PERTURBATION_LABELS,
    TestDResult,
    run_test_d,
)
from gcpsig.supervised.test_a import (
    TestAResult,
    _run_test_a_unchecked_window_size,
    run_test_a_on_features,
)
from gcpsig.supervised.test_d import (
    _PERTURBATIONS,
    ROBUSTNESS_LABELS,
    _p_value_band,
    _perturb_one,
    _perturbed_span,
    window_robust,
)

from .conftest import SUB_FLOOR_TEST, NarrowSignalDayGenerator


def _emit(
    out_dir: Path,
    *,
    generator: object,
    seed: int,
    n_days: int = 12,
    egg_ids: tuple[int, ...] = (1, 2, 3, 4, 5),
) -> Path:
    """Emit a PseudoArchive covering ``n_days`` starting 2020-01-01."""
    emitter = PseudoArchiveEmitter(out_dir=out_dir, egg_ids=egg_ids)
    emitter.emit(
        start_date=date(2020, 1, 1),
        end_date=date(2020, 1, n_days),
        generator=generator,  # type: ignore[arg-type]
        seed=seed,
    )
    return out_dir


def _windows(
    archive: Path,
    *,
    hour: int,
    minute: int = 0,
    second: int = 0,
    duration_seconds: int,
    n_days: int,
) -> list[Window]:
    """One window per day at the given UTC time-of-day."""
    return [
        build_window(
            archive,
            datetime(2020, 1, d, hour, minute, second, tzinfo=timezone.utc),
            duration_seconds,
        )
        for d in range(1, n_days + 1)
    ]


def _make_factory(
    events: list[Window],
    baseline_pool: list[Window],
) -> Callable[[Window], list[Window]]:
    """Per-event factory keyed on the event's UTC date.

    Each event gets a **unique** singleton baseline (paired by index
    on the original event list). Perturbation preserves the date as
    long as the event is far enough from midnight that ±1800 s
    shifts stay within the same UTC day; the test fixtures all use
    noon-adjacent event times to satisfy this.

    Why singleton-per-event rather than the same multi-baseline pool
    for every event: ``run_test_d`` concatenates the factory's output
    across events, so returning the same pool repeatedly would put
    duplicate paths into the combined baseline matrix and break the
    i.i.d. assumption underlying the permutation test (manifesting as
    spurious rejection at large effective sample size).
    """
    if len(events) != len(baseline_pool):
        raise ValueError(
            f"events ({len(events)}) and baseline_pool ({len(baseline_pool)}) "
            "must be the same length"
        )
    by_date = {ev.t_start.date(): (ev, bl) for ev, bl in zip(events, baseline_pool, strict=True)}

    def factory(event_window: Window) -> list[Window]:
        event, baseline = by_date[event_window.t_start.date()]
        return [_matched_like(baseline, event, event_window)]

    return factory


def _matched_like(baseline: Window, event: Window, window: Window) -> Window:
    """``baseline`` re-sliced as ``window`` is from ``event``: its offset, duration and §8 arm.

    A perturbed window is compared with baselines freshly matched to it (§6.4), so at its own
    duration. These factories returned the registered window's baseline for every perturbation,
    and Test D's ×0.5 then rejected a null at p < 0.05 in 14% of draws (chunk 1, I1).
    """
    assert baseline.parquet_dir is not None
    moved = build_window(
        baseline.parquet_dir,
        baseline.t_start + (window.t_start - event.t_start),
        window.duration_seconds,
    )
    return moved.without_out_of_bound() if window.out_of_bound_excluded else moved


def _headline(
    events: list[Window],
    factory: Callable[[Window], list[Window]],
    *,
    depth: int,
    c_phi: float,
    B: int,
    seed: int | None = None,
    exploratory_reason: str | None = None,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
) -> TestAResult:
    """The headline Test A as the Phase-3 run makes it: each event's baselines, in event order."""
    baselines = [b for e in events for b in factory(e)]
    T = events[0].duration_seconds
    if sub_window_tau is None:
        return _run_test_a_unchecked_window_size(
            [w.network_path() for w in events],
            [w.network_path() for w in baselines],
            depth=depth,
            T_seconds=T,
            c_phi=c_phi,
            kernel="linear",
            B=B,
            seed=seed,
        )
    return run_test_a_on_features(
        stack_window_features(events, tau=sub_window_tau, depth=depth),
        stack_window_features(baselines, tau=sub_window_tau, depth=depth),
        depth=depth,
        T_seconds=T,
        c_phi=c_phi,
        kernel="linear",
        B=B,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )


def _run_d(
    events: list[Window],
    factory: Callable[[Window], list[Window]],
    *,
    headline_factory: Callable[[Window], list[Window]] | None = None,
    **kw: Any,
) -> TestDResult:
    """``run_test_d`` given the headline it must reproduce (chunk 1, S2).

    ``headline_factory`` computes the headline when the factory under test is a spy whose calls
    are counted.
    """
    headline = _headline(events, headline_factory or factory, **kw)
    return run_test_d(events, factory, headline=headline, **kw)


def _any_headline() -> TestAResult:
    """A valid TestAResult, for tests whose refusal comes before the headline is compared."""
    rng = np.random.default_rng(0)
    return run_test_a_on_features(
        rng.standard_normal((3, 340)),
        rng.standard_normal((3, 340)),
        depth=4,
        T_seconds=60,
        c_phi=0.5,
        kernel="linear",
        B=10,
        seed=0,
        exploratory_reason=SUB_FLOOR_TEST,
    )


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


class TestApi:
    def test_result_shape(self, tmp_path: Path) -> None:
        ev_archive = _emit(
            tmp_path / "events",
            generator=BinomialNullGenerator(),
            seed=1,
            n_days=4,
        )
        ba_archive = _emit(
            tmp_path / "baselines",
            generator=BinomialNullGenerator(),
            seed=2,
            n_days=4,
        )
        events = _windows(ev_archive, hour=12, duration_seconds=60, n_days=4)
        baselines = _windows(ba_archive, hour=6, duration_seconds=60, n_days=4)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=100,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        assert isinstance(res, TestDResult)
        assert res.depth == 4
        assert res.c_phi == 0.05
        assert res.B == 100
        assert res.n_event_windows == 4
        assert set(res.perturbation_results.keys()) == set(PERTURBATION_LABELS)
        assert set(res.band_consistency.keys()) == set(PERTURBATION_LABELS)
        assert len(PERTURBATION_LABELS) == 12

    def test_unperturbed_records_locked_t(self, tmp_path: Path) -> None:
        # Verify the unperturbed Test A records T_seconds=60 (same as
        # the input windows), and duration-scale perturbations record
        # the perturbed T, which lies outside LOCKED_WINDOW_SIZES_SECONDS: the confirmatory
        # feature entry checks no T (chunk 1, C3; this said it confirmed the unchecked path,
        # which only the whole-window branch reaches).
        ev_archive = _emit(
            tmp_path / "events",
            generator=BinomialNullGenerator(),
            seed=3,
            n_days=4,
        )
        ba_archive = _emit(
            tmp_path / "baselines",
            generator=BinomialNullGenerator(),
            seed=4,
            n_days=4,
        )
        events = _windows(ev_archive, hour=12, duration_seconds=60, n_days=4)
        baselines = _windows(ba_archive, hour=6, duration_seconds=60, n_days=4)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=50,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=5,
        )
        assert res.unperturbed_result.T_seconds == 60
        # 60 * 0.5 = 30 (not in LOCKED_WINDOW_SIZES_SECONDS).
        assert res.perturbation_results["duration*0.5"].T_seconds == 30
        # 60 * 1.5 = 90.
        assert res.perturbation_results["duration*1.5"].T_seconds == 90

    def test_factory_returning_no_baselines_rejected(self, tmp_path: Path) -> None:
        ev_archive = _emit(
            tmp_path / "events",
            generator=BinomialNullGenerator(),
            seed=6,
            n_days=2,
        )
        events = _windows(ev_archive, hour=12, duration_seconds=60, n_days=2)

        def empty_factory(_w: Window) -> list[Window]:
            return []

        with pytest.raises(ValueError, match="returned no baselines"):
            run_test_d(
                events,
                empty_factory,
                headline=_any_headline(),
                depth=4,
                c_phi=0.05,
                B=10,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )

    def test_empty_event_windows_rejected(self) -> None:
        def factory(_w: Window) -> list[Window]:
            return []

        with pytest.raises(ValueError, match="event_windows must contain"):
            run_test_d(
                [],
                factory,
                headline=_any_headline(),
                depth=4,
                c_phi=0.05,
                B=10,
                exploratory_reason=SUB_FLOOR_TEST,
                seed=0,
            )


class TestReproducibility:
    def test_same_seed_same_observed(self, tmp_path: Path) -> None:
        ev = _emit(
            tmp_path / "events",
            generator=MeanShiftGenerator(delta_sigma=0.5),
            seed=10,
            n_days=8,
        )
        ba = _emit(
            tmp_path / "baselines",
            generator=BinomialNullGenerator(),
            seed=11,
            n_days=8,
        )
        events = _windows(ev, hour=12, duration_seconds=60, n_days=8)
        baselines = _windows(ba, hour=6, duration_seconds=60, n_days=8)
        r1 = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=100,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=999,
        )
        r2 = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=100,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=999,
        )
        assert r1.unperturbed_result.mmd_squared == r2.unperturbed_result.mmd_squared
        assert r1.unperturbed_result.p_value == r2.unperturbed_result.p_value
        for label in PERTURBATION_LABELS:
            assert (
                r1.perturbation_results[label].mmd_squared
                == r2.perturbation_results[label].mmd_squared
            )


# ---------------------------------------------------------------------------
# Decision-zone behaviour
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestRobustnessUnderSignal:
    """Uniform mean-shift signal → all perturbations stay in same zone."""

    def test_all_perturbations_consistent(self, tmp_path: Path) -> None:
        ev = _emit(
            tmp_path / "events",
            generator=MeanShiftGenerator(delta_sigma=0.5),
            seed=20,
            n_days=12,
        )
        ba = _emit(
            tmp_path / "baselines",
            generator=BinomialNullGenerator(),
            seed=21,
            n_days=12,
        )
        events = _windows(ev, hour=12, duration_seconds=900, n_days=12)
        baselines = _windows(ba, hour=6, duration_seconds=900, n_days=12)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=22,
        )
        # δ = 0.5σ, n = 12 events × 12 baselines, B = 200 →
        # unperturbed clean-rejects.
        assert res.band_unperturbed == "p<0.005", (
            f"unperturbed p={res.unperturbed_result.p_value:.4f} did not "
            "land below 0.005 — adjust test parameters or seed"
        )
        # Uniform signal: every perturbation should also clean-reject
        # (signal is everywhere in time; window translation / duration
        # scaling preserves it).
        assert res.is_robust, (
            f"non-robust under uniform signal; consistency={res.band_consistency}; "
            f"per-perturbation p={ {k: v.p_value for k, v in res.perturbation_results.items()} }"
        )


@pytest.mark.slow
class TestRobustnessUnderNull:
    """Null event archive vs null baseline archive — no signal anywhere."""

    def test_unperturbed_not_clean_rejection(self, tmp_path: Path) -> None:
        ev = _emit(
            tmp_path / "events",
            generator=BinomialNullGenerator(),
            seed=30,
            n_days=10,
        )
        ba = _emit(
            tmp_path / "baselines",
            generator=BinomialNullGenerator(),
            seed=31,
            n_days=10,
        )
        events = _windows(ev, hour=12, duration_seconds=900, n_days=10)
        baselines = _windows(ba, hour=6, duration_seconds=900, n_days=10)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=200,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=32,
        )
        # Under the null we expect p >= 0.05. Below 0.05 is possible by chance at this scale;
        # below 0.005 would indicate a calibration bug.
        assert res.band_unperturbed != "p<0.005", (
            f"unperturbed clean-rejected under null: p={res.unperturbed_result.p_value:.4f}"
        )


@pytest.mark.slow
class TestWhereTheEffectSitsInTheWindow:
    """§6.4's criterion on two effects of the same kind: one inside the window, one at its edge.

    Events are drawn from a ``NarrowSignalDayGenerator``: the null everywhere but one band of
    seconds each day, where the rate is raised. Event windows are 900 s from second 49600, and
    baselines 900 s at second 21600 (06:00 UTC), on a null archive.

    The criterion reads the four smallest perturbations (amendment 2026-11-18). The windows they
    give, in seconds of the day: ``start-60s`` [49540, 50440), ``start+60s`` [49660, 50560),
    ``duration*0.75`` [49713, 50388) and ``duration*1.25`` [49488, 50613), each duration change
    about the centre, second 50050.
    """

    def test_an_effect_inside_the_window_is_robust_though_the_far_shifts_lose_it(
        self, tmp_path: Path
    ) -> None:
        """The band at [50000, 50100), relative [400, 500): every one of the four holds all of it.

        The shifts of 15 and 30 minutes move the window wholly off the band, so their p leaves the
        unperturbed band. Until amendment 2026-11-18 that made this effect fragile, as it made
        every rejection of an effect confined to its window. The far shifts are now reported.
        """
        ev = _emit(
            tmp_path / "events",
            generator=NarrowSignalDayGenerator(
                p_offset=0.05,
                signal_start_second=50000,
                signal_duration_seconds=100,
            ),
            seed=40,
            n_days=12,
        )
        ba = _emit(tmp_path / "baselines", generator=BinomialNullGenerator(), seed=41, n_days=12)
        events = _windows(ev, hour=13, minute=46, second=40, duration_seconds=900, n_days=12)
        baselines = _windows(ba, hour=6, duration_seconds=900, n_days=12)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=300,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=42,
        )
        p_values = {label: r.p_value for label, r in res.perturbation_results.items()}
        assert res.unperturbed_result.p_value < 0.05, res.unperturbed_result.p_value
        far_shifts = ["start-1800s", "start-900s", "start+900s", "start+1800s"]
        assert any(not res.band_consistency[label] for label in far_shifts), p_values
        assert all(p_values[label] < 0.05 for label in ROBUSTNESS_LABELS), p_values
        assert res.is_robust

    def test_an_effect_in_the_window_s_first_minute_is_fragile(self, tmp_path: Path) -> None:
        """The band at [49600, 49660), the window's first minute.

        ``start-60s`` and ``duration*1.25`` hold all of it. ``start+60s`` and ``duration*0.75``
        hold none, so each is a no-effect contrast, and the criterion fails on either.
        """
        ev = _emit(
            tmp_path / "events",
            generator=NarrowSignalDayGenerator(
                p_offset=0.08,
                signal_start_second=49600,
                signal_duration_seconds=60,
            ),
            seed=50,
            n_days=12,
        )
        ba = _emit(tmp_path / "baselines", generator=BinomialNullGenerator(), seed=51, n_days=12)
        events = _windows(ev, hour=13, minute=46, second=40, duration_seconds=900, n_days=12)
        baselines = _windows(ba, hour=6, duration_seconds=900, n_days=12)
        res = _run_d(
            events,
            _make_factory(events, baselines),
            depth=4,
            c_phi=0.05,
            B=300,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=52,
        )
        p_values = {label: r.p_value for label, r in res.perturbation_results.items()}
        assert res.unperturbed_result.p_value < 0.05, res.unperturbed_result.p_value
        assert p_values["start-60s"] < 0.05 and p_values["duration*1.25"] < 0.05, p_values
        assert p_values["start+60s"] >= 0.05 or p_values["duration*0.75"] >= 0.05, p_values
        assert not res.is_robust


def _p_values(**changed: float) -> dict[str, float]:
    """Twelve p-values: the four the criterion reads rejecting, the other eight at 1."""
    values = dict.fromkeys(PERTURBATION_LABELS, 1.0)
    values.update(dict.fromkeys(ROBUSTNESS_LABELS, 0.01))
    values.update(changed)
    return values


class TestTheCriterionReadsTheFourSmallest:
    """§6.4's criterion (amendment 2026-11-18): p < 0.05 under each of the four smallest."""

    def test_the_four_are_the_smallest_shift_and_duration_change_either_way(self) -> None:
        """Read from the perturbation table, not from the list under test."""
        shifts = {k: abs(v) for k, (kind, v) in _PERTURBATIONS.items() if kind == "start_offset"}
        scales = {
            k: abs(v - 1.0) for k, (kind, v) in _PERTURBATIONS.items() if kind == "duration_scale"
        }
        smallest = {k for k, v in shifts.items() if v == min(shifts.values())}
        smallest |= {k for k, v in scales.items() if v == min(scales.values())}
        assert set(ROBUSTNESS_LABELS) == smallest
        assert len(ROBUSTNESS_LABELS) == len(smallest) == 4
        assert min(shifts.values()) == 60.0 and min(scales.values()) == 0.25

    def test_it_is_robust_when_the_four_reject_whatever_the_other_eight_read(self) -> None:
        assert window_robust(_p_values()) is True

    @pytest.mark.parametrize("label", ROBUSTNESS_LABELS)
    @pytest.mark.parametrize("p_value", [0.05, 0.2, 1.0])
    def test_it_is_fragile_when_any_one_of_the_four_does_not_reject(
        self, label: str, p_value: float
    ) -> None:
        """0.05 itself does not reject: §7.1's bands are half-open."""
        assert window_robust(_p_values(**{label: p_value})) is False

    @pytest.mark.parametrize("label", ROBUSTNESS_LABELS)
    def test_just_under_the_cut_rejects(self, label: str) -> None:
        assert window_robust(_p_values(**{label: 0.0499})) is True

    @pytest.mark.parametrize("label", sorted(set(PERTURBATION_LABELS) - set(ROBUSTNESS_LABELS)))
    def test_none_of_the_other_eight_is_read(self, label: str) -> None:
        values = _p_values()
        del values[label]
        assert window_robust(values) is True

    @pytest.mark.parametrize("label", ROBUSTNESS_LABELS)
    def test_one_of_the_four_missing_is_refused(self, label: str) -> None:
        values = _p_values()
        del values[label]
        with pytest.raises(KeyError):
            window_robust(values)

    @pytest.mark.parametrize("label", ROBUSTNESS_LABELS)
    @pytest.mark.parametrize("p_value", [float("nan"), -0.1, 1.0 + 2**-20, 1.7])
    def test_a_p_value_outside_0_1_is_refused(self, label: str, p_value: float) -> None:
        """A NaN compares false with every cut, so it would read as fragile and say nothing.
        ``1 + 2**-20`` is the exactly representable step past 1: a p-value is a probability, and
        the docstring refuses one outside [0, 1], so no margin above 1 is read as fragile."""
        with pytest.raises(ValueError):
            window_robust(_p_values(**{label: p_value}))


class TestTheDurationPerturbationsAreCentred:
    """§6.4's duration changes keep each window's centre (amendment 2026-10-07, third entry).

    Kept at the start, a ×1.5 at T = 900 also moved the centre by 225 s, a start shift §6.4 tests
    on its own. Read through ``run_test_d``: the factory sees every window Test D reads. These
    tests read a helper ``run_test_d`` stopped calling when the perturbed windows came to be
    admitted one by one, and a start-anchored read at the call site passed them (review,
    ``supervised/`` chunk 1, C2).
    """

    def test_every_window_test_d_reads_is_one_section_6_4_names(self, tmp_path: Path) -> None:
        """Oracle: §6.4's list, and its centring sentence: T′ starts ⌊T/2⌋ − ⌊T′/2⌋ s later."""
        archive = _emit(tmp_path / "a", generator=BinomialNullGenerator(), seed=5, n_days=2)
        base = _emit(tmp_path / "b", generator=BinomialNullGenerator(), seed=6, n_days=2)
        events = _windows(archive, hour=12, duration_seconds=900, n_days=2)
        factory = _make_factory(events, _windows(base, hour=6, duration_seconds=900, n_days=2))
        seen: dict[int, set[tuple[int, int]]] = {0: set(), 1: set()}

        def spy(window: Window) -> list[Window]:
            i = 0 if window.t_start.date() == events[0].t_start.date() else 1
            offset = int((window.t_start - events[i].t_start).total_seconds())
            seen[i].add((offset, window.duration_seconds))
            return factory(window)

        _run_d(
            events,
            spy,
            headline_factory=factory,
            depth=4,
            c_phi=0.5,
            B=20,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=1,
        )
        shifts = {(60 * m, 900) for m in (-30, -15, -5, -1, 1, 5, 15, 30)}
        durations = {(900 // 2 - d // 2, d) for d in (450, 675, 1125, 1350)}
        assert seen[0] == seen[1] == {(0, 900)} | shifts | durations


#: §7.1 (``docs/pre_registration.md``): "Clean rejection | p < 0.005", "Marginal |
#: 0.005 <= p < 0.05", "Indeterminate | 0.05 <= p < 0.20", "Clean null | p >= 0.20", each p range
#: written out as the band §6.4 compares (amendment 2026-10-07, third entry) beside the zone whose
#: p range it is. Half-open upward, so a p sitting exactly on a boundary takes the upper band.
_SECTION_7_1_BANDS = [
    (0.0, "p<0.005", "clean_rejection"),
    (0.0049, "p<0.005", "clean_rejection"),
    (0.005, "0.005<=p<0.05", "marginal"),
    (0.03, "0.005<=p<0.05", "marginal"),
    (0.0499, "0.005<=p<0.05", "marginal"),
    (0.05, "0.05<=p<0.20", "indeterminate"),
    (0.19, "0.05<=p<0.20", "indeterminate"),
    (0.1999, "0.05<=p<0.20", "indeterminate"),
    (0.20, "p>=0.20", "clean_null"),
    (0.21, "p>=0.20", "clean_null"),
    (1.0, "p>=0.20", "clean_null"),
]


class TestThePValueBands:
    """§6.4's curve reports §7.1's p-value bands (amendment 2026-10-07, third entry).

    The bands were a private transcription of §7.1 in inline literals beside
    ``supervised.combination.zone_of``'s named constants, under §7.1's zone names. Until
    amendment 2026-11-18 Test D's whole verdict was "does the perturbed p land in the same band
    as the unperturbed one", so a boundary drifting between the two moved ``is_robust`` and
    nothing else; the bands are reported since. The band function reads the combination rule's
    constants; these cells pin §7.1's numbers through it, and that each band is the p range of
    the §7.2 zone it sits under.
    """

    @pytest.mark.parametrize("p_value", [float("nan"), -0.1, 1.7, float("inf")])
    def test_a_p_value_outside_0_1_is_refused(self, p_value: float) -> None:
        """NaN read as the clean-null band; ``zone_of`` refuses it (chunk 1, I5; X1)."""
        with pytest.raises(ValueError):
            _p_value_band(p_value)

    @pytest.mark.parametrize(("p_value", "band", "zone"), _SECTION_7_1_BANDS)
    def test_literal_section_7_1_boundaries(self, p_value: float, band: str, zone: str) -> None:
        from gcpsig.supervised.test_d import _p_value_band

        assert _p_value_band(p_value) == band

    @pytest.mark.parametrize(("p_value", "band", "zone"), _SECTION_7_1_BANDS)
    def test_a_band_is_the_p_range_of_its_section_7_2_zone(
        self, p_value: float, band: str, zone: str
    ) -> None:
        from gcpsig.supervised.combination import Zone, zone_of
        from gcpsig.supervised.test_d import _p_value_band

        # The effect-size conjunct and the CI split are §7.2's, read on the unperturbed Test A;
        # fixed here at the settings under which a zone is its p range.
        combined = zone_of(p_value, effect_exceeds_threshold=True, effect_ci_excludes_null=False)
        assert combined is Zone(zone)
        assert _p_value_band(p_value) == band


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions
# ---------------------------------------------------------------------------


class TestSeedAndConstructionBranches:
    """``run_test_d``'s two ``is None`` switches, both of which invert silently."""

    @staticmethod
    def _fixture(tmp_path: Path) -> tuple[list[Window], Callable[[Window], list[Window]]]:
        ev_archive = _emit(tmp_path / "events", generator=BinomialNullGenerator(), seed=1, n_days=4)
        ba_archive = _emit(
            tmp_path / "baselines", generator=BinomialNullGenerator(), seed=2, n_days=4
        )
        events = _windows(ev_archive, hour=12, duration_seconds=60, n_days=4)
        baselines = _windows(ba_archive, hour=6, duration_seconds=60, n_days=4)
        return events, _make_factory(events, baselines)

    @staticmethod
    def _signature(res: TestDResult) -> tuple[float, tuple[float, ...]]:
        """Every p-value the run produced, unperturbed first."""
        return (
            res.unperturbed_result.p_value,
            tuple(r.p_value for r in res.perturbation_results.values()),
        )

    def test_seed_none_is_reproducible_and_a_supplied_seed_is_used(self, tmp_path: Path) -> None:
        """``if seed is None`` decides between "pass None down" and "spawn children".

        Inverted, the default ``seed=None`` would reach ``SeedSequence(None)``, which draws **OS
        entropy** and makes every Test D run irreproducible, and a *supplied* seed would be
        discarded in favour of all-``None`` child seeds for the twelve perturbations. Since the
        unperturbed run takes the seed itself (chunk 1, K2), two different seeds still differ there,
        so the perturbations' p-values are compared on their own: with them alone dropping the
        supplied seed, this test passed (chunk 1, C5). ``CLAUDE.md``: "One reproducibility seed …
        all randomness flows through it."
        """
        events, factory = self._fixture(tmp_path)
        kw = {
            "depth": 4,
            "c_phi": 0.05,
            "B": 20,
            "exploratory_reason": SUB_FLOOR_TEST,
        }
        default_a = _run_d(events, factory, seed=None, **kw)  # type: ignore[arg-type]
        default_b = _run_d(events, factory, seed=None, **kw)  # type: ignore[arg-type]
        assert self._signature(default_a) == self._signature(default_b), (
            "the default seed path must be reproducible; SeedSequence(None) is not"
        )
        at_7 = self._signature(_run_d(events, factory, seed=7, **kw))  # type: ignore[arg-type]
        at_8 = self._signature(_run_d(events, factory, seed=8, **kw))  # type: ignore[arg-type]
        assert at_7[1] != at_8[1], "a supplied seed must reach the perturbations' streams"

    @pytest.mark.parametrize("seed", [None, RNG_SEED, 7])
    def test_the_unperturbed_run_is_the_headline_test_a(
        self, tmp_path: Path, seed: int | None
    ) -> None:
        """§6.4 compares each perturbation with "the Test A result", the run §7.2 zones (K2).

        Oracle: a direct Test A call on the same windows, baselines and seed, as the headline run
        makes it. Test D's unperturbed run took a child spawned from ``seed``, so at an explicit
        seed its p was a second draw, whose band can differ from the headline's near a cut-off
        (0.4239 against 0.4364 at ``RNG_SEED`` in the review's probe: 12 events against 12, 60 s,
        a 0.04σ mean shift, depth 4, B = 400; not this fixture).
        """
        events, factory = self._fixture(tmp_path)
        kw: dict[str, Any] = {
            "depth": 4,
            "c_phi": 0.5,
            "B": 200,
            "exploratory_reason": SUB_FLOOR_TEST,
        }
        headline = run_test_a_on_features(
            stack_window_features(events, tau=SUBPATH_TAU_HEADLINE, depth=4),
            stack_window_features(
                [b for e in events for b in factory(e)], tau=SUBPATH_TAU_HEADLINE, depth=4
            ),
            T_seconds=60,
            kernel="linear",
            seed=seed,
            **kw,
        )
        result = run_test_d(events, factory, headline=headline, seed=seed, **kw)
        assert result.unperturbed_result.mmd_squared == headline.mmd_squared
        assert result.unperturbed_result.p_value == headline.p_value
        assert result.band_unperturbed == _p_value_band(headline.p_value)

    @pytest.mark.parametrize("how", ["baselines reordered", "another seed"])
    def test_a_headline_the_unperturbed_run_does_not_reproduce_is_refused(
        self, tmp_path: Path, how: str
    ) -> None:
        """The band §6.4 compares against is the headline's, whatever the factory does (S2).

        The same baselines in another order give the same statistic and a different p: the
        review's probe moved p from 0.0539 to 0.0420, across the 0.05 cut. A factory faithful to
        §4.5's "drawn at random" draws a different set. Test D now checks its unperturbed run
        against the headline it is given, field for field.
        """
        events, factory = self._fixture(tmp_path)
        kw: dict[str, Any] = {
            "depth": 4,
            "c_phi": 0.5,
            "B": 200,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 7,
        }
        right = _headline(events, factory, **kw)
        if how == "baselines reordered":
            baselines = [b for e in events for b in factory(e)][::-1]
            wrong = run_test_a_on_features(
                stack_window_features(events, tau=SUBPATH_TAU_HEADLINE, depth=4),
                stack_window_features(baselines, tau=SUBPATH_TAU_HEADLINE, depth=4),
                T_seconds=60,
                kernel="linear",
                **kw,
            )
            assert wrong.mmd_squared == pytest.approx(right.mmd_squared, rel=1e-12)
        else:
            wrong = _headline(events, factory, **{**kw, "seed": 8})
        assert wrong.p_value != right.p_value  # the fixture separates them
        run_test_d(events, factory, headline=right, **kw)
        with pytest.raises(ValueError):
            run_test_d(events, factory, headline=wrong, **kw)

    @pytest.mark.parametrize("excluded_arm", [True, False])
    def test_every_perturbed_window_stays_in_the_runs_out_of_bound_arm(
        self, tmp_path: Path, excluded_arm: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§8's out-of-bound arm reaches all twelve perturbations, through ``run_test_d`` (K4).

        Every Test A run Test D makes is recorded with the arms of its windows. A re-slice came
        back as the primary analysis, out-of-bound trials retained, so on the exclusion arm the
        perturbations read trials the unperturbed run had removed. The factory sees the primary
        analysis in both arms (2026-11-11, third entry; S4), so the arm is read off the runs.
        """
        import gcpsig.supervised.test_d as td

        events, factory = self._fixture(tmp_path)
        if excluded_arm:
            events = [w.without_out_of_bound() for w in events]
        arms: list[set[bool]] = []
        real = td._run_one_test_a

        def recording(
            event_windows: list[Window], baseline_windows: list[Window], **kw: Any
        ) -> TestAResult:
            arms.append({w.out_of_bound_excluded for w in (*event_windows, *baseline_windows)})
            return real(event_windows, baseline_windows, **kw)

        monkeypatch.setattr(td, "_run_one_test_a", recording)
        _run_d(events, factory, depth=4, c_phi=0.5, B=20, exploratory_reason=SUB_FLOOR_TEST, seed=3)
        assert len(arms) == 1 + len(PERTURBATION_LABELS)
        assert all(a == {excluded_arm} for a in arms)

    @pytest.mark.parametrize("excluded_arm", [True, False])
    def test_the_factory_matches_on_the_primary_analysis_in_both_arms(
        self, tmp_path: Path, excluded_arm: bool
    ) -> None:
        """§4.5's matching inputs read the primary's cells on §8's arm (2026-11-11, third; S4)."""
        events, factory = self._fixture(tmp_path)
        if excluded_arm:
            events = [w.without_out_of_bound() for w in events]
        seen: list[bool] = []

        def spy(window: Window) -> list[Window]:
            seen.append(window.out_of_bound_excluded)
            return factory(window)

        _run_d(
            events,
            spy,
            headline_factory=factory,
            depth=4,
            c_phi=0.5,
            B=20,
            exploratory_reason=SUB_FLOOR_TEST,
            seed=3,
        )
        assert len(seen) == len(events) * (1 + len(PERTURBATION_LABELS))
        assert set(seen) == {False}

    def test_whole_window_construction_is_selected_by_tau_none(self, tmp_path: Path) -> None:
        """``if sub_window_tau is None`` picks the m = 1 §5.1 descriptive echo.

        The whole-window branch is a documented, reachable configuration
        (``sub_window_tau: int | None``) and no test ever passed ``None``, so the
        switch could invert: ``None`` would be routed into the sub-path builder
        (which needs an integer τ) and an integer τ into the whole-window builder,
        silently swapping the confirmatory construction for the descriptive one.
        """
        events, factory = self._fixture(tmp_path)
        kw = {
            "depth": 4,
            "c_phi": 0.05,
            "B": 30,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 42,
        }
        whole = _run_d(events, factory, sub_window_tau=None, **kw)  # type: ignore[arg-type]
        subpath = _run_d(events, factory, **kw)  # type: ignore[arg-type]
        # Both are legal runs over the same 60 s windows…
        assert whole.unperturbed_result.T_seconds == 60
        assert subpath.unperturbed_result.T_seconds == 60
        # …but they are different constructions, so different statistics.
        assert whole.unperturbed_result.mmd_squared != subpath.unperturbed_result.mmd_squared


# ---------------------------------------------------------------------------
# §6.4's admission of a perturbed window (amendment 2026-11-10, second entry)
# ---------------------------------------------------------------------------


def _drop_seconds(archive: Path, year: int, start: datetime, n_seconds: int) -> None:
    """Remove every egg's rows for ``n_seconds`` from ``start``: those cells read as null."""
    path = archive / f"{year}.parquet"
    df = pq.read_table(path).to_pandas()
    gap = (df["timestamp"] >= start) & (df["timestamp"] < start + timedelta(seconds=n_seconds))
    assert int(gap.sum()) > 0
    pq.write_table(
        pa.Table.from_pandas(df.loc[~gap], schema=PARQUET_SCHEMA, preserve_index=False), path
    )


def _flag_out_of_bound(
    archive: Path, year: int, start: datetime, n_seconds: int, eggs: tuple[int, ...]
) -> None:
    """Mark ``eggs``' trials out of bound for ``n_seconds`` from ``start``, as the cleaner does."""
    path = archive / f"{year}.parquet"
    df = pq.read_table(path).to_pandas()
    span = (
        (df["timestamp"] >= start)
        & (df["timestamp"] < start + timedelta(seconds=n_seconds))
        & df["egg_id"].isin(eggs)
    )
    assert int(span.sum()) == n_seconds * len(eggs)
    df.loc[span, "trial_sum"] = 150.0  # |150 - 100| >= 45
    df.loc[span, "out_of_bound"] = True
    pq.write_table(pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), path)


def _nearest_event_factory(
    events: list[Window], baselines: list[Window]
) -> Callable[[Window], list[Window]]:
    """Each window, perturbed or not, takes the baseline of the event it is nearest to."""

    def factory(window: Window) -> list[Window]:
        i = min(range(len(events)), key=lambda k: abs(events[k].t_start - window.t_start))
        return [_matched_like(baselines[i], events[i], window)]

    return factory


class TestAPerturbedWindowIsAdmittedByTheRegisteredRules:
    """§6.4 reads each perturbed window by §4.3, §4.2 and §4.5, in that order (finding K3).

    An event a perturbed window would not admit leaves that perturbation only; the unperturbed
    run, the headline Test A, keeps every event. Until 2026-11-10 one unmatched perturbed window
    raised and left Test D, and §7.2's combined verdict, without a value.
    """

    KW: dict[str, Any] = {  # noqa: RUF012 — read-only settings
        "depth": 4,
        "c_phi": 0.5,
        "B": 20,
        "exploratory_reason": SUB_FLOOR_TEST,
        "seed": 5,
    }

    @staticmethod
    def _pair(tmp_path: Path, n_days: int = 6) -> tuple[Path, list[Window], list[Window]]:
        ev = _emit(tmp_path / "events", generator=BinomialNullGenerator(), seed=1, n_days=n_days)
        ba = _emit(tmp_path / "baselines", generator=BinomialNullGenerator(), seed=2, n_days=n_days)
        events = _windows(ev, hour=12, duration_seconds=60, n_days=n_days)
        baselines = _windows(ba, hour=6, duration_seconds=60, n_days=n_days)
        return ev, events, baselines

    def test_an_unmatched_perturbed_window_leaves_that_perturbation_only(
        self, tmp_path: Path
    ) -> None:
        _ev, events, baselines = self._pair(tmp_path)
        factory = _make_factory(events, baselines)
        unmatched = events[0].t_start + timedelta(seconds=60)

        def sparse(window: Window) -> list[Window]:
            return [] if window.t_start == unmatched else factory(window)

        res = _run_d(events, sparse, **self.KW)
        assert res.excluded_events["start+60s"] == {0: "no_baseline_match"}
        assert res.baseline_counts["start+60s"] == {0: 0, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1}
        assert res.perturbation_results["start+60s"].n_event_paths == 5
        assert res.perturbation_results["start+60s"].n_baseline_paths == 5
        for label in PERTURBATION_LABELS:
            if label != "start+60s":
                assert res.excluded_events[label] == {}
                assert res.perturbation_results[label].n_event_paths == 6
        assert res.unperturbed_result.n_event_paths == 6

    @pytest.mark.parametrize("arm", [False, True])
    def test_a_perturbed_window_over_30_percent_null_is_left_out_and_not_matched(
        self, tmp_path: Path, arm: bool
    ) -> None:
        """19 null seconds of 60 is over the bar; 18, exactly 30%, is not: "> 30%" (§4.2).

        In float64, 1 − coverage reads 0.30000000000000004 at 18 of 60, over a bar it sits on.
        On §8's out-of-bound arm the bar reads the primary's cells of the same perturbed span
        (amendment 2026-11-10, fourth entry), so an outage there excludes it too.
        """
        ev, events, baselines = self._pair(tmp_path)
        shifted = timedelta(seconds=1800)
        _drop_seconds(ev, 2020, events[0].t_start + shifted, 19)
        _drop_seconds(ev, 2020, events[1].t_start + shifted, 18)
        if arm:
            events = [w.without_out_of_bound() for w in events]
        asked: list[datetime] = []
        factory = _make_factory(events, baselines)

        def spy(window: Window) -> list[Window]:
            asked.append(window.t_start)
            return factory(window)

        res = _run_d(events, spy, headline_factory=factory, **self.KW)
        assert res.excluded_events["start+1800s"] == {0: "null_fraction"}
        assert 0 not in res.baseline_counts["start+1800s"]
        assert events[0].t_start + shifted not in asked
        assert res.baseline_counts["start+1800s"][1] == 1
        assert res.perturbation_results["start+1800s"].n_event_paths == 5

    @pytest.mark.parametrize("year", [1999, 2015])
    def test_a_perturbed_window_reaching_past_its_sets_is_left_out_unread(
        self, tmp_path: Path, year: int
    ) -> None:
        """§4.3 never adds the tuning set to the main set, and Study 1 analyses nothing past 2015.

        1999: the event archive stops on the tuning set's last day, and the last event's +30 min
        window falls on 2000-01-01, in the main set. 2015: it stops on the main set's last day,
        and that window falls on 2016-01-01, in no set, past the span Study 1 analyses (chunk 1,
        C1: no test reached this case). Reading either window would raise FileNotFoundError.
        *(Until amendment 2026-11-15 the first case was 2014, whose next day was in the
        replication set.)*
        """
        for name, seed in (("events", 1), ("baselines", 2)):
            PseudoArchiveEmitter(out_dir=tmp_path / name, egg_ids=(1, 2, 3, 4, 5)).emit(
                start_date=date(year, 12, 26),
                end_date=date(year, 12, 31),
                generator=BinomialNullGenerator(),
                seed=seed,
            )
        assert not (tmp_path / "events" / f"{year + 1}.parquet").exists()
        events = [
            build_window(
                tmp_path / "events", datetime(year, 12, d, 23, 40, tzinfo=timezone.utc), 60
            )
            for d in range(26, 32)
        ]
        baselines = [
            build_window(tmp_path / "baselines", datetime(year, 12, d, 6, tzinfo=timezone.utc), 60)
            for d in range(26, 32)
        ]
        res = _run_d(events, _nearest_event_factory(events, baselines), **self.KW)
        assert res.excluded_events["start+1800s"] == {5: "split_boundary"}
        assert 5 not in res.baseline_counts["start+1800s"]
        # The other five cross midnight inside their own set, and stay.
        assert res.perturbation_results["start+1800s"].n_event_paths == 5
        for label in PERTURBATION_LABELS:
            if label != "start+1800s":
                assert res.excluded_events[label] == {}

    def test_the_end_of_2014_is_no_boundary(self, tmp_path: Path) -> None:
        """Amendment 2026-11-15: 2015 is the main set's last year, so a +30 min window that falls
        on 2015-01-01 is inside its event's set and is read. Until then it was left out."""
        for name, seed in (("events", 1), ("baselines", 2)):
            PseudoArchiveEmitter(out_dir=tmp_path / name, egg_ids=(1, 2, 3, 4, 5)).emit(
                start_date=date(2014, 12, 26),
                end_date=date(2015, 1, 1),
                generator=BinomialNullGenerator(),
                seed=seed,
            )
        events = [
            build_window(
                tmp_path / "events", datetime(2014, 12, d, 23, 40, tzinfo=timezone.utc), 60
            )
            for d in range(26, 32)
        ]
        baselines = [
            build_window(tmp_path / "baselines", datetime(2014, 12, d, 6, tzinfo=timezone.utc), 60)
            for d in range(26, 32)
        ]
        res = _run_d(events, _nearest_event_factory(events, baselines), **self.KW)
        assert all(not excluded for excluded in res.excluded_events.values())
        assert res.perturbation_results["start+1800s"].n_event_paths == 6

    @pytest.mark.parametrize("n_seconds", [50, 60])
    def test_on_the_out_of_bound_arm_the_null_bar_reads_the_primary_s_cells(
        self, tmp_path: Path, n_seconds: int
    ) -> None:
        """§8's arm removes trials, not events: §4.2's bar reads the primary (chunk 1, I2).

        Amendment 2026-11-10 (fourth entry). Two of five eggs out of bound for 50 or all 60 s of
        one event's +30 min window: on the arm's own cells that is 100 or 120 null of 300, over the
        bar, and the event left the arm's perturbation while the primary kept it.
        """
        ev, events, baselines = self._pair(tmp_path)
        shifted = events[0].t_start + timedelta(seconds=1800)
        _flag_out_of_bound(ev, 2020, shifted, n_seconds, eggs=(3, 4))
        arm = [w.without_out_of_bound() for w in events]
        # The case is live: read on its own cells, the arm's window is over the bar.
        assert exceeds_null_bar(arm[0].with_start_offset(1800))
        assert not exceeds_null_bar(events[0].with_start_offset(1800))
        factory = _make_factory(events, baselines)
        for run in (events, arm):
            res = _run_d(run, factory, **self.KW)
            assert res.excluded_events["start+1800s"] == {}
            assert res.perturbation_results["start+1800s"].n_event_paths == 6

    @pytest.mark.parametrize("mismatch", ["duration", "arm", "excluded_eggs"])
    def test_a_baseline_of_another_duration_arm_or_egg_rule_is_refused(
        self, tmp_path: Path, mismatch: str
    ) -> None:
        """Each window is compared with baselines of its duration, §8 arm and egg rule (I1, S5).

        The registered window's baseline for every perturbation put 450-s windows beside 900-s
        baselines at ×0.5, where a null rejected at p < 0.05 in 14% of draws; an exclusion-arm
        window beside primary baselines mixes two analyses.
        """
        _ev, events, baselines = self._pair(tmp_path, n_days=4)
        by_date = {e.t_start.date(): (e, b) for e, b in zip(events, baselines, strict=True)}

        def registered(window: Window) -> list[Window]:
            """The registered window's baseline, whatever the window's duration."""
            return [by_date[window.t_start.date()][1]]

        def arm(window: Window) -> list[Window]:
            """A baseline at the window's own duration, but always in §8's exclusion arm."""
            event, baseline = by_date[window.t_start.date()]
            assert baseline.parquet_dir is not None
            offset = window.t_start - event.t_start
            return [
                build_window(
                    baseline.parquet_dir, baseline.t_start + offset, window.duration_seconds
                ).without_out_of_bound()
            ]

        def unexcluded(window: Window) -> list[Window]:
            """A baseline at the window's duration and arm, read with no §4.2 egg exclusion."""
            event, baseline = by_date[window.t_start.date()]
            assert baseline.parquet_dir is not None
            offset = window.t_start - event.t_start
            return [
                build_window(
                    baseline.parquet_dir,
                    baseline.t_start + offset,
                    window.duration_seconds,
                    excluded_eggs=frozenset(),
                )
            ]

        if mismatch == "duration":
            factory = registered
        elif mismatch == "arm":
            # Test D applies the arm to an arm run's baselines itself (S4), so the mismatch a
            # factory can still make is an arm baseline beside a primary run.
            factory = arm
        else:
            factory = unexcluded
        with pytest.raises(ValueError):
            _run_d(events, factory, **self.KW)

    @pytest.mark.parametrize("days", [0, -35])
    def test_a_baseline_from_another_section_4_3_set_is_refused(
        self, tmp_path: Path, days: int
    ) -> None:
        """§4.5's pool is the event's own §4.3 set (2026-11-11, second entry; chunk 1, S3).

        A January 2000 main-set event's same-weekday window 35 days earlier is inside §4.5's
        ±45 days and in 1999, the tuning set, which §4.3 never adds to the main set. The same day
        is the control. *(Until amendment 2026-11-15 the case was a December 2014 event and a
        baseline in 2015, then the held-out replication set; the next test reads that case now.)*
        """
        for name, seed in (("events", 1), ("baselines", 2)):
            emitter = PseudoArchiveEmitter(out_dir=tmp_path / name, egg_ids=(1, 2, 3, 4, 5))
            emitter.emit(
                start_date=date(2000, 1, 5),
                end_date=date(2000, 1, 10),
                generator=BinomialNullGenerator(),
                seed=seed,
            )
        PseudoArchiveEmitter(out_dir=tmp_path / "baselines", egg_ids=(1, 2, 3, 4, 5)).emit(
            start_date=date(1999, 12, 1),
            end_date=date(1999, 12, 6),
            generator=BinomialNullGenerator(),
            seed=3,
        )
        events = [
            build_window(tmp_path / "events", datetime(2000, 1, d, 12, tzinfo=timezone.utc), 60)
            for d in range(5, 11)
        ]

        def factory(window: Window) -> list[Window]:
            other = window.t_start - timedelta(hours=6) + timedelta(days=days)
            return [build_window(tmp_path / "baselines", other, window.duration_seconds)]

        if days == 0:
            res = _run_d(events, factory, **self.KW)
            assert all(not e for e in res.excluded_events.values())
        else:
            with pytest.raises(ValueError):
                _run_d(events, factory, **self.KW)

    def test_a_december_2014_event_may_take_a_baseline_from_2015(self, tmp_path: Path) -> None:
        """Amendment 2026-11-15: 2015 is in the main set, so the same-weekday window 35 days after
        a December 2014 event is in its own set's pool. Until then Test D refused it."""
        for name, seed in (("events", 1), ("baselines", 2)):
            emitter = PseudoArchiveEmitter(out_dir=tmp_path / name, egg_ids=(1, 2, 3, 4, 5))
            emitter.emit(
                start_date=date(2014, 12, 1),
                end_date=date(2014, 12, 6),
                generator=BinomialNullGenerator(),
                seed=seed,
            )
        PseudoArchiveEmitter(out_dir=tmp_path / "baselines", egg_ids=(1, 2, 3, 4, 5)).emit(
            start_date=date(2015, 1, 5),
            end_date=date(2015, 1, 10),
            generator=BinomialNullGenerator(),
            seed=3,
        )
        events = [
            build_window(tmp_path / "events", datetime(2014, 12, d, 12, tzinfo=timezone.utc), 60)
            for d in range(1, 7)
        ]

        def factory(window: Window) -> list[Window]:
            later = window.t_start - timedelta(hours=6) + timedelta(days=35)
            return [build_window(tmp_path / "baselines", later, window.duration_seconds)]

        res = _run_d(events, factory, **self.KW)
        assert all(not e for e in res.excluded_events.values())
        assert res.perturbation_results["start+1800s"].n_event_paths == 6

    def test_on_the_out_of_bound_arm_section_4_5_coverage_reads_the_primary(
        self, tmp_path: Path
    ) -> None:
        """§4.5's coverage match reads the primary's cells on §8's arm (2026-11-11, third; S4).

        Two of five eggs out of bound for 20 of 60 s put event 0's arm window at coverage
        0.867 against its baselines' 1.000, outside ±0.10, where the primary is at 1.000: the
        arm found no baseline for it, registered or 30 min on, while the primary did.
        """
        ev, _events, baselines = self._pair(tmp_path)
        first = datetime(2020, 1, 1, 12, tzinfo=timezone.utc)
        for start in (first, first + timedelta(seconds=1800)):
            _flag_out_of_bound(ev, 2020, start, 20, eggs=(3, 4))
        primary = _windows(ev, hour=12, duration_seconds=60, n_days=6)
        arm = [w.without_out_of_bound() for w in primary]
        assert arm[0].coverage < 0.9 and primary[0].coverage == 1.0  # the case is live
        base = _make_factory(primary, baselines)

        def coverage_matched(window: Window) -> list[Window]:
            return [b for b in base(window) if abs(b.coverage - window.coverage) <= 0.10]

        for run in (primary, arm):
            res = _run_d(run, coverage_matched, headline_factory=base, **self.KW)
            assert all(not e for e in res.excluded_events.values())
            assert res.unperturbed_result.n_event_paths == 6

    def test_a_perturbation_that_admits_no_event_stops_the_run(self, tmp_path: Path) -> None:
        _ev, events, baselines = self._pair(tmp_path, n_days=4)
        factory = _make_factory(events, baselines)
        registered = {w.t_start for w in events}

        def only_registered(window: Window) -> list[Window]:
            shift = window.t_start - min(registered, key=lambda t: abs(t - window.t_start))
            return [] if shift == timedelta(seconds=-60) else factory(window)

        with pytest.raises(ValueError):
            _run_d(events, only_registered, **self.KW)

    def test_the_split_check_reads_the_span_the_perturbation_reads(self, tmp_path: Path) -> None:
        """§4.3 is checked on a span derived without reading; it must be the window then read."""
        _ev, events, _ba = self._pair(tmp_path, n_days=1)
        for kind, magnitude in _PERTURBATIONS.values():
            window = _perturb_one(events[0], kind, magnitude)
            assert _perturbed_span(events[0], kind, magnitude) == (
                window.t_start,
                window.duration_seconds,
            )


class TestAWindowWithNoCompleteSubPathHasNoFeature:
    """§5.1's feature is the mean over the sub-paths with a reporting egg in every second.

    Amendment 2026-11-11, fourth entry (chunk 1, S1). A perturbed window none of whose sub-windows
    is complete has no feature, so its event leaves that perturbation only, as under §4.3, §4.2
    and §4.5. The check reads the primary analysis's cells, as §4.2's bar does. A registered
    window, a baseline, or an arm window in that state is refused: §4.5 passes such a baseline
    over, and the headline does not hold such an event. At τ_s = 3 the 30% bar excludes the window
    first, so the cases run at the τ_s = 15 rung, where one second in fifteen is enough.
    """

    KW: dict[str, Any] = {  # noqa: RUF012 — read-only settings
        "depth": 4,
        "c_phi": 0.5,
        "B": 20,
        "exploratory_reason": SUB_FLOOR_TEST,
        "seed": 5,
    }
    SHIFT = timedelta(seconds=1800)

    @staticmethod
    def _pair(tmp_path: Path, n_days: int = 6) -> tuple[Path, Path, list[Window], list[Window]]:
        ev = _emit(tmp_path / "events", generator=BinomialNullGenerator(), seed=1, n_days=n_days)
        ba = _emit(tmp_path / "baselines", generator=BinomialNullGenerator(), seed=2, n_days=n_days)
        events = _windows(ev, hour=12, duration_seconds=60, n_days=n_days)
        baselines = _windows(ba, hour=6, duration_seconds=60, n_days=n_days)
        return ev, ba, events, baselines

    @staticmethod
    def _one_second_in_each_rung_sub_window(archive: Path, start: datetime, n: int = 4) -> None:
        """Empty one second in each of the first ``n`` 15-second sub-windows from ``start``."""
        for k in range(n):
            _drop_seconds(archive, 2020, start + timedelta(seconds=15 * k + 7), 1)

    @pytest.mark.parametrize("arm", [False, True])
    def test_at_the_rung_its_event_leaves_that_perturbation_only(
        self, tmp_path: Path, arm: bool
    ) -> None:
        """4 empty seconds of 60, far under §4.2's bar, and no 15-second sub-window is whole."""
        ev, _ba, events, baselines = self._pair(tmp_path)
        self._one_second_in_each_rung_sub_window(ev, events[0].t_start + self.SHIFT)
        # Three of event 1's four sub-windows hit: one complete sub-path is a feature.
        self._one_second_in_each_rung_sub_window(ev, events[1].t_start + self.SHIFT, n=3)
        if arm:
            events = [w.without_out_of_bound() for w in events]
        asked: list[datetime] = []
        factory = _make_factory(events, baselines)

        def spy(window: Window) -> list[Window]:
            asked.append(window.t_start)
            return factory(window)

        res = _run_d(
            events, spy, headline_factory=factory, sub_window_tau=SUBPATH_TAU_ROBUSTNESS, **self.KW
        )
        assert res.excluded_events["start+1800s"] == {0: "no_complete_subpath"}
        assert 0 not in res.baseline_counts["start+1800s"]
        assert events[0].t_start + self.SHIFT not in asked
        assert res.baseline_counts["start+1800s"][1] == 1
        assert res.perturbation_results["start+1800s"].n_event_paths == 5
        for label in PERTURBATION_LABELS:
            if label != "start+1800s":
                assert res.excluded_events[label] == {}
                assert res.perturbation_results[label].n_event_paths == 6
        assert res.unperturbed_result.n_event_paths == 6

    def test_at_the_headline_scale_the_same_window_keeps_its_event(self, tmp_path: Path) -> None:
        """The four empty seconds cost 4 of the window's 20 three-second sub-paths, not the event."""
        ev, _ba, events, baselines = self._pair(tmp_path)
        self._one_second_in_each_rung_sub_window(ev, events[0].t_start + self.SHIFT)
        res = _run_d(events, _make_factory(events, baselines), **self.KW)
        assert res.excluded_events["start+1800s"] == {}
        assert res.perturbation_results["start+1800s"].n_event_paths == 6

    def test_a_baseline_with_none_is_refused(self, tmp_path: Path) -> None:
        _ev, ba, events, baselines = self._pair(tmp_path)
        self._one_second_in_each_rung_sub_window(ba, baselines[0].t_start + self.SHIFT)
        with pytest.raises(NoCompleteSubpathError):
            _run_d(
                events,
                _make_factory(events, baselines),
                sub_window_tau=SUBPATH_TAU_ROBUSTNESS,
                **self.KW,
            )

    def test_a_registered_window_with_none_is_refused(self, tmp_path: Path) -> None:
        ev, _ba, events, baselines = self._pair(tmp_path)
        self._one_second_in_each_rung_sub_window(ev, events[0].t_start)
        events = _windows(ev, hour=12, duration_seconds=60, n_days=6)
        with pytest.raises(NoCompleteSubpathError):
            run_test_d(
                events,
                _make_factory(events, baselines),
                headline=_any_headline(),
                sub_window_tau=SUBPATH_TAU_ROBUSTNESS,
                **self.KW,
            )

    def test_on_the_out_of_bound_arm_the_check_reads_the_primary_s_cells(
        self, tmp_path: Path
    ) -> None:
        """§8's arm removes trials, not events (amendment 2026-11-10, fourth entry).

        Every egg out of bound for one second in each 15-second sub-window of one event's +30 min
        window. The primary keeps every second, so it admits the event and analyses it. The arm's
        window has no complete sub-path: read on its own cells the event would leave the arm
        alone, so the run is refused instead.
        """
        ev, _ba, events, baselines = self._pair(tmp_path)
        for k in range(4):
            _flag_out_of_bound(
                ev,
                2020,
                events[0].t_start + self.SHIFT + timedelta(seconds=15 * k + 7),
                1,
                eggs=(1, 2, 3, 4, 5),
            )
        factory = _make_factory(events, baselines)
        res = _run_d(events, factory, sub_window_tau=SUBPATH_TAU_ROBUSTNESS, **self.KW)
        assert res.excluded_events["start+1800s"] == {}
        assert res.perturbation_results["start+1800s"].n_event_paths == 6
        arm = [w.without_out_of_bound() for w in events]
        with pytest.raises(NoCompleteSubpathError):
            _run_d(arm, factory, sub_window_tau=SUBPATH_TAU_ROBUSTNESS, **self.KW)


class TestOneFactoryPerContrast:
    """``baseline_factory_for``: each perturbation is its own contrast (§4.5, amendment
    2026-11-14), so a caller can draw each from a pool of its own. Oracle: the call order
    ``run_test_d`` documents, and the single-factory run on the same windows."""

    def _windows(self, tmp_path: Path) -> tuple[list[Window], list[Window]]:
        ev = _emit(tmp_path / "events", generator=BinomialNullGenerator(), seed=21, n_days=4)
        ba = _emit(tmp_path / "baselines", generator=BinomialNullGenerator(), seed=22, n_days=4)
        return (
            _windows(ev, hour=12, duration_seconds=60, n_days=4),
            _windows(ba, hour=6, duration_seconds=60, n_days=4),
        )

    def test_it_is_asked_for_once_per_contrast_in_order(self, tmp_path: Path) -> None:
        events, baselines = self._windows(tmp_path)
        factory = _make_factory(events, baselines)
        kw: dict[str, Any] = {
            "depth": 4,
            "c_phi": 0.05,
            "B": 50,
            "exploratory_reason": SUB_FLOOR_TEST,
            "seed": 7,
        }
        headline = _headline(events, factory, **kw)
        asked: list[str | None] = []

        def factory_for(label: str | None) -> Callable[[Window], list[Window]]:
            asked.append(label)
            return factory

        split = run_test_d(events, None, baseline_factory_for=factory_for, headline=headline, **kw)
        assert asked == [None, *PERTURBATION_LABELS]
        single = run_test_d(events, factory, headline=headline, **kw)
        assert {k: r.p_value for k, r in split.perturbation_results.items()} == {
            k: r.p_value for k, r in single.perturbation_results.items()
        }

    def test_exactly_one_form_is_given(self, tmp_path: Path) -> None:
        events, baselines = self._windows(tmp_path)
        factory = _make_factory(events, baselines)
        kw: dict[str, Any] = {
            "depth": 4,
            "c_phi": 0.05,
            "B": 50,
            "exploratory_reason": SUB_FLOOR_TEST,
        }
        headline = _any_headline()
        with pytest.raises(ValueError):
            run_test_d(events, None, headline=headline, **kw)
        with pytest.raises(ValueError):
            run_test_d(
                events, factory, baseline_factory_for=lambda _: factory, headline=headline, **kw
            )


def test_perturbation_spec_reads_each_label_as_its_kind_and_size() -> None:
    """The accessor the second window rule moves its tiles by (amendment 2026-11-25)."""
    from gcpsig.supervised.test_d import PERTURBATION_LABELS, perturbation_spec

    assert perturbation_spec("start-60s") == ("start_offset", -60.0)
    assert perturbation_spec("start+1800s") == ("start_offset", 1800.0)
    assert perturbation_spec("duration*0.75") == ("duration_scale", 0.75)
    assert len({perturbation_spec(label) for label in PERTURBATION_LABELS}) == 12
    with pytest.raises(KeyError):
        perturbation_spec("start+120s")
