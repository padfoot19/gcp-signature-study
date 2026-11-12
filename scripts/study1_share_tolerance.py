r"""Measure, at production size, how much imbalance in the share of complete sub-paths Test A can hide.

Why this exists
---------------
Since amendment 2026-11-11 (fourth entry) the §5.1 feature is the mean over a window's complete
sub-paths, so a window with fewer of them is a noisier estimate at the same scale. §4.5's coverage
criterion bounds missing cells, not that share. The owner decided on 2026-11-12 to add a sixth
matching criterion, the share of complete sub-paths at both locked scales within a tolerance of the
event window's, and to check the tolerance at production size before the amendment is written.
The design, the arms and the rule are ``docs/preregistration_design_notes.md`` 2026-11-12, fixed
before any replicate. The run moves no registered value; the choice is the owner's.

What it runs
------------
Each replicate draws 450 event and 4,500 baseline windows of Binomial(200, 1/2) trials, 30 eggs,
T = 900 s, with nothing planted. A window is *thinned* by one block in which no egg reports, on
the 15-second grid at a random position, of 1, 3 or 6 fifteen-second sub-windows: its share of
complete sub-paths is then 1 − 1/60, 1 − 3/60 or 1 − 6/60 at both sub-path scales exactly. A
window's three blocks are nested and the same draws serve every arm:

- the **reference**, nothing thinned;
- **total imbalance** at each block size, in each direction: every event thinned against complete
  baselines, and every baseline thinned against complete events;
- **prevalence**, at the largest block: the first 5% and the first 20% of the events thinned.

Test A runs at L = 5 and c = 0.5 on each kernel (linear, RBF) and each sub-path scale (3 s, 15 s),
B = 200, through the production feature map and the production test. The read is the share of
replicates with p < 0.05 in each arm.

The steps
---------
``plan`` prints the task table, ``task`` runs one replicate into one record, and ``compose`` reads
the complete set and applies the design's rule. A task already recorded is skipped, so a failed
pack is resubmitted as is.

Usage::

    python scripts/study1_share_tolerance.py plan
    python scripts/study1_share_tolerance.py task --index 0 --out DIR/records
    python scripts/study1_share_tolerance.py compose --records DIR/records --out DIR/tolerance.json

References
----------
- ``docs/preregistration_design_notes.md`` 2026-11-12 (the design and the rule).
- ``docs/phase3_diagnostics.md`` 2026-11-11 (the small-geometry measurement this follows).
- ``docs/amendments.md`` 2026-11-11 (fourth entry); ``docs/pre_registration.md`` §4.5, §5.1.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.phase4_control_run import run_provenance, start_state, unmoved
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_DEPTH,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    wilson_ci,
)
from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    complete_subpaths,
    window_feature,
)
from gcpsig.paths.window import Window
from gcpsig.supervised.test_a import run_test_a_on_features

#: Fixed in the design before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111201
N_REPLICATES: Final[int] = 200
C_PHI: Final[float] = 0.5
TAUS: Final[tuple[int, int]] = (SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS)
KERNELS: Final[tuple[str, str]] = ("linear", "rbf")
#: A thinning block's length, in sub-windows of the coarser scale: 15, 45 and 90 s at 15 s.
BLOCKS: Final[tuple[int, ...]] = (1, 3, 6)
#: The shares of the events thinned in the prevalence arms, at the largest block.
PREVALENCE: Final[tuple[float, ...]] = (0.05, 0.20)
ALPHA: Final[float] = 0.05
#: The design's rule: a statistic holds when its share of p < 0.05 is at most this, the nominal
#: 0.05 and two of its standard errors at 200 replicates.
HOLD: Final[float] = 0.08
#: The tolerance each bound gives; a tighter bound, or none, goes back to the owner.
TOLERANCE: Final[dict[int, str]] = {6: "±0.10", 3: "±0.05"}

_T0: Final[datetime] = datetime(2020, 1, 1, tzinfo=timezone.utc)
_REASON: Final[str] = "study1_share_tolerance: a Type-I rate read from replicates, not from one p"

Array = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Geometry:
    """What a replicate is run at; the defaults are §9's."""

    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    T_seconds: int = DEFAULT_T_SECONDS
    n_eggs: int = DEFAULT_N_CAL
    depth: int = DEFAULT_DEPTH
    B: int = 200


