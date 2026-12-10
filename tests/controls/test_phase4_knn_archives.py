"""Tests for ``gcpsig.controls.phase4_knn_archives`` — the exact-kNN synthetic archives.

The two load-bearing oracles are the adoption measurement's own start-up checks, ported: the span
route reproduces the §5.1 feature (``subpath_expected_signature``) on real windows, and the batched
kNN on span coordinates reproduces the production scorer (``KNNAnomalyScorer``) on real features.
The per-second simulation is read exactly through a generator that returns ones, which leaves only
the structure's multipliers in the series.

A bare "lens N" below names the ``scripts/`` round; this round's name the ``controls/`` round.
"""

from __future__ import annotations

import itertools
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    aggregate_event_arms,
    aggregate_field_from_ranks,
    build_aggregate_score_field,
)
from gcpsig.anomaly.score import KNNAnomalyScorer
from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.config import RNG_SEED
from gcpsig.controls import phase4_knn_archives as archives_module
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_EXCESS,
    MU_Z,
    RHO_T,
    SECONDS_PER_DAY,
    STRUCTURED_MODELS,
    ControlGrid,
    RealisedStructure,
    _burst_window_fraction,
    production_keep_mask,
    realise_structure,
    score_frame,
)
from gcpsig.controls.phase4_knn_archives import (
    CHUNK_DAYS,
    DEPTH,
    RESPONSE_LEVELS,
    ResponseStatistics,
    archive_scores,
    designed_structure,
    fit_structure_response,
    knn_archive_field,
    knn_archive_p,
    knn_field_path,
    knn_scores,
    monomial_block_sums,
    response_statistics,
    simulate_block_z,
    simulate_seconds,
    whitener,
    window_z,
)
from gcpsig.controls.runners import phase4_enrichment_control as control
from gcpsig.controls.runners.genuineness_validation import VALIDATION_STREAMS
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.polynomial_feature import feature_span, monomial_exponents

UTC = timezone.utc
EMPTY = np.empty(0, dtype=np.int64)


def _realised(grid: ControlGrid, **over: Any) -> RealisedStructure:
    fields: dict[str, Any] = {
        "grid": grid,
        "var_day": np.ones(grid.n_days),
        "mean_day": np.zeros(grid.n_days),
        "lag_day": np.zeros(grid.n_days),
        "diurnal": 0.0,
        "burst_starts": EMPTY,
        "burst_ends": EMPTY,
        **over,
    }
    return RealisedStructure(**fields)


class _Ones:
    """A generator whose normals are all one: the series is then the structure alone."""

    def standard_normal(self, size: int) -> np.ndarray:
        return np.ones(size)


# ------------------------------------------------------------------------------------ the feature


class TestFeatureSpan:
    def test_fifty_six_monomials_of_degree_at_most_five(self) -> None:
        exps = monomial_exponents(DEPTH)
        assert len(exps) == 56 == len(set(exps))
        assert exps[0] == (0, 0, 0) and max(sum(e) for e in exps) == 5

    def test_the_map_reproduces_the_feature_on_fresh_subpaths(self) -> None:
        """Oracle: the library's own §5.1 feature of each sub-path."""
        span = feature_span()
        x = np.random.default_rng(7).uniform(-2.0, 2.0, size=(40, 3))
        design = np.stack(
            [np.prod(x ** np.asarray(e), axis=1) for e in monomial_exponents(DEPTH)], axis=1
        )
        expected = np.vstack([subpath_expected_signature(r, tau=3, depth=5) for r in x])
        np.testing.assert_allclose(design @ span.coef, expected, rtol=1e-9, atol=1e-9)

    def test_a_windows_span_coordinates_give_its_feature(self) -> None:
        """Oracle: ``subpath_expected_signature`` of a real 900-s window, the scan's feature."""
        span = feature_span()
        x = np.random.default_rng(3).standard_normal(900)
        z = window_z(monomial_block_sums(x) @ span.projection, np.array([0]))[0]
        expected = subpath_expected_signature(x, tau=3, depth=5)
        got = span.coef[0] + z @ span.basis
        assert float(np.abs(got - expected).max() / np.abs(expected).max()) < 1e-9


