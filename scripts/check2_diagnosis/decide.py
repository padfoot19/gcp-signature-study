#!/usr/bin/env python3
"""§11's rules applied (amendment 2026-12-27): which events match GCP's first value, which causes are accepted, the three tests.

    python decide.py --verdict phase1_reproduction.json --first first_values.json --readings readings.json \\
        --second second.json --archive-sums archive_sums.json --tables tables.json --hand hand68.json --out record.json

Without --tables or --hand the parts that rest on them are reported as not done, and the tests are not met.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import fisher_exact, hypergeom, poisson

PERIODS = (
    ("1998-1999", 1998, 1999),
    ("2000-2005", 2000, 2005),
    ("2006-2009", 2006, 2009),
    ("2010-2015", 2010, 2015),
)
MOVES = tuple(s * k for k in (2, 5, 10, 20) for s in (1, -1))  # in widths of the match
LEAST, CHANCE = 5, 1e-3
COVER = 0.8
FEW = 10
OWN_MARK = ("2000-2005", "2010-2015")
OWN_FORMULA = "the recipe's own formula"
KNOWN_DEPARTURES = {96, 110, 241}
OVERRIDES = {25, 72, 223, 274, 350, 351, 392, 488, 505}
EPS = 1e-9


def period(year: int) -> str:
    return next(n for n, a, b in PERIODS if a <= year <= b)


def matches(z: float | None, df: int | None, first: dict, move: int = 0) -> bool:
    if z is None or (first["df"] and df not in first["df"]):
        return False
    for v in first["values"]:
        by = move * (v["high"] - v["low"])
        if v["low"] + by - EPS <= z <= v["high"] + by + EPS:
            return True
    return False


def by_chance(x: int, mean: float) -> float:
    """The chance of x or more in a Poisson count of this mean."""
    return float(poisson.sf(x - 1, mean)) if mean > 0 else (0.0 if x > 0 else 1.0)


def search(events: list[dict], changes_of, move: int = 0, turned: bool = False) -> list[int]:
    """The events with a change that matches: against first values moved, or with every change in our value reversed in sign."""
    out = []
    for e in events:
        for c in changes_of(e):
            z = None if c["z"] is None else 2 * e["z"] - c["z"] if turned else c["z"]
            if matches(z, c.get("df"), e["first"], move):
                out.append(e["id"])
                break
    return out


def try_cause(events: list[dict], changes_of) -> dict:
    x = len(search(events, changes_of))
    moved = float(np.mean([len(search(events, changes_of, m)) for m in MOVES]))
    turned = len(search(events, changes_of, turned=True))
    p = by_chance(x, max(moved, turned))
    return {
        "tried_on": len(events),
        "matches": x,
        "by_moves": moved,
        "reversed": turned,
        "p": p,
        "accepted": x >= LEAST and p < CHANCE,
    }


def causes(events: list[dict]) -> dict:
    """Causes 1 to 7 in order, each on the events that match neither as registered nor under one accepted before."""
    left = [e for e in events if e["first"]["values"] and not e["matched"]]
    out = {}
    for k in range(1, 8):
        of = lambda e, k=k: [c for c in e["changes"] if c["cause"] == k]
        got = try_cause(left, of)
        if k == 4:
            got["accepted"] = "each event by itself"
        if k == 6:
            got["own_formula_by_itself"] = try_cause(
                left, lambda e: [c for c in e["changes"] if c["name"] == OWN_FORMULA]
            )
        if got["accepted"]:
            for e in left:
                hit = next((c for c in of(e) if matches(c["z"], c.get("df"), e["first"])), None)
                if hit:
                    e["matched"], e["eggs"] = f"cause {k}: {hit['name']}", hit["eggs"]
            left = [e for e in left if not e["matched"]]
        out[str(k)] = got
    return out


def accepted(tried: dict) -> set[int]:
    return {int(k) for k, v in tried.items() if v["accepted"]}


def first_test(second: dict, archive: dict, pipeline: dict[int, float]) -> dict:
    """The second program against the cleaned archive and the pipeline's Z, on every event."""
    bad: dict[str, list[str]] = {}
    theirs = {e["event"]: e for e in second["events"]}
    for i, z in pipeline.items():
        why = []
        s, a = theirs.get(i), archive.get(str(i))
        if s is None or a is None:
            bad[str(i)] = ["missing"]
            continue
        for key, n, t in (("joined", "count", "sum"), ("once", "count_once", "sum_once")):
            if a[key] is None:
                continue
            his, ours = (
                {g["egg"]: (g[n], g[t]) for g in s["eggs"]},
                {int(g): tuple(v) for g, v in a[key].items()},
            )
            why += [
                f"egg {g} ({key}): archive {ours.get(g)}, second program {his.get(g)}"
                for g in sorted(set(his) | set(ours))
                if his.get(g) != ours.get(g)
            ]
        if not abs(s["z"] - z) <= 1e-6:
            why.append(f"Z: pipeline {z!r}, second program {s['z']!r}")
        if why:
            bad[str(i)] = why
    return {"events": len(pipeline), "differ": bad, "met": not bad and len(pipeline) == 445}


