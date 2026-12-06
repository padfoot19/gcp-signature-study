"""The lock-in gate's demotions as the K step writes them, read back without the gate.

The round trip from the real gate (``aggregate_verdicts`` on the aggregator suite's directory) is
``tests/controls/runners/test_lock_k_driver.py``'s ``TestTheGatesDemotions``; the read through the
composer's driver is ``tests/supervised/test_main_set_outcome.py``'s ``TestTheLock``. Here: the
reader's guards, one change each against a file the writer wrote, with the unchanged file read as
the mirror. Oracle: the writer's own document and the Lock-in clause's ties (R; K's lock record by
its bytes).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from gcpsig.controls.runners.lock_record import (
    CalibrationLockRecord,
    VerdictFileEntry,
    lock_record_text,
)
from gcpsig.supervised.lock_in_demotions import (
    LockInDemotionsError,
    read_lock_in_demotions,
    write_lock_in_demotions,
)

R = "a" * 40


@dataclass
class _Verdict:
    lock_in_permitted: bool = True
    reachable_outcomes: dict[int, bool] = field(
        default_factory=lambda: {o: True for o in range(1, 14) if o not in (6, 7, 9, 10)}
    )
    unreachable_outcomes: dict[int, list[str]] = field(
        default_factory=lambda: {
            6: ["§6.8.3 failed"],
            7: ["not yet implementable"],
            9: ["not yet implementable"],
            10: ["not yet implementable"],
        }
    )
    demoted_by: dict[int, tuple[str, ...]] = field(default_factory=lambda: {6: ("xor_ablation",)})
    demoted_phases: dict[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_phase_reasons: dict[str, list[str]] = field(default_factory=dict)


#: §6.8.1's Phase-5 arm, which §10 makes the row that demotes Phase 5 with Outcomes 1, 4, 6 and 8.
PHASE5_ARM = "§6.8.1.phase5"
PHASE5_REASON = "§6.8.1 phase5 failed"


def _phased() -> _Verdict:
    """The gate's record with §6.8.1's Phase-5 arm failing beside §6.8.3: Phase 5 demoted."""
    return _Verdict(
        reachable_outcomes={o: True for o in range(1, 14) if o not in (1, 4, 6, 7, 8, 9, 10)},
        unreachable_outcomes={
            1: [PHASE5_REASON],
            4: [PHASE5_REASON],
            6: ["§6.8.3 failed", PHASE5_REASON],
            7: ["not yet implementable"],
            8: [PHASE5_REASON],
            9: ["not yet implementable"],
            10: ["not yet implementable"],
        },
        demoted_by={
            1: (PHASE5_ARM,),
            4: (PHASE5_ARM,),
            6: ("xor_ablation", PHASE5_ARM),
            8: (PHASE5_ARM,),
        },
        demoted_phases={"Phase 5": (PHASE5_ARM,)},
        demoted_phase_reasons={"Phase 5": [PHASE5_REASON]},
    )


def _record(directory: Path, registration: str = R) -> Path:
    path = directory / "calibration_lock_record.yaml"
    entry = VerdictFileEntry("v.json", "control", "0" * 64, 1, registration)
    path.write_text(lock_record_text(CalibrationLockRecord(registration, (entry,))))
    return path


#: The gate's battery-test demotions as the K step passes them: §6.9.9 by its validation.
TESTS: dict[str, tuple[str, ...]] = {"§6.9.9": ("§6.9.9 (validation)",)}
TEST_REASONS: dict[str, list[str]] = {"§6.9.9": ["§6.9.9 (validation) failed"]}


@pytest.fixture
def written(tmp_path: Path) -> tuple[Path, Path]:
    record = _record(tmp_path)
    path = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        _phased(),
        path,
        registration=R,
        lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
        demoted_tests=TESTS,
        demoted_test_reasons=TEST_REASONS,
    )
    return path, record


def test_the_file_reads_back_as_the_gate_wrote_it(written: tuple[Path, Path]) -> None:
    path, record = written
    read = read_lock_in_demotions(path, registration=R, lock_record=record)
    verdict = _phased()
    assert read.lock_in_permitted is True
    assert dict(read.reachable_outcomes) == verdict.reachable_outcomes
    assert {o: list(v) for o, v in read.unreachable_outcomes.items()} == (
        verdict.unreachable_outcomes
    )
    assert dict(read.demoted_by) == verdict.demoted_by
    assert dict(read.demoted_tests) == TESTS
    assert {t: list(r) for t, r in read.demoted_test_reasons.items()} == TEST_REASONS
    assert dict(read.demoted_phases) == {"Phase 5": (PHASE5_ARM,)}
    assert {p: list(r) for p, r in read.demoted_phase_reasons.items()} == {
        "Phase 5": [PHASE5_REASON]
    }
    assert read.registration_commit == R
    assert read.lock_record_sha256 == hashlib.sha256(record.read_bytes()).hexdigest()


def test_no_test_demoted_is_written_as_none_and_read_back(tmp_path: Path) -> None:
    """The fields are written whether or not a test was demoted, so their absence is not read as
    none (form 1 had no such field)."""
    record = _record(tmp_path)
    path = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        _Verdict(),
        path,
        registration=R,
        lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
    )
    doc = json.loads(path.read_text())
    assert (doc["demoted_tests"], doc["demoted_test_reasons"]) == ({}, {})
    assert (doc["demoted_phases"], doc["demoted_phase_reasons"]) == ({}, {})
    read = read_lock_in_demotions(path, registration=R, lock_record=record)
    assert (dict(read.demoted_tests), dict(read.demoted_test_reasons)) == ({}, {})
    assert (dict(read.demoted_phases), dict(read.demoted_phase_reasons)) == ({}, {})


def test_it_is_written_once(written: tuple[Path, Path]) -> None:
    path, record = written
    with pytest.raises(FileExistsError):
        write_lock_in_demotions(
            _Verdict(),
            path,
            registration=R,
            lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
        )


_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "form_1": lambda d: d.update(schema_version=1),
    "a_bool_version": lambda d: d.update(schema_version=True),
    "another_r": lambda d: d.update(registration_commit="b" * 40),
    "another_record": lambda d: d.update(lock_record_sha256="0" * 64),
    "permitted_as_a_string": lambda d: d.update(lock_in_permitted="true"),
    "a_reachable_false": lambda d: d["reachable_outcomes"].update({"1": False}),
    "an_outcome_14": lambda d: d["unreachable_outcomes"].update({"14": ["x"]}),
    "a_named_outcome": lambda d: d["demoted_by"].update({"six": ["x"]}),
    "reasons_not_a_list": lambda d: d["unreachable_outcomes"].update({"7": "x"}),
    "an_empty_control": lambda d: d["demoted_by"].update({"6": [""]}),
    "no_demotions": lambda d: d.pop("demoted_by"),
    "no_test_demotions": lambda d: d.pop("demoted_tests"),
    "no_test_reasons": lambda d: d.pop("demoted_test_reasons"),
    "an_exploratory_test": lambda d: (
        d["demoted_tests"].update({"§6.9.5": ["x"]}),
        d["demoted_test_reasons"].update({"§6.9.5": ["x"]}),
    ),
    "a_test_without_reasons": lambda d: d["demoted_test_reasons"].pop("§6.9.9"),
    "a_key_short_of_a_reason": lambda d: d["demoted_tests"]["§6.9.9"].append("§9.4 battery"),
    "an_empty_test_reason": lambda d: d["demoted_test_reasons"].update({"§6.9.9": [""]}),
    "form_2": lambda d: d.update(schema_version=2),
    "no_phase_demotions": lambda d: d.pop("demoted_phases"),
    "no_phase_reasons": lambda d: d.pop("demoted_phase_reasons"),
    "phase_3_demoted": lambda d: (
        d["demoted_phases"].update({"Phase 3": [PHASE5_ARM]}),
        d["demoted_phase_reasons"].update({"Phase 3": [PHASE5_REASON]}),
    ),
    "a_phase_without_reasons": lambda d: d["demoted_phase_reasons"].pop("Phase 5"),
    "a_phase_key_short_of_a_reason": lambda d: d["demoted_phases"]["Phase 5"].append(
        "§6.8.2.phase5"
    ),
    "a_phase_with_no_key": lambda d: (
        d["demoted_phases"].update({"Phase 5": []}),
        d["demoted_phase_reasons"].update({"Phase 5": []}),
    ),
    "a_phase_key_demoting_no_outcome": lambda d: (
        d["demoted_phases"].update({"Phase 4": ["phase4_enrichment_control.type_i"]}),
        d["demoted_phase_reasons"].update({"Phase 4": ["type_i failed"]}),
    ),
}


@pytest.mark.parametrize("name", sorted(_ONE_CHANGE))
def test_one_change_is_refused(written: tuple[Path, Path], name: str) -> None:
    path, record = written
    doc = json.loads(path.read_text())
    _ONE_CHANGE[name](doc)
    path.write_text(json.dumps(doc))
    with pytest.raises(LockInDemotionsError):
        read_lock_in_demotions(path, registration=R, lock_record=record)


def test_a_lock_record_of_another_r_is_refused(tmp_path: Path) -> None:
    """The file names this record by its bytes, and the record is tied to another R."""
    other = _record(tmp_path, registration="b" * 40)
    path = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        _Verdict(),
        path,
        registration=R,
        lock_record_sha256=hashlib.sha256(other.read_bytes()).hexdigest(),
    )
    with pytest.raises(LockInDemotionsError):
        read_lock_in_demotions(path, registration=R, lock_record=other)


def test_a_record_that_moved_after_k_is_refused(written: tuple[Path, Path]) -> None:
    path, record = written
    record.write_text(record.read_text() + "# moved\n")
    with pytest.raises(LockInDemotionsError):
        read_lock_in_demotions(path, registration=R, lock_record=record)


def test_a_file_that_is_not_json_is_refused(written: tuple[Path, Path]) -> None:
    path, record = written
    path.write_text("not json")
    with pytest.raises(LockInDemotionsError):
        read_lock_in_demotions(path, registration=R, lock_record=record)


@pytest.mark.parametrize(
    ("tests", "reasons"),
    [
        ({"§6.9.5": ("k",)}, {"§6.9.5": ["r"]}),
        ({"§6.9.9": ("k",)}, {}),
        ({"§6.9.9": ("k", "k2")}, {"§6.9.9": ["r"]}),
        ({"§6.9.9": ()}, {"§6.9.9": []}),
    ],
    ids=["exploratory", "no-reasons", "short", "no-key"],
)
def test_the_writer_refuses_test_demotions_not_of_the_form(
    tmp_path: Path, tests: dict[str, tuple[str, ...]], reasons: dict[str, list[str]]
) -> None:
    with pytest.raises(ValueError):
        write_lock_in_demotions(
            _Verdict(),
            tmp_path / "x.json",
            registration=R,
            lock_record_sha256="0" * 64,
            demoted_tests=tests,
            demoted_test_reasons=reasons,
        )
    assert not (tmp_path / "x.json").exists()


@pytest.mark.parametrize(
    ("phases", "reasons"),
    [
        ({"Phase 3": (PHASE5_ARM,)}, {"Phase 3": [PHASE5_REASON]}),
        ({"Phase 5": (PHASE5_ARM,)}, {}),
        ({"Phase 5": (PHASE5_ARM, "§6.8.2.phase5")}, {"Phase 5": [PHASE5_REASON]}),
        ({"Phase 5": ("§6.8.2.phase5",)}, {"Phase 5": ["§6.8.2 failed"]}),
    ],
    ids=["phase-3", "no-reasons", "short", "a-key-demoting-no-outcome"],
)
def test_the_writer_refuses_phase_demotions_not_of_the_form(
    tmp_path: Path, phases: dict[str, tuple[str, ...]], reasons: dict[str, list[str]]
) -> None:
    """The writer reads the phases from the gate's record: one not of the form is not written."""
    verdict = _phased()
    verdict.demoted_phases, verdict.demoted_phase_reasons = phases, reasons
    with pytest.raises(ValueError):
        write_lock_in_demotions(
            verdict, tmp_path / "x.json", registration=R, lock_record_sha256="0" * 64
        )
    assert not (tmp_path / "x.json").exists()


@pytest.mark.parametrize(
    ("registration", "sha"), [("short", "0" * 64), (R, "0" * 63)], ids=["r", "sha"]
)
def test_the_writer_refuses_a_tie_it_cannot_name(
    tmp_path: Path, registration: str, sha: str
) -> None:
    with pytest.raises(ValueError):
        write_lock_in_demotions(
            _Verdict(), tmp_path / "x.json", registration=registration, lock_record_sha256=sha
        )
    assert not (tmp_path / "x.json").exists()
