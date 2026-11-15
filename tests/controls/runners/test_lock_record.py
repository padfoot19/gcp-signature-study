"""Tests for ``gcpsig.controls.runners.lock_record`` — the calibration lock record.

Oracle: the Lock-in clause as amended 2026-11-13 (third entry): K carries "the manifest of every
lock-in verdict file, giving each file's path, SHA-256, the commit it ran at, and its size". Each
file's digest and size are taken here with ``hashlib`` from the bytes on disk, and its control and
commit from the JSON the test wrote, not from the module.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.lock_record import (
    DEFAULT_LOCK_RECORD_PATH,
    LOCK_RECORD_SCHEMA_VERSION,
    CalibrationLockRecord,
    VerdictFileEntry,
    build_lock_record,
    check_lock_record,
    load_lock_record,
    lock_record_text,
    write_lock_record,
)

R = "a" * 40
COMMIT_ONE = "1" * 40
COMMIT_TWO = "2" * 40


@dataclass(frozen=True)
class _Result:
    passed: bool
    value: float


def _verdicts(tmp_path: Path) -> Path:
    d = tmp_path / "verdicts"
    d.mkdir()
    write_verdict(
        _Result(True, 0.5),
        d / "b_second.json",
        control_id="§6.8.2",
        git_commit=COMMIT_TWO,
        manifest={},
    )
    write_verdict(
        _Result(False, 1.5),
        d / "a_first.json",
        control_id="§6.8.1",
        git_commit=COMMIT_ONE,
        manifest={},
    )
    return d


def _by_hand(path: Path) -> tuple[str, int, str, str]:
    data = path.read_bytes()
    doc = json.loads(data)
    return hashlib.sha256(data).hexdigest(), len(data), doc["control_id"], doc["git_commit"]


class TestBuildingTheRecord:
    def test_each_file_is_named_with_its_digest_size_control_and_commit(
        self, tmp_path: Path
    ) -> None:
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        assert record.registration_commit == R
        assert [e.path for e in record.verdicts] == ["a_first.json", "b_second.json"]
        for entry in record.verdicts:
            sha, size, control, commit = _by_hand(d / entry.path)
            assert (entry.sha256, entry.size, entry.control_id, entry.commit) == (
                sha,
                size,
                control,
                commit,
            )

    @pytest.mark.parametrize("registration", ["a" * 39, "A" * 40, "a" * 7, "g" * 40])
    def test_a_registration_that_is_not_a_full_commit_is_refused(
        self, tmp_path: Path, registration: str
    ) -> None:
        with pytest.raises(ValueError):
            build_lock_record(_verdicts(tmp_path), registration=registration)

    def test_an_empty_directory_has_nothing_to_record(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            build_lock_record(tmp_path, registration=R)

    def test_a_directory_with_two_verdicts_for_one_control_is_refused(self, tmp_path: Path) -> None:
        """The gate's own reading of the directory: one verdict per control."""
        d = _verdicts(tmp_path)
        (d / "c_third.json").write_bytes((d / "a_first.json").read_bytes())
        with pytest.raises(ValueError):
            build_lock_record(d, registration=R)


