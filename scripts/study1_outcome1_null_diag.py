r"""The period rule's null excess in the joint Outcome-1 run, diagnosed by four arms (tier B; a measurement).

**Why.** The joint Outcome-1 run's 400 pass (``scripts/study1_outcome1_joint.py``; Vanda 1727944,
composed by 1738399, seed 2026120741) read the period rule's Test A at 37 of 400 at 0.05 in its
null cell (0.0925, Wilson 95% [0.068, 0.125]), its p's not uniform. That cell was the first time
the rule was read with shadows that events share and with events that overlap. The hypothesis,
from the estimator's form and untested: ``study1_period_rule.block_statistics`` removes each tile's
own squared norm once, which is right only when every tile is distinct, so sharing biases the
observed statistic up against its permutation null. The owner chose this diagnosis on 2026-12-11.
Its design, fixed before any replicate, is ``docs/drafts/outcome1_null_period_diagnosis.md``
(Part 2, tier B); this driver implements it and nothing else.

**What a replicate reads.** Replicate r of the joint run: the same plan (its digest
:data:`JOINT_PLAN_DIGEST`), the same archive, the null cell only, the period rule's events only
(``Geometry.period_events``), Test A and Test B only. Every arm reads its statistic on the
permutation draws the joint run used, ``int_seed(5, ci, 1)`` with ``ci`` the null cell's index, as
``study1_parity_tree.run_set`` derives it from the source's ``seq``: the arms are paired by archive
and by permutation.

**The arms.** Events are read in X, shadows in Y; A is the replicate's archive (``JointSource``,
the null plant), F is fresh:

- ``AA``: both kinds of sharing, the joint run as it ran;
- ``AF``: the events' overlap only;
- ``FA``: the shadows' sharing only;
- ``FF``: no second shared between schedules.

**Fresh.** Schedule (kind, e, j) is read from an archive of its own (:class:`KeyedArchive`): the
joint run's generator, each 300-s block's network z and egg noise drawn by its key, the eggs
derived by ``egg_trial_sums`` under the null plant, keyed ``[SEED, tag, replicate, kind, e, j,
block]`` from this diagnosis's seed under tags of its own, so independent of every key the joint
run used. Each block is read at its true place in the archive, with its margins, so a fresh read
has the archive's law and keeps what its schedule shares with itself (adjacent blocks' margins),
and shares no second with any other schedule. The tree's own fresh draws (``TreeSource``,
``period.null_seconds``) are not used: they draw the binomial null, not this archive's Gaussian.

**The reading rule, fixed before any replicate** (the design note's Part 2):

- *D, read first; a run failing one is reported as failed, not read.* D1: arm AA reproduces the
  stored record of every replicate (``row.cells.null.period``): the p's (:data:`P_PARTS`) and
  ``test_b_p`` exactly, on every replicate; the statistic by part to a relative :data:`D1_RTOL`
  where both records were written on Vanda's IN nodes, and reported, not gated, elsewhere
  (:data:`D1_RULE`, the owner's decision of 2026-12-11, after the pilot and before any of the 400
  was read). D2: every replicate's record holds all four arms, each with its p's, ``test_b_p``,
  the pair, the statistics and the permutation summary.
- *R, per arm.* R1: the rejection share at 0.05 and at 0.01 of Test A's whole, its pair reading
  (``parity.pair`` of even and odd) and Test B, each with its 95% Wilson interval; the KS distance
  of the whole's p's from uniform, with its p, and their mean. R2: the paired differences
  r_AA − r_AF, r_AA − r_FA, r_AF − r_FF and r_FA − r_FF of the whole at 0.05, each with a paired
  bootstrap 95% interval over replicates (:data:`BOOTSTRAP` resamples). R3: each arm's whole
  statistic's standardised excess over its own permutation null, (observed − mean of the B
  permuted) / their SD, as its mean over replicates with a bootstrap interval.
- *S, the statements* (the whole at 0.05): S1, "Shared shadows add to the excess" only if
  r_AA − r_AF's interval lies above 0; S2, "Overlapping events add to the excess" only if
  r_AA − r_FA's does; else "Not resolved". S3, "With no seconds shared between schedules the rule
  holds its level" only if r_FF's Wilson interval contains 0.05, "An excess remains with nothing
  shared, so sharing does not explain it all" if it lies above 0.05. Nothing else is stated.

It is a dated measurement: it moves no cut, floor, rule, construction or protocol text.

**Choices the note leaves to the build, stated.** A rejection at a level is p < level, as the
joint run's compose reads its R7 (at B = 10,000 no permutation p equals 0.05 or 0.01, nor does a
pair). R3's SD is the B draws' sample SD (``ddof=1``). One bootstrap draw of replicate indices
serves R2's four differences and R3's four means. S3 states nothing when r_FF's interval lies
wholly below 0.05: the note fixes no wording for it.

Seed 2026121141, fixed here before any replicate (amendment 2026-10-08), spread by
``SeedSequence([SEED, tag, …])``: :data:`_TAG_FRESH_Z` and :data:`_TAG_FRESH_EPS` key the fresh
archives, :data:`_TAG_BOOT` the bootstrap.

Usage::

    count --plan plan.json
    packs --plan plan.json --records DIR --packs N [--first K]
    task --plan plan.json --joint-records DIR --index r --out DIR
    compose --plan plan.json --joint-records DIR --records DIR --out result.json [--first K]

References
----------
- ``docs/drafts/outcome1_null_period_diagnosis.md`` (the design: arms, fresh reads, D, R, S, seed).
- ``docs/phase6_diagnostics.md`` 2026-12-12 (the 400 pass read: D1 and D2 hold; S1, S2 and S3 as
  fixed; the harness predates §5.3's read-once rule).
- ``docs/drafts/outcome1_joint_reach_design.md`` Part 1.3 (the sharing the joint run's null cell
  read) and ``scripts/study1_outcome1_joint.py`` (the archive, the source, the plan, the records).
- ``scripts/study1_parity_tree.py`` ``run_set`` (how the period rule is read) and
  ``scripts/study1_period_rule.py`` ``block_statistics`` (the estimator the hypothesis names).
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
  *JASA* 22, 209–212 (R1's intervals, via ``wilson_ci``).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint as joint
import study1_outcome1_joint_probe as probe
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import (
    cost_of,
    run_provenance,
    source_state,
    start_state,
    unmoved,
)
from gcpsig.controls.runners.event_set_calibration import _c_weights, wilson_ci

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded in every record and the result.
SEED: Final[int] = 2026121141
#: The joint run's plan, as its records name it (``joint.digest``): every record of its 400 pass.
JOINT_PLAN_DIGEST: Final[str] = "f3c6c023da34910d95e6d12bb1a32b3502fe5d6317d83a3fc9bc51ccb72c65fc"
#: (arm, where its events are read, where its shadows are read): A the archive, F fresh.
ARMS: Final[tuple[tuple[str, str, str], ...]] = (
    ("AA", "A", "A"),
    ("AF", "A", "F"),
    ("FA", "F", "A"),
    ("FF", "F", "F"),
)
ARM_NAMES: Final[tuple[str, ...]] = tuple(a[0] for a in ARMS)
#: The period rule's Test-A p's a record holds, as ``parity.read_parity`` names them.
P_PARTS: Final[tuple[str, ...]] = ("whole", "even", "odd", "maxt")
#: The statistic's parts, as ``parity.read_parity`` names them.
STAT_PARTS: Final[tuple[str, ...]] = ptree.PARTS
#: D1's tolerance on the statistic, relative to the larger of the two, where it is gated.
D1_RTOL: Final[float] = 1e-12
#: The hosts D1's statistic is gated between: Vanda's IN nodes, the whole host name. The pilot
#: (Vanda 1738649, 1738775, 1738783 and 1738982, 2026-12-11) found the statistic byte-equal between
#: IN nodes and 3e-10 to 1.1e-8 off against records Atlas wrote, all in the even half, whose
#: coordinates carry a null mean so that its MMD² is a small difference of large kernel sums, and
#: the CPU orders the sum. A CN node is not shown to sum as an IN node does, so it is read as foreign.
STRICT_HOST: Final[re.Pattern[str]] = re.compile(r"IN-\d+")
#: D1 as the owner decided it on 2026-12-11, after the pilot and before any of the 400 was read.
D1_RULE: Final[str] = (
    "Arm AA against the joint run's stored record of every replicate. The p's (whole, even, odd, "
    "maxt) and test_b_p must equal it exactly on every replicate. Each part's statistic must be "
    f"within a relative {D1_RTOL:g} of it where the stored record and the diagnosis record were "
    "both written on Vanda IN nodes (each host matching ^IN-\\d+$); elsewhere the statistic is "
    "reported, not gated: each replicate's host pair and each part's relative and absolute offset. "
    "A statistic missing, or not a finite number, fails on any host. D1 holds when every "
    "replicate read meets both rules."
)
#: R1's levels.
LEVELS: Final[tuple[float, ...]] = (0.05, 0.01)
#: The level the differences and the statements read the whole at.
READ_LEVEL: Final[float] = 0.05
#: R2's paired differences: (first arm, second arm).
DIFFERENCES: Final[tuple[tuple[str, str], ...]] = (
    ("AA", "AF"),
    ("AA", "FA"),
    ("AF", "FF"),
    ("FA", "FF"),
)
BOOTSTRAP: Final[int] = 10_000
#: The statements fixed in the design note (Part 2, S).
NOT_RESOLVED: Final[str] = "Not resolved"
S1_RESOLVED: Final[str] = "Shared shadows add to the excess"
S2_RESOLVED: Final[str] = "Overlapping events add to the excess"
S3_HOLDS: Final[str] = "With no seconds shared between schedules the rule holds its level"
S3_EXCESS: Final[str] = "An excess remains with nothing shared, so sharing does not explain it all"
# Seed tags, under SEED (tier B's own: 21-23, clear of tier A's companion simulation).
_TAG_FRESH_Z: Final[int] = 21
_TAG_FRESH_EPS: Final[int] = 22
_TAG_BOOT: Final[int] = 23
#: A fresh read's kind, in its key.
KIND_EVENT: Final[int] = 0
KIND_SHADOW: Final[int] = 1


# ---------------------------------------------------------------------------
# Fresh reads
# ---------------------------------------------------------------------------


class KeyedArchive(joint.Archive):
    """The joint run's generator (``joint.Archive``) under keys of its own.

    Block b's null network z is drawn from ``SeedSequence([*z_key, b + KEY_LEAD])`` and its eggs'
    noise from ``SeedSequence([*eps_key, b + KEY_LEAD])``, by the very draws ``joint.Archive``
    makes. Under the joint run's keys (:meth:`of_joint_run`) it is that replicate's archive; under
    :meth:`fresh`'s it is an archive of one schedule's own.
    """

    def __init__(self, rep: int, z_key: Sequence[int], eps_key: Sequence[int]) -> None:
        super().__init__(rep)
        self.z_key = tuple(int(k) for k in z_key)
        self.eps_key = tuple(int(k) for k in eps_key)

    @classmethod
    def of_joint_run(cls, rep: int) -> KeyedArchive:
        """Return replicate ``rep``'s archive under the joint run's own keys."""
        return cls(rep, (joint.SEED, joint._TAG_Z, rep), (joint.SEED, joint._TAG_EPS, rep))

    @classmethod
    def fresh(cls, rep: int, kind: int, e: int, j: int) -> KeyedArchive:
        """Return the archive schedule (``kind``, ``e``, ``j``) of replicate ``rep`` is read from."""
        own = (rep, kind, e, j)
        return cls(rep, (SEED, _TAG_FRESH_Z, *own), (SEED, _TAG_FRESH_EPS, *own))

    def z0(self, first_block: int, n_blocks: int) -> F64:
        """Return the null network z of ``n_blocks`` blocks from ``first_block``, per second."""
        out = np.empty(n_blocks * joint.STRIDE)
        for i in range(n_blocks):
            seq = np.random.SeedSequence([*self.z_key, joint._key(first_block + i)])
            out[i * joint.STRIDE : (i + 1) * joint.STRIDE] = np.random.default_rng(
                seq
            ).standard_normal(joint.STRIDE)
        return out

    def eps(self, first_block: int, n_blocks: int) -> F64:
        """Return the eggs' noise ε of ``n_blocks`` blocks, ``(seconds, eggs)``."""
        out = np.empty((n_blocks * joint.STRIDE, joint.N_EGGS))
        for i in range(n_blocks):
            seq = np.random.SeedSequence([*self.eps_key, joint._key(first_block + i)])
            out[i * joint.STRIDE : (i + 1) * joint.STRIDE] = np.random.default_rng(
                seq
            ).standard_normal((joint.STRIDE, joint.N_EGGS))
        return out


