"""Tests for :mod:`gcpsig.alternatives.spectral_band` — §6.9.6 (exploratory)."""

from __future__ import annotations

import inspect
import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.spectral_band import (
    DEFAULT_BANDS,
    EXPLORATORY,
    SAMPLING_HZ,
    BandComparison,
    SpectralBandResult,
    _band_seeds,
    _difference_ci,
    _window_spectrum,
    run_spectral_band_analysis,
    window_band_powers,
    window_band_shares,
)
from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

_DT = datetime(2000, 1, 1, tzinfo=timezone.utc)

#: Trial-sum mean and sd (Binomial(200, 0.5)) — the constants `z_score` divides by,
#: so a trial-sum tone of amplitude `amplitude_z * √50` about 100 is a z-series tone
#: of amplitude exactly `amplitude_z`.
_TRIAL_MEAN = 100.0
_TRIAL_SD = np.sqrt(50.0)


def _window(
    seed: int,
    *,
    n_seconds: int = 256,
    n_eggs: int = 5,
    sinusoid_hz: float | None = None,
    amplitude: float = 12.0,
) -> Window:
    ts = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed).astype(np.float64)
    if sinusoid_hz is not None:
        t = np.arange(n_seconds)
        wave = amplitude * np.sin(2.0 * np.pi * sinusoid_hz * t)
        ts = ts + wave[:, None]  # coherent across eggs
    return Window(
        t_start=_DT,
        duration_seconds=n_seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=ts.astype(np.float32),
        valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
    )


def _tone_window(
    *,
    bin_index: int,
    n_seconds: int = 256,
    n_eggs: int = 3,
    amplitude_z: float = 1.0,
) -> Window:
    """A noise-free window carrying one sinusoid, exactly on FFT bin ``bin_index``.

    A tone at ``bin_index / n_seconds`` Hz lands on a single rfft bin with no
    leakage, which makes the whole periodogram analytic. Under §6.9.6's Parseval
    normalisation ("the area under it equalling the series variance") a tone of z-amplitude
    ``a`` on an *interior* bin has variance ``a²/2``, all of it in that bin, so the bin
    reads ``amplitude_z² / 2`` and every other bin is zero. That closed form is the oracle
    the value assertions below use.

    **The constant contains no ``n_seconds``, and that is the point.** This docstring said
    ``amplitude_z² · n_seconds / 4`` until 2026-09-07 — the pre-amendment normalisation,
    which the assertion at the bottom of this file already calls the defect ("the T was a
    defect"). Wrong by a factor ``N/2``: 64.0 against 0.5 at N = 256. The assertions
    themselves were corrected on 2026-09-02 and the fixture's stated oracle was not, so the
    file's designated oracle disagreed with every value it was cited for, and a reader
    deriving a new band-power assertion from it would get a number 128× too large — scaled
    by window length, which is the very dependence the amendment removed.
    """
    t = np.arange(n_seconds)
    series = _TRIAL_MEAN + amplitude_z * _TRIAL_SD * np.sin(2.0 * np.pi * bin_index * t / n_seconds)
    trial_sums = np.repeat(series[:, None], n_eggs, axis=1).astype(np.float32)
    return Window(
        t_start=_DT,
        duration_seconds=n_seconds,
        egg_ids=tuple(range(1, n_eggs + 1)),
        trial_sums=trial_sums,
        valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
    )


class TestActiveEggAveraging:
    """§6.9.6: "average the periodograms across **active** eggs".

    Every fixture in this file before 2026-09-01 built fully-active windows, which is exactly
    why nothing here saw the defect: the code averaged over all matrix columns, and
    `z_score` imputes NaN as 0, so an offline egg contributed an all-zero periodogram with
    weight 1/n_eggs. Band powers were scaled by `n_active / n_columns`.

    That bias is not common-mode. §6.9.6's reported quantity is an event-vs-baseline
    *difference*; §4.5 matches baselines on active-egg count but not on roster width, so a
    10-egg event roster against a 12-egg baseline roster with the same ten active eggs
    produced a measured +15% to +22% spurious difference per band on identical physics.
    """

    @staticmethod
    def _win(n_eggs: int, n_active: int, n_seconds: int = 900) -> Window:
        ts = np.full((n_seconds, n_eggs), 100.0)
        t = np.arange(n_seconds)
        for e in range(n_active):
            ts[:, e] = 100.0 + 5 * np.sin(2 * np.pi * 0.05 * t)
        vm = np.ones((n_seconds, n_eggs), dtype=bool)
        for e in range(n_active, n_eggs):
            ts[:, e] = np.nan
            vm[:, e] = False
        return Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=n_seconds,
            egg_ids=tuple(range(n_eggs)),
            trial_sums=ts,
            valid_mask=vm,
        )

    def test_an_offline_egg_does_not_dilute_the_power(self) -> None:
        """The assertion the old code failed at exactly 0.75."""
        three = window_band_powers(self._win(3, 3), DEFAULT_BANDS)
        four = window_band_powers(self._win(4, 3), DEFAULT_BANDS)
        np.testing.assert_allclose(four, three, rtol=1e-12)

    def test_roster_width_alone_cannot_move_a_band_power(self) -> None:
        """The §6.9.6 failure mode stated directly: same physics, different roster width."""
        powers = [window_band_powers(self._win(n, 3), DEFAULT_BANDS)[1] for n in (3, 5, 9)]
        assert max(powers) - min(powers) < 1e-9, f"roster width moved the mid band: {powers}"

    def test_a_window_with_no_active_egg_is_refused(self) -> None:
        """Refuse rather than return zeros — an all-zero spectrum reads as a quiet window."""
        with pytest.raises(ValueError, match="no active egg"):
            window_band_powers(self._win(3, 0), DEFAULT_BANDS)


