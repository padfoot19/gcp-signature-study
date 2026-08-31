"""§7.6 recalibration input: level-share profile of a directional vs correlation effect.

The §7.6 level-decomposition rule routes on the **level-1 share** of the
Test-B decomposition: level-1 > 60% → Outcome 12 (directional shift
surviving XOR); level-1 < 40% → the correlation family (Outcomes 4/1).
The route-(c) §9 re-run already showed the correlation case
(generator (ii), inter-egg) has level-1 share ≈ 0 under both c = 0.5 and
c = 1. This script measures the **directional** case — a coherent
network mean shift (generator (i)) — under the same §5.1 sub-path
construction, to check whether a directional effect actually produces
the level-1 dominance the rule's > 60% branch assumes, given that
lead-lag mixing spreads a directional effect across levels (§6.8.4).

For each injection it reports the median per-level share
MMD²_{(n)} / MMD²_{≤5} at c = 0.5 (the locked scale) and c = 1
(unscaled), so the level-1 share can be read against the 60/40 cut.
Shares come from the observed Test-B decomposition (permutation-count
independent). All synthetic; no real-archive data.

Usage::

    uv run python scripts/study1_level_share_directional.py --workers 4 --n-replicates 15
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import argparse
import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners.power_sweep import Injection, _generate_window_trial_sums
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature
from gcpsig.paths.transforms import network_average, z_score
from gcpsig.supervised.test_b import run_test_b_on_features

DEPTH = 5
T_SECONDS = 900
N_EGGS = 30
C_VALUES = (0.5, 1.0)

#: Why this script may run below the pre-registered B floor.
#:
#: The quantity it reports is ``level_share``, which ``gcpsig.supervised.test_b`` computes as
#: ``obs[n] / obs_total`` from the **observed** statistic alone (``test_b.py`` — the permutation
#: draws feed only the p-values, never the shares). B therefore cannot move any number this
#: script emits, and spending the floor on it buys nothing: measured at the §9 window geometry,
#: B = 10,000 costs ~70 s per cell-replicate against ~4.8 s at B = 100, a 15x bill for an
#: identical answer. The replicate count and the window counts are what buy precision here, and
#: that is where the compute goes instead.
SHARES_ARE_PERMUTATION_INDEPENDENT = (
    "level shares are computed from the observed statistic only (test_b level_share = "
    "obs[n]/obs_total); B affects the p-values, which this script does not report"
)


@dataclass(frozen=True)
class _Cell:
    label: str
    injection: Injection
    magnitude: float
    n_event: int
    n_baseline: int
    n_sim: int
    b: int
    seed: int


def _subpath_features(
    *, injection: Injection, magnitude: float, n_windows: int, seed_seq: np.random.SeedSequence
) -> np.ndarray:
    """Raw (c=1) §5.1 sub-path features for ``n_windows`` windows of one group."""
    reshaped = _generate_window_trial_sums(
        injection=injection,
        magnitude=magnitude,
        n_paths=n_windows,
        T_seconds=T_SECONDS,
        n_eggs_per_window=N_EGGS,
        seed_seq=seed_seq,
    )
    mask = np.ones((T_SECONDS, N_EGGS), dtype=bool)
    feats = [
        subpath_expected_signature(
            network_average(z_score(reshaped[:, i, :]), mask),
            tau=SUBPATH_TAU_HEADLINE,
            depth=DEPTH,
        )
        for i in range(n_windows)
    ]
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


#: Stable per-label seed component. **Not** ``hash(label)``: Python salts string hashing
#: per interpreter process (``PYTHONHASHSEED`` is unset here and pinned nowhere), so the
#: same label yielded 4073632705 / 3444751376 / 370299166 across three runs and ``--seed``
#: did not determine the draws at all. `docs/pre_registration.md` §7.6 sets a locked cut
#: from this harness, so the measurement behind a binding threshold could not be
#: re-derived. Found by `/code-review max` 2026-08-25; see `docs/amendments.md` 2026-08-25.
def _label_seed(label: str) -> int:
    """Return a process-stable 32-bit seed component for ``label``."""
    return int.from_bytes(hashlib.blake2b(label.encode(), digest_size=4).digest(), "big")


def _one_sim(args: tuple[_Cell, int]) -> dict[str, list[float]]:
    """Per-level shares (c=0.5 and c=1) for one replicate."""
    cell, sim_index = args
    ss = np.random.SeedSequence([cell.seed, _label_seed(cell.label), sim_index])
    ev_seq, bl_seq, tb_seq = ss.spawn(3)
    ev = _subpath_features(
        injection=cell.injection, magnitude=cell.magnitude, n_windows=cell.n_event, seed_seq=ev_seq
    )
    bl = _subpath_features(
        injection=cell.injection, magnitude=0.0, n_windows=cell.n_baseline, seed_seq=bl_seq
    )
    tb_seed = int(tb_seq.generate_state(1, dtype=np.uint32)[0])
    out: dict[str, list[float]] = {}
    for c in C_VALUES:
        res = run_test_b_on_features(
            ev,
            bl,
            depth=DEPTH,
            T_seconds=T_SECONDS,
            c_phi=c,
            B=cell.b,
            seed=tb_seed,
            n_channels=4,
            exploratory_reason=(None if cell.b >= B_PREREG else SHARES_ARE_PERMUTATION_INDEPENDENT),
        )
        out[str(c)] = [res.level_share[n] for n in range(1, DEPTH + 1)]
        # Carried so `_run_cell` can drop degenerate replicates. `test_b` returns an
        # all-zero share vector whenever the unbiased total is non-positive, and its
        # docstring says the field "is intended for headline cases where the total is
        # positive (rejecting H0)" — an assumption this harness was violating. A negative
        # unbiased MMD^2 is a live regime at the weak cells, so a majority of replicates
        # there could emit [0,0,0,0,0] and the median would report a "profile" of zeros
        # with level-1 share ~ 0 — which is what §7.6 concludes. Found by
        # `/code-review max` 2026-08-25.
        out[f"total_{c}"] = [float(res.total_mmd_squared)]
        # The per-level numerators, so a share can be decomposed into the level
        # that moved and the total it was divided by. `--emit-per-replicate`
        # writes these out; nothing else reads them, and computing them is free
        # (they are already on the result).
        out[f"levels_{c}"] = [float(res.level_mmd_squared[n]) for n in range(1, DEPTH + 1)]
    return out


def _run_cell(cell: _Cell, workers: int, *, emit_per_replicate: bool = False) -> dict[str, Any]:
    t0 = time.time()
    work = [(cell, i) for i in range(cell.n_sim)]
    if workers <= 1:
        rows = [_one_sim(w) for w in work]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_one_sim, work))
    result: dict[str, Any] = {
        "label": cell.label,
        "injection": cell.injection,
        "magnitude": cell.magnitude,
        "n_sim": cell.n_sim,
        "wall_seconds": round(time.time() - t0, 1),
    }
    for c in C_VALUES:
        kept = [r for r in rows if r[f"total_{c}"][0] > 0.0]
        n_degenerate = len(rows) - len(kept)
        result[f"n_degenerate_c{c}"] = n_degenerate
        if emit_per_replicate:
            # Every replicate, degenerate ones included, unrounded and in draw
            # order, so the shares can be re-derived and correlated against the
            # total they were divided by. Default-off: the calibration runs that
            # set the §7.6 cuts must keep the output shape they have.
            result[f"per_replicate_c{c}"] = [
                {
                    "total": r[f"total_{c}"][0],
                    "levels": r[f"levels_{c}"],
                    "shares": r[str(c)],
                }
                for r in rows
            ]
        if not kept:
            # Every replicate degenerate: report it rather than emitting a zero profile
            # that reads as a measured one.
            result[f"median_shares_c{c}"] = None
            result[f"level1_share_c{c}"] = None
            result[f"iqr_shares_c{c}"] = None
            continue
        stacked = np.asarray([r[str(c)] for r in kept])  # (n_kept, depth)
        result[f"median_shares_c{c}"] = [round(float(x), 3) for x in np.median(stacked, axis=0)]
        result[f"level1_share_c{c}"] = round(float(np.median(stacked[:, 0])), 3)
        # Dispersion, not just the median. The §7.6 cuts are set against these
        # profiles, and a median alone cannot say whether a cut has margin: the
        # 2026-08-24 re-derivation had to reason about a 1.3x directional headroom
        # with no spread to check it against.
        q10, q25, q75, q90 = (np.percentile(stacked, q, axis=0) for q in (10, 25, 75, 90))
        result[f"iqr_shares_c{c}"] = [
            [round(float(a), 3), round(float(b), 3)] for a, b in zip(q25, q75, strict=True)
        ]
        result[f"q10_q90_shares_c{c}"] = [
            [round(float(a), 3), round(float(b), 3)] for a, b in zip(q10, q90, strict=True)
        ]
        # Level-5 is the coordinate the directional cut rides; carry its full spread.
        # 4 dp, not 3: the directional shares are stable well inside the 3-dp
        # rounding, and a spread reported as [0.595, 0.595] cannot be told from a
        # genuinely degenerate one.
        result[f"level5_min_max_c{c}"] = [
            round(float(stacked[:, 4].min()), 4),
            round(float(stacked[:, 4].max()), 4),
        ]
    return result


def main() -> None:
    """Run the directional-vs-correlation level-share measurement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--n-replicates", type=int, default=15)
    parser.add_argument("--n-event", type=int, default=80)
    parser.add_argument("--n-baseline", type=int, default=80)
    parser.add_argument("--b", type=int, default=100)
    parser.add_argument("--seed", type=int, default=RNG_SEED)
    parser.add_argument(
        "--only",
        default=None,
        help="run only cells whose label contains this substring (default: all four)",
    )
    parser.add_argument(
        "--emit-per-replicate",
        action="store_true",
        help=(
            "also write every replicate's total, per-level MMD^2 and shares. "
            "Off by default so the calibration runs that set the §7.6 cuts keep "
            "the output shape they have."
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("results/event_set_calibration_tau3/level_share_directional.json"),
    )
    args = parser.parse_args()

    rho_w = rho_window_equivalent(N_EGGS, float(T_SECONDS))
    common = {
        "n_event": args.n_event,
        "n_baseline": args.n_baseline,
        "n_sim": args.n_replicates,
        "b": args.b,
        "seed": args.seed,
    }
    cells = [
        # Directional (generator (i), coherent network mean shift) — the Outcome-12 case.
        _Cell("(i)mean_shift_0.5sigma", "mean_shift", 0.5, **common),
        _Cell("(i)mean_shift_1.0sigma", "mean_shift", 1.0, **common),
        # Correlation (generator (ii), inter-egg) — the GCP / Outcome-4 case, for contrast.
        _Cell("(ii)inter_egg_rho_w", "inter_egg_correlation", rho_w, **common),
        _Cell("(ii)inter_egg_5x_rho_w", "inter_egg_correlation", 5.0 * rho_w, **common),
    ]

    print(
        f"geometry: T={T_SECONDS} n_eggs={N_EGGS} n_event={args.n_event} "
        f"n_baseline={args.n_baseline} tau_s={SUBPATH_TAU_HEADLINE} depth={DEPTH} "
        f"n_sim={args.n_replicates}; rho_w={rho_w:.3e}",
        flush=True,
    )
    if args.only:
        cells = [c for c in cells if args.only in c.label]
        if not cells:
            raise SystemExit(f"--only {args.only!r} matched no cell")
        print(f"--only {args.only!r}: {len(cells)} cell(s)", flush=True)
    results = []
    for cell in cells:
        r = _run_cell(cell, args.workers, emit_per_replicate=args.emit_per_replicate)
        results.append(r)
        if r["median_shares_c0.5"] is None:
            print(
                f"{r['label']:<26} ALL {r['n_sim']} replicates degenerate "
                f"(unbiased MMD^2 <= 0) — no profile [{r['wall_seconds']:.0f}s]",
                flush=True,
            )
            continue
        # The degenerate count is printed, not hidden: a profile median over 4 of 15
        # replicates is a different object from one over 15, and §7.6 sets a locked cut
        # against these numbers.
        degen = f" drop {r['n_degenerate_c0.5']}/{r['n_sim']}" if r["n_degenerate_c0.5"] else ""
        print(
            f"{r['label']:<26} L1-share c=0.5: {r['level1_share_c0.5']:+.3f}  "
            f"c=1: {r['level1_share_c1.0']:+.3f} | "
            f"profile c=0.5 {r['median_shares_c0.5']}  c=1 {r['median_shares_c1.0']} | "
            f"L5 c=0.5 IQR {r['iqr_shares_c0.5'][4]} range {r['level5_min_max_c0.5']}"
            f"{degen} [{r['wall_seconds']:.0f}s]",
            flush=True,
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"cells": results}, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
