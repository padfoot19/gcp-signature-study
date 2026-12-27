"""A substituted GCP server, lock states and Phase-1 verdicts, for the Phase-1 run's tests.

:func:`phase1_envelope` writes a Phase-1 verdict of the form :func:`gcpsig.acquisition.phase1_run.
reproduce` writes, read against the pins as they stand when it is called, for the tests of the
Phase-1 hold in Phases 3 and 4 as well as this one's. Its default reproduces, at the commit given,
on the §4.1 span, which covers the main set.

:func:`clean_whole_span` makes the archive a real Phase-4 fit reads, Phase 1's primary cleaning
of the whole span (or the error-list arm's), by Phase 1's own fetch and cleaning (``fetch_span``,
``clean_span``) over raw daily files a test wrote, so the record the fit checks is the one Phase 1
writes.

No test of the Phase-1 run reaches the network. The fetcher the run calls,
``gcpsig.acquisition.phase1_run.download_archive``, is replaced by :class:`FakeServer`, which
serves synthetic daily files written in GCP's format (``tests/controls/gcp_days.py``) and gzipped
as the archive serves them, answers 404 for the days it is told are absent, and fails the days it
is told fail. Its report has the shape :func:`gcpsig.acquisition.download.download_archive`
returns for one day.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition import failure_disclosed, phase1_run
from gcpsig.acquisition._gcp_format import ARCHIVE_END, ARCHIVE_START
from gcpsig.acquisition.download import FAILURE_REQUEST, DayFailure, DownloadReport
from gcpsig.acquisition.phase1_run import LockState
from gcpsig.acquisition.reproduction import (
    PIPELINE_BAND,
    PUBLISHED_EVENT_COUNT,
    PUBLISHED_RECORD_BAND,
    PUBLISHED_TOTAL_Z,
    load_published_correspondence,
)
from tests.controls.gcp_days import write_gcp_day

HEAD = "c0ffee" * 6 + "abcd"
R = "a" * 40
K = "b" * 40
EGGS = (1, 2, 3)

#: The pre-registration is a draft: no R.
DRAFT = LockState(
    head=HEAD,
    registration_commit=None,
    registration_unreadable=False,
    head_contains_r=False,
    code_at_r=False,
    calibration_commit=None,
    k_descends_from_r=False,
    configs_moved_since_k=(),
)
#: R recorded, this commit contains it, the code is R's; no K.
AFTER_R = LockState(
    head=HEAD,
    registration_commit=R,
    registration_unreadable=False,
    head_contains_r=True,
    code_at_r=True,
    calibration_commit=None,
    k_descends_from_r=False,
    configs_moved_since_k=(),
)
#: And K, descending from R.
AFTER_K = LockState(
    head=HEAD,
    registration_commit=R,
    registration_unreadable=False,
    head_contains_r=True,
    code_at_r=True,
    calibration_commit=K,
    k_descends_from_r=True,
    configs_moved_since_k=(),
)


class ReachedError(Exception):
    """Raised by a stub standing where a refused step must not reach."""


def day_bytes(day: date, seconds: Sequence[int], *, seed: int, eggs: Sequence[int] = EGGS) -> bytes:
    """Return a synthetic daily file's gzipped bytes: a record at each of ``seconds``."""
    rng = np.random.default_rng([seed, day.toordinal()])
    values = rng.binomial(200, 0.5, size=(len(seconds), len(eggs))).astype(np.float64)
    with tempfile.TemporaryDirectory() as scratch:
        csv = write_gcp_day(Path(scratch), day, seconds, values, eggs)
        return gzip.compress(csv.read_bytes(), mtime=0)


