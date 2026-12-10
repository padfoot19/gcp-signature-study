"""The §5.1 feature at τ_s* = 3 through its exact polynomial form: which map, how close, how fast.

Reproduces ``docs/phase2_diagnostics.md`` 2026-12-10. All synthetic; nothing reads a file.

What it measures
----------------
1. **The map** (``--part map``). The two candidate monomial → feature maps at L = 4, 5, 6 — the
   exact one :mod:`gcpsig.paths.polynomial_feature` derives, and a least-squares fit to
   iisignature on 500 seeded sub-paths, as Phase 4's span is fitted — each against iisignature
   (:func:`gcpsig.paths.features.subpath_expected_signature`) on single sub-paths and on windows:
   binomial networks of 10, 30 and 65 eggs and Gaussian series, at T ∈ {60, 300, 900, 901, 3600},
   with every second reported, with null cells, and with outages (a Gaussian outage's seconds
   hold ``NaN``, which the mask must keep out).
2. **The truth** (``--part truth``). For a few windows a depth, the feature computed in exact
   rational arithmetic from the float steps, against which iisignature and the polynomial form
   are each measured.
3. **The cost** (``--part timing``). Seconds a 900-s tile on one core, through iisignature one
   sub-path a call (production's path on 2026-12-10), iisignature one call a tile, and the
   polynomial form a tile at a time and batched.

Run it on one core (``OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 taskset -c 2``);
the record states the cores it was allowed and the thread variables it saw.

Usage::

    uv run python scripts/study1_polynomial_feature_measurement.py [--part map|truth|timing]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Any, Final

import iisignature
import numpy as np
import numpy.typing as npt

from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.polynomial_feature import (
    TAU,
    _exact_rational_map,
    _monomial_means,
    monomial_exponents,
    polynomial_feature,
    polynomial_features,
    polynomial_map,
)
from gcpsig.paths.signature import _level_offsets
from gcpsig.paths.transforms import network_average, z_score

F64 = npt.NDArray[np.float64]
B = npt.NDArray[np.bool_]

#: The measurement's own seed, fixed before any replicate (CLAUDE.md, the dated-measurement
#: exception to RNG_SEED).
SEED: Final[int] = 2026121001
DEPTHS: Final[tuple[int, ...]] = (4, 5, 6)
LAWS: Final[tuple[str, ...]] = ("binomial-10", "binomial-30", "binomial-65", "gaussian", "wide")
MISSING: Final[tuple[str, ...]] = ("none", "cells", "outage")
SECONDS: Final[tuple[int, ...]] = (60, 300, 900, 901, 3600)
WINDOWS_PER_CELL: Final[int] = 12
SUBPATHS: Final[int] = 20_000
OUT: Final[Path] = Path("results/polynomial_feature_2026-12-10")


# ---------------------------------------------------------------------------
# Draws
# ---------------------------------------------------------------------------


def draw_window(law: str, missing: str, n_seconds: int, rng: np.random.Generator) -> tuple[F64, B]:
    """One window's network series and its reported flags.

    Binomial laws go through production's z-score and network average with the valid mask, so a
    second whose every egg is null carries ``0.0`` and is unreported. A Gaussian or wide (Student
    t, 3 degrees of freedom, times 3) series' outage seconds carry ``NaN``.
    """
    outage = np.zeros(n_seconds, dtype=bool)
    if missing == "outage":
        for _ in range(int(rng.integers(1, 4))):
            start = int(rng.integers(0, n_seconds))
            outage[start : start + int(rng.integers(1, 31))] = True
    if law.startswith("binomial-"):
        n_eggs = int(law.split("-")[1])
        trials = rng.binomial(200, 0.5, size=(n_seconds, n_eggs)).astype(np.float64)
        if missing in ("cells", "outage"):
            p = 0.1 if missing == "cells" else 0.02
            trials[rng.random(trials.shape) < p] = np.nan
        trials[outage] = np.nan
        valid = ~np.isnan(trials)
        return network_average(z_score(trials), valid), np.asarray(valid.any(axis=1))
    if law == "gaussian":
        net = rng.standard_normal(n_seconds)
    elif law == "wide":
        net = 3.0 * rng.standard_t(3, size=n_seconds)
    else:
        raise ValueError(f"unknown law {law!r}")
    if missing == "cells":
        # A network series has no cells: a scattered unreported second instead.
        outage |= rng.random(n_seconds) < 0.01
    net[outage] = np.nan
    return net, ~outage


def cells() -> Iterator[tuple[str, str, int]]:
    """Every (law, missing, T) cell of the window sample."""
    for law in LAWS:
        for missing in MISSING:
            for n_seconds in SECONDS:
                yield law, missing, n_seconds


# ---------------------------------------------------------------------------
# The fitted alternative
# ---------------------------------------------------------------------------


def fitted_coef(depth: int) -> F64:
    """Fit the least-squares map at ``depth`` as Phase 4's span is fitted (500 points, its seed)."""
    rng = np.random.default_rng(np.random.SeedSequence([2026091901, 999_999]))
    x = rng.uniform(-1.5, 1.5, size=(500, TAU))
    feats = np.vstack([subpath_expected_signature(r, tau=TAU, depth=depth) for r in x])
    design = np.stack(
        [np.prod(x ** np.asarray(e), axis=1) for e in monomial_exponents(depth)], axis=1
    )
    coef, *_ = np.linalg.lstsq(design, feats, rcond=None)
    return np.asarray(coef, dtype=np.float64)