class TestNyquistAndDcEdges:
    """The two band-edge conventions §6.9.6 fixes, neither of which the old code honoured."""

    @staticmethod
    def _win(series: np.ndarray) -> Window:
        n = series.shape[0]
        ts = np.full((n, 2), 100.0)
        ts[:, 0] = series
        return Window(
            t_start=datetime(2001, 1, 1, tzinfo=timezone.utc),
            duration_seconds=n,
            egg_ids=(1, 2),
            trial_sums=ts,
            valid_mask=np.ones((n, 2), dtype=bool),
        )

    def test_the_two_second_periodicity_is_inside_the_top_band(self) -> None:
        """§6.9.6 specifies "periodicities 2-900 s" — 2 s IS the Nyquist bin at 1 Hz sampling.

        Half-open bands and a top edge of exactly 0.5 excluded it: 360 of 361 bins at or
        above 0.1 Hz were integrated, and a pure 2-second signal read as zero power.
        """
        t = np.arange(900)
        power = window_band_powers(self._win(100.0 + 5 * np.cos(np.pi * t)), DEFAULT_BANDS)
        # Closed form under §6.9.6's Parseval normalisation (amendment 2026-09-02), not a
        # recorded output. cos(πt) = (−1)^t is exactly the Nyquist bin; the z-amplitude is
        # 5/√50, so that egg's series variance is a² = 0.5 (the Nyquist bin is the one
        # interior bin that is NOT doubled, since it has no negative-frequency twin).
        # `_win` gives egg 1 a constant series, so the two-egg average halves it.
        a_sq = (5.0 / _TRIAL_SD) ** 2
        assert power[2] == pytest.approx(a_sq / 2.0, rel=1e-9), (
            f"the Nyquist bin is excluded or mis-normalised; high band = {power[2]}"
        )
        assert power[0] == pytest.approx(0.0, abs=1e-12)
        assert power[1] == pytest.approx(0.0, abs=1e-12)

    def test_dc_is_excluded_even_when_a_band_starts_at_zero(self) -> None:
        """The claim was a property of DEFAULT_BANDS, not of the function.

        `bands` is public and §6.9.6 says the partition "may be revised during analysis".
        Since `z_score` is a theoretical standardisation, DC power is the squared mean
        shift — large under exactly the Outcome-12 directional hypothesis — so a revised
        band starting at 0 would have folded it into "low-band power".
        """
        constant = self._win(np.full(900, 101.0))
        assert window_band_powers(constant, (("low", 0.0, 0.01),))[0] == 0.0


class TestWindowBandPowers:
    def test_shape_and_nonnegative(self) -> None:
        powers = window_band_powers(_window(1))
        assert powers.shape == (len(DEFAULT_BANDS),)
        assert np.all(powers >= 0.0)

    def test_too_short_rejected(self) -> None:
        with pytest.raises(ValueError, match="≥4 seconds"):
            window_band_powers(_window(1, n_seconds=3))

    def test_four_seconds_is_the_shortest_accepted_window(self) -> None:
        # The documented floor. Rejecting 3 seconds does not locate it — a guard
        # widened to `< 5` rejects 3 just as happily — so the smallest legal length
        # has to be run. Four samples give rfft bins at 0, 0.25 and 0.5 Hz: one DC
        # bin (excluded) and two real periodicities, which is the minimum from
        # which a band-integrated periodogram means anything.
        powers = window_band_powers(_tone_window(bin_index=1, n_seconds=4))
        assert powers.shape == (len(DEFAULT_BANDS),)
        assert np.all(np.isfinite(powers))

    def test_pure_tone_power_matches_the_periodogram_closed_form(self) -> None:
        # §6.9.6 defines the periodogram so that "the area under it equal[s] the series
        # variance" (Parseval; amendment 2026-09-02). A pure tone of z-amplitude a on an
        # interior bin k has variance a²/2, and all of it sits in bin k — so that band
        # reads a²/2 and every other band reads 0. Closed form derived here, not recorded
        # from the implementation.
        #
        # Note what the constant does NOT contain: T. That is the point of the
        # normalisation. Until 2026-09-02 this read a²T/4, and the T was a defect — band
        # power grew with window length, so an event/baseline duration mismatch alone
        # manufactured a difference whose CI excluded zero on identical physics.
        #
        # This is the first assertion in the file on the *value* of a band power.
        # Everything before it compared powers to each other, which is invariant
        # to the scaling: squaring→doubling the magnitude, cubing it, dropping the
        # exponent, or multiplying by T instead of dividing all preserve the
        # ordering of the three bands and all survived.
        #
        # It also pins the sampling interval. d = 1.0 s is locked by the archive
        # ("one trial-sum per second, Nyquist 0.5 Hz", pre-reg §6.9.6): bin 28 of
        # 256 is 0.109375 Hz, in the high band, but at d = 1.1 it would be read as
        # 0.0994 Hz and reported in the mid band instead.
        n_seconds, bin_index, amplitude_z = 256, 28, 1.0
        powers = window_band_powers(_tone_window(bin_index=bin_index, n_seconds=n_seconds))
        by_name = dict(zip([b[0] for b in DEFAULT_BANDS], powers, strict=True))
        assert bin_index / n_seconds == 0.109375  # inside high = [0.1, 0.5)
        assert by_name["high"] == pytest.approx(amplitude_z**2 / 2.0, rel=1e-5)
        assert by_name["low"] == pytest.approx(0.0, abs=1e-6)
        assert by_name["mid"] == pytest.approx(0.0, abs=1e-6)
        # Power is quadratic in amplitude: doubling the tone quadruples the band.
        louder = window_band_powers(
            _tone_window(bin_index=bin_index, n_seconds=n_seconds, amplitude_z=2.0)
        )
        assert louder[2] == pytest.approx(4.0 * by_name["high"], rel=1e-5)

    def test_bands_are_half_open_so_an_edge_bin_is_counted_once(self) -> None:
        # DEFAULT_BANDS is documented as half-open [lo, hi). With the default
        # partition and 256-second windows no bin lands on an edge (0.01 · 256 =
        # 2.56), so the convention was never exercised: `>=` could become `>` and
        # `<` become `<=` with nothing to notice. Split the partition exactly on
        # bin 32 (0.125 Hz, exactly representable) and put the tone there — it
        # belongs to the upper band, once. Under `>` it disappears from both bands;
        # under `<=` it is counted in both.
        n_seconds, bin_index = 256, 32
        edge = bin_index / n_seconds
        assert edge == 0.125
        bands = (("below", 0.0, edge), ("above", edge, 0.5))
        powers = window_band_powers(_tone_window(bin_index=bin_index, n_seconds=n_seconds), bands)
        expected = 1.0**2 / 2.0  # a²/2, per the closed form above
        assert powers[0] == pytest.approx(0.0, abs=1e-6)
        assert powers[1] == pytest.approx(expected, rel=1e-5)