@dataclass
class FakeServer:
    """GCP's daily-file route, substituted: the day's bytes, a 404, or a failure.

    A day in ``failing`` fails as a request with no answer does; a day in ``refused`` fails with
    the stated reason and body size, as the fetcher reports a body it refuses.
    """

    served: dict[date, bytes] = field(default_factory=dict)
    absent: set[date] = field(default_factory=set)
    failing: set[date] = field(default_factory=set)
    refused: dict[date, tuple[str, int | None]] = field(default_factory=dict)
    calls: list[date] = field(default_factory=list)

    def serve(self, days: Iterable[date], seconds: Sequence[int], *, seed: int = 1) -> None:
        for day in days:
            self.served[day] = day_bytes(day, seconds, seed=seed)

    def sha256(self, day: date) -> str:
        return hashlib.sha256(self.served[day]).hexdigest()

    def __call__(
        self,
        start_date: date,
        end_date: date,
        output_dir: Path | str,
        *,
        resume: bool,
        rate_limit_bps: int,
    ) -> DownloadReport:
        assert start_date == end_date and resume is False
        day = start_date
        self.calls.append(day)
        downloaded = absent = failed = 0
        failures: tuple[DayFailure, ...] = ()
        if day in self.failing:
            failed = 1
            failures = (DayFailure(day=day, reason=FAILURE_REQUEST, size=None),)
        elif day in self.refused:
            failed = 1
            failures = (DayFailure(day, *self.refused[day]),)
        elif day in self.served:
            (Path(output_dir) / f"basketdata-{day.isoformat()}.csv.gz").write_bytes(
                self.served[day]
            )
            downloaded = 1
        else:
            absent = 1
        return DownloadReport(
            start_date=day,
            end_date=day,
            n_requested=1,
            n_downloaded=downloaded,
            n_skipped=0,
            n_failed=failed,
            failed_dates=(day,) if failed else (),
            n_absent=absent,
            absent_dates=(day,) if absent else (),
            total_bytes=len(self.served.get(day, b"")) if downloaded else 0,
            elapsed_seconds=0.0,
            failures=failures,
        )


#: §4.1's record of the days not held as a verdict's inputs cite it
#: (:meth:`~gcpsig.acquisition.days_not_held.DaysNotHeld.citation`); check 2 names the same sha256.
DAYS_NOT_HELD_CITATION: dict[str, Any] = {
    "path": "docs/archive_days_not_held.csv",
    "sha256": "c" * 64,
    "n_days": 32,
}


#: A cleaning's record no archive here has: what a verdict names where a test gives no other, since
#: Phase 1's ``reproduce`` always names both arms' and the hold reads both.
SOME_CLEANING = hashlib.sha256(b"a cleaning's record").hexdigest()


