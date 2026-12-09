r"""§7.8-D2's roster epochs: the main set's days cut where the daily header roster changes most.

Amendment 2026-12-05 (second entry) gives the era check its epochs. Each main-set day has a roster,
the eggs its daily file's type-12 header lists less §4.2's removals
(:mod:`gcpsig.acquisition.header_roster`), or none where the day has no file. The days are cut
into E contiguous epochs, and the cut minimises the roster's total disagreement with each epoch's
best constant roster:

.. math::

   D(\text{cut}) = \sum_{\text{epochs } e} \sum_{\text{eggs } g}
                   \min\bigl(n_{e,g},\; n_e - n_{e,g}\bigr)

where :math:`n_e` is the number of the epoch's days with a file and :math:`n_{e,g}` the number of
those that list egg g. A day with no file counts nothing. The minimum is found exactly by dynamic
programming (:func:`cut_epochs`), and each epoch starts at 00:00 UTC on its first day. E is ten,
fixed by rule (:data:`ERA_EPOCH_COUNT`), and read from ``configs/registered.yaml``: §7.8-D2, "E is
ten, fixed by rule: the finest cut of the grid {1, …, 10} that §9.5 searched. It is written to
``configs/registered.yaml`` at K." (amendment 2026-12-08, seventh entry; until then E was set by
§9.5's calibration, which that entry retires).

**The tie rule** (:data:`TIE_RULE`). The amendment says "a tie goes to the earliest cut". With one
cut that is unambiguous. With several, two optimal cut vectors can each be earlier in one place
(say days 5 and 60 against days 10 and 50), and the words do not say which wins. This module reads
the rule as the lexicographically earliest vector: the first cut as early as any optimum allows,
then the second as early as the first allows, and so on. The other reading, the last cut first, is
refused, and the record says whether the optimum was unique (:attr:`EpochCut.optimum_unique`),
so a tie is visible however it was broken. OPEN for the owner, raised with this build.

**A window's epoch** (:data:`WINDOW_EPOCH_RULE`). An epoch is a run of whole UTC days, so a window
crossing midnight into an epoch's first day reads two epochs. A window is placed in the epoch
holding its first second, which is how a T-window, a pseudo-event and a baseline are each given
an epoch. The alternative, holding a window that straddles a boundary out (as §4.3 holds out an
event whose centred window reads two sets), is refused. OPEN for the owner, raised with this
build.

References
----------
- ``docs/pre_registration.md`` §7.8-D2 and §9.5, as amended 2026-12-05 (second entry) and
  2026-12-08 (seventh entry: E = 10 by rule, §9.5 retired).
- ``docs/phase6_diagnostics.md`` 2026-12-05 (second entry): a boundary at every up/down instant.
- Bellman, R. (1957), *Dynamic Programming*, Princeton University Press: the optimal-partition
  recursion.
"""

from __future__ import annotations

import bisect
import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Final

import numpy as np
import numpy.typing as npt

#: The grid for E, the number of roster epochs before the merge rule, that §9.5 searched
#: (amendment 2026-12-05, second entry). ``configs/registered.yaml``'s ``era_check.epoch_count``
#: is one of them.
ERA_EPOCH_COUNTS: Final[tuple[int, ...]] = tuple(range(1, 11))

#: §7.8-D2's E, fixed by rule (amendment 2026-12-08, seventh entry): the top of the grid §9.5
#: searched, which K writes as ``era_check.epoch_count``.
ERA_EPOCH_COUNT: Final[int] = ERA_EPOCH_COUNTS[-1]

#: The tie rule this build reads (see the module docstring). Any other value is refused.
TIE_RULE: Final[str] = "lexicographic"

#: How a window is given an epoch: the epoch holding its first second. Any other value is refused.
WINDOW_EPOCH_RULE: Final[str] = "first_second"

#: The separator of a merged epoch's label (:class:`gcpsig.controls.runners.era_check.MergedEpoch`
#: joins its members' labels with it).
MERGED_SEPARATOR: Final[str] = "+"

_DAY: Final[timedelta] = timedelta(days=1)
#: A sum no cut can reach: the DP's "no partition here".
_UNREACHABLE: Final[int] = np.iinfo(np.int64).max // 4

DayRoster = frozenset[int] | None


