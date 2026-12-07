"""Tests for ``gcpsig.acquisition.download.download_archive``.

The bulk-download library is exercised against a mocked HTTP layer
(``requests_mock``); no test in this file makes a live network call except the two
``@pytest.mark.network`` ones at the end, which CI excludes.

Since 2026-11-08 ``download_archive`` asks for every day of its span by URL rather than
through GCP's year manifests, which were gone (``docs/phase1_diagnostics.md``
2026-11-07). The mocked archive here therefore answers 404 for any URL it does not
serve, as the real one does, and a 404 is an absent day rather than a failed one.

**Fetching a real day before lock-in is RNG contact.** The live route is checked with a
HEAD, which carries no trial value, and the live fetch is skipped until lock-in.
"""

from __future__ import annotations

import gzip
import time
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import requests
import requests_mock as rm_module

from gcpsig.acquisition._gcp_format import ARCHIVE_END, ARCHIVE_START
from gcpsig.acquisition.download import (
    DAILY_URL_TEMPLATE,
    DEFAULT_MIN_SIZE_BYTES,
    DEFAULT_RATE_LIMIT_BPS,
    DEFAULT_USER_AGENT,
    RETRYABLE_STATUS_CEILING,
    RETRYABLE_STATUS_FLOOR,
    DayFailure,
    DownloadReport,
    _looks_like_gzip,
    download_archive,
)

# ---------------------------------------------------------------------------
# URL pattern construction
# ---------------------------------------------------------------------------


def test_daily_url_template_matches_gcp_documented_format() -> None:
    """The constant matches the example at https://global-mind.org/wget.html."""
    expected = "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-01.csv.gz"
    assert DAILY_URL_TEMPLATE.format(year=2010, month=1, day=1) == expected


def test_the_template_zero_pads_month_and_day() -> None:
    """Oracle: a URL written out by hand, for a day whose month and day are single digits."""
    assert DAILY_URL_TEMPLATE.format(year=2004, month=2, day=9) == (
        "https://global-mind.org/data/eggsummary/2004/basketdata-2004-02-09.csv.gz"
    )


# ---------------------------------------------------------------------------
# Helpers for the integration-style mocked tests
# ---------------------------------------------------------------------------


def _url(day: date) -> str:
    return DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day)


def _archive_holding_nothing(m: rm_module.Mocker) -> None:
    """Make every unregistered URL answer 404, as GCP's server does for a day it lacks.

    Registered FIRST: ``requests_mock`` tries the most recently registered matcher first, so
    a day a test serves afterwards overrides this. Without it an unserved day raises
    ``NoMockAddress``, a ``ConnectionError``, and reads as a failure rather than an absence.
    """
    m.get(rm_module.ANY, status_code=404)


def _gzip_magic_body(n: int) -> bytes:
    """Exactly ``n`` bytes that begin with the gzip magic number.

    For the resume test only, a file already on disk, which resume checks by its magic and
    size alone. The body is deliberately not a valid stream. A body FETCHED is now read to
    its end before it is kept (review round 11, O-I3), so the rate-limiter tests, which
    fetch theirs, use :func:`_gzip_of_length` instead.
    """
    assert n >= 2, "a gzip body cannot be shorter than its magic number"
    return b"\x1f\x8b" + b"x" * (n - 2)


def _gzip_of_length(n: int) -> bytes:
    """A complete gzip stream of exactly ``n`` bytes, for the tests that fetch a body.

    Stored (level-0) deflate blocks, so the length is the payload's plus a fixed overhead of
    23 bytes up to 64 KiB; the rate-limiter tests need an EXACT length to compute expected
    sleeps, and the fetch now refuses a body that does not decompress to its end.
    """
    overhead = len(gzip.compress(b"", compresslevel=0, mtime=0))
    body = gzip.compress(b"x" * (n - overhead), compresslevel=0, mtime=0)
    assert len(body) == n, "the stored-block overhead is not fixed at this length"
    return body


def _gzipped_payload(text: str | None = None, *, rows: int = 1200) -> bytes:
    """A valid gzip stream, ABOVE the completeness floor, for resume / rate-limit tests.

    Sized deliberately: `_download_one` now rejects a body below `min_size_bytes`
    (review finding I4, 2026-09-09), so a payload under 1 KB is no longer a "small
    valid stream" — it is exactly what the new guard exists to refuse. The previous
    default gzipped to well under the floor, which is also unrealistic: the smallest
    real archive day measured 0.57 MB (finding C5).

    Tests that want a body BELOW the floor should say so explicitly rather than relying
    on this default, so the intent is visible at the call site.
    """
    import io

    if text is None:
        # Varying values, like real trial sums — a constant column gzips to under
        # the floor even at 400 rows (measured: 854 bytes).
        text = "".join(f"13,{i},,{100 + i % 41},{99 - i % 37}\n" for i in range(rows))
    buf = io.BytesIO()
    with gzip.open(buf, "wb") as fh:
        fh.write(text.encode("utf-8"))
    return buf.getvalue()


# ---------------------------------------------------------------------------
# End-to-end mocked download_archive
# ---------------------------------------------------------------------------


