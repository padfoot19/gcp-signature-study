"""Tests for ``gcpsig.controls.phase4_control_run`` — the §6.8.5 production run's orchestration.

Oracles: the control's own block functions called directly (a task must return exactly what the
block returns, however many workers ran it); the planned replicate ranges (the task table must
cover every replicate once); and hand-built records whose composition is known.
"""

from __future__ import annotations

import inspect
import json
import math
import re
import resource
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.phase4_control_run import (
    RECORDS_BEFORE_STATED_STREAMS,
    RunPlan,
    Task,
    _jobs,
    attest_commits_from_logs,
    compose,
    fit_response,
    load_calendar,
    load_main_set_calendar,
    plan_record,
    production_plan,
    recall_overlays,
    recall_plant_record,
    record_stream,
    run_provenance,
    run_task,
    start_state,
    tasks,
    unmoved,
    write_record,
)
from gcpsig.controls.phase4_fields import STRUCTURED_MODELS, ControlGrid, StructureResponse
from gcpsig.controls.phase4_knn_archives import (
    KNN_STREAMS,
    RESPONSE_LEVELS,
    RESPONSE_STREAMS,
    ResponseStatistics,
    fit_structure_response,
    knn_archive_p,
    response_statistics,
)
from gcpsig.controls.phase4_scan_run import (
    EMIT_RECORD,
    FIDELITY_REPLICATE_IDS,
    FIT_RECORD,
    RECALL_REPLICATE,
    block_record_name,
    replicate_dir,
    replicate_seed,
    scan_chunks,
)
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE
from gcpsig.controls.runners.phase4_enrichment_control import (
    DESIGN_MEASUREMENT_STREAMS,
    POSITIVE_STREAMS,
    TYPE_I_STREAMS,
    DiurnalityResult,
    ScanFidelity,
    ScanRecall,
    events_digest,
    phase4_positive_block,
    phase4_type_i_block,
    type_i_arm,
)

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

UTC = timezone.utc
GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 150)
EVENTS = tuple(
    EventWindow(
        i,
        pd.Timestamp("2001-03-04", tz="UTC") + pd.Timedelta(days=4 * i, hours=(5 * i) % 24),
        pd.Timestamp("2001-03-04", tz="UTC") + pd.Timedelta(days=4 * i, hours=(5 * i) % 24 + 1),
    )
    for i in range(30)
)
SMALL = RunPlan(
    grid=GRID,
    n_type_i=4,
    n_knn=3,
    knn_per_task=2,
    n_positive=2,
    n_response=1,
    run_magnitudes=(0.0, 0.5),
    central_magnitudes=(0.0, 4.0),
)
RESPONSE = StructureResponse(
    variance=0.05, variance_sq=0.01, mean=0.05, mean_sq=0.01, lag=0.05, lag_sq=0.01
)


STRONG = 2.0  # moves weekly_1's p-values at replicates 1 and 2, against zero and against half


def _uniform_response(b: float) -> StructureResponse:
    return StructureResponse(variance=b, variance_sq=b, mean=b, mean_sq=b, lag=b, lag_sq=b)


# ---------------------------------------------------------------------------------- the table


class TestTaskTable:
    def test_production_sizes(self) -> None:
        """Oracle: the amendment's counts — 9,900 per arm, 1,000 kNN archives, 800 per point."""
        plan = production_plan()
        assert (plan.grid.n_days, plan.n_type_i, plan.n_knn, plan.n_positive) == (
            5_844,
            9_900,
            1_000,
            800,
        )
        assert len(tasks(plan, 1)) == 2 + 3 + 7 * 10 and len(tasks(plan, 2)) == 7 + 1

    def test_every_knn_replicate_is_planned_once(self) -> None:
        for model in STRUCTURED_MODELS:
            ranges = [
                range(t.first, t.first + t.count)
                for t in tasks(SMALL, 1)
                if t.kind == "knn" and t.label == model.label
            ]
            covered = [r for block in ranges for r in block]
            assert covered == list(range(SMALL.n_knn))

    def test_stage_two_is_what_needs_the_response(self) -> None:
        second = tasks(SMALL, 2)
        assert {t.label for t in second} == {m.label for m in STRUCTURED_MODELS} | {"tod_matched"}
        needs = {("type_i", m.label) for m in STRUCTURED_MODELS} | {("positive", "tod_matched")}
        assert not {(t.kind, t.label) for t in tasks(SMALL, 1)} & needs
        with pytest.raises(ValueError):
            tasks(SMALL, 3)

    def test_names_are_unique(self) -> None:
        names = [t.name for s in (1, 2) for t in tasks(SMALL, s)]
        assert len(names) == len(set(names))


# ------------------------------------------------------------------------------------- a task


class TestRunTask:
    def test_a_task_returns_what_the_block_returns_for_any_worker_count(self) -> None:
        """Oracle: the control's block over the same replicates, called directly."""
        task = Task(1, "type_i", "null_substrate", 0, 4)
        expected = phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=0, count=4)
        for workers in (1, 3):
            record = run_task(task, SMALL, EVENTS, workers=workers)
            np.testing.assert_array_equal(record["values"], expected)

    def test_every_record_states_its_registered_stream(self) -> None:
        """The record names the stream its replicates drew, which ``compose`` reads.

        Oracle: each part's registered table. A Type-I record has stated it since 2026-10-21; the
        other kinds since 2026-10-30 (§11; the ``controls/`` round, chunk 2, lens 1, K2), when a
        positive record stated none.
        """
        for task in (
            Task(1, "type_i", "null_substrate", 0, 1),
            Task(2, "type_i", "weekly_1", 0, 1),
        ):
            record = run_task(task, SMALL, EVENTS, response=RESPONSE)
            assert record["stream"] == TYPE_I_STREAMS[task.label]
        positive = run_task(Task(1, "positive", "aligned_run", 0, 1), SMALL, EVENTS)
        assert positive["stream"] == POSITIVE_STREAMS["aligned_run"] == 30
        knn = run_task(Task(1, "knn", "era_1", 0, 1), SMALL, EVENTS)
        assert knn["stream"] == KNN_STREAMS["era_1"] == 40
        response = run_task(Task(1, "response", "designed", 0, 1), SMALL, EVENTS)
        assert response["stream"] == RESPONSE_STREAMS == {"variance": 60, "mean": 61, "lag": 62}

    def test_a_response_task_is_its_archives_statistics(self) -> None:
        """Oracle: ``response_statistics`` per kind, called directly, at the task's replicates."""
        record = run_task(Task(1, "response", "designed", 1, 1), SMALL, EVENTS)
        assert record["jobs"] == [
            ["response", "designed", k, 1] for k in ("variance", "mean", "lag")
        ]
        assert record["values"] == [
            asdict(response_statistics(GRID, k, replicate=1)) for k in ("variance", "mean", "lag")
        ]

    def test_a_knn_task_is_its_archives(self) -> None:
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 20)
        plan = RunPlan(grid=grid, n_knn=5, knn_per_task=2)
        events = [e for e in EVENTS if e.end < pd.Timestamp(grid.end)]
        record = run_task(Task(1, "knn", "diurnal_1", 3, 2), plan, events)
        expected = [knn_archive_p(grid, events, model="diurnal_1", replicate=r) for r in (3, 4)]
        assert record["values"] == expected
        # A p-value here is k/3. ``weekly_1`` reads 1.0 on replicates 0-4, so it told no archive
        # from another; these two differ, and differ from the same replicates of ``era_1``.
        assert len(set(expected)) == 2

    def test_a_knn_task_keeps_every_archive_s_field(self, tmp_path: Path) -> None:
        """One ranks file per archive, under any worker count, and the values unchanged; a task of
        another kind writes nothing there."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 20)
        plan = RunPlan(grid=grid, n_knn=5, knn_per_task=2)
        events = [e for e in EVENTS if e.end < pd.Timestamp(grid.end)]
        plain = run_task(Task(1, "knn", "diurnal_1", 3, 2), plan, events)
        kept = run_task(
            Task(1, "knn", "diurnal_1", 3, 2), plan, events, workers=2, fields_dir=tmp_path / "f"
        )
        assert kept["values"] == plain["values"]
        assert (
            len(set(plain["values"])) == 2
        )  # not saturated: see ``test_a_knn_task_is_its_archives``
        assert sorted(f.name for f in (tmp_path / "f").iterdir()) == [
            "diurnal_1_00003.npy",
            "diurnal_1_00004.npy",
        ]
        run_task(
            Task(1, "type_i", "null_substrate", 0, 1), SMALL, EVENTS, fields_dir=tmp_path / "g"
        )
        assert not (tmp_path / "g").exists()

    def test_positive_tasks_cover_their_grid(self) -> None:
        """Oracle: the placement's block at each magnitude, called directly."""
        record = run_task(Task(1, "positive", "aligned_central", 0, 2), SMALL, EVENTS, workers=2)
        assert [j[2] for j in record["jobs"]] == [0.0, 0.0, 4.0, 4.0]
        expected = [
            float(p)
            for m in (0.0, 4.0)
            for p in phase4_positive_block(
                GRID, EVENTS, placement="aligned_central", magnitude=m, first=0, count=2
            )
        ]
        assert record["values"] == expected

    def test_stage_two_carries_the_response_into_the_workers(self) -> None:
        """Oracle: the structured arm's block with the same response, called directly. ``RESPONSE``
        moves neither p-value here (0.6364, 0.2273 at zero too), so it could not show which response
        a worker read; this one does, against zero and against half of it."""
        strong = _uniform_response(STRONG)
        expected = phase4_type_i_block(
            GRID, EVENTS, arm="weekly_1", first=1, count=2, response=strong
        )
        for other in (0.0, STRONG / 2):
            assert not np.array_equal(
                expected,
                phase4_type_i_block(
                    GRID,
                    EVENTS,
                    arm="weekly_1",
                    first=1,
                    count=2,
                    response=_uniform_response(other),
                ),
            )
        record = run_task(
            Task(2, "type_i", "weekly_1", 1, 2), SMALL, EVENTS, response=strong, workers=2
        )
        np.testing.assert_array_equal(record["values"], expected)
        assert StructureResponse(**record["response"]) == strong

    def test_the_tod_matched_placement_runs_at_the_largest_run_magnitude(self) -> None:
        record = run_task(
            Task(2, "positive", "tod_matched", 0, 1), SMALL, EVENTS, response=RESPONSE
        )
        assert [j[2] for j in record["jobs"]] == [max(SMALL.run_magnitudes)]

    def test_the_tod_matched_placement_carries_the_response(self) -> None:
        """Oracle: the placement's block with the same response, called directly."""
        top = max(SMALL.run_magnitudes)
        strong = _uniform_response(STRONG)
        kw: dict[str, Any] = {"placement": "tod_matched", "magnitude": top, "first": 0, "count": 2}
        expected = phase4_positive_block(GRID, EVENTS, diurnal_response=strong, **kw)
        zero = phase4_positive_block(GRID, EVENTS, diurnal_response=_uniform_response(0.0), **kw)
        assert not np.array_equal(expected, zero)
        record = run_task(Task(2, "positive", "tod_matched", 0, 2), SMALL, EVENTS, response=strong)
        np.testing.assert_array_equal(record["values"], expected)

    def test_stage_two_without_the_response_refuses(self) -> None:
        with pytest.raises(ValueError):
            run_task(Task(2, "type_i", "era_1", 0, 1), SMALL, EVENTS)

    def test_a_record_is_never_overwritten(self, tmp_path: Path) -> None:
        record = run_task(Task(1, "type_i", "null_substrate", 0, 1), SMALL, EVENTS)
        write_record(record, tmp_path)
        with pytest.raises(FileExistsError):
            write_record(record, tmp_path)


