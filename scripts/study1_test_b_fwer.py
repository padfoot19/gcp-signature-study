"""Test B's family-wise p: raw maxT against c-invariant forms, over the generators and the c grid.

Test B's zone p (§7.2) is single-step maxT on the raw c-weighted level statistics (§6.2, amendment
2026-11-12, second entry). Level n carries c^{2n}, so the c §9.1 selects for Test A also decides
which level Test B follows: at the §9 geometry, c = 1 hands the null maximum to level 5
(``docs/phase3_diagnostics.md`` 2026-11-12). The owner chose to measure before choosing the scale
the maximum is taken over (the ``supervised/`` round, chunk 1, lens 6, F1). This driver is that
measurement; its design, seed and rule are fixed in ``docs/preregistration_design_notes.md``
2026-11-12, before any replicate.

Each replicate draws one null baseline group of 4,500 windows and five event groups of 450: the
null, generators (i), (ii), (iii) and (v). For each arm, one pass of B = 10,000 permutations
through the §9 fast path (pinned to production Test B by ``TestTheFastPathIsProductionTestB``)
gives every level's observed and permuted statistic at c = 1. Every procedure, at every c of
§9.1's grid, is read from that one pass:

``raw_maxT``
    Test B as built when this ran: the maximum over levels of c^{2n}·MMD²ₙ. Amendment 2026-11-13
    replaced it with ``std_maxT``, the procedure this measurement's rule recommended.
``std_maxT``
    Each level centred and scaled by its permuted values' mean and SD, then the maximum.
``minP``
    Each level's p among its B + 1 values, then the minimum, calibrated by the permutations' own.
``bonferroni``
    min(1, L · the smallest unadjusted p), §10's fallback.
``test_a``
    The sum of the c-weighted levels: Test A's linear statistic.

The last three procedures are c-invariant, and a replicate asserts it.

Usage::

    python scripts/study1_test_b_fwer.py plan
    python scripts/study1_test_b_fwer.py task --index R --out DIR
    python scripts/study1_test_b_fwer.py compose --records DIR --out FILE

References
----------
- ``docs/preregistration_design_notes.md`` 2026-11-12 (this design and its rule).
- ``docs/phase3_diagnostics.md`` 2026-11-12 (the 60-replicate run that prompted it).
- ``docs/pre_registration.md`` §6.2, §7.2, §10; ``docs/amendments.md`` 2026-11-12 (second entry).
- Westfall, P. H. and Young, S. S. (1993), *Resampling-Based Multiple Testing*, Wiley (single-step
  maxT and minP).
- Phipson, B. and Smyth, G. K. (2010), "Permutation p-values should never be zero", *Statistical
  Applications in Genetics and Molecular Biology* 9(1), Article 39.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    _simulate_group,
    fast_linear_level_permutation_test,
)
from gcpsig.controls.runners.power_sweep import Injection
from gcpsig.paths.signature import LOCKED_PHI_C_GRID, _level_offsets

SEED: Final[int] = 2026111202
N_REPLICATES: Final[int] = 200
#: §9.2's ρ* at the provisional c = 0.5 (``docs/phase6_diagnostics.md`` 2026-08-24).
RHO_STAR: Final[float] = 4.11e-4
#: The clean-by-p cut and the eligibility read.
CLEAN: Final[float] = 0.005
ALPHA: Final[float] = 0.05
#: 0.05 plus 1.96 standard errors at 200 replicates.
ELIGIBLE: Final[float] = 0.080
#: Cells read by the criterion need this many clean-Test-A replicates.
MIN_CLEAN_A: Final[int] = 20
#: Standardised maxT is recommended within this of the leader's worst cell.
STD_MARGIN: Final[float] = 0.03
PROCEDURES: Final[tuple[str, ...]] = ("raw_maxT", "std_maxT", "minP", "bonferroni")
#: The procedures that do not depend on c.
C_INVARIANT: Final[tuple[str, ...]] = ("std_maxT", "minP", "bonferroni")
GENERATOR_ARMS: Final[tuple[str, ...]] = ("i", "ii", "iii", "v")

Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Geometry:
    """The §9 geometry the measurement runs at."""

    m_events: int = 450
    n_baseline_per_event: int = 10
    n_eggs: int = 30
    T_seconds: int = 900
    depth: int = 5
    tau: int = 3
    B: int = 10_000
    chunk_size: int = 450


REGISTERED: Final[Geometry] = Geometry()


@dataclass(frozen=True)
class Arm:
    """One event group: its injection and magnitude (``0`` is the binomial null)."""

    name: str
    injection: Injection
    magnitude: float


def arms(geometry: Geometry = REGISTERED) -> tuple[Arm, ...]:
    """Return the five arms of the design note, in order."""
    rho_w = rho_window_equivalent(geometry.n_eggs, float(geometry.T_seconds))
    return (
        Arm("null", "inter_egg_correlation", 0.0),
        Arm("i", "mean_shift", 0.0009),
        Arm("ii", "inter_egg_correlation", RHO_STAR),
        Arm("iii", "variance_inflation", 1.0 + (geometry.n_eggs - 1) * RHO_STAR),
        Arm("v", "sign_balanced", 9.0 * rho_w),
    )


def design_record(geometry: Geometry, n_replicates: int, *, seed: int = SEED) -> dict[str, Any]:
    """Return the design a record must carry to be composed with the others."""
    return {
        "geometry": asdict(geometry),
        "arms": [asdict(arm) for arm in arms(geometry)],
        "c_grid": list(LOCKED_PHI_C_GRID),
        "procedures": list(PROCEDURES),
        "n_replicates": n_replicates,
        "seed": seed,
    }


def level_weights(c: float, depth: int) -> Array:
    """Return the MMD² level weights c^{2n} for n = 1..depth."""
    return np.array([c ** (2 * n) for n in range(1, depth + 1)], dtype=np.float64)


def _p(count: npt.NDArray[np.integer[Any]] | int, n_perm: int) -> Array:
    return np.asarray((1 + np.asarray(count)) / (n_perm + 1), dtype=np.float64)


def procedure_p_values(obs: Array, perm: Array, *, c: float) -> dict[str, float]:
    """Return every procedure's p, and Test A's, from one pass's level statistics at c = 1.

    ``obs`` is ``(L,)`` and ``perm`` is ``(B, L)``: the observed and permuted per-level linear MMD²
    at c = 1. Every p counts a permutation that ties the observed against it (Phipson and Smyth
    2010).
    """
    n_perm, depth = perm.shape
    w = level_weights(c, depth)
    o, pw = obs * w, perm * w
    raw = float(_p(int(np.sum(pw.max(axis=1) >= o.max())), n_perm))
    mu, sd = pw.mean(axis=0), pw.std(axis=0, ddof=1)
    # A level whose permuted values are all equal carries no spread to scale by. It standardises to
    # zero, and its observed value to zero where it ties them, so it cannot set the maximum.
    flat = sd == 0.0
    safe = np.where(flat, 1.0, sd)
    z_perm = np.where(flat, 0.0, (pw - mu) / safe)
    beyond = np.where(o > mu, np.inf, np.where(o < mu, -np.inf, 0.0))
    z_obs = np.where(flat, beyond, (o - mu) / safe)
    std = float(_p(int(np.sum(z_perm.max(axis=1) >= z_obs.max())), n_perm))
    # Each value's p among the B + 1 values of its level, the observed included.
    pooled = np.vstack([o[None, :], pw])
    level_p = np.empty_like(pooled)
    for n in range(depth):
        column = np.sort(pooled[:, n])
        level_p[:, n] = (n_perm + 1 - np.searchsorted(column, pooled[:, n], side="left")) / (
            n_perm + 1
        )
    min_p = level_p.min(axis=1)
    minp = float(_p(int(np.sum(min_p[1:] <= min_p[0])), n_perm))
    unadjusted = _p((pw >= o).sum(axis=0), n_perm)
    bonferroni = float(min(1.0, depth * float(unadjusted.min())))
    test_a = float(_p(int(np.sum(pw.sum(axis=1) >= o.sum())), n_perm))
    return {
        "raw_maxT": raw,
        "std_maxT": std,
        "minP": minp,
        "bonferroni": bonferroni,
        "test_a": test_a,
    }


def tail_owner(perm: Array, *, c: float, share: float = 0.05) -> list[float]:
    """Return each level's share of the permutations in the top ``share`` of the raw maximum."""
    pw = perm * level_weights(c, perm.shape[1])
    top = pw.max(axis=1) >= np.quantile(pw.max(axis=1), 1.0 - share)
    counts = np.bincount(pw[top].argmax(axis=1), minlength=perm.shape[1])
    return [float(x) for x in counts / max(int(top.sum()), 1)]


