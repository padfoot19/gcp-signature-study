"""Run §4.5's matches on many processes: each event's candidates read ahead of the draws.

:func:`gcpsig.eventset.matching.match_contrast` draws its events in turn, from one stream and
around the baselines drawn before, so the draws cannot be shared out. What takes its time comes
before each draw: reading the cells of every candidate window, thousands an event, which depends on
no other event. Here a pool does it in two steps.

1. **Each event alone.** The registered ``match_window`` is run on the event, around nothing. The
   candidates that reach its criteria 5 and 6 and pass either are kept (:class:`Kept`): the start,
   what the two criteria said, and the active eggs.
2. **Each contrast.** The registered ``match_contrast`` is run whole, occupancy and draws and all,
   and is given the kept candidates in place of every candidate.

A candidate that is not kept adds nothing to a match: ``match_window`` passes it over, or appends
it to no list. Matching around nothing keeps every one the contrast's run could use, for occupancy
only takes candidates away. An event whose step 1 raised is matched as registered.

What is replaced for the length of a call, in this process's :mod:`gcpsig.eventset.matching`
alone: in step 1 ``_coverage_matches`` and ``_shares_match``, by themselves with what they said
noted; in step 2 ``match_window``, by itself told that an event begins, ``candidate_starts``, and
for a kept candidate ``_has_complete_subpath``, ``coverage_fraction``, ``complete_shares``,
``_coverage_matches`` and ``_shares_match``.
"""

from __future__ import annotations

import contextlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.eventset import matching as matching_module
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, Occupancy, match_contrast, match_window
from gcpsig.many_core import ManyCore, Tally, bound, written

#: Events to one call.
_EVENTS_A_CALL: Final[int] = 4
#: The match's arguments that step 1 is not given: it has its own.
_OF_THE_CONTRAST: Final[frozenset[str]] = frozenset({"index", "registry", "rng"})

_Span = tuple[datetime, int]


@dataclass(frozen=True, eq=False)
class Kept:
    """One event's candidates that a match can use, ascending."""

    starts: npt.NDArray[np.int64]
    coverage_ok: npt.NDArray[np.bool_]
    share_ok: npt.NDArray[np.bool_]
    #: Each candidate's active eggs, by their place in ``egg_sets``.
    eggs: npt.NDArray[np.int32]
    egg_sets: tuple[tuple[int, ...], ...]


@dataclass
class _Noting:
    """An index that remembers the last window asked for, and what was said of it."""

    index: ArchiveIndex
    at: datetime | None = None
    cells: Any = None
    said: dict[datetime, list[Any]] = field(default_factory=dict)

    def window(self, start: datetime, duration_seconds: int) -> Any:
        self.at, self.cells = start, self.index.window(start, duration_seconds)
        return self.cells

    def noting(self, registered: Any) -> Any:
        def note(*args: Any) -> bool:
            answer = bool(registered(*args))
            assert self.at is not None
            self.said.setdefault(self.at, [self.cells.active_egg_ids]).append(answer)
            return answer

        return note


def _kept(window: _Span, index: ArchiveIndex, options: Mapping[str, Any]) -> Kept:
    noting: Any = _Noting(index)
    # The matcher asks criterion 5 of a candidate, then criterion 6, always both.
    with (
        bound(
            matching_module, "_coverage_matches", noting.noting(matching_module._coverage_matches)
        ),
        bound(matching_module, "_shares_match", noting.noting(matching_module._shares_match)),
    ):
        match_window(
            *window,
            index=noting,
            occupancy=Occupancy(),
            rng=np.random.default_rng(0),
            **options,
        )
    passed = [(start, *said) for start, said in noting.said.items() if any(said[1:])]
    sets = {eggs: i for i, eggs in enumerate(dict.fromkeys(eggs for _, eggs, *_ in passed))}
    return Kept(
        starts=np.array([matching_module._seconds(s) for s, *_ in passed], dtype=np.int64),
        coverage_ok=np.array([c for *_, c, _ in passed], dtype=np.bool_),
        share_ok=np.array([s for *_, s in passed], dtype=np.bool_),
        eggs=np.array([sets[eggs] for _, eggs, *_ in passed], dtype=np.int32),
        egg_sets=tuple(sets),
    )


def _kept_or_none(
    windows: Sequence[_Span], index: ArchiveIndex, options: Mapping[str, Any]
) -> list[Kept | None]:
    out: list[Kept | None] = []
    for window in windows:
        try:
            out.append(_kept(window, index, options))
        except Exception:  # the registered match meets it in its own place, and raises it there
            out.append(None)
    return out


