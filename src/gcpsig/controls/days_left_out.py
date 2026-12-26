"""Leave out the days whose daily file declares a trial size other than 200.

§4.1 (amendment 2026-12-26): two of the main set's files, of 2012-11-12 and 2012-11-13, are served
whole and declare a trial size of 32 in their header, where every other file of the main set
declares 200. The registered parser refuses such a file, and the clone's build and the cleaning each
stop at the first file it refuses. The days are therefore listed in §4.1's record of the days not
held as ``unreadable``, with :data:`EVIDENCE` as what was seen, and are left out as the days the
server does not serve are.

The registered steps read that record, but pass a day it lists only where the fetch's own record says
the server did not serve it, and these files were fetched. Inside :func:`listed_days_left_out` four
names of theirs are given a stand-in:

- ``read_manifest``, where the cleaning, the clone's day check and §7.8-D2's roster read the fetch's
  record: a listed day it holds as fetched reads as a file refused for its content;
- ``phase1_run._missing_why``: such a day is passed, with the reason said;
- ``pseudorandom_clone._source_files``: the clone's build is not given the file.

**A day is left out only for the fault it is listed for.** Its file must be the one the fetch
recorded and must declare the trial size the record gives, which must not be 200; anything else stops
the step. A file with this fault that is not listed stops the clone's build and the cleaning at the
parser, as before. §7.8-D2's roster reads no trial size and would take such a file, but its
placements need the cleaning's record, which would not exist.

References
----------
- ``docs/pre_registration.md`` §4.1, and ``docs/amendments.md`` 2026-12-26.
"""

from __future__ import annotations

import contextlib
import csv
import re
from collections.abc import Callable, Iterator
from datetime import date
from functools import partial
from pathlib import Path
from typing import Final

import gcpsig.controls.era_freeze as era_freeze
import gcpsig.controls.pseudorandom_clone as pseudorandom_clone
from gcpsig.acquisition import phase1_run
from gcpsig.acquisition._gcp_format import RECORD_FORMAT_META, TRIAL_SIZE
from gcpsig.acquisition.days_not_held import UNREADABLE, DaysNotHeld
from gcpsig.acquisition.parse import _open_basket_file
from gcpsig.acquisition.phase1_run import DayRecord
from gcpsig.many_core import bound

#: What §4.1's record says was seen of such a day.
EVIDENCE: Final[re.Pattern[str]] = re.compile(r"header trial size (?P<size>\d+) not 200")
#: The reason a left-out day's record carries in memory; the fetch's own record is not changed.
HEADER_TRIAL_SIZE: Final[str] = "header_trial_size"
#: The number of the header field that holds the trial size.
_FIELD: Final[str] = "4"


def listed_trial_sizes() -> dict[date, int]:
    """Return the days §4.1's record lists for this fault, each with the trial size it gives.

    Raises
    ------
    ValueError
        If a row gives 200, which is no fault; or as the record's reader refuses the file.
    """
    listed: dict[date, int] = {}
    for day, row in phase1_run.read_days_not_held().days.items():
        said = EVIDENCE.fullmatch(row.evidence) if row.outcome == UNREADABLE else None
        if said is None:
            continue
        listed[day] = int(said["size"])
        if listed[day] == TRIAL_SIZE:
            raise ValueError(
                f"§4.1's record lists {day} for a trial size of 200, which is no fault"
            )
    return listed


def declared_trial_size(path: Path) -> int:
    """Return the trial size a daily file's header declares, reading its first lines alone.

    Raises
    ------
    ValueError
        If the file does not begin with format records that give one.
    """
    with _open_basket_file(path) as handle:
        for row in csv.reader(handle):
            if row[:1] != [str(RECORD_FORMAT_META)]:
                break
            if len(row) >= 3 and row[1].strip() == _FIELD:
                return int(row[2])
    raise ValueError(f"{path}: its header declares no trial size")


def _held_to_the_record(path: Path, rec: DayRecord | None, day: date, size: int) -> None:
    if rec is None or phase1_run._sha256(path) != rec.sha256:
        raise ValueError(f"{path.name}: its sha256 is not the fetch manifest's")
    declared = declared_trial_size(path)
    if declared != size:
        raise ValueError(
            f"§4.1's record lists {day} for a header trial size of {size}, and {path.name} "
            f"declares {declared}: the day cannot be left out for it"
        )


def _read_manifest(
    registered: Callable[[Path], dict[date, DayRecord]], left: dict[date, int], raw_dir: Path
) -> dict[date, DayRecord]:
    days = registered(raw_dir)
    for day, size in listed_trial_sizes().items():
        rec = days.get(day)
        if rec is None or rec.status != "fetched":
            continue
        _held_to_the_record(phase1_run._day_file(Path(raw_dir), day), rec, day, size)
        days[day] = DayRecord(day, "failed", None, None, HEADER_TRIAL_SIZE, rec.size)
        left[day] = size
    return days


def _missing_why(
    registered: Callable[..., tuple[str, str, bool]],
    day: date,
    rec: DayRecord | None,
    record: DaysNotHeld,
) -> tuple[str, str, bool]:
    if rec is None or rec.reason != HEADER_TRIAL_SIZE:
        return registered(day, rec, record)
    row = record.days[day]
    why = (
        f"the server's file, of {rec.body_bytes} bytes, is not read: {row.evidence}; §4.1's record "
        f"lists it as {row.outcome} (seen {row.seen})"
    )
    return "failed", why, True


def _source_files(
    registered: Callable[[Path, date, date], list[tuple[date, Path]]],
    fetched: Callable[[Path], dict[date, DayRecord]],
    left: dict[date, int],
    raw_dir: Path,
    first_day: date,
    last_day: date,
) -> list[tuple[date, Path]]:
    listed = listed_trial_sizes()
    kept = []
    for day, path in registered(raw_dir, first_day, last_day):
        if day not in listed:
            kept.append((day, path))
            continue
        _held_to_the_record(path, fetched(raw_dir).get(day), day, listed[day])
        left[day] = listed[day]
    return kept


@contextlib.contextmanager
def listed_days_left_out() -> Iterator[dict[date, int]]:
    """Let the registered steps inside the block leave out the days listed for this fault.

    Yields the days left out so far, each with the trial size its file declares.
    """
    left: dict[date, int] = {}
    manifest = partial(_read_manifest, phase1_run.read_manifest, left)
    why = partial(_missing_why, phase1_run._missing_why)
    sources = partial(
        _source_files, pseudorandom_clone._source_files, phase1_run.read_manifest, left
    )
    with (
        bound(phase1_run, "read_manifest", manifest),
        bound(era_freeze, "read_manifest", manifest),
        bound(phase1_run, "_missing_why", why),
        bound(pseudorandom_clone, "_source_files", sources),
    ):
        yield left


def said(left: dict[date, int]) -> str:
    """Return a log line naming the days a step left out."""
    days = ", ".join(f"{day} ({size})" for day, size in sorted(left.items())) or "none"
    return f"days left out for the trial size their header declares (§4.1): {days}"
