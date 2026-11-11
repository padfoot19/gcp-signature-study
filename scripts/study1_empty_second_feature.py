"""What a second no egg reports does to the §5.1 feature, read as a zero and left out.

§4.5 says a window's coverage "costs precision, not scale": the network average divides by the
count of eggs that reported, so a second with few eggs keeps unit variance. That holds for cells
missing here and there. It fails for a second in which no egg reports, which is what a network
outage is: the series carries 0.0 there, and read as an increment the zero shrinks the second
moment of every sub-path holding it. The ``supervised/`` review (chunk 1, seams, S1) found a null
Test A rejecting whenever one arm of the contrast held such seconds and the other did not, inside
§4.5's ±0.10 coverage tolerance.

Amendment 2026-11-11 (fourth entry) makes the feature the mean over the sub-paths with a reporting
egg in every second. This script records both constructions on the same draws:

``old``
    ``subpath_expected_signature(window.network_z_series())``: every sub-path, unreported seconds
    read as zero increments. The feature until the amendment.
``new``
    ``window_feature(window)``: the complete sub-paths only. The feature since.

**Part A, Test A under the null.** Each replicate draws 40 event and 80 baseline windows of
Binomial(200, 1/2) trials, 20 eggs, T = 900 s, with nothing planted. An arm then removes 8% of a
window's data in one of three shapes:

``cells``
    8% of the (second, egg) cells, at random. No second is left empty.
``block``
    72 consecutive seconds of every egg, at a random start: one outage.
``scattered``
    72 single seconds of every egg, at random.

and applies it to the baselines, the events, or both (cells: the baselines only). The same draws
serve every arm, so two arms differ by their missing data alone. Test A runs at L = 5 on each
sub-path scale (3 s, 15 s), each kernel (linear, RBF) and c in {0.5, 1.0}, B = 200. The read is
the share of replicates with p < 0.05, against the nominal 0.05.

**Part B, the level-2 scale against coverage.** Amendment 2026-08-25 measured the feature's
level-2 energy against full coverage at 1.05, 1.01, 1.01 and 0.61 for coverage 0.80, 0.50, 0.20 and
0.05, and §4.5 quotes it. Its script is not in the repository. This part measures the same
quantity under a stated model: 30 eggs, cells missing independently, 200 windows a cell, the
squared norm of the mean level-2 coordinates on the two path channels.

The seed is this measurement's own (``CLAUDE.md``, the dated-measurement exception), fixed here
before any replicate.

Usage::

    python scripts/study1_empty_second_feature.py [--replicates 400] [--workers 10]

References
----------
- ``docs/phase3_diagnostics.md`` 2026-11-11 (the result).
- ``docs/amendments.md`` 2026-11-11 (fourth entry); 2026-08-25 (the coverage criterion).
- ``docs/pre_registration.md`` §4.2, §4.5, §5.1.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from itertools import product

import numpy as np
import numpy.typing as npt

from gcpsig.paths.features import (
    N_CHANNELS,
    PATH_CHANNELS,
    NoCompleteSubpathError,
    complete_subpaths,
    subpath_expected_signature,
    window_feature,
)
from gcpsig.paths.window import Window
from gcpsig.supervised.test_a import run_test_a_on_features

SEED = 20_261_111
T = 900
N_EGGS = 20
DEPTH = 5
N_EVENTS = 40
N_BASELINES = 80
B = 200
FRACTION = 0.08
TAUS = (3, 15)
KERNELS = ("linear", "rbf")
C_PHI = (0.5, 1.0)
ALPHA = 0.05

#: (name, shape of the events' missing data, shape of the baselines'). ``None`` is complete.
ARMS: tuple[tuple[str, str | None, str | None], ...] = (
    ("complete", None, None),
    ("cells in baselines", None, "cells"),
    ("block in baselines", None, "block"),
    ("scattered in baselines", None, "scattered"),
    ("block in events", "block", None),
    ("block in both", "block", "block"),
    ("scattered in events", "scattered", None),
    ("scattered in both", "scattered", "scattered"),
)

#: Part B.
B_EGGS = 30
B_WINDOWS = 200
B_COVERAGE = (1.0, 0.80, 0.50, 0.20, 0.05)

_T0 = datetime(2020, 1, 1, tzinfo=timezone.utc)
_REASON = "study1_empty_second_feature: a Type-I rate, read from replicates and not from one p"

Array = npt.NDArray[np.float64]


def _window(trial_sums: npt.NDArray[np.float32], valid: npt.NDArray[np.bool_]) -> Window:
    x = trial_sums.copy()
    x[~valid] = np.nan
    return Window(
        t_start=_T0,
        duration_seconds=int(x.shape[0]),
        egg_ids=tuple(range(1, x.shape[1] + 1)),
        trial_sums=x,
        valid_mask=valid,
    )


def _mask(rng: np.random.Generator, shape: str | None) -> npt.NDArray[np.bool_]:
    """Return one window's validity mask under ``shape``; every shape removes 8% of the cells."""
    valid = np.ones((T, N_EGGS), dtype=bool)
    k = round(FRACTION * T)
    if shape == "cells":
        valid.flat[rng.choice(T * N_EGGS, size=k * N_EGGS, replace=False)] = False
    elif shape == "block":
        start = int(rng.integers(0, T - k + 1))
        valid[start : start + k, :] = False
    elif shape == "scattered":
        valid[rng.choice(T, size=k, replace=False), :] = False
    elif shape is not None:
        raise ValueError(f"unknown shape {shape!r}")
    return valid


