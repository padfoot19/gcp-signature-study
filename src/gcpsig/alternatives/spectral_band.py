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
    """Egg-averaged periodogram of the z-score series, integrated into ``bands``.

    The periodogram is ``|rfft(z)|² / T`` per active egg (the empirical power
    spectral density), averaged across eggs. DC (frequency 0) is excluded — it
    is the window mean, not a periodicity. Returns one power per band, in order.
    """
    z = z_score(window.trial_sums)  # (T, n_eggs)
    n_seconds = z.shape[0]
    if n_seconds < 4:
        raise ValueError(f"need ≥4 seconds for a periodogram; got {n_seconds}")
    freqs = np.fft.rfftfreq(n_seconds, d=1.0)
    spectrum = np.fft.rfft(z, axis=0)
    psd = (np.abs(spectrum) ** 2) / n_seconds  # (n_freqs, n_eggs)
    mean_psd = psd.mean(axis=1)  # average across eggs

    powers = np.empty(len(bands), dtype=np.float64)
    for i, (_name, f_lo, f_hi) in enumerate(bands):
        in_band = (freqs >= f_lo) & (freqs < f_hi)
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
        "exploratory": True,
        "nyquist_hz": 0.5,
    }
    return SpectralBandResult(
        bands=tuple(comparisons),
        n_event_windows=len(event_windows),
        n_baseline_windows=len(baseline_windows),
        config_echo=config_echo,
    )
