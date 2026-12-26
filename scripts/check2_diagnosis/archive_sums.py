#!/usr/bin/env python3
"""Test 1's other side: each egg's count and sum of values in each compared event's windows, from the cleaned archive that
check 2 read. Runs in the study's environment at the commit check 2 ran at. Reads only the rows inside the windows.

    python archive_sums.py --archive ARCHIVE --registry pred_formal.html --events compared_events.json --out archive_sums.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

from gcpsig.acquisition.registry import load_event_registry


def sums(archive: Path, windows: list, joined: bool) -> dict[int, list[int]]:
    """{egg: [count, sum]}. Joined: a second in two windows counts twice; else once."""
    out: dict[int, list[int]] = {}
    spans = sorted(windows)
    if not joined:
        merged = [list(spans[0])]
        for a, b in spans[1:]:
            if a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        spans = merged
    for a, b in spans:
        for year in range(a.year, b.year + 1):
            t = pq.read_table(
                archive / f"{year}.parquet",
                columns=["egg_id", "trial_sum"],
                filters=[("timestamp", ">=", a), ("timestamp", "<=", b)],
                partitioning=None,
            )
            x = pc.cast(t["trial_sum"], "float64")
            t = t.filter(pc.and_(pc.is_valid(x), pc.invert(pc.fill_null(pc.is_nan(x), True))))
            g = t.group_by("egg_id").aggregate([("trial_sum", "count"), ("trial_sum", "sum")])
            for e, n, s in zip(
                *(g[c].to_pylist() for c in ("egg_id", "trial_sum_count", "trial_sum_sum"))
            ):
                if float(s) != int(s):
                    raise SystemExit(f"egg {e}: a sum that is not whole")
                have = out.setdefault(int(e), [0, 0])
                have[0] += int(n)
                have[1] += int(s)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    for name in ("archive", "registry", "events", "out"):
        p.add_argument(f"--{name}", required=True, type=Path)
    a = p.parse_args()
    ids = json.loads(a.events.read_text())
    ids = ids["events"] if isinstance(ids, dict) else ids
    reg = {e.id: e for e in load_event_registry(a.registry).events}
    out = {}
    for i in ids:
        w = reg[i].windows
        out[str(i)] = {
            "joined": sums(a.archive, w, True),
            "once": sums(a.archive, w, False) if len(w) > 1 else None,
            "windows": [[str(x), str(y)] for x, y in w],
        }
    a.out.write_text(json.dumps(out, sort_keys=True) + "\n")
    print(len(out), "events")


if __name__ == "__main__":
    main()
