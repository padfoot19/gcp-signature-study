"""Parse a single GCP daily CSV into a structured ``RawDayData`` object.

This module implements the public entry point ``load_raw_day``. It is purely
format-level: it does not apply cleaning rules (those live in ``clean``) and
does not consult the event registry. Empty trial fields become ``NaN`` in the
returned ``trial_sums`` array; the type-12 line determines column-to-egg-ID
mapping.

References
----------
- https://global-mind.org/basket_CSV_v2.html
- ``docs/phase1_acquisition_spec.md`` §4-§5 and §13 (anti-patterns).
"""

from __future__ import annotations

import csv
import gzip
import itertools
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import IO, Final, Literal, cast

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import (
    BAD_DAYS_REMOVED,
    DAILY_FILENAME_RE,
    GMTIME_PLACEHOLDER,
    GZIP_MAGIC,
    LEAP_SECOND_DATES,
    RECORD_DAY_META,
    RECORD_EGG_HEADER,
    RECORD_FORMAT_META,
    RECORD_TRIAL,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
)

#: Field number within type-10 records that carries the trial size.
_TYPE10_FIELD_TRIAL_SIZE: Final[int] = 4

#: ``strptime`` format for the optional human-readable timestamp in type-13
#: column 3 (post-≈2003 files; empty in older files).
_TYPE13_HUMAN_TS_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S"

DayType = Literal["full", "short", "removed"]

#: The archive filename grammar, from its single home (`_gcp_format.DAILY_FILENAME_RE`).
#: Was a byte-identical second copy of `clean._FILENAME_RE` until 2026-09-09 (finding R3).
_FILENAME_RE: Final[re.Pattern[str]] = DAILY_FILENAME_RE


