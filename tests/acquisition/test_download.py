"""Tests for ``gcpsig.acquisition.download.download_archive``.

The bulk-download library is exercised against a mocked HTTP layer
(``requests_mock``); no test in this file makes a live network call.
The single network-dependent integration test is committed under
``@pytest.mark.network`` and ``@pytest.mark.xfail`` because the GCP
archive is currently under repair (``docs/phase1_diagnostics.md``,
2026-05-05 entry).
"""

from __future__ import annotations

import gzip
import json
import time
from datetime import date
from pathlib import Path

import pytest
import requests
import requests_mock as rm_module

from gcpsig.acquisition._gcp_format import ARCHIVE_END, ARCHIVE_START
from gcpsig.acquisition.download import (
    DAILY_URL_TEMPLATE,
    DEFAULT_RATE_LIMIT_BPS,
    DEFAULT_USER_AGENT,
    RETRYABLE_STATUS_CEILING,
    RETRYABLE_STATUS_FLOOR,
    YEAR_MANIFEST_URL_TEMPLATE,
    DownloadReport,
    _looks_like_gzip,
    download_archive,
    download_event_registry,
    parse_year_manifest,
)
from gcpsig.acquisition.registry import (
    REGISTRY_HTML_URL,
    parse_registry_html,
    registry_to_json,
)

# ---------------------------------------------------------------------------
# URL pattern construction
# ---------------------------------------------------------------------------


def test_daily_url_template_matches_gcp_documented_format() -> None:
    """The constant matches the example at https://global-mind.org/wget.html."""
    expected = "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-01.csv.gz"
    assert DAILY_URL_TEMPLATE.format(year=2010, month=1, day=1) == expected


def test_year_manifest_url_template_matches_gcp_documented_format() -> None:
    expected = "https://global-mind.org/data/eggsummary/wget/wget2010.html"
    assert YEAR_MANIFEST_URL_TEMPLATE.format(year=2010) == expected


# ---------------------------------------------------------------------------
# Manifest parsing
# ---------------------------------------------------------------------------


def test_parse_year_manifest_extracts_dates_and_resolves_relative_urls() -> None:
    manifest_url = "https://global-mind.org/data/eggsummary/wget/wget2010.html"
    html = """
    <html><body>
      <a href="../2010/basketdata-2010-01-01.csv.gz">Jan 1</a>
      <a href="../2010/basketdata-2010-01-02.csv.gz">Jan 2</a>
      <a href="../2010/basketdata-2010-12-31.csv.gz">Dec 31</a>
      <a href="https://example.com/unrelated.html">unrelated link</a>
      <a>no href</a>
    </body></html>
    """
    pairs = parse_year_manifest(manifest_url, html)
    assert pairs == [
        (
            date(2010, 1, 1),
            "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-01.csv.gz",
        ),
        (
            date(2010, 1, 2),
            "https://global-mind.org/data/eggsummary/2010/basketdata-2010-01-02.csv.gz",
        ),
        (
            date(2010, 12, 31),
            "https://global-mind.org/data/eggsummary/2010/basketdata-2010-12-31.csv.gz",
        ),
    ]


def test_parse_year_manifest_deduplicates_repeat_links() -> None:
    """A manifest that lists the same date twice still yields one entry."""
    manifest_url = "https://global-mind.org/data/eggsummary/wget/wget2010.html"
    html = """
    <html><body>
      <a href="../2010/basketdata-2010-01-01.csv.gz">first</a>
      <a href="basketdata-2010-01-01.csv.gz">duplicate</a>
    </body></html>
    """
    assert len(parse_year_manifest(manifest_url, html)) == 1


# ---------------------------------------------------------------------------
# Helpers for the integration-style mocked tests
# ---------------------------------------------------------------------------


def _manifest_html_for(year: int, days: list[date]) -> str:
    """Synthetic year-manifest HTML mirroring the live GCP layout."""
    links = "".join(
        f'<a href="../{year:04d}/basketdata-{d.isoformat()}.csv.gz">{d.isoformat()}</a>'
        for d in days
    )
    return f"<html><body>{links}</body></html>"


