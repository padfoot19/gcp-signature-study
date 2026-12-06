"""Draft ``docs/amendments.md`` entries for the demotions the lock-in gate made at K.

Why this exists
---------------
§10 records each demotion in the amendment log: "The demotion is recorded in
``docs/amendments.md``" (its first bullet, for a §6.8 control's row of the map). The K step runs the
lock-in gate and writes its demotions to ``lock_in_demotions.json``
(:mod:`gcpsig.supervised.lock_in_demotions`), and nothing turned them into entries
(``s1-calibration-failure-record``). This drafts one entry per failing control, and one per primary
battery test §10 demoted, in the log's house form, into a file of its own. The K step runs it on the
demotions it has just written (``scripts/study1_lock_k.py``), and ``scripts/study1_demotion_drafts.py``
runs it again on another date.

It never writes ``docs/amendments.md``. An entry in the log is committed by the protocol owner after
reading it, so the drafts are a file beside it, and :func:`write_drafts` refuses the log itself.
Each draft carries the fields the log's two gates read (:mod:`gcpsig.audit.amendments`, including
the Lock-in clause's field for an entry after lock, and :mod:`gcpsig.audit.measurement_cascade`),
so a draft that is committed as written passes them; the list headed "To complete before
committing" names what the file cannot know.

What it reads
-------------
The demotions file, through :func:`~gcpsig.supervised.lock_in_demotions.read_lock_in_demotions`
(tied to R and to K's lock record by its bytes), and ``docs/amendments.md`` read-only, for the next
free ordinal on the draft's date. The ordinal is the one free when drafted: it is re-derived when
the entry is committed, since another entry may land on the same date first.

What it does not cover
----------------------
The gate's ``demoted_by`` holds the §6.8 rows of §10's map, and its ``demoted_tests`` the primary
battery tests: §6.9.1-§6.9.4 by §9.4's battery verdict (a power shortfall, and §6.9.3's κ below 0.6
after its one recode), §6.9.9 by its validation (form 2 of the file, 2026-12-06). Its
``demoted_phases`` holds the phases a failing row demotes as well as its outcomes (§10: the Phase-5
arms of §6.8.1 and §6.8.2 demote Phase 5, §6.8.5(a) Phase 4; form 3, 2026-12-06), so each control's
draft states the phase it demotes, or that it demotes none. Until form 3 the file did not say, and
each outcome draft listed the phase among what was left to complete. A calibration failure no §10
bullet provides for is refused at the gate, not drafted.

References
----------
- ``docs/pre_registration.md`` §10 (each demoting row, and its last bullet), §13 (the log's status
  field), the Lock-in clause (an entry after lock describes what the unamended protocol would have
  produced).
- The registry entry ``s1-calibration-failure-record``.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from gcpsig.alternatives.attribution import MASK_SECTION
from gcpsig.audit.amendments import AMENDMENTS_PATH
from gcpsig.supervised.lock_in_demotions import (
    BATTERY_PRIMARY_TESTS,
    DEMOTABLE_PHASES,
    PHASE_4,
    PersistedLockInDemotions,
    read_lock_in_demotions,
)

#: What one draft entry records; DECIDED 2026-12-05 by the owner, as recommended
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 3). §10 says each demotion "is recorded" and its map
#: is keyed by the failing control, so one entry per failing control, naming every outcome it
#: demotes, is built. The other reading, one entry per demoted outcome, would record a control
#: failing under several outcomes several times. Any other value is refused. A demoted battery test
#: is its own failing calibration (§9.4 calibrates each test's power, and §6.9.3's κ, on its own),
#: so it is one entry too.
DRAFT_UNIT: Final[str] = "failing_control"

#: The log's heading ordinals: the first entry of a date carries none.
_ORDINALS: Final[tuple[str, ...]] = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
    "seventeenth",
    "eighteenth",
    "nineteenth",
    "twentieth",
)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class FailedControl:
    """One failing control as the gate recorded it, and the outcomes it demoted."""

    #: The gate's key for the failing row of §10's map.
    key: str
    #: The gate's reason for the failure, as it wrote it.
    reason: str
    #: The §7.4 outcomes it demoted, ascending.
    outcomes: tuple[int, ...]
    #: The phases it demoted as well (``"Phase 4"``, ``"Phase 5"``): §10's rows for a phase's own
    #: Type-I calibration demote the phase; every other row demotes none.
    phases: tuple[str, ...] = ()


@dataclass(frozen=True)
class DemotedTest:
    """One primary battery test the gate demoted, its gate keys and its reasons, one a key."""

    #: The test's section, §6.9.1-§6.9.4 or §6.9.9.
    section: str
    keys: tuple[str, ...]
    reasons: tuple[str, ...]


def demoted_tests(demotions: PersistedLockInDemotions) -> tuple[DemotedTest, ...]:
    """Return each primary battery test the gate demoted, in section order.

    Raises
    ------
    ValueError
        If the gate did not permit lock-in, or :data:`DRAFT_UNIT` is not ``"failing_control"``.
    """
    if DRAFT_UNIT != "failing_control":
        raise ValueError(f"drafts are one entry per failing control, not per {DRAFT_UNIT!r}")
    if demotions.lock_in_permitted is not True:
        raise ValueError(
            "the gate refused lock-in: nothing is demoted, and the refusal is resolved by amendment"
        )
    return tuple(
        DemotedTest(
            section=test,
            keys=tuple(demotions.demoted_tests[test]),
            reasons=tuple(demotions.demoted_test_reasons[test]),
        )
        for test in BATTERY_PRIMARY_TESTS
        if test in demotions.demoted_tests
    )


def failed_controls(demotions: PersistedLockInDemotions) -> tuple[FailedControl, ...]:
    """Return each failing control, its reason and the outcomes it demoted, in the gate's order.

    The gate lists an outcome's reasons with one per failing key last, in the order of its keys
    (``aggregator._evaluate_outcome_reachability``), so a key's reason is read from each outcome it
    demotes, and must be the same on every one. The phases a key demotes are read from the file's
    ``demoted_phases``, and the reason the gate gives there must be the same as well.

    Raises
    ------
    ValueError
        If the gate did not permit lock-in (no demotion is recorded then: lock-in is refused), an
        outcome lists fewer reasons than it has failing keys, a key's reason differs between the
        outcomes and phases it demotes, a phase is demoted by a key that demotes no outcome, or
        :data:`DRAFT_UNIT` is not ``"failing_control"``.
    """
    if DRAFT_UNIT != "failing_control":
        raise ValueError(f"drafts are one entry per failing control, not per {DRAFT_UNIT!r}")
    if demotions.lock_in_permitted is not True:
        raise ValueError(
            "the gate refused lock-in: nothing is demoted, and the refusal is resolved by amendment"
        )
    reasons: dict[str, str] = {}
    outcomes: dict[str, list[int]] = {}
    for outcome in sorted(demotions.demoted_by):
        keys = demotions.demoted_by[outcome]
        listed = list(demotions.unreachable_outcomes.get(outcome, ()))
        # An outcome listing fewer reasons than keys leaves the tail short, and the strict zip
        # refuses it (ValueError): there is no reason to read for some key.
        tail = listed[max(len(listed) - len(keys), 0) :]
        for key, reason in zip(keys, tail, strict=True):
            if reasons.setdefault(key, reason) != reason:
                raise ValueError(f"{key!r} carries two reasons in the gate's file")
            outcomes.setdefault(key, []).append(outcome)
    phases: dict[str, list[str]] = {}
    for phase in DEMOTABLE_PHASES:
        keys = demotions.demoted_phases.get(phase, ())
        reasons_of = demotions.demoted_phase_reasons.get(phase, ())
        for key, reason in zip(keys, reasons_of, strict=True):
            if key not in reasons:
                raise ValueError(f"{phase} is demoted by {key!r}, which demotes no outcome")
            if reasons[key] != reason:
                raise ValueError(f"{key!r} carries two reasons in the gate's file")
            phases.setdefault(key, []).append(phase)
    return tuple(
        FailedControl(
            key=key,
            reason=reasons[key],
            outcomes=tuple(sorted(outcomes[key])),
            phases=tuple(phases.get(key, ())),
        )
        for key in reasons
    )


def next_ordinal(date: str, amendments: Path = AMENDMENTS_PATH) -> int:
    """Return the next free ordinal for an entry dated ``date``: one past the highest used.

    A date's first entry is ``## <date> — …``, and its next ``## <date> (second entry) — …``. The
    highest is read, not the count, so an entry moved or removed leaves no ordinal used twice.

    Raises
    ------
    ValueError
        If ``date`` is not ``YYYY-MM-DD``, or an entry of that date carries an ordinal this module
        does not know.
    """
    if not _DATE.fullmatch(date):
        raise ValueError(f"{date!r} is not a YYYY-MM-DD date")
    highest = 0
    pattern = re.compile(rf"(?m)^## {re.escape(date)}(?: \((?P<word>[a-z]+) entry\))?\s")
    for match in pattern.finditer(Path(amendments).read_text(encoding="utf-8")):
        word = match.group("word")
        if word is None:
            highest = max(highest, 1)
        elif word in _ORDINALS:
            highest = max(highest, _ORDINALS.index(word) + 1)
        else:
            raise ValueError(f"an entry of {date} carries the ordinal {word!r}")
    return highest + 1


def _heading(date: str, ordinal: int) -> str:
    if not 1 <= ordinal <= len(_ORDINALS):
        raise ValueError(f"no ordinal word for entry {ordinal} of {date}")
    return f"## {date}" if ordinal == 1 else f"## {date} ({_ORDINALS[ordinal - 1]} entry)"


def _outcome_list(outcomes: tuple[int, ...]) -> str:
    words = [str(o) for o in outcomes]
    if len(words) == 1:
        return f"Outcome {words[0]}"
    return "Outcomes " + ", ".join(words[:-1]) + " and " + words[-1]


def _phase_consequence(failed: FailedControl) -> str:
    """Return what §10 does to the phase ``failed`` demotes, or that it demotes none."""
    if not failed.phases:
        return (
            "none. §10 demotes a phase only where the failed control is that phase's own Type-I "
            "calibration (the Phase-5 arms of §6.8.1 and §6.8.2, and §6.8.5(a)), and this one is "
            "not: its row demotes only its outcomes."
        )
    named = " and ".join(failed.phases)
    text = (
        f"{named}, to exploratory supplementary analysis: the failed control is its own Type-I "
        "calibration, so it is reported descriptively rather than inferentially, in its own "
        "tables, with the failure stated beside it, and its tests are not ledger entries, per "
        "§10's first bullet."
    )
    if PHASE_4 in failed.phases:
        text += (
            " Phase 4's p-values are reported with an explicit calibration caveat and are "
            "descriptive only, Outcome 5 is reported descriptively, and lock-in proceeds for "
            "Phases 3 and 5, per §10's bullet on Phase 4's null."
        )
    return text


def draft_entry(
    failed: FailedControl,
    *,
    date: str,
    ordinal: int,
    registration: str,
    lock_record_sha256: str,
    demotions_sha256: str,
) -> str:
    """Return one draft entry, in the log's house form, for one failing control."""
    reason = " ".join(failed.reason.split())
    demoted = _outcome_list(failed.outcomes)
    phase = (
        ""
        if not failed.phases
        else f", and {' and '.join(failed.phases)} {'is' if len(failed.phases) == 1 else 'are'} "
        "demoted"
    )
    return f"""{_heading(date, ordinal)} — §10: `{failed.key}` failed at lock-in, and {demoted} \
leave the confirmatory set{phase}

**Status of analysis at time of amendment:** lock-in, before any main-set analysis. The lock-in \
gate ran at K on the verdict files the calibration lock record pins (lock record sha256 \
`{lock_record_sha256}`), tied to the registration commit R `{registration}`, and permitted lock-in \
with this demotion.
- **Found by:** the lock-in gate (`aggregate_verdicts`), as the K step recorded it in \
`lock_in_demotions.json` (sha256 `{demotions_sha256}`); drafted from that file by \
`gcpsig.supervised.demotion_drafts`.
- **Decided:** by §10's map as registered. This entry records the demotion, as §10 requires of \
each demoting row.

**Sections affected:**
- `pre_registration.md` §10: its map is applied as written, and no text of it changes.
- **No cascade into `proposal_v2.tex`:** the registered map is applied and no protocol text changes.
- `proposal_study2.tex` is not affected; this is Study 1.

**What the unamended protocol would have produced:** the same demotion: the map is the registered \
protocol, and this entry changes nothing in it.

**The demotion.**
- **Failing control:** `{failed.key}`.
- **The gate's reason:** {reason}
- **Demoted:** {demoted}. Each leaves the confirmatory set; one whose other conditions the data \
meet is reported as exploratory, naming this control, not in a modified confirmatory form, and is \
an entry of the multiple-comparison ledger (§12.1), per §10's first bullet.
- **Phase demoted:** {_phase_consequence(failed)}

**To complete before committing** (the draft cannot know these):
- the ordinal, re-derived from `docs/amendments.md` at the commit that adds this entry;
- any dated diagnostics entry recording the failing verdict, cited in the next field with its \
disposition.

**Measurements affected:** none. A demotion changes no construction, so no recorded measurement \
reads differently under it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Drafted on {date} from the K \
step's record, for the protocol owner to read before it is committed.
"""


