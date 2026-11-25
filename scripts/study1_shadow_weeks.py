r"""The period rule's shadow weeks on the registered calendar: how many each event admits.

**Why.** Amendment 2026-11-25 adopted a second window rule for Test A, §5.3's registered periods
read against five shadow schedules, each the event's schedule of 900-s tiles moved by a whole
number of weeks within six either side. In the measurements every shadow was drawn whole as the
binomial null. The amendment left open which five weeks an event uses on the archive and what
admits one. This counts, from the calendar and the list of days the archive holds, and from no
trial value, how many weeks each event admits under the rule the owner then chose
(2026-11-25): a week is admissible if every tile of the moved schedule lies in the main set, off
every parsed event's registered window (§4.5's rule for baselines), and on days the archive holds;
an event's shadows are its five admissible weeks nearest it, the earlier first at equal distance.

It also reads two variants, so the choice is recorded against them: a fixed five
(−1, +1, −2, +2, −3), and weeks within three either side only.

**Test D's perturbations** (``--perturbations``, recorded 2026-11-25, third entry). Under each of
§6.4's twelve perturbations every tile of a block moves the same way: a start shift moves it, a
duration change rescales it about its centre by §6.4's whole-second rule. For each, it counts the
block positions that would leave the contrast under three candidate admission rules: a moved tile
must lie in the main set and on held days (A); and no moved shadow tile may overlap registered
time (B); and no moved event tile may overlap another event's registered time (C).

**What it reads.** The pinned main-set calendar (``load_main_set_calendar``: 465 accepted events,
and the three it rejected, whose windows are registered time too) and :data:`MISSING_DAYS`, the
main set's days the archive does not hold (``docs/phase1_diagnostics.md`` 2026-11-07: 27 days with
no file, and 2014-01-01, served at 46 bytes). No archive file is opened.

Usage::

    python scripts/study1_shadow_weeks.py --calendar calendar_465_events.json [--out counts.json]

References
----------
- ``docs/pre_registration.md`` §4.3, §4.5, §5.3.
- ``docs/amendments.md`` 2026-11-25 and its second and third entries.
- ``docs/phase3_diagnostics.md`` 2026-11-25 (second entry), the record of this count, and its
  third entry, the record of the perturbation count.
- ``scripts/study1_period_rule.py`` (the tiles, whose counts this reproduces).
"""

from __future__ import annotations

import argparse
import bisect
import json
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Final

from gcpsig.controls.phase4_control_run import load_calendar, load_main_set_calendar
from gcpsig.supervised import test_d

#: A tile's length, seconds.
TILE: Final[int] = 900
#: One week, seconds.
WEEK: Final[int] = 7 * 86_400
#: The weeks a shadow may sit at, either side of its event.
REACH: Final[int] = 6
#: The shadows an event takes.
SHADOWS: Final[int] = 5
#: The main set's span (§4.3), as UTC epoch seconds, end exclusive.
MAIN_START: Final[int] = int(datetime(2000, 1, 1, tzinfo=UTC).timestamp())
MAIN_END: Final[int] = int(datetime(2016, 1, 1, tzinfo=UTC).timestamp())


def _days(first: str, last: str) -> frozenset[date]:
    d, end = date.fromisoformat(first), date.fromisoformat(last)
    out = set()
    while d <= end:
        out.add(d)
        d += timedelta(days=1)
    return frozenset(out)


#: The main set's days the archive does not hold (``docs/phase1_diagnostics.md`` 2026-11-07).
MISSING_DAYS: Final[frozenset[date]] = frozenset().union(
    _days("2005-09-28", "2005-09-28"),
    _days("2008-07-19", "2008-07-19"),
    _days("2008-12-29", "2008-12-29"),
    _days("2010-05-01", "2010-05-01"),
    _days("2011-08-20", "2011-08-23"),
    _days("2012-08-12", "2012-08-12"),
    _days("2014-01-01", "2014-01-01"),
    _days("2015-12-14", "2015-12-31"),
)

Interval = tuple[int, int]


