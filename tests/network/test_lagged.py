"""Tests for ``gcpsig.network.lagged`` — §7.8's lagged-correlation supplementary (A1).

Oracles, named per test:

- **Phase 5's own M_b** for the zero-lag case: with the lag set ``{0}`` the lag-augmented matrix
  is M_b (:func:`gcpsig.network.statistics.correlation_matrix`) and its triple is
  :func:`gcpsig.network.phase5.registered_triple`'s.
- **Pearson's definition, computed independently** by :func:`numpy.corrcoef` on the shifted
  slices, for every lag.
- **A planted lagged coupling** (synthetic, its lag and size known) for what the analysis is for:
  coupling at a lag M_b cannot see.
- **The real document** for the lag set (``docs/testing_instructions.md`` §2.8).
- **The period half's weighted means written out**: a tile of block b weighs ``n_b ** −½``, so
  each mean is ``Σ_b √n_b m_b / Σ_b √n_b`` over the blocks' own means ``m_b`` (Phase 5's period
  statistic's ``mean_x`` and ``mean_y``, :func:`gcpsig.supervised.period_rule.group_statistics`),
  on blocks built so the tile-weighted, the plain tile and the block-equal means all differ.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.mmd import ProtocolViolationError
from gcpsig.network import lagged
from gcpsig.network.lagged import (
    LAGGED_NULL_DRAWS,
    LAGS_SECONDS,
    lag_augmented_matrix,
    lag_augmented_triple,
    lagged_null_moments,
    lagged_null_seed,
    lagged_period_reading,
    run_lagged_correlation,
)
from gcpsig.network.phase5 import (
    NULL_DRAWS,
    SUMMARY_NAMES,
    registered_triple,
    window_null_seed,
    zero_variance_eggs,
)
from gcpsig.network.statistics import correlation_matrix
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr

_PREREG = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"
_T0 = datetime(2001, 1, 1, tzinfo=timezone.utc)
_REASON = "unit test: few null draws keep the fixture fast"


def _window(
    sums: npt.NDArray[np.floating], k: int, valid: npt.NDArray[np.bool_] | None = None
) -> Window:
    arr = np.asarray(sums, dtype=np.float32)
    mask = np.ones(arr.shape, dtype=bool) if valid is None else valid
    arr = np.where(mask, arr, np.nan).astype(np.float32)
    return Window(
        t_start=_T0 + timedelta(hours=k),
        duration_seconds=arr.shape[0],
        egg_ids=tuple(range(1, arr.shape[1] + 1)),
        trial_sums=arr,
        valid_mask=mask,
    )


def _null(k: int, *, n_seconds: int = 900, n_eggs: int = 6) -> Window:
    return _window(BinomialNullGenerator().generate(n_seconds, n_eggs, seed=1000 + k), k)


def _lagged_pairs(k: int, *, rho: float = 0.3, n_seconds: int = 900) -> Window:
    """Four eggs: egg 2 trails egg 1 by 60 s, egg 4 trails egg 3 by 150 s, each at correlation ρ.

    z₁(t) = √ρ g(t + 60) + √(1 − ρ) ε₁(t), z₂(t) = √ρ g(t) + √(1 − ρ) ε₂(t), so
    corr(z₁(t), z₂(t + 60)) = ρ and the zero-lag correlation is 0; likewise eggs 3 and 4 at 150 s.
    """
    rng = np.random.default_rng(7000 + k)
    g = rng.standard_normal(n_seconds + 60)
    h = rng.standard_normal(n_seconds + 150)
    e = rng.standard_normal((n_seconds, 4))
    a, b = np.sqrt(rho), np.sqrt(1.0 - rho)
    z = np.column_stack(
        [
            a * g[60:] + b * e[:, 0],
            a * g[:n_seconds] + b * e[:, 1],
            a * h[150:] + b * e[:, 2],
            a * h[:n_seconds] + b * e[:, 3],
        ]
    )
    return _window(100.0 + np.sqrt(50.0) * z, k)


# ---------------------------------------------------------------------------
# The matrix
# ---------------------------------------------------------------------------


class TestTheMatrix:
    def test_the_lags_are_section_7_8s(self) -> None:
        """The lag set read off the real §7.8 bullet, its minus signs as the document writes them."""
        text = _PREREG.read_text(encoding="utf-8")
        bullet = re.search(r"- \*\*Lagged correlation \(probes A1\):\*\*[^\n]*", text)
        assert bullet, "§7.8's lagged-correlation bullet has moved"
        found = re.search(r"τ ∈ \{([^}]*)\} s", bullet.group(0))
        assert found
        lags = tuple(
            int(v.strip().replace("\N{MINUS SIGN}", "-")) for v in found.group(1).split(",")
        )
        assert lags == LAGS_SECONDS

    def test_at_zero_lag_it_is_m_b(self) -> None:
        """Oracle: Phase 5's M_b. With the lag set {0} nothing is shifted, so the matrix is the
        Pearson correlation of the de-meaned z-increments, and its triple is Phase 5's."""
        window = _null(1)
        matrix = lag_augmented_matrix(window, lags=(0,))
        np.testing.assert_allclose(
            matrix, correlation_matrix(z_score(window.trial_sums).T), rtol=0, atol=1e-12
        )
        np.testing.assert_allclose(
            lagged._lag_augmented_batch(z_score(window.trial_sums)[None], (0,), "signed")[0],
            matrix,
            rtol=0,
            atol=0,
        )
        from gcpsig.network.statistics import matrix_summary_triple

        np.testing.assert_allclose(
            np.asarray(matrix_summary_triple(matrix)), registered_triple(window), atol=1e-12
        )

    def test_each_lag_is_pearsons_correlation_of_the_shifted_slices(self) -> None:
        """Oracle: ``numpy.corrcoef`` on the slices, computed here independently. A pair's entry is
        the largest of its correlation at 0, egg j's series shifted forward by τ, and egg i's."""
        window = _null(2, n_seconds=300, n_eggs=5)
        z = z_score(window.trial_sums)
        tau = 60
        matrix = lag_augmented_matrix(window, lags=(-tau, 0, tau))
        n = z.shape[0]
        for i in range(5):
            for j in range(5):
                if i == j:
                    continue
                values = [
                    np.corrcoef(z[:, i], z[:, j])[0, 1],
                    np.corrcoef(z[: n - tau, i], z[tau:, j])[0, 1],
                    np.corrcoef(z[: n - tau, j], z[tau:, i])[0, 1],
                ]
                assert matrix[i, j] == pytest.approx(max(values), abs=1e-12)

    def test_it_is_symmetric_with_a_unit_diagonal(self) -> None:
        matrix = lag_augmented_matrix(_null(3))
        np.testing.assert_allclose(matrix, matrix.T, atol=0)
        np.testing.assert_allclose(np.diag(matrix), 1.0, atol=1e-12)

    def test_it_sees_a_coupling_at_a_lag_that_m_b_does_not(self) -> None:
        """The analysis's purpose (§7.8-A1): a 60-s and a 150-s lagged coupling at ρ = 0.3. Each
        coupled pair's lag-augmented entry is near ρ; its zero-lag M_b entry is near 0."""
        window = _lagged_pairs(1)
        matrix = lag_augmented_matrix(window)
        m_b = lag_augmented_matrix(window, lags=(0,))
        for i, j in ((0, 1), (2, 3)):
            assert matrix[i, j] == pytest.approx(0.3, abs=0.1)
            assert abs(m_b[i, j]) < 0.1
        # An uncoupled pair reads the largest of nine null correlations: small and positive.
        assert 0.0 < matrix[0, 2] < 0.15

    def test_the_three_maxima_differ_on_a_negative_lagged_coupling(self) -> None:
        """Egg 2 is egg 1 negated, 15 s later. The signed maximum reads the largest null
        correlation; the absolute maximum ≈ 1; the largest-magnitude value ≈ −1."""
        rng = np.random.default_rng(11)
        g = rng.standard_normal(615)
        z = np.column_stack([g[15:], -g[:600], rng.standard_normal(600)])
        z3 = z_score(_window(100.0 + np.sqrt(50.0) * z, 0).trial_sums)[None]
        lags = (-15, 0, 15)
        signed = lagged._lag_augmented_batch(z3, lags, "signed")[0, 0, 1]
        absolute = lagged._lag_augmented_batch(z3, lags, "absolute")[0, 0, 1]
        magnitude = lagged._lag_augmented_batch(z3, lags, "largest_magnitude")[0, 0, 1]
        assert signed < 0.2
        assert absolute == pytest.approx(1.0, abs=1e-6)
        assert magnitude == pytest.approx(-1.0, abs=1e-6)

    def test_an_unknown_maximum_is_refused(self) -> None:
        with pytest.raises(ValueError):
            lagged._lag_augmented_batch(
                np.random.default_rng(0).standard_normal((1, 10, 2)),
                (0,),
                "median",  # type: ignore[arg-type]
            )

    def test_the_run_reads_the_registered_maximum(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The constant is load-bearing: switching it changes what the triple reads."""
        window = _lagged_pairs(2)
        signed = lag_augmented_triple(window, null_draws=None)
        monkeypatch.setattr(lagged, "LAG_MAXIMUM", "absolute")
        absolute = lag_augmented_triple(window, null_draws=None)
        assert not np.allclose(signed, absolute)
        monkeypatch.setattr(lagged, "LAG_MAXIMUM", "median")
        with pytest.raises(ValueError):
            lag_augmented_triple(window, null_draws=None)


class TestRefusals:
    def test_asymmetric_lags_are_refused(self) -> None:
        with pytest.raises(ValueError):
            lag_augmented_matrix(_null(4), lags=(0, 15))
        with pytest.raises(ValueError):
            lag_augmented_matrix(_null(4), lags=(-15, 15))

    def test_a_lag_longer_than_the_window_is_refused(self) -> None:
        with pytest.raises(ValueError):
            lag_augmented_matrix(_null(4, n_seconds=200), lags=LAGS_SECONDS)

    def test_one_egg_is_refused(self) -> None:
        with pytest.raises(ValueError):
            lag_augmented_matrix(_null(4, n_eggs=1))

    def test_the_matrix_itself_still_refuses_a_zero_variance_egg(self) -> None:
        """:func:`lag_augmented_matrix` is the primitive: an egg with no valid trial has no
        correlation, and the matrix refuses it, as :func:`correlation_matrix` does. The reading
        leaves the egg out first (:class:`TestAnEggWithNoCorrelation`)."""
        sums = BinomialNullGenerator().generate(900, 4, seed=3)
        valid = np.ones((900, 4), dtype=bool)
        valid[:, 2] = False
        with pytest.raises(ValueError):
            lag_augmented_matrix(_window(sums, 9, valid))


def _reporting(k: int, *, egg: int, seconds: int, n_eggs: int = 4, last: bool = False) -> Window:
    """A null window whose egg ``egg`` (a column) reports only its first ``seconds`` seconds, or
    its last with ``last``."""
    sums = BinomialNullGenerator().generate(900, n_eggs, seed=2000 + k)
    valid = np.ones((900, n_eggs), dtype=bool)
    if last:
        valid[: 900 - seconds, egg] = False
    else:
        valid[seconds:, egg] = False
    return _window(sums, k, valid)


def _without(window: Window, column: int) -> Window:
    """The oracle's window: the same trials with one column taken out by hand."""
    keep = [i for i in range(len(window.egg_ids)) if i != column]
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=tuple(window.egg_ids[i] for i in keep),
        trial_sums=np.ascontiguousarray(window.trial_sums[:, keep]),
        valid_mask=np.ascontiguousarray(window.valid_mask[:, keep]),
    )