def draft_test_entry(
    test: DemotedTest,
    *,
    date: str,
    ordinal: int,
    registration: str,
    lock_record_sha256: str,
    demotions_sha256: str,
) -> str:
    """Return one draft entry, in the log's house form, for one demoted primary battery test."""
    keys = ", ".join(f"`{key}`" for key in test.keys)
    reasons = "; ".join(" ".join(reason.split()) for reason in test.reasons)
    consequence = (
        "It is reported descriptively and excluded from §7.7's attribution rules, and any §7.7 "
        "signature requiring it is modified, per §10's bullet; rule 4 leaves it out and names it "
        "beside a retained outcome."
    )
    if test.section == MASK_SECTION:
        consequence += (
            " A base Outcome 8 engages §6.9.9 alone, so with it left out no test is engaged: rule "
            "4 reports the result under §7.5 with the caveat that the battery could not have "
            "attributed it."
        )
    return f"""{_heading(date, ordinal)} — §10: {test.section} is demoted to exploratory at lock-in

**Status of analysis at time of amendment:** lock-in, before any main-set analysis. The lock-in \
gate ran at K on the verdict files the calibration lock record pins (lock record sha256 \
`{lock_record_sha256}`), tied to the registration commit R `{registration}`, and permitted lock-in \
with this demotion.
- **Found by:** the lock-in gate (`aggregate_verdicts`), as the K step recorded it in \
`lock_in_demotions.json` (sha256 `{demotions_sha256}`); drafted from that file by \
`gcpsig.supervised.demotion_drafts`.
- **Decided:** by §10's bullets for the primary battery as registered (a test below its §9.4 power \
target; §6.9.3 with κ below 0.6 after its one recode). This entry records the demotion, as each \
requires.

**Sections affected:**
- `pre_registration.md` §10 and §7.7: §10 is applied as written and §7.7's rules run without the \
test, as §10 provides; no text of either changes.
- **No cascade into `proposal_v2.tex`:** the registered map is applied and no protocol text changes.
- `proposal_study2.tex` is not affected; this is Study 1.

**What the unamended protocol would have produced:** the same demotion: the map is the registered \
protocol, and this entry changes nothing in it.

**The demotion.**
- **Demoted test:** {test.section}, by the gate's key {keys}.
- **The gate's reason:** {reasons}
- **What it means:** {consequence}

**To complete before committing** (the draft cannot know these):
- the ordinal, re-derived from `docs/amendments.md` at the commit that adds this entry;
- any dated diagnostics entry recording the failing verdict, cited in the next field with its \
disposition.

**Measurements affected:** none. A demotion changes no construction, so no recorded measurement \
reads differently under it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Drafted on {date} from the K \
step's record, for the protocol owner to read before it is committed.
"""


