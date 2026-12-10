r"""How often a calibrated pipeline fails §6.8.1's arms read on their underlying streams at split levels.

Amendment 2026-11-26 (fourth entry) has §6.8.1's and §6.8.2's Test-A arm read Test A's three
underlying p-values (the central window's, the period rule's sign-keeping and sign-flipping
halves') each at α/3, and the Phase-5 arm its two readings' at α/2. Its target was that a
calibrated pipeline fail an arm about as often as before, up to about 0.09
(``docs/phase6_diagnostics.md`` 2026-09-27), and it owed a measurement, since the streams are not
independent: the halves share their permutations and the central window lies inside the event's
registered period. This driver measures it, reading no archive file.

**A replicate.** The tuning set's planned events at the headline T (41 on the 2026-09-26 registry
snapshot), each on its egg-host roster from the central battery calibration's ``tuning``
geometry. Every trial is a Binomial(200, ½) draw. An event's registered windows are drawn once,
as the period rule's tiles (:func:`study1_period_rule.schedules`), and §5.3's central window is
cut from the block that holds it, so the two rules read the same seconds; its five shadow
schedules and the central window's ten baselines are drawn on its roster. Then, at B = 10,000 and
c = 0.5: Test A's central p (``run_test_a_on_features``), the period rule's two halves' p
(``run_period_test``), Phase 5's central M_b joint headline p (``run_phase5``) and the period
reading's p (``period_phase5_test``).

**The arms.** From the pool of replicates, :data:`ARMS_RESAMPLED` arms of 200 are drawn without
replacement (:func:`arm_rates`), and each is read three ways: the amended reading (each stream at α over the streams,
:func:`gcpsig.controls.runners.pseudorandom_substrate.split_level_arm`), every stream at the full α,
and the pre-amendment reading (the central stream alone at α). A reading's false-block rate is the
share of arms it fails.

**Reading.** No line: it measures the amendment's target and reports beside it each stream's pool
K–S p (its calibration), the streams' Spearman correlations, and the resampling's standard error.
Resampling arms from a finite pool reads the pool's joint law; with :data:`REPLICATES` replicates
its own sampling error is reported by splitting the pool in halves.

**Model choices, stated.** Binomial null trials, every second valid; a shadow and a baseline carry
their event's roster; rosters from the egg-host file's open periods at the event's start, the
central calibration's tuning geometry; Phase 5's rosters differ across events, so its run declares
the shortfall (§6.7).

**The replication** (the owner's decision of 2026-11-27, fixed here before any replicate). The
first 2,000 replicates read the flip half below 0.05 in 0.058 of them, z ≈ 1.6 against 0.05
(``docs/phase6_diagnostics.md`` 2026-11-27). 2,000 fresh replicates run at replicate numbers 2,000
to 3,999 (``plan --first 2000``): new seeds under the same scheme, independent of the first, which
stand as recorded. The flip half's excess is read as **replicated** if the fresh pool's count below
0.05 fails a one-sided exact binomial test against Binomial(2000, 0.05) at 0.05, and as **not
replicated** otherwise (:func:`flip_reading`). The arms on the fresh pool and on all 4,000
(``compose`` given both plans and both record directories) are reported beside it.

**The re-measurement under the standardised construction** (the owner's decision of 2026-11-27,
fixed here before any replicate). Amendment 2026-11-27 reads each window's Phase 5 triple against
its own null. 2,000 replicates at numbers 4,000 to 5,999 (``plan --first 4000
--phase5-null-draws 1000 --block 5``) read Phase 5 so, Test A as before; the Phase-5 arm's
false-block rate under the split levels is reported against amendment 2026-11-26 (fourth entry)'s
target of about 0.09, with no line, and its Test-A streams beside the first pools'. The first two
plans carry no ``phase5_null_draws`` and read the registered triple, as they ran; a composition
refuses to pool plans that read Phase 5 differently.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    plan     --registry pred_formal.html --central-plan plan_resize.json --out plan.json
    count    --plan plan.json
    task     --plan plan.json --index k --out records/
    compose  --plan plan.json --records records/ --out size.json

**The period rule's geometry, stated (amendment 2026-12-09, seventh entry).** Its tiles are every
tile of each event's schedule (:func:`study1_period_rule.schedules`), each shadow drawn on its own:
the rule as it stood before amendment 2026-12-09 (seventh entry)'s read-once pass, and the rates
recorded above were measured on that. Nothing here feeds §9.2's floors, §6.8.6's period arm or
§6.8.7's period reading, so it is kept as measured. The period halves' null rates under each
geometry, and this arm's reading of them on the tuning set, are measured in
``docs/phase3_diagnostics.md`` 2026-12-09 (third entry), on a harness of its own.

References
----------
- ``docs/pre_registration.md`` §6.8.1, §6.8.2; ``docs/amendments.md`` 2026-11-26 (fourth entry).
- ``docs/phase6_diagnostics.md`` 2026-09-27 (the single stream's arm size).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import binomtest, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_period_rule as period_driver

from gcpsig.acquisition.registry import parse_registry_html
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import run_provenance, start_state
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.pseudorandom_substrate import split_level_arm
from gcpsig.controls.runners.uniformity import null_stream_rule
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.network.period import period_phase5_test, tile_triple
from gcpsig.network.phase5 import run_phase5
from gcpsig.paths.features import window_feature
from gcpsig.paths.window import Window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.test_a import run_test_a_on_features

F64 = npt.NDArray[np.float64]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112701
C_PHI: Final[float] = 0.5
TAU: Final[int] = 3
DEPTH: Final[int] = 5
T: Final[int] = 900
B: Final[int] = 10_000
BASELINES: Final[int] = 10
REPLICATES: Final[int] = 2_000
BLOCK: Final[int] = 20
ARM_REPLICATES: Final[int] = 200
ARMS_RESAMPLED: Final[int] = 20_000
ALPHA: Final[float] = 0.05
TEST_A_STREAMS: Final[tuple[str, ...]] = ("central", "keep", "flip")
PHASE5_STREAMS: Final[tuple[str, ...]] = ("p5_central", "p5_period")
REGISTERED: Final[str] = (
    "the first pools of the split levels' measurement read the registered Phase 5 triple, as they "
    "ran before amendment 2026-11-27"
)
SHORTFALL: Final[str] = (
    "synthetic measurement of the null controls' split levels: every event's window and its "
    "baselines are on the event's own egg-host roster, so the counts differ across events"
)


def _seq(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([SEED, *parts])


def _int_seed(*parts: int) -> int:
    return int(_seq(*parts).generate_state(1)[0])


# --- the geometry ------------------------------------------------------------------------------


def tuning_geometry(registry_html: str, central_plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return each planned tuning event's roster and the period rule's schedule of it.

    Raises
    ------
    ValueError
        If an event has no roster in the central plan's tuning geometry.
    """
    registry = parse_registry_html(registry_html)
    planned = [
        w.event_id for w in plan_event_windows(registry, durations=LOCKED_DURATIONS).of("tuning", T)
    ]
    raw = next(g for g in central_plan["geometries"] if g["name"] == "tuning")
    rosters = {int(e["event_id"]): [int(x) for x in e["eggs"]] for e in raw["events"]}
    missing = [e for e in planned if e not in rosters]
    if missing:
        raise ValueError(f"events {missing} have no roster in the tuning geometry")
    by_id = {e.id: e for e in registry.events}
    windows = [
        EventWindow(e, pd.Timestamp(s), pd.Timestamp(t + timedelta(seconds=1)))
        for e in planned
        for s, t in by_id[e].windows
    ]
    out = []
    for schedule in period_driver.schedules(windows):
        out.append({"eggs": rosters[schedule.event_id], "schedule": asdict(schedule)})
    return out