class TestAnEggWithNoCorrelation:
    """§7.8-A1 (amendment 2026-12-06, eighth entry): an egg with zero variance over the window, or
    over any lag-shifted span the matrix reads, is left out of that window's lag-augmented
    matrix, and the number left out is reported."""

    def test_an_egg_constant_only_over_a_lag_shifted_span_is_left_out_here_not_in_m_b(
        self,
    ) -> None:
        """Egg 3 reports only its first 200 seconds: over the window it varies, so §6.7 keeps it
        in M_b, but over ``[300, 900)``, the 300-s lag's span, it is all imputed zeros. Oracle: the
        triple of the window with egg 3 taken out by hand, its own null at the window's seed.
        Mirror: reporting 700 seconds, every span holds a measured second, nothing is left out
        and the triple is the whole window's."""
        window = _reporting(1, egg=2, seconds=200)
        assert zero_variance_eggs(window) == ()
        assert lagged.lagged_eggs(window) == (3,)
        read = lagged.lagged_triple(window, null_draws=20)
        assert read.eggs_left_out == (3,)
        want = lag_augmented_triple(_without(window, 2), null_draws=20)
        np.testing.assert_array_equal(read.triple, want)
        mirror = _reporting(1, egg=2, seconds=700)
        assert lagged.lagged_eggs(mirror) == ()
        read = lagged.lagged_triple(mirror, null_draws=20)
        assert read.eggs_left_out == ()
        assert not np.array_equal(
            read.triple, lag_augmented_triple(_without(mirror, 2), null_draws=20)
        )

    def test_an_egg_constant_only_over_the_leading_span_is_left_out_too(self) -> None:
        """The other end: egg 3 reports only its last 200 seconds, so it is all imputed zeros over
        ``[0, 600)``, the span the 300-s lag reads from the window's start. Oracle: the triple of
        the window with egg 3 taken out by hand. Mirror: reporting its last 700 seconds, nothing is
        left out."""
        window = _reporting(1, egg=2, seconds=200, last=True)
        assert zero_variance_eggs(window) == ()
        assert lagged.lagged_eggs(window) == (3,)
        read = lagged.lagged_triple(window, null_draws=20)
        assert read.eggs_left_out == (3,)
        want = lag_augmented_triple(_without(window, 2), null_draws=20)
        np.testing.assert_array_equal(read.triple, want)
        mirror = _reporting(1, egg=2, seconds=700, last=True)
        assert lagged.lagged_eggs(mirror) == ()
        assert lagged.lagged_triple(mirror, null_draws=20).eggs_left_out == ()

    def test_the_run_counts_each_window_s_eggs_left_out(self) -> None:
        """Through :func:`run_lagged_correlation`: the second event window leaves egg 3 out, and
        the count is its own. Oracle: the event mean is the mean of the hand-pruned windows'
        triples. Mirror: the plain windows leave nothing out."""
        events = [_null(1, n_eggs=4), _reporting(2, egg=2, seconds=200), _null(3, n_eggs=4)]
        baselines = [_null(4, n_eggs=4), _null(5, n_eggs=4)]
        result = run_lagged_correlation(
            events, baselines, null_draws=None, exploratory_reason=_REASON
        )
        assert result.event_eggs_left_out == (0, 1, 0)
        assert result.baseline_eggs_left_out == (0, 0)
        assert result.event_windows_left_out == () and result.n_event_windows == 3
        pruned = [events[0], _without(events[1], 2), events[2]]
        want = np.vstack([lag_augmented_triple(w, null_draws=None) for w in pruned]).mean(axis=0)
        assert [s.event_mean for s in result.summaries] == pytest.approx(want.tolist(), abs=0)
        mirror = run_lagged_correlation(
            [events[0], events[2]], baselines, null_draws=None, exploratory_reason=_REASON
        )
        assert mirror.event_eggs_left_out == (0, 0)

    def test_a_window_left_with_one_egg_is_left_out_with_its_event_and_counted(self) -> None:
        """A two-egg event window whose second egg reports 200 seconds is left one egg: it has no
        matrix, and is left out with its event's baselines, as §6.7's primary reading leaves a
        window out. Oracle: the run on the windows without that event and its baselines, by hand.
        Mirror: its egg reporting 700 seconds keeps two, and nothing is left out."""
        short = _reporting(2, egg=1, seconds=200, n_eggs=2)
        events = [_null(1, n_eggs=4), short, _null(3, n_eggs=4)]
        baselines = [_null(10 + j, n_eggs=4) for j in range(6)]
        owners = [0, 0, 1, 1, 2, 2]
        result = run_lagged_correlation(
            events,
            baselines,
            null_draws=None,
            exploratory_reason=_REASON,
            baseline_events=owners,
        )
        assert result.event_windows_left_out == (1,)
        assert result.baseline_windows_left_out == () and result.events_without_baseline == ()
        assert result.n_event_windows == 2 and result.n_baseline_windows == 4
        oracle = run_lagged_correlation(
            [events[0], events[2]],
            [baselines[j] for j in (0, 1, 4, 5)],
            null_draws=None,
            exploratory_reason=_REASON,
        )
        assert result.summaries == oracle.summaries
        events[1] = _reporting(2, egg=1, seconds=700, n_eggs=2)
        mirror = run_lagged_correlation(
            events,
            baselines,
            null_draws=None,
            exploratory_reason=_REASON,
            baseline_events=owners,
        )
        assert mirror.event_windows_left_out == () and mirror.n_event_windows == 3

    def test_an_event_whose_baselines_are_all_left_out_leaves(self) -> None:
        """Both baselines of the first event left one egg each: they are counted out and the
        event leaves with them, named apart. Mirror: one of them keeps two eggs, and the event
        stays."""
        events = [_null(1, n_eggs=4), _null(2, n_eggs=4)]
        baselines = [
            _reporting(10, egg=1, seconds=200, n_eggs=2),
            _reporting(11, egg=1, seconds=200, n_eggs=2),
            _null(12, n_eggs=4),
            _null(13, n_eggs=4),
        ]
        result = run_lagged_correlation(
            events,
            baselines,
            baseline_events=[0, 0, 1, 1],
            null_draws=None,
            exploratory_reason=_REASON,
        )
        assert result.events_without_baseline == (0,)
        assert result.baseline_windows_left_out == (0, 1) and result.event_windows_left_out == ()
        assert result.n_event_windows == 1 and result.n_baseline_windows == 2
        baselines[1] = _reporting(11, egg=1, seconds=700, n_eggs=2)
        mirror = run_lagged_correlation(
            events,
            baselines,
            baseline_events=[0, 0, 1, 1],
            null_draws=None,
            exploratory_reason=_REASON,
        )
        assert mirror.events_without_baseline == () and mirror.baseline_windows_left_out == (0,)
        assert mirror.n_event_windows == 2


