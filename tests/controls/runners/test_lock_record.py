"""Tests for ``gcpsig.controls.runners.lock_record`` — the calibration lock record.

Oracle: the Lock-in clause as amended 2026-11-13 (third entry): K carries "the manifest of every
lock-in verdict file, giving each file's path, SHA-256, the commit it ran at, and its size". Each
file's digest and size are taken here with ``hashlib`` from the bytes on disk, and its control and
commit from the JSON the test wrote, not from the module.

The registry snapshot's oracle is §4.1 ("fixed at lock-in by its sha256, recorded in the lock
record"; amendment 2026-10-08, sixth entry) and the digest ``docs/phase4_diagnostics.md``
2026-09-26 (second entry) records for that day's snapshot, typed here rather than read from the
module. The results page's is §11, check 1 ("the snapshot of the table it reads is fixed by its
sha256 in the lock record") and the digest ``docs/phase1_diagnostics.md`` 2026-11-13 records for
the page fetched that day, typed here likewise.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from gcpsig.acquisition import phase1_run
from gcpsig.controls.runners import lock_record as lock_record_module
from gcpsig.controls.runners._verdict import write_verdict
from gcpsig.controls.runners.aggregator import aggregate_verdicts
from gcpsig.controls.runners.lock_record import (
    LOCK_RECORD_SCHEMA_VERSION,
    CalibrationLockRecord,
    CarryOver,
    VerdictFileEntry,
    build_lock_record,
    check_lock_record,
    load_lock_record,
    lock_record_text,
    write_lock_record,
)
from tests.controls.runners import test_aggregator as _aggregator_suite

# The gate is read on the pre-registration with no R recorded, whatever its header says today
# (``tests/conftest.py``, ``gate_before_r``): the verdicts here are made up, and tied to no commit.
pytestmark = pytest.mark.usefixtures("gate_before_r")

verdict_dir = _aggregator_suite.verdict_dir

R = "a" * 40
#: The 2026-09-26 ``pred_formal.html`` snapshot's SHA-256, as ``docs/phase4_diagnostics.md``
#: 2026-09-26 (second entry) records it (``ee5479c1…`` in amendment 2026-10-08, sixth entry).
SNAPSHOT = "ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820"
OTHER_SNAPSHOT = "f" * 64
#: The results page fetched 2026-11-13, as ``docs/phase1_diagnostics.md`` 2026-11-13 records it.
RESULTS_SNAPSHOT = "e13d7abe3365296fc58679c2b7cf8635618e35f25e4632b91883fee2bd1cb064"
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

    def test_a_record_with_a_carry_over_round_trips(self, tmp_path: Path) -> None:
        """K′'s record (amendment 2026-12-10, seventh entry): the carry-over given is the one
        written and read back, each file's state by its name, the files sorted."""
        carry_over = CarryOver(
            previous_registration="c" * 40,
            carried={"a_first.json": True, "b_second.json": False},
            changed={"b_second.json": ("src/gcpsig/z.py", "configs/rotten.txt")},
        )
        record = build_lock_record(_verdicts(tmp_path), registration=R, carry_over=carry_over)
        assert record.previous_registration_commit == "c" * 40
        assert [(e.path, e.carried_over, e.changed_files) for e in record.verdicts] == [
            ("a_first.json", True, ()),
            ("b_second.json", False, ("configs/rotten.txt", "src/gcpsig/z.py")),
        ]
        path = tmp_path / "record.yaml"
        write_lock_record(record, path)
        assert load_lock_record(path) == record

    def test_a_carry_over_from_a_short_commit_is_refused(self, tmp_path: Path) -> None:
        carry_over = CarryOver(previous_registration="c" * 12, carried={}, changed={})
        with pytest.raises(ValueError):
            build_lock_record(_verdicts(tmp_path), registration=R, carry_over=carry_over)

    def test_the_text_has_the_documented_form(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        document = yaml.safe_load(lock_record_text(record))
        assert list(document) == [
            "schema_version",
            "registration_commit",
            "previous_registration_commit",
            "registry_snapshot_sha256",
            "published_snapshot_sha256",
            "verdicts",
        ]
        assert document["schema_version"] == LOCK_RECORD_SCHEMA_VERSION == 4
        assert [list(e) for e in document["verdicts"]] == [
            ["path", "control_id", "sha256", "size", "commit", "carried_over", "changed_files"]
        ] * 2
        # K's own record (amendment 2026-12-10, seventh entry): no earlier registration commit,
        # nothing carried over, no file a fix changed.
        assert document["previous_registration_commit"] is None
        assert [(e["carried_over"], e["changed_files"]) for e in document["verdicts"]] == [
            (False, [])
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


def _document(**changes: Any) -> dict[str, Any]:
    entry = {
        "path": "a_first.json",
        "control_id": "§6.8.1",
        "sha256": "b" * 64,
        "size": 10,
        "commit": COMMIT_ONE,
        "carried_over": False,
        "changed_files": [],
    }
    document: dict[str, Any] = {
        "schema_version": 4,
        "registration_commit": R,
        "previous_registration_commit": None,
        "registry_snapshot_sha256": SNAPSHOT,
        "published_snapshot_sha256": RESULTS_SNAPSHOT,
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
            {"schema_version": 1},
            {"schema_version": 2},
            {"schema_version": 3},
            {"schema_version": 5},
            {"schema_version": True},
            {"previous_registration_commit": "abc1234"},
            {"previous_registration_commit": 1},
            {"entry": {"carried_over": None}},
            {"entry": {"carried_over": 1}},
            {"entry": {"changed_files": None}},
            {"entry": {"changed_files": "src/gcpsig/a.py"}},
            {"entry": {"changed_files": [""]}},
            # K's own record (no earlier registration commit) carries nothing over and lists no
            # file a fix changed (amendment 2026-12-10, seventh entry).
            {"entry": {"carried_over": True}},
            {"entry": {"changed_files": ["src/gcpsig/a.py"]}},
            # After R′: a verdict that carried over lists no file; the files are sorted, distinct.
            {
                "previous_registration_commit": "c" * 40,
                "entry": {"carried_over": True, "changed_files": ["src/gcpsig/a.py"]},
            },
            {
                "previous_registration_commit": "c" * 40,
                "entry": {"changed_files": ["src/gcpsig/b.py", "src/gcpsig/a.py"]},
            },
            {
                "previous_registration_commit": "c" * 40,
                "entry": {"changed_files": ["src/gcpsig/a.py", "src/gcpsig/a.py"]},
            },
            {"registry_snapshot_sha256": None},
            {"registry_snapshot_sha256": "E" * 64},
            {"registry_snapshot_sha256": "e" * 63},
            {"registry_snapshot_sha256": 1},
            {"published_snapshot_sha256": None},
            {"published_snapshot_sha256": "E" * 64},
            {"published_snapshot_sha256": "e" * 63},
            {"published_snapshot_sha256": 1},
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

    def test_a_record_without_the_earlier_registration_field_is_refused(
        self, tmp_path: Path
    ) -> None:
        """Schema 4 states it, ``null`` in K's own record: a record that leaves it out is not one."""
        document = _document()
        del document["previous_registration_commit"]
        path = tmp_path / "r.yaml"
        path.write_text(yaml.safe_dump(document))
        with pytest.raises(ValueError):
            load_lock_record(path)

    def test_a_record_after_r_prime_loads(self, tmp_path: Path) -> None:
        """The mirror of the carry-over defects: K′'s record, one verdict carried over and one
        re-run with the files the fix changed under it, loads as written."""
        document = _document(
            previous_registration_commit="c" * 40,
            entry={"carried_over": True},
        )
        document["verdicts"][1] = {
            **document["verdicts"][1],
            "changed_files": ["configs/rotten.txt", "src/gcpsig/a.py"],
        }
        path = tmp_path / "r.yaml"
        path.write_text(yaml.safe_dump(document))
        loaded = load_lock_record(path)
        assert loaded.previous_registration_commit == "c" * 40
        assert [(e.carried_over, e.changed_files) for e in loaded.verdicts] == [
            (True, ()),
            (False, ("configs/rotten.txt", "src/gcpsig/a.py")),
        ]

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


class TestTheRegistrySnapshot:
    """§4.1: the snapshot the analysis reads is fixed at lock-in by its sha256, in the record."""

    def test_the_pin_is_the_recorded_snapshot(self) -> None:
        """The value the record writes is the one the diagnostics recorded, not a stand-in."""
        assert phase1_run.REGISTRY_SNAPSHOT_SHA256 == SNAPSHOT

    def test_k_s_record_fixes_the_pinned_snapshot(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        path = tmp_path / "record.yaml"
        write_lock_record(record, path)
        assert yaml.safe_load(path.read_text())["registry_snapshot_sha256"] == SNAPSHOT
        assert load_lock_record(path).registry_snapshot_sha256 == SNAPSHOT

    def test_a_record_of_the_pin_adds_no_failure(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        assert check_lock_record(build_lock_record(d, registration=R), d) == []

    def test_a_record_fixing_another_snapshot_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record = replace(
            build_lock_record(d, registration=R), registry_snapshot_sha256=OTHER_SNAPSHOT
        )
        failures = check_lock_record(record, d)
        assert len(failures) == 1 and "registry snapshot" in failures[0]

    def test_a_pin_moved_under_the_record_differs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The comparison is against the pin at check time, not the record against itself."""
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        monkeypatch.setattr(lock_record_module, "REGISTRY_SNAPSHOT_SHA256", OTHER_SNAPSHOT)
        assert len(check_lock_record(record, d)) == 1


class TestTheResultsPageSnapshot:
    """§11, check 1: the results table's snapshot is fixed by its sha256 in the lock record (review
    round 11, B3 = F-K1: the record held the registry's and not this one)."""

    def test_the_pin_is_the_snapshot_check_1_read(self) -> None:
        """The value the record writes is the page the diagnostics recorded, not a stand-in: the
        committed correspondence's pin, read here from the file as JSON."""
        committed = json.loads(phase1_run.CORRESPONDENCE_PATH.read_text(encoding="utf-8"))
        assert committed["snapshot_sha256"] == RESULTS_SNAPSHOT
        assert phase1_run.published_snapshot_pin() == RESULTS_SNAPSHOT

    def test_k_s_record_carries_the_results_page(self, tmp_path: Path) -> None:
        record = build_lock_record(_verdicts(tmp_path), registration=R)
        path = tmp_path / "record.yaml"
        write_lock_record(record, path)
        document = yaml.safe_load(path.read_text())
        assert document["published_snapshot_sha256"] == RESULTS_SNAPSHOT
        assert document["registry_snapshot_sha256"] == SNAPSHOT
        assert load_lock_record(path).published_snapshot_sha256 == RESULTS_SNAPSHOT

    def test_a_record_fixing_another_page_differs(self, tmp_path: Path) -> None:
        d = _verdicts(tmp_path)
        record = replace(
            build_lock_record(d, registration=R), published_snapshot_sha256=OTHER_SNAPSHOT
        )
        failures = check_lock_record(record, d)
        assert len(failures) == 1 and "results-page snapshot" in failures[0]

    def test_a_pin_moved_under_the_record_differs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The comparison is against the correspondence's pin at check time, not the record
        against itself."""
        d = _verdicts(tmp_path)
        record = build_lock_record(d, registration=R)
        moved = tmp_path / "correspondence.json"
        committed = json.loads(phase1_run.CORRESPONDENCE_PATH.read_text(encoding="utf-8"))
        moved.write_text(json.dumps({**committed, "snapshot_sha256": OTHER_SNAPSHOT}))
        monkeypatch.setattr(phase1_run, "CORRESPONDENCE_PATH", moved)
        assert len(check_lock_record(record, d)) == 1


def _edit_snapshot(path: Path, snapshot: str) -> None:
    text = path.read_text(encoding="utf-8")
    edited = text.replace(
        f"registry_snapshot_sha256: {SNAPSHOT}", f"registry_snapshot_sha256: {snapshot}"
    )
    assert edited != text
    path.write_text(edited, encoding="utf-8")


class TestTheGateReadsTheSnapshot:
    """Through the lock-in gate's entry point, on K's two files for the all-pass directory
    (``test_aggregator``'s fixture and writers), the record's snapshot line edited by hand."""

    def test_k_s_own_record_is_permitted(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _aggregator_suite.stand_in_unbuilt_producers(monkeypatch)
        registered, record = _aggregator_suite._k_files(verdict_dir, tmp_path)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons

    def test_a_record_fixing_another_snapshot_refuses_lock_in(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _aggregator_suite.stand_in_unbuilt_producers(monkeypatch)
        registered, record = _aggregator_suite._k_files(verdict_dir, tmp_path)
        _edit_snapshot(record, OTHER_SNAPSHOT)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        refused = [
            r for r in _aggregator_suite._refusals(verdict) if r.startswith("REFUSAL: lock record:")
        ]
        assert len(refused) == 1 and "registry snapshot" in refused[0]
        assert not verdict.lock_in_permitted

    def test_a_record_fixing_another_results_page_refuses_lock_in(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _aggregator_suite.stand_in_unbuilt_producers(monkeypatch)
        registered, record = _aggregator_suite._k_files(verdict_dir, tmp_path)
        text = record.read_text(encoding="utf-8")
        line = f"published_snapshot_sha256: {RESULTS_SNAPSHOT}"
        assert text.count(line) == 1
        record.write_text(
            text.replace(line, f"published_snapshot_sha256: {OTHER_SNAPSHOT}"), encoding="utf-8"
        )
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        refused = [
            r for r in _aggregator_suite._refusals(verdict) if r.startswith("REFUSAL: lock record:")
        ]
        assert len(refused) == 1 and "results-page snapshot" in refused[0]
        assert not verdict.lock_in_permitted

    def test_a_record_without_a_snapshot_is_not_a_record(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _aggregator_suite.stand_in_unbuilt_producers(monkeypatch)
        registered, record = _aggregator_suite._k_files(verdict_dir, tmp_path)
        _edit_snapshot(record, "not-a-digest")
        with pytest.raises(ValueError):
            aggregate_verdicts(verdict_dir, registered, lock_record=record)
