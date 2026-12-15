"""Network fetcher for the GCP raw archive.

One public entry point:

* :func:`download_archive` — bulk download of GCP's daily ``basketdata-*.csv.gz``
  files, at the URL ``https://global-mind.org/wget.html`` documents. Every day of
  the requested span is asked for by that URL, in date order, and a 404 records the
  day as one the archive does not hold. Rate-limited to 125 KB/s by default (GCP's
  documented polite rate). Files are kept gzipped on disk;
  ``gcpsig.acquisition.parse.load_raw_day`` accepts both ``.csv`` and ``.csv.gz``
  paths transparently.

The Hypothesis Registry fetcher, ``download_event_registry``, was removed on 2026-12-06 (the
owner's decision): nothing called it, and the analysis reads the pinned registry snapshot
(``gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256``).

Status (2026-11-07): the daily files are served again, 9,679 days from 1998-08-05
to 2025-10-31 with 429 of 1998-08-01 to 2026-04-03 missing. The per-year
``wget{YYYY}.html`` manifests this module used to find them through are gone except
2018's, so it no longer reads them (``docs/phase1_diagnostics.md`` 2026-11-07).
**Fetching a day is RNG contact.** No test fetches one: the network test sends a
HEAD, and the full fetch stays skipped until lock-in.

§4.1 and ``proposal_v2.tex`` say the same since amendment 2026-11-20: one request
for each day of the span, and a day with no file recorded as absent, apart from a
failed request. Until then they named the manifests.

References
----------
- ``docs/phase1_acquisition_spec.md`` §5 (public API).
- ``https://global-mind.org/wget.html`` — bulk-download protocol.
"""

from __future__ import annotations

import gzip
import logging
import os
import time
import zlib
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import requests

