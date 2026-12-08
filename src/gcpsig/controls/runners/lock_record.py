"""The calibration lock record: the manifest of every lock-in verdict file.

The calibration commit K adds two files, ``configs/registered.yaml`` and this record (the
pre-registration's Lock-in clause, as amended 2026-11-13, third entry). The verdict files the
lock-in gate read are deposited on OSF with K's update and stay out of git, so K carries their
hashes instead: for each file, its path in the verdict directory, its control, its SHA-256, its
size, and the commit it ran at. The record also names the registration commit R the verdicts are
tied to. A verdict file that later differs from the one recorded, or a file added beside them,
no longer matches the record, and :func:`check_lock_record` says so; the lock-in gate reads it
after K (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`, ``lock_record=``).

The record also fixes the Hypothesis Registry snapshot the analysis reads, by its SHA-256: §4.1
has the snapshot "fixed at lock-in by its sha256, recorded in the lock record" (amendment
2026-10-08, sixth entry, decision 6). The value written is the pin the Phase-1 and main-set readers
already refuse any other snapshot against
(:data:`gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`), and :func:`check_lock_record`
reports a record whose snapshot is not that pin, so the gate refuses lock-in on it. Schema version
2 added the field (2026-12-05); no version-1 record was ever written, since K has not been made.

It fixes GCP's results page (``results.html``) the same way: §11, check 1, "the snapshot of the
table it reads is fixed by its sha256 in the lock record". The value written is the committed
correspondence's pin, which §11's checks already refuse any other results page against
(:func:`gcpsig.acquisition.phase1_run.published_snapshot_pin`), and :func:`check_lock_record`
reports a record naming another. Schema version 3 added the field (review round 11, B3 = F-K1,
2026-12-08); no version-2 record was ever written either.

The file's form::

    schema_version: 3
    registration_commit: <R, 40 hexadecimal characters>
    registry_snapshot_sha256: <64 hexadecimal characters>
    published_snapshot_sha256: <64 hexadecimal characters>
    verdicts:
    - path: <file name in the verdict directory>
      control_id: <the verdict's control_id>
      sha256: <64 hexadecimal characters>
      size: <bytes>
      commit: <the verdict's git_commit>

Entries are sorted by path, and the same directory always writes the same bytes.

References
----------
- ``docs/pre_registration.md``, the Lock-in clause ("Two commits").
- ``docs/amendments.md`` 2026-11-13 (third entry); the registry entry
  ``s1-calibration-lock-record``.
- ``docs/pre_registration.md`` §4.1 and ``docs/amendments.md`` 2026-10-08 (sixth entry), for the
  registry snapshot; the registry entry ``s1-registry-representation-independence``.
- ``docs/pre_registration.md`` §11, check 1, and ``docs/amendments.md`` 2026-11-10 (seventh
  entry), for the results page; the registry entry ``s1-phase1-reproduction-tolerance``.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256, published_snapshot_pin
from gcpsig.controls.runners._verdict import read_verdict_directory

#: The record's schema version; a record declaring another is refused.
LOCK_RECORD_SCHEMA_VERSION: Final[int] = 3

_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class VerdictFileEntry:
    """One verdict file as the record names it."""

    #: The file's name in the verdict directory.
    path: str
    control_id: str
    #: SHA-256 of the file's bytes, lowercase hexadecimal.
    sha256: str
    #: The file's size in bytes.
    size: int
    #: The commit the verdict records it ran at (its ``git_commit``).
    commit: str


@dataclass(frozen=True)
class CalibrationLockRecord:
    """The manifest K commits: the registration commit and every lock-in verdict file."""

    registration_commit: str
    #: Sorted by path.
    verdicts: tuple[VerdictFileEntry, ...]
    #: SHA-256 of the Hypothesis Registry snapshot the analysis reads (§4.1).
    registry_snapshot_sha256: str = REGISTRY_SNAPSHOT_SHA256
    #: SHA-256 of the results-page snapshot §11's check 1 reads (§11): the committed
    #: correspondence's pin, read when the record is made.
    published_snapshot_sha256: str = field(default_factory=published_snapshot_pin)


def _file_entry(path: Path, envelope: dict[str, Any]) -> VerdictFileEntry:
    data = path.read_bytes()
    return VerdictFileEntry(
        path=path.name,
        control_id=envelope["control_id"],
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
        commit=str(envelope["git_commit"]),
    )


def build_lock_record(verdict_dir: Path, *, registration: str) -> CalibrationLockRecord:
    """Return the record of every verdict file in ``verdict_dir``, tied to ``registration``.

    The directory is read as the lock-in gate reads it
    (:func:`gcpsig.controls.runners._verdict.read_verdict_directory`), so the record names the
    files the gate read.

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` is not a directory.
    ValueError
        If ``registration`` is not a full 40-character commit hash, the directory holds no verdict
        file, it is not a verdict directory (:func:`read_verdict_directory`), or the committed
        correspondence pins no results page (:func:`published_snapshot_pin`).
    """
    if not _COMMIT.fullmatch(registration):
        raise ValueError(f"registration {registration!r} is not a full 40-character commit hash")
    read = read_verdict_directory(Path(verdict_dir))
    if not read:
        raise ValueError(f"{verdict_dir} holds no verdict file to record")
    return CalibrationLockRecord(
        registration_commit=registration,
        verdicts=tuple(_file_entry(path, envelope) for path, envelope in read),
        registry_snapshot_sha256=REGISTRY_SNAPSHOT_SHA256,
        published_snapshot_sha256=published_snapshot_pin(),
    )


def lock_record_text(record: CalibrationLockRecord) -> str:
    """Return the record as YAML text, keys in the documented order."""
    document = {
        "schema_version": LOCK_RECORD_SCHEMA_VERSION,
        "registration_commit": record.registration_commit,
        "registry_snapshot_sha256": record.registry_snapshot_sha256,
        "published_snapshot_sha256": record.published_snapshot_sha256,
        "verdicts": [
            {
                "path": entry.path,
                "control_id": entry.control_id,
                "sha256": entry.sha256,
                "size": entry.size,
                "commit": entry.commit,
            }
            for entry in record.verdicts
        ],
    }
    return str(yaml.safe_dump(document, sort_keys=False, allow_unicode=True))


def write_lock_record(record: CalibrationLockRecord, path: Path) -> None:
    """Write ``record`` to ``path``, refusing a file that already exists.

    K adds the record once. A second write would replace the record of the verdicts the gate
    read with another, which is a change the freeze check calls for an amendment over, not a
    rewrite.

    Raises
    ------
    FileExistsError
        If ``path`` exists.
    """
    with Path(path).open("x", encoding="utf-8") as handle:
        handle.write(lock_record_text(record))


def _field(entry: dict[str, Any], key: str, kind: type, where: str) -> Any:
    value = entry.get(key)
    if isinstance(value, bool) or not isinstance(value, kind):
        raise ValueError(f"{where}: '{key}' {value!r} is not a {kind.__name__}")
    return value


def load_lock_record(path: Path) -> CalibrationLockRecord:
    """Read a calibration lock record and validate its shape.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        If the schema version is not :data:`LOCK_RECORD_SCHEMA_VERSION`, the registration commit
        is not a full commit hash, the registry or results-page snapshot's SHA-256 is not 64
        lowercase hexadecimal characters, there are no verdicts, an entry lacks a field or has one of the
        wrong type, a SHA-256 is not 64 lowercase hexadecimal characters, a size is negative, a
        path is not a bare file name, or two entries name one path or one control.
    """
    source = Path(path)
    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{source}: the record is not a mapping")
    version = raw.get("schema_version")
    if isinstance(version, bool) or version != LOCK_RECORD_SCHEMA_VERSION:
        raise ValueError(
            f"{source}: schema_version {version!r} is not {LOCK_RECORD_SCHEMA_VERSION}"
        )
    registration = raw.get("registration_commit")
    if not isinstance(registration, str) or not _COMMIT.fullmatch(registration):
        raise ValueError(f"{source}: registration_commit {registration!r} is not a commit hash")
    snapshot = raw.get("registry_snapshot_sha256")
    if not isinstance(snapshot, str) or not _SHA256.fullmatch(snapshot):
        raise ValueError(
            f"{source}: registry_snapshot_sha256 {snapshot!r} is not a lowercase SHA-256"
        )
    published = raw.get("published_snapshot_sha256")
    if not isinstance(published, str) or not _SHA256.fullmatch(published):
        raise ValueError(
            f"{source}: published_snapshot_sha256 {published!r} is not a lowercase SHA-256"
        )
    entries_raw = raw.get("verdicts")
    if not isinstance(entries_raw, list) or not entries_raw:
        raise ValueError(f"{source}: 'verdicts' must be a non-empty list")
    entries: list[VerdictFileEntry] = []
    for index, entry in enumerate(entries_raw):
        where = f"{source}: verdicts[{index}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where} is not a mapping")
        name = _field(entry, "path", str, where)
        if Path(name).name != name or not name.endswith(".json"):
            raise ValueError(f"{where}: path {name!r} is not a verdict file's name")
        sha256 = _field(entry, "sha256", str, where)
        if not _SHA256.fullmatch(sha256):
            raise ValueError(f"{where}: sha256 {sha256!r} is not a lowercase SHA-256")
        size = _field(entry, "size", int, where)
        if size < 0:
            raise ValueError(f"{where}: size {size} is negative")
        entries.append(
            VerdictFileEntry(
                path=name,
                control_id=_field(entry, "control_id", str, where),
                sha256=sha256,
                size=size,
                commit=_field(entry, "commit", str, where),
            )
        )
    for key in ("path", "control_id"):
        values = [getattr(e, key) for e in entries]
        if len(set(values)) != len(values):
            raise ValueError(f"{source}: two entries name one {key}")
    return CalibrationLockRecord(
        registration_commit=registration,
        verdicts=tuple(sorted(entries, key=lambda e: e.path)),
        registry_snapshot_sha256=snapshot,
        published_snapshot_sha256=published,
    )


def check_lock_record(
    record: CalibrationLockRecord, verdict_dir: Path, *, registration: str | None = None
) -> list[str]:
    """Return every way ``verdict_dir`` differs from ``record``; ``[]`` when it matches.

    A file in the directory the record does not name, a named file that is absent, and a file
    whose SHA-256, size, control or commit is not the recorded one each give a failure. With
    ``registration``, a record tied to another registration commit is one too. A record whose
    registry snapshot is not the pinned one (:data:`REGISTRY_SNAPSHOT_SHA256`) is always one: the
    analysis's readers refuse any other snapshot, so a record naming another fixes nothing they read.
    So is one whose results-page snapshot is not the correspondence's pin, read at check time
    (:func:`published_snapshot_pin`), which §11's checks read the page against.

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` is not a directory.
    ValueError
        If the directory is not a verdict directory (:func:`read_verdict_directory`), or the
        committed correspondence pins no results page (:func:`published_snapshot_pin`).
    """
    failures: list[str] = []
    if registration is not None and record.registration_commit != registration:
        failures.append(
            f"the record is tied to registration commit {record.registration_commit[:12]}, "
            f"not {registration[:12]}"
        )
    if record.registry_snapshot_sha256 != REGISTRY_SNAPSHOT_SHA256:
        failures.append(
            f"the record fixes registry snapshot {record.registry_snapshot_sha256[:12]}, not the "
            f"pinned {REGISTRY_SNAPSHOT_SHA256[:12]}"
        )
    published = published_snapshot_pin()
    if record.published_snapshot_sha256 != published:
        failures.append(
            f"the record fixes results-page snapshot {record.published_snapshot_sha256[:12]}, not "
            f"the correspondence's pin {published[:12]}"
        )
    found = {
        path.name: _file_entry(path, envelope)
        for path, envelope in read_verdict_directory(Path(verdict_dir))
    }
    recorded = {entry.path: entry for entry in record.verdicts}
    for name in sorted(set(found) - set(recorded)):
        failures.append(f"{name} is in the verdict directory and not in the record")
    for name in sorted(set(recorded) - set(found)):
        failures.append(f"{name} is in the record and not in the verdict directory")
    for name in sorted(set(found) & set(recorded)):
        for key in ("control_id", "sha256", "size", "commit"):
            have, want = getattr(found[name], key), getattr(recorded[name], key)
            if have != want:
                failures.append(f"{name}: {key} is {have!r}, the record has {want!r}")
    return failures