REGISTERED: Final[Geometry] = Geometry()


@dataclass(frozen=True)
class Arm:
    """Which windows are thinned: ``block`` sub-windows from a share of each group, in order."""

    name: str
    block: int = 0
    events: float = 0.0
    baselines: float = 0.0


#: The arms' names give a block as its share of the registered window's 60 sub-windows of 15 s.


def arms() -> tuple[Arm, ...]:
    """Return the design's nine arms, the reference first."""
    total = [
        Arm(f"{group} thinned {block}/60", block, **{group: 1.0})
        for block in BLOCKS
        for group in ("events", "baselines")
    ]
    some = [
        Arm(f"{share:.0%} of events thinned {BLOCKS[-1]}/60", BLOCKS[-1], share)
        for share in PREVALENCE
    ]
    return (Arm("reference"), *total, *some)


def statistics() -> tuple[str, ...]:
    """Return the four statistics' names, kernel by sub-path scale."""
    return tuple(f"{kernel}/tau{tau}" for kernel, tau in product(KERNELS, TAUS))


def design_record(geometry: Geometry, n_replicates: int, *, seed: int = SEED) -> dict[str, Any]:
    """Return what a record ran under, which a composition refuses to mix."""
    return {
        "seed": seed,
        "c_phi": C_PHI,
        "n_replicates": n_replicates,
        "geometry": asdict(geometry),
        "blocks": list(BLOCKS),
        "prevalence": list(PREVALENCE),
        "arms": [asdict(arm) for arm in arms()],
        "statistics": list(statistics()),
    }


def shares(window: Window) -> tuple[float, float]:
    """Return a window's share of complete sub-paths at the two locked scales."""
    reported = window.reported_seconds()
    return (
        float(complete_subpaths(reported, tau=TAUS[0]).mean()),
        float(complete_subpaths(reported, tau=TAUS[1]).mean()),
    )


def thinned_window(trial_sums: npt.NDArray[np.float32], *, block: int, first: int) -> Window:
    """Return the window with ``block`` sub-windows of the coarser scale unreported from ``first``.

    Every egg is silent over the block, which lies on the 15-second grid, so the window's share of
    complete sub-paths is ``1 − 15 · block / T`` at both scales. ``block = 0`` is the window whole.
    """
    step = SUBPATH_TAU_ROBUSTNESS
    valid = np.ones(trial_sums.shape, dtype=bool)
    valid[first * step : (first + block) * step, :] = False
    x = trial_sums.copy()
    x[~valid] = np.nan
    return Window(
        t_start=_T0,
        duration_seconds=int(x.shape[0]),
        egg_ids=tuple(range(1, x.shape[1] + 1)),
        trial_sums=x,
        valid_mask=valid,
    )


def group_features(
    seed_seq: np.random.SeedSequence, n_windows: int, *, geometry: Geometry
) -> dict[tuple[int, int], Array]:
    """Draw one group's windows and return ``{(block, tau): features}``, block 0 the windows whole.

    Each window has its own stream: its trials, then where its blocks start. The blocks are
    nested, the smaller inside the larger, so a window thinned more has lost what it lost before.
    """
    slots = geometry.T_seconds // SUBPATH_TAU_ROBUSTNESS
    if geometry.T_seconds % SUBPATH_TAU_ROBUSTNESS or slots <= BLOCKS[-1]:
        raise ValueError(
            f"T = {geometry.T_seconds} s does not hold the blocks on the 15-second grid"
        )
    rows: dict[tuple[int, int], list[Array]] = {
        (block, tau): [] for block in (0, *BLOCKS) for tau in TAUS
    }
    for index, child in enumerate(seed_seq.spawn(n_windows)):
        rng = np.random.default_rng(child)
        x = rng.binomial(200, 0.5, size=(geometry.T_seconds, geometry.n_eggs)).astype(np.float32)
        first = int(rng.integers(0, slots - BLOCKS[-1] + 1))
        for block in (0, *BLOCKS):
            window = thinned_window(x, block=block, first=first)
            if index == 0 and shares(window) != ((slots - block) / slots,) * 2:
                raise RuntimeError(
                    f"a block of {block} gave shares {shares(window)}, not the arm's"
                )
            for tau in TAUS:
                rows[block, tau].append(window_feature(window, tau=tau, depth=geometry.depth))
    return {key: np.vstack(features) for key, features in rows.items()}


