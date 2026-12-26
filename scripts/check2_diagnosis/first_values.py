#!/usr/bin/env python3
"""GCP's first value of each compared event, by §11's rules (amendment 2026-12-27). Nothing of ours is read here.

Events 1 to 175: the Z of GCP's original results table. 176 to 316: the event's own page, read twice; a value stands only
where both readers' figures give the same. 317 on: the results table held for check 2. GCP's number of eggs is the same
table's, and for 176 to 316 the results table's. The results table and the registry number a few events differently;
the study's committed list (configs/published_results_correspondence.json) says which, as check 2 reads it.

    python first_values.py --original results.orig.html --results results.html --pages given/pages \\
        --reader1 reader1/answers.json --reader2 reader2/answers.json --events compared_events.json \\
        --correspondence ../../configs/published_results_correspondence.json --out first_values.json

A first value is written as an interval of Z, [low, high]: every Z that matches it. That is 0.0005 either side of GCP's
figure turned into Z, or half a unit of its last printed digit where that is coarser.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from pathlib import Path

from scipy import stats

HALF = 0.0005  # equal in the third decimal of Z
FIXES = 0.005  # a page's figure is used when it fixes Z to within this
EPS = 1e-9
NUMBER = re.compile(r"[-+]?(?:\d+(?:,\d{3})*|\d*)(?:\.\d*)?")


class Problem(Exception):
    pass


def number(text: str) -> tuple[float, float] | None:
    """A printed number and half a unit of its last digit; None where the text is not one plain number."""
    t = text.strip().replace("\u2212", "-").replace("\u2013", "-").replace(" ", "")
    if not NUMBER.fullmatch(t) or not re.search(r"\d", t):
        return None
    t = t.replace(",", "")
    decimals = len(t.split(".")[1]) if "." in t else 0
    return float(t), 0.5 * 10.0**-decimals


def z_interval(kind: str, value: str, df: str | None = None) -> tuple[float, float, float] | None:
    """(Z, low, high): the printed figure as Z, and its rounding interval in Z. None where it fixes no Z."""
    x = number(value)
    if x is None:
        return None
    v, h = x
    if kind == "z":
        return v, v - h, v + h
    if kind == "p":
        if not 0 < v < 1 or v - h <= 0 or v + h >= 1:
            return None
        return tuple(float(stats.norm.isf(p)) for p in (v, v + h, v - h))
    if kind == "chi2":
        d = number(df) if df else None
        if d is None or d[0] < 1 or d[0] != int(d[0]) or v <= h:
            return None
        return tuple(float(stats.norm.isf(stats.chi2.sf(c, int(d[0])))) for c in (v, v - h, v + h))
    raise Problem(f"a figure of kind {kind!r}")


def widened(i: tuple[float, float, float]) -> tuple[float, float]:
    return min(i[1], i[0] - HALF), max(i[2], i[0] + HALF)


def used(figures: list[dict]) -> tuple[list[dict], list[int]]:
    """The figures that count, as intervals of Z, and the degrees of freedom the source gives.

    Those that fix Z to within 0.005 count: the closest, and any other that does not agree with it within the rounding.
    """
    found, dfs = [], set()
    for f in figures:
        if f["kind"] == "chi2" and f.get("df") and (d := number(str(f["df"]))) is not None:
            dfs.add(int(d[0]))
        i = z_interval(f["kind"], f["value"], f.get("df"))
        if i is not None and (i[2] - i[1]) / 2 <= FIXES + EPS:
            found.append((i[2] - i[1], i, f["kind"]))
    found.sort(key=lambda t: (t[0], t[1]))
    keep: list[tuple[tuple[float, float, float], str]] = []
    for _, i, kind in found:
        if all(i[2] < k[1] - EPS or i[1] > k[2] + EPS for k, _ in keep):
            keep.append((i, kind))
    out = []
    for i, kind in keep:
        low, high = widened(i)
        out.append({"z": i[0], "low": low, "high": high, "from": kind})
    return out, sorted(dfs)


def eggs_cell(text: str) -> dict:
    """GCP's number of eggs as printed: one number, two (either, or any between), or one with a '+' (that or above)."""
    t = text.strip()
    n = [int(x) for x in re.findall(r"\d+", t)]
    if not n:
        return {"text": t, "low": None, "high": None}
    if len(n) == 1:
        return {"text": t, "low": n[0], "high": None if "+" in t else n[0], "open": "+" in t}
    if len(n) == 2:
        return {"text": t, "low": min(n), "high": max(n)}
    raise Problem(f"an egg cell with {len(n)} numbers: {t!r}")


def table_rows(page: str) -> list[list[str]]:
    clean = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    page = re.sub(r"(?s)<!--.*?-->", " ", page)
    return [
        [clean(x) for x in re.split(r"(?i)<t[dh]\b[^>]*>", r)[1:]]
        for r in re.split(r"(?i)<tr\b[^>]*>", page)[1:]
    ]


def original_table(page: str) -> dict[int, tuple[str, str]]:
    """Row n of GCP's original table is event n: title, (who,) eggs, resolution, Z, p."""
    rows = [c for c in table_rows(page) if len(c) == 6 and c[4] != "Z-score"]
    return {n: (c[4], c[2]) for n, c in enumerate(rows, 1)}


