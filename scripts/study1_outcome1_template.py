r"""The GCP's own statistic, netvar, on the joint Outcome-1 run's archives, paired by replicate (a measurement).

**Why.** The joint Outcome-1 run (``scripts/study1_outcome1_joint.py``; Vanda 1727944, composed by
1738399, seed 2026120741) measured how often the project's tests reach Outcome 1 under a planted
correlational effect. This reads, on the same synthetic archives, the statistic the GCP itself
uses, so a correctly guessed "template" statistic can be set beside the project's tests replicate
by replicate. The owner approved it on 2026-12-12. It is a dated, exploratory measurement: it
decides nothing, moves no cut, floor, rule or protocol text, and is not a lock-in verdict. It
reads no archive file: the joint run's plan (the pinned 465-event calendar) and its records, and
synthetic draws only.

**The statistic** (``recipe.html``, Recipe #1; Bancel and Nelson 2008, Eq. 2-3):

- per second, the network Stouffer Z over the eggs, Z(t) = Σ z_i(t)/√N. With all thirty eggs
  present at every second it is the archive's network z, Z_c, from which the joint run derived its
  eggs (its V2: they sum to it to 4.0e-15), so it is read directly, by the joint run's own
  ``network_z`` at each cell's plant;
- per event, χ² = Σ Z(t)² over the event's registered period, the union of its registered
  windows (the calendar's ``[start, end)`` rows), on df = its seconds; the event's Z is the normal
  score of that χ²'s upper-tail p (``recipe.html`` step 6, by
  :func:`gcpsig.acquisition.validate.chi2_to_equivalent_chi2_600` and
  :func:`gcpsig.acquisition.validate.composite_z`, the reproduction module's route);
- overall, Stouffer's ΣZ/√n over events (:func:`gcpsig.acquisition.reproduction.stouffer_composite`),
  over all 465 events (the headline) and over the 429 events of Phase 4's headline arm
  (``aggregate_event_arms(calendar).headline``).

A replicate rejects at one-sided α when the Stouffer's normal upper-tail p is below α
(:data:`LEVELS`): the analytic χ² null GCP reads it on, which takes the events as independent.
They are not quite: 24 pairs of the 465 share registered seconds, so the Stouffer's null SD is
1.035 over all 465 (1.003 over the 429; :func:`analytic`), and the null cell reads that.

**Pairing.** Replicate r reads the joint run's replicate r: its archive (``joint.Archive(r)``,
every second from its 300-s block's own seed) and each cell's plant (``joint.plants``), so
netvar's decision and the joint run's sit on one archive. The joint run's decisions are read from
its records by its own compose path, ``read_records``, ``check_task_code`` and
``classify_cells``, over all its replicates (Test C's null pool is the null cell's AUCs over every
replicate), and replicate r's is joined to netvar's r: Outcome 1 (its R1), every Phase-3/5
conjunct met (R2) and Phase 4 at 0.01 (R3).

**The analytic value** (:func:`analytic`; the owner's expectation of 2026-12-12, checked here
rather than assumed). An event over S seconds whose network z has excess a(t) = (N − 1)ρ(t) has
E[χ²] = S + Σ a(t), so to first order its Z is Σ a(t)/√(2S): (N − 1)ρ√(S/2) at constant ρ. The
analytic Stouffer is the sum of those over the events, over √n, with a(t) the cell's plant as the
joint run planted it, the excesses of events that overlap adding. The owner's closed forms (7.2 at
1× spread, 1.81 and 1.37 for the window cells) take each event's own plant only; that reading is
reported too (``own``), and is not the one checked: spread at 1× is 7.711 with the overlaps and
7.204 without. The second-order terms are small. By quadrature of a scaled χ², (1 + a)·χ²_S, at
the spread budget (Z₀ = 0.334), the mean event Z falls short of first order by 0.0078 at S = 60 s,
0.0018 at 900 s and 0.0004 at six hours; summed over the calendar's events, the spread Stouffer
falls short by 0.011 at 1× and 0.006 at ρ*, against V3's tolerance of four standard errors (about
0.2 at 400 replicates).

**The reading rule, fixed before any replicate:**

- *V, read first.* V1: every replicate read is recorded, each record holding every cell's χ² on
  every event of the plan, in the plan's order, finite and non-negative, on the df the plan gives
  each event. V2: the joint run's decisions read here reproduce the counts its compose recorded
  (:data:`JOINT_COUNTS`, ``docs/phase6_diagnostics.md`` 2026-12-11). A run failing V1 or V2 is
  reported as failed and not read. V3, the validity check: each cell's mean Stouffer over all 465
  events lies within :data:`VALIDITY_SE` standard errors (the replicates' sample SD over √n) of its
  analytic value. A run failing V3 is reported as failed, with its readings kept beside the
  failure so that it can be diagnosed; nothing is re-tuned to make it pass.
- *R, per cell*, for the Stouffer over all 465 events and over the 429: its mean and SD against
  the analytic value and null SD; the rejection share at 0.05 and at 0.01 with its 95% Wilson
  interval, beside the analytic power; and the paired 2×2 tables of netvar's decision against
  Outcome 1, R2 and R3 on the replicates read.

It is a dated measurement: it moves nothing, and every share is reported, none gates.

**No randomness of its own.** Every draw is the joint run's archive, seed 2026120741
(``joint.SEED``), recorded with every record and the result.

Usage::

    count --plan plan.json
    packs --plan plan.json --records DIR --packs N [--first K]
    task --plan plan.json --index r --out DIR
    compose --plan plan.json --joint-records DIR --records DIR --out result.json [--first K]

References
----------
- ``docs/phase6_diagnostics.md`` 2026-12-12 (second entry) (this run's 400 pass read: V1-V3 hold;
  the readings per cell beside the joint run's).
- ``docs/phase6_diagnostics.md`` 2026-12-11 (the joint Outcome-1 run's 400 pass: its cells,
  archive, V2 and the R1-R3 counts :data:`JOINT_COUNTS` holds) and
  ``docs/drafts/outcome1_joint_reach_design.md`` (the archive-keyed source, B1: any second can be
  drawn again without the rest).
- ``scripts/study1_outcome1_joint.py`` (the archive, the plants, ``network_z``, the plan and the
  compose path whose decisions are joined) and ``scripts/study1_outcome1_joint_probe.py``
  (``effect_segments``: the plants as multiples of ρ_w(N, 900) and ρ_w(N, S_e)).
- ``https://global-mind.org/recipe.html`` (Recipe #1: the per-second Stouffer Z, χ² = ΣZ² on the
  seconds' df, step 6's equal-p conversion) and ``https://global-mind.org/results.html`` (the
  Stouffer over events).
- Bancel, P. A., & Nelson, R. D. (2008). The GCP event experiment: design, analytical methods,
  results. *Journal of Scientific Exploration*, 22(3), 309-333 (the network-variance statistic;
  the project's copy, sha256 ``ea0df31a…``).
- ``src/gcpsig/acquisition/reproduction.py`` and ``src/gcpsig/acquisition/validate.py`` (the
  project's implementation of GCP's per-event statistic for §11).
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
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint as joint
import study1_outcome1_joint_probe as probe
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.acquisition.reproduction import stouffer_composite
from gcpsig.acquisition.validate import chi2_to_equivalent_chi2_600, composite_z
from gcpsig.anomaly.enrichment import EventWindow, aggregate_event_arms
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

F64 = npt.NDArray[np.float64]
Row = Mapping[str, Any]
Period = tuple[tuple[int, int], ...]

MEASUREMENT: Final[str] = "study1_outcome1_template"
#: The joint run's plan, as its records name it (``joint.digest``): every record of its 400 pass.
JOINT_PLAN_DIGEST: Final[str] = "f3c6c023da34910d95e6d12bb1a32b3502fe5d6317d83a3fc9bc51ccb72c65fc"
#: The joint run's composed counts of 400, per cell: (R1 Outcome 1, R2 every Phase-3/5 conjunct,
#: R3 Phase 4 at 0.01) (``docs/phase6_diagnostics.md`` 2026-12-11, its result's sha256
#: ``2830bfa4…``). V2 reads the decisions joined here against them.
JOINT_COUNTS: Final[Mapping[str, tuple[int, int, int]]] = {
    "null": (0, 0, 3),
    "window_1": (215, 323, 240),
    "spread_1": (280, 349, 312),
    "window_star": (85, 161, 136),
    "spread_star": (131, 203, 209),
}
#: The joint run's decisions netvar's is set beside, in :data:`JOINT_COUNTS`' order.
COMPARATORS: Final[tuple[str, ...]] = ("outcome_1", "phase3_5", "phase4")
#: The one-sided levels a Stouffer is read at.
LEVELS: Final[tuple[float, ...]] = (0.05, 0.01)
#: The event sets a Stouffer is taken over: every event, and Phase 4's headline arm.
SETS: Final[tuple[str, ...]] = ("all", "headline")
#: V3's tolerance, in standard errors of the mean Stouffer over all events.
VALIDITY_SE: Final[float] = 4.0


# ---------------------------------------------------------------------------
# The events and the statistic
# ---------------------------------------------------------------------------


def union(intervals: Sequence[tuple[int, int]]) -> Period:
    """Return the union of half-open ``[a, b)`` intervals, as disjoint intervals in order.

    Raises
    ------
    ValueError
        If an interval is empty or reversed.
    """
    out: list[list[int]] = []
    for a, b in sorted(intervals):
        if not b > a:
            raise ValueError(f"an interval is [a, b) with b > a; got {a, b}")
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return tuple((a, b) for a, b in out)


def periods(calendar: Sequence[EventWindow]) -> tuple[tuple[int, ...], tuple[Period, ...]]:
    """Return the events in id order and each one's registered period in seconds from the start.

    An event's period is the union of its windows, each ``[start, end)`` in whole seconds from the
    main set's start, as the joint run's plants place them.
    """
    grouped = probe.by_event(calendar)
    spans = tuple(
        union([(joint._sec(w.start), joint._sec(w.end)) for w in windows])
        for windows in grouped.values()
    )
    return tuple(grouped), spans


def seconds_of(period_: Period) -> int:
    """Return how many seconds a period holds: its df."""
    return sum(b - a for a, b in period_)


def period_z(archive: joint.Archive, plant: joint.Plant, period_: Period) -> F64:
    """Return the cell's network z at every second of the period, in order (``joint.network_z``)."""
    parts = [joint.network_z(archive, plant, a, b - a)[0] for a, b in period_]
    return np.concatenate(parts) if parts else np.zeros(0)