# ---------------------------------------------------------------------------
# The window's own null (§6.7, amendment 2026-11-27)
# ---------------------------------------------------------------------------


class TestTheWindowsOwnNull:
    def test_the_standardised_triple_is_the_raw_one_against_its_null(self) -> None:
        """The wiring: seed from the window, draws as asked, (raw − mean) / SD coordinate-wise."""
        window = _null(8, n_seconds=400)
        moments = lagged_null_moments(window.valid_mask, draws=40, seed=lagged_null_seed(window))
        expected = (lag_augmented_triple(window, null_draws=None) - moments[0]) / moments[1]
        np.testing.assert_allclose(lag_augmented_triple(window, null_draws=40), expected, atol=0)

    def test_the_stream_is_not_phase_5s(self) -> None:
        window = _null(8)
        assert lagged_null_seed(window).entropy != window_null_seed(window).entropy

    def test_the_draws_default_to_section_6_7s(self) -> None:
        assert LAGGED_NULL_DRAWS == NULL_DRAWS == 1_000

    def test_standardising_removes_the_egg_count_from_the_null(self) -> None:
        """The construction's purpose (amendment 2026-11-27: "a window's coverage and its egg count
        move the summaries' null law"). Null windows at six eggs against null windows at eight:
        the raw participation ratio follows N; read against each window's own null, every
        summary's arm mean is near zero and the arms agree. Measured on these seeds before the
        bounds were set: raw PR 5.91 at N = 6 and 7.81 at N = 8, standardised arm means
        within ±0.34."""
        six = [_null(20 + k, n_eggs=6) for k in range(8)]
        eight = [_null(40 + k, n_eggs=8) for k in range(8)]
        raw = run_lagged_correlation(six, eight, null_draws=None, exploratory_reason=_REASON)
        pr = raw.summaries[2]
        assert pr.difference < -1.0  # roughly N: 6 against 8
        standardised = run_lagged_correlation(
            six, eight, null_draws=200, exploratory_reason=_REASON
        )
        for summary in standardised.summaries:
            assert abs(summary.event_mean) < 1.0 and abs(summary.baseline_mean) < 1.0
            assert abs(summary.difference) < 1.0


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------