def test_download_archive_fetches_each_day_at_its_url(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Two daily GETs and nothing else: no index page is read."""
    days = [date(2010, 1, 1), date(2010, 1, 2)]
    payload = _gzipped_payload()
    for d in days:
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=d.year, month=d.month, day=d.day), content=payload
        )

    report = download_archive(
        start_date=date(2010, 1, 1),
        end_date=date(2010, 1, 2),
        output_dir=tmp_path,
        rate_limit_bps=0,  # disable sleeping during tests
    )

    assert [r.url for r in requests_mock.request_history] == [
        "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-01.csv.gz",
        "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-02.csv.gz",
    ]
    assert report.n_requested == 2
    assert report.n_downloaded == 2
    assert report.n_skipped == 0
    assert report.n_failed == 0
    assert report.failed_dates == ()
    assert report.total_bytes == len(payload) * 2
    for d in days:
        target = tmp_path / f"basketdata-{d.isoformat()}.csv.gz"
        assert target.exists()
        assert target.stat().st_size == len(payload)
        # The bytes round-trip cleanly through gzip.
        with gzip.open(target, "rb") as fh:
            # Derived from the helper, not restated: `_gzipped_payload`'s default was
            # resized above the completeness floor (finding I4), and a hardcoded literal
            # here silently pinned the OLD default.
            assert fh.read() == gzip.decompress(_gzipped_payload())


class TestEveryDayOfTheSpanIsRequestedOnce:
    """The date walk replaces three manifest properties, each with a test that pinned it.

    - **Order.** It was a sort on the manifest's `(date, url)` pairs.
    - **One request per day.** Review finding I7, 2026-09-09: a day listed by two manifests
      was fetched twice.
    - **No day lost to the index.** Finding S1: a day listed only in a neighbouring year's
      manifest was never enumerated.

    A walk has none of those failure modes by construction, which is why the oracle here is
    a list of URLs written out by hand, not a second walk.
    """

    def test_a_year_boundary_is_crossed_in_date_order(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        _archive_holding_nothing(requests_mock)
        report = download_archive(
            start_date=date(2003, 12, 30),
            end_date=date(2004, 1, 2),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert [r.url for r in requests_mock.request_history] == [
            "https://global-mind.org/data/eggsummary/2003/basketdata-2003-12-30.csv.gz",
            "https://global-mind.org/data/eggsummary/2003/basketdata-2003-12-31.csv.gz",
            "https://global-mind.org/data/eggsummary/2004/basketdata-2004-01-01.csv.gz",
            "https://global-mind.org/data/eggsummary/2004/basketdata-2004-01-02.csv.gz",
        ]
        assert report.n_requested == 4

    @pytest.mark.parametrize(
        ("start", "end", "n_days"),
        [
            (date(2004, 2, 28), date(2004, 3, 1), 3),  # leap year: 29 February exists
            (date(2003, 2, 28), date(2003, 3, 1), 2),  # common year: it does not
            (date(2000, 2, 28), date(2000, 3, 1), 3),  # divisible by 400: a leap year
        ],
    )
    def test_february_has_the_calendar_s_length(
        self,
        tmp_path: Path,
        requests_mock: rm_module.Mocker,
        start: date,
        end: date,
        n_days: int,
    ) -> None:
        _archive_holding_nothing(requests_mock)
        report = download_archive(
            start_date=start, end_date=end, output_dir=tmp_path, rate_limit_bps=0
        )
        urls = [r.url for r in requests_mock.request_history]
        assert len(urls) == len(set(urls)) == n_days == report.n_requested

    def test_a_single_day_span_requests_that_day(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """`range(... + 1)`: an off-by-one would request nothing for a one-day span."""
        _archive_holding_nothing(requests_mock)
        day = date(2012, 8, 12)
        download_archive(start_date=day, end_date=day, output_dir=tmp_path, rate_limit_bps=0)
        assert [r.url for r in requests_mock.request_history] == [_url(day)]


def test_download_archive_skips_existing_non_empty_files(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Resume semantics: ``exists and size >= min_size_bytes`` ⇒ skip."""
    day = date(2010, 1, 1)
    # Pre-populate the target with a file larger than the resume threshold.
    target = tmp_path / f"basketdata-{day.isoformat()}.csv.gz"
    # A REAL gzip body: resume now asks the same question the write side asks (review
    # finding L1, 2026-09-09), so a non-gzip file under the canonical name is no longer
    # "already complete". The old fixture encoded the asymmetry S2 closed on one side only.
    target.write_bytes(_gzipped_payload())
    # The daily endpoint is registered but should never be hit.
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        status_code=500,  # would fail loudly if actually requested
    )

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    assert report.n_skipped == 1
    assert report.n_downloaded == 0
    assert report.n_failed == 0
    # File untouched.
    assert target.stat().st_size == len(_gzipped_payload())


def test_download_archive_redownloads_when_existing_file_is_too_small(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """A truncated leftover (< min_size_bytes) is overwritten."""
    day = date(2010, 1, 1)
    target = tmp_path / f"basketdata-{day.isoformat()}.csv.gz"
    target.write_bytes(b"truncated")  # 9 bytes, well under 1 KB threshold
    payload = _gzipped_payload()
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day), content=payload
    )

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    assert report.n_downloaded == 1
    assert report.n_skipped == 0
    assert target.read_bytes() == payload


def test_download_archive_retries_on_5xx_with_eventual_success(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """503 twice, then 200 — the file lands and the report counts one success."""
    day = date(2010, 1, 1)
    payload = _gzipped_payload()
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        [
            {"status_code": 503},
            {"status_code": 503},
            {"content": payload, "status_code": 200},
        ],
    )

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
        initial_backoff=0.0,  # zero backoff so the test is fast
    )
    assert report.n_downloaded == 1
    assert report.n_failed == 0


