r"""Stage 2b of the registered-period rule, read again after its lines: pointers, not measurements.

**Why.** Stage 2b gave a positive verdict on 0.7125 of effects spread over the registered periods
against a line of 0.80, and lost 24 window sets against 20 allowed (``docs/phase3_diagnostics.md``
2026-11-22). On 2026-11-23 the owner asked what else could raise the rule's power. Everything here
was computed that day to answer, after the lines were read: each reading was chosen knowing the
result, so none is a measurement a decision may rest on. They point at one, the parity reading
(``scripts/study1_parity_rule.py``), which is measured on fresh sets.

**Four steps.**

- ``readings``: stage 2b's records classified under other readings of the tree's conjuncts, on
  the same draws. Test D reading the carrying rule's own p, no doubling; the period rule skipping
  duration ×0.75, or both duration perturbations; no Test D; no floor on the period reading; Test
  C not doubled; and the two rules weighted unequally in the combination. A set whose reading
  needs a Test D value the records do not hold is counted apart.
- ``levels``: from the same records, each rule's statistic level by level at c = 0.5. The mean
  under the effect over the null cell's SD (the *deflection*), each level's share of the sum's
  null variance, and the rejection rate of other weightings of the levels, read against the null
  cell's own quantiles over its 2,000 sets (not each set's permutation null).
- ``halves``: the same two quantities for the sign-keeping and sign-flipping halves of the
  feature, which the records do not hold. For the linear MMD² at c the set-level deflection is
  proportional to μᵀWμ / √tr((ΣW)²), μ a window's mean shift and Σ its null covariance; a mask on
  the coordinates changes both, and its ratio to the unmasked value depends on neither the set's
  size nor its weighting. μ and Σ are estimated from windows drawn here by stage 2's generators.
- ``push``: the same calculation for a consistent push of mean network z = Z₀, against the
  correlation at ρ_w: where the registered reading's power for a push sits, which sized the
  parity run's push cells.

**The check on the window-level calculation.** ``levels`` holds nine ratios it can be compared
with: each level alone, and each c of the grid, over the whole statistic at c = 0.5.

Seeds 2026112301 (``halves``) and 2026112302 (``push``), fixed before the windows were drawn.

Usage::

    python scripts/study1_period_tree_pointers.py readings --plan plan_tree.json --records records/
    python scripts/study1_period_tree_pointers.py levels --records records/
    python scripts/study1_period_tree_pointers.py halves [--windows 4000]
    python scripts/study1_period_tree_pointers.py push [--windows 4000]

References
----------
- ``docs/phase3_diagnostics.md`` 2026-11-22 (stage 2b) and 2026-11-23 (these pointers).
- ``scripts/study1_period_tree.py`` (the records, and the classification these readings vary).
- ``docs/pre_registration.md`` §6.4, §7.1, §7.2, §7.6, §9.2.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.acquisition._gcp_format import TRIAL_SIZE, TRIAL_THEORETICAL_VARIANCE
from gcpsig.controls.anchor import GCP_ANCHOR_Z0, rho_window_equivalent
from gcpsig.paths.features import sign_flip_odd_mask
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised import test_d
from gcpsig.supervised.combination import P_CLEAN

F64 = npt.NDArray[np.float64]
Row = Mapping[str, Any]

ALPHA: Final[float] = stage2.ALPHA
C_PHI: Final[float] = stage2.C_PHI
DEPTH: Final[int] = tree.REGISTERED.depth
GRID: Final[tuple[float, ...]] = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
LABELS: Final[tuple[str, ...]] = test_d.ROBUSTNESS_LABELS
RULES: Final[tuple[str, str]] = ("central", "period")
#: The cells a reading is counted on, and the two each rule's levels are read on.
CELLS: Final[tuple[str, ...]] = ("null", "spread_1", "window_1", "hour_1")
EFFECT_CELL: Final[Mapping[str, str]] = {"period": "spread_1", "central": "window_1"}
HALVES_SEED: Final[int] = 2026112301
PUSH_SEED: Final[int] = 2026112302
#: The window-level calculations' size: thirty eggs, §5.3's window, effects at four times the
#: claimed size so a window's mean shift is well estimated and still first order.
N_EGGS: Final[int] = 30
TILE: Final[int] = stage2.TILE
MULTIPLE: Final[float] = 4.0
_CHUNK: Final[int] = 500
#: Stage 2b's set-level deflections of the whole statistic at the claimed total (``levels``).
SET_DEFLECTION: Final[Mapping[str, float]] = {"central": 8.49, "period": 6.62}
#: Every reading ``readings`` counts: its label and what it changes.
READINGS: Final[tuple[tuple[str, Mapping[str, Any]], ...]] = (
    ("as run", {}),
    ("Test D: the carrying rule's own p", {"d_read": "carrier"}),
    (
        "the same, the period rule skipping duration*0.75",
        {"d_read": "carrier", "d_drop": ("duration*0.75",)},
    ),
    (
        "the same, the period rule reading the two shifts only",
        {"d_read": "carrier", "d_drop": ("duration*0.75", "duration*1.25")},
    ),
    ("no Test D", {"d_read": "none"}),
    ("no floor on the period reading", {"floor_scale": 0.0}),
    ("Test C not doubled", {"c_double": False}),
    ("Test D on the carrier, no period floor", {"d_read": "carrier", "floor_scale": 0.0}),
    (
        "no Test D, no period floor, Test C not doubled",
        {"d_read": "none", "floor_scale": 0.0, "c_double": False},
    ),
    *(
        (f"weights central {1 - w:.1f} / period {w:.1f}", {"weights": (round(1 - w, 1), w)})
        for w in (0.6, 0.7, 0.8, 0.9)
    ),
    *(
        (
            f"weights central {1 - w:.1f} / period {w:.1f}, Test D on the carrier",
            {"weights": (round(1 - w, 1), w), "d_read": "carrier"},
        )
        for w in (0.6, 0.7, 0.8, 0.9)
    ),
)


# ---------------------------------------------------------------------------
# The records, under other readings
# ---------------------------------------------------------------------------


def load_cells(records: Path) -> dict[str, list[Row]]:
    """Return stage 2b's rows by cell, in set order."""
    by_cell: dict[str, list[Row]] = {}
    for path in sorted(records.glob("set_*.json")):
        for name, row in json.loads(path.read_text(encoding="utf-8"))["set"]["cells"].items():
            by_cell.setdefault(name, []).append(row)
    return by_cell