def _gzip_magic_body(n: int) -> bytes:
    """Exactly ``n`` bytes that begin with the gzip magic number.

    For the rate-limiter tests only. `_download_one` checks the two-byte magic before
    committing a download (review finding S2, 2026-09-09), and these tests need a body of
    an EXACT length to compute expected sleeps — which real gzip output cannot give. The
    body is deliberately not a valid stream: nothing here decompresses it, and the tests
    measure the limiter, not the content.
    """
    assert n >= 2, "a gzip body cannot be shorter than its magic number"
    return b"\x1f\x8b" + b"x" * (n - 2)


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


def test_download_archive_fetches_manifest_then_daily_files(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Manifest GET, then two daily GETs, all under the requests-mock layer."""
    days = [date(2010, 1, 1), date(2010, 1, 2)]
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, days),
    )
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


def test_download_archive_orders_days_chronologically_not_lexicographically(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Days are fetched in date order even when URL order disagrees.

    ``_enumerate_daily_urls`` sorts its ``(date, url)`` pairs on the date. For
    the live archive's URL scheme the two orders coincide — the zero-padded
    ``YYYY-MM-DD`` in the filename sorts lexicographically — so sorting on the
    URL instead would be indistinguishable on any real manifest. That
    coincidence is a property of GCP's naming, not of our code, and nothing in
    the module asserts it.

    ``parse_year_manifest`` accepts an arbitrary href: it ``search``es for the
    daily filename anywhere in the string and ``urljoin``s the whole thing, so
    a manifest carrying a path component *before* the date is inside the
    documented input domain. Here ``z/`` holds the earlier day and ``a/`` the
    later one, which reverses the two orderings against each other.
    """
    manifest_url = YEAR_MANIFEST_URL_TEMPLATE.format(year=2010)
    base = "https://global-mind.org/data/eggsummary/2010"
    # Earlier date under the lexicographically later prefix, and vice versa.
    subdirs = {date(2010, 1, 1): "z", date(2010, 1, 2): "a"}
    links = "".join(
        f'<a href="../2010/{sub}/basketdata-{d.isoformat()}.csv.gz">{d.isoformat()}</a>'
        for d, sub in subdirs.items()
    )
    requests_mock.get(manifest_url, text=f"<html><body>{links}</body></html>")
    payload = _gzipped_payload()
    for d, sub in subdirs.items():
        requests_mock.get(f"{base}/{sub}/basketdata-{d.isoformat()}.csv.gz", content=payload)

    report = download_archive(
        start_date=date(2010, 1, 1),
        end_date=date(2010, 1, 2),
        output_dir=tmp_path,
        rate_limit_bps=0,
    )

    assert report.n_downloaded == 2
    # Exclude every manifest, not just the in-span one: neighbouring-year manifests are
    # probed best-effort since 2026-09-09 (review finding S1), and this test is about the
    # order DAILY files are fetched in.
    fetched = [r.url for r in requests_mock.request_history if "/wget/wget" not in r.url]
    assert fetched == [
        f"{base}/z/basketdata-2010-01-01.csv.gz",
        f"{base}/a/basketdata-2010-01-02.csv.gz",
    ]


def test_download_archive_skips_existing_non_empty_files(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """Resume semantics: ``exists and size >= min_size_bytes`` ⇒ skip."""
    day = date(2010, 1, 1)
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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


def test_download_archive_skip_and_warn_on_404(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """A specific day's 404 is logged and counted as failed; the run continues."""
    days = [date(2010, 1, 1), date(2010, 1, 2)]
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, days),
    )
    requests_mock.get(DAILY_URL_TEMPLATE.format(year=2010, month=1, day=1), status_code=404)
    payload = _gzipped_payload()
    requests_mock.get(DAILY_URL_TEMPLATE.format(year=2010, month=1, day=2), content=payload)
    with caplog.at_level("WARNING", logger="gcpsig.acquisition.download"):
        report = download_archive(
            start_date=date(2010, 1, 1),
            end_date=date(2010, 1, 2),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
    assert report.n_downloaded == 1
    assert report.n_failed == 1
    assert report.failed_dates == (date(2010, 1, 1),)
    assert any("HTTP 404" in rec.message for rec in caplog.records)


def test_download_archive_continues_when_year_manifest_404s(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """A missing year manifest contributes 0 daily URLs — and now SAYS SO.

    This test used to assert only `n_requested == 1` and `n_downloaded == 1` for a
    two-year span, which locked in the defect: `n_requested` is derived from what the
    manifests returned, so it can never disagree with the download counts, and a whole
    missing year reported a clean success. §4.1 commits to "the **full** GCP raw archive",
    so completeness is a protocol property (review finding K5, 2026-09-09).
    """
    requests_mock.get(YEAR_MANIFEST_URL_TEMPLATE.format(year=2010), status_code=404)
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
        text=_manifest_html_for(2011, [date(2011, 6, 15)]),
    )
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15),
        content=_gzipped_payload(),
    )
    with caplog.at_level("WARNING", logger="gcpsig.acquisition.download"):
        report = download_archive(
            start_date=date(2010, 1, 1),
            end_date=date(2011, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
    assert report.n_requested == 1
    assert report.n_downloaded == 1
    assert report.n_failed == 0
    # ...and the year that vanished is now in the record rather than only in a log line.
    assert report.unavailable_years == (2010,)
    assert not report.is_complete, "a run missing a whole year must not report complete"
    assert any("manifest" in rec.message.lower() for rec in caplog.records)


def test_year_manifest_is_retried_on_5xx_and_then_succeeds(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """The *manifest* fetch retries too — only the daily fetch had a retry test.

    ``_fetch_text`` and ``_download_one`` each carry their own
    ``for attempt in range(max_retries + 1)`` loop, and only the daily one was
    ever exercised across a retry. With the manifest loop shortened, a year
    whose manifest 503s once is dropped entirely: ``n_requested`` falls to 0 and
    the run reports a clean success having downloaded nothing, because
    ``_enumerate_daily_urls`` swallows the failure with a warning.
    """
    day = date(2010, 1, 1)
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        [
            {"status_code": 503},
            {"status_code": 503},
            {"text": _manifest_html_for(2010, [day]), "status_code": 200},
        ],
    )
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzipped_payload(),
    )

    report = download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=0,
        max_retries=2,
        initial_backoff=0.0,
    )
    assert report.n_requested == 1
    assert report.n_downloaded == 1


