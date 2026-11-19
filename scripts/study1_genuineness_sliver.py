"""§6.8.6's instrumental sliver chosen on integrity, measured at the registered geometry.

The owner decided on 2026-10-30 (the ``controls/`` round, chunk 3, lens 1, K1) that the windows
removed inside the flagged tertile are chosen on the §6.9.4 integrity metrics, not on leverage
on the Test-A statistic, which selects on the outcome. This measures that design before any
binding text moves: 450 event windows against 4,500 baselines, N = 30, T = 900 s, τ_s = 3, L = 5,
c = 0.5, the set-level simulator of §9.2 and the floor it recorded.

``windows`` reads the window-subset rows, 200 replicates:

- **Uniform arms** at ρ*, ρ_w, 1.5ρ_w and 2ρ_w, with a null arm. An integrity sliver is independent
  of a uniform effect, so a random draw of the sliver's windows is its law there. The leverage
  reading it replaces is kept beside it, inside a random third of the windows.
- **Sliver arms**, the effect in the 15 windows the metrics flag and nowhere else, at five
  strengths. These ask whether the trigger has any power: amendment 2026-07-29 measured a
  window-concentrated effect driving the unbiased MMD² negative at a small geometry, where there
  would be no rejection to gate. ``half`` removes 8 of the 15 and 7 others, a metric that catches
  half of them.

``eggs`` reads the egg axis, 20 replicates: uniform at 2ρ_w, all 30 eggs left out, and the carrier
arm's generator-(i)-type mean shift on one egg, the carrier and 5 others left out.

Baselines are shared by a replicate's arms, which costs a tenth of a fresh group per arm and
correlates arms within a replicate, not within an arm. They are not re-matched for a leave-out, as
§6.8.6 requires of the real gate: on synthetic null windows the reduced set's baselines have the
same law. Years are 15 equal random groups. The seed is this measurement's own, fixed here before
any replicate: ``SeedSequence([20261030, stream, replicate])``, streams 51 and 52.

``read`` counts the removals that leave the effect under the floor, §6.8.6's line when this ran.
Since amendment 2026-11-19 (second entry) the gate reads the share of the effect a removal
leaves, at a third. These arms have not been read under it: the rows of the 2026-10-30 run were
not kept.

Usage::

    python scripts/study1_genuineness_sliver.py windows --out W.jsonl --replicates 200 --workers 9
    python scripts/study1_genuineness_sliver.py eggs --out E.jsonl --replicates 20 --workers 9
    python scripts/study1_genuineness_sliver.py read --windows W.jsonl --eggs E.jsonl

References
----------
- ``docs/pre_registration.md`` §6.8.6, §9.2; ``docs/phase6_diagnostics.md`` 2026-10-30.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.paths.features import subpath_expected_signature

F64 = npt.NDArray[np.float64]

SEED_TAG: Final[int] = 20261030
WINDOW_STREAM: Final[int] = 51
EGG_STREAM: Final[int] = 52
#: §9.2's provisional clean-rejection floor and its magnitude (``docs/phase6_diagnostics.md``).
FLOOR: Final[float] = 2.5866e-4
RHO_STAR: Final[float] = 4.11e-4
RHO_W: Final[float] = rho_window_equivalent(30, 900.0)

N_EVENTS: Final[int] = 450
N_BASELINES: Final[int] = 4500
N_EGGS: Final[int] = 30
T_SECONDS: Final[int] = 900
TAU: Final[int] = 3
DEPTH: Final[int] = 5
C_PHI: Final[float] = 0.5
#: The owner's sliver: the worst tenth of the flagged third, 15 of 450 windows.
SLIVER: Final[int] = 15
LEVERAGE_SHARE_OF_ALL: Final[int] = 45
FLAGGED_TERTILE: Final[int] = 150
#: The main set's calendar years when this was run (2000–2014). The recorded run read 15, and the
#: value stays; the main set holds 16 since amendment 2026-11-15.
N_YEARS: Final[int] = 15
#: Label, whether the effect is uniform, and ρ. A sliver arm's ρ is within its 15 windows.
WINDOW_ARMS: Final[tuple[tuple[str, bool, float], ...]] = (
    ("null", True, 0.0),
    ("uniform_rho_star", True, RHO_STAR),
    ("uniform_rho_w", True, RHO_W),
    ("uniform_1.5_rho_w", True, 1.5 * RHO_W),
    ("uniform_2_rho_w", True, 2.0 * RHO_W),
    ("sliver_30_rho_w", False, 30.0 * RHO_W),
    ("sliver_60_rho_w", False, 60.0 * RHO_W),
    ("sliver_120_rho_w", False, 120.0 * RHO_W),
    ("sliver_0.2", False, 0.2),
    ("sliver_0.6", False, 0.6),
)
#: The carrier arm's shifts, in SDs of one egg's per-second z.
CARRIER_DELTAS: Final[tuple[float, ...]] = (0.02, 0.05, 0.1, 0.2, 0.5)
CARRIER_OTHERS: Final[int] = 5


def _effect(x: F64, y_sum: F64, y_sq: float, n: int) -> float:
    """Unbiased linear-kernel MMD² from summed features."""
    sx, m = x.sum(0), x.shape[0]
    return float(
        (sx @ sx - (x * x).sum()) / (m * (m - 1))
        + (y_sum @ y_sum - y_sq) / (n * (n - 1))
        - 2.0 * (sx @ y_sum) / (m * n)
    )


def _group(rho: float, n_windows: int, seq: np.random.SeedSequence) -> F64:
    x, _, _ = esc._simulate_group(
        rho=rho,
        n_windows=n_windows,
        T_seconds=T_SECONDS,
        n_eggs=N_EGGS,
        depth=DEPTH,
        seed_seq=seq,
        chunk_size=64,
        with_triples=False,
        sub_window_tau=TAU,
    )
    return np.asarray(esc.scale_levels(x, C_PHI, d=4, depth=DEPTH), dtype=np.float64)


def _without(x: F64, ids: npt.NDArray[np.int64], y_sum: F64, y_sq: float) -> float:
    keep = np.ones(x.shape[0], dtype=bool)
    keep[ids] = False
    return _effect(x[keep], y_sum, y_sq, N_BASELINES)


def _leave_one_out_influence(x: F64, y_sum: F64, y_sq: float) -> F64:
    """Each window's exact effect on the statistic, in closed form."""
    m, n = x.shape[0], N_BASELINES
    sx, qx = x.sum(0), float((x * x).sum())
    q = (x * x).sum(1)
    ss = sx @ sx - 2.0 * (x @ sx) + q
    without = (ss - (qx - q)) / ((m - 1) * (m - 2)) - 2.0 * (sx @ y_sum - x @ y_sum) / ((m - 1) * n)
    without += (y_sum @ y_sum - y_sq) / (n * (n - 1))
    return np.asarray(_effect(x, y_sum, y_sq, n) - without, dtype=np.float64)