class TestMonomialBlockSums:
    def test_against_the_sums_written_out(self) -> None:
        x = np.random.default_rng(0).standard_normal(300)
        a, b, c = x[0::3], x[1::3], x[2::3]
        sums = monomial_block_sums(x)[0]
        index = {e: i for i, e in enumerate(monomial_exponents(DEPTH)[1:])}
        assert sums[index[(1, 0, 0)]] == pytest.approx(a.sum())
        assert sums[index[(0, 2, 1)]] == pytest.approx((b * b * c).sum())
        assert sums[index[(2, 1, 2)]] == pytest.approx((a * a * b * c * c).sum())

    @pytest.mark.parametrize("n", [1, 2, 299])
    def test_rejects_a_partial_block(self, n: int) -> None:
        """Oracle: whole blocks of 300. numpy's broadcast refuses 299 with the same type anyway;
        lengths 1 and 2 reach no numpy error and returned an empty array (the ``controls/`` round,
        chunk 2, lens 7, V4)."""
        with pytest.raises(ValueError):
            monomial_block_sums(np.zeros(n))


def _premove_monomial_exponents() -> list[tuple[int, ...]]:
    """``monomial_exponents`` at ``8ed661db``, its ``DEPTH = 5`` and ``TAU = 3`` written in."""
    exps = {e for d in range(5 + 1) for e in itertools.product(range(d + 1), repeat=3)}
    return sorted((e for e in exps if sum(e) <= 5), key=lambda e: (sum(e), e))


def _premove_feature_span() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``feature_span`` at ``8ed661db`` (coef, projection, basis), its constants written in."""
    exps = _premove_monomial_exponents()
    rng = np.random.default_rng(np.random.SeedSequence([2026091901, 999_999]))
    x = rng.uniform(-1.5, 1.5, size=(500, 3))
    feats = np.vstack([subpath_expected_signature(r, tau=3, depth=5) for r in x])
    design = np.stack([np.prod(x ** np.asarray(e), axis=1) for e in exps], axis=1)
    coef, *_ = np.linalg.lstsq(design, feats, rcond=None)
    u, s, vt = np.linalg.svd(coef[1:], full_matrices=False)
    assert int(np.sum(s > s[0] * 1e-9)) == 44
    return coef, u[:, :44] * s[:44], vt[:44]


def _premove_monomial_block_sums(x: np.ndarray) -> np.ndarray:
    """``monomial_block_sums`` at ``8ed661db``, reading the pre-move monomials."""
    a, b, c = x[0::3], x[1::3], x[2::3]
    powers = []
    for v in (a, b, c):
        p = [np.ones_like(v), v, v * v]
        p += [p[2] * p[1], p[2] * p[2], p[2] * p[2] * p[1]]
        powers.append(p)
    pa, pb, pc = powers
    cols = [pa[i] * pb[j] * pc[k] for (i, j, k) in _premove_monomial_exponents()[1:]]
    return np.stack([col.reshape(-1, 100).sum(axis=1) for col in cols], axis=1)


class TestTheSpansMoveChangedNoByte:
    """The span and its monomials moved to :mod:`gcpsig.paths.polynomial_feature` on 2026-12-10,
    the map the synthetic calibrations' polynomial form shares (amendment 2026-12-10, sixth entry).

    Oracle: the pre-move code, copied above from this module at ``8ed661db`` with its module
    constants written in as literals, run beside the moved code in the same process. Every kNN
    archive is ``monomial_block_sums(x) @ projection`` a block, then sums, whitening and the kNN
    score of those, none of which moved: equal bytes here are equal archives. A change to the shared
    module's fit, seed, rank cut or monomial order — the ways the polynomial form's work could
    reach Phase 4 — fails these.
    """

    def test_the_monomials_are_the_pre_move_ones(self) -> None:
        assert list(monomial_exponents(DEPTH)) == _premove_monomial_exponents()

    def test_the_span_is_the_pre_move_one_byte_for_byte(self) -> None:
        span = feature_span()
        for moved, premove in zip(
            (span.coef, span.projection, span.basis), _premove_feature_span(), strict=True
        ):
            assert (moved.dtype, moved.shape) == (premove.dtype, premove.shape)
            assert moved.tobytes() == premove.tobytes()

    def test_an_archives_block_coordinates_are_the_pre_move_ones_byte_for_byte(self) -> None:
        """Through the archives' real entry point, :func:`simulate_block_z`, on a lagged archive."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 2)
        realised = _realised(
            grid,
            var_day=np.array([1.0, 1.5]),
            mean_day=np.array([0.0, 1.0]),
            lag_day=np.full(2, 0.5 / RHO_T),
        )
        got = simulate_block_z(realised, np.random.default_rng(11))
        x, _ = simulate_seconds(realised, np.random.default_rng(11), 0, 2, None)
        _, projection, _ = _premove_feature_span()
        expected = (_premove_monomial_block_sums(x) @ projection)[: got.shape[0]]
        assert got.shape == (grid.n_windows, 44)
        assert got.tobytes() == expected.tobytes()