def tiles(windows: Sequence[Interval]) -> list[Interval]:
    """Return an event's tiles: each window of L s holds max(1, ⌊L/900⌋), centred (§5.3).

    The block of n tiles starts ⌊L/2⌋ − ⌊900n/2⌋ seconds after its window, so a window shorter
    than a tile has one, which reaches past it on both sides.
    """
    out: list[Interval] = []
    for start, end in windows:
        length = end - start
        n = max(1, length // TILE)
        first = start + length // 2 - (TILE * n) // 2
        out.extend((first + TILE * i, first + TILE * (i + 1)) for i in range(n))
    return out


def candidate_weeks(reach: int = REACH) -> list[int]:
    """Return the week offsets within ``reach`` either side, nearest first, the earlier first."""
    return [k for d in range(1, reach + 1) for k in (-d, d)]


class Calendar:
    """Registered time and the archive's held days, for asking whether a moved tile is admitted."""

    def __init__(self, registered: Sequence[Interval], missing: frozenset[date] = MISSING_DAYS):
        self._windows = sorted(registered)
        self._starts = [s for s, _ in self._windows]
        self._longest = max((e - s for s, e in self._windows), default=0)
        self._missing = missing

    def registered(self, start: int, end: int) -> bool:
        """Whether [start, end) overlaps any registered window."""
        i = bisect.bisect_left(self._starts, end)
        lo = bisect.bisect_left(self._starts, start - self._longest)
        return any(self._windows[j][1] > start for j in range(lo, i))

    def held(self, start: int, end: int) -> bool:
        """Whether every day [start, end) touches is one the archive holds."""
        d = datetime.fromtimestamp(start, UTC).date()
        last = datetime.fromtimestamp(end - 1, UTC).date()
        while d <= last:
            if d in self._missing:
                return False
            d += timedelta(days=1)
        return True

    def registered_except(self, tile: Interval, own: Sequence[Interval]) -> bool:
        """Whether a tile overlaps a registered window that is not one of ``own``."""
        start, end = tile
        i = bisect.bisect_left(self._starts, end)
        lo = bisect.bisect_left(self._starts, start - self._longest)
        mine = set(own)
        return any(
            self._windows[j][1] > start and self._windows[j] not in mine for j in range(lo, i)
        )

    def admits(self, tile: Interval) -> bool:
        """Return whether a tile is admitted: in the main set, off registered time, on held days."""
        start, end = tile
        return (
            MAIN_START <= start
            and end <= MAIN_END
            and not self.registered(start, end)
            and self.held(start, end)
        )


def admissible_weeks(
    schedule: Sequence[Interval],
    admits: Callable[[Interval], bool],
    weeks: Sequence[int],
) -> list[int]:
    """Return the weeks, in the order given, at which every tile of the moved schedule is admitted."""
    return [k for k in weeks if all(admits((s + k * WEEK, e + k * WEEK)) for s, e in schedule)]


def shadow_weeks(
    schedule: Sequence[Interval], cal: Calendar, n: int = SHADOWS
) -> tuple[int, ...] | None:
    """Return an event's ``n`` nearest admissible weeks, or ``None`` if it has fewer (§5.3)."""
    weeks = admissible_weeks(schedule, cal.admits, candidate_weeks())
    return tuple(weeks[:n]) if len(weeks) >= n else None


def moved(tile: Interval, kind: str, magnitude: float) -> Interval:
    """Return a tile under one of §6.4's perturbations, as ``Window`` moves a window.

    A start shift adds its seconds to both ends. A duration change of scale f makes the tile
    round(900 f) seconds long, starting ⌊900/2⌋ − ⌊new/2⌋ seconds after it did.
    """
    start, end = tile
    if kind == "start_offset":
        return (start + int(magnitude), end + int(magnitude))
    length = end - start
    new = round(length * magnitude)
    first = start + length // 2 - new // 2
    return (first, first + new)


def perturbation_losses(
    schedules: dict[int, list[Interval]],
    shadows: dict[int, tuple[int, ...]],
    cal: Calendar,
    own: dict[int, list[Interval]],
) -> dict[str, dict[str, int]]:
    """Return, for each of §6.4's perturbations, the positions each candidate rule would drop.

    A position is one tile of an event with shadows and the same tile of each of its shadows.
    """
    out: dict[str, dict[str, int]] = {}
    for label, (kind, magnitude) in test_d._PERTURBATIONS.items():
        lost = {"A": 0, "B": 0, "C": 0}
        events_emptied = {"A": 0, "B": 0, "C": 0}
        for e, weeks in shadows.items():
            kept = {"A": 0, "B": 0, "C": 0}
            mine = sorted(own[e])
            for tile in schedules[e]:
                ev = moved(tile, kind, magnitude)
                sh = [
                    moved((tile[0] + k * WEEK, tile[1] + k * WEEK), kind, magnitude) for k in weeks
                ]
                a = all(MAIN_START <= t[0] and t[1] <= MAIN_END and cal.held(*t) for t in (ev, *sh))
                b = a and not any(cal.registered(*t) for t in sh)
                c = b and not cal.registered_except(ev, mine)
                for rule, ok in (("A", a), ("B", b), ("C", c)):
                    kept[rule] += ok
                    lost[rule] += not ok
            for rule in kept:
                events_emptied[rule] += kept[rule] == 0
        out[label] = {
            **{f"positions_lost_{r}": n for r, n in lost.items()},
            **{f"events_emptied_{r}": n for r, n in events_emptied.items()},
        }
    return out


def count(path: Path, *, perturbations: bool = False) -> dict[str, object]:
    """Return, for the calendar, how many events each rule leaves with five shadows."""
    accepted = load_main_set_calendar(path)
    _, rejected = load_calendar(path)

    def seconds(t: datetime) -> int:
        return int(t.timestamp())

    by_event: dict[int, list[Interval]] = {}
    for w in accepted:
        by_event.setdefault(int(w.event_id), []).append((seconds(w.start), seconds(w.end)))
    registered = [(seconds(w.start), seconds(w.end)) for w in (*accepted, *rejected)]
    cal = Calendar(registered)
    schedules = {e: tiles(sorted(ws)) for e, ws in sorted(by_event.items())}

    rules: dict[str, Callable[[int, list[Interval]], int]] = {
        "nearest five within six weeks (adopted)": lambda e, sch: len(
            admissible_weeks(sch, cal.admits, candidate_weeks())
        ),
        "a fixed five: -1, +1, -2, +2, -3": lambda e, sch: (
            SHADOWS * (len(admissible_weeks(sch, cal.admits, [-1, 1, -2, 2, -3])) == SHADOWS)
        ),
        "within three weeks only": lambda e, sch: len(
            admissible_weeks(sch, cal.admits, candidate_weeks(3))
        ),
    }
    total_tiles = sum(len(s) for s in schedules.values())
    out: dict[str, object] = {
        "events": len(schedules),
        "tiles": total_tiles,
        "missing_days": len(MISSING_DAYS),
    }
    for name, rule in rules.items():
        got = {e: rule(e, sch) for e, sch in schedules.items()}
        short = sorted(e for e, k in got.items() if k < SHADOWS)
        out[name] = {
            "with_five": len(schedules) - len(short),
            "short": short,
            "short_tiles": sum(len(schedules[e]) for e in short),
            "admissible_weeks": dict(sorted(Counter(min(k, 12) for k in got.values()).items())),
        }
    if perturbations:
        chosen = {e: shadow_weeks(sch, cal) for e, sch in schedules.items()}
        with_shadows = {e: w for e, w in chosen.items() if w is not None}
        out["positions"] = sum(len(schedules[e]) for e in with_shadows)
        out["test_d"] = perturbation_losses(schedules, with_shadows, cal, by_event)
    return out


def main() -> int:
    """Print the counts, and write them if asked."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--calendar", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--perturbations", action="store_true", help="count Test D's losses too")
    args = parser.parse_args()
    result = count(args.calendar, perturbations=args.perturbations)
    text = json.dumps(result, indent=1, sort_keys=False)
    print(text)
    if args.out is not None:
        args.out.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