def epoch_labels(n_epochs: int) -> tuple[str, ...]:
    """Return the labels of ``n_epochs`` roster epochs: ``e00``, ``e01``, ... in order."""
    if n_epochs < 1:
        raise ValueError(f"there must be at least one epoch; got {n_epochs}")
    width = max(2, len(str(n_epochs - 1)))
    return tuple(f"e{k:0{width}d}" for k in range(n_epochs))


def disagreement(rosters: Sequence[DayRoster], starts: Sequence[int]) -> int:
    """Return the cut's total disagreement, by the amendment's definition, epoch by epoch.

    ``starts`` are the epochs' first days as indices into ``rosters``, the first 0 and ascending.
    Written from the definition, not the DP's prefix sums, so it is the DP's independent check.

    Raises
    ------
    ValueError
        If ``starts`` does not begin at 0, is not strictly ascending, or reaches past the days.
    """
    days = len(rosters)
    if not starts or starts[0] != 0:
        raise ValueError(f"the first epoch starts on the first day; got starts {list(starts)}")
    if any(b <= a for a, b in itertools.pairwise(starts)) or starts[-1] >= days:
        raise ValueError(f"starts must ascend strictly inside {days} days; got {list(starts)}")
    total = 0
    for lo, hi in zip(starts, [*starts[1:], days], strict=True):
        held = [r for r in rosters[lo:hi] if r is not None]
        eggs = set().union(*held) if held else set()
        for egg in eggs:
            listing = sum(1 for r in held if egg in r)
            total += min(listing, len(held) - listing)
    return total


@dataclass(frozen=True)
class EpochCut:
    """The main set's days cut into E epochs at least disagreement."""

    first_day: date
    last_day: date
    #: Each epoch's first day, ascending; the first is :attr:`first_day`.
    starts: tuple[date, ...]
    #: The minimised total disagreement.
    disagreement: int
    #: Whether exactly one cut reaches the minimum. Where it is not, :attr:`tie_rule` chose.
    optimum_unique: bool
    tie_rule: str
    #: Days with a file, of the span's.
    days_with_file: int

    @property
    def n_epochs(self) -> int:
        """E, the number of epochs."""
        return len(self.starts)


class _Disagreement:
    """Prefix sums from which the disagreement of any run of days is read in one vector pass."""

    def __init__(self, rosters: Sequence[DayRoster]) -> None:
        held = [r for r in rosters if r is not None]
        eggs = sorted(set().union(*held)) if held else []
        column = {egg: k for k, egg in enumerate(eggs)}
        listed = np.zeros((len(rosters), len(eggs)), dtype=np.int32)
        with_file = np.zeros(len(rosters), dtype=np.int32)
        for d, roster in enumerate(rosters):
            if roster is None:
                continue
            with_file[d] = 1
            for egg in roster:
                listed[d, column[egg]] = 1
        self.days = len(rosters)
        self.listing: npt.NDArray[np.int32] = np.zeros((self.days + 1, len(eggs)), dtype=np.int32)
        self.listing[1:] = np.cumsum(listed, axis=0, dtype=np.int32)
        self.files: npt.NDArray[np.int32] = np.zeros(self.days + 1, dtype=np.int32)
        self.files[1:] = np.cumsum(with_file, dtype=np.int32)

    def from_day(self, i: int) -> npt.NDArray[np.int64]:
        """Return the disagreement of days ``[i, j)`` for every ``j`` from ``i + 1`` to the end.

        Element ``t`` is the run ``[i, i + 1 + t)``.
        """
        listing = self.listing[i + 1 :] - self.listing[i]
        files = (self.files[i + 1 :] - self.files[i])[:, None]
        run: npt.NDArray[np.int64] = np.minimum(listing, files - listing).sum(
            axis=1, dtype=np.int64
        )
        return run