class TestTheScoreIsProductions:
    def test_span_route_equals_the_production_scorer(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: KNNAnomalyScorer on real §5.1 features — the adoption's start-up check. Batches of
        7 make the 20 queries span three batches, where 128 ran one and a later batch's error could
        not show (the `scripts/` round, chunk 2, lens 7, V3)."""
        monkeypatch.setattr(archives_module, "_BATCH", 7)
        rng = np.random.default_rng(99)
        xs = rng.standard_normal((620, 900))
        feats = np.vstack([subpath_expected_signature(x, tau=3, depth=5) for x in xs])
        prod = KNNAnomalyScorer(fit_variance_norm(feats[:600]), k=50).score_batch(feats[600:])
        span = feature_span()
        z = np.vstack(
            [window_z(monomial_block_sums(x) @ span.projection, np.array([0]))[0] for x in xs]
        )
        mu, w, corpus = whitener(z[:600])
        mine = knn_scores((z[600:] - mu) @ w, corpus)
        assert float(np.max(np.abs(mine - prod) / prod)) < 1e-9


# -------------------------------------------------------------------------------- the simulation


class TestSimulateSeconds:
    GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 30)

    def test_no_structure_is_the_generators_normals(self) -> None:
        x, _ = simulate_seconds(_realised(self.GRID), np.random.default_rng(5), 0, 2, None)
        np.testing.assert_array_equal(
            x, np.random.default_rng(5).standard_normal(2 * SECONDS_PER_DAY)
        )

    def test_variance_and_mean_by_day(self) -> None:
        """With unit normals the series is √(variance multiplier) + mean, day by day."""
        realised = _realised(self.GRID, var_day=np.linspace(1.0, 2.0, 30), mean_day=np.arange(30.0))
        x, _ = simulate_seconds(realised, _Ones(), 4, 3, None)  # type: ignore[arg-type]
        for j, day in enumerate((4, 5, 6)):
            seg = x[j * SECONDS_PER_DAY : (j + 1) * SECONDS_PER_DAY]
            expected = math.sqrt(realised.var_day[day]) + realised.mean_day[day] * MU_Z
            np.testing.assert_allclose(seg, expected, rtol=1e-12)

    def test_diurnal_is_a_24_hour_cosine_on_the_variance(self) -> None:
        x, _ = simulate_seconds(_realised(self.GRID, diurnal=2.0), _Ones(), 0, 1, None)  # type: ignore[arg-type]
        sod = np.arange(SECONDS_PER_DAY)
        np.testing.assert_allclose(x, np.sqrt(1 + 2.0 * A_W * np.cos(2 * np.pi * sod / 86_400)))

    def test_a_burst_across_a_chunk_boundary_reaches_both_chunks(self) -> None:
        boundary = CHUNK_DAYS * SECONDS_PER_DAY
        realised = _realised(
            self.GRID, burst_starts=np.array([boundary - 100]), burst_ends=np.array([boundary + 50])
        )
        first, _ = simulate_seconds(realised, _Ones(), 0, CHUNK_DAYS, None)  # type: ignore[arg-type]
        second, _ = simulate_seconds(realised, _Ones(), CHUNK_DAYS, 1, None)  # type: ignore[arg-type]
        raised = math.sqrt(1 + BURST_EXCESS)
        np.testing.assert_allclose(first[-100:], raised)
        assert first[-101] == 1.0
        np.testing.assert_allclose(second[:50], raised)
        assert second[50] == 1.0

    def test_blocks_past_the_first_chunk_read_their_own_day(self) -> None:
        """Oracle: each day's blocks computed directly from its variance. Every grid here was within
        one chunk and production's main set runs 392, so every chunk reading day 0 passed all the
        tests, with the variance response falling from 0.144 to -0.010 on a 60-day fit (the
        ``controls/`` round, chunk 2, lens 8 pass B, L1)."""
        variance = np.linspace(1.0, 2.0, self.GRID.n_days)
        got = simulate_block_z(_realised(self.GRID, var_day=variance), _Ones())  # type: ignore[arg-type]
        span = feature_span()
        expected = np.vstack(
            [
                monomial_block_sums(np.full(SECONDS_PER_DAY, math.sqrt(v))) @ span.projection
                for v in variance
            ]
        )
        np.testing.assert_allclose(got, expected, rtol=1e-12, atol=1e-9)

    def test_the_chunk_size_does_not_change_a_lagged_archive(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the generator's stream is sequential and the lag continues across a chunk, so an
        archive drawn a day at a time is the same archive. It failed nothing with the lag restarted
        at each chunk (the ``controls/`` round, chunk 2, lens 8 pass B, L1).

        This asserted the same bytes, which failed under OpenBLAS at 12 threads on 147 of 380,160
        cells, at most 4.2e-14 relative: the matrix product's split between threads depends on its
        shape, and a shorter chunk has another. At 1, 2 and 4 threads every cell is equal, each
        chunking repeats exactly at any of these, and every calibration job pins one thread.
        """
        realised = _realised(self.GRID, lag_day=np.full(self.GRID.n_days, 0.5 / RHO_T))
        whole = simulate_block_z(realised, np.random.default_rng(5))
        monkeypatch.setattr(archives_module, "CHUNK_DAYS", 1)
        by_day = simulate_block_z(realised, np.random.default_rng(5))
        np.testing.assert_allclose(whole, by_day, rtol=1e-12, atol=1e-11)

    def test_a_second_under_two_bursts_carries_the_excess_once(self) -> None:
        """Oracle: §6.8 item 5, "once where two overlap", the one point where the port departs from
        the adoption builder, through the simulator and the score-level fraction (the ``controls/``
        round, chunk 2, lens 8 pass B, L5)."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 2)
        starts, ends = np.array([0, 300]), np.array([600, 900])
        realised = _realised(grid, burst_starts=starts, burst_ends=ends)
        x, _ = simulate_seconds(realised, _Ones(), 0, 1, None)  # type: ignore[arg-type]
        np.testing.assert_allclose(x[:900], math.sqrt(1 + BURST_EXCESS))
        assert x[900] == 1.0
        assert _burst_window_fraction(grid, starts, ends)[0] == 1.0

    def test_the_lag_is_a_unit_variance_ar1(self) -> None:
        rho = 0.5
        realised = _realised(self.GRID, lag_day=np.full(30, rho / RHO_T))
        x, _ = simulate_seconds(realised, np.random.default_rng(1), 0, 3, None)
        r = float(np.corrcoef(x[:-1], x[1:])[0, 1])
        assert abs(r - rho) < 0.01 and abs(float(x.var()) - 1.0) < 0.02

    def test_the_lag_continues_across_days(self) -> None:
        """Day 2's first second follows day 1's last, not a fresh stationary draw."""
        realised = _realised(self.GRID, lag_day=np.full(30, 0.9 / RHO_T))
        x, last = simulate_seconds(realised, np.random.default_rng(2), 0, 2, None)
        assert last == x[-1]
        firsts = []
        for seed in range(300):
            y, _ = simulate_seconds(realised, np.random.default_rng(seed), 0, 2, None)
            firsts.append((y[SECONDS_PER_DAY - 1], y[SECONDS_PER_DAY]))
        a, b = np.array(firsts).T
        assert float(np.corrcoef(a, b)[0, 1]) > 0.8


class TestArchiveScores:
    GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 6)

    def test_scores_the_kept_against_the_holdout_corpus(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the kept windows scored unchunked. Chunks of 500 split the 1,553 kept windows,
        where 65,536 left one chunk (lens 7, V3)."""
        monkeypatch.setattr(archives_module, "_WINDOW_CHUNK", 500)
        rng = np.random.default_rng(4)
        z = simulate_block_z(_realised(self.GRID), rng)
        keep = production_keep_mask(self.GRID.n_windows, rng)
        scores = archive_scores(z, keep)
        assert np.isfinite(scores[keep]).all() and np.isnan(scores[~keep]).all()
        n_fit = self.GRID.n_windows - 2
        holdout = np.flatnonzero(~keep[:n_fit])
        mu, w, corpus = whitener(window_z(z, holdout))
        kept = np.flatnonzero(keep)
        np.testing.assert_allclose(scores[kept], knn_scores((window_z(z, kept) - mu) @ w, corpus))

    def test_a_holdout_smaller_than_k_raises(self) -> None:
        z = np.random.default_rng(0).standard_normal((300, 44))
        keep = np.ones(300, dtype=bool)
        keep[:40] = False
        keep[-2:] = False
        with pytest.raises(ValueError):
            archive_scores(z, keep)

    def test_a_holdout_smaller_than_k_raises_with_nothing_scored(self) -> None:
        """Oracle: k = 50. With anything scored, ``knn_scores``' partition refuses a corpus below k
        with the same type, so only a run scoring nothing shows the guard; without it this
        returned all NaN (the ``controls/`` round, chunk 2, lens 7, V5)."""
        z = np.random.default_rng(0).standard_normal((45, 44))
        with pytest.raises(ValueError):
            archive_scores(z, np.zeros(45, dtype=bool))


class TestKnnArchiveP:
    GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 12)
    EVENTS = tuple(
        EventWindow(
            i,
            pd.Timestamp("2001-03-02", tz="UTC") + pd.Timedelta(days=i, hours=6),
            pd.Timestamp("2001-03-02", tz="UTC") + pd.Timedelta(days=i, hours=7),
        )
        for i in range(8)
    )

    def test_one_archive_is_a_p_value_and_reproducible(self) -> None:
        p = knn_archive_p(self.GRID, self.EVENTS, model="weekly_1", replicate=0)
        assert 0 < p <= 1
        assert knn_archive_p(self.GRID, self.EVENTS, model="weekly_1", replicate=0) == p

    def test_guards(self) -> None:
        with pytest.raises(ValueError):
            knn_archive_p(self.GRID, self.EVENTS, model="nope", replicate=0)

    def test_fields_are_kept_in_a_new_directory_and_beside_each_other(self, tmp_path: Path) -> None:
        """The run's fields directory is created on the first write and shared by every task."""
        fields = tmp_path / "new" / "fields"
        for replicate in (0, 1):
            knn_archive_p(
                self.GRID, self.EVENTS, model="weekly_1", replicate=replicate, fields_dir=fields
            )
        assert sorted(f.name for f in fields.iterdir()) == [
            "weekly_1_00000.npy",
            "weekly_1_00001.npy",
        ]

    def test_a_kept_field_is_the_archive_s_field(self, tmp_path: Path) -> None:
        """Oracle: ``knn_archive_field`` on the same replicate. The kept ranks rebuild it bit for bit,
        keeping it does not change the p, and no temporary file is left behind."""
        p_kept = knn_archive_p(
            self.GRID, self.EVENTS, model="weekly_1", replicate=3, fields_dir=tmp_path
        )
        assert p_kept == knn_archive_p(self.GRID, self.EVENTS, model="weekly_1", replicate=3)
        assert sorted(f.name for f in tmp_path.iterdir()) == ["weekly_1_00003.npy"]
        ranks = np.load(knn_field_path(tmp_path, "weekly_1", 3))
        rebuilt = aggregate_field_from_ranks(
            ranks, start_date=self.GRID.start, end_date=self.GRID.end
        )
        built = knn_archive_field(self.GRID, model="weekly_1", replicate=3)
        np.testing.assert_array_equal(rebuilt.values, built.values)
        np.testing.assert_array_equal(rebuilt.normal_scores, built.normal_scores)
        np.testing.assert_array_equal(rebuilt.present, built.present)
        headline = aggregate_event_arms(self.EVENTS).headline
        assert aggregate_enrichment(rebuilt, headline).p_value == p_kept


