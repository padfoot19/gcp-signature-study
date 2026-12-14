r"""Outcome 1's power at ξ₀ on the joint Outcome-1 run's archives, with §5.3's read-once rule (a measurement).

**Why.** The joint Outcome-1 run (``scripts/study1_outcome1_joint.py``; Vanda 1727944, composed by
1738399, seed 2026120741) read Outcome 1 with the effect at the claim and at ρ*. The owner
approved this measurement on 2026-12-12: the effect at ξ₀ = 4.26 × 10⁻⁵, the GCP's directly
measured pair correlation, at every registered second (a field), read through all three phases on
the same archives, with production's read-once pass in the period reading. Its design, fixed
before any replicate, is ``docs/drafts/outcome1_joint_reach_design.md`` Part 10; this driver
implements it and nothing else. It is a dated measurement: it decides nothing, and it moves no cut,
floor, rule, construction or protocol text. It reads no archive file: the joint run's plan (the
pinned 465-event calendar), its records and the read-once diagnosis's, and synthetic draws only.

**What a replicate reads.** Replicate r of the joint run: its archive and ε, its keep mask and
baselines, through the joint run's own source, one cell, :data:`CELL` (``joint.FIELD``: ξ₀ at every
registered second, once where events overlap).

- *Phase 3, Phase 5, the gate and the locus*: ``joint.run_phase3`` on the cell alone, the period
  side read from the tiles production's read-once pass keeps (``joint.run_set_read_once``; the
  pass is ``study1_outcome1_null_diag.read_once_pass``, production's
  ``gcpsig.supervised.period_rule.read_once`` as its calendar caller calls it). Beside it, from the
  same read, the period rule's Test A and Test B over every tile; and the null cell's period
  reading both ways, whose read-once Test C AUCs are Test C's period null pool.
- *Phase 4*: ``joint.run_phase4`` on the cell alone: its archive planted and refitted exactly.

**The reading rule** (the design note's Part 10.4-10.5, fixed before any replicate):

- *X, read first; a run failing one is reported as failed, not read.* X1: the five cells, each
  read alone through the read-once reading with every position kept, and Phase 4 by its default
  path, reproduce the joint run's stored records on :data:`X1_REPLICATES` (every p, string and
  integer exactly; every other number to a relative 10⁻¹² where both records were written on
  Vanda IN nodes, reported elsewhere: the null diagnosis's host rule); and on every replicate the
  null cell's period reading over every tile reproduces its stored one by the same rule. X2: the
  field plant is ξ₀ at every registered second and 0 at every other (:func:`plant_check`), every
  record names it, Phase 4's touched blocks are the union's, the eggs sum to the network z. X3:
  the read-once pass is the plan's (:data:`X3_COUNTS`, :data:`X3_KEPT_SHA256`), and every record
  names it. X4: every record holds every part's p's (:func:`p3_faults`, :func:`p4_faults`). X5: the
  null cell's read-once period reading reproduces the read-once diagnosis's stored arm AA_RO, by
  X1's rule.
- *R.* R1, Outcome 1's share; R2, every Phase-3/5 conjunct, and a positive §7.2 verdict; R3,
  Phase 4 at 0.01 and its carrier; R4, R2 · R3 and Δ with a paired bootstrap; R5, the outcomes
  and Outcome 1's losses by the first conjunct failing; R6, the period rule's Test A whole, pair
  and Test B at 0.05 and 0.01 under read-once and over every tile, paired, with the central
  rule's and the combined Test A beside them. Each share with its 95% Wilson interval.
- *S.* S1 and S2 as the joint run's; S3, "read-once lowers the period rule's rejection at ξ₀" only
  if the paired difference's interval (the whole at 0.05) lies below 0, "raises it" only if above.

Seed 2026121241, fixed here before any replicate (amendment 2026-10-08), for the bootstrap alone
(``SeedSequence([SEED, 1])``); every draw of the archive is the joint run's, at 2026120741.

Usage::

    count --plan plan.json
    packs --plan plan.json --records DIR --packs N [--first K] [--x1]
    task --plan plan.json --index k --out DIR
    compose --plan plan.json --records DIR --joint-records DIR --ro-records DIR --out result.json
        [--first K]

References
----------
- ``docs/drafts/outcome1_joint_reach_design.md`` Part 10 (the cell, its keys, read-once's reach,
  the validity checks, the reading, the pilot's gate on the pass).
- ``docs/pre_registration.md`` §5.3, item 2 ("A tile is read once"; amendment 2026-12-09, seventh
  entry), §6.6, §7.2, §7.4, §7.7.
- ``docs/drafts/outcome1_null_period_diagnosis.md`` Part 5 (the host rule X1 and X5 read) and
  Part 6 (the read-once pass and arm AA_RO); ``docs/phase6_diagnostics.md`` 2026-12-11 (the
  joint run's 400 pass) and 2026-12-12, third entry (arm AA_RO's); 2026-12-14 (this run's 400
  pass read: X1-X5 hold; Outcome 1 0.0075, read-once lowers the period rule's Test A by 0.09).
- ``src/gcpsig/controls/anchor.py`` (``GCP_ANCHOR_XI0``: Bancel 2015's measured ξ₀).
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
  *JASA* 22, 209-212 (the intervals, via ``wilson_ci``).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint as joint
import study1_outcome1_joint_probe as probe
import study1_outcome1_null_diag as diag
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.controls.anchor import GCP_ANCHOR_XI0
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import (
    cost_of,
    run_provenance,
    source_state,
    start_state,
    unmoved,
)
from gcpsig.controls.runners.event_set_calibration import wilson_ci

Mask = npt.NDArray[np.bool_]
Row = Mapping[str, Any]

MEASUREMENT: Final[str] = "study1_outcome1_xi0"
#: Fixed here before any replicate, for the bootstrap alone, and recorded with every record.
SEED: Final[int] = 2026121241
_TAG_BOOT: Final[int] = 1
#: The joint run's plan, as its records name it: every record of its 400 pass.
JOINT_PLAN_DIGEST: Final[str] = diag.JOINT_PLAN_DIGEST
#: The cell this run reads: ξ₀ at every registered second (the design note's Part 10.1).
CELL: Final[str] = joint.FIELD
#: The replicates X1 reads the five cells on: the pilot's three and a control whose stored
#: records Vanda's IN nodes wrote (the design note's Part 10.4).
X1_REPLICATES: Final[tuple[int, ...]] = (0, 1, 2, 3)
#: An X1 task's parts: each of the five cells' Phase 3 alone, then Phase 4's default path.
X1_PARTS: Final[tuple[str, ...]] = (*joint.CELL_NAMES, "p4")
#: X3's counts of the read-once pass on the plan (the design note's Part 10.3; the null
#: diagnosis's D3, its Part 6).
X3_COUNTS: Final[Mapping[str, int]] = dict(diag.D3_EXPECTED)
#: X3's kept masks' sha256, as the null diagnosis digests them (its Part 6, checked before its
#: pilot on the same plan).
X3_KEPT_SHA256: Final[str] = "cf81bb65a3e2180ff6922db6b7596bcb7fb2610831ca4ae162f21fbce06b39cd"
#: X2's tolerance on the field's ρ against ξ₀ at a registered second, relative.
PLANT_RTOL: Final[float] = 1e-12
#: X2: the plant is evaluated over the keys' whole range, a week either side of the main set.
_PLANT_CHUNK: Final[int] = 10_000_000
#: The host rule's tolerance on a statistic, where both records were written on Vanda IN nodes.
STAT_RTOL: Final[float] = diag.D1_RTOL
#: X5's bound on a statistic and on a group, absolute (design note Part 10.9, restated 2026-12-13
#: before the pass, after the pilot's offsets were diagnosed as summation order between two
#: implementations: at most 4.4e-16 absolute, while X1's relative 1e-12 read them at 6.2e-10).
X5_ATOL: Final[float] = 1e-14
#: The record fields read exactly wherever they sit: the p's.
_P_KEYS: Final[frozenset[str]] = frozenset({"p", "p_full", "p_central", "test_b_p"})
#: A Phase-4 row's fields X1 reads besides its cells.
_P4_FIELDS: Final[tuple[str, ...]] = ("n_windows", "n_scored", "n_holdout", "headline_events")
LEVELS: Final[tuple[float, ...]] = (0.05, 0.01)
#: The level S3 and the paired tables read the period rule at.
READ_LEVEL: Final[float] = 0.05
BOOTSTRAP: Final[int] = 10_000
#: R6's readings of the period rule: (name, how a period reading's p is read).
PERIOD_READINGS: Final[tuple[str, ...]] = ("whole", "pair", "test_b")
#: S3's statements (the design note's Part 10.5).
S3_LOWERS: Final[str] = "read-once lowers the period rule's rejection at ξ₀"
S3_RAISES: Final[str] = "read-once raises the period rule's rejection at ξ₀"
S3_NONE: Final[str] = "no change resolved"


# ---------------------------------------------------------------------------
# The tasks
# ---------------------------------------------------------------------------


def check_joint_plan(raw: Mapping[str, Any]) -> None:
    """Refuse a plan that is not the joint run's (the null diagnosis's own check).

    Raises
    ------
    ValueError
        If it is not.
    """
    diag.check_joint_plan(raw)


def n_tasks(raw: Mapping[str, Any]) -> int:
    """Return the task table's size: each replicate's Phase 3 and Phase 4, then X1's tasks."""
    return 2 * int(raw["replicates"]) + len(X1_REPLICATES) * len(X1_PARTS)


