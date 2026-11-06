"""Transcribe GCP's published error list into the specs ``clean_archive`` reads (§4.2).

§4.2 excludes "trials flagged as 'rotten egg'". ``gcpdata.html`` gives no rule that could be
computed ("There are cases where excluding data is a judgment call"), and ``errors.html`` says
none was built ("We have discussed implementing some filtering to remove bad data according to
objective criteria, but this has not been done"). What GCP does publish is a list: the "Official
Error List" linked from ``errors.html``, served at ``global-mind.org/rotteneggs/``, which that page
calls "the best source to use for excluding bad data", one that "must be used for formal analyses".

``configs/rotten_eggs_source.txt`` holds its bytes as fetched on 2026-11-05, pinned by
:data:`SOURCE_SHA256`. Two specs are generated from it, and neither is edited by hand:

- ``configs/rotten_eggs.json``, the headline exclusion: the list and nothing else.
- ``configs/rotten_eggs_prose_arm.json``, the §8 sensitivity arm: the list plus
  :data:`PROSE_ADDITIONS`, the exclusions the page's visible prose instructs or recommends beyond
  it.

Reading rules
-------------
The list is 76 rows of ``47,<start>,<end>,<egg>``, and five of them do not parse as written. Each
reading below is one rule rather than a per-row decision. Anything else raises, because a list
that changes shape should stop the build and not be repaired quietly.

1. **Ends are inclusive to the second.** The list writes whole days as ``00:00:00`` to
   ``23:59:59``, and :class:`~gcpsig.acquisition.clean.RottenEggPeriod` is half-open, so one second
   is added to every end. Egg 1005's row ending ``2002-11-03 21:25:00`` therefore also masks that
   one second, though the page says good data begins at 21:25. The uniform rule costs one good
   second, and is kept so as not to carry a per-row exception.
2. **A day past its month's end reads as that month's last day.** This covers egg 2222
   (``2001-06-31``), where the page's "return to the reliable list as of July 1, 2001" confirms the
   reading, and egg 1092 (``2008-04-55``), where it also covers the other plausible reading, a typo
   for the row's own start day.
3. **``current--* 23:59:59`` runs to the archive's close.** This covers eggs 224, 1251 and 2006, the
   list's own note on each being "use only with empirical". §5.1 normalises by the theoretical
   variance, so for this project they are excluded outright.

Starts are not repaired, since no row needs it.

Prose not taken into the arm
----------------------------
- Egg 1005: "analyst may drop this egg on Nov 3" permits, and does not instruct.
- Eggs 118 and 227: the prose is *narrower* than the list. The headline keeps the list, and the arm
  is a union.
- The commented-out HTML, which mentions egg 2002 in November 2000: the author withdrew it from the
  page, so it is not published.

References
----------
- ``docs/pre_registration.md`` §4.2 and §8 (amendment 2026-11-05).
- ``docs/phase1_diagnostics.md`` 2026-11-05 (the snapshot, its digests, and the five rows).
- https://global-mind.org/errors.html, https://global-mind.org/rotteneggs/.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Final

from gcpsig.acquisition._gcp_format import ARCHIVE_START
from gcpsig.acquisition.clean import DEFAULT_ROTTEN_EGG_SPEC, RottenEggPeriod

#: The verbatim snapshot of ``global-mind.org/rotteneggs/``.
SOURCE_PATH: Final[Path] = DEFAULT_ROTTEN_EGG_SPEC.parent / "rotten_eggs_source.txt"

#: The §8 sensitivity arm's spec.
PROSE_ARM_SPEC_PATH: Final[Path] = DEFAULT_ROTTEN_EGG_SPEC.parent / "rotten_eggs_prose_arm.json"

#: sha256 of the snapshot's bytes, as fetched on 2026-11-05.
SOURCE_SHA256: Final[str] = "d02c214d90dfec5a11a9dd27f76d6a867d6e4b79eef28f6f849d41a462e1cfb4"

#: Exclusive end of an open-ended exclusion. The archive closed on 2026-04-03
#: (``docs/freeze_provenance.md`` §2), and this is the end of that day, so it covers every row that
#: can exist. Study 1's span stops at 2015-12-31; Study 2 reads the same cleaned archive to the
#: close.
ARCHIVE_CLOSE: Final[datetime] = datetime(2026, 4, 4, tzinfo=timezone.utc)

#: The list's spelling of an open end, on the three rows that carry one. Any other spelling raises.
_CURRENT_END: Final[str] = "current--* 23:59:59"

#: A data row. 47 is the only record type the list holds, and another one raises.
_ROW: Final[re.Pattern[str]] = re.compile(r"47,([^,]+),([^,]+),(\d+)")

#: The list's timestamp, matched by shape alone, because ``strptime`` would refuse the two days past
#: their month's end that rule 2 reads.
_STAMP: Final[re.Pattern[str]] = re.compile(r"(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})")


@dataclass(frozen=True)
class ProseAddition:
    """An exclusion the visible prose of ``errors.html`` states beyond the list.

    Attributes
    ----------
    egg_id
        The egg it names.
    first_day
        First UTC day excluded, whole.
    last_day
        Last UTC day excluded, whole. ``None`` when the prose gives no end, which runs to
        :data:`ARCHIVE_CLOSE`: mechanical, so that no end is chosen egg by egg.
    quote
        The prose it comes from, verbatim up to whitespace. A network-marked test checks it against
        the live page.
    """

    egg_id: int
    first_day: date
    last_day: date | None
    quote: str

    def period(self) -> RottenEggPeriod:
        """Return the half-open period this addition excludes."""
        end = (
            ARCHIVE_CLOSE
            if self.last_day is None
            else datetime.combine(self.last_day + timedelta(days=1), time(), timezone.utc)
        )
        return RottenEggPeriod(
            egg_id=self.egg_id,
            start_utc=datetime.combine(self.first_day, time(), timezone.utc),
            end_utc=end,
            reason=f'errors.html prose: "{self.quote}"',
        )


#: What the §8 sensitivity arm adds to the list. The last four are the page's out-of-range events
#: (a run of 1s, then 184 and 0, then no data). They take the whole UTC day because that is what
#: the page does with such a trial everywhere it gives an instruction ("Exclude the whole day").
PROSE_ADDITIONS: Final[tuple[ProseAddition, ...]] = (
    ProseAddition(223, ARCHIVE_START, None, "All data recorded from egg 223 must be discarded."),
    ProseAddition(
        1000,
        date(2002, 2, 27),
        None,
        "uncertain data after restart on February 27 2002, continuing to date",
    ),
    ProseAddition(
        2235,
        date(2003, 6, 23),
        None,
        "For rigorous analyses, egg 2235 should be excluded for all days beginning 2003-06-23.",
    ),
    ProseAddition(
        2236, date(2003, 11, 9), None, "Exclude 2236 from that date until further notice."
    ),
    ProseAddition(111, date(2000, 6, 22), date(2000, 6, 22), "Jun 22, 2000 21:43:16 egg id# 111"),
    ProseAddition(115, date(2000, 12, 9), date(2000, 12, 9), "Dec 09, 2000 13:57:48 egg id# 115"),
    ProseAddition(118, date(2001, 2, 27), date(2001, 2, 27), "Feb 27, 2001 01:33:04 egg id# 118"),
    ProseAddition(106, date(2001, 3, 16), date(2001, 3, 16), "Mar 16, 2001 21:43:16 egg id# 106"),
)


def _parse_start(text: str) -> datetime:
    """Read a row's start, strictly: no row needs a repair here."""
    match = _STAMP.fullmatch(text)
    if match is None:
        raise ValueError(f"start {text!r} is not YYYY-MM-DD HH:MM:SS")
    year, month, day, hour, minute, second = (int(g) for g in match.groups())
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