def _features(windows: list[Window], tau: int, construction: str) -> Array:
    if construction == "new":
        return np.vstack([window_feature(w, tau=tau, depth=DEPTH) for w in windows])
    return np.vstack(
        [subpath_expected_signature(w.network_z_series(), tau=tau, depth=DEPTH) for w in windows]
    )


def replicate(index: int) -> dict[tuple[str, str, int, str, float], float]:
    """Run one replicate; return Test A's p for every (arm, construction, tau, kernel, c)."""
    rng = np.random.default_rng(np.random.SeedSequence(SEED, spawn_key=(0, index)))
    draws = {
        "events": rng.binomial(200, 0.5, size=(N_EVENTS, T, N_EGGS)).astype(np.float32),
        "baselines": rng.binomial(200, 0.5, size=(N_BASELINES, T, N_EGGS)).astype(np.float32),
    }
    # One mask per (role, shape, window), shared by every arm that uses that shape on that role.
    windows: dict[tuple[str, str | None], list[Window]] = {}
    for role, shape in product(draws, (None, "cells", "block", "scattered")):
        windows[role, shape] = [_window(x, _mask(rng, shape)) for x in draws[role]]
    test_seed = int(rng.integers(2**31))

    cache: dict[tuple[str, str | None, int, str], Array] = {}

    def features(role: str, shape: str | None, tau: int, construction: str) -> Array:
        # With no second empty the two constructions are one; compute it once and say so.
        empty = shape in ("block", "scattered")
        key = (role, shape, tau, construction if empty else "new")
        if key not in cache:
            cache[key] = _features(windows[role, shape], tau, key[3])
            if not empty:
                old = _features(windows[role, shape][:2], tau, "old")
                assert np.array_equal(old, cache[key][:2]), (
                    "constructions differ with no empty second"
                )
        return cache[key]

    out: dict[tuple[str, str, int, str, float], float] = {}
    for (arm, ev_shape, bl_shape), construction, tau in product(ARMS, ("old", "new"), TAUS):
        x = features("events", ev_shape, tau, construction)
        y = features("baselines", bl_shape, tau, construction)
        for kernel, c in product(KERNELS, C_PHI):
            result = run_test_a_on_features(
                x,
                y,
                depth=DEPTH,
                T_seconds=T,
                c_phi=c,
                kernel=kernel,  # type: ignore[arg-type]
                B=B,
                seed=test_seed,
                exploratory_reason=_REASON,
            )
            out[arm, construction, tau, kernel, c] = float(result.p_value)
    return out