from gcpsig.acquisition._gcp_format import (
    ARCHIVE_END,
    ARCHIVE_START,
    DAILY_FILENAME_TEMPLATE,
    GZIP_MAGIC,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants — see https://global-mind.org/wget.html
# ---------------------------------------------------------------------------

#: Template for a single day's compressed CSV.
DAILY_URL_TEMPLATE: Final[str] = (
    "https://global-mind.org/data/eggsummary/{year:04d}/"
    "basketdata-{year:04d}-{month:02d}-{day:02d}.csv.gz"
)

# The per-year manifest template, `data/eggsummary/wget/wget{year:04d}.html`, was removed
# 2026-11-08. On 2026-11-07 every year's manifest answered 404 except 2018's, whose 334 links
# name the 333 served 2018 files and one that answers 404. A manifest can no longer say which
# days exist, and the year directory listings cannot either: 2024's stops at 03-11 while 290
# later 2024 days are served. Asking for each day can (`docs/phase1_diagnostics.md`
# 2026-11-07).

#: GCP's documented polite rate (``--limit-rate=125k`` in their wget
#: example), in bytes per second. 125 KB/s = 128 000 B/s.
DEFAULT_RATE_LIMIT_BPS: Final[int] = 125 * 1024

#: Streaming chunk size for ``Response.iter_content``. 8 KB gives
#: roughly 64 ms per chunk at the documented rate (8192 / 128000),
#: which is small enough to keep memory bounded and large enough to
#: avoid per-chunk-sleep overhead dominating the wall clock.
DEFAULT_CHUNK_SIZE: Final[int] = 8192

# Everything above this line is fixed by GCP: the daily URL template and the
# ``--limit-rate=125k`` polite rate. (Until 2026-11-08 a second template, the year
# manifest's, sat here too.) **Both are pinned against literals**
# by ``test_download.py`` — the daily-URL-template test and the rate test, which asserts
# both ``125 * 1024`` and ``128_000``. Cited by NAME since 2026-09-09 (review finding L5):
# the line numbers this comment carried were `:47` and `:688-690`, both correct when
# written and both wrong six commits later the same day — `:688-690` had drifted into the
# `reason=` string of an `xfail` marker about the archive being under repair.
#
# Two corrections, 2026-09-09 (review finding C1). This block used to claim that
# everything above the line was *both* GCP-fixed *and* test-pinned, and named the
# User-Agent as a fourth pinned item:
#
#   * ``DEFAULT_CHUNK_SIZE`` sits above the line and is neither — it is our
#     engineering choice, as the very next sentence of this comment concedes.
#     Measured: mutating it 8192 -> 4096 leaves all 319 tests green.
#   * The **User-Agent is not pinned by any test**. The only test naming it
#     asserts the sent header equals the constant, so both sides move together —
#     measured, replacing the string entirely leaves the suite green. That is not
#     an oversight to correct by pinning the literal: what GCP's page fixes is the
#     *requirement to be identifiable*, not our particular string, so a literal
#     pin would invent an authority the source does not give. The property is
#     pinned instead (``TestUserAgentIsIdentifiable``).
#
# Everything from here to
# ``DEFAULT_MIN_SIZE_BYTES`` is *our* engineering choice — the wget page
# specifies no ``--tries``, timeout or chunk size, and the four items it does
# specify are enumerated in ``docs/phase1_diagnostics.md`` §"Source-of-truth:
# GCP's wget protocol", recorded while the page was still reachable — its
# silence on THOSE THREE is evidence, not omission.
#
# Corrected 2026-09-09 (review finding F3): this read "its silence on the rest",
# and the rest is not silent. The same document records a FIFTH item — "GCP's
# published wget command uses ``-N``" (timestamp-based resume) — and that is the
# one constant below this line substituting for a GCP-specified choice:
# ``DEFAULT_MIN_SIZE_BYTES`` IS our resume policy. The page fixes a resume policy,
# we chose a different one, and ``download_archive``'s ``resume`` docstring
# discloses it. A disclosed departure, not silence. It matters past the prose:
# ``test_provenance_audit.md`` §11.2 rules twelve tunables equivalent by citing
# this same enumeration as exhaustive of the page. That ruling survives for
# ``--tries``, timeout and chunk size, which genuinely are absent.
#
# These are therefore
# deliberately not pinned: a mutation of any of them is equivalent, because no
# external document fixes the digits and no real decision turns on ±1. Should
# a source for one ever surface, cite it here and pin it the way the rate is.

#: Per-request timeout in seconds.
DEFAULT_TIMEOUT_SECONDS: Final[float] = 30.0

#: Maximum number of retries on a transient failure (HTTP 5xx, network
#: error). Retries use exponential backoff.
DEFAULT_MAX_RETRIES: Final[int] = 3

#: Initial backoff delay in seconds; doubled after each retry.
DEFAULT_BACKOFF_SECONDS: Final[float] = 1.0

#: Resume threshold. A file already on disk with at least this many
#: bytes is considered complete and is skipped.
#:
#: The floor is generous by three orders of magnitude, which is the point — but not
#: for the reason this comment gave until 2026-09-09 (review finding C5). It said the
#: smallest legitimate files "are several MB". Measured on the one real archive day in
#: the repository, a COMPLETE four-egg 1998 day (86,400 trial records, no missing
#: seconds) gzips to **0.57 MB**, and the four ``BAD_DAYS_SHORT`` days are smaller
#: still. The "~10-12 MB compressed" figure in ``phase1_diagnostics.md`` is the modern
#: ~65-egg era and bounds nothing at the early end. The conclusion survives intact —
#: 1 KB still excludes only truncated or aborted downloads — so this was a wrong
#: number inside a right argument.
DEFAULT_MIN_SIZE_BYTES: Final[int] = 1024

#: Project contact URL, sent to every external host this package fetches from.
#:
#: One home because it was three and they disagreed (review finding R3, 2026-09-09):
#: this module carried ``gcpsig/``, `study2/gdelt/acquisition/fetch.py` carried
#: ``padfoot19/`` and `pyproject.toml` still carried ``<TBD>``. ``git remote -v`` says
#: ``padfoot19``, so the copy here was the wrong one — Study 2 corrected the org
#: and the correction never travelled back. This is the only contact route offered to a host
#: the project is under a documented politeness obligation to, and an org that is not the
#: remote is not a contact route.
#:
#: It sat in `_gcp_format.py` until 2026-12-15. This module is its one reader, and calibrations that
#: download nothing import that file, so a new address there would have undone them at lock-in.
#:
#: The address is Study 1's own repository, made on 2026-12-15; the two studies' shared one,
#: ``gcp-signature-reanalysis``, stays private. GCP sees it on every request, by the owner's choice
#: the same day.
PROJECT_URL: Final[str] = "https://github.com/padfoot19/gcp-signature-study"

#: Default User-Agent identifying the project, following GCP's documented
#: expectation that bulk users be identifiable — recorded in
#: ``docs/phase1_diagnostics.md`` §"Source-of-truth: GCP's wget protocol" as the
#: fourth of the four items that page fixes. Override via the ``user_agent``
#: keyword if the project's contact details change.
#:
#: *Citation corrected 2026-09-09 (review finding C4).* This read "CLAUDE.md
#: anti-pattern list calls out polite-client behaviour". ``CLAUDE.md`` has a
#: **Do-not list**, not an anti-pattern list, and has never contained the word
#: "polite" at any commit (``git log --all -S``). The anti-pattern list that does
#: exist is ``phase1_acquisition_spec.md`` §13, which says nothing about
#: User-Agents either. Third instance of the shape ``finding_taxonomy.md`` uses as
#: its worked example for the `record` stake tag: a docstring quoting ``CLAUDE.md``
#: for a rule never in it.
DEFAULT_USER_AGENT: Final[str] = f"gcpsig-reanalysis/0.1 (research; {PROJECT_URL})"


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


#: Why a day's request failed (:class:`DayFailure`): a body the server sent that does not open
#: with the gzip magic. The three body checks run in this order: the magic, the size floor, and
#: the whole stream (review round 11, O-I3).
FAILURE_NOT_GZIP: Final[str] = "not_gzip"
#: A gzip body below the size floor, `DEFAULT_MIN_SIZE_BYTES` unless the caller sets another.
FAILURE_BELOW_FLOOR: Final[str] = "below_size_floor"
#: A gzip body above the floor that does not decompress to its end: a truncated stream.
FAILURE_INCOMPLETE_GZIP: Final[str] = "incomplete_gzip"
#: An HTTP status: a 5xx after the last retry, or a 4xx other than 404.
FAILURE_HTTP_STATUS: Final[str] = "http_status"
#: A request that got no answer: a connection error or a timeout.
FAILURE_REQUEST: Final[str] = "request_error"
#: The failures that refused a body, and so carry its size.
BODY_FAILURES: Final[frozenset[str]] = frozenset(
    {FAILURE_NOT_GZIP, FAILURE_BELOW_FLOOR, FAILURE_INCOMPLETE_GZIP}
)
#: Every failure's reason, the five above.
FAILURE_REASONS: Final[frozenset[str]] = BODY_FAILURES | {FAILURE_HTTP_STATUS, FAILURE_REQUEST}


@dataclass(frozen=True)
class DayFailure:
    """Why one day's request failed, as the last attempt failed.

    Kept because a failure's date alone cannot say whether it is the archive's own gap: until
    2026-12-07 a timeout, a 5xx and the 46-byte body GCP's server sent for 2014-01-01 on 2026-11-07
    all reached the fetch manifest as the same ``failed`` (review round 11, F-S-D = F-I1).
    """

    day: date
    #: One of :data:`FAILURE_REASONS`.
    reason: str
    #: The bytes of the body refused, for a reason in :data:`BODY_FAILURES`; ``None`` otherwise.
    size: int | None


@dataclass(frozen=True)
class DownloadReport:
    """Summary of one ``download_archive`` invocation."""

    start_date: date
    end_date: date
    #: Days in the requested span. Every one is requested, so this is the span's length, and
    #: `n_downloaded + n_skipped + n_absent + n_failed` always equals it.
    #:
    #: Until 2026-11-08 it counted the days the year manifests ENUMERATED. A missing manifest
    #: therefore shrank the denominator, and with it the failure (review findings K5 and I1,
    #: 2026-09-09: a 518-day span with one manifest missing reported three days and a clean
    #: success). Two fields existed to make that visible, `unavailable_years` and `empty_years`.
    #: They went with the manifests: a span's days can no longer go unrequested, so a short
    #: archive shows up as `absent_dates`.
    n_requested: int
    n_downloaded: int
    n_skipped: int
    n_failed: int
    #: Days whose request failed in a way that says nothing about the archive: an exhausted
    #: retry, a connection error, a 4xx other than 404, or a body that is not a complete gzip
    #: stream above the size floor. A rerun may fetch them. Why each failed is in `failures`.
    failed_dates: tuple[date, ...]
    #: Days whose URL answered 404: the archive serves no file for them. Kept apart from
    #: `failed_dates` because the two answer different questions. Measured 2026-11-07, 429 of
    #: 1998-08-01 to 2026-04-03 are absent, so a full run over either study's span cannot
    #: honestly report complete, and must not report the gap as transient.
    n_absent: int
    absent_dates: tuple[date, ...]
    total_bytes: int
    elapsed_seconds: float
    #: True when the requested span lies inside `_gcp_format.ARCHIVE_START/END` (§4.1).
    #: False is not an error — fetching a neighbouring day to diagnose a format question
    #: is legitimate — but it must be visible in the record.
    within_pre_registered_span: bool = True
    #: Why each of `failed_dates` failed, in the same order.
    failures: tuple[DayFailure, ...] = ()

    @property
    def is_complete(self) -> bool:
        """Every day of the span is on disk: none absent from the archive, none failed.

        §4.1 commits to "the **full** GCP raw archive", so completeness is a protocol
        property. A total outage answering 404 makes every day absent and so reads
        incomplete. One answering 200 with an interstitial makes every day fail the gzip
        check and so reads incomplete too.
        """
        return self.n_absent == 0 and self.n_failed == 0


# ---------------------------------------------------------------------------
# Internal exceptions
# ---------------------------------------------------------------------------


class _NotFoundError(Exception):
    """Raised by ``_download_one`` for HTTP 404 (skip-and-warn semantics)."""


class _NonRetryableHTTPError(Exception):
    """Raised for a 4xx that is not 404 — deliberately NOT a ``requests`` exception.

    Kept outside ``requests.RequestException`` so the retry clauses cannot swallow it; that
    inheritance is exactly why the retryable band was inert before 2026-09-09.
    """


class _RetryableHTTPError(Exception):
    """Raised by ``_download_one`` for HTTP 5xx (retried with backoff)."""


class _BadBodyError(_RetryableHTTPError):
    """Raised by ``_download_one`` for a body that is not a day's file; retried as a 5xx is."""

    def __init__(self, message: str, *, reason: str, size: int) -> None:
        super().__init__(message)
        self.reason = reason
        self.size = size


def _failure(day: date, exc: Exception) -> DayFailure:
    """Return why ``day`` failed, from the exception its last attempt raised."""
    if isinstance(exc, _BadBodyError):
        return DayFailure(day=day, reason=exc.reason, size=exc.size)
    if isinstance(exc, (_RetryableHTTPError, _NonRetryableHTTPError)):
        return DayFailure(day=day, reason=FAILURE_HTTP_STATUS, size=None)
    return DayFailure(day=day, reason=FAILURE_REQUEST, size=None)


# ---------------------------------------------------------------------------
# Public API — bulk archive download
# ---------------------------------------------------------------------------


def download_archive(
    start_date: date,
    end_date: date,
    output_dir: Path | str = Path("data/raw"),
    *,
    resume: bool = True,
    pseudorandom: bool = False,
    rate_limit_bps: int = DEFAULT_RATE_LIMIT_BPS,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    initial_backoff: float = DEFAULT_BACKOFF_SECONDS,
    user_agent: str = DEFAULT_USER_AGENT,
    min_size_bytes: int = DEFAULT_MIN_SIZE_BYTES,
    session: requests.Session | None = None,
) -> DownloadReport:
    """Download GCP raw daily files for ``[start_date, end_date]`` (inclusive).

    Every day of the span is requested at ``DAILY_URL_TEMPLATE``, in date order. A day
    whose URL answers 404 is recorded in ``absent_dates``, and any other failure in
    ``failed_dates``. Each daily file is saved gzipped to ``output_dir`` exactly as the
    archive serves it.

    Until 2026-11-08 days were found through GCP's per-year ``wget{YYYY}.html``
    manifests. On 2026-11-07 every manifest but 2018's answered 404, so that route fetched
    nothing, while the files themselves are served (``docs/phase1_diagnostics.md``
    2026-11-07). Asking for each day needs no index, and an index that omits a served day
    cannot lose it.

    **A call fetches real RNG data.** Before lock-in that is RNG contact, which the
    project's blinding claim rests on not making (``docs/freeze_provenance.md`` §1).

    Parameters
    ----------
    start_date, end_date
        Inclusive UTC date range. ``end_date`` must not be before
        ``start_date``.
    output_dir
        Destination directory. Created if missing. One
        ``basketdata-YYYY-MM-DD.csv.gz`` is written per available day.
    resume
        When ``True`` (default), days whose target file already exists
        with at least ``min_size_bytes`` bytes are skipped. The
        timestamp-based ``-N`` semantics of GCP's wget example are *not*
        emulated; we use simpler "exists and non-empty" semantics.
    pseudorandom
        Set to ``True`` to fetch the algorithmic-control archive instead
        of the real one. Currently raises ``NotImplementedError``: the
        canonical pseudorandom-archive URL has not been located on
        ``global-mind.org`` (probed under several plausible paths,
        2026-05-05). See ``docs/phase1_diagnostics.md``.
    rate_limit_bps
        Target download rate in bytes per second. Defaults to GCP's
        documented polite rate (125 KB/s). Set to 0 to disable.
    chunk_size
        Bytes per ``iter_content`` chunk. Defaults to 8 KB.
    timeout
        Per-request timeout in seconds.
    max_retries
        Maximum retry attempts on transient failures (HTTP 5xx, network
        error). HTTP 404 is *not* retried — it is logged as a warning
        and the day is recorded in ``absent_dates``.
    initial_backoff
        Initial retry delay in seconds; doubled after each subsequent
        retry attempt.
    user_agent
        Identifying User-Agent header value.
    min_size_bytes
        Resume threshold. Files smaller than this are re-downloaded.
    session
        Optional pre-built ``requests.Session`` (used by tests for HTTP
        mocking).

    Returns
    -------
    DownloadReport
        Summary counters; logged at INFO level on completion.

    Raises
    ------
    NotImplementedError
        When ``pseudorandom=True`` (see above).
    ValueError
        If ``end_date`` < ``start_date``.
    """
    if end_date < start_date:
        raise ValueError(f"end_date {end_date} is before start_date {start_date}")
    # Beside it, the numeric keywords — because a negative one did not fail here, it failed
    # somewhere unrecognisable (review finding I6, 2026-09-09). Measured against a HEALTHY
    # server: `max_retries=-1` raised a bare `AssertionError` (and `TypeError` under `-O`,
    # so the type a caller sees depended on an interpreter flag) from an internal invariant
    # at the bottom of `_fetch_text` (the manifest fetcher, removed 2026-11-08; `_download_one`
    # carries the same invariant), because `range(max_retries + 1)` is empty and
    # `last_exc` stays None. `initial_backoff=-1.0` was worse in blast radius: `time.sleep`
    # raised from inside `_download_one`'s except clause, which the day loop does not catch,
    # so the FIRST transient 5xx anywhere in a 6,362-day fetch aborted the whole run — with
    # a `ValueError`, the type this function documents as meaning "end_date < start_date".
    # `chunk_size=0` aborted identically.
    if max_retries < 0:
        raise ValueError(f"max_retries must be >= 0, got {max_retries}")
    if initial_backoff < 0:
        raise ValueError(f"initial_backoff must be >= 0, got {initial_backoff}")
    if chunk_size <= 0:
        raise ValueError(f"chunk_size must be > 0, got {chunk_size}")
    if min_size_bytes < 0:
        raise ValueError(f"min_size_bytes must be >= 0, got {min_size_bytes}")
    if pseudorandom:
        raise NotImplementedError(
            "Pseudorandom (algorithmic-control) archive URL has not been "
            "located on global-mind.org as of 2026-05-05. The bulk-download "
            "documentation at https://global-mind.org/wget.html only describes "
            "the live archive. See docs/phase1_diagnostics.md for the open "
            "investigation status."
        )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sess = session if session is not None else _build_session(user_agent)

    started = time.monotonic()
    days = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]

    n_downloaded = 0
    n_skipped = 0
    n_failed = 0
    failed_dates: list[date] = []
    failures: list[DayFailure] = []
    absent_dates: list[date] = []
    total_bytes = 0

    for day in days:
        url = DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day)
        target = out_dir / DAILY_FILENAME_TEMPLATE.format(day=day.isoformat())
        # `_looks_like_gzip` as well as the byte count (review finding L1, 2026-09-09).
        # Round 5's S2 guard hardened the WRITE side and left this one, so the sentence its
        # own comment writes in the past tense — "stored under the canonical daily name,
        # reported is_complete=True, and skipped forever by resume on the same count" — was
        # still true in the present. Mirror image of I4, which round 3 fixed by observing
        # that `min_size_bytes` guarded the read side of its own decision and not the write
        # side; here the gzip question was guarded on the write side and not the read side.
        #
        # This is the population that matters: `GZIP_MAGIC`'s doc-comment argues that an
        # operator following GCP's published `wget` protocol deposits files that never pass
        # the write-side check (`download_archive` had no production caller when this was
        # written; since 2026-11-29 `phase1_run.fetch_span` is one, and the wget route stays).
        # Measured: a 1,095-byte interstitial under the canonical name was skipped, counted,
        # and reported `is_complete=True` while `load_raw_day` refused the same file.
        if (
            resume
            and target.exists()
            and target.stat().st_size >= min_size_bytes
            and _looks_like_gzip(target)
        ):
            n_skipped += 1
            continue
        try:
            bytes_written = _download_one(
                sess,
                url,
                target,
                chunk_size=chunk_size,
                rate_limit_bps=rate_limit_bps,
                timeout=timeout,
                max_retries=max_retries,
                initial_backoff=initial_backoff,
                min_size_bytes=min_size_bytes,
            )
        except _NotFoundError:
            # Absent, not failed: the archive serves no file for this day. Recorded apart
            # so that a gap GCP's archive really has is not reported as a transient error,
            # nor a transient error as a gap.
            logger.warning("HTTP 404 for %s (%s); the archive holds no file for this day", day, url)
            absent_dates.append(day)
            continue
        except (requests.RequestException, _RetryableHTTPError, _NonRetryableHTTPError) as exc:
            logger.warning("Failed to download %s (%s): %s", day, url, exc)
            n_failed += 1
            failed_dates.append(day)
            failures.append(_failure(day, exc))
            continue
        n_downloaded += 1
        total_bytes += bytes_written

    if days and len(absent_dates) == len(days):
        # The 2026-05-06 state: every URL answered 404. That reads the same as an archive
        # that holds none of the span, and is more likely a route that is down.
        logger.warning(
            "every one of %d days answered 404: the route may be down rather than the archive empty",
            len(days),
        )

    elapsed = time.monotonic() - started
    report = DownloadReport(
        start_date=start_date,
        end_date=end_date,
        n_requested=len(days),
        n_downloaded=n_downloaded,
        n_skipped=n_skipped,
        n_failed=n_failed,
        failed_dates=tuple(failed_dates),
        n_absent=len(absent_dates),
        absent_dates=tuple(absent_dates),
        total_bytes=total_bytes,
        elapsed_seconds=elapsed,
        within_pre_registered_span=(ARCHIVE_START <= start_date and end_date <= ARCHIVE_END),
        failures=tuple(failures),
    )
    logger.info(
        "download_archive done: requested=%d downloaded=%d skipped=%d absent=%d failed=%d "
        "within_pre_registered_span=%s complete=%s bytes=%d elapsed=%.1fs",
        report.n_requested,
        report.n_downloaded,
        report.n_skipped,
        # Every loss mode must reach this log (review finding S7, 2026-09-09). Its production
        # caller, `phase1_run.fetch_span` (since 2026-11-29), persists each day's outcome in
        # its fetch manifest; any other caller has only the returned dataclass and this log.
        report.n_absent,
        report.n_failed,
        report.within_pre_registered_span,
        report.is_complete,
        report.total_bytes,
        report.elapsed_seconds,
    )
    return report


