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


def _record(directory: Path, registration: str = R) -> Path:
    path = directory / "calibration_lock_record.yaml"
    entry = VerdictFileEntry("v.json", "control", "0" * 64, 1, registration)
    path.write_text(lock_record_text(CalibrationLockRecord(registration, (entry,))))
    return path


@pytest.fixture
def written(tmp_path: Path) -> tuple[Path, Path]:
    record = _record(tmp_path)
    path = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        _Verdict(),
        path,
        registration=R,
        lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
    )
    return path, record


def test_the_file_reads_back_as_the_gate_wrote_it(written: tuple[Path, Path]) -> None:
    path, record = written
    read = read_lock_in_demotions(path, registration=R, lock_record=record)
    verdict = _Verdict()
    assert read.lock_in_permitted is True
    assert dict(read.reachable_outcomes) == verdict.reachable_outcomes
    assert {o: list(v) for o, v in read.unreachable_outcomes.items()} == (
        verdict.unreachable_outcomes
    )
    assert dict(read.demoted_by) == verdict.demoted_by
    assert read.registration_commit == R
    assert read.lock_record_sha256 == hashlib.sha256(record.read_bytes()).hexdigest()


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
    "another_version": lambda d: d.update(schema_version=2),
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
