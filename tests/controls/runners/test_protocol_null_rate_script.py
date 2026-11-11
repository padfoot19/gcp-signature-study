"""Tests for ``scripts/study1_protocol_null_rate.py``'s read-out and resume — the confirmatory
tree's complete-null rate, 0.016 (``docs/phase6_diagnostics.md`` 2026-10-10).

No test opened the script before the ``scripts/`` round's chunk 4a, whose invariants lens (I2)
found that ``summarise`` read any record set as the measurement: 1,440 of the 1,920 replicates,
eight smoke replicates at B = 300, the two mixed, or an M4 record from another plan, each at exit 0,
on one identity check for four subjobs. The oracle is the plan the docstring fixes: replicates
0-1919 once each at B = 10,000, each subjob's first replicate checked against production, and M2
and M4 covering the same replicates of the same plan.

The fixture records are synthetic and every test is null (p = 0.5 everywhere), so the control
reads out end to end and each refusal is the guard's, not a missing field's.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.supervised.outcome import SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "study1_protocol_null_rate.py"


@pytest.fixture(scope="module")
def nr() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_protocol_null_rate_i2", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record(nr: ModuleType, r: int, *, b: int, identity: bool | None) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "r": r,
        "test_a_p": 0.5,
        "test_a_mmd": 0.0,
        "test_b": {"p_maxstat": 0.5, "p_bonferroni": 0.5, "null_argmax_counts": [b, 0, 0, 0, 0]},
        "p5_joint_p": 0.5,
        "p5_joint_mmd": 0.0,
        "test_c": (
            {"auc": 0.5, "ci": [0.45, 0.55], "reason": "unconditional", "chance_consistent": True}
            if r < nr.N_UNCONDITIONAL_C
            else None
        ),
        "seconds": 1.0,
    }
    if identity is not None:
        rec["identity_with_production"] = identity
    return rec


def _write_set(
    nr: ModuleType,
    out: Path,
    *,
    replicates: list[int] | None = None,
    b: dict[int, int] | None = None,
    checked: tuple[int, ...] = (0, 1, 2, 3),
    n_subjobs: int | None = None,
) -> None:
    """The recorded run's shape: four subjobs, each first replicate checked, unless told otherwise."""
    records = out / "records"
    records.mkdir(parents=True, exist_ok=True)
    rs = range(nr.N_REPLICATES) if replicates is None else replicates
    for i, r in enumerate(rs):
        rec = _record(nr, r, b=(b or {}).get(r, nr.B_PERM), identity=True if r in checked else None)
        if n_subjobs is not None:
            rec["n_subjobs"] = n_subjobs
        (records / f"rep_{i:05d}_{r}.json").write_text(json.dumps(rec))


def _phase4(path: Path, *, configs: list[str], q: bool, seed: int = 7, count: int = 9900) -> Path:
    doc: dict[str, Any] = {
        "arm": "null_substrate",
        "first": 0,
        "count": count,
        "plan": {"seed": seed},
        "events_sha256": "e34d",
        "configs": configs,
        "p": [[0.5] * len(configs)] * count,
    }
    if q:
        doc["q"] = [0.0] * count
    path.write_text(json.dumps(doc))
    return path


def _summarise(nr: ModuleType, out: Path, *, m4_seed: int = 7) -> int:
    m2 = _phase4(out / "m2.json", configs=["full.H.D"], q=True)
    m4 = _phase4(out / "m4.json", configs=["minp53"], q=False, seed=m4_seed)
    return int(nr.cmd_summarise(argparse.Namespace(out=str(out), m2=str(m2), m4=str(m4))))


def test_the_planned_set_reads_out(nr: ModuleType, tmp_path: Path) -> None:
    """The control: every other test refuses a set that differs from this one in one respect.
    The summary names the Phase-4 records it read (lens 8, L2)."""
    _write_set(nr, tmp_path)
    assert _summarise(nr, tmp_path) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["replicates"] == nr.N_REPLICATES
    assert summary["identity_checks"] == 4
    m2 = summary["inputs"]["m2"]
    assert m2["md5"] == hashlib.md5((tmp_path / "m2.json").read_bytes()).hexdigest()
    assert (m2["events_sha256"], m2["plan"]) == ("e34d", {"seed": 7})
    assert summary["inputs"]["records"] is None


def test_a_second_read_does_not_replace_the_summary(nr: ModuleType, tmp_path: Path) -> None:
    """The dated read-out sits beside its records; a re-read on other Phase-4 records rewrote it."""
    _write_set(nr, tmp_path)
    assert _summarise(nr, tmp_path) == 0
    before = (tmp_path / "summary.json").read_bytes()
    assert _summarise(nr, tmp_path, m4_seed=7) == 4
    assert (tmp_path / "summary.json").read_bytes() == before