class FreshSource:
    """The fresh reads of one replicate: each schedule from an archive of its own, at its places.

    ``e`` indexes the plan's schedules, as ``JointSource`` does. An event's block is read where
    ``JointSource.event`` reads it, a shadow's where ``JointSource.shadow`` does, each from
    :meth:`KeyedArchive.fresh` of its own (kind, e, j) under the null plant.
    """

    def __init__(self, geometry: joint.Geometry, rep: int) -> None:
        self.geometry, self.rep = geometry, rep
        self.null = joint.Plant([])
        self.max_miss = 0.0
        self.seconds_read = 0

    def _read(self, archive: KeyedArchive, first: int, n: int) -> F32:
        sums, miss = joint.egg_trial_sums(archive, self.null, first, n)
        self.max_miss = max(self.max_miss, miss)
        self.seconds_read += n
        return sums

    def event(self, e: int, k: int) -> F32:
        """Return event ``e``'s block ``k`` from the event's own archive."""
        first, n = self.geometry.blocks[e][k]
        return self._read(KeyedArchive.fresh(self.rep, KIND_EVENT, e, 0), first, n)

    def shadow(self, j: int, e: int, k: int) -> F32:
        """Return block ``k`` moved by the event's j-th shadow week, from that shadow's archive.

        Raises
        ------
        ValueError
            If the schedule has no shadows (the period rule does not read it).
        """
        weeks = self.geometry.shadow_weeks[e]
        if weeks is None:
            raise ValueError(f"schedule {e} has no shadows: the period rule does not read it")
        first, n = self.geometry.blocks[e][k]
        archive = KeyedArchive.fresh(self.rep, KIND_SHADOW, e, j)
        return self._read(archive, first + joint.WEEK * weeks[j], n)