class TestStructure:
    def test_three_band_comparisons(self) -> None:
        ev = [_window(1000 + k) for k in range(10)]
        bl = [_window(5000 + k) for k in range(12)]
        result = run_spectral_band_analysis(ev, bl, n_boot=100, seed=42)
        assert isinstance(result, SpectralBandResult)
        assert [b.name for b in result.bands] == ["low", "mid", "high"]
        assert result.n_event_windows == 10
        assert result.n_baseline_windows == 12

    def test_determinism(self) -> None:
        ev = [_window(1000 + k) for k in range(8)]
        bl = [_window(5000 + k) for k in range(8)]
        a = run_spectral_band_analysis(ev, bl, n_boot=100, seed=3)
        b = run_spectral_band_analysis(ev, bl, n_boot=100, seed=3)
        assert [x.share_difference for x in a.bands] == [x.share_difference for x in b.bands]
        assert [x.share_ci95_low for x in a.bands] == [x.share_ci95_low for x in b.bands]

    def test_frequency_localisation(self) -> None:
        # Inject a 0.05 Hz sinusoid (mid band) into the event windows only; the
        # mid-band event power should exceed baseline, and exceed the event's own
        # low/high bands' event-minus-baseline difference. Demonstrates the
        # periodogram localises injected temporal structure to its band.
        ev = [_window(1000 + k, sinusoid_hz=0.05) for k in range(12)]
        bl = [_window(5000 + k) for k in range(12)]
        result = run_spectral_band_analysis(ev, bl, n_boot=200, seed=42)
        by_name = {b.name: b for b in result.bands}
        assert by_name["mid"].event_mean_power > by_name["mid"].baseline_mean_power
        # The mid-band difference dominates the other bands' differences.
        assert by_name["mid"].share_difference > by_name["low"].share_difference
        assert by_name["mid"].share_difference > by_name["high"].share_difference

    def test_custom_band_partition_reported(self) -> None:
        bands = (("slow", 0.001, 0.05), ("fast", 0.05, 0.5))
        ev = [_window(1000 + k) for k in range(6)]
        bl = [_window(5000 + k) for k in range(6)]
        result = run_spectral_band_analysis(ev, bl, bands=bands, n_boot=50, seed=1)
        assert [b.name for b in result.bands] == ["slow", "fast"]
        assert result.config_echo["bands"] == [["slow", 0.001, 0.05], ["fast", 0.05, 0.5]]


class TestInputValidation:
    def test_either_side_empty_is_rejected(self) -> None:
        # Both halves of the `or` need their own case: with `and` in its place an
        # empty event list is accepted and fails later, deep inside the band loop,
        # as an IndexError instead of the intended ValueError.
        w = [_window(1)]
        with pytest.raises(ValueError, match="at least one event and one baseline"):
            run_spectral_band_analysis([], w, n_boot=10)
        with pytest.raises(ValueError, match="at least one event and one baseline"):
            run_spectral_band_analysis(w, [], n_boot=10)

    def test_seed_zero_is_a_usable_base_seed(self) -> None:
        # Per-band streams are derived from the base seed by offsetting it, and the
        # derivation has to stay inside numpy's seed domain for every band: 0 is a
        # legal base seed, and a derivation that walked *downwards* from it would
        # hand `default_rng` a negative value on the second band and raise.
        ev = [_window(1000 + k) for k in range(3)]
        bl = [_window(5000 + k) for k in range(3)]
        result = run_spectral_band_analysis(ev, bl, n_boot=20, seed=0)
        assert len(result.bands) == len(DEFAULT_BANDS)
        assert all(b.share_ci95_low is not None for b in result.bands)


