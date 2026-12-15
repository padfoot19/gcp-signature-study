r"""Study 1's Phase-1 run, in steps: fetch the §4.1 span, clean it, and run §11's two checks.

Why this exists
---------------
Every part of Phase 1 was built and nothing chained them (the registry's ``s1-archive-span``):
:func:`~gcpsig.acquisition.download.download_archive` had no production caller,
:func:`~gcpsig.acquisition.clean.clean_archive` ran only under test, and
:func:`~gcpsig.acquisition.reproduction.reproduce_published_result`, §11's "reproduced", was read
by nothing. This module is the chain, one step per call (``scripts/study1_phase1_run.py``), with
the order in which the protocol lets each step touch the archive checked by machine before the
step reads a byte.

The contact order
-----------------
Fetching a day is RNG contact (``CLAUDE.md``). The protocol fixes when each part of the archive
may be touched, and every step here refuses, with :class:`ContactOrderError`, a contact the
protocol does not yet allow:

- **The tuning set** (§4.3, 1998-08-01 to 1999-12-31) after the registration commit R. The
  Lock-in clause: "Registration comes first because the archive is read only after it (§11). The
  calibration then runs: the pseudorandom clone is built from the tuning set's files, which are
  read only after registration." R is read from the pre-registration's header as committed at
  the step's commit (:func:`gcpsig.audit.post_lock_freeze.committed_prereg`), not from the working
  tree, which the post-lock freeze check reads; the step's commit must contain R,
  and ``src/`` and the driver must be R's.
- **The main set** (2000-01-01 to 2015-12-31) after the calibration commit K. The Lock-in clause:
  "Before any main-set file is read:", whose first item is "K's hash and the manifest are filed on
  OSF as an update to the registration". K is the commit that first added
  ``configs/registered.yaml`` (:func:`gcpsig.audit.post_lock_freeze.calibration_commit`), and must
  descend from R, as a later commit than R. With a new registration commit R′ recorded after R (the
  Lock-in clause, amendment 2026-12-10, seventh entry), R′ stands for R and K′, the first commit
  after R′ that adds the file, for K (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force`),
  and R′ must be R with its declared fix alone (:func:`gcpsig.audit.post_lock_freeze.fix_failures`).
  The OSF filing cannot be checked from the repository, so the main-set fetch takes the filing's
  reference as a stated attestation and records it; it does not verify it.
- **Once K is in the step's history, ``configs/`` is K's** (review round 11, C1), for every step
  and either set: every path under it is K's at the step's commit, but §7.8-D2's freeze
  (:data:`gcpsig.audit.post_lock_freeze.ERA_FREEZE_REL`), which the freeze commit F adds after K
  (amendment 2026-12-05, second entry). ``src/`` and the driver are held to R, ``configs/`` to K,
  the commit that writes the calibrated values; before K it may still change, and is not held.
  The step's start check holds the working tree's ``configs/`` clean; this holds its commits.
- **The main set's first read after K is its pseudorandom clone.** The Lock-in clause: "The first
  read of the main set's files after K builds a pseudorandom clone of the main set and pushes it
  through the Phase-4 scan (§6.8 item 5 (a-iv))." The clone is built by the Phase-4 driver's
  ``clone`` step from the fetched raw files (:func:`gcpsig.controls.phase4_run.build_main_set_clone`),
  so the fetch comes before it and is not a read in the clause's sense: it stores and hashes the
  bytes and parses no value. Cleaning parses every value, so cleaning the whole span refuses until
  the main-set clone's cleaned archive is labelled built at the same commit, or at an earlier one
  differing from it by the era freeze alone (:func:`gcpsig.controls.phase4_run.read_clone_label`,
  the check the Phase-4 real fit makes), and until that clone is of the main set as fetched:
  drawn from exactly the main-set days the fetch manifest records as fetched
  (:func:`_main_set_clone_seen`, review round 11, F-S-B). The days are read from the label the
  clone wrote in its raw directory (the Phase-4 job's ``CLONE_RAW``), at the absolute path
  recorded when it was built, so that directory, a full-size synthetic copy of the main set, is
  kept where it was built, on the host the cleaning runs on, until the whole span is cleaned
  under both arms: deleted, moved, or built on another host, the cleaning refuses (exit 3) until
  the clone is built again. The Phase-4 driver's docstring records the same of this step, the
  real archive's own cleaning outside that driver (:mod:`gcpsig.controls.phase4_run`, since
  2026-11-29).
- **§11's whole-archive reproduction runs after K, once the main-set clone is built**
  (amendment 2026-11-29, eighth entry; the owner's decision on this build's first question).
  Check 2 reads the event windows of GCP's published events, 465 of whose 499 analysed events lie
  in the main set, so :func:`reproduce` requires the main set's contact and reads an archive
  cleaned by :func:`clean_span` over the whole span, which waits for the clone. Its failure is the
  Phase-1 hold on the real-archive Phases 3–5. Until that amendment the protocol did not settle
  when check 2 ran (the binding proposal's hold read "no later phase proceeds", and §3.3 listed
  "Stouffer Z reproduction" before registration), and :data:`SECTION_11_TIMING_SETTLED` held the
  step.

Steps
-----
0. :func:`check_published` — §11's check 1 alone, before registration: "It is run before this
   document is registered". It reads the two pinned snapshots (:func:`read_pinned_snapshots`) and
   no archive file, so no contact order holds it, and writes its record once
   (:data:`CHECK_PUBLISHED_FILE`), read back by :func:`read_check_published`, which re-derives each
   check's ``passed`` (review round 11, B3 = F-K1; until then check 1's only production caller was
   :func:`reproduce`, after K). The results page's pin is in K's lock record beside the registry's
   (:func:`published_snapshot_pin`).
1. :func:`fetch_span` — every day of the tuning or the main set requested by the date walk
   (:func:`~gcpsig.acquisition.download.download_archive`, one day a call), resumable: a day the
   manifest records as fetched is not asked for again, and every outcome is appended to the
   manifest (:data:`FETCH_MANIFEST`), a fetched day with its sha256 and size, a failed one with
   why it failed and the size of a body refused (since 2026-12-07). The completeness
   report (:func:`completeness_report`) says which days of the span are missing and why: absent (a
   404) or failed, and whether §4.1's record of the days not held lists the day, read from
   ``docs/archive_days_not_held.csv`` when the report is made and cited by its sha256
   (:func:`read_days_not_held`; amendment 2026-12-08, first entry).
2. :func:`clean_span` — the tuning set, or the whole §4.1 span, cleaned by
   :func:`~gcpsig.acquisition.clean.clean_archive` (§4.2, GCP's error list) into a new, empty
   directory, from exactly the manifest's files for the span, each checked against its recorded
   sha256 first; the record (:data:`CLEAN_RECORD`) says what was cleaned, and lists the parquet it
   wrote by sha256. The directory is therefore exactly this invocation's
   (``s1-clean-archive-output-scope`` stays open for ``clean_archive`` itself).
3. :func:`reproduce` — §11's two checks on the whole span's cleaned archive, the pinned registry
   snapshot (:data:`REGISTRY_SNAPSHOT_SHA256`) and the results-page snapshot the committed
   correspondence is pinned to, with each event's window coverage (:func:`window_coverage`): the
   seconds of its registered window the cleaned archive holds against the seconds registered,
   partly covered events marked. Coverage is disclosure and changes no Z. The verdict is written
   once (:data:`VERDICT_FILE`) and read back (:func:`read_phase1_verdict`).
4. :func:`day_of_year_diagnostic` — §6.6's day-of-year diagnostic, "a label-free Phase-1
   profile" deciding nothing (amendment 2026-10-21, second entry), its own step since the owner's
   decision of 2026-12-06 (``docs/preregistration_design_notes.md`` fourth entry, item 1): after
   K and after the reproduction, held as the real Phases 3–5 are (:func:`require_reproduced`), on
   the whole span's primary cleaning the verdict names (:func:`read_released_cleaning`), over the
   main set's days, with A_W read from K's ``configs/registered.yaml``
   (``day_of_year.fixed_date_unit``). Its record (:data:`DAY_OF_YEAR_FILE`) is written once, and
   the main-set outcome composer reads it beside §6.6
   (:func:`gcpsig.supervised.main_set_outcome.day_of_year_record_failures`).
5. :func:`run_status` — what is recorded, reading no trial value.

**The commit chain.** Each step holds what it reads to its own commit: the cleaning the clone's
label, the reproduction and the released runs the cleaning's record. §7.8-D2's era freeze is
committed between the cleaning and the reproduction (amendment 2026-12-05, second entry), so the
steps after it run at the freeze commit F. By the owner's decision of 2026-12-06
(``docs/preregistration_design_notes.md`` 2026-12-06, fourth entry, item 2) a clone or a cleaning
made at an earlier commit whose only difference from the step's is the freeze file is accepted
(:func:`gcpsig.audit.post_lock_freeze.commit_chain_failures`, read by :func:`read_clean_record` and
:func:`gcpsig.controls.phase4_run.read_clone_label`). The Phase-1 hold is not relaxed: the
reproduction runs after the freeze is committed, and a released run is held to its verdict's commit.

The Phase-1 hold
----------------
``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold"; §11's check 2 failing "holds the
real-archive Phases 3-5" (amendment 2026-11-29, eighth entry). :func:`require_reproduced` is the
hold as the real-archive drivers of Phases 3-5 call it, before their first read of an archive
file: it admits a verdict file only when :func:`phase1_verdict_failures` finds nothing wrong with
it, it reads ``reproduced``, it was written at the caller's own commit, and the archive it read
covers the main set (:data:`gcpsig.config.MAIN_SET`), and refuses anything else with
:class:`Phase1HoldError`, every reason listed (:func:`phase1_hold_failures`). Its callers: the real
Phase-3 and Phase-5 runs (``scripts/study1_phase3_run.py``, ``scripts/study1_phase5_run.py``),
the supplementaries' and the battery's (``scripts/study1_supplementaries_run.py``,
``scripts/study1_battery_run.py``), each through :func:`gcpsig.supervised.phase3.driver.
admit_archive_run`, the real Phase-4 fit (:func:`gcpsig.controls.phase4_run.fit_run`), and this
driver's own day-of-year diagnostic (:func:`day_of_year_diagnostic`, 2026-12-06). A dry
run on a synthetic archive, and the main-set clone's Phase-4 run, which the protocol puts before
check 2, take no verdict.

**The cleanings the verdict names.** The verdict names the cleaning its two checks read, by its
record's sha256 (``clean_record_sha256``, written by :func:`reproduce`), and §8's error-list arm's
cleaning of the whole span beside it (``error_list_clean_record_sha256``, since 2026-12-06): Phase
1's driver cleans both before the reproduction runs, at the reproduction's commit or at the commit
before §7.8-D2's era freeze (the commit chain above), and :func:`reproduce` refuses without the
arm's. The arm's cleaning is not read by either check, so
naming it changes nothing §11 computes; it ties the archive the arm's runs read to the verdict
that releases them, as the primary's is tied (:data:`RELEASED_CLEANING_KEYS`).
:func:`read_released_cleaning` reads a released run's archive as Phase 1's cleaning of the whole
span under the arm's list, made at the run's commit or at an earlier one differing from it by the
era freeze alone (:func:`read_clean_record`), and refuses it unless its record is the one the
releasing verdict names for that arm (:func:`released_cleaning`), so a run reads the very cleaning
Phase 1 named and not another valid one. Its callers, each after the hold
and before the archive's first read, exempting a dry run as the hold does: the real Phase-4 fit
(:func:`gcpsig.controls.phase4_run.fit_run`, whose scan and compose then hold the archive to the
record the fit read), and §8's error-list arm's Phase-4 fit
(:func:`gcpsig.controls.phase4_arms.fit_arm`); the real Phase-3 and Phase-5 runs, at each step
that reads the archive (Phase 3's ``prepare`` and ``record``; Phase 5's one step), for the primary
archive and for the error-list arm's where one is given; the supplementaries' and the battery's
runs, for their primary archive; and :func:`day_of_year_diagnostic`, for the primary archive.

What this does not check
------------------------
That K's hash was filed on OSF (an attestation, recorded); which bytes GCP analysed
(``docs/phase1_diagnostics.md`` 2026-11-07); and that nothing outside these steps read a file
(the order checked is these steps'). The hold reads a verdict file its caller names: that the file
is the one this driver wrote for the archive the caller reads is not checked by the hold beyond its
commit and its span, and a run that names no file is refused, not traced. The real runs check it
further (:func:`read_released_cleaning`).

References
----------
- ``docs/pre_registration.md``: the Lock-in clause; §3.3; §4.1-§4.3; §11 (the Phase 1 data
  integrity check, amendment 2026-11-10, seventh entry); §1.3.
- ``docs/proposal_v2.tex``, Phase 1 (the gate and the hold).
- ``docs/amendments.md`` 2026-11-10 (seventh entry), 2026-11-13 (third and fourth entries),
  2026-11-20 (the date walk).
- ``docs/phase1_diagnostics.md`` 2026-11-07 (what the server holds), 2026-11-13 (check 1's run).
- ``docs/freeze_provenance.md`` §2.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.acquisition._gcp_format import (
    ARCHIVE_END,
    ARCHIVE_START,
    DAILY_FILENAME_TEMPLATE,
)
from gcpsig.acquisition.clean import DEFAULT_ROTTEN_EGG_SPEC, clean_archive
from gcpsig.acquisition.day_of_year import (
    BASELINE,
    CLUSTER,
    READING,
    TOLERANCES,
    WINDOW_REACH_DAYS,
    Departure,
    archive_day_statistics,
    calendar_profile,
    new_year_departure,
)
from gcpsig.acquisition.days_not_held import (
    ABSENT,
    UNREADABLE,
    DaysNotHeld,
    load_days_not_held,
)
from gcpsig.acquisition.days_not_held import DAYS_NOT_HELD_PATH as _RECORD_PATH
from gcpsig.acquisition.download import (
    BODY_FAILURES,
    DEFAULT_RATE_LIMIT_BPS,
    FAILURE_REASONS,
    download_archive,
)
from gcpsig.acquisition.registry import EventRecord, EventRegistry, load_event_registry
from gcpsig.acquisition.reproduction import (
    DEFAULT_CORRESPONDENCE_PATH,
    PIPELINE_BAND,
    PIPELINE_FLOOR_PERCENT,
    PUBLISHED_EVENT_COUNT,
    PUBLISHED_RECORD_BAND,
    PUBLISHED_TOTAL_Z,
    SAME_EVENT_MIN_WORD,
    SAME_EVENT_PREFIX,
    SAME_EVENT_SLACK_DAYS,
    Composition,
    LeaveOutReason,
    Phase1Reproduction,
    PublishedCorrespondence,
    PublishedResults,
    RoundingExcess,
    _within,
    check_published_record,
    load_published_correspondence,
    load_published_results,
    pipeline_floor,
    published_record_report,
    reproduce_published_result,
    reproduction_report,
    rounding_excess,
)
from gcpsig.acquisition.rotten_list import PROSE_ARM_SPEC_PATH
from gcpsig.acquisition.validate import route_recipe
from gcpsig.audit.post_lock_freeze import (
    ERA_FREEZE_REL,
    calibration_in_force,
    commit_chain_failures,
    committed_prereg,
    fix_failures,
    registration_chain,
)
from gcpsig.config import MAIN_SET, TUNING_SET
from gcpsig.controls.phase4_run import read_clone_label
from gcpsig.controls.phase4_scan_run import read_record, write_exclusive
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from gcpsig.controls.runners._verdict import read_verdict_envelope, write_verdict
from gcpsig.registered import load_registered

# ------------------------------------------------------------------------------------- constants

#: The days each step reads, by name: §4.3's two sets, and §4.1's whole span.
SPANS: Final[dict[str, tuple[date, date]]] = {
    "tuning": TUNING_SET,
    "main": MAIN_SET,
    "archive": (ARCHIVE_START, ARCHIVE_END),
}
#: The spans the fetch reads: one set at a time, each when the Lock-in clause allows it.
FETCH_SPANS: Final[tuple[str, ...]] = ("tuning", "main")
#: The spans the cleaning reads: the tuning set, or the whole span the reproduction reads.
CLEAN_SPANS: Final[tuple[str, ...]] = ("tuning", "archive")
#: The error lists a span is cleaned under, by the name the Phase-3 and Phase-5 drivers give the
#: archive each reads: ``"primary"``, §4.2's GCP published list alone, the headline's; and
#: ``"error_list"``, §8's error-list sensitivity arm, the list with the exclusions the prose of
#: errors.html states beyond it (amendment 2026-11-05, third entry; ``rotten_list.PROSE_ADDITIONS``).
#: The arm's archive supplies only the arm's trials: admission, matching and the complete sub-path
#: are read on the primary archive's cells, so Phase 3 reads both (amendment 2026-11-14).
CLEAN_ARMS: Final[Mapping[str, Path]] = MappingProxyType(
    {"primary": DEFAULT_ROTTEN_EGG_SPEC, "error_list": PROSE_ARM_SPEC_PATH}
)
#: The spans each arm is cleaned over. The arm's archive is read beside the primary analysis's,
#: which reads the whole span's cleaning; nothing reads a tuning-set cleaning under the arm. The
#: error-list arm's whole span only: DECIDED 2026-12-05 by the owner, as recommended
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 4).
ARM_SPANS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {"primary": CLEAN_SPANS, "error_list": ("archive",)}
)
#: Where the reproduction's verdict names each arm's whole-span cleaning, by its record's sha256,
#: among its inputs: the cleaning its two checks read, and §8's error-list arm's beside it
#: (2026-12-06). :func:`released_cleaning` reads them.
RELEASED_CLEANING_KEYS: Final[Mapping[str, str]] = MappingProxyType(
    {"primary": "clean_record_sha256", "error_list": "error_list_clean_record_sha256"}
)

#: The fetch's append-only record, in the raw directory: one JSON object a line.
FETCH_MANIFEST: Final[str] = "phase1_fetch_manifest.jsonl"
#: The completeness report over the whole span, rewritten by each fetch.
FETCH_COMPLETENESS: Final[str] = "phase1_fetch_completeness.json"
#: The cleaning's record, in the cleaned directory beside the parquet.
CLEAN_RECORD: Final[str] = "phase1_clean_record.json"
#: The reproduction's verdict's control id: its own, so no other verdict reads as it.
CONTROL_ID: Final[str] = "phase1_reproduction"
#: The reproduction's verdict, under its output directory.
VERDICT_FILE: Final[str] = f"{CONTROL_ID}.json"
#: §6.6's day-of-year diagnostic's record's control id: its own, so no other record reads as it.
DAY_OF_YEAR_CONTROL_ID: Final[str] = "phase1_day_of_year"
#: The day-of-year diagnostic's record, under its output directory.
DAY_OF_YEAR_FILE: Final[str] = f"{DAY_OF_YEAR_CONTROL_ID}.json"
#: What the day-of-year record says it decides, in §6.6's words.
DAY_OF_YEAR_DECIDES: Final[str] = (
    "Nothing: §6.6, 'Also reported, deciding nothing — the real archive's day-of-year structure' "
    "(amendment 2026-10-21, second entry). The headline's exclusion of 29 December to 4 January is "
    "unconditional; this is a label-free Phase-1 profile reported alongside it."
)

#: §4.1's record of the days the cleaned archive does not hold, ``docs/archive_days_not_held.csv``
#: (amendment 2026-12-08, first entry): one data file outside ``src/`` and ``configs/``, to which a
#: day is added only by amendment, read when a step runs (:func:`read_days_not_held`), never at
#: import. It starts with the 31 days of the span the server did not serve on 2026-11-07 and
#: 2014-01-01, served that day at 46 bytes (``docs/phase1_diagnostics.md`` 2026-11-07). Until that
#: entry the record was two constants here, ``KNOWN_ABSENT_DAYS`` and ``KNOWN_UNDERSIZED_DAYS``,
#: which the Lock-in clause holds to R, so a day lost from the server after registration would
#: have stopped Phase 1 with no route but a new registration (round 11, Opus K3). The two names
#: still read, from the file (:func:`__getattr__`).
DAYS_NOT_HELD_PATH: Final[Path] = _RECORD_PATH


def read_days_not_held() -> DaysNotHeld:
    """Read §4.1's record of the days not held from :data:`DAYS_NOT_HELD_PATH`, now.

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    gcpsig.acquisition.days_not_held.DaysNotHeldError
        If it is not of the record's form.
    """
    return load_days_not_held(DAYS_NOT_HELD_PATH)


#: The names the record had as constants, and the outcome each reads from the file.
_RECORD_NAMES: Final[dict[str, str]] = {
    "KNOWN_ABSENT_DAYS": ABSENT,
    "KNOWN_UNDERSIZED_DAYS": UNREADABLE,
}


def __getattr__(name: str) -> frozenset[date]:
    """Read ``KNOWN_ABSENT_DAYS`` and ``KNOWN_UNDERSIZED_DAYS`` from §4.1's record, at each access.

    The constants they were held the record in ``src/`` until amendment 2026-12-08 (first entry)
    moved it to ``docs/archive_days_not_held.csv``. The names are kept because a dated measurement
    imports them: ``docs/drafts/study1_phase1_check2_records.py``, part A, whose output is recorded
    in ``docs/phase1_diagnostics.md`` 2026-12-07 (second entry), reads its days not held as
    ``KNOWN_ABSENT_DAYS | KNOWN_UNDERSIZED_DAYS | BAD_DAYS_REMOVED``. Each is the record's days of
    one outcome, ``absent`` and ``unreadable``, so the measurement re-derives from the file as it
    did from the constants, which held the same 32 days. No code of the pipeline reads them.
    """
    outcome = _RECORD_NAMES.get(name)
    if outcome is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    record = read_days_not_held()
    return frozenset(day for day, row in record.days.items() if row.outcome == outcome)


#: The registry snapshot the analysis reads, ``pred_formal.html`` as saved on 2026-09-26: the
#: snapshot the Phase-4 calendar was built from and §11's check 1 was run on
#: (``docs/phase1_diagnostics.md`` 2026-11-13). Held in ``scripts/study1_phase4_control_sizing.py``
#: as ``REGISTRY_SHA256`` too; a test keeps the two equal. §4.1 has it "fixed at lock-in by its
#: sha256, recorded in the lock record": K's record writes this value, and the lock-in gate refuses a
#: record naming another (:mod:`gcpsig.controls.runners.lock_record`, 2026-12-05).
REGISTRY_SNAPSHOT_SHA256: Final[str] = (
    "ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820"
)
#: The correspondence between GCP's two pages (§11, check 1). Its ``snapshot_sha256`` is the pin of
#: the results page.
CORRESPONDENCE_PATH: Final[Path] = DEFAULT_CORRESPONDENCE_PATH

#: Whether the protocol settles when §11's whole-archive reproduction may run. It does since
#: amendment 2026-11-29 (eighth entry): after K, once the main-set clone is built, so the step reads
#: an archive cleaned by :func:`clean_span` over the whole span, which needs both. Until then it was
#: ``False`` and :func:`reproduce` refused.
SECTION_11_TIMING_SETTLED: Final[bool] = True

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_COMMIT_HEX = re.compile(r"[0-9a-f]{40}")
#: How long one git call may take, as the post-lock freeze allows its own.
_GIT_TIMEOUT_SECONDS: Final[float] = 60.0


class ContactOrderError(RuntimeError):
    """A step asked to touch a part of the archive the protocol does not yet let it touch."""


class Phase1HoldError(ContactOrderError):
    """A real run of Phases 3-5 asked to read the archive without a reproduced Phase-1 verdict.

    The Phase-1 hold (``proposal_v2.tex``, Phase 1; §11): a contact the protocol does not yet
    allow, so it is a :class:`ContactOrderError`. Raised by :func:`require_reproduced`.
    """


class Contact(Enum):
    """What a step reads, as the Lock-in clause orders it."""

    #: The tuning set's files: after R.
    TUNING = "tuning"
    #: The main set's files: after K.
    MAIN = "main"


#: The contact each span is.
_CONTACT: Final[dict[str, Contact]] = {
    "tuning": Contact.TUNING,
    "main": Contact.MAIN,
    "archive": Contact.MAIN,
}


def _no_check() -> None:
    return None


def span_days(span: str) -> list[date]:
    """Return every day of the named span, in order.

    Raises
    ------
    ValueError
        If ``span`` is not one of :data:`SPANS`.
    """
    if span not in SPANS:
        raise ValueError(f"no span {span!r}; the spans are {sorted(SPANS)}")
    first, last = SPANS[span]
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


# ------------------------------------------------------------------------------- the lock state


@dataclass(frozen=True)
class LockState:
    """Where the repository stands against the two commits the Lock-in clause names.

    Read by :func:`read_lock_state`; :func:`contact_failures` reads what it allows.
    """

    #: The commit the step runs at.
    head: str
    #: R as the pre-registration's header records it at the step's commit, resolved to a full
    #: hash; ``None`` while the document is a draft. With a later registration commit R′ recorded
    #: after R, R′: the one recorded last is in force (amendment 2026-12-10, seventh entry).
    registration_commit: str | None
    #: The header names R but git cannot resolve it to a commit.
    registration_unreadable: bool
    #: R is an ancestor of the step's commit (or is it).
    head_contains_r: bool
    #: ``src/`` and the driver are byte-identical to R's.
    code_at_r: bool
    #: K, the commit that first added ``configs/registered.yaml`` in the step's history; ``None``
    #: before calibration. With R′ in force, K′, the first commit after R′ that adds it, ``None``
    #: until K′ is made (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force`).
    calibration_commit: str | None
    #: R is an ancestor of K, and K is not R.
    k_descends_from_r: bool
    #: The paths under ``configs/`` that differ between K and the step's commit, §7.8-D2's freeze
    #: aside (:data:`~gcpsig.audit.post_lock_freeze.ERA_FREEZE_REL`), sorted; empty before K.
    configs_moved_since_k: tuple[str, ...]
    #: Why a registration commit the header records after R is not the one before it with its
    #: declared fix alone (:func:`gcpsig.audit.post_lock_freeze.fix_failures`; the Lock-in clause,
    #: amendment 2026-12-10, seventh entry); empty with R alone. Not carried by :meth:`as_record`: a
    #: step writes its record only once :func:`contact_failures` is empty, where this is too.
    fix_failures: tuple[str, ...] = ()

    def as_record(self) -> dict[str, Any]:
        """Return the state as a record carries it."""
        return {
            "head": self.head,
            "registration_commit": self.registration_commit,
            "registration_unreadable": self.registration_unreadable,
            "head_contains_r": self.head_contains_r,
            "code_at_r": self.code_at_r,
            "calibration_commit": self.calibration_commit,
            "k_descends_from_r": self.k_descends_from_r,
            "configs_moved_since_k": list(self.configs_moved_since_k),
        }


def _git(args: Sequence[str], repo: Path) -> subprocess.CompletedProcess[str] | None:
    """Run git in ``repo`` (no ``-C``: Atlas's login nodes have git 1.8.3); ``None`` if it cannot."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def _is_ancestor(older: str, newer: str, repo: Path) -> bool:
    done = _git(["merge-base", "--is-ancestor", older, newer], repo)
    return done is not None and done.returncode == 0


def read_lock_state(repo: Path, *, driver: Path) -> LockState:
    """Read R, K and the step's commit from the repository ``repo``.

    Parameters
    ----------
    repo
        The repository's top level, and nothing below it: the paths compared with R's (``src``,
        the driver) and K's (``configs``) are read relative to it, so from a directory below the
        top level ``src`` would name a directory that does not exist and ``src/`` would read as
        R's (review round 11, test-vacuity lens V2: a driver's root one level too deep opened the
        tuning set with ``src/`` moved).
    driver
        The driver script, whose bytes must be R's as ``src/``'s must.

    R is read from the pre-registration's header as committed at the step's commit, not from the
    working tree: the start and end checks hold ``src/``, the driver and ``configs/`` clean, not
    the pre-registration, so an uncommitted header naming the step's own commit as R would
    otherwise open the tuning set (review round 11, F-I3). The two lock-in scripts read it the
    same way, through the same helper
    (:func:`gcpsig.audit.post_lock_freeze.committed_registration`). K must descend from R strictly: a K that
    is R itself, ``configs/registered.yaml`` added in the registration commit, is not a calibration
    after registration (review round 11, O-I4). Once K is in the step's history, the paths under
    ``configs/`` that differ between K and the step's commit are read, the era freeze aside
    (review round 11, C1; :func:`contact_failures` refuses on any).

    With a later registration commit R′ recorded after R (the Lock-in clause, "How R′ is made,
    recorded and checked"; amendment 2026-12-10, seventh entry), R′ is the registration commit in
    force, so ``src/`` and the driver are held to R′'s; K is K′, the first commit after R′ that adds
    ``configs/registered.yaml`` (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force`), and
    none until it is made; and each registration commit after the first must be the one before it
    with its declared fix alone (:func:`gcpsig.audit.post_lock_freeze.fix_failures`). With R alone
    each is read as before.

    Raises
    ------
    RuntimeError
        If ``repo`` is not a repository's top level, or git cannot name the step's commit, cannot
        read the pre-registration at it, or cannot compare ``configs/`` with K's.
    """
    repo = Path(repo).resolve()
    top = _git(["rev-parse", "--show-toplevel"], repo)
    if top is None or top.returncode != 0 or Path(top.stdout.strip()).resolve() != repo:
        raise RuntimeError(f"{repo} is not a git repository's top level")
    done = _git(["rev-parse", "HEAD"], repo)
    if done is None or done.returncode != 0 or not _COMMIT_HEX.fullmatch(done.stdout.strip()):
        raise RuntimeError(f"git cannot name the commit of {repo}")
    head = done.stdout.strip()
    prereg = committed_prereg(repo, head)
    chain = registration_chain(prereg)
    header_r = chain[-1] if chain else None
    r: str | None = None
    unreadable = False
    head_contains_r = False
    code_at_r = False
    if header_r is not None:
        resolved = _git(["rev-parse", "--verify", "--quiet", f"{header_r}^{{commit}}"], repo)
        if resolved is None or resolved.returncode != 0:
            unreadable = True
        else:
            r = resolved.stdout.strip()
            head_contains_r = _is_ancestor(r, head, repo)
            driver_rel = Path(driver).resolve().relative_to(repo).as_posix()
            same = _git(["diff", "--quiet", r, head, "--", "src", driver_rel], repo)
            code_at_r = same is not None and same.returncode == 0
    k = calibration_in_force(repo, chain)
    return LockState(
        head=head,
        registration_commit=r,
        registration_unreadable=unreadable,
        head_contains_r=head_contains_r,
        code_at_r=code_at_r,
        calibration_commit=k,
        k_descends_from_r=bool(k and r and k != r and _is_ancestor(r, k, repo)),
        configs_moved_since_k=() if k is None else _configs_moved(k, head, repo),
        fix_failures=tuple(fix_failures(repo, prereg)),
    )


def _configs_moved(k: str, head: str, repo: Path) -> tuple[str, ...]:
    """Return the paths under ``configs/`` that differ between ``k`` and ``head``, the freeze aside.

    Renames are two paths, as the era chain reads them.
    """
    listed = _git(["diff", "--name-only", "--no-renames", k, head, "--", "configs"], repo)
    if listed is None or listed.returncode != 0:
        raise RuntimeError(f"git cannot compare configs/ at K {k[:12]} with {head[:12]}")
    return tuple(sorted(p for p in listed.stdout.splitlines() if p and p != ERA_FREEZE_REL))


def configs_failures(state: LockState) -> list[str]:
    """Return why ``configs/`` is not K's at the step's commit; empty before K, or where it is.

    Review round 11, C1: the step guard held ``src/`` and the driver to R and nothing held
    ``configs/``, so an edit committed after K to GCP's error list or to the results page's
    correspondence was read by every later step. Each path under ``configs/`` must be K's but
    §7.8-D2's freeze, which the freeze commit F adds after K (amendment 2026-12-05, second
    entry; :data:`~gcpsig.audit.post_lock_freeze.ERA_FREEZE_REL`).
    """
    if not state.configs_moved_since_k:
        return []
    k = (state.calibration_commit or "")[:12]
    return [
        f"configs/ differs from the calibration commit K {k}'s by "
        f"{list(state.configs_moved_since_k)}"
    ]


def contact_failures(state: LockState, contact: Contact) -> list[str]:
    """Return each reason the Lock-in clause does not yet allow ``contact``; empty if it does.

    The tuning set needs R recorded, readable and in the step's history, with ``src/`` and the
    driver R's; the main set needs that and K, descending from R. Either needs ``configs/`` K's
    once K is in the step's history (:func:`configs_failures`), and, with a registration commit R′
    recorded after R, each later registration commit the one before it with its declared fix alone
    (:attr:`LockState.fix_failures`; amendment 2026-12-10, seventh entry).
    """
    failures = configs_failures(state)
    failures.extend(f"registration commit not the fix alone: {f}" for f in state.fix_failures)
    if state.registration_unreadable:
        failures.append("the header names a registration commit R that git cannot read")
    elif state.registration_commit is None:
        failures.append(
            "the pre-registration records no registration commit R: it is a draft, and the "
            "archive is read only after registration (the Lock-in clause)"
        )
    else:
        if not state.head_contains_r:
            failures.append(f"this commit {state.head[:12]} does not contain R")
        if not state.code_at_r:
            failures.append("src/ or the driver differs from R's")
    if contact is Contact.MAIN:
        if state.calibration_commit is None:
            failures.append(
                "no calibration commit K has added configs/registered.yaml: no main-set file is "
                "read before K (the Lock-in clause)"
            )
        elif not state.k_descends_from_r:
            failures.append("the calibration commit K does not descend from R")
    return failures


def require_contact(state: LockState, contact: Contact) -> None:
    """Refuse ``contact`` unless the Lock-in clause allows it.

    Raises
    ------
    ContactOrderError
        Listing every reason (:func:`contact_failures`).
    """
    failures = contact_failures(state, contact)
    if failures:
        raise ContactOrderError(
            f"the {contact.value} set's files may not be touched yet: " + "; ".join(failures)
        )


# -------------------------------------------------------------------------------------- the fetch


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class DayRecord:
    """A day's latest outcome in the fetch manifest."""

    day: date
    #: ``"fetched"``, ``"absent"`` (the server answered 404) or ``"failed"``.
    status: str
    sha256: str | None
    size: int | None
    #: A failed day's reason (:data:`gcpsig.acquisition.download.FAILURE_REASONS`), and the size
    #: of the body refused where one was. ``None`` on a line written before 2026-12-07, which
    #: recorded neither (review round 11, F-S-D = F-I1).
    reason: str | None = None
    body_bytes: int | None = None


#: A day line's outcomes: the server's file, its 404, or a failed request.
_DAY_STATUSES: Final[frozenset[str]] = frozenset({"fetched", "absent", "failed"})


def read_manifest(raw_dir: Path) -> dict[date, DayRecord]:
    """Return each day's latest outcome in the raw directory's fetch manifest.

    A later line for a day replaces an earlier one: an absent or failed day asked for again. A
    final line with no newline is a write the process did not finish, and is not read.

    Raises
    ------
    ValueError
        If a line is not a run or day record of the manifest's form.
    """
    path = Path(raw_dir) / FETCH_MANIFEST
    if not path.exists():
        return {}
    days: dict[date, DayRecord] = {}
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    complete = lines[:-1]  # the last element is "" after a final newline, or an unfinished write
    for number, line in enumerate(complete, start=1):
        try:
            doc = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: line {number} is not JSON") from exc
        if not isinstance(doc, dict) or doc.get("kind") not in {"run", "day"}:
            raise ValueError(f"{path}: line {number} is neither a run nor a day record")
        if doc["kind"] == "run":
            continue
        status = doc.get("status")
        if status not in _DAY_STATUSES:
            raise ValueError(f"{path}: line {number} has status {status!r}")
        sha, size = doc.get("sha256"), doc.get("size")
        if status == "fetched" and not (
            isinstance(sha, str) and _SHA256_HEX.fullmatch(sha) and type(size) is int and size >= 0
        ):
            raise ValueError(f"{path}: line {number} records a fetch without a sha256 and size")
        reason, body = doc.get("reason"), doc.get("body_bytes")
        if status == "failed" and not (
            (reason is None or reason in FAILURE_REASONS)
            and (body is None or (type(body) is int and body >= 0))
        ):
            raise ValueError(f"{path}: line {number} records a failure of another form")
        try:
            day = date.fromisoformat(str(doc.get("day")))
        except ValueError as exc:
            raise ValueError(f"{path}: line {number} names no day") from exc
        days[day] = DayRecord(
            day=day,
            status=str(status),
            sha256=sha if status == "fetched" else None,
            size=size if status == "fetched" else None,
            reason=reason if status == "failed" else None,
            body_bytes=body if status == "failed" else None,
        )
    return days


def _append(path: Path, doc: Mapping[str, Any]) -> None:
    """Append one line to the manifest, durably, after cutting any unfinished final write.

    The last byte is read on every append, the whole file only when a final write is unfinished,
    so a 6,362-day fetch does not reread its manifest once a day.
    """
    if path.exists() and path.stat().st_size:
        with path.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            unfinished = handle.read(1) != b"\n"
        if unfinished:
            data = path.read_bytes()
            with path.open("r+b") as handle:
                handle.truncate(data.rfind(b"\n") + 1)
    line = json.dumps(doc, sort_keys=True, default=str) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def _day_file(raw_dir: Path, day: date) -> Path:
    return Path(raw_dir) / DAILY_FILENAME_TEMPLATE.format(day=day.isoformat())


def fetch_span(
    raw_dir: Path,
    span: str,
    *,
    state: LockState,
    git_head: str,
    osf_k_update: str | None = None,
    rate_limit_bps: int = DEFAULT_RATE_LIMIT_BPS,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Fetch every day of the tuning or the main set not yet fetched, recording each outcome.

    One request a day, by :func:`~gcpsig.acquisition.download.download_archive` (§4.1, amendment
    2026-11-20). A day the manifest records as fetched is not asked for again; an absent or failed
    one is. Each outcome is appended to :data:`FETCH_MANIFEST` as it lands, a fetched day with the
    sha256 and size of the file the server sent, so a killed run loses at most the day in flight.
    The whole span's :func:`completeness_report` is rewritten at the end.

    Parameters
    ----------
    raw_dir
        Where the daily files and the manifest live; created if missing.
    span
        ``"tuning"`` (after R) or ``"main"`` (after K).
    state
        The repository's :class:`LockState`.
    git_head
        The commit each line names.
    osf_k_update
        For the main set: the reference of the OSF update that filed K's hash and the calibration
        manifest, which the Lock-in clause puts before any main-set read. Recorded, not verified.
    rate_limit_bps
        The download rate; GCP's documented 125 KB/s by default.
    before_record
        Called before each line is written: the driver's check that its code has not moved.

    Returns
    -------
    dict
        The span's completeness report.

    Raises
    ------
    ContactOrderError
        If the Lock-in clause does not yet allow the span (:func:`require_contact`), or the main
        set is asked for with no OSF reference. Raised before any request.
    ValueError
        If ``span`` is not ``"tuning"`` or ``"main"``; the manifest is malformed; a day it records
        as fetched has no file of the recorded size; or the fetcher's report is not one day's.
    """
    if span not in FETCH_SPANS:
        raise ValueError(f"the fetch reads the tuning set or the main set, not {span!r}")
    contact = _CONTACT[span]
    require_contact(state, contact)
    if contact is Contact.MAIN and not (osf_k_update and osf_k_update.strip()):
        raise ContactOrderError(
            "the main set's files are read only after K's hash and the calibration manifest are "
            "filed on OSF (the Lock-in clause); name that update (--k-osf-update)"
        )
    raw = Path(raw_dir)
    raw.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(raw)
    days = span_days(span)
    moved = [
        day.isoformat()
        for day in days
        if (rec := manifest.get(day)) is not None
        and rec.status == "fetched"
        and (not _day_file(raw, day).is_file() or _day_file(raw, day).stat().st_size != rec.size)
    ]
    if moved:
        raise ValueError(
            f"days recorded as fetched have no file of the recorded size in {raw}: {moved[:10]}"
            + (f" and {len(moved) - 10} more" if len(moved) > 10 else "")
        )
    path = raw / FETCH_MANIFEST
    before_record()
    _append(
        path,
        {
            "kind": "run",
            "span": span,
            "started": _now(),
            "git_head": git_head,
            "lock_state": state.as_record(),
            "osf_k_update": osf_k_update,
            "rate_limit_bps": rate_limit_bps,
        },
    )
    for day in days:
        rec = manifest.get(day)
        if rec is not None and rec.status == "fetched":
            continue
        # Looked up at call time, so the tests substitute the fetcher; resume is off, so every
        # file the manifest records is one this call fetched.
        report = download_archive(day, day, raw, resume=False, rate_limit_bps=rate_limit_bps)
        line: dict[str, Any] = {"kind": "day", "day": day.isoformat(), "at": _now()}
        if report.n_requested != 1 or (report.start_date, report.end_date) != (day, day):
            raise ValueError(f"the fetcher's report for {day} is not one day's: {report!r}")
        if report.n_downloaded == 1:
            target = _day_file(raw, day)
            if not target.is_file():
                raise ValueError(f"the fetcher reported {day} fetched and wrote no {target.name}")
            line.update(status="fetched", sha256=_sha256(target), size=target.stat().st_size)
        elif report.absent_dates == (day,):
            line["status"] = "absent"
        elif report.failed_dates == (day,):
            failure = next((f for f in report.failures if f.day == day), None)
            if failure is None:
                raise ValueError(f"the fetcher's report for {day} says no reason for its failure")
            line.update(status="failed", reason=failure.reason, body_bytes=failure.size)
        else:
            raise ValueError(f"the fetcher's report for {day} names no outcome: {report!r}")
        line["git_head"] = git_head
        before_record()
        _append(path, line)
    archive_report = completeness_report(raw, "archive")
    _write_json_replacing(raw / FETCH_COMPLETENESS, archive_report)
    return completeness_report(raw, span)


def _write_json_replacing(path: Path, doc: Mapping[str, Any]) -> None:
    """Write a report whole, replacing the one there: a status, not a verdict."""
    staged = path.with_name(f".{path.name}.partial")
    staged.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    staged.replace(path)


def _missing_why(day: date, rec: DayRecord | None, record: DaysNotHeld) -> tuple[str, str, bool]:
    """Return a missing day's status, why it is missing, and whether a cleaning may pass it.

    §4.1 (amendment 2026-12-08, first entry): "A day absent or failed that the file does not list
    stops Phase 1 for that span." A day ``record`` lists passes when the server did what the
    record says it did: ``absent``, a 404; ``unreadable``, a body refused for its content (a
    reason in :data:`~gcpsig.acquisition.download.BODY_FAILURES`), of the size the record's
    evidence gives where it gives one (2014-01-01's ``46 bytes``). Anything else on a listed day,
    a request that did not complete among them, is a failed day, which "is asked for again". That
    is round 11's rule for 2014-01-01 (F-S-D = F-I1), which passed it only as the 46-byte body
    refused, not as a timeout or a status, now read from the record for every listed day.
    """
    if rec is None:
        return "not_requested", "not requested yet", False
    listed = record.days.get(day)
    seen = (
        ""
        if listed is None
        else f"; §4.1's record lists it as {listed.outcome} ({listed.evidence}, seen {listed.seen})"
    )
    if rec.status == "absent":
        if listed is not None and listed.outcome == ABSENT:
            return "absent", f"the server answered 404{seen}", True
        if listed is not None:
            return (
                "absent",
                f"the server answered 404{seen}: ask again, and if it stays absent, an amendment "
                "records what the server now does",
                False,
            )
        return (
            "absent",
            "the server answered 404 and §4.1's record does not list the day: ask again, and if "
            "it stays absent, an amendment adds it to the record before the span is cleaned",
            False,
        )
    how = (
        "for a reason not recorded"
        if rec.reason is None
        else f"as {rec.reason}" + (f", a {rec.body_bytes}-byte body" if rec.body_bytes else "")
    )
    if listed is not None and listed.outcome == UNREADABLE:
        size = listed.body_bytes
        if rec.reason in BODY_FAILURES and (size is None or rec.body_bytes == size):
            return "failed", f"the request failed {how}{seen}", True
        return (
            "failed",
            f"the request failed {how}, not as the record lists the day{seen}: ask again",
            False,
        )
    return (
        "failed",
        f"the request failed {how} (an exhausted retry, a client error other than 404, or a body "
        f"that is not a complete gzip stream above the size floor){seen}: ask again"
        + ("" if listed is not None else ", and if it stays unreadable, an amendment adds it"),
        False,
    )


def completeness_report(raw_dir: Path, span: str = "archive") -> dict[str, Any]:
    """Report a span's fetch against its days: which are held, which are missing, and why.

    A missing day is ``not_requested``, ``absent`` (the server answered 404) or ``failed``, each
    with the reason, ``listed`` when §4.1's record of the days not held lists it
    (:func:`read_days_not_held`, read now), and ``passable`` when the server did what the record
    says it did (:func:`_missing_why`), which the cleaning accepts as the archive's own gap. The
    report cites the record by its sha256 (``days_not_held``), and names the listed days the
    server now serves, which are fetched and cleaned like any other (``listed_days_served``;
    §4.1: "that it was is reported"). Reads the manifest and the record and nothing else.

    Raises
    ------
    ValueError
        If ``span`` is not one of :data:`SPANS`, the manifest is malformed, or the record is not
        of its form (:class:`~gcpsig.acquisition.days_not_held.DaysNotHeldError`).
    FileNotFoundError
        If the record's file does not exist.
    """
    days = span_days(span)
    manifest = read_manifest(Path(raw_dir))
    record = read_days_not_held()
    listed = record.listed()
    missing: list[dict[str, Any]] = []
    served: list[str] = []
    counts = {"fetched": 0, "absent": 0, "failed": 0, "not_requested": 0}
    total_bytes = 0
    for day in days:
        rec = manifest.get(day)
        if rec is not None and rec.status == "fetched":
            counts["fetched"] += 1
            total_bytes += rec.size or 0
            if day in listed:
                served.append(day.isoformat())
            continue
        status, why, passable = _missing_why(day, rec, record)
        counts[status] += 1
        missing.append(
            {
                "day": day.isoformat(),
                "status": status,
                "why": why,
                "listed": day in listed,
                "passable": passable,
            }
        )
    first, last = SPANS[span]
    return {
        "span": span,
        "first_day": first.isoformat(),
        "last_day": last.isoformat(),
        "n_days": len(days),
        "counts": counts,
        "bytes": total_bytes,
        "complete": counts["fetched"] == len(days),
        "cleanable": all(m["passable"] for m in missing),
        "missing": missing,
        "listed_days_served": served,
        "days_not_held": record.citation(),
    }


# ----------------------------------------------------------------------------------- the cleaning


def _cloned_days(label: Mapping[str, Any]) -> set[str]:
    """Return the days the main-set clone was drawn from, as the clone directory's label lists them.

    The cleaned clone's label names the clone directory and the sha256 of that directory's own
    label (:func:`~gcpsig.controls.pseudorandom_clone.clone_archive`'s), which lists each cloned
    file by its day.

    Raises
    ------
    ContactOrderError
        If that label is not there, is not the one the cleaned clone's label names, is not
        complete, or lists its files in another form.
    """
    path = Path(str(label.get("clone_directory"))) / CLONE_MARKER_NAME
    if not path.is_file() or _sha256(path) != label.get("clone_label_sha256"):
        raise ContactOrderError(
            f"the main-set clone's own label, {path}, is not there or is not the one its cleaned "
            "archive names, so the days it cloned cannot be read"
        )
    doc = json.loads(path.read_text(encoding="utf-8"))
    files = doc.get("files") if isinstance(doc, dict) else None
    if (
        not isinstance(doc, dict)
        or doc.get("complete") is not True
        or not isinstance(files, list)
        or not all(isinstance(f, dict) and isinstance(f.get("day"), str) for f in files)
    ):
        raise ContactOrderError(f"{path} is not a complete clone's label listing its days")
    return {f["day"] for f in files}


def _main_set_clone_seen(
    clone_archive: Path | None, *, git_head: str, raw_dir: Path
) -> dict[str, Any]:
    """Read the built main-set clone the whole span's cleaning waits for.

    The clone must be of the main set as fetched: drawn from exactly the main-set days the fetch
    manifest in ``raw_dir`` records as fetched, the days the cleaning then cleans. A clone built
    between two passes of the fetch is of fewer days, and its Q, reported beside Outcome 5's, would
    be of another coverage than the archive's (review round 11, F-S-B). The days are compared, not
    the bytes: the clone's builder reads the raw directory by listing.

    The clone's days are read from its own label in its raw directory, at the absolute path its
    cleaned archive's label recorded when it was built (:func:`_cloned_days`). That directory must
    therefore still be there, on this host, when the whole span is cleaned, under either arm:
    deleted, moved, or built on another host, the cleaning refuses until the clone is built again.

    Raises
    ------
    ContactOrderError
        With no clone archive, or one :func:`~gcpsig.controls.phase4_run.read_clone_label`
        refuses, or a clone whose days are not the main set's fetched days: the main set's first
        read after K is its clone's build.
    """
    if clone_archive is None:
        raise ContactOrderError(
            "the first read of the main set's files after K builds its pseudorandom clone (the "
            "Lock-in clause, §6.8 item 5 (a-iv)); name the clone's cleaned archive (--clone-archive)"
        )
    try:
        label = read_clone_label(Path(clone_archive), git_head=git_head)
    except ValueError as exc:
        raise ContactOrderError(
            "the main-set clone is not shown built at this commit, nor at an earlier one "
            f"differing from it by the era freeze alone: {exc}"
        ) from exc
    manifest = read_manifest(Path(raw_dir))
    fetched = {
        day.isoformat()
        for day in span_days("main")
        if (rec := manifest.get(day)) is not None and rec.status == "fetched"
    }
    cloned = _cloned_days(label)
    if cloned != fetched:
        missing, extra = sorted(fetched - cloned), sorted(cloned - fetched)
        raise ContactOrderError(
            "the main-set clone is not of the main set as fetched: "
            f"{len(missing)} fetched day(s) it did not clone {missing[:5]}, {len(extra)} day(s) "
            f"it cloned that the fetch does not hold {extra[:5]}; build it again from the fetch"
        )
    return {
        "archive": str(Path(clone_archive).resolve()),
        "label_sha256": label["label_sha256"],
        "git_head": label["git_head"],
        "days_cloned": len(cloned),
    }


def _parquet_digests(directory: Path) -> dict[str, str]:
    return {p.name: _sha256(p) for p in sorted(Path(directory).glob("*.parquet"))}


def out_of_bound_reading(served: int, retained: int) -> dict[str, Any]:
    """§4.1's two counts of out-of-bound trials over the span, and what each reads when zero.

    §4.1 (amendment 2026-12-08, second entry): "Two counts of out-of-bound trials over the
    analysed span are therefore reported: those in the stream as served, and those the cleaned
    archive retains, which leaves out the trials §4.2's error list removes. If the first is zero,
    the stream may have been cleaned upstream. If the second is zero, the retention rule and the
    §8 out-of-bound arm are reported as having had nothing to act on." The two readings are typed
    fields, so a reader branches on them and not on :func:`out_of_bound_disclosure`'s words.
    Until that entry one count was reported, taken before the error list, and "nothing to act on"
    was read on it.

    Parameters
    ----------
    served
        The out-of-bound trials in the stream as served, over the days cleaned
        (:attr:`~gcpsig.acquisition.clean.CleanReport.out_of_bound_trials`).
    retained
        Those the cleaned archive retains, the error list's left out
        (:attr:`~gcpsig.acquisition.clean.CleanReport.out_of_bound_retained_trials`).

    Raises
    ------
    ValueError
        If either count is negative, or more are retained than were served.
    """
    if served < 0 or retained < 0 or retained > served:
        raise ValueError(f"{retained} retained of {served} out-of-bound trials served")
    return {
        "served": served,
        "retained": retained,
        "stream_may_be_cleaned_upstream": served == 0,
        "nothing_to_act_on": retained == 0,
    }


def out_of_bound_disclosure(served: int, retained: int) -> str:
    """§4.1's two counts in words, with what a zero reads as (:func:`out_of_bound_reading`)."""
    reading = out_of_bound_reading(served, retained)
    parts = [
        f"§4.1: {served} out-of-bound trials in the stream as served, {retained} retained by the "
        "cleaned archive after §4.2's error list"
    ]
    if reading["stream_may_be_cleaned_upstream"]:
        parts.append("the first is zero, so the stream may have been cleaned upstream")
    if reading["nothing_to_act_on"]:
        parts.append(
            "the second is zero, so the retention rule and §8's out-of-bound arm had nothing to "
            "act on"
        )
    return "; ".join(parts)


def clean_span(
    raw_dir: Path,
    out_dir: Path,
    span: str,
    *,
    state: LockState,
    git_head: str,
    clone_archive: Path | None = None,
    before_record: Callable[[], None] = _no_check,
    arm: str = "primary",
) -> dict[str, Any]:
    """Clean the tuning set, or the whole span, into a new directory, from the fetched files.

    The files cleaned are exactly the manifest's fetched files for the span, each checked against
    its recorded sha256 first, and staged by link so that :func:`~gcpsig.acquisition.clean.
    clean_archive` (§4.2) reads no other file of the raw directory, under the arm's error list
    (:data:`CLEAN_ARMS`). ``out_dir`` must be new or empty, so the directory is exactly this
    invocation's output.

    §8's error-list arm is the same cleaning of the whole span under the arm's list, into a
    directory of its own, so the arm's archive is made, checked and recorded as the primary
    analysis's is, and waits for K and the main-set clone as it does.

    The record (:data:`CLEAN_RECORD`) carries the span, the arm and its list's path and sha256, the
    commits, each cleaned file's sha256, the days the archive did not hold with §4.1's record of
    them cited by its sha256 and the listed days the server served (amendment 2026-12-08, first
    entry), the cleaning's counts (§4.1's two counts of out-of-bound trials, :func:`out_of_bound_
    disclosure`, and the leap seconds dropped), each year's sidecar, the main-set clone the
    cleaning waited for, and the sha256 of every parquet file written. It is written last, and
    once.

    Parameters
    ----------
    raw_dir
        The fetch's raw directory.
    out_dir
        A new or empty directory for the cleaned archive.
    span
        ``"tuning"`` (after R) or ``"archive"``, the whole §4.1 span (after K and the main-set
        clone's build).
    state, git_head, before_record
        As :func:`fetch_span`.
    clone_archive
        For the whole span: the main-set clone's cleaned archive, labelled built at ``git_head``
        or at an earlier commit differing from it by §7.8-D2's era freeze alone
        (:func:`~gcpsig.controls.phase4_run.read_clone_label`).
    arm
        ``"primary"`` (GCP's published list) or ``"error_list"`` (§8's arm, the whole span only).

    Raises
    ------
    ContactOrderError
        If the Lock-in clause does not yet allow the span, or the whole span is asked for before
        the main-set clone is shown built, from the main set's fetched days
        (:func:`_main_set_clone_seen`). Raised before any daily file is read.
    ValueError
        If ``span`` is not ``"tuning"`` or ``"archive"``; ``arm`` is not one of
        :data:`CLEAN_ARMS`, or is §8's arm on the tuning set; a clone archive is given for the
        tuning set; ``out_dir`` holds anything; a day of the span is unrequested, failed or absent other
        than as the archive's measured gaps (:func:`completeness_report`); or a file's sha256 is
        not the recorded one.
    """
    if span not in CLEAN_SPANS:
        raise ValueError(f"the cleaning reads the tuning set or the whole span, not {span!r}")
    if arm not in CLEAN_ARMS:
        raise ValueError(f"the cleaning's arms are {sorted(CLEAN_ARMS)}, not {arm!r}")
    if span not in ARM_SPANS[arm]:
        raise ValueError(f"the {arm!r} arm is cleaned over {ARM_SPANS[arm]}, not the {span!r} span")
    spec = CLEAN_ARMS[arm]
    contact = _CONTACT[span]
    require_contact(state, contact)
    clone: dict[str, Any] | None = None
    if span == "archive":
        clone = _main_set_clone_seen(clone_archive, git_head=git_head, raw_dir=Path(raw_dir))
    elif clone_archive is not None:
        raise ValueError("the tuning set's cleaning waits for no clone; pass no clone archive")
    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out} holds files already; the archive is cleaned into a new directory")
    raw = Path(raw_dir)
    report = completeness_report(raw, span)
    blocking = [m for m in report["missing"] if not m["passable"]]
    if blocking:
        shown = ", ".join(f"{m['day']} ({m['status']})" for m in blocking[:10])
        raise ValueError(
            f"the fetch of the {span} span is not cleanable: {shown}"
            + (f" and {len(blocking) - 10} more" if len(blocking) > 10 else "")
        )
    manifest = read_manifest(raw)
    fetched = {day: rec for day in span_days(span) if (rec := manifest.get(day)) and rec.sha256}
    wrong = [
        day.isoformat()
        for day, rec in fetched.items()
        if _sha256(_day_file(raw, day)) != rec.sha256
    ]
    if wrong:
        raise ValueError(f"files whose sha256 is not the fetch's record: {wrong[:10]}")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{out.name}.raw-", dir=out.parent) as staging:
        for day in fetched:
            source = _day_file(raw, day).resolve()
            (Path(staging) / source.name).symlink_to(source)
        cleaned = clean_archive(Path(staging), out, rotten_egg_spec=spec)
    before_record()
    record: dict[str, Any] = {
        "what": (
            "Study 1's cleaned archive (pre-registration §4.1, §4.2), written by one invocation "
            "into a new directory from the fetch's files for the span"
        ),
        "complete": True,
        "span": span,
        "arm": arm,
        "rotten_egg_spec": {"path": str(spec), "sha256": _sha256(spec)},
        "first_day": SPANS[span][0].isoformat(),
        "last_day": SPANS[span][1].isoformat(),
        "git_head": git_head,
        "lock_state": state.as_record(),
        "main_set_clone": clone,
        "fetch_manifest_sha256": _sha256(raw / FETCH_MANIFEST),
        "raw_sha256": {day.isoformat(): rec.sha256 for day, rec in fetched.items()},
        "missing_days": report["missing"],
        # §4.1: "The fetch's completeness report and the cleaning's record cite the file by its
        # SHA-256", and "A listed day the server serves later is fetched and cleaned like any
        # other, and that it was is reported" (amendment 2026-12-08, first entry).
        "days_not_held": report["days_not_held"],
        "listed_days_served": report["listed_days_served"],
        "counts": {
            "days_processed": cleaned.days_processed,
            "days_removed": cleaned.days_removed,
            "days_short": cleaned.days_short,
            "total_seconds": cleaned.total_seconds,
            "total_egg_seconds": cleaned.total_egg_seconds,
            "null_trials": cleaned.null_trials,
            "out_of_bound_trials": cleaned.out_of_bound_trials,
            "out_of_bound_retained_trials": cleaned.out_of_bound_retained_trials,
            "rotten_egg_seconds": cleaned.rotten_egg_seconds,
            "out_of_support_trials": cleaned.out_of_support_trials,
            "leap_seconds_dropped": cleaned.leap_seconds_dropped,
            "unsynchronised_egg_seconds": cleaned.unsynchronised_egg_seconds,
        },
        "out_of_bound": out_of_bound_reading(
            cleaned.out_of_bound_trials, cleaned.out_of_bound_retained_trials
        ),
        "out_of_bound_disclosure": out_of_bound_disclosure(
            cleaned.out_of_bound_trials, cleaned.out_of_bound_retained_trials
        ),
        "years": [summary.to_metadata_dict() for summary in cleaned.years],
        "parquet_sha256": _parquet_digests(out),
    }
    write_exclusive(out / CLEAN_RECORD, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
    return record


def read_clean_record(
    archive_dir: Path, *, span: str, git_head: str, arm: str = "primary"
) -> dict[str, Any]:
    """Return the cleaning's record, refusing it unless it is this span's and arm's, intact.

    It must also be this commit's, or an earlier commit's whose only difference from this one is
    §7.8-D2's era freeze, committed between the cleaning and the reproduction: the era check's
    commit chain, decided by the owner on 2026-12-06
    (:func:`gcpsig.audit.post_lock_freeze.commit_chain_failures`).

    Raises
    ------
    ValueError
        Listing every failure: no record, a record that is not complete, of another span, arm or
        commit (one the chain does not accept), cleaned under a list whose sha256 is not the arm's
        list's now, or whose parquet
        list is not the parquet beside it, by name and sha256; or ``arm`` is not one of
        :data:`CLEAN_ARMS`.
    """
    if arm not in CLEAN_ARMS:
        raise ValueError(f"the cleaning's arms are {sorted(CLEAN_ARMS)}, not {arm!r}")
    path = Path(archive_dir) / CLEAN_RECORD
    if not path.is_file():
        raise ValueError(
            f"{archive_dir} holds no {CLEAN_RECORD}: it was not cleaned by this driver"
        )
    doc = read_record(path)
    failures = []
    if doc.get("complete") is not True:
        failures.append("the record is not complete")
    if doc.get("span") != span:
        failures.append(f"the record is of the {doc.get('span')!r} span, not {span!r}")
    if doc.get("arm") != arm:
        failures.append(f"the record is of the {doc.get('arm')!r} arm, not {arm!r}")
    spec = doc.get("rotten_egg_spec")
    if not isinstance(spec, dict) or spec.get("sha256") != _sha256(CLEAN_ARMS[arm]):
        failures.append(f"it was not cleaned under the {arm!r} arm's list as it stands")
    # Cleaned at this commit, or at an earlier one that differs from it by §7.8-D2's era freeze
    # alone: the era check's commit chain (the owner's decision of 2026-12-06).
    chain = commit_chain_failures(doc.get("git_head"), git_head)
    if chain:
        failures.append(
            f"it was cleaned at {doc.get('git_head')!r}, not at {git_head!r} nor at an earlier "
            f"commit differing from it by the era freeze alone: {'; '.join(chain)}"
        )
    listed = doc.get("parquet_sha256")
    if not isinstance(listed, dict) or not listed:
        failures.append("it lists no parquet")
    elif listed != _parquet_digests(Path(archive_dir)):
        failures.append("the parquet beside it is not the parquet it lists, by name and sha256")
    if failures:
        raise ValueError(f"{path} is not this run's cleaned archive: " + "; ".join(failures))
    return doc


# ---------------------------------------------------------------------------- window coverage


def _seconds(value: Any) -> int:
    """Whole seconds since the epoch of a timestamp a row group's statistics give."""
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        stamp = stamp.tz_localize("UTC")
    return int(stamp.value // 1_000_000_000)


def _epoch(moment: datetime) -> int:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return math.floor(moment.timestamp())


def window_seconds_present(
    processed_dir: Path, windows: Sequence[tuple[datetime, datetime]]
) -> list[int]:
    """Return, for each window ``[start, end]``, the whole seconds at which the archive holds a row.

    A second is held when the cleaned archive has a row stamped with it, for any egg, whatever its
    value: a null trial is a held second (§4.2's null fraction is another reading), an absent
    second is not. Both ends are included, as the registry writes them and the event loader reads
    them. Only the ``timestamp`` column is read, one row group at a time, and only the row groups
    whose statistics overlap a window.
    """
    spans = [(_epoch(start), _epoch(end)) for start, end in windows]
    counts = [0] * len(spans)
    last = [-(2**62)] * len(spans)
    if not spans:
        return counts
    years = sorted(
        {
            year
            for lo, hi in spans
            for year in range(
                datetime.fromtimestamp(lo, timezone.utc).year,
                datetime.fromtimestamp(hi, timezone.utc).year + 1,
            )
        }
    )
    for year in years:
        path = Path(processed_dir) / f"{year}.parquet"
        if not path.exists():
            continue
        parquet = pq.ParquetFile(path)
        column = parquet.schema_arrow.get_field_index("timestamp")
        for group in range(parquet.num_row_groups):
            stats = parquet.metadata.row_group(group).column(column).statistics
            if stats is not None and stats.has_min_max:
                g_lo, g_hi = _seconds(stats.min), _seconds(stats.max)
                hits = [i for i, (lo, hi) in enumerate(spans) if lo <= g_hi and hi >= g_lo]
            else:
                hits = list(range(len(spans)))
            if not hits:
                continue
            stamps = parquet.read_row_group(group, columns=["timestamp"]).column("timestamp")
            seconds = np.unique(
                np.asarray(
                    stamps.cast(pa.timestamp("s", tz=stamps.type.tz), safe=False).cast(pa.int64())
                )
            )
            for i in hits:
                lo, hi = spans[i]
                # Rows are in time order across groups, so a second split between two groups is
                # counted in the first and skipped in the second.
                lo = max(lo, last[i] + 1)
                left = int(np.searchsorted(seconds, lo, side="left"))
                right = int(np.searchsorted(seconds, hi, side="right"))
                if right > left:
                    counts[i] += right - left
                    last[i] = int(seconds[right - 1])
    return counts


def _registered_seconds(start: datetime, end: datetime) -> int:
    return _epoch(end) - _epoch(start) + 1


def window_coverage(
    processed_dir: Path, events: Sequence[EventRecord], reproduction: Phase1Reproduction
) -> list[dict[str, Any]]:
    """Report each event's registered seconds against the seconds the cleaned archive holds.

    The commitment ``s1-phase1-window-coverage-disclosure``: an event scored on only part of its
    registered window must be distinguishable from one scored on all of it. Each row gives the
    event's registered seconds (each window's, both ends included, summed as the recipe
    concatenates its windows), the seconds held (:func:`window_seconds_present`), ``coverage``
    (``"full"``, ``"partial"`` or ``"none"``), and whether check 2 compared it, or why it left it
    out. Disclosure only: it changes no Z.
    """
    pipeline = reproduction.pipeline
    compared = {c.event_id for c in pipeline.compared} if pipeline is not None else set()
    left_out = {e.event_id: e.why for e in pipeline.left_out} if pipeline is not None else {}
    windows = [(event.id, start, end) for event in events for start, end in event.windows]
    present = window_seconds_present(processed_dir, [(s, e) for _, s, e in windows])
    registered: dict[int, int] = {}
    held: dict[int, int] = {}
    for (event_id, start, end), n in zip(windows, present, strict=True):
        registered[event_id] = registered.get(event_id, 0) + _registered_seconds(start, end)
        held[event_id] = held.get(event_id, 0) + n
    rows = []
    for event in events:
        n_reg, n_held = registered.get(event.id, 0), held.get(event.id, 0)
        coverage = "none" if n_held == 0 else ("full" if n_held == n_reg else "partial")
        rows.append(
            {
                "event_id": event.id,
                "recipe_kind": route_recipe(event.recipe).value,
                "seconds_registered": n_reg,
                "seconds_present": n_held,
                "coverage": coverage,
                "compared": event.id in compared,
                "left_out_reason": left_out.get(event.id),
            }
        )
    return rows


# ------------------------------------------------------------------------------ the reproduction


@dataclass(frozen=True)
class Phase1RunResult:
    """What the reproduction's verdict records: §11's report, the coverage, the disclosures."""

    #: :func:`~gcpsig.acquisition.reproduction.reproduction_report`, unchanged.
    reproduction: dict[str, Any]
    #: :func:`window_coverage`'s rows, one per event of check 1, ascending.
    window_coverage: list[dict[str, Any]]
    #: The open questions that bear on a reported number, each with what it touches here.
    disclosures: dict[str, Any]
    #: The inputs, by sha256, and the lock state the step ran under.
    inputs: dict[str, Any]


#: The verdict's disclosure of check 1's departure from GCP's total beside rounding alone (§11,
#: check 1, "this is reported beside the check"), keyed by its registry entry.
ROUNDING_EXCESS_DISCLOSURE: Final[str] = "s1-phase1-check1-rounding-excess-disclosure"


def _disclosures(events: Sequence[EventRecord], reproduction: Phase1Reproduction) -> dict[str, Any]:
    """Return the registry items that bear on a number this step reports, each with its status.

    The Recipe #2 item names the compared Recipe #2 events on which the two formulas' Z differ,
    read from the choice itself (:attr:`~gcpsig.acquisition.reproduction.Recipe2Choice.
    formulas_differ`, the events its tie is counted over), not from the window coverage: a
    window every second of which has a row can still hold a null trial, and on it the formulas
    differ (round 11's finding C3; until 2026-12-07 the list was the partly covered events).

    The rounding item is §11's "reported beside the check" (:data:`ROUNDING_EXCESS_DISCLOSURE`):
    check 1's departure from GCP's total beside rounding alone, as typed fields
    (:class:`~gcpsig.acquisition.reproduction.RoundingExcess`), which the reader re-derives from
    check 1's own figures (round 11's K7 = C4).
    """
    record = reproduction.published_record
    excess = rounding_excess(
        record.composition,
        None if record.composition is None else record.composites[record.composition],
    )
    pipeline = reproduction.pipeline
    choice = pipeline.recipe_2 if pipeline is not None else None
    recipe_2 = [] if choice is None else [e.event_id for e in choice.events]
    differ = [] if choice is None else list(choice.formulas_differ)
    hedged = sorted(event.id for event in events if event.include_hedged)
    return {
        "s1-recipe2-coverage-bias": {
            "status": (
                "decided: amendments 2026-12-04 (second entry) and 2026-12-08 (fourth entry). "
                "Check 2 computes Recipe #2 on clock-time blocks by both formulas, each on its "
                "own source's df, and GCP's published values choose one, a tie going to Bancel "
                "and Nelson 2008's Eq. 4.1; the pipeline report's recipe_2 block gives both, "
                "their dfs and the choice"
            ),
            "compared_recipe_2_events": recipe_2,
            "formulas_differ": differ,
            "what_it_touches": (
                "the pipeline Z of the events in formulas_differ: the recipe's formula divides "
                "each block's sum by the nominal √900 on blocks x regs df, and Eq. 4.1's by √k "
                "over its k measured seconds on one df for each cell holding one, so the two "
                "differ on an event one of whose blocks holds an absent second or a null trial, "
                "whether or not its window is fully covered by row, and through their dfs alone "
                "where an egg measured no second in a block; on the other compared Recipe #2 "
                "events they agree and the choice moves nothing"
            ),
        },
        "s1-hedged-include-verdict": {
            "status": (
                "decided: amendment 2026-12-05. A hedged 'Yes?' in the Include column is an "
                "acceptance with a note, admitted as 'Yes' is"
            ),
            "events": hedged,
            "what_it_touches": (
                "these events are admitted, each with its comment, or 'Yes?' where it has none, "
                "as its note"
            ),
        },
        ROUNDING_EXCESS_DISCLOSURE: {
            "status": (
                "decided: amendment 2026-11-13 (fourth entry). §11, check 1: the departure beyond "
                "rounding alone is reported beside the check, and the band is not moved"
            ),
            "rounding_excess": excess.as_record(),
            "what_it_touches": (
                "nothing check 1 decides: a departure beyond rounding alone means a published "
                "value, or the set GCP's total was computed on, differs from the table's"
            ),
        },
        "s1-clean-archive-output-scope": {
            "status": "open: whether clean_archive is incremental or whole-archive",
            "what_it_touches": (
                "nothing in this run: the archive read was cleaned by one invocation into a new "
                "directory, and its record lists every parquet file in it"
            ),
        },
    }


def _same_fetch(primary: Mapping[str, Any], arm: Mapping[str, Any]) -> None:
    """Refuse the two whole-span cleanings unless they were made from the same fetched bytes.

    §8's error-list arm is the same span cleaned under another list, so the comparison of the
    two is of the lists alone only if both read one fetch: the same fetch manifest, by its
    sha256, and the same file on every day both cleaned (review round 11, O-S3).

    Raises
    ------
    ValueError
        If the records name different fetch manifests, or a day both cleaned from different bytes.
    """
    if primary.get("fetch_manifest_sha256") != arm.get("fetch_manifest_sha256"):
        raise ValueError(
            "the primary cleaning and §8's error-list arm's were not made from one fetch: their "
            "records name different fetch manifests; clean both from the same fetch"
        )
    raw_p, raw_a = primary.get("raw_sha256"), arm.get("raw_sha256")
    if not isinstance(raw_p, dict) or not isinstance(raw_a, dict):
        raise ValueError("a cleaning's record lists no raw file by sha256")
    differ = sorted(day for day in raw_p.keys() & raw_a.keys() if raw_p[day] != raw_a[day])
    if differ:
        raise ValueError(
            "the primary cleaning and §8's error-list arm's read different files on "
            f"{len(differ)} day(s), {differ[:5]}; clean both from the same fetch"
        )


@dataclass(frozen=True)
class PinnedSnapshots:
    """GCP's two pages as §11's checks read them, each the snapshot its pin names.

    Read by :func:`read_pinned_snapshots`, for check 1 before registration
    (:func:`check_published`) and for both checks after K (:func:`reproduce`).
    """

    #: sha256 of the registry snapshot's bytes: :data:`REGISTRY_SNAPSHOT_SHA256`.
    registry_sha256: str
    #: The registry, read with the committed window overrides.
    registry: EventRegistry
    #: The results page, its ``sha256`` the correspondence's pin.
    published: PublishedResults
    #: The committed correspondence (:data:`CORRESPONDENCE_PATH`), which pins the results page.
    correspondence: PublishedCorrespondence


def published_snapshot_pin() -> str:
    """Return the results page's pin: the committed correspondence's ``snapshot_sha256``.

    §11, check 1: "the snapshot of the table it reads is fixed by its sha256 in the lock record".
    The pin is the correspondence's, fixed with the snapshot; K's lock record writes this value
    beside the registry's (:mod:`gcpsig.controls.runners.lock_record`, review round 11, B3).

    Raises
    ------
    ValueError
        If the correspondence pins no snapshot, or cannot be read
        (:func:`~gcpsig.acquisition.reproduction.load_published_correspondence`).
    """
    pin = load_published_correspondence(CORRESPONDENCE_PATH).snapshot_sha256
    if pin is None:
        raise ValueError(f"{CORRESPONDENCE_PATH} pins no results-page snapshot")
    return pin


def read_pinned_snapshots(registry_path: Path, published_path: Path) -> PinnedSnapshots:
    """Read the registry and results-page snapshots, refusing either unless it is the pinned one.

    The registry's pin is :data:`REGISTRY_SNAPSHOT_SHA256` (§4.1); the results page's is the
    committed correspondence's ``snapshot_sha256`` (§11, check 1). Neither page holds an RNG value.

    Raises
    ------
    ValueError
        If either snapshot's sha256 is not its pin, or the correspondence pins none.
    FileNotFoundError
        If a snapshot does not exist.
    """
    registry_sha = _sha256(Path(registry_path))
    if registry_sha != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(
            f"{registry_path}: sha256 {registry_sha} is not the pinned registry snapshot "
            f"{REGISTRY_SNAPSHOT_SHA256}"
        )
    correspondence = load_published_correspondence(CORRESPONDENCE_PATH)
    if correspondence.snapshot_sha256 is None:
        raise ValueError(f"{CORRESPONDENCE_PATH} pins no results-page snapshot")
    published = load_published_results(
        Path(published_path), expected_sha256=correspondence.snapshot_sha256
    )
    return PinnedSnapshots(
        registry_sha256=registry_sha,
        registry=load_event_registry(Path(registry_path)),
        published=published,
        correspondence=correspondence,
    )


def reproduce(
    archive_dir: Path,
    registry_path: Path,
    published_path: Path,
    out_dir: Path,
    *,
    error_list_archive: Path,
    state: LockState,
    git_head: str,
    notes: str = "",
    before_record: Callable[[], None] = _no_check,
) -> Phase1RunResult:
    """Run §11's two checks on the whole span's cleaned archive and write the verdict once.

    The registry snapshot must be the pinned one (:data:`REGISTRY_SNAPSHOT_SHA256`), read with the
    committed window overrides; the results page must be the snapshot the committed correspondence
    is pinned to. Each event of check 1 has its window coverage reported (:func:`window_coverage`).
    Every open item that bears on a number reported is disclosed (:func:`_disclosures`).

    The verdict names the cleaning the checks read by its record's sha256, and §8's error-list
    arm's cleaning of the whole span beside it (``error_list_archive``, :func:`clean_span` with
    ``arm="error_list"``, at this commit or at an earlier one differing from it by §7.8-D2's era
    freeze alone, as :func:`read_clean_record` reads both), which the checks do not read: the
    verdict is what
    releases the arm's runs, and its name for the arm's archive is the one they are held to
    (:func:`read_released_cleaning`). Phase 1's driver makes both cleanings before this step.

    Raises
    ------
    ContactOrderError
        If the Lock-in clause does not allow the main set, or while
        :data:`SECTION_11_TIMING_SETTLED` is false: both before any file is read.
    ValueError
        If the archive is not this driver's whole-span cleaning, made at this commit or at an
        earlier one differing from it by the era freeze alone, or ``error_list_archive`` is not the
        error-list arm's (:func:`read_clean_record`), or the two were not cleaned from the same
        fetched bytes (:func:`_same_fetch`), or a snapshot is not the pinned one.
    FileExistsError
        If the verdict is already written.
    """
    require_contact(state, Contact.MAIN)
    if not SECTION_11_TIMING_SETTLED:
        raise ContactOrderError(
            "§11's whole-archive reproduction is held: SECTION_11_TIMING_SETTLED is false, which "
            "amendment 2026-11-29 (eighth entry) set true: check 2 runs after K, once the main-set "
            "clone is built"
        )
    archive = Path(archive_dir)
    clean_record = read_clean_record(archive, span="archive", git_head=git_head)
    error_list = Path(error_list_archive)
    arm_record = read_clean_record(error_list, span="archive", git_head=git_head, arm="error_list")
    _same_fetch(clean_record, arm_record)
    snapshots = read_pinned_snapshots(registry_path, published_path)
    registry_sha, published = snapshots.registry_sha256, snapshots.published
    correspondence = snapshots.correspondence
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    verdict = out / VERDICT_FILE
    if verdict.exists():
        raise FileExistsError(f"{verdict} is written already; a verdict is written once")
    registry: EventRegistry = snapshots.registry
    # §11, check 2: "The count is taken when check 2 runs, from §4.1's record of the days not
    # held" (amendment 2026-12-08, third entry).
    days_not_held = read_days_not_held()
    reproduction = reproduce_published_result(
        archive, registry, published, correspondence, days_not_held=days_not_held
    )
    by_id = {event.id: event for event in registry.events if event.include_status != "rejected"}
    events = [by_id[i] for i in reproduction.published_record.event_ids]
    coverage = window_coverage(archive, events, reproduction)
    result = Phase1RunResult(
        reproduction=reproduction_report(reproduction),
        window_coverage=coverage,
        disclosures=_disclosures(events, reproduction),
        inputs={
            "registry_sha256": registry_sha,
            "published_sha256": published.sha256,
            "correspondence_sha256": _sha256(CORRESPONDENCE_PATH),
            "clean_record_sha256": _sha256(archive / CLEAN_RECORD),
            "archive": str(archive.resolve()),
            # §8's error-list arm's cleaning, which the checks do not read: named so the arm's runs
            # are held to it as the primary's are (released_cleaning, RELEASED_CLEANING_KEYS).
            "error_list_clean_record_sha256": _sha256(error_list / CLEAN_RECORD),
            "error_list_archive": str(error_list.resolve()),
            # The days the cleaned archive spans, as its record says: what the Phase-1 hold reads
            # against the main set (:func:`phase1_hold_failures`).
            "span": {"first_day": clean_record["first_day"], "last_day": clean_record["last_day"]},
            "out_of_bound_trials": clean_record["counts"]["out_of_bound_trials"],
            "out_of_bound_retained_trials": clean_record["counts"]["out_of_bound_retained_trials"],
            # The record check 2's second reason read, as it stood when the check ran.
            "days_not_held": days_not_held.citation(),
            "lock_state": state.as_record(),
        },
    )
    before_record()
    write_verdict(result, verdict, control_id=CONTROL_ID, notes=notes, git_commit=git_head)
    return result


# ---------------------------------------------------------------------------- reading it back


@dataclass(frozen=True)
class Phase1Reading:
    """A Phase-1 verdict as its reader reads it."""

    #: §11's verdict, re-derived from the two checks' own passes.
    reproduced: bool
    published_record_passed: bool
    #: ``None`` when check 1 identified no composition, so check 2 was not computed.
    pipeline_passed: bool | None
    n_compared: int
    n_left_out: int
    #: Compared events scored on part of their registered window, ascending.
    partly_covered_compared: tuple[int, ...]
    registry_sha256: str
    published_sha256: str
    #: The first and last days of the cleaned archive the checks read.
    first_day: date
    last_day: date
    #: Check 1's departure from GCP's total beside rounding alone, the verdict's disclosure
    #: (:data:`ROUNDING_EXCESS_DISCLOSURE`).
    rounding_excess: RoundingExcess


def _coverage_failures(rows: object, compared: set[int]) -> list[str]:
    if not isinstance(rows, list):
        return ["its window coverage is not a list"]
    failures = []
    seen: set[int] = set()
    for row in rows:
        if not isinstance(row, dict):
            failures.append("a coverage row is not an object")
            continue
        event, reg, held = (
            row.get("event_id"),
            row.get("seconds_registered"),
            row.get("seconds_present"),
        )
        if type(event) is not int or type(reg) is not int or type(held) is not int:
            failures.append(f"coverage row {row!r} does not count in whole seconds")
            continue
        seen.add(event)
        if not 0 <= held <= reg:
            failures.append(f"event {event} holds {held} of {reg} registered seconds")
        expected = "none" if held == 0 else ("full" if held == reg else "partial")
        if row.get("coverage") != expected:
            failures.append(
                f"event {event} reads coverage {row.get('coverage')!r}, not {expected!r}"
            )
        if row.get("compared") is not (event in compared):
            failures.append(
                f"event {event}'s coverage row disagrees with check 2 on its comparison"
            )
    if not compared <= seen:
        failures.append(f"compared events with no coverage row: {sorted(compared - seen)}")
    return failures


def _composite(value: object) -> float:
    """Return a stored composite as a float.

    ``NaN`` for one not computed (written ``null``) or not a number, which no band holds
    (:func:`gcpsig.acquisition.reproduction._within`).
    """
    return float(value) if isinstance(value, int | float) and type(value) is not bool else math.nan


def _rounding_excess_of(record: Mapping[str, Any]) -> RoundingExcess:
    """Return check 1's departure beside rounding alone, from the figures its block stores."""
    named = record.get("composition")
    composites = record.get("composites")
    composition = next((c for c in Composition if c.value == named), None)
    composite = (
        _composite(composites.get(composition.value))
        if composition is not None and isinstance(composites, dict)
        else None
    )
    return rounding_excess(composition, composite)


def _rounding_excess_failures(disclosures: object, record: Mapping[str, Any]) -> list[str]:
    """Return how the verdict's rounding disclosure disagrees with check 1's figures; empty if not.

    The disclosure's typed fields must be those :func:`_rounding_excess_of` re-derives from the
    composition and composites check 1 stored (round 11's K7 = C4).
    """
    if not isinstance(disclosures, dict):
        return ["it records no disclosures"]
    block = disclosures.get(ROUNDING_EXCESS_DISCLOSURE)
    if not isinstance(block, dict) or not isinstance(block.get("rounding_excess"), dict):
        return [f"its disclosures carry no {ROUNDING_EXCESS_DISCLOSURE}"]
    stored = block["rounding_excess"]
    derived = _rounding_excess_of(record).as_record()
    if stored != derived:
        return [f"its rounding disclosure reads {stored!r}; check 1's figures give {derived!r}"]
    return []


def _published_record_failures(record: Mapping[str, Any]) -> list[str]:
    """Return how check 1's ``passed`` disagrees with the figures stored beside it; empty if not.

    Re-derived as :func:`gcpsig.acquisition.reproduction.check_published_record` derives it: the
    count is the 500 published values, a composition returns 7.310 within 0.002 (ΣZ/√n first),
    the accepted events with no published value are the correspondence's (review round 11,
    O-S4 = O-I2), and the same-event rule, read at §11's settings, found no failure (amendment
    2026-12-08, fifth entry).
    """
    count, expected = record.get("count"), record.get("expected_count")
    if type(count) is not int or expected != PUBLISHED_EVENT_COUNT:
        return [f"check 1 does not count its values against {PUBLISHED_EVENT_COUNT}"]
    failures: list[str] = []
    if record.get("count_matches") is not (count == expected):
        failures.append(f"check 1 reads count_matches={record.get('count_matches')!r} on {count}")
    if record.get("total") != PUBLISHED_TOTAL_Z or record.get("band") != PUBLISHED_RECORD_BAND:
        failures.append("check 1 was not read against the published total and its band")
    composites, returns = record.get("composites"), record.get("returns_total")
    if not isinstance(composites, dict) or not isinstance(returns, dict):
        return [*failures, "check 1 records no composites"]
    found = {
        c: _within(_composite(composites.get(c.value)), PUBLISHED_TOTAL_Z, PUBLISHED_RECORD_BAND)
        for c in Composition
    }
    for c, within in found.items():
        if returns.get(c.value) is not within:
            failures.append(f"check 1's {c.value} composite reads returns_total, not {within}")
    composition = next((c.value for c in Composition if found[c]), None)
    if record.get("composition") != composition:
        failures.append(
            f"check 1 names {record.get('composition')!r}, its composites {composition}"
        )
    without = record.get("accepted_without_published_z")
    correspondence = record.get("correspondence")
    named = (
        correspondence.get("accepted_without_published_value")
        if isinstance(correspondence, dict)
        else None
    )
    if not (isinstance(without, list) and isinstance(named, list)) or not all(
        type(i) is int for i in [*without, *named]
    ):
        return [*failures, "check 1 does not list its events without a value against the names"]
    same_event = record.get("same_event")
    rule = same_event.get("rule") if isinstance(same_event, dict) else None
    same_event_failures = same_event.get("failures") if isinstance(same_event, dict) else None
    if rule != {
        "min_word": SAME_EVENT_MIN_WORD,
        "prefix": SAME_EVENT_PREFIX,
        "slack_days": SAME_EVENT_SLACK_DAYS,
    } or not isinstance(same_event_failures, list):
        return [*failures, "check 1 does not record the same-event rule at §11's settings"]
    derived = (
        count == expected
        and composition is not None
        and set(without) == set(named)
        and not same_event_failures
    )
    if record.get("passed") is not derived:
        failures.append(
            f"check 1 reads passed={record.get('passed')!r}; its figures give {derived}"
        )
    return failures


#: The reason classes a left-out registry event may carry (§11, check 2's three reasons).
_LEFT_OUT_CLASSES: Final[frozenset[str]] = frozenset(reason.value for reason in LeaveOutReason)


def _pipeline_failures(pipeline: Mapping[str, Any]) -> list[str]:
    """Return how check 2's ``passed`` disagrees with the figures stored beside it; empty if not.

    Its compared events are objects with whole registry numbers and its omissions a list, each
    registry event's with one of §11's three reason classes and each of check 1's table-only
    events with none; it passes only on a compared event at least, the two composites within its
    band, 0.05, and at least :data:`~gcpsig.acquisition.reproduction.PIPELINE_FLOOR_PERCENT`% of
    the events the first two reasons leave compared, rounded up, as
    :func:`gcpsig.acquisition.reproduction.check_pipeline_against_published` reads them (review
    round 11, O-S4 = O-I2; the floor, amendment 2026-12-08, third entry). The floor's count is
    re-derived from the events listed: the compared ones and those left out for no usable
    statistic.
    """
    failures: list[str] = []
    compared, left_out = pipeline.get("compared"), pipeline.get("left_out")
    if not isinstance(compared, list) or not all(
        isinstance(c, dict) and type(c.get("event_id")) is int for c in compared
    ):
        failures.append("check 2's compared events are not a list of events by number")
    if not isinstance(left_out, list) or not all(
        isinstance(e, dict)
        and (
            (type(e.get("event_id")) is int and e.get("reason_class") in _LEFT_OUT_CLASSES)
            or (e.get("event_id") is None and e.get("reason_class") is None)
        )
        for e in left_out
    ):
        failures.append(
            "check 2's events left out are not a list of registry events each with one of the "
            "three reasons, and table rows with none"
        )
    if failures or not isinstance(compared, list) or not isinstance(left_out, list):
        return failures
    if pipeline.get("band") != PIPELINE_BAND:
        failures.append(f"check 2 was not read against its band, {PIPELINE_BAND}")
    if pipeline.get("floor_percent") != PIPELINE_FLOOR_PERCENT:
        failures.append(f"check 2 was not read against its floor, {PIPELINE_FLOOR_PERCENT}%")
    n_eligible = len(compared) + sum(
        e["reason_class"] == LeaveOutReason.NO_USABLE_STATISTIC.value for e in left_out
    )
    floor = pipeline_floor(n_eligible)
    if pipeline.get("n_eligible") != n_eligible or pipeline.get("floor") != floor:
        failures.append(
            f"check 2 reads {pipeline.get('floor')!r} of {pipeline.get('n_eligible')!r} events; "
            f"its events give {floor} of {n_eligible}"
        )
    within = _within(
        _composite(pipeline.get("pipeline_composite")),
        _composite(pipeline.get("published_composite")),
        PIPELINE_BAND,
    )
    if pipeline.get("within_band") is not within:
        failures.append(f"check 2 reads within_band={pipeline.get('within_band')!r}, not {within}")
    derived = bool(compared) and within and len(compared) >= floor
    if pipeline.get("passed") is not derived:
        failures.append(
            f"check 2 reads passed={pipeline.get('passed')!r} on {len(compared)} compared events "
            f"of a floor of {floor}; its figures give {derived}"
        )
    return failures


def _span_of(inputs: Mapping[str, Any]) -> tuple[date, date] | None:
    """Return the verdict's span, ``(first_day, last_day)``, or ``None`` unless two ordered dates."""
    span = inputs.get("span")
    if not isinstance(span, dict):
        return None
    first, last = span.get("first_day"), span.get("last_day")
    if not isinstance(first, str) or not isinstance(last, str):
        return None
    try:
        days = date.fromisoformat(first), date.fromisoformat(last)
    except ValueError:
        return None
    return days if days[0] <= days[1] else None


def phase1_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every way ``envelope`` is not a Phase-1 verdict this module wrote; empty if it is.

    Its control id is :data:`CONTROL_ID` and its commit a full hash; its inputs are the pinned
    snapshots and the cleaned archive's span, two ordered ISO dates; each check's ``passed`` is
    the one the figures stored beside it give (:func:`_published_record_failures`,
    :func:`_pipeline_failures`), and ``reproduced`` the two passes combined; its disclosure of
    check 1's departure beside rounding alone is the one check 1's figures give
    (:func:`_rounding_excess_failures`); and every coverage
    row counts whole seconds, reads the coverage its counts give, and agrees with check 2 on
    whether the event was compared, with a row for every compared event. A malformed block is a
    failure listed here, never an exception, so the hold refuses it by its own type.
    """
    failures: list[str] = []
    if envelope.get("control_id") != CONTROL_ID:
        failures.append(f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}")
    if not _COMMIT_HEX.fullmatch(str(envelope.get("git_commit"))):
        failures.append(f"its commit {envelope.get('git_commit')!r} is not a full hash")
    result = envelope.get("result")
    if not isinstance(result, dict):
        return [*failures, "it has no result"]
    inputs = result.get("inputs")
    if not isinstance(inputs, dict):
        return [*failures, "it records no inputs"]
    if inputs.get("registry_sha256") != REGISTRY_SNAPSHOT_SHA256:
        failures.append("its registry is not the pinned snapshot")
    pin = load_published_correspondence(CORRESPONDENCE_PATH).snapshot_sha256
    if pin is None or inputs.get("published_sha256") != pin:
        failures.append("its results page is not the snapshot the correspondence is pinned to")
    if _span_of(inputs) is None:
        failures.append(f"its span {inputs.get('span')!r} is not two ordered ISO dates")
    report = result.get("reproduction")
    if not isinstance(report, dict) or not isinstance(report.get("published_record"), dict):
        return [*failures, "it carries no reproduction report"]
    record = report["published_record"]
    pipeline = report.get("pipeline")
    if pipeline is not None and not isinstance(pipeline, dict):
        return [*failures, "its check 2 is not an object"]
    failures.extend(_published_record_failures(record))
    failures.extend(_rounding_excess_failures(result.get("disclosures"), record))
    if pipeline is not None:
        failures.extend(_pipeline_failures(pipeline))
        # Check 2's second reason read §4.1's record of the days not held as it stood when the
        # check ran; the verdict names that record, and its check 2 must have read the same one.
        cited = inputs.get("days_not_held")
        sha = cited.get("sha256") if isinstance(cited, dict) else None
        if not isinstance(sha, str) or pipeline.get("days_not_held_sha256") != sha:
            failures.append(
                "its check 2 did not read the record of the days not held its inputs name"
            )
    derived = (
        record.get("passed") is True and pipeline is not None and pipeline.get("passed") is True
    )
    if report.get("reproduced") is not derived:
        failures.append(
            f"it reads reproduced={report.get('reproduced')!r} where its two checks give {derived}"
        )
    rows = (pipeline or {}).get("compared", [])
    compared = {
        c["event_id"]
        for c in (rows if isinstance(rows, list) else [])
        if isinstance(c, dict) and type(c.get("event_id")) is int
    }
    failures.extend(_coverage_failures(result.get("window_coverage"), compared))
    return failures


def read_phase1_verdict(envelope: Mapping[str, Any]) -> Phase1Reading:
    """Read a Phase-1 verdict, refusing one :func:`phase1_verdict_failures` faults.

    Raises
    ------
    ValueError
        Listing every failure.
    """
    failures = phase1_verdict_failures(envelope)
    if failures:
        raise ValueError("not a Phase-1 verdict: " + "; ".join(failures))
    result = envelope["result"]
    report = result["reproduction"]
    pipeline = report["pipeline"]
    coverage = result["window_coverage"]
    span = _span_of(result["inputs"])
    if span is None:  # pragma: no cover -- phase1_verdict_failures refused it above
        raise ValueError("not a Phase-1 verdict: it records no span")
    return Phase1Reading(
        reproduced=bool(report["reproduced"]),
        published_record_passed=bool(report["published_record"]["passed"]),
        pipeline_passed=None if pipeline is None else bool(pipeline["passed"]),
        n_compared=0 if pipeline is None else len(pipeline["compared"]),
        n_left_out=0 if pipeline is None else len(pipeline["left_out"]),
        partly_covered_compared=tuple(
            sorted(
                row["event_id"] for row in coverage if row["compared"] and row["coverage"] != "full"
            )
        ),
        registry_sha256=str(result["inputs"]["registry_sha256"]),
        published_sha256=str(result["inputs"]["published_sha256"]),
        first_day=span[0],
        last_day=span[1],
        rounding_excess=_rounding_excess_of(report["published_record"]),
    )


# --------------------------------------------------------------- check 1, before registration

#: The record of check 1's own step, run before registration: its own control id, so no other
#: record reads as it.
CHECK_PUBLISHED_CONTROL_ID: Final[str] = "phase1_check_published"
#: That record, under its output directory.
CHECK_PUBLISHED_FILE: Final[str] = f"{CHECK_PUBLISHED_CONTROL_ID}.json"


@dataclass(frozen=True)
class PublishedCheck:
    """One check the pre-registration step runs on GCP's two pinned pages.

    ``run`` returns the check's block, with its ``passed``, as the record carries it; ``failures``
    lists each way a stored block's ``passed`` disagrees with the figures stored beside it, so the
    record's reader re-derives it rather than trusting it.
    """

    #: The key the record gives the block.
    name: str
    run: Callable[[PinnedSnapshots], dict[str, Any]]
    failures: Callable[[Mapping[str, Any]], list[str]]


def _published_record_block(snapshots: PinnedSnapshots) -> dict[str, Any]:
    """§11's check 1 on the two pinned pages, as the reproduction's verdict carries it too."""
    return published_record_report(
        check_published_record(snapshots.published, snapshots.registry, snapshots.correspondence)
    )


#: The checks :func:`check_published` runs, in order, each under its own key in the record. §11's
#: check 1 is the only one. A check the protocol adds on the two pages (round 11's B4, each named
#: renumbering verified against both snapshots, is in amendment drafting) is one more entry here:
#: the record's ``passed`` is every check's, and its reader re-derives each.
PUBLISHED_CHECKS: Final[tuple[PublishedCheck, ...]] = (
    PublishedCheck("published_record", _published_record_block, _published_record_failures),
)


@dataclass(frozen=True)
class CheckPublishedResult:
    """What check 1's pre-registration record carries."""

    #: Every check of :data:`PUBLISHED_CHECKS` passed.
    passed: bool
    #: Each check's block, by its name.
    checks: dict[str, dict[str, Any]]
    #: The pre-registration's header recorded no R at the step's commit, as committed: the run is
    #: §11's "run before this document is registered". At R itself the header is still a draft.
    before_registration: bool
    #: The two snapshots and the correspondence, by sha256, and the lock state the step ran under.
    inputs: dict[str, Any]


def check_published(
    registry_path: Path,
    published_path: Path,
    out_dir: Path,
    *,
    state: LockState,
    git_head: str,
    notes: str = "",
    before_record: Callable[[], None] = _no_check,
) -> CheckPublishedResult:
    """Run §11's check 1 on the two pinned snapshots and write its record once.

    §11, check 1: "This check reads GCP's published results and no RNG data. It is run before this
    document is registered, and the snapshot of the table it reads is fixed by its sha256 in the
    lock record. If it fails, the event list or the composition is not GCP's, and the difference
    is resolved by amendment before registration." Its only production caller had been
    :func:`reproduce`, which runs after K, so nothing ran it before registration; its one run was
    by hand, on 2026-11-13 (review round 11, B3 = F-K1). This step reads the registry and the
    results page, each refused unless it is the pinned snapshot (:func:`read_pinned_snapshots`),
    and no archive file, so the Lock-in clause's order does not hold it: it runs in a draft. It
    reads the correspondence from ``configs/``, which is held to K once K is in the step's history
    (:func:`configs_failures`, review round 11, C1). The record says whether it ran before
    registration, and is written whether the check passes or fails, for the failure is diagnosed
    from it.

    Raises
    ------
    ContactOrderError
        If K is in the step's history and ``configs/`` is not K's.
    ValueError
        If a snapshot is not the pinned one, or the correspondence pins none.
    FileNotFoundError
        If a snapshot does not exist.
    FileExistsError
        If the record is written already.
    """
    moved = configs_failures(state)
    if moved:
        raise ContactOrderError("; ".join(moved))
    snapshots = read_pinned_snapshots(registry_path, published_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / CHECK_PUBLISHED_FILE
    if target.exists():
        raise FileExistsError(f"{target} is written already; the record is written once")
    checks = {check.name: check.run(snapshots) for check in PUBLISHED_CHECKS}
    result = CheckPublishedResult(
        passed=all(block["passed"] is True for block in checks.values()),
        checks=checks,
        before_registration=state.registration_commit is None and not state.registration_unreadable,
        inputs={
            "registry_sha256": snapshots.registry_sha256,
            "published_sha256": snapshots.published.sha256,
            "correspondence_sha256": _sha256(CORRESPONDENCE_PATH),
            "lock_state": state.as_record(),
        },
    )
    before_record()
    write_verdict(
        result, target, control_id=CHECK_PUBLISHED_CONTROL_ID, notes=notes, git_commit=git_head
    )
    return result


def _before_registration(lock_state: object) -> bool | None:
    """Whether a recorded lock state is a draft's: no R, and none unreadable; ``None`` if malformed."""
    if not isinstance(lock_state, dict):
        return None
    r, unreadable = lock_state.get("registration_commit"), lock_state.get("registration_unreadable")
    if not isinstance(unreadable, bool) or not (r is None or isinstance(r, str)):
        return None
    return r is None and not unreadable


@dataclass(frozen=True)
class CheckPublishedReading:
    """Check 1's pre-registration record as its reader reads it."""

    #: Every check passed, re-derived from each check's figures.
    passed: bool
    before_registration: bool
    #: The commit the step ran at.
    git_commit: str
    registry_sha256: str
    published_sha256: str
    #: Check 1's figures: the values it composed, and the composition that returns the total.
    count: int
    composition: str | None


def check_published_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every way ``envelope`` is not a record :func:`check_published` wrote; empty if it is.

    Its control id is :data:`CHECK_PUBLISHED_CONTROL_ID` and its commit a full hash; its inputs are
    the pinned snapshots; it holds a block for each check of :data:`PUBLISHED_CHECKS` and no other,
    each ``passed`` the one its figures give, the record's ``passed`` every check's; and its
    ``before_registration`` is what its lock state gives. A malformed block is a failure listed
    here, never an exception.
    """
    failures: list[str] = []
    if envelope.get("control_id") != CHECK_PUBLISHED_CONTROL_ID:
        failures.append(
            f"its control id is {envelope.get('control_id')!r}, not {CHECK_PUBLISHED_CONTROL_ID!r}"
        )
    if not _COMMIT_HEX.fullmatch(str(envelope.get("git_commit"))):
        failures.append(f"its commit {envelope.get('git_commit')!r} is not a full hash")
    result = envelope.get("result")
    if not isinstance(result, dict):
        return [*failures, "it has no result"]
    inputs = result.get("inputs")
    if not isinstance(inputs, dict):
        return [*failures, "it records no inputs"]
    if inputs.get("registry_sha256") != REGISTRY_SNAPSHOT_SHA256:
        failures.append("its registry is not the pinned snapshot")
    pin = load_published_correspondence(CORRESPONDENCE_PATH).snapshot_sha256
    if pin is None or inputs.get("published_sha256") != pin:
        failures.append("its results page is not the snapshot the correspondence is pinned to")
    before = _before_registration(inputs.get("lock_state"))
    if before is None or result.get("before_registration") is not before:
        failures.append(
            f"it reads before_registration={result.get('before_registration')!r} where its lock "
            f"state gives {before}"
        )
    checks = result.get("checks")
    names = [check.name for check in PUBLISHED_CHECKS]
    if not isinstance(checks, dict) or sorted(checks) != sorted(names):
        return [*failures, f"its checks are not {names}"]
    for check in PUBLISHED_CHECKS:
        block = checks[check.name]
        if not isinstance(block, dict):
            failures.append(f"its {check.name} block is not an object")
            continue
        failures.extend(check.failures(block))
    derived = all(isinstance(b, dict) and b.get("passed") is True for b in checks.values())
    if result.get("passed") is not derived:
        failures.append(f"it reads passed={result.get('passed')!r} where its checks give {derived}")
    return failures


def read_check_published(envelope: Mapping[str, Any]) -> CheckPublishedReading:
    """Read check 1's pre-registration record, refusing one :func:`check_published_failures` faults.

    Raises
    ------
    ValueError
        Listing every failure.
    """
    failures = check_published_failures(envelope)
    if failures:
        raise ValueError("not check 1's record: " + "; ".join(failures))
    result = envelope["result"]
    record = result["checks"]["published_record"]
    return CheckPublishedReading(
        passed=bool(result["passed"]),
        before_registration=bool(result["before_registration"]),
        git_commit=str(envelope["git_commit"]),
        registry_sha256=str(result["inputs"]["registry_sha256"]),
        published_sha256=str(result["inputs"]["published_sha256"]),
        count=int(record["count"]),
        composition=record.get("composition"),
    )


# ---------------------------------------------------------------------------- the Phase-1 hold


def phase1_hold_failures(envelope: Mapping[str, Any] | None, *, git_head: str) -> list[str]:
    """Return each reason the Phase-1 hold does not release a real run at ``git_head``.

    The hold releases on a verdict :func:`phase1_verdict_failures` finds nothing wrong with, that
    reads ``reproduced`` (§11: "Reproduced means that two checks both pass"), that was written at
    ``git_head``, the commit of the run asking, and whose archive covers the main set,
    :data:`gcpsig.config.MAIN_SET`, the span the real runs of Phases 3-5 read (§4.3). A verdict
    over a shorter span is a dry run's, on a synthetic archive. ``None`` is no verdict, and is
    refused. Empty if the hold releases.
    """
    if envelope is None:
        return [
            "no Phase-1 verdict was given: a real run reads the archive only after §11's two "
            "checks have passed (the Phase-1 hold)"
        ]
    failures = phase1_verdict_failures(envelope)
    if failures:
        return [f"it is not a Phase-1 verdict: {failure}" for failure in failures]
    reading = read_phase1_verdict(envelope)
    if not reading.reproduced:
        failures.append(
            f"it reads reproduced=False (check 1 {reading.published_record_passed}, check 2 "
            f"{reading.pipeline_passed}): §11's failure is a Phase 1 hold"
        )
    if envelope.get("git_commit") != git_head:
        failures.append(
            f"it was written at {envelope.get('git_commit')!r}, not at this run's commit "
            f"{git_head!r}"
        )
    first, last = MAIN_SET
    if reading.first_day > first or reading.last_day < last:
        failures.append(
            f"its archive spans {reading.first_day} to {reading.last_day}, which does not cover "
            f"the main set, {first} to {last}: a dry run's verdict releases no real run"
        )
    return failures


def require_reproduced(verdict: Path | None, *, git_head: str) -> dict[str, Any]:
    """Hold a real run of Phases 3-5 unless ``verdict`` is a reproduced Phase-1 verdict for it.

    Called by a real-archive driver before its first read of an archive file, with the path of the
    Phase-1 verdict (:data:`VERDICT_FILE`, as ``scripts/study1_phase1_run.py reproduce`` writes it)
    and the commit the run's records will name. The file is read as the verdict directory reads
    one (:func:`gcpsig.controls.runners._verdict.read_verdict_envelope`) and judged by
    :func:`phase1_hold_failures`.

    Returns
    -------
    dict
        What the run's record carries of the verdict it was released on: its resolved path and
        sha256, its commit and its archive's span.

    Raises
    ------
    Phase1HoldError
        If ``verdict`` is ``None``, is not a readable verdict file, or the hold does not release
        on it, with every reason listed. Nothing else is raised for a verdict, so a caller can
        tell the hold from its own refusals by type.
    """
    if verdict is None:
        raise Phase1HoldError(
            "the Phase-1 hold: " + "; ".join(phase1_hold_failures(None, git_head=git_head))
        )
    path = Path(verdict)
    try:
        envelope = read_verdict_envelope(path)
    except (OSError, ValueError) as unreadable:
        raise Phase1HoldError(
            f"the Phase-1 hold: {path} is not a readable verdict file ({unreadable})"
        ) from None
    failures = phase1_hold_failures(envelope, git_head=git_head)
    if failures:
        raise Phase1HoldError(f"the Phase-1 hold: {path}: " + "; ".join(failures))
    reading = read_phase1_verdict(envelope)
    return {
        "verdict": str(path.resolve()),
        "sha256": _sha256(path),
        "git_commit": str(envelope["git_commit"]),
        "first_day": reading.first_day.isoformat(),
        "last_day": reading.last_day.isoformat(),
    }


def clean_record_sha256(archive: Path) -> str | None:
    """Return the sha256 of the Phase-1 clean record in ``archive``; ``None`` where it has none."""
    path = Path(archive) / CLEAN_RECORD
    return _sha256(path) if path.is_file() else None


def released_cleaning(phase1_seen: Mapping[str, Any], *, arm: str = "primary") -> str:
    """Return the sha256 of ``arm``'s cleaning record the Phase-1 verdict that released a run names.

    Phase 1 names them among its verdict's inputs (:data:`RELEASED_CLEANING_KEYS`, written by
    :func:`reproduce`): ``clean_record_sha256``, the record of the cleaning its two checks read, for
    the primary analysis; ``error_list_clean_record_sha256``, §8's error-list arm's cleaning, which
    the checks do not read (2026-12-06). The verdict is read again at the path the hold resolved,
    and must be the bytes the hold released the run on, by sha256 (``phase1_seen``, what
    :func:`require_reproduced` returned), so the name read is the released verdict's. Moved here
    from :mod:`gcpsig.controls.phase4_run` on 2026-12-06, so that Phases 3 and 5 read it too.

    Raises
    ------
    ValueError
        If ``arm`` is not one of :data:`CLEAN_ARMS`, the verdict's bytes are not the ones the hold
        released the run on, or it names no cleaning record for ``arm`` by sha256.
    """
    if arm not in RELEASED_CLEANING_KEYS:
        raise ValueError(f"the cleaning's arms are {sorted(RELEASED_CLEANING_KEYS)}, not {arm!r}")
    path = Path(str(phase1_seen.get("verdict")))
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != phase1_seen.get("sha256"):
        raise ValueError(f"{path} is not the Phase-1 verdict the hold released the run on")
    result = json.loads(data).get("result")
    inputs = result.get("inputs") if isinstance(result, dict) else None
    key = RELEASED_CLEANING_KEYS[arm]
    named = inputs.get(key) if isinstance(inputs, dict) else None
    if not isinstance(named, str) or _SHA256_HEX.fullmatch(named) is None:
        raise ValueError(f"the Phase-1 verdict {path} names no {arm} cleaning record: {named!r}")
    return named


def read_released_cleaning(
    archive: Path, *, git_head: str, phase1_seen: Mapping[str, Any], arm: str = "primary"
) -> dict[str, Any]:
    """Read a released run's archive as the cleaning Phase 1 named for ``arm``; what a record carries.

    The archive a real run of Phases 3-5 reads is the one Phase 1 cleans for the primary analysis,
    or for §8's error-list arm the one Phase 1 cleans under the arm's list: the whole §4.1 span
    (:func:`clean_span` with ``span="archive"`` and ``arm``), at ``git_head`` or at an earlier
    commit differing from it by §7.8-D2's era freeze alone, its parquet the parquet its record
    lists, by name and sha256 (:func:`read_clean_record`). And it is the
    cleaning the Phase-1 verdict that released the run names for that arm, by its record's sha256
    (:func:`released_cleaning`): for the primary analysis, the cleaning §11's checks read; so a
    valid cleaning other than that one is refused too. Called after the hold
    (:func:`require_reproduced`) and before the archive's first read; a dry run, which the hold lets
    through without a verdict, is not called for. Moved here from
    :func:`gcpsig.controls.phase4_run._phase1_cleaning_seen` on 2026-12-06; ``arm`` added the same
    day.

    Returns
    -------
    dict
        What a record carries of the cleaning: its record's sha256, its span, arm, commit and days.

    Raises
    ------
    ValueError
        If ``arm`` is not one of :data:`CLEAN_ARMS`; if the archive holds no cleaning record, or one
        :func:`read_clean_record` refuses: not complete, of another span, arm or commit, under
        another list, or beside parquet it does not list; or if the record is not the one the
        releasing verdict names for ``arm``, or that verdict names none, or is not the bytes the
        hold released the run on.
    """
    record = read_clean_record(archive, span="archive", git_head=git_head, arm=arm)
    record_sha256 = clean_record_sha256(archive)
    named = released_cleaning(phase1_seen, arm=arm)
    if record_sha256 != named:
        raise ValueError(
            f"{archive}'s cleaning record is {record_sha256!r}, and the Phase-1 verdict that released "
            f"the run names the {arm} cleaning whose record is {named}"
        )
    return {
        "record_sha256": record_sha256,
        "span": record["span"],
        "arm": record["arm"],
        "git_head": record["git_head"],
        "first_day": record.get("first_day"),
        "last_day": record.get("last_day"),
    }


# ------------------------------------------------------------------ §6.6's day-of-year diagnostic


def day_of_year_construction() -> dict[str, Any]:
    """Return the diagnostic's construction as its record states it.

    The owner's three choices, the tolerances and the window's reach
    (:mod:`gcpsig.acquisition.day_of_year`).
    """
    return {
        "baseline": BASELINE,
        "cluster": CLUSTER,
        "reading": READING,
        "tolerances": dict(TOLERANCES),
        "window_reach_days": WINDOW_REACH_DAYS,
    }


def departure_record(departure: Departure) -> dict[str, Any]:
    """Return ``departure`` in plain JSON types: intervals as lists, seasons by their year's text."""
    return {
        "ratio_departure": departure.ratio_departure,
        "ratio_interval": list(departure.ratio_interval),
        "estimate": departure.estimate,
        "interval": list(departure.interval),
        "standard_error": departure.standard_error,
        "window_days": departure.window_days,
        "window_seconds": departure.window_seconds,
        "baseline_days": departure.baseline_days,
        "baseline_seconds": departure.baseline_seconds,
        "readings": dict(departure.readings),
        "by_season": {str(season): value for season, value in departure.by_season.items()},
    }


@dataclass(frozen=True)
class DayOfYearResult:
    """§6.6's day-of-year diagnostic as its record holds it, in plain JSON types."""

    #: :data:`DAY_OF_YEAR_DECIDES`.
    decides: str
    #: The days read, the main set's (§4.3): ``first_day`` and ``last_day``.
    span: dict[str, str]
    #: A_W, K's ``day_of_year.fixed_date_unit``.
    fixed_date_unit: float
    #: :func:`day_of_year_construction`.
    construction: dict[str, Any]
    #: :func:`departure_record` of :func:`~gcpsig.acquisition.day_of_year.new_year_departure`.
    departure: dict[str, Any]
    #: :func:`~gcpsig.acquisition.day_of_year.calendar_profile`, a row a calendar date.
    calendar_profile: list[dict[str, Any]]
    #: The span's days on which no egg reports a second, left out of both sides.
    days_unreported: list[str]
    #: The archive, K's file and the lock state the step read.
    inputs: dict[str, Any]


def day_of_year_diagnostic(
    archive_dir: Path,
    out_dir: Path,
    *,
    phase1_verdict: Path | None,
    registered_path: Path,
    state: LockState,
    git_head: str,
    notes: str = "",
    before_record: Callable[[], None] = _no_check,
) -> DayOfYearResult:
    """Run §6.6's day-of-year diagnostic on the whole span's primary cleaning; write its record once.

    §6.6, "Also reported, deciding nothing — the real archive's day-of-year structure": "a
    label-free Phase-1 profile" of the archive by calendar date (amendment 2026-10-21, second
    entry), built in :mod:`gcpsig.acquisition.day_of_year` and called here, its own step of Phase
    1's driver with its own record (the owner's decision of 2026-12-06,
    ``docs/preregistration_design_notes.md`` fourth entry, item 1; the rejected alternatives were a
    field of Phase 4's verdict and a script without these checks). In order, each before the
    archive's first trial value is read:

    1. **The contact order**: the main set's files after K (:func:`require_contact`).
    2. **Written once**: a record already under ``out_dir`` is refused.
    3. **A_W** is K's: ``day_of_year.fixed_date_unit`` of ``registered_path``
       (:func:`gcpsig.registered.load_registered`), the one route §7.8-D3 lets the anchor-derived
       unit reach the real-data path.
    4. **The Phase-1 hold** (:func:`require_reproduced`): a reproduced verdict at this commit
       covering the main set, as the real runs of Phases 3–5 are held, since the cleaning a released
       run reads is the one that verdict names.
    5. **The cleaning**: ``archive_dir`` is Phase 1's primary cleaning of the whole span, made at
       this commit or at an earlier one differing from it by §7.8-D2's era freeze alone, and the
       one the verdict names (:func:`read_released_cleaning`).

    Then it reads the main set's days (:data:`gcpsig.config.MAIN_SET`, §4.3;
    :func:`~gcpsig.acquisition.day_of_year.archive_day_statistics`, which reads trial values alone
    and no event label), and writes the departure and the calendar profile with the record's
    commit, the verdict and the cleaning it was released on.

    Raises
    ------
    ContactOrderError
        If the Lock-in clause does not allow the main set; :class:`Phase1HoldError` if the hold
        does not release the step.
    FileExistsError
        If the record is written already.
    FileNotFoundError
        If ``registered_path`` does not exist (pre-lock, the repository's own is absent by design).
    ValueError
        If K's file does not validate (:class:`~gcpsig.registered.RegisteredValuesError`), the
        archive is not the released primary cleaning, or a side of the departure holds fewer than
        two days.
    """
    require_contact(state, Contact.MAIN)
    out = Path(out_dir)
    record = out / DAY_OF_YEAR_FILE
    if record.exists():
        raise FileExistsError(
            f"{record} is written already; the diagnostic's record is written once"
        )
    registered = Path(registered_path)
    unit = load_registered(registered).day_of_year.fixed_date_unit
    seen = require_reproduced(phase1_verdict, git_head=git_head)
    archive = Path(archive_dir)
    cleaning = read_released_cleaning(archive, git_head=git_head, phase1_seen=seen, arm="primary")
    first, last = MAIN_SET
    days = archive_day_statistics(archive, first, last)
    departure = new_year_departure(days, fixed_date_unit=unit)
    result = DayOfYearResult(
        decides=DAY_OF_YEAR_DECIDES,
        span={"first_day": first.isoformat(), "last_day": last.isoformat()},
        fixed_date_unit=unit,
        construction=day_of_year_construction(),
        departure=departure_record(departure),
        calendar_profile=[
            {"month": month, "day": day, "mean_sq": mean, "n_seconds": seconds, "n_days": n_days}
            for (month, day), (mean, seconds, n_days) in calendar_profile(days).items()
        ],
        days_unreported=[d.day.isoformat() for d in days if d.n_seconds == 0],
        inputs={
            "archive": str(archive.resolve()),
            "registered": {"path": str(registered.resolve()), "sha256": _sha256(registered)},
            "lock_state": state.as_record(),
        },
    )
    out.mkdir(parents=True, exist_ok=True)
    before_record()
    write_verdict(
        result,
        record,
        control_id=DAY_OF_YEAR_CONTROL_ID,
        notes=notes,
        git_commit=git_head,
        extra={"phase1_verdict": seen, "phase1_cleaning": {"primary": cleaning}},
    )
    return result


# ------------------------------------------------------------------------------------ the status


def run_status(
    *,
    raw_dir: Path | None = None,
    archive_dir: Path | None = None,
    out_dir: Path | None = None,
    state: LockState | None = None,
) -> dict[str, Any]:
    """Return what is recorded: the lock state, the fetch's completeness, the cleaning, the verdict.

    Reads the manifest, the records and the verdict, and no trial value.
    """
    status: dict[str, Any] = {}
    if state is not None:
        status["lock_state"] = state.as_record()
        status["allowed"] = {c.value: not contact_failures(state, c) for c in Contact}
        status["section_11_timing_settled"] = SECTION_11_TIMING_SETTLED
    if raw_dir is not None:
        whole = completeness_report(Path(raw_dir), "archive")
        status["fetch"] = {key: value for key, value in whole.items() if key != "missing"}
        status["fetch"]["missing"] = whole["missing"][:50]
    if archive_dir is not None:
        path = Path(archive_dir) / CLEAN_RECORD
        if path.is_file():
            doc = read_record(path)
            status["clean"] = {
                key: doc.get(key)
                for key in (
                    "span",
                    "arm",
                    "complete",
                    "git_head",
                    "counts",
                    "out_of_bound_disclosure",
                )
            }
        else:
            status["clean"] = None
    if out_dir is not None:
        verdict = Path(out_dir) / VERDICT_FILE
        status["verdict"] = str(verdict) if verdict.is_file() else None
    return status


__all__ = [
    "ARM_SPANS",
    "CLEAN_ARMS",
    "CLEAN_RECORD",
    "CLEAN_SPANS",
    "CONTROL_ID",
    "CORRESPONDENCE_PATH",
    "DAYS_NOT_HELD_PATH",
    "DAY_OF_YEAR_CONTROL_ID",
    "DAY_OF_YEAR_DECIDES",
    "DAY_OF_YEAR_FILE",
    "FETCH_COMPLETENESS",
    "FETCH_MANIFEST",
    "FETCH_SPANS",
    "REGISTRY_SNAPSHOT_SHA256",
    "RELEASED_CLEANING_KEYS",
    "ROUNDING_EXCESS_DISCLOSURE",
    "SECTION_11_TIMING_SETTLED",
    "SPANS",
    "VERDICT_FILE",
    "Contact",
    "ContactOrderError",
    "DayOfYearResult",
    "DayRecord",
    "LockState",
    "Phase1HoldError",
    "Phase1Reading",
    "Phase1RunResult",
    "clean_span",
    "completeness_report",
    "configs_failures",
    "contact_failures",
    "day_of_year_construction",
    "day_of_year_diagnostic",
    "departure_record",
    "fetch_span",
    "out_of_bound_disclosure",
    "out_of_bound_reading",
    "phase1_hold_failures",
    "phase1_verdict_failures",
    "read_clean_record",
    "read_days_not_held",
    "read_lock_state",
    "read_manifest",
    "read_phase1_verdict",
    "read_released_cleaning",
    "released_cleaning",
    "reproduce",
    "require_contact",
    "require_reproduced",
    "run_status",
    "span_days",
    "window_coverage",
    "window_seconds_present",
]