def features_with(
    coef: F64, net: F64, reported: B | None, depth: int, *, absolute: bool = False
) -> F64:
    """``coef`` applied to the mean monomials of ``net``'s complete sub-paths (one row).

    With ``absolute``, ``|coef|`` applied to the mean monomials of ``|net|``: each coordinate's
    term scale (:meth:`Worst.update`).
    """
    m = net.shape[0] // TAU
    steps = net[None, : m * TAU]
    complete: B = (
        np.ones((1, m), dtype=bool)
        if reported is None
        else np.asarray(reported[None, : m * TAU].reshape(1, m, TAU).all(axis=2))
    )
    if absolute:
        steps, coef = np.abs(steps), np.abs(coef)
    out: F64 = (_monomial_means(steps, complete, depth) @ coef)[0]
    return out


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------


@dataclass
class Worst:
    """Running maxima of the differences of a candidate from a reference."""

    absolute: float = 0.0
    relative: float = 0.0
    relative_at_reference: float = float("nan")
    relative_word: int = -1
    level_scale_relative: float = 0.0
    vector_scale_relative: float = 0.0
    term_scale_relative: float = 0.0
    term_scale_word: int = -1
    nonzero_at_zero_term_scale: int = 0
    compared: int = 0
    exact_zero_references: int = 0
    nonzero_at_exact_zero: int = 0

    def update(self, reference: F64, candidate: F64, depth: int, term_scale: F64) -> None:
        """Fold one feature vector's differences in.

        ``term_scale`` is each coordinate's sum of the magnitudes of the terms it is the sum of,
        ``mean|monomials| · |coef|``: the scale its rounding is relative to, however much the
        terms cancel. Zero only on the words no lift reaches, where both forms are exactly zero.
        """
        diff = np.abs(candidate - reference)
        positive = term_scale > 0
        if positive.any():
            term = np.where(positive, diff / np.where(positive, term_scale, 1.0), 0.0)
            j = int(np.argmax(term))
            if term[j] > self.term_scale_relative:
                self.term_scale_relative = float(term[j])
                self.term_scale_word = j
        self.nonzero_at_zero_term_scale += int((diff[~positive] > 0).sum())
        self.compared += reference.size
        self.absolute = max(self.absolute, float(diff.max()))
        zero = reference == 0.0
        self.exact_zero_references += int(zero.sum())
        self.nonzero_at_exact_zero += int((diff[zero] > 0).sum())
        if (~zero).any():
            rel = np.where(zero, 0.0, diff / np.where(zero, 1.0, np.abs(reference)))
            j = int(np.argmax(rel))
            if rel[j] > self.relative:
                self.relative = float(rel[j])
                self.relative_at_reference = float(reference[j])
                self.relative_word = j
        self.vector_scale_relative = max(
            self.vector_scale_relative, float(diff.max() / np.abs(reference).max())
        )
        for start, end in _level_offsets(4, depth):
            scale = float(np.abs(reference[start:end]).max())
            if scale > 0:
                self.level_scale_relative = max(
                    self.level_scale_relative, float(diff[start:end].max()) / scale
                )

    def as_dict(self) -> dict[str, Any]:
        """Return the record's fields."""
        return dict(self.__dict__)


