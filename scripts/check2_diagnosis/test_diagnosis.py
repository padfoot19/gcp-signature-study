"""The diagnosis's programs tried on made-up files and made-up events (§11, amendment 2026-12-27).

    python -m pytest test_diagnosis.py -q     (CHECK2_REGISTRY names GCP's registry page)

The reference for the readings is a direct loop over a dictionary {second: {egg: value}} that shares nothing with the programs.
"""

import copy
import gzip
import json
import math
import os
import random
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

import decide as dc
import first_values as fv
import form as fo
import readings as rd
import second_program as sp
import tables as tb

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONFIGS = REPO / "configs"
REGISTRY = Path(os.environ.get("CHECK2_REGISTRY", ""))
LISTED = sp.read_error_list(CONFIGS / "rotten_eggs_source.txt")
EXTRA = rd.extra_rows(CONFIGS / "rotten_eggs_prose_arm.json", CONFIGS / "rotten_eggs.json")
EVENTS = sp.load_events(REGISTRY, CONFIGS / "event_window_overrides.json")

# ---------------------------------------------------------------------------- made-up files


def day_file(folder, first, last, values, eggs):
    """One file in GCP's layout, from `first` to `last`, of values[second][egg]."""
    folder.mkdir(parents=True, exist_ok=True)
    say = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    head = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,30,"Records per packet"',
        '10,4,200,"Trial size"',
    ]
    head += [
        f'11,1,{len(eggs)},"Eggs reporting"',
        f'11,2,{first},"Start time",{say(first)}',
        f'11,3,{last},"End time",{say(last)}',
    ]
    head += [
        f'11,4,{last - first + 1},"Seconds of data"',
        '12,"gmtime",,' + ",".join(map(str, eggs)),
    ]
    rows = [
        f"13,{s},," + ",".join(str(values.get(s, {}).get(e, "")) for e in eggs)
        for s in range(first, last + 1)
    ]
    name = f"basketdata-{say(first)[:10]}.csv.gz"
    (folder / name).write_bytes(gzip.compress(("\n".join(head + rows) + "\n").encode()))


def made_up(event, eggs, seed):
    """Values around an event's windows, an hour each side, with gaps, bad values, a silent egg and an egg that comes and goes."""
    r = random.Random(seed)
    out = {}
    for b, e in event.windows:
        for s in range(b - 3600, e + 3601):
            if s in out:
                continue
            out[s] = {
                g: r.choice((50, 54, 55, 56, 144, 145, 146, 150, 151, 255))
                if r.random() < 0.004
                else round(r.gauss(100, 7))
                for g in eggs
                if r.random() > 0.03
            }
            if r.random() < 0.01:
                out[s] = {}
            if s < b + (e - b) // 3:
                out[s].pop(eggs[-1], None)
    return out