class TestTheRun:
    def test_it_compares_event_and_baseline_means_and_carries_no_p(self) -> None:
        """§7.8-A1 on a planted lagged coupling: the lag-augmented off-diagonal mean of the events
        sits far above the baselines', in units of each window's null SD; the zero-lag M_b
        off-diagonal mean does not move. The result has no p field (§12.1, as amended). Measured
        on these seeds before the bounds were set: a difference of 9.09, and −0.008 at zero lag."""
        events = [_lagged_pairs(k) for k in range(6)]
        baselines = [_null(60 + k, n_eggs=4) for k in range(6)]
        result = run_lagged_correlation(
            events, baselines, null_draws=100, exploratory_reason=_REASON
        )
        assert [s.name for s in result.summaries] == list(SUMMARY_NAMES)
        off = result.summaries[0]
        assert off.difference == pytest.approx(off.event_mean - off.baseline_mean, abs=0)
        assert off.difference > 5.0
        zero_lag = np.mean([registered_triple(w)[0] for w in events]) - np.mean(
            [registered_triple(w)[0] for w in baselines]
        )
        assert abs(zero_lag) < 0.03
        assert result.n_event_windows == 6 and result.n_baseline_windows == 6
        assert result.null_draws == 100 and result.maximum == "signed"
        assert result.lags_seconds == LAGS_SECONDS
        assert not any("p" == part for f in vars(result) for part in f.split("_"))

    def test_the_means_are_the_arms_means_of_the_window_triples(self) -> None:
        events = [_lagged_pairs(k, n_seconds=600) for k in range(3)]
        baselines = [_null(80 + k, n_seconds=600, n_eggs=4) for k in range(4)]
        result = run_lagged_correlation(
            events, baselines, null_draws=None, exploratory_reason=_REASON
        )
        e = np.vstack([lag_augmented_triple(w, null_draws=None) for w in events]).mean(axis=0)
        b = np.vstack([lag_augmented_triple(w, null_draws=None) for w in baselines]).mean(axis=0)
        for k, summary in enumerate(result.summaries):
            assert summary.event_mean == e[k] and summary.baseline_mean == b[k]

    def test_fewer_draws_than_section_6_7s_need_a_reason(self) -> None:
        with pytest.raises(ProtocolViolationError):
            run_lagged_correlation([_null(1)], [_null(2)], null_draws=40)
        with pytest.raises(ProtocolViolationError):
            run_lagged_correlation([_null(1)], [_null(2)], null_draws=None)

    def test_an_empty_arm_is_refused(self) -> None:
        with pytest.raises(ValueError):
            run_lagged_correlation([], [_null(2)], null_draws=None, exploratory_reason=_REASON)


