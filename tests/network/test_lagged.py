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
    run_lagged_correlation,
)
from gcpsig.network.phase5 import NULL_DRAWS, SUMMARY_NAMES, registered_triple, window_null_seed
from gcpsig.network.statistics import correlation_matrix
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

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

    def test_a_fully_imputed_egg_is_refused_through_the_run(self) -> None:
        """Through the real entry point: an egg with no valid trial has a zero-variance series,
        whose correlation is undefined (as :func:`correlation_matrix` refuses it)."""
        sums = BinomialNullGenerator().generate(900, 4, seed=3)
        valid = np.ones((900, 4), dtype=bool)
        valid[:, 2] = False
        dead = _window(sums, 9, valid)
        with pytest.raises(ValueError):
            run_lagged_correlation(
                [dead, _null(5)], [_null(6), _null(7)], null_draws=None, exploratory_reason=_REASON
            )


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