def files(folder, event, eggs, seed):
    v = made_up(event, eggs, seed)
    days = {}
    for s in v:
        days.setdefault(s // sp.DAY, []).append(s)
    for d in days.values():
        day_file(folder, min(d), max(d), v, eggs)
    return v


# ---------------------------------------------------------------------------- the slow reference


def slow(
    event,
    values,
    *,
    low=55,
    high=145,
    off=(),
    sd=math.sqrt(50),
    divisor="reporting",
    block="measured",
    b1=0,
    e1=0,
):
    """chi2, df and the eight egg numbers' first four, by loops. off: (egg, first, last) spans not used."""
    use = {}
    seconds = [s for b, e in event.windows for s in range(b + b1, e + e1 + 1)]
    for s in seconds:
        use[s] = {
            g: x
            for g, x in values.get(s, {}).items()
            if 0 <= x <= 200
            and (low is None or x > low)
            and (high is None or x < high)
            and not any(g == h and a <= s <= z for h, a, z in off)
        }
    ever = {g for s in seconds for g in use[s]}
    if sp.recipe_of(event) == 1:
        chi = [
            sum((x - 100) / sd for x in use[s].values()) ** 2
            / (len(use[s]) if divisor == "reporting" else len(ever))
            for s in seconds
            if use[s]
        ]
        chi2, df = sum(chi), len(chi)
    else:
        chi2, df = 0.0, 0
        for b, e in event.windows:
            for x in range(b + b1, e + e1 + 1 - 899, 900):
                for g in ever:
                    v = [use[s][g] for s in range(x, x + 900) if g in use[s]]
                    if v or block == "block":
                        chi2 += (sum((y - 100) / sd for y in v)) ** 2 / (
                            len(v) if block == "measured" else 900
                        )
                        df += 1
    counts = [len(use[s]) for s in seconds]
    half = sum(2 * sum(g in use[s] for s in seconds) >= len(seconds) for g in ever)
    return (
        chi2,
        df,
        [len(ever), half, int(math.floor(sum(counts) / len(counts) + 0.5)), max(counts)],
    )


def spans(rows, eggs=None):
    return [
        (r.egg, r.begin, r.end if r.end is not None else 10**11)
        for r in rows
        if eggs is None or r.egg in eggs
    ]


CASES = [
    (41, (1, 100, 119, 223, 1025, 1026, 1066), 1),
    (3, (28, 37, 100, 223, 1021), 2),
    (113, (1, 28, 100, 223, 1000, 1025, 1066, 2222), 3),
    (263, (37, 1000, 2235, 2236, 1092), 4),
]


@pytest.mark.parametrize("number,eggs,seed", CASES)
def test_every_change_equals_the_slow_loop(tmp_path, number, eggs, seed):
    event = EVENTS[number]
    v = files(tmp_path, event, eggs, seed)
    _, out = rd.read((event, tmp_path, LISTED, EXTRA, None, None))
    whole = spans(LISTED)
    seen = set()
    for c in [{"cause": 0, "name": "", **out["as registered"]}, *out["changes"]]:
        name, k = c["name"], {}
        left_in = (
            [int(x) for x in re.findall(r"\d+", name.split("left in:")[1])]
            if "left in:" in name
            else []
        )
        off = [s for s in whole if s[0] not in left_in]
        if name.startswith("limits below 50"):
            k = {"low": 49, "high": 151}
        elif name.startswith("limits below 55"):
            k = {"low": 54, "high": 146}
        elif name.startswith("limits none"):
            k = {"low": None, "high": None}
        elif name.startswith("left out by the page"):
            off += spans(EXTRA, [int(x) for x in re.findall(r"\d+", name)])
        elif name.startswith("the unsynchronised"):
            off += [(g, 0, 10**11) for g in (100, 103, 107, 108, 114, 1025, 1026)] + (
                spans(EXTRA) if "all rows" in name else []
            )
        elif name.startswith("a second divided"):
            k = {"divisor": "window"}
        elif name.startswith("deviations"):
            k = {"sd": 7.071}
        elif name.startswith("the recipe's own"):
            k = {"block": "block"}
        elif c["cause"] == 7:
            b, e = {
                "begin a second earlier": (-1, 0),
                "begin a second later": (1, 0),
                "end a second earlier": (0, -1),
                "end a second later": (0, 1),
                "an hour earlier": (-3600, -3600),
                "an hour later": (3600, 3600),
            }[name]
            k = {"b1": b, "e1": e}
        chi2, df, numbers = slow(event, v, off=off, **k)
        assert c["df"] == df, name
        assert c["z"] == pytest.approx(float(stats.norm.isf(stats.chi2.sf(chi2, df))), abs=1e-9), (
            name
        )
        assert c["eggs"][:4] == numbers, name
        without = (
            [(g, 0, 10**11) for g in (100, 103, 107, 108, 114, 1025, 1026)]
            if name.startswith("the unsynchronised")
            else []
        )
        assert c["eggs"][4:] == slow(event, v, off=without, **k)[2], name
        seen.add((c["cause"], name))
    assert len(seen) == len(out["changes"]) + 1
    assert {c for c, _ in seen} >= {0, 2, 5, 6, 7}


def test_changes_are_the_ones_the_rules_name(tmp_path):
    event = EVENTS[41]
    files(tmp_path, event, (1, 100, 1025, 1026, 223), 5)
    m, _ = rd.with_pad(event, tmp_path)
    on = sorted({r.egg for r in rd.touching(m, LISTED)})
    got = [(c, n) for c, n, _ in rd.changes(m, LISTED, EXTRA)]
    k, t = 2 ** len(on) - 1, 2 ** len(rd.touching(m, EXTRA)) - 1
    assert len(on) >= 1 and t >= 1
    assert [sum(c == j for c, _ in got) for j in range(1, 8)] == [k, 3 * (k + 1), 0, 0, t + 2, 2, 6]


def test_the_seven_eggs_and_the_added_rows():
    text = (REPO / "src/gcpsig/acquisition/_gcp_format.py").read_text()
    seven = {int(x) for x in re.search(r"UNSYNCHRONISED_EGGS[^{]*\{([^}]*)\}", text)[1].split(",")}
    assert set(rd.UNSYNCHRONISED) == seven and len(seven) == 7
    assert [r.egg for r in EXTRA] == [223, 1000, 2235, 2236, 111, 115, 118, 106]
    assert all(r.end - r.begin == 86399 for r in EXTRA[4:])


def test_an_egg_in_half_of_the_seconds():
    event = sp.Event(**{**EVENTS[41].__dict__, "windows": ((946684800, 946684809),)})
    values = np.full((10, 3), 100, np.int32)
    values[5:, 1], values[4:, 2] = sp.MISSING, sp.MISSING
    m = sp.EventMatrix(
        event,
        1,
        (0, 0),
        np.arange(946684800, 946684810),
        np.zeros(10, int),
        np.array([1, 37, 1066]),
        values,
        np.ones(10, bool),
        (),
    )
    assert (
        rd.egg_numbers(m, LISTED, sp.Options()) == [3, 2, 2, 3] * 2
    )  # in 10, 5 and 4 of ten seconds; 1.9 a second


def test_no_file_for_the_day_before(tmp_path):
    event = EVENTS[41]
    b, e = event.windows[0]
    whole = sp.Event(**{**event.__dict__, "windows": ((b - b % sp.DAY, b - b % sp.DAY + 600),)})
    v = {s: {1: 100, 37: 104} for s in range(whole.windows[0][0], whole.windows[0][0] + 8000)}
    day_file(tmp_path, min(v), max(v), v, (1, 37))
    _, out = rd.read((whole, tmp_path, LISTED, EXTRA, None, None))
    z = {c["name"]: c["z"] for c in out["changes"]}
    assert z["begin a second earlier"] is None and z["an hour earlier"] is None
    assert z["an hour later"] is not None and z["end a second later"] is not None


# ---------------------------------------------------------------------------- the cleaned archive's side of test 1


@pytest.mark.parametrize("number", [96, 41])
def test_the_sums_of_the_cleaned_archive(tmp_path, number):
    """Through the study's own cleaning, against the slow loop and the second program."""
    pytest.importorskip("gcpsig")
    from gcpsig.acquisition.clean import clean_archive

    import archive_sums

    event, eggs = EVENTS[number], (1, 37, 100, 1025, 1026, 1066, 2222)
    v = files(tmp_path / "raw", event, eggs, 11)
    (tmp_path / "clean").mkdir()
    clean_archive(
        tmp_path / "raw", tmp_path / "clean", rotten_egg_spec=CONFIGS / "rotten_eggs.json"
    )
    windows = [tuple(datetime.fromtimestamp(s, timezone.utc) for s in w) for w in event.windows]
    result = sp.calculate(sp.read_event(event, tmp_path / "raw"), LISTED)
    for joined, seconds in (
        (True, [s for b, e in event.windows for s in range(b, e + 1)]),
        (False, sorted({s for b, e in event.windows for s in range(b, e + 1)})),
    ):
        want = {}
        for s in seconds:
            for g, x in v[s].items():
                if x <= 200 and not any(g == h and a <= s <= z for h, a, z in spans(LISTED)):
                    want.setdefault(g, [0, 0])
                    want[g][0] += 1
                    want[g][1] += x
        assert archive_sums.sums(tmp_path / "clean", windows, joined) == want
        his = {
            g.egg: [g.count, g.sum] if joined else [g.count_once, g.sum_once] for g in result.eggs
        }
        assert his == want


# ---------------------------------------------------------------------------- the event pages' own words


def test_a_page_that_gives_another_window(tmp_path):
    event = EVENTS[41]
    v = files(tmp_path, event, (1, 37, 1066), 6)
    b, e = event.windows[0]
    say = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    _, out = rd.read(
        (
            event,
            tmp_path,
            LISTED,
            EXTRA,
            {"windows": [[say(b + 60), say(e + 600)]], "drop_eggs": [37], "quote": "q"},
            None,
        )
    )
    c = next(c for c in out["changes"] if c["cause"] == 4)
    moved = sp.Event(**{**event.__dict__, "windows": ((b + 60, e + 600),)})
    chi2, df, numbers = slow(moved, v, off=[*spans(LISTED), (37, 0, 10**11)])
    assert (c["df"], c["eggs"][:4]) == (df, numbers) and c["z"] == pytest.approx(
        float(stats.norm.isf(stats.chi2.sf(chi2, df))), abs=1e-9
    )


def test_a_page_that_averages_over_its_windows(tmp_path):
    """Event 45: one value for each second of the minute, over every window and every egg, by a loop."""
    event = EVENTS[41]
    b, e = event.windows[0]
    windows = tuple((b + 100 * k, b + 100 * k + 59) for k in range(3))
    v = files(tmp_path, event, (1, 37, 1066), 12)
    say = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    page = {"windows": [[say(x), say(y)] for x, y in windows], "together": True, "quote": "q"}
    _, out = rd.read((event, tmp_path, LISTED, EXTRA, page, None))
    got = next(c for c in out["changes"] if c["cause"] == 4)
    off = spans(LISTED)
    chi2 = 0.0
    for s in range(60):
        x = [
            y
            for w, _ in windows
            for g, y in v[w + s].items()
            if 55 < y < 145 and not any(g == h and a <= w + s <= z for h, a, z in off)
        ]
        chi2 += sum((y - 100) / math.sqrt(50) for y in x) ** 2 / len(x)
    assert got["df"] == 60
    assert got["z"] == pytest.approx(float(stats.norm.isf(stats.chi2.sf(chi2, 60))), abs=1e-9)


# ---------------------------------------------------------------------------- the request form


def answers(folder, event, values, eggs):
    for k, w in enumerate(event.windows):
        for day, a, b in fo.pieces(*w):
            at = lambda t: int(
                datetime.fromisoformat(f"{day} {t}").replace(tzinfo=timezone.utc).timestamp()
            )
            day_file(folder / str(event.id) / str(k), at(a), at(b), values, eggs)


def test_the_form_against_the_file(tmp_path):
    event, eggs = EVENTS[41], (1, 37, 1066)
    v = files(tmp_path / "raw", event, eggs, 7)
    answers(tmp_path / "same", event, v, eggs)
    _, out = rd.read((event, tmp_path / "raw", LISTED, EXTRA, None, tmp_path / "same"))
    assert out["form"] == {
        "rows_only_in_one": 0,
        "values_that_differ": 0,
        "eggs_only_in_form": [],
        "eggs_only_in_file": [],
    }
    assert not [c for c in out["changes"] if c["cause"] == 3]
    more = {s: {**x, 2222: 101} for s, x in v.items()}
    answers(tmp_path / "more", event, more, (*eggs, 2222))
    _, out = rd.read((event, tmp_path / "raw", LISTED, EXTRA, None, tmp_path / "more"))
    b, e = event.windows[0]
    assert (
        out["form"]["eggs_only_in_form"] == [2222]
        and out["form"]["values_that_differ"] == e - b + 1
    )
    c = next(c for c in out["changes"] if c["cause"] == 3)
    chi2, df, numbers = slow(event, more, off=spans(LISTED))
    assert (c["df"], c["eggs"][:4]) == (df, numbers) and c["z"] == pytest.approx(
        float(stats.norm.isf(stats.chi2.sf(chi2, df))), abs=1e-9
    )


def test_one_value_of_the_form_is_enough_to_differ(tmp_path):
    event, eggs = EVENTS[41], (1, 37)
    v = files(tmp_path / "raw", event, eggs, 8)
    w = copy.deepcopy(v)
    s = event.windows[0][1]
    w[s] = {1: 77, 37: w[s].get(37, 100)}
    answers(tmp_path / "form", event, w, eggs)
    _, out = rd.read((event, tmp_path / "raw", LISTED, EXTRA, None, tmp_path / "form"))
    assert out["form"]["values_that_differ"] >= 1


def test_a_window_the_form_does_not_answer(tmp_path):
    event = EVENTS[41]
    files(tmp_path / "raw", event, (1, 37), 9)
    f = tmp_path / "form" / "41" / "0"
    f.mkdir(parents=True)
    (f / "not_answered").write_text("x")
    _, out = rd.read((event, tmp_path / "raw", LISTED, EXTRA, None, tmp_path / "form"))
    assert "form" not in out and not [c for c in out["changes"] if c["cause"] == 3]


def test_a_window_is_cut_at_midnight():
    b = 946684800 - 100
    assert [(d.isoformat(), x, y) for d, x, y in fo.pieces(b, b + 86400 + 150)] == [
        ("1999-12-31", "23:58:20", "23:59:59"),
        ("2000-01-01", "00:00:00", "23:59:59"),
        ("2000-01-02", "00:00:00", "00:00:50"),
    ]
    assert "year=2000&month=1&day=2&stime=00%3A00%3A00&etime=00%3A00%3A50" in fo.address(
        datetime(2000, 1, 2).date(), "00:00:00", "00:00:50"
    )


def test_the_form_is_asked_three_times(monkeypatch):
    calls, bodies = [], [b"", b"<html>busy</html>", gzip.compress(b"12,x\n13,1,,5\n")]

    class Reply:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return self.body

    monkeypatch.setattr(fo.time, "sleep", lambda s: None)
    monkeypatch.setattr(
        fo.urllib.request,
        "urlopen",
        lambda q, timeout: (calls.append(q), Reply(bodies[len(calls) - 1]))[1],
    )
    assert fo.ask("https://x/") == b"12,x\n13,1,,5\n" and len(calls) == 3
    calls.clear()
    bodies[2] = b"nothing"
    assert fo.ask("https://x/") is None and len(calls) == 3


# ---------------------------------------------------------------------------- the daily tables


def table_page(have, eggs, none="&nbsp;"):
    """GCP's daily page as served: the egg's heading over two columns, "ones / trials" in one cell, then the table of extremes."""

    def grid(first, second, cell):
        head = (
            "<tr><th rowspan=2>Period<br>Start</th>"
            + "".join(f"<th colspan=2>{e}</th>" for e in [*(f"Egg {e}" for e in eggs), "Composite"])
            + "</tr>"
        )
        head += "<tr>" + f"<th>{first}</th><th>{second}</th>" * (len(eggs) + 1) + "</tr>"
        rows = "".join(
            f"<tr><td>{b // 4:02d}:{b % 4 * 15:02d}</td>"
            + "".join(cell(b, e) for e in [*eggs, None])
            + "</tr>"
            for b in range(96)
        )
        return f"<table border=1>{head}{rows}</table>"

    def bits(b, e):
        n = have.get(b, {}).get(e, 0) if e else sum(have.get(b, {}).values())
        return (
            f"<td>{n * 100} / {n * 200}</td><td>0.12</td>"
            if n
            else f"<td>{none}</td><td>{none}</td>"
        )

    return (
        "<html><table><tr><td>Egg Data Summary</td><td></td></tr></table>"
        + grid("Ones/Trials", "Z score", bits)
        + grid("Max/Min", "Zmax/Zmin", lambda b, e: "<td>120 / 80</td><td>2.8 / 2.8</td>")
        + "</html>"
    )


def test_the_table_is_read_and_compared():
    have = {b: {1: 900, 37: 900 - b, 1066: 0 if b < 50 else 880} for b in range(96)}
    got = tb.samples(table_page(have, (1, 37, 1066)))
    assert got == {b: {e: n for e, n in v.items() if n} for b, v in have.items()}
    ours = {str(b): {str(e): n for e, n in v.items() if n} for b, v in have.items()}
    assert tb.compare(ours, got) == []
    ours["60"]["1"] = 892
    assert tb.compare(ours, got) == []
    ours["60"]["1"] = 891
    ours["61"]["1066"] = 0
    del ours["3"]["37"]
    assert [(x["block"], x["egg"]) for x in tb.compare(ours, got)] == [(3, 37), (60, 1), (61, 1066)]
    assert tb.compare({"0": {"1": 3}}, {0: {1: 3, 37: 2}}) == [
        {"block": 0, "egg": 37, "file": 0, "table": 2}
    ]  # two samples against none


def test_a_table_that_ends_early_has_no_samples_after_its_last_block():
    have = {b: {1: 900, 37: 899} for b in range(60)}
    page = table_page(have, (1, 37))
    i = page.index("<tr><td>15:00</td>")
    short = page[:i] + page[page.index("</table>", i) :]
    assert short != page
    assert tb.samples(short) == {b: have.get(b, {}) for b in range(96)}
    # A file that ends there too does not differ; one that goes on does, for each egg of each later block.
    ours = {str(b): {"1": 900, "37": 899} if b < 60 else {} for b in range(36, 84)}
    assert tb.compare(ours, tb.samples(short)) == []
    ours["60"] = {"1": 900}
    assert tb.compare(ours, tb.samples(short)) == [{"block": 60, "egg": 1, "file": 900, "table": 0}]
    gap = page[: page.index("<tr><td>10:00</td>")] + page[page.index("<tr><td>10:15</td>") :]
    with pytest.raises(tb.Problem):
        tb.samples(gap)


def test_a_table_of_another_shape_stops():
    have = {b: {1: 900, 37: 899} for b in range(96)}
    page = table_page(have, (1, 37))
    assert tb.samples(page) == have == tb.samples(table_page(have, (1, 37), none="0 / 0"))
    changed = [
        page.replace("Ones/Trials", "Bits"),
        page.replace("90000 / 180000", "90000 / 180001", 1),
        page.replace("90000 / 180000", "180001 / 180000", 1),
        page.replace("90000 / 180000", "n/a", 1),
        page.replace("<td>23:45</td>", "<td>later</td>", 1),
        page.replace("<td>23:45</td>", "<td>23:30</td>", 1),
        page.replace("<td>0.12</td>", "", 1),
        page.replace("Egg 1<", "Egg one<").replace("Egg 37<", "Egg two<"),
        page + page,
    ]
    for bad in changed:
        assert bad != page
        with pytest.raises(tb.Problem):
            tb.samples(bad)


@pytest.mark.parametrize("number", [113, 3])
def test_the_blocks_of_an_event(tmp_path, number):
    event = EVENTS[number]
    b, e = event.windows[0]
    v = files(tmp_path, event, (1, 1066), 10)
    m, _ = rd.with_pad(event, tmp_path)
    got = rd.blocks(m)
    want = {}
    for w0, w1 in event.windows:
        for s in range(w0, w1 + 1):
            if s % 900 == 0 and s + 899 <= w1:
                day = datetime.fromtimestamp(s, timezone.utc).date().isoformat()
                want.setdefault(day, {})[str(s % 86400 // 900)] = {
                    str(g): n for g in (1, 1066) if (n := sum(g in v[t] for t in range(s, s + 900)))
                }
    assert got == want and want
    assert (
        number == 113 or (event.windows[-1][1] + 1) % 900 == 0
    )  # its last block ends with the window


# ---------------------------------------------------------------------------- first values


def test_a_printed_figure_as_z():
    assert fv.z_interval("z", "\u22121.234") == pytest.approx((-1.234, -1.2345, -1.2335))
    z, low, high = fv.z_interval("p", "0.050")
    assert (
        z == pytest.approx(1.644854, abs=1e-6)
        and low == pytest.approx(stats.norm.isf(0.0505))
        and high == pytest.approx(stats.norm.isf(0.0495))
    )
    z, low, high = fv.z_interval("chi2", "14,523.5", "14400")
    assert low < z < high and z == pytest.approx(stats.norm.isf(stats.chi2.sf(14523.5, 14400)))
    assert (
        fv.z_interval("chi2", "14523.5", None) is None
        and fv.z_interval("p", "1 in 50") is None
        and fv.z_interval("p", "0.000") is None
    )


def test_which_figures_of_a_page_count():
    chi2 = 14523.512
    z = float(stats.norm.isf(stats.chi2.sf(chi2, 14400)))
    p = float(stats.norm.sf(z))
    one, df = fv.used(
        [
            {"kind": "chi2", "value": "14523.512", "df": "14400"},
            {"kind": "z", "value": f"{z:.3f}"},
            {"kind": "p", "value": f"{p:.3f}"},
        ]
    )
    assert len(one) == 1 and one[0]["from"] == "chi2" and df == [14400]
    assert one[0]["high"] - one[0]["low"] == pytest.approx(0.001, abs=1e-4)
    two, _ = fv.used(
        [
            {"kind": "chi2", "value": "14523.512", "df": "14400"},
            {"kind": "z", "value": f"{z + 0.3:.3f}"},
        ]
    )
    assert [x["from"] for x in two] == ["chi2", "z"]
    assert (
        fv.used([{"kind": "z", "value": "1.2"}])[0] == []
        and len(fv.used([{"kind": "z", "value": "1.23"}])[0]) == 1
    )


def test_egg_cells():
    assert [fv.eggs_cell(t) for t in ("37", "24-26", "60, 65", "65+")] == [
        {"text": "37", "low": 37, "high": 37, "open": False}, {"text": "24-26", "low": 24, "high": 26}, {"text": "60, 65", "low": 60, "high": 65}, {"text": "65+", "low": 65, "high": None, "open": True}]  # fmt: skip
    a = fv.eggs_cell("65+")
    assert not dc.agrees(a, 64) and dc.agrees(a, 65) and dc.agrees(a, 90)
    assert [dc.agrees(fv.eggs_cell("24-26"), n) for n in (23, 24, 25, 26, 27)] == [
        False,
        True,
        True,
        True,
        False,
    ]


def test_the_list_of_first_values():
    row = lambda *c: "<tr>" + "".join(f"<td>{x}" for x in c)
    original = (
        "<table>"
        + row(
            "Event Description", "Prediction Source", "REGs", "Resolution", "Z-score", "Probability"
        )
        + "".join(row(f"{n}. a", "x", 10 + n, "1-sec", f"0.{n:03d}", "0.5") for n in range(1, 176))
    )
    results = "<table>" + "".join(
        row(("~" if n > 316 else "") + str(n), "a", "2001", "x", 20, "1-sec", f"1.{n:03d}", "0.5")
        for n in range(1, 514)
    )
    page = lambda z: {
        "figures": [{"kind": "z", "value": z, "quote": f"Z is {z}"}],
        "other_calculation": [],
    }
    r1 = {
        "176": page("0.500"),
        "177": page("0.501"),
        "178": {"figures": [], "other_calculation": []},
    }
    r2 = {
        "176": page("0.500"),
        "177": page("0.502"),
        "178": {"figures": [], "other_calculation": []},
    }
    none = {"renumbered": [], "published_without_registry_row": []}
    out = fv.build([5, 176, 177, 178, 179, 400], original, results, r1, r2, none)
    assert (
        out["5"]["values"][0]["z"] == 0.005
        and out["5"]["eggs"]["low"] == 15
        and out["400"]["values"][0]["z"] == 1.4
    )
    assert (
        out["176"]["values"][0]["low"] == pytest.approx(0.4995) and out["176"]["eggs"]["low"] == 20
    )
    assert [out[e]["why_none"] for e in ("177", "178", "179")] == [
        "the two readers differ",
        "the page gives no figure that fixes Z to within 0.005",
        "no page",
    ]


def test_the_results_table_is_read_by_the_registrys_numbers():
    """Rows 344 to 346 are the registry's 345 to 347, 347 and 508 are in no registry row, and the registry's 344 has none."""
    c = json.loads((REPO / "configs/published_results_correspondence.json").read_text())
    table = {n: (f"1.{n:03d}", str(n)) for n in range(1, 514)}
    got = fv.by_registry(table, c)
    assert {n: got[n] for n in (343, 345, 346, 347, 348)} == {
        343: table[343],
        345: table[344],
        346: table[345],
        347: table[346],
        348: table[348],
    }
    assert set(range(1, 514)) - set(got) == {344, 508}
    row = lambda *x: "<tr>" + "".join(f"<td>{y}" for y in x)
    page = "<table>" + "".join(
        row(f"~{n}", "a", "2010", "x", n, "1-sec", z, "0.5") for n, (z, _) in table.items()
    )
    out = fv.build([345, 348], "", page, {}, {}, c)
    assert out["345"]["values"][0]["z"] == 1.344 and out["345"]["eggs"]["low"] == 344
    assert out["348"]["values"][0]["z"] == 1.348
    with pytest.raises(fv.Problem):
        fv.by_registry({n: v for n, v in table.items() if n != 508}, c)
    with pytest.raises(fv.Problem):
        fv.by_registry(
            table, {**c, "published_without_registry_row": c["published_without_registry_row"][1:]}
        )


def test_quotes_are_checked(tmp_path):
    (tmp_path / "176.txt").write_text("The result is\n a Z of 1.234.")
    good = {
        "figures": [{"kind": "z", "value": "1.234", "quote": "a Z of 1.234"}],
        "other_calculation": [],
    }
    assert fv.check_quotes({"176": good}, tmp_path) == []
    for bad in (
        {**good, "figures": [{"kind": "z", "value": "1.235", "quote": "a Z of 1.234"}]},
        {**good, "other_calculation": [{"quote": "not there"}]},
    ):
        assert fv.check_quotes({"176": bad}, tmp_path) == ["176"]


# ---------------------------------------------------------------------------- the decision, on made-up events

COMPARED = json.loads((HERE / "given/compared_events.json").read_text())
COMPARED = COMPARED["events"] if isinstance(COMPARED, dict) else COMPARED


def world(seed, cause=None, on=0, off=0.55, faulty=(), small=False, near=False):
    """445 made-up events: `off` of them differ from GCP's value and in the eggs, `on` of those by a cause; `faulty` periods do not match."""
    r = np.random.default_rng(seed)
    pipeline, first, readings, archive, second = {}, {}, {}, {}, []
    say = lambda s: datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    left = on
    for i in COMPARED:
        z, eggs = float(r.normal(0.3, 1)), int(r.integers(20, 60))
        year = datetime.fromtimestamp(EVENTS[i].windows[0][0], timezone.utc).year
        step = 0.003 if small else 0.2
        changes = [
            {
                "cause": k,
                "name": f"{k}.{j}",
                "z": z + float(r.normal(0, step)),
                "df": 900,
                "eggs": [eggs + 1] * 8,
            }
            for k in (1, 2, 5, 7)
            for j in range(3)
        ]
        gcp, his = z, eggs
        if dc.period(year) in faulty:
            gcp = z + float(r.normal(0, 0.3))
        elif r.random() < off:
            gcp, his = z + float(r.normal(0, 0.3)), eggs + 1
            if left:
                left -= 1
                c = next(c for c in changes if c["cause"] == cause)
                gcp = c["z"] + (0.004 if near else 0)
        g = round(gcp, 3)
        pipeline[i] = z
        first[str(i)] = {
            "values": [{"z": g, "low": g - 0.0005, "high": g + 0.0005, "from": "z"}],
            "df": [],
            "eggs": {"text": str(his), "low": his, "high": his},
            "why_none": None,
        }
        readings[str(i)] = {
            "as registered": {"z": z, "df": 900, "eggs": [eggs] * 8},
            "changes": changes,
        }
        archive[str(i)] = {"joined": {"1": [900, 90000 + i]}, "once": None}
        w = [[say(b), say(e)] for b, e in EVENTS[i].windows]
        second.append({"event": i, "z": z, "windows": w, "recipe": sp.recipe_of(EVENTS[i]), "seconds_in_windows": sum(e - b + 1 for b, e in EVENTS[i].windows),
                       "eggs": [{"egg": 1, "count": 900, "sum": 90000 + i, "count_once": 900, "sum_once": 90000 + i}]})  # fmt: skip
    hand = {str(e["event"]): {"windows": e["windows"], "recipe": e["recipe"]} for e in second}
    tables = {str(i): {"differs": [], "days_without_table": []} for i in COMPARED}
    return [pipeline, first, readings, {"events": second}, archive, tables, hand]


def test_a_right_pipeline_meets_all_three():
    out = dc.decide(*world(1, cause=1, on=12))
    assert (
        out["all_three_met"]
        and out["to_look_at_as_a_fault"] == []
        and dc.accepted(out["causes"]) == {1, 4}
    )
    assert out["causes"]["1"]["matches"] >= 12 and out["test_3"]["tables_read_beside"] is False
    assert (
        sum(e["matched"].startswith("cause 1") for e in out["events"].values())
        == out["causes"]["1"]["matches"]
    )
    hit = next(e for e in out["events"].values() if e["matched"].startswith("cause 1"))
    assert not hit["eggs_differ"]  # it is read as the cause reads it


def test_no_cause_is_accepted_by_chance():
    got = [dc.accepted(dc.decide(*world(s))["causes"]) for s in range(20, 26)]
    assert got == [{4}] * 6


def few(shift_of_first, change, n=40):
    """n events whose first value is at ours + shift and whose one change moves ours by `change`."""
    out = []
    for i in range(n):
        g = i + shift_of_first(i)
        out.append(
            {
                "id": i,
                "z": float(i),
                "df": 1,
                "first": {"values": [{"z": g, "low": g - 0.0005, "high": g + 0.0005}], "df": []},
                "changes": [{"z": i + change, "df": 1}],
            }
        )
    return out


def test_chance_is_the_larger_of_the_two_counts():
    of = lambda e: e["changes"]
    # 9 events lie at the change; 8 others at the change reversed; 8 others 5 widths above the change.
    at = {**{i: 0.004 for i in range(9)}, **{i: -0.004 for i in range(9, 17)}}
    got = dc.try_cause(few(lambda i: at.get(i, 0.3), 0.004), of)
    assert (got["matches"], got["reversed"], got["accepted"]) == (9, 8, False)
    assert got["p"] == pytest.approx(
        1 - sum(math.exp(-8) * 8**k / math.factorial(k) for k in range(9))
    )
    at = {**{i: 0.004 for i in range(9)}, **{i: 0.004 - 0.005 for i in range(9, 17)}}
    got = dc.try_cause(few(lambda i: at.get(i, 0.3), 0.004), of)
    assert (got["matches"], got["by_moves"], got["reversed"]) == (9, 1.0, 0) and got[
        "accepted"
    ]  # 8 in one of the eight moves
    got = dc.try_cause(few(lambda i: 0.004 if i < 4 else 0.3, 0.004), of)
    assert (
        got["matches"] == 4 and got["p"] == 0 and not got["accepted"]
    )  # fewer than five is never enough


def test_the_moves_are_2_5_10_and_20_widths_both_ways():
    first = {"values": [{"z": 1.0, "low": 0.9995, "high": 1.0005}], "df": []}
    hits = sorted(
        round((z - 1) * 1000)
        for m in dc.MOVES
        for z in [1 + m / 1000]
        if dc.matches(z, 1, first, m)
    )
    assert hits == [-20, -10, -5, -2, 2, 5, 10, 20]


def test_a_cause_is_tried_only_on_what_is_left():
    w = world(2, cause=1, on=12)
    before = dc.decide(*w)
    for r in w[2].values():  # cause 2 now makes the same changes as cause 1
        for c in [dict(c) for c in r["changes"] if c["cause"] == 1]:
            r["changes"].append({**c, "cause": 2, "name": "copy"})
    after = dc.decide(*w)
    assert (
        before["causes"]["1"]["accepted"]
        and after["causes"]["2"]["matches"] == before["causes"]["2"]["matches"]
    )
    assert (
        after["causes"]["2"]["tried_on"]
        == after["causes"]["1"]["tried_on"] - after["causes"]["1"]["matches"]
    )


def test_a_period_that_never_matches_fails():
    for p in ("2000-2005", "2006-2009", "2010-2015", "1998-1999"):
        out = dc.decide(*world(4, faulty=(p,)))
        assert (
            not out["test_2"]["a"][p]["met"]
            and not out["test_2"]["met"]
            and not out["all_three_met"]
        )
        if p != "1998-1999":
            assert not out["test_3"]["periods"][p]["half"] and not out["test_3"]["met"]


def test_the_first_test_is_exact():
    for change in ("count", "sum", "egg", "z", "missing"):
        w = world(5)
        e = w[3]["events"][100]
        if change in ("count", "sum"):
            e["eggs"][0][change] += 1
        elif change == "egg":
            e["eggs"][0]["egg"] = 2
        elif change == "z":
            e["z"] += 2e-6
        else:
            del w[4][str(e["event"])]
        out = dc.decide(*w)
        assert (
            list(out["test_1"]["differ"]) == [str(e["event"])]
            and not out["all_three_met"]
            and "test 1" in out["to_look_at_as_a_fault"]
        )
    w = world(5)
    w[3]["events"][100]["z"] += 5e-7
    assert dc.decide(*w)["test_1"]["met"]


def test_too_few_first_values():
    w = world(6)
    those = [
        i
        for i in COMPARED
        if datetime.fromtimestamp(EVENTS[i].windows[0][0], timezone.utc).year in range(2006, 2010)
    ]
    for i in those[: len(those) // 4]:
        w[1][str(i)]["values"] = []
    out = dc.decide(*w)
    assert not out["enough_first_values"] and not out["test_2"]["met"] and not out["test_3"]["met"]


def test_nearly_every_event_matches():
    out = dc.decide(*world(7, off=0.01))
    assert out["test_3"]["met"] and all("half" not in v for v in out["test_3"]["periods"].values())


def test_values_that_differ_without_the_eggs():
    w = world(8)
    for v in w[1].values():
        v["eggs"] = {"text": "", "low": None, "high": None}
    out = dc.decide(*w)
    assert not out["test_3"]["met"] and out["test_2"]["met"]
    for i, e in out["events"].items():
        if not e["matched"]:
            w[5][i]["differs"] = [{"day": "x"}]
    out = dc.decide(*w)
    assert out["test_3"]["tables_read_beside"] is True and out["test_3"]["met"]


def test_the_periods_together_by_enumeration():
    """The exact p over the periods, against dealing each period's differences out at random."""
    w = world(9, off=0.4)
    r = np.random.default_rng(1)
    for i in COMPARED:  # the eggs differ on three events in ten, whatever the values do
        w[1][str(i)]["eggs"]["low"] = w[1][str(i)]["eggs"]["high"] = w[2][str(i)]["as registered"][
            "eggs"
        ][0] + int(r.random() < 0.3)
    out = dc.decide(*w)["test_3"]
    rows = [out["periods"][n] for n in ("2000-2005", "2006-2009", "2010-2015")]
    show = [x["of_them_show"] + x["of_others_show"] for x in rows]
    total = sum(
        r.hypergeometric(n, x["matches"] + x["others"] - n, x["matches"], 400_000)
        for n, x in zip(show, rows)
    )
    p = float((total <= sum(x["of_them_show"] for x in rows)).mean())
    assert 0.02 < p < 0.98 and out["p_together"] == pytest.approx(p, abs=0.004) and not out["met"]


def test_our_number_of_eggs_is_the_definition_that_agrees_most():
    w = world(10)
    for r in w[2].values():
        r["as registered"]["eggs"] = [
            n + (0 if d in (4, 6) else 3) for d, n in enumerate(r["as registered"]["eggs"])
        ]
    out = dc.decide(*w)
    assert {v["definition"] for v in out["test_3"]["periods"].values()} == {5}


def test_the_reading_by_hand():
    w = world(11)
    out = dc.decide(*w)
    assert out["test_2"]["b"]["events"] == 68 and out["test_2"]["b"]["met"]
    w[6]["96"]["recipe"] = 9  # a known departure
    assert dc.decide(*w)["test_2"]["b"]["met"]
    w[6]["350"]["windows"] = [["2010-11-04 12:00:00", "2010-11-04 19:59:59"]]
    out = dc.decide(*w)
    assert (
        not out["test_2"]["b"]["met"]
        and not out["all_three_met"]
        and "reading by hand" in out["to_look_at_as_a_fault"]
    )


def test_degrees_of_freedom_must_agree():
    first = {"values": [{"z": 1.0, "low": 0.9995, "high": 1.0005}], "df": [901]}
    assert (
        not dc.matches(1.0, 900, first)
        and dc.matches(1.0, 901, first)
        and dc.matches(1.0, 900, {**first, "df": []})
    )
    assert (
        dc.matches(1.002, 901, first, 2)
        and not dc.matches(1.002, 901, first)
        and dc.matches(0.98, 901, first, -20)
    )


def test_without_tables_or_hand_nothing_is_met():
    w = world(12)
    assert (
        not dc.decide(*w[:5], None, w[6])["all_three_met"]
        and not dc.decide(*w[:6], None)["all_three_met"]
    )