# ---------------------------------------------------------------------------------- assembly


def _record(
    kind: str,
    label: str,
    first: int,
    values: list[Any],
    jobs: list[Any] | None = None,
    events: tuple[EventWindow, ...] = EVENTS,
    git_head: str | None = "64b64ad",
) -> dict[str, Any]:
    stage = 2 if (kind == "type_i" and label != "null_substrate") or label == "tod_matched" else 1
    record: dict[str, Any] = {
        "task": {
            "stage": stage,
            "kind": kind,
            "label": label,
            "first": first,
            "count": len(values) if jobs is None else len({job[3] for job in jobs}),
        },
        "jobs": jobs
        if jobs is not None
        else [[kind, label, None, first + i] for i in range(len(values))],
        "values": values,
        "plan": plan_record(SMALL),
        "events_sha256": events_digest(events),
        "provenance": {"git_head": git_head},
    }
    record["stream"] = record_stream(kind, label)
    return record


def _scan_record(
    scan_dir: Path, replicate: int, head: str, planted_on: tuple[EventWindow, ...] = EVENTS
) -> None:
    """Write one scan replicate's records as the recorded scans have them, each naming ``head``.

    The emission record carries the recall plant on ``EVENTS`` (``recall_plant_record``), and one
    block record claims every chunk of ``SMALL``'s grid.
    """
    rep = replicate_dir(scan_dir, replicate)
    rep.mkdir(parents=True)
    provenance = {"git_head": head}
    plant = (
        recall_plant_record(recall_overlays(GRID, planted_on), planted_on)
        if replicate == RECALL_REPLICATE
        else None
    )
    emitted = {"seed": replicate_seed(replicate), "plant": plant, "provenance": provenance}
    (rep / EMIT_RECORD).write_text(json.dumps(emitted))
    (rep / FIT_RECORD).write_text(json.dumps({"provenance": provenance}))
    chunks = [c.index for c in scan_chunks(GRID)]
    name = block_record_name(15, "20261015T134758")
    (rep / name).write_text(json.dumps({"chunks_scanned": chunks, "provenance": provenance}))


def _write(out: Path, record: dict[str, Any]) -> None:
    task = Task(**record["task"])
    (out / f"{task.name}.json").write_text(json.dumps(record))


def _positive(
    label: str, mags: tuple[float, ...], p: float, events: tuple[EventWindow, ...]
) -> dict[str, Any]:
    jobs = [["positive", label, m, r] for m in mags for r in range(2)]
    return _record("positive", label, 0, [p] * len(jobs), jobs, events)


def _minimal(out: Path, events: tuple[EventWindow, ...] = EVENTS) -> None:
    out.mkdir(exist_ok=True)
    _write(out, _record("type_i", "null_substrate", 0, [0.5, 0.4, 0.3, 0.9], events=events))
    _write(out, _positive("aligned_run", (0.0, 0.5), 0.001, events))
    _write(out, _positive("aligned_central", (0.0, 4.0), 0.001, events))
    _write(out, _positive("independent_run", (0.0, 0.5), 0.6, events))


def _with_knn(out: Path, label: str = "weekly_1") -> RunPlan:
    """``_minimal``'s records under a plan of 1,000 kNN archives, and that cross-check's two blocks."""
    plan = replace(SMALL, n_knn=1_000, knn_per_task=500)
    _minimal(out)
    for path in out.glob("*.json"):
        record = json.loads(path.read_text())
        record["plan"] = plan_record(plan)
        path.write_text(json.dumps(record))
    for first in (0, 500):
        block = _record("knn", label, first, [0.5] * 500)
        block["plan"] = plan_record(plan)
        _write(out, block)
    return plan


def _whole_run(out: Path, p_tod: float = 0.6) -> tuple[RunPlan, StructureResponse, Path]:
    """A record for every task on the table of ``SMALL`` at 1,000 kNN archives, as the cross-check
    reads, and the real-scan parts' records."""
    plan = replace(SMALL, n_knn=1_000, knn_per_task=500)
    _minimal(out)
    fitted = _response_record(out)
    for task in tasks(plan, 1):
        if task.kind == "knn":
            _write(out, _record("knn", task.label, task.first, [0.5] * task.count))
    for task in tasks(plan, 2):
        if task.kind == "type_i":
            record = _record("type_i", task.label, 0, [0.5, 0.4, 0.3, 0.2])
        else:
            jobs = [["positive", task.label, max(plan.run_magnitudes), r] for r in range(2)]
            record = _record("positive", task.label, 0, [p_tod] * 2, jobs)
        record["response"] = asdict(fitted)
        _write(out, record)
    for path in out.glob("*.json"):
        record = json.loads(path.read_text())
        record["plan"] = plan_record(plan)
        path.write_text(json.dumps(record))
    scan = out / "scan"
    for r in (*FIDELITY_REPLICATE_IDS, RECALL_REPLICATE):
        _scan_record(scan, r, "dc5278c")
    return plan, fitted, scan


class TestTheWholeRun:
    """Every part as the recorded run has it: all eight arms, all seven cross-checks, the ToD-matched
    placement and the three scan parts. The other fixtures hold a part or two, and each is read."""

    FIDELITY = ScanFidelity(
        q=(7.0, 6.0, 8.0),
        pooled_q=21.0,
        band=38.94,
        passed=True,
        lag1=(0.66,) * 3,
        lag2=(0.33,) * 3,
        headline_p=(0.4, 0.5, 0.6),
    )
    RECALL = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
    DIURNALITY = tuple(
        DiurnalityResult(acf_at_period=0.1 * (r + 1), tod_amplitude=0.2) for r in range(3)
    )

    def _compose(self, out: Path, plan: RunPlan, scan: Path, response: StructureResponse) -> Any:
        return compose(
            out,
            plan,
            EVENTS,
            response=response,
            fidelity=self.FIDELITY,
            recall=self.RECALL,
            diurnality=self.DIURNALITY,
            scan_dir=scan,
        )

    def test_it_composes_as_no_stand_in_and_every_part_is_read(self, tmp_path: Path) -> None:
        plan, fitted, scan = _whole_run(tmp_path)
        result = self._compose(tmp_path, plan, scan, fitted)
        labels = {m.label for m in STRUCTURED_MODELS}
        assert {a.label for a in result.type_i.arms} == {"null_substrate"} | labels
        assert {k.label for k in result.type_i.knn_crosscheck} == labels
        assert result.positive.tod_matched_rate == 0.0
        assert result.diurnality == self.DIURNALITY
        assert set(result.part_commits) == {
            "type_i",
            "response",
            "knn",
            "positive",
            "fidelity",
            "recall",
            "diurnality",
        }
        assert result.part_commits["diurnality"] == {"commit": "dc5278c", "source": "record"}
        assert result.synthetic_stand_in is False and result.passed is True

    def test_the_tod_matched_placement_decides(self, tmp_path: Path) -> None:
        """The mirror: a ToD-matched placement rejecting at the top magnitude fails (b)."""
        plan, fitted, scan = _whole_run(tmp_path, p_tod=0.001)
        result = self._compose(tmp_path, plan, scan, fitted)
        assert result.positive.tod_matched_rate == 1.0
        assert result.positive.discrimination_passed is False and result.passed is False


