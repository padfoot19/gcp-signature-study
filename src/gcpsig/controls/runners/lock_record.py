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

It states the carry-over (the Lock-in clause, "How R′ is made, recorded and checked"; amendment
2026-12-10, seventh entry, clarifying amendment 2026-12-08, sixth entry). After a new registration
commit R′, "K′'s lock record states for each verdict whether it carried over, and for each re-run
one the files the fix changes among its imported modules, its driver and R's files under configs/".
The record names the registration commit before the one it is tied to
(``previous_registration_commit``, ``null`` in K's own record, made from R), and each verdict
whether it carried over (``carried_over``) and the files the fix changed under it
(``changed_files``). In K's record every verdict ran at R, so none carried over and none lists a
file. The values are the lock-in gate's reading
(:func:`gcpsig.controls.runners.aggregator.carry_over_reading`), and the gate refuses a record that
states another. Schema version 4 added the three fields (2026-12-10); no version-3 record was ever
written either.

The file's form::

    schema_version: 4
    registration_commit: <R, 40 hexadecimal characters>
    previous_registration_commit: <the registration commit before R, or null>
    registry_snapshot_sha256: <64 hexadecimal characters>
    published_snapshot_sha256: <64 hexadecimal characters>
    verdicts:
    - path: <file name in the verdict directory>
      control_id: <the verdict's control_id>
      sha256: <64 hexadecimal characters>
      size: <bytes>
      commit: <the verdict's git_commit>
      carried_over: <true or false>
      changed_files: [<path>, ...]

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
- ``docs/pre_registration.md``, the Lock-in clause ("How R′ is made, recorded and checked"), and
  ``docs/amendments.md`` 2026-12-08 (sixth entry) and amendment 2026-12-10, seventh entry, for the
  carry-over; the registry entry ``s1-phase1-post-r-code-fix-route``.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

import yaml

from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256, published_snapshot_pin
from gcpsig.controls.runners._verdict import read_verdict_directory

#: The record's schema version; a record declaring another is refused. 4 since 2026-12-10, when the
#: carry-over fields were added (amendment 2026-12-10, seventh entry); 3 since 2026-12-08; 2 since
#: 2026-12-05.
LOCK_RECORD_SCHEMA_VERSION: Final[int] = 4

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
    #: The verdict carried over from the registration commit before this record's (amendment
    #: 2026-12-10, seventh entry): K's record named its file by SHA-256 and the gate read its import
    #: tie against this record's registration commit. ``False`` for a verdict that ran at it, every
    #: verdict of K's own record.
    carried_over: bool = False
    #: For a verdict that did not carry over, the files the fix changed among its imported modules,
    #: its driver and the earlier registration commit's files under ``configs/``, sorted; empty in
    #: K's own record, where no fix was made.
    changed_files: tuple[str, ...] = ()


@dataclass(frozen=True)
class CarryOver:
    """The carry-over the lock-in gate read at a registration commit after the first.

    Amendment 2026-12-10, seventh entry. ``carried`` and ``changed`` are keyed by verdict file name,
    as the record's entries are; a file not in ``carried`` did not carry over.
    """

    #: The registration commit before the one in force, in full.
    previous_registration: str
    #: By verdict file name: whether it carried over.
    carried: Mapping[str, bool]
    #: By verdict file name, for each verdict that did not carry over: the files the fix changed
    #: under it (:attr:`VerdictFileEntry.changed_files`).
    changed: Mapping[str, tuple[str, ...]]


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
    #: The registration commit before :attr:`registration_commit`, whose calibration commit's record
    #: the carried-over verdicts are named in; ``None`` in K's own record (amendment 2026-12-10,
    #: seventh entry).
    previous_registration_commit: str | None = None


def _file_entry(path: Path, envelope: dict[str, Any]) -> VerdictFileEntry:
    data = path.read_bytes()
    return VerdictFileEntry(
        path=path.name,
        control_id=envelope["control_id"],
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
        commit=str(envelope["git_commit"]),
    )


def build_lock_record(
    verdict_dir: Path, *, registration: str, carry_over: CarryOver | None = None
) -> CalibrationLockRecord:
    """Return the record of every verdict file in ``verdict_dir``, tied to ``registration``.

    The directory is read as the lock-in gate reads it
    (:func:`gcpsig.controls.runners._verdict.read_verdict_directory`), so the record names the files
    the gate read. ``carry_over`` is the gate's carry-over reading at a registration commit after
    the first (:func:`gcpsig.controls.runners.aggregator.carry_over_reading`; amendment 2026-12-10,
    seventh entry); ``None`` at the first, where every verdict ran at R.

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` is not a directory.
    ValueError
        If ``registration`` is not a full 40-character commit hash, the directory holds no verdict
        file, it is not a verdict directory (:func:`read_verdict_directory`), the committed
        correspondence pins no results page (:func:`published_snapshot_pin`), or ``carry_over``'s
        earlier registration commit is not a full commit hash.
    """
    if not _COMMIT.fullmatch(registration):
        raise ValueError(f"registration {registration!r} is not a full 40-character commit hash")
    read = read_verdict_directory(Path(verdict_dir))
    if not read:
        raise ValueError(f"{verdict_dir} holds no verdict file to record")
    record = CalibrationLockRecord(
        registration_commit=registration,
        verdicts=tuple(_file_entry(path, envelope) for path, envelope in read),
        registry_snapshot_sha256=REGISTRY_SNAPSHOT_SHA256,
        published_snapshot_sha256=published_snapshot_pin(),
    )
    return record if carry_over is None else with_carry_over(record, carry_over)


def with_carry_over(record: CalibrationLockRecord, carry_over: CarryOver) -> CalibrationLockRecord:
    """Return ``record`` stating ``carry_over``: K′'s record after a new registration commit R′.

    Each entry carries over as ``carry_over.carried`` says by its file name, and one that does not
    lists ``carry_over.changed``'s files for it, sorted (amendment 2026-12-10, seventh entry). The K
    step applies it to the record it builds when the gate reads a carry-over; K's own record has
    none.

    Raises
    ------
    ValueError
        If ``carry_over``'s earlier registration commit is not a full 40-character commit hash.
    """
    if not _COMMIT.fullmatch(carry_over.previous_registration):
        raise ValueError(
            f"the earlier registration {carry_over.previous_registration!r} is not a full "
            "40-character commit hash"
        )
    entries = tuple(
        replace(
            entry,
            carried_over=bool(carry_over.carried.get(entry.path, False)),
            changed_files=tuple(sorted(set(carry_over.changed.get(entry.path, ())))),
        )
        for entry in record.verdicts
    )
    return replace(
        record, verdicts=entries, previous_registration_commit=carry_over.previous_registration
    )


def lock_record_text(record: CalibrationLockRecord) -> str:
    """Return the record as YAML text, keys in the documented order."""
    document = {
        "schema_version": LOCK_RECORD_SCHEMA_VERSION,
        "registration_commit": record.registration_commit,
        "previous_registration_commit": record.previous_registration_commit,
        "registry_snapshot_sha256": record.registry_snapshot_sha256,
        "published_snapshot_sha256": record.published_snapshot_sha256,
        "verdicts": [
            {
                "path": entry.path,
                "control_id": entry.control_id,
                "sha256": entry.sha256,
                "size": entry.size,
                "commit": entry.commit,
                "carried_over": entry.carried_over,
                "changed_files": list(entry.changed_files),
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
    if (isinstance(value, bool) and kind is not bool) or not isinstance(value, kind):
        raise ValueError(f"{where}: '{key}' {value!r} is not a {kind.__name__}")
    return value


def _changed_files(entry: dict[str, Any], where: str) -> tuple[str, ...]:
    value = entry.get("changed_files")
    if not isinstance(value, list) or not all(isinstance(p, str) and p for p in value):
        raise ValueError(f"{where}: 'changed_files' {value!r} is not a list of paths")
    if value != sorted(set(value)):
        raise ValueError(f"{where}: 'changed_files' {value!r} is not sorted and distinct")
    return tuple(value)


def load_lock_record(path: Path) -> CalibrationLockRecord:
    """Read a calibration lock record and validate its shape (:func:`lock_record_from_text`).

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        As :func:`lock_record_from_text` raises.
    """
    source = Path(path)
    return lock_record_from_text(source.read_text(encoding="utf-8"), source=str(source))


def lock_record_from_text(text: str, *, source: str = "the record") -> CalibrationLockRecord:
    """Read a calibration lock record's text and validate its shape.

    The lock-in gate reads K's record as K commits it (``git show K:…``) to read the carry-over at a
    later registration commit (amendment 2026-12-10, seventh entry); :func:`load_lock_record` reads
    a file. ``source`` names it in a refusal.

    Raises
    ------
    ValueError
        If the schema version is not :data:`LOCK_RECORD_SCHEMA_VERSION`, the registration commit
        is not a full commit hash, the registry or results-page snapshot's SHA-256 is not 64
        lowercase hexadecimal characters, there are no verdicts, an entry lacks a field or has one of the
        wrong type, a SHA-256 is not 64 lowercase hexadecimal characters, a size is negative, a
        path is not a bare file name, or two entries name one path or one control; or the earlier
        registration commit is neither ``null`` nor a full commit hash, a ``changed_files`` is not a
        list of paths, or, where it is ``null`` (K's own record), an entry carried over or lists a
        file, or an entry that carried over lists one.
    """
    raw = yaml.safe_load(text)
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
    if "previous_registration_commit" not in raw:
        raise ValueError(f"{source}: the record has no previous_registration_commit")
    previous = raw["previous_registration_commit"]
    if previous is not None and (not isinstance(previous, str) or not _COMMIT.fullmatch(previous)):
        raise ValueError(
            f"{source}: previous_registration_commit {previous!r} is neither null nor a commit hash"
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
        carried = _field(entry, "carried_over", bool, where)
        changed = _changed_files(entry, where)
        if previous is None and (carried or changed):
            raise ValueError(
                f"{where}: K's own record (no earlier registration commit) carries nothing over "
                "and lists no file a fix changed"
            )
        if carried and changed:
            raise ValueError(f"{where}: a verdict that carried over lists files a fix changed")
        entries.append(
            VerdictFileEntry(
                path=name,
                control_id=_field(entry, "control_id", str, where),
                sha256=sha256,
                size=size,
                commit=_field(entry, "commit", str, where),
                carried_over=carried,
                changed_files=changed,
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
        previous_registration_commit=previous,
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
