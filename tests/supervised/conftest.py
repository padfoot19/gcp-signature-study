"""Shared fixtures and helpers for the supervised-tests suite.

The Phase 3 entry points (``run_test_a``, ``run_test_b``) consume
already-constructed paths. These helpers turn a Phase 6 trial-sum
generator into a list of network paths via the same pipeline that
``Window.network_path`` applies, without requiring a parquet
archive on disk.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import numpy.typing as npt

from gcpsig.controls.synthetic import TrialSumGenerator
from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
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
        ``(2 * n_seconds - 1, 4)`` and dtype ``float64`` —
        the same shape contract as ``Window.network_path``.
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
        cs = cumulative_sum(net)
        augmented = time_augment(cs, T=float(n_seconds))
        paths.append(lead_lag(augmented))
    return paths


PathFactory = Callable[..., list[npt.NDArray[np.float64]]]