class TestComputingCommits:
    """Each part names the commit that computed it (amendment 2026-10-02, fourth entry; S3)."""

    def test_a_part_names_its_records_commit(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        result = compose(tmp_path, SMALL, EVENTS)
        assert result.part_commits["type_i"] == {"commit": "64b64ad", "source": "record"}
        assert set(result.part_commits) == {"type_i", "positive"}

    def test_a_null_git_head_is_refused_unless_attested(self, tmp_path: Path) -> None:
        """Atlas's git 1.8.3 left stage 1's git_head null; only the job's log names the commit."""
        _minimal(tmp_path)
        _write(
            tmp_path, _record("type_i", "null_substrate", 0, [0.5, 0.4, 0.3, 0.9], git_head=None)
        )
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)
        result = compose(
            tmp_path, SMALL, EVENTS, attested={"type_i_null_substrate_00000": "64b64ad"}
        )
        assert result.part_commits["type_i"] == {"commit": "64b64ad", "source": "log"}

    def test_one_unattested_null_head_beside_a_named_one_is_refused(self, tmp_path: Path) -> None:
        """The part's other record names a commit, so only the null-head refusal can fire (round 7,
        V4: with both heads null the empty commit set tripped the mixing check instead)."""
        plan = _with_knn(tmp_path)
        path = tmp_path / "knn_weekly_1_00500.json"
        record = json.loads(path.read_text())
        record["provenance"]["git_head"] = None
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, plan, EVENTS)
        attested = {"knn_weekly_1_00500": "64b64ad"}
        result = compose(tmp_path, plan, EVENTS, attested=attested)
        assert result.part_commits["knn"] == {"commit": "64b64ad", "source": "log"}

    def test_the_unavailable_sentinel_is_read_from_the_log(self, tmp_path: Path) -> None:
        """The current writer records ``"unknown"`` where git cannot run; it names no commit, so
        the log's attestation applies (review, chunk 6, round 8, L3)."""
        _minimal(tmp_path)
        record = _record("type_i", "null_substrate", 0, [0.5, 0.4, 0.3, 0.9], git_head="unknown")
        _write(tmp_path, record)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)
        result = compose(
            tmp_path, SMALL, EVENTS, attested={"type_i_null_substrate_00000": "64b64ad"}
        )
        assert result.part_commits["type_i"] == {"commit": "64b64ad", "source": "log"}

    def test_a_part_mixing_commits_is_refused(self, tmp_path: Path) -> None:
        plan = _with_knn(tmp_path)
        assert compose(tmp_path, plan, EVENTS).part_commits["knn"]["commit"] == "64b64ad"
        path = tmp_path / "knn_weekly_1_00500.json"
        record = json.loads(path.read_text())
        record["provenance"]["git_head"] = "8a813c4"
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, plan, EVENTS)

    def test_a_scan_part_without_its_commit_is_refused(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        recall = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, recall=recall)
        scan = tmp_path / "scan"
        _scan_record(scan, RECALL_REPLICATE, "dc5278c")
        result = compose(tmp_path, SMALL, EVENTS, recall=recall, scan_dir=scan)
        # Read from the scan's own records (lens 1, K2; read by compose itself since lens 2, C3).
        assert result.part_commits["recall"] == {"commit": "dc5278c", "source": "record"}

    def test_a_recall_replicate_planted_on_another_calendar_is_refused(
        self, tmp_path: Path
    ) -> None:
        """Lens 3, I1, through ``compose``: the plants were placed on the calendar less its last
        event, and the composition reads them at its own."""
        _minimal(tmp_path)
        recall = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
        scan = tmp_path / "scan"
        _scan_record(scan, RECALL_REPLICATE, "dc5278c", planted_on=EVENTS[:-1])
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, recall=recall, scan_dir=scan)

    def test_a_scan_commit_is_read_from_the_records_not_the_caller(self, tmp_path: Path) -> None:
        """K2's case, a typed ``deadbeef``, through ``compose``: refused, never recorded."""
        _minimal(tmp_path)
        recall = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
        scan = tmp_path / "scan"
        _scan_record(scan, RECALL_REPLICATE, "dc5278c")
        typed = {"recall": "dc5278c"}
        result = compose(
            tmp_path, SMALL, EVENTS, recall=recall, scan_dir=scan, typed_scan_commits=typed
        )
        assert result.part_commits["recall"]["commit"] == "dc5278c"
        with pytest.raises(ValueError):
            compose(
                tmp_path,
                SMALL,
                EVENTS,
                recall=recall,
                scan_dir=scan,
                typed_scan_commits={"recall": "deadbeef"},
            )
        with pytest.raises(ValueError):  # typed with no records to check it against
            compose(tmp_path, SMALL, EVENTS, recall=recall, typed_scan_commits=typed)
        with pytest.raises(ValueError):  # no scan part at all: only that guard refuses (lens 7, V5)
            compose(tmp_path, SMALL, EVENTS, typed_scan_commits=typed)
        assert compose(tmp_path, SMALL, EVENTS).part_commits  # the mirror: nothing typed composes

    def test_logs_attest_the_records_they_wrote(self, tmp_path: Path) -> None:
        """The task log's format: a ``HEAD    :`` line and a ``wrote <path>`` line per record."""
        (tmp_path / "s1p4run.o1.0").write_text(
            "=== §6.8.5 control, stage 1, index 0 ===\n"
            "  HEAD    : 64b64ad52a5cb95f5daf30ed715009e215588f18\n"
            "response_designed_00000: 12 values in 4256 s\n"
            "wrote /home/u/records/response_designed_00000.json\n"
            "wrote /home/u/records/type_i_null_substrate_00000.json\n"
        )
        (tmp_path / "s1p4run.o1.1").write_text(
            "  HEAD    : 64b64ad52a5cb95f5daf30ed715009e215588f18\n"
        )
        assert attest_commits_from_logs(tmp_path) == {
            "response_designed_00000": "64b64ad52a5cb95f5daf30ed715009e215588f18",
            "type_i_null_substrate_00000": "64b64ad52a5cb95f5daf30ed715009e215588f18",
        }

    def test_logs_attesting_two_commits_for_one_record_are_refused(self, tmp_path: Path) -> None:
        for i, head in enumerate(("64b64ad", "8a813c4")):
            (tmp_path / f"log{i}").write_text(
                f"  HEAD    : {head}\nwrote /r/type_i_null_substrate_00000.json\n"
            )
        with pytest.raises(ValueError):
            attest_commits_from_logs(tmp_path)

    def test_a_log_that_wrote_records_without_a_head_is_refused(self, tmp_path: Path) -> None:
        (tmp_path / "log").write_text("wrote /r/type_i_null_substrate_00000.json\n")
        with pytest.raises(ValueError):
            attest_commits_from_logs(tmp_path)