def phase1_envelope(
    git_commit: str,
    *,
    reproduced: bool = True,
    first_day: date = ARCHIVE_START,
    last_day: date = ARCHIVE_END,
    clean_record_sha256: str | None = SOME_CLEANING,
    error_list_clean_record_sha256: str | None = SOME_CLEANING,
) -> dict[str, Any]:
    """A Phase-1 verdict envelope in :func:`~gcpsig.acquisition.phase1_run.reproduce`'s form.

    Check 1 passes; check 2 passes when ``reproduced``, so ``reproduced`` is the two checks'
    passes combined, as the reader re-derives it. Each check carries the figures its ``passed`` is
    re-derived from (review round 11, O-S4 = O-I2): check 1 counts 500 values whose ΣZ/√n is
    7.310, its χ² composite outside the band; check 2's two composites agree, or lie six bands
    apart when it fails. Two events are compared, each fully covered, at a floor of two; check 1's
    same-event rule finds nothing, and check 2 read the record of the days not held its inputs
    cite (amendment 2026-12-08, first, third and fifth entries). The
    pins are read from :mod:`gcpsig.acquisition.phase1_run` at call time, so a test that moves them
    gets a verdict on its own. ``clean_record_sha256`` names the cleaning the checks read, by its
    record's sha256, as ``reproduce`` names it: the hold holds the release to it, and a real run's
    reading of its archive is held to it too
    (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`).
    ``error_list_clean_record_sha256`` names §8's error-list arm's cleaning the same way, under the
    key ``reproduce`` writes it (``RELEASED_CLEANING_KEYS``). ``None`` leaves the name out.

    Each compared event's two Z are the composites over √2, so that the two events' sum over √2 is
    the composite, as ΣZ/√n is.
    """
    composite = 1.0 if reproduced else 1.0 + 6 * PIPELINE_BAND
    pin = load_published_correspondence(phase1_run.CORRESPONDENCE_PATH).snapshot_sha256
    names = {"primary": clean_record_sha256, "error_list": error_list_clean_record_sha256}
    named = {
        phase1_run.RELEASED_CLEANING_KEYS[arm]: sha for arm, sha in names.items() if sha is not None
    }
    return {
        "schema_version": "1",
        "control_id": phase1_run.CONTROL_ID,
        "timestamp": "2026-11-29T00:00:00+00:00",
        "git_commit": git_commit,
        "notes": "",
        "result": {
            "inputs": {
                "registry_sha256": phase1_run.REGISTRY_SNAPSHOT_SHA256,
                "published_sha256": pin,
                "span": {"first_day": first_day.isoformat(), "last_day": last_day.isoformat()},
                "days_not_held": DAYS_NOT_HELD_CITATION,
                **named,
            },
            "reproduction": {
                "reproduced": reproduced,
                "published_record": {
                    "passed": True,
                    "expected_count": PUBLISHED_EVENT_COUNT,
                    "count": PUBLISHED_EVENT_COUNT,
                    "count_matches": True,
                    "total": PUBLISHED_TOTAL_Z,
                    "band": PUBLISHED_RECORD_BAND,
                    "composites": {"stouffer": PUBLISHED_TOTAL_Z, "chi2_600": 7.2},
                    "returns_total": {"stouffer": True, "chi2_600": False},
                    "composition": "stouffer",
                    "accepted_without_published_z": [],
                    "correspondence": {"accepted_without_published_value": []},
                    "same_event": {
                        "rule": {"min_word": 3, "prefix": 4, "slack_days": 1},
                        "pairs_on_both": PUBLISHED_EVENT_COUNT,
                        "pairs_on_one": 0,
                        "failures": [],
                    },
                },
                "pipeline": {
                    "passed": reproduced,
                    "composition": "stouffer",
                    "band": PIPELINE_BAND,
                    "pipeline_composite": composite,
                    "published_composite": 1.0,
                    "within_band": reproduced,
                    "compared": [
                        {
                            "event_id": event,
                            "pipeline_z": composite / math.sqrt(2),
                            "published_z": 1.0 / math.sqrt(2),
                        }
                        for event in (1, 2)
                    ],
                    "left_out": [],
                    # Two events compared and none left out for want of a statistic: two the
                    # first two reasons leave, and ⌈95% of 2⌉ = 2 (amendment 2026-12-08, third).
                    "n_eligible": 2,
                    "floor_percent": 95,
                    "floor": 2,
                    "days_not_held_sha256": DAYS_NOT_HELD_CITATION["sha256"],
                },
            },
            "window_coverage": [
                {
                    "event_id": event,
                    "seconds_registered": 600,
                    "seconds_present": 600,
                    "coverage": "full",
                    "compared": True,
                }
                for event in (1, 2)
            ],
            # §11's "reported beside the check", worked by hand from check 1's figures above: the
            # ΣZ/√n composite is the total itself, so it departs by nothing, within rounding alone.
            "disclosures": {
                phase1_run.ROUNDING_EXCESS_DISCLOSURE: {
                    "rounding_excess": {
                        "composition": "stouffer",
                        "composite": PUBLISHED_TOTAL_Z,
                        "total": PUBLISHED_TOTAL_Z,
                        "departure": 0.0,
                        "rounding_alone": 0.001,
                        "beyond_rounding": False,
                    }
                }
            },
        },
    }


def write_phase1_verdict(path: Path, git_commit: str, **changes: Any) -> Path:
    """Write :func:`phase1_envelope` to ``path``, as the Phase-1 driver writes its verdict, and the
    release beside it (:func:`write_release`), so that it releases a real run unless ``changes``
    break it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(phase1_envelope(git_commit, **changes), indent=2) + "\n")
    write_release(path)
    return path


def break_release(verdict: Path, how: str) -> None:
    """Break the release beside ``verdict`` in one way, the verdict unchanged: ``no_release``,
    ``another_verdicts`` or ``a_moved_z``, which breaks §11's third condition."""
    path = failure_disclosed.release_beside(verdict)
    release = json.loads(path.read_text(encoding="utf-8"))
    if how == "no_release":
        path.unlink()
        return
    if how == "another_verdicts":
        release["result"]["phase1_verdict_sha256"] = hashlib.sha256(b"another").hexdigest()
    else:
        assert how == "a_moved_z", how
        release["result"]["events"]["2"]["z"] += 2e-6
    path.write_text(json.dumps(release, indent=2) + "\n")