# ---------------------------------------------------------------------------
# Internal helpers — fetching
# ---------------------------------------------------------------------------


def _build_session(user_agent: str) -> requests.Session:
    sess = requests.Session()
    sess.headers["User-Agent"] = user_agent
    return sess


#: HTTP statuses worth retrying. Named so a policy edit is one line in one place.
RETRYABLE_STATUS_FLOOR: Final[int] = 500
RETRYABLE_STATUS_CEILING: Final[int] = 600


def _classify_response(response: requests.Response, url: str) -> None:
    """Raise the right internal exception for a response, or return for a good one.

    One home for a decision this module made in two places (review finding R4,
    2026-09-09): `_fetch_text` for year manifests and `_download_one` for daily files.
    `download_event_registry` (removed 2026-12-06, unused) classified inline, did not retry,
    and raised a different type — a different decision, not a third copy of this one; the
    original wording called it a third place and was wrong. The scaffolds around them were identical
    modulo indentation, and the classification was copied verbatim.

    That cost real coverage. Four one-line policy mutations, each applied to ONE loop:
    widening the retryable floor `500 -> 502` survived the whole 52-test download suite on
    **both** loops, and flattening the backoff factor survived on the manifest loop. Three
    of four. The test written *for* this duplication —
    `test_year_manifest_is_retried_on_5xx_and_then_succeeds`, whose docstring says the two
    helpers "each carry their own `for attempt in range(max_retries + 1)` loop" — killed
    neither, because it uses 503 (still >= 502) with `initial_backoff=0.0`.

    The blast radii are asymmetric by ~365x, which is why a silent divergence matters: an
    exhausted retry in `_download_one` costs one day and lands in `failed_dates`; the same
    failure in `_fetch_text` costs a whole year's ENUMERATION.

    *Corrected 2026-09-09 (review finding L2).* This claimed "adding 429 for politeness, or
    narrowing the band ... is now one edit". Both halves were false while
    `raise_for_status()` fed `requests.HTTPError` into the same retry clause: 429 was
    already retried, so adding it was a no-op, and narrowing the band could not stop a 5xx
    being retried. It is one edit now.

    *Since 2026-11-08* `_download_one` is the only caller: the manifests and `_fetch_text`
    went together, so the 365x asymmetry above is history, kept because the tests that pin
    the band were written against it.
    """
    if response.status_code == 404:
        raise _NotFoundError(url)
    if RETRYABLE_STATUS_FLOOR <= response.status_code < RETRYABLE_STATUS_CEILING:
        raise _RetryableHTTPError(f"HTTP {response.status_code} for {url}")
    if response.status_code >= 400:
        # NOT `raise_for_status()` (review finding L2, 2026-09-09). That raises
        # `requests.HTTPError`, which IS a `RequestException` — and both retry loops catch
        # `(_RetryableHTTPError, requests.RequestException)` in ONE clause, so the band
        # above decided nothing: measured, 403, 410 and 429 were retried exactly as 500
        # was (3 GETs each), and deleting the whole band branch left all 370 tests green.
        # The R4 consolidation that introduced it was cosmetic, and the three tests written
        # for it pinned nothing behavioural.
        #
        # `_NonRetryableHTTPError` is outside the `RequestException` hierarchy, so a status
        # the band excludes now fails on the first attempt, which is what "narrowing the
        # band" was supposed to mean.
        raise _NonRetryableHTTPError(f"HTTP {response.status_code} for {url}")