def verdict(
    row: Row,
    pools: Mapping[str, Sequence[float]],
    floors: Mapping[str, Mapping[str, float]],
    own: int | None = None,
    *,
    weights: tuple[float, float] = (0.5, 0.5),
    d_read: str = "combined",
    d_drop: Sequence[str] = (),
    floor_scale: float = 1.0,
    c_double: bool = True,
) -> str:
    """Return ``"positive"``, ``"negative"`` or ``"unknown"`` for one set's cell under a reading.

    With no option it is stage 2b's combined reading (``study1_period_tree.classify``): a strong
    rejection or a suggestive confirmation is positive. ``weights`` are the two rules' shares of
    the level in the combination (central, period), a rule's p divided by its share; ``d_read``
    is ``"combined"``, ``"carrier"`` (the carrying rule's own p at each perturbation) or
    ``"none"``; ``d_drop`` names perturbations a period-carried rejection does not read;
    ``floor_scale`` multiplies the period Test A floor; ``c_double`` is whether Test C's two
    readings are combined by twice the smaller. ``"unknown"`` is a rejection whose Test D values
    the records do not hold.

    Raises
    ------
    ValueError
        If ``d_read`` is not one of the three, or a weight is not positive.
    """
    if d_read not in ("combined", "carrier", "none"):
        raise ValueError(f"unknown Test D reading {d_read!r}")
    if min(weights) <= 0.0:
        raise ValueError(f"the weights {weights} must be positive")
    scaled = {rule: float(row[rule]["p"]) / w for rule, w in zip(RULES, weights, strict=True)}
    carrier = "central" if scaled["central"] <= scaled["period"] else "period"
    p_a = min(1.0, scaled[carrier])
    if p_a >= ALPHA:
        return "negative"
    rule = row[carrier]
    floor = floors[carrier]["test_a"] * (floor_scale if carrier == "period" else 1.0)
    above = float(rule["statistic"]) > floor
    aucs = {}
    for which in RULES:
        pool = [a for i, a in enumerate(pools[which]) if i != own]
        aucs[which] = tree.auc_p(float(row[which]["test_c_auc"]), pool)
    c_from = min(aucs, key=lambda which: aucs[which])
    p_c = min(1.0, (2.0 if c_double else 1.0) * aucs[c_from])
    clean = (
        (p_a < P_CLEAN and above)
        or (float(rule["test_b_p"]) < P_CLEAN and above)
        or (p_c < P_CLEAN and float(row[c_from]["test_c_auc"]) > floors[c_from]["test_c"])
    )
    if not clean:
        return "negative"
    if d_read == "none":
        return "positive"
    moved = row["test_d"]
    if moved is None:
        return "unknown"
    for label in LABELS:
        if carrier == "period" and label in d_drop:
            continue
        values = moved[label]
        if d_read == "carrier":
            p = values[carrier]
        elif values["period"] is None:
            p = None
        else:
            p = min(1.0, *(float(values[r]) / w for r, w in zip(RULES, weights, strict=True)))
        if p is None:
            return "unknown"
        if p >= ALPHA:
            return "negative"
    return "positive"