class TestDifferenceCI:
    def test_identical_windows_collapse_the_ci_onto_the_difference(self) -> None:
        # With every event window identical and every baseline window identical,
        # each bootstrap resample reproduces the same two means, so the CI is a
        # point and that point is the reported difference. It is the sharpest
        # available statement that the interval is a CI *for the difference*:
        # under `e.mean() + bl.mean()` the collapsed interval sits on the sum
        # instead, which no ordering- or width-based assertion can see.
        #
        # Two event windows and three baseline windows are also the smallest legal
        # sample on each side, so this pins the `n < 2` guards at their boundary —
        # `<= 2`, `< 3` on the event side and `> 2` on the baseline side all
        # suppress the CI here, and none of the previous fixtures asserted that a
        # CI was produced at all.
        ev = [_window(11) for _ in range(2)]
        bl = [_window(22) for _ in range(3)]
        result = run_spectral_band_analysis(ev, bl, n_boot=50, seed=4)
        for band in result.bands:
            assert band.share_ci95_low == pytest.approx(band.share_difference)
            assert band.share_ci95_high == pytest.approx(band.share_difference)
            assert band.share_difference == pytest.approx(
                band.event_mean_share - band.baseline_mean_share
            )

    @pytest.mark.parametrize(("n_event", "n_baseline"), [(1, 4), (4, 1)])
    def test_one_window_on_either_side_gives_no_ci(self, n_event: int, n_baseline: int) -> None:
        # A one-window sample has no resampling variability, so the difference CI
        # is reported as absent — and the means still are. Both sides need their
        # own case: with `and` joining the two guards, one short side is not enough
        # to suppress the interval, and each side's `< 2` could equally have
        # loosened to `< 1`.
        ev = [_window(1000 + k) for k in range(n_event)]
        bl = [_window(5000 + k) for k in range(n_baseline)]
        result = run_spectral_band_analysis(ev, bl, n_boot=50, seed=4)
        for band in result.bands:
            assert band.share_ci95_low is None
            assert band.share_ci95_high is None
            assert np.isfinite(band.share_difference)

    def test_ci_is_an_interval_not_a_point_when_the_windows_differ(self) -> None:
        # The complement of the degenerate case: with windows that actually vary,
        # the 2.5th and 97.5th percentiles must be distinct. Swapping either
        # percentile for its complement makes both bounds the same number, which
        # every existing assertion (`is not None`, equality across two identical
        # runs) accepts.
        ev = [_window(1000 + k) for k in range(6)]
        bl = [_window(5000 + k) for k in range(6)]
        result = run_spectral_band_analysis(ev, bl, n_boot=400, seed=4)
        for band in result.bands:
            assert band.share_ci95_low is not None
            assert band.share_ci95_high is not None
            assert band.share_ci95_low < band.share_ci95_high

    def test_bootstrap_draws_every_observation_with_equal_probability(self) -> None:
        """The nonparametric bootstrap resamples uniformly — including the ends.

        Called on the private helper directly because the property is about the
        resampling scheme, and band powers cannot be dictated through a window.

        Oracle, computed by hand. Take nine observations of 0 and one of 1 against
        a constant other side. A resample's mean is ``k/10`` where ``k`` is how
        often the extreme is drawn, and under uniform resampling ``k ~
        Binomial(10, 1/10)``: ``P(k ≥ 3) = 7.0% > 2.5% ≥ P(k ≥ 4) = 1.3%``, so the
        97.5th percentile is exactly 0.3 (at n_boot = 4000 the margin either side
        is > 4 sd, so this is a property of the sampler, not of the draw).

        Two placements are needed because the two ways the index range can slip
        are not symmetric. Excluding index 0 (``integers(1, n)``) is invisible
        unless the extreme is *first* — then the interval collapses to a point.
        Reaching index −1 (``integers(-1, n)``) aliases onto the *last* row and
        doubles its weight; with the extreme last, ``k ~ Binomial(10, 2/11)`` and
        the bound moves to 0.4.
        """
        constant = np.zeros(2)
        extreme_last = np.array([0.0] * 9 + [1.0])
        extreme_first = np.array([1.0] + [0.0] * 9)
        for event_vals in (extreme_last, extreme_first):
            lo, hi = _difference_ci(event_vals, constant, n_boot=4000, seed=11)
            assert lo == pytest.approx(0.0)
            assert hi == pytest.approx(0.3)
        for baseline_vals in (extreme_last, extreme_first):
            lo, hi = _difference_ci(constant, baseline_vals, n_boot=4000, seed=11)
            assert lo == pytest.approx(-0.3)
            assert hi == pytest.approx(0.0)


class TestExploratoryNoVerdict:
    def test_flag_set(self) -> None:
        assert EXPLORATORY is True

    def test_result_carries_no_verdict_field(self) -> None:
        fields = set(SpectralBandResult.__dataclass_fields__)
        assert not (fields & {"rejected", "passed", "verdict"})
        assert not (set(BandComparison.__dataclass_fields__) & {"rejected", "passed", "verdict"})