@dataclass(frozen=True, eq=False)
class RawDayData:
    """Structured representation of one parsed GCP daily file.

    Parameters
    ----------
    day
        UTC calendar date the file describes (parsed from the filename).
    start_unix
        Unix epoch second of the first type-13 record (from type-11 field 2).
    end_unix
        Unix epoch second of the last type-13 record (from type-11 field 3).
    seconds_of_data
        Number of type-13 records the file declares (from type-11 field 4).
        Equals the length of ``timestamps`` and the row count of ``trial_sums``.
    egg_ids
        Egg identifiers in the column order used by every type-13 line, taken
        from the type-12 header.
    timestamps
        Per-second Unix epoch values, ``int64``, shape ``(n_seconds,)``.
        **Strictly increasing** — checked since 2026-09-09 (review finding S3); before that
        the field promised only its dtype and shape while ``clean`` asserted sortedness of
        the derived parquet as fact.
    trial_sums
        Per-second per-egg trial sums, ``float32``, shape
        ``(n_seconds, n_eggs)``. Empty CSV fields become ``NaN``; a stored
        ``0.0`` is a legitimate trial value, not a null.
    day_type
        ``"full"`` for a complete 86,400-second day, ``"short"`` for fewer
        seconds, ``"removed"`` if the date is in ``BAD_DAYS_REMOVED`` (the
        cleaning module is responsible for skipping removed days).

        **Scope:** this label reflects the archive-level *default*
        ``BAD_DAYS_REMOVED``, never a per-run override.
        ``clean_archive(bad_days_spec=...)`` governs which days are actually
        skipped, and with an override that omits a default-bad day the two
        differ: the day is kept and still labelled ``"removed"`` here. That is
        a difference of question, not a contradiction — but it was undocumented
        (review finding F8, 2026-08-25). Nothing outside this module reads
        ``day_type`` **in production** — ``clean.py`` imports ``RawDayData`` and
        never touches the field — which is why the label was not threaded through
        the override rather than annotated. *(Qualified 2026-09-09, review finding
        C6: this read "Nothing outside this module reads ``day_type``" and six test
        sites do, two of which deliberately assert the short/removed labelling. The
        design decision the sentence defends is sound; the quantifier was not.)*
    null_count
        Total number of ``NaN`` entries in ``trial_sums`` (sum across all
        eggs and seconds).
    leap_seconds_dropped
        ``1`` when the file carried a UTC leap second and its record was dropped, else ``0``
        (amendment 2026-10-08, sixth entry). Only on a :data:`LEAP_SECOND_DATES` day. The
        header fields above describe the records **kept**: ``seconds_of_data`` and
        ``end_unix`` are checked against the file as written, then exclude the leap record.
    """

    day: date
    start_unix: int
    end_unix: int
    seconds_of_data: int
    egg_ids: tuple[int, ...]
    timestamps: npt.NDArray[np.int64]
    trial_sums: npt.NDArray[np.float32]
    day_type: DayType
    null_count: int
    leap_seconds_dropped: int = 0

    def __eq__(self, other: object) -> bool:
        """Compare by content, which ``eq=False`` alone does not do.

        ``eq=False`` avoids the array-truth-value error the generated ``__eq__`` would
        raise, and leaves ``object.__eq__`` — so ``==``, ``hash`` and ``in`` silently fall
        back to **identity** and two byte-identical parses of the same file compare unequal.
        No production module compares or hashes a ``RawDayData``; this closes the trap rather than
        a live defect, and is the same fix applied to
        :class:`gcpsig.paths.window.Window` (amendment 2026-08-25, review finding F7).

        ``equal_nan=True``: a null trial is part of a day's content, and ``trial_sums``
        carries ``NaN`` for every empty CSV field.
        """
        if not isinstance(other, RawDayData):
            return NotImplemented
        return (
            self.day == other.day
            and self.start_unix == other.start_unix
            and self.end_unix == other.end_unix
            and self.seconds_of_data == other.seconds_of_data
            and self.egg_ids == other.egg_ids
            and self.day_type == other.day_type
            and self.null_count == other.null_count
            and self.leap_seconds_dropped == other.leap_seconds_dropped
            and np.array_equal(self.timestamps, other.timestamps)
            and np.array_equal(self.trial_sums, other.trial_sums, equal_nan=True)
        )

    def __hash__(self) -> int:
        """Hash the scalar metadata only — see :meth:`Window.__hash__` for why not the arrays."""
        return hash((self.day, self.start_unix, self.end_unix, self.seconds_of_data, self.egg_ids))

    @property
    def n_eggs(self) -> int:
        """Number of eggs reporting on this day."""
        return len(self.egg_ids)

    @property
    def n_seconds(self) -> int:
        """Number of type-13 records present (== ``seconds_of_data``)."""
        return int(self.timestamps.shape[0])