class TestCompose:
    def test_a_partial_run_composes_as_a_stand_in(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        result = compose(tmp_path, SMALL, EVENTS)
        assert [a.label for a in result.type_i.arms] == ["null_substrate"]
        assert result.type_i.arms[0].n_reps == 4
        assert result.type_i.passed is None and result.synthetic_stand_in is True
        assert result.positive.power_aligned_run == {0.0: 1.0, 0.5: 1.0}

    def test_a_missing_block_is_an_error_not_a_smaller_part(self, tmp_path: Path) -> None:
        plan = _with_knn(tmp_path)
        compose(tmp_path, plan, EVENTS)
        (tmp_path / "knn_weekly_1_00500.json").unlink()
        with pytest.raises(ValueError):
            compose(tmp_path, plan, EVENTS)

    def test_overlapping_blocks_are_an_error(self, tmp_path: Path) -> None:
        """Since K7 the table check refuses this before the count guard named here can: the table
        holds one task an arm (the ``controls/`` round, chunk 3, lens 8, L6)."""
        _minimal(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        _write(tmp_path, _record("type_i", "null_substrate", 1, [0.2]))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_record_under_another_task_s_name_is_an_error(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        moved = tmp_path / "type_i_null_substrate_00000.json"
        moved.rename(tmp_path / "type_i_null_substrate_00009.json")
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_the_headline_is_counted_after_the_new_year_rule(self, tmp_path: Path) -> None:
        new_year = EventWindow(
            99,
            pd.Timestamp("2001-12-31 10:00", tz="UTC"),
            pd.Timestamp("2001-12-31 11:00", tz="UTC"),
        )
        _minimal(tmp_path, (*EVENTS, new_year))
        result = compose(tmp_path, SMALL, [*EVENTS, new_year])
        assert result.config_echo["n_headline_events"] == len(EVENTS)
        # The calendar the records were run on — every accepted event, the New-Year one included —
        # which the gate checks (amendment 2026-10-02, third entry).
        assert result.config_echo["calendar_sha256"] == events_digest([*EVENTS, new_year])

    def test_nothing_recorded_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_positives_without_a_type_i_arm_are_an_error(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        for path in tmp_path.glob("type_i_*.json"):
            path.unlink()
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_placement_split_across_records_is_an_error(self, tmp_path: Path) -> None:
        """Since K7 the table check refuses this before the count guard named here can: the table
        holds one task a placement (the ``controls/`` round, chunk 3, lens 8, L6)."""
        _minimal(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        extra = _record("positive", "aligned_run", 2, [0.1], [["positive", "aligned_run", 0.0, 2]])
        _write(tmp_path, extra)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    @pytest.mark.parametrize(
        "edits",
        [
            pytest.param(
                {"positive_aligned_run_00000": [{"first": 800}]},
                id="positive at other replicate ids",
            ),
            pytest.param(
                {
                    f"positive_{p}_00000": [{"count": 1}]
                    for p in ("aligned_run", "aligned_central", "independent_run")
                },
                id="every positive one short",
            ),
            pytest.param({"response_designed_00000": [{"first": 7}]}, id="response at other ids"),
            pytest.param(
                {"type_i_null_substrate_00000": [{"count": 2}, {"first": 2, "count": 2}]},
                id="the arm in other blocks",
            ),
        ],
    )
    def test_a_record_off_the_task_table_is_refused(
        self, tmp_path: Path, edits: dict[str, list[dict[str, int]]]
    ) -> None:
        """Oracle: ``tasks``, the table every job runs from (the ``controls/`` round, chunk 3, lens
        1, K7). Each record is what such a task writes, its jobs, one value each, and a stage-2
        record's response, and each composed. *(The records kept the old task's jobs until chunk
        3's vacuity lens, so the jobs check refused every case and the table's replicate ids and
        sizes went unread; one placement short beside full ones, and a block past a gap, are also
        refused by the replicate-count and contiguity checks, so they are replaced. A null arm
        labelled stage 2 is refused by the part-commit check too: the stage is
        ``test_a_stage_2_arm_labelled_stage_1_is_refused``'s.)*"""
        _minimal(tmp_path)
        _response_record(tmp_path)

        def rewrite(name: str, written: list[dict[str, int]]) -> None:
            path = tmp_path / f"{name}.json"
            old = json.loads(path.read_text())
            path.unlink()
            for edit in written:
                record = json.loads(json.dumps(old))
                record["task"].update(edit)
                record["jobs"] = [list(job) for job in _jobs(Task(**record["task"]), SMALL)]
                record["values"] = [old["values"][0]] * len(record["jobs"])
                _write(tmp_path, record)

        for name in edits:
            rewrite(name, [{}])  # the mirror: rewritten as its own task, it composes
        compose(tmp_path, SMALL, EVENTS)
        for name, written in edits.items():
            rewrite(name, written)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    @pytest.mark.parametrize(
        ("name", "edit"),
        [
            ("type_i_null_substrate_00000", {"extra": 1}),
            ("type_i_null_substrate_00000", {"first": None}),
            ("type_i_null_substrate_00000", {"count": 4.5}),
        ],
        ids=["extra-key", "first-missing", "count-a-float"],
    )
    def test_a_malformed_task_is_refused_as_any_record_off_the_table(
        self, tmp_path: Path, name: str, edit: dict[str, Any]
    ) -> None:
        """Oracle: ``compose``'s Raises. These reached the caller as ``TypeError`` (lens 3, I8)."""
        _minimal(tmp_path)
        _response_record(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        path = tmp_path / f"{name}.json"
        record = json.loads(path.read_text())
        record["task"].update(edit)
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_missing_task_field_is_refused_as_any_record_off_the_table(
        self, tmp_path: Path
    ) -> None:
        _minimal(tmp_path)
        _response_record(tmp_path)
        path = tmp_path / "type_i_null_substrate_00000.json"
        record = json.loads(path.read_text())
        del record["task"]["count"]
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    @pytest.mark.parametrize(
        "edit",
        [
            {"values": [0.5, 0.4, 0.3]},
            {"values": [0.5, 0.4, 0.3, 0.2, 0.1]},
            {"values": None},
            {"provenance": "64b64ad"},
            {"provenance": {"git_head": ["64b64ad"]}},
        ],
        ids=["short-values", "long-values", "no-values", "provenance-text", "head-a-list"],
    )
    def test_a_record_that_is_not_one_value_a_job_is_refused(
        self, tmp_path: Path, edit: dict[str, Any]
    ) -> None:
        """Oracle: ``run_task``'s record. A short or long list composed as ``_contiguous`` read
        the task's count and never the list's (lens 3)."""
        _minimal(tmp_path)
        _response_record(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        path = tmp_path / "type_i_null_substrate_00000.json"
        record = json.loads(path.read_text())
        record.update(edit)
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    @pytest.mark.parametrize("p", [math.nan, 7.0, -0.1, 1.05])
    def test_a_positive_value_that_is_no_p_value_is_refused(self, tmp_path: Path, p: float) -> None:
        """Oracle: ``type_i_arm`` refuses both; the positive curve took them as read (lens 3)."""
        _minimal(tmp_path)
        _response_record(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        path = next(tmp_path.glob("positive_*.json"))
        record = json.loads(path.read_text())
        record["values"][0] = p
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_stage_2_arm_labelled_stage_1_is_refused(self, tmp_path: Path) -> None:
        """Oracle: ``tasks``. Its jobs are the arm's own, but stage 2 is what composition reads a
        record's response at, so the label slipped another response past the check, which
        composed (the ``controls/`` round, chunk 3, lens 1, K7)."""
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(fitted)))
        compose(tmp_path, SMALL, EVENTS, response=fitted)
        relabelled = _record("type_i", "era_1", 0, [0.5, 0.4, 0.3, 0.2])
        relabelled["task"]["stage"] = 1
        relabelled["response"] = asdict(replace(fitted, lag=9.0))
        _write(tmp_path, relabelled)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, response=fitted)

    @pytest.mark.parametrize(
        "jobs",
        [
            pytest.param(
                [["positive", "aligned_run", m, r] for m in (0.0, 9.0) for r in range(2)],
                id="magnitudes off the plan",
            ),
            pytest.param(
                [["positive", "aligned_run", m, r] for r in range(2) for m in (0.0, 0.5)],
                id="another job order",
            ),
        ],
    )
    def test_a_record_of_other_jobs_is_refused(self, tmp_path: Path, jobs: list[list[Any]]) -> None:
        """Oracle: ``_jobs``. The grid and order a task runs, which ``values`` are read in."""
        _minimal(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        path = tmp_path / "positive_aligned_run_00000.json"
        record = json.loads(path.read_text())
        record["jobs"] = jobs
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_record_from_another_plan_is_an_error(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        compose(tmp_path, SMALL, EVENTS)
        other = _record("type_i", "null_substrate", 0, [0.5, 0.4])
        other["plan"] = plan_record(replace(SMALL, seed=SMALL.seed + 1))
        (tmp_path / "type_i_null_substrate_00000.json").write_text(json.dumps(other))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_record_from_another_calendar_is_an_error(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS[:-1])

    def test_a_calendar_with_the_same_ids_but_moved_windows_is_another(
        self, tmp_path: Path
    ) -> None:
        _minimal(tmp_path)
        last = EVENTS[-1]
        moved = EventWindow(last.event_id, last.start + pd.Timedelta(minutes=30), last.end)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, [*EVENTS[:-1], moved])

    def test_a_task_s_record_round_trips_into_the_composition(self, tmp_path: Path) -> None:
        """Oracle: the arm composed from the record equals the arm built from the block directly."""
        _minimal(tmp_path)
        (tmp_path / "type_i_null_substrate_00000.json").unlink()
        record = run_task(Task(1, "type_i", "null_substrate", 0, 4), SMALL, EVENTS)
        record["provenance"] = {"git_head": "64b64ad"}
        write_record(record, tmp_path)
        expected = type_i_arm(
            "null_substrate",
            phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=0, count=4),
            stream=TYPE_I_STREAMS["null_substrate"],
        )
        assert compose(tmp_path, SMALL, EVENTS).type_i.arms[0] == expected

    @pytest.mark.parametrize(
        ("label", "stream"),
        [
            # The 2026-10-16 records: drawn on the design measurements' streams, stating none.
            ("null_substrate", None),
            # A record stating the stream it drew, when that is the design measurements' own.
            ("null_substrate", DESIGN_MEASUREMENT_STREAMS["null_substrate"]),
            # Another arm's registered stream.
            ("null_substrate", TYPE_I_STREAMS["weekly_1"]),
            ("weekly_1", DESIGN_MEASUREMENT_STREAMS["weekly_1"]),
        ],
    )
    def test_a_type_i_record_off_its_registered_stream_is_refused(
        self, tmp_path: Path, label: str, stream: int | None
    ) -> None:
        """Oracle: amendment 2026-10-21. Every other field of the record is as composes."""
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(fitted)))
        compose(tmp_path, SMALL, EVENTS, response=fitted)
        path = tmp_path / f"type_i_{label}_00000.json"
        record = json.loads(path.read_text())
        if stream is None:
            del record["stream"]
        else:
            record["stream"] = stream
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, response=fitted)

    def test_the_verdict_echoes_the_registered_streams(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        echo = compose(tmp_path, SMALL, EVENTS).config_echo
        # Built from the composed arms' own streams (lens 3, I3): only the null arm is recorded here.
        assert echo["type_i_streams"] == {"null_substrate": TYPE_I_STREAMS["null_substrate"]}

    @pytest.mark.parametrize(
        ("stem", "stream"),
        [
            # Stating none, at a commit after records stated their streams.
            ("positive_aligned_run_00000", None),
            # Another placement's, and a design measurement's.
            ("positive_aligned_run_00000", POSITIVE_STREAMS["aligned_central"]),
            ("positive_aligned_run_00000", DESIGN_MEASUREMENT_STREAMS["null_substrate"]),
            # Another model's kNN archives', and none.
            ("knn_weekly_1_00000", KNN_STREAMS["era_1"]),
            ("knn_weekly_1_00000", None),
        ],
    )
    def test_a_record_off_its_registered_stream_is_refused(
        self, tmp_path: Path, stem: str, stream: int | None
    ) -> None:
        """Oracle: §11 and each part's registered table (the ``controls/`` round, chunk 2, K2).

        Every other field of the record is as composes.
        """
        plan = _with_knn(tmp_path)
        compose(tmp_path, plan, EVENTS)
        path = tmp_path / f"{stem}.json"
        record = json.loads(path.read_text())
        if stream is None:
            del record["stream"]
        else:
            record["stream"] = stream
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, plan, EVENTS)

    def test_a_response_record_off_its_registered_streams_is_refused(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(fitted)))
        compose(tmp_path, SMALL, EVENTS, response=fitted)
        path = tmp_path / "response_designed_00000.json"
        record = json.loads(path.read_text())
        record["stream"] = {**RESPONSE_STREAMS, "lag": 40}
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, response=fitted)

    def test_a_record_stating_no_stream_is_read_only_from_the_recorded_run(
        self, tmp_path: Path
    ) -> None:
        """The 2026-10-16 re-run's records state none, and its commit drew the registered
        streams; a record at any other commit must state its own, and a Type-I record always."""
        _minimal(tmp_path)
        (pre_change,) = RECORDS_BEFORE_STATED_STREAMS
        for path in tmp_path.glob("positive_*.json"):
            record = json.loads(path.read_text())
            del record["stream"]
            record["provenance"] = {"git_head": pre_change}
            path.write_text(json.dumps(record))
        echo = compose(tmp_path, SMALL, EVENTS).config_echo
        assert echo["positive_streams"] == POSITIVE_STREAMS
        for path in tmp_path.glob("type_i_*.json"):
            record = json.loads(path.read_text())
            del record["stream"]
            record["provenance"] = {"git_head": pre_change}
            path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_the_verdict_echoes_every_composed_part_s_streams(self, tmp_path: Path) -> None:
        """Oracle: the registered tables, for the parts composed and only those (K2)."""
        _minimal(tmp_path)
        echo = compose(tmp_path, SMALL, EVENTS).config_echo
        assert echo["positive_streams"] == {
            "aligned_run": 30,
            "aligned_central": 31,
            "independent_run": 32,
            "tod_matched": 33,
        }
        absent = {"knn_streams", "response_streams", "recall_plant_stream", "scan_archive_stream"}
        assert not absent & set(echo)
        with_knn = tmp_path / "knn"
        plan = _with_knn(with_knn)
        recall = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
        scan = tmp_path / "scan"
        _scan_record(scan, RECALL_REPLICATE, "dc5278c")
        echo = compose(with_knn, plan, EVENTS, recall=recall, scan_dir=scan).config_echo
        assert echo["knn_streams"] == {"weekly_1": 44}  # the fifth model, 40 + 4
        assert (echo["recall_plant_stream"], echo["scan_archive_stream"]) == (34, 70)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(fitted)))
        echo = compose(tmp_path, SMALL, EVENTS, response=fitted).config_echo
        assert echo["response_streams"] == {"variance": 60, "mean": 61, "lag": 62}

    def test_a_scan_replicate_emitted_on_another_stream_is_refused(self, tmp_path: Path) -> None:
        """Its emission record's seed is not its replicate's on stream 70 (K2): here, stream 1's,
        the null arm's design-measurement stream."""
        _minimal(tmp_path)
        recall = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)
        scan = tmp_path / "scan"
        _scan_record(scan, RECALL_REPLICATE, "dc5278c")
        compose(tmp_path, SMALL, EVENTS, recall=recall, scan_dir=scan)
        path = replicate_dir(scan, RECALL_REPLICATE) / EMIT_RECORD
        record = json.loads(path.read_text())
        state = np.random.SeedSequence([SMALL.seed, 1, RECALL_REPLICATE]).generate_state(
            1, np.uint64
        )
        record["seed"] = int(state[0])
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, recall=recall, scan_dir=scan)

    def test_a_stage_two_record_run_with_another_response_is_an_error(self, tmp_path: Path) -> None:
        """Oracle: the record's own response against the re-fit. This gave the composer another
        response, which is ``test_a_response_given_off_the_refit_is_refused``'s, and ran no such
        record (the ``controls/`` round, chunk 3, lens 8 pass B, L8)."""
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(fitted)))
        assert [a.label for a in compose(tmp_path, SMALL, EVENTS, response=fitted).type_i.arms] == [
            "null_substrate",
            "weekly_1",
        ]
        _write(tmp_path, _structured(asdict(replace(fitted, lag=0.06))))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, response=fitted)


