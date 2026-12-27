"""End the Phase-1 hold with the failure of §11's check 2 disclosed.

§11 (amendment 2026-12-27, second entry): check 2 failed on 2026-12-26, two of the three tests that
were to explain it were not met, and the study goes on with the failure disclosed. The hold on
Phases 3 to 5 ends on three conditions, whether or not check 2 passes its band:

1. **every value of the main set is the files'**: a second program, which is no part of this
   pipeline, finds in the fetched files the same eggs with the same values at the same seconds as
   each cleaned archive holds, on every day but those §4.1 leaves out;
2. **check 1 passes**;
3. **check 2 gives what it gave**: the same events, each with the Z of the diagnosis's record to
   within :data:`Z_TOLERANCE`.

:func:`release_result` reads the second program's two comparisons, the diagnosis's record and the
two cleanings, holds them to the conditions, and gives the release ``scripts/
study1_failure_disclosed_release.py`` writes beside the Phase-1 verdict (:data:`RELEASE_FILE`).
:func:`require_disclosed_release` is the hold: it takes the place of
:func:`gcpsig.acquisition.phase1_run.require_reproduced` for every real step after check 2, reads
the release beside the verdict it is given, and judges both again (:func:`release_failures`).

**The registered hold no longer releases anything.** A verdict that reads ``reproduced`` without a
release is refused too: §11 has the hold stay unless all three conditions are met, and a pass of the
band alone is none of them.

**Two registered modules are not edited,** because lock-in verdicts rest on them:
:mod:`gcpsig.acquisition.phase1_run`, whose day-of-year step calls the hold, and
:mod:`gcpsig.controls.phase4_run`, whose fit does. Both look the hold up in ``phase1_run`` when they
call it, so their drivers run them inside :func:`released_with_the_failure_disclosed`, which stands
:func:`require_disclosed_release` in its place.

**What a report says.** :func:`statement` gives §11's sentences with their figures, from the verdict
and the release. What the hold returns carries it, so every record of a released run does.

References
----------
- ``docs/pre_registration.md`` §11, §7.4 (Outcome 2) and the Lock-in clause ("The code that ends the
  hold with the failure disclosed"); ``docs/amendments.md`` 2026-12-27, second entry.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import re
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

from gcpsig.acquisition import phase1_run
from gcpsig.acquisition.phase1_run import (
    CLEAN_ARMS,
    CLEAN_RECORD,
    RELEASED_CLEANING_KEYS,
    Phase1HoldError,
    phase1_verdict_failures,
    read_phase1_verdict,
)
from gcpsig.acquisition.rotten_list import SOURCE_PATH
from gcpsig.config import MAIN_SET
from gcpsig.controls.runners._verdict import read_verdict_envelope
from gcpsig.many_core import bound

#: The release's control id, so that no other verdict reads as one.
CONTROL_ID: Final[str] = "phase1_failure_disclosed_release"
#: The release, in the directory of the Phase-1 verdict it releases on.
RELEASE_FILE: Final[str] = f"{CONTROL_ID}.json"
#: The diagnosis's record, by the sha256 the Lock-in clause gives: "from no other".
DIAGNOSIS_RECORD_SHA256: Final[str] = (
    "46ffff9fe4107b1414c74a1da1f133b03c9d88db7b4f5939698ca723908b0e82"
)
#: §11: check 2 gives each event the record's Z "to within 10⁻⁶".
Z_TOLERANCE: Final[float] = 1e-6
#: The archives the second program compares: the primary analysis's and §8's error-list arm's.
ARMS: Final[tuple[str, ...]] = ("primary", "error_list")
#: The name the second program's comparison gives itself.
COMPARISON: Final[str] = "whole_archive"

#: A file's SHA-256, as every record here writes one.
_SHA256_HEX: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{64}")
#: A commit named in full: the program that made a comparison must be one commit and no other.
_COMMIT_HEX: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{40}")
#: The numbers of values a compared day gives: the archive's, the second program's and the equal.
_COUNTS: Final[tuple[str, ...]] = ("archive", "second", "equal")
#: The numbers that must be zero: values in one of the two only, values that differ, and values a
#: file gives twice.
_DIFFERENCES: Final[tuple[str, ...]] = ("only_archive", "only_second", "differ", "twice")


@dataclass(frozen=True)
class ReleaseResult:
    """What the release holds, in plain JSON types."""

    #: The Phase-1 verdict it releases on, by the sha256 of its bytes.
    phase1_verdict_sha256: str
    #: Condition 1, by arm: the comparison and its program's commit, the cleaning compared, and the
    #: days and values that were (:func:`_archive_summary`).
    archives: dict[str, dict[str, Any]]
    #: Condition 3's other side, the diagnosis's record, by its sha256.
    diagnosis_record_sha256: str
    #: That record's events by registry number: each Z and the period it is counted in.
    events: dict[str, dict[str, Any]]
    #: Whether each of the diagnosis's three tests was met, by its number.
    tests_met: dict[str, bool]
    #: :func:`statement`'s, for a reader of this file alone; :func:`release_failures` holds it to
    #: the figures beside it.
    failure_disclosed: dict[str, Any]


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json_object(path: Path) -> dict[str, Any]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path} is not a JSON object")
    return doc


def _main_set_days() -> list[date]:
    first, last = MAIN_SET
    return [first + timedelta(days=k) for k in range((last - first).days + 1)]


def _main_set_years() -> list[str]:
    return [f"{year}.parquet" for year in range(MAIN_SET[0].year, MAIN_SET[1].year + 1)]


def _whole(value: object) -> bool:
    return type(value) is int and value >= 0


# ------------------------------------------------------------------------------------ condition 1


def _day_failures(day: str, got: object, *, held: bool, file_sha256: object) -> list[str]:
    """Why ``day`` was not found the same: ``got`` is the second program's row for it."""
    if not isinstance(got, dict) or not _whole(got.get("archive")):
        return [f"{day}: it was not compared: {got!r:.80}"]
    if not held:
        if got["archive"] or got.get("held") is not False:
            return [f"{day}: §4.1 leaves it out, and the archive holds {got['archive']} values"]
        return []
    if got.get("held") is not True or "not_read" in got:
        return [f"{day}: the second program did not read its file: {got.get('not_read')!r}"]
    if not all(_whole(got.get(key)) for key in (*_COUNTS, *_DIFFERENCES)):
        return [f"{day}: its numbers of values are not whole numbers"]
    failures = [f"{day}: {got[key]} values {key}" for key in _DIFFERENCES if got[key]]
    if not got["archive"] == got["second"] == got["equal"]:
        failures.append(f"{day}: {got['equal']} of {got['archive']} and {got['second']} are equal")
    if not got["archive"]:
        failures.append(f"{day}: §4.1 does not leave it out, and the archive holds no value")
    if not isinstance(file_sha256, str) or got.get("file_sha256") != file_sha256:
        failures.append(f"{day}: the file read is not the one the archive was cleaned from")
    return failures