# ---------------------------------------------------------------------------------- the response


class TestDesignedStructure:
    GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 12)

    @pytest.mark.parametrize("kind", ["variance", "mean", "lag"])
    def test_one_covariate_cycles_the_levels(self, kind: str) -> None:
        s = designed_structure(self.GRID, kind)
        cycle = np.resize(np.asarray(RESPONSE_LEVELS), 12)
        expected = {
            "variance": (1 + cycle * A_W, cycle * 0, cycle * 0),
            "mean": (cycle * 0 + 1, cycle, cycle * 0),
            "lag": (cycle * 0 + 1, cycle * 0, cycle),
        }[kind]
        for got, want in zip((s.var_day, s.mean_day, s.lag_day), expected, strict=True):
            np.testing.assert_allclose(got, want)

    def test_unknown_kind_raises(self) -> None:
        with pytest.raises(ValueError):
            designed_structure(self.GRID, "colour")

    def test_the_regressand_is_the_normal_score_before_de_seasonalisation(self) -> None:
        """The score-level fields are built before ranking, so the response is read on that scale.

        Oracle: the same archive rebuilt from its stream, and its cross-moments taken on the field's
        normal scores rather than its de-seasonalised values.
        """
        from gcpsig.anomaly.enrichment import build_aggregate_score_field
        from gcpsig.controls.phase4_fields import covariates_from, score_frame

        stats = response_statistics(self.GRID, "lag", replicate=2)
        realised = designed_structure(self.GRID, "lag")
        rng = np.random.default_rng([RNG_SEED, 62, 2])
        keep = production_keep_mask(self.GRID.n_windows, rng)
        scores = archive_scores(simulate_block_z(realised, rng), keep)
        field = build_aggregate_score_field(
            score_frame(self.GRID, scores, keep), start_date=self.GRID.start, end_date=self.GRID.end
        )
        x = covariates_from(realised).lag[field.present]
        g = field.normal_scores[field.present]
        assert stats.cross == pytest.approx(tuple(float(np.sum(x**j * g)) for j in range(3)))
        values = field.values[field.present]
        assert stats.cross[1] != pytest.approx(float(np.sum(x * values)), rel=1e-6)

    def test_statistics_count_the_scored_windows(self) -> None:
        stats = response_statistics(self.GRID, "variance", replicate=0)
        n_fit = self.GRID.n_windows - 2
        assert stats.moments[0] == n_fit - round(0.1 * n_fit)
        assert stats.kind == "variance" and all(math.isfinite(v) for v in stats.cross)