def _response_record(
    out: Path, git_head: str | None = "64b64ad", *, b: float = 0.1
) -> StructureResponse:
    """Write stage 1's response statistics and return their fit.

    The record is parsed here, not through ``fit_response``; the fit is
    ``fit_structure_response``'s, which ``TestFitResponse`` pins against known quadratics.
    """
    kinds = ("variance", "mean", "lag")
    jobs = [["response", "designed", k, 0] for k in kinds]
    values = [_stats(k, b, 0.01, seed=i) for i, k in enumerate(kinds)]
    _write(out, _record("response", "designed", 0, values, jobs, git_head=git_head))
    by_kind = {
        k: [
            ResponseStatistics(kind=v["kind"], moments=tuple(v["moments"]), cross=tuple(v["cross"]))
        ]
        for k, v in zip(kinds, values, strict=True)
    }
    return fit_structure_response(by_kind)


def _structured(response: Any) -> dict[str, Any]:
    record = _record("type_i", "weekly_1", 0, [0.5, 0.4, 0.3, 0.2])
    record["response"] = response
    return record


class TestTheResponseIsReFitted:
    """The structured arms and the ToD placement read a response fitted on the login node, which
    writes no log: composition re-fits it from stage 1's statistics and names their commit
    (amendment 2026-10-02, sixth entry; review, chunk 6, round 8, L4)."""

    def test_stage_two_names_the_statistics_commit(self, tmp_path: Path) -> None:
        """The statistics are attested at a commit no other record carries, so a part read from
        every record, or from the statistics and stage 2, is told apart (round 8, LB5)."""
        _minimal(tmp_path)
        fitted = _response_record(tmp_path, git_head=None)
        _write(tmp_path, _structured(asdict(fitted)))
        result = compose(tmp_path, SMALL, EVENTS, attested={"response_designed_00000": "8a813c4"})
        assert result.part_commits["response"] == {"commit": "8a813c4", "source": "log"}
        assert result.part_commits["type_i"] == {"commit": "64b64ad", "source": "record"}
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    @pytest.mark.parametrize(("ulps", "composes"), [(1, True), (2**12, True), (2**14, False)])
    def test_a_response_off_the_refit_by_a_kernel_s_last_bits_composes(
        self, tmp_path: Path, ulps: int, composes: bool
    ) -> None:
        """The fit's last bit follows the host's BLAS kernel (amendment 2026-10-02, seventh entry):
        within 1e-12 of the largest coefficient composes, beyond it is refused. The coefficient is
        moved by whole ULPs: 2^12 of them is at most 9.1e-13 of it, 2^14 at least 1.8e-12."""
        _minimal(tmp_path)
        fitted = asdict(_response_record(tmp_path))
        key = max(fitted, key=lambda k: abs(fitted[k]))
        ulp = math.ulp(fitted[key])
        assert (ulps * ulp <= 1e-12 * abs(fitted[key])) is composes
        moved = {**fitted, key: fitted[key] + ulps * ulp}
        _write(tmp_path, _structured(moved))
        if composes:
            assert "response" in compose(tmp_path, SMALL, EVENTS).part_commits
        else:
            with pytest.raises(ValueError):
                compose(tmp_path, SMALL, EVENTS)

    def test_the_tolerance_is_the_registered_one(self) -> None:
        """Amendment 2026-10-02, seventh entry: 1e-12 of the re-fit's largest coefficient."""
        from gcpsig.controls.phase4_control_run import RESPONSE_REFIT_RTOL

        assert RESPONSE_REFIT_RTOL == 1e-12

    def test_the_scale_is_the_largest_coefficient_in_magnitude(self, tmp_path: Path) -> None:
        """A fit whose largest coefficient is negative: read by value, the scale shrank to the
        largest positive one, and a kernel's last bits were refused (cr6,
        ``phase4_control_run.py:367``)."""
        _minimal(tmp_path)
        fitted = asdict(_response_record(tmp_path, b=-0.5))
        key = max(fitted, key=lambda k: abs(fitted[k]))
        assert fitted[key] < 0 and abs(fitted[key]) > 10 * max(fitted.values())
        moved = {**fitted, key: fitted[key] + 2**12 * math.ulp(fitted[key])}
        _write(tmp_path, _structured(moved))
        assert "response" in compose(tmp_path, SMALL, EVENTS).part_commits

    @pytest.mark.parametrize(
        "response",
        [None, {"lag": 0.1}, "0.1", {"variance": "0.1"}],
        ids=["absent", "keys_missing", "not_a_mapping", "a_string_coefficient"],
    )
    def test_a_malformed_stage_two_response_is_refused(self, tmp_path: Path, response: Any) -> None:
        """Each refused as a ValueError by the comparison's own checks, not a TypeError from the
        arithmetic: a string coefficient is caught only by the type check."""
        _minimal(tmp_path)
        fitted = asdict(_response_record(tmp_path))
        if isinstance(response, dict) and "variance" in response:
            response = {**fitted, **response}
        _write(tmp_path, _structured(response))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_stage_two_record_off_the_refit_is_refused_with_no_response_given(
        self, tmp_path: Path
    ) -> None:
        """The check had run only when the caller passed a response; the driver passed none
        whenever ``response.json`` was absent."""
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        _write(tmp_path, _structured(asdict(replace(fitted, lag=fitted.lag + 2.0**-20))))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_a_response_given_off_the_refit_is_refused(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        fitted = _response_record(tmp_path)
        compose(tmp_path, SMALL, EVENTS, response=fitted)
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS, response=replace(fitted, mean_sq=0.0))

    def test_stage_two_without_the_statistics_is_refused(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        _write(tmp_path, _structured(asdict(RESPONSE)))
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_stage_one_alone_names_no_response(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        _response_record(tmp_path)
        assert "response" not in compose(tmp_path, SMALL, EVENTS).part_commits

    def test_knn_blocks_compose_into_the_model_s_cross_check(self, tmp_path: Path) -> None:
        """Oracle: 25 of 1,000 archives below 0.01, split over two blocks — at or over 22 fails."""
        plan = replace(SMALL, n_knn=1_000, knn_per_task=500)
        _minimal(tmp_path)
        for path in tmp_path.glob("*.json"):
            record = json.loads(path.read_text())
            record["plan"] = plan_record(plan)
            path.write_text(json.dumps(record))
        p = [0.005] * 25 + [0.5] * 975
        for first in (0, 500):
            block = _record("knn", "weekly_1", first, p[first : first + 500])
            block["plan"] = plan_record(plan)
            _write(tmp_path, block)
        (check,) = compose(tmp_path, plan, EVENTS).type_i.knn_crosscheck
        assert (check.label, check.n_reps, check.n_rejected, check.passed) == (
            "weekly_1",
            1_000,
            25,
            False,
        )
        (tmp_path / "knn_weekly_1_00500.json").unlink()
        with pytest.raises(ValueError):
            compose(tmp_path, plan, EVENTS)

    def test_files_that_are_not_task_records_are_ignored(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        (tmp_path / "calendar.json").write_text(json.dumps({"events": []}))
        (tmp_path / "type_i_notes.json").write_text(json.dumps([1, 2]))
        (tmp_path / "scan_00000.json").write_text(json.dumps({"task": {"kind": "scan"}}))
        assert compose(tmp_path, SMALL, EVENTS).type_i.arms[0].n_reps == 4


def _stats(kind: str, b: float, q: float, seed: int) -> dict[str, Any]:
    x = np.random.default_rng(seed).choice(np.asarray(RESPONSE_LEVELS), 4_000)
    g = 0.01 + b * x + q * x * x
    return {
        "kind": kind,
        "moments": [float(np.sum(x**j)) for j in range(5)],
        "cross": [float(np.sum(x**j * g)) for j in range(3)],
    }


class TestFitResponse:
    def test_recovers_a_known_quadratic_from_a_record(self, tmp_path: Path) -> None:
        """Oracle: statistics of an exact g = a + b·x + q·x² for each kind."""
        truth = {"variance": (0.1, 0.02), "mean": (-0.03, 0.01), "lag": (0.2, -0.04)}
        jobs = [["response", "designed", k, 0] for k in truth]
        values = [_stats(k, *truth[k], seed=i) for i, k in enumerate(truth)]
        _write(tmp_path, _record("response", "designed", 0, values, jobs))
        r = fit_response(tmp_path, SMALL)
        assert (r.variance, r.variance_sq, r.mean, r.mean_sq, r.lag, r.lag_sq) == pytest.approx(
            (0.1, 0.02, -0.03, 0.01, 0.2, -0.04), abs=1e-10
        )

    @pytest.mark.parametrize("count", [math.inf, -1000.0])
    def test_a_record_no_scan_could_write_is_an_error(self, tmp_path: Path, count: float) -> None:
        """Oracle: what ``run_task`` writes (the ``controls/`` round, chunk 2, lens 3, I4). Each
        of these fitted and composed: the composer's re-fit reads the same statistics, so it
        agrees with any record."""
        kinds = ("variance", "mean", "lag")
        jobs = [["response", "designed", k, 0] for k in kinds]
        values = [_stats(k, 0.1, 0.01, seed=i) for i, k in enumerate(kinds)]
        fit_of = {**values[2], "moments": [count, *values[2]["moments"][1:]]}
        _write(tmp_path, _record("response", "designed", 0, [*values[:2], fit_of], jobs))
        with pytest.raises(ValueError):
            fit_response(tmp_path, SMALL)

    def test_a_missing_record_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            fit_response(tmp_path, SMALL)

    def test_two_response_records_are_an_error(self, tmp_path: Path) -> None:
        """Since K7 the table check refuses this before the count guard named here can: the table
        holds one response task (the ``controls/`` round, chunk 3, lens 8, L6)."""
        kinds = ("variance", "mean", "lag")
        for first in (0, 1):
            jobs = [["response", "designed", k, first] for k in kinds]
            values = [_stats(k, 0.1, 0.01, seed=i) for i, k in enumerate(kinds)]
            _write(tmp_path, _record("response", "designed", first, values, jobs))
        with pytest.raises(ValueError):
            fit_response(tmp_path, SMALL)

    def test_a_response_record_from_another_plan_is_an_error(self, tmp_path: Path) -> None:
        kinds = ("variance", "mean", "lag")
        jobs = [["response", "designed", k, 0] for k in kinds]
        values = [_stats(k, 0.1, 0.01, seed=i) for i, k in enumerate(kinds)]
        _write(tmp_path, _record("response", "designed", 0, values, jobs))
        fit_response(tmp_path, SMALL)
        with pytest.raises(ValueError):
            fit_response(tmp_path, replace(SMALL, grid=ControlGrid(GRID.start, 151)))

    @pytest.mark.parametrize(
        "value",
        [
            0.5,
            {"kind": "variance", "cross": [0.0, 0.0, 0.0]},
            {"kind": "variance", "moments": [5000.0, 0.0, 10000.0, 0.0, 34000.0]},
            {"moments": [5000.0, 0.0, 10000.0, 0.0, 34000.0], "cross": [0.0, 0.0, 0.0]},
            "wrong kind",
        ],
        ids=["a number", "no moments", "no cross", "no kind", "another kind"],
    )
    def test_a_response_value_not_its_kind_s_statistics_is_refused(
        self, tmp_path: Path, value: Any
    ) -> None:
        """Oracle: the record ``run_task`` writes, one kind's statistics a job. A number or a dict
        missing its moments reached the caller as ``TypeError`` or ``KeyError``, one step past I8
        (lens 8, L8). A value of another kind is ``fit_structure_response``'s refusal."""
        _response_record(tmp_path)
        path = tmp_path / "response_designed_00000.json"
        record = json.loads(path.read_text())
        fit_response(tmp_path, SMALL)  # the mirror
        if value == "wrong kind":
            value = dict(record["values"][1])
        record["values"][0] = value
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError):
            fit_response(tmp_path, SMALL)

    def test_a_record_short_of_the_planned_archives_is_an_error(self, tmp_path: Path) -> None:
        """Since K7 no record short of its archives can reach the count guard: a task's jobs fix
        them. So this is refused as a record under another plan, by the plan check, and the guard
        cannot fire (the ``controls/`` round, chunk 3, lens 8, L6; pass B, L8)."""
        kinds = ("variance", "mean", "lag")
        jobs = [["response", "designed", k, 0] for k in kinds]
        values = [_stats(k, 0.1, 0.01, seed=i) for i, k in enumerate(kinds)]
        _write(tmp_path, _record("response", "designed", 0, values, jobs))
        fit_response(tmp_path, SMALL)
        with pytest.raises(ValueError):
            fit_response(tmp_path, replace(SMALL, n_response=2))


class TestLoadCalendar:
    def test_round_trip_and_the_sha_guard(self, tmp_path: Path) -> None:
        path = tmp_path / "calendar.json"
        path.write_text(
            json.dumps(
                {
                    "registry_html_sha256": "abc",
                    "events": [[1, "2001-03-04T06:00:00+00:00", "2001-03-04T07:00:00+00:00"]],
                    "rejected": [[2, "2001-09-11T12:00:00+00:00", "2001-09-11T13:00:00+00:00"]],
                }
            )
        )
        events, rejected = load_calendar(path, expect_sha="abc")
        assert [e.event_id for e in events] == [1] and [e.event_id for e in rejected] == [2]
        with pytest.raises(ValueError):
            load_calendar(path, expect_sha="def")


class TestOneOwnerForTheMainSetAndTheCalendar:
    """§4.3's main set and Phase 4's calendar have one owner each (review, chunk 6, R1).

    The main set was typed three times and the calendar pinned twice, with no test tying them, so
    a one-sided edit ran the whole control before the gate refused it at lock-in.
    """

    def test_the_plan_is_the_main_set_the_gate_admits(self) -> None:
        from gcpsig import config
        from gcpsig.controls.runners import aggregator

        grid = production_plan().grid
        assert aggregator.MAIN_SET is config.MAIN_SET
        assert grid.start.date() == config.MAIN_SET[0]
        assert grid.n_days == (config.MAIN_SET[1] - config.MAIN_SET[0]).days + 1 == 5_844
        echo = {"grid_start": grid.start.isoformat(), "grid_days": grid.n_days}
        assert aggregator._phase4_control_span_failures({"result": {"config_echo": echo}}) == []

    def test_the_gate_reads_the_controls_calendar_pin(self) -> None:
        from gcpsig.controls.runners import aggregator, phase4_enrichment_control

        # The source, not identity: CPython interns a 64-hex literal, so two copies are also ``is``
        # (round 7, V7; testing_instructions §2.2a).
        assert aggregator.PHASE4_CALENDAR_SHA256 == phase4_enrichment_control.PHASE4_CALENDAR_SHA256
        assert phase4_enrichment_control.PHASE4_CALENDAR_SHA256 not in inspect.getsource(aggregator)

    def test_a_pinned_file_whose_events_are_not_the_registered_calendar_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Were the file pin moved alone, the loader would read another calendar; it refuses."""
        import hashlib

        from gcpsig.controls.runners import phase4_enrichment_control as owner

        path = tmp_path / "calendar.json"
        path.write_text(
            json.dumps(
                {
                    "registry_html_sha256": "abc",
                    "events": [[1, "2001-03-04T06:00:00+00:00", "2001-03-04T07:00:00+00:00"]],
                    "rejected": [],
                }
            )
        )
        # The pin's owner since 2026-11-28; ``phase4_control_run`` re-exports the loader, so the
        # call below is the loader every driver imports.
        monkeypatch.setattr(
            owner, "MAIN_SET_CALENDAR_SHA256", hashlib.sha256(path.read_bytes()).hexdigest()
        )
        with pytest.raises(ValueError):
            load_main_set_calendar(path)

    def test_main_set_events_keeps_whole_events_inside_the_span(self) -> None:
        from gcpsig.controls.runners.phase4_enrichment_control import main_set_events

        def ew(eid: int, start: str, end: str) -> EventWindow:
            return EventWindow(eid, pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"))

        windows = [
            ew(1, "2005-06-01 10:00", "2005-06-01 11:00"),
            ew(2, "1999-12-31 23:00", "2000-01-01 01:00"),  # straddles the start
            ew(3, "2015-12-31 23:00", "2016-01-01 00:00"),  # ends on the span's end: inside
            ew(1, "2005-06-02 10:00", "2005-06-02 11:00"),  # event 1's second window
            ew(4, "2015-12-31 23:30", "2016-01-01 00:30"),  # straddles the end
            ew(5, "2010-01-01 00:00", "2010-01-01 01:00"),
            ew(5, "2016-03-01 00:00", "2016-03-01 01:00"),  # one window out takes the event out
            # Across the end of 2014, the span's end until amendment 2026-11-15: inside now.
            ew(6, "2014-12-31 23:30", "2015-01-01 00:30"),
        ]
        kept = main_set_events(windows)
        # Grouped by event, in first-appearance order: the order the calendar file is written in.
        assert [(w.event_id, w.start.day) for w in kept] == [(1, 1), (1, 2), (3, 31), (6, 31)]


class TestRunProvenance:
    def test_a_record_names_its_commit_host_timing_and_the_workers_memory(self) -> None:
        """Oracle: the fork pool's workers have finished, so their peak is counted and positive.

        The commit is ``git rev-parse HEAD`` run independently where the code lives, or the
        ``"unknown"`` sentinel where the code is not in a checkout. It asserted any 40-hex string,
        so it failed in every copy without ``.git`` — the mutation harness's working copies among
        them — and each chunk-4 campaign shard that selected it refused its whole shard
        (``scripts/hpc/mutation/campaigns/README.md``, ``cr4``).
        """
        import subprocess

        from gcpsig.controls import phase4_control_run

        run_task(Task(1, "type_i", "null_substrate", 0, 2), SMALL, EVENTS, workers=2)
        started = datetime(2026, 9, 26, tzinfo=UTC)
        record = run_provenance(started=started, wall_s=1.5, workers=2)
        probe = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(phase4_control_run.__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=False,
        )
        head = probe.stdout.strip()
        expected = head if probe.returncode == 0 and head else GIT_COMMIT_UNAVAILABLE
        assert record["git_head"] == expected
        assert expected == GIT_COMMIT_UNAVAILABLE or re.fullmatch(r"[0-9a-f]{40}", expected)
        assert record["started"] == "2026-09-26T00:00:00+00:00" and record["wall_s"] == 1.5
        assert record["peak_rss_self_gb"] > 0.05 and record["peak_rss_worker_gb"] > 0.05


# ------------------------------------------------------------------- the code a record names


def _repo_with_driver(root: Path) -> tuple[Path, Path]:
    """A real repository with one committed module under ``src/`` and one driver under
    ``scripts/``: its code root and its driver."""
    import shutil
    import subprocess

    git = shutil.which("git")
    assert git is not None
    code = root / "src" / "pkg"
    code.mkdir(parents=True)
    (code / "mod.py").write_text("x = 1\n")
    driver = root / "scripts" / "driver.py"
    driver.parent.mkdir()
    driver.write_text("print(1)\n")
    (root / ".gitignore").write_text(".venv/\n")
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    for args in (["init", "-q"], ["add", "-A"], [*ident, "commit", "-q", "-m", "t"]):
        subprocess.run([git, *args], cwd=root, capture_output=True, check=True)
    return code, driver


class TestTheCodeARecordNames:
    """Lens 5, R1: the §6.8.5 records resolved their commit with a copy of the verdict writer's
    resolver that LA2's built-copy rule never reached, and the drivers had only the PBS guard,
    which does not see untracked files. Oracle: real repositories built here."""

    def test_a_clean_checkout_starts_and_names_its_head(self, tmp_path: Path) -> None:
        import subprocess

        code, driver = _repo_with_driver(tmp_path / "a")
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=code, capture_output=True, text=True, check=True
        ).stdout.strip()
        assert start_state(driver, code_root=code) == head

    @pytest.mark.parametrize("edit", ["driver", "untracked_src", "tracked_src"])
    def test_a_dirty_checkout_is_refused(self, tmp_path: Path, edit: str) -> None:
        code, driver = _repo_with_driver(tmp_path / "a")
        if edit == "driver":
            driver.write_text("print(2)\n")
        elif edit == "untracked_src":  # a module git diff does not see, which can shadow mod.py
            (code / "mod" / "__init__.py").parent.mkdir()
            (code / "mod" / "__init__.py").write_text("x = 2\n")
        else:
            (code / "mod.py").write_text("x = 3\n")
        with pytest.raises(RuntimeError):
            start_state(driver, code_root=code)

    def test_a_driver_in_another_checkout_is_refused(self, tmp_path: Path) -> None:
        code, _ = _repo_with_driver(tmp_path / "a")
        _, other = _repo_with_driver(tmp_path / "b")
        with pytest.raises(RuntimeError):
            start_state(other, code_root=code)

    def test_a_checkout_nested_inside_the_code_s_repository_is_refused(
        self, tmp_path: Path
    ) -> None:
        """A driver in another checkout that sits, ignored, inside the code's repository (a worktree
        under ``.claude/``, or here ``.venv/``): git reads it as a clean path of the code's
        repository, so only the mismatch check refuses. ``test_a_driver_in_another_checkout_is_refused``
        cannot see that check: a driver outside the repository also reads dirty ``None``."""
        code, driver = _repo_with_driver(tmp_path / "a")
        _, nested = _repo_with_driver(tmp_path / "a" / ".venv" / "wt")
        start_state(driver, code_root=code)  # the mirror: its own driver starts
        with pytest.raises(RuntimeError):
            start_state(nested, code_root=code)

    def test_a_built_copy_is_refused_and_its_records_name_no_commit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A copy of the package in the repository's ignored ``.venv/``: git resolves the
        enclosing repository and a clean ``src/``, so only the copy's location can say."""
        from gcpsig.controls.runners import _verdict

        root = tmp_path / "a"
        _, driver = _repo_with_driver(root)
        copy = root / ".venv" / "lib" / "pkg"
        copy.mkdir(parents=True)
        (copy / "mod.py").write_text("x = 99\n")
        with pytest.raises(RuntimeError):
            start_state(driver, code_root=copy)
        monkeypatch.setattr(_verdict, "_CODE_ROOT", copy)
        started = datetime(2026, 10, 21, tzinfo=UTC)
        assert run_provenance(started=started, wall_s=0.0, workers=1)["git_head"] == (
            GIT_COMMIT_UNAVAILABLE
        )

    def test_an_edit_uncommitted_since_the_start_refuses_the_record(self, tmp_path: Path) -> None:
        """Oracle: ``unmoved``'s Raises, "or the cleanliness of ``src/``". A record computed while
        ``src/`` was edited would carry the clean commit (lens 8 pass B, L7)."""
        code, driver = _repo_with_driver(tmp_path / "a")
        head = start_state(driver, code_root=code)
        (code / "mod.py").write_text("x = 4\n")
        with pytest.raises(RuntimeError):
            unmoved(head, driver, code_root=code)

    def test_a_commit_landing_after_the_start_refuses_the_record(self, tmp_path: Path) -> None:
        """The ``scripts/`` round, chunk 3, lens 5, R1: a record took its commit when it was written,
        so a commit landing mid-task was stamped on what the old code computed. Oracle: a commit
        made here between the start check and the write."""
        import subprocess

        code, driver = _repo_with_driver(tmp_path / "a")
        head = start_state(driver, code_root=code)
        unmoved(head, driver, code_root=code)  # nothing moved, nothing refused
        (code / "mod.py").write_text("x = 4\n")
        ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(
            ["git", *ident, "commit", "-qam", "moved"], cwd=code, capture_output=True, check=True
        )
        with pytest.raises(RuntimeError):
            unmoved(head, driver, code_root=code)
        started = datetime(2026, 10, 22, tzinfo=UTC)
        assert run_provenance(started=started, wall_s=0.0, workers=1, git_head=head)[
            "git_head"
        ] == (head)


def _load_script(name: str) -> Any:
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestTheDriversStampTheStartCommit:
    """R1 through the scripts' own entry points: a record names the commit its task started at,
    after a check that nothing moved, and a move refuses the write. The write-time resolver is made
    to name another commit, so a record taking it is told apart. All six writes are driven; four,
    the §6.8.5 verdict among them, were reached by no test (the ``scripts/`` round, chunk 3, lens
    7, V1)."""

    @pytest.fixture(autouse=True)
    def _elsewhere(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # ``run_provenance``'s write-time resolver, in ``_verdict`` since 2026-11-28.
        from gcpsig.controls.runners import _verdict

        monkeypatch.setattr(_verdict, "code_commit", lambda: "b" * 40)

    @staticmethod
    def _unmoved(moved: bool) -> Any:
        def check(commit: str, driver: Path) -> None:
            if moved:
                raise RuntimeError("moved")

        return check

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_control_task(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        import argparse

        script = _load_script("study1_phase4_control_run")
        writes: list[dict[str, Any]] = []
        monkeypatch.setattr(script, "start_state", lambda _driver: "a" * 40)
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(script, "_calendar", lambda _path: [])
        monkeypatch.setattr(script, "_read_response", lambda _out: None)
        monkeypatch.setattr(script, "run_task", lambda *a, **k: {"values": []})

        def write_record(record: dict[str, Any], out: Path) -> Path:
            writes.append(record)
            return out / "r.json"

        monkeypatch.setattr(script, "write_record", write_record)
        args = argparse.Namespace(
            stage=2, index=0, out=str(tmp_path), workers=1, fields=None, calendar="unused"
        )
        if moved:
            with pytest.raises(SystemExit):
                script.cmd_task(args)
            assert writes == []
        else:
            assert script.cmd_task(args) == 0
            assert [w["provenance"]["git_head"] for w in writes] == ["a" * 40]

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_scan_emission(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        from types import SimpleNamespace

        script = _load_script("study1_phase4_scan_run")
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(
            script,
            "emit_replicate",
            lambda *a, **k: SimpleNamespace(days_processed=1, total_egg_seconds=2, years=[]),
        )
        marker = script.replicate_dir(tmp_path, 0) / script.EMIT_RECORD
        marker.parent.mkdir(parents=True)
        job = (tmp_path, 0, (), "a" * 40)
        if moved:
            with pytest.raises(RuntimeError):
                script._emit_one(job)
            assert not marker.exists()
        else:
            script._emit_one(job)
            assert json.loads(marker.read_text())["provenance"]["git_head"] == "a" * 40

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_response_fit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        import argparse
        from dataclasses import dataclass

        @dataclass
        class Fitted:
            slope: float

        script = _load_script("study1_phase4_control_run")
        writes: list[bytes] = []
        monkeypatch.setattr(script, "start_state", lambda _driver: "a" * 40)
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(script, "_calendar", lambda _path: [])
        monkeypatch.setattr(script, "production_plan", lambda: None)
        monkeypatch.setattr(script, "plan_record", lambda _plan: {})
        monkeypatch.setattr(script, "fit_response", lambda _out, _plan: Fitted(1.0))
        monkeypatch.setattr(script, "write_exclusive", lambda _path, data: writes.append(data))
        args = argparse.Namespace(out=str(tmp_path), calendar="unused")
        if moved:
            with pytest.raises(SystemExit):
                script.cmd_fit_response(args)
            assert writes == []
        else:
            assert script.cmd_fit_response(args) == 0
            assert [json.loads(w)["provenance"]["git_head"] for w in writes] == ["a" * 40]

    @pytest.mark.parametrize("moved", [False, True])
    def test_the_verdict(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        """The §6.8.5 verdict the lock-in gate reads, the write lens 7 found no test reached (V1)."""
        import argparse
        from types import SimpleNamespace

        script = _load_script("study1_phase4_control_run")
        commits: list[str | None] = []
        monkeypatch.setattr(script, "start_state", lambda _driver: "a" * 40)
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(script, "_calendar", lambda _path: [])
        monkeypatch.setattr(script, "production_plan", lambda: None)
        monkeypatch.setattr(
            script,
            "compose",
            lambda *a, **k: SimpleNamespace(
                passed=True, synthetic_stand_in=False, failure_reason=None
            ),
        )
        monkeypatch.setattr(
            script,
            "write_phase4_enrichment_control_verdict",
            lambda _result, _path, *, notes, git_commit: commits.append(git_commit),
        )
        args = argparse.Namespace(
            out=str(tmp_path),
            calendar="unused",
            scan_dir=None,
            record_logs=None,
            fidelity_commit=None,
            recall_commit=None,
            verdict=str(tmp_path / "verdict.json"),
            notes="",
        )
        if moved:
            with pytest.raises(SystemExit):
                script.cmd_compose(args)
            assert commits == []
        else:
            assert script.cmd_compose(args) == 0
            assert commits == ["a" * 40]

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_scorer_fit(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        from types import SimpleNamespace

        script = _load_script("study1_phase4_scan_run")
        root, scan_dir = tmp_path / "archives", tmp_path / "scan"
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(script, "_grid", lambda: None)
        monkeypatch.setattr(script, "_copy_emission", lambda *_: None)
        monkeypatch.setattr(
            script,
            "fit_replicate",
            lambda *_: SimpleNamespace(
                holdout_window_starts=[], n_holdout_signatures_fit=0, cache_key="k"
            ),
        )
        monkeypatch.setattr(script, "save_fit", lambda *_: None)
        emitted = script.replicate_dir(root, 0) / script.EMIT_RECORD
        emitted.parent.mkdir(parents=True)
        emitted.write_text("{}")
        record = script.replicate_dir(scan_dir, 0) / script.FIT_RECORD
        job = (root, scan_dir, 0, "a" * 40)
        if moved:
            with pytest.raises(RuntimeError):
                script._fit_one(job)
            assert not record.exists()
        else:
            script._fit_one(job)
            assert json.loads(record.read_text())["provenance"]["git_head"] == "a" * 40

    def test_a_scorer_fit_records_its_archive_as_a_real_path(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Oracle: the directory the job stood in (the ``controls/`` round, chunk 2, lens 3, I2).
        A relative ``--archive-root`` was recorded as typed, and meant another archive at the scan
        job's directory."""
        from types import SimpleNamespace

        script = _load_script("study1_phase4_scan_run")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(script, "unmoved", self._unmoved(False))
        monkeypatch.setattr(script, "_grid", lambda: None)
        monkeypatch.setattr(script, "_copy_emission", lambda *_: None)
        monkeypatch.setattr(
            script,
            "fit_replicate",
            lambda *_: SimpleNamespace(
                holdout_window_starts=[], n_holdout_signatures_fit=0, cache_key="k"
            ),
        )
        monkeypatch.setattr(script, "save_fit", lambda *_: None)
        root, scan_dir = Path("archives"), tmp_path / "scan"
        emitted = script.replicate_dir(root, 0) / script.EMIT_RECORD
        emitted.parent.mkdir(parents=True)
        emitted.write_text("{}")
        script._fit_one((root, scan_dir, 0, "a" * 40))
        record = json.loads((script.replicate_dir(scan_dir, 0) / script.FIT_RECORD).read_text())
        assert record["archive"] == str(script._archive(tmp_path.resolve() / root, 0))

    @pytest.mark.parametrize("moved", [False, True])
    def test_a_scan_block(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, moved: bool
    ) -> None:
        import argparse
        from types import SimpleNamespace

        script = _load_script("study1_phase4_scan_run")
        root, scan_dir = tmp_path / "archives", tmp_path / "scan"
        block = SimpleNamespace(replicate=0, chunks=[SimpleNamespace(index=0)])
        monkeypatch.setattr(script, "start_state", lambda _driver: "a" * 40)
        monkeypatch.setattr(script, "unmoved", self._unmoved(moved))
        monkeypatch.setattr(script, "_grid", lambda: None)
        monkeypatch.setattr(script, "scan_blocks", lambda *_: [block])
        monkeypatch.setattr(script, "_fitted_archive", lambda *_: str(script._archive(root, 0)))
        monkeypatch.setattr(script, "load_fit", lambda _path: None)
        handed: list[str | None] = []

        def scan(*_: Any, git_head: str | None = None, **__: Any) -> dict[int, int]:
            handed.append(git_head)
            return {0: 0}

        monkeypatch.setattr(script, "scan_and_save_chunks", scan)
        fitted = script.replicate_dir(scan_dir, 0) / script.FIT_RECORD
        fitted.parent.mkdir(parents=True)
        fitted.write_text("{}")
        args = argparse.Namespace(
            index=0, scan_dir=str(scan_dir), archive_root=str(root), workers=1
        )
        before = set(fitted.parent.iterdir())
        if moved:
            with pytest.raises(SystemExit):
                script.cmd_scan(args)
            assert set(fitted.parent.iterdir()) == before
        else:
            assert script.cmd_scan(args) == 0
            (written,) = set(fitted.parent.iterdir()) - before
            assert json.loads(written.read_text())["provenance"]["git_head"] == "a" * 40
            assert handed == ["a" * 40]  # the chunk records' commit too (lens 8, L3)


def test_a_task_record_is_written_whole_or_not_at_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens 5, R5: a write that dies before the link leaves no record and no temporary, so the
    resubmitted task runs; it left a truncated record the resubmission skipped."""
    import os

    record = _record("type_i", "null_substrate", 0, [0.5, 0.4])

    def dies(*_: Any) -> None:
        raise OSError("killed")

    monkeypatch.setattr(os, "link", dies)
    with pytest.raises(OSError):
        write_record(record, tmp_path)
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------- the mutation campaign's cells (2026-11-03)


class TestTheCampaignCells:
    def test_the_production_table_is_the_recorded_run_s(self) -> None:
        """Oracle: the runs' PBS header, 75 stage-1 tasks and 8 stage-2, the ToD-matched placement
        last. The 2026-10-21 verdict's records are named by this table, and the composer refuses
        a record off it, so a re-composition reads it as it stood (lock-in reminder 8)."""
        plan = production_plan()
        stage_1, stage_2 = tasks(plan, 1), tasks(plan, 2)
        assert len(stage_1) == 75 and len(stage_2) == 8
        knn = [t for t in stage_1 if t.kind == "knn"]
        assert len(knn) == 70 and {t.count for t in knn} == {100}
        assert stage_2[-1] == Task(2, "positive", "tod_matched", 0, plan.n_positive)
        assert plan.n_response == 4, "Appendix A's four designed archives a kind"

    def test_the_exempt_commit_is_the_re_run_s(self) -> None:
        """Oracle: ``docs/phase4_diagnostics.md`` 2026-10-16, the re-run's clone at ``95acd4d``. The
        tests above read the constant, so setting it back to ``64b64ad``, the value lens 2's C2
        corrected, passed them all (the ``controls/`` round, chunk 3, lens 7's cut list)."""
        (commit,) = RECORDS_BEFORE_STATED_STREAMS
        assert commit == "95acd4dffab4e3fe7a3c6b8b50ae366809b80d17"

    def test_a_kind_with_no_stream_table_is_refused(self) -> None:
        with pytest.raises(ValueError):
            record_stream("bogus", "null_substrate")

    @pytest.mark.parametrize("head", [None, GIT_COMMIT_UNAVAILABLE], ids=["null", "unavailable"])
    def test_a_head_naming_no_commit_attested_to_the_exempt_commit_needs_no_stated_stream(
        self, tmp_path: Path, head: str | None
    ) -> None:
        """Oracle: the exemption names a commit; Atlas's null ``git_head``, or the sentinel a writer
        records where git cannot run, is read through the log that attests it. A null read as the
        text "None" was no commit, and refused (the sentinel: lens 8 pass B, L7)."""
        plan = _with_knn(tmp_path)
        exempt = next(iter(RECORDS_BEFORE_STATED_STREAMS))
        attested = {}
        for path in tmp_path.glob("knn_*.json"):
            record = json.loads(path.read_text())
            record["provenance"]["git_head"] = head
            del record["stream"]
            path.write_text(json.dumps(record))
            attested[path.stem] = exempt
        result = compose(tmp_path, plan, EVENTS, attested=attested)
        assert result.part_commits["knn"] == {"commit": exempt, "source": "log"}

    def test_a_record_is_written_into_a_new_directory_and_beside_others(
        self, tmp_path: Path
    ) -> None:
        out = tmp_path / "new" / "records"
        write_record(_record("type_i", "null_substrate", 0, [0.5]), out)
        write_record(_record("type_i", "null_substrate", 1, [0.4]), out)
        assert sorted(p.name for p in out.iterdir()) == [
            "type_i_null_substrate_00000.json",
            "type_i_null_substrate_00001.json",
        ]

    def test_no_positive_placement_is_no_verdict(self, tmp_path: Path) -> None:
        _minimal(tmp_path)
        for path in tmp_path.glob("positive_*.json"):
            path.unlink()
        with pytest.raises(ValueError):
            compose(tmp_path, SMALL, EVENTS)

    def test_fidelity_without_diurnality_is_a_scan_part(self, tmp_path: Path) -> None:
        """Oracle: (a-iv) composes on its own records; (c) is optional beside it."""
        _minimal(tmp_path)
        scan = tmp_path / "scan"
        for r in FIDELITY_REPLICATE_IDS:
            _scan_record(scan, r, "dc5278c")
        fidelity = ScanFidelity(
            q=(7.0, 6.0, 8.0),
            pooled_q=21.0,
            band=38.94,
            passed=True,
            lag1=(0.66,) * 3,
            lag2=(0.33,) * 3,
            headline_p=(0.4, 0.5, 0.6),
        )
        result = compose(tmp_path, SMALL, EVENTS, fidelity=fidelity, scan_dir=scan)
        assert result.part_commits["fidelity"] == {"commit": "dc5278c", "source": "record"}

    def test_peak_memory_is_in_gigabytes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: Linux's ``ru_maxrss`` is in KiB, so 2 GiB is 2 × 1024² of them."""

        class _Usage:
            def __init__(self, kib: int) -> None:
                self.ru_maxrss = kib

        def usage(who: int) -> _Usage:
            return _Usage(2 * 1024**2 if who == resource.RUSAGE_SELF else 3 * 1024**2)

        monkeypatch.setattr(resource, "getrusage", usage)
        started = datetime(2026, 11, 3, tzinfo=UTC)
        record = run_provenance(started=started, wall_s=1.0, workers=1, git_head="abc1234")
        assert record["peak_rss_self_gb"] == 2.0
        assert record["peak_rss_worker_gb"] == 3.0

    def test_a_calendar_of_other_bytes_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "calendar.json"
        path.write_text("[]")
        with pytest.raises(ValueError):
            load_main_set_calendar(path)