# ---------------------------------------------------------------------------
# One replicate's four arms
# ---------------------------------------------------------------------------


def read_arm(
    events: stage2.ScheduleStats,
    shadows: Sequence[stage2.ScheduleStats],
    pplan: stage2.Plan,
    *,
    seed: int,
    n_perm: int,
) -> dict[str, Any]:
    """Return one arm's period reading, as ``run_set`` reads it, with its whole's null summary.

    The p's, statistics and groups are ``ptree.period_reading``'s on ``ptree.period_groups``'
    draws. The whole's permuted statistics are those ``parity.read_parity`` counts its p on, each
    group at its level's weight; their mean and sample SD are R3's.

    Raises
    ------
    RuntimeError
        If the whole's draws do not give the whole's p back: R3 would not read the null the p read.
    """
    observed, permuted = ptree.period_groups(events, shadows, pplan, seed=seed, n_perm=n_perm)
    if permuted is None:
        raise RuntimeError("the period groups came back without their permutations")
    reading = ptree.period_reading(observed, permuted)
    weights = np.repeat(_c_weights(parity.C_PHI, observed.size // 2), 2)
    draws = (np.asarray(permuted, dtype=np.float64) * weights).sum(axis=1)
    whole = float(reading["statistic"]["whole"])
    p_whole = (1.0 + int(np.sum(draws >= whole))) / (draws.size + 1.0)
    if p_whole != float(reading["p"]["whole"]):
        raise RuntimeError(
            f"the whole's draws give p {p_whole}, the reading {reading['p']['whole']}"
        )
    p = {part: float(reading["p"][part]) for part in P_PARTS}
    return {
        "p": p,
        "pair": parity.pair(p["even"], p["odd"]),
        "test_b_p": float(reading["test_b_p"]),
        "statistic": {part: float(reading["statistic"][part]) for part in STAT_PARTS},
        "groups": [float(g) for g in reading["groups"]],
        "null_whole": {
            "mean": float(draws.mean()),
            "sd": float(draws.std(ddof=1)),
            "B": int(draws.size),
        },
    }


def run_arms(raw: Mapping[str, Any], rep: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return replicate ``rep``'s four arms, and the steps' process seconds and reads.

    The archive's reads are the joint run's own: its ``JointSource`` at the null cell, the period
    rule's schedules, the plan restricted to them, as ``run_set`` builds each. The fresh reads are
    :class:`FreshSource`'s at the same places.
    """
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    source = joint.JointSource(geometry, plan.geometry, rep, joint.plants(joint.plan_calendar(raw)))
    fresh = FreshSource(geometry, rep)
    rows = geometry.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    ci = source.index(joint.NULL)
    seed = int(source.seq(5, ci, 1).generate_state(1, dtype=np.uint32)[0])
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = now - clock
        clock = now

    def shadow_of(read: Callable[[int, int, int], F32], j: int) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return read(j, rows[e], k)

        return draw

    def event_of(read: Callable[[int, int], F32]) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return read(rows[e], k)

        return draw

    def archive_event(e: int, k: int) -> F32:
        return source.event(ci, e, k)

    shadows = {
        "A": [
            ptree.schedule_stats(pplan, shadow_of(source.shadow, j)) for j in range(ptree.SHADOWS)
        ]
    }
    lap("archive_shadows")
    events = {"A": ptree.schedule_stats(pplan, event_of(archive_event))}
    lap("archive_events")
    shadows["F"] = [
        ptree.schedule_stats(pplan, shadow_of(fresh.shadow, j)) for j in range(ptree.SHADOWS)
    ]
    lap("fresh_shadows")
    events["F"] = ptree.schedule_stats(pplan, event_of(fresh.event))
    lap("fresh_events")
    arms: dict[str, Any] = {}
    for name, x, y in ARMS:
        arms[name] = read_arm(events[x], shadows[y], pplan, seed=seed, n_perm=plan.geometry.B)
        lap(f"test_{name}")
    reads = {
        "permutation_seed": seed,
        "period_schedules": len(rows),
        "archive_max_miss": source.max_miss,
        "fresh_max_miss": fresh.max_miss,
        "archive_seconds_read": source.seconds_read,
        "fresh_seconds_read": fresh.seconds_read,
    }
    return arms, {"seconds": seconds, "reads": reads}


# ---------------------------------------------------------------------------
# D1: arm AA against the joint run's stored record
# ---------------------------------------------------------------------------


def _number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _mapping(row: Row, key: str) -> Row:
    value = row.get(key)
    return value if isinstance(value, Mapping) else {}


def _offset(a: object, b: object) -> float:
    """Return |a − b| relative to the larger, ``inf`` unless both are finite numbers."""
    if not (
        isinstance(a, (int, float))
        and isinstance(b, (int, float))
        and not isinstance(a, bool)
        and not isinstance(b, bool)
        and math.isfinite(a)
        and math.isfinite(b)
    ):
        return math.inf
    return 0.0 if a == b else abs(a - b) / max(abs(a), abs(b))


def stored_period(joint_records: Path, raw: Mapping[str, Any], rep: int) -> Row:
    """Return the joint run's stored period reading of replicate ``rep``'s null cell.

    Raises
    ------
    ValueError
        If the record is missing, was written under another plan, or does not hold the replicate's
        null-cell period reading.
    """
    path = joint_records / f"{joint.task_name('p3', rep)}.json"
    if not path.exists():
        raise ValueError(f"the joint run has no record {path.name}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("plan_sha256") != joint.digest(raw):
        raise ValueError(f"{path.name} was written under another plan")
    row = doc.get("row")
    if doc.get("kind") != "p3" or not isinstance(row, dict) or row.get("replicate") != rep:
        raise ValueError(f"{path.name} does not hold replicate {rep}'s Phase 3")
    try:
        period = row["cells"][joint.NULL]["period"]
    except (KeyError, TypeError) as missing:
        raise ValueError(f"{path.name} holds no null-cell period reading") from missing
    if not isinstance(period, dict):
        raise ValueError(f"{path.name} holds no null-cell period reading")
    return period


def d1_misses(arm: Row, stored: Row) -> tuple[list[str], float]:
    """Return the fields arm AA misses the stored reading in, and the statistic's largest offset.

    The p's (:data:`P_PARTS`) and ``test_b_p`` must be equal numbers; each part's statistic within
    :data:`D1_RTOL` of the stored one, relative to the larger. A field missing on either side is a
    miss; the offset is ``inf`` where a statistic is not a number.
    """
    misses: list[str] = []
    arm_p, stored_p = _mapping(arm, "p"), _mapping(stored, "p")
    exact = [(f"p.{part}", arm_p.get(part), stored_p.get(part)) for part in P_PARTS]
    exact.append(("test_b_p", arm.get("test_b_p"), stored.get("test_b_p")))
    for name, a, b in exact:
        if not (_number(a) and _number(b) and a == b):
            misses.append(name)
    largest = 0.0
    arm_s, stored_s = _mapping(arm, "statistic"), _mapping(stored, "statistic")
    for part in STAT_PARTS:
        offset = _offset(arm_s.get(part), stored_s.get(part))
        if not offset <= D1_RTOL:
            misses.append(f"statistic.{part}")
        largest = max(largest, offset)
    return misses, largest


# ---------------------------------------------------------------------------
# The task
# ---------------------------------------------------------------------------


def record_name(rep: int) -> str:
    """Return replicate ``rep``'s record file name."""
    return f"r{rep:04d}.json"


def _drivers() -> tuple[Path, ...]:
    return (
        Path(__file__),
        *(Path(str(m.__file__)) for m in (joint, probe, ptree, parity, stage2, period, tree)),
    )


def run_task(raw: Mapping[str, Any], joint_records: Path, rep: int, out: Path) -> Path | None:
    """Run replicate ``rep``'s four arms and write its record once; ``None`` if it is recorded.

    The joint run's stored reading is read first, so a replicate it does not hold computes
    nothing. The record holds the arms, D1 against that reading, each step's process seconds, the
    seed and the provenance (commit, host, wall time, peak memory).

    Raises
    ------
    ValueError
        If ``rep`` is off the plan, or the joint run's record of it is not this plan's
        (:func:`stored_period`).
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    n = int(raw["replicates"])
    if not 0 <= rep < n:
        raise ValueError(f"replicate {rep} is outside the plan's {n}")
    path = out / record_name(rep)
    if path.exists():
        return None
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the drivers name commits {sorted(commits)}")
    (commit,) = commits
    stored = stored_period(joint_records, raw, rep)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    arms, steps = run_arms(raw, rep)
    misses, largest = d1_misses(arms["AA"], stored)
    record = {
        "measurement": "study1_outcome1_null_diag",
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "joint_seed": joint.SEED,
        "replicate": rep,
        "arms": arms,
        "d1": {"held": not misses, "misses": misses, "largest_statistic_offset": largest},
        **steps,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    for d in _drivers():
        unmoved(commit, d)
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


def due_packs(
    replicates: int, done: set[str], n_packs: int, first: int | None = None
) -> list[list[int]]:
    """Return the replicates not yet recorded, dealt into ``n_packs`` lines.

    ``first`` keeps the replicates below it (a pilot).

    Raises
    ------
    ValueError
        If ``n_packs`` is below one.
    """
    if n_packs < 1:
        raise ValueError(f"a pack count is at least 1; got {n_packs}")
    upto = replicates if first is None else min(first, replicates)
    due = [r for r in range(upto) if record_name(r) not in done]
    return [due[i::n_packs] for i in range(min(n_packs, len(due)))]


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def _p_value(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 < x <= 1.0


def _finite(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def arm_faults(arm: object) -> list[str]:
    """Return what D2 finds missing or malformed in one arm's reading."""
    if not isinstance(arm, Mapping):
        return ["not a reading"]
    out = []
    p = arm.get("p")
    if not isinstance(p, Mapping) or not all(_p_value(p.get(k)) for k in P_PARTS):
        out.append("p")
    if not _p_value(arm.get("test_b_p")):
        out.append("test_b_p")
    pair = arm.get("pair")
    if not _p_value(pair) or (
        isinstance(p, Mapping)
        and all(_p_value(p.get(k)) for k in ("even", "odd"))
        and pair != parity.pair(float(p["even"]), float(p["odd"]))
    ):
        out.append("pair")
    statistic = arm.get("statistic")
    if not isinstance(statistic, Mapping) or not all(_finite(statistic.get(k)) for k in STAT_PARTS):
        out.append("statistic")
    null = arm.get("null_whole")
    if (
        not isinstance(null, Mapping)
        or not _finite(null.get("mean"))
        or not _finite(null.get("sd"))
        or not float(null["sd"]) > 0.0
    ):
        out.append("null_whole")
    return out


def check_d2(docs: Mapping[int, Row], upto: int) -> dict[str, Any]:
    """Return D2: every replicate recorded, each with all four arms whole."""
    failures = []
    for r in range(upto):
        doc = docs.get(r)
        if doc is None:
            failures.append(f"r{r}: no record")
            continue
        arms = doc.get("arms")
        if not isinstance(arms, Mapping) or set(arms) != set(ARM_NAMES):
            failures.append(f"r{r}: arms {sorted(arms) if isinstance(arms, Mapping) else arms}")
            continue
        for name in ARM_NAMES:
            faults = arm_faults(arms[name])
            if faults:
                failures.append(f"r{r} {name}: {', '.join(faults)}")
    return {"failures": failures[:20], "n_failures": len(failures), "held": not failures}


def host_class(host: object) -> str:
    """Return the class of the host a record names.

    ``IN`` (:data:`STRICT_HOST`, the whole name), ``CN``, ``cnode`` (Atlas), ``other``, or
    ``unknown`` where the record names no host.
    """
    if not isinstance(host, str):
        return "unknown"
    if STRICT_HOST.fullmatch(host):
        return "IN"
    if re.fullmatch(r"CN-\d+", host):
        return "CN"
    return "cnode" if host.startswith("cnode-") else "other"


def stored_host(joint_records: Path, rep: int) -> object:
    """Return the host the joint run's record of replicate ``rep`` names, ``None`` if none.

    Read after :func:`stored_period` has accepted the record.
    """
    path = joint_records / f"{joint.task_name('p3', rep)}.json"
    provenance = json.loads(path.read_text(encoding="utf-8")).get("provenance")
    return provenance.get("host") if isinstance(provenance, Mapping) else None


def d1_reading(
    arm: Row, stored: Row, *, strict: bool
) -> tuple[list[str], dict[str, dict[str, float | None]]]:
    """Return what D1 gates arm AA on against the stored reading, and each part's offsets.

    The p's and ``test_b_p`` are gated always, by :func:`d1_misses`. The statistic is gated by it
    too where ``strict``; elsewhere only a part missing or not finite on either side is. Each
    part's offsets, relative (to the larger) and absolute, are ``None`` where it is not a number.
    """
    misses, _ = d1_misses(arm, stored)
    arm_s, stored_s = _mapping(arm, "statistic"), _mapping(stored, "statistic")
    offsets: dict[str, dict[str, float | None]] = {}
    missing: list[str] = []
    for part in STAT_PARTS:
        a, b = arm_s.get(part), stored_s.get(part)
        if (
            isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and _finite(a)
            and _finite(b)
        ):
            offsets[part] = {"relative": _offset(a, b), "absolute": abs(a - b)}
        else:
            offsets[part] = {"relative": None, "absolute": None}
            missing.append(f"statistic.{part}")
    gated = [m for m in misses if not m.startswith("statistic.")]
    gated += [m for m in misses if m.startswith("statistic.")] if strict else missing
    return gated, offsets


def _largest(offsets: Mapping[str, Mapping[str, float | None]], kind: str) -> float:
    """Return the largest of the parts' ``kind`` offsets that are numbers, 0 if none is."""
    return max((v for o in offsets.values() if (v := o[kind]) is not None), default=0.0)


def check_d1(
    docs: Mapping[int, Row], upto: int, joint_records: Path, raw: Mapping[str, Any]
) -> dict[str, Any]:
    """Return D1 (:data:`D1_RULE`): arm AA of every replicate against the joint run's stored record.

    The statistic is gated (:func:`d1_reading`) only where both records' hosts are Vanda IN nodes
    (:data:`STRICT_HOST`), the stored one as the joint run's provenance names it and the
    diagnosis's as its own does. Every other replicate's host pair and offsets are reported, and
    each host-class pair's count and largest offsets. The record's own ``d1`` field, the task's
    strict check, is not read.
    """
    checked, failures = 0, []
    reported: list[dict[str, Any]] = []
    classes: dict[str, dict[str, Any]] = {}
    for r in range(upto):
        doc = docs.get(r)
        arms = doc.get("arms") if doc is not None else None
        if doc is None or not isinstance(arms, Mapping) or not isinstance(arms.get("AA"), Mapping):
            failures.append(f"r{r}: no arm AA")
            continue
        try:
            stored = stored_period(joint_records, raw, r)
        except ValueError as refused:
            failures.append(f"r{r}: {refused}")
            continue
        checked += 1
        hosts = (stored_host(joint_records, r), _mapping(doc, "provenance").get("host"))
        pair = "/".join(host_class(h) for h in hosts)
        strict = pair == "IN/IN"
        gated, offsets = d1_reading(arms["AA"], stored, strict=strict)
        tally = classes.setdefault(
            pair, {"gated": strict, "count": 0, "largest_relative": 0.0, "largest_absolute": 0.0}
        )
        tally["count"] += 1
        for kind in ("relative", "absolute"):
            tally[f"largest_{kind}"] = max(tally[f"largest_{kind}"], _largest(offsets, kind))
        if not strict:
            reported.append(
                {
                    "replicate": r,
                    "stored_host": hosts[0],
                    "diagnosis_host": hosts[1],
                    "host_class": pair,
                    "offsets": offsets,
                }
            )
        if gated:
            failures.append(f"r{r} ({pair}): {', '.join(gated)}")
    n_strict = sum(t["count"] for t in classes.values() if t["gated"])
    return {
        "rule": D1_RULE,
        "statistic_rtol": D1_RTOL,
        "checked": checked,
        "statistic_gated": n_strict,
        "statistic_reported": checked - n_strict,
        "by_host_class": dict(sorted(classes.items())),
        "reported": reported,
        "failures": failures,
        "n_failures": len(failures),
        "held": checked == upto and not failures,
    }


def read_docs(
    records: Path, raw: Mapping[str, Any], first: int | None = None
) -> tuple[dict[int, Row], int, str | None]:
    """Return the records of the replicates read, how many are read, and the one commit they name.

    ``first`` reads the replicates below it only (a pilot). A record not yet written is left out;
    D2 reads its absence.

    Raises
    ------
    ValueError
        If a record is off the plan's table, was written under another plan or seed, holds another
        replicate, or the records name more than one commit.
    """
    n = int(raw["replicates"])
    upto = n if first is None else min(first, n)
    names = {record_name(r) for r in range(n)}
    strays = sorted(p.name for p in records.glob("*.json") if p.name not in names)
    if strays:
        raise ValueError(f"records off the table: {strays[:5]}")
    plan_digest = joint.digest(raw)
    docs: dict[int, Row] = {}
    commits: set[object] = set()
    for r in range(upto):
        path = records / record_name(r)
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("plan_sha256") != plan_digest or doc.get("seed") != SEED:
            raise ValueError(f"{path.name} was written under another plan or seed")
        if doc.get("replicate") != r:
            raise ValueError(f"{path.name} does not hold its own replicate")
        docs[r] = doc
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) > 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return docs, upto, (str(commits.pop()) if commits else None)


def _rate(count: int, n: int) -> dict[str, Any]:
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def bootstrap_indices(n: int) -> npt.NDArray[np.int64]:
    """Return the paired bootstrap's resamples of ``n`` replicates, from :data:`SEED`'s own tag."""
    rng = np.random.default_rng(np.random.SeedSequence([SEED, _TAG_BOOT]))
    out: npt.NDArray[np.int64] = rng.integers(0, n, size=(BOOTSTRAP, n))
    return out


def _interval(values: F64) -> list[float]:
    return [float(v) for v in np.quantile(values, [0.025, 0.975])]


def s1(interval: Sequence[float]) -> str:
    """Return S1's statement on r_AA − r_AF's interval."""
    return S1_RESOLVED if interval[0] > 0.0 else NOT_RESOLVED


def s2(interval: Sequence[float]) -> str:
    """Return S2's statement on r_AA − r_FA's interval."""
    return S2_RESOLVED if interval[0] > 0.0 else NOT_RESOLVED


def s3(wilson: Sequence[float]) -> str | None:
    """Return S3's statement on r_FF's Wilson interval; ``None`` below 0.05, where none is fixed."""
    low, high = wilson
    if low <= READ_LEVEL <= high:
        return S3_HOLDS
    if low > READ_LEVEL:
        return S3_EXCESS
    return None


def read_arms(docs: Sequence[Row]) -> dict[str, Any]:
    """Return R1-R3 and S1-S3 from the replicates' records, in replicate order."""
    n = len(docs)
    p = {
        a: {part: np.asarray([float(d["arms"][a]["p"][part]) for d in docs]) for part in P_PARTS}
        for a in ARM_NAMES
    }
    pair = {a: np.asarray([float(d["arms"][a]["pair"]) for d in docs]) for a in ARM_NAMES}
    test_b = {a: np.asarray([float(d["arms"][a]["test_b_p"]) for d in docs]) for a in ARM_NAMES}
    r1: dict[str, Any] = {}
    for a in ARM_NAMES:
        ks = stats.kstest(p[a]["whole"], "uniform")
        r1[a] = {
            reading: {f"{level}": _rate(int(np.sum(values < level)), n) for level in LEVELS}
            for reading, values in (
                ("whole", p[a]["whole"]),
                ("pair", pair[a]),
                ("test_b", test_b[a]),
            )
        }
        r1[a]["whole_p"] = {
            "ks_distance": float(ks.statistic),
            "ks_p": float(ks.pvalue),
            "mean": float(p[a]["whole"].mean()),
        }
    idx = bootstrap_indices(n)
    rejects = {a: (p[a]["whole"] < READ_LEVEL).astype(np.float64) for a in ARM_NAMES}
    r2: dict[str, Any] = {"level": READ_LEVEL, "resamples": BOOTSTRAP}
    for a, b in DIFFERENCES:
        r2[f"{a}-{b}"] = {
            "delta": float(rejects[a].mean() - rejects[b].mean()),
            "bootstrap": _interval(rejects[a][idx].mean(axis=1) - rejects[b][idx].mean(axis=1)),
        }
    r3: dict[str, Any] = {}
    for a in ARM_NAMES:
        excess = np.asarray(
            [
                (
                    float(d["arms"][a]["statistic"]["whole"])
                    - float(d["arms"][a]["null_whole"]["mean"])
                )
                / float(d["arms"][a]["null_whole"]["sd"])
                for d in docs
            ]
        )
        r3[a] = {"mean": float(excess.mean()), "bootstrap": _interval(excess[idx].mean(axis=1))}
    level = f"{READ_LEVEL}"
    return {
        "R1": r1,
        "R2": r2,
        "R3": r3,
        "S1": s1(r2["AA-AF"]["bootstrap"]),
        "S2": s2(r2["AA-FA"]["bootstrap"]),
        "S3": s3(r1["FF"]["whole"][level]["wilson"]),
    }


def cost(docs: Sequence[Row]) -> dict[str, Any]:
    """Return the tasks' wall time and peak memory (``cost_of``) and each step's mean process seconds."""
    steps: dict[str, list[float]] = {}
    for doc in docs:
        for k, v in (doc.get("seconds") or {}).items():
            steps.setdefault(k, []).append(float(v))
    return {
        **cost_of([doc.get("provenance") or {} for doc in docs]),
        "by_step_mean_s": {k: float(np.mean(v)) for k, v in sorted(steps.items())},
    }


def compose(
    records: Path, joint_records: Path, raw: Mapping[str, Any], first: int | None = None
) -> dict[str, Any]:
    """Read the records by the rule fixed above: D2 and D1 first, then R1-R3 and S1-S3 if both hold.

    Raises
    ------
    ValueError
        If the plan is not the joint run's driver's, or the records are not this plan's and seed's
        or name more than one commit (:func:`read_docs`).
    """
    joint.check_plan(raw)
    docs, upto, commit = read_docs(records, raw, first)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    d = {"D2": check_d2(docs, upto), "D1": check_d1(docs, upto, joint_records, raw)}
    ordered = [docs[r] for r in sorted(docs)]
    doc: dict[str, Any] = {
        "measurement": "study1_outcome1_null_diag",
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "replicates": upto,
        "pilot": first is not None,
        "cost": cost(ordered) if ordered else None,
        "D": d,
    }
    failed = [k for k in ("D1", "D2") if not d[k]["held"]]
    if failed:
        return {**doc, "status": "failed", "failed": failed}
    return {**doc, "status": "read", **read_arms(ordered)}


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def check_joint_plan(raw: Mapping[str, Any]) -> None:
    """Refuse a plan that is not the joint run's: its driver's, at :data:`JOINT_PLAN_DIGEST`.

    Raises
    ------
    ValueError
        If it is not.
    """
    joint.check_plan(raw)
    if joint.digest(raw) != JOINT_PLAN_DIGEST:
        raise ValueError(
            f"the plan is {joint.digest(raw)}, not the joint run's {JOINT_PLAN_DIGEST}"
        )


def main() -> int:
    """Count or deal the replicates, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    c = steps.add_parser("count")
    c.add_argument("--plan", type=Path, required=True)
    k = steps.add_parser("packs")
    k.add_argument("--plan", type=Path, required=True)
    k.add_argument("--records", type=Path, required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--first", type=int, default=None)
    t = steps.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--joint-records", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    m = steps.add_parser("compose")
    m.add_argument("--plan", type=Path, required=True)
    m.add_argument("--joint-records", type=Path, required=True)
    m.add_argument("--records", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--first", type=int, default=None)
    args = parser.parse_args()

    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        check_joint_plan(raw)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    n = int(raw["replicates"])
    if args.step == "count":
        print(n)
        return 0
    if args.step == "packs":
        done = {q.name for q in args.records.glob("*.json")} if args.records.exists() else set()
        for line in due_packs(n, done, args.packs, args.first):
            print(" ".join(map(str, line)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, args.joint_records, raw, args.first)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        print(f"{doc['status']}: {doc['replicates']} replicates at {doc['commit']} -> {args.out}")
        return 0
    try:
        path = run_task(raw, args.joint_records, args.index, args.out)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