def comparison_failures(
    comparison: Mapping[str, Any], clean_record: Mapping[str, Any], *, arm: str
) -> list[str]:
    """Return each way ``comparison`` does not show condition 1 for ``arm``'s cleaned archive.

    ``comparison`` is the second program's, and ``clean_record`` the cleaning record of the archive
    the steps will read. The comparison counts for that archive if the yearly files it read are the
    record's, by sha256; so an archive cleaned again at another commit needs no second comparison
    where its files are the same. Every day of the main set must be there, a day §4.1's record of
    the days not held lists must have no value in the archive, and every other must have the same
    values on both sides, at least one, from the file the archive was cleaned from. The error list
    must be GCP's as pinned, with the arm's own list beside it for the arm.
    """
    failures: list[str] = []
    if comparison.get("program") != COMPARISON or comparison.get("arm") != arm:
        return [
            f"it is the comparison {comparison.get('program')!r} of the arm "
            f"{comparison.get('arm')!r}, not {COMPARISON!r} of {arm!r}"
        ]
    if not _COMMIT_HEX.fullmatch(str(comparison.get("program_commit"))):
        failures.append("it does not name its program's commit")
    if clean_record.get("arm") != arm:
        failures.append(f"the cleaning is of the arm {clean_record.get('arm')!r}")
    if comparison.get("error_list_sha256") != _sha256(SOURCE_PATH):
        failures.append("its error list is not GCP's as pinned")
    more = None if arm == "primary" else _sha256(CLEAN_ARMS[arm])
    if comparison.get("more_sha256") != more:
        failures.append("the exclusions it took out beside GCP's list are not the arm's")
    read, cleaned = comparison.get("parquet_sha256"), clean_record.get("parquet_sha256")
    for name in _main_set_years():
        theirs = read.get(name) if isinstance(read, dict) else None
        ours = cleaned.get(name) if isinstance(cleaned, dict) else None
        if not isinstance(ours, str) or theirs != ours:
            failures.append(f"the {name} it read is not the cleaned archive's")
    days, files = comparison.get("days"), clean_record.get("raw_sha256")
    if not isinstance(days, dict) or not isinstance(files, dict):
        return [*failures, "it gives no days, or the cleaning names no files"]
    span = [day.isoformat() for day in _main_set_days()]
    if set(days) != set(span):
        failures.append(f"it gives {len(days)} days, and the main set has {len(span)}")
    left_out = {day.isoformat() for day in phase1_run.read_days_not_held().days}
    for day in span:
        failures.extend(
            _day_failures(day, days.get(day), held=day not in left_out, file_sha256=files.get(day))
        )
    return failures