def test_records_from_different_inputs_are_refused(nr: ModuleType, tmp_path: Path) -> None:
    """One stamped record among unstamped ones: a resume onto the 2026-10-09 shape."""
    _write_set(nr, tmp_path)
    (stray,) = sorted((tmp_path / "records").glob("rep_00007_*.json"))
    rec = json.loads(stray.read_text()) | {"inputs": {"git_head": "a", "spec_sha256": "b"}}
    stray.write_text(json.dumps(rec))
    assert _summarise(nr, tmp_path) == 4


def test_a_resumed_subjob_checked_again_reads_out(nr: ModuleType, tmp_path: Path) -> None:
    """Stamped records: each invocation checks its first replicate, so a resumed subjob 2 adds a
    check at r = 6; every subjob is covered."""
    _write_set(nr, tmp_path, checked=(0, 1, 2, 3, 6), n_subjobs=4)
    assert _summarise(nr, tmp_path) == 0


def test_a_subjob_lost_to_a_walltime_kill_is_refused(nr: ModuleType, tmp_path: Path) -> None:
    _write_set(nr, tmp_path, replicates=[r for r in range(nr.N_REPLICATES) if r % 4 != 0])
    assert _summarise(nr, tmp_path) == 4


def test_a_replicate_past_the_plan_is_refused(nr: ModuleType, tmp_path: Path) -> None:
    _write_set(nr, tmp_path, replicates=[*range(nr.N_REPLICATES), 5])
    assert _summarise(nr, tmp_path) == 4


def test_a_smoke_replicate_among_production_ones_is_refused(nr: ModuleType, tmp_path: Path) -> None:
    """``--small`` runs B = 300, and its records carry no other mark of their geometry."""
    _write_set(nr, tmp_path, b={7: 300})
    assert _summarise(nr, tmp_path) == 4


@pytest.mark.parametrize(
    ("checked", "n_subjobs"),
    [((0,), 4), ((0, 4, 8, 12), 4), ((0, 2, 3), None), ((), None)],
    ids=["three-subjobs-unchecked", "one-subjob-checked-four-times", "an-unstamped-gap", "none"],
)
def test_identity_checks_that_miss_a_subjob_are_refused(
    nr: ModuleType, tmp_path: Path, checked: tuple[int, ...], n_subjobs: int | None
) -> None:
    _write_set(nr, tmp_path, checked=checked, n_subjobs=n_subjobs)
    assert _summarise(nr, tmp_path) == 4


def test_a_phase4_record_of_another_plan_is_refused(nr: ModuleType, tmp_path: Path) -> None:
    """The combination pairs M2's and M4's rows by index; another plan's rows are other draws."""
    _write_set(nr, tmp_path)
    assert _summarise(nr, tmp_path, m4_seed=8) == 4


def _run(nr: ModuleType, out: Path, *, subjob: int, n_subjobs: int, count: int) -> int:
    ns = argparse.Namespace(
        out=str(out), subjob=subjob, n_subjobs=n_subjobs, workers=1, count=count, small=True
    )
    return int(nr.cmd_run(ns))


@pytest.mark.parametrize(("subjob", "n_subjobs"), [(4, 4), (-1, 4), (0, 0)])
def test_a_subjob_outside_the_partition_is_refused(
    nr: ModuleType, tmp_path: Path, subjob: int, n_subjobs: int
) -> None:
    """Index 4 of 4 used to run nothing and exit 0, so ``qsub -J 1-4`` left subjob 0 unrun."""
    assert _run(nr, tmp_path, subjob=subjob, n_subjobs=n_subjobs, count=8) == 2


@pytest.mark.parametrize(
    ("stamp", "held_subjobs", "status"),
    [
        ("same", 1, 0),
        ("none", 1, 4),
        ("production-spec", 1, 4),
        ("other-commit", 1, 4),
        ("same", 2, 4),
    ],
    ids=["same", "unstamped", "other-geometry", "other-code", "other-partition"],
)
def test_a_resume_adopts_only_records_of_its_own_run(
    nr: ModuleType, tmp_path: Path, stamp: str, held_subjobs: int, status: int
) -> None:
    """A ``--small`` run resuming onto a production record (or the reverse), onto records of
    other code, or onto the unstamped 2026-10-09 shape adopted them (lens 3, I2; lens 8, L1). The
    record on disk is replicate 0, which this one-subjob run would otherwise compute, so nothing
    is left to run and the status is the check's."""
    inputs = {
        "same": nr.run_inputs(small=True),
        "none": None,
        "production-spec": nr.run_inputs(small=False),
        "other-commit": nr.run_inputs(small=True) | {"git_head": "0" * 40},
    }[stamp]
    records = tmp_path / "records"
    records.mkdir()
    rec = _record(nr, 0, b=300, identity=True) | {"n_subjobs": held_subjobs}
    if inputs is not None:
        rec["inputs"] = inputs
    (records / "rep_00000.json").write_text(json.dumps(rec))
    assert _run(nr, tmp_path, subjob=0, n_subjobs=1, count=1) == status