def _mixed(features: dict[tuple[int, int], Array], block: int, share: float, tau: int) -> Array:
    """Return a group's features with its first ``share`` of windows thinned by ``block``."""
    whole = features[0, tau]
    if block == 0 or share == 0.0:
        return whole
    n_thin = math.ceil(share * whole.shape[0])
    return np.vstack([features[block, tau][:n_thin], whole[n_thin:]])


def run_replicate(r: int, *, geometry: Geometry, seed: int = SEED) -> dict[str, Any]:
    """Run replicate ``r``: every arm's p under each statistic, on one set of draws."""
    clock = time.perf_counter()
    ev_seq, bl_seq, test_seq = np.random.SeedSequence(seed, spawn_key=(r,)).spawn(3)
    events = group_features(ev_seq, geometry.m_events, geometry=geometry)
    baselines = group_features(
        bl_seq, geometry.m_events * geometry.n_baseline_per_event, geometry=geometry
    )
    test_seed = int(test_seq.generate_state(1, dtype=np.uint32)[0])
    p: dict[str, dict[str, float]] = {}
    for arm in arms():
        p[arm.name] = {}
        for kernel, tau in product(KERNELS, TAUS):
            result = run_test_a_on_features(
                _mixed(events, arm.block, arm.events, tau),
                _mixed(baselines, arm.block, arm.baselines, tau),
                depth=geometry.depth,
                T_seconds=geometry.T_seconds,
                c_phi=C_PHI,
                kernel=kernel,  # type: ignore[arg-type]
                B=geometry.B,
                seed=test_seed,
                exploratory_reason=_REASON,
            )
            p[arm.name][f"{kernel}/tau{tau}"] = float(result.p_value)
    return {"r": r, "p": p, "seconds": time.perf_counter() - clock}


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


def rate_table(rows: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Return each arm's rejection shares under each statistic."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for arm in arms():
        out[arm.name] = {}
        for statistic in statistics():
            p = np.array([row["p"][arm.name][statistic] for row in rows], dtype=np.float64)
            k = int(np.sum(p < ALPHA))
            lo, hi = wilson_ci(k, int(p.size))
            out[arm.name][statistic] = {
                "p_below_0_05": k / p.size,
                "wilson_95": [lo, hi],
                "p_below_0_005": float(np.mean(p < ALPHA / 10)),
            }
    return out


def apply_rule(table: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Apply the design's rule, fixed before any replicate (design note 2026-11-12).

    A statistic holds in an arm when its share of p < 0.05 is at most :data:`HOLD`. The bound is
    the largest block at which all four hold under total imbalance in both directions, and hold at
    every smaller block. :data:`TOLERANCE` maps it to a tolerance; a bound of the smallest block,
    or none, goes back to the owner. The owner chooses; this reports what the rule reads.
    """

    def holds(arm: str) -> bool:
        return all(cell["p_below_0_05"] <= HOLD for cell in table[arm].values())

    holding = {
        block: all(holds(f"{group} thinned {block}/60") for group in ("events", "baselines"))
        for block in BLOCKS
    }
    bound = 0
    for block in BLOCKS:
        if not holding[block]:
            break
        bound = block
    return {
        "reference_holds": holds("reference"),
        "holds_at_block": {str(block): ok for block, ok in holding.items()},
        "bound_block": bound,
        "tolerance": TOLERANCE.get(bound, "the owner's: the bound is tighter than ±0.05"),
        "prevalence_holds": {
            f"{share:.0%}": holds(f"{share:.0%} of events thinned {BLOCKS[-1]}/60")
            for share in PREVALENCE
        },
    }


def compose(
    records: Path, *, geometry: Geometry = REGISTERED, n_replicates: int = N_REPLICATES
) -> dict[str, Any]:
    """Read a complete set of records into the rate table and the rule's reading."""
    rows, commit = read_records(records, geometry=geometry, n_replicates=n_replicates)
    table = rate_table(rows)
    return {
        "commit": commit,
        "design": design_record(geometry, n_replicates),
        "rates": table,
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
        print(f"{args.replicates} tasks, {len(arms())} arms, {len(statistics())} statistics")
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
