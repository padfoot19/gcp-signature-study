"""§6.9.6 Observable-band spectral comparison (temporal-structure) — *exploratory*.

Descriptive only: per window it forms the egg-averaged periodogram of the
z-score series, integrates power into observable sub-bands, and compares
event-vs-baseline band-power distributions with bootstrap CIs. It **gates no
§7.4 outcome**, carries **no sharp null / verdict**, and enters **no** lock-in or
§7.7 set. No-gate is structural: a descriptive :class:`SpectralBandResult` with
no ``rejected`` / ``passed`` field, no verdict writer, no aggregator
``CONTROL_ID``.

Observability (locked): the archive is one trial-sum per second, Nyquist 0.5 Hz;
mains/ELF/VLF lie above Nyquist and are unobservable, so this examines only the
0–0.5 Hz band (periodicities 2 s … window length). The provisional partition is
reported and may be revised, per the spec.

Archive posture: builds + unit-tests on fixtures now; the real run is
xfail-until-archive-restoration (and depends on the Phase-2 NaN-imputation policy
for gap-free per-egg series — noted in the §6.9 diagnostics as the real-data
hookup).

References
----------
- ``docs/pre_registration.md`` §6.9.6, §6.9 (battery preamble).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

#: Exploratory, descriptive: gates nothing. Pinned absent from gating sets by a test.
EXPLORATORY: Final[bool] = True

#: GCP egg sampling rate. One trial-sum per egg per second, fixed by the archive format
#: (`global-mind.org/basket_CSV_v2.html`), so the Nyquist frequency is 0.5 Hz — which is
#: what makes §6.9.6's "periodicities 2-900 s" reach exactly to the top of the grid.
#: A named constant because it was previously a bare ``d=1.0`` here and a hand-copied
#: ``0.5`` in the diagnostics echo, free to disagree.
SAMPLING_HZ: Final[float] = 1.0

#: Provisional observable sub-bands (Hz), per §6.9.6. Half-open ``[lo, hi)``;
#: the partition is reported and may be revised during analysis.
DEFAULT_BANDS: Final[tuple[tuple[str, float, float], ...]] = (
    ("low", 0.0011, 0.01),
    ("mid", 0.01, 0.1),
    ("high", 0.1, 0.5),
)


@dataclass(frozen=True)
class BandComparison:
    """Per-band event-vs-baseline descriptive comparison (no verdict).

    The **share** fields are §6.9.6's reported quantity as of amendment 2026-09-02; the
    power fields are the absolute integrals reported alongside them. Only the share carries
    a CI, because only the share is the reported comparison — see :func:`window_band_shares`
    for why an absolute band power is not comparable across windows of differing coverage.
    """

    name: str
    f_low: float
    f_high: float
    event_mean_share: float
    baseline_mean_share: float
    share_difference: float
    share_ci95_low: float | None
    share_ci95_high: float | None
    event_mean_power: float
    baseline_mean_power: float
    power_difference: float


@dataclass(frozen=True)
class SpectralBandResult:
    """Descriptive output of :func:`run_spectral_band_analysis` (no verdict/gate)."""

    bands: tuple[BandComparison, ...]
    n_event_windows: int
    n_baseline_windows: int
    config_echo: Mapping[str, Any]


def _window_spectrum(
    window: Window,
    bands: Sequence[tuple[str, float, float]] = DEFAULT_BANDS,
) -> tuple[npt.NDArray[np.float64], float]:
    """Band powers and total non-DC power for one window's averaged periodogram.

    Returns ``(powers, total)`` — the per-band integrals and the whole non-DC integral,
    which is the series variance by §6.9.6's Parseval definition. Both come from one FFT
    so a caller needing shares does not pay for a second.

    The periodogram is Parseval-normalised per active egg (the empirical power
    spectral density), averaged across the eggs that are active in this window —
    §6.9.6: "average the periodograms across **active** eggs". DC (frequency 0) is
    excluded whatever ``bands`` is passed, and the Nyquist bin is included in the
    top band. Returns one power per band, in order.

    Three defects were fixed here on 2026-09-01, all found by the §6.9 review round
    and all of them changing a reported §6.9.6 number:

    **1. The average ran over every column, not the active ones.** ``z_score``
    imputes NaN as 0, so an egg offline for the whole window contributed an
    all-zero periodogram that was still averaged in with weight ``1/n_eggs``. Every
    band power was silently scaled by ``n_active / n_columns`` — measured at exactly
    0.750 with 3 of 4 eggs active. The bias is **not** common-mode: §6.9.6 reports an
    event-vs-baseline *difference*, §4.5 matches baselines on active-egg count but not
    on roster width, and a measurement on identical physics with a 10-egg event roster
    against a 12-egg baseline roster (same ten active eggs) produced a spurious
    difference of **+15% to +22% per band**. Worse, if egg dropout correlates with
    events — the very hypothesis §6.9.4 exists to test — the two arms differ
    systematically.

    **2. The Nyquist bin was dropped.** Bands are half-open ``[lo, hi)`` and the
    default top band is ``(0.1, 0.5)``, while ``rfftfreq(900)[-1] == 0.5`` exactly, so
    360 of 361 bins at or above 0.1 Hz were integrated. §6.9.6 specifies
    "periodicities 2–900 s", i.e. 1/900 Hz to 0.5 Hz **inclusive** — the 2-second
    periodicity is exactly the Nyquist bin. The top edge is now inclusive when it
    coincides with the Nyquist frequency; interior edges stay half-open, so no bin is
    counted twice.

    **3. "DC is excluded" was a property of ``DEFAULT_BANDS``, not of this function.**
    It held only because ``DEFAULT_BANDS[0]`` starts at 0.0011, which happens to sit
    between ``freqs[0] = 0`` and ``freqs[1] = 1/900``. ``bands`` is a public parameter
    and §6.9.6 states the partition "may be revised during analysis"; a revised low
    band starting at 0 would have folded the window mean into "low-band power". Since
    ``z_score`` is a *theoretical* standardisation ``(x − 100)/√50`` rather than
    empirical mean removal, DC power is the squared mean shift — large under exactly
    the Outcome-12 directional-shift hypothesis. Now excluded unconditionally.
    """
    z = z_score(window.trial_sums)  # (T, n_eggs)
    n_seconds = z.shape[0]
    if n_seconds < 4:
        raise ValueError(f"need ≥4 seconds for a periodogram; got {n_seconds}")

    # §6.9.6: "average the periodograms across active eggs". An egg with no valid second
    # in this window is not active, and `z_score`'s NaN→0 imputation makes it look like a
    # perfectly quiet one rather than an absent one.
    active = window.valid_mask.any(axis=0)
    if not active.any():
        raise ValueError("no active egg in this window; a periodogram is undefined")

    freqs = np.fft.rfftfreq(n_seconds, d=1.0 / SAMPLING_HZ)
    spectrum = np.fft.rfft(z[:, active], axis=0)

    # §6.9.6 defines the object: "the periodogram being the empirical power spectral
    # density: variance decomposed by frequency, **the area under it equalling the series
    # variance**". That is a Parseval normalisation: |rfft|²/N², with the interior bins
    # doubled to fold in the negative frequencies. Summed over the non-DC bins it equals
    # the series variance exactly, for even and odd N alike.
    #
    # This read `|rfft|²/n_seconds` until 2026-09-02, whose area is **N/2 × variance**
    # (measured 129.07 / 450.47 / 900.39 at N = 256 / 900 / 1800). That was not a scale
    # quibble: because the area grew with N, so did every band power, so an event/baseline
    # window-length mismatch manufactured a difference — 900 s against 600 s on identical
    # physics put all three band CIs strictly on one side of zero. A variance-decomposing
    # periodogram is length-invariant, so conforming to the clause removes that hazard
    # rather than needing a separate equal-duration guard. Amendment 2026-09-02.
    psd = (np.abs(spectrum) ** 2) / (n_seconds * n_seconds)
    psd[1 : (n_seconds + 1) // 2] *= 2.0
    mean_psd = psd.mean(axis=1)

    non_dc = freqs > 0.0  # DC is the window mean, not a periodicity
    top_bin = float(freqs[-1])

    # The half-open partition [a,b) [b,c) [c,d) covers every bin except one sitting exactly
    # at d — which for DEFAULT_BANDS is the Nyquist bin, i.e. §6.9.6's 2-second periodicity.
    # Close the top edge for it, but only when no band already claims it, and only for the
    # band that actually reaches it.
    #
    # The 2026-08-31 rule was `if f_hi >= nyquist: in_band |= freqs == nyquist`, which fires
    # for *every* band whose top edge reaches the top bin. Measured consequences: a band
    # entirely above Nyquist, (0.6, 1.0), reported the Nyquist bin's full power; a partition
    # adding a fourth band at (0.5, 0.5001) counted that bin twice, so the band powers summed
    # to 2× the true total; and a contiguous split at exactly `freqs[-1]` put the top bin in
    # both halves, the excess measured at exactly the bin's own power. §6.9.6 licenses
    # revising the partition, so those are intended inputs, not abuse.
    claimed = any(f_lo <= top_bin < f_hi for _n, f_lo, f_hi in bands)
    closer = -1
    if not claimed:
        # Several bands can reach it, and when they do they necessarily share `f_hi`
        # (`claimed` is False only if no band has `lo <= top_bin < hi`, so every reaching
        # band has `hi == top_bin`). The tie therefore has to break on `f_lo`, and the
        # narrowest bracket — the highest `f_lo` — is the band that most specifically
        # contains the bin. Breaking on `f_hi` alone was undecidable: it tied every time,
        # so `max` and `min` were indistinguishable and the choice was really "whichever
        # comes first in the sequence".
        reaching = [i for i, (_n, lo, hi) in enumerate(bands) if lo <= top_bin <= hi]
        if reaching:
            closer = max(reaching, key=lambda i: (bands[i][2], bands[i][1]))

    powers = np.empty(len(bands), dtype=np.float64)
    for i, (_name, f_lo, f_hi) in enumerate(bands):
        in_band = (freqs >= f_lo) & (freqs < f_hi)
        if i == closer:
            in_band |= freqs == top_bin
        in_band &= non_dc
        powers[i] = float(mean_psd[in_band].sum())
    total = float(mean_psd[non_dc].sum())
    return powers, total


def window_band_powers(
    window: Window,
    bands: Sequence[tuple[str, float, float]] = DEFAULT_BANDS,
) -> npt.NDArray[np.float64]:
    """Absolute per-band power for one window (§6.9.6, reported alongside the shares)."""
    return _window_spectrum(window, bands)[0]


def window_band_shares(
    window: Window,
    bands: Sequence[tuple[str, float, float]] = DEFAULT_BANDS,
) -> npt.NDArray[np.float64]:
    """Per-band **share** of the window's total non-DC power — §6.9.6's reported quantity.

    A share rather than an absolute power because absolute band power is proportional to
    each egg's within-window coverage: ``z_score`` imputes missing cells to 0, so a
    partially-covered egg contributes a genuinely lower-variance series. Measured ratios
    were [0.802, 0.783, 0.802] at coverage 0.80 and [0.500, 0.493, 0.501] at 0.50, and §4.5
    matches coverage only to ±0.10 — at an imbalance of 0.08, *inside* that allowance, all
    three band CIs excluded zero on identical physics.

    §4.5's tolerance is justified by "coverage costs precision, not scale", which rests on
    the §5.1 network average holding each second's variance at ≈ 1 however few eggs report.
    This statistic does not use the network average, so it never had that guarantee. A ratio
    is coverage-invariant to first order and answers §6.9.6's stated purpose — *localisation*
    in frequency — directly, which an absolute power does not. Amendment 2026-09-02.

    Returns all-``nan`` when the window carries no non-DC power at all (a constant series),
    since no share is defined there.
    """
    powers, total = _window_spectrum(window, bands)
    if total <= 0.0:
        return np.full(len(bands), np.nan, dtype=np.float64)
    return powers / total


def _difference_ci(
    event_vals: npt.NDArray[np.float64],
    baseline_vals: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> tuple[float | None, float | None]:
    """Percentile 95% CI for an event-minus-baseline mean, over whatever the caller passes.

    Generic in its inputs, so nothing here is specific to a band quantity. Its one caller
    passes **shares** since amendment 2026-09-02, and `share_ci95_low`/`high` are what §6.9.6
    reports. This said "mean band power" until 2026-09-07 — naming the quantity the amendment
    demoted, precisely because absolute power is not comparable across windows of differing
    coverage or length.
    """
    n_e = event_vals.shape[0]
    n_b = baseline_vals.shape[0]
    if n_e < 2 or n_b < 2:
        return None, None
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        e = event_vals[rng.integers(0, n_e, size=n_e)]
        bl = baseline_vals[rng.integers(0, n_b, size=n_b)]
        diffs[b] = float(e.mean() - bl.mean())
    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def _band_seeds(base_seed: int, n: int) -> list[int]:
    """Derive ``n`` per-band streams from ``base_seed``, namespaced to this module.

    Namespaced because a bare ``base_seed + i`` is only distinct *within* a module: §6.9.5
    derives its per-stratum seeds the same way from the same default, and the two overlapped
    exactly. Spawning from a SeedSequence keyed on the module name removes the shared prefix,
    so the two exploratory tests' CIs are independent by construction rather than by the two
    offset tables happening not to meet.
    """
    root = np.random.SeedSequence([base_seed, *(ord(c) for c in "spectral_band")])
    return [int(child.generate_state(1, dtype=np.uint64)[0]) for child in root.spawn(n)]


def run_spectral_band_analysis(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Window],
    *,
    bands: Sequence[tuple[str, float, float]] = DEFAULT_BANDS,
    n_boot: int = 2000,
    seed: int | None = None,
) -> SpectralBandResult:
    """Run the §6.9.6 descriptive observable-band spectral comparison.

    Parameters
    ----------
    event_windows, baseline_windows
        Event and matched-baseline windows; each must be ≥ 4 seconds.
    bands
        Sub-band partition (reported); default :data:`DEFAULT_BANDS`.
    n_boot
        Bootstrap resamples for each band's difference CI.
    seed
        Base seed; ``None`` derives from :data:`gcpsig.config.RNG_SEED`.
    """
    if not event_windows or not baseline_windows:
        raise ValueError("need at least one event and one baseline window")

    base_seed = int(RNG_SEED if seed is None else seed)

    def _spectra(
        ws: Sequence[Window], arm: str
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        pairs = [_window_spectrum(w, bands) for w in ws]
        powers = np.array([p for p, _t in pairs], dtype=np.float64)
        totals = np.array([t for _p, t in pairs], dtype=np.float64)

        # A window with no non-DC power has no share — `window_band_shares` says so and
        # returns all-nan, which is honest per window and catastrophic in aggregate: the
        # means below are plain `.mean()`, so ONE such window turns every reported number on
        # BOTH arms into nan, and `share_ci95_low`/`high` come back nan rather than None
        # despite being typed `float | None`. Measured 2026-09-07: one degenerate window in
        # a ten-window event arm NaN'd all three bands, with no error and nothing on the
        # result recording it.
        #
        # It is reachable from `build_window`: a span in which one egg delivered a single
        # trial at exactly the theoretical mean gives a z-series that is identically zero.
        # Refusing rather than dropping it, for the reason `_window_spectrum` already
        # refuses a window with no active egg — a degenerate window is an absence, and
        # silently excluding it would change the sample size behind a reported quantity
        # without recording that it changed.
        degenerate = [i for i, t in enumerate(totals) if not t > 0.0]
        if degenerate:
            raise ValueError(
                f"{arm} window(s) {degenerate} carry no power outside DC, so no band share "
                "is defined for them. Their z-score series are constant — an absence of "
                "signal, not a measurement of one. Exclude them deliberately (and report "
                "the exclusion) rather than letting them propagate: a single such window "
                "makes every band's mean and CI nan on both arms."
            )
        shares = powers / totals[:, None]
        return powers, shares

    # Per-band streams, spawned rather than offset. `base_seed + i` collided with
    # §6.9.5's `base_seed + d`: at the default seed, spectral band 0 and day-of-week
    # stratum 0 both called `default_rng(RNG_SEED)` and drew the identical index stream, so
    # two exploratory tests reported side by side had bootstrap CIs correlated by
    # construction — with nothing in either module saying so. All three of this module's
    # band seeds collided with the first three of §6.9.5's. Found 2026-09-02.
    #
    # `SeedSequence.spawn` is the project's established derivation (`_child_seeds` in
    # timing_archive and network/phase5, and five §9 runners); keying it on this module's
    # name makes a cross-module collision impossible rather than merely unlikely.
    band_seeds = _band_seeds(base_seed, len(bands))

    event_powers, event_shares = _spectra(event_windows, "event")
    baseline_powers, baseline_shares = _spectra(baseline_windows, "baseline")

    comparisons: list[BandComparison] = []
    for i, (name, f_lo, f_hi) in enumerate(bands):
        ev_s, bl_s = event_shares[:, i], baseline_shares[:, i]
        ev_share, bl_share = float(ev_s.mean()), float(bl_s.mean())
        # The CI is on the share, because the share is the reported comparison.
        lo, hi = _difference_ci(ev_s, bl_s, n_boot=n_boot, seed=band_seeds[i])
        ev_p = float(event_powers[:, i].mean())
        bl_p = float(baseline_powers[:, i].mean())
        comparisons.append(
            BandComparison(
                name=name,
                f_low=float(f_lo),
                f_high=float(f_hi),
                event_mean_share=ev_share,
                baseline_mean_share=bl_share,
                share_difference=ev_share - bl_share,
                share_ci95_low=lo,
                share_ci95_high=hi,
                event_mean_power=ev_p,
                baseline_mean_power=bl_p,
                power_difference=ev_p - bl_p,
            )
        )

    config_echo: dict[str, Any] = {
        "bands": [[name, float(lo), float(hi)] for name, lo, hi in bands],
        "n_boot": int(n_boot),
        "seed": base_seed,
        "exploratory": EXPLORATORY,
        # Derived, never re-typed: this echoed a hand-copied ``0.5`` that no test read,
        # so it could disagree with the Nyquist the band integration actually used.
        "nyquist_hz": 0.5 * SAMPLING_HZ,
        # §6.9.6 amendment 2026-09-02: the reported per-band quantity.
        "reported_quantity": "band_share",
    }
    return SpectralBandResult(
        bands=tuple(comparisons),
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        config_echo=config_echo,
    )