@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — same reason as "
        "the acquisition/anomaly/Phase-4 xfails. The real §6.9.6 run builds the "
        "event + §4.5-matched-baseline windows from the cleaned archive (the "
        "matching is the deferred orchestration layer); the per-egg z-score "
        "series rely on the Phase-2 NaN-imputation policy for gap-free spectra. "
        "xpass once the archive is restored and materialised under data/processed/."
    ),
    strict=False,
)
def test_real_archive_spectral_band() -> None:
    from gcpsig.paths.window import build_window

    parquet_dir = Path(__file__).resolve().parents[2] / "data" / "processed"
    t0 = datetime(2001, 9, 11, 12, 0, tzinfo=timezone.utc)
    events = [build_window(parquet_dir, t0 + timedelta(hours=k), 900) for k in range(4)]
    baselines = [build_window(parquet_dir, t0 + timedelta(days=30 + k), 900) for k in range(4)]
    result = run_spectral_band_analysis(events, baselines, n_boot=100)
    assert [b.name for b in result.bands] == ["low", "mid", "high"]


# ---------------------------------------------------------------------------
# Tier-2 mutation-audit additions
# ---------------------------------------------------------------------------


class TestSeedContract:
    """``seed=None`` derives from :data:`RNG_SEED`, and a supplied seed is used.

    Every fixture in this file passes an explicit seed, and the two that vary it
    (``test_determinism``, ``test_seed_zero_is_a_usable_base_seed``) pass the
    *same* seed twice or a single value. So ``base_seed = RNG_SEED if seed is
    None else seed`` could invert: the default path would fall through to
    ``int(None)`` and a supplied seed would be silently replaced by
    ``RNG_SEED``. That is the project's single-seed rule (``CLAUDE.md``:
    "``gcpsig.config.RNG_SEED`` is the single source of truth") failing in both
    directions at once — the same shape found live in
    ``alternatives/timing_archive`` earlier in this audit.
    """

    def test_default_seed_is_rng_seed_and_a_supplied_seed_is_used(self) -> None:
        ev = [_window(1), _window(2), _window(3)]
        bl = [_window(11), _window(12), _window(13)]

        def _cis(seed: int | None) -> list[tuple[float | None, float | None]]:
            res = run_spectral_band_analysis(ev, bl, n_boot=200, seed=seed)
            return [(b.share_ci95_low, b.share_ci95_high) for b in res.bands]

        # The documented default: None derives from RNG_SEED, not OS entropy.
        assert _cis(None) == _cis(RNG_SEED)
        # …and the argument is not ignored.
        assert _cis(1) != _cis(2)


class TestDifferenceCiLevel:
    """The CI's *level* — the "95 %" in "percentile 95 % CI".

    ``test_bootstrap_draws_every_observation_with_equal_probability`` pins the
    97.5th percentile exactly, by a hand-computed binomial-tail argument, and it
    pins the 2.5th in the mirrored direction. Neither can separate 2.5 from a
    nearby level: in that fixture the extreme order statistic carries 35 % of the
    bootstrap mass, so every level between 0 and 35 returns the same number.

    The oracle here is instead the published definition of Efron's percentile
    interval, ``[θ*_(α/2), θ*_(1−α/2)]``, evaluated on the resample distribution,
    with the weight of the assertion on the tail *masses*: 2.5 % of the
    resamples fall below ``lo``, not 2.75 %. **What it does not establish:** that
    the resampling itself is correct — the reference repeats the module's draw
    recipe, so both would agree on a wrong one. That half is pinned by the
    hand-computed test above.
    """

    def test_the_bounds_sit_at_the_two_and_a_half_percent_tails(self) -> None:
        rng_rows = np.random.default_rng(5)
        event_vals = rng_rows.standard_normal(15)
        baseline_vals = rng_rows.standard_normal(11) + 0.4
        n_boot, seed = 4000, 11

        lo, hi = _difference_ci(event_vals, baseline_vals, n_boot=n_boot, seed=seed)
        assert lo is not None and hi is not None

        reference = np.random.default_rng(seed)
        diffs = np.array(
            [
                event_vals[reference.integers(0, event_vals.size, size=event_vals.size)].mean()
                - baseline_vals[
                    reference.integers(0, baseline_vals.size, size=baseline_vals.size)
                ].mean()
                for _ in range(n_boot)
            ]
        )
        assert len(np.unique(diffs)) > n_boot // 2, (
            "fixture drifted: the resample distribution must be near-continuous, "
            "or a shifted percentile level lands on the same value"
        )
        assert lo == pytest.approx(float(np.percentile(diffs, 2.5)))
        assert hi == pytest.approx(float(np.percentile(diffs, 97.5)))
        assert int((diffs < lo).sum()) == round(0.025 * n_boot)
        assert int((diffs > hi).sum()) == round(0.025 * n_boot)


