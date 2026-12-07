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

And, since form 3 (2026-12-06), the phases §10 demotes (``demoted_phases``, each with the gate keys
that demote it, and ``demoted_phase_reasons``): Phase 5 by §6.8.1's or §6.8.2's Phase-5 arm, Phase 4
by §6.8.5(a), each "reported descriptively rather than inferentially, in its own tables, with the
failure stated beside it" (§10's first bullet). Form 2 did not carry them, so the composer could not
state a demoted phase without knowing which gate keys demote one, and the drafts listed the phase
among what each was left to complete. The writer reads them from the gate's record itself
(``LockInVerdict.demoted_phases``), so no caller can write a file without them.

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
#: The form's version; a file declaring another is refused. Form 2 added the battery tests, form 3
#: the phases.
LOCK_IN_DEMOTIONS_SCHEMA_VERSION: Final[int] = 3
#: The primary battery tests §10 can demote at lock-in, by section: §7.7's four and §6.9.9.
BATTERY_PRIMARY_TESTS: Final[tuple[str, ...]] = (*SECTIONS.values(), MASK_SECTION)
#: The phases §10 can demote at lock-in: "A row demotes a phase only where the failed control is
#: that phase's own Type-I calibration" (§10's first bullet), and only Phases 4 and 5 have one there.
PHASE_4: Final[str] = "Phase 4"
PHASE_5: Final[str] = "Phase 5"
DEMOTABLE_PHASES: Final[tuple[str, ...]] = (PHASE_4, PHASE_5)
#: The outcomes read through Phase 5, which §10 demotes with Phase 5 where its own Type-I control
#: fails: "§6.8.1 or §6.8.2, Phase-5 arm | demotes 1, 4, 6, 8" (§10's table). The gate's two rows
#: read it (:mod:`gcpsig.controls.runners.aggregator`), and so does the outcome composer for a
#: Phase 5 recorded not run, which §7's outcomes read as §10 reads that demotion (amendment
#: 2026-12-07, second entry). Typed once here, since the composer cannot import the gate.
OUTCOMES_READ_THROUGH_PHASE5: Final[frozenset[int]] = frozenset({1, 4, 6, 8})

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
    demoted_phases, demoted_phase_reasons
        :class:`~gcpsig.controls.runners.aggregator.LockInVerdict`'s: each phase §10 demoted at
        lock-in (:data:`DEMOTABLE_PHASES`), with the gate keys that demote it and one reason a key.
    """

    lock_in_permitted: bool
    reachable_outcomes: Mapping[int, bool]
    unreachable_outcomes: Mapping[int, Sequence[str]]
    demoted_by: Mapping[int, tuple[str, ...]]
    registration_commit: str
    lock_record_sha256: str
    demoted_tests: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_test_reasons: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_phases: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    demoted_phase_reasons: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


class GateRecord(LockInDemotions, Protocol):
    """The lock-in gate's record as the K step writes it: the join's four fields, and the phases.

    :class:`gcpsig.controls.runners.aggregator.LockInVerdict` has them, and so does
    :class:`PersistedLockInDemotions`. The writer reads the phases from the record itself, where it
    is given the battery tests beside it (:func:`lock_in_demotions_document`).
    """

    @property
    def demoted_phases(self) -> Mapping[str, Sequence[str]]:
        """Each phase the gate demoted (:data:`DEMOTABLE_PHASES`), with the gate keys that did."""
        ...

    @property
    def demoted_phase_reasons(self) -> Mapping[str, Sequence[str]]:
        """Each demoted phase's reasons, one a key of :attr:`demoted_phases`, in its order."""
        ...


