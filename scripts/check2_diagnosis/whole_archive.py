#!/usr/bin/env python3
"""Condition 1 of going on with check 2's failure disclosed (section 11, amendment 2026-12-27, second entry).

Every value of a cleaned archive against the daily files as fetched, by the second program's own reading and cleaning. For
each day of the span the second program reads the file and takes out what GCP's error list covers and what lies outside 0 to
200; the archive must hold the same value for the same egg at the same second, and no other. A day on the study's list of
days not held must have no value in the archive, and its file is not read. Section 8's error-list arm's archive is compared
in the same way, with that arm's list (--more) taken out too.

It computes no statistic. It prints and writes numbers of values and the SHA-256 of the files it read, never a value or a sum.

    python whole_archive.py --arm primary --archive ARCHIVE --raw RAW --error-list rotten_eggs_source.txt \
        --not-held archive_days_not_held.csv --commit COMMIT --out primary.json --processes 24
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import second_program as sp

FIRST, LAST = date(2000, 1, 1), date(2015, 12, 31)  # the main set, section 4.3
DIFFERENCES = ("only_archive", "only_second", "differ", "twice")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 22):
            h.update(block)
    return h.hexdigest()


def archive_day(archive: Path, day: date) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The second, egg and value of each of the archive's rows of `day` that hold a value."""
    path = archive / f"{day.year}.parquet"
    if not path.exists():
        return np.empty(0, np.int64), np.empty(0, np.int64), np.empty(0)
    a = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    t = pq.read_table(
        path,
        columns=["timestamp", "egg_id", "trial_sum"],
        filters=[("timestamp", ">=", a), ("timestamp", "<", a + timedelta(days=1))],
        partitioning=None,
    )
    x = pc.cast(t["trial_sum"], "float64")
    t = t.filter(pc.and_(pc.is_valid(x), pc.invert(pc.fill_null(pc.is_nan(x), True))))
    s = pc.cast(t["timestamp"], pa.int64()).to_numpy()
    unit = {"s": 1, "ms": 10**3, "us": 10**6, "ns": 10**9}[t.schema.field("timestamp").type.unit]
    if (s % unit).any():
        raise SystemExit(f"{day}: a time between two seconds")
    return s // unit, t["egg_id"].to_numpy().astype(np.int64), pc.cast(t["trial_sum"], "float64").to_numpy()


def compare_day(job: tuple[date, Path, Path, list, bool]) -> tuple[str, dict]:
    """The day's numbers of values: in the archive, in the files, equal, and each kind of difference."""
    day, archive, raw, listed, held = job
    seconds, eggs, values = archive_day(archive, day)
    row: dict = {"held": held, "archive": int(seconds.size)}
    if not held:
        return day.isoformat(), row
    start = sp._epoch(day, 0)
    try:
        path = Path(sp.day_path(raw, day))
        table = sp.read_day(path, day, [(start, start + sp.DAY - 1)])
    except sp.ProblemError as stop:
        return day.isoformat(), {**row, "not_read": str(stop)[-160:]}
    kept = (table.values != sp.MISSING) & (table.values >= 0) & (table.values <= 200)
    for egg, begin, end in listed:
        inside = (table.seconds >= begin) & ((table.seconds <= end) if end is not None else True)
        for column in np.flatnonzero(table.eggs == egg):
            kept[inside, column] = False
    every = np.union1d(np.unique(eggs), table.eggs[kept.any(axis=0)])
    ours, theirs = np.full((sp.DAY, every.size), -1.0), np.full((sp.DAY, every.size), -1.0)
    at = (seconds - start) * every.size + np.searchsorted(every, eggs)
    ours.reshape(-1)[at] = values
    r, c = np.nonzero(kept)
    theirs[table.seconds[r] - start, np.searchsorted(every, table.eggs[c])] = table.values[r, c]
    a, b = ours >= 0, theirs >= 0
    return day.isoformat(), {
        **row,
        "file_sha256": sha256(path),
        "second": int(kept.sum()),
        "equal": int((a & b & (ours == theirs)).sum()),
        "only_archive": int((a & ~b).sum()),
        "only_second": int((b & ~a).sum()),
        "differ": int((a & b & (ours != theirs)).sum()),
        "twice": int(at.size - np.unique(at).size),
    }


def exclusions(error_list: Path, more: Path | None) -> list[tuple[int, int, int | None]]:
    """GCP's error list, and the arm's rows, as egg, first second and last second taken out."""
    rows = [(x.egg, x.begin, x.end) for x in sp.read_error_list(error_list)]
    for x in json.loads(more.read_text()) if more else []:  # its end is the first second kept
        begin, end = (
            int(datetime.fromisoformat(x[k]).replace(tzinfo=timezone.utc).timestamp()) for k in ("start_utc", "end_utc")
        )
        rows.append((int(x["egg_id"]), begin, end - 1))
    return rows


def differs(row: dict) -> bool:
    if not row["held"]:
        return row["archive"] != 0
    return "not_read" in row or row["archive"] == 0 or any(row[k] for k in DIFFERENCES)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=("primary", "error_list"), required=True)
    for name in ("archive", "raw", "error-list", "not-held", "out"):
        p.add_argument(f"--{name}", type=Path, required=True)
    p.add_argument("--more", type=Path, help="the error-list arm's list, for that arm alone")
    p.add_argument("--commit", required=True, help="the commit this program is at")
    p.add_argument("--first", type=date.fromisoformat, default=FIRST)
    p.add_argument("--last", type=date.fromisoformat, default=LAST)
    p.add_argument("--processes", type=int, default=4)
    a = p.parse_args()
    if (a.more is None) != (a.arm == "primary"):
        raise SystemExit("the arm's list goes with the error-list arm, and with no other")
    if a.out.exists():
        raise SystemExit(f"{a.out} is there already")
    listed = exclusions(a.error_list, a.more)
    with a.not_held.open() as handle:
        gone = {row["day"] for row in csv.DictReader(handle)}
    days = [a.first + timedelta(days=k) for k in range((a.last - a.first).days + 1)]
    jobs = [(d, a.archive, a.raw, listed, d.isoformat() not in gone) for d in days]
    yearly = [f for y in range(a.first.year, a.last.year + 1) if (f := a.archive / f"{y}.parquet").exists()]
    with Pool(a.processes) as pool:
        out = dict(pool.imap_unordered(compare_day, jobs, chunksize=4))
        read = {f.name: h for f, h in zip(yearly, pool.map(sha256, yearly), strict=True)}
    n: Counter = Counter()
    for row in out.values():
        n.update({k: v for k, v in row.items() if type(v) is int})
    n["days compared"] = sum("second" in row for row in out.values())
    n["days not held"] = sum(not row["held"] for row in out.values())
    n["days not read"] = sum("not_read" in row for row in out.values())
    bad = sorted(day for day, row in out.items() if differs(row))
    doc = {
        "program": "whole_archive",
        "program_commit": a.commit,
        "arm": a.arm,
        "error_list_sha256": sha256(a.error_list),
        "more_sha256": sha256(a.more) if a.more else None,
        "parquet_sha256": read,
        "total": n,
        "days_that_differ": bad,
        "days": out,
    }
    a.out.write_text(json.dumps(doc, sort_keys=True) + "\n")
    print(dict(n))
    print("days that differ:", len(bad), bad[:20])


if __name__ == "__main__":
    main()
