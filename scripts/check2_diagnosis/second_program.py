#!/usr/bin/env python3
"""A second, independent calculation of the GCP formal events.

Written from GCP's own pages (stage1/out/calculation.md) and then, where the two
differ, from the calculation written out in amendment 2026-12-27. It shares no
code with any other program, and uses the standard library, numpy and scipy.

Run it:

    python second_program.py --registry pred_formal.html \\
        --overrides event_window_overrides.json --error-list rotten_eggs_source.txt \\
        --raw FOLDER --events events.json --out results.json --processes 4

Call it from another script:

    events = load_events(registry_page, override_table)
    listed = read_error_list(error_list)
    m = read_event(events[96], raw_folder)          # seconds by eggs, raw values
    r = calculate(m, listed)                        # r.chi2, r.df, r.z, r.eggs ...
    r = calculate(m, listed, Options(low=49, high=151, ignore_error_rows=(12,)))
    m = read_event(events[96], raw_folder, pad=(1, 1))
    r = calculate(m, listed, Options(shift_begin=-1))

Anything the documents do not provide for raises ProblemError. The command line
collects every problem of the run, prints them all, writes no result and ends
with status 1.

What is read of a daily file. Every row is checked for its number of fields, its
type and its second. The trial values are read only in the rows inside the
windows asked for: the amendment allows no other.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import gzip
import hashlib
import json
import math
import multiprocessing
import os
import re
import sys
import time
import zlib
from calendar import monthrange
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
from scipy import stats

DAY = 86400
BLOCK = 900
MISSING = np.int32(-(2**31))
UTC = timezone.utc

# The snapshots the protocol registers (pre_registration.md §4.2; the override
# table's _source). They are compared and reported, not enforced.
REGISTERED = {
    "registry": "ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820",
    "error_list": "d02c214d90dfec5a11a9dd27f76d6a867d6e4b79eef28f6f849d41a462e1cfb4",
}

# §4.1: on these dates a leap second's record is dropped, on no other.
LEAP_DATES = frozenset(
    {date(1998, 12, 31), date(2005, 12, 31), date(2008, 12, 31), date(2012, 6, 30), date(2015, 6, 30)}
)


class ProblemError(Exception):
    """Something the documents do not provide for."""


def fmt(second: int) -> str:
    return datetime.fromtimestamp(int(second), UTC).strftime("%Y-%m-%d %H:%M:%S")


def sha256_of(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# The registry page
# --------------------------------------------------------------------------

HEADINGS = ["Num", "Description", "Begin Date/Time", "End Date/Time", "Resolution", "Recipe", "Statistic", "Include"]


@dataclass(frozen=True)
class RegistryRow:
    id: int
    description: str
    begin: tuple[str, ...]  # the cell's lines
    end: tuple[str, ...]
    resolution: str
    recipe: str
    statistic: str
    include: str


class _RegistryTable(HTMLParser):
    """Rows of the table with id="registry". Text in HTML comments is never seen."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.rows: list[list[list[str]]] = []
        self.row: list[list[str]] | None = None
        self.cell: list[str] | None = None

    def _end_cell(self) -> None:
        if self.cell is not None and self.row is not None:
            lines = [" ".join(line.split()) for line in "".join(self.cell).split("\0")]
            self.row.append([line for line in lines if line])
        self.cell = None

    def _end_row(self) -> None:
        self._end_cell()
        if self.row:
            self.rows.append(self.row)
        self.row = None

    def handle_starttag(self, tag, attrs):
        if tag == "table" and dict(attrs).get("id") == "registry":
            self.inside = True
        if not self.inside:
            return
        if tag == "tr":
            self._end_row()
            self.row = []
        elif tag in ("td", "th"):
            self._end_cell()
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append("\0")

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if tag in ("td", "th"):
            self._end_cell()
        elif tag == "tr":
            self._end_row()
        elif tag == "table":
            self._end_row()
            self.inside = False

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def read_registry(path: str | Path) -> dict[int, RegistryRow]:
    parser = _RegistryTable()
    parser.feed(Path(path).read_text(encoding="utf-8"))
    parser.close()
    if not parser.rows:
        raise ProblemError(f"{path}: no table with id 'registry'")
    head = [" ".join(c) for c in parser.rows[0]]
    if head != HEADINGS:
        raise ProblemError(f"{path}: the registry's headings are {head}, not {HEADINGS}")
    out: dict[int, RegistryRow] = {}
    for cells in parser.rows[1:]:
        if len(cells) != 8:
            raise ProblemError(f"{path}: a registry row has {len(cells)} cells, not 8: {cells}")
        number = " ".join(cells[0])
        if not re.fullmatch(r"\d+", number):
            raise ProblemError(f"{path}: a registry row's number is {number!r}")
        one = [" ".join(c) for c in cells]
        row = RegistryRow(int(number), one[1], tuple(cells[2]), tuple(cells[3]), one[4], one[5], one[6], one[7])
        if row.id in out:
            raise ProblemError(f"{path}: event {row.id} stands twice in the registry")
        out[row.id] = row
    return out


# --------------------------------------------------------------------------
# Windows
# --------------------------------------------------------------------------

_FULL = re.compile(r"(\d{4}-\d\d-\d\d) (\d{1,2}:\d\d:\d\d)")
_TIME = re.compile(r"\+?(\d{1,2}:\d\d:\d\d)")
_DATE = re.compile(r"\d{4}-\d\d-\d\d")


class _Unreadable(Exception):
    pass