def word_name(index: int, depth: int) -> str:
    """``level:letters`` of a flat signature index (letters 0 τ_lead, 1 S_lead, 2 τ_lag, 3 S_lag)."""
    for level, (start, end) in enumerate(_level_offsets(4, depth), start=1):
        if start <= index < end:
            offset, letters = index - start, []
            for _ in range(level):
                letters.append(str(offset % 4))
                offset //= 4
            return f"{level}:{''.join(reversed(letters))}"
    return "?"


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------


def part_map() -> dict[str, Any]:
    """Measure the exact and fitted maps against iisignature, on sub-paths and windows."""
    out: dict[str, Any] = {}
    for depth in DEPTHS:
        exact = polynomial_map(depth).coef
        fitted = fitted_coef(depth)
        rng = np.random.default_rng(np.random.SeedSequence([SEED, depth]))
        row: dict[str, Any] = {
            "max_abs_exact_minus_fitted_coef": float(np.abs(exact - fitted).max())
        }
        for scope in ("subpaths", "windows"):
            worst = {"exact": Worst(), "fitted": Worst()}
            by_law: dict[str, Worst] = {}
            if scope == "subpaths":
                draws: list[tuple[str, F64, B | None]] = []
                for law in ("uniform", "gaussian", "wide"):
                    for _ in range(SUBPATHS // 3):
                        if law == "uniform":
                            x = rng.uniform(-1.5, 1.5, size=TAU)
                        elif law == "gaussian":
                            x = rng.standard_normal(TAU)
                        else:
                            x = 3.0 * rng.standard_t(3, size=TAU)
                        draws.append((law, x, None))
            else:
                draws = []
                for law, missing, n_seconds in cells():
                    for _ in range(WINDOWS_PER_CELL):
                        series, flags = draw_window(law, missing, n_seconds, rng)
                        if not flags[: (n_seconds // TAU) * TAU].reshape(-1, TAU).all(1).any():
                            continue
                        draws.append((law, series, flags))
            for law, net, reported in draws:
                reference = subpath_expected_signature(net, tau=TAU, depth=depth, reported=reported)
                scale = features_with(exact, net, reported, depth, absolute=True)
                got = polynomial_feature(net, tau=TAU, depth=depth, reported=reported)
                worst["exact"].update(reference, got, depth, scale)
                by_law.setdefault(law, Worst()).update(reference, got, depth, scale)
                worst["fitted"].update(
                    reference, features_with(fitted, net, reported, depth), depth, scale
                )
            row[scope] = {
                "count": len(draws),
                "exact_by_law": {
                    law: {
                        "count": w.compared // reference.size,
                        "absolute": w.absolute,
                        "level_scale_relative": w.level_scale_relative,
                        "term_scale_relative": w.term_scale_relative,
                        "term_scale_word_name": word_name(w.term_scale_word, depth),
                    }
                    for law, w in by_law.items()
                },
            }
            for name, w in worst.items():
                record = w.as_dict()
                record["relative_word_name"] = word_name(w.relative_word, depth)
                record["term_scale_word_name"] = word_name(w.term_scale_word, depth)
                row[scope][name] = record
        out[str(depth)] = row
        print(json.dumps({depth: row}, indent=1), flush=True)
    return out


def _exact_feature(net: F64, reported: B, depth: int) -> list[Fraction]:
    """Return the feature in exact rational arithmetic from the float steps."""
    exps = monomial_exponents(depth)
    m = net.shape[0] // TAU
    sums = [Fraction(0)] * len(exps)
    kept = 0
    for j in range(m):
        if not reported[j * TAU : (j + 1) * TAU].all():
            continue
        kept += 1
        x = [Fraction(float(v)) for v in net[j * TAU : (j + 1) * TAU]]
        powers = [[Fraction(1)] for _ in range(TAU)]
        for v in range(TAU):
            for _ in range(depth):
                powers[v].append(powers[v][-1] * x[v])
        for i, (a, b, c) in enumerate(exps):
            sums[i] += powers[0][a] * powers[1][b] * powers[2][c]
    means = [s / kept for s in sums]
    return [
        sum((means[mono] * value for mono, value in word), Fraction(0))
        for word in _exact_rational_map(depth)
    ]


def part_truth() -> dict[str, Any]:
    """Measure iisignature and the polynomial form, each against the exact rational value."""
    out: dict[str, Any] = {}
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 99]))
    cases = [
        ("binomial-30", "outage", 300),
        ("binomial-65", "cells", 900),
        ("gaussian", "outage", 900),
        ("wide", "none", 300),
    ]
    for depth in DEPTHS:
        worst = {"iisignature": Worst(), "polynomial": Worst()}
        for law, missing, n_seconds in cases:
            net, reported = draw_window(law, missing, n_seconds, rng)
            truth_exact = _exact_feature(net, reported, depth)
            truth = np.array([float(v) for v in truth_exact])
            scale = features_with(polynomial_map(depth).coef, net, reported, depth, absolute=True)
            worst["iisignature"].update(
                truth,
                subpath_expected_signature(net, tau=TAU, depth=depth, reported=reported),
                depth,
                scale,
            )
            worst["polynomial"].update(
                truth,
                polynomial_feature(net, tau=TAU, depth=depth, reported=reported),
                depth,
                scale,
            )
        out[str(depth)] = {name: w.as_dict() for name, w in worst.items()}
        out[str(depth)]["worst_wide_subpaths"] = _attribute_worst_subpaths(depth, rng)
        print(json.dumps({depth: out[str(depth)]}, indent=1), flush=True)
    return out