def _schedule(raw: Mapping[str, Any]) -> Any:
    return period_driver.Schedule(
        event_id=int(raw["event_id"]),
        year=int(raw["year"]),
        registered_seconds=int(raw["registered_seconds"]),
        blocks=tuple(
            period_driver.Block(
                tiles=int(b["tiles"]),
                offset=int(b["offset"]),
                registered=(int(b["registered"][0]), int(b["registered"][1])),
            )
            for b in raw["blocks"]
        ),
        central_block=int(raw["central_block"]),
    )


# --- one replicate -----------------------------------------------------------------------------

_ORIGIN = datetime(1999, 1, 1, tzinfo=UTC)


def _window(sums: npt.NDArray[np.float32], eggs: Sequence[int]) -> Window:
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=_ORIGIN,
        duration_seconds=int(sums.shape[0]),
        egg_ids=tuple(eggs),
        trial_sums=np.ascontiguousarray(sums),
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=tuple(eggs),
    )


def _draw(seconds: int, n: int, seq: np.random.SeedSequence) -> npt.NDArray[np.float32]:
    return np.random.default_rng(seq).binomial(200, 0.5, size=(seconds, n)).astype(np.float32)


def _tiles(sums: npt.NDArray[np.float32], tiles: int) -> list[npt.NDArray[np.float32]]:
    return [sums[i * T : (i + 1) * T] for i in range(tiles)]