def load_raw_day(path: Path | str) -> RawDayData:
    """Parse one GCP daily CSV at ``path`` into a ``RawDayData`` object.

    Parameters
    ----------
    path
        Path to a ``basketdata-YYYY-MM-DD.csv`` file.

    Returns
    -------
    RawDayData
        Structured representation of the file's contents.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        On **any** format violation. The parser is strict by design: it raises
        rather than repairing, and it does so from 26 distinct sites. The classes,
        rather than an enumeration that would go stale:

        * **Filename** — does not match the GCP basketdata pattern.
        * **Structure** — a required record is missing (type-11 fields 1-4, the
          type-12 header, any type-13 record, the type-10 trial-size field); the
          type-12 header appears more than once; a type-13 record precedes it.
        * **Shape** — any record line with fewer columns than its type requires,
          a type-12 line whose column 2 is not the ``gmtime`` placeholder, or a
          type-12 line listing no egg IDs.
        * **Parse** — a record-type code, field number, egg ID, epoch or trial
          sum that is not an integer, or a human-readable timestamp not matching
          ``%Y-%m-%d %H:%M:%S``.
        * **Cross-field consistency** — the type-11 egg count disagrees with the
          type-12 header; the first or last type-13 epoch disagrees with type-11;
          the record count disagrees with ``seconds_of_data``; the type-10 trial
          size is not 200; a type-13 human-readable timestamp disagrees with its
          epoch by more than one second.
        * **Unrecognised record type** — a record-type code outside
          {10, 11, 12, 13}. **This is the strictness worth stating explicitly**: a
          future GCP record type aborts the read, and ``clean.clean_archive`` calls
          this function bare inside its day loop, so one unknown code fails a whole
          cleaning run rather than one day.

        *Rewritten 2026-09-09 (review finding C2).* The previous block was an
        enumeration — "If ... , if ... , or if ..." — naming seven conditions where
        the function raises on 26, leaving about twelve covered by no clause. It had
        not been touched since the file was created, while ``d8baec3`` added the
        trial-size-absence raise on the argument that "is not 200" already covered
        it; "is not 200" and "is absent" are different conditions.

    Notes
    -----
    The parser is strict about format-level invariants but does not apply
    cleaning rules: out-of-bound trial values, rotten-egg masks, and bad-day
    skipping all happen in ``gcpsig.acquisition.clean``. Callers receive raw
    trial sums with ``NaN`` only where the source CSV had an empty field.
    """
    path = Path(path)
    day = _parse_date_from_filename(path)

    type11_values: dict[int, str] = {}
    egg_ids: tuple[int, ...] | None = None
    timestamps: list[int] = []
    trial_rows: list[list[float]] = []
    leap_rows: list[int] = []
    saw_trial_size = False

    with _open_basket_file(path) as fh:
        reader = csv.reader(fh)
        for line_no, row in enumerate(reader, start=1):
            if not row:
                continue
            try:
                rec_type = int(row[0])
            except ValueError as exc:
                raise ValueError(f"{path}:{line_no}: invalid record-type code {row[0]!r}") from exc

            if rec_type == RECORD_FORMAT_META:
                saw_trial_size |= _check_format_meta(row, path, line_no)
                continue
            if rec_type == RECORD_DAY_META:
                _consume_day_meta(row, type11_values, path, line_no)
            elif rec_type == RECORD_EGG_HEADER:
                if egg_ids is not None:
                    raise ValueError(f"{path}:{line_no}: multiple type-12 records found")
                egg_ids = _parse_egg_header(row, path, line_no)
            elif rec_type == RECORD_TRIAL:
                if egg_ids is None:
                    raise ValueError(f"{path}:{line_no}: type-13 record before type-12 header")
                ts, values, is_leap = _parse_trial_row(row, len(egg_ids), path, line_no)
                if is_leap:
                    leap_rows.append(len(timestamps))
                timestamps.append(ts)
                trial_rows.append(values)
            else:
                raise ValueError(f"{path}:{line_no}: unknown record-type code {rec_type}")

    if egg_ids is None:
        raise ValueError(f"{path}: no type-12 egg-header record found")
    # A file with NO type-10 trial-size record at all also parsed as success, so the
    # constant the entire z-scale rests on could go unasserted simply by being absent —
    # while `load_raw_day`'s own docstring lists "if the type-10 Trial size field is not
    # 200" among its ValueError conditions, and type-11 fields 1-4 are already required
    # below. The real archive carries `10,4,200,"Trial size"`.
    if not saw_trial_size:
        raise ValueError(
            f"{path}: no type-10 field-{_TYPE10_FIELD_TRIAL_SIZE} (trial size) record found; "
            f"the {TRIAL_SIZE}-trial fold is what (x - 100)/sqrt(50) assumes"
        )
    for required_field in (1, 2, 3, 4):
        if required_field not in type11_values:
            raise ValueError(f"{path}: missing type-11 field {required_field}")
    if not timestamps:
        raise ValueError(f"{path}: no type-13 trial records found")

    eggs_reporting = _to_int(type11_values[1], path, "type-11 field 1 (eggs reporting)")
    start_unix = _to_int(type11_values[2], path, "type-11 field 2 (start time)")
    end_unix = _to_int(type11_values[3], path, "type-11 field 3 (end time)")
    seconds_of_data = _to_int(type11_values[4], path, "type-11 field 4 (seconds of data)")

    if eggs_reporting != len(egg_ids):
        raise ValueError(
            f"{path}: type-11 declares {eggs_reporting} eggs reporting but "
            f"type-12 lists {len(egg_ids)}"
        )
    if timestamps[0] != start_unix:
        raise ValueError(
            f"{path}: first type-13 timestamp {timestamps[0]} disagrees with "
            f"type-11 start_unix {start_unix}"
        )
    if timestamps[-1] != end_unix:
        raise ValueError(
            f"{path}: last type-13 timestamp {timestamps[-1]} disagrees with "
            f"type-11 end_unix {end_unix}"
        )
    if len(timestamps) != seconds_of_data:
        raise ValueError(
            f"{path}: type-11 declares {seconds_of_data} seconds of data but "
            f"{len(timestamps)} type-13 records were found"
        )
    # The header has now been checked against the file as written; a leap second's record
    # is dropped only after that, so a file whose header disagrees with its records still
    # fails as before.
    leap_index = _leap_second_index(day, timestamps, leap_rows, path)
    if leap_index is not None:
        del timestamps[leap_index]
        del trial_rows[leap_index]
        seconds_of_data -= 1
        end_unix = timestamps[-1]
    if len(timestamps) > 1 and any(b <= a for a, b in itertools.pairwise(timestamps)):
        # Strictly increasing — the invariant `clean` states as fact and nothing checked
        # (review finding S3, 2026-09-09). `RawDayData.timestamps`'s entire promise was
        # "per-second Unix epoch values, int64, shape (n_seconds,)"; the three checks around
        # it look at indices 0 and -1 and the count, which is the same two-element-sample
        # shape as I3.
        #
        # Two measured consequences. A day with one second DUPLICATED and one MISSING parsed
        # cleanly and wrote 120 parquet rows carrying only 118 distinct (timestamp, egg_id)
        # keys — `pivot_table(aggfunc="first")` drops one of each pair — so the sidecar said
        # `total_egg_seconds = 120` while the window saw 118 and coverage read 0.9833 for a
        # day everything upstream called complete. That coverage is the quantity §4.5
        # criterion 5 matches on. A REVERSED block made `clean.py`'s "the resulting parquet
        # is sorted lexicographically on (timestamp, egg_id)" measurably false — it had been
        # holding only because both readers happen to call `.sort_index()`, an invariant
        # satisfied by an unrelated implementation detail rather than by anything promising
        # it.
        n_dupes = len(timestamps) - len(set(timestamps))
        first_break = next(
            i + 1 for i, (a, b) in enumerate(itertools.pairwise(timestamps)) if b <= a
        )
        raise ValueError(
            f"{path}: type-13 epochs are not strictly increasing "
            f"({n_dupes} duplicate(s); first at index {first_break})"
        )

    ts_array: npt.NDArray[np.int64] = np.asarray(timestamps, dtype=np.int64)
    sums_array: npt.NDArray[np.float32] = np.asarray(trial_rows, dtype=np.float32)
    null_count = int(np.isnan(sums_array).sum())

    if day in BAD_DAYS_REMOVED:
        day_type: DayType = "removed"
    elif seconds_of_data < SECONDS_PER_DAY:
        day_type = "short"
    else:
        day_type = "full"

    return RawDayData(
        day=day,
        start_unix=start_unix,
        end_unix=end_unix,
        seconds_of_data=seconds_of_data,
        egg_ids=egg_ids,
        timestamps=ts_array,
        trial_sums=sums_array,
        day_type=day_type,
        null_count=null_count,
        leap_seconds_dropped=0 if leap_index is None else 1,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _open_basket_file(path: Path) -> IO[str]:
    """Open a basket CSV for line-by-line reading, transparently handling ``.csv.gz``.

    GCP distributes daily files gzipped (``basketdata-YYYY-MM-DD.csv.gz``);
    ``download_archive`` keeps them compressed on disk. Plain ``.csv`` is
    accepted too, e.g. for the committed test fixture.
    """
    # By CONTENT, not by name (review finding R5, 2026-09-09). This dispatched on the
    # ``.gz`` suffix while `download._looks_like_gzip` checked the magic bytes — the same
    # question answered twice by different evidence. The producer's check is not reachable
    # for every file: a file can arrive by a route other than `download_archive` (whose one
    # production caller, since 2026-11-29, is `phase1_run.fetch_span`), and this module's
    # own sibling documents the ``wget`` protocol GCP publishes as the route an operator uses,
    # which deposits files that never pass it. Measured on such a file, the producer
    # rejected it and this line gzip-opened it, raising `gzip.BadGzipFile` three frames down
    # — a type outside this function's documented set, caught by nobody, aborting a whole
    # cleaning run on one bad day.
    with path.open("rb") as probe:
        is_gzip = probe.read(len(GZIP_MAGIC)) == GZIP_MAGIC
    if path.suffix == ".gz" and not is_gzip:
        raise ValueError(
            f"{path}: named .gz but does not begin with the gzip magic number; "
            f"the archive serves gzip only"
        )
    if is_gzip:
        return cast(IO[str], gzip.open(path, mode="rt", newline="", encoding="utf-8"))
    return path.open(mode="r", newline="", encoding="utf-8")


def _parse_date_from_filename(path: Path) -> date:
    match = _FILENAME_RE.match(path.name)
    if match is None:
        raise ValueError(f"filename does not match GCP basketdata pattern: {path.name!r}")
    year, month, day = (int(g) for g in match.groups())
    return date(year, month, day)


def _consume_day_meta(row: list[str], dest: dict[int, str], path: Path, line_no: int) -> None:
    if len(row) < 3:
        raise ValueError(f"{path}:{line_no}: type-11 record has fewer than 3 columns")
    field_no = _to_int(row[1], path, f"line {line_no} type-11 field-number")
    dest[field_no] = row[2]


def _parse_egg_header(row: list[str], path: Path, line_no: int) -> tuple[int, ...]:
    if len(row) < 4:
        raise ValueError(f"{path}:{line_no}: type-12 record has fewer than 4 columns")
    placeholder = row[1].strip().strip('"')
    if placeholder != GMTIME_PLACEHOLDER:
        raise ValueError(
            f"{path}:{line_no}: expected {GMTIME_PLACEHOLDER!r} placeholder in "
            f"column 2 of type-12 line, got {row[1]!r}"
        )
    raw_ids = [cell.strip() for cell in row[3:]]
    egg_id_strs = [cell for cell in raw_ids if cell != ""]
    if not egg_id_strs:
        raise ValueError(f"{path}:{line_no}: type-12 record lists no egg IDs")
    try:
        egg_ids = tuple(int(s) for s in egg_id_strs)
    except ValueError as exc:
        raise ValueError(f"{path}:{line_no}: type-12 record contains non-integer egg ID") from exc
    if len(set(egg_ids)) != len(egg_ids):
        # The chunk-1 `egg_ids` defect at its origin (review finding I8, 2026-09-09).
        # `load_raw_day`'s count check compares type-11 field 1 against `len(egg_ids)`, a
        # DUPLICATE-RETAINING tuple length, so `(28, 28)` satisfied it. Downstream,
        # `clean._build_day_table` emits two parquet rows per (timestamp, egg_id),
        # `total_egg_seconds` counts both while `active_eggs` is a set that counts one, and
        # `build_window`'s pivot silently discards one of the two columns. Measured: a day
        # declaring eggs (28, 28) gave `active_eggs=(28,)` with `total_egg_seconds=8` for
        # four seconds, and one of the two value columns vanished with no diagnostic.
        duplicates = sorted({e for e in egg_ids if egg_ids.count(e) > 1})
        raise ValueError(f"{path}:{line_no}: type-12 record lists duplicate egg ID(s) {duplicates}")
    return egg_ids


def _check_format_meta(row: list[str], path: Path, line_no: int) -> bool:
    """Validate the type-10 ``Trial size`` field; report whether this row *was* it.

    The GCP basket format documents four type-10 fields, of which field 4
    (``Trial size``) is the one this parser validates (theoretical mean 100,
    variance 50 are derived from a 200-bit XOR fold). Other type-10 fields are
    accepted-and-ignored.

    *Qualified 2026-09-09 (review finding F5).* This said field 4 was the **only**
    field "carrying a constant the downstream normalisation depends on". Fields 1
    and 2 (``Samples per record``, ``Seconds per record``) fix trials-per-cell, so
    the moments are ``TRIAL_SIZE x (samples / seconds)`` and field 4 alone does not
    determine them. Measured: a file declaring ``10,1,20`` / ``10,2,10`` with field 4
    still 200 parses cleanly, and the downstream ``(x - 100)/sqrt(50)`` is applied
    unchanged where the declaration implies mean 200, variance 100. The real archive
    declares 10/10 — one trial per second — which is what makes the moments right,
    and this parser discards the ratio rather than checking it. Ignoring fields 1-3
    stays deliberate (the leniency also protects ``row[2]`` from ``IndexError`` on a
    truncated line); what was wrong is the reason given for the exclusivity.

    **Both early returns here used to be silent** (review finding F13, 2026-08-25): a
    short row returned, and an unparseable field number was swallowed by
    ``except ValueError: return``. So ``10,,200,"Trial size"`` — or any malformed type-10
    line — parsed as success, and the *only* validation of ``TRIAL_SIZE == 200`` was
    skipped without a word, while every other malformed field in this parser raises with
    ``{path}:{line_no}`` context. Its sibling :func:`_consume_day_meta` raises on exactly
    these two conditions. On a file with a different fold width, ``z_score``'s hard-coded
    ``(x − 100)/√50`` would mis-scale every z, network average and signature for that day
    with no diagnostic.
    """
    if len(row) < 2:
        raise ValueError(f"{path}:{line_no}: type-10 record has fewer than 2 columns")
    field_no = _to_int(row[1], path, f"line {line_no} type-10 field-number")
    if field_no != _TYPE10_FIELD_TRIAL_SIZE:
        # Fields 1-3 stay accepted-and-ignored whether or not they carry a value column,
        # which is what protects `row[2]` from an IndexError on a truncated line. The
        # length check is deliberately deferred past this point so that leniency applies
        # only where nothing depends on the value.
        return False
    if len(row) < 3:
        raise ValueError(
            f"{path}:{line_no}: type-10 field-{_TYPE10_FIELD_TRIAL_SIZE} (trial size) "
            "record has no value column, so the trial size cannot be checked"
        )
    trial_size = _to_int(row[2], path, f"line {line_no} type-10 trial size")
    if trial_size != TRIAL_SIZE:
        raise ValueError(
            f"{path}:{line_no}: type-10 trial size is {trial_size}, expected {TRIAL_SIZE}"
        )
    return True


def _leap_second_index(
    day: date, timestamps: list[int], leap_rows: list[int], path: Path
) -> int | None:
    """Return the index of the record to drop as a leap second, or ``None``.

    Implements §4.1 as amended 2026-10-08 (sixth entry): a leap second's record is dropped
    in either form the archive might use, so every analysed day has 86,400 seconds. The two
    forms, both measured to abort the parse before this rule (registry entry
    ``s1-leap-second-representation``):

    - **UTC labels**: a record whose human-readable timestamp reads ``<day> 23:59:60``.
    - **POSIX epochs**: the 23:59:59 epoch carried twice; the second record is the leap
      second.

    Only on a :data:`LEAP_SECOND_DATES` day, and only once. A ``23:59:60`` label on any other
    day raises, and a repeated epoch anywhere else is left to the strict-monotonicity check,
    which rejects it as before.
    """
    if leap_rows:
        if day not in LEAP_SECOND_DATES or len(leap_rows) != 1:
            raise ValueError(
                f"{path}: {len(leap_rows)} record(s) stamped 23:59:60 on {day}, which is not "
                f"a single leap second on a leap-second date"
            )
        return leap_rows[0]
    if day not in LEAP_SECOND_DATES:
        return None
    last_second = int(
        datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc).timestamp()
    )
    repeats = [
        i + 1 for i, (a, b) in enumerate(itertools.pairwise(timestamps)) if a == b == last_second
    ]
    return repeats[0] if len(repeats) == 1 else None