def task_of(index: int, raw: Mapping[str, Any]) -> tuple[str, int, str | None]:
    """Return task ``index``'s kind, replicate and X1 part.

    ``p3`` and ``p4`` are the field cell's, replicates in order; ``x1`` then reads replicate
    ``X1_REPLICATES[j // 6]``'s part ``X1_PARTS[j % 6]``.

    Raises
    ------
    ValueError
        If the index is off the table.
    """
    n = int(raw["replicates"])
    if not 0 <= index < n_tasks(raw):
        raise ValueError(f"task {index} is outside the {n_tasks(raw)} tasks")
    if index < n:
        return "p3", index, None
    if index < 2 * n:
        return "p4", index - n, None
    j = index - 2 * n
    return "x1", X1_REPLICATES[j // len(X1_PARTS)], X1_PARTS[j % len(X1_PARTS)]


def task_name(kind: str, rep: int, part: str | None = None) -> str:
    """Return a task's record stem."""
    if kind == "x1":
        return f"x1_{part}_r{rep:04d}"
    return f"{kind}_r{rep:04d}"


def every_position(raw: Mapping[str, Any]) -> list[Mask]:
    """Return a mask keeping every tile of every period schedule: the read-once reading, switched off."""
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    return [np.ones(plan.schedules[e].n_tiles, dtype=bool) for e in geometry.period_events]


def read_once(raw: Mapping[str, Any]) -> diag.ReadOncePass:
    """Return production's read-once pass on the plan's period schedules (the null diagnosis's).

    Raises
    ------
    RuntimeError
        If its blocks are not the plan's period schedules, in order.
    """
    passed = diag.read_once_pass(raw)
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    if passed.event_ids != tuple(plan.schedules[e].event_id for e in geometry.period_events):
        raise RuntimeError("the read-once pass's blocks are not the plan's period schedules")
    return passed


def run_field_p3(raw: Mapping[str, Any], rep: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the field cell's Phase 3 under read-once, with the null's period reading, and the pass."""
    passed = read_once(raw)
    row = joint.run_phase3(raw, rep, cells=(CELL,), kept=passed.kept, period_only=(joint.NULL,))
    return row, passed.record()


def _drivers() -> tuple[Path, ...]:
    return (
        Path(__file__),
        *(Path(str(m.__file__)) for m in (joint, diag, probe, ptree, parity, stage2, period, tree)),
    )


def run_task(raw: Mapping[str, Any], index: int, out: Path) -> Path | None:
    """Run task ``index`` and write its record once; ``None`` if it is already recorded.

    Raises
    ------
    ValueError
        If the index is off the table.
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    kind, rep, part = task_of(index, raw)
    path = out / f"{task_name(kind, rep, part)}.json"
    if path.exists():
        return None
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the drivers name commits {sorted(commits)}")
    (commit,) = commits
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    extra: dict[str, Any] = {}
    if kind == "p3":
        row, extra["read_once"] = run_field_p3(raw, rep)
    elif kind == "p4":
        row, _ = joint.run_phase4(raw, rep, cells=(CELL,))
    elif part == "p4":
        row, _ = joint.run_phase4(raw, rep)
    else:
        assert part is not None
        row = joint.run_phase3(raw, rep, cells=(part,), kept=every_position(raw))
    record = {
        "measurement": MEASUREMENT,
        "kind": kind,
        **({"part": part} if part is not None else {}),
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "joint_seed": joint.SEED,
        "replicate": rep,
        "row": row,
        **extra,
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
    raw: Mapping[str, Any],
    done: set[str],
    n_packs: int,
    first: int | None = None,
    *,
    x1: bool = False,
) -> list[list[int]]:
    """Return the tasks not yet recorded, dealt into ``n_packs`` lines, the longest kinds first.

    The field's tasks of the replicates below ``first`` (all without it), and with ``x1`` X1's;
    each line takes X1's Phase-3 tasks first, then the field's Phase 3, then the Phase-4 tasks.

    Raises
    ------
    ValueError
        If ``n_packs`` is below one.
    """
    if n_packs < 1:
        raise ValueError(f"a pack count is at least 1; got {n_packs}")
    n = int(raw["replicates"])
    upto = n if first is None else min(first, n)

    def rank(i: int) -> int:
        kind, _, part = task_of(i, raw)
        return 0 if kind == "x1" and part != "p4" else 1 if kind == "p3" else 2

    due = [
        i
        for i in range(n_tasks(raw))
        if (task_of(i, raw)[0] == "x1" and x1)
        or (task_of(i, raw)[0] != "x1" and task_of(i, raw)[1] < upto)
    ]
    due = [i for i in due if task_name(*task_of(i, raw)) not in done]
    due.sort(key=lambda i: (rank(i), i))
    return [due[i::n_packs] for i in range(min(n_packs, len(due)))]


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def read_records(
    records: Path, raw: Mapping[str, Any], first: int | None = None
) -> tuple[list[Row], list[Row], dict[tuple[int, str], Row], str]:
    """Return the field's Phase-3 and Phase-4 records in replicate order, X1's by part, and their commit.

    ``first`` reads the replicates below it only (a pilot); otherwise every field task must be
    recorded. X1's tasks must all be recorded either way, and nothing off the table may be.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, was written under another plan or
        measurement, holds another task, or the records name more than one commit.
    """
    n = int(raw["replicates"])
    upto = n if first is None else min(first, n)
    tasks = [task_of(i, raw) for i in range(n_tasks(raw))]
    names = {task_name(*t) for t in tasks}
    wanted = [t for t in tasks if t[0] == "x1" or t[1] < upto]
    missing = [task_name(*t) for t in wanted if not (records / f"{task_name(*t)}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(wanted)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in names)
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    plan_digest = joint.digest(raw)
    p3: list[Row] = []
    p4: list[Row] = []
    x1: dict[tuple[int, str], Row] = {}
    commits = set()
    for kind, rep, part in wanted:
        name = task_name(kind, rep, part)
        doc = json.loads((records / f"{name}.json").read_text(encoding="utf-8"))
        row = doc.get("row")
        if doc.get("plan_sha256") != plan_digest or doc.get("measurement") != MEASUREMENT:
            raise ValueError(f"{name} was written under another plan or measurement")
        if (
            doc.get("kind") != kind
            or doc.get("replicate") != rep
            or doc.get("part") != part
            or not isinstance(row, dict)
            or row.get("replicate") != rep
        ):
            raise ValueError(f"{name} does not hold its own task")
        commits.add((doc.get("provenance") or {}).get("git_head"))
        if kind == "p3":
            p3.append(doc)
        elif kind == "p4":
            p4.append(doc)
        else:
            assert part is not None
            x1[(rep, part)] = doc
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return p3, p4, x1, str(commits.pop())


def _stored(directory: Path, name: str, raw: Mapping[str, Any]) -> Row:
    """Return a stored record of the joint plan, by file name.

    Raises
    ------
    ValueError
        If it is missing or was written under another plan.
    """
    path = directory / name
    if not path.exists():
        raise ValueError(f"no stored record {path}")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("plan_sha256") != joint.digest(raw):
        raise ValueError(f"{path.name} was written under another plan")
    return doc


def _host(doc: Row) -> object:
    provenance = doc.get("provenance")
    return provenance.get("host") if isinstance(provenance, Mapping) else None


def strict(a: Row, b: Row) -> bool:
    """Return whether the host rule gates the statistics between two records: both on IN nodes."""
    return diag.host_class(_host(a)) == diag.host_class(_host(b)) == "IN"


def _is_p(path: Sequence[str]) -> bool:
    """Return whether a field is read exactly by the host rule: a p, wherever it sits."""
    return bool(path) and (path[-1] in _P_KEYS or "test_d" in path or path[-2:-1] == ("p",))


def compare(
    ours: object, stored: object, *, gated: bool, path: tuple[str, ...] = ()
) -> tuple[list[str], float]:
    """Return where ``ours`` misses ``stored`` by the host rule, and the largest statistic offset.

    Every p (:func:`_is_p`), string, integer, boolean and ``None`` must be equal, every mapping
    must hold the same keys and every list the same length. Every other number is a statistic:
    within :data:`STAT_RTOL` of the stored one, relative to the larger, where ``gated``, and
    otherwise only finite on both sides. The offset returned is the largest relative one over the
    statistics, ``inf`` where one is not a finite number.
    """
    where = "/".join(path) or "."
    if isinstance(ours, Mapping) and isinstance(stored, Mapping):
        if set(ours) != set(stored):
            return [f"{where}: keys {sorted(map(str, set(ours) ^ set(stored)))}"], 0.0
        misses: list[str] = []
        largest = 0.0
        for key in stored:
            m, o = compare(ours[key], stored[key], gated=gated, path=(*path, str(key)))
            misses += m
            largest = max(largest, o)
        return misses, largest
    if isinstance(ours, list) and isinstance(stored, list):
        if len(ours) != len(stored):
            return [f"{where}: length {len(ours)} against {len(stored)}"], 0.0
        misses, largest = [], 0.0
        for i, (a, b) in enumerate(zip(ours, stored, strict=True)):
            m, o = compare(a, b, gated=gated, path=(*path, str(i)))
            misses += m
            largest = max(largest, o)
        return misses, largest
    floats = isinstance(ours, float) and isinstance(stored, float)
    if not floats or _is_p(path):
        same = type(ours) is type(stored) and ours == stored
        return ([] if same else [where]), 0.0
    offset = diag._offset(ours, stored)
    miss = not math.isfinite(offset) or (gated and offset > STAT_RTOL)
    return ([where] if miss else []), offset


def check_x1(
    raw: Mapping[str, Any],
    x1: Mapping[tuple[int, str], Row],
    p3: Sequence[Row],
    joint_records: Path,
) -> dict[str, Any]:
    """Return X1: the five cells and Phase 4 against the joint run's stored records, by the host rule.

    On :data:`X1_REPLICATES`, each cell's Phase-3 row read alone against the stored record's cell,
    and Phase 4's default row (its cells and counts) against the stored one; on every field
    replicate read, the null cell's period reading over every tile against the stored null cell's
    (``d1_reading``, the null diagnosis's D1 by the same rule).
    """
    failures: list[str] = []
    offsets: dict[str, Any] = {}
    for rep in X1_REPLICATES:
        s3 = _stored(joint_records, f"{joint.task_name('p3', rep)}.json", raw)
        s4 = _stored(joint_records, f"{joint.task_name('p4', rep)}.json", raw)
        for part in X1_PARTS:
            doc = x1[(rep, part)]
            stored = s4 if part == "p4" else s3
            gated = strict(doc, stored)
            if part == "p4":
                ours = {k: doc["row"].get(k) for k in ("cells", *_P4_FIELDS)}
                theirs = {k: stored["row"].get(k) for k in ("cells", *_P4_FIELDS)}
            else:
                ours = {part: (doc["row"].get("cells") or {}).get(part)}
                theirs = {part: stored["row"]["cells"].get(part)}
            misses, largest = compare(ours, theirs, gated=gated)
            failures += [f"r{rep} {part}: {m}" for m in misses]
            offsets[f"r{rep} {part}"] = {
                "hosts": [_host(doc), _host(stored)],
                "gated": gated,
                "largest_statistic_offset": largest,
            }
    null_offsets = []
    for doc in p3:
        rep = int(doc["replicate"])
        stored = _stored(joint_records, f"{joint.task_name('p3', rep)}.json", raw)
        gated = strict(doc, stored)
        arm = ((doc["row"].get("period_only") or {}).get(joint.NULL) or {}).get("every_tile") or {}
        misses, parts = diag.d1_reading(
            arm, stored["row"]["cells"][joint.NULL]["period"], strict=gated
        )
        failures += [f"r{rep} null every tile: {m}" for m in misses]
        null_offsets.append(diag._largest(parts, "relative"))
    return {
        "replicates": list(X1_REPLICATES),
        "checked": len(offsets) + len(p3),
        "failures": failures[:50],
        "n_failures": len(failures),
        "x1_offsets": offsets,
        "null_every_tile_largest_offset": max(null_offsets, default=0.0),
        "statistic_rtol": STAT_RTOL,
        "held": not failures,
    }


def union_seconds(calendar: Sequence[Any]) -> list[tuple[int, int]]:
    """Return the union of the calendar's ``[start, end)`` rows in seconds from the main set's start.

    X2's oracle, computed here: the rows sorted and merged where they overlap or abut.
    """
    rows = sorted(
        (
            round((w.start - MAIN_SET_START).total_seconds()),
            round((w.end - MAIN_SET_START).total_seconds()),
        )
        for w in calendar
    )
    out: list[tuple[int, int]] = []
    for a, b in rows:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def field_plant(raw: Mapping[str, Any]) -> joint.Plant:
    """Return the field cell's plant as the tasks build it (``joint.plants`` on every cell)."""
    calendar = joint.plan_calendar(raw)
    return joint.plants(calendar, joint.ALL_CELLS)[joint.ALL_CELL_NAMES.index(CELL)]


def plant_check(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Return X2's reading of the field plant at every second, against :func:`union_seconds`.

    Over the keys' whole range (a week either side of the main set), ρ = a / (N − 1) must be
    within :data:`PLANT_RTOL` of ξ₀ at every second of the union and exactly 0 at every other; and
    the 300-s blocks of the main set that meet the union are counted, as Phase 4's touched blocks
    must be. The union is marked second by second by a running count of its rows' edges, not by
    the plant's own search.
    """
    plant = field_plant(raw)
    union = union_seconds(joint.plan_calendar(raw))
    n_seconds = int(raw["n_days"]) * joint.SECONDS_PER_DAY
    lo, hi = -joint.WEEK, n_seconds + joint.WEEK
    worst_inside, worst_outside, inside_seconds = 0.0, 0.0, 0
    for c0 in range(lo, hi, _PLANT_CHUNK):
        n = min(_PLANT_CHUNK, hi - c0)
        cover = np.zeros(n + 1, dtype=np.int64)
        for a, b in union:
            if b > c0 and a < c0 + n:
                cover[max(a - c0, 0)] += 1
                cover[min(b - c0, n)] -= 1
        inside = np.cumsum(cover)[:n] > 0
        rho = plant.excess(c0, n) / (joint.N_EGGS - 1)
        if inside.any():
            worst_inside = max(
                worst_inside, float(np.max(np.abs(rho[inside] - GCP_ANCHOR_XI0))) / GCP_ANCHOR_XI0
            )
        if (~inside).any():
            worst_outside = max(worst_outside, float(np.max(np.abs(rho[~inside]))))
        inside_seconds += int(inside.sum())
    n_blocks = n_seconds // joint.STRIDE
    touched = {
        b
        for a, z in union
        for b in range(max(a, 0) // joint.STRIDE, min((z - 1) // joint.STRIDE, n_blocks - 1) + 1)
        if z > 0 and a < n_seconds
    }
    return {
        "digest": plant.digest(),
        "registered_seconds": inside_seconds,
        "union_rows": len(union),
        "largest_relative_offset_inside": worst_inside,
        "largest_outside": worst_outside,
        "touched_blocks": len(touched),
        "rtol": PLANT_RTOL,
        "held": worst_inside <= PLANT_RTOL and worst_outside == 0.0,
    }


def check_x2(raw: Mapping[str, Any], p3: Sequence[Row], p4: Sequence[Row]) -> dict[str, Any]:
    """Return X2: the plant is ξ₀ on the union, and every record read it.

    The plant at every second (:func:`plant_check`); every record naming it; Phase 4's touched
    blocks the union's; and the eggs summing to the network z within ``joint.DERIVATION_TOL``.
    """
    plant = plant_check(raw)
    failures = [] if plant["held"] else ["the plant is not ξ₀ on the union and 0 elsewhere"]
    for doc in p3:
        rep, row = doc["replicate"], doc["row"]
        if (row.get("plants") or {}).get(CELL) != plant["digest"]:
            failures.append(f"p3 r{rep}: another plant")
        if (
            not float((row.get("derivation") or {}).get("max_miss", math.inf))
            <= joint.DERIVATION_TOL
        ):
            failures.append(f"p3 r{rep}: the eggs miss the network z")
    for doc in p4:
        rep, row = doc["replicate"], doc["row"]
        if (row.get("plants") or {}).get(CELL) != plant["digest"]:
            failures.append(f"p4 r{rep}: another plant")
        touched = ((row.get("cells") or {}).get(CELL) or {}).get("touched_blocks")
        if touched != plant["touched_blocks"]:
            failures.append(f"p4 r{rep}: {touched} touched blocks, not {plant['touched_blocks']}")
    miss = max(
        (float((d["row"].get("derivation") or {}).get("max_miss", math.inf)) for d in p3),
        default=0.0,
    )
    return {
        "plant": plant,
        "derivation_max_miss": miss,
        "derivation_tolerance": joint.DERIVATION_TOL,
        "failures": failures[:50],
        "n_failures": len(failures),
        "held": not failures,
    }


def check_x3(raw: Mapping[str, Any], p3: Sequence[Row]) -> dict[str, Any]:
    """Return X3: the pass made again on the plan is the note's, and every record names it.

    Its counts are :data:`X3_COUNTS` and its kept masks' sha256 :data:`X3_KEPT_SHA256`.
    """
    record = read_once(raw).record()
    failures = [
        f"{k}: {record.get(k)} against {v}" for k, v in X3_COUNTS.items() if record.get(k) != v
    ]
    if record.get("kept_sha256") != X3_KEPT_SHA256:
        failures.append(f"kept_sha256 {record.get('kept_sha256')}")
    failures += [f"r{d['replicate']}: another pass" for d in p3 if d.get("read_once") != record]
    return {
        "pass": record,
        "expected": {**X3_COUNTS, "kept_sha256": X3_KEPT_SHA256},
        "failures": failures[:50],
        "held": not failures,
    }


def _p(x: object) -> bool:
    return isinstance(x, float) and 0.0 < x <= 1.0


def _reading_faults(reading: object, where: str, *, auc: bool = False) -> list[str]:
    """Return what a period reading lacks: Test A's four p's, Test B's, the statistic's parts."""
    if not isinstance(reading, Mapping):
        return [f"{where}: no reading"]
    faults = [f"{where}: p.{k}" for k in diag.P_PARTS if not _p((reading.get("p") or {}).get(k))]
    if not _p(reading.get("test_b_p")):
        faults.append(f"{where}: test_b_p")
    stat = reading.get("statistic") or {}
    faults += [
        f"{where}: statistic.{k}"
        for k in diag.STAT_PARTS
        if not (isinstance(stat.get(k), float) and math.isfinite(stat[k]))
    ]
    if auc and not isinstance(reading.get("test_c_auc"), float):
        faults.append(f"{where}: test_c_auc")
    return faults


def p3_faults(doc: Row) -> list[str]:
    """Return what a field Phase-3 record lacks (X4), by what ``run_set``'s rule would have run.

    The cell's central and period readings (Test A's p's, Test B, Phase 5, Test C's AUCs); Test D
    at its four perturbations where the central rule rejects or a period reading moves Test A,
    with the period's moved p's where a period reading does; the central gate and locus where the
    central rule rejects, the period gate's three parts and locus where the period rule carries a
    reading; the period rule over every tile; and the null cell's period reading both ways.
    """
    rep, row = doc["replicate"], doc["row"]
    where = f"p3 r{rep}"
    cells = row.get("cells") or {}
    if list(cells) != [CELL]:
        return [f"{where}: cells {list(cells)}"]
    cell = cells[CELL]
    central, per = cell.get("central") or {}, cell.get("period") or {}
    faults = []
    if not _p(central.get("p")) or not _p(central.get("test_b_p")):
        faults.append(f"{where}: the central rule's p's")
    for rule, reading in (("central", central), ("period", per)):
        if not _p((reading.get("phase5") or {}).get("p")):
            faults.append(f"{where}: {rule} phase5")
        if not isinstance(reading.get("test_c_auc"), float):
            faults.append(f"{where}: {rule} test_c_auc")
    faults += _reading_faults(per, f"{where} period")
    if faults:
        return faults
    p_c = float(central["p"])
    readings = (
        float(per["p"]["whole"]),
        parity.pair(float(per["p"]["even"]), float(per["p"]["odd"])),
    )
    moves = any(period.combined(p_c, p) < ptree.ALPHA for p in readings)
    carries = any(period.combined(p_c, p) < ptree.ALPHA and p < p_c for p in readings)
    test_d = cell.get("test_d")
    if p_c < ptree.ALPHA or moves:
        labels = list(stage2.perturbations())
        if not isinstance(test_d, Mapping) or list(test_d) != labels:
            faults.append(f"{where}: test_d")
        else:
            for label, moved in test_d.items():
                if not _p(moved.get("central")):
                    faults.append(f"{where}: test_d {label} central")
                at = moved.get("period")
                if moves != isinstance(at, Mapping) or (
                    moves and not all(_p(at.get(k)) for k in ptree.PARTS)
                ):
                    faults.append(f"{where}: test_d {label} period")
    elif test_d is not None:
        faults.append(f"{where}: test_d where none runs")
    gate, locus = cell.get("gate") or {}, cell.get("locus") or {}
    if (p_c < ptree.ALPHA) != ("central" in gate and "central" in locus):
        faults.append(f"{where}: the central gate and locus")
    if carries != ("period" in gate and "period" in locus):
        faults.append(f"{where}: the period gate and locus")
    if carries and sorted(gate["period"]) != sorted(ptree.PARTS):
        faults.append(f"{where}: the period gate's parts")
    faults += _reading_faults((row.get("every_tile") or {}).get(CELL), f"{where} every tile")
    null = (row.get("period_only") or {}).get(joint.NULL) or {}
    faults += _reading_faults(null.get("read_once"), f"{where} null read-once", auc=True)
    faults += _reading_faults(null.get("every_tile"), f"{where} null every tile")
    return faults


def p4_faults(doc: Row) -> list[str]:
    """Return what a field Phase-4 record lacks (X4).

    The cell's exact reading, its three p's and decision, over 834 shifts and the 429 headline
    events.
    """
    rep, row = doc["replicate"], doc["row"]
    where = f"p4 r{rep}"
    cells = row.get("cells") or {}
    if list(cells) != [CELL]:
        return [f"{where}: cells {list(cells)}"]
    exact = cells[CELL].get("exact") or {}
    faults = [f"{where}: {k}" for k in ("p", "p_full", "p_central") if not _p(exact.get(k))]
    if exact.get("n_shifts") != joint.N_SHIFTS:
        faults.append(f"{where}: {exact.get('n_shifts')} shifts")
    if row.get("headline_events") != joint.HEADLINE_EVENTS:
        faults.append(f"{where}: {row.get('headline_events')} headline events")
    if not isinstance(exact.get("significant"), bool):
        faults.append(f"{where}: significant")
    return faults


def check_x4(p3: Sequence[Row], p4: Sequence[Row]) -> dict[str, Any]:
    """Return X4: every field record holds every part's p's (:func:`p3_faults`, :func:`p4_faults`)."""
    faults = [f for d in p3 for f in p3_faults(d)] + [f for d in p4 for f in p4_faults(d)]
    return {
        "checked": len(p3) + len(p4),
        "failures": faults[:50],
        "n_failures": len(faults),
        "held": not faults,
    }


def check_x5(raw: Mapping[str, Any], p3: Sequence[Row], ro_records: Path) -> dict[str, Any]:
    """Return X5: the null cell's read-once period reading against the stored arm AA_RO.

    The rule is the design note's Part 10.9, restated on 2026-12-13 before the pass: the p's
    (whole, even, odd, maxt) and Test B's p must equal AA_RO's exactly; each statistic and each
    group must agree within :data:`X5_ATOL`, absolute. The two are different code on the same tiles
    (this run's ``read_tiles`` and ``kept_plan``; the diagnosis's ``schedule_stats_read_once``), so
    their sums round in different orders, and a group that is a small difference of larger terms
    carries an ulp as a large relative offset. The relative offsets are reported beside it.

    Raises
    ------
    ValueError
        If a stored read-once record is missing, of another plan, or not that run's replicate.
    """
    failures: list[str] = []
    largest = {"statistic_relative": 0.0, "statistic_absolute": 0.0, "group_absolute": 0.0}
    for doc in p3:
        rep = int(doc["replicate"])
        stored = _stored(ro_records, diag.record_name(rep), raw)
        if stored.get("arm_set") != "read_once" or stored.get("replicate") != rep:
            raise ValueError(f"{diag.record_name(rep)} is not the read-once run's replicate {rep}")
        arm = ((doc["row"].get("period_only") or {}).get(joint.NULL) or {}).get("read_once") or {}
        ro = stored["arms"][diag.RO_ARM]
        misses, parts = diag.d1_reading(arm, ro, strict=False)
        failures += [f"r{rep}: {m}" for m in misses]
        for part, off in parts.items():
            a = off["absolute"]
            if a is not None and a > X5_ATOL:
                failures.append(f"r{rep}: statistic.{part} off by {a:.3g}")
        largest["statistic_relative"] = max(
            largest["statistic_relative"], diag._largest(parts, "relative")
        )
        largest["statistic_absolute"] = max(
            largest["statistic_absolute"], diag._largest(parts, "absolute")
        )
        mine, theirs = arm.get("groups"), ro.get("groups")
        if (
            not isinstance(mine, Sequence)
            or not isinstance(theirs, Sequence)
            or len(mine) != len(theirs)
        ):
            failures.append(f"r{rep}: groups missing or of another length")
            continue
        for g, (a, b) in enumerate(zip(mine, theirs, strict=True)):
            if not (
                isinstance(a, (int, float))
                and isinstance(b, (int, float))
                and math.isfinite(a)
                and math.isfinite(b)
            ):
                failures.append(f"r{rep}: group {g} not a number")
                continue
            largest["group_absolute"] = max(largest["group_absolute"], abs(a - b))
            if abs(a - b) > X5_ATOL:
                failures.append(f"r{rep}: group {g} off by {abs(a - b):.3g}")
    return {
        "checked": len(p3),
        "failures": failures[:50],
        "n_failures": len(failures),
        "largest": largest,
        "atol": X5_ATOL,
        "rule": "p's and Test B's p exact; statistics and groups within atol, absolute (Part 10.9)",
        "held": not failures,
    }


# ---------------------------------------------------------------------------
# The reading
# ---------------------------------------------------------------------------


def _rate(count: int, n: int) -> dict[str, Any]:
    if n == 0:
        return {"count": count, "n": 0, "rate": None, "wilson": None}
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def period_ps(reading: Row) -> dict[str, float]:
    """Return a period reading's p by R6's readings: Test A's whole, its pair, Test B."""
    p = reading["p"]
    return {
        "whole": float(p["whole"]),
        "pair": parity.pair(float(p["even"]), float(p["odd"])),
        "test_b": float(reading["test_b_p"]),
    }


def test_c_pools(
    raw: Mapping[str, Any], p3: Sequence[Row], joint_records: Path
) -> dict[str, list[float]]:
    """Return Test C's null pools, by rule (the design note's Part 10.3).

    The central pool is the joint run's null cell's central AUCs, every replicate of its plan; the
    period pool this run's null cell's read-once period AUCs, every replicate read.
    """
    central = [
        float(
            _stored(joint_records, f"{joint.task_name('p3', r)}.json", raw)["row"]["cells"][
                joint.NULL
            ]["central"]["test_c_auc"]
        )
        for r in range(int(raw["replicates"]))
    ]
    periodic = [float(d["row"]["period_only"][joint.NULL]["read_once"]["test_c_auc"]) for d in p3]
    return {"central": central, "period": periodic}


def classify(
    p3: Sequence[Row], p4: Sequence[Row], pools: Mapping[str, Sequence[float]]
) -> list[dict[str, Any]]:
    """Return each replicate's reading of the field cell.

    Its classification by the tree's candidate reading, Phase 4, the base outcome and the first
    conjunct failing, and the period rule's p's both ways.

    Raises
    ------
    ValueError
        If a replicate's first failing conjunct and its base outcome disagree about Outcome 1.
    """
    floors = dict(joint.PERIOD_FLOORS)
    rows = []
    for a, b in zip(p3, p4, strict=True):
        cell = a["row"]["cells"][CELL]
        read = ptree.classify(cell, pools, floors, reading=ptree.CANDIDATE, own=None)
        exact = b["row"]["cells"][CELL]["exact"]
        enriched = float(exact["p"]) < joint.ALPHA_P4
        outcome = read["outcomes"]["enriched" if enriched else "not_enriched"] or "none"
        failing = joint.first_failing(cell, read, enriched)
        if (failing is None) != (outcome == "outcome_1"):
            raise ValueError(f"r{a['replicate']}: {failing} against {outcome}")
        p_c = float(cell["central"]["p"])
        ro = period_ps(cell["period"])
        rows.append(
            {
                "verdict": read["verdict"],
                "outcome": outcome,
                "candidate": read["outcomes"]["enriched"] == "outcome_1",
                "p4": enriched,
                "p4_carrier": "full"
                if float(exact["p_full"]) < float(exact["p_central"])
                else "central"
                if float(exact["p_central"]) < float(exact["p_full"])
                else "both",
                "failing": failing,
                "central": p_c,
                "combined": period.combined(p_c, ro["pair"]),
                "read_once": ro,
                "every_tile": period_ps(a["row"]["every_tile"][CELL]),
            }
        )
    return rows


def bootstrap_indices(n: int) -> npt.NDArray[np.int64]:
    """Return the bootstrap's replicate indices, one draw for every interval (``[SEED, 1]``)."""
    rng = np.random.default_rng(np.random.SeedSequence([SEED, _TAG_BOOT]))
    return np.asarray(rng.integers(0, n, size=(BOOTSTRAP, n)), dtype=np.int64)


def _interval(values: npt.NDArray[np.float64]) -> list[float]:
    return [float(v) for v in np.quantile(values, [0.025, 0.975])]


def s3(interval: Sequence[float]) -> str:
    """Return S3's statement on the paired difference's interval (read-once minus every tile)."""
    low, high = interval
    return S3_LOWERS if high < 0.0 else S3_RAISES if low > 0.0 else S3_NONE


def read_cell(rows: Sequence[Row]) -> dict[str, Any]:
    """Return R1-R6 and S1-S3 on the field cell's readings."""
    n = len(rows)
    o1 = np.asarray([r["outcome"] == "outcome_1" for r in rows], dtype=np.float64)
    c2 = np.asarray([bool(r["candidate"]) for r in rows], dtype=np.float64)
    e3 = np.asarray([bool(r["p4"]) for r in rows], dtype=np.float64)
    idx = bootstrap_indices(n)
    delta = o1[idx].mean(axis=1) - c2[idx].mean(axis=1) * e3[idx].mean(axis=1)
    outcomes: dict[str, int] = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    period_out: dict[str, Any] = {}
    s3_interval: list[float] = [0.0, 0.0]
    for reading in PERIOD_READINGS:
        ro = np.asarray([r["read_once"][reading] for r in rows])
        every = np.asarray([r["every_tile"][reading] for r in rows])
        by_level = {
            f"{level}": {
                "read_once": _rate(int((ro < level).sum()), n),
                "every_tile": _rate(int((every < level).sum()), n),
            }
            for level in LEVELS
        }
        a, b = (ro < READ_LEVEL).astype(np.float64), (every < READ_LEVEL).astype(np.float64)
        difference = a[idx].mean(axis=1) - b[idx].mean(axis=1)
        interval = _interval(difference)
        period_out[reading] = {
            **by_level,
            "paired_at_0.05": {
                "both": int((a * b).sum()),
                "read_once_only": int((a * (1 - b)).sum()),
                "every_tile_only": int(((1 - a) * b).sum()),
                "neither": int(((1 - a) * (1 - b)).sum()),
                "difference": float(a.mean() - b.mean()),
                "bootstrap": interval,
            },
        }
        if reading == "whole":
            s3_interval = interval
    r1 = _rate(int(o1.sum()), n)
    product = float(c2.mean() * e3.mean())
    return {
        "R1": r1,
        "R2": {
            "conjuncts": _rate(int(c2.sum()), n),
            "positive_verdict": _rate(sum(r["verdict"] in stage2.POSITIVE for r in rows), n),
        },
        "R3": {
            **_rate(int(e3.sum()), n),
            "carrier": {
                w: sum(bool(r["p4"]) and r["p4_carrier"] == w for r in rows)
                for w in ("full", "central", "both")
            },
        },
        "R4": {
            "product": product,
            "delta": float(o1.mean()) - product,
            "bootstrap": _interval(delta),
            "resamples": BOOTSTRAP,
        },
        "R5": {
            "outcomes": dict(sorted(outcomes.items())),
            "first_failing": {k: sum(r["failing"] == k for r in rows) for k in joint.CONJUNCTS},
        },
        "R6": {
            "period": period_out,
            "central": {f"{lv}": _rate(sum(r["central"] < lv for r in rows), n) for lv in LEVELS},
            "combined": {f"{lv}": _rate(sum(r["combined"] < lv for r in rows), n) for lv in LEVELS},
        },
        "S1": joint.s1(r1["wilson"]),
        "S2": joint.s2(_interval(delta)),
        "S3": s3(s3_interval),
    }


def cost(docs: Sequence[Row]) -> dict[str, Any]:
    """Return the tasks' wall time and peak memory (``cost_of``) and each step's mean process seconds."""
    steps: dict[str, list[float]] = {}
    for doc in docs:
        for k, v in (doc["row"].get("seconds") or {}).items():
            steps.setdefault(k, []).append(float(v))
    return {
        **cost_of([doc.get("provenance") or {} for doc in docs]),
        "by_step_mean_s": {k: float(np.mean(v)) for k, v in sorted(steps.items())},
    }


def compose(
    raw: Mapping[str, Any],
    records: Path,
    joint_records: Path,
    ro_records: Path,
    first: int | None = None,
) -> dict[str, Any]:
    """Read the records by the rule fixed in the design note's Part 10.

    X1-X5 first, then R1-R6 and S1-S3 if they hold. A pilot (``first``) reads the checks and the
    cost, and no rate.

    Raises
    ------
    ValueError
        If the plan is not the joint run's, or the records are incomplete, off the table or name
        more than one commit (:func:`read_records`), or a stored record is not the plan's.
    """
    check_joint_plan(raw)
    p3, p4, x1, commit = read_records(records, raw, first)
    compose_commit, compose_dirty = source_state(also=_drivers())
    checks = {
        "X1": check_x1(raw, x1, p3, joint_records),
        "X2": check_x2(raw, p3, p4),
        "X3": check_x3(raw, p3),
        "X4": check_x4(p3, p4),
        "X5": check_x5(raw, p3, ro_records),
    }
    kinds = {
        "p3": list(p3),
        "p4": list(p4),
        "x1_p3": [d for (_, part), d in x1.items() if part != "p4"],
        "x1_p4": [d for (_, part), d in x1.items() if part == "p4"],
    }
    doc: dict[str, Any] = {
        "measurement": MEASUREMENT,
        "cell": CELL,
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "joint_seed": joint.SEED,
        "replicates": len(p3),
        "pilot": first is not None,
        "cost": {k: cost(v) for k, v in kinds.items() if v},
        "X": checks,
    }
    failed = [k for k, check in checks.items() if not check["held"]]
    if failed:
        return {**doc, "status": "failed", "failed": failed}
    if first is not None:
        return {**doc, "status": "pilot"}
    rows = classify(p3, p4, test_c_pools(raw, p3, joint_records))
    return {**doc, "status": "read", "reading": read_cell(rows)}


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def main() -> int:
    """Count or deal the tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    c = steps.add_parser("count")
    c.add_argument("--plan", type=Path, required=True)
    k = steps.add_parser("packs")
    k.add_argument("--plan", type=Path, required=True)
    k.add_argument("--records", type=Path, required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--first", type=int, default=None)
    k.add_argument("--x1", action="store_true")
    t = steps.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    m = steps.add_parser("compose")
    m.add_argument("--plan", type=Path, required=True)
    m.add_argument("--records", type=Path, required=True)
    m.add_argument("--joint-records", type=Path, required=True)
    m.add_argument("--ro-records", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--first", type=int, default=None)
    args = parser.parse_args()

    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        check_joint_plan(raw)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if args.step == "count":
        print(n_tasks(raw))
        return 0
    if args.step == "packs":
        done = {q.stem for q in args.records.glob("*.json")} if args.records.exists() else set()
        for line in due_packs(raw, done, args.packs, args.first, x1=args.x1):
            print(" ".join(map(str, line)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(raw, args.records, args.joint_records, args.ro_records, args.first)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        print(f"{doc['status']}: {doc['replicates']} replicates at {doc['commit']} -> {args.out}")
        return 0
    try:
        path = run_task(raw, args.index, args.out)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