def _commit_atomically(tmp: Path, target: Path) -> None:
    """Rename ``tmp`` onto ``target`` durably: fsync the file, rename, fsync the directory.

    The `.part`-then-rename recipe already has an audited home —
    ``study2.gdelt.streaming.atomicio.write_bytes_atomic``, whose module docstring says it
    was "factored out ... so the staging pass and the final slice manifest share one
    audited implementation **rather than drifting copies**". This module held a drifted
    copy of exactly that recipe: same suffix, same rename, and **none** of the three fsyncs
    (review finding R2, 2026-09-09).

    That project has already written this finding once in the other direction —
    ``study2/gdelt/binning/index.py`` records "``streaming/atomicio.py`` exists for exactly
    this ... **this was the one writer that did not**". ``download.py`` was another.

    Not a call to ``write_bytes_atomic`` itself: that takes ``bytes``, while this path must
    stream under the 125 KB/s rate limiter. What is shared is the durability tail, so a
    crash between write and rename leaves either the previous file or a complete one —
    never a truncated file under the canonical daily name, which ``resume`` would then skip
    forever on byte count alone. The study boundary is not an objection here:
    ``scripts/study1_event_set_calibration.py`` already imports from ``atomicio``, and
    ``CLAUDE.md``'s compute model separates the signature *backends*, not file durability.
    """
    with tmp.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(tmp, target)
    dir_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _looks_like_gzip(path: Path) -> bool:
    """Report whether ``path`` opens with the two-byte gzip magic number ``1f 8b``.

    Cheap and sufficient: it separates a real archive body from the HTML interstitial,
    the empty body and the plain-text error page, which are the failure modes the host
    actually produces. It does NOT prove the stream is complete — a truncated gzip still
    passes here and raises `EOFError` at read time — so `load_raw_day`'s documented
    exception set names that case rather than pretending it cannot happen. A body this
    run fetched is also read to its end before it is kept (`_is_complete_gzip`); a file
    already on disk, which `resume` skips, is checked here alone.
    """
    try:
        with path.open("rb") as fh:
            return fh.read(len(GZIP_MAGIC)) == GZIP_MAGIC
    except OSError:
        return False