def readings_table(by_cell: Mapping[str, Sequence[Row]], floors: Mapping[str, float]) -> list[Any]:
    """Return, for every reading, each cell's positive and unknown counts and the window loss.

    The window loss is the sets of ``window_1`` positive under the central rule alone, as
    registered, and not positive under the reading.
    """
    pools = {rule: [float(r[rule]["test_c_auc"]) for r in by_cell["null"]] for rule in RULES}
    both = {"central": dict(stage2.CENTRAL_FLOORS), "period": dict(floors)}
    alone = [
        stage2.classify(r, pools, floors, reading="central", own=dict.fromkeys(RULES))["verdict"]
        in stage2.POSITIVE
        for r in by_cell["window_1"]
    ]
    table = []
    for label, options in READINGS:
        read = {
            cell: [
                verdict(r, pools, both, i if cell == "null" else None, **options)
                for i, r in enumerate(by_cell[cell])
            ]
            for cell in CELLS
        }
        table.append(
            {
                "reading": label,
                "cells": {
                    cell: {
                        "positive": out.count("positive"),
                        "unknown": out.count("unknown"),
                        "n": len(out),
                    }
                    for cell, out in read.items()
                },
                "window_lost": sum(
                    a and v != "positive" for a, v in zip(alone, read["window_1"], strict=True)
                ),
            }
        )
    return table


def conjuncts(by_cell: Mapping[str, Sequence[Row]], floors: Mapping[str, float]) -> dict[str, Any]:
    """Return where ``spread_1``'s sets sit against each conjunct, as stage 2b ran them."""
    rows = by_cell["spread_1"]
    rejecting = [r for r in rows if r["combined_p"] < ALPHA]
    carried = [r for r in rejecting if r["carrier"] == "period"]
    return {
        "sets": len(rows),
        "period_p_under": {
            str(cut): sum(r["period"]["p"] < cut for r in rows)
            for cut in (ALPHA, ALPHA / 2, P_CLEAN, P_CLEAN / 2)
        },
        "reject_at_the_combination": len(rejecting),
        "period_carried": len(carried),
        "above_the_floor": sum(r["period"]["statistic"] > floors["test_a"] for r in carried),
        "test_d": {
            label: {
                reading: sum(r["test_d"][label][reading] < ALPHA for r in carried)
                for reading in ("combined", "period")
            }
            for label in LABELS
        },
        "test_d_all_four": {
            reading: sum(all(r["test_d"][x][reading] < ALPHA for x in LABELS) for r in carried)
            for reading in ("combined", "period")
        },
    }


# ---------------------------------------------------------------------------
# The statistic, level by level
# ---------------------------------------------------------------------------


def level_statistics(rows: Sequence[Row], rule: str) -> F64:
    """Return a rule's unweighted level statistics, one row a set (the records hold c = 0.5's)."""
    weights = np.asarray([C_PHI ** (2 * n) for n in range(1, DEPTH + 1)])
    recorded = np.asarray([r[rule]["levels"] for r in rows], dtype=np.float64)
    return np.asarray(recorded / weights, dtype=np.float64)


def deflection(null: F64, effect: F64, weights: F64) -> float:
    """Return a weighting's deflection: its mean shift under the effect over its null SD."""
    t0, t1 = null @ weights, effect @ weights
    return float((t1.mean() - t0.mean()) / t0.std())


def rate(null: F64, effect: F64, weights: F64, level: float) -> float:
    """Return a weighting's rejection rate at a level, against the null cell's own quantile."""
    return float(np.mean(effect @ weights > np.quantile(null @ weights, 1.0 - level)))


