"""Read many windows from the cleaned archive, decoding each stretch of it once.

:func:`gcpsig.paths.window.build_window` decodes every row group its window touches, about a
million rows for 900 seconds, so a run that reads hundreds of thousands of windows spends nearly
all its time decoding the same rows again. :class:`DayReader` decodes a row group once, holds it on
the ``(second, egg)`` grid and cuts each window from it.

**It returns the window ``build_window`` returns, field for field and byte for byte**, the arrays'
memory order included, since a reduction over an array sums in memory order. Wherever the archive
is not the plain grid this module assumes (two rows for one egg and second, a timestamp off the
whole second, a row group with no time range, no egg reporting, a window reaching into a second
year), it calls ``build_window`` itself.

**It is checked in every run, on that run's archive.** The first window a reader cuts, and about
one in a hundred of the others, are built by ``build_window`` too, and a difference in any byte
stops the run (:class:`~gcpsig.many_core.UnlikeRegisteredError`), whichever process met it. Which
of the others are checked depends on a window's start and length alone, so a run made again checks
them again. An error in here is not the caller's: ``build_window`` is asked, and gives its window
or its own error. So this module changes how long a window takes and nothing else
(``docs/optimization_ledger.md``).
"""

from __future__ import annotations

import zlib
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.many_core import UnlikeRegisteredError
from gcpsig.paths.window import Window, build_window

_NS: Final[int] = 1_000_000_000
_STAMP: Final = pa.timestamp("ns", tz="UTC")
_COLUMNS: Final[tuple[str, ...]] = ("timestamp", "egg_id", "trial_sum", "out_of_bound")
#: A row group spanning more seconds than this is not held as a grid: a day's rows are the most
#: the cleaning writes to one (:mod:`gcpsig.acquisition.clean` writes a table a day).
_LONGEST: Final[int] = 86_400
#: One window in about this many is built by ``build_window`` too.
_CHECK_EVERY: Final[int] = 100


def _is_checked(t_start: datetime, duration_seconds: int) -> bool:
    """Whether a window is one of those checked whichever reader cuts it."""
    name = f"{int(t_start.timestamp())} {duration_seconds}"
    return zlib.crc32(name.encode()) % _CHECK_EVERY == 0


def _same(a: Window, b: Window) -> bool:
    """Whether two windows are equal and their arrays the same bytes in the same order."""
    pairs: tuple[tuple[Any, Any], ...] = (
        (a.trial_sums, b.trial_sums),
        (a.valid_mask, b.valid_mask),
        (a.out_of_bound, b.out_of_bound),
    )
    return a == b and all(
        x.dtype == y.dtype
        and x.flags.c_contiguous == y.flags.c_contiguous
        and x.flags.f_contiguous == y.flags.f_contiguous
        and x.tobytes() == y.tobytes()
        for x, y in pairs
    )


@dataclass(frozen=True, eq=False)
class _Piece:
    """One row group on the grid: its seconds from ``start`` against its eggs, ascending."""

    start: int
    eggs: npt.NDArray[np.int64]
    values: npt.NDArray[np.float32]
    present: npt.NDArray[np.bool_]
    flagged: npt.NDArray[np.bool_]


@dataclass(frozen=True, eq=False)
class _Year:
    """One year's file with the first and last second of each of its row groups."""

    file: pq.ParquetFile
    first: npt.NDArray[np.int64]
    last: npt.NDArray[np.int64]


