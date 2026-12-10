"""§6.8.4 XOR-ablation re-verification + AR(lag) loss arm under the §5.1 construction.

Scheduled by the 2026-07-11 §5.1 sub-path amendment (§6.8.4 note; §7.8-A5).
Two measurements, both synthetic, no real-archive data:

**Part A — directional re-verification.** The §6.8.4 directional criterion
— generator (i) marginal bias → level-1 MMD detects; generator (ii)
temporal correlation → at least one level n ≥ 2 detects — is re-measured
under the amended sub-path construction (τ_s* = 3 s) and, side by side,
the retired whole-window construction, reporting per-level detection
rates so the criterion's survival is auditable coordinate by coordinate.

**Part B — AR(lag) loss arm (§7.8-A5).** A pure temporal correlation of
timescale τ_corr = −1/ln(ρ) seconds (AR(1) lag-1 ρ = exp(−1/τ_corr)) is
swept over τ_corr ∈ {1, 3, 30, 300} s — spanning within-τ_s (1 s), at
the boundary (3 s), and well beyond it (30, 300 s) — under both
constructions, reporting the total and per-level detection. This
quantifies the disclosed §7.8-A5 blind spot: the sub-path linear-kernel
headline folds away within-window dependence at lags > τ_s, so a
long-timescale AR should be detected less by the sub-path construction
than by the whole-window one (whose cumsum accumulates the long-range
correlation into level-1 variance inflation).

Usage::

    uv run python scripts/study1_xor_ablation_subpath_reverification.py \
        --workers 4 --n-sim 40
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import argparse
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.xor_ablation import (
    _generate_substrate_features,
    _generate_substrate_paths,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    MarginalBiasGenerator,
    TemporalCorrelationGenerator,
    TrialSumGenerator,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.test_b import run_test_b, run_test_b_on_features

ALPHA = 0.05


@dataclass(frozen=True)
class _Cell:
    """One (substrate, construction) measurement work unit."""

    label: str
    kind: str  # "marginal_bias" | "temporal"
    param: float  # p_offset or ar_rho
    tau: int | None  # None = whole-window
    n_sim: int
    T_seconds: int
    n_paths: int
    n_eggs: int
    depth: int
    B: int
    seed: int


def _event_generator(cell: _Cell) -> TrialSumGenerator:
    if cell.kind == "marginal_bias":
        return MarginalBiasGenerator(p_offset=cell.param)
    return TemporalCorrelationGenerator(rho=cell.param)


#: Stable per-label seed component. **Not** ``hash(label)``: Python salts string hashing
#: per interpreter process (``PYTHONHASHSEED`` is unset here and pinned nowhere), so the
#: same label yielded 4073632705 / 3444751376 / 370299166 across three runs and ``--seed``
#: did not determine the draws at all. `docs/pre_registration.md` §7.6 sets a locked cut
#: from this harness, so the measurement behind a binding threshold could not be
#: re-derived. Found by `/code-review max` 2026-08-25; see `docs/amendments.md` 2026-08-25.
def _label_seed(label: str) -> int:
    """Return a process-stable 32-bit seed component for ``label``."""
    return int.from_bytes(hashlib.blake2b(label.encode(), digest_size=4).digest(), "big")


def _one_sim(args: tuple[_Cell, int]) -> list[bool]:
    """Per-level rejection flags (unadjusted p < ALPHA) for one replicate."""
    cell, sim_index = args
    ss = np.random.SeedSequence([cell.seed, _label_seed(cell.label), sim_index])
    event_seq, baseline_seq, tb_seq = ss.spawn(3)
    tb_seed = int(tb_seq.generate_state(1, dtype=np.uint32)[0])
    ev_gen = _event_generator(cell)
    null = BinomialNullGenerator()
    common: dict[str, Any] = {
        "n_paths": cell.n_paths,
        "T_seconds": cell.T_seconds,
        "n_eggs_per_window": cell.n_eggs,
    }
    if cell.tau is None:
        result = run_test_b(
            _generate_substrate_paths(generator=ev_gen, seed_seq=event_seq, **common),
            _generate_substrate_paths(generator=null, seed_seq=baseline_seq, **common),
            depth=cell.depth,
            T_seconds=cell.T_seconds,
            c_phi=1.0,
            B=cell.B,
            seed=tb_seed,
            exploratory_reason=(
                None
                if cell.B >= B_PREREG
                else (
                    "§6.8.4 XOR-ablation re-verification: a DIRECTIONAL criterion — does "
                    "(i) reject at level 1 and (ii) at some level >= 2 — not a "
                    "pre-registered verdict. B = 1,000 puts the p-lattice floor at 1/1001, "
                    "two orders below alpha = 0.05, so the criterion is resolved; the "
                    "recorded quantity is WHICH levels reject, not a precise rate"
                )
            ),
        )
    else:
        result = run_test_b_on_features(
            _generate_substrate_features(
                generator=ev_gen, seed_seq=event_seq, tau=cell.tau, depth=cell.depth, **common
            ),
            _generate_substrate_features(
                generator=null, seed_seq=baseline_seq, tau=cell.tau, depth=cell.depth, **common
            ),
            depth=cell.depth,
            T_seconds=cell.T_seconds,
            c_phi=1.0,
            B=cell.B,
            seed=tb_seed,
            exploratory_reason=(
                None
                if cell.B >= B_PREREG
                else (
                    "§6.8.4 XOR-ablation re-verification: a DIRECTIONAL criterion — does "
                    "(i) reject at level 1 and (ii) at some level >= 2 — not a "
                    "pre-registered verdict. B = 1,000 puts the p-lattice floor at 1/1001, "
                    "two orders below alpha = 0.05, so the criterion is resolved; the "
                    "recorded quantity is WHICH levels reject, not a precise rate"
                )
            ),
        )
    return [result.level_p_values_unadjusted[n] < ALPHA for n in range(1, cell.depth + 1)]


def _run_cell(cell: _Cell, workers: int) -> dict[str, Any]:
    t0 = time.time()
    work = [(cell, i) for i in range(cell.n_sim)]
    if workers <= 1:
        rows = [_one_sim(w) for w in work]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_one_sim, work))
    flags = np.asarray(rows)  # (n_sim, depth)
    per_level = flags.mean(axis=0).tolist()
    # (i) directional target is level-1; (ii) is min-p over levels ≥ 2 → detected
    # if ANY level ≥ 2 rejects.
    level1_rate = float(per_level[0])
    higher_rate = float(flags[:, 1:].any(axis=1).mean())
    return {
        "label": cell.label,
        "kind": cell.kind,
        "param": cell.param,
        "tau": cell.tau,
        "per_level_rate": [round(r, 3) for r in per_level],
        "level1_rate": round(level1_rate, 3),
        "higher_levels_rate": round(higher_rate, 3),
        "wall_seconds": round(time.time() - t0, 1),
    }


def _tau_corr_to_rho(tau_corr: float) -> float:
    """AR(1) lag-1 ρ for a correlation timescale τ_corr (1/e decay)."""
    return math.exp(-1.0 / tau_corr)


def main() -> None:
    """Run the re-verification + AR-loss measurement and write the JSON record."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--n-sim", type=int, default=40)
    parser.add_argument("--b", type=int, default=1_000)
    parser.add_argument("--t-seconds", type=int, default=900)
    parser.add_argument("--n-paths", type=int, default=20)
    parser.add_argument("--n-eggs", type=int, default=30)
    parser.add_argument("--depth", type=int, default=5)
    parser.add_argument("--seed", type=int, default=RNG_SEED)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("results/event_set_calibration_tau3/xor_ablation_reverification.json"),
    )
    args = parser.parse_args()

    geom = {
        "n_sim": args.n_sim,
        "T_seconds": args.t_seconds,
        "n_paths": args.n_paths,
        "n_eggs": args.n_eggs,
        "depth": args.depth,
        "B": args.b,
        "seed": args.seed,
    }
    taus: list[tuple[str, int | None]] = [
        ("subpath_tau3", SUBPATH_TAU_HEADLINE),
        ("whole_window", None),
    ]

    cells: list[_Cell] = []
    # Part A — directional re-verification (i) p_offset=0.05, (ii) rho=0.5.
    for tlabel, tau in taus:
        cells.append(_Cell(f"A/(i)marginal_bias/{tlabel}", "marginal_bias", 0.05, tau, **geom))
        cells.append(_Cell(f"A/(ii)temporal_rho0.5/{tlabel}", "temporal", 0.5, tau, **geom))
    # Part B — AR(lag) loss sweep.
    for tau_corr in (1.0, 3.0, 30.0, 300.0):
        rho = _tau_corr_to_rho(tau_corr)
        for tlabel, tau in taus:
            cells.append(
                _Cell(
                    f"B/AR_tcorr{int(tau_corr)}s_rho{rho:.3f}/{tlabel}",
                    "temporal",
                    rho,
                    tau,
                    **geom,
                )
            )

    print(
        f"geometry: T={args.t_seconds} n_paths={args.n_paths} n_eggs={args.n_eggs} "
        f"depth={args.depth} B={args.b} n_sim={args.n_sim}; alpha={ALPHA}",
        flush=True,
    )
    results = []
    for cell in cells:
        out = _run_cell(cell, args.workers)
        results.append(out)
        print(
            f"{out['label']:<44} L1={out['level1_rate']:.2f} "
            f"L>=2={out['higher_levels_rate']:.2f} per-level={out['per_level_rate']} "
            f"[{out['wall_seconds']:.0f}s]",
            flush=True,
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"alpha": ALPHA, "geometry": geom, "cells": results}, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