class TestTheFile:
    def test_it_round_trips(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        path = tmp_path / "record.yaml"
        write_lock_record(record, path)
        assert load_lock_record(path) == record

    def test_the_text_has_the_documented_form(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        document = yaml.safe_load(lock_record_text(record))
        assert list(document) == ["schema_version", "registration_commit", "verdicts"]
        assert document["schema_version"] == LOCK_RECORD_SCHEMA_VERSION == 1
        assert [list(e) for e in document["verdicts"]] == [
            ["path", "control_id", "sha256", "size", "commit"]
        ] * 2

    def test_a_commit_of_digits_alone_stays_a_string(self, tmp_path: Path) -> None:
        """YAML would read an unquoted ``1111…`` as an integer."""
        record = build_lock_record(_verdicts(tmp_path), registration="1" * 40)
        path = tmp_path / "record.yaml"
        write_lock_record(record, path)
        loaded = load_lock_record(path)
        assert loaded.registration_commit == "1" * 40
        assert loaded.verdicts[0].commit == COMMIT_ONE

    def test_the_same_directory_writes_the_same_bytes(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        first = lock_record_text(build_lock_record(d, registration=R))
        assert lock_record_text(build_lock_record(d, registration=R)) == first

    def test_an_existing_record_is_not_overwritten(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        path = tmp_path / "record.yaml"
        path.write_text("kept\n")
        with pytest.raises(FileExistsError):
            write_lock_record(record, path)
        assert path.read_text() == "kept\n"

    def test_k_puts_it_where_the_freeze_check_looks(self) -> None:
        """``post_lock_freeze.K_FILES`` names the record; K may change nothing else."""
        assert DEFAULT_LOCK_RECORD_PATH.parts[-2:] == ("configs", "calibration_lock_record.yaml")


def _document(**changes: Any) -> dict[str, Any]:
    entry = {
        "path": "a_first.json",
        "control_id": "§6.8.1",
        "sha256": "b" * 64,
        "size": 10,
        "commit": COMMIT_ONE,
    }
    document: dict[str, Any] = {
        "schema_version": 1,
        "registration_commit": R,
        "verdicts": [entry, {**entry, "path": "b.json", "control_id": "§6.8.2"}],
    }
    document["verdicts"][0] = {**entry, **changes.pop("entry", {})}
    document.update(changes)
    return document


class TestAMalformedRecordIsRefused:
    def test_a_well_formed_document_loads(self, tmp_path: Path) -> None:
        path = tmp_path / "r.yaml"
        path.write_text(yaml.safe_dump(_document()))
        assert len(load_lock_record(path).verdicts) == 2

    @pytest.mark.parametrize(
        "changes",
        [
            {"schema_version": 2},
            {"schema_version": True},
            {"registration_commit": "abc1234"},
            {"verdicts": []},
            {"entry": {"path": "sub/a.json"}},
            {"entry": {"path": "a.txt"}},
            {"entry": {"sha256": "B" * 64}},
            {"entry": {"sha256": "b" * 63}},
            {"entry": {"size": -1}},
            {"entry": {"size": True}},
            {"entry": {"size": "10"}},
            {"entry": {"commit": None}},
            {"entry": {"path": "b.json"}},
            {"entry": {"control_id": "§6.8.2"}},
        ],
    )
    def test_each_defect(self, tmp_path: Path, changes: dict[str, Any]) -> None:
        path = tmp_path / "r.yaml"
        path.write_text(yaml.safe_dump(_document(**changes)))
        with pytest.raises(ValueError):
            load_lock_record(path)

    @pytest.mark.parametrize("text", ["- a list\n", "just text\n"])
    def test_a_record_that_is_not_a_mapping(self, tmp_path: Path, text: str) -> None:
        path = tmp_path / "r.yaml"
        path.write_text(text)
        with pytest.raises(ValueError):
            load_lock_record(path)


class TestCheckingADirectoryAgainstTheRecord:
    def test_the_recorded_directory_matches(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        assert check_lock_record(build_lock_record(d, registration=R), d, registration=R) == []

    def test_a_file_changed_by_one_byte_of_the_same_size_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        target = d / "b_second.json"
        target.write_text(target.read_text().replace("0.5", "0.6"))
        failures = check_lock_record(record, d)
        assert len(failures) == 1 and "b_second.json" in failures[0] and "sha256" in failures[0]

    def test_a_file_added_beside_the_recorded_ones_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        write_verdict(
            _Result(True, 0.0),
            d / "c_third.json",
            control_id="§6.8.4",
            git_commit=COMMIT_ONE,
            manifest={},
        )
        assert check_lock_record(record, d) == [
            "c_third.json is in the verdict directory and not in the record"
        ]

    def test_a_recorded_file_that_is_gone_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        (d / "a_first.json").unlink()
        assert check_lock_record(record, d) == [
            "a_first.json is in the record and not in the verdict directory"
        ]

    @pytest.mark.parametrize("key", ["size", "commit", "control_id"])
    def test_each_recorded_field_is_compared(self, tmp_path: Path, key: str) -> None:
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        first, second = record.verdicts
        changes: dict[str, Any] = {key: first.size + 1 if key == "size" else "x"}
        changed: VerdictFileEntry = replace(first, **changes)
        failures = check_lock_record(replace(record, verdicts=(changed, second)), d)
        assert len(failures) == 1 and failures[0].startswith(f"a_first.json: {key} ")

    def test_a_record_tied_to_another_registration_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record: CalibrationLockRecord = build_lock_record(d, registration=R)
        assert len(check_lock_record(record, d, registration="c" * 40)) == 1
        assert check_lock_record(record, d) == []
