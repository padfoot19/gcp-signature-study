#!/usr/bin/env python3
"""GCP's daily tables against the daily files (§11, amendment 2026-12-27): egg numbers and samples in 15-minute blocks.

    python tables.py fetch --readings readings.json --listings FOLDER --out TABLES
    python tables.py compare --readings readings.json --tables TABLES --out tables.json

GCP describes the table at data_access.orig.html: for each egg and each 15-minute segment "the number of 'ones' in a given number of
samples, and an unsigned Z-score", where the column called "Trials" is the number of bits, 200 a sample. Only the egg
numbers and the "Trials" columns are read. A table of another shape stops the program.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://global-mind.org/data/eggsummary"
AGENT = "Mozilla/5.0 (compatible; documentation reader)"
BITS = 200
DIFFERS = 9  # samples in a block: 1% of its 900


class Problem(Exception):
    pass


class _Tables(HTMLParser):
    """Every table as a grid of cell texts, a cell that spans several columns standing in each of them."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self.open: list[list[list[str]]] = []
        self.cell: list[str] | None = None
        self.span = 1

    def _close_cell(self) -> None:
        if self.cell is not None and self.open and self.open[-1]:
            self.open[-1][-1] += [re.sub(r"\s+", " ", "".join(self.cell)).strip()] * self.span
        self.cell = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self._close_cell()
            self.open.append([])
            self.tables.append(self.open[-1])
        elif tag == "tr" and self.open:
            self._close_cell()
            self.open[-1].append([])
        elif tag in ("td", "th") and self.open:
            self._close_cell()
            if not self.open[-1]:
                self.open[-1].append([])
            span = dict(attrs).get("colspan") or "1"
            self.cell, self.span = [], int(span) if span.isdigit() else 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr"):
            self._close_cell()
        elif tag == "table" and self.open:
            self._close_cell()
            self.open.pop()

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)


def samples(page: str) -> dict[int, dict[int, int]]:
    """{block of the day: {egg: samples}} from the one table with a "Trials" column under egg numbers."""
    parser = _Tables()
    parser.feed(page)
    parser.close()
    found = []
    for grid in parser.tables:
        for k, row in enumerate(grid):
            if any(c.lower() == "trials" for c in row) and k:
                found.append((grid, k))
                break
    if len(found) != 1:
        raise Problem(f"{len(found)} tables with a 'Trials' column under another row, not one")
    grid, k = found[0]
    labels, above = grid[k], grid[k - 1]
    shift = len(labels) - len(above)
    if shift > 0:
        raise Problem("the row of egg numbers is shorter than the row of labels")
    shift = -shift if labels and labels[0].lower() == "trials" else 0
    columns = {}
    for c, name in enumerate(labels):
        m = re.fullmatch(r"(?:egg\s*)?(\d+)", above[c + shift], re.I)
        if name.lower() == "trials" and m:
            if int(m[1]) in columns:
                raise Problem(f"egg {m[1]} has two 'Trials' columns")
            columns[int(m[1])] = c + shift
    if not columns:
        raise Problem("no egg number stands over a 'Trials' column")
    out: dict[int, dict[int, int]] = {}
    for row in grid[k + 1 :]:
        m = re.match(r"(\d\d):(00|15|30|45)(?::00)?\b", row[0]) if row else None
        if m is None:
            continue
        b = int(m[1]) * 4 + int(m[2]) // 15
        if b in out or b > 95:
            raise Problem(f"block {row[0]!r} stands twice or is not of a day")
        out[b] = {}
        for egg, c in columns.items():
            text = row[c].replace(",", "") if c < len(row) else ""
            if text in ("", "-", "\u2014", "\u00a0"):
                continue
            if not text.isdigit() or int(text) % BITS:
                raise Problem(f"block {row[0]!r}, egg {egg}: {text!r} is not a number of bits")
            if int(text):
                out[b][egg] = int(text) // BITS
    if len(out) != 96:
        raise Problem(f"{len(out)} blocks, not 96")
    if max((n for v in out.values() for n in v.values()), default=0) > 900:
        raise Problem("a block with more than 900 samples")
    return out


def compare(ours: dict[str, dict[str, int]], theirs: dict[int, dict[int, int]]) -> list[dict]:
    """The blocks that differ: an egg with samples in one and none in the other, or 9 samples apart or more."""
    out = []
    for b, have in ours.items():
        his = theirs[int(b)]
        for egg in sorted({int(e) for e in have} | set(his)):
            x, y = have.get(str(egg), 0), his.get(egg, 0)
            if (x == 0) != (y == 0) or abs(x - y) >= DIFFERS:
                out.append({"block": int(b), "egg": egg, "file": x, "table": y})
    return out


def listed(folder: Path) -> set[str]:
    return {
        d
        for f in folder.iterdir()
        for d in re.findall(
            r'href="summary-(\d{4}-\d\d-\d\d)\.html"', f.read_text("utf-8", "replace")
        )
    }


def get(url: str, tries: int = 3) -> bytes:
    for k in range(tries):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=60
            ) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError) as error:
            if k == tries - 1:
                raise Problem(f"{url}: {error}") from error
            time.sleep(5)
    raise AssertionError


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("fetch", "compare"))
    p.add_argument("--readings", type=Path, required=True)
    p.add_argument("--listings", type=Path)
    p.add_argument("--tables", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    events = json.loads(a.readings.read_text())
    if a.what == "fetch":
        a.out.mkdir(exist_ok=True)
        days = sorted({d for v in events.values() for d in v["blocks"]} & listed(a.listings))
        for d in days:
            f = a.out / f"summary-{d}.html"
            if not f.exists():
                f.write_bytes(get(f"{SITE}/{d[:4]}/summary-{d}.html"))
                time.sleep(0.5)
        print(len(days), "tables")
        return
    out, read = {}, {}
    for e, v in events.items():
        row: dict = {"days_without_table": [], "differs": []}
        for d, ours in v["blocks"].items():
            f = a.tables / f"summary-{d}.html"
            if not f.exists():
                row["days_without_table"].append(d)
                continue
            if d not in read:
                try:
                    read[d] = samples(f.read_text("utf-8", "replace"))
                except Problem as error:
                    raise Problem(f"{f.name}: {error}") from error
            row["differs"] += [{"day": d, **x} for x in compare(ours, read[d])]
        out[e] = row
    a.out.write_text(json.dumps(out, sort_keys=True) + "\n")
    print(
        f"{len(read)} tables read; {sum(bool(r['differs']) for r in out.values())} of {len(out)} events differ"
    )


if __name__ == "__main__":
    main()