def draft_entries(
    demotions_path: Path,
    *,
    registration: str,
    lock_record: Path,
    date: str,
    amendments: Path = AMENDMENTS_PATH,
) -> str:
    """Return the drafts file's text: a preamble, one entry per failing control, then one per test.

    The outcome drafts come first, in the gate's order, then the demoted primary battery tests in
    section order, the ordinals running on from the first free one on ``date``.

    Raises
    ------
    LockInDemotionsError
        If ``registration`` is not a full commit hash, or the demotions file is not the K step's
        for it and ``lock_record``
        (:func:`~gcpsig.supervised.lock_in_demotions.read_lock_in_demotions`).
    ValueError
        As :func:`failed_controls` and :func:`next_ordinal`.
    """
    demotions = read_lock_in_demotions(
        Path(demotions_path), registration=registration, lock_record=Path(lock_record)
    )
    failed = failed_controls(demotions)
    tests = demoted_tests(demotions)
    first = next_ordinal(date, amendments)
    lock_record_sha256 = hashlib.sha256(Path(lock_record).read_bytes()).hexdigest()
    demotions_sha256 = hashlib.sha256(Path(demotions_path).read_bytes()).hexdigest()
    preamble = (
        "# Draft amendment entries: the lock-in gate's demotions\n\n"
        f"Drafted from `{Path(demotions_path).name}` (sha256 `{demotions_sha256}`) for R "
        f"`{registration}`. Not part of `docs/amendments.md`: each entry is read, completed and "
        "committed there by the protocol owner, its ordinal re-derived at that commit.\n"
    )
    if not failed and not tests:
        return (
            preamble
            + "\nThe gate demoted no outcome and no battery test, so there is nothing to record.\n"
        )
    tie = {
        "date": date,
        "registration": registration,
        "lock_record_sha256": lock_record_sha256,
        "demotions_sha256": demotions_sha256,
    }
    entries = [
        draft_entry(control, ordinal=first + index, **tie) for index, control in enumerate(failed)
    ]
    entries += [
        draft_test_entry(test, ordinal=first + len(failed) + index, **tie)
        for index, test in enumerate(tests)
    ]
    return preamble + "\n" + "\n".join(entries)


def write_drafts(text: str, out: Path, *, amendments: Path = AMENDMENTS_PATH) -> None:
    """Write the drafts to ``out``, a new file that is not the amendment log.

    Raises
    ------
    ValueError
        If ``out`` is the amendment log, by its resolved path.
    FileExistsError
        If ``out`` exists.
    """
    if Path(out).resolve() == Path(amendments).resolve():
        raise ValueError("the drafts are not written into the amendment log; name another file")
    with Path(out).open("x", encoding="utf-8") as handle:
        handle.write(text)


__all__ = [
    "DRAFT_UNIT",
    "DemotedTest",
    "FailedControl",
    "demoted_tests",
    "draft_entries",
    "draft_entry",
    "draft_test_entry",
    "failed_controls",
    "next_ordinal",
    "write_drafts",
]