def test_year_manifest_404_is_not_retried(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """A 404 manifest is a definitive absence: one request, no backoff, no retries.

    ``_fetch_text`` documents "retry-on-5xx semantics", and 404 is routed out of
    the retry path by its own branch. The existing manifest-404 test asserts only
    that *a* warning mentioning "manifest" was logged — which both branches emit
    — so with the 404 branch disabled the request is retried
    ``max_retries`` times with exponential backoff against a resource known to be
    absent, and the test still passes. Since 2026-05-06 every request this
    project makes to the archive returns 404 (``docs/freeze_provenance.md`` §2),
    so that path is the live one.
    """
    manifest_url = YEAR_MANIFEST_URL_TEMPLATE.format(year=2010)
    requests_mock.get(manifest_url, status_code=404)

    with caplog.at_level("WARNING", logger="gcpsig.acquisition.download"):
        report = download_archive(
            start_date=date(2010, 1, 1),
            end_date=date(2010, 1, 1),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=3,
            initial_backoff=0.0,
        )

    assert report.n_requested == 0
    # The in-span manifest is requested exactly once — a 404 is not retried. Neighbour
    # manifests are probed too (finding S1) and are not what this test measures.
    in_span_requests = [req.url for req in requests_mock.request_history if req.url == manifest_url]
    assert in_span_requests == [manifest_url]
    assert any("not found" in rec.message for rec in caplog.records)


# ---------------------------------------------------------------------------
# download_event_registry — the other public entry point in this module
# ---------------------------------------------------------------------------


def test_download_event_registry_writes_html_archive_and_json_sidecar(
    tmp_path: Path, fixtures_dir: Path, requests_mock: rm_module.Mocker
) -> None:
    """Smoke test for the second public function in this module, which had none.

    ``download_event_registry`` is in the Phase-1 spec §5 public surface and is
    exported from ``gcpsig.acquisition``, but no test called it — so the body
    size cap it reads (``_REGISTRY_MAX_BYTES``) was never evaluated on any
    response, and a cap corrupted to a few dozen *bytes* would have rejected
    every registry the project can download without a single test noticing.
    """
    html = (fixtures_dir / "registry_sample.html").read_text()
    requests_mock.get(REGISTRY_HTML_URL, text=html)
    json_path = tmp_path / "registry.json"

    returned = download_event_registry(json_path)

    assert returned == json_path
    assert (tmp_path / "registry.html").read_text() == html
    sidecar = json.loads(json_path.read_text())
    assert sidecar == registry_to_json(parse_registry_html(html))
    assert len(sidecar["events"]) == 11


def test_download_event_registry_raises_on_non_200(
    tmp_path: Path, requests_mock: rm_module.Mocker
) -> None:
    """A non-200 status is a ``RuntimeError`` naming the status, and writes nothing."""
    requests_mock.get(REGISTRY_HTML_URL, status_code=503)
    json_path = tmp_path / "registry.json"
    with pytest.raises(RuntimeError, match="HTTP 503"):
        download_event_registry(json_path)
    assert not json_path.exists()
    assert not (tmp_path / "registry.html").exists()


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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
    """Manifest may list more days than requested; only the in-range ones download."""
    days = [date(2010, 1, 1), date(2010, 1, 2), date(2010, 1, 3), date(2010, 1, 4)]
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, days),
    )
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
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, []),
    )
    report = download_archive(
        start_date=date(2010, 1, 1),
        end_date=date(2010, 1, 31),
        output_dir=tmp_path,
        rate_limit_bps=0,
    )
    assert isinstance(report, DownloadReport)
    with pytest.raises((AttributeError, Exception)):
        report.n_requested = 999  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Live-archive integration test — currently xfail; flips to xpass on restore
