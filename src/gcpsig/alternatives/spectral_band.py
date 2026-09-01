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
    """Per-band event-vs-baseline descriptive comparison (no verdict)."""

    name: str
    f_low: float
    f_high: float
    event_mean_power: float
    baseline_mean_power: float
    difference: float
    difference_ci95_low: float | None
    difference_ci95_high: float | None


@dataclass(frozen=True)
class SpectralBandResult:
    """Descriptive output of :func:`run_spectral_band_analysis` (no verdict/gate)."""

    bands: tuple[BandComparison, ...]
    n_event_windows: int
    n_baseline_windows: int
    config_echo: Mapping[str, Any]


def window_band_powers(
    window: Window,
    bands: Sequence[tuple[str, float, float]] = DEFAULT_BANDS,
) -> npt.NDArray[np.float64]:
    """Periodogram of the z-score series averaged over ACTIVE eggs, integrated into ``bands``.

    The periodogram is ``|rfft(z)|² / T`` per active egg (the empirical power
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
    psd = (np.abs(spectrum) ** 2) / n_seconds  # (n_freqs, n_active)
    mean_psd = psd.mean(axis=1)

    nyquist = float(freqs[-1])
    powers = np.empty(len(bands), dtype=np.float64)
    for i, (_name, f_lo, f_hi) in enumerate(bands):
        in_band = (freqs >= f_lo) & (freqs < f_hi)
        if f_hi >= nyquist:
            # Close the top edge only at Nyquist. No band begins there, so nothing is
            # double-counted and the half-open property holds for every interior edge.
            in_band |= freqs == nyquist
        in_band &= freqs > 0.0  # DC is the window mean, not a periodicity
        powers[i] = float(mean_psd[in_band].sum())
    return powers


def _difference_ci(
    event_vals: npt.NDArray[np.float64],
    baseline_vals: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> tuple[float | None, float | None]:
    """Percentile 95% CI for the event-minus-baseline mean band power."""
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
    event_powers = np.array([window_band_powers(w, bands) for w in event_windows], dtype=np.float64)
    baseline_powers = np.array(
        [window_band_powers(w, bands) for w in baseline_windows], dtype=np.float64
    )

    comparisons: list[BandComparison] = []
    for i, (name, f_lo, f_hi) in enumerate(bands):
        ev = event_powers[:, i]
        bl = baseline_powers[:, i]
        ev_mean = float(ev.mean())
        bl_mean = float(bl.mean())
        lo, hi = _difference_ci(ev, bl, n_boot=n_boot, seed=base_seed + i)
        comparisons.append(
            BandComparison(
                name=name,
                f_low=float(f_lo),
                f_high=float(f_hi),
                event_mean_power=ev_mean,
                baseline_mean_power=bl_mean,
                difference=ev_mean - bl_mean,
                difference_ci95_low=lo,
                difference_ci95_high=hi,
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
    }
    return SpectralBandResult(
        bands=tuple(comparisons),
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        config_echo=config_echo,
    )