def _parse_trial_row(
    row: list[str], n_eggs: int, path: Path, line_no: int
) -> tuple[int, list[float], bool]:
    if len(row) < 3:
        raise ValueError(f"{path}:{line_no}: type-13 record has fewer than 3 columns")
    timestamp = _to_int(row[1], path, f"line {line_no} type-13 epoch")
    human_ts = row[2].strip().strip('"')
    # A UTC leap second's label ("... 23:59:60") cannot pass `strptime`, whose seconds run to
    # 59; it is returned flagged and `_leap_second_index` decides whether the day admits it.
    is_leap = human_ts.endswith(" 23:59:60")
    if human_ts and not is_leap:
        try:
            parsed_dt = datetime.strptime(human_ts, _TYPE13_HUMAN_TS_FORMAT).replace(
                tzinfo=timezone.utc
            )
        except ValueError as exc:
            raise ValueError(
                f"{path}:{line_no}: type-13 human-readable timestamp {human_ts!r} "
                f"does not match {_TYPE13_HUMAN_TS_FORMAT!r}"
            ) from exc
        delta = abs(int(parsed_dt.timestamp()) - timestamp)
        if delta > 1:
            raise ValueError(
                f"{path}:{line_no}: type-13 human-readable timestamp {human_ts!r} "
                f"disagrees with epoch {timestamp} by {delta}s"
            )
    # The row's WIDTH against the egg count it is parsed against (review finding I5,
    # 2026-09-09). Guard provenance again: `load_raw_day` validates the egg count by
    # comparing type-11 field 1 against the type-12 list — both HEADER-stage — while the
    # quantity that decides how much data is actually read, the type-13 line width, was
    # compared to neither. The slice dropped extra columns and the pad turned short rows
    # into NaN, so both directions were silent.
    #
    # Measured, on a 4-egg header: a 5-value row parsed fine with the fifth column DROPPED
    # (values 900, 901, 902 never appeared), and a row with ZERO value columns parsed fine
    # as an all-null second — so a whole day of 3-column type-13 lines read as a legitimate
    # 86,400-second, 4-egg day of pure nulls, which §4.2 then treats as a network outage
    # rather than a format failure. Every sibling parser here (`_consume_day_meta`,
    # `_parse_egg_header`, `_check_format_meta`) already raises on a short row of its own
    # type; this one was leniently silent in both directions.
    raw_values = row[3:]
    if len(raw_values) != n_eggs:
        raise ValueError(
            f"{path}:{line_no}: type-13 record carries {len(raw_values)} trial value(s) "
            f"but the type-12 header declares {n_eggs} egg(s)"
        )
    parsed: list[float] = []
    for cell in raw_values:
        s = cell.strip()
        if s == "":
            parsed.append(float("nan"))
            continue
        try:
            parsed.append(float(int(s)))
        except ValueError as exc:
            raise ValueError(f"{path}:{line_no}: non-integer trial sum {cell!r}") from exc
    return timestamp, parsed, is_leap


def _to_int(value: str, path: Path, what: str) -> int:
    s = value.strip()
    try:
        return int(s)
    except ValueError as exc:
        raise ValueError(f"{path}: cannot parse {what} as integer: {value!r}") from exc