def second_test(events: list[dict], tried: dict, hand: dict | None) -> dict:
    ok = accepted(tried)
    of = lambda e: [{"z": e["z"], "df": e["df"]}] + [c for c in e["changes"] if c["cause"] in ok]
    out: dict = {"a": {}, "b": hand}
    for name, *_ in PERIODS:
        those = [e for e in events if e["period"] == name and e["first"]["values"]]
        x = sum(bool(e["matched"]) for e in those)
        mean = float(np.mean([len(search(those, of, m)) for m in MOVES]))
        p = by_chance(x, mean)
        out["a"][name] = {
            "with_first_value": len(those),
            "matches": x,
            "by_moves": mean,
            "p": p,
            "met": x >= LEAST and p < CHANCE,
        }
    out["met"] = all(v["met"] for v in out["a"].values()) and bool(hand and hand["met"])
    return out


def agrees(cell: dict, n: int) -> bool:
    if cell["low"] is None:
        return True  # GCP gives no number, so none that differs
    return cell["low"] <= n and (cell["high"] is None or n <= cell["high"])


def third_test(events: list[dict], tables: dict | None) -> dict:
    tables_tell = bool(tables) and any(v["differs"] for v in (tables or {}).values())
    out: dict = {
        "tables_read_beside": tables_tell if tables is not None else "not done",
        "periods": {},
    }
    pmf, seen, marks = np.ones(1), 0, []
    for name, *_ in PERIODS:
        those = [e for e in events if e["period"] == name and e["first"]["values"]]
        match, miss = [e for e in those if e["matched"]], [e for e in those if not e["matched"]]
        score = [
            sum(
                agrees(e["first"]["eggs"], e["eggs"][d])
                for e in match
                if e["first"]["eggs"]["low"] is not None
            )
            for d in range(8)
        ]
        best = int(np.argmax(score))
        for e in those:
            e["our_eggs"], e["eggs_differ"] = (
                e["eggs"][best],
                not agrees(e["first"]["eggs"], e["eggs"][best]),
            )
            e["table_differs"] = bool(tables_tell and tables and tables[str(e["id"])]["differs"])
            e["shows"] = e["eggs_differ"] or e["table_differs"]
        a, b = sum(e["shows"] for e in miss), sum(e["shows"] for e in match)
        row = {
            "definition": best + 1,
            "agree_by_definition": score,
            "matches": len(match),
            "of_them_show": b,
            "others": len(miss),
            "of_others_show": a,
        }
        if name != PERIODS[0][0] and len(miss) >= FEW:
            row["half"] = 2 * a >= len(miss)
            marks.append(row["half"])
            if name in OWN_MARK:
                row["p"] = float(
                    fisher_exact([[a, len(miss) - a], [b, len(match) - b]], alternative="greater")[
                        1
                    ]
                )
                marks.append(row["p"] < 0.05)
            pmf = np.convolve(
                pmf, hypergeom.pmf(np.arange(len(match) + 1), len(those), a + b, len(match))
            )
            seen += b
        out["periods"][name] = row
    if len(pmf) > 1:
        out["p_together"] = float(pmf[: seen + 1].sum())
        marks.append(out["p_together"] < 1e-3)
    out["met"] = all(marks) and tables is not None
    return out


def by_hand(hand: dict, second: dict) -> dict:
    """Test 2 (b): the window and recipe read again by hand, against those both programs used."""
    theirs = {e["event"]: e for e in second["events"]}
    must = {
        i
        for i, e in theirs.items()
        if (y := int(e["windows"][0][0][:4])) < 2000
        or len(e["windows"]) > 1
        or i in OVERRIDES
        or (y >= 2000 and e["seconds_in_windows"] < 3600)
    }
    read = {int(k): v for k, v in hand.items()}
    wrong = {
        str(i): {
            "by_hand": read.get(i),
            "used": {"windows": theirs[i]["windows"], "recipe": theirs[i]["recipe"]},
        }
        for i in sorted(must)
        if i not in read
        or [list(w) for w in read[i]["windows"]] != [list(w) for w in theirs[i]["windows"]]
        or read[i]["recipe"] != theirs[i]["recipe"]
    }
    return {
        "events": len(must),
        "differ": wrong,
        "known_departures": sorted(KNOWN_DEPARTURES),
        "met": len(must) == 68 and not set(wrong) - {str(i) for i in KNOWN_DEPARTURES},
    }


