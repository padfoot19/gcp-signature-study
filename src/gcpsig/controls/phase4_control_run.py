r"""Orchestration of the §6.8.5 control's production run: the task table, one task, the composition.

The control's parts are cheap per replicate and many (``docs/phase4_diagnostics.md`` 2026-09-26,
third entry), so they run as cluster array tasks, each a block of replicates spread over a worker
pool, writing one JSON file. This module holds everything those tasks and their assembly need, so
the driver script stays a thin command line and the logic is tested here:

- :func:`production_plan` and :func:`tasks` — the task table, in two stages. Stage 1 needs nothing
  measured: the designed response archives, the null arm, the three non-diurnal (b) placements and
  the kNN cross-check. Stage 2 needs the fitted response: the seven structured arms and the
  ToD-matched placement.
- :func:`run_task` — run one task and return its JSON-able record. Every replicate draws from its
  own stream (the control's and the archives' ``default_rng([seed, stream, r])`` contract), so a
  task's result does not depend on how many workers ran it or in what order.
- :func:`fit_response` — the second-order response from stage 1's designed archives.
- :func:`compose` — read a directory of task records (and any real-scan records) and assemble the
  :class:`~gcpsig.controls.runners.phase4_enrichment_control.Phase4EnrichmentControlResult`.

References
----------
- ``docs/pre_registration.md`` §6.8 item 5, as amended 2026-09-26.
- ``docs/amendments.md`` 2026-09-26; 2026-10-02 (fourth entry: the parts' computing commits; sixth
  and seventh: the response re-fitted at composition, to a tolerance).
- ``docs/phase4_diagnostics.md`` 2026-09-26 (third entry: the costs that set the task sizes);
  2026-10-02 (fourth entry: the re-fit's spread across BLAS kernels, which sets the tolerance).
"""

from __future__ import annotations

