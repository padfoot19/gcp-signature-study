"""The lock-in gate's demotions, persisted at K and read after it without the gate.

Why this exists
---------------
§10's first bullet reports a demoted outcome "as exploratory, naming the failed control", and the
outcome assembly reads the demotions through :class:`gcpsig.supervised.outcome.LockInDemotions`
(``s1-lock-in-exploratory-join``). The gate that computes them,
:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`, imports ``gcpsig.controls.anchor``,
which no main-set module may reach (§7.8-D3, ``tests/controls/test_anchor_quarantine.py``), so the
post-lock outcome composer cannot run it. The K step runs it (``scripts/study1_lock_k.py``), and
until 2026-12-04 kept nothing of its verdict.

So the K step writes the four fields the join reads to one small file
(:func:`write_lock_in_demotions`), with the registration commit R and the SHA-256 of the
calibration lock record it ran the gate with, and the composer reads it back through
:func:`read_lock_in_demotions`, which refuses a file not tied to R and to that record.

The file also holds the primary battery tests §10 demotes at lock-in (``demoted_tests``, each with
the gate keys that demote it, and ``demoted_test_reasons``), since form 2 (2026-12-06): a demoted
test is reported descriptively and left out of §7.7's rules, and its demotion is recorded in
``docs/amendments.md`` (:mod:`gcpsig.supervised.demotion_drafts`). Form 1 held the outcomes alone,
so an absent field could not say that no test was demoted.

Where it lives, and why not in K
--------------------------------
The Lock-in clause has K add ``configs/registered.yaml`` and the calibration lock record "and
nothing else", and :mod:`gcpsig.audit.post_lock_freeze` machine-checks it; so the file is written
outside K, beside the verdict directory (:data:`LOCK_IN_DEMOTIONS_FILE`). It cannot be hashed into
the lock record: the gate reads the record, so the record cannot hold a hash of the gate's output.
What ties it is the other direction: it names the record's SHA-256 and R, and the record is K's,
committed. It holds nothing the gate does not derive from K's two files and the verdict files the
record pins, so anyone can re-derive it by re-running the gate at R.

It is not a verdict file: it is not in the verdict directory, which the lock record pins file by
file (:func:`gcpsig.controls.runners.lock_record.check_lock_record` would read it as a file added
beside them).

References
----------
- ``docs/pre_registration.md`` §10 (the first bullet), the Lock-in clause ("Two commits").
- ``docs/amendments.md`` 2026-09-25 (fourth entry), 2026-11-13 (third entry), 2026-11-28 (seventh
  entry).
- The registry entries ``s1-lock-in-exploratory-join``, ``s1-calibration-lock-record``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Protocol

from gcpsig.alternatives.attribution import MASK_SECTION, SECTIONS
from gcpsig.controls.runners.lock_record import load_lock_record
from gcpsig.supervised.outcome import SECTION_7_4_OUTCOMES, LockInDemotions

#: The file's name, beside the verdict directory.
LOCK_IN_DEMOTIONS_FILE: Final[str] = "lock_in_demotions.json"
#: The form's version; a file declaring another is refused. Form 2 added the battery tests.
LOCK_IN_DEMOTIONS_SCHEMA_VERSION: Final[int] = 2
#: The primary battery tests §10 can demote at lock-in, by section: §7.7's four and §6.9.9.
BATTERY_PRIMARY_TESTS: Final[tuple[str, ...]] = (*SECTIONS.values(), MASK_SECTION)

_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class LockInDemotionsError(ValueError):
    """The file is not the K step's record of the gate's demotions for this R and lock record."""


@dataclass(frozen=True)
class PersistedLockInDemotions:
    """The gate's four fields as the K step wrote them: a :class:`LockInDemotions`.

    Attributes
    ----------
    lock_in_permitted, reachable_outcomes, unreachable_outcomes, demoted_by
        :class:`gcpsig.controls.runners.aggregator.LockInVerdict`'s, outcome numbers as ints.
    registration_commit
        R, which the gate was run with.
    lock_record_sha256
        The SHA-256 of the lock record the gate was run with: K's.
    demoted_tests, demoted_test_reasons
        :class:`~gcpsig.controls.runners.aggregator.LockInVerdict`'s: each primary battery test §10
        demoted at lock-in, by section, with the gate keys that demote it and one reason a key.
    """

    lock_in_permitted: bool
    reachable_outcomes: Mapping[int, bool]
    unreachable_outcomes: Mapping[int, Sequence[str]]
    demoted_by: Mapping[int, tuple[str, ...]]
    registration_commit: str
    lock_record_sha256: str
    demoted_tests: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_test_reasons: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


class LockInRecord(LockInDemotions, Protocol):
    """The lock-in gate's record as the main-set composer reads it: the four, and the tests.

    The join's four fields, and the primary battery tests §10 demoted at lock-in.
    :class:`PersistedLockInDemotions`, which the composer's driver reads from this file, has them,
    and so does :class:`gcpsig.controls.runners.aggregator.LockInVerdict`. The outcome join reads
    the four (:class:`~gcpsig.supervised.outcome.LockInDemotions`); the composer reads the tests
    beside them (:func:`gcpsig.supervised.main_set_outcome.lock_in_test_failures`).
    """

    @property
    def demoted_tests(self) -> Mapping[str, Sequence[str]]:
        """Each primary battery test the gate demoted, by section, with the gate keys that did."""
        ...

    @property
    def demoted_test_reasons(self) -> Mapping[str, Sequence[str]]:
        """Each demoted test's reasons, one a key of :attr:`demoted_tests`, in its order."""
        ...