def _window_arm(
    name: str,
    uniform: bool,
    rho: float,
    seq: np.random.SeedSequence,
    rng: np.random.Generator,
    y_sum: F64,
    y_sq: float,
) -> dict[str, Any]:
    if uniform:
        x = _group(rho, N_EVENTS, seq)
        sliver = rng.permutation(N_EVENTS)[:SLIVER]
        half = None
    else:
        a, b = seq.spawn(2)
        x = np.vstack([_group(0.0, N_EVENTS - SLIVER, a), _group(rho, SLIVER, b)])
        carrying = np.arange(N_EVENTS - SLIVER, N_EVENTS)
        sliver = carrying
        half = np.concatenate([carrying[:8], rng.permutation(N_EVENTS - SLIVER)[: SLIVER - 8]])
    influence = _leave_one_out_influence(x, y_sum, y_sq)
    flagged = rng.permutation(N_EVENTS)[:FLAGGED_TERTILE]
    by_leverage = flagged[np.argsort(-influence[flagged])]
    years = [
        _without(x, np.asarray(y, dtype=np.int64), y_sum, y_sq)
        for y in np.array_split(rng.permutation(N_EVENTS), N_YEARS)
    ]
    return {
        "arm": name,
        "full": _effect(x, y_sum, y_sq, N_BASELINES),
        "sliver": _without(x, sliver, y_sum, y_sq),
        "half": None if half is None else _without(x, half, y_sum, y_sq),
        "worst_year": min(years),
        "leverage_15": _without(x, by_leverage[:SLIVER], y_sum, y_sq),
        "leverage_45": _without(x, by_leverage[:LEVERAGE_SHARE_OF_ALL], y_sum, y_sq),
        "global_decile": _without(x, np.argsort(-influence)[:LEVERAGE_SHARE_OF_ALL], y_sum, y_sq),
    }


def _windows_replicate(r: int) -> list[dict[str, Any]]:
    seqs = np.random.SeedSequence([SEED_TAG, WINDOW_STREAM, r]).spawn(2 + len(WINDOW_ARMS))
    rng = np.random.default_rng(seqs[0])
    y = _group(0.0, N_BASELINES, seqs[1])
    y_sum, y_sq = y.sum(0), float((y * y).sum())
    return [
        {"r": r, **_window_arm(name, uniform, rho, seq, rng, y_sum, y_sq)}
        for (name, uniform, rho), seq in zip(WINDOW_ARMS, seqs[2:], strict=True)
    ]