def event_chi2(archive: joint.Archive, plant: joint.Plant, period_: Period) -> float:
    """Return netvar's χ² of one event: Σ Z(t)² over its period, exactly rounded (``math.fsum``)."""
    z = period_z(archive, plant, period_)
    return math.fsum((z * z).tolist())


def event_z(chi2: float, df: int) -> float:
    """Return the normal score of a χ² on ``df``'s upper-tail p: GCP's per-event Z.

    ``recipe.html`` step 6 converts the event's χ² to "an equivalent chi^2 on 600df (p-values are
    identical)"; the event's Z is that p as a normal score, which ``composite_z`` reads off one
    such value. Both are the reproduction module's, tails included.

    Raises
    ------
    ValueError
        If ``df`` is not positive or ``chi2`` is not a finite non-negative number.
    """
    if not df > 0:
        raise ValueError(f"an event's df is positive; got {df}")
    if not (math.isfinite(chi2) and chi2 >= 0.0):
        raise ValueError(f"an event's χ² is finite and non-negative; got {chi2}")
    return composite_z([chi2_to_equivalent_chi2_600(chi2, df)])


def headline_mask(calendar: Sequence[EventWindow], events: Sequence[int]) -> npt.NDArray[np.bool_]:
    """Return which events Phase 4's headline arm holds, whole.

    Raises
    ------
    ValueError
        If the arm holds some of an event's windows and not others.
    """
    held = [w.event_id for w in aggregate_event_arms(calendar).headline]
    every = [w.event_id for w in calendar]
    split = sorted({e for e in held if held.count(e) != every.count(e)})
    if split:
        raise ValueError(f"the headline arm splits events {split[:5]}")
    keep = set(held)
    return np.asarray([e in keep for e in events], dtype=np.bool_)