class DayReader:
    """Read windows from one cleaned archive, keeping the last ``pieces`` row groups decoded."""

    def __init__(self, processed_dir: Path | str, *, pieces: int = 12) -> None:
        if pieces < 1:
            raise ValueError(f"pieces must be positive; got {pieces}")
        self._dir = Path(processed_dir)
        self._keep = pieces
        self._years: dict[int, _Year | None] = {}
        self._held: OrderedDict[tuple[int, int], _Piece | None] = OrderedDict()
        #: Row groups decoded, windows cut from them, windows left to ``build_window``, and windows
        #: cut and then built by it too.
        self.decoded = self.cut = self.fell_back = self.checked = 0
        self._unlike: str | None = None

    def _year(self, year: int) -> _Year | None:
        """Return the year's file and its row groups' seconds, or ``None`` if one has no range."""
        if year not in self._years:
            path = self._dir / f"{year}.parquet"
            self._years[year] = self._ranges(pq.ParquetFile(path)) if path.exists() else None
        return self._years[year]

    @staticmethod
    def _ranges(file: pq.ParquetFile) -> _Year | None:
        column = file.schema_arrow.get_field_index("timestamp")
        first, last = [], []
        for group in range(file.metadata.num_row_groups):
            chunk = file.metadata.row_group(group).column(column)
            stats = chunk.statistics
            if chunk.path_in_schema != "timestamp" or stats is None or not stats.has_min_max:
                return None
            first.append(int(stats.min.timestamp()))
            last.append(int(stats.max.timestamp()))
        return _Year(file, np.asarray(first, dtype=np.int64), np.asarray(last, dtype=np.int64))

    def _decode(self, held: _Year, group: int) -> _Piece | None:
        """Return the row group on the grid, or ``None`` where it is not a plain grid."""
        start = int(held.first[group])
        seconds = int(held.last[group]) - start + 1
        if seconds > _LONGEST:
            return None
        table = held.file.read_row_group(group, columns=list(_COLUMNS))
        self.decoded += 1
        if any(table.column(name).null_count for name in _COLUMNS if name != "trial_sum"):
            return None
        stamp = table.column("timestamp").cast(_STAMP).cast("int64").to_numpy()
        second, off = np.divmod(stamp - start * _NS, _NS)
        if off.any():
            return None
        eggs, column = np.unique(table.column("egg_id").to_numpy(), return_inverse=True)
        shape = (seconds, eggs.size)
        present = np.zeros(shape, dtype=np.bool_)
        present[second, column] = True
        if int(present.sum()) != second.size:
            return None  # two rows for one egg and second
        values = np.full(shape, np.nan, dtype=np.float32)
        values[second, column] = table.column("trial_sum").to_numpy(zero_copy_only=False)
        flagged = np.zeros(shape, dtype=np.bool_)
        flagged[second, column] = table.column("out_of_bound").to_numpy(zero_copy_only=False)
        return _Piece(start, eggs.astype(np.int64), values, present, flagged)

    def _piece(self, year: int, held: _Year, group: int) -> _Piece | None:
        key = (year, group)
        if key in self._held:
            self._held.move_to_end(key)
            return self._held[key]
        piece = self._decode(held, group)
        self._held[key] = piece
        while len(self._held) > self._keep:
            self._held.popitem(last=False)
        return piece

    def window(
        self,
        t_start: datetime,
        duration_seconds: int,
        *,
        excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    ) -> Window:
        """Return ``build_window(processed_dir, t_start, duration_seconds, ...)``.

        Raises
        ------
        UnlikeRegisteredError
            If a window checked here was not ``build_window``'s, now or at an earlier call.
        """
        if self._unlike is not None:
            raise UnlikeRegisteredError(self._unlike)
        try:
            cut = self._cut(t_start, duration_seconds, excluded_eggs)
        except Exception:  # build_window gives the window, or raises what it raises
            cut = None
        if cut is None:
            self.fell_back += 1
            return build_window(self._dir, t_start, duration_seconds, excluded_eggs=excluded_eggs)
        self.cut += 1
        if self.cut == 1 or _is_checked(t_start, duration_seconds):
            self.checked += 1
            self._check(cut, t_start, duration_seconds, excluded_eggs)
        return cut

    def _check(
        self, cut: Window, t_start: datetime, duration_seconds: int, excluded_eggs: frozenset[int]
    ) -> None:
        """Raise, now and at every later call, unless ``build_window`` gives this window."""
        named = f"the window of {duration_seconds} s from {t_start.isoformat()}"
        try:
            whole = build_window(self._dir, t_start, duration_seconds, excluded_eggs=excluded_eggs)
        except Exception as refused:
            self._unlike = f"{named} was cut from its day, and build_window refuses it: {refused}"
            raise UnlikeRegisteredError(self._unlike) from refused
        if not _same(cut, whole):
            self._unlike = f"{named} cut from its day is not the one build_window reads"
            raise UnlikeRegisteredError(self._unlike)

    def _cut(
        self, t_start: datetime, duration_seconds: int, excluded_eggs: frozenset[int]
    ) -> Window | None:
        if (
            t_start.tzinfo is None
            or duration_seconds <= 0
            or t_start.microsecond
            or getattr(t_start, "nanosecond", 0)
        ):
            return None  # build_window's own refusals
        start = t_start.astimezone(UTC)
        first = int(start.timestamp())
        stop = first + duration_seconds
        if datetime.fromtimestamp(stop - 1, UTC).year != start.year:
            return None
        held = self._year(start.year)
        if held is None:
            return None
        groups = np.flatnonzero((held.first < stop) & (held.last >= first)).tolist()
        if not 0 < len(groups) <= self._keep:
            return None
        parts: list[tuple[_Piece, slice, slice]] = []
        for group in groups:
            piece = self._piece(start.year, held, group)
            if piece is None:
                return None
            lo = max(first, piece.start)
            hi = min(stop, piece.start + piece.present.shape[0])
            parts.append(
                (piece, slice(lo - piece.start, hi - piece.start), slice(lo - first, hi - first))
            )
        reporting = {int(e) for p, a, _ in parts for e in p.eggs[p.present[a].any(axis=0)]}
        roster = sorted(reporting - excluded_eggs)
        if not roster:
            return None
        shape = (duration_seconds, len(roster))
        values = np.full(shape, np.nan, dtype=np.float32)
        flagged = np.zeros(shape, dtype=np.bool_)
        seen = np.zeros(shape, dtype=np.bool_)
        for piece, a, b in parts:
            _, at, to = np.intersect1d(piece.eggs, roster, assume_unique=True, return_indices=True)
            here = piece.present[a][:, at]
            if len(parts) > 1 and (seen[b][:, to] & here).any():
                return None  # two rows for one egg and second, in two row groups
            rows, columns = np.nonzero(here)
            rows_to, columns_to = rows + b.start, to[columns]
            seen[rows_to, columns_to] = True
            values[rows_to, columns_to] = piece.values[a][rows, at[columns]]
            flagged[rows_to, columns_to] = piece.flagged[a][rows, at[columns]]
        active = np.flatnonzero(~np.isnan(values).all(axis=0))
        if active.size == 0:
            return None
        begins = np.argmin(np.isnan(values[:, active]), axis=0)
        if active.size > 1 and (np.diff(begins) < 0).all():
            # build_window's arrays may be laid out by column here. Where an egg has no trial, its
            # pivot orders the others by their first trial and then sorts them, and pandas reverses
            # an exactly descending order as a view. A sum over eggs can then differ in its last bits.
            return None
        trial_sums = np.array(values[:, active], order="C")
        return Window(
            t_start=start,
            duration_seconds=duration_seconds,
            egg_ids=tuple(roster[i] for i in active),
            trial_sums=trial_sums,
            valid_mask=~np.isnan(trial_sums),
            parquet_dir=self._dir,
            out_of_bound=np.array(flagged[:, active], order="C"),
            roster_egg_ids=tuple(roster),
            excluded_eggs=excluded_eggs,
        )
