#!/usr/bin/env python3
"""GCP's data request form (§11, amendment 2026-12-27): asked for given events' windows, its answers saved as daily files.

    python form.py --registry pred_formal.html --overrides event_window_overrides.json --events 3,41,96 --out FORM

Each window's answer goes to FORM/<event>/<window>/basketdata-<day>.csv.gz, one a UTC day, in the layout of the daily files
(basket_CSV_v2.html is the format of both). A window it returns nothing for is asked for twice more; then the file
`not_answered` stands in its folder. readings.py compares the answers with the daily files, row by row.
"""

from __future__ import annotations

import argparse
import gzip
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import second_program as sp

FORM = "https://global-mind.org/cgi-bin/eggdatareq.py"
AGENT = "Mozilla/5.0 (compatible; documentation reader)"


def pieces(begin: int, end: int) -> list[tuple[date, str, str]]:
    """A window cut at midnight UTC: day, first and last second of the day as the form takes them."""
    out = []
    a = begin
    while a <= end:
        b = min(end, a - a % sp.DAY + sp.DAY - 1)
        clock = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%H:%M:%S")
        out.append((datetime.fromtimestamp(a, timezone.utc).date(), clock(a), clock(b)))
        a = b + 1
    return out


def address(day: date, first: str, last: str) -> str:
    q = {
        "z": 1,
        "year": day.year,
        "month": day.month,
        "day": day.day,
        "stime": first,
        "etime": last,
    }
    return FORM + "?" + urllib.parse.urlencode(q)


def ask(url: str) -> bytes | None:
    """The answer, unpacked; None where nothing that holds a data row comes back in three tries."""
    for k in range(3):
        if k:
            time.sleep(10)
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=120
            ) as r:
                body = r.read()
        except (urllib.error.URLError, TimeoutError):
            continue
        if body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        if b"\n13," in body:
            return body.replace(b"\r\n", b"\n")
    return None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--overrides", type=Path, required=True)
    p.add_argument("--events", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    events = sp.load_events(a.registry, a.overrides)
    for i in (int(x) for x in a.events.split(",")):
        for k, (b, e) in enumerate(events[i].windows):
            f = a.out / str(i) / str(k)
            if f.is_dir():
                continue
            answers = [(d, ask(address(d, x, y))) for d, x, y in pieces(b, e)]
            f.mkdir(parents=True)
            if any(body is None for _, body in answers):
                (f / "not_answered").write_text("nothing in three tries\n")
                print(f"event {i}, window {k + 1}: not answered")
                continue
            for d, body in answers:
                (f / f"basketdata-{d.isoformat()}.csv.gz").write_bytes(
                    gzip.compress(body or b"", mtime=0)
                )
            time.sleep(1)


if __name__ == "__main__":
    main()
