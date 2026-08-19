"""Tests for :mod:`gcpsig.alternatives.spectral_band` — §6.9.6 (exploratory)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.alternatives.spectral_band import (
    DEFAULT_BANDS,
    EXPLORATORY,
    BandComparison,
    SpectralBandResult,
    _difference_ci,
    run_spectral_band_analysis,
    window_band_powers,
)
from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import BinomialNullGenerator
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
    leakage, which makes the whole periodogram analytic: the bin's power spectral
    density is ``amplitude_z² · n_seconds / 4`` and every other bin is zero. That
    closed form is the oracle the value assertions below use.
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
        # The periodogram is |rfft(z)|²/T. For a tone of z-amplitude a sitting
        # exactly on bin k, |rfft(z)|_k = a·T/2, so that bin's PSD is a²T/4 and
        # every other bin is 0 — a closed form computed here rather than recorded
        # from the implementation.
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
        assert by_name["high"] == pytest.approx(amplitude_z**2 * n_seconds / 4.0, rel=1e-5)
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
        expected = 1.0 * n_seconds / 4.0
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
        assert [x.difference for x in a.bands] == [x.difference for x in b.bands]
        assert [x.difference_ci95_low for x in a.bands] == [x.difference_ci95_low for x in b.bands]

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
        assert by_name["mid"].difference > by_name["low"].difference
        assert by_name["mid"].difference > by_name["high"].difference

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
        assert all(b.difference_ci95_low is not None for b in result.bands)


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
            assert band.difference_ci95_low == pytest.approx(band.difference)
            assert band.difference_ci95_high == pytest.approx(band.difference)
            assert band.difference == pytest.approx(
                band.event_mean_power - band.baseline_mean_power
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
            assert band.difference_ci95_low is None
            assert band.difference_ci95_high is None
            assert np.isfinite(band.difference)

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
            assert band.difference_ci95_low is not None
            assert band.difference_ci95_high is not None
            assert band.difference_ci95_low < band.difference_ci95_high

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
            return [(b.difference_ci95_low, b.difference_ci95_high) for b in res.bands]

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