def run_replicate(
    geometry: Sequence[Mapping[str, Any]],
    r: int,
    *,
    null_draws: int | None = None,
    exploratory_reason: str | None = None,
) -> dict[str, float]:
    """Draw one replicate and return its five underlying p-values and the two combinations.

    ``null_draws`` is Phase 5's construction: ``None`` the registered triple, as the first pools
    read it, or the draws each window's triple is read against (amendment 2026-11-27); fewer than
    §6.7's need ``exploratory_reason``.
    """
    reason = REGISTERED if null_draws is None else exploratory_reason
    events, baselines, event_windows, baseline_windows = [], [], [], []
    period_blocks, triple_blocks = [], []
    for k, entry in enumerate(geometry):
        eggs, schedule = entry["eggs"], _schedule(entry["schedule"])
        n = len(eggs)
        schedules_tiles: list[list[npt.NDArray[np.float32]]] = []
        for s in range(pr.SCHEDULES_PER_BLOCK):
            tiles = []
            for j, block in enumerate(schedule.blocks):
                sums = _draw(block.tiles * T, n, _seq(r, k, s, j))
                if s == 0 and j == schedule.central_block:
                    a = schedule.central_first
                    centre = _window(sums[a : a + T], eggs)
                    event_windows.append(centre)
                    events.append(window_feature(centre, tau=TAU, depth=DEPTH))
                tiles.extend(_tiles(sums, block.tiles))
            schedules_tiles.append(tiles)
        features = np.stack(
            [
                np.stack([window_feature(_window(t, eggs), tau=TAU, depth=DEPTH) for t in tiles])
                for tiles in schedules_tiles
            ]
        )
        period_blocks.append(features)
        triple_blocks.append(
            np.stack(
                [
                    np.stack(
                        [
                            tile_triple(
                                _window(t, eggs), null_draws=null_draws, exploratory_reason=reason
                            )
                            for t in tiles
                        ]
                    )
                    for tiles in schedules_tiles
                ]
            )
        )
        for b in range(BASELINES):
            window = _window(_draw(T, n, _seq(r, k, 100 + b)), eggs)
            baseline_windows.append(window)
            baselines.append(window_feature(window, tau=TAU, depth=DEPTH))
    central = run_test_a_on_features(
        np.asarray(events),
        np.asarray(baselines),
        depth=DEPTH,
        T_seconds=T,
        c_phi=C_PHI,
        kernel="linear",
        B=B,
        seed=_int_seed(r, 900_001),
    )
    block = pr.block_sums(period_blocks, pr.feature_groups(DEPTH)).at_c(C_PHI, depth=DEPTH)
    period = pr.run_period_test(block, depth=DEPTH, n_permutations=B, seed=_int_seed(r, 900_002))
    phase5 = run_phase5(
        event_windows,
        baseline_windows,
        B=B,
        seed=_int_seed(r, 900_003),
        active_set_shortfall_reason=SHORTFALL,
        null_draws=null_draws,
        exploratory_reason=reason,
    )
    p5_period = period_phase5_test(triple_blocks, n_permutations=B, seed=_int_seed(r, 900_004))
    combined_a, _ = pr.combined_p(float(central.p_value), period.p_pair)
    combined_5, _ = pr.combined_p(float(phase5.joint_headline.p_value), p5_period.p)
    return {
        "central": float(central.p_value),
        "keep": float(period.p_keep),
        "flip": float(period.p_flip),
        "combined_a": float(combined_a),
        "p5_central": float(phase5.joint_headline.p_value),
        "p5_period": float(p5_period.p),
        "combined_5": float(combined_5),
    }


# --- the plan, the tasks and the composition ---------------------------------------------------


@dataclass(frozen=True)
class Task:
    """A block of replicates."""

    first: int
    count: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return f"block_{self.first:05d}"


def tasks(design: Mapping[str, Any]) -> list[Task]:
    """Return the task table: the plan's block of replicates a task, numbered from its first."""
    first, n = int(design.get("first_replicate", 0)), int(design["replicates"])
    block = int(design.get("block", BLOCK))
    return [Task(first + a, min(block, n - a)) for a in range(0, n, block)]


def flip_reading(rows: Sequence[Mapping[str, float]], level: float = ALPHA) -> dict[str, Any]:
    """Return the replication's reading of the flip half: its count below 0.05 against the binomial."""
    count = sum(r["flip"] < 0.05 for r in rows)
    p = float(binomtest(count, len(rows), 0.05, alternative="greater").pvalue)
    return {
        "count": count,
        "n": len(rows),
        "rate": count / len(rows),
        "binomial_p": p,
        "replicated": p < level,
    }