def _attribute_worst_subpaths(depth: int, rng: np.random.Generator) -> dict[str, Any]:
    """Which form is off where the two disagree most: the worst wide-law sub-paths, against truth.

    Draws 3,000 sub-paths of the wide law, keeps the 40 on which iisignature and the polynomial
    form disagree most (term scale), and measures each form against the exact rational value.
    """
    coef = polynomial_map(depth).coef
    flags = np.ones(TAU, dtype=bool)
    scored: list[tuple[float, F64]] = []
    for _ in range(3000):
        x = 3.0 * rng.standard_t(3, size=TAU)
        reference = subpath_expected_signature(x, tau=TAU, depth=depth)
        got = polynomial_feature(x, tau=TAU, depth=depth)
        scale = features_with(coef, x, None, depth, absolute=True)
        positive = scale > 0
        scored.append((float((np.abs(got - reference)[positive] / scale[positive]).max()), x))
    scored.sort(key=lambda item: item[0], reverse=True)
    worst = {"iisignature": Worst(), "polynomial": Worst()}
    for _, x in scored[:40]:
        truth = np.array([float(v) for v in _exact_feature(x, flags, depth)])
        scale = features_with(coef, x, None, depth, absolute=True)
        worst["iisignature"].update(
            truth, subpath_expected_signature(x, tau=TAU, depth=depth), depth, scale
        )
        worst["polynomial"].update(truth, polynomial_feature(x, tau=TAU, depth=depth), depth, scale)
    return {
        "drawn": 3000,
        "kept": 40,
        "largest_disagreement_term_scale": scored[0][0],
        "fortieth_disagreement_term_scale": scored[39][0],
        **{name: w.as_dict() for name, w in worst.items()},
    }


def _lifted(net: F64, reported: B) -> F64:
    """Every complete sub-path's §5.1 lift, ``(kept, 7, 4)``: one iisignature call's input."""
    m = net.shape[0] // TAU
    steps = net[: m * TAU].reshape(m, TAU)[reported[: m * TAU].reshape(m, TAU).all(axis=1)]
    level = np.concatenate([np.zeros((steps.shape[0], 1)), np.cumsum(steps, axis=1)], axis=1)
    time_axis = np.broadcast_to(np.arange(TAU + 1) / float(TAU), level.shape)
    path = np.stack([time_axis, level], axis=2)
    out = np.empty((steps.shape[0], 2 * TAU + 1, 4))
    out[:, 0::2, :2] = path
    out[:, 0::2, 2:] = path
    out[:, 1::2, :2] = path[:, 1:]
    out[:, 1::2, 2:] = path[:, :-1]
    return out