#: The ways :func:`break_release` breaks a release.
BROKEN_RELEASES = ("no_release", "another_verdicts", "a_moved_z")
#: The main set's days, 2000-01-01 to 2015-12-31, and those of §4.1's record of the days not held,
#: counted by hand: 5,844 days, 30 of the record's 34 on or after 2000-01-01.
MAIN_SET_DAYS, MAIN_SET_DAYS_LEFT_OUT = 5844, 30


def write_release(
    verdict: Path, *, days: int = MAIN_SET_DAYS, left_out: int = MAIN_SET_DAYS_LEFT_OUT
) -> Path:
    """Write the release that ends the hold on ``verdict`` as it stands on disk (§11, amendment
    2026-12-27, second entry); return its path.

    In the form ``scripts/study1_failure_disclosed_release.py`` writes it: at the verdict's commit,
    on its bytes, the diagnosis's record named by its real sha256, each arm's comparison of the
    cleaning the verdict names with every value found, the events' Z the verdict's own, tests 2 and
    3 not met. Written again after a test edits a verdict that is still to release. ``days`` and
    ``left_out`` are the main set's, given where a test moves it.
    """
    doc = json.loads(verdict.read_text(encoding="utf-8"))
    inputs, pipeline = doc["result"]["inputs"], doc["result"]["reproduction"]["pipeline"]
    events = {
        str(row["event_id"]): {"z": row["pipeline_z"], "period": "2000-2005"}
        for row in pipeline["compared"]
    }
    tests = {"1": True, "2": False, "3": False}
    release = {
        "schema_version": "1",
        "control_id": failure_disclosed.CONTROL_ID,
        "timestamp": "2026-12-27T00:00:00+00:00",
        "git_commit": doc["git_commit"],
        "notes": "",
        "result": {
            "phase1_verdict_sha256": hashlib.sha256(verdict.read_bytes()).hexdigest(),
            "archives": {
                arm: {
                    "comparison_sha256": hashlib.sha256(arm.encode()).hexdigest(),
                    "program_commit": "b" * 40,
                    "clean_record_sha256": inputs.get(phase1_run.RELEASED_CLEANING_KEYS[arm]),
                    "days_compared": days - left_out,
                    "days_left_out": left_out,
                    "values": 10,
                    "values_equal": 10,
                }
                for arm in ("primary", "error_list")
            },
            "diagnosis_record_sha256": failure_disclosed.DIAGNOSIS_RECORD_SHA256,
            "events": events,
            "tests_met": tests,
            "failure_disclosed": failure_disclosed.statement(doc, events, tests),
        },
    }
    path = failure_disclosed.release_beside(verdict)
    path.write_text(json.dumps(release, indent=2) + "\n")
    return path


def write_primary_cleaning(
    directory: Path, git_head: str, *, stand_in_year: bytes | None = b"a year"
) -> str:
    """Leave ``directory`` as Phase 1's primary cleaning of the whole span at ``git_head`` leaves it,
    for a run that reads past the record; return the record's sha256.

    ``stand_in_year`` is written as ``2000.parquet``, standing in for the cleaned years where the
    archive's reads are stubbed (its bytes are read for their digest alone); ``None`` lists the
    parquet already there, an archive a test reads. The record carries the fields
    :func:`~gcpsig.acquisition.phase1_run.read_clean_record` reads, as
    :func:`~gcpsig.acquisition.phase1_run.clean_span` writes them: complete, the ``archive`` span,
    the ``primary`` arm, its list's sha256 as it stands, the commit, and every parquet by sha256.
    :func:`clean_whole_span` makes the archive and its record by Phase 1's own code.
    """
    return _write_cleaning(directory, git_head, arm="primary", stand_in_year=stand_in_year)


def write_error_list_cleaning(
    directory: Path, git_head: str, *, stand_in_year: bytes | None = b"an error-list year"
) -> str:
    """:func:`write_primary_cleaning`'s twin for §8's error-list arm: ``directory`` as Phase 1's
    cleaning of the whole span under the arm's list (``clean_span`` with ``arm="error_list"``) at
    ``git_head`` leaves it; return the record's sha256."""
    return _write_cleaning(directory, git_head, arm="error_list", stand_in_year=stand_in_year)