def levels_table(by_cell: Mapping[str, Sequence[Row]], rule: str) -> dict[str, Any]:
    """Return a rule's per-level deflections and null-variance shares, and other weightings'."""
    null = level_statistics(by_cell["null"], rule)
    effect = level_statistics(by_cell[EFFECT_CELL[rule]], rule)
    at_c = np.asarray([C_PHI ** (2 * n) for n in range(1, DEPTH + 1)])
    variance = (null * at_c).var(axis=0)
    weightings: dict[str, F64] = {
        f"c = {c}": np.asarray([c ** (2 * n) for n in range(1, DEPTH + 1)]) for c in GRID
    }
    for n in range(DEPTH):
        weightings[f"level {n + 1} alone"] = np.eye(DEPTH)[n]
    weightings["levels 2 and 4 at c = 0.5"] = at_c * np.asarray([0.0, 1.0, 0.0, 1.0, 0.0])
    return {
        "effect_cell": EFFECT_CELL[rule],
        "share_of_null_variance": [float(v / variance.sum()) for v in variance],
        "weightings": {
            name: {
                "deflection": deflection(null, effect, w),
                "rate": {str(a): rate(null, effect, w, a) for a in (ALPHA, ALPHA / 2, P_CLEAN)},
            }
            for name, w in weightings.items()
        },
        "recorded_p_under": {
            str(a): float(np.mean([r[rule]["p"] < a for r in by_cell[EFFECT_CELL[rule]]]))
            for a in (ALPHA, ALPHA / 2, P_CLEAN)
        },
    }


# ---------------------------------------------------------------------------
# The window-level calculation
# ---------------------------------------------------------------------------


def draw_features(kind: str, n: int, seed: int, tag: int) -> F64:
    """Return the §5.1 features of ``n`` windows of 900 s, thirty eggs.

    ``kind`` is ``"null"`` (the binomial null), ``"rho"`` (generator (ii) at four times ρ_w) or
    ``"push"`` (every egg's mean raised so the window's mean network z is four times Z₀).

    Raises
    ------
    ValueError
        If the kind is not one of the three.
    """
    geometry = tree.Geometry(m_events=465, n_eggs=N_EGGS)
    out = []
    for first in range(0, n, _CHUNK):
        k = min(_CHUNK, n - first)
        seq = np.random.SeedSequence([seed, tag, first])
        if kind == "null":
            stream = period.null_seconds(TILE * k, N_EGGS, seq)
        elif kind == "rho":
            rho = MULTIPLE * rho_window_equivalent(N_EGGS, float(TILE))
            stream = tree.event_span(np.full(TILE * k, rho), N_EGGS, int(seq.generate_state(1)[0]))
        elif kind == "push":
            shift = MULTIPLE * GCP_ANCHOR_Z0 / math.sqrt(N_EGGS * TILE)
            p = 0.5 + shift * math.sqrt(TRIAL_THEORETICAL_VARIANCE) / TRIAL_SIZE
            draws = np.random.default_rng(seq).binomial(TRIAL_SIZE, p, size=(TILE * k, N_EGGS))
            stream = np.asarray(draws, dtype=np.float32)
        else:
            raise ValueError(f"unknown kind {kind!r}")
        windows = np.ascontiguousarray(stream.reshape(k, TILE, N_EGGS))
        out.append(tree.window_features(windows, geometry, with_triples=False)[0])
    return np.concatenate(out)


def coordinate_levels() -> npt.NDArray[np.int64]:
    """Return each coordinate's level."""
    level = np.zeros(_level_offsets(4, DEPTH)[-1][1], dtype=np.int64)
    for n, (first, end) in enumerate(_level_offsets(4, DEPTH), 1):
        level[first:end] = n
    return level


def signal_and_noise(
    null: F64, effect: F64, mask: npt.NDArray[np.bool_], c: float = C_PHI
) -> tuple[float, float]:
    """Return μᵀWμ and tr((ΣW)²) over the masked coordinates, W the level weights c²ⁿ.

    μ is estimated twice, on the two halves of the windows, and the two estimates multiplied, so
    its noise does not add a square. tr((ΣW)²) is the mean squared weighted inner product of two
    distinct centred null windows.
    """
    weights = np.where(mask, c ** (2.0 * coordinate_levels()), 0.0)
    half = min(null.shape[0], effect.shape[0]) // 2
    first = effect[:half].mean(axis=0) - null[:half].mean(axis=0)
    second = effect[half : 2 * half].mean(axis=0) - null[half : 2 * half].mean(axis=0)
    centred = (null - null.mean(axis=0)) * np.sqrt(weights)
    gram = centred @ centred.T
    np.fill_diagonal(gram, 0.0)
    n = null.shape[0]
    return float(np.sum(weights * first * second)), float(np.sum(gram * gram) / (n * (n - 1)))