class TestMutationSurvivorsFromThe20260901Campaign:
    """Gaps the §6.9 campaign found: 13 spectral survivors, 11 of them real.

    Every case here corresponds to a named mutant that the suite could not kill.
    Recorded so a later reader can tell which assertions are load-bearing and why.
    """

    def test_default_bands_are_the_prereg_partition(self) -> None:
        """§6.9.6 fixes the sub-band edges; four mutants moved them and nothing noticed.

        A literal pin, deliberately — comparing against `DEFAULT_BANDS` would move with
        the constant, which is the failure `tests/paths/test_phi_c_grid.py` exists to
        prevent for the φ grid. §6.9.6's partition is "provisional" and *may* be revised,
        but revising it is an amendment, not an edit: this test is what makes the two
        distinguishable.
        """
        assert DEFAULT_BANDS == (
            ("low", 0.0011, 0.01),
            ("mid", 0.01, 0.1),
            ("high", 0.1, 0.5),
        )

    def test_the_partition_is_contiguous_and_spans_to_nyquist(self) -> None:
        """The structural property the literals above encode, asserted separately.

        A pin catches a changed digit; this catches a *wrong* revision — a gap between
        bands silently drops power, an overlap double-counts it, and a top edge below
        Nyquist re-opens the defect `TestNyquistAndDcEdges` was written for.
        """
        edges = [(lo, hi) for _n, lo, hi in DEFAULT_BANDS]
        for (_lo_a, hi_a), (lo_b, _hi_b) in itertools.pairwise(edges):
            assert hi_a == lo_b, f"bands are not contiguous at {hi_a} / {lo_b}"
        assert edges[-1][1] == 0.5 * SAMPLING_HZ, "the top band must reach Nyquist"
        assert edges[0][0] > 0.0, "no band may start at DC"

    def test_lower_bands_do_not_absorb_the_nyquist_bin(self) -> None:
        """`f_hi >= nyquist` → `f_hi <= nyquist` survived, and it is a real defect.

        Flipped, the guard fires for *every* band whose top edge is below Nyquist, so the
        low and mid bands each pick up the Nyquist bin's power on top of their own. The
        test written for this line on 2026-08-31 only checked that the *high* band gains
        it — true under both readings. A pure 2-second tone is the discriminator: it lives
        entirely at Nyquist, so under the mutant the low band reports it too.
        """
        t = np.arange(900)
        tone = _TRIAL_MEAN + 5 * _TRIAL_SD * np.cos(np.pi * t)
        power = window_band_powers(TestNyquistAndDcEdges._win(tone), DEFAULT_BANDS)
        assert power[2] > 1.0, "the Nyquist bin should be in the high band"
        assert power[0] == pytest.approx(0.0, abs=1e-9), (
            f"the low band absorbed Nyquist power: {power[0]}"
        )
        assert power[1] == pytest.approx(0.0, abs=1e-9), (
            f"the mid band absorbed Nyquist power: {power[1]}"
        )

    def test_diagnostics_echo_the_real_nyquist_not_a_retyped_one(self) -> None:
        """`"nyquist_hz": 0.5` was a second hand-copied claim that no test read."""
        ev = [_window(i) for i in range(6)]
        bl = [_window(100 + i) for i in range(6)]
        res = run_spectral_band_analysis(ev, bl, n_boot=64, seed=7)
        assert res.config_echo["nyquist_hz"] == 0.5 * SAMPLING_HZ
        assert res.config_echo["exploratory"] is EXPLORATORY

    def test_n_boot_default_is_the_documented_two_thousand(self) -> None:
        """Both ±1 mutants on the default survived: no caller relies on it, no test pins it."""
        assert inspect.signature(run_spectral_band_analysis).parameters["n_boot"].default == 2000

    @pytest.mark.parametrize("cls", [SpectralBandResult, BandComparison])
    def test_results_are_immutable(self, cls: type) -> None:
        """`frozen=True` → `frozen=False` survived on both result types.

        These carry the numbers a §6.9.6 write-up quotes. Immutability is why a caller
        cannot adjust one between computation and reporting.
        """
        assert cls.__dataclass_params__.frozen is True  # type: ignore[attr-defined]


