"""An index of the archive's reported cells, from which §4.2 and §4.5 read a window without its trials.

The second piece of the event-set layer (``docs/preregistration_design_notes.md`` 2026-11-14,
step 4). It stores, for each UTC day of a span, which (second, egg) cells carry a trial. A
window's active eggs, its coverage and its reported seconds are then read from the index in the
form :func:`gcpsig.paths.window.build_window` gives them:

- an egg is **active** in a window when at least one of its trials there is not null;
- a **valid cell** is a trial that is not null (§4.2's rotten-masked trials are null, and the
  out-of-bound ones are kept, as the primary analysis keeps them);
- **coverage** is the valid cells over the window's seconds times its active eggs
  (:attr:`gcpsig.paths.window.Window.coverage`);
- a **reported second** has at least one valid cell (:meth:`gcpsig.paths.window.Window.
  reported_seconds`).

§4.5's matcher reads tens of thousands of candidate windows for each event. A window read through
``build_window`` reads its trials from the archive; the index reads one packed bit per cell. The
§8 arms read §4.2's bar, §4.5's matches and §5.1's complete sub-path on the primary analysis's
cells (amendment 2026-11-14), so one index per set serves every arm. It excludes the same eggs
``build_window`` excludes by default: §4.2's seven unsynchronised eggs.

The index agrees with ``build_window`` cell for cell, which the tests check on synthetic archives.

References
----------
- ``docs/pre_registration.md`` §4.2, §4.5, §5.1, §8; ``docs/amendments.md`` 2026-11-14.
- ``docs/phase3_diagnostics.md`` 2026-12-06 and ``docs/optimization_ledger.md`` row 24: a window
  reads only its own packed bytes, byte-identical to the whole-day unpack, measured at the main
  set's scale.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS

#: Seconds in a UTC day. The cleaned archive holds no leap second (``parse`` drops it).
DAY_SECONDS: Final[int] = 86_400
_EPOCH_ORDINAL: Final[int] = date(1970, 1, 1).toordinal()


@dataclass(frozen=True, eq=False)
class DayCells:
    """One UTC day's valid cells: for each egg with a valid trial that day, a bit per second."""

    day: date
    #: Ascending; only the eggs with at least one valid trial that day.
    egg_ids: tuple[int, ...]
    #: ``np.packbits`` of a boolean ``(len(egg_ids), 86_400)`` array, along the seconds.
    packed: npt.NDArray[np.uint8]

    def valid(self, first: int, stop: int) -> npt.NDArray[np.bool_]:
        """Return the ``(len(egg_ids), stop - first)`` valid cells of seconds ``[first, stop)``.

        Only the packed bytes holding those seconds are unpacked: bytes ``first // 8`` up to the
        one holding second ``stop - 1``, cut to ``stop`` by ``count``. Each byte unpacks to its own
        eight bits, so the cells are the whole day's ``[first, stop)``, bit for bit, and the array
        returned is new on every call, as before. Any other request takes the whole-day unpack,
        unchanged: a range outside ``0 <= first <= stop <= DAY_SECONDS``, a ``packed`` that is
        not a two-dimensional array, or a row too short to hold second ``stop - 1``, which the
        whole-day unpack pads with zeros. (numpy 2.4.6 leaves that padding unzeroed when the
        bytes cut out are none at all, so a short row is left to the read that pads it.)

        §4.5's matcher reads about 23,600 candidate windows a window, and the whole-day unpack
        was most of each read (``docs/phase3_diagnostics.md`` 2026-12-06;
        ``docs/optimization_ledger.md`` row 24).
        """
        packed = self.packed
        if (
            isinstance(packed, np.ndarray)
            and packed.ndim == 2
            and 0 <= first <= stop <= min(DAY_SECONDS, 8 * packed.shape[1])
        ):
            lo = first // 8
            bits = np.unpackbits(packed[:, lo : -(-stop // 8)], axis=1, count=stop - 8 * lo)
            return np.asarray(bits[:, first - 8 * lo :], dtype=bool)
        bits = np.unpackbits(packed, axis=1, count=DAY_SECONDS)
        return np.asarray(bits[:, first:stop], dtype=bool)


@dataclass(frozen=True, eq=False)
class WindowCells:
    """A window's cells as the index reads them, in ``build_window``'s terms."""

    duration_seconds: int
    #: Ascending: the eggs with at least one valid trial in the window.
    active_egg_ids: tuple[int, ...]
    #: Number of valid (second, egg) cells.
    valid_cells: int
    #: One flag per second: at least one egg reported.
    reported: npt.NDArray[np.bool_]

    @property
    def coverage(self) -> float:
        """Valid cells over the window's (second, active egg) cells; ``0.0`` with no active egg."""
        if not self.active_egg_ids:
            return 0.0
        return float(
            np.float64(self.valid_cells) / (self.duration_seconds * len(self.active_egg_ids))
        )


@dataclass(frozen=True)
class ArchiveIndex:
    """The valid cells of every day from ``first_day`` to ``last_day``, inclusive."""

    first_day: date
    last_day: date
    #: Every day of the span with at least one valid cell; a day absent here has none.
    days: Mapping[date, DayCells] = field(default_factory=dict)
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS

    def without_egg(self, egg_id: int) -> ArchiveIndex:
        """Return this index with one more egg excluded, its cells dropped from every day.

        It is the index :func:`build_archive_index` builds with ``egg_id`` added to
        ``excluded_eggs``, derived without reading the archive again: §6.8.6's leave-one-egg-out
        re-runs read it (amendment 2026-11-26). A day left with no egg holds no valid cell and
        leaves, as a day with none is absent from an index that is built.
        """
        days: dict[date, DayCells] = {}
        for day, cells in self.days.items():
            if egg_id not in cells.egg_ids:
                days[day] = cells
                continue
            keep = [i for i, egg in enumerate(cells.egg_ids) if egg != egg_id]
            if keep:
                days[day] = DayCells(
                    day=day,
                    egg_ids=tuple(cells.egg_ids[i] for i in keep),
                    packed=np.ascontiguousarray(cells.packed[keep]),
                )
        return ArchiveIndex(
            first_day=self.first_day,
            last_day=self.last_day,
            days=days,
            excluded_eggs=self.excluded_eggs | {egg_id},
        )

    def window(self, t_start: datetime, duration_seconds: int) -> WindowCells:
        """Read a window's cells: the seconds ``t_start`` to ``t_start + duration_seconds - 1``.

        Raises
        ------
        ValueError
            If ``t_start`` is naive or off the whole-second grid, the duration is not positive,
            or the window reads a day outside the index's span: an absent day is read as one with
            no valid cell, which is right only inside the span the index was built on.
        """
        if t_start.tzinfo is None:
            raise ValueError("t_start must be timezone-aware")
        if t_start.microsecond or getattr(t_start, "nanosecond", 0):
            raise ValueError(f"t_start must lie on the whole-second grid; got {t_start}")
        if duration_seconds <= 0:
            raise ValueError(f"duration_seconds must be positive; got {duration_seconds}")
        start = t_start.astimezone(timezone.utc)
        last = start + timedelta(seconds=duration_seconds - 1)
        if start.date() < self.first_day or last.date() > self.last_day:
            raise ValueError(
                f"the window {start.isoformat()} + {duration_seconds} s reads outside the "
                f"index's span {self.first_day} to {self.last_day}"
            )
        counts: dict[int, int] = {}
        reported = np.zeros(duration_seconds, dtype=bool)
        offset = 0
        day = start.date()
        second = start.hour * 3600 + start.minute * 60 + start.second
        while offset < duration_seconds:
            stop = min(DAY_SECONDS, second + duration_seconds - offset)
            cells = self.days.get(day)
            if cells is not None and cells.egg_ids:
                block = cells.valid(second, stop)
                per_egg = block.sum(axis=1)
                for egg, n in zip(cells.egg_ids, per_egg.tolist(), strict=True):
                    if n:
                        counts[egg] = counts.get(egg, 0) + int(n)
                reported[offset : offset + stop - second] = block.any(axis=0)
            offset += stop - second
            day += timedelta(days=1)
            second = 0
        active = tuple(sorted(counts))
        return WindowCells(
            duration_seconds=duration_seconds,
            active_egg_ids=active,
            valid_cells=sum(counts.values()),
            reported=reported,
        )


def _batches(path: Path) -> Iterator[pa.RecordBatch]:
    parquet = pq.ParquetFile(path)
    for group in range(parquet.num_row_groups):
        yield from parquet.read_row_group(
            group, columns=["timestamp", "egg_id", "trial_sum"]
        ).to_batches()


def build_archive_index(
    processed_dir: Path | str,
    first_day: date,
    last_day: date,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> ArchiveIndex:
    """Index the valid cells of every day from ``first_day`` to ``last_day`` in a cleaned archive.

    Reads the ``{YYYY}.parquet`` files ``clean`` writes, one row group at a time, and keeps a
    cell when its trial is not null and its egg is not in ``excluded_eggs``. A year with no file
    contributes no day, as ``build_window`` would find no row there; a row outside the span is
    skipped.

    Raises
    ------
    ValueError
        If ``last_day`` precedes ``first_day``, or a timestamp is off the whole-second grid.
    """
    if last_day < first_day:
        raise ValueError(f"last_day {last_day} precedes first_day {first_day}")
    directory = Path(processed_dir)
    lo = (first_day.toordinal() - _EPOCH_ORDINAL) * DAY_SECONDS
    hi = (last_day.toordinal() - _EPOCH_ORDINAL + 1) * DAY_SECONDS
    excluded = np.array(sorted(excluded_eggs), dtype=np.int64)
    # Packed rows per day and egg. A day is held unpacked only while the batches may still add to
    # it, so memory stays near one day's cells; a day met again later is ORed into its row.
    packed: dict[int, dict[int, npt.NDArray[np.uint8]]] = {}
    open_days: dict[int, dict[int, npt.NDArray[np.bool_]]] = {}

    def close(day_number: int) -> None:
        rows = packed.setdefault(day_number, {})
        for egg, row in open_days.pop(day_number).items():
            bits = np.packbits(row)
            rows[egg] = bits if egg not in rows else np.bitwise_or(rows[egg], bits)

    for year in range(first_day.year, last_day.year + 1):
        path = directory / f"{year}.parquet"
        if not path.exists():
            continue
        for batch in _batches(path):
            stamp_column = batch.column("timestamp").cast(pa.timestamp("ns", tz="UTC"))
            if stamp_column.null_count:
                raise ValueError(f"{path}: a row has no timestamp")
            stamps = np.asarray(stamp_column.cast(pa.int64()).to_numpy(), dtype=np.int64)
            egg_column = np.asarray(batch.column("egg_id").to_numpy(zero_copy_only=False))
            trials = np.asarray(
                batch.column("trial_sum").to_numpy(zero_copy_only=False), dtype=np.float64
            )
            # A null trial reads as NaN here; ``build_window`` treats null and NaN alike.
            keep = ~np.isnan(trials) & ~np.isin(egg_column, excluded)
            ns = stamps[keep]
            eggs = egg_column[keep].astype(np.int64)
            if ns.size and np.any(ns % 1_000_000_000):
                raise ValueError(f"{path}: a timestamp is off the whole-second grid")
            seconds = ns // 1_000_000_000
            inside = (seconds >= lo) & (seconds < hi)
            seconds, eggs = seconds[inside], eggs[inside]
            day_numbers = seconds // DAY_SECONDS
            for day_number in np.unique(day_numbers).tolist():
                mine = day_numbers == day_number
                rows = open_days.setdefault(day_number, {})
                second_of_day = seconds[mine] % DAY_SECONDS
                day_eggs = eggs[mine]
                for egg in np.unique(day_eggs).tolist():
                    row = rows.get(egg)
                    if row is None:
                        row = rows[egg] = np.zeros(DAY_SECONDS, dtype=bool)
                    row[second_of_day[day_eggs == egg]] = True
            # Every day before the last one this batch reached is closed: the files run in
            # time order. A day reopened later is merged, not lost.
            if day_numbers.size:
                newest = int(day_numbers.max())
                for day_number in [d for d in open_days if d < newest]:
                    close(day_number)
    for day_number in list(open_days):
        close(day_number)
    days: dict[date, DayCells] = {}
    for day_number, packed_rows in sorted(packed.items()):
        egg_ids = tuple(sorted(packed_rows))
        day = date.fromordinal(_EPOCH_ORDINAL + day_number)
        days[day] = DayCells(
            day=day, egg_ids=egg_ids, packed=np.stack([packed_rows[e] for e in egg_ids])
        )
    return ArchiveIndex(
        first_day=first_day, last_day=last_day, days=days, excluded_eggs=frozenset(excluded_eggs)
    )