def masks() -> dict[str, npt.NDArray[np.bool_]]:
    """Return the coordinate masks the calculation reads: every level, and the two sign halves."""
    level = coordinate_levels()
    odd = sign_flip_odd_mask(depth=DEPTH)
    out: dict[str, npt.NDArray[np.bool_]] = {"whole": np.ones(level.size, dtype=np.bool_)}
    for n in range(1, DEPTH + 1):
        out[f"level {n}"] = level == n
    out["levels 2 and 4"] = (level == 2) | (level == 4)
    out["odd"] = odd
    out["even"] = ~odd
    return out


def halves_table(null: F64, effect: F64) -> dict[str, Any]:
    """Return each mask's share of the signal and of the null variance, and its deflection ratio.

    The shares and the ratio are to the whole statistic at c = 0.5; ``by_c`` holds the ratio of
    the whole and of the even half at each c of the grid.
    """
    everything = masks()
    signal, noise = signal_and_noise(null, effect, everything["whole"])
    whole = signal / math.sqrt(noise)
    table: dict[str, Any] = {"masks": {}, "by_c": {}}
    for name, mask in everything.items():
        s, q = signal_and_noise(null, effect, mask)
        table["masks"][name] = {
            "coordinates": int(mask.sum()),
            "signal_share": s / signal,
            "null_variance_share": q / noise,
            "deflection_ratio": s / math.sqrt(q) / whole,
        }
    for c in GRID:
        table["by_c"][str(c)] = {}
        for name in ("whole", "even"):
            s, q = signal_and_noise(null, effect, everything[name], c)
            table["by_c"][str(c)][name] = s / math.sqrt(q) / whole
    return table


def push_table(null: F64, rho: F64, push: F64) -> dict[str, Any]:
    """Return a push's deflection over a correlation's at one multiple, and what it predicts.

    ``predicted`` is the whole statistic's set-level deflection for a push at each multiple of
    Z₀: stage 2b's deflection for the correlation at the claimed total, times the ratio, times
    the multiple squared.
    """
    everything = masks()
    of_rho, noise = signal_and_noise(null, rho, everything["whole"])
    of_push, _ = signal_and_noise(null, push, everything["whole"])
    ratio = of_push / of_rho
    whole = of_push / math.sqrt(noise)
    table: dict[str, Any] = {"push_over_correlation": ratio, "masks": {}, "predicted": {}}
    for name in ("odd", "even", *(f"level {n}" for n in range(1, DEPTH + 1))):
        s, q = signal_and_noise(null, push, everything[name])
        table["masks"][name] = {
            "signal_share": s / of_push,
            "deflection_ratio": s / math.sqrt(q) / whole,
        }
    for rule, base in SET_DEFLECTION.items():
        table["predicted"][rule] = {
            str(m): base * ratio * m * m for m in (0.3, 0.4, 0.45, 0.5, 0.6, 0.8, 1.0)
        }
    return table


def main() -> int:
    """Run one step and print its table as JSON."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    readings = steps.add_parser("readings")
    readings.add_argument("--plan", type=Path, required=True)
    readings.add_argument("--records", type=Path, required=True)
    levels = steps.add_parser("levels")
    levels.add_argument("--records", type=Path, required=True)
    for name in ("halves", "push"):
        steps.add_parser(name).add_argument("--windows", type=int, default=4_000)
    args = parser.parse_args()

    out: Any
    if args.step == "readings":
        plan = stage2.read_plan(json.loads(args.plan.read_text(encoding="utf-8")))
        by_cell = load_cells(args.records)
        out = {
            "readings": readings_table(by_cell, plan.floors),
            "spread_1": conjuncts(by_cell, plan.floors),
        }
    elif args.step == "levels":
        by_cell = load_cells(args.records)
        out = {rule: levels_table(by_cell, rule) for rule in RULES}
    elif args.step == "halves":
        out = halves_table(
            draw_features("null", args.windows, HALVES_SEED, 1),
            draw_features("rho", args.windows, HALVES_SEED, 2),
        )
    else:
        out = push_table(
            draw_features("null", args.windows, PUSH_SEED, 1),
            draw_features("rho", args.windows, PUSH_SEED, 2),
            draw_features("push", args.windows, PUSH_SEED, 3),
        )
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
