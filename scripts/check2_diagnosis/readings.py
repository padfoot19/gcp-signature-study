#!/usr/bin/env python3
"""Each compared event's Z and egg numbers as registered and under every change that causes 1 to 7 try (§11, amendment
2026-12-27). The arithmetic is the second program's; this file only says which changes are made, and in which order.

    python readings.py --registry pred_formal.html --overrides event_window_overrides.json --error-list rotten_eggs_source.txt \\
        --list-arm rotten_eggs_prose_arm.json --list-json rotten_eggs.json --raw RAW --events compared_events.json --out readings.json \\
        [--pages-say cause4.json] [--form FORM_FOLDER] --processes 8

It compares nothing with GCP's values and reads none of them.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from datetime import datetime, timezone
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import second_program as sp

UNSYNCHRONISED = (
    100,
    103,
    107,
    108,
    114,
    1025,
    1026,
)  # §4.2; test_diagnosis.py holds it to the study's own constant
EARLIER, LATER, NONE = (
    (49, 151),
    (54, 146),
    (None, None),
)  # below 50 or above 150; below 55 or above 145; none
QUARTER = 900


def unix(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp())


def extra_rows(arm: Path, listed: Path) -> tuple[sp.ErrorRow, ...]:
    """The rows §8's error-list arm adds to the list. Its end is the first second after the row."""
    key = lambda r: (r["egg_id"], r["start_utc"], r["end_utc"])
    known = {key(r) for r in json.loads(listed.read_text())}
    more = [r for r in json.loads(arm.read_text()) if key(r) not in known]
    return tuple(
        sp.ErrorRow(
            1000 + n, int(r["egg_id"]), unix(r["start_utc"]), unix(r["end_utc"]) - 1, r["reason"]
        )
        for n, r in enumerate(more, 1)
    )


def subsets(items: list) -> list[tuple]:
    return [c for k in range(1, len(items) + 1) for c in combinations(items, k)]


def touching(m: sp.EventMatrix, rows: tuple[sp.ErrorRow, ...]) -> list[sp.ErrorRow]:
    """The rows that cover at least one value of the event's own windows."""
    inside = np.zeros(m.seconds.size, bool)
    for k, (b, e) in enumerate(m.event.windows):
        inside |= (m.window == k) & (m.seconds >= b) & (m.seconds <= e)
    out = []
    for r in rows:
        on = inside & (m.seconds >= r.begin) & ((r.end is None) | (m.seconds <= (r.end or 0)))
        if (m.values[on][:, m.eggs == r.egg] != sp.MISSING).any():
            out.append(r)
    return out


def changes(
    m: sp.EventMatrix, listed: tuple[sp.ErrorRow, ...], extra: tuple[sp.ErrorRow, ...]
) -> list[tuple[int, str, sp.Options]]:
    """Every change the causes try on this event, in the order they are tried: cause, name, options."""
    out: list[tuple[int, str, sp.Options]] = []
    on_list = touching(m, listed)
    left_in = subsets(sorted({r.egg for r in on_list}))
    rows_of = lambda eggs: tuple(r.number for r in on_list if r.egg in eggs)
    for eggs in left_in:
        out.append((1, f"listed eggs left in: {eggs}", sp.Options(ignore_error_rows=rows_of(eggs))))
    for name, (low, high) in (
        ("below 50 or above 150", EARLIER),
        ("below 55 or above 145", LATER),
        ("none", NONE),
    ):
        for eggs in [(), *left_in]:
            what = f"limits {name}" + (f", listed eggs left in: {eggs}" if eggs else "")
            out.append((2, what, sp.Options(low=low, high=high, ignore_error_rows=rows_of(eggs))))
    text = touching(m, extra)
    for rows in subsets(text):
        out.append(
            (
                5,
                f"left out by the page's text: {tuple(r.egg for r in rows)}",
                sp.Options(extra_error_rows=rows),
            )
        )
    if np.isin(UNSYNCHRONISED, m.eggs).any():
        out.append((5, "the unsynchronised eggs left out", sp.Options(drop_eggs=UNSYNCHRONISED)))
        if text:
            out.append(
                (
                    5,
                    "the unsynchronised eggs and all rows of the text left out",
                    sp.Options(drop_eggs=UNSYNCHRONISED, extra_error_rows=tuple(text)),
                )
            )
    if m.recipe == 1:
        out.append(
            (6, "a second divided by the eggs of the window", sp.Options(second_divisor="window"))
        )
    out.append((6, "deviations divided by 7.071", sp.Options(sd=7.071)))
    if m.recipe == 2:
        out.append((6, "the recipe's own formula", sp.Options(block_divisor="block")))
    for name, b, e in (("begin a second earlier", -1, 0), ("begin a second later", 1, 0), ("end a second earlier", 0, -1), ("end a second later", 0, 1),
                       ("an hour earlier", -3600, -3600), ("an hour later", 3600, 3600)):  # fmt: skip
        out.append((7, name, sp.Options(shift_begin=b, shift_end=e)))
    return out