def results_table(page: str) -> dict[int, tuple[str, str]]:
    """The results table: number, title, date, who, eggs, resolution, Z, p. The number may carry a '~'."""
    out: dict[int, tuple[str, str]] = {}
    for c in table_rows(page):
        m = re.fullmatch(r"~?\s*(\d+)\s*~?", c[0]) if len(c) == 8 else None
        if m:
            if int(m[1]) in out:
                raise Problem(f"event {m[1]} stands twice in the results table")
            out[int(m[1])] = (c[6], c[4])
    return out


def by_registry(table: dict[int, tuple[str, str]], c: dict) -> dict[int, tuple[str, str]]:
    """The results table's rows by the registry's numbers. A row whose event the registry does not hold is left out."""
    to = {x["table"]: x["registry"] for x in c["renumbered"]}
    gone = {x["table"] for x in c["published_without_registry_row"]}
    if missing := (set(to) | gone) - set(table):
        raise Problem(f"the results table has no row {sorted(missing)}")
    out: dict[int, tuple[str, str]] = {}
    for n, cells in table.items():
        if n in gone:
            continue
        if to.get(n, n) in out:
            raise Problem(f"two rows of the results table are event {to.get(n, n)}")
        out[to.get(n, n)] = cells
    return out


def from_table(cell: str) -> list[dict]:
    i = z_interval("z", cell)
    if i is None:
        return []
    low, high = widened(i)
    return [{"z": i[0], "low": low, "high": high, "from": "z"}]


def check_quotes(answers: dict, pages: Path) -> list[str]:
    """Every quote stands on its page, and every value in its quote."""
    flat = lambda s: re.sub(r"\s+", " ", s).strip()
    wrong = []
    for e, a in answers.items():
        page = flat((pages / f"{e}.txt").read_text(encoding="utf-8"))
        for f in a["figures"]:
            if flat(f["quote"]) not in page or f["value"] not in f["quote"]:
                wrong.append(e)
        for o in a["other_calculation"]:
            if flat(o["quote"]) not in page:
                wrong.append(e)
    return sorted(set(wrong), key=int)


def same(a: tuple[list[dict], list[int]], b: tuple[list[dict], list[int]]) -> bool:
    key = lambda u: (
        [(round(x["low"], 9), round(x["high"], 9)) for x in sorted(u[0], key=lambda x: x["z"])],
        u[1],
    )
    return key(a) == key(b)


def build(
    events: list[int], original: str, results: str, reader1: dict, reader2: dict, numbers: dict
) -> dict:
    first, table = original_table(original), by_registry(results_table(results), numbers)
    out = {}
    for e in events:
        row: dict = {"values": [], "df": [], "why_none": None}
        if e <= 175:
            row["values"], row["source"] = from_table(first[e][0]), "original table"
            row["eggs"] = eggs_cell(first[e][1])
            if not row["values"]:
                row["why_none"] = "the table gives no Z"
        elif e <= 316:
            row["source"], row["eggs"] = "event page", eggs_cell(table[e][1])
            a, b = (r.get(str(e)) for r in (reader1, reader2))
            if a is None or b is None:
                row["why_none"] = "no page"
            else:
                u, v = used(a["figures"]), used(b["figures"])
                if not same(u, v):
                    row["why_none"] = "the two readers differ"
                elif not u[0]:
                    row["why_none"] = "the page gives no figure that fixes Z to within 0.005"
                else:
                    row["values"], row["df"] = u
        else:
            row["values"], row["source"] = from_table(table[e][0]), "results table"
            row["eggs"] = eggs_cell(table[e][1])
            if not row["values"]:
                row["why_none"] = "the table gives no Z"
        out[str(e)] = row
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    for name in (
        "original",
        "results",
        "pages",
        "reader1",
        "reader2",
        "events",
        "correspondence",
        "out",
    ):
        p.add_argument(f"--{name}", required=True, type=Path)
    a = p.parse_args()
    events = json.loads(a.events.read_text())
    events = events["events"] if isinstance(events, dict) else events
    r1, r2 = json.loads(a.reader1.read_text()), json.loads(a.reader2.read_text())
    for name, r in (("reader 1", r1), ("reader 2", r2)):
        if wrong := check_quotes(r, a.pages):
            raise Problem(
                f"{name}: a quote is not on the page, or a value not in its quote: events {wrong}"
            )
    numbers = json.loads(a.correspondence.read_text())
    if numbers["snapshot_sha256"] != hashlib.sha256(a.results.read_bytes()).hexdigest():
        raise Problem("the list of renumbered rows is not of this results table")
    out = build(
        events,
        a.original.read_text("utf-8", "replace"),
        a.results.read_text("utf-8", "replace"),
        r1,
        r2,
        numbers,
    )
    inputs = {
        n: hashlib.sha256(getattr(a, n).read_bytes()).hexdigest()
        for n in ("original", "results", "reader1", "reader2", "correspondence")
    }
    a.out.write_text(
        json.dumps({"inputs_sha256": inputs, "events": out}, indent=1, sort_keys=True) + "\n"
    )
    none = {e: v["why_none"] for e, v in out.items() if not v["values"]}
    print(f"{len(out)} events, {len(out) - len(none)} with a first value; without: {none}")
    print("sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
