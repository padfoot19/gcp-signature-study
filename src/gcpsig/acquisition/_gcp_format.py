"""Format constants for the GCP raw daily CSV, and the project facts beside them.

This module began as format facts only. It now also holds the project-level values the
acquisition package needs in one cycle-free place.

*Scope widened deliberately, and recorded 2026-09-09 (review finding L8).* This module
began as format facts only. It now also holds `PROJECT_URL` (the contact route sent to
every host), `ARCHIVE_START`/`ARCHIVE_END` (§4.1's analysed span) and
`DAILY_FILENAME_TEMPLATE` — none a GCP format fact. They live here because this file
imports nothing from `gcpsig`, so every consumer can reach them without a cycle, which is
the same argument `DAILY_FILENAME_RE`'s own comment makes. Saying so beats a docstring that
describes half its contents.

The GCP archive stores one CSV per UTC day, named ``basketdata-YYYY-MM-DD.csv``.
Every line begins with a record-type integer (column 1); the meaning of the
remaining columns depends on that code.

References
----------
- https://global-mind.org/gcpdata.html (data documentation)
- https://global-mind.org/basket_CSV_v2.html (format specification)
- ``docs/phase1_acquisition_spec.md`` §4 (project-internal restatement)
"""

from __future__ import annotations

import re
from datetime import date
from typing import Final

# ---------------------------------------------------------------------------
# Record-type codes (column 1 of every line)
# ---------------------------------------------------------------------------

#: Format metadata — one line per field, four fields total.
RECORD_FORMAT_META: Final[int] = 10

#: Day metadata — one line per field, four fields total.
RECORD_DAY_META: Final[int] = 11

#: Egg-ID header — single line listing the eggs reporting on this day,
#: in the column order used by every subsequent type-13 line.
RECORD_EGG_HEADER: Final[int] = 12

#: Trial-sum data — one line per second of the day.
RECORD_TRIAL: Final[int] = 13

# ---------------------------------------------------------------------------
# Trial physics
# ---------------------------------------------------------------------------

#: Number of bits XOR-folded into each trial sum (Binomial(200, 0.5)).
TRIAL_SIZE: Final[int] = 200

#: Theoretical mean of a trial sum: n * p = 200 * 0.5.
TRIAL_THEORETICAL_MEAN: Final[int] = 100

#: Theoretical variance of a trial sum: n * p * (1 - p) = 50.
TRIAL_THEORETICAL_VARIANCE: Final[int] = 50

# ---------------------------------------------------------------------------
# Out-of-bound thresholds (non-strict, matching GCP procedure)
# ---------------------------------------------------------------------------

#: Trial sums >= this value deviate >= 45 from the theoretical mean and are
#: flagged out-of-bound. **The BOUND is GCP's; the TREATMENT is not** — GCP removes such
#: trials and replaces them with nulls, while §4.2 flags and RETAINS them so the exclusion
#: becomes a reported §8 sensitivity analysis. (Corrected 2026-09-09, review finding F6:
#: this read "treated as out-of-bound by the GCP cleaning procedure", the exact conflation
#: ``test_provenance_audit.md`` §3.3 corrected in ``pre_registration.md`` — "a defensible
#: departure ... but it is a departure, not an instance of GCP's convention". The same
#: sentence shape survived here, in the file a reader consults for the constant alone.)
OUT_OF_BOUND_HIGH: Final[int] = 145

#: Trial sums <= this value deviate >= 45 from the theoretical mean and are
#: flagged out-of-bound. **The BOUND is GCP's; the TREATMENT is not** — GCP removes such
#: trials and replaces them with nulls, while §4.2 flags and RETAINS them so the exclusion
#: becomes a reported §8 sensitivity analysis. (Corrected 2026-09-09, review finding F6:
#: this read "treated as out-of-bound by the GCP cleaning procedure", the exact conflation
#: ``test_provenance_audit.md`` §3.3 corrected in ``pre_registration.md`` — "a defensible
#: departure ... but it is a departure, not an instance of GCP's convention". The same
#: sentence shape survived here, in the file a reader consults for the constant alone.)
OUT_OF_BOUND_LOW: Final[int] = 55

# ---------------------------------------------------------------------------
# Day-length and header layout
# ---------------------------------------------------------------------------

#: A complete UTC day contains 86,400 type-13 lines (one per second) once any leap second is
#: dropped (see :data:`LEAP_SECOND_DATES`).
SECONDS_PER_DAY: Final[int] = 86_400