def _features(seq: np.random.SeedSequence, n: int, arm: Arm, geometry: Geometry) -> Array:
    features, _, _ = _simulate_group(
        rho=arm.magnitude,
        n_windows=n,
        T_seconds=geometry.T_seconds,
        n_eggs=geometry.n_eggs,
        depth=geometry.depth,
        seed_seq=seq,
        chunk_size=geometry.chunk_size,
        with_triples=False,
        sub_window_tau=geometry.tau,
        injection=arm.injection,
    )
    return np.asarray(features, dtype=np.float64)


def run_replicate(r: int, *, geometry: Geometry, seed: int = SEED) -> dict[str, Any]:
    """Run replicate ``r``: every arm's p under every procedure at every c, on one set of draws."""
    clock = time.perf_counter()
    the_arms = arms(geometry)
    baseline_seq, perm_seq, *event_seqs = np.random.SeedSequence(seed, spawn_key=(r,)).spawn(
        2 + len(the_arms)
    )
    baselines = _features(
        baseline_seq, geometry.m_events * geometry.n_baseline_per_event, the_arms[0], geometry
    )
    perm_seed = int(perm_seq.generate_state(1, dtype=np.uint32)[0])
    offsets = _level_offsets(4, geometry.depth)
    out: dict[str, Any] = {}
    for arm, seq in zip(the_arms, event_seqs, strict=True):
        events = _features(seq, geometry.m_events, arm, geometry)
        level = fast_linear_level_permutation_test(
            events, baselines, offsets=offsets, B=geometry.B, seed=perm_seed
        )
        obs = np.asarray(level.level_observed, dtype=np.float64)
        perm = np.asarray(level.level_permuted, dtype=np.float64)
        by_c = {f"{c:g}": procedure_p_values(obs, perm, c=c) for c in LOCKED_PHI_C_GRID}
        # The c-invariant procedures are read at c = 1, where they are defined. At another c they
        # agree in exact arithmetic; in floating point a rescaled near-tie can move one count.
        at_one = procedure_p_values(obs, perm, c=1.0)
        for name in C_INVARIANT:
            spread = max(abs(row[name] - at_one[name]) for row in by_c.values())
            if spread > 1.0 / (geometry.B + 1) + 1e-12:
                raise RuntimeError(f"{name} moved with c on arm {arm.name} by {spread}")
            for row in by_c.values():
                row[name] = at_one[name]
        out[arm.name] = {
            "p": by_c,
            "tail_owner": {f"{c:g}": tail_owner(perm, c=c) for c in LOCKED_PHI_C_GRID},
        }
    return {"r": r, "arms": out, "seconds": time.perf_counter() - clock}