def run_replicate(raw: Mapping[str, Any], rep: int) -> dict[str, Any]:
    """Return replicate ``rep``'s netvar χ² for every cell and event, with each cell's seconds."""
    calendar = joint.plan_calendar(raw)
    events, spans = periods(calendar)
    archive = joint.Archive(rep)
    cells: dict[str, Any] = {}
    seconds: dict[str, float] = {}
    for name, plant in zip(joint.CELL_NAMES, joint.plants(calendar), strict=True):
        clock = time.process_time()
        cells[name] = {"chi2": [event_chi2(archive, plant, p) for p in spans]}
        seconds[name] = time.process_time() - clock
    return {
        "events": list(events),
        "df": [seconds_of(p) for p in spans],
        "cells": cells,
        "seconds": seconds,
    }


# ---------------------------------------------------------------------------
# The analytic value
# ---------------------------------------------------------------------------


def shared_seconds(spans: Sequence[Period]) -> F64:
    """Return the seconds each pair of periods shares, an event's own on the diagonal."""
    n = len(spans)
    out = np.zeros((n, n))
    flat = sorted((a, b, e) for e, p in enumerate(spans) for a, b in p)
    for i, (a, b, e) in enumerate(flat):
        out[e, e] += b - a
        for c, d, f in flat[i + 1 :]:
            if c >= b:
                break
            if f != e:
                s = min(b, d) - c
                out[e, f] += s
                out[f, e] += s
    return out