def _z(rho: float, seq: np.random.SeedSequence) -> F64:
    """Per-egg z of each event window, ``(windows, seconds, eggs)``."""
    children = seq.spawn(N_EVENTS)
    sums = [
        _generate_window_trial_sums(
            injection=esc.EVENT_SET_INJECTION,
            magnitude=rho,
            n_paths=1,
            T_seconds=T_SECONDS,
            n_eggs_per_window=N_EGGS,
            seed_seq=children[i],
        )[:, 0, :]
        for i in range(N_EVENTS)
    ]
    return np.asarray((np.stack(sums).astype(np.float64) - 100.0) / np.sqrt(50.0), dtype=np.float64)


def _features(z: F64, eggs: npt.NDArray[np.int64]) -> F64:
    net = z[:, :, eggs].sum(axis=2) / np.sqrt(eggs.size)
    raw = np.stack(
        [subpath_expected_signature(net[w], tau=TAU, depth=DEPTH) for w in range(net.shape[0])]
    )
    return np.asarray(esc.scale_levels(raw, C_PHI, d=4, depth=DEPTH), dtype=np.float64)


def _egg_arm(
    name: str, z: F64, left_out: Sequence[int], carrier: int | None, y_sum: F64, y_sq: float
) -> dict[str, Any]:
    eggs = np.arange(N_EGGS, dtype=np.int64)
    full = _effect(_features(z, eggs), y_sum, y_sq, N_BASELINES)
    without = {
        egg: _effect(_features(z, eggs[eggs != egg]), y_sum, y_sq, N_BASELINES) for egg in left_out
    }
    others = [v for egg, v in without.items() if egg != carrier]
    return {
        "arm": name,
        "full": full,
        "carrier": None if carrier is None else without[carrier],
        "min_other": min(others),
        "median_other": float(np.median(others)),
        "others_below": int(sum(v < FLOOR for v in others)),
        "n_others": len(others),
    }


def _eggs_replicate(r: int) -> list[dict[str, Any]]:
    seqs = np.random.SeedSequence([SEED_TAG, EGG_STREAM, r]).spawn(2 + len(CARRIER_DELTAS))
    y = _group(0.0, N_BASELINES, seqs[0])
    y_sum, y_sq = y.sum(0), float((y * y).sum())
    rows = [
        {
            "r": r,
            **_egg_arm(
                "uniform_2_rho_w", _z(2.0 * RHO_W, seqs[1]), range(N_EGGS), None, y_sum, y_sq
            ),
        }
    ]
    for delta, seq in zip(CARRIER_DELTAS, seqs[2:], strict=True):
        z = _z(0.0, seq)
        z[:, :, 0] += delta
        left_out = [0, *range(1, CARRIER_OTHERS + 1)]
        rows.append({"r": r, **_egg_arm(f"carrier_{delta}", z, left_out, 0, y_sum, y_sq)})
    return rows


def _run(fn: Any, out: Path, replicates: int, workers: int) -> None:
    done = set()
    if out.exists():
        done = {json.loads(line)["r"] for line in out.read_text().splitlines()}
    todo = [r for r in range(replicates) if r not in done]
    with mp.get_context("fork").Pool(workers) as pool, out.open("a") as f:
        for rows in pool.imap_unordered(fn, todo, chunksize=1):
            for row in rows:
                f.write(json.dumps(row) + "\n")
            f.flush()


def _read(path: Path, *, keys: Sequence[str]) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for arm in dict.fromkeys(row["arm"] for row in rows):
        d = [row for row in rows if row["arm"] == arm]
        cleared = [row for row in d if row["full"] >= FLOOR]
        full = np.array([row["full"] for row in d])
        cells = {
            k: f"{sum(row[k] < FLOOR for row in cleared)}/{len(cleared)}"
            for k in keys
            if cleared and cleared[0].get(k) is not None
        }
        print(
            f"{arm}: n {len(d)}, ES_full median {np.median(full):.3e} "
            f"[{np.percentile(full, 25):.3e}, {np.percentile(full, 75):.3e}], negative "
            f"{int((full < 0).sum())}, cleared {len(cleared)}; below the floor among cleared: {cells}"
        )


def main() -> None:
    """Run one stage, or read the rows."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    for stage in ("windows", "eggs"):
        p = sub.add_parser(stage)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--replicates", type=int, required=True)
        p.add_argument("--workers", type=int, default=9)
    p = sub.add_parser("read")
    p.add_argument("--windows", type=Path)
    p.add_argument("--eggs", type=Path)
    args = parser.parse_args()
    if args.stage == "read":
        if args.windows:
            _read(
                args.windows,
                keys=(
                    "sliver",
                    "half",
                    "worst_year",
                    "leverage_15",
                    "leverage_45",
                    "global_decile",
                ),
            )
        if args.eggs:
            _read(args.eggs, keys=("carrier", "min_other"))
        return
    fn = _windows_replicate if args.stage == "windows" else _eggs_replicate
    _run(fn, args.out, args.replicates, args.workers)


if __name__ == "__main__":
    main()
