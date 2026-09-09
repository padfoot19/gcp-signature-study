"""Network fetchers for the GCP raw archive and Hypothesis Registry.

Two public entry points:

* :func:`download_event_registry` — fetches the live HTML page at
  ``pred_formal.html`` (primary source, see ``registry.py``).
* :func:`download_archive` — bulk download of daily ``basketdata-*.csv.gz``
  files following the protocol GCP documents at
  ``https://global-mind.org/wget.html``. Iteration is driven by the
  per-year ``wget{YYYY}.html`` manifest pages, links resolved via
  :func:`urllib.parse.urljoin`. Rate-limited to 125 KB/s by default
  (GCP's documented polite rate). Files are kept gzipped on disk;
  ``gcpsig.acquisition.parse.load_raw_day`` accepts both ``.csv`` and
  ``.csv.gz`` paths transparently.

Status (2026-05-06): the GCP archive is currently under repair — the
daily files and the manifest pages all return HTTP 404. The library is
implemented to GCP's documented conventions; a network integration test
is committed under the ``network`` and ``xfail`` markers and will switch
to xpass once the archive is restored. See ``docs/phase1_diagnostics.md``.

References
----------
- ``docs/phase1_acquisition_spec.md`` §5 (public API).
- ``https://global-mind.org/wget.html`` — bulk-download protocol.
- ``https://global-mind.org/pred_formal.html`` — registry HTML page.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.parse
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import requests
from bs4 import BeautifulSoup, Tag

from gcpsig.acquisition._gcp_format import (
    ARCHIVE_END,
    ARCHIVE_START,
    DAILY_FILENAME_TEMPLATE,
    GZIP_MAGIC,
    PROJECT_URL,
)
from gcpsig.acquisition.registry import (
    REGISTRY_HTML_URL,
    EventRegistry,
    parse_registry_html,
    registry_to_json,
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

#: Template for the per-year manifest page (HTML with relative links to
#: every daily file in that year).
YEAR_MANIFEST_URL_TEMPLATE: Final[str] = (
    "https://global-mind.org/data/eggsummary/wget/wget{year:04d}.html"
)

#: GCP's documented polite rate (``--limit-rate=125k`` in their wget
#: example), in bytes per second. 125 KB/s = 128 000 B/s.
DEFAULT_RATE_LIMIT_BPS: Final[int] = 125 * 1024

#: Streaming chunk size for ``Response.iter_content``. 8 KB gives
#: roughly 64 ms per chunk at the documented rate (8192 / 128000),
#: which is small enough to keep memory bounded and large enough to
#: avoid per-chunk-sleep overhead dominating the wall clock.
DEFAULT_CHUNK_SIZE: Final[int] = 8192

# Everything above this line is fixed by GCP: the two URL templates and the
# ``--limit-rate=125k`` polite rate. **Those three are pinned against literals**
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

_REGISTRY_MAX_BYTES: Final[int] = 50 * 1024 * 1024
_DAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"basketdata-(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})\.csv\.gz$"
)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DownloadReport:
    """Summary of one ``download_archive`` invocation."""

    start_date: date
    end_date: date
    #: Days the year manifests ENUMERATED inside the requested span — not the number of
    #: days the span contains. The two differ whenever a manifest is unreachable.
    n_requested: int
    n_downloaded: int
    n_skipped: int
    n_failed: int
    failed_dates: tuple[date, ...]
    total_bytes: int
    elapsed_seconds: float
    #: Years whose manifest could not be fetched, so none of their days was ever
    #: enumerated. **This is the field that makes a short archive visible** (review
    #: finding K5, 2026-09-09).
    #:
    #: `n_requested` is derived from what the manifests returned, so it can never
    #: disagree with `n_downloaded + n_skipped + n_failed`, and a year that 404s simply
    #: shrinks it. Measured: a 518-day span with 1999's manifest missing reported
    #: `n_requested=3, n_downloaded=3, n_failed=0` — a 17-month fetch that retrieved
    #: three days, reporting a clean success. `test_download.py` already stated the
    #: hazard in its own docstring and then asserted only that the retry worked.
    #:
    #: §4.1 commits to "the **full** GCP raw archive", so completeness is a protocol
    #: property, not an operational nicety.
    unavailable_years: tuple[int, ...] = ()
    #: Years whose manifest was fetched successfully and yielded **no daily URLs**.
    #:
    #: Round 1's `unavailable_years` reads FETCH failure; this reads ENUMERATION yield, and
    #: the difference is the whole finding (review finding I1, 2026-09-09). A manifest that
    #: answers HTTP 200 with a repair-status interstitial takes neither the `_NotFoundError`
    #: nor the `RequestException` handler, so it was invisible. Measured over the full §4.1
    #: span: every manifest answering 200 with no links gave `n_requested=0, n_downloaded=0,
    #: n_failed=0, unavailable_years=()` and **`is_complete = True`** — bit-identical to a
    #: perfect fetch of 6,362 days. The host has served 404 since 2026-05-06 and is
    #: documented "under repair", so a 200-carrying interstitial is the live failure mode.
    empty_years: tuple[int, ...] = ()
    #: True when the requested span lies inside `_gcp_format.ARCHIVE_START/END` (§4.1).
    #: False is not an error — fetching a neighbouring day to diagnose a format question
    #: is legitimate — but it must be visible in the record.
    within_pre_registered_span: bool = True

    @property
    def is_complete(self) -> bool:
        """Every enumerated day landed, and no year went missing.

        The check a caller actually wants and could not previously write: `n_failed == 0`
        was satisfiable by a run that enumerated almost nothing.
        """
        return self.n_failed == 0 and not self.unavailable_years and not self.empty_years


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


# ---------------------------------------------------------------------------
# Public API — registry download (unchanged from earlier commit)
# ---------------------------------------------------------------------------


def download_event_registry(
    output_path: Path | str = Path("data/raw/registry.json"),
    *,
    url: str = REGISTRY_HTML_URL,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    user_agent: str = DEFAULT_USER_AGENT,
    session: requests.Session | None = None,
) -> Path:
    """Fetch the live Hypothesis Registry HTML page and persist both forms.

    The raw HTML is archived at ``output_path.with_suffix('.html')``; the
    parsed structured representation (per
    :func:`gcpsig.acquisition.registry.registry_to_json`) is written to
    ``output_path`` itself.

    Parameters
    ----------
    output_path
        Destination for the parsed JSON sidecar. Defaults to
        ``data/raw/registry.json`` per Phase 1 spec §5.
    url
        Override the source URL (useful for capturing a snapshot from a
        local mirror).
    timeout
        Network timeout in seconds.
    user_agent
        Identifying User-Agent header value (Phase 1 polite-client
        requirement).
    session
        Optional pre-built ``requests.Session`` (used by tests for HTTP
        mocking).

    Returns
    -------
    Path
        The ``output_path`` (JSON sidecar) that was written.

    Raises
    ------
    RuntimeError
        If the HTTP request fails or returns a non-200 status, or if the
        response body exceeds ``_REGISTRY_MAX_BYTES``.
    ValueError
        If the parsed HTML lacks the expected ``<table id='registry'>``.
        Per-row failures are captured non-fatally on
        ``EventRegistry.parse_errors``.
    """
    json_path = Path(output_path)
    archive_path = json_path.with_suffix(".html")
    json_path.parent.mkdir(parents=True, exist_ok=True)

    sess = session if session is not None else _build_session(user_agent)
    try:
        with sess.get(url, timeout=timeout, stream=True) as response:
            if response.status_code != 200:
                raise RuntimeError(f"GET {url} returned HTTP {response.status_code}")
            raw_bytes = response.raw.read(_REGISTRY_MAX_BYTES + 1, decode_content=True)
    except requests.RequestException as exc:
        raise RuntimeError(f"GET {url} failed: {exc}") from exc

    if len(raw_bytes) > _REGISTRY_MAX_BYTES:
        raise RuntimeError(f"GET {url} response exceeded {_REGISTRY_MAX_BYTES} bytes")

    html = raw_bytes.decode("utf-8")
    archive_path.write_text(html)

    registry = parse_registry_html(html)
    _write_registry_json_sidecar(registry, json_path)
    return json_path


def _write_registry_json_sidecar(registry: EventRegistry, path: Path) -> None:
    path.write_text(json.dumps(registry_to_json(registry), indent=2) + "\n")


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

    Iteration is driven by the per-year ``wget{YYYY}.html`` manifest
    pages — a year-level manifest lists every daily file the archive has
    for that year, and we filter to the requested date range. Each daily
    file is saved gzipped to ``output_dir`` exactly as the archive serves
    it.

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
        and counted in ``n_failed``.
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
    # at the bottom of `_fetch_text`, because `range(max_retries + 1)` is empty and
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
    daily_urls, unavailable_years, empty_years = _enumerate_daily_urls(
        sess,
        start_date,
        end_date,
        timeout=timeout,
        max_retries=max_retries,
        initial_backoff=initial_backoff,
    )
    in_range = [(d, url) for d, url in daily_urls if start_date <= d <= end_date]

    n_downloaded = 0
    n_skipped = 0
    n_failed = 0
    failed_dates: list[date] = []
    total_bytes = 0

    for day, url in in_range:
        target = out_dir / DAILY_FILENAME_TEMPLATE.format(day=day.isoformat())
        # `_looks_like_gzip` as well as the byte count (review finding L1, 2026-09-09).
        # Round 5's S2 guard hardened the WRITE side and left this one, so the sentence its
        # own comment writes in the past tense — "stored under the canonical daily name,
        # reported is_complete=True, and skipped forever by resume on the same count" — was
        # still true in the present. Mirror image of I4, which round 3 fixed by observing
        # that `min_size_bytes` guarded the read side of its own decision and not the write
        # side; here the gzip question was guarded on the write side and not the read side.
        #
        # This is the population that matters: `GZIP_MAGIC`'s doc-comment argues
        # `download_archive` has no production caller, so an operator following GCP's
        # published `wget` protocol deposits files that never pass the write-side check.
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
            logger.warning("HTTP 404 for %s (%s); skipping day", day, url)
            n_failed += 1
            failed_dates.append(day)
            continue
        except (requests.RequestException, _RetryableHTTPError, _NonRetryableHTTPError) as exc:
            logger.warning("Failed to download %s (%s): %s", day, url, exc)
            n_failed += 1
            failed_dates.append(day)
            continue
        n_downloaded += 1
        total_bytes += bytes_written

    elapsed = time.monotonic() - started
    report = DownloadReport(
        start_date=start_date,
        end_date=end_date,
        n_requested=len(in_range),
        n_downloaded=n_downloaded,
        n_skipped=n_skipped,
        n_failed=n_failed,
        failed_dates=tuple(failed_dates),
        total_bytes=total_bytes,
        elapsed_seconds=elapsed,
        unavailable_years=tuple(unavailable_years),
        empty_years=tuple(empty_years),
        within_pre_registered_span=(ARCHIVE_START <= start_date and end_date <= ARCHIVE_END),
    )
    logger.info(
        "download_archive done: requested=%d downloaded=%d skipped=%d failed=%d "
        "unavailable_years=%s empty_years=%s within_pre_registered_span=%s complete=%s "
        "bytes=%d elapsed=%.1fs",
        report.n_requested,
        report.n_downloaded,
        report.n_skipped,
        report.n_failed,
        report.unavailable_years or "none",
        # `empty_years` and `within_pre_registered_span` were added by rounds 3 and 1 and
        # neither reached this line (review finding S7). `download_archive` has no
        # production caller, so nothing persists the returned dataclass — this log IS the
        # record, and it enumerated one loss mode while reading clean on the other.
        report.empty_years or "none",
        report.within_pre_registered_span,
        report.is_complete,
        report.total_bytes,
        report.elapsed_seconds,
    )
    return report


# ---------------------------------------------------------------------------
# Internal helpers — manifest enumeration
# ---------------------------------------------------------------------------


def _enumerate_daily_urls(
    sess: requests.Session,
    start_date: date,
    end_date: date,
    *,
    timeout: float,
    max_retries: int,
    initial_backoff: float,
) -> tuple[list[tuple[date, str]], list[int], list[int]]:
    """Fetch one year manifest per year; return ``(date, url)`` pairs and the years lost.

    The second element is the finding: a year whose manifest is unreachable contributes no
    URLs, so it silently shrinks the enumerated set. Returning it lets `download_archive`
    say "this archive is short" instead of "0 failures" (review finding K5, 2026-09-09).
    """
    urls: list[tuple[date, str]] = []
    unavailable: list[int] = []
    empty: list[int] = []
    seen_days: set[date] = set()
    # Neighbouring years are fetched BEST-EFFORT (review finding S1, 2026-09-09).
    #
    # Round 3's cross-manifest dedup (I7) rests on the premise that GCP's hand-maintained
    # pages cross-list — a 1998 day appearing in wget1999.html. That premise has two
    # directions and I7 closed only one. The other loses data: a day listed ONLY in a
    # neighbour's page was never enumerated, because this loop fetched manifests for the
    # requested span's years alone. Measured: wget1998 cross-listing 1999-01-01 and -02
    # while wget1999 lists only -03 gave `n_requested=1, n_downloaded=1, n_failed=0,
    # unavailable_years=(), empty_years=(), is_complete=True` — two of three days gone,
    # every completeness signal rounds 1 and 3 added reading clean.
    #
    # A neighbour's failure is NOT a completeness defect: §4.1 completeness is about the
    # requested span's years, so an unreachable neighbour is skipped silently while an
    # unreachable in-span year still lands in `unavailable_years`. `in_range` below filters
    # anything a neighbour contributes outside the span, so `n_requested` is unchanged.
    span_years = range(start_date.year, end_date.year + 1)
    neighbours = [start_date.year - 1, end_date.year + 1]
    for year in [*span_years, *neighbours]:
        in_span = year in span_years
        manifest_url = YEAR_MANIFEST_URL_TEMPLATE.format(year=year)
        try:
            html = _fetch_text(
                sess,
                manifest_url,
                timeout=timeout,
                max_retries=max_retries,
                initial_backoff=initial_backoff,
            )
        except _NotFoundError:
            if in_span:
                logger.warning("Year manifest %s not found; skipping year %d", manifest_url, year)
                unavailable.append(year)
            continue
        except (requests.RequestException, _RetryableHTTPError, _NonRetryableHTTPError) as exc:
            if in_span:
                logger.warning("Failed to fetch year manifest %s: %s", manifest_url, exc)
                unavailable.append(year)
            continue
        except Exception as exc:
            # A NEIGHBOUR is strictly optional: it exists only to catch a day GCP
            # cross-listed, and nothing about the requested span depends on it. So no
            # failure of any kind may abort the run — not just the `requests` family. An
            # in-span year is different and re-raises, keeping the documented contract.
            if in_span:
                raise
            logger.debug("Neighbour manifest %s unavailable (%s); ignoring", manifest_url, exc)
            continue
        found = parse_year_manifest(manifest_url, html)
        if not found and in_span:
            # I1: reachable, parsed, and yielded nothing.
            logger.warning(
                "Year manifest %s listed no daily files; year %d is empty", manifest_url, year
            )
            empty.append(year)
        for day, url in found:
            # I7: `parse_year_manifest` deduplicates WITHIN one page; nothing deduplicated
            # ACROSS pages. Measured: a day listed by both wget1998 and wget1999 was fetched
            # twice and counted twice — `n_requested = n_downloaded = 2` for one file on
            # disk, doubling `total_bytes` and spending the polite-rate budget twice on the
            # same bytes. `n_requested` is the denominator `is_complete` reasons about, so a
            # duplicate inflated numerator and denominator together.
            if day in seen_days:
                logger.debug("Day %s listed by more than one manifest; keeping the first", day)
                continue
            seen_days.add(day)
            urls.append((day, url))
    urls.sort(key=lambda pair: pair[0])
    return urls, unavailable, empty


def parse_year_manifest(manifest_url: str, html: str) -> list[tuple[date, str]]:
    """Parse a ``wget{YYYY}.html`` page, returning ``(date, absolute_url)`` pairs."""
    soup = BeautifulSoup(html, "html.parser")
    seen: set[date] = set()
    out: list[tuple[date, str]] = []
    for anchor in soup.find_all("a"):
        href = anchor.get("href") if isinstance(anchor, Tag) else None
        if not isinstance(href, str):
            continue
        match = _DAILY_FILENAME_RE.search(href)
        if match is None:
            continue
        try:
            day = date(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
            )
        except ValueError:
            continue
        if day in seen:
            continue
        try:
            absolute = urllib.parse.urljoin(manifest_url, href)
        except ValueError:
            # `urljoin` raises `ValueError("Invalid IPv6 URL")` on an href like
            # `http://[::1/basketdata-2011-06-16.csv.gz`, which `_DAILY_FILENAME_RE.search`
            # matches — and it sat OUTSIDE the guard one statement above (review finding L3,
            # 2026-09-09). Two contracts broke: `download_archive`'s `Raises` documents
            # `ValueError` as meaning "end_date < start_date", and round 4's neighbour
            # comment promised "no failure of ANY kind may abort the run", while
            # `parse_year_manifest` runs outside the try that promise describes.
            #
            # Measured: one malformed anchor killed a 6,362-day fetch before writing a
            # single file — including days listed EARLIER in the same manifest.
            logger.warning("Malformed href %r in %s; skipping", href, manifest_url)
            continue
        seen.add(day)
        out.append((day, absolute))
    return out


# ---------------------------------------------------------------------------
# Internal helpers — fetching
# ---------------------------------------------------------------------------


def _build_session(user_agent: str) -> requests.Session:
    sess = requests.Session()
    sess.headers["User-Agent"] = user_agent
    return sess


def _fetch_text(
    sess: requests.Session,
    url: str,
    *,
    timeout: float,
    max_retries: int,
    initial_backoff: float,
) -> str:
    """GET ``url`` with retry-on-5xx semantics, returning the response body as text."""
    backoff = initial_backoff
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            response = sess.get(url, timeout=timeout)
            _classify_response(response, url)
            return response.text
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


#: HTTP statuses worth retrying. Named so a policy edit is one line in one place.
RETRYABLE_STATUS_FLOOR: Final[int] = 500
RETRYABLE_STATUS_CEILING: Final[int] = 600


def _classify_response(response: requests.Response, url: str) -> None:
    """Raise the right internal exception for a response, or return for a good one.

    One home for a decision this module made in two places (review finding R4,
    2026-09-09): `_fetch_text` for year manifests and `_download_one` for daily files.
    `download_event_registry` classifies inline, does not retry, and raises a different
    type — it is a different decision, not a third copy of this one; the original wording
    called it a third place and was wrong. The scaffolds around them were identical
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
    exception set names that case rather than pretending it cannot happen.
    """
    try:
        with path.open("rb") as fh:
            return fh.read(len(GZIP_MAGIC)) == GZIP_MAGIC
    except OSError:
        return False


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
                    raise _RetryableHTTPError(
                        f"{url} returned {bytes_written} bytes that are not a gzip stream"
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
                    raise _RetryableHTTPError(
                        f"{url} returned {bytes_written} bytes, below the "
                        f"{min_size_bytes}-byte completeness floor"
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