def egg_numbers(m: sp.EventMatrix, listed: tuple[sp.ErrorRow, ...], o: sp.Options) -> list[int]:
    """Our number of eggs by the amendment's eight definitions, in its order."""
    out = []
    for q in (
        o,
        replace(o, ignore_error_rows=tuple(r.number for r in listed), extra_error_rows=()),
    ):
        have = sp._clean(m, listed, q).remaining
        a_second = have.sum(axis=1)
        out += [
            int(have.any(axis=0).sum()),
            int((2 * have.sum(axis=0) >= have.shape[0]).sum()),
            math.floor(a_second.mean() + 0.5),
            int(a_second.max()),
        ]
    return out


def one(m: sp.EventMatrix, listed: tuple[sp.ErrorRow, ...], o: sp.Options) -> dict:
    try:
        r = sp.calculate(m, listed, o)
    except sp.ProblemError as error:
        return {"z": None, "why": str(error)}
    return {"z": r.z, "df": r.df, "eggs": egg_numbers(m, listed, o)}


def together(m: sp.EventMatrix, listed: tuple[sp.ErrorRow, ...], o: sp.Options) -> dict:
    """Recipe #1 on the average over an event's windows, as GCP's page for event 45 describes it.

    The first seconds of all windows make one value, over every window and egg, and so do the second seconds, and so on.
    """
    c = sp._clean(m, listed, o)
    place = c.seconds - np.array([b for b, _ in m.event.windows])[c.window]
    n, total = np.zeros((2, int(place.max()) + 1))
    np.add.at(n, place, c.remaining.sum(axis=1))
    np.add.at(total, place, np.where(c.remaining, c.values - 100, 0).sum(axis=1))
    chi2, df = float((total[n > 0] ** 2 / n[n > 0]).sum() / o.sd**2), int((n > 0).sum())
    return {"z": sp.normal_score(chi2, df)[0], "df": df, "eggs": egg_numbers(m, listed, o)}


def blocks(m: sp.EventMatrix) -> dict[str, dict[str, dict[str, int]]]:
    """{day: {block of the day: {egg: samples in the file}}} for the 15-minute blocks wholly inside a window."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for k, (b, e) in enumerate(m.event.windows):
        for start in range(-(-b // QUARTER) * QUARTER, e - QUARTER + 2, QUARTER):
            rows = (m.window == k) & (m.seconds >= start) & (m.seconds < start + QUARTER)
            n = (m.values[rows] != sp.MISSING).sum(axis=0)
            day = datetime.fromtimestamp(start, timezone.utc).date().isoformat()
            out.setdefault(day, {})[str(start % sp.DAY // QUARTER)] = {
                str(g): int(x) for g, x in zip(m.eggs, n) if x
            }
    return out


def with_pad(event: sp.Event, raw: Path) -> tuple[sp.EventMatrix, list[str]]:
    """The event with an hour before and after, or less where the archive holds no file for the day before or after."""
    notes: list[str] = []
    for pad in (
        (3600, 3600),
        (3600, 1),
        (1, 3600),
        (1, 1),
        (3600, 0),
        (0, 3600),
        (1, 0),
        (0, 1),
        (0, 0),
    ):
        try:
            return sp.read_event(event, raw, pad=pad), notes
        except sp.ProblemError as error:
            if "no file" not in str(error):
                raise
            notes.append(f"pad {pad}: {error}")
    raise sp.ProblemError(f"event {event.id}: {notes[-1]}")


def form_matrix(event: sp.Event, folder: Path) -> sp.EventMatrix | None:
    """The request form's rows for the event's windows, saved as daily files, one folder a window; None if one is missing."""
    parts: list[sp.EventMatrix] = []
    for k, w in enumerate(event.windows):
        f = folder / str(event.id) / str(k)
        if not f.is_dir() or (f / "not_answered").exists():
            return None
        parts.append(sp.read_event(replace(event, windows=(w,)), f))
    eggs = np.unique(np.concatenate([p.eggs for p in parts]))
    values = np.full((sum(p.seconds.size for p in parts), eggs.size), sp.MISSING, np.int32)
    at = 0
    for p in parts:
        values[at : at + p.seconds.size, np.searchsorted(eggs, p.eggs)] = p.values
        at += p.seconds.size
    return replace(
        parts[0], event=event, seconds=np.concatenate([p.seconds for p in parts]), eggs=eggs, values=values,
        window=np.repeat(np.arange(len(parts)), [p.seconds.size for p in parts]), has_row=np.concatenate([p.has_row for p in parts]),
    )  # fmt: skip


def form_differs(m: sp.EventMatrix, f: sp.EventMatrix) -> dict:
    """The form's rows against the daily file's, in the event's windows: rows only one holds, and values that differ."""
    inside = np.concatenate(
        [
            np.flatnonzero((m.window == k) & (m.seconds >= b) & (m.seconds <= e))
            for k, (b, e) in enumerate(m.event.windows)
        ]
    )
    eggs = np.union1d(m.eggs, f.eggs)
    wide = lambda x, v: np.where(
        np.isin(eggs, x.eggs)[None, :],
        v[:, np.minimum(np.searchsorted(x.eggs, eggs), x.eggs.size - 1)],
        sp.MISSING,
    )
    ours, theirs = wide(m, m.values[inside]), wide(f, f.values)
    return {
        "rows_only_in_one": int((m.has_row[inside] != f.has_row).sum()),
        "values_that_differ": int((ours != theirs).sum()),
        "eggs_only_in_form": [
            int(e)
            for e, a, b in zip(eggs, (ours != sp.MISSING).any(0), (theirs != sp.MISSING).any(0))
            if b and not a
        ],
        "eggs_only_in_file": [
            int(e)
            for e, a, b in zip(eggs, (ours != sp.MISSING).any(0), (theirs != sp.MISSING).any(0))
            if a and not b
        ],
    }