def _date(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as error:
        raise _Unreadable(f"{text!r} is no date") from error


def _clock(text: str) -> int:
    h, m, s = (int(x) for x in text.split(":"))
    if h > 23 or m > 59 or s > 59:
        raise _Unreadable(f"{text!r} is no time of day")
    return 3600 * h + 60 * m + s


def _epoch(day: date, clock: int) -> int:
    return (day - date(1970, 1, 1)).days * DAY + clock


def _cell_times(lines: tuple[str, ...]) -> tuple[list[int], bool]:
    """The Unix seconds a Begin or End cell gives, and whether a bare date was read.

    §5.2: a bare time takes the date of the most recent token that carries one, and
    rolls forward over midnight if it would fall before the token above it. A bare
    date is not provided for there; it takes the first line's time of day
    (calculation.md 2.7).
    """
    times: list[int] = []
    day: date | None = None
    first_clock: int | None = None
    bare_date = False
    for line in lines:
        if m := _FULL.fullmatch(line):
            day, clock = _date(m[1]), _clock(m[2])
            t = _epoch(day, clock)
        elif m := _TIME.fullmatch(line):
            if day is None:
                raise _Unreadable(f"{line!r} has no date before it")
            t = _epoch(day, _clock(m[1]))
            while t < times[-1]:
                day += timedelta(days=1)
                t += DAY
        elif _DATE.fullmatch(line):
            if first_clock is None:
                raise _Unreadable(f"{line!r} has no time before it")
            day, bare_date = _date(line), True
            t = _epoch(day, first_clock)
        else:
            raise _Unreadable(f"{line!r} is neither a date with a time, a time nor a date")
        if first_clock is None:
            first_clock = _clock(_FULL.fullmatch(line)[2])  # the first line is always a full one here
        times.append(t)
    if not times:
        raise _Unreadable("empty cell")
    return times, bare_date


Windows = tuple[tuple[int, int], ...]


def _row_windows(row: RegistryRow) -> tuple[Windows, bool]:
    begins, bare_b = _cell_times(row.begin)
    ends, bare_e = _cell_times(row.end)
    if len(begins) != len(ends):
        raise _Unreadable(f"{len(begins)} begin times and {len(ends)} end times")
    for b, e in zip(begins, ends):
        if e < b:
            raise _Unreadable(f"the window ends ({fmt(e)}) before it begins ({fmt(b)})")
    return tuple(zip(begins, ends)), bare_b or bare_e


@dataclass(frozen=True)
class Event:
    id: int
    description: str
    windows: Windows  # Unix seconds, both ends included
    resolution: str
    recipe_cell: str
    statistic: str
    include: str
    windows_from: str  # "registry", "override (repair)" or "override (rewrite)"
    notes: tuple[str, ...] = ()


def _override_windows(entry_id: int, listed) -> Windows:
    out = []
    for pair in listed:
        both = []
        for text in pair:
            t = datetime.fromisoformat(text)
            if t.utcoffset() != timedelta(0) or t.microsecond:
                raise ProblemError(f"override {entry_id}: {text!r} is not a whole second in UTC")
            both.append(int(t.timestamp()))
        if len(both) != 2 or both[1] < both[0]:
            raise ProblemError(f"override {entry_id}: {pair} is no window")
        out.append((both[0], both[1]))
    if not out:
        raise ProblemError(f"override {entry_id}: no window")
    return tuple(out)


def load_events(registry_page: str | Path, override_table: str | Path) -> dict[int, Event]:
    """Every event of the registry whose window can be read, overrides applied (§5.2).

    An event whose window cannot be read and that no override repairs is left out here.
    Asking for it later is a problem.
    """
    rows = read_registry(registry_page)
    table = json.loads(Path(override_table).read_text(encoding="utf-8"))
    if table.get("schema_version") != 3:
        raise ProblemError(f"{override_table}: schema_version {table.get('schema_version')!r}, not 3")
    entries = {}
    for entry in table["overrides"]:
        if entry["id"] in entries:
            raise ProblemError(f"{override_table}: event {entry['id']} stands twice")
        entries[entry["id"]] = entry

    events: dict[int, Event] = {}
    for row in rows.values():
        notes: list[str] = []
        parsed: Windows | None = None
        try:
            parsed, bare = _row_windows(row)
            if bare:
                notes.append("a line with a date alone takes the first line's time of day; no document gives this rule")
        except _Unreadable:
            pass
        source, windows = "registry", parsed
        entry = entries.get(row.id)
        if entry is not None:
            same = {
                "description": row.description,
                "resolution": row.resolution,
                "recipe": row.recipe,
                "statistic": row.statistic,
            }
            wrong = [k for k, v in same.items() if " ".join(str(entry[k]).split()) != v]
            if wrong:
                raise ProblemError(f"override {row.id}: {', '.join(wrong)} not as in the registry's row")
            declared = entry.get("replaces_parsed_windows")
            if declared is not None:
                if parsed is None or _override_windows(row.id, declared) != parsed:
                    raise ProblemError(f"override {row.id}: the row does not give the windows it declares to replace")
                windows, source = _override_windows(row.id, entry["windows"]), "override (rewrite)"
            elif parsed is None:
                windows, source = _override_windows(row.id, entry["windows"]), "override (repair)"
            else:
                notes.append("an override stands for this row and was not applied, since the row reads cleanly")
        if windows is not None:
            events[row.id] = Event(
                row.id, row.description, windows, row.resolution, row.recipe, row.statistic, row.include,
                source, tuple(notes),
            )  # fmt: skip
    return events


RECIPE_1_CELLS = frozenset(
    {
        "Stouffer Z",
        "Stouffer Z Meanshift",
        "Stouffer Z Meanshift concatenation",
        "Serial Concatenation Stouffer Z",
        "Concatenate 11 Hrs Stouffer Z",
        "Concatenate 3x3hrs Stouffer Z",
        "Composite of 5 Stouffer Z Chisquares",
        "Composite of 3 Stouffer Z Chisquares",
    }
)
RECIPE_2_CELL = "Sum Variance (Sum block Z²)"
PLAIN = "Chisquare 600 df weight"
TWO_TAIL = "Chisquare Two-tail prediction"


def recipe_of(event: Event) -> int:
    """1 or 2, or a problem for a combination of cells the entry does not calculate."""
    if not event.include.startswith("Yes"):
        raise ProblemError(f"event {event.id}: the registry does not accept it ({event.include!r})")
    cells = (event.resolution, event.recipe_cell, event.statistic)
    if event.resolution == "1-sec" and event.recipe_cell in RECIPE_1_CELLS and event.statistic in (PLAIN, TWO_TAIL):
        composite = event.recipe_cell.startswith("Composite of ")
        if composite and len(event.windows) != int(event.recipe_cell.split()[2]):
            raise ProblemError(f"event {event.id}: {event.recipe_cell!r} with {len(event.windows)} windows")
        return 1
    if event.resolution == "15-min" and event.recipe_cell == RECIPE_2_CELL and event.statistic == PLAIN:
        return 2
    raise ProblemError(f"event {event.id}: no calculation is given for {cells}")


# --------------------------------------------------------------------------
# The error list
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ErrorRow:
    number: int  # 1 for the first row of the list
    egg: int
    begin: int
    end: int | None  # None: open, to the archive's close
    text: str


def read_error_list(path: str | Path) -> tuple[ErrorRow, ...]:
    """GCP's list under §4.2's three rules; any other shape is a problem."""
    out = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        parts = line.split(",")
        if len(parts) != 4 or parts[0] != "47" or not re.fullmatch(r"\d+", parts[3]):
            raise ProblemError(f"{path}, line {n}: not a row '47,begin,end,egg': {line!r}")
        b, e = _FULL.fullmatch(parts[1]), _FULL.fullmatch(parts[2])
        try:
            if b is None:
                raise _Unreadable(f"begin {parts[1]!r}")
            begin = _epoch(_date(b[1]), _clock(b[2]))
            if e is not None:
                y, m, d = (int(x) for x in e[1].split("-"))
                if not 1 <= m <= 12 or d < 1:
                    raise _Unreadable(f"end {parts[2]!r}")
                end = _epoch(date(y, m, min(d, monthrange(y, m)[1])), _clock(e[2]))
            elif parts[2] == "current--* 23:59:59":
                end = None
            else:
                raise _Unreadable(f"end {parts[2]!r}")
        except _Unreadable as error:
            raise ProblemError(f"{path}, line {n}: {error} is of no shape §4.2 reads") from error
        if end is not None and end < begin:
            raise ProblemError(f"{path}, line {n}: the row ends before it begins")
        out.append(ErrorRow(len(out) + 1, int(parts[3]), begin, end, line))
    return tuple(out)


# --------------------------------------------------------------------------
# A daily file
# --------------------------------------------------------------------------


@dataclass
class DayTable:
    """The rows of one daily file that lie in the seconds asked for."""

    path: str
    eggs: np.ndarray  # egg numbers, in the file's order
    first: int  # the file's first and last second
    last: int
    seconds: np.ndarray  # the selected rows' Unix seconds, ascending
    values: np.ndarray  # int32, seconds by eggs, MISSING where the field is empty
    leap_dropped: int


def day_path(folder: str | Path, day: date) -> Path:
    name = f"basketdata-{day.isoformat()}.csv.gz"
    found = [p for p in (Path(folder) / name, Path(folder) / str(day.year) / name) if p.is_file()]
    if not found:
        raise ProblemError(f"no file {name} in {folder}")
    if len(found) > 1:
        raise ProblemError(f"two files for {day.isoformat()}: {found[0]} and {found[1]}")
    return found[0]


def _integer(text: str, what: str, path: Path) -> int:
    if not re.fullmatch(r"\d+", text):
        raise ProblemError(f"{path}: {what} is {text!r}")
    return int(text)


def _header(path: Path, raw: bytes) -> tuple[dict[str, int], list[int], int]:
    """The header rows, checked, and where the first type 13 row starts."""
    items: dict[str, int] = {}
    eggs: list[int] | None = None
    at = 0
    while at < len(raw) and not raw.startswith(b"13,", at):
        stop = raw.find(b"\n", at)
        if stop < 0:
            stop = len(raw)
        try:
            fields = next(csv.reader([raw[at:stop].decode("ascii")]), [])
        except UnicodeDecodeError as error:
            raise ProblemError(f"{path}: a header row is not plain text") from error
        kind = fields[0] if fields else ""
        if kind in ("10", "11"):
            if len(fields) < 4 or fields[1] not in ("1", "2", "3", "4"):
                raise ProblemError(f"{path}: header row not as described: {','.join(fields)[:80]!r}")
            key = f"{kind}.{fields[1]}"
            if key in items:
                raise ProblemError(f"{path}: header item {kind},{fields[1]} stands twice")
            items[key] = _integer(fields[2], f"header item {kind},{fields[1]}", path)
            if len(fields) > 4 and not (key in ("11.2", "11.3") and fields[4:] == [fmt(items[key])]):
                raise ProblemError(f"{path}: header row not as described: {','.join(fields)[:80]!r}")
        elif kind == "12":
            if eggs is not None:
                raise ProblemError(f"{path}: two rows of egg numbers")
            if len(fields) < 4 or fields[1] != "gmtime" or fields[2] not in ("", "Date/Time"):
                raise ProblemError(f"{path}: the row of egg numbers is not as described: {','.join(fields)[:80]!r}")
            eggs = [_integer(x, "an egg number", path) for x in fields[3:]]
        else:
            raise ProblemError(f"{path}: a row of type {kind!r} before the first type 13 row")
        at = stop + 1
    missing = [f"{k}.{i}" for k in ("10", "11") for i in range(1, 5) if f"{k}.{i}" not in items]
    if missing or eggs is None:
        raise ProblemError(f"{path}: header rows missing: {', '.join(missing) or 'egg numbers'}")
    if items["10.4"] != 200:
        raise ProblemError(f"{path}: trial size {items['10.4']}, not 200")
    if len(set(eggs)) != len(eggs):
        raise ProblemError(f"{path}: an egg number stands twice in the header")
    if items["11.1"] != len(eggs):
        raise ProblemError(f"{path}: the header says {items['11.1']} eggs and names {len(eggs)}")
    return items, eggs, at


def _parse(path: Path, buf: np.ndarray, start: np.ndarray, stop: np.ndarray, where) -> np.ndarray:
    """Whole numbers from fields buf[start:stop]; MISSING where a field is empty."""
    length = stop - start
    if length.size == 0:
        return np.zeros(length.shape, np.int64)
    longest = int(length.max())
    negative = (length > 1) & (buf[start] == 45)
    digits = length - negative
    bad = digits > 10
    out = np.zeros(length.shape, np.int64)
    for k in range(min(longest, 10)):
        here = digits > k
        c = buf[np.where(here, stop - 1 - k, 0)].astype(np.int64) - 48
        bad |= here & ((c < 0) | (c > 9))
        out += np.where(here, c, 0) * 10**k
    if bad.any():
        i = tuple(int(x[0]) for x in np.nonzero(bad))
        text = bytes(buf[start[i] : stop[i]]).decode("ascii", "replace")
        raise ProblemError(f"{path}: {where(i)} is {text!r}, not a whole number")
    out[negative] *= -1
    out[length == 0] = MISSING
    return out


def _bad_row(path: Path, body: bytes, fields: int) -> ProblemError:
    for n, line in enumerate(body.split(b"\n")[:-1], 1):
        if line.count(b",") + 1 != fields:
            return ProblemError(f"{path}: data row {n} has {line.count(b',') + 1} fields, not {fields}: {line[:60]!r}")
    return ProblemError(f"{path}: data rows not as described")


def read_day(path: str | Path, day: date, wanted: list[tuple[int, int]]) -> DayTable:
    """Read one daily file, and the values of its rows inside `wanted` (both ends included)."""
    path = Path(path)
    try:
        with gzip.open(path, "rb") as handle:
            raw = handle.read()
    except (OSError, EOFError, zlib.error) as error:
        raise ProblemError(f"{path}: cannot be read to its end: {error}") from error
    if b"\r" in raw:
        raise ProblemError(f"{path}: rows end in carriage returns")
    items, eggs, at = _header(path, raw)
    body = raw[at:]
    del raw
    if not body:
        raise ProblemError(f"{path}: no type 13 row")
    if not body.endswith(b"\n"):
        body += b"\n"
    buf = np.frombuffer(body, np.uint8)
    stops = np.flatnonzero((buf == 44) | (buf == 10))
    fields = 3 + len(eggs)
    if stops.size % fields:
        raise _bad_row(path, body, fields)
    stops = stops.reshape(-1, fields)
    newline = buf[stops] == 10
    if not newline[:, -1].all() or newline[:, :-1].any():
        raise _bad_row(path, body, fields)
    del newline
    n_rows = stops.shape[0]
    row_start = np.concatenate(([0], stops[:-1, -1] + 1))

    kind_ok = (stops[:, 0] - row_start == 2) & (buf[row_start] == 49) & (buf[np.minimum(row_start + 1, buf.size - 1)] == 51)
    if not kind_ok.all():
        n = int(np.flatnonzero(~kind_ok)[0])
        raise ProblemError(f"{path}: data row {n + 1} is not of type 13")
    second = _parse(path, buf, stops[:, 0] + 1, stops[:, 1], lambda i: f"the second of data row {i[0] + 1}")
    if (second == MISSING).any():
        raise ProblemError(f"{path}: data row {int(np.flatnonzero(second == MISSING)[0]) + 1} has no second")
    if n_rows != items["11.4"]:
        raise ProblemError(f"{path}: the header says {items['11.4']} seconds of data and the file has {n_rows} rows")

    # The time in words, where the file has it, must be the same second.
    words = stops[:, 2] - stops[:, 1] - 1
    leap = np.zeros(n_rows, bool)
    if words.any():
        if (words != 19).any():
            raise ProblemError(f"{path}: data row {int(np.flatnonzero(words != 19)[0]) + 1}: field 3 is not a date and time")
        said = buf[(stops[:, 1] + 1)[:, None] + np.arange(19)]
        due = np.datetime_as_string(second.astype("datetime64[s]"), unit="s").astype("S19")
        due = due.view(np.uint8).reshape(n_rows, 19).copy()
        due[:, 10] = 32
        differs = (said != due).any(axis=1)
        if day in LEAP_DATES:
            text = f"{day.isoformat()} 23:59:60".encode()
            leap = (said == np.frombuffer(text, np.uint8)).all(axis=1)
            differs &= ~leap
        if differs.any():
            n = int(np.flatnonzero(differs)[0])
            raise ProblemError(f"{path}: data row {n + 1}: field 3 does not give the second of field 2")

    # §4.1: a leap second's record, stamped 23:59:60 or a repeat of 23:59:59, is dropped.
    day0 = _epoch(day, 0)
    if day in LEAP_DATES:
        repeat = np.zeros(n_rows, bool)
        repeat[1:] = (second[1:] == day0 + DAY - 1) & (second[:-1] == day0 + DAY - 1)
        leap |= repeat
    if leap.any():
        if leap.sum() > 1:
            raise ProblemError(f"{path}: {int(leap.sum())} records of one leap second")
        keep = ~leap
        second, stops = second[keep], stops[keep]
    if second.size == 0:
        raise ProblemError(f"{path}: no second of the day")

    step = np.diff(second)
    if (step != 1).any():
        n = int(np.flatnonzero(step != 1)[0])
        what = "repeated" if step[n] == 0 else "out of order" if step[n] < 0 else "after a gap"
        raise ProblemError(f"{path}: second {fmt(second[n + 1])} is {what} (it follows {fmt(second[n])})")
    if second[0] < day0 or second[-1] >= day0 + DAY:
        raise ProblemError(f"{path}: holds {fmt(second[0])} to {fmt(second[-1])}, not of its own day only")
    if items["11.2"] != second[0] or (items["11.3"] != second[-1] and not leap.any()):
        raise ProblemError(
            f"{path}: the header says {fmt(items['11.2'])} to {fmt(items['11.3'])},"
            f" the rows {fmt(second[0])} to {fmt(second[-1])}"
        )

    chosen = np.zeros(second.size, bool)
    for a, b in wanted:
        chosen |= (second >= a) & (second <= b)
    stops, second = stops[chosen], second[chosen]
    values = _parse(
        path, buf, stops[:, 2:-1] + 1, stops[:, 3:],
        lambda i: f"the value of egg {eggs[i[1]]} at {fmt(second[i[0]])}",
    )  # fmt: skip
    if values.size and (values.max() > 2**31 - 1 or values.min() < MISSING):
        raise ProblemError(f"{path}: a value is too large to be read")
    return DayTable(
        str(path), np.array(eggs, np.int64), items["11.2"], items["11.3"], second,
        values.astype(np.int32), int(leap.sum()),
    )  # fmt: skip


# --------------------------------------------------------------------------
# An event's matrix
# --------------------------------------------------------------------------


@dataclass
class EventMatrix:
    """An event's seconds by eggs. Windows are joined end to end, so a second in two
    windows has two rows. With a pad, each window carries rows before and after it."""

    event: Event
    recipe: int
    pad: tuple[int, int]
    seconds: np.ndarray  # int64, Unix seconds
    window: np.ndarray  # which window a row belongs to, from 0
    eggs: np.ndarray  # egg numbers, ascending
    values: np.ndarray  # int32, raw values as in the files, MISSING where there is none
    has_row: np.ndarray  # whether a daily file has a row for the second
    files: tuple[str, ...]
    leap_dropped: int = 0


def _days(a: int, b: int) -> list[date]:
    return [date(1970, 1, 1) + timedelta(days=d) for d in range(a // DAY, b // DAY + 1)]


def _needs(event: Event, pad: tuple[int, int]) -> dict[date, list[tuple[int, int]]]:
    out: dict[date, list[tuple[int, int]]] = {}
    for b, e in event.windows:
        for day in _days(b - pad[0], e + pad[1]):
            out.setdefault(day, []).append((b - pad[0], e + pad[1]))
    return out


def read_event(
    event: Event, folder: str | Path, pad: tuple[int, int] = (0, 0), days: dict[date, DayTable] | None = None
) -> EventMatrix:
    """An event's matrix of seconds by eggs with the raw values, from the daily files.

    `pad` adds that many seconds before and after every window, for shifts of an end.
    `days` holds tables already read; they must cover the event's seconds.
    """
    recipe = recipe_of(event)
    if min(pad) < 0:
        raise ProblemError(f"event {event.id}: a pad below 0")
    needs = _needs(event, pad)
    tables = {}
    for day, wanted in needs.items():
        ready = None if days is None else days.get(day)
        tables[day] = ready if ready is not None else read_day(day_path(folder, day), day, wanted)
    eggs = np.unique(np.concatenate([t.eggs for t in tables.values()]))
    seconds = np.concatenate([np.arange(b - pad[0], e + pad[1] + 1, dtype=np.int64) for b, e in event.windows])
    lengths = [e - b + 1 + pad[0] + pad[1] for b, e in event.windows]
    values = np.full((seconds.size, eggs.size), MISSING, np.int32)
    has_row = np.zeros(seconds.size, bool)
    for day, table in tables.items():
        if table.seconds.size == 0:
            continue
        day0 = _epoch(day, 0)
        here = np.flatnonzero((seconds >= day0) & (seconds < day0 + DAY))
        at = np.minimum(np.searchsorted(table.seconds, seconds[here]), table.seconds.size - 1)
        found = table.seconds[at] == seconds[here]
        absent = seconds[here[~found]]
        if ((absent >= table.first) & (absent <= table.last)).any():
            raise ProblemError(f"event {event.id}: {table.path} was not read for all of its seconds")
        rows, at = here[found], at[found]
        values[rows[:, None], np.searchsorted(eggs, table.eggs)[None, :]] = table.values[at]
        has_row[rows] = True
    return EventMatrix(
        event, recipe, tuple(pad), seconds, np.repeat(np.arange(len(lengths)), lengths), eggs, values, has_row,
        tuple(t.path for t in tables.values()), sum(t.leap_dropped for t in tables.values()),
    )  # fmt: skip


# --------------------------------------------------------------------------
# The calculation
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Options:
    """What a calculation does. The defaults are the entry's.

    low, high: a value x is removed when x <= low or x >= high; None removes none on that
        side. "Below 50 or above 150" is low=49, high=151. The rule of 0 to 200 always stands.
    ignore_error_rows: numbers (ErrorRow.number) of rows of the list that are not applied.
    extra_error_rows: further rows (ErrorRow) that are applied.
    drop_eggs: eggs taken out of the event altogether.
    sd: what a deviation from 100 is divided by.
    second_divisor (Recipe #1): "reporting", the eggs with a remaining value in that second,
        or "window", the eggs with one anywhere in the event's windows.
    block_divisor (Recipe #2): "measured", the square root of the cell's number of values, or
        "block", the square root of 900, with one degree of freedom for each block and each
        egg that has a remaining value anywhere in the event's windows (§11).
    shift_begin, shift_end: seconds added to each window's begin and end.
    """

    low: int | None = 55
    high: int | None = 145
    ignore_error_rows: tuple[int, ...] = ()
    extra_error_rows: tuple[ErrorRow, ...] = ()
    drop_eggs: tuple[int, ...] = ()
    sd: float = math.sqrt(50.0)
    second_divisor: str = "reporting"
    block_divisor: str = "measured"
    shift_begin: int = 0
    shift_end: int = 0


@dataclass
class EggSum:
    """One egg's values in the event's windows after the error list and the rule of 0 to 200."""

    egg: int
    count: int  # a second in two windows counted twice, as in chi2
    sum: int
    count_once: int  # each second counted once
    sum_once: int


@dataclass
class Result:
    chi2: float
    df: int
    z: float
    p_upper: float
    seconds: int  # rows of the event's windows, joined
    seconds_with_value: int  # of them, with at least one remaining value
    seconds_without_row: int  # of them, that no daily file has a row for
    cells: int | None  # Recipe #2: egg-and-block pairs counted in df
    removed_error_list: int
    removed_outside_0_200: int
    removed_limits: int
    eggs: list[EggSum] = field(default_factory=list)


def normal_score(chi2: float, df: int) -> tuple[float, float]:
    """Z and the upper-tail probability: the normal score of chi2's upper tail on df."""
    if df < 1:
        raise ProblemError("no second or cell has a value, so there is no statistic")
    upper, lower = float(stats.chi2.sf(chi2, df)), float(stats.chi2.cdf(chi2, df))
    if min(upper, lower) < 1e-300:
        raise ProblemError(f"chi2 {chi2!r} on {df} df is beyond what a Z can be given for")
    z = float(stats.norm.isf(upper)) if upper < 0.5 else float(stats.norm.ppf(lower))
    return z, upper


def on_600(chi2: float, df: int) -> float:
    """The chi2 on 600 df with the same p (recipe.html, step 6)."""
    upper, lower = float(stats.chi2.sf(chi2, df)), float(stats.chi2.cdf(chi2, df))
    return float(stats.chi2.isf(upper, 600)) if upper < 0.5 else float(stats.chi2.ppf(lower, 600))


@dataclass
class _Cleaned:
    seconds: np.ndarray
    window: np.ndarray
    starts: list[int]  # each window's first row, after a shift, and the total at the end
    eggs: np.ndarray
    values: np.ndarray
    kept: np.ndarray  # after the error list and 0 to 200
    remaining: np.ndarray  # and after the limits
    has_row: np.ndarray
    removed: tuple[int, int, int]


def _clean(m: EventMatrix, listed: tuple[ErrorRow, ...], o: Options) -> _Cleaned:
    first = np.array([b + o.shift_begin for b, _ in m.event.windows])
    last = np.array([e + o.shift_end for _, e in m.event.windows])
    rows = (m.seconds >= first[m.window]) & (m.seconds <= last[m.window])
    due = last - first + 1
    if (due < 1).any():
        raise ProblemError(f"event {m.event.id}: the shift leaves a window with no second")
    if (np.bincount(m.window[rows], minlength=len(due)) != due).any():
        raise ProblemError(f"event {m.event.id}: the shift needs seconds the matrix does not hold; read it with a pad")
    columns = ~np.isin(m.eggs, o.drop_eggs)
    everything = bool(rows.all() and columns.all())
    values = m.values if everything else m.values[np.ix_(rows, columns)]
    seconds, eggs = m.seconds[rows], m.eggs[columns]

    unknown = set(o.ignore_error_rows) - {r.number for r in listed}
    if unknown:
        raise ProblemError(f"the error list has no row {sorted(unknown)}")
    present = values != MISSING
    on_list = np.zeros(values.shape, bool)
    for row in [r for r in listed if r.number not in o.ignore_error_rows] + list(o.extra_error_rows):
        for column in np.flatnonzero(eggs == row.egg):
            on_list[(seconds >= row.begin) & ((row.end is None) | (seconds <= (row.end or 0))), column] = True
    n_list = int((present & on_list).sum())
    kept = present & ~on_list
    outside = kept & ((values < 0) | (values > 200))
    kept &= ~outside
    remaining = kept.copy()
    if o.low is not None:
        remaining &= values > o.low
    if o.high is not None:
        remaining &= values < o.high
    n_limits = int(kept.sum()) - int(remaining.sum())
    return _Cleaned(
        seconds, m.window[rows], [0, *np.cumsum(due).tolist()], eggs, values, kept, remaining, m.has_row[rows],
        (n_list, int(outside.sum()), n_limits),
    )  # fmt: skip


def _sums(values: np.ndarray, mask: np.ndarray, axis: int) -> tuple[np.ndarray, np.ndarray]:
    """How many values the mask holds, and the sum of their deviations from 100, exactly."""
    return mask.sum(axis=axis, dtype=np.int64), np.where(mask, values - 100, 0).sum(axis=axis, dtype=np.int64)


def _recipe_1(c: _Cleaned, o: Options, a: int, b: int) -> tuple[float, int]:
    n, s = _sums(c.values[a:b], c.remaining[a:b], 1)
    filled = n > 0
    if o.second_divisor == "reporting":
        below = n[filled].astype(float)
    elif o.second_divisor == "window":
        below = float(c.remaining.any(axis=0).sum())
    else:
        raise ProblemError(f"second_divisor {o.second_divisor!r}")
    s = s[filled].astype(float)
    return float((s * s / below).sum() / (o.sd * o.sd)), int(filled.sum())


def _recipe_2(c: _Cleaned, o: Options) -> tuple[float, int]:
    counts, sums = [], []
    for a, b in zip(c.starts, c.starts[1:]):
        for x in range(a, b - BLOCK + 1, BLOCK):  # a shorter piece at the end is dropped
            n, s = _sums(c.values[x : x + BLOCK], c.remaining[x : x + BLOCK], 0)
            counts.append(n)
            sums.append(s)
    if not counts:
        raise ProblemError("no window is as long as one block")
    n, s = np.array(counts), np.array(sums, float)
    if o.block_divisor == "measured":
        filled = n > 0
        return float((s[filled] ** 2 / n[filled]).sum() / (o.sd * o.sd)), int(filled.sum())
    if o.block_divisor == "block":
        return float((s**2).sum() / BLOCK / (o.sd * o.sd)), n.shape[0] * int(c.remaining.any(axis=0).sum())
    raise ProblemError(f"block_divisor {o.block_divisor!r}")


def calculate(m: EventMatrix, listed: tuple[ErrorRow, ...], options: Options = Options()) -> Result:
    """chi2, its degrees of freedom, Z and the sums per egg, from an event's matrix."""
    c = _clean(m, listed, options)
    if m.recipe == 1:
        chi2, df = _recipe_1(c, options, 0, c.starts[-1])
    else:
        chi2, df = _recipe_2(c, options)
    try:
        z, p = normal_score(chi2, df)
    except ProblemError as error:
        raise ProblemError(f"event {m.event.id}: {error}") from error
    count, off = _sums(c.values, c.kept, 0)
    _, once = np.unique(c.seconds, return_index=True)
    if once.size == c.seconds.size:
        count1, off1 = count, off
    else:
        count1, off1 = _sums(c.values[once], c.kept[once], 0)
    eggs = [
        EggSum(int(c.eggs[i]), int(count[i]), int(off[i] + 100 * count[i]), int(count1[i]), int(off1[i] + 100 * count1[i]))
        for i in np.flatnonzero(count)
    ]
    return Result(
        chi2, df, z, p, c.seconds.size, int(c.remaining.any(axis=1).sum()), int((~c.has_row).sum()),
        df if m.recipe == 2 else None, *c.removed, eggs,
    )  # fmt: skip


def by_window(m: EventMatrix, listed: tuple[ErrorRow, ...], options: Options = Options()) -> list[tuple[float, int]]:
    """chi2 and degrees of freedom of each window by itself (Recipe #1 only)."""
    if m.recipe != 1:
        raise ProblemError(f"event {m.event.id}: by_window is for Recipe #1")
    c = _clean(m, listed, options)
    return [_recipe_1(c, options, a, b) for a, b in zip(c.starts, c.starts[1:])]


def composite_on_600(parts: list[tuple[float, int]]) -> tuple[float, int, float]:
    """Each window's chi2 put on 600 df and added: chi2, degrees of freedom and Z."""
    for chi2, df in parts:
        normal_score(chi2, df)
    chi2 = math.fsum(on_600(x, k) for x, k in parts)
    return chi2, 600 * len(parts), normal_score(chi2, 600 * len(parts))[0]


def two_tailed(chi2: float, df: int) -> tuple[float, float]:
    """The two-tailed p, twice the smaller tail, and its normal score."""
    _, upper = normal_score(chi2, df)
    p = min(1.0, 2 * min(upper, float(stats.chi2.cdf(chi2, df))))
    return p, float(stats.norm.isf(p))


def report(m: EventMatrix, listed: tuple[ErrorRow, ...], options: Options = Options()) -> dict:
    """An event's entry in the output file."""
    r = calculate(m, listed, options)
    e = m.event
    notes = list(e.notes)
    if r.seconds_without_row:
        notes.append(f"{r.seconds_without_row} seconds of the windows lie outside what a daily file says it holds")
    out = {
        "event": e.id,
        "description": e.description,
        "windows": [[fmt(b), fmt(x)] for b, x in e.windows],
        "windows_from": e.windows_from,
        "recipe": m.recipe,
        "registry_cells": {"resolution": e.resolution, "recipe": e.recipe_cell, "statistic": e.statistic},
        "chi2": r.chi2,
        "df": r.df,
        "z": r.z,
        "p_upper": r.p_upper,
        "seconds_in_windows": r.seconds,
        "seconds_with_value": r.seconds_with_value,
        "seconds_without_row": r.seconds_without_row,
        "cells": r.cells,
        "removed": {
            "error_list": r.removed_error_list,
            "outside_0_200": r.removed_outside_0_200,
            "55_or_less_or_145_or_more": r.removed_limits,
        },
        "leap_second_records_dropped": m.leap_dropped,
        "eggs": [
            {"egg": x.egg, "count": x.count, "sum": x.sum, "count_once": x.count_once, "sum_once": x.sum_once}
            for x in r.eggs
        ],
        "files": [os.path.basename(f) for f in m.files],
        "notes": notes,
    }
    if e.recipe_cell.startswith("Composite of "):
        parts = by_window(m, listed, options)
        chi2, df, z = composite_on_600(parts)
        out["composite_on_600"] = {
            "chi2": chi2,
            "df": df,
            "z": z,
            "windows": [{"chi2": x, "df": k, "chi2_on_600": on_600(x, k)} for x, k in parts],
        }
    if e.statistic == TWO_TAIL:
        p, z = two_tailed(r.chi2, r.df)
        out["two_tailed"] = {"p": p, "z": z}
    return out


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------


def _groups(events: list[Event]) -> list[list[Event]]:
    """Events that share a day go together, so that each file is read once."""
    owner: dict[date, int] = {}
    parent = list(range(len(events)))

    def top(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for i, e in enumerate(events):
        for day in _needs(e, (0, 0)):
            j = owner.setdefault(day, i)
            parent[max(top(i), top(j))] = min(top(i), top(j))
    out: dict[int, list[Event]] = {}
    for i, e in enumerate(events):
        out.setdefault(top(i), []).append(e)
    return sorted(out.values(), key=lambda g: -sum(len(_needs(e, (0, 0))) for e in g))


def _run_group(job: tuple[list[Event], str, tuple[ErrorRow, ...]]) -> tuple[list[dict], list[str], int]:
    events, folder, listed = job
    events = sorted(events, key=lambda e: (e.windows[0][0], e.id))
    wanted: dict[date, list[tuple[int, int]]] = {}
    last_use: dict[date, int] = {}
    for i, e in enumerate(events):
        for day, spans in _needs(e, (0, 0)).items():
            wanted.setdefault(day, []).extend(spans)
            last_use[day] = i
    tables: dict[date, DayTable] = {}
    refused: dict[date, str] = {}
    results, problems = [], []
    for i, e in enumerate(events):
        faults = []
        for day in _needs(e, (0, 0)):
            if day not in tables and day not in refused:
                try:
                    tables[day] = read_day(day_path(folder, day), day, wanted[day])
                except ProblemError as error:
                    refused[day] = str(error)
            if day in refused:
                faults.append(refused[day])
        if not faults:
            try:
                results.append(report(read_event(e, folder, days=tables), listed))
            except ProblemError as error:
                faults.append(str(error))
        problems += [f"event {e.id}: {f}" for f in faults]
        for day in [d for d in tables if last_use[d] == i]:
            del tables[day]
    return results, problems, len(wanted) - len(refused)


def run(registry, overrides, error_list, raw, event_ids: list[int], processes: int = 1) -> tuple[dict, list[str]]:
    """The output of a run, and every problem met. With a problem, the output is not to be used."""
    started = time.time()
    problems: list[str] = []
    known = load_events(registry, overrides)
    listed = read_error_list(error_list)
    chosen = []
    if len(set(event_ids)) != len(event_ids):
        problems.append("the list of events names an event twice")
    for i in sorted(set(event_ids)):
        if i not in known:
            problems.append(f"event {i}: not in the registry, or its window cannot be read")
            continue
        try:
            recipe_of(known[i])
            chosen.append(known[i])
        except ProblemError as error:
            problems.append(str(error))
    jobs = [(g, str(raw), listed) for g in _groups(chosen)]
    results: list[dict] = []
    files = 0
    if processes > 1 and len(jobs) > 1:
        with multiprocessing.get_context("spawn").Pool(min(processes, len(jobs))) as pool:
            done = list(pool.imap_unordered(_run_group, jobs))
    else:
        done = [_run_group(j) for j in jobs]
    for part, faults, n in done:
        results += part
        problems += faults
        files += n
    results.sort(key=lambda r: r["event"])
    inputs = {
        name: {"path": str(path), "sha256": sha256_of(path)}
        for name, path in (("registry", registry), ("overrides", overrides), ("error_list", error_list))
    }
    for name, value in REGISTERED.items():
        inputs[name]["is_the_registered_snapshot"] = inputs[name]["sha256"] == value
    out = {
        "program": {"name": "second_program.py", "sha256": sha256_of(__file__)},
        "versions": {"python": sys.version.split()[0], "numpy": np.__version__, "scipy": __import__("scipy").__version__},
        "inputs": inputs | {"raw_folder": str(raw), "error_list_rows": len(listed)},
        "daily_files_read": files,
        "events": results,
    }
    sys.stderr.write(f"{len(results)} events, {files} daily files, {time.time() - started:.1f} s\n")
    return out, sorted(problems)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calculate GCP formal events from the daily files.")
    for name, text in (
        ("registry", "GCP's registry page, pred_formal.html"),
        ("overrides", "the override table, JSON"),
        ("error-list", "GCP's error list"),
        ("raw", "folder of basketdata-YYYY-MM-DD.csv.gz, flat or by year"),
        ("events", "JSON: a list of event numbers, or an object with 'events'"),
        ("out", "file to write"),
    ):
        parser.add_argument(f"--{name}", required=True, help=text)
    parser.add_argument("--processes", type=int, default=1)
    a = parser.parse_args(argv)
    try:
        ids = json.loads(Path(a.events).read_text(encoding="utf-8"))
        ids = ids["events"] if isinstance(ids, dict) else ids
        if not isinstance(ids, list) or not all(type(i) is int for i in ids):
            raise ProblemError(f"{a.events}: not a list of event numbers")
        out, problems = run(a.registry, a.overrides, a.error_list, a.raw, ids, a.processes)
    except ProblemError as error:
        out, problems = {}, [str(error)]
    if problems:
        sys.stderr.write(f"STOPPED: {len(problems)} problem(s); nothing was written.\n")
        for p in problems:
            sys.stderr.write(f"  {p}\n")
        return 1
    for name, value in out["inputs"].items():
        if isinstance(value, dict) and value.get("is_the_registered_snapshot") is False:
            sys.stderr.write(f"note: the {name} is not the registered snapshot\n")
    temporary = Path(f"{a.out}.part")
    temporary.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