def _archive_summary(
    comparison: Mapping[str, Any], *, comparison_sha256: str, clean_record_sha256: str
) -> dict[str, Any]:
    days = comparison["days"].values()
    return {
        "comparison_sha256": comparison_sha256,
        "program_commit": comparison["program_commit"],
        "clean_record_sha256": clean_record_sha256,
        "days_compared": sum(row["held"] for row in days),
        "days_left_out": sum(not row["held"] for row in days),
        "values": sum(row["archive"] for row in days),
        "values_equal": sum(row.get("equal", 0) for row in days),
    }


def _summary_failures(arm: str, summary: object, named: object) -> list[str]:
    """Why the release's ``summary`` of ``arm`` does not hold; ``named`` is the verdict's cleaning."""
    if not isinstance(summary, dict):
        return [f"it does not say that the {arm} archive was compared"]
    failures = []
    if not isinstance(named, str) or not _SHA256_HEX.fullmatch(named):
        failures.append(f"the Phase-1 verdict names no {arm} cleaning: {named!r}")
    elif summary.get("clean_record_sha256") != named:
        failures.append(f"the {arm} cleaning compared is not the one the Phase-1 verdict names")
    span = {day.isoformat() for day in _main_set_days()}
    left_out = len(span & {day.isoformat() for day in phase1_run.read_days_not_held().days})
    if (summary.get("days_compared"), summary.get("days_left_out")) != (
        len(span) - left_out,
        left_out,
    ):
        failures.append(f"the {arm} archive's days compared and left out are not the main set's")
    values = summary.get("values")
    if not _whole(values) or not values or summary.get("values_equal") != values:
        failures.append(f"not every value of the {arm} archive was found in the files")
    if not _COMMIT_HEX.fullmatch(str(summary.get("program_commit"))) or not _SHA256_HEX.fullmatch(
        str(summary.get("comparison_sha256"))
    ):
        failures.append(f"it does not name the {arm} archive's comparison")
    return failures


# ------------------------------------------------------------------------------- conditions 2 and 3