def cut_epochs(
    rosters: Sequence[DayRoster],
    *,
    first_day: date,
    n_epochs: int,
    tie_rule: str = TIE_RULE,
) -> EpochCut:
    """Cut consecutive days into ``n_epochs`` contiguous epochs at least disagreement, exactly.

    Parameters
    ----------
    rosters
        One entry a day from ``first_day`` on, in order: the day's roster, or ``None`` for a day
        with no file, which counts nothing.
    first_day
        The first day's date.
    n_epochs
        E, at least 1 and at most the number of days.
    tie_rule
        :data:`TIE_RULE`; any other reading is refused (the module docstring).

    Returns
    -------
    EpochCut
        The epochs' first days, the minimum, and whether the optimum is unique.

    Raises
    ------
    ValueError
        If there are no days, ``n_epochs`` is below 1 or above the days, or ``tie_rule`` is not
        :data:`TIE_RULE`.

    Notes
    -----
    A suffix recursion over the days: ``S[k][i]``, the least disagreement of days ``[i, D)`` cut
    into ``k`` epochs, is ``min_j (d(i, j) + S[k-1][j])`` with ``S[0][D] = 0``. The cut is then read
    forwards, each cut the earliest ``j`` that still reaches the minimum, which is the
    lexicographically earliest optimal cut. Disagreements are integers, so the minimum and its ties
    are exact. The number of optimal cuts is carried beside it, capped at 2.

    References
    ----------
    - ``docs/pre_registration.md`` §7.8-D2 (amendment 2026-12-05, second entry).
    - Bellman (1957): the recursion.
    """
    if tie_rule != TIE_RULE:
        raise ValueError(
            f"tie rule {tie_rule!r} is not this build's; it reads {TIE_RULE!r}, and the other "
            "reading of 'a tie goes to the earliest cut' is the owner's to choose"
        )
    days = len(rosters)
    if days == 0:
        raise ValueError("there are no days to cut")
    if isinstance(n_epochs, bool) or not 1 <= n_epochs <= days:
        raise ValueError(f"n_epochs must lie in 1 .. {days}; got {n_epochs!r}")
    d = _Disagreement(rosters)
    best = np.full((n_epochs + 1, days + 1), _UNREACHABLE, dtype=np.int64)
    count = np.zeros((n_epochs + 1, days + 1), dtype=np.int64)
    best[0, days] = 0
    count[0, days] = 1
    for i in range(days - 1, -1, -1):
        run = d.from_day(i)
        for k in range(1, n_epochs + 1):
            total = run + best[k - 1, i + 1 :]
            least = int(total.min())
            if least >= _UNREACHABLE:
                continue
            best[k, i] = least
            count[k, i] = min(2, int(count[k - 1, i + 1 :][total == least].sum()))
    starts = [0]
    i = 0
    for k in range(n_epochs, 1, -1):
        total = d.from_day(i) + best[k - 1, i + 1 :]
        i = i + 1 + int(np.flatnonzero(total == best[k, i])[0])
        starts.append(i)
    return EpochCut(
        first_day=first_day,
        last_day=first_day + (days - 1) * _DAY,
        starts=tuple(first_day + s * _DAY for s in starts),
        disagreement=int(best[n_epochs, 0]),
        optimum_unique=bool(count[n_epochs, 0] == 1),
        tie_rule=tie_rule,
        days_with_file=int(d.files[-1]),
    )