#: The UTC dates inside the pre-registered span whose last minute carried a positive leap second
#: (IERS Bulletin C: TAI - UTC stepped to 32, 33, 34, 35 and 36 s after each). On these dates
#: alone, :func:`gcpsig.acquisition.parse.load_raw_day` drops the leap second's record, in
#: either form the archive might use: a row stamped ``23:59:60``, or a repeat of the 23:59:59
#: epoch. Every analysed day then has 86,400 seconds, and the count dropped is reported
#: (``docs/pre_registration.md`` §4.1, amendment 2026-10-08, sixth entry). Whether the archive
#: represents them at all cannot be checked while the host is down.
LEAP_SECOND_DATES: Final[frozenset[date]] = frozenset(
    {
        date(1998, 12, 31),
        date(2005, 12, 31),
        date(2008, 12, 31),
        date(2012, 6, 30),
        date(2015, 6, 30),
    }
)

#: Number of header lines preceding the first type-13 record in a complete
#: file: 4 type-10 lines + 4 type-11 lines + 1 type-12 line.
HEADER_LINE_COUNT: Final[int] = 9

#: Literal placeholder token appearing in column 2 of every type-12 line.
GMTIME_PLACEHOLDER: Final[str] = "gmtime"

# ---------------------------------------------------------------------------
# Filename grammar, project identity, and the analysed span
#
# NOT bad-day lists: this banner read "Bad-day lists, per gcpdata.html" and, after rounds 5
# and 6 inserted six constants beneath it, headed `DAILY_FILENAME_TEMPLATE`, `PROJECT_URL`,
# `DAILY_FILENAME_RE`, `GZIP_MAGIC` and `ARCHIVE_START/END` — a citation fixing none of them
# (review finding L8, 2026-09-09). Round 6 fixed doc-comment ADJACENCY and did not look at
# banner SCOPE, and the guard it added inspects only the line above each constant, so it is
# structurally blind to this. The bad-day banner now sits immediately above the bad-day
# lists, where its citation is true.
#
# The cleaning module skips removed days entirely (no parquet rows) and
# retains short days at their actual length. These constants are exposed via
# ``bad_days_spec`` for override during testing — see Phase 1 spec §6.4.
# ---------------------------------------------------------------------------


#: The same grammar in PRODUCING form: ``basketdata-YYYY-MM-DD.csv.gz``.
#:
#: The regex below is the readers' home; until 2026-09-09 the WRITER was an unlinked
#: f-string in `download.py` and the URL template a second one (review finding R1). The
#: home's own comment says it exists "so both CONSUMERS can reach it" — the producer was
#: never in that enumeration and never reached it.
#:
#: Measured: renaming the grammar here, one line, left all 52 `test_download.py` tests
#: green while `download_archive` kept writing `basketdata-*` files that this pattern
#: rejects — `clean_archive` then globbed nothing, wrote no parquet, and reported
#: `days_processed=0` with no exception, no warning and no counter. That is finding R3's
#: own failure mode ("appearing in no counter, no parquet and no `CleanReport`") one level
#: up, through the copy R3's fix did not cover. The twelve test sites that assert the
#: produced name all re-type the literal rather than deriving it, so none could notice.
DAILY_FILENAME_TEMPLATE: Final[str] = "basketdata-{day}.csv.gz"

#: Project contact URL, sent to every external host this package fetches from.
#:
#: One home because it was three and they disagreed (review finding R3, 2026-09-09):
#: `download.py` carried ``gcpsig/``, `study2/gdelt/acquisition/fetch.py` carried
#: ``padfoot19/`` and `pyproject.toml` still carried ``<TBD>``. ``git remote -v`` says
#: ``padfoot19``, so the copy in this package was the wrong one — Study 2 corrected the org
#: and the correction never travelled back. This is the only contact route offered to a host
#: the project is under a documented politeness obligation to, and an org that is not the
#: remote is not a contact route.
PROJECT_URL: Final[str] = "https://github.com/padfoot19/gcp-signature-reanalysis"

