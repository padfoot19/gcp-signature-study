"""Shared fixtures and helpers for the supervised-tests suite.

Two flavours of helper live here:

- :func:`make_paths_from_generator` — produces a list of network paths
  *directly* from a Phase 6 trial-sum generator, bypassing parquet.
  Used by Tests A and B which consume paths.
- :class:`NarrowSignalDayGenerator` — Phase-6-protocol-compatible
  generator that injects a marginal-bias signal in a narrow band of
  per-day seconds, with null elsewhere. Used by Test D's fragility
  test, which needs spatial structure within the day so that
  ``Window.with_start_offset`` can move event windows in and out of
  the signal region.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import TrialSumGenerator
from gcpsig.paths.transforms import (
    lift_to_path,
    network_average,
    z_score,
)


def make_paths_from_generator(
    generator: TrialSumGenerator,
    *,
    n_paths: int,
    n_seconds: int,
    n_eggs: int,
    seed: int,
) -> list[npt.NDArray[np.float64]]:
    """Generate ``n_paths`` independent network paths through the Phase 2 pipeline.

    Each path is the lead-lag-augmented network cumulative sum of an
    independent ``(n_seconds, n_eggs)`` block from ``generator`` —
    byte-identical to what ``Window.network_path()`` would produce
    on a parquet archive that emitted the same generator output for
    the same seed sequence.

    Parameters
    ----------
    generator
        Any ``TrialSumGenerator`` from ``gcpsig.controls.synthetic``.
    n_paths
        Number of independent paths to produce.
    n_seconds
        Window duration in seconds.
    n_eggs
        Number of eggs per window. Synthetic data has no null
        trials, so all eggs are active.
    seed
        Parent seed; per-path child seeds are spawned via
        ``numpy.random.SeedSequence``.

    Returns
    -------
    list[np.ndarray]
        ``n_paths`` paths, each of shape
        ``(2 * n_seconds + 1, 4)`` and dtype ``float64`` —
        the same shape contract as ``Window.network_path`` (the origin
        restart adds one cumulative-sum point, hence two lead-lag rows;
        amendment 2026-08-24).
    """
    parent = np.random.SeedSequence(seed)
    children = parent.spawn(n_paths)
    paths: list[npt.NDArray[np.float64]] = []
    for child in children:
        child_seed = int(child.generate_state(1, dtype=np.uint32)[0])
        trial_sums = generator.generate(n_seconds=n_seconds, n_eggs=n_eggs, seed=child_seed)
        z = z_score(trial_sums)
        valid = np.ones_like(trial_sums, dtype=bool)
        net = network_average(z, valid)
        paths.append(lift_to_path(net, T=float(n_seconds)))
    return paths


PathFactory = Callable[..., list[npt.NDArray[np.float64]]]


@dataclass(frozen=True)
class NarrowSignalDayGenerator:
    """Per-day generator: null everywhere except a narrow signal band.

    Implements the ``TrialSumGenerator`` protocol. For each generation
    call (one per day in :class:`PseudoArchiveEmitter`), produces
    ``Binomial(200, 0.5)`` everywhere except seconds
    ``[signal_start_second, signal_start_second + signal_duration_seconds)``,
    where the rate is shifted to ``0.5 + p_offset``.

    This is a test-only construction. It exists because Test D's
    fragility test needs **spatial structure within the day** so
    that perturbing the event window's start or duration moves the
    window in and out of the signal region. The standard Phase 6
    generators inject signal uniformly, so any window of any time has
    signal — perturbation cannot create a fragile pattern there.

    Parameters
    ----------
    p_offset
        Bernoulli rate offset inside the signal band; ``0`` reduces
        to :class:`gcpsig.controls.synthetic.BinomialNullGenerator`.
    signal_start_second
        Index (within the per-day generation block) at which the
        signal band begins.
    signal_duration_seconds
        Length of the signal band.
    """

    p_offset: float
    signal_start_second: int
    signal_duration_seconds: int

    def __post_init__(self) -> None:
        """Reject parameter combinations that would produce invalid output."""
        if not -0.5 <= self.p_offset <= 0.5:
            raise ValueError(f"p_offset must lie in [-0.5, 0.5]; got {self.p_offset}")
        if self.signal_start_second < 0:
            raise ValueError(f"signal_start_second must be ≥ 0; got {self.signal_start_second}")
        if self.signal_duration_seconds <= 0:
            raise ValueError(
                f"signal_duration_seconds must be positive; got {self.signal_duration_seconds}"
            )

    def generate(
        self,
        n_seconds: int,
        n_eggs: int,
        *,
        seed: int = RNG_SEED,
    ) -> npt.NDArray[np.float32]:
        """Sample one day of trial sums with the narrow signal injected."""
        rng = np.random.default_rng(seed)
        sums = rng.binomial(TRIAL_SIZE, 0.5, size=(n_seconds, n_eggs))
        s = self.signal_start_second
        e = min(s + self.signal_duration_seconds, n_seconds)
        if s < n_seconds and e > s:
            biased = rng.binomial(
                TRIAL_SIZE,
                0.5 + self.p_offset,
                size=(e - s, n_eggs),
            )
            sums[s:e, :] = biased
        return sums.astype(np.float32, copy=False)


def signal_to_noise_per_event(
    *,
    p_offset: float,
    signal_duration_seconds: int,
    window_duration_seconds: int,
    n_eggs: int,
) -> float:
    """Order-of-magnitude S/N at the level-1 cumsum displacement.

    Diagnostic helper used to set Test D's fragility-test parameters.
    Not used by production code.
    """
    sigma_trial = math.sqrt(TRIAL_THEORETICAL_VARIANCE)
    z_bias_per_second = p_offset * TRIAL_SIZE / sigma_trial
    network_bias_per_second = math.sqrt(n_eggs) * z_bias_per_second
    cumsum_signal = network_bias_per_second * signal_duration_seconds
    cumsum_noise = math.sqrt(window_duration_seconds)
    return cumsum_signal / cumsum_noise


#: The reason string every sub-floor call in ``tests/supervised/`` passes to the
#: ``B >= B_PREREG`` guard (``gcpsig.mmd.permutation.require_prereg_permutations``).
#:
#: Defined once, and deliberately *not* hidden behind a fixture or an autouse patch. The
#: guard's design rejects a bare ``allow_small=True`` because it is "cheap to pass and
#: invisible afterwards"; an autouse fixture would be worse still, since it would opt every
#: test out silently and permanently. Naming the constant at each call site keeps the opt-out
#: explicit and greppable while letting the justification be written properly once:
#:
#: these tests exercise the *behaviour* of Tests A/B/D — schema, error paths, level
#: decomposition, perturbation consistency — none of which depends on the permutation count.
#: B is small purely so the suite runs in minutes rather than hours. No test here produces a
#: pre-registered verdict, which is the thing the floor protects.
SUB_FLOOR_TEST = "unit test — behaviour under test does not depend on the permutation count"