def _cli_run(out: Path, *, subjob: int, n_subjobs: int, count: int) -> int:
    """The run as its driver issues it: a process pool needs the script importable by name."""
    argv = [sys.executable, str(_SCRIPT), "run", "--out", str(out), "--small"]
    argv += ["--count", str(count), "--subjob", str(subjob), "--n-subjobs", str(n_subjobs)]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1"}
    return subprocess.run(argv, capture_output=True, text=True, env=env, check=False).returncode


@pytest.mark.slow
def test_a_run_stamps_its_records_and_checks_each_invocation(
    nr: ModuleType, tmp_path: Path
) -> None:
    """Two real replicates at the check's geometry (about 8 s each). Subjob 0 of 2 writes
    replicate 0, checked against production and stamped with its inputs and subjob count. A
    resume of the same subjob, now to four replicates, runs replicate 2 and checks it too (lens 8,
    L1: only the subjob's first was ever checked). A one-subjob resume would read both as its own
    and run replicates 1 and 3 beside them; the stamp refuses that before anything runs."""
    assert _cli_run(tmp_path, subjob=0, n_subjobs=2, count=2) == 0
    assert _cli_run(tmp_path, subjob=0, n_subjobs=2, count=4) == 0
    written = sorted((tmp_path / "records").glob("rep_*.json"))
    assert [p.name for p in written] == ["rep_00000.json", "rep_00002.json"]
    for path in written:
        rec = json.loads(path.read_text())
        assert rec["n_subjobs"] == 2
        assert rec["inputs"] == nr.run_inputs(small=True)
        assert rec["identity_with_production"] is True
        assert sum(rec["test_b"]["null_argmax_counts"]) == 300
    assert _cli_run(tmp_path, subjob=0, n_subjobs=1, count=4) == 4
    assert [p.name for p in sorted((tmp_path / "records").glob("rep_*.json"))] == [
        "rep_00000.json",
        "rep_00002.json",
    ]


def test_the_read_out_routes_each_replicate_on_all_three_zones(
    nr: ModuleType, tmp_path: Path
) -> None:
    """Oracle: §7.4 as amended 2026-11-06. Outcomes 2 and 11 and the two §7.5 routes read the B and
    C zones, so a read-out that stops passing them would refuse or misroute these. A route to §7.5
    has no outcome and no refusal, so its key must name the route."""
    _write_set(nr, tmp_path)
    first_without_c = nr.N_UNCONDITIONAL_C

    def edit(r: int, **changes: Any) -> None:
        path = tmp_path / "records" / f"rep_{r:05d}_{r}.json"
        rec = json.loads(path.read_text())
        for key, value in changes.items():
            rec[key] = rec[key] | value if isinstance(value, dict) else value
        path.write_text(json.dumps(rec))

    # Test B's p and the shared effect: a suggestive null with B indeterminate, then B clean.
    edit(first_without_c, test_b={"p_maxstat": 0.1})
    edit(first_without_c + 1, test_b={"p_maxstat": 0.001}, test_a_mmd=1.0)
    # Test C's p, leave-one-out over the unconditional AUCs: below the floor, then above it.
    edit(0, test_c={"auc": 0.52})
    edit(1, test_c={"auc": 0.6})
    assert _summarise(nr, tmp_path) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["readings"]["B=p_maxstat|P5=strict"]["paired_routing_counts"] == {
        "outcome_2": nr.N_REPLICATES - 4,
        "outcome_11": 2,
        f"section_7_5:{SECTION_7_5_CLEAN_B_OR_C_WITHOUT_TEST_A}": 2,
    }


@pytest.mark.parametrize(
    ("ci", "expected"), [([0.40, 0.48], "outcome_2"), ([0.52, 0.58], "outcome_11")]
)
def test_test_c_s_tension_cell_reads_the_side_its_p_tests(
    nr: ModuleType, tmp_path: Path, ci: list[float], expected: str
) -> None:
    """Oracle: §7.1 as amended 2026-11-09. At p >= 0.20 an AUC interval wholly below 0.5 is a clean
    null, and one wholly above it the tension cell, which keeps the replicate out of Outcome 2."""
    _write_set(nr, tmp_path)
    path = tmp_path / "records" / "rep_00000_0.json"
    rec = json.loads(path.read_text())
    rec["test_c"] |= {"ci": ci, "chance_consistent": False}
    path.write_text(json.dumps(rec))
    assert _summarise(nr, tmp_path) == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    counts = summary["readings"]["B=p_maxstat|P5=strict"]["paired_routing_counts"]
    others = "outcome_11" if expected == "outcome_2" else "outcome_2"
    assert counts[expected] == (nr.N_REPLICATES if expected == "outcome_2" else 1)
    assert counts.get(others, 0) == (0 if expected == "outcome_2" else nr.N_REPLICATES - 1)