def run_task(
    r: int, *, geometry: Geometry, n_replicates: int, git_head: str | None = None, seed: int = SEED
) -> dict[str, Any]:
    """Run one replicate and return its record."""
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    row = run_replicate(r, geometry=geometry, seed=seed)
    return {
        "design": design_record(geometry, n_replicates, seed=seed),
        "replicate": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def record_name(r: int) -> str:
    """Return replicate ``r``'s record's file stem."""
    return f"replicate_{r:04d}"


def read_records(
    records: Path, *, geometry: Geometry, n_replicates: int, seed: int = SEED
) -> tuple[list[dict[str, Any]], str]:
    """Return the replicates in order, and the one commit the records name.

    Raises
    ------
    ValueError
        If a replicate has no record, a record is off the table or holds another design or
        replicate, or the records name more than one commit.
    """
    expected = design_record(geometry, n_replicates, seed=seed)
    names = [record_name(r) for r in range(n_replicates)]
    missing = [name for name in names if not (records / f"{name}.json").exists()]
    if missing:
        raise ValueError(
            f"{len(missing)} of {n_replicates} replicates have no record: {missing[:5]}"
        )
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in set(names))
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    rows = []
    commits = set()
    for r, name in enumerate(names):
        doc = json.loads((records / f"{name}.json").read_text(encoding="utf-8"))
        row = doc.get("replicate")
        if doc.get("design") != expected or not isinstance(row, dict) or row.get("r") != r:
            raise ValueError(f"{name} ran under another design or holds another replicate")
        rows.append(row)
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop())