def part_a(replicates: int, workers: int) -> None:
    """Print the null rejection rate of every cell."""
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(replicate, range(replicates), chunksize=1))
    se = float(np.sqrt(ALPHA * (1 - ALPHA) / replicates))
    print(
        f"Part A. seed {SEED}, {replicates} replicates, {N_EVENTS} events against "
        f"{N_BASELINES} baselines, {N_EGGS} eggs, T {T}, L {DEPTH}, B {B}, "
        f"{FRACTION:.0%} of each affected window missing"
    )
    print(f"share of replicates with p < {ALPHA}; nominal {ALPHA}, standard error {se:.3f}\n")
    for kernel, c in product(KERNELS, C_PHI):
        print(f"kernel {kernel}, c {c}")
        print(
            f"  {'arm':26}" + "".join(f"{f'{k} tau={t}':>12}" for t in TAUS for k in ("old", "new"))
        )
        for arm, _ev, _bl in ARMS:
            cells = []
            for tau, construction in product(TAUS, ("old", "new")):
                p = np.array([r[arm, construction, tau, kernel, c] for r in results])
                cells.append(f"{float((p < ALPHA).mean()):>12.3f}")
            print(f"  {arm:26}" + "".join(cells))
        print()


def part_b() -> None:
    """Print the level-2 scale of both constructions against coverage."""
    rng = np.random.default_rng(np.random.SeedSequence(SEED, spawn_key=(1,)))
    # Level 2 follows the 4 level-1 coordinates; word (i, j) sits at 4 + 4 i + j.
    level_2 = [N_CHANNELS + N_CHANNELS * i + j for i in PATH_CHANNELS for j in PATH_CHANNELS]
    print(
        f"Part B. seed {SEED}, {B_EGGS} eggs, T {T}, tau 3, L {DEPTH}, {B_WINDOWS} windows a cell; "
        "level-2 energy on the path channels, relative to full coverage"
    )
    print(
        f"{'coverage':>9}{'empty seconds':>15}{'complete sub-paths':>20}"
        f"{'old':>8}{'new':>8}{'no feature':>12}"
    )
    reference: dict[str, float] = {}
    for coverage in B_COVERAGE:
        sums: dict[str, Array] = {"old": np.zeros(len(level_2)), "new": np.zeros(len(level_2))}
        n_new = 0
        empty_share, complete_share = [], []
        for _ in range(B_WINDOWS):
            x = rng.binomial(200, 0.5, size=(T, B_EGGS)).astype(np.float32)
            valid = rng.random((T, B_EGGS)) < coverage
            # Keep every egg active, as §4.5's cell definition counts it.
            valid[0, ~valid.any(axis=0)] = True
            w = _window(x, valid)
            reported = w.reported_seconds()
            empty_share.append(1.0 - float(reported.mean()))
            complete_share.append(float(complete_subpaths(reported, tau=3).mean()))
            sums["old"] += subpath_expected_signature(w.network_z_series(), tau=3, depth=DEPTH)[
                level_2
            ]
            try:
                sums["new"] += window_feature(w, tau=3, depth=DEPTH)[level_2]
                n_new += 1
            except NoCompleteSubpathError:
                pass
        energy = {
            "old": float(np.sum((sums["old"] / B_WINDOWS) ** 2)),
            "new": float(np.sum((sums["new"] / n_new) ** 2)),
        }
        if coverage == 1.0:
            reference = energy
        print(
            f"{coverage:>9.2f}{np.mean(empty_share):>15.3f}{np.mean(complete_share):>20.3f}"
            f"{energy['old'] / reference['old']:>8.2f}{energy['new'] / reference['new']:>8.2f}"
            f"{B_WINDOWS - n_new:>12}"
        )


def main() -> None:
    """Run both parts and print their tables."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--replicates", type=int, default=400)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    part_a(args.replicates, args.workers)
    part_b()


if __name__ == "__main__":
    main()