def design_record(
    geometry: list[dict[str, Any]],
    *,
    registry_sha256: str,
    central_sha256: str,
    replicates: int,
    first_replicate: int = 0,
    phase5_null_draws: int | None = None,
    block: int = BLOCK,
) -> dict[str, Any]:
    """Return what every record is computed under.

    A field at its first run's value is left out (``first_replicate`` 0, ``phase5_null_draws``
    ``None``, ``block`` :data:`BLOCK`), so the first run's plan reads as it was written.
    """
    record: dict[str, Any] = {
        "seed": SEED,
        "c_phi": C_PHI,
        "tau": TAU,
        "depth": DEPTH,
        "B": B,
        "baselines": BASELINES,
        "replicates": replicates,
        "registry_sha256": registry_sha256,
        "central_plan_sha256": central_sha256,
        "geometry": geometry,
    }
    if first_replicate:
        record["first_replicate"] = first_replicate
    if phase5_null_draws is not None:
        record["phase5_null_draws"] = phase5_null_draws
    if block != BLOCK:
        record["block"] = block
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def _fails(read: str, columns: Mapping[str, F64]) -> bool:
    if read == "split":
        return not split_level_arm(columns, alpha=ALPHA).passed
    if read == "full":
        return not all(null_stream_rule(v, alpha=ALPHA).passed for v in columns.values())
    first = next(iter(columns.values()))
    return not null_stream_rule(first, alpha=ALPHA).passed


def arm_rates(pool: Mapping[str, F64], *, arms: int, seed: int) -> dict[str, Any]:
    """Return each arm's false-block rate under each reading, from arms subsampled from the pool.

    ``single`` reads the arm's first stream alone at α, the reading before the amendment. An arm is
    200 replicates drawn without replacement: drawn with replacement, its duplicated values raised
    every reading's K–S failures, the central stream alone reading 0.111 where 200 independent
    uniform draws read 0.094; without, 0.082 (``docs/phase6_diagnostics.md`` 2026-11-27).

    ``se`` is the resampling's error given the pool, not the pool's own. Arms drawn from one pool
    share its deviation from uniform, so even exactly uniform streams read an arm's rate to about
    ±0.03 at 2,000 replicates and ±0.016 at 4,000 (2026-11-27, second entry).
    """
    n = len(next(iter(pool.values())))
    rng = np.random.default_rng(seed)
    families = {"test_a": TEST_A_STREAMS, "phase5": PHASE5_STREAMS}
    counts = {f: dict.fromkeys(("split", "full", "single"), 0) for f in families}
    for _ in range(arms):
        idx = rng.choice(n, ARM_REPLICATES, replace=False)
        for family, names in families.items():
            columns = {name: pool[name][idx] for name in names}
            for read in counts[family]:
                counts[family][read] += _fails(read, columns)
    return {
        family: {
            read: {"rate": c / arms, "se": float(np.sqrt((c / arms) * (1 - c / arms) / arms))}
            for read, c in reads.items()
        }
        for family, reads in counts.items()
    }


def compose(rows: Sequence[Mapping[str, float]]) -> dict[str, Any]:
    """Compose the replicates into each reading's false-block rate and the streams' calibration."""
    names = (*TEST_A_STREAMS, "combined_a", *PHASE5_STREAMS, "combined_5")
    pool = {name: np.asarray([r[name] for r in rows], dtype=np.float64) for name in names}
    half = len(rows) // 2
    rates = arm_rates(pool, arms=ARMS_RESAMPLED, seed=SEED + 1)
    halves = [
        arm_rates({k: v[sl] for k, v in pool.items()}, arms=ARMS_RESAMPLED // 4, seed=SEED + 2 + i)
        for i, sl in enumerate((slice(0, half), slice(half, None)))
    ]
    streams = (*TEST_A_STREAMS, *PHASE5_STREAMS)
    rho = spearmanr(np.column_stack([pool[s] for s in streams])).statistic
    return {
        "replicates": len(rows),
        "rates": rates,
        "rates_by_half": halves,
        "streams": {
            s: {
                "pool_ks_p": float(null_stream_rule(pool[s], alpha=ALPHA).ks.p_value),
                "below_005": float(np.mean(pool[s] < 0.05)),
            }
            for s in streams
        },
        "combined_below_005": {
            "test_a": float(np.mean(pool["combined_a"] < 0.05)),
            "phase5": float(np.mean(pool["combined_5"] < 0.05)),
        },
        "spearman": {
            f"{a}~{b}": float(rho[i, j])
            for i, a in enumerate(streams)
            for j, b in enumerate(streams)
            if i < j
        },
    }


def check_plans(plans: Sequence[Mapping[str, Any]]) -> None:
    """Refuse plans a composition cannot pool: another seed, one numbering twice, two constructions.

    Raises
    ------
    ValueError
        If a plan was written at another seed, two plans number their replicates alike, or the
        plans read Phase 5 under different constructions.
    """
    if any(int(p.get("seed", -1)) != SEED for p in plans):
        raise ValueError("a plan was not written at this seed")
    if len({int(p.get("first_replicate", 0)) for p in plans}) != len(plans):
        raise ValueError("two plans number their replicates alike")
    if len({p.get("phase5_null_draws") for p in plans}) != 1:
        raise ValueError("the plans read Phase 5 under different constructions")


def read_pool(design: Mapping[str, Any], records: Path) -> dict[str, Any]:
    """Return one plan's replicates, the commit they ran at and its design's digest.

    Raises
    ------
    ValueError
        If a task has no record, a record ran under another design or task, or the records name
        more than one commit.
    """
    digest = design_digest(design)
    rows: list[dict[str, float]] = []
    commits = set()
    for t in tasks(design):
        path = records / f"{t.name}.json"
        if not path.exists():
            raise ValueError(f"{t.name} has no record")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["design_sha256"] != digest or doc["task"] != asdict(t):
            raise ValueError(f"{t.name} ran under another design")
        rows.extend(doc["replicates"])
        commits.add(doc["provenance"]["git_head"])
    if len(commits) != 1:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}")
    return {"commit": commits.pop(), "design_sha256": digest, "rows": rows}