def _compared(envelope: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    rows = envelope["result"]["reproduction"]["pipeline"]["compared"]
    return list(rows)


def _finite(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)  # type: ignore[arg-type]


def event_failures(envelope: Mapping[str, Any], events: object) -> list[str]:
    """Return each way check 2 does not give what it gave: ``events`` are the record's.

    A row without GCP's value, or an event without the period it is counted in, is a failure too:
    :func:`statement` reads both.
    """
    rows = {str(row["event_id"]): row for row in _compared(envelope)}
    if not isinstance(events, dict) or not events or set(rows) != set(events):
        n = len(events) if isinstance(events, dict) else 0
        return [f"check 2 compares {len(rows)} events, which are not the record's {n}"]
    failures = []
    for number, row in rows.items():
        event, z = events[number], row.get("pipeline_z")
        if not isinstance(event, dict) or not isinstance(event.get("period"), str):
            failures.append(f"the record's event {number} has no period")
            continue
        if not _finite(row.get("published_z")):
            failures.append(f"check 2 gives event {number} no value of GCP's")
        was = event.get("z")
        if not _finite(z) or not _finite(was) or not abs(z - was) <= Z_TOLERANCE:  # type: ignore[operator]
            failures.append(f"check 2 gives event {number} the Z {z!r}, and gave {was!r}")
    return failures


# ----------------------------------------------------------------------------------- what is said


def statement(
    envelope: Mapping[str, Any], events: Mapping[str, Any], tests_met: Mapping[str, bool]
) -> dict[str, Any]:
    """Return what every report says of the failure (§11), its figures and its sentences.

    The composites and the band are the verdict's. A period's part of the gap is the sum over its
    events of the pipeline's Z less GCP's, divided by the root of the number of events, so the parts
    add up to the composites' difference.
    """
    pipeline = envelope["result"]["reproduction"]["pipeline"]
    rows = _compared(envelope)
    root = math.sqrt(len(rows))
    parts: dict[str, float] = {}
    for period in sorted({str(event["period"]) for event in events.values()}):
        parts[period] = (
            math.fsum(
                row["pipeline_z"] - row["published_z"]
                for row in rows
                if events[str(row["event_id"])]["period"] == period
            )
            / root
        )
    ours, theirs = pipeline["pipeline_composite"], pipeline["published_composite"]
    missed = [number for number, met in sorted(tests_met.items()) if not met]
    met = [number for number, met in sorted(tests_met.items()) if met]
    return {
        "check_2": {
            "failed_on": "2026-12-26",
            "events": len(rows),
            "pipeline_composite": ours,
            "published_composite": theirs,
            "difference": ours - theirs,
            "band": pipeline["band"],
            "period_parts": parts,
        },
        "tests_met": dict(sorted(tests_met.items())),
        "abstract": (
            "The check of our reproduction against GCP's published result failed: "
            f"{ours:.3f} against {theirs:.3f} over the same {len(rows)} events, with a limit of "
            f"{pipeline['band']}."
        ),
        "says": [
            f"§11's check 2 failed its band on 2026-12-26: the pipeline's composite is {ours:.3f} "
            f"and that of GCP's published values {theirs:.3f}, over the same {len(rows)} events, "
            f"with a limit of {pipeline['band']}.",
            f"Of the difference of {ours - theirs:+.3f}, each period makes: "
            + ", ".join(f"{period} {part:+.3f}" for period, part in parts.items())
            + ".",
            "The three tests that were to explain the failure were written after it. Met: "
            f"{', '.join(met) or 'none'}. Not met: {', '.join(missed) or 'none'}.",
            "No fault of the pipeline's was found, and the cause of the failure is not known.",
            "The decision to go on was made on 2026-12-27, after both failures and before any "
            "result of Phases 3 to 5.",
            "The results are of the archive as GCP served it in December 2026, cleaned by its error "
            "list. They are not said to be of the data behind GCP's published values.",
        ],
    }


# ------------------------------------------------------------------------------------ the release


def _verdict_failures(envelope: Mapping[str, Any], *, git_head: str) -> list[str]:
    """Why ``envelope`` is not a Phase-1 verdict of the main set at ``git_head`` whose check 1 passes.

    Condition 2, and what the registered hold asks of a verdict beside its reading ``reproduced``
    (:func:`gcpsig.acquisition.phase1_run.phase1_hold_failures`).
    """
    failures = phase1_verdict_failures(envelope)
    if failures:
        return [f"it is not a Phase-1 verdict: {failure}" for failure in failures]
    reading = read_phase1_verdict(envelope)
    if not reading.published_record_passed:
        failures.append("check 1 does not pass")
    if reading.pipeline_passed is None:
        failures.append("check 2 was not run")
    if envelope.get("git_commit") != git_head:
        failures.append(
            f"it was written at {envelope.get('git_commit')!r}, not at this run's commit "
            f"{git_head!r}"
        )
    first, last = MAIN_SET
    if reading.first_day > first or reading.last_day < last:
        failures.append(
            f"its archive spans {reading.first_day} to {reading.last_day}, which does not cover "
            f"the main set, {first} to {last}"
        )
    return failures


def release_failures(
    release: Mapping[str, Any],
    envelope: Mapping[str, Any],
    *,
    phase1_verdict_sha256: str,
    git_head: str,
) -> list[str]:
    """Return each reason the hold does not end at ``git_head``; empty if it does.

    ``envelope`` is the Phase-1 verdict, ``phase1_verdict_sha256`` its bytes', and ``release`` the
    release beside it. The verdict is judged first (:func:`_verdict_failures`); then the release must
    be one, written at the same commit on that verdict, from the diagnosis's record and no other,
    and each condition is read again from the figures the two files hold.
    """
    failures = [f"the Phase-1 verdict: {f}" for f in _verdict_failures(envelope, git_head=git_head)]
    if failures:
        return failures
    if release.get("control_id") != CONTROL_ID:
        return [f"the release's control id is {release.get('control_id')!r}, not {CONTROL_ID!r}"]
    if release.get("git_commit") != git_head:
        failures.append(f"the release was written at {release.get('git_commit')!r}")
    result = release.get("result")
    if not isinstance(result, dict):
        return [*failures, "the release has no result"]
    if result.get("phase1_verdict_sha256") != phase1_verdict_sha256:
        failures.append("the release is not on this Phase-1 verdict")
    if result.get("diagnosis_record_sha256") != DIAGNOSIS_RECORD_SHA256:
        failures.append("the release does not rest on the diagnosis's record")
    inputs, archives = envelope["result"]["inputs"], result.get("archives")
    for arm in ARMS:
        failures.extend(
            _summary_failures(
                arm,
                archives.get(arm) if isinstance(archives, dict) else None,
                inputs.get(RELEASED_CLEANING_KEYS[arm]),
            )
        )
    events, tests = result.get("events"), result.get("tests_met")
    moved = event_failures(envelope, events)
    failures.extend(moved)
    if (
        not isinstance(tests, dict)
        or set(tests) != {"1", "2", "3"}
        or not all(type(met) is bool for met in tests.values())
    ):
        return [*failures, "the release does not say which of the three tests were met"]
    if not moved:
        assert isinstance(events, dict)  # event_failures refuses any other
        if result.get("failure_disclosed") != statement(envelope, events, tests):
            failures.append("what the release says of the failure is not what its figures give")
    return failures


def release_result(
    phase1_verdict: Path,
    diagnosis_record: Path,
    comparisons: Mapping[str, Path],
    archives: Mapping[str, Path],
    *,
    git_head: str,
) -> ReleaseResult:
    """Hold the evidence to §11's three conditions and return the release.

    ``comparisons`` and ``archives`` give, for each of :data:`ARMS`, the second program's comparison
    and the cleaned archive the steps will read, whose record is read and whose yearly files are
    not: every step holds them to that record before it reads
    (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`).

    Raises
    ------
    Phase1HoldError
        If a condition is not met, or a file is not what it is given as, with every reason.
    OSError, ValueError
        If a file cannot be read.
    """
    if set(comparisons) != set(ARMS) or set(archives) != set(ARMS):
        raise ValueError(f"one comparison and one archive for each of {ARMS}")
    record_sha256 = _sha256(diagnosis_record)
    if record_sha256 != DIAGNOSIS_RECORD_SHA256:
        raise Phase1HoldError(
            f"the Phase-1 hold: {diagnosis_record} is not the diagnosis's record: its sha256 is "
            f"{record_sha256}"
        )
    record = _json_object(diagnosis_record)
    envelope = read_verdict_envelope(Path(phase1_verdict))
    failures = [f"the Phase-1 verdict: {f}" for f in _verdict_failures(envelope, git_head=git_head)]
    if record.get("to_look_at_as_a_fault") != []:
        failures.append("the diagnosis's record names a fault to look at")
    summaries: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        cleaning = Path(archives[arm]) / CLEAN_RECORD
        comparison = _json_object(comparisons[arm])
        broken = comparison_failures(comparison, _json_object(cleaning), arm=arm)
        failures.extend(f"the {arm} archive's comparison: {f}" for f in broken)
        if not broken:
            summaries[arm] = _archive_summary(
                comparison,
                comparison_sha256=_sha256(comparisons[arm]),
                clean_record_sha256=_sha256(cleaning),
            )
    events = {
        str(number): {"z": event["z"], "period": event["period"]}
        for number, event in record["events"].items()
    }
    tests = {number: bool(record[f"test_{number}"]["met"]) for number in ("1", "2", "3")}
    if not failures:
        failures = event_failures(envelope, events)
    if failures:
        raise Phase1HoldError("the Phase-1 hold: " + "; ".join(failures))
    result = ReleaseResult(
        phase1_verdict_sha256=_sha256(phase1_verdict),
        archives=summaries,
        diagnosis_record_sha256=record_sha256,
        events=events,
        tests_met=tests,
        failure_disclosed=statement(envelope, events, tests),
    )
    again = release_failures(
        {"control_id": CONTROL_ID, "git_commit": git_head, "result": asdict(result)},
        envelope,
        phase1_verdict_sha256=result.phase1_verdict_sha256,
        git_head=git_head,
    )
    if again:
        raise Phase1HoldError("the Phase-1 hold: " + "; ".join(again))
    return result


# --------------------------------------------------------------------------------------- the hold


def release_beside(phase1_verdict: Path) -> Path:
    """Return where the release on ``phase1_verdict`` stands: :data:`RELEASE_FILE` beside it."""
    return Path(phase1_verdict).parent / RELEASE_FILE


def require_disclosed_release(verdict: Path | None, *, git_head: str) -> dict[str, Any]:
    """Hold a real step after check 2 unless §11's three conditions are met for ``verdict``.

    Called where :func:`gcpsig.acquisition.phase1_run.require_reproduced` was, before a step's first
    read of an archive file, with the path of the Phase-1 verdict and the commit the step's records
    will name. The release is read beside the verdict (:func:`release_beside`).

    Returns
    -------
    dict
        What ``require_reproduced`` returned, the verdict's resolved path and sha256, its commit and
        its archive's span, and ``failure_disclosed``: :func:`statement`'s, with the release's
        sha256.

    Raises
    ------
    Phase1HoldError
        If ``verdict`` is ``None``, either file is missing or unreadable, or the hold does not end,
        with every reason listed.
    """
    if verdict is None:
        raise Phase1HoldError("the Phase-1 hold: no Phase-1 verdict was given")
    path = Path(verdict)
    beside = release_beside(path)
    try:
        envelope, release = read_verdict_envelope(path), read_verdict_envelope(beside)
        sha256, release_sha256 = _sha256(path), _sha256(beside)
    except (OSError, ValueError) as unreadable:
        raise Phase1HoldError(
            f"the Phase-1 hold: a real run needs the Phase-1 verdict {path} and the release beside "
            f"it, {beside.name} ({unreadable})"
        ) from None
    failures = release_failures(release, envelope, phase1_verdict_sha256=sha256, git_head=git_head)
    if failures:
        raise Phase1HoldError(f"the Phase-1 hold: {path}: " + "; ".join(failures))
    reading = read_phase1_verdict(envelope)
    return {
        "verdict": str(path.resolve()),
        "sha256": sha256,
        "git_commit": str(envelope["git_commit"]),
        "first_day": reading.first_day.isoformat(),
        "last_day": reading.last_day.isoformat(),
        "failure_disclosed": {
            "release_sha256": release_sha256,
            **release["result"]["failure_disclosed"],
        },
    }


@contextlib.contextmanager
def released_with_the_failure_disclosed() -> Iterator[None]:
    """Stand :func:`require_disclosed_release` in for the registered hold, for a step that calls it.

    For the two steps whose modules are not edited: Phase 4's fit
    (:func:`gcpsig.controls.phase4_run.fit_run`) and §6.6's day-of-year diagnostic
    (:func:`gcpsig.acquisition.phase1_run.day_of_year_diagnostic`).
    """
    with bound(phase1_run, "require_reproduced", require_disclosed_release):
        yield