import hashlib
import json
import math
import multiprocessing as mp
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.anomaly.enrichment import EventWindow, aggregate_event_arms
from gcpsig.anomaly.scan import WINDOW_SECONDS
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_fields import STRUCTURED_MODELS, ControlGrid, StructureResponse
from gcpsig.controls.phase4_knn_archives import (
    KNN_STREAMS,
    RESPONSE_KINDS,
    RESPONSE_STREAMS,
    ResponseStatistics,
    fit_structure_response,
    knn_archive_p,
    response_statistics,
)
from gcpsig.controls.phase4_scan_run import (
    EMIT_RECORD,
    N_EGGS,
    RECALL_REPLICATE,
    SCAN_PART_REPLICATES,
    plant_overlays,
    read_record,
    replicate_dir,
    replicate_seed,
    scan_commits,
    write_exclusive,
)
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE
from gcpsig.controls.runners._verdict import run_provenance as run_provenance
from gcpsig.controls.runners._verdict import start_state as start_state
from gcpsig.controls.runners._verdict import unmoved as unmoved
from gcpsig.controls.runners.phase4_enrichment_control import (
    CENTRAL_MAGNITUDES,
    KNN_CROSSCHECK_REPLICATES,
    POSITIVE_REPLICATES,
    POSITIVE_STREAMS,
    RUN_MAGNITUDES,
    SCAN_ARCHIVE_STREAM,
    TYPE_I_REPLICATES,
    TYPE_I_STREAMS,
    DiurnalityResult,
    Phase4EnrichmentControlResult,
    ScanFidelity,
    ScanRecall,
    compose_phase4_enrichment_control,
    events_digest,
    knn_crosscheck,
    phase4_positive_block,
    phase4_type_i_block,
    positive_control,
    recall_placements,
    type_i_arm,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    MAIN_SET_CALENDAR_SHA256 as MAIN_SET_CALENDAR_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import load_calendar as load_calendar
from gcpsig.controls.runners.phase4_enrichment_control import (
    load_main_set_calendar as load_main_set_calendar,
)
from gcpsig.controls.synthetic import SecondOverlay, SharedCoinInterEggGenerator

# ``start_state``, ``unmoved`` and ``run_provenance`` (from ``_verdict``) and the main-set calendar's
# pin and loaders (from ``phase4_enrichment_control``) are re-exported: they lived here until
# 2026-11-28, and moved so that the §6.6 run can use them without reaching the calibration anchor,
# which this module reaches through the recall plant's strength (§7.8-D3).

#: The main set (§4.3), the span every production task runs on, read from its one owner
#: (``gcpsig.config.MAIN_SET``): 2000-01-01 for 5,844 days (5,479, to the end of 2014, until
#: amendment 2026-11-15).
MAIN_SET_START: Final[datetime] = datetime(
    MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=timezone.utc
)
MAIN_SET_DAYS: Final[int] = (MAIN_SET[1] - MAIN_SET[0]).days + 1
#: Designed archives per response kind. Each gives about 280k windows per level, so the level means
#: carry a standard error near 0.003 and four archives pool to about 0.0016.
RESPONSE_ARCHIVES: Final[int] = 4
#: kNN archives per stage-1 task: 100 at 0.66 h each over a 12-worker pool is about 5.5 h.
KNN_PER_TASK: Final[int] = 100

KINDS: Final[tuple[str, ...]] = ("response", "type_i", "positive", "knn")
_NON_DIURNAL: Final[tuple[str, ...]] = ("aligned_run", "aligned_central", "independent_run")


@dataclass(frozen=True)
class RunPlan:
    """The sizes one production run uses; a test builds a small one."""

    grid: ControlGrid
    n_type_i: int = TYPE_I_REPLICATES
    n_knn: int = KNN_CROSSCHECK_REPLICATES
    knn_per_task: int = KNN_PER_TASK
    n_positive: int = POSITIVE_REPLICATES
    n_response: int = RESPONSE_ARCHIVES
    run_magnitudes: tuple[float, ...] = RUN_MAGNITUDES
    central_magnitudes: tuple[float, ...] = CENTRAL_MAGNITUDES
    seed: int = RNG_SEED


def production_plan() -> RunPlan:
    """Return the registered sizes on the main set."""
    return RunPlan(grid=ControlGrid(MAIN_SET_START, MAIN_SET_DAYS))


@dataclass(frozen=True)
class Task:
    """One array task: ``count`` replicates of one part from replicate ``first``."""

    stage: int
    kind: str
    label: str
    first: int
    count: int

    @property
    def name(self) -> str:
        """The task's output file stem, unique within a run."""
        return f"{self.kind}_{self.label}_{self.first:05d}"


def tasks(plan: RunPlan, stage: int) -> list[Task]:
    """Return the run's task table for one stage, in the fixed order the array index reads.

    Raises
    ------
    ValueError
        For a stage other than 1 or 2.
    """
    if stage == 1:
        out = [
            Task(1, "response", "designed", 0, plan.n_response),
            Task(1, "type_i", "null_substrate", 0, plan.n_type_i),
        ]
        out += [Task(1, "positive", p, 0, plan.n_positive) for p in _NON_DIURNAL]
        for model in STRUCTURED_MODELS:
            for first in range(0, plan.n_knn, plan.knn_per_task):
                count = min(plan.knn_per_task, plan.n_knn - first)
                out.append(Task(1, "knn", model.label, first, count))
        return out
    if stage == 2:
        out = [Task(2, "type_i", m.label, 0, plan.n_type_i) for m in STRUCTURED_MODELS]
        out.append(Task(2, "positive", "tod_matched", 0, plan.n_positive))
        return out
    raise ValueError(f"stage must be 1 or 2; got {stage}")


# ------------------------------------------------------------------------------------ run a task

_CONTEXT: dict[str, Any] = {}


def _one(job: tuple[Any, ...]) -> Any:
    """One replicate, in a worker; the plan, events and response are in ``_CONTEXT``."""
    kind, label, extra, r = job
    plan: RunPlan = _CONTEXT["plan"]
    events: Sequence[EventWindow] = _CONTEXT["events"]
    response: StructureResponse | None = _CONTEXT["response"]
    if kind == "type_i":
        return float(
            phase4_type_i_block(
                plan.grid, events, arm=label, first=r, count=1, response=response, seed=plan.seed
            )[0]
        )
    if kind == "positive":
        return float(
            phase4_positive_block(
                plan.grid,
                events,
                placement=label,
                magnitude=extra,
                first=r,
                count=1,
                diurnal_response=response,
                seed=plan.seed,
            )[0]
        )
    if kind == "knn":
        return knn_archive_p(
            plan.grid,
            events,
            model=label,
            replicate=r,
            seed=plan.seed,
            fields_dir=_CONTEXT.get("fields_dir"),
        )
    stats = response_statistics(plan.grid, extra, replicate=r, seed=plan.seed)
    return asdict(stats)


def _jobs(task: Task, plan: RunPlan) -> list[tuple[Any, ...]]:
    replicates = range(task.first, task.first + task.count)
    if task.kind == "response":
        return [("response", task.label, kind, r) for kind in RESPONSE_KINDS for r in replicates]
    if task.kind == "positive":
        grid_m = plan.central_magnitudes if task.label == "aligned_central" else plan.run_magnitudes
        magnitudes = (max(plan.run_magnitudes),) if task.label == "tod_matched" else grid_m
        return [("positive", task.label, float(m), r) for m in magnitudes for r in replicates]
    return [(task.kind, task.label, None, r) for r in replicates]


def run_task(
    task: Task,
    plan: RunPlan,
    events: Sequence[EventWindow],
    *,
    response: StructureResponse | None = None,
    workers: int = 1,
    fields_dir: Path | None = None,
) -> dict[str, Any]:
    """Run one task and return its record: the task, and its values in job order.

    Every record states the stream its replicates drew (:func:`record_stream`), which
    :func:`compose` reads against the registered one (§11, amendment 2026-10-21). *(Only a Type-I
    record did until 2026-10-30: the ``controls/`` round, chunk 2, lens 1, K2.)*

    ``fields_dir`` keeps every kNN archive's field there as its ranks
    (:func:`~gcpsig.controls.phase4_knn_archives.knn_archive_p`); other kinds ignore it.

    Raises
    ------
    ValueError
        If a stage-2 task is run without the fitted response (the structured arms and the
        ToD-matched placement refuse it themselves).
    """
    jobs = _jobs(task, plan)
    _CONTEXT.update(plan=plan, events=tuple(events), response=response, fields_dir=fields_dir)
    if workers > 1:
        with mp.get_context("fork").Pool(workers) as pool:
            values = pool.map(_one, jobs, chunksize=1)
    else:
        values = [_one(j) for j in jobs]
    record: dict[str, Any] = {
        "task": asdict(task),
        "jobs": [[j[0], j[1], j[2], j[3]] for j in jobs],
        "values": values,
        "plan": plan_record(plan),
        "events_sha256": events_digest(events),
        "response": None if response is None else asdict(response),
    }
    record["stream"] = record_stream(task.kind, task.label)
    return record


def record_stream(kind: str, label: str) -> Any:
    """Return the registered stream of a task's replicates: an id, or the response's by covariate.

    Raises
    ------
    ValueError
        For a kind or label with no registered stream.
    """
    if kind == "response":
        return dict(RESPONSE_STREAMS)
    table = {"type_i": TYPE_I_STREAMS, "knn": KNN_STREAMS, "positive": POSITIVE_STREAMS}.get(kind)
    if table is None or label not in table:
        raise ValueError(f"no registered stream for a {kind} task on {label!r}")
    return table[label]


#: The one computing commit whose records state no stream: the 2026-10-16 re-run's (stage 1's array
#: 1019435[], submitted 2026-10-10, and stage 2's ToD-matched placement), whose (a-iii) kNN, (b)
#: placement and response records the 2026-10-21 verdict re-read (``docs/phase4_diagnostics.md`` 2026-10-16, 2026-10-21 second entry).
#: Its stream tables are the registered ones, read from the commit (the ``controls/`` round, chunk
#: 2, lens 1, K2), so its records drew them. A record from any other commit must state its stream.
#: *(This named the 2026-10-07 production run, whose stage 1 ran at ``64b64ad``, until lens 2, C2.)*
RECORDS_BEFORE_STATED_STREAMS: Final[frozenset[str]] = frozenset(
    {"95acd4dffab4e3fe7a3c6b8b50ae366809b80d17"}
)


def _record_commit(record: Mapping[str, Any], attested: Mapping[str, str]) -> str | None:
    """Return the computing commit a record names, or its log attests, as :func:`_part_commit` does."""
    head = (record.get("provenance") or {}).get("git_head")
    if head and head != GIT_COMMIT_UNAVAILABLE:
        return str(head)
    return attested.get(Task(**record["task"]).name)


def _check_streams(records: list[dict[str, Any]], attested: Mapping[str, str]) -> None:
    """Refuse a record whose stated stream is not its registered one, or that states none.

    A Type-I record must always state it (amendment 2026-10-21). Any other must too, unless it was
    computed at a commit of :data:`RECORDS_BEFORE_STATED_STREAMS`.
    """
    for r in records:
        task = Task(**r["task"])
        registered = record_stream(task.kind, task.label)
        if "stream" not in r and task.kind != "type_i":
            if _record_commit(r, attested) in RECORDS_BEFORE_STATED_STREAMS:
                continue
        if r.get("stream") != registered:
            raise ValueError(
                f"{task.name} drew stream {r.get('stream')!r}; the registered stream of a "
                f"{task.kind} task on {task.label} is {registered!r}"
            )


def plan_record(plan: RunPlan) -> dict[str, Any]:
    """Return the plan as the JSON-able form a record carries (tuples as lists, as JSON reads)."""
    record = asdict(plan)
    record["grid"] = {"start": plan.grid.start.isoformat(), "n_days": plan.grid.n_days}
    return json.loads(json.dumps(record))  # type: ignore[no-any-return]


def write_record(record: Mapping[str, Any], out_dir: Path) -> Path:
    """Write a task record as ``<name>.json``, refusing to overwrite one already there.

    Raises
    ------
    FileExistsError
        If the task's record exists.
    """
    task = Task(**record["task"])
    path = out_dir / f"{task.name}.json"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Whole or not at all: a task killed mid-write left a truncated record that the resubmission
    # skipped and compose could not parse (the scripts/ round, lens 5, R5).
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


# ------------------------------------------------------------------- the recall replicate's plant
# The plant's strength is a multiple of ρ_w, the calibration anchor's (§7.8-D3), so this is the
# §6.8.5 code that reaches the anchor. It lived in ``phase4_scan_run`` until 2026-11-28, which
# made the chunked scan reach it too; the §6.6 run reuses that scan on the main set, which the
# anchor's quarantine forbids (``tests/controls/test_anchor_quarantine.py``).

#: The recall plant's strength, a multiple of ρ_w at the replicate's 30 eggs and 900-s windows:
#: it moves planted windows' normal scores by ≈+1.2 at the replicate's planted share, where a
#: ρ_w plant moves them by ≈+0.02 (``docs/phase4_diagnostics.md`` 2026-09-27 and 2026-09-28).
RECALL_PLANT_MULTIPLE: Final[float] = 10.0


def recall_rho() -> float:
    """Return the recall plant's pairwise correlation, :data:`RECALL_PLANT_MULTIPLE` × ρ_w(30, 900 s)."""
    return RECALL_PLANT_MULTIPLE * rho_window_equivalent(N_EGGS, float(WINDOW_SECONDS))


def recall_overlays(
    grid: ControlGrid, events: Sequence[EventWindow], *, seed: int = RNG_SEED
) -> tuple[SecondOverlay, ...]:
    """Return the recall replicate's plants: generator (ii) in integer form at both placements.

    :class:`~gcpsig.controls.synthetic.SharedCoinInterEggGenerator` differs from the null only in
    its correlation, so what the scan sees in a planted window is the plant, not its marginal.
    """
    aligned, independent = recall_placements(grid, events, seed=seed)
    rho = recall_rho()
    return plant_overlays(
        grid, [(aligned, rho), (independent, rho)], plant=SharedCoinInterEggGenerator
    )


def recall_plant_record(
    overlays: Sequence[SecondOverlay], events: Sequence[EventWindow]
) -> dict[str, Any]:
    """Return what the recall replicate's emission records of its plant, and the composition checks.

    ``events_sha256`` is :func:`~gcpsig.controls.runners.phase4_enrichment_control.events_digest`
    of the calendar the plants were placed on (:func:`check_scan_emissions`). The generator and its
    strength are read from the overlays themselves. They were typed constants, so the check compared
    a constant with itself, and an archive planted by a superseded generator would compose (the
    ``scripts/`` round, lens 5, R3). ``seconds_sha256`` digests the planted seconds, so that the
    record shows what stream 34 drew: the counts are equal on any stream, and the verdict's echo of
    it was a constant nothing could contradict (the ``controls/`` round, chunk 3, lens 1).

    Raises
    ------
    ValueError
        If the overlays do not share one generator and one strength.
    """
    kinds = {type(o.generator).__name__ for o in overlays}
    rhos = {getattr(o.generator, "rho", None) for o in overlays}
    if len(kinds) != 1 or len(rhos) != 1:
        raise ValueError(f"the overlays carry generators {sorted(kinds)} at strengths {rhos}")
    rho = rhos.pop()
    rho_w = rho_window_equivalent(N_EGGS, float(WINDOW_SECONDS))
    seconds = hashlib.sha256()
    for overlay in overlays:
        for day in sorted(overlay.seconds):
            seconds.update(day.isoformat().encode())
            seconds.update(np.packbits(overlay.seconds[day]).tobytes())
    return {
        "generator": kinds.pop(),
        "rho_over_rho_w": None if rho is None else float(rho) / rho_w,
        "rho": None if rho is None else float(rho),
        "seconds_planted": [int(sum(m.sum() for m in o.seconds.values())) for o in overlays],
        "seconds_sha256": seconds.hexdigest(),
        "events_sha256": events_digest(events),
    }


def check_scan_emissions(
    scan_dir: Path,
    parts: Sequence[str],
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    seed: int = RNG_SEED,
) -> None:
    """Check each composed scan part's archives were emitted for this composition.

    Each emission record's ``seed`` must be :func:`replicate_seed`'s for its replicate, so a record
    written on another stream than :data:`SCAN_ARCHIVE_STREAM`, the one the verdict echoes, is
    refused. The seed is the one the driver states it passed, not one read back from the archive,
    so this detects code on another stream table and not a draw that ignored its seed (the
    ``controls/`` round, chunk 2, lens 3). The
    driver has recorded it since the record was introduced (2026-09-26); nothing read it until
    2026-10-30 (the ``controls/`` round, chunk 2, lens 1, K2).

    (a-iv)'s replicates must carry no plant. The recall replicate's plant must be the one
    :func:`recall_overlays` gives on ``events``, the calendar being composed: the emission record's
    ``events_sha256`` must be that calendar's digest, and its generator, plant strength and planted
    seconds must equal :func:`recall_plant_record`'s. Until 2026-10-21 nothing tied the two: the
    emit step skipped a replicate already emitted, whatever its calendar, and the composition read
    the plants at its own (the ``scripts/`` round, lens 3, I1: a recall replicate planted on the
    pre-repair calendar reads 1.201 aligned against 0.661 independent on the registered one, and
    fails (b)). A record from before the digest was recorded is checked on the rest, and the rest
    cannot place a plant: the planted seconds are a total per placement, so a calendar that moves a
    window and keeps its length plants the same totals. #96's repair (2026-10-08) is such a move, and
    the registered calendar with it undone passes (the ``scripts/`` round, lens 8, L1). The
    pre-repair calendar fails on the totals only because three other repairs changed lengths. What
    places a digest-less record's calendar is its emit commit's pin, ``MAIN_SET_CALENDAR_SHA256``.

    Raises
    ------
    ValueError
        If a part is not a scan part, an emission record is missing or not an object, its seed is
        not its replicate's, or a replicate's plant is not the one this composition expects.
    """
    unknown = sorted(set(parts) - set(SCAN_PART_REPLICATES))
    if unknown:
        raise ValueError(f"not scan parts: {unknown}")
    for part in parts:
        for r in SCAN_PART_REPLICATES[part]:
            path = replicate_dir(scan_dir, r) / EMIT_RECORD
            if not path.exists():
                raise ValueError(f"replicate {r}: no emission record in {path.parent}")
            emitted = read_record(path)
            if emitted.get("seed") != replicate_seed(r, seed=seed):
                raise ValueError(
                    f"replicate {r} was emitted with seed {emitted.get('seed')!r}, not stream "
                    f"{SCAN_ARCHIVE_STREAM}'s {replicate_seed(r, seed=seed)}"
                )
            plant = emitted.get("plant")
            if r != RECALL_REPLICATE:
                if plant is not None:
                    raise ValueError(f"(a-iv) replicate {r} was emitted with a plant")
                continue
            expected = recall_plant_record(recall_overlays(grid, events, seed=seed), events)
            if not isinstance(plant, dict):
                raise ValueError(f"the recall replicate was emitted without its plant: {path}")
            digest = plant.get("events_sha256")
            if digest is not None and digest != expected["events_sha256"]:
                raise ValueError(f"the recall replicate was planted on calendar {digest}")
            drawn = plant.get("seconds_sha256")  # absent from a record before 2026-10-30
            if drawn is not None and drawn != expected["seconds_sha256"]:
                raise ValueError(f"the recall replicate planted other seconds: {drawn}")
            mismatched = [
                k for k in ("generator", "seconds_planted") if plant.get(k) != expected[k]
            ]
            for k in ("rho", "rho_over_rho_w"):  # a ratio of floats: compared to the last ulps
                value = plant.get(k)
                if not isinstance(value, float) or not isinstance(expected[k], float):
                    mismatched.append(k)
                elif not math.isclose(value, expected[k], rel_tol=1e-12):
                    mismatched.append(k)
            if mismatched:
                raise ValueError(
                    f"the recall replicate's plant differs from this calendar's in {mismatched}"
                )


# ------------------------------------------------------------------------------------ assembly


def _records(
    out_dir: Path, plan: RunPlan, events: Sequence[EventWindow] | None = None
) -> list[dict[str, Any]]:
    """Return every task record in ``out_dir``, checked against its name, plan and events.

    A record is recognised by content, not file name; its events are checked when ``events`` is
    given. Its task must be on the plan's table, its jobs that task's and its values one each: a
    record off the table composed, with its own replicate ids, sizes and magnitudes (the
    ``controls/`` round, chunk 3, lens 1, K7), and a malformed one reached the caller as whatever
    its first use raised (lens 3, I8).
    """
    expect_plan = plan_record(plan)
    expect_events = None if events is None else events_digest(events)
    table = [asdict(t) for t in (*tasks(plan, 1), *tasks(plan, 2))]
    out = []
    for path in sorted(out_dir.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not (isinstance(doc, dict) and isinstance(doc.get("task"), dict)):
            continue
        if doc["task"].get("kind") not in KINDS:
            continue
        if doc.get("plan") != expect_plan:
            raise ValueError(f"{path.name} was run under another plan")
        if doc["task"] not in table:
            raise ValueError(f"{path.name} is not a task on this plan's table")
        task = Task(**doc["task"])
        if task.name != path.stem:
            raise ValueError(f"{path.name} holds the record of {task.name}")
        if expect_events is not None and doc.get("events_sha256") != expect_events:
            raise ValueError(f"{path.name} was run on another event calendar")
        if doc.get("jobs") != [list(job) for job in _jobs(task, plan)]:
            raise ValueError(f"{path.name} did not run its task's jobs")
        values, provenance = doc.get("values"), doc.get("provenance")
        if not (isinstance(values, list) and len(values) == len(doc["jobs"])):
            raise ValueError(f"{path.name} does not hold one value a job")
        if not (
            provenance is None
            or (
                isinstance(provenance, dict)
                and isinstance(provenance.get("git_head"), (str, type(None)))
            )
        ):
            raise ValueError(f"{path.name}'s provenance is not readable: {provenance!r}")
        out.append(doc)
    return out


_LOG_HEAD = re.compile(r"^\s*HEAD\s*:\s*([0-9a-f]{7,40})\s*$")
_LOG_WROTE = re.compile(r"^wrote\s+\S*?([^/\s]+)\.json\s*$")


def attest_commits_from_logs(log_dir: Path) -> dict[str, str]:
    """Map each record a job wrote to the commit its PBS log names, as ``{record name: sha}``.

    The task PBS logs print ``HEAD    : <sha>`` and ``wrote <path>/<name>.json``. Atlas's git 1.8.3
    left every stage-1 record's ``git_head`` null (``docs/phase4_diagnostics.md`` 2026-09-26, fifth
    entry), so for those records the log is the only witness of the code that ran.

    Raises
    ------
    ValueError
        If a log that wrote a record names no commit, or two logs attest different commits for one
        record.
    """
    out: dict[str, str] = {}
    for path in sorted(p for p in log_dir.iterdir() if p.is_file()):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        heads = {m.group(1) for line in lines if (m := _LOG_HEAD.match(line))}
        wrote = [m.group(1) for line in lines if (m := _LOG_WROTE.match(line))]
        if not wrote:
            continue
        if len(heads) != 1:
            raise ValueError(f"{path.name} wrote records but names {len(heads)} commits")
        head = next(iter(heads))
        for name in wrote:
            if out.setdefault(name, head) != head:
                raise ValueError(f"{name} is attested at {out[name]} and at {head}")
    return out


def _part_commit(
    records: list[dict[str, Any]], what: str, attested: Mapping[str, str]
) -> dict[str, str]:
    """Return the one computing commit of a part's records, from their provenance or their logs.

    A record names no commit when its ``git_head`` is null (Atlas's git 1.8.3 at ``64b64ad``) or
    :data:`~gcpsig.controls.runners._verdict.GIT_COMMIT_UNAVAILABLE`, which the current writer
    records where git cannot run; either is read from its log (review, chunk 6, round 8, L3).
    ``GIT_COMMIT_UNAVAILABLE`` also marks a built copy (``code_commit``), whose log would name the
    repository's HEAD, not the code's commit. No record of one exists: the drivers' start check
    (:func:`start_state`) refuses a built copy before any record is written, so the log reading
    applies only where git failed after it passed (the ``scripts/`` round, chunk 2, lens 1, K8).

    Raises
    ------
    ValueError
        If a record names no commit and none is attested for it, or the part mixes commits.
    """
    commits, sources = set(), set()
    for r in records:
        head = (r.get("provenance") or {}).get("git_head")
        name = Task(**r["task"]).name
        if head and head != GIT_COMMIT_UNAVAILABLE:
            commits.add(head)
            sources.add("record")
        elif name in attested:
            commits.add(attested[name])
            sources.add("log")
        else:
            raise ValueError(f"{name} names no commit and none is attested for it")
    if len(commits) != 1:
        raise ValueError(f"{what} mixes commits {sorted(commits)}")
    return {"commit": commits.pop(), "source": "log" if "log" in sources else "record"}


#: How far a stage-2 record's response may sit from the composing re-fit, as a fraction of the
#: re-fit's largest coefficient. The fit's last bit follows the host's BLAS kernel (one ULP in 169
#: of 200 fits between two kernels, 1.4e-16 of the largest coefficient at most), so exact equality
#: refused composition on any host but the fitting one; any change to the fit's arithmetic moves it
#: by far more (amendment 2026-10-02, seventh entry; ``docs/phase4_diagnostics.md`` 2026-10-02,
#: fourth entry).
RESPONSE_REFIT_RTOL: Final[float] = 1e-12


def _matches_fit(response: Any, fitted: Mapping[str, float]) -> bool:
    """Whether a recorded response is the re-fit's, coefficient by coefficient, to the tolerance."""
    if not isinstance(response, Mapping) or set(response) != set(fitted):
        return False
    scale = max(abs(v) for v in fitted.values())
    return all(
        isinstance(response[k], (int, float))
        and abs(response[k] - v) <= RESPONSE_REFIT_RTOL * scale
        for k, v in fitted.items()
    )


def _contiguous(records: list[dict[str, Any]], expect: int, what: str) -> list[Any]:
    """Concatenate records' values in replicate order, requiring replicates 0 .. expect-1.

    Since K7 the table check owns the "duplicated" half, and for a type-I arm, one task, all of it;
    the "missing" half and the count still fire for the kNN blocks (the ``controls/`` round, chunk 3,
    lens 8, L6).
    """
    records = sorted(records, key=lambda r: int(r["task"]["first"]))
    values: list[Any] = []
    next_first = 0
    for r in records:
        if int(r["task"]["first"]) != next_first:
            raise ValueError(f"{what}: replicate {next_first} missing or duplicated")
        values.extend(r["values"])
        next_first += int(r["task"]["count"])
    if next_first != expect:
        raise ValueError(f"{what}: {next_first} replicates recorded, {expect} planned")
    return values


def fit_response(out_dir: Path, plan: RunPlan) -> StructureResponse:
    """Fit the second-order response from stage 1's designed-archive record.

    Raises
    ------
    ValueError
        If the record is missing, incomplete, or was run under another plan.
    """
    found = [r for r in _records(out_dir, plan) if r["task"]["kind"] == "response"]
    # Since K7, `_records` admits one record a task, and the table holds one response task, so
    # only the "none" half can fire here; the table check refuses a second record first (the
    # ``controls/`` round, chunk 3, lens 8, L6). Kept as the stated contract.
    if len(found) != 1:
        raise ValueError(f"expected one response record; found {len(found)}")
    by_kind: dict[str, list[ResponseStatistics]] = {k: [] for k in RESPONSE_KINDS}
    for (_, _, kind, _), stats in zip(found[0]["jobs"], found[0]["values"], strict=True):
        # One step past I8: a value of another shape reached the caller as `TypeError` or
        # `KeyError` (lens 8, L8). One of another kind is refused by `fit_structure_response`.
        if not (
            isinstance(stats, Mapping)
            and isinstance(stats.get("kind"), str)
            and isinstance(stats.get("moments"), list)
            and isinstance(stats.get("cross"), list)
        ):
            raise ValueError(f"a {kind} response value is not a statistics record: {stats!r}")
        by_kind[kind].append(
            ResponseStatistics(
                kind=stats["kind"], moments=tuple(stats["moments"]), cross=tuple(stats["cross"])
            )
        )
    # Unreachable since K7 too: the jobs check fixes the archives a kind at `n_response`.
    if any(len(v) != plan.n_response for v in by_kind.values()):
        raise ValueError("the response record does not hold every planned archive")
    return fit_structure_response(by_kind)


def compose(
    out_dir: Path,
    plan: RunPlan,
    events: Sequence[EventWindow],
    *,
    response: StructureResponse | None = None,
    fidelity: ScanFidelity | None = None,
    recall: ScanRecall | None = None,
    diurnality: tuple[DiurnalityResult, ...] | None = None,
    attested: Mapping[str, str] | None = None,
    scan_dir: Path | None = None,
    typed_scan_commits: Mapping[str, str | None] | None = None,
) -> Phase4EnrichmentControlResult:
    """Assemble the verdict from the task records in ``out_dir`` and any real-scan parts.

    Each part names its computing commit (amendment 2026-10-02, fourth entry): a record's own
    ``git_head``, or failing that the commit ``attested`` for it from its job's log
    (:func:`attest_commits_from_logs`). The real-scan parts' commits are read here from their own
    emission, fit and per-chunk records in ``scan_dir``, block records being the fallback for a
    scan made before 2026-10-21
    (:func:`~gcpsig.controls.phase4_scan_run.scan_commits`): ``"fidelity"``, which (c)'s
    diurnality shares, and ``"recall"``. A commit in ``typed_scan_commits`` is a cross-check and
    must agree with them. Until 2026-10-21 the commits were typed on the command line and recorded
    as read from a log (the ``scripts/`` round, lens 1, K2); until the same day's lens 2 (C3),
    ``compose`` took them from its caller and recorded any it was given as read from a record.

    The structured arms and the ToD-matched placement (stage 2) read the fitted response. It is
    re-fitted here from stage 1's statistics (:func:`fit_response`), and every stage-2 record, and
    ``response`` if given, must carry that fit to within :data:`RESPONSE_REFIT_RTOL`:
    ``fit-response`` runs on the login node and writes no log, so the recomputation is its witness,
    and the statistics' record names its commit as the verdict's ``response`` part (amendment
    2026-10-02, sixth and seventh entries).

    A part is included only if every one of its replicates is recorded; a part partly run is an
    error, a part not run is simply absent — and the composition then reads it as not recorded.

    Every Type-I record must state its arm's registered stream (:data:`TYPE_I_STREAMS`), which the
    arm then carries into the verdict's echo, and the gate audits the echo: the arms of 2026-10-16
    drew the streams the adopted design was chosen on, and state none (amendment 2026-10-21). Every
    other record must state its registered stream too, but for the pre-2026-10-30 records of
    :data:`RECORDS_BEFORE_STATED_STREAMS`; the verdict echoes every composed part's streams
    (:func:`~gcpsig.controls.runners.phase4_enrichment_control.part_streams`), and the real-scan
    parts' emission records must carry their replicates' seeds (the ``controls/`` round, chunk 2,
    lens 1, K2).

    Raises
    ------
    ValueError
        If a part is recorded incompletely, a record was run under another plan, event calendar
        or response, is not a task on the plan's table, states another stream than its registered
        one, or none where it must, or no arm or placement is recorded at all; if stage 2 is
        recorded without stage 1's response statistics, or ``response`` is not their fit; if a
        record names no commit and none is attested, or a part mixes commits; if a real-scan part is composed
        without ``scan_dir``, its records name no single commit or leave a chunk unclaimed, its
        archives were not emitted for this calendar (the recall plant), or a typed commit disagrees
        with them or is given without ``scan_dir``.
    """
    records = _records(out_dir, plan, events)
    stage_2 = [r for r in records if r["task"]["stage"] == 2]
    if stage_2 or response is not None:
        fitted = asdict(fit_response(out_dir, plan))
        if response is not None and not _matches_fit(asdict(response), fitted):
            raise ValueError("the response given is not the fit of stage 1's statistics")
        for r in stage_2:
            if not _matches_fit(r.get("response"), fitted):
                raise ValueError(f"{Task(**r['task']).name} was run with another response")

    def of(kind: str, label: str) -> list[dict[str, Any]]:
        return [r for r in records if r["task"]["kind"] == kind and r["task"]["label"] == label]

    def of_kind(kind: str) -> list[dict[str, Any]]:
        return [r for r in records if r["task"]["kind"] == kind]

    attested = attested or {}
    _check_streams(records, attested)
    arms = []
    for label in ("null_substrate", *(m.label for m in STRUCTURED_MODELS)):
        found = of("type_i", label)
        if found:
            values = _contiguous(found, plan.n_type_i, label)
            arms.append(type_i_arm(label, values, stream=TYPE_I_STREAMS[label]))
    knn = []
    for m in STRUCTURED_MODELS:
        found = of("knn", m.label)
        if found:
            knn.append(knn_crosscheck(m.label, _contiguous(found, plan.n_knn, f"knn {m.label}")))
    curves: dict[str, dict[float, list[float]]] = {}
    for placement in (*_NON_DIURNAL, "tod_matched"):
        found = of("positive", placement)
        if not found:
            continue
        if len(found) != 1:  # unreachable since K7: the table holds one task a placement (L6)
            raise ValueError(f"positive {placement}: {len(found)} records, expected one")
        curve: dict[float, list[float]] = {}
        for (_, _, magnitude, _), p in zip(found[0]["jobs"], found[0]["values"], strict=True):
            if not 0.0 <= float(p) <= 1.0:
                raise ValueError(f"positive {placement}: {p!r} is not a p-value")
            curve.setdefault(float(magnitude), []).append(float(p))
        curves[placement] = curve
    if not arms or not curves:
        raise ValueError("no type-I arm or no positive placement is recorded")
    scan_parts = [
        part
        for part, given in (
            ("fidelity", fidelity if fidelity is not None else diurnality),
            ("recall", recall),
        )
        if given is not None
    ]
    if scan_dir is None:
        if any((typed_scan_commits or {}).values()):
            raise ValueError("a scan commit was typed without the scan directory")
        commits: dict[str, str] = {}
    else:
        commits = scan_commits(scan_dir, scan_parts, typed_scan_commits, grid=plan.grid)
        check_scan_emissions(scan_dir, scan_parts, plan.grid, events, seed=plan.seed)
    part_commits = {
        "type_i": _part_commit(of_kind("type_i"), "the type-I arms", attested),
        "positive": _part_commit(of_kind("positive"), "the positive placements", attested),
    }
    if knn:
        part_commits["knn"] = _part_commit(of_kind("knn"), "the kNN cross-checks", attested)
    if stage_2:
        part_commits["response"] = _part_commit(
            of_kind("response"), "the response statistics", attested
        )
    # A composed scan part with no commit named is refused by the composer (``commit_failures``).
    for part, given in (("fidelity", fidelity), ("recall", recall), ("diurnality", diurnality)):
        key = "fidelity" if part == "diurnality" else part
        if given is not None and key in commits:
            part_commits[part] = {"commit": commits[key], "source": "record"}
    headline = {e.event_id for e in aggregate_event_arms(events).headline}
    return compose_phase4_enrichment_control(
        arms=arms,
        positive=positive_control(curves, recall=recall),
        knn=knn,
        fidelity=fidelity,
        diurnality=diurnality,
        grid=plan.grid,
        n_headline_events=len(headline),
        events_sha256=events_digest(events),
        part_commits=part_commits,
        seed=plan.seed,
    )