class TestParsevalNormalisationAndBandShares:
    """The amendment 2026-09-02 properties, each pinned by the measurement that forced it."""

    @staticmethod
    def _noise(seed: int, n: int, n_eggs: int = 5, coverage: float = 1.0) -> Window:
        r = np.random.default_rng(seed)
        ts = _TRIAL_MEAN + r.normal(size=(n, n_eggs)) * _TRIAL_SD
        vm = np.ones((n, n_eggs), dtype=bool)
        if coverage < 1.0:
            vm = r.random((n, n_eggs)) < coverage
            vm[0, :] = True  # keep every egg active, isolating coverage from the active-mask
            ts[~vm] = np.nan
        return Window(
            t_start=_DT,
            duration_seconds=n,
            egg_ids=tuple(range(1, n_eggs + 1)),
            trial_sums=ts.astype(np.float32),
            valid_mask=vm,
        )

    @pytest.mark.parametrize("n", [256, 900, 901, 1800])
    def test_the_area_under_the_periodogram_equals_the_series_variance(self, n: int) -> None:
        """§6.9.6's own definitional clause, asserted as an identity.

        "the periodogram being the empirical power spectral density: variance decomposed by
        frequency, **the area under it equalling the series variance**". Until 2026-09-02 the
        implementation's area was N/2 × the variance — measured 129.07 / 450.47 / 900.39 at
        N = 256 / 900 / 1800. Odd `n` is parametrised because the interior-bin doubling has a
        different endpoint there (no exact Nyquist bin), which is where an off-by-one lands.
        """
        w = self._noise(n, n)
        _powers, total = _window_spectrum(w, (("all", 1e-12, 0.5),))
        expected = float(np.var(z_score(w.trial_sums), axis=0).mean())
        assert total == pytest.approx(expected, rel=1e-12)

    def test_band_power_does_not_depend_on_window_length(self) -> None:
        """The defect the Parseval fix removes, stated as the property it restores.

        Before: `high/T` was constant (0.398 across T = 450…1800), i.e. power ∝ T, so 900 s
        events against 600 s baselines on identical physics put all three CIs on one side of
        zero. A variance-decomposing periodogram is length-invariant by construction.
        """
        got = [
            float(np.mean([window_band_powers(self._noise(s, n))[2] for s in range(12)]))
            for n in (450, 900, 1800)
        ]
        assert got[0] == pytest.approx(got[1], rel=0.02), f"length-dependent: {got}"
        assert got[1] == pytest.approx(got[2], rel=0.02), f"length-dependent: {got}"

    def test_band_shares_are_coverage_invariant_where_powers_are_not(self) -> None:
        """§6.9.6's reported quantity must not track a covariate §4.5 matches only to ±0.10.

        Both halves are asserted: the share holds and the power does not. Pinning only the
        share would leave the test passing if band power silently became coverage-free for
        some other reason, and the *contrast* is the finding.
        """
        full_s = np.mean([window_band_shares(self._noise(s, 900)) for s in range(12)], axis=0)
        half_s = np.mean(
            [window_band_shares(self._noise(900 + s, 900, coverage=0.5)) for s in range(12)], axis=0
        )
        # The power side is asserted on the TOTAL, not per band: the low band carries ~1.7%
        # of the power over 8 bins, so its per-band ratio is dominated by Monte-Carlo noise
        # (measured 0.56 against a true 0.50 at 12 replicates) while mid and high sit at
        # 0.501 and 0.506. The total is the quantity the mechanism actually predicts.
        full_t = float(np.mean([_window_spectrum(self._noise(s, 900))[1] for s in range(12)]))
        half_t = float(
            np.mean(
                [_window_spectrum(self._noise(900 + s, 900, coverage=0.5))[1] for s in range(12)]
            )
        )
        # Absolute tolerance on the share, not on its ratio: shares sum to 1 and the low
        # band carries only ~0.017 of the total, so a ratio tolerance there is a tolerance
        # on Monte-Carlo noise in a small denominator, not on the invariance being claimed.
        assert np.allclose(half_s, full_s, atol=0.01), (
            f"shares track coverage: {full_s} -> {half_s}"
        )
        assert half_t / full_t == pytest.approx(0.5, abs=0.03), (
            f"total power no longer tracks coverage — has the mechanism changed? {half_t / full_t}"
        )

    def test_a_coverage_imbalance_inside_the_prereg_tolerance_reports_no_effect(self) -> None:
        """End-to-end at the §4.5 allowance, on identical physics: every CI must contain 0."""
        ev = [self._noise(i, 900, coverage=0.92) for i in range(20)]
        bl = [self._noise(400 + i, 900, coverage=1.00) for i in range(20)]
        result = run_spectral_band_analysis(ev, bl, n_boot=400, seed=5)
        for band in result.bands:
            assert band.share_ci95_low is not None and band.share_ci95_high is not None
            # The absolute powers are reported alongside the shares (§6.9.6 amendment
            # 2026-09-02), so their difference is a reported number too and must be the
            # difference — `ev + bl` survived mutation until this assertion existed.
            assert band.power_difference == pytest.approx(
                band.event_mean_power - band.baseline_mean_power
            )
            assert band.share_ci95_low <= 0.0 <= band.share_ci95_high, (
                f"{band.name}: a 0.08 coverage imbalance inside §4.5's ±0.10 fabricated an "
                f"effect — CI ({band.share_ci95_low}, {band.share_ci95_high})"
            )


class TestTopBinIsClaimedByExactlyOneBand:
    """The half-open partition misses the bin at its top edge; closing it must not double-count.

    The 2026-08-31 rule `if f_hi >= nyquist` fired for *every* band whose top edge reached the
    top bin. §6.9.6 licenses revising the partition ("may be revised during analysis"), so all
    three inputs below are intended use, not abuse.
    """

    @staticmethod
    def _tone(n: int = 900) -> Window:
        t = np.arange(n)
        ts = np.full((n, 2), _TRIAL_MEAN)
        ts[:, 0] = _TRIAL_MEAN + 5 * np.cos(np.pi * t)  # pure 2-second tone = the top bin
        return Window(
            t_start=_DT,
            duration_seconds=n,
            egg_ids=(1, 2),
            trial_sums=ts,
            valid_mask=np.ones((n, 2), dtype=bool),
        )

    def test_a_band_entirely_above_nyquist_carries_no_power(self) -> None:
        """Measured: (0.6, 1.0) returned the Nyquist bin's *entire* power."""
        assert window_band_powers(self._tone(), (("above_nyq", 0.6, 1.0),))[0] == 0.0

    def test_a_partition_isolating_the_top_bin_does_not_double_count_it(self) -> None:
        """Measured: band powers summed to 2× the true total."""
        four = window_band_powers(
            self._tone(),
            (("low", 0.0011, 0.01), ("mid", 0.01, 0.1), ("high", 0.1, 0.5), ("nyq", 0.5, 0.5001)),
        )
        total = window_band_powers(self._tone(), (("all", 1e-12, 0.5001),))[0]
        assert four.sum() == pytest.approx(total, rel=1e-12)

    def test_the_top_bin_goes_to_the_highest_band_that_reaches_it(self) -> None:
        """When several bands reach the top bin, the tie-break must be the highest.

        `max(reaching, key=...)` survived mutation to `min` under DEFAULT_BANDS, because
        only one band there reaches the top bin. Two overlapping bands both reaching 0.5
        discriminate: the tone belongs to the one whose interval actually contains the
        frequency, which is the *upper* of the two.
        """
        bands = (("wide", 0.05, 0.5), ("narrow", 0.4, 0.5))
        got = window_band_powers(self._tone(), bands)
        assert got[1] == pytest.approx(0.25, rel=1e-9), (
            "the top bin did not go to the narrowest band that reaches it"
        )
        # `wide` still holds its own bins in [0.05, 0.5); the tone puts no power there, so
        # what remains is float noise, not an exact zero.
        assert got[0] == pytest.approx(0.0, abs=1e-20)

    def test_a_contiguous_split_at_the_top_bin_is_a_partition(self) -> None:
        """Odd `n`, where `freqs[-1]` is below 0.5 — measured excess was exactly the bin."""
        n = 901
        edge = float(np.fft.rfftfreq(n, d=1.0)[-1])
        split = window_band_powers(self._tone(n), (("a", 0.1, edge), ("b", edge, 0.5)))
        whole = window_band_powers(self._tone(n), (("w", 0.1, 0.5),))[0]
        assert split.sum() == pytest.approx(whole, rel=1e-12)