@dataclass(frozen=True)
class RosterEpochs:
    """A calendar of epochs over a span of whole UTC days: which epoch a day or a moment is in.

    Each epoch runs from its start, 00:00 UTC on its first day, to the next epoch's start; the
    last to the end of :attr:`last_day`.
    """

    labels: tuple[str, ...]
    #: Each epoch's first day, strictly ascending.
    starts: tuple[date, ...]
    last_day: date

    def __post_init__(self) -> None:
        """Refuse labels and starts that are not one calendar."""
        if not self.labels or len(self.labels) != len(self.starts):
            raise ValueError("a calendar needs one label for each epoch, and at least one epoch")
        if len(set(self.labels)) != len(self.labels):
            raise ValueError(f"epoch labels repeat: {self.labels}")
        if any(b <= a for a, b in itertools.pairwise(self.starts)):
            raise ValueError(f"epoch starts must ascend strictly; got {self.starts}")
        if self.last_day < self.starts[-1]:
            raise ValueError(f"the last day {self.last_day} precedes the last epoch's start")

    @classmethod
    def from_cut(cls, cut: EpochCut) -> RosterEpochs:
        """Return the calendar of a cut, its epochs labelled by :func:`epoch_labels`."""
        return cls(labels=epoch_labels(cut.n_epochs), starts=cut.starts, last_day=cut.last_day)

    @property
    def first_day(self) -> date:
        """The calendar's first day."""
        return self.starts[0]

    def index_of_day(self, day: date) -> int:
        """Return the position of the epoch holding ``day``.

        Raises
        ------
        ValueError
            If ``day`` is outside the calendar's span.
        """
        if not self.first_day <= day <= self.last_day:
            raise ValueError(
                f"{day} is outside the epochs' span {self.first_day} .. {self.last_day}"
            )
        return bisect.bisect_right(self.starts, day) - 1

    def index_of(self, moment: datetime, *, rule: str = WINDOW_EPOCH_RULE) -> int:
        """Return the position of the epoch holding a window that starts at ``moment``.

        ``rule`` is :data:`WINDOW_EPOCH_RULE`, the epoch of the window's first second; any other is
        refused.

        Raises
        ------
        ValueError
            If ``moment`` is naive or outside the span, or ``rule`` is not this build's.
        """
        if rule != WINDOW_EPOCH_RULE:
            raise ValueError(
                f"window rule {rule!r} is not this build's; it reads {WINDOW_EPOCH_RULE!r}, and "
                "holding a straddling window out instead is the owner's to choose"
            )
        if moment.tzinfo is None:
            raise ValueError(f"{moment} is naive; times must be timezone-aware")
        return self.index_of_day(moment.astimezone(timezone.utc).date())

    def bounds(self, k: int) -> tuple[datetime, datetime]:
        """Return epoch ``k``'s first second and the second after its last, UTC, half-open."""
        first, last = self.span(self.labels[k])
        return (
            datetime.combine(first, time(0), tzinfo=timezone.utc),
            datetime.combine(last + _DAY, time(0), tzinfo=timezone.utc),
        )

    def label_of(self, moment: datetime) -> str:
        """Return the label of the epoch holding a window that starts at ``moment``."""
        return self.labels[self.index_of(moment)]

    def span(self, label: str) -> tuple[date, date]:
        """Return an epoch's first and last day.

        Raises
        ------
        KeyError
            If no epoch has ``label``.
        """
        k = self.labels.index(label) if label in self.labels else -1
        if k < 0:
            raise KeyError(label)
        last = self.last_day if k == len(self.labels) - 1 else self.starts[k + 1] - _DAY
        return self.starts[k], last

    def merged(self, groups: Sequence[Sequence[str]]) -> RosterEpochs:
        """Return the calendar of consecutive epochs merged, each group labelled ``a+b+...``.

        Raises
        ------
        ValueError
            If the groups are not this calendar's labels, each once, in order.
        """
        flat = [label for group in groups for label in group]
        if tuple(flat) != self.labels or any(not g for g in groups):
            raise ValueError(
                f"the groups {list(groups)} do not cover the epochs {self.labels} in order"
            )
        starts, position = [], 0
        for group in groups:
            starts.append(self.starts[position])
            position += len(group)
        return RosterEpochs(
            labels=tuple(MERGED_SEPARATOR.join(group) for group in groups),
            starts=tuple(starts),
            last_day=self.last_day,
        )

    def as_record(self) -> list[dict[str, str]]:
        """Return each epoch's label, first day and last day, as a record carries them."""
        return [
            {"label": label, "first_day": a.isoformat(), "last_day": b.isoformat()}
            for label in self.labels
            for a, b in [self.span(label)]
        ]

    @classmethod
    def from_record(cls, rows: Sequence[dict[str, str]]) -> RosterEpochs:
        """Return the calendar :meth:`as_record` wrote.

        Raises
        ------
        ValueError
            If the epochs do not abut, day after day.
        """
        if not rows:
            raise ValueError("a calendar record holds at least one epoch")
        starts = [date.fromisoformat(r["first_day"]) for r in rows]
        lasts = [date.fromisoformat(r["last_day"]) for r in rows]
        if any(last + _DAY != start for last, start in zip(lasts, starts[1:], strict=False)):
            raise ValueError("the record's epochs do not abut")
        return cls(labels=tuple(r["label"] for r in rows), starts=tuple(starts), last_day=lasts[-1])


def day_span(first_day: date, last_day: date) -> list[date]:
    """Return every day from ``first_day`` to ``last_day``, inclusive."""
    if last_day < first_day:
        raise ValueError(f"{last_day} precedes {first_day}")
    return [first_day + k * _DAY for k in range((last_day - first_day).days + 1)]
