"""§7.8-D2's roster source: the eggs each daily file's header lists, read without one trial value.

Amendment 2026-12-05 (second entry) sets the source of the era check's epochs: "each main-set daily
file's header roster: the eggs its type-12 line lists, less those §4.2 removes from Phases 3–5 and
those GCP's published error list removes for the whole day. A listed egg counts whether or not it
reports that day, and a reader that stops at the header reads no trial value."

**What is read.** :func:`read_header_roster` parses at most the file's first
:data:`~gcpsig.acquisition._gcp_format.HEADER_LINE_COUNT` lines (four type-10, four type-11 and
the type-12 line) and refuses a type-13 trial line among them, so it parses no trial value. A
gzipped file is decompressed through the gzip stream, whose buffer holds bytes past line 9 that
this reader never parses; the raw bytes are hashed by the fetch, not here. The type-12 line is
parsed by the full parser's own helper (:func:`gcpsig.acquisition.parse._parse_egg_header`), and
the type-11 egg count is checked against it as the full parser checks it.

**What is removed.** :func:`day_roster` takes the listed eggs less §4.2's removals from Phases 3–5
(:data:`~gcpsig.acquisition._gcp_format.UNSYNCHRONISED_EGGS`) and less each egg GCP's published
error list (``configs/rotten_eggs.json``, §4.2's primary arm) removes for the whole day: an egg
whose error periods, together, cover the day from 00:00 to 24:00 UTC. An egg the list removes for
part of the day stays on the roster, as it reports for the rest of it.

References
----------
- ``docs/pre_registration.md`` §4.2 and §7.8-D2, as amended 2026-12-05 (second entry).
- GCP, *Basket CSV format*, ``global-mind.org/basket_CSV_v2.html``: the header records.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from gcpsig.acquisition._gcp_format import (
    HEADER_LINE_COUNT,
    RECORD_DAY_META,
    RECORD_EGG_HEADER,
    RECORD_FORMAT_META,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.acquisition.clean import RottenEggPeriod
from gcpsig.acquisition.parse import _open_basket_file, _parse_egg_header

#: The record types a header holds; a type-13 trial line among the first nine lines is refused.
_HEADER_RECORDS = frozenset({RECORD_FORMAT_META, RECORD_DAY_META, RECORD_EGG_HEADER})


def read_header_roster(path: Path | str) -> tuple[int, ...]:
    """Return the egg IDs a daily file's type-12 header line lists, reading only its header.

    Parameters
    ----------
    path
        A ``basketdata-YYYY-MM-DD.csv`` or ``.csv.gz`` daily file.

    Returns
    -------
    tuple of int
        The listed egg IDs, in the header's order.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        If the first :data:`HEADER_LINE_COUNT` lines hold a record that is not a header record
        (a trial line among them, or an unknown code), hold no type-12 line or two, or the
        type-11 egg count disagrees with the type-12 list; or as the full parser's type-12
        helper refuses the line.
    """
    path = Path(path)
    listed: tuple[int, ...] | None = None
    declared: int | None = None
    with _open_basket_file(path) as handle:
        reader = csv.reader(handle)
        for line_no, row in enumerate(reader, start=1):
            if not row:
                continue
            try:
                code = int(row[0])
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: invalid record-type code {row[0]!r}") from exc
            if code not in _HEADER_RECORDS:
                raise ValueError(
                    f"{path}:{line_no}: a type-{code} record inside the {HEADER_LINE_COUNT}-line "
                    "header; the roster reader parses no trial line"
                )
            if code == RECORD_DAY_META and len(row) >= 3 and row[1].strip() == "1":
                try:
                    declared = int(row[2])
                except ValueError as exc:
                    raise ValueError(f"{path}:{line_no}: type-11 egg count {row[2]!r}") from exc
            if code == RECORD_EGG_HEADER:
                if listed is not None:
                    raise ValueError(f"{path}:{line_no}: a second type-12 record")
                listed = _parse_egg_header(row, path, line_no)
            if line_no >= HEADER_LINE_COUNT:
                break
    if listed is None:
        raise ValueError(f"{path}: no type-12 record in its first {HEADER_LINE_COUNT} lines")
    if declared is not None and declared != len(listed):
        raise ValueError(
            f"{path}: type-11 declares {declared} eggs reporting but type-12 lists {len(listed)}"
        )
    return listed


def whole_day_removals(periods: Iterable[RottenEggPeriod], day: date) -> frozenset[int]:
    """Return the eggs whose error periods, together, cover the whole of ``day`` (UTC).

    A period is half-open, ``[start_utc, end_utc)``, as the cleaning applies it
    (:class:`gcpsig.acquisition.clean.RottenEggPeriod`); an egg is removed for the day when the
    union of its periods covers ``[day 00:00, next day 00:00)``.
    """
    lo = datetime.combine(day, time(0), tzinfo=timezone.utc)
    hi = lo + timedelta(days=1)
    spans: dict[int, list[tuple[datetime, datetime]]] = {}
    for period in periods:
        start, end = max(period.start_utc, lo), min(period.end_utc, hi)
        if start < end:
            spans.setdefault(period.egg_id, []).append((start, end))
    removed = set()
    for egg, pieces in spans.items():
        reach = lo
        for start, end in sorted(pieces):
            if start > reach:
                break
            reach = max(reach, end)
        if reach >= hi:
            removed.add(egg)
    return frozenset(removed)


def day_roster(
    listed: Sequence[int], day: date, *, periods: Iterable[RottenEggPeriod]
) -> frozenset[int]:
    """Return a day's roster: the eggs its header lists, less §4.2's removals.

    Less :data:`UNSYNCHRONISED_EGGS` (removed from Phases 3–5) and less the eggs ``periods`` (GCP's
    published error list) remove for the whole day (:func:`whole_day_removals`).
    """
    return frozenset(listed) - UNSYNCHRONISED_EGGS - whole_day_removals(periods, day)