def test_download_archive_gives_up_after_max_retries_on_5xx(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Persistent 5xx exhausts retries and lands the day in failed_dates."""
    day = date(2010, 1, 1)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        status_code=503,
    )
    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
        max_retries=2,
        initial_backoff=0.0,
    )
    assert report.n_downloaded == 0
    assert report.n_failed == 1
    assert report.failed_dates == (day,)


class TestAbsentIsNotFailed:
    """A 404 day is one the archive does not hold; every other failure is transient.

    Until 2026-11-08 a daily 404 landed in `failed_dates`. A full run over either study's
    span meets 429 real gaps (`docs/phase1_diagnostics.md` 2026-11-07), and filing them
    with the timeouts would leave no way to tell what a rerun can recover.
    """

    def test_a_404_day_is_absent_and_the_run_continues(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
    ) -> None:
        _archive_holding_nothing(requests_mock)
        requests_mock.get(_url(date(2010, 1, 2)), content=_gzipped_payload())
        with caplog.at_level("WARNING", logger="gcpsig.acquisition.download"):
            report = download_archive(
                start_date=date(2010, 1, 1),
                end_date=date(2010, 1, 2),
                output_dir=tmp_path,
                rate_limit_bps=0,
            )
        assert report.n_downloaded == 1
        assert report.n_absent == 1
        assert report.absent_dates == (date(2010, 1, 1),)
        assert report.n_failed == 0
        assert report.failed_dates == ()
        assert not report.is_complete, "a span with a day missing is not complete"
        assert any(rec.levelname == "WARNING" for rec in caplog.records)

    def test_a_404_is_requested_once(self, tmp_path: Path, requests_mock: rm_module.Mocker) -> None:
        """A definitive answer: no retry, no backoff against a resource known to be absent."""
        _archive_holding_nothing(requests_mock)
        day = date(2010, 1, 1)
        download_archive(
            start_date=day,
            end_date=day,
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=3,
            initial_backoff=0.0,
        )
        assert [r.url for r in requests_mock.request_history] == [_url(day)]

    def test_a_connection_error_is_a_failure_not_an_absence(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The other direction: a timeout must not be filed as a gap in GCP's archive."""
        day = date(2011, 6, 15)
        requests_mock.get(_url(day), exc=requests.exceptions.ConnectTimeout("host unreachable"))
        report = download_archive(
            start_date=day, end_date=day, output_dir=tmp_path, rate_limit_bps=0, max_retries=0
        )
        assert report.failed_dates == (day,)
        assert report.absent_dates == ()
        assert not report.is_complete

    def test_a_span_the_archive_mostly_lacks_counts_every_day(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """K5's property, under the walk: the denominator is the span, not what was found.

        Finding K5 (2026-09-09) was a 518-day span reporting three days and a clean success,
        because `n_requested` counted what the manifests listed. Here 59 days are asked for,
        one is served, and the record says 58 are absent.
        """
        _archive_holding_nothing(requests_mock)
        requests_mock.get(_url(date(2011, 2, 14)), content=_gzipped_payload())
        report = download_archive(
            start_date=date(2011, 1, 1),
            end_date=date(2011, 2, 28),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.n_requested == 59
        assert report.n_downloaded == 1
        assert report.n_absent == 58
        assert not report.is_complete

    def test_the_counts_partition_the_span(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """Every day is exactly one of downloaded, skipped, absent or failed.

        Oracle: a four-day span built so each outcome happens once, counted by hand.
        """
        _archive_holding_nothing(requests_mock)
        downloaded, skipped, absent, failed = (date(2011, 6, d) for d in (15, 16, 17, 18))
        requests_mock.get(_url(downloaded), content=_gzipped_payload())
        (tmp_path / f"basketdata-{skipped.isoformat()}.csv.gz").write_bytes(_gzipped_payload())
        requests_mock.get(_url(failed), status_code=503)
        report = download_archive(
            start_date=downloaded,
            end_date=failed,
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert (report.n_downloaded, report.n_skipped, report.n_absent, report.n_failed) == (
            1,
            1,
            1,
            1,
        )
        assert report.absent_dates == (absent,)
        assert report.failed_dates == (failed,)
        assert report.n_requested == 4


def test_download_archive_rate_limit_paces_total_run(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Streaming a payload at a slow rate produces a measurable elapsed-time floor.

    We use a very low ``rate_limit_bps`` and a payload large enough that the
    rate-limit's expected sleep dominates the wall-clock — the test is
    timing-sensitive so we keep the budget loose.
    """
    day = date(2010, 1, 1)
    # A REAL gzip body. Until 2026-09-09 this was `b"x" * 4096`, which round 5's magic
    # check refuses — so the run downloaded nothing and the 11 s of wall clock was 1+2+4 s
    # of retry BACKOFF plus four aborted streams. Measured: `rate_limit_bps=0` still passed,
    # by 8.8x. With a real body the separation is 1.399 s (limiter on) against 0.021 s
    # (off), 67x (review finding V2).
    payload = _gzipped_payload(rows=1200)  # 4 KB of ungzipped bytes; opaque to the writer
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=payload,
    )
    rate = 4096  # 4 KB/s -> theoretical minimum = 1.0 s for a 4 KB payload
    started = time.monotonic()
    download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=rate,
        chunk_size=512,  # 8 chunks
    )
    elapsed = time.monotonic() - started
    # Allow generous slack for CI jitter, but require at least ~80% of the
    # theoretical minimum so an absent rate limiter would clearly fail.
    assert elapsed >= 0.8, f"elapsed {elapsed:.3f}s was below the rate-limit floor"


def test_download_archive_pseudorandom_raises_not_implemented(tmp_path: Path) -> None:
    """The pseudorandom path is stubbed pending a canonical URL."""
    with pytest.raises(NotImplementedError, match=r"pseudorandom|algorithmic-control"):
        download_archive(
            start_date=date(2010, 1, 1),
            end_date=date(2010, 1, 1),
            output_dir=tmp_path,
            pseudorandom=True,
        )


def test_download_archive_rejects_inverted_date_range(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="before start_date"):
        download_archive(
            start_date=date(2010, 1, 2),
            end_date=date(2010, 1, 1),
            output_dir=tmp_path,
        )


def test_download_archive_uses_polite_user_agent_header(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """The default User-Agent identifies the project; manifest GETs carry it."""
    day = date(2010, 1, 1)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzipped_payload(),
    )
    download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    history = requests_mock.request_history
    assert history, "expected at least one mocked request"
    for request in history:
        assert request.headers.get("User-Agent") == DEFAULT_USER_AGENT


def test_download_archive_filters_to_requested_date_range(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """The archive serves days either side of the span; neither is requested."""
    days = [date(2010, 1, 1), date(2010, 1, 2), date(2010, 1, 3), date(2010, 1, 4)]
    payload = _gzipped_payload()
    for d in days:
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=d.year, month=d.month, day=d.day),
            content=payload,
        )
    report = download_archive(
        start_date=date(2010, 1, 2),
        end_date=date(2010, 1, 3),
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    assert [r.url for r in requests_mock.request_history] == [_url(days[1]), _url(days[2])]
    assert report.n_requested == 2
    assert report.n_downloaded == 2
    assert (tmp_path / "basketdata-2010-01-01.csv.gz").exists() is False
    assert (tmp_path / "basketdata-2010-01-04.csv.gz").exists() is False
    assert (tmp_path / "basketdata-2010-01-02.csv.gz").exists() is True
    assert (tmp_path / "basketdata-2010-01-03.csv.gz").exists() is True


# ---------------------------------------------------------------------------
# DownloadReport sanity
# ---------------------------------------------------------------------------


def test_download_report_is_a_frozen_dataclass(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    _archive_holding_nothing(requests_mock)
    report = download_archive(
        start_date=date(2010, 1, 1),
        end_date=date(2010, 1, 1),
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    assert isinstance(report, DownloadReport)
    with pytest.raises((AttributeError, Exception)):
        report.n_requested = 999  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Live archive — a HEAD now; the fetch waits for lock-in
# ---------------------------------------------------------------------------


@pytest.mark.network
def test_live_daily_route_serves_a_gzip_without_any_trial_being_read() -> None:
    """The route is up, checked by headers alone: a HEAD carries no body.

    Replaces the fetch below as the live check, 2026-11-08. On 2026-11-07 the route answered
    200 again, and the fetch's `xfail` would have turned into a real download of a 2010 day
    the next time anyone ran `-m network`. Oracle: 2010-01-01 answered `200`,
    `application/x-gzip` and `Content-Length: 5272547` on 2026-11-07
    (`docs/phase1_diagnostics.md`). Only the type and the floor are asserted, since the
    length is GCP's to change.
    """
    response = requests.head(
        _url(date(2010, 1, 1)),
        headers={"User-Agent": DEFAULT_USER_AGENT},
        timeout=30,
        allow_redirects=False,
    )
    assert response.status_code == 200
    assert response.headers.get("Content-Type") == "application/x-gzip"
    assert int(response.headers.get("Content-Length", "0")) >= DEFAULT_MIN_SIZE_BYTES
    assert response.content == b"", "a HEAD must not have returned a body"


@pytest.mark.network
@pytest.mark.skip(
    reason=(
        "Fetching a real day before lock-in is RNG contact (docs/freeze_provenance.md §1). "
        "The route is live as of 2026-11-07, so this would download 2010-01-01. Remove this "
        "marker in a separate commit after lock-in."
    )
)
def test_live_archive_2010_01_01_returns_valid_gzipped_csv(tmp_path: Path) -> None:
    """Sanity-check fetch of one specific day from the live archive.

    Asserted invariants, after lock-in:

    1. ``download_archive`` returns a ``DownloadReport`` with
       ``n_downloaded == 1`` and ``n_failed == 0``.
    2. The on-disk file is a valid gzip stream.
    3. The decompressed text starts with the expected GCP record-type
       prefixes (``10,...``, ``11,...``).
    """
    target_day = date(2010, 1, 1)
    report = download_archive(
        start_date=target_day,
        end_date=target_day,
        output_dir=tmp_path,
    )
    assert report.n_downloaded == 1, report
    assert report.n_failed == 0, report
    assert report.n_absent == 0, report
    target = tmp_path / f"basketdata-{target_day.isoformat()}.csv.gz"
    assert target.exists()
    with gzip.open(target, "rt", encoding="utf-8") as fh:
        head = fh.read(200)
    assert head.startswith(("10,", "11,")), f"unexpected file header: {head[:40]!r}"


# ---------------------------------------------------------------------------
# The one constant here that comes from outside the project
# ---------------------------------------------------------------------------


def test_default_rate_limit_is_gcps_documented_125_kb_per_second() -> None:
    """``--limit-rate=125k`` from https://global-mind.org/wget.html, in bytes/s.

    The URL template above is pinned literally against the same page (the year
    manifest's template was too, until it went with the manifests on 2026-11-08); the
    rate GCP asks bulk users to hold to was not. No test can exercise the
    default rate — doing so would make the suite download at 125 KB/s — so the
    constant is reachable only by assertion, and all five of its mutants
    survived, including ``125 * 1024 → 125 / 1024``. That one turns a
    ``Final[int]`` into 0.12 and makes ``expected_elapsed = bytes / rate`` a
    thousand times too large: every real download would pace itself into
    effectively never finishing, and the archive host would see a client that
    ignores the rate it published.
    """
    assert DEFAULT_RATE_LIMIT_BPS == 125 * 1024
    assert DEFAULT_RATE_LIMIT_BPS == 128_000
    assert isinstance(DEFAULT_RATE_LIMIT_BPS, int)


# ---------------------------------------------------------------------------
# Resume threshold — at the boundary, not a kilobyte either side of it
# ---------------------------------------------------------------------------


def test_resume_skips_a_file_of_exactly_min_size_bytes(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """ "at least this many bytes is considered complete" — ``>=``, so equality skips.

    The two resume fixtures sit at 2048 bytes (skip) and 9 bytes (re-download),
    a kilobyte either side of the threshold, so ``>=`` could tighten to ``>``
    and both still pass. Tightened, a file whose size lands exactly on the
    threshold is re-downloaded on every resume — harmless once, but the resume
    path exists so that a 17-year bulk pull can be restarted, and a day that
    never counts as complete never stops being fetched.

    ``min_size_bytes`` is passed explicitly so this tests the comparison rather
    than the value of the default.
    """
    day = date(2010, 1, 1)
    threshold = 2048
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=b"REPLACED",
    )
    target = tmp_path / f"basketdata-{day.isoformat()}.csv.gz"
    # Exactly `threshold` bytes AND a real gzip stream — the two conditions resume now
    # requires. `_gzip_magic_body` gives the exact length; the magic prefix satisfies L1.
    target.write_bytes(_gzip_magic_body(threshold))
    assert target.stat().st_size == threshold, "fixture must land exactly on the boundary"

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
        min_size_bytes=threshold,
    )

    assert report.n_skipped == 1
    assert report.n_downloaded == 0
    assert target.read_bytes() == _gzip_magic_body(threshold)


def test_download_archive_creates_a_nested_output_directory(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """ "Destination directory. Created if missing" — including its parents.

    The default is ``Path("data/raw")``, so on a fresh checkout the first call
    has to create ``data/`` on the way. Every fixture passed ``tmp_path``
    itself, which already exists, leaving ``parents=True`` free to flip.
    """
    day = date(2010, 1, 1)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzipped_payload(),
    )
    out_dir = tmp_path / "data" / "raw"
    assert not out_dir.parent.exists()

    report = download_archive(start_date=day, end_date=day, output_dir=out_dir, rate_limit_bps=0)

    assert report.n_downloaded == 1
    assert (out_dir / f"basketdata-{day.isoformat()}.csv.gz").exists()


def test_report_elapsed_seconds_is_a_duration_not_a_clock_reading(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """``elapsed = monotonic() - started``; the sign was never checked.

    ``time.monotonic()``'s zero is arbitrary (seconds since boot on Linux), so
    ``- started`` → ``+ started`` still yields a plausible-looking positive
    float — roughly twice the machine's uptime — and no assertion in the file
    looks at ``elapsed_seconds`` at all. The oracle here is the test's own
    wall clock, which is independent of the module's.
    """
    day = date(2010, 1, 1)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzipped_payload(),
    )

    before = time.perf_counter()
    report = download_archive(start_date=day, end_date=day, output_dir=tmp_path, rate_limit_bps=0)
    wall = time.perf_counter() - before

    assert report.elapsed_seconds >= 0.0
    assert report.elapsed_seconds <= wall + 0.5


# ---------------------------------------------------------------------------
# Retry schedule and rate-limit pacing, on a clock the test controls
# ---------------------------------------------------------------------------


class _FakeClock:
    """A monotonic clock that advances only when something sleeps.

    Substituted for the ``time`` module inside ``gcpsig.acquisition.download``,
    so ``monotonic()`` and ``sleep()`` in that module resolve here. ``sleep``
    reproduces the real one's rejection of a negative duration — that rejection
    is the observable difference for the ``sleep_for > 0`` guard.
    """

    def __init__(self, tick: float = 0.0) -> None:
        self.now = 1_000.0
        self.tick = tick
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        self.now += self.tick
        return self.now

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        self.sleeps.append(seconds)
        self.now += seconds


def test_retry_backoff_doubles_and_stops_after_max_retries(
    tmp_path: Path, requests_mock: rm_module.Mocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ "Initial retry delay in seconds; doubled after each subsequent retry attempt."

    Every existing retry test passes ``initial_backoff=0.0``, which makes the
    whole backoff schedule unobservable: ``*= 2`` could become ``/= 2``,
    ``*= 3`` or ``*= 1`` and nothing would change. The attempt *count* was
    equally free — ``range(max_retries + 1)`` could drop to ``range(max_retries)``
    (one fetch fewer than promised) and ``attempt >= max_retries`` could become
    ``attempt >`` (one extra backoff sleep after the final attempt, against a
    host we have already failed against three times).

    Oracle: the docstring's own rule. With ``max_retries = 2`` and an initial
    backoff of 0.25 s, a permanently failing endpoint gets 3 requests and
    2 sleeps, of 0.25 s and 0.5 s.
    """
    clock = _FakeClock()
    monkeypatch.setattr("gcpsig.acquisition.download.time", clock)
    day = date(2010, 1, 1)
    daily_url = DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day)
    requests_mock.get(daily_url, status_code=503)

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
        max_retries=2,
        initial_backoff=0.25,
    )

    assert report.n_failed == 1
    assert [req.url for req in requests_mock.request_history].count(daily_url) == 3
    assert clock.sleeps == [0.25, 0.5]


def test_rate_limiter_sleeps_one_chunk_worth_of_time_per_chunk(
    tmp_path: Path, requests_mock: rm_module.Mocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pacing is ``expected − actual``; the existing test only bounds it below.

    ``test_download_archive_rate_limit_paces_total_run`` asserts
    ``elapsed >= 0.8``, so every corruption that makes the limiter sleep *more*
    passes it — including ``expected_elapsed - actual_elapsed`` →
    ``expected + actual``, which compounds: each chunk's sleep includes all the
    time already slept, so the transfer's wall clock grows geometrically in the
    number of chunks instead of linearly in the bytes.

    On a clock that advances only when the code sleeps, the schedule has a
    closed form: after chunk *k* the transfer owes ``k·C/R`` seconds and has
    spent ``(k−1)·C/R``, so every sleep is exactly ``C/R``.
    """
    clock = _FakeClock()
    monkeypatch.setattr("gcpsig.acquisition.download.time", clock)
    day = date(2010, 1, 1)
    chunk, rate, n_chunks = 512, 4096, 8
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzip_of_length(chunk * n_chunks),
    )

    download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=rate,
        chunk_size=chunk,
    )

    assert clock.sleeps == [chunk / rate] * n_chunks
    assert sum(clock.sleeps) == pytest.approx((chunk * n_chunks) / rate)


def test_rate_limiting_applies_at_the_slowest_positive_rate(
    tmp_path: Path, requests_mock: rm_module.Mocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ "Set to 0 to disable" — so 1 byte per second is enabled, not disabled.

    ``rate_limit_bps > 0`` could widen to ``> 1`` and the only configuration
    that would notice is the smallest positive one. Thirty bytes at 1 B/s is a
    thirty-second transfer, which is instant on a clock the test owns.
    """
    clock = _FakeClock()
    monkeypatch.setattr("gcpsig.acquisition.download.time", clock)
    day = date(2010, 1, 1)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzip_of_length(30),
    )

    download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=1,
        chunk_size=1,
        # This test's body is thirty bytes on purpose, the smallest complete gzip stream
        # near it — it measures the limiter, not completeness. `_download_one` now rejects a
        # body under `min_size_bytes` (finding I4), so the floor is lifted explicitly here
        # rather than left to a fixture that happens to squeak past it.
        min_size_bytes=0,
    )

    assert clock.sleeps == [1.0] * 30


def test_rate_limiter_never_sleeps_a_negative_duration(
    tmp_path: Path, requests_mock: rm_module.Mocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ceiling the transfer never approaches must produce no sleep at all.

    ``if sleep_for > 0`` is the guard that keeps a *negative* remainder — the
    transfer is already behind the pace it was allowed — out of ``time.sleep``,
    which rejects negative durations. Every fixture ran at a rate slow enough
    that the remainder was always positive, so the guard could widen to
    ``sleep_for > -1`` and crash the download on the first chunk of any
    transfer that outruns its ceiling.

    Here the clock ticks a millisecond per reading and the ceiling is 1 TB/s,
    so the remainder is negative on every chunk.
    """
    clock = _FakeClock(tick=1e-3)
    monkeypatch.setattr("gcpsig.acquisition.download.time", clock)
    day = date(2010, 1, 1)
    # A complete gzip stream so the fetch keeps it (findings S2, O-I3); the exact
    # 2048-byte length is what the sleep arithmetic below depends on.
    payload = _gzip_of_length(2048)
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=payload,
    )

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=10**12,
        chunk_size=512,
    )

    assert report.n_downloaded == 1
    assert report.n_failed == 0
    assert clock.sleeps == []
    assert (tmp_path / f"basketdata-{day.isoformat()}.csv.gz").read_bytes() == payload


class TestPreRegisteredSpanIsVisibleInTheRecord:
    """K1 — §4.1's span had no home in code or config.

    §4.1: "The full GCP raw archive (**1998-08-01 through 2015-12-31**)". Until
    2026-09-09 that interval existed in no constant and bound no fetch —
    `download_archive` takes both dates as required positional arguments with no defaults
    and no bound, so a request for 2020 succeeded and nothing recorded that it lay outside
    the pre-registered span. The §4.3 tuning/main/replication splits partition this
    interval, so an unhomed span leaves those boundaries unhomed too.

    The constants are a SPAN, not a clamp: fetching a neighbouring day to diagnose a
    format question stays legal. What changed is that the record says which it was.
    """

    def test_the_constants_are_the_pre_registered_interval(self) -> None:
        assert ARCHIVE_START == date(1998, 8, 1)
        assert ARCHIVE_END == date(2015, 12, 31)

    def test_a_request_inside_the_span_is_recorded_as_such(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        # One day, not the year this used to request: under the date walk every unserved
        # day of a year is absent, and this test is about the span flag.
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.within_pre_registered_span
        assert report.is_complete

    def test_a_request_outside_the_span_is_flagged_not_refused(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The oracle for the test above: the flag must be capable of being False."""
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2020, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2020, 6, 15),
            end_date=date(2020, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.n_downloaded == 1, "the fetch must still work — this is a span, not a clamp"
        assert not report.within_pre_registered_span


class TestUserAgentIsIdentifiable:
    """C1 — the User-Agent was named as pinned and was not pinned at all.

    `download.py` claimed everything above its dividing line was "fixed by GCP and
    pinned by a test that cites the source", naming the User-Agent as one of four.
    Measured 2026-09-09: replacing the string entirely with `"MUTANT-UA/9.9"` left all
    319 tests green. The only test naming it asserts the sent header equals the
    constant, so both sides move together and no value is pinned.

    The fix is deliberately NOT a literal pin. What GCP's wget page fixes is the
    *requirement that bulk users be identifiable*, not our particular string — pinning
    the literal would invent an authority the source does not give, which is the defect
    this round has already found three times in the other direction. The PROPERTY is
    what the source constrains, so the property is what is asserted here.
    """

    @staticmethod
    def _identifies_project_and_route(ua: str) -> bool:
        """The predicate both the assertion and its oracle use.

        Extracted 2026-09-09 (review finding V3): the oracle below re-TYPED this predicate
        rather than calling it, so it read nothing from the module and reduced to
        `not (False and False)` five times. Measured: weakening the real assertion to
        `"/" in DEFAULT_USER_AGENT` — which every impersonating agent the oracle names
        satisfies — left the oracle green. An anti-vacuity guard that shares no code with
        what it guards cannot hold it to anything.
        """
        low = ua.strip().lower()
        return bool(low) and "gcpsig" in low and "http" in low

    def test_the_default_identifies_the_project_and_a_contact_route(self) -> None:
        assert self._identifies_project_and_route(DEFAULT_USER_AGENT)

    def test_an_anonymous_or_impersonating_agent_would_fail_this(self) -> None:
        """The oracle: the assertions above must be capable of rejecting something."""
        for bad in ("", "   ", "MUTANT-UA/9.9", "Mozilla/5.0", "python-requests/2.31.0"):
            assert not self._identifies_project_and_route(bad), f"{bad!r} would pass the test above"

    def test_the_header_actually_sent_is_the_default(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """Kept from the pre-existing test: the property is worth nothing unsent.

        This is the assertion that was already there. It is retained rather than
        replaced — it defends that the header reaches the wire, which the property
        assertions above do not.
        """
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert requests_mock.request_history
        for request in requests_mock.request_history:
            assert request.headers.get("User-Agent") == DEFAULT_USER_AGENT


class TestATotalOutageIsNeverComplete:
    """I1's property, under the walk: no outage may read as a perfect fetch.

    Finding I1 (2026-09-09) was a manifest answering 200 with a repair interstitial: it
    yielded no days, so `is_complete` read True over 6,362 days. The host has since shown
    both outage shapes. It answered 404 everywhere from 2026-05-06, and an interstitial at
    200 is the other one. Each shape must leave every day accounted for and the run
    incomplete.
    """

    SPAN = (date(1998, 8, 1), date(1998, 8, 10))

    def test_an_interstitial_at_200_fails_every_day(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        requests_mock.get(rm_module.ANY, text="<html><body>Archive under repair</body></html>")
        report = download_archive(
            start_date=self.SPAN[0],
            end_date=self.SPAN[1],
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_requested == 10
        assert report.n_failed == 10
        assert report.n_downloaded == 0
        assert not report.is_complete

    def test_a_404_everywhere_makes_every_day_absent_and_says_the_route_may_be_down(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
    ) -> None:
        _archive_holding_nothing(requests_mock)
        with caplog.at_level("WARNING", logger="gcpsig.acquisition.download"):
            report = download_archive(
                start_date=self.SPAN[0],
                end_date=self.SPAN[1],
                output_dir=tmp_path,
                rate_limit_bps=0,
            )
        assert report.n_requested == report.n_absent == 10
        assert not report.is_complete
        # One record per day, plus the run-level one that names the possibility of a dead
        # route. Counted rather than matched on wording.
        assert sum(rec.levelname == "WARNING" for rec in caplog.records) == 11

    def test_a_real_fetch_is_still_complete(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The oracle: `is_complete` must still be capable of being True."""
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.is_complete
        assert report.absent_dates == () and report.failed_dates == ()


class TestShortBodiesAreNotCountedAsDownloads:
    """I4 — `min_size_bytes` guarded the read side of its own decision, not the write side.

    Its comment defines it as "a file already on disk with at least this many bytes is
    considered complete", and until 2026-09-09 the run that PRODUCED a 0-byte file declared
    it downloaded and the archive complete, while the next run reading the identical bytes
    declared it incomplete and re-fetched. Measured: zero-byte, 500-byte, truncated-gzip and
    HTML-error-page bodies all gave `n_downloaded=1, n_failed=0, is_complete=True`.
    """

    @pytest.mark.parametrize(
        "body",
        [
            b"",
            b"x" * 500,
            b"<html><body>503 Service Unavailable</body></html>",
            # A VALID gzip stream below the floor. Without this case the class was vacuous
            # (review finding V1, 2026-09-09): all three bodies above fail the gzip magic
            # check added in round 5, which runs BEFORE the floor check, so deleting the
            # floor guard entirely left all 364 tests green. Two guards, one exception type
            # — `testing_instructions.md` §2.6. The truncated-gzip case this class's own
            # docstring names as measured was the one absent from the list.
            # ``mtime=0``: the stream is this case's test id, and the header's default time
            # stamp made two xdist workers that collected a second apart disagree on it
            # ("Different tests were collected", 2026-11-23).
            gzip.compress(b"13,0,,100\n", mtime=0),
        ],
    )
    def test_a_body_below_the_floor_is_a_failure_not_a_download(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, body: bytes
    ) -> None:
        requests_mock.get(DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=body)
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_downloaded == 0
        assert report.n_failed == 1
        assert not report.is_complete
        assert not (tmp_path / "basketdata-2011-06-15.csv.gz").exists(), "junk left on disk"


class TestNumericKeywordsAreValidated:
    """I6 — negative keywords failed somewhere unrecognisable, or not at all.

    Measured against a HEALTHY server: `max_retries=-1` raised a bare `AssertionError` from
    an internal invariant (and `TypeError` under `-O`, so the type depended on an
    interpreter flag). `initial_backoff=-1.0` was worse in blast radius — `time.sleep` raised
    from inside an except clause the day loop does not catch, so the first transient 5xx in a
    6,362-day fetch aborted the whole run, with the type this function documents as meaning
    "end_date < start_date".
    """

    @pytest.mark.parametrize(
        ("kwargs", "token"),
        [
            ({"max_retries": -1}, "max_retries"),
            ({"initial_backoff": -1.0}, "initial_backoff"),
            ({"chunk_size": 0}, "chunk_size"),
            ({"min_size_bytes": -1}, "min_size_bytes"),
        ],
    )
    def test_a_negative_keyword_raises_value_error_before_any_request(
        self, tmp_path: Path, kwargs: dict[str, object], token: str
    ) -> None:
        with pytest.raises(ValueError, match=token):
            download_archive(
                start_date=date(2011, 6, 15),
                end_date=date(2011, 6, 15),
                output_dir=tmp_path,
                **kwargs,  # type: ignore[arg-type]
            )


class TestDownloadedBytesMustBeGzip:
    """S2 — `.csv.gz` was a filename, not a check.

    Round 3's write-side floor validates a byte COUNT. Measured: a 1,055-byte "Archive
    under repair" HTML page clears the 1,024-byte floor, is stored under the canonical
    daily name, reported `is_complete=True`, and skipped forever by resume on the same
    count — while `clean_archive` raised `gzip.BadGzipFile`, a type outside `load_raw_day`'s
    documented set, caught by nobody, aborting a whole cleaning run on one bad day. An
    interstitial served at 200 is the host's documented current state.
    """

    @pytest.mark.parametrize(
        ("label", "body"),
        [
            (
                "html interstitial",
                b"<html><body><h1>Archive under repair</h1>"
                + b"<p>x</p>" * 130
                + b"</body></html>",
            ),
            ("plain text error", b"503 Service Unavailable\n" * 60),
        ],
    )
    def test_a_non_gzip_body_above_the_floor_is_refused(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, label: str, body: bytes
    ) -> None:
        assert len(body) > 1024, f"{label} must clear the byte floor, or this proves nothing"
        requests_mock.get(DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=body)
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_downloaded == 0
        assert report.n_failed == 1
        assert not report.is_complete
        assert not (tmp_path / "basketdata-2011-06-15.csv.gz").exists()

    def test_a_real_gzip_body_is_still_accepted(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The oracle: the magic check must not reject an ordinary archive body."""
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.n_downloaded == 1 and report.is_complete


#: A whole archive body, and the same cut short of its end: above the floor, opening with the
#: magic, and not a complete stream (review round 11, O-I3).
_WHOLE = _gzipped_payload(rows=4000)
_TRUNCATED = _WHOLE[:-100]


class TestEveryFailureSaysWhy:
    """Review round 11. A failed day carries why, and the size of a body refused, so the fetch
    manifest can tell 2014-01-01's measured 46-byte body from a timeout or a status (F-S-D =
    F-I1); and a body that does not decompress to its end is refused, not kept (O-I3). Oracles:
    each body's length and construction, the status served, and ``gzip.decompress`` refusing
    the truncated body."""

    DAY = date(2014, 1, 1)

    def test_the_truncated_body_is_what_the_case_says(self) -> None:
        assert len(_TRUNCATED) >= DEFAULT_MIN_SIZE_BYTES
        assert _TRUNCATED[:2] == b"\x1f\x8b"
        with pytest.raises(EOFError):
            gzip.decompress(_TRUNCATED)
        assert gzip.decompress(_WHOLE)

    @pytest.mark.parametrize(
        ("response", "failure"),
        [
            ({"content": b"<html>no such day</html>".ljust(46, b" ")}, ("not_gzip", 46)),
            ({"content": _gzip_of_length(46)}, ("below_size_floor", 46)),
            ({"content": _TRUNCATED}, ("incomplete_gzip", len(_TRUNCATED))),
            ({"status_code": 503}, ("http_status", None)),
            ({"status_code": 403}, ("http_status", None)),
            ({"exc": requests.ConnectionError}, ("request_error", None)),
        ],
        ids=["46_bytes_not_gzip", "46_bytes_of_gzip", "truncated", "a_5xx", "a_403", "no_answer"],
    )
    def test_a_failure_records_why_and_the_body_it_refused(
        self,
        tmp_path: Path,
        requests_mock: rm_module.Mocker,
        response: dict[str, Any],
        failure: tuple[str, int | None],
    ) -> None:
        requests_mock.get(_url(self.DAY), **response)
        report = download_archive(
            start_date=self.DAY,
            end_date=self.DAY,
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_downloaded == 0 and report.failed_dates == (self.DAY,)
        assert report.failures == (DayFailure(self.DAY, *failure),)
        assert not (tmp_path / f"basketdata-{self.DAY.isoformat()}.csv.gz").exists()

    def test_the_whole_body_is_kept(self, tmp_path: Path, requests_mock: rm_module.Mocker) -> None:
        """The mirror: the same body uncut is a download, with no failure."""
        requests_mock.get(_url(self.DAY), content=_WHOLE)
        report = download_archive(
            start_date=self.DAY, end_date=self.DAY, output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.n_downloaded == 1 and report.failures == ()
        assert (tmp_path / f"basketdata-{self.DAY.isoformat()}.csv.gz").read_bytes() == _WHOLE


def test_the_completion_log_names_every_loss_mode(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """S7 — `download_archive` has no production caller, so this log IS the record.

    History: `empty_years` (round 3) and `within_pre_registered_span` (round 1) both reached
    the dataclass and neither reached the summary line an operator greps, and corrupting a
    token's format string to `f4iled=%d` left the suite green while the fixture gave it no
    content (review finding V5). Since 2026-11-08 the loss modes are an absent day and a
    failed day, and this run has one of each, out of §4.1's span, so every token has content.
    """
    _archive_holding_nothing(requests_mock)
    requests_mock.get(_url(date(2016, 1, 2)), status_code=500)
    with caplog.at_level("INFO", logger="gcpsig.acquisition.download"):
        report = download_archive(
            start_date=date(2016, 1, 1),
            end_date=date(2016, 1, 2),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
    assert (report.n_absent, report.n_failed) == (1, 1)
    assert not report.within_pre_registered_span
    assert not report.is_complete

    done = next(r.message for r in caplog.records if "download_archive done" in r.message)
    for token in (
        "requested=2",
        "absent=1",
        "failed=1",
        "within_pre_registered_span=False",
        "complete=False",
    ):
        assert token in done, f"{token!r} missing from the run's only durable record"


class TestRetryableBandIsPinnedOnBothPaths:
    """R4 — the retry policy lived in two copies and three of four mutations survived.

    `_fetch_text` (year manifests) and `_download_one` (daily files) each carried their own
    scaffold, identical modulo indentation. Measured: widening the retryable floor
    `500 -> 502` survived the whole 52-test download suite on BOTH loops, and flattening
    the backoff factor survived on the manifest loop. The test written for this duplication
    killed neither, because it uses 503 — still >= 502 — with `initial_backoff=0.0`.

    The classification now has one home, so the two cannot diverge. That removes the
    divergence risk and does not by itself pin the BAND, which is what these cases do — at
    500, the floor exactly, on both paths. The blast radii are asymmetric by ~365x: an
    exhausted retry on the daily path costs one day and lands in `failed_dates`; on the
    manifest path it costs a whole year's enumeration.

    *Since 2026-11-08* there is one path: the manifests and `_fetch_text` were removed, and
    the manifest case with them. The daily case below is the one that still pins the floor.
    """

    def test_the_floor_is_the_documented_value(self) -> None:
        assert RETRYABLE_STATUS_FLOOR == 500
        assert RETRYABLE_STATUS_CEILING == 600

    def test_a_500_daily_file_is_retried(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The daily path, at the floor exactly."""
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15),
            [{"status_code": 500}, {"content": _gzipped_payload()}],
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
            initial_backoff=0.0,
        )
        assert report.n_downloaded == 1 and report.n_failed == 0


class TestSpanBoundariesAndFailurePaths:
    """Mutation campaign (2026-09-09) — five survivors, four in code added this chunk.

    421 mutants, 320 of 415 scored detected (77.1%), against 314 (75.7%) before this
    round's tests — the figures in `docs/phase1_diagnostics.md` 2026-09-09 (fourth entry).
    (Corrected 2026-09-09, review finding L6: this read "313 killed (75.6%)", a number
    appearing nowhere in that record and not equal to 313/415 or 313/421 either.) The survivors below are the ones that move behaviour
    rather than message text; the rest are message content (`CLAUDE.md`: an exception's
    type is behaviour, its text is not), `shape[-1] == shape[0]` on a 1-D array, and
    guards whose mutant reaches the same rejection by another route.
    """

    @staticmethod
    def _one_day(m: rm_module.Mocker, day: date) -> None:
        m.get(
            DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
            content=_gzipped_payload(),
        )

    @pytest.mark.parametrize("edge", [ARCHIVE_START, ARCHIVE_END])
    def test_the_span_endpoints_are_inside_the_span(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, edge: date
    ) -> None:
        """`<=` on both ends. Round 1's test used 2011 — well inside — so neither edge was pinned.

        §4.1 reads "1998-08-01 **through** 2015-12-31", which includes both days. Both
        `ARCHIVE_START <= start_date` and `end_date <= ARCHIVE_END` survived being tightened
        to `<`.
        """
        self._one_day(requests_mock, edge)
        report = download_archive(
            start_date=edge, end_date=edge, output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.within_pre_registered_span, f"{edge} is inside §4.1's span"

    def test_a_day_outside_the_span_is_still_flagged(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The oracle: the flag must be capable of being False at the adjacent day."""
        outside = date(2016, 1, 1)
        self._one_day(requests_mock, outside)
        report = download_archive(
            start_date=outside, end_date=outside, output_dir=tmp_path, rate_limit_bps=0
        )
        assert not report.within_pre_registered_span

    def test_a_4xx_that_is_not_404_is_a_failure(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """`_classify_response`'s `raise_for_status()` was droppable.

        404 has its own branch and 5xx has its own; everything else — 403 Forbidden, 410
        Gone, 429 — reaches `raise_for_status`. Dropping it made those statuses succeed
        with whatever body came back.
        """
        # The body must be a VALID, above-floor gzip stream, or the content guards added in
        # rounds 3-5 reject it regardless and the status check is never isolated. My first
        # version of this test used `b"forbidden"` — nine non-gzip bytes — and the mutant
        # that drops `raise_for_status` survived it for exactly that reason.
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15),
            status_code=403,
            content=_gzipped_payload(),
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_downloaded == 0
        assert report.n_failed == 1
        assert not (tmp_path / "basketdata-2011-06-15.csv.gz").exists()

    def test_an_unreadable_file_is_not_treated_as_gzip(self, tmp_path: Path) -> None:
        """`_looks_like_gzip`'s `except OSError: return False` was flippable to True.

        The failure direction matters: returning True on a file that cannot be opened would
        commit an unverified download, which is the whole point of the check.
        """
        missing = tmp_path / "nope.csv.gz"
        assert not _looks_like_gzip(missing)
        real = tmp_path / "real.csv.gz"
        real.write_bytes(_gzipped_payload())
        assert _looks_like_gzip(real)


class TestLinearLensFixes:
    """Round 8 — three behavioural findings, all against code this round wrote.

    The third, L3 (a malformed manifest `href` aborting the run), went with the manifests on
    2026-11-08: the walk reads no page, so no anchor can reach `urljoin`.
    """

    def test_resume_does_not_skip_a_non_gzip_file(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """L1 — round 5 closed the write side of the gzip question and left the read side.

        The mirror of I4, which round 3 fixed by observing that `min_size_bytes` guarded
        the read side and not the write side. Measured before the fix: a 1,095-byte
        "Archive under repair" page under the canonical daily name was skipped, counted,
        and reported `is_complete=True`, while `load_raw_day` refused the same file. That
        population is the reachable one — `download_archive` has no production caller, so
        an operator following GCP's published `wget` protocol deposits exactly these.
        """
        day = date(2011, 6, 15)
        target = tmp_path / f"basketdata-{day.isoformat()}.csv.gz"
        target.write_bytes(b"<html><body>Archive under repair</body></html>" * 24)
        assert target.stat().st_size > 1024, "must clear the byte floor, or this proves nothing"

        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=day, end_date=day, output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.n_skipped == 0, "a non-gzip file is not 'already complete'"
        assert report.n_downloaded == 1
        assert _looks_like_gzip(target), "the junk should have been replaced"

    @pytest.mark.parametrize(
        ("status", "expected_gets"),
        [(500, 4), (503, 4), (403, 1), (410, 1), (429, 1)],
    )
    def test_the_retryable_band_actually_decides(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, status: int, expected_gets: int
    ) -> None:
        """L2 — the band decided nothing, because `raise_for_status` fed the same clause.

        `requests.HTTPError` IS a `RequestException`, and both retry loops caught
        `(_RetryableHTTPError, requests.RequestException)` together — so 403, 410 and 429
        were retried exactly as 500 was, and deleting the whole band branch left all 370
        tests green. `TestRetryableBandIsPinnedOnBothPaths`, written for it one round
        earlier, pinned nothing behavioural. The count of GETs is what separates them.
        """
        day = date(2011, 6, 15)
        requests_mock.get(DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), status_code=status)
        report = download_archive(
            start_date=day,
            end_date=day,
            output_dir=tmp_path,
            rate_limit_bps=0,
            initial_backoff=0.0,
        )
        gets = sum(1 for r in requests_mock.request_history if r.url.endswith(".csv.gz"))
        assert gets == expected_gets, f"HTTP {status} took {gets} attempts"
        assert report.n_failed == 1