def _stats(kind: str, a: float, b: float, c: float, seed: int) -> ResponseStatistics:
    x = np.random.default_rng(seed).choice(np.asarray(RESPONSE_LEVELS), 5_000)
    g = a + b * x + c * x * x
    return ResponseStatistics(
        kind=kind,
        moments=tuple(float(np.sum(x**j)) for j in range(5)),
        cross=tuple(float(np.sum(x**j * g)) for j in range(3)),
    )


class TestFitStructureResponse:
    def test_recovers_a_known_quadratic_per_kind(self) -> None:
        """Oracle: statistics of an exact g = a + b·x + c·x², pooled over two archives each."""
        truth = {
            "variance": (0.02, 0.1, 0.03),
            "mean": (0.0, -0.05, 0.01),
            "lag": (0.1, 0.2, -0.02),
        }
        stats = {k: [_stats(k, *v, seed=i) for i in range(2)] for k, v in truth.items()}
        r = fit_structure_response(stats)
        assert (r.variance, r.variance_sq) == pytest.approx((0.1, 0.03), abs=1e-10)
        assert (r.mean, r.mean_sq) == pytest.approx((-0.05, 0.01), abs=1e-10)
        assert (r.lag, r.lag_sq) == pytest.approx((0.2, -0.02), abs=1e-10)

    def test_guards(self) -> None:
        ok = {k: [_stats(k, 0, 0.1, 0.0, 0)] for k in ("variance", "mean", "lag")}
        with pytest.raises(ValueError):
            fit_structure_response({k: v for k, v in ok.items() if k != "lag"})
        with pytest.raises(ValueError):
            fit_structure_response({**ok, "mean": [_stats("lag", 0, 0.1, 0.0, 0)]})

    @pytest.mark.parametrize(
        ("moments", "cross"),
        [
            pytest.param((math.nan, 1.0, 1.0, 1.0, 1.0), None, id="NaN moment"),
            pytest.param(None, (0.0, math.nan, 0.0), id="NaN cross"),
            pytest.param((math.inf, 1.0, 1.0, 1.0, 1.0), None, id="infinite moment"),
            pytest.param((-1000.0, 0.0, 2000.0, 0.0, 8000.0), None, id="negative count"),
            pytest.param((2.0, 0.0, 2.0, 0.0, 2.0), None, id="two windows"),
            pytest.param((5000.0, 0.0, 10000.0), None, id="three moments"),
            pytest.param((5000.0, 0.0, 10000.0, 0.0, 34000.0, 0.0), None, id="six moments"),
            pytest.param(None, (0.0, 0.0), id="two cross terms"),
            pytest.param((5000.0, 0.0, -10000.0, 0.0, 34000.0), None, id="negative x2"),
            pytest.param((5000.0, 0.0, 10000.0, 0.0, -34000.0), None, id="negative x4"),
            pytest.param((5000.0, 0.0, 10000.0, 0.0, 1000.0), None, id="x4 below x2 squared"),
            pytest.param((5000.0, 9000.0, 10000.0, 0.0, 34000.0), None, id="x2 below x1 squared"),
        ],
    )
    def test_a_malformed_statistic_is_refused(
        self, moments: tuple[float, ...] | None, cross: tuple[float, ...] | None
    ) -> None:
        """Oracle: what :func:`response_statistics` can write (the ``controls/`` round, chunk 2,
        lens 3, I4). Measured with its checks off: NaN cross, negative count, six moments and the
        last four cases return a coefficient, and three moments an ``IndexError``. NaN moment,
        infinite moment, two windows and two cross terms raise a ``ValueError`` type either way, so
        they pin the type and not the checks. *(This said all of them until 2026-11-05: lens 7's cut
        list, and lens 8 pass B, L8.)*"""
        ok = {k: [_stats(k, 0, 0.1, 0.0, 0)] for k in ("variance", "mean", "lag")}
        good = ok["lag"][0]
        bad = ResponseStatistics(
            kind="lag",
            moments=good.moments if moments is None else moments,
            cross=good.cross if cross is None else cross,
        )
        with pytest.raises(ValueError):
            fit_structure_response({**ok, "lag": [bad]})

    def test_a_design_that_cannot_identify_a_quadratic_is_refused(self) -> None:
        """Oracle: three coefficients need three distinct covariate values; rounding made this
        Gram matrix invertible and the fit returned a slope and a curvature (the ``controls/`` round,
        chunk 2, lens 3, I4)."""
        ok = {k: [_stats(k, 0, 0.1, 0.0, 0)] for k in ("variance", "mean", "lag")}
        x = np.random.default_rng(0).choice([0.3, 1.7], 5_000)
        g = 0.1 * x
        two_valued = ResponseStatistics(
            kind="lag",
            moments=tuple(float(np.sum(x**j)) for j in range(5)),
            cross=tuple(float(np.sum(x**j * g)) for j in range(3)),
        )
        with pytest.raises(ValueError):
            fit_structure_response({**ok, "lag": [two_valued]})