class TestBandSeedsDoNotCollideWithTheSiblingModule:
    """§6.9.5 and §6.9.6 are reported side by side; their bootstrap streams must differ.

    Both modules defaulted to `RNG_SEED` and both derived per-unit seeds by integer offset
    from it, so at the default seed `spectral_band` band 0 and `day_of_week` stratum 0 both
    called `default_rng(RNG_SEED)` and drew the identical index stream — all three band
    seeds collided with the first three stratum seeds. Found 2026-09-02.
    """

    def test_no_band_seed_equals_any_day_of_week_stratum_seed(self) -> None:
        band = set(_band_seeds(RNG_SEED, len(DEFAULT_BANDS)))
        # §6.9.5's documented offset table: `base_seed + d` for d in 0..6, plus 100 and 200.
        day_of_week = {RNG_SEED + d for d in range(7)} | {RNG_SEED + 100, RNG_SEED + 200}
        assert band.isdisjoint(day_of_week), f"colliding streams: {sorted(band & day_of_week)}"

    def test_band_seeds_are_distinct_from_each_other(self) -> None:
        seeds = _band_seeds(RNG_SEED, 8)
        assert len(set(seeds)) == 8

    def test_band_seeds_are_deterministic_given_the_base(self) -> None:
        assert _band_seeds(31, 4) == _band_seeds(31, 4)
        assert _band_seeds(31, 4) != _band_seeds(32, 4)


class TestDegenerateWindowsAreRefusedNotPropagated:
    """A window with no non-DC power NaN'd every reported number on both arms.

    `window_band_shares` returns all-nan for such a window, which is honest per window; the
    defect was that `run_spectral_band_analysis` averaged straight over it, so ONE window in
    ten turned every band's mean, difference and CI into nan — with no error, and nothing on
    the result recording it. Found by Angle A, 2026-09-07.
    """

    @staticmethod
    def _flat(n: int = 256) -> Window:
        """One egg, one delivered trial, at exactly the theoretical mean.

        `z_score` is the theoretical standardisation `(x - 100)/√50`, so this series and its
        NaN-imputed cells are identically 0 — no power anywhere, DC included. Reachable from
        `build_window` on a span the archive barely covered.
        """
        ts = np.full((n, 1), np.nan, dtype=np.float32)
        ts[0, 0] = _TRIAL_MEAN
        vm = np.zeros((n, 1), dtype=bool)
        vm[0, 0] = True
        return Window(t_start=_DT, duration_seconds=n, egg_ids=(7,), trial_sums=ts, valid_mask=vm)

    def test_the_shape_is_reachable_and_has_no_shares(self) -> None:
        """Pin the premise: if this stops being degenerate, the refusal test proves nothing."""
        assert _window_spectrum(self._flat())[1] == 0.0
        assert np.all(np.isnan(window_band_shares(self._flat())))

    def test_one_degenerate_event_window_is_refused(self) -> None:
        ev = [_window(i) for i in range(9)] + [self._flat()]
        bl = [_window(500 + i) for i in range(3)]
        with pytest.raises(ValueError):
            run_spectral_band_analysis(ev, bl, n_boot=64, seed=3)

    def test_one_degenerate_baseline_window_is_refused(self) -> None:
        """Both arms, because the mean is taken over both."""
        ev = [_window(i) for i in range(3)]
        bl = [_window(500 + i) for i in range(3)] + [self._flat()]
        with pytest.raises(ValueError):
            run_spectral_band_analysis(ev, bl, n_boot=64, seed=3)

    def test_healthy_windows_are_unaffected(self) -> None:
        """The refusal must not fire on an ordinary low-power window."""
        result = run_spectral_band_analysis(
            [_window(i) for i in range(4)],
            [_window(500 + i) for i in range(4)],
            n_boot=64,
            seed=3,
        )
        assert all(np.isfinite(b.share_difference) for b in result.bands)