def kinds(e: dict, s: dict) -> list[str]:
    t = s["seconds_in_windows"]
    days = {w[k][:10] for w in s["windows"] for k in (0, 1)}
    out = [
        "under 1 h"
        if t < 3600
        else "1 to 6 h"
        if t < 21600
        else "6 to 24 h"
        if t < 86400
        else "24 h or more",
        f"recipe {s['recipe']}",
    ]
    return (
        out
        + ["two or more UTC days"] * (len(days) > 1)
        + ["several windows"] * (len(s["windows"]) > 1)
        + ["override"] * (e["id"] in OVERRIDES)
    )


def decide(
    pipeline: dict[int, float],
    first: dict,
    readings: dict,
    second: dict,
    archive: dict,
    tables: dict | None,
    hand: dict | None,
) -> dict:
    windows = {e["event"]: e for e in second["events"]}
    events = []
    for i, z in pipeline.items():
        r, f = readings[str(i)], first[str(i)]
        g = r["as registered"]
        e = {
            "id": i,
            "period": period(int(windows[i]["windows"][0][0][:4])),
            "z": z,
            "df": g["df"],
            "eggs": g["eggs"],
            "first": f,
            "changes": r["changes"],
        }
        e["matched"] = "as registered" if matches(z, g["df"], f) else ""
        e["kinds"] = kinds(e, windows[i])
        events.append(e)
    as_registered = sum(bool(e["matched"]) for e in events)
    tried = causes(events)
    cover = {
        n: [
            sum(bool(e["first"]["values"]) for e in events if e["period"] == n),
            sum(e["period"] == n for e in events),
        ]
        for n, *_ in PERIODS
    }
    enough = all(a >= COVER * b for a, b in cover.values())
    t1, t2, t3 = (
        first_test(second, archive, pipeline),
        second_test(events, tried, by_hand(hand, second) if hand else None),
        third_test(events, tables),
    )
    t2["met"], t3["met"] = t2["met"] and enough, t3["met"] and enough
    have = [e for e in events if e["first"]["values"]]
    root = math.sqrt(max(len(have), 1))
    gap = lambda those: sum(e["z"] - e["first"]["values"][0]["z"] for e in those) / root
    table = {
        k: [
            sum(bool(e["matched"]) for e in have if k in e["kinds"]),
            sum(k in e["kinds"] for e in have),
        ]
        for k in sorted({k for e in have for k in e["kinds"]})
    }
    faults = [n for n, bad in (("test 1", not t1["met"]), ("cause 6, the recipe's own formula", tried["6"]["accepted"] and tried["6"]["own_formula_by_itself"]["accepted"]),
                               ("cause 7: whose it is rests on the registry's window", tried["7"]["accepted"]), ("reading by hand", bool(hand) and not t2["b"]["met"])) if bad]  # fmt: skip
    return {
        "first_values_a_period": cover,
        "enough_first_values": enough,
        "as_registered": as_registered,
        "causes": tried,
        "test_1": t1,
        "test_2": t2,
        "test_3": t3,
        "all_three_met": t1["met"] and t2["met"] and t3["met"],
        "to_look_at_as_a_fault": faults,
        "composites_over_first_values": {"n": len(have), "pipeline": sum(e["z"] for e in have) / root, "gcp_first": sum(e["first"]["values"][0]["z"] for e in have) / root},
        "gap_neither_match_nor_difference": gap([e for e in have if not e["matched"] and not e["shows"]]),
        "matches_by_kind": table,
        "events": {str(e["id"]): {k: v for k, v in e.items() if k not in ("id", "changes")} for e in events},
    }  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser()
    names = ("verdict", "first", "readings", "second", "archive-sums")
    for n in names:
        p.add_argument(f"--{n}", type=Path, required=True)
    p.add_argument("--tables", type=Path)
    p.add_argument("--hand", type=Path)
    p.add_argument(
        "--first-sha256", required=True, help="the SHA-256 recorded before anything was compared"
    )
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if hashlib.sha256(a.first.read_bytes()).hexdigest() != a.first_sha256:
        raise SystemExit("the list of first values is not the one whose SHA-256 was recorded")
    read = lambda f: json.loads(f.read_text()) if f else None
    pipeline = {
        c["event_id"]: c["pipeline_z"]
        for c in read(a.verdict)["result"]["reproduction"]["pipeline"]["compared"]
    }
    out = decide(
        pipeline,
        read(a.first)["events"],
        read(a.readings),
        read(a.second),
        read(a.archive_sums),
        read(a.tables),
        read(a.hand),
    )
    out["inputs_sha256"] = {
        n: hashlib.sha256(f.read_bytes()).hexdigest()
        for n in (*names, "tables", "hand")
        if (f := getattr(a, n.replace("-", "_")))
    }
    a.out.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(
        json.dumps({k: v for k, v in out.items() if k not in ("events", "test_1")}, indent=1)[:6000]
    )
    print("test 1:", out["test_1"]["met"], "differ:", list(out["test_1"]["differ"].items())[:10])
    print("record sha256", hashlib.sha256(a.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