class LockInRecord(GateRecord, Protocol):
    """The lock-in gate's record as the main-set composer reads it: the four, the phases, the tests.

    The join's four fields, the phases §10 demoted, and the primary battery tests §10 demoted at
    lock-in. :class:`PersistedLockInDemotions`, which the composer's driver reads from this file,
    has them, and so does :class:`gcpsig.controls.runners.aggregator.LockInVerdict`. The outcome
    join reads the four (:class:`~gcpsig.supervised.outcome.LockInDemotions`); the composer reads
    the tests and the phases beside them
    (:func:`gcpsig.supervised.main_set_outcome.lock_in_test_failures`,
    :func:`gcpsig.supervised.main_set_outcome.phase_demotions_report`).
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


def phase_demotions_problem(
    demoted_phases: Mapping[str, Sequence[str]],
    reasons: Mapping[str, Sequence[str]],
    demoted_by: Mapping[int, Sequence[str]],
) -> str | None:
    """Return why the phase demotions are not of this form, or ``None`` if they are.

    The form: the same phases in both, each one §10 can demote (:data:`DEMOTABLE_PHASES`), with at
    least one gate key and one non-empty reason a key; and each key one that demotes an outcome
    too (``demoted_by``), since §10's rows that demote a phase demote their outcomes as well. The
    writer and the reader hold it.
    """
    if set(demoted_phases) != set(reasons):
        return (
            f"the demoted phases {sorted(demoted_phases)} and their reasons {sorted(reasons)} "
            "differ"
        )
    outcome_keys = {key for keys in demoted_by.values() for key in keys}
    for phase, keys in demoted_phases.items():
        if phase not in DEMOTABLE_PHASES:
            return f"{phase!r} is not a phase §10 demotes {DEMOTABLE_PHASES}"
        listed = reasons[phase]
        for values in (keys, listed):
            if isinstance(values, str) or not all(isinstance(v, str) and v for v in values):
                return f"{phase}'s keys or reasons are not a list of strings: {values!r}"
        if not keys or len(keys) != len(listed):
            return f"{phase} has {len(keys)} keys and {len(listed)} reasons, not one reason a key"
        stray = sorted(set(keys) - outcome_keys)
        if stray:
            return f"{phase} is demoted by {stray}, which demote no outcome"
    return None


@dataclass(frozen=True)
class PhaseDemotedRecord:
    """A lock-in record with one more phase demotion applied: :func:`with_phase_demotion`'s.

    The fields are :class:`LockInRecord`'s, so every reader of the gate's record reads it as one.
    """

    lock_in_permitted: bool
    reachable_outcomes: Mapping[int, bool]
    unreachable_outcomes: Mapping[int, Sequence[str]]
    demoted_by: Mapping[int, tuple[str, ...]]
    demoted_tests: Mapping[str, Sequence[str]]
    demoted_test_reasons: Mapping[str, Sequence[str]]
    demoted_phases: Mapping[str, Sequence[str]]
    demoted_phase_reasons: Mapping[str, Sequence[str]]


def with_phase_demotion(
    record: LockInRecord,
    *,
    phase: str,
    key: str,
    reason: str,
    outcomes: frozenset[int],
) -> PhaseDemotedRecord:
    """Return ``record`` with ``phase`` and ``outcomes`` demoted by ``key``, as §10 demotes them.

    §10's first bullet: a row that demotes a phase demotes its outcomes too, each "reported as
    exploratory, naming the failed control", and the phase "is reported descriptively rather than
    inferentially, in its own tables, with the failure stated beside it". The gate writes that as
    an outcome held unreachable with its demoting keys and reasons, and the phase with its keys
    and reasons (:func:`phase_demotions_problem`'s form); this writes the same, so every reader of
    the gate's record reads the demotion as it reads the gate's own and no second routing exists.
    The outcome composer applies it for a Phase 5 recorded not run, which §7's outcomes read "as
    §10 reads a Phase 5 demoted by its own Type-I control" (amendment 2026-12-07, second entry).

    Each outcome held reachable moves to unreachable with ``reason``; one already unreachable keeps
    its reasons and gains ``reason``; each gains ``key`` after the keys already demoting it. The
    phase gains ``key`` and ``reason`` after any it already had. The rest is ``record``'s.

    Raises
    ------
    ValueError
        If ``phase`` is not one §10 demotes, ``key`` or ``reason`` is blank, or an outcome is not
        one of §7.4's.
    """
    if phase not in DEMOTABLE_PHASES:
        raise ValueError(f"{phase!r} is not a phase §10 demotes {DEMOTABLE_PHASES}")
    if not key.strip() or not reason.strip():
        raise ValueError("a demotion names its key and its reason")
    stray = sorted(set(outcomes) - SECTION_7_4_OUTCOMES)
    if stray:
        raise ValueError(f"{stray} are not §7.4 outcomes")
    reachable = {o: flag for o, flag in record.reachable_outcomes.items() if o not in outcomes}
    unreachable = {o: tuple(r) for o, r in record.unreachable_outcomes.items()}
    demoted_by = {o: tuple(keys) for o, keys in record.demoted_by.items()}
    for outcome in sorted(outcomes):
        unreachable[outcome] = (*unreachable.get(outcome, ()), reason)
        demoted_by[outcome] = (*demoted_by.get(outcome, ()), key)
    phases = {p: tuple(keys) for p, keys in record.demoted_phases.items()}
    phase_reasons = {p: tuple(r) for p, r in record.demoted_phase_reasons.items()}
    phases[phase] = (*phases.get(phase, ()), key)
    phase_reasons[phase] = (*phase_reasons.get(phase, ()), reason)
    return PhaseDemotedRecord(
        lock_in_permitted=record.lock_in_permitted,
        reachable_outcomes=reachable,
        unreachable_outcomes=unreachable,
        demoted_by=demoted_by,
        demoted_tests=record.demoted_tests,
        demoted_test_reasons=record.demoted_test_reasons,
        demoted_phases=phases,
        demoted_phase_reasons=phase_reasons,
    )


def lock_in_demotions_document(
    verdict: GateRecord,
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
    passes; ``None`` writes that no test was demoted. The demoted phases are read from ``verdict``
    (:attr:`~gcpsig.controls.runners.aggregator.LockInVerdict.demoted_phases`), so a file is never
    written without the gate's.

    Raises
    ------
    ValueError
        If ``registration`` is not a full commit hash or ``lock_record_sha256`` not a SHA-256; or a
        demoted test is not a primary battery test, or does not carry one non-empty reason a key;
        or the demoted phases are not of their form (:func:`phase_demotions_problem`).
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
    phases = {p: list(keys) for p, keys in verdict.demoted_phases.items()}
    phase_reasons = {p: list(r) for p, r in verdict.demoted_phase_reasons.items()}
    problem = phase_demotions_problem(phases, phase_reasons, verdict.demoted_by)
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
        "demoted_phases": dict(sorted(phases.items())),
        "demoted_phase_reasons": dict(sorted(phase_reasons.items())),
    }


def lock_in_demotions_bytes(
    verdict: GateRecord,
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
    verdict: GateRecord,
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
        fields must be there, each test a primary battery test with one reason a key, and so must
        the phases' two, of their form (:func:`phase_demotions_problem`).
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
    raw_phases, raw_phase_reasons = raw.get("demoted_phases"), raw.get("demoted_phase_reasons")
    if not isinstance(raw_phases, dict) or not isinstance(raw_phase_reasons, dict):
        raise LockInDemotionsError("the phases' demotions or their reasons are not mappings")
    phases = {str(p): _strings(v, f"demoted_phases[{p}]") for p, v in raw_phases.items()}
    phase_reasons = {
        str(p): _strings(v, f"demoted_phase_reasons[{p}]") for p, v in raw_phase_reasons.items()
    }
    problem = phase_demotions_problem(phases, phase_reasons, demoted)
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
        demoted_phases=dict(sorted(phases.items())),
        demoted_phase_reasons=dict(sorted(phase_reasons.items())),
    )