@dataclass(frozen=True)
class _Candidate:
    """A kept candidate, where the matcher expects a window's cells."""

    active_egg_ids: tuple[int, ...]
    coverage_ok: bool
    share_ok: bool


@dataclass
class _Giving:
    """An index that gives the event being matched its kept candidates, and unpacks the rest."""

    index: ArchiveIndex
    kept: Mapping[_Span, Kept]
    now: dict[_Span, _Candidate] = field(default_factory=dict)

    def match_window(self, *args: Any, **options: Any) -> MatchedWindow:
        """Match one event. Its own window may be a candidate of the last: that one's are dropped."""
        self.now = {}
        return match_window(*args, **options)

    def candidate_starts(
        self, start: datetime, duration_seconds: int, first_day: date, last_day: date
    ) -> list[int]:
        """Return the kept starts, or every one the registered function gives if none were kept."""
        kept = self.kept.get((start, duration_seconds))
        if kept is None:
            return _CANDIDATE_STARTS(start, duration_seconds, first_day, last_day)
        starts: list[int] = kept.starts.tolist()
        self.now = {
            (matching_module._at(s), duration_seconds): _Candidate(kept.egg_sets[e], c, w)
            for s, e, c, w in zip(
                starts,
                kept.eggs.tolist(),
                kept.coverage_ok.tolist(),
                kept.share_ok.tolist(),
                strict=True,
            )
        }
        return starts

    def window(self, start: datetime, duration_seconds: int) -> Any:
        given = self.now.get((start, duration_seconds))
        return self.index.window(start, duration_seconds) if given is None else given


_CANDIDATE_STARTS: Final = matching_module.candidate_starts


def _or_registered(name: str, answer: Any) -> Any:
    """Return the matcher's function ``name``, answering for a kept candidate with ``answer``."""
    registered = getattr(matching_module, name)

    def read(first: Any, *rest: Any) -> Any:
        return answer(first) if isinstance(first, _Candidate) else registered(first, *rest)

    return read


def _drawn(
    windows: Sequence[_Span], kept: Mapping[_Span, Kept], **options: Any
) -> tuple[MatchedWindow, ...]:
    """Return ``match_contrast(windows, **options)``, given each event's kept candidates."""
    giving: Any = _Giving(options["index"], kept)
    with contextlib.ExitStack() as held:
        held.enter_context(bound(matching_module, "match_window", giving.match_window))
        held.enter_context(bound(matching_module, "candidate_starts", giving.candidate_starts))
        for name, answer in (
            ("_has_complete_subpath", lambda _: True),
            ("coverage_fraction", lambda candidate: candidate),
            ("complete_shares", lambda candidate: candidate),
            ("_coverage_matches", lambda candidate: candidate.coverage_ok),
            ("_shares_match", lambda candidate: candidate.share_ok),
        ):
            held.enter_context(bound(matching_module, name, _or_registered(name, answer)))
        return match_contrast(windows, **{**options, "index": giving})


def matches_by_event(
    pool: ManyCore, calls: Sequence[tuple[tuple[Any, ...], dict[str, Any]]], tally: Tally
) -> list[bytes | None]:
    """Return the answers of ``match_contrast(*args, **options)`` for each of ``calls``.

    In the form :meth:`gcpsig.many_core.ManyCore.compute` returns them, for
    :attr:`gcpsig.many_core.Ahead.by`.
    """
    tasks: list[tuple[Any, ...]] = []
    of: list[tuple[int, Sequence[_Span]]] = []
    for i, ((windows,), options) in enumerate(calls):
        alone = {k: v for k, v in options.items() if k not in _OF_THE_CONTRAST}
        for at in range(0, len(windows), _EVENTS_A_CALL):
            some = windows[at : at + _EVENTS_A_CALL]
            tasks.append((some, options["index"], alone))
            of.append((i, some))
    kept: list[dict[_Span, Kept]] = [{} for _ in calls]
    for (i, some), events in zip(of, pool.map(_kept_or_none, tasks), strict=True):
        kept[i].update(
            {(w[0], w[1]): k for w, k in zip(some, events, strict=True) if k is not None}
        )
    sent = [
        written((windows, held), options, pool.shared)
        for ((windows,), options), held in zip(calls, kept, strict=True)
    ]
    if any(s is None for s in sent):
        raise ValueError("a match cannot be sent to a process")
    return pool.compute(_drawn, [s for s in sent if s is not None], tally)