class TestStreams:
    def test_the_archives_streams_are_disjoint_from_every_other_family(self) -> None:
        """Oracle: the six stream tables, read from their modules (the ``scripts/`` round, chunk 2,
        lens 8: "disjoint from the control's" was true and unpinned).

        Every family seeds replicate ``r`` of stream ``s`` from a key starting ``[seed, s]`` on the
        same seed: ``[seed, s, r]`` for most, ``SeedSequence([seed, 70, r])`` for the scan archives,
        and ``[seed, s, round(m·1e6), r]`` for (b)'s placement blocks. Two families sharing a stream
        number could start a replicate from the same generator state. *(This said every family
        draws from ``[seed, s, r]`` until the ``controls/`` round, chunk 2, lens 2.)*

        Stream numbers keep families apart, and key shapes do not: ``SeedSequence`` pads a key to
        four words, so ``[seed, s, x, 0]`` is the same generator as ``[seed, s, x]``. The list is
        closed: a family not named here is not checked. ``power_sweep``'s
        ``[master_seed, 808, round(m·1e6)]`` is one, a bare literal disjoint from these today
        (the ``controls/`` round, chunk 2, lens 7's cut list). That each archive draws on its stream
        is pinned apart, by
        :meth:`test_a_knn_archive_is_drawn_on_its_stream`.
        """
        families = {
            "control": set(control._STREAMS.values()),
            "design measurements": set(control.DESIGN_MEASUREMENT_STREAMS.values()),
            "kNN archives": {*archives_module.KNN_STREAMS.values()},
            "response archives": set(archives_module.RESPONSE_STREAMS.values()),
            "scan archives": {control.SCAN_ARCHIVE_STREAM},
            "genuineness validation": set(VALIDATION_STREAMS.values()),
        }
        for (a, x), (b, y) in itertools.combinations(families.items(), 2):
            assert x.isdisjoint(y), (a, b, sorted(x & y))

    def test_a_knn_archive_is_drawn_on_its_stream(self) -> None:
        """Oracle: the archive rebuilt from stream 44 as a literal, ``weekly_1``'s in the table the
        records echo. Every record states its stream by table lookup, so a draw off the table passed
        (the ``controls/`` round, chunk 2, lens 7, V3)."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 2)
        model = next(m for m in STRUCTURED_MODELS if m.label == "weekly_1")
        rng = np.random.default_rng([RNG_SEED, 44, 1])
        realised = realise_structure(grid, model, rng)
        keep = production_keep_mask(grid.n_windows, rng)
        scores = archive_scores(simulate_block_z(realised, rng), keep)
        expected = build_aggregate_score_field(
            score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
        )
        got = knn_archive_field(grid, model="weekly_1", replicate=1)
        np.testing.assert_array_equal(got.values, expected.values)


# ------------------------------------------------- the mutation campaign's cells (2026-11-03)


def _ar_reference(x: np.ndarray, rho: float, y_prev: float | None) -> np.ndarray:
    """A unit-variance AR(1) worked second by second: y₀ = x₀ on a fresh start."""
    c = math.sqrt(1.0 - rho * rho)
    y = np.empty_like(x)
    y[0] = x[0] if y_prev is None else rho * y_prev + c * x[0]
    for t in range(1, x.size):
        y[t] = rho * y[t - 1] + c * x[t]
    return y


class TestTheCampaignCells:
    GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 4)

    def test_the_designed_levels_are_appendix_a_s(self) -> None:
        """Oracle: Appendix A's structure-response row (amendment 2026-10-30, seventh entry's K8)."""
        assert RESPONSE_LEVELS == (-2.0, -1.0, 0.0, 1.0, 2.0)

    @pytest.mark.parametrize("kind", ["variance", "mean", "lag"])
    def test_a_designed_archive_carries_no_burst(self, kind: str) -> None:
        realised = designed_structure(self.GRID, kind)
        assert realised.burst_starts.size == 0 and realised.burst_ends.size == 0

    @pytest.mark.parametrize("n", [1, 2, 5])
    @pytest.mark.parametrize("y_prev", [None, 0.7])
    def test_the_ar_filter_is_the_recursion(self, n: int, y_prev: float | None) -> None:
        x = np.random.default_rng(n).standard_normal(n)
        np.testing.assert_allclose(
            archives_module._ar_unit(x, 0.4, y_prev), _ar_reference(x, 0.4, y_prev), rtol=1e-12
        )

    def test_each_day_carries_its_own_lag_from_any_first_day(self) -> None:
        """Oracle: the recursion above on the same normals, day 2 and day 3 of the span at their
        own lags. Constant lags from day 0 could not tell a day's lag from another's, and from
        day 1 of four a slice ending at ``first_day - n_days`` wraps onto the same two days."""
        lag_day = np.array([0.0, 0.3, 0.2, 0.5]) / RHO_T
        realised = _realised(self.GRID, lag_day=lag_day)
        x, last = simulate_seconds(realised, np.random.default_rng(9), 2, 2, None)
        raw = np.random.default_rng(9).standard_normal(2 * SECONDS_PER_DAY)
        first = _ar_reference(raw[:SECONDS_PER_DAY], 0.2, None)
        second = _ar_reference(raw[SECONDS_PER_DAY:], 0.5, float(first[-1]))
        np.testing.assert_allclose(x, np.concatenate([first, second]), rtol=1e-10, atol=1e-12)
        assert last == x[-1]

    def test_a_window_is_its_own_three_blocks(self) -> None:
        """Oracle: §5.1, a window's feature is the mean over its 300 sub-paths, 100 a block."""
        z = np.random.default_rng(5).standard_normal((12, 44))
        idx = np.array([0, 4, 9])
        expected = (z[idx] + z[idx + 1] + z[idx + 2]) / 300.0
        np.testing.assert_allclose(window_z(z, idx), expected, rtol=1e-14)

    def test_knn_scores_are_the_k_nearest_by_brute_force(self) -> None:
        """Oracle: every squared distance sorted, the mean of the k smallest."""
        rng = np.random.default_rng(6)
        corpus, queries = rng.standard_normal((300, 5)), rng.standard_normal((40, 5))
        distances = ((queries[:, None, :] - corpus[None, :, :]) ** 2).sum(axis=2)
        expected = np.sort(distances, axis=1)[:, :50].mean(axis=1)
        np.testing.assert_allclose(knn_scores(queries, corpus), expected, rtol=1e-9)

    def test_the_corpus_is_the_holdout_of_every_fitting_window(self) -> None:
        """Oracle: the scorer written out, with numpy's SVD and brute-force distances. A holdout
        window in the last fitting position must enter the corpus."""
        rng = np.random.default_rng(8)
        z = rng.standard_normal((200, 44))
        n_fit = 198
        keep = np.ones(200, dtype=bool)
        keep[n_fit:] = False  # the last two positions do not fit a window, as the mask leaves them
        holdout = np.r_[np.arange(0, 120, 2), n_fit - 1]
        keep[holdout] = False
        scores = archive_scores(z, keep)
        corpus_z = (z[holdout] + z[holdout + 1] + z[holdout + 2]) / 300.0
        mu = corpus_z.mean(axis=0)
        _, s, vt = np.linalg.svd(corpus_z - mu, full_matrices=False)
        w = vt.T / s
        corpus = (corpus_z - mu) @ w
        kept = np.flatnonzero(keep)
        queries = ((z[kept] + z[kept + 1] + z[kept + 2]) / 300.0 - mu) @ w
        distances = ((queries[:, None, :] - corpus[None, :, :]) ** 2).sum(axis=2)
        expected = np.sort(distances, axis=1)[:, :50].mean(axis=1)
        np.testing.assert_allclose(scores[kept], expected, rtol=1e-8)

    def test_a_holdout_of_exactly_k_is_enough(self) -> None:
        z = np.random.default_rng(0).standard_normal((300, 44))
        keep = np.ones(300, dtype=bool)
        keep[:50] = False
        keep[-2:] = False
        assert np.isfinite(archive_scores(z, keep)[50:-2]).all()

    def test_the_statistics_are_what_the_fit_reads(self) -> None:
        """Oracle: ``_check_statistics``, the fit's own refusal: five moments, three cross terms."""
        stats = response_statistics(self.GRID, "variance", replicate=0, seed=RNG_SEED)
        assert len(stats.moments) == 5 and len(stats.cross) == 3
        archives_module._check_statistics(stats)

    def test_three_windows_identify_a_quadratic_and_two_do_not(self) -> None:
        def stats(count: float) -> ResponseStatistics:
            return ResponseStatistics(
                kind="mean", moments=(count, 0.0, 2.0, 0.0, 2.0), cross=(0.1, 0.2, 0.3)
            )

        archives_module._check_statistics(stats(3.0))
        with pytest.raises(ValueError):
            archives_module._check_statistics(stats(2.0))