def _write_cleaning(
    directory: Path, git_head: str, *, arm: str, stand_in_year: bytes | None
) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    if stand_in_year is not None:
        (directory / "2000.parquet").write_bytes(stand_in_year)
    spec = phase1_run.CLEAN_ARMS[arm]
    record = {
        "complete": True,
        "span": "archive",
        "arm": arm,
        "rotten_egg_spec": {
            "path": str(spec),
            "sha256": hashlib.sha256(spec.read_bytes()).hexdigest(),
        },
        "git_head": git_head,
        "parquet_sha256": {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(directory.glob("*.parquet"))
        },
    }
    path = directory / phase1_run.CLEAN_RECORD
    path.write_text(json.dumps(record, indent=1) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_whole_span(
    raw_csv_dir: Path,
    out: Path,
    *,
    first: date,
    last: date,
    clone_archive: Path,
    git_head: str,
    arm: str = "primary",
) -> Path:
    """Clean the days ``first`` to ``last`` into ``out`` as Phase 1 cleans the whole span; return it.

    The days are the GCP daily files in ``raw_csv_dir`` (``basketdata-<day>.csv``, as
    ``tests/controls/gcp_days.write_gcp_day`` writes them), served gzipped by :class:`FakeServer`.
    With the spans moved onto those days for the call alone, they are fetched by Phase 1's fetch
    (:func:`~gcpsig.acquisition.phase1_run.fetch_span`, the main set, after K) into a raw directory
    beside ``out``, and cleaned by Phase 1's cleaning of the whole span under ``arm``'s list
    (:func:`~gcpsig.acquisition.phase1_run.clean_span`, ``span="archive"``; ``"primary"``, §4.2's,
    or ``"error_list"``, §8's arm), at ``git_head``, after the main-set clone built at
    ``clone_archive``. So ``out`` holds Phase 1's parquet and Phase 1's
    record of it, written by Phase 1's code, which a real Phase-4 fit reads
    (:func:`gcpsig.acquisition.phase1_run.read_clean_record`).
    """
    server = FakeServer()
    for csv in sorted(Path(raw_csv_dir).glob("basketdata-*.csv")):
        day = date.fromisoformat(csv.name.removeprefix("basketdata-").removesuffix(".csv"))
        if first <= day <= last:
            server.served[day] = gzip.compress(csv.read_bytes(), mtime=0)
    raw = Path(out).parent / f"{Path(out).name}_phase1_raw"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(phase1_run, "download_archive", server)
        mp.setitem(phase1_run.SPANS, "main", (first, last))
        mp.setitem(phase1_run.SPANS, "archive", (first, last))
        phase1_run.fetch_span(
            raw, "main", state=AFTER_K, git_head=git_head, osf_k_update="osf.io/abcde, the test's K"
        )
        phase1_run.clean_span(
            raw,
            out,
            "archive",
            state=AFTER_K,
            git_head=git_head,
            clone_archive=clone_archive,
            arm=arm,
        )
    return Path(out)


def clean_tuning_span(root: Path, *, days: Sequence[date], git_head: str) -> tuple[Path, Path]:
    """Fetch and clean ``days`` as Phase 1 fetches and cleans the tuning set; return both dirs.

    With the tuning span moved onto ``days`` for the call alone, :class:`FakeServer` serves each
    day a minute of synthetic records, :func:`~gcpsig.acquisition.phase1_run.fetch_span` fetches
    them after R into ``root/phase1_raw``, and :func:`~gcpsig.acquisition.phase1_run.clean_span`
    cleans them into ``root/phase1_tuning`` at ``git_head``. So the raw directory holds Phase 1's
    files and manifest, and the cleaning Phase 1's record of them, which the tuning set's lock-in
    controls read (review round 11, O-S2 = F-S-C).
    """
    server = FakeServer()
    server.serve(days, range(60))
    raw, cleaned = Path(root) / "phase1_raw", Path(root) / "phase1_tuning"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(phase1_run, "download_archive", server)
        mp.setitem(phase1_run.SPANS, "tuning", (min(days), max(days)))
        phase1_run.fetch_span(raw, "tuning", state=AFTER_R, git_head=git_head)
        phase1_run.clean_span(raw, cleaned, "tuning", state=AFTER_R, git_head=git_head)
    return raw, cleaned