# ---------------------------------------------------------------------------


@pytest.mark.network
@pytest.mark.xfail(
    reason=(
        "GCP archive currently under repair as of 2026-05-05 — daily files and "
        "year manifests at https://global-mind.org/data/eggsummary/ both return "
        "HTTP 404. This test will pass once the archive is restored; remove the "
        "xfail marker in a separate commit at that time."
    ),
    strict=False,
)
def test_live_archive_2010_01_01_returns_valid_gzipped_csv(tmp_path: Path) -> None:
    """Sanity-check fetch of one specific day from the live archive.

    Asserted invariants once the archive is back:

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

    Both URL templates above are pinned literally against the same page; the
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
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
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzip_magic_body(chunk * n_chunks),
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
    that would notice is the smallest positive one. Three bytes at 1 B/s is a
    three-second transfer, which is instant on a clock the test owns.
    """
    clock = _FakeClock()
    monkeypatch.setattr("gcpsig.acquisition.download.time", clock)
    day = date(2010, 1, 1)
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
    requests_mock.get(
        DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day),
        content=_gzip_magic_body(3),
    )

    download_archive(
        start_date=day,
        end_date=day,
        output_dir=tmp_path,
        rate_limit_bps=1,
        chunk_size=1,
        # This test's body is THREE bytes on purpose — it measures the limiter, not
        # completeness. `_download_one` now rejects a body under `min_size_bytes`
        # (finding I4), so the floor is lifted explicitly here rather than left to a
        # fixture that happens to squeak past it.
        min_size_bytes=0,
    )

    assert clock.sleeps == [1.0, 1.0, 1.0]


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
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2010),
        text=_manifest_html_for(2010, [day]),
    )
    # Gzip-magic-prefixed so the transport-level check accepts it (finding S2); the exact
    # 2048-byte length is what the sleep arithmetic below depends on.
    payload = _gzip_magic_body(2048)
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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 1, 1),
            end_date=date(2011, 12, 31),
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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2020),
            text=_manifest_html_for(2020, [date(2020, 6, 15)]),
        )
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2020, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2020, 1, 1),
            end_date=date(2020, 12, 31),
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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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


