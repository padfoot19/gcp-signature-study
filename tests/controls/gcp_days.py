"""Daily files in GCP's format, written for the Phase-4 run's tests of the main-set clone.

The main-set clone is built from the archive's raw daily files (``gcpsig.controls.pseudorandom_clone``)
and cleaned as the archive is (``gcpsig.acquisition.clean_archive``), so its tests need raw days.
The format is the one ``tests/fixtures/basketdata-1998-08-21.csv`` holds and
``gcpsig.acquisition.parse.load_raw_day`` reads (``global-mind.org/basket_CSV_v2.html``): the
type-10 and type-11 header records, the type-12 egg list, and one type-13 record a second. It is the
clone tests' writer (``tests/controls/test_pseudorandom_clone.py``, ``_write_day``), with two shapes
those tests write by hand: a second no egg reports has no record, and an egg that does not report in
a second has an empty field. That these are the archive's shapes is the format's claim, not this
file's; what this file shows is only that the clone and the cleaning take them.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.parquet as pq


def _midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


def write_gcp_day(
    directory: Path,
    day: date,
    seconds: Sequence[int],
    values: npt.NDArray[np.floating],
    egg_ids: Sequence[int],
) -> Path:
    """Write one daily file: a type-13 record at each of ``seconds`` (from midnight, increasing).

    ``values`` is ``(len(seconds), len(egg_ids))``; a NaN is written as an empty field.
    """
    if values.shape != (len(seconds), len(egg_ids)) or not len(seconds):
        raise ValueError(f"values {values.shape} do not fit {len(seconds)} seconds of {egg_ids}")
    start = _midnight(day)
    epochs = [start + int(s) for s in seconds]
    text = np.where(np.isnan(values), "", np.char.mod("%d", np.nan_to_num(values).astype(np.int64)))
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(egg_ids)},"Eggs reporting"',
        f'11,2,{epochs[0]},"Start time"',
        f'11,3,{epochs[-1]},"End time"',
        f'11,4,{len(epochs)},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(egg) for egg in egg_ids),
        *[
            f"13,{epoch},," + ",".join(row)
            for epoch, row in zip(epochs, text.tolist(), strict=True)
        ],
    ]
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"basketdata-{day.isoformat()}.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def raw_days_from_parquet(parquet_dir: Path, raw_dir: Path) -> list[Path]:
    """Write a cleaned archive's days (``PseudoArchiveEmitter``'s, say) back as GCP daily files.

    Each day's rows become one file: a record for each second any egg has a row in, an empty field
    for an egg with no row or a NaN there. The file's eggs are the day's.
    """
    written = []
    for path in sorted(parquet_dir.glob("*.parquet")):
        frame = pq.read_table(path, columns=["timestamp", "egg_id", "trial_sum"]).to_pandas()
        frame["day"] = frame["timestamp"].dt.tz_convert("UTC").dt.date
        days: list[date] = sorted(set(frame["day"].tolist()))
        for day in days:
            rows = frame[frame["day"] == day]
            wide = rows.pivot(index="timestamp", columns="egg_id", values="trial_sum").sort_index()
            eggs = sorted(int(e) for e in wide.columns)
            midnight = pd.Timestamp(datetime(day.year, day.month, day.day), tz="UTC")
            offsets = (pd.DatetimeIndex(wide.index) - midnight).total_seconds()
            seconds = [int(s) for s in offsets]
            values = wide[eggs].to_numpy(dtype=np.float64)
            written.append(write_gcp_day(raw_dir, day, seconds, values, eggs))
    return written