def _is_complete_gzip(path: Path) -> bool:
    """Report whether ``path`` decompresses as gzip to its end.

    A truncated stream fails here with `EOFError`, as the cleaning's read would; so does a
    body that opens with the magic and is not deflate data. Without it a truncated body of 1 KB
    or more was kept, recorded `fetched`, never asked for again, and the cleaning then died on
    it (review round 11, O-I3).
    """
    try:
        with gzip.open(path, "rb") as fh:
            while fh.read(1 << 20):
                pass
    except (OSError, EOFError, zlib.error):
        return False
    return True


def _download_one(
    sess: requests.Session,
    url: str,
    target: Path,
    *,
    chunk_size: int,
    rate_limit_bps: int,
    timeout: float,
    max_retries: int,
    initial_backoff: float,
    min_size_bytes: int,
) -> int:
    """Stream ``url`` to ``target`` with rate limiting and retry semantics.

    Returns the number of bytes written. Writes via a ``.part`` temp file
    and atomically renames on success.
    """
    backoff = initial_backoff
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with sess.get(url, stream=True, timeout=timeout) as response:
                _classify_response(response, url)
                tmp = target.with_suffix(target.suffix + ".part")
                bytes_written = _stream_to_file(response, tmp, chunk_size, rate_limit_bps)
                if not _looks_like_gzip(tmp):
                    # `.csv.gz` is a FILENAME; until 2026-09-09 nothing checked the bytes
                    # (review finding S2). The write-side floor added in round 3 validates a
                    # byte COUNT, and a 1,055-byte "Archive under repair" HTML page clears
                    # 1,024 — measured. It was then stored under the canonical daily name,
                    # reported `is_complete=True`, and skipped forever by resume on the same
                    # count, while `clean_archive` raised `gzip.BadGzipFile` — a type outside
                    # `load_raw_day`'s documented `ValueError`/`FileNotFoundError` set, caught
                    # by nobody, aborting a whole 6,362-day cleaning run on one bad day.
                    #
                    # An interstitial served at 200 is the host's DOCUMENTED current state,
                    # which is what makes this the live failure mode rather than a corner.
                    tmp.unlink(missing_ok=True)
                    raise _BadBodyError(
                        f"{url} returned {bytes_written} bytes that are not a gzip stream",
                        reason=FAILURE_NOT_GZIP,
                        size=bytes_written,
                    )
                if bytes_written < min_size_bytes:
                    # SAME predicate as the resume check, which is the finding (review
                    # finding I4, 2026-09-09). `DEFAULT_MIN_SIZE_BYTES`'s own comment
                    # defines it as "a file already on disk with at least this many bytes
                    # is considered complete" — and until today it guarded only the READ
                    # side. So the run that PRODUCED a 0-byte file declared it downloaded
                    # and the archive complete, while the next run reading the identical
                    # bytes declared it incomplete and re-fetched. Sibling asymmetry across
                    # one parameter; one of the two had to be wrong.
                    #
                    # Measured: HTTP 200 with a zero-byte body, a 500-byte body, a
                    # truncated gzip and an HTML error page all gave `n_downloaded=1,
                    # n_failed=0, is_complete=True`. A 200-carrying error page is the
                    # documented current state of the host.
                    tmp.unlink(missing_ok=True)
                    raise _BadBodyError(
                        f"{url} returned {bytes_written} bytes, below the "
                        f"{min_size_bytes}-byte completeness floor",
                        reason=FAILURE_BELOW_FLOOR,
                        size=bytes_written,
                    )
                if not _is_complete_gzip(tmp):
                    tmp.unlink(missing_ok=True)
                    raise _BadBodyError(
                        f"{url} returned {bytes_written} bytes that do not decompress to the "
                        "end of a gzip stream",
                        reason=FAILURE_INCOMPLETE_GZIP,
                        size=bytes_written,
                    )
                _commit_atomically(tmp, target)
                return bytes_written
        except (_NotFoundError, _NonRetryableHTTPError):
            raise
        except (_RetryableHTTPError, requests.RequestException) as exc:
            last_exc = exc
            if attempt >= max_retries:
                break
            time.sleep(backoff)
            backoff *= 2
    assert last_exc is not None
    raise last_exc


def _stream_to_file(
    response: requests.Response,
    target: Path,
    chunk_size: int,
    rate_limit_bps: int,
) -> int:
    """Stream ``response`` to ``target`` enforcing ``rate_limit_bps`` over the run."""
    bytes_written = 0
    started = time.monotonic()
    with target.open("wb") as fh:
        for chunk in response.iter_content(chunk_size=chunk_size):
            if not chunk:
                continue
            fh.write(chunk)
            bytes_written += len(chunk)
            if rate_limit_bps > 0:
                expected_elapsed = bytes_written / rate_limit_bps
                actual_elapsed = time.monotonic() - started
                sleep_for = expected_elapsed - actual_elapsed
                if sleep_for > 0:
                    time.sleep(sleep_for)
    return bytes_written