def main() -> int:
    """Write the plan, count its tasks, run one, or compose."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--registry", type=Path, required=True)
    plan.add_argument("--central-plan", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    plan.add_argument("--first", type=int, default=0)
    plan.add_argument("--phase5-null-draws", type=int, default=None)
    plan.add_argument("--block", type=int, default=BLOCK)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, action="append", required=True)
    composed.add_argument("--records", type=Path, action="append", required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        html = args.registry.read_bytes()
        central = args.central_plan.read_bytes()
        geometry = tuning_geometry(html.decode("utf-8", errors="replace"), json.loads(central))
        design = design_record(
            geometry,
            registry_sha256=hashlib.sha256(html).hexdigest(),
            central_sha256=hashlib.sha256(central).hexdigest(),
            replicates=REPLICATES if args.pilot is None else args.pilot,
            first_replicate=args.first,
            phase5_null_draws=args.phase5_null_draws,
            block=args.block,
        )
        write_exclusive(args.out, json.dumps(design).encode("utf-8"))
        tiles = sum(b["tiles"] for e in geometry for b in e["schedule"]["blocks"])
        print(f"{len(geometry)} events, {tiles} tiles, {len(tasks(design))} tasks -> {args.out}")
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        if len(args.plan) != len(args.records):
            sys.exit("refused: one --records directory a --plan")
        plan_docs = [json.loads(path.read_text(encoding="utf-8")) for path in args.plan]
        try:
            check_plans(plan_docs)
        except ValueError as refused:
            sys.exit(f"refused before reading: {refused}")
        try:
            pools = [read_pool(d, r) for d, r in zip(plan_docs, args.records, strict=True)]
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        rows = [r for pool in pools for r in pool["rows"]]
        out = {
            "pools": [{k: v for k, v in pool.items() if k != "rows"} for pool in pools],
            **compose(rows),
            "flip_by_pool": [flip_reading(pool["rows"]) for pool in pools],
        }
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print(json.dumps({"rates": out["rates"], "flip": out["flip_by_pool"]}, indent=1))
        return 0
    design = json.loads(args.plan.read_text(encoding="utf-8"))
    if int(design.get("seed", -1)) != SEED:
        sys.exit("refused: the plan was not written at this seed")
    table = tasks(design)
    if args.step == "count":
        print(len(table))
        return 0
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    try:
        heads = {start_state(Path(__file__)), start_state(Path(period_driver.__file__))}
        if len(heads) != 1:
            raise RuntimeError(f"the drivers name commits {sorted(heads)}")
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    started = datetime.now(UTC)
    clock = time.perf_counter()
    geometry = design["geometry"]
    draws = design.get("phase5_null_draws")
    replicates = [
        run_replicate(geometry, r, null_draws=None if draws is None else int(draws))
        for r in range(target.first, target.first + target.count)
    ]
    doc: dict[str, Any] = {
        "task": asdict(target),
        "design_sha256": design_digest(design),
        "replicates": replicates,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=heads.pop()
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"{target.name}: {doc['provenance']['wall_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