def _blocks(
    event: tuple[float, float], shadows: tuple[float, float]
) -> list[npt.NDArray[np.float64]]:
    """Two blocks, of one tile and of four, every tile of a schedule holding one value.

    Block 0's event tiles hold ``event[0]`` and its shadows ``shadows[0]``; block 1's ``event[1]``
    and ``shadows[1]``. Each coordinate of the triple holds the same value times 1, 2 and −3, so a
    summary read from the wrong coordinate differs.
    """
    out = []
    for n, e, sh in ((1, event[0], shadows[0]), (4, event[1], shadows[1])):
        values = np.array([e, sh, sh, sh, sh, sh], dtype=np.float64)
        out.append(values[:, None, None] * np.ones((6, n, 1)) * np.array([1.0, 2.0, -3.0]))
    return out


class TestThePeriodHalf:
    """§7.8-A1 on Phase 5's period tiles (the owner's decision of 2026-12-05): each summary's
    event-schedule and shadow means, a tile weighing its block's tile count to −½ as Phase 5's
    period statistic weighs it, and no p."""

    def test_a_tile_weighs_its_block_s_count_to_minus_a_half(self) -> None:
        """Oracle: ``Σ_b √n_b m_b / Σ_b √n_b`` written out. Event tiles hold 1 in the one-tile
        block and 0 in the four-tile one: (√1·1 + √4·0)/(√1 + √4) = 1/3, where every tile equal
        would read 1/5 and every block equal 1/2."""
        result = lagged_period_reading(
            _blocks(event=(1.0, 0.0), shadows=(0.0, 0.0)), event_ids=(7, 9), null_draws=1_000
        )
        names = [s.name for s in result.summaries]
        assert names == list(SUMMARY_NAMES)
        for summary, scale in zip(result.summaries, (1.0, 2.0, -3.0), strict=True):
            assert summary.event_mean == pytest.approx(scale / 3.0, rel=1e-15)
            assert summary.shadow_mean == 0.0
            assert summary.difference == pytest.approx(scale / 3.0, rel=1e-15)

    def test_the_shadow_mean_reads_every_shadow_schedule_of_every_block(self) -> None:
        """Oracle: the same weights over the five shadow schedules, each holding the block's
        shadow value: (√1·2 + √4·5)/(√1 + √4) = 4; the difference is event less shadow."""
        result = lagged_period_reading(
            _blocks(event=(0.5, 0.5), shadows=(2.0, 5.0)), event_ids=(7, 9), null_draws=1_000
        )
        first = result.summaries[0]
        assert first.event_mean == pytest.approx(0.5, rel=1e-15)
        assert first.shadow_mean == pytest.approx(4.0, rel=1e-15)
        assert first.difference == pytest.approx(-3.5, rel=1e-15)

    def test_each_shadow_schedule_counts_and_the_event_schedule_is_the_first(self) -> None:
        """Oracle: one shadow schedule moved alone moves the shadow mean by a fifth of its move,
        and the event mean not at all; a move to the event schedule moves only the event mean."""
        base = _blocks(event=(0.0, 0.0), shadows=(0.0, 0.0))
        for j in range(1, 6):
            moved = [b.copy() for b in base]
            moved[0][j] += 5.0  # the one-tile block's shadow j, every coordinate
            got = lagged_period_reading(moved, event_ids=(7, 9), null_draws=1_000).summaries[0]
            assert got.event_mean == 0.0
            assert got.shadow_mean == pytest.approx(5.0 / 5.0 / 3.0, rel=1e-15)
        moved = [b.copy() for b in base]
        moved[1][0] += 3.0
        got = lagged_period_reading(moved, event_ids=(7, 9), null_draws=1_000).summaries[0]
        assert got.event_mean == pytest.approx(2.0, rel=1e-15) and got.shadow_mean == 0.0

    @pytest.mark.parametrize(("power", "expected"), [(0.0, 1.0 / 5.0), (-1.0, 1.0 / 2.0)])
    def test_the_weight_is_the_period_rule_s_constant_read_at_call_time(
        self, monkeypatch: pytest.MonkeyPatch, power: float, expected: float
    ) -> None:
        """The power is :data:`gcpsig.supervised.period_rule.TILE_WEIGHT_POWER`, not a copy: set to 0
        every tile weighs the same (1/5), set to −1 every block does (1/2)."""
        monkeypatch.setattr(pr, "TILE_WEIGHT_POWER", power)
        result = lagged_period_reading(
            _blocks(event=(1.0, 0.0), shadows=(0.0, 0.0)), event_ids=(7, 9), null_draws=1_000
        )
        assert result.summaries[0].event_mean == pytest.approx(expected, rel=1e-15)

    def test_it_records_the_blocks_their_tiles_and_the_draws_and_no_p(self) -> None:
        result = lagged_period_reading(
            _blocks(event=(1.0, 0.0), shadows=(0.0, 0.0)), event_ids=(7, 9), null_draws=40
        )
        assert (result.event_ids, result.n_blocks, result.n_tiles) == ((7, 9), 2, (1, 4))
        assert result.null_draws == 40 and result.lags_seconds == LAGS_SECONDS
        assert result.maximum == lagged.LAG_MAXIMUM
        assert not any("p" == f or f.startswith("p_") for f in result.__dataclass_fields__)

    def test_it_reads_lag_augmented_triples_as_the_tiles_give_them(self) -> None:
        """Oracle: the means of :func:`lag_augmented_triple` on real windows, weighted by hand: a
        block of one tile and a block of two, six schedules each."""
        windows = [[_null(10 * b + j) for j in range(6 * n)] for b, n in enumerate((1, 2))]
        triples = [
            np.stack(
                [
                    np.stack(
                        [lag_augmented_triple(w, null_draws=None) for w in ws[j * n : (j + 1) * n]]
                    )
                    for j in range(6)
                ]
            )
            for ws, n in zip(windows, (1, 2), strict=True)
        ]
        got = lagged_period_reading(triples, event_ids=(1, 2), null_draws=None)
        root = np.sqrt([1.0, 2.0])
        means = np.stack([t.mean(axis=1) for t in triples])  # (blocks, 6, 3)
        event = (root[:, None] * means[:, 0]).sum(axis=0) / root.sum()
        shadow = (root[:, None] * means[:, 1:].mean(axis=1)).sum(axis=0) / root.sum()
        for k, summary in enumerate(got.summaries):
            assert summary.event_mean == pytest.approx(float(event[k]), rel=1e-12)
            assert summary.shadow_mean == pytest.approx(float(shadow[k]), rel=1e-12)

    @pytest.mark.parametrize(
        "blocks",
        [
            pytest.param([], id="no-block"),
            pytest.param([np.zeros((5, 1, 3))], id="five-schedules"),
            pytest.param([np.zeros((6, 0, 3))], id="no-tile"),
            pytest.param([np.zeros((6, 1, 2))], id="a-pair-not-a-triple"),
        ],
    )
    def test_a_block_that_is_not_six_schedules_of_triples_is_refused(
        self, blocks: list[npt.NDArray[np.float64]]
    ) -> None:
        with pytest.raises(ValueError):
            lagged_period_reading(blocks, event_ids=tuple(range(len(blocks))), null_draws=None)

    def test_events_that_are_not_one_a_block_are_refused(self) -> None:
        with pytest.raises(ValueError):
            lagged_period_reading(
                _blocks(event=(1.0, 0.0), shadows=(0.0, 0.0)), event_ids=(7,), null_draws=None
            )