def tables(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Return, per arm and c, each procedure's rates and its corroboration of a clean Test A."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for arm in arms():
        out[arm.name] = {}
        for c in LOCKED_PHI_C_GRID:
            key = f"{c:g}"
            ps = [row["arms"][arm.name]["p"][key] for row in rows]
            clean_a = [p for p in ps if p["test_a"] < CLEAN]
            cell: dict[str, Any] = {"n_clean_test_a": len(clean_a)}
            for name in ("test_a", *PROCEDURES):
                values = np.array([p[name] for p in ps], dtype=np.float64)
                cell[name] = {
                    "p_below_0_005": float(np.mean(values < CLEAN)),
                    "p_below_0_05": float(np.mean(values < ALPHA)),
                }
                if name != "test_a":
                    cell[name]["clean_given_clean_test_a"] = sum(p[name] < CLEAN for p in clean_a)
            cell["tail_owner_median"] = [
                float(x)
                for x in np.median(
                    [row["arms"][arm.name]["tail_owner"][key] for row in rows], axis=0
                )
            ]
            out[arm.name][key] = cell
    return out


def apply_rule(table: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Apply the design note's rule (2026-11-12). The owner chooses; this reports what it reads.

    A procedure is eligible if its null share of p < 0.05 is at most :data:`ELIGIBLE` at every c.
    Its worst cell is the smallest share of clean-Test-A replicates it reads clean, over the
    generator arms and every c with at least :data:`MIN_CLEAN_A` of them. The highest worst cell
    leads; standardised maxT is recommended if within :data:`STD_MARGIN` of the leader.
    """
    eligible = {
        name: all(cell[name]["p_below_0_05"] <= ELIGIBLE for cell in table["null"].values())
        for name in PROCEDURES
    }
    worst: dict[str, dict[str, Any]] = {}
    for name in PROCEDURES:
        cells = [
            (cell[name]["clean_given_clean_test_a"] / cell["n_clean_test_a"], arm, c)
            for arm in GENERATOR_ARMS
            for c, cell in table[arm].items()
            if cell["n_clean_test_a"] >= MIN_CLEAN_A
        ]
        if cells:
            share, arm, c = min(cells)
            worst[name] = {"share": share, "arm": arm, "c": c, "cells_read": len(cells)}
        else:
            worst[name] = {"share": None, "arm": None, "c": None, "cells_read": 0}
    ranked = [name for name in PROCEDURES if eligible[name] and worst[name]["share"] is not None]
    if not ranked:
        return {"eligible": eligible, "worst": worst, "leader": None, "recommendation": None}
    leader = max(ranked, key=lambda name: (worst[name]["share"], name == "std_maxT"))
    recommendation = leader
    if (
        "std_maxT" in ranked
        and worst[leader]["share"] - worst["std_maxT"]["share"] <= STD_MARGIN + 1e-12
    ):
        recommendation = "std_maxT"
    return {
        "eligible": eligible,
        "worst": worst,
        "leader": leader,
        "recommendation": recommendation,
    }


def compose(
    records: Path, *, geometry: Geometry = REGISTERED, n_replicates: int = N_REPLICATES
) -> dict[str, Any]:
    """Read a complete set of records into the tables and the rule's reading."""
    rows, commit = read_records(records, geometry=geometry, n_replicates=n_replicates)
    table = tables(rows)
    return {
        "commit": commit,
        "design": design_record(geometry, n_replicates),
        "tables": table,
        "rule": apply_rule(table),
        "seconds_per_replicate": float(np.median([row["seconds"] for row in rows])),
    }


def main() -> int:
    """Print the plan, run one replicate, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--replicates", type=int, default=N_REPLICATES)
    task = steps.add_parser("task")
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    task.add_argument("--replicates", type=int, default=N_REPLICATES)
    composed = steps.add_parser("compose")
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    composed.add_argument("--replicates", type=int, default=N_REPLICATES)
    args = parser.parse_args()

    if args.replicates < 1:
        sys.exit(f"refused: --replicates must be at least 1; got {args.replicates}")
    if args.step == "plan":
        for r in range(args.replicates):
            print(r, record_name(r))
        print(f"{args.replicates} tasks, {len(arms())} arms, {len(LOCKED_PHI_C_GRID)} values of c")
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, n_replicates=args.replicates)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {args.replicates} replicates at {doc['commit']} -> {args.out}")
        return 0

    if not 0 <= args.index < args.replicates:
        sys.exit(f"refused: --index {args.index} is outside the {args.replicates} tasks")
    path = args.out / f"{record_name(args.index)}.json"
    if path.exists():
        print(f"{record_name(args.index)} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    try:
        commit = start_state(driver)
        record = run_task(
            args.index, geometry=REGISTERED, n_replicates=args.replicates, git_head=commit
        )
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