def _iisignature_per_call(nets: F64, reps: B, depth: int) -> list[F64]:
    """Each tile through production's path on 2026-12-10, one iisignature call a sub-path."""
    return [
        subpath_expected_signature(net, tau=TAU, depth=depth, reported=flags)
        for net, flags in zip(nets, reps, strict=True)
    ]


def _iisignature_a_tile(nets: F64, reps: B, depth: int) -> list[F64]:
    """Each tile through one iisignature call over its complete sub-paths' lifts."""
    return [
        np.asarray(iisignature.sig(_lifted(net, flags), depth), dtype=np.float64).mean(axis=0)
        for net, flags in zip(nets, reps, strict=True)
    ]


def _polynomial_a_tile(nets: F64, reps: B, depth: int) -> list[F64]:
    """Each tile through the polynomial form, one call a tile."""
    return [
        polynomial_feature(net, tau=TAU, depth=depth, reported=flags)
        for net, flags in zip(nets, reps, strict=True)
    ]


def _draw_tiles(rng: np.random.Generator, count: int) -> list[tuple[F64, B]]:
    """``count`` 900-s tiles of a 65-egg binomial network, drawn and averaged."""
    return [draw_window("binomial-65", "none", 900, rng) for _ in range(count)]


def _seconds_each(fn: Callable[[], object], count: int, repeats: int = 7) -> float:
    """Best of ``repeats`` timings of ``fn``, divided by the ``count`` tiles one call reads."""
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best / count


def part_timing() -> dict[str, Any]:
    """Seconds a 900-s tile, one core, at each depth."""
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 7]))
    n_tiles, batch = 40, 512
    tiles = [draw_window("binomial-65", "none", 900, rng) for _ in range(batch)]
    nets = np.stack([t[0] for t in tiles])
    reps = np.stack([t[1] for t in tiles])
    out: dict[str, Any] = {
        "draw_binomial_65_eggs_and_network_average": _seconds_each(
            partial(_draw_tiles, rng, n_tiles), n_tiles
        )
    }
    for depth in DEPTHS:
        polynomial_map(depth)
        # The batched iisignature call agrees with the per-call path (a check, not a timing).
        lifted = _lifted(nets[0], reps[0])
        batched = np.asarray(iisignature.sig(lifted, depth)).mean(axis=0)
        per_call = subpath_expected_signature(nets[0], tau=TAU, depth=depth, reported=reps[0])
        assert np.abs(batched - per_call).max() <= 1e-12 * np.abs(per_call).max()
        out[str(depth)] = {
            "iisignature_per_subpath_call": _seconds_each(
                partial(_iisignature_per_call, nets[:n_tiles], reps[:n_tiles], depth),
                n_tiles,
                repeats=5,
            ),
            "iisignature_one_call_a_tile": _seconds_each(
                partial(_iisignature_a_tile, nets[:n_tiles], reps[:n_tiles], depth), n_tiles
            ),
            "polynomial_one_tile_a_call": _seconds_each(
                partial(_polynomial_a_tile, nets[:n_tiles], reps[:n_tiles], depth), n_tiles
            ),
            "polynomial_batched_512_tiles": _seconds_each(
                partial(polynomial_features, nets, tau=TAU, depth=depth, reported=reps), batch
            ),
        }
        print(json.dumps({depth: out[str(depth)]}, indent=1), flush=True)
    return out


def main() -> None:
    """Run the parts asked for and write the JSON record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--part", choices=("map", "truth", "timing"), action="append")
    args = parser.parse_args()
    parts: list[str] = args.part or ["map", "truth", "timing"]
    record: dict[str, Any] = {
        "seed": SEED,
        "machine": platform.processor() or platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "iisignature": iisignature.version(),
        "threads_env": {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        },
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
    }
    runners = {"map": part_map, "truth": part_truth, "timing": part_timing}
    for part in parts:
        record[part] = runners[part]()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"measurement_{'_'.join(parts)}.json"
    path.write_text(json.dumps(record, indent=1, sort_keys=True))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