def analytic(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Return each cell's first-order mean Stouffer and the Stouffer's null SD, per event set.

    An event's mean Z is Σ a(t)/√(2S) over its period: ``planted`` with the cell's plant as the
    joint run planted it (overlapping events' excesses adding), ``own`` with the event's own plant
    only (the owner's closed form). The null SD is √(Σ_ef s_ef/√(S_e S_f) / n), s_ef the seconds
    events e and f share, the covariance of their null Z's to first order. The analytic power at
    each level is P(N(planted, sd²) > z_α).
    """
    calendar = joint.plan_calendar(raw)
    events, spans = periods(calendar)
    grouped = probe.by_event(calendar)
    df = np.asarray([seconds_of(p) for p in spans], dtype=np.float64)
    masks = {
        "all": np.ones(len(events), dtype=np.bool_),
        "headline": headline_mask(calendar, events),
    }
    corr = shared_seconds(spans) / np.sqrt(np.outer(df, df))
    sd = {k: math.sqrt(float(corr[np.ix_(m, m)].sum()) / int(m.sum())) for k, m in masks.items()}
    out: dict[str, Any] = {}
    for (name, shape, multiple), plant in zip(joint.CELLS, joint.plants(calendar), strict=True):
        planted = np.asarray(
            [sum(float(plant.excess(a, b - a).sum()) for a, b in p) for p in spans]
        )
        if shape == "null":
            own = np.zeros(len(spans))
        else:
            own = np.asarray(
                [
                    sum(
                        float(
                            joint.Plant(probe.effect_segments(ws, shape, multiple, MAIN_SET_START))
                            .excess(a, b - a)
                            .sum()
                        )
                        for a, b in p
                    )
                    for ws, p in zip(grouped.values(), spans, strict=True)
                ]
            )
        cell: dict[str, Any] = {}
        for key, m in masks.items():
            n = int(m.sum())
            mean = float((planted[m] / np.sqrt(2.0 * df[m])).sum()) / math.sqrt(n)
            cell[key] = {
                "events": n,
                "planted": mean,
                "own": float((own[m] / np.sqrt(2.0 * df[m])).sum()) / math.sqrt(n),
                "null_sd": sd[key],
                "power": {
                    f"{a}": float(stats.norm.sf((stats.norm.isf(a) - mean) / sd[key]))
                    for a in LEVELS
                },
            }
        out[name] = cell
    return out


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


def run_task(raw: Mapping[str, Any], rep: int, out: Path) -> Path | None:
    """Run replicate ``rep`` and write its record once; ``None`` if it is already recorded.

    Raises
    ------
    ValueError
        If ``rep`` is off the plan.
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
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    reading = run_replicate(raw, rep)
    record = {
        "measurement": MEASUREMENT,
        "plan_sha256": joint.digest(raw),
        "joint_seed": joint.SEED,
        "replicate": rep,
        **reading,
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


def read_docs(
    records: Path, raw: Mapping[str, Any], first: int | None = None
) -> tuple[dict[int, Row], int, str | None]:
    """Return the records of the replicates read, how many are read, and the one commit they name.

    ``first`` reads the replicates below it only (a pilot). A record not yet written is left out;
    V1 reads its absence.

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
        if (
            doc.get("measurement") != MEASUREMENT
            or doc.get("plan_sha256") != plan_digest
            or doc.get("joint_seed") != joint.SEED
        ):
            raise ValueError(f"{path.name} was written under another measurement, plan or seed")
        if doc.get("replicate") != r:
            raise ValueError(f"{path.name} does not hold its own replicate")
        docs[r] = doc
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) > 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return docs, upto, (str(commits.pop()) if commits else None)


def _chi2_ok(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x >= 0


def check_v1(
    docs: Mapping[int, Row], upto: int, events: Sequence[int], df: Sequence[int]
) -> dict[str, Any]:
    """Return V1: every replicate read recorded, each holding every cell's χ² on the plan's events."""
    failures = []
    for r in range(upto):
        doc = docs.get(r)
        if doc is None:
            failures.append(f"r{r}: no record")
            continue
        if list(doc.get("events") or []) != list(events) or list(doc.get("df") or []) != list(df):
            failures.append(f"r{r}: not the plan's events and df")
        cells = doc.get("cells")
        if not isinstance(cells, Mapping) or tuple(cells) != joint.CELL_NAMES:
            failures.append(f"r{r}: cells {list(cells) if isinstance(cells, Mapping) else cells}")
            continue
        for name in joint.CELL_NAMES:
            chi2 = (cells[name] or {}).get("chi2") if isinstance(cells[name], Mapping) else None
            if not isinstance(chi2, list) or len(chi2) != len(events):
                failures.append(f"r{r} {name}: not one χ² an event")
            elif not all(_chi2_ok(x) for x in chi2):
                failures.append(f"r{r} {name}: a χ² not finite and non-negative")
    return {"failures": failures[:20], "n_failures": len(failures), "held": not failures}


def joint_decisions(joint_records: Path, raw: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
    """Return the joint run's decisions, per cell and replicate, and the commit its records name.

    Read by the joint run's own compose path over every replicate of its plan: ``read_records``,
    ``check_task_code`` and ``classify_cells``, so Test C's null pool is the one its result read.

    Raises
    ------
    ValueError
        If the joint run's records are incomplete, not its plan's, or not its task code's.
    """
    p3, p4, commit = joint.read_records(joint_records, raw)
    joint.check_task_code(commit)
    reads = joint.classify_cells(p3, p4)
    out = {
        name: [
            {
                "outcome_1": r["outcome"] == "outcome_1",
                "phase3_5": bool(r["candidate"]),
                "phase4": bool(r["p4"]),
            }
            for r in rows
        ]
        for name, rows in reads.items()
    }
    return out, commit


def check_v2(decisions: Mapping[str, Sequence[Row]]) -> dict[str, Any]:
    """Return V2: the joint decisions' counts against those its compose recorded."""
    counts = {
        name: [sum(bool(r[c]) for r in decisions[name]) for c in COMPARATORS]
        for name in joint.CELL_NAMES
    }
    want = {name: list(JOINT_COUNTS[name]) for name in joint.CELL_NAMES}
    n = {len(decisions[name]) for name in joint.CELL_NAMES}
    return {"counts": counts, "recorded": want, "replicates": sorted(n), "held": counts == want}


def stouffers(docs: Sequence[Row], df: Sequence[int], mask: npt.NDArray[np.bool_]) -> F64:
    """Return each replicate's Stouffer over the events ``mask`` keeps, per cell: (cells, replicates)."""
    out = np.empty((len(joint.CELL_NAMES), len(docs)))
    for ci, name in enumerate(joint.CELL_NAMES):
        for ri, doc in enumerate(docs):
            chi2 = doc["cells"][name]["chi2"]
            out[ci, ri] = stouffer_composite(
                [event_z(float(x), int(d)) for x, d, k in zip(chi2, df, mask, strict=True) if k]
            )
    return out


def check_v3(values: F64, expected: Mapping[str, Row]) -> dict[str, Any]:
    """Return V3: each cell's mean Stouffer over all events against its analytic value.

    A cell holds where the mean lies within :data:`VALIDITY_SE` standard errors of the analytic
    value, the SE the replicates' sample SD over √n; with fewer than two replicates there is no SE
    and no cell holds.
    """
    n = values.shape[1]
    cells: dict[str, Any] = {}
    for ci, name in enumerate(joint.CELL_NAMES):
        row = values[ci]
        mean = float(row.mean())
        se = float(row.std(ddof=1)) / math.sqrt(n) if n > 1 else math.nan
        target = float(expected[name]["all"]["planted"])
        cells[name] = {
            "mean": mean,
            "analytic": target,
            "se": se,
            "standard_errors": abs(mean - target) / se if se > 0 else math.inf,
            "held": bool(se > 0 and abs(mean - target) <= VALIDITY_SE * se),
        }
    return {
        "tolerance_se": VALIDITY_SE,
        "cells": cells,
        "held": all(c["held"] for c in cells.values()),
    }


def _rate(count: int, n: int) -> dict[str, Any]:
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def table(netvar: Sequence[bool], other: Sequence[bool]) -> dict[str, int]:
    """Return the paired 2×2 table of two decisions on the same replicates."""
    pairs = list(zip(netvar, other, strict=True))
    return {
        "both": sum(a and b for a, b in pairs),
        "netvar_only": sum(a and not b for a, b in pairs),
        "other_only": sum(b and not a for a, b in pairs),
        "neither": sum(not a and not b for a, b in pairs),
    }


def read_cells(
    values: Mapping[str, F64],
    expected: Mapping[str, Row],
    decisions: Mapping[str, Sequence[Row]],
    reps: Sequence[int],
) -> dict[str, Any]:
    """Return each cell's netvar readings and its paired tables against the joint run's decisions."""
    out: dict[str, Any] = {}
    for ci, name in enumerate(joint.CELL_NAMES):
        joined = [decisions[name][r] for r in reps]
        cell: dict[str, Any] = {
            "joint": {c: _rate(sum(bool(d[c]) for d in joined), len(reps)) for c in COMPARATORS}
        }
        for key in SETS:
            z = values[key][ci]
            p = stats.norm.sf(z)
            reading: dict[str, Any] = {
                "mean": float(z.mean()),
                "sd": float(z.std(ddof=1)) if z.size > 1 else None,
                "analytic": expected[name][key],
                "levels": {},
            }
            for a in LEVELS:
                rejects = [bool(x < a) for x in p]
                reading["levels"][f"{a}"] = {
                    "power": _rate(sum(rejects), len(rejects)),
                    "tables": {
                        c: table(rejects, [bool(d[c]) for d in joined]) for c in COMPARATORS
                    },
                }
            cell[key] = reading
        out[name] = cell
    return out


def compose(
    records: Path, joint_records: Path, raw: Mapping[str, Any], first: int | None = None
) -> dict[str, Any]:
    """Read the records by the rule fixed above: V1 and V2 first, V3, then the readings.

    The result names the records' commit, the joint records' commit, the commit that composed,
    and the plan's digest.

    Raises
    ------
    ValueError
        If the plan is not the joint run's driver's, or the records are not this plan's and seed's
        or name more than one commit (:func:`read_docs`), or the joint run's records are not its own
        (:func:`joint_decisions`).
    """
    joint.check_plan(raw)
    docs, upto, commit = read_docs(records, raw, first)
    calendar = joint.plan_calendar(raw)
    events, spans = periods(calendar)
    df = [seconds_of(p) for p in spans]
    decisions, joint_commit = joint_decisions(joint_records, raw)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    v: dict[str, Any] = {"V1": check_v1(docs, upto, events, df), "V2": check_v2(decisions)}
    doc: dict[str, Any] = {
        "measurement": MEASUREMENT,
        "commit": commit,
        "joint_commit": joint_commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": joint.digest(raw),
        "joint_seed": joint.SEED,
        "replicates": upto,
        "pilot": first is not None,
        "levels": list(LEVELS),
    }
    ordered = [docs[r] for r in sorted(docs)]
    if ordered:
        doc["cost"] = {
            **cost_of([d.get("provenance") or {} for d in ordered]),
            "by_cell_mean_s": {
                name: float(np.mean([float(d["seconds"][name]) for d in ordered]))
                for name in joint.CELL_NAMES
            },
        }
    failed = [k for k in ("V1", "V2") if not v[k]["held"]]
    if failed:
        return {**doc, "V": v, "status": "failed", "failed": failed}
    expected = analytic(raw)
    masks = {
        "all": np.ones(len(events), dtype=np.bool_),
        "headline": headline_mask(calendar, events),
    }
    values = {key: stouffers(ordered, df, m) for key, m in masks.items()}
    v["V3"] = check_v3(values["all"], expected)
    cells = read_cells(values, expected, decisions, sorted(docs))
    if not v["V3"]["held"]:
        return {**doc, "V": v, "status": "failed", "failed": ["V3"], "cells": cells}
    return {**doc, "V": v, "status": "read", "cells": cells}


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
        path = run_task(raw, args.index, args.out)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