class TestCompletenessRequiresEnumerationYield:
    """I1 — a total outage answering HTTP 200 reported `is_complete = True`.

    Round 1's `unavailable_years` reads FETCH failure (`_NotFoundError`,
    `RequestException`). A manifest that is reachable, parses, and yields nothing takes
    neither handler. Measured over the full §4.1 span: every manifest answering 200 with a
    repair-status interstitial gave `n_requested=0, n_downloaded=0, n_failed=0,
    unavailable_years=()` and `is_complete=True` — bit-identical to a perfect fetch of
    6,362 days. The host has served 404 since 2026-05-06 and is documented "under repair",
    so a 200-carrying interstitial is the live failure mode, not a hypothetical.
    """

    def test_a_reachable_manifest_yielding_nothing_is_not_complete(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        for year in (1998, 1999):
            requests_mock.get(
                YEAR_MANIFEST_URL_TEMPLATE.format(year=year),
                text="<html><body>Archive under repair</body></html>",
            )
        report = download_archive(
            start_date=date(1998, 8, 1),
            end_date=date(1999, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.n_requested == 0
        assert report.n_failed == 0
        assert report.unavailable_years == (), "these manifests were reachable"
        assert report.empty_years == (1998, 1999)
        assert not report.is_complete

    def test_a_real_fetch_is_still_complete(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The oracle: `is_complete` must still be capable of being True."""
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
        assert report.empty_years == () and report.is_complete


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
            gzip.compress(b"13,0,,100\n"),
        ],
    )
    def test_a_body_below_the_floor_is_a_failure_not_a_download(
        self, tmp_path: Path, requests_mock: rm_module.Mocker, body: bytes
    ) -> None:
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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


class TestCrossManifestDuplicatesAreCountedOnce:
    """I7 — dedup lived inside `parse_year_manifest`, so it was per-page only.

    Measured: a day listed by both `wget1998.html` and `wget1999.html` was fetched twice and
    counted twice — `n_requested = n_downloaded = 2` for one file on disk, doubling
    `total_bytes` and spending the polite-rate budget twice on the same bytes. `n_requested`
    is the denominator `is_complete` reasons about, so the duplicate inflated numerator and
    denominator together.
    """

    def test_a_day_listed_by_two_manifests_is_fetched_once(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        day = date(1998, 8, 1)
        for year in (1998, 1999):
            requests_mock.get(
                YEAR_MANIFEST_URL_TEMPLATE.format(year=year), text=_manifest_html_for(1998, [day])
            )
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=1998, month=8, day=1), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=day, end_date=date(1999, 12, 31), output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.n_requested == 1
        assert report.n_downloaded == 1
        daily_gets = [
            r
            for r in requests_mock.request_history
            if r.url.endswith("basketdata-1998-08-01.csv.gz")
        ]
        assert len(daily_gets) == 1, f"fetched {len(daily_gets)} times"


class TestNeighbouringYearManifestsAreProbed:
    """S1 — the omission half of round 3's cross-manifest premise.

    Round 3's dedup (I7) rests on GCP's hand-maintained pages cross-listing days. That
    premise has two directions and I7 closed only the double-count one. The other loses
    data: a day listed ONLY in a neighbour's page was never enumerated, because the loop
    fetched manifests for the requested span's years alone. Measured: `wget1998` listing
    1999-01-01 and -02 while `wget1999` lists only -03 gave `n_requested=1, n_downloaded=1,
    n_failed=0, unavailable_years=(), empty_years=(), is_complete=True` — two of three days
    gone with every completeness signal reading clean.
    """

    @staticmethod
    def _mock_days(m: rm_module.Mocker, days: list[date]) -> None:
        for d in days:
            m.get(
                DAILY_URL_TEMPLATE.format(year=d.year, month=d.month, day=d.day),
                content=_gzipped_payload(),
            )

    def test_a_day_listed_only_next_door_is_still_fetched(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        days = [date(1999, 1, 1), date(1999, 1, 2), date(1999, 1, 3)]
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=1998), text=_manifest_html_for(1999, days[:2])
        )
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=1999), text=_manifest_html_for(1999, days[2:])
        )
        self._mock_days(requests_mock, days)
        report = download_archive(
            start_date=days[0], end_date=days[2], output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.n_requested == 3
        assert report.n_downloaded == 3
        assert report.is_complete

    def test_an_unreachable_neighbour_is_not_a_completeness_defect(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """§4.1 completeness is about the REQUESTED span's years, not the neighbours.

        A neighbour is strictly optional — it exists only to catch a cross-listed day — so
        no failure of any kind may abort the run or mark the archive short. An in-span year
        is different and still lands in `unavailable_years`.
        """
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
        requests_mock.get(YEAR_MANIFEST_URL_TEMPLATE.format(year=2010), status_code=404)
        requests_mock.get(YEAR_MANIFEST_URL_TEMPLATE.format(year=2012), status_code=500)
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 1, 1),
            end_date=date(2011, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.unavailable_years == (), "a neighbour must not count as unavailable"
        assert report.is_complete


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
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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


def test_the_completion_log_names_every_loss_mode(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """S7 — `download_archive` has no production caller, so this log IS the record.

    `empty_years` (round 3) and `within_pre_registered_span` (round 1) both reached the
    dataclass and neither reached the summary line an operator greps. Measured: a run
    outside §4.1's span whose manifests all answered 200 with an interstitial logged
    `unavailable_years=none` and said nothing about either.
    """
    for year in (2015, 2016, 2017):
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=year),
            text="<html><body>Archive under repair</body></html>",
        )
    with caplog.at_level("INFO", logger="gcpsig.acquisition.download"):
        download_archive(
            start_date=date(2016, 1, 1),
            end_date=date(2016, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
        )
    done = next(r.message for r in caplog.records if "download_archive done" in r.message)
    assert "empty_years=(2016,)" in done
    assert "within_pre_registered_span=False" in done
    assert "complete=False" in done
    # `unavailable_years` and `failed` were named by the test's own title ("EVERY loss
    # mode") and asserted by nothing — measured, corrupting either format string to
    # `unavail4ble_years=%s` / `f4iled=%d` left all 364 tests green (review finding V5).
    # The fixture above carries neither, so they are exercised in the sibling below.
    assert "unavailable_years=" in done
    assert "failed=" in done


def test_the_completion_log_carries_all_five_loss_modes_at_once(
    tmp_path: Path, requests_mock: rm_module.Mocker, caplog: pytest.LogCaptureFixture
) -> None:
    """One run in which every loss mode is non-trivial, so each token has content.

    The sibling above asserts three modes on a fixture that cannot produce the other two.
    This one is out of span, has an unreachable year, an empty year, and a failed day.
    """
    requests_mock.get(YEAR_MANIFEST_URL_TEMPLATE.format(year=2016), status_code=404)
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2017),
        text="<html><body>Archive under repair</body></html>",
    )
    requests_mock.get(
        YEAR_MANIFEST_URL_TEMPLATE.format(year=2018),
        text=_manifest_html_for(2018, [date(2018, 3, 4)]),
    )
    requests_mock.get(DAILY_URL_TEMPLATE.format(year=2018, month=3, day=4), status_code=500)
    with caplog.at_level("INFO", logger="gcpsig.acquisition.download"):
        report = download_archive(
            start_date=date(2016, 1, 1),
            end_date=date(2018, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
    assert report.unavailable_years == (2016,)
    assert report.empty_years == (2017,)
    assert report.n_failed == 1
    assert not report.within_pre_registered_span
    assert not report.is_complete

    done = next(r.message for r in caplog.records if "download_archive done" in r.message)
    for token in (
        "failed=1",
        "unavailable_years=(2016,)",
        "empty_years=(2017,)",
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
    """

    def test_the_floor_is_the_documented_value(self) -> None:
        assert RETRYABLE_STATUS_FLOOR == 500
        assert RETRYABLE_STATUS_CEILING == 600

    def test_a_500_manifest_is_retried(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The manifest path, at the floor exactly — the 365x blast radius."""
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            [
                {"status_code": 500},
                {"text": _manifest_html_for(2011, [date(2011, 6, 15)])},
            ],
        )
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=date(2011, 6, 15),
            end_date=date(2011, 6, 15),
            output_dir=tmp_path,
            rate_limit_bps=0,
            initial_backoff=0.0,
        )
        assert report.unavailable_years == (), "a 500 manifest must be retried, not dropped"
        assert report.n_downloaded == 1

    def test_a_500_daily_file_is_retried(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The daily path, at the floor exactly."""
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=day.year),
            text=_manifest_html_for(day.year, [day]),
        )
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

    def test_a_manifest_connection_error_counts_as_unavailable(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """`unavailable.append(year)` has TWO branches and only the 404 one was tested.

        Round 1's test uses a 404, taking the `_NotFoundError` handler. The
        `RequestException` handler — a connection error, a timeout, an exhausted 5xx retry
        — appends on its own line, and dropping that line survived the suite.
        """
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            exc=requests.exceptions.ConnectTimeout("host unreachable"),
        )
        report = download_archive(
            start_date=date(2011, 1, 1),
            end_date=date(2011, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.unavailable_years == (2011,)
        assert not report.is_complete

    def test_a_4xx_that_is_not_404_is_a_failure(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """`_classify_response`'s `raise_for_status()` was droppable.

        404 has its own branch and 5xx has its own; everything else — 403 Forbidden, 410
        Gone, 429 — reaches `raise_for_status`. Dropping it made those statuses succeed
        with whatever body came back.
        """
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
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

    def test_a_4xx_manifest_is_not_parsed_as_a_manifest(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """The manifest path has no content guard at all, so it isolates the status check.

        `_fetch_text` returns `response.text`, and a 403 body that happens to contain
        anchors would be parsed as a year manifest if `raise_for_status` were dropped.
        """
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011),
            status_code=403,
            text=_manifest_html_for(2011, [date(2011, 6, 15)]),
        )
        report = download_archive(
            start_date=date(2011, 1, 1),
            end_date=date(2011, 12, 31),
            output_dir=tmp_path,
            rate_limit_bps=0,
            max_retries=0,
        )
        assert report.n_requested == 0, "a 403 body must not be parsed as a manifest"
        assert report.unavailable_years == (2011,)
        assert not report.is_complete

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
    """Round 8 — three behavioural findings, all against code this round wrote."""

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
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011), text=_manifest_html_for(2011, [day])
        )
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
        requests_mock.get(
            YEAR_MANIFEST_URL_TEMPLATE.format(year=2011), text=_manifest_html_for(2011, [day])
        )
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

    def test_a_malformed_href_does_not_abort_the_run(
        self, tmp_path: Path, requests_mock: rm_module.Mocker
    ) -> None:
        """L3 — `urljoin` raises `ValueError` too, and sat outside the guard above it.

        Measured before the fix: one anchor of the form `http://[::1/basketdata-...csv.gz`
        — which the filename regex matches — killed a 6,362-day fetch with a bare
        `ValueError` before writing a single file, including days listed EARLIER in the
        same manifest. `download_archive` documents `ValueError` as meaning
        "end_date < start_date", and round 4's neighbour comment promised that no failure
        of any kind may abort the run.
        """
        good, bad = date(2011, 6, 15), date(2011, 6, 16)
        html = (
            f'<a href="../2011/basketdata-{good.isoformat()}.csv.gz">ok</a>'
            f'<a href="http://[::1/basketdata-{bad.isoformat()}.csv.gz">bad</a>'
        )
        requests_mock.get(YEAR_MANIFEST_URL_TEMPLATE.format(year=2011), text=html)
        requests_mock.get(
            DAILY_URL_TEMPLATE.format(year=2011, month=6, day=15), content=_gzipped_payload()
        )
        report = download_archive(
            start_date=good, end_date=bad, output_dir=tmp_path, rate_limit_bps=0
        )
        assert report.n_downloaded == 1, "the good day, listed first, must still land"
        assert report.n_requested == 1
