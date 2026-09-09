"""Private constants describing the GCP raw daily-CSV format.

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
#: treated as out-of-bound by the GCP cleaning procedure.
OUT_OF_BOUND_HIGH: Final[int] = 145

#: Trial sums <= this value deviate >= 45 from the theoretical mean and are
#: treated as out-of-bound by the GCP cleaning procedure.
OUT_OF_BOUND_LOW: Final[int] = 55

# ---------------------------------------------------------------------------
# Day-length and header layout
# ---------------------------------------------------------------------------

#: A complete UTC day contains 86,400 type-13 lines (one per second).
SECONDS_PER_DAY: Final[int] = 86_400

#: Number of header lines preceding the first type-13 record in a complete
#: file: 4 type-10 lines + 4 type-11 lines + 1 type-12 line.
HEADER_LINE_COUNT: Final[int] = 9

#: Literal placeholder token appearing in column 2 of every type-12 line.
GMTIME_PLACEHOLDER: Final[str] = "gmtime"

# ---------------------------------------------------------------------------
# Bad-day lists, per https://global-mind.org/gcpdata.html
#
# The cleaning module skips removed days entirely (no parquet rows) and
# retains short days at their actual length. These constants are exposed via
# ``bad_days_spec`` for override during testing — see Phase 1 spec §6.4.
# ---------------------------------------------------------------------------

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
