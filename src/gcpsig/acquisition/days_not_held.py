"""§4.1's record of the days the cleaned archive does not hold, read from its one data file.

§4.1 (amendment 2026-12-08, first entry): "The days the cleaned archive does not hold are listed in
one data file outside the code, ``docs/archive_days_not_held.csv``, each with what the server did
and the date it was seen. It starts with the 31 days of the span the server did not serve on
2026-11-07 and 2014-01-01, served that day at 46 bytes (``docs/phase1_diagnostics.md``
2026-11-07). The fetch's completeness report and the cleaning's record cite the file by its
SHA-256. A day absent or failed that the file does not list stops Phase 1 for that span. It is
asked for again, and if it stays absent or unreadable it is added to the file by an amendment
recording the requests and the server's answers, before the span is cleaned; it is never added by a
change to the code."

Until that amendment the record was two constants in ``src/``, ``phase1_run.KNOWN_ABSENT_DAYS`` and
``KNOWN_UNDERSIZED_DAYS``, which the Lock-in clause holds to R, so a day lost from the server after
registration would have stopped Phase 1 with no route but a new registration (round 11, Opus K3).
This module reads the file and holds no day of its own. It is read where §4.1 and §11 read the
record: the Phase-1 fetch's completeness report and the cleaning's record
(:func:`gcpsig.acquisition.phase1_run.completeness_report`), and §11's check 2, whose second
reason to leave an event out is "a day not held"
(:func:`gcpsig.acquisition.reproduction.check_pipeline_against_published`).

**The file's form.** Four columns, ``day,outcome,seen,evidence``, one row a day (the amendment's
"In the same commit"): ``day`` and ``seen`` ISO dates, ``outcome`` ``absent`` (the server answered
404) or ``unreadable`` (it served a file that does not read to its end), and ``evidence`` what the
server did, in words (``HTTP 404``, ``46 bytes``). The evidence is read for one thing only: where it
gives the size of the body served, as ``<N> bytes``, a failure of that day passes the cleaning only
as a body of that size refused for its content, as the 2014-01-01 rule did before this file
(review round 11, F-S-D = F-I1). Any other wording is kept and read for nothing, so an amendment
can record what it found in its own words without a change to this reader. A file of another form
is refused, never read in part.

References
----------
- ``docs/pre_registration.md`` §4.1 ("Each request has one of three outcomes"), §11 check 2 (ii).
- ``docs/amendments.md`` 2026-12-08 (first entry), and its third entry (the days enter check 2).
- ``docs/phase1_diagnostics.md`` 2026-11-07: the 31 absent days and the 46-byte file.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Final

#: The record, where §4.1 puts it: outside ``src/`` and ``configs/``, changed only by amendment.
DAYS_NOT_HELD_PATH: Final[Path] = (
    Path(__file__).resolve().parents[3] / "docs" / "archive_days_not_held.csv"
)
#: The record's path as §4.1 names it, relative to the repository, which the records carry.
DAYS_NOT_HELD_REL: Final[str] = "docs/archive_days_not_held.csv"
#: The file's columns, in order (amendment 2026-12-08, first entry, "In the same commit").
COLUMNS: Final[tuple[str, ...]] = ("day", "outcome", "seen", "evidence")
#: The server answered that it holds no file (HTTP 404).
ABSENT: Final[str] = "absent"
#: The server sent a file that does not read to its end.
UNREADABLE: Final[str] = "unreadable"
#: The two outcomes a listed day can have.
OUTCOMES: Final[frozenset[str]] = frozenset({ABSENT, UNREADABLE})

_BODY_SIZE = re.compile(r"(?P<n>\d+) bytes")


class DaysNotHeldError(ValueError):
    """The record of the days not held is not of its form, so no day of it is read."""


@dataclass(frozen=True)
class DayNotHeld:
    """One row of the record: a day, what the server did, when, and the evidence in words."""

    day: date
    #: :data:`ABSENT` or :data:`UNREADABLE`.
    outcome: str
    #: The date the outcome was seen.
    seen: date
    evidence: str

    @property
    def body_bytes(self) -> int | None:
        """The size of the body served, where the evidence is ``<N> bytes``; ``None`` otherwise."""
        match = _BODY_SIZE.fullmatch(self.evidence)
        return int(match.group("n")) if match else None


@dataclass(frozen=True)
class DaysNotHeld:
    """The record as read: each listed day, and the sha256 of the bytes it was read from."""

    days: Mapping[date, DayNotHeld]
    #: sha256 of the file's bytes, which the completeness report and the cleaning's record cite.
    sha256: str

    def listed(self) -> frozenset[date]:
        """Every day the record lists."""
        return frozenset(self.days)

    def citation(self) -> dict[str, object]:
        """Return the record as a report cites it: its path, its sha256 and its count of days."""
        return {"path": DAYS_NOT_HELD_REL, "sha256": self.sha256, "n_days": len(self.days)}


def parse_days_not_held(content: bytes) -> DaysNotHeld:
    """Read the record from the file's bytes.

    Raises
    ------
    DaysNotHeldError
        If the header is not :data:`COLUMNS`, a row has another number of cells, a day or a seen
        date is not an ISO date, an outcome is not one of :data:`OUTCOMES`, an evidence cell is
        empty, or a day is listed twice. The record decides which gaps the cleaning accepts, so a
        file of another form is refused whole rather than read in part.
    """
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DaysNotHeldError("the record of the days not held is not UTF-8") from exc
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or tuple(cell.strip() for cell in rows[0]) != COLUMNS:
        raise DaysNotHeldError(f"the record's header is not {','.join(COLUMNS)}")
    days: dict[date, DayNotHeld] = {}
    for number, row in enumerate(rows[1:], start=2):
        if not row:
            continue
        if len(row) != len(COLUMNS):
            raise DaysNotHeldError(f"line {number} has {len(row)} cells, not {len(COLUMNS)}")
        day_text, outcome, seen_text, evidence = (cell.strip() for cell in row)
        try:
            day, seen = date.fromisoformat(day_text), date.fromisoformat(seen_text)
        except ValueError as exc:
            raise DaysNotHeldError(f"line {number} does not give two ISO dates") from exc
        if outcome not in OUTCOMES:
            raise DaysNotHeldError(f"line {number}'s outcome {outcome!r} is not {sorted(OUTCOMES)}")
        if not evidence:
            raise DaysNotHeldError(f"line {number} records no evidence")
        if day in days:
            raise DaysNotHeldError(f"{day} is listed twice")
        days[day] = DayNotHeld(day=day, outcome=outcome, seen=seen, evidence=evidence)
    return DaysNotHeld(
        days=MappingProxyType(dict(sorted(days.items()))),
        sha256=hashlib.sha256(content).hexdigest(),
    )


def load_days_not_held(path: Path | None = None) -> DaysNotHeld:
    """Read the record from its file, :data:`DAYS_NOT_HELD_PATH` by default, at call time.

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    DaysNotHeldError
        If it is not of the record's form (:func:`parse_days_not_held`).
    """
    return parse_days_not_held(Path(DAYS_NOT_HELD_PATH if path is None else path).read_bytes())


__all__ = [
    "ABSENT",
    "COLUMNS",
    "DAYS_NOT_HELD_PATH",
    "DAYS_NOT_HELD_REL",
    "OUTCOMES",
    "UNREADABLE",
    "DayNotHeld",
    "DaysNotHeld",
    "DaysNotHeldError",
    "load_days_not_held",
    "parse_days_not_held",
]