def _parse_end(text: str) -> tuple[datetime, str]:
    """Read a row's end under the module's rules 1-3, as an exclusive end and any rule applied."""
    if text == _CURRENT_END:
        return ARCHIVE_CLOSE, "open-ended 'current' read to the archive's close"
    match = _STAMP.fullmatch(text)
    if match is None:
        raise ValueError(f"end {text!r} is neither YYYY-MM-DD HH:MM:SS nor {_CURRENT_END!r}")
    year, month, day, hour, minute, second = (int(g) for g in match.groups())
    if not 1 <= month <= 12:
        raise ValueError(f"end {text!r} has no month {month}")
    last_day = calendar.monthrange(year, month)[1]
    note = ""
    if day > last_day:
        note = f"day {day} is past the month's end, read as day {last_day}"
        day = last_day
    inclusive = datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
    return inclusive + timedelta(seconds=1), note


def parse_error_list(text: str) -> tuple[RottenEggPeriod, ...]:
    """Parse the list's text into half-open periods, under the module's reading rules.

    Parameters
    ----------
    text
        The list. Blank lines and ``;`` comments are skipped, including its two commented-out
        "For debugging only" rows.

    Returns
    -------
    tuple of RottenEggPeriod
        One per data row, in the list's order. Each ``reason`` carries the row verbatim, and the
        rule applied if it needed one.

    Raises
    ------
    ValueError
        For a row of any other shape, a start or end the rules do not read, or a row whose end does
        not follow its start.
    """
    periods: list[RottenEggPeriod] = []
    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        match = _ROW.fullmatch(line)
        if match is None:
            raise ValueError(f"line {number}: {line!r} is not a 47,<start>,<end>,<egg> row")
        start = _parse_start(match[1])
        end, note = _parse_end(match[2])
        if end <= start:
            raise ValueError(f"line {number}: {line!r} ends before it starts")
        reason = f"rotteneggs row: {line}" + (f"; {note}" if note else "")
        periods.append(
            RottenEggPeriod(egg_id=int(match[3]), start_utc=start, end_utc=end, reason=reason)
        )
    return tuple(periods)