def battery_demotions_problem(
    demoted_tests: Mapping[str, Sequence[str]], reasons: Mapping[str, Sequence[str]]
) -> str | None:
    """Return why the battery-test demotions are not of this form, or ``None`` if they are.

    The form: the same tests in both, each a primary battery test, with at least one gate key, and
    one non-empty reason a key. The writer and the reader hold it, and the main-set composer holds
    a record it is given to it (:func:`gcpsig.supervised.main_set_outcome.lock_in_test_failures`).
    """
    if set(demoted_tests) != set(reasons):
        return (
            f"the demoted tests {sorted(demoted_tests)} and their reasons {sorted(reasons)} differ"
        )
    for test, keys in demoted_tests.items():
        if test not in BATTERY_PRIMARY_TESTS:
            return f"{test!r} is not a primary battery test {BATTERY_PRIMARY_TESTS}"
        listed = reasons[test]
        for values in (keys, listed):
            if isinstance(values, str) or not all(isinstance(v, str) and v for v in values):
                return f"{test}'s keys or reasons are not a list of strings: {values!r}"
        if not keys or len(keys) != len(listed):
            return f"{test} has {len(keys)} keys and {len(listed)} reasons, not one reason a key"
    return None


def lock_in_demotions_document(
    verdict: LockInDemotions,
    *,
    registration: str,
    lock_record_sha256: str,
    demoted_tests: Mapping[str, Sequence[str]] | None = None,
    demoted_test_reasons: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    """Return the file's content: the gate's demotions, R and the lock record's SHA-256.

    Outcome numbers become JSON's string keys, sorted; each list keeps the gate's order.
    ``demoted_tests`` and ``demoted_test_reasons`` are the gate's
    (:attr:`~gcpsig.controls.runners.aggregator.LockInVerdict.demoted_tests`), which the K step
    passes; ``None`` writes that no test was demoted.

    Raises
    ------
    ValueError
        If ``registration`` is not a full commit hash or ``lock_record_sha256`` not a SHA-256; or a
        demoted test is not a primary battery test, or does not carry one non-empty reason a key.
    """
    if not _COMMIT.fullmatch(registration):
        raise ValueError(f"registration {registration!r} is not a full 40-character commit hash")
    if not _SHA256.fullmatch(lock_record_sha256):
        raise ValueError(f"lock_record_sha256 {lock_record_sha256!r} is not a SHA-256")
    tests = dict(demoted_tests or {})
    test_reasons = dict(demoted_test_reasons or {})
    problem = battery_demotions_problem(tests, test_reasons)
    if problem is not None:
        raise ValueError(problem)
    return {
        "schema_version": LOCK_IN_DEMOTIONS_SCHEMA_VERSION,
        "registration_commit": registration,
        "lock_record_sha256": lock_record_sha256,
        "lock_in_permitted": verdict.lock_in_permitted,
        "reachable_outcomes": {
            str(o): flag for o, flag in sorted(verdict.reachable_outcomes.items())
        },
        "unreachable_outcomes": {
            str(o): list(reasons) for o, reasons in sorted(verdict.unreachable_outcomes.items())
        },
        "demoted_by": {str(o): list(keys) for o, keys in sorted(verdict.demoted_by.items())},
        "demoted_tests": {t: list(keys) for t, keys in sorted(tests.items())},
        "demoted_test_reasons": {t: list(r) for t, r in sorted(test_reasons.items())},
    }


def lock_in_demotions_bytes(
    verdict: LockInDemotions,
    *,
    registration: str,
    lock_record_sha256: str,
    demoted_tests: Mapping[str, Sequence[str]] | None = None,
    demoted_test_reasons: Mapping[str, Sequence[str]] | None = None,
) -> bytes:
    """Return the file's bytes: :func:`lock_in_demotions_document` as sorted, indented JSON."""
    document = lock_in_demotions_document(
        verdict,
        registration=registration,
        lock_record_sha256=lock_record_sha256,
        demoted_tests=demoted_tests,
        demoted_test_reasons=demoted_test_reasons,
    )
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_lock_in_demotions(
    verdict: LockInDemotions,
    path: Path,
    *,
    registration: str,
    lock_record_sha256: str,
    demoted_tests: Mapping[str, Sequence[str]] | None = None,
    demoted_test_reasons: Mapping[str, Sequence[str]] | None = None,
) -> None:
    """Write the gate's demotions to ``path``, refusing a file that already exists.

    Raises
    ------
    FileExistsError
        If ``path`` exists: the gate's record at K is written once.
    """
    data = lock_in_demotions_bytes(
        verdict,
        registration=registration,
        lock_record_sha256=lock_record_sha256,
        demoted_tests=demoted_tests,
        demoted_test_reasons=demoted_test_reasons,
    )
    with Path(path).open("xb") as handle:
        handle.write(data)


def _outcome_keys(raw: object, field: str) -> dict[int, object]:
    if not isinstance(raw, dict):
        raise LockInDemotionsError(f"'{field}' is not a mapping: {raw!r}")
    out: dict[int, object] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key.isdigit() or int(key) not in SECTION_7_4_OUTCOMES:
            raise LockInDemotionsError(f"'{field}' names {key!r}, which is not a §7.4 outcome")
        out[int(key)] = value
    return out


def _strings(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise LockInDemotionsError(f"{where} is not a list of strings: {value!r}")
    return tuple(value)


def read_lock_in_demotions(
    path: Path, *, registration: str, lock_record: Path
) -> PersistedLockInDemotions:
    """Read the K step's record of the gate's demotions, refusing one not tied to R and the record.

    Parameters
    ----------
    path
        The file :func:`write_lock_in_demotions` wrote at K.
    registration
        R, in full: the pre-registration header's.
    lock_record
        K's calibration lock record (``configs/calibration_lock_record.yaml``).

    Returns
    -------
    PersistedLockInDemotions
        The gate's four fields, which
        :func:`gcpsig.supervised.outcome.assemble_reported_outcome` reads.

    Raises
    ------
    LockInDemotionsError
        If the file is not JSON of this form and version, names another R than ``registration``,
        or names another lock record than ``lock_record``'s bytes; or if the lock record is tied to
        another R. The four fields' types are checked here, each outcome key a §7.4 outcome;
        whether they partition the thirteen outcomes is the join's check
        (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`). The battery tests' two
        fields must be there, each test a primary battery test with one reason a key.
    """
    if not _COMMIT.fullmatch(registration):
        raise LockInDemotionsError(f"R {registration!r} is not a full 40-character commit hash")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as unreadable:
        raise LockInDemotionsError(f"{path} is not a readable JSON file: {unreadable}") from None
    if not isinstance(raw, dict):
        raise LockInDemotionsError(f"{path} is not a JSON object")
    version = raw.get("schema_version")
    if isinstance(version, bool) or version != LOCK_IN_DEMOTIONS_SCHEMA_VERSION:
        raise LockInDemotionsError(
            f"schema_version {version!r} is not {LOCK_IN_DEMOTIONS_SCHEMA_VERSION}"
        )
    if raw.get("registration_commit") != registration:
        raise LockInDemotionsError(
            f"the demotions were written for R {raw.get('registration_commit')!r}, not "
            f"{registration}"
        )
    try:
        record_bytes = Path(lock_record).read_bytes()
        record = load_lock_record(Path(lock_record))
    except (OSError, ValueError) as unreadable:
        raise LockInDemotionsError(
            f"the lock record {lock_record} cannot be read: {unreadable}"
        ) from None
    if record.registration_commit != registration:
        raise LockInDemotionsError(
            f"the lock record is tied to R {record.registration_commit}, not {registration}"
        )
    sha = hashlib.sha256(record_bytes).hexdigest()
    if raw.get("lock_record_sha256") != sha:
        raise LockInDemotionsError(
            f"the demotions name lock record {raw.get('lock_record_sha256')!r}; {lock_record} is "
            f"{sha}"
        )
    permitted = raw.get("lock_in_permitted")
    if type(permitted) is not bool:
        raise LockInDemotionsError(f"lock_in_permitted {permitted!r} is not a bool")
    reachable = _outcome_keys(raw.get("reachable_outcomes"), "reachable_outcomes")
    if not all(flag is True for flag in reachable.values()):
        raise LockInDemotionsError(f"a reachable outcome maps to anything but true: {reachable!r}")
    unreachable = {
        o: _strings(v, f"unreachable_outcomes[{o}]")
        for o, v in _outcome_keys(raw.get("unreachable_outcomes"), "unreachable_outcomes").items()
    }
    demoted = {
        o: _strings(v, f"demoted_by[{o}]")
        for o, v in _outcome_keys(raw.get("demoted_by"), "demoted_by").items()
    }
    raw_tests, raw_reasons = raw.get("demoted_tests"), raw.get("demoted_test_reasons")
    if not isinstance(raw_tests, dict) or not isinstance(raw_reasons, dict):
        raise LockInDemotionsError("the battery tests' demotions or their reasons are not mappings")
    tests = {str(t): _strings(v, f"demoted_tests[{t}]") for t, v in raw_tests.items()}
    test_reasons = {
        str(t): _strings(v, f"demoted_test_reasons[{t}]") for t, v in raw_reasons.items()
    }
    problem = battery_demotions_problem(tests, test_reasons)
    if problem is not None:
        raise LockInDemotionsError(problem)
    return PersistedLockInDemotions(
        lock_in_permitted=permitted,
        reachable_outcomes=dict.fromkeys(sorted(reachable), True),
        unreachable_outcomes=dict(sorted(unreachable.items())),
        demoted_by=dict(sorted(demoted.items())),
        registration_commit=registration,
        lock_record_sha256=sha,
        demoted_tests=dict(sorted(tests.items())),
        demoted_test_reasons=dict(sorted(test_reasons.items())),
    )