def paged(event: sp.Event, say: dict) -> tuple[sp.Event, sp.Options]:
    """The event as its own page describes the calculation."""
    w = tuple((unix(a), unix(b)) for a, b in say["windows"]) if "windows" in say else event.windows
    new = replace(event, windows=w)
    if "recipe_cell" in say:
        new = replace(
            new, recipe_cell=say["recipe_cell"], resolution=say.get("resolution", event.resolution)
        )
    return new, sp.Options(drop_eggs=tuple(say.get("drop_eggs", ())))


def read(job: tuple) -> tuple[int, dict]:
    event, raw, listed, extra, say, form = job
    m, notes = with_pad(event, raw)
    out = {
        "kind": m.recipe,
        "as registered": one(m, listed, sp.Options()),
        "changes": [],
        "blocks": blocks(m),
        "notes": notes,
    }
    for cause, name, o in changes(m, listed, extra):
        out["changes"].append({"cause": cause, "name": name, **one(m, listed, o)})
    if say:
        new, o = paged(event, say)
        out["changes"].append(
            {
                "cause": 4,
                "name": f"as the page says: {say['quote']}",
                **(together if say.get("together") else one)(sp.read_event(new, raw), listed, o),
            }
        )
    f = form_matrix(event, form) if form else None
    if f is not None:
        out["form"] = form_differs(m, f)
        if out["form"]["rows_only_in_one"] or out["form"]["values_that_differ"]:
            out["changes"].append(
                {"cause": 3, "name": "the request form's rows", **one(f, listed, sp.Options())}
            )
    out["changes"].sort(key=lambda c: c["cause"])  # stable: within a cause the order above stands
    return event.id, out


def main() -> None:
    p = argparse.ArgumentParser()
    for name in (
        "registry",
        "overrides",
        "error-list",
        "list-arm",
        "list-json",
        "raw",
        "events",
        "out",
    ):
        p.add_argument(f"--{name}", required=True, type=Path)
    p.add_argument("--pages-say", type=Path)
    p.add_argument("--form", type=Path)
    p.add_argument("--processes", type=int, default=4)
    a = p.parse_args()
    ids = json.loads(a.events.read_text())
    ids = ids["events"] if isinstance(ids, dict) else ids
    events = sp.load_events(a.registry, a.overrides)
    listed, extra = sp.read_error_list(a.error_list), extra_rows(a.list_arm, a.list_json)
    say = json.loads(a.pages_say.read_text()) if a.pages_say else {}
    jobs = [(events[i], a.raw, listed, extra, say.get(str(i)), a.form) for i in ids]
    jobs.sort(key=lambda j: -sum(e - b for b, e in j[0].windows))
    with Pool(a.processes) as pool:
        out = dict(pool.imap_unordered(read, jobs))
    a.out.write_text(json.dumps({str(i): out[i] for i in ids}, sort_keys=True) + "\n")
    print(len(out), "events,", sum(len(v["changes"]) for v in out.values()), "changes tried")


if __name__ == "__main__":
    main()