def read_source(path: Path = SOURCE_PATH) -> str:
    """Return the snapshot's text, refusing bytes other than the pinned ones.

    Raises
    ------
    ValueError
        If the file's sha256 is not :data:`SOURCE_SHA256`. An updated list is a protocol change: it
        is fetched, reviewed and re-pinned by amendment, not picked up.
    """
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f"{path}: sha256 {digest} is not the pinned {SOURCE_SHA256}")
    return raw.decode("ascii")


def _spec_text(periods: tuple[RottenEggPeriod, ...]) -> str:
    """Render periods in the JSON form ``clean._load_rotten_egg_spec`` reads."""
    rows = [
        {
            "egg_id": period.egg_id,
            "start_utc": period.start_utc.replace(tzinfo=None).isoformat(),
            "end_utc": period.end_utc.replace(tzinfo=None).isoformat(),
            "reason": period.reason,
        }
        for period in periods
    ]
    return json.dumps(rows, indent=2) + "\n"


def headline_spec_text() -> str:
    """Return the text of ``configs/rotten_eggs.json``: the list and nothing else."""
    return _spec_text(parse_error_list(read_source()))


def prose_arm_spec_text() -> str:
    """Return the text of ``configs/rotten_eggs_prose_arm.json``: the list and the prose's additions."""
    additions = tuple(addition.period() for addition in PROSE_ADDITIONS)
    return _spec_text(parse_error_list(read_source()) + additions)


def write_specs(
    headline: Path = DEFAULT_ROTTEN_EGG_SPEC, prose_arm: Path = PROSE_ARM_SPEC_PATH
) -> None:
    """Write both specs from the snapshot; how the committed files were generated."""
    headline.write_text(headline_spec_text())
    prose_arm.write_text(prose_arm_spec_text())
