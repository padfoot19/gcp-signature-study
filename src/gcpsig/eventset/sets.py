"""§4.3's sample splits, read by a window: which sets' days it reads.

The rule a window's set is read by, shared by §4.3's event-set rule (:mod:`gcpsig.eventset.plan`;
amendment 2026-11-14) and Test D's admission of a perturbed window (§6.4). It lived in Test D as a
private helper until the event plan needed the same reading.

References
----------
- ``docs/pre_registration.md`` §4.3 (the splits and "An event's set"), §6.4 (admission).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Final

from gcpsig.config import MAIN_SET, REPLICATION_SET, TUNING_SET

#: The three §4.3 sets by name, each as its first and last UTC date.
SPLIT_SETS: Final[tuple[tuple[str, tuple[date, date]], ...]] = (
    ("tuning", TUNING_SET),
    ("main", MAIN_SET),
    ("replication", REPLICATION_SET),
)

#: The name :func:`sets_read` gives a day in no set.
OUTSIDE: Final[str] = "outside"


def sets_read(t_start: datetime, duration_seconds: int) -> frozenset[str]:
    """Name the §4.3 sets whose days a window reads, by UTC date; :data:`OUTSIDE` for a day in none.

    Parameters
    ----------
    t_start
        The window's first second, timezone-aware.
    duration_seconds
        Its length; it reads ``t_start`` to ``t_start + duration_seconds - 1`` seconds.
    """
    first = t_start.astimezone(timezone.utc).date()
    last = (t_start + timedelta(seconds=duration_seconds - 1)).astimezone(timezone.utc).date()
    read = {name for name, (lo, hi) in SPLIT_SETS if first <= hi and last >= lo}
    if first < TUNING_SET[0] or last > REPLICATION_SET[1]:
        read.add(OUTSIDE)
    return frozenset(read)