#: Grammar of a GCP daily archive filename, ``basketdata-YYYY-MM-DD.csv[.gz]``.
#:
#: One home, because it was two: ``clean.py`` and ``parse.py`` held BYTE-IDENTICAL copies
#: until 2026-09-09, and the divergence is silent in the dangerous direction. ``parse`` is
#: where format tolerance lands, so a real-archive surprise gets fixed there — and a day the
#: widened parser accepts is then dropped by the unwidened cleaner at ``if match is None:
#: continue``, appearing in no counter, no parquet and no ``CleanReport``. Measured: a
#: compact-date variant accepted by ``parse`` alone left ``days_processed=1`` covering only
#: the other day, with the whole suite green (review finding R3).
#:
#: It lives here rather than in either module because this file already states the grammar in
#: prose (line 3) and imports nothing from ``gcpsig``, so both consumers can reach it without
#: a cycle.
#:
#: ``download._DAILY_FILENAME_RE`` is deliberately NOT this pattern, for two reasons —
#: neither of which is the one stated here until 2026-09-09 (review finding C3). That
#: read "it discovers ``.gz`` URLs", which distinguishes nothing: this pattern already
#: accepts ``.gz`` via ``(?:\.gz)?``. The real divergences are the opposite pair, and
#: both are necessary:
#:
#:   * this pattern is **anchored at the start** (``^``), so it cannot find a filename
#:     inside an href — measured, ``../2010/basketdata-2010-01-01.csv.gz`` matches
#:     ``download``'s ``search`` and not this one's ``match``;
#:   * ``download``'s pattern **rejects plain ``.csv``**, because it discovers download
#:     URLs and the archive serves those gzipped only.
#:
#: Stating the wrong reason mattered here more than usual: this doc-comment exists
#: solely to justify why a third copy of the grammar is legitimate, after finding R3
#: showed two silently-diverging copies could cost a day of data.
DAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"^basketdata-(\d{4})-(\d{2})-(\d{2})\.csv(?:\.gz)?$"
)

#: Magic number every gzip stream opens with. The archive serves ``.csv.gz`` only.
#:
#: Here rather than in either module because the question "are these bytes gzip?" was
#: answered twice by different evidence (review finding R5, 2026-09-09): `download.py`
#: checked the magic bytes, while `parse._open_basket_file` dispatched on the ``.gz``
#: SUFFIX. Round 4 hardened the producer and left the consumer, and the consumer's copy is
#: the direction that stays reachable — files reach the consumer by routes other than
#: `download_archive` (whose one production caller, since 2026-11-29, is
#: `phase1_run.fetch_span`), and `download.py`'s own docstring says the library follows
#: the ``wget`` protocol GCP
#: publishes, so an operator running that command deposits files that never pass the
#: producer's check at all. Measured on such a file: the producer rejects it and the
#: consumer gzip-opens it, raising `gzip.BadGzipFile` three frames down.
GZIP_MAGIC: Final[bytes] = b"\x1f\x8b"

#: The pre-registered analysed span, §4.1: "The full GCP raw archive (1998-08-01 through
#: 2015-12-31)".
#:
#: Had no home in code or config until 2026-09-09 (review finding K1). `download_archive`
#: takes `start_date`/`end_date` as required positional arguments with no defaults and no
#: bound, so a request for 2020 succeeded — measured — and nothing anywhere fixed the span
#: the analysis is pre-registered over. The §4.3 tuning/main/replication splits partition
#: this interval, so an unhomed span leaves those boundaries unhomed too.
#:
#: These are the SPAN, not a clamp: `download_archive` still accepts any dates (fetching a
#: neighbouring day to diagnose a format question is legitimate). What it now does is
#: report, in `DownloadReport`, whether the request lay inside the pre-registered interval.
ARCHIVE_START: Final[date] = date(1998, 8, 1)
ARCHIVE_END: Final[date] = date(2015, 12, 31)

#: The eggs ``errors.html`` names as not synchronised to UTC: "a few dialup eggs" whose streams "are
#: therefore not precisely aligned", "probably off by a few seconds", which "should be excluded
#: from analyses that strongly depend on synchronization to the second".
#:
#: §4.2 excludes them from Phases 3-5 (amendment 2026-11-05), and `paths.window.build_window` applies
#: it. They stay in the cleaned archive: Phase 1's reproduction follows GCP's own procedure, whose
#: standard analysis starts "with the assumption that the eggs are synchronized (even though this
#: isn't 100% true)", and Study 2's sweep reads every egg. The offset cannot be measured from the
#: data, since under the null no signal exists to align on, so the list is GCP's and is not derived.
#: What it costs and buys under each case: `docs/phase2_diagnostics.md` 2026-11-05.
UNSYNCHRONISED_EGGS: Final[frozenset[int]] = frozenset({100, 103, 107, 108, 114, 1025, 1026})

# ---------------------------------------------------------------------------
# Bad-day lists, per https://global-mind.org/gcpdata.html
#
# These constants are exposed via ``bad_days_spec`` for override during testing —
# see Phase 1 spec §6.4.
# ---------------------------------------------------------------------------

#: Days that the GCP procedure removes entirely (mostly null trials).
BAD_DAYS_REMOVED: Final[frozenset[date]] = frozenset(
    {
        date(1998, 8, 5),
        date(1998, 8, 6),
        date(1998, 8, 7),
        date(1998, 8, 8),
    }
)

#: Days retained but with fewer than 86,400 seconds of data.
BAD_DAYS_SHORT: Final[frozenset[date]] = frozenset(
    {
        date(1998, 8, 11),
        date(1998, 8, 25),
        date(1998, 8, 31),
        date(1998, 9, 6),
    }
)
