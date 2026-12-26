"""Tests of second_program.py.

    python -I -m pytest -p no:cacheprovider test_second_program.py

Expected answers come from hand calculation (written beside each test) or from
`slow_event` below: a direct loop over the text of the files that uses the standard
library only and shares no function with the program. The windows it is given for the
made-up files were typed by hand from the registry page and the override table.
SECOND_PROGRAM in the environment names another copy of the program to test
(break_program.py uses it). Temporary files are made beside this file and removed.
"""

import gzip
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
GIVEN = HERE.parent / "given"
PAGES = HERE.parent.parent / "stage1" / "pages"
REGISTRY = PAGES / "pred_formal.html"
OVERRIDES = GIVEN / "event_window_overrides.json"
ERRORS = GIVEN / "rotten_eggs_source.txt"
MADE_UP = GIVEN / "made_up"
PROGRAM = Path(os.environ.get("SECOND_PROGRAM", HERE / "second_program.py"))

spec = importlib.util.spec_from_file_location("second_program", PROGRAM)
sp = importlib.util.module_from_spec(spec)
sys.modules["second_program"] = sp
spec.loader.exec_module(sp)

Options, Problem = sp.Options, sp.ProblemError


def at(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


@pytest.fixture
def work():
    folder = Path(tempfile.mkdtemp(prefix=".test_", dir=HERE))
    yield folder
    shutil.rmtree(folder)


# --------------------------------------------------------------------------
# The slow way, by itself: probabilities, and an event from the text of the files
# --------------------------------------------------------------------------


def slow_tails(x, k):
    """Upper and lower tail of chi-square, each summed term by term: the finite sums for even and
    odd k, and the series sum over j >= 0 of exp(-x/2) (x/2)^(k/2+j) / Gamma(k/2+j+1)."""
    if k % 2 == 0:
        first = [math.exp(-x / 2 + j * math.log(x / 2) - math.lgamma(j + 1)) for j in range(k // 2)]
        upper = math.fsum(first)
    else:
        first = [
            math.exp(-x / 2 + (j - 0.5) * math.log(x / 2) - math.lgamma(j + 0.5)) for j in range(1, (k - 1) // 2 + 1)
        ]
        upper = math.fsum([math.erfc(math.sqrt(x / 2)), *first])
    terms, j = [], 0
    while True:
        terms.append(math.exp(-x / 2 + (k / 2 + j) * math.log(x / 2) - math.lgamma(k / 2 + j + 1)))
        if j > x and terms[-1] < 1e-25 or j > 10 * (x + k + 100):
            break
        j += 1
    return upper, math.fsum(terms)


def slow_z(upper, lower=None):
    """The z whose upper normal tail is `upper`, by halving, from the smaller tail if both are given."""
    if lower is not None and lower < upper:
        return -slow_z(lower)
    a, b = -40.0, 40.0
    for _ in range(200):
        c = (a + b) / 2
        if 0.5 * math.erfc(c / math.sqrt(2)) > upper:
            a = c
        else:
            b = c
    return (a + b) / 2


def slow_chi2_at(upper, k):
    a, b = 1e-9, 20.0 * k + 1000
    for _ in range(200):
        c = (a + b) / 2
        if slow_tails(c, k)[0] > upper:
            a = c
        else:
            b = c
    return (a + b) / 2


SLOW_ENDS = {"2001-06-31 23:59:59": "2001-06-30 23:59:59", "2008-04-55 23:59:59": "2008-04-30 23:59:59"}


def slow_list(path):
    rows = []
    for line in open(path):
        if line.startswith("47,"):
            _, b, e, egg = line.strip().split(",")
            rows.append((int(egg), at(b), 10**12 if e.startswith("current") else at(SLOW_ENDS.get(e, e))))
    return rows


def slow_event(folder, windows, recipe, listed, low=55, high=145, sd2=50.0, fixed_n=False, root900=False):
    """Everything about an event, value by value. A value goes if x <= low or x >= high."""
    cells, header_seconds = {}, set()
    days = set()
    for b, e in windows:
        d = datetime.fromtimestamp(b, timezone.utc).date()
        while d <= datetime.fromtimestamp(e, timezone.utc).date():
            days.add(d)
            d += timedelta(days=1)
    lo, hi = min(b for b, _ in windows), max(e for _, e in windows)
    for d in sorted(days):
        eggs = None
        with gzip.open(Path(folder) / f"basketdata-{d}.csv.gz", "rt") as f:
            for line in f:
                parts = line.rstrip("\n").split(",")
                if parts[0] == "12":
                    eggs = [int(x) for x in parts[3:]]
                elif parts[0] == "13" and lo <= int(parts[1]) <= hi:
                    t = int(parts[1])
                    header_seconds.add(t)
                    for egg, text in zip(eggs, parts[3:]):
                        if text != "":
                            cells[(t, egg)] = int(text)
    by_second = defaultdict(list)
    for (t, egg), x in cells.items():
        by_second[t].append((egg, x))
    removed = [0, 0, 0]
    count, total, once = defaultdict(int), defaultdict(int), defaultdict(dict)
    left = []  # (window, position in it, egg, value)
    for w, (b, e) in enumerate(windows):
        for t in range(b, e + 1):
            for egg, x in by_second.get(t, ()):
                if any(g == egg and p <= t <= q for g, p, q in listed):
                    removed[0] += 1
                    continue
                if x < 0 or x > 200:
                    removed[1] += 1
                    continue
                count[egg] += 1
                total[egg] += x
                once[egg][t] = x
                if x <= low or x >= high:
                    removed[2] += 1
                    continue
                left.append((w, t - b, egg, x))
    reporting = len({egg for _, _, egg, _ in left})
    groups = defaultdict(list)
    for w, s, egg, x in left:
        if recipe == 1:
            groups[(w, s)].append(x)
        elif (s // 900 + 1) * 900 <= windows[w][1] - windows[w][0] + 1:
            groups[(w, s // 900, egg)].append(x)
    chi = []
    for xs in groups.values():
        n = reporting if fixed_n else 900 if root900 else len(xs)
        z = sum((x - 100) / math.sqrt(sd2) for x in xs) / math.sqrt(n)
        chi.append(z * z)
    df = len(chi)
    if root900:
        df = reporting * sum((e - b + 1) // 900 for b, e in windows)
    chi2 = math.fsum(chi)
    return {
        "chi2": chi2,
        "df": df,
        "z": slow_z(*slow_tails(chi2, df)),
        "eggs": {g: (count[g], total[g], len(once[g]), sum(once[g].values())) for g in count},
        "removed": tuple(removed),
        "groups": groups,
    }


def same(result, slow):
    assert result.df == slow["df"]
    assert result.chi2 == pytest.approx(slow["chi2"], rel=1e-11)
    assert result.z == pytest.approx(slow["z"], abs=1e-8)
    assert {e.egg: (e.count, e.sum, e.count_once, e.sum_once) for e in result.eggs} == slow["eggs"]
    assert (result.removed_error_list, result.removed_outside_0_200, result.removed_limits) == slow["removed"]


# --------------------------------------------------------------------------
# Small files, registries and lists
# --------------------------------------------------------------------------


def day_text(start, eggs, rows, words=False, **change):
    """A daily file's text. rows: one list of values a second (None: empty), from `start` on."""
    t0 = at(start)
    seconds = change.pop("seconds", None) or list(range(t0, t0 + len(rows)))
    show = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
    h = {"size": 200, "n_eggs": len(eggs), "first": seconds[0], "last": seconds[-1], "n": len(rows)} | change
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        f'10,4,{h["size"]},"Trial size"',
        f'11,1,{h["n_eggs"]},"Eggs reporting"',
        f'11,2,{h["first"]},"Start time",{show(h["first"])}',
        f'11,3,{h["last"]},"End time",{show(h["last"])}',
        f'11,4,{h["n"]},"Seconds of data"',
        '12,"gmtime",' + ('"Date/Time"' if words else "") + "," + ",".join(str(e) for e in eggs),
    ]
    for t, row in zip(seconds, rows):
        lines.append(f"13,{t},{show(t) if words else ''}," + ",".join("" if x is None else str(x) for x in row))
    return "\n".join(lines) + "\n"


def put(folder, day, text):
    path = Path(folder) / f"basketdata-{day}.csv.gz"
    path.write_bytes(gzip.compress(text.encode(), 1))
    return path


def event(*windows, recipe="Stouffer Z", resolution="1-sec", statistic=sp.PLAIN, include="Yes"):
    return sp.Event(1, "made", tuple((at(b), at(e)) for b, e in windows), resolution, recipe, statistic, include, "test")


BLOCKS = {"recipe": "Sum Variance (Sum block Z²)", "resolution": "15-min"}


def registry_page(*rows):
    head = "".join(f"<th>{h}\n</th>" for h in sp.HEADINGS)
    body = "".join("<tr>" + "".join(f"<td>{c}\n</td>" for c in r) + "</tr>" for r in rows)
    return f'<html><table id="registry"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></html>'


def error_list(folder, *rows):
    path = Path(folder) / "list.txt"
    path.write_text("; a comment\n;47,2000-01-01 00:00:00,2020-01-01 00:00:00,1\n\n" + "\n".join(rows) + "\n")
    return sp.read_error_list(path)


# --------------------------------------------------------------------------
# By hand
# --------------------------------------------------------------------------


def test_both_ends_of_a_window_are_included(work):
    # 110, 100, 90 at :10, :11, :12. chi2 = (100 + 0 + 100)/50 = 4 on 3. The 140 and 60 beside them are not read.
    put(work, "2005-03-01", day_text("2005-03-01 00:00:09", [7], [[140], [110], [100], [90], [60]]))
    r = sp.calculate(sp.read_event(event(("2005-03-01 00:00:10", "2005-03-01 00:00:12")), work), ())
    assert (r.chi2, r.df, r.seconds) == (pytest.approx(4.0, abs=1e-14), 3, 3)
    assert [(e.egg, e.count, e.sum) for e in r.eggs] == [(7, 3, 300)]


def test_across_midnight_with_an_egg_on_one_day_only(work):
    # Day 1 has egg 9 alone: 105, 95 -> 25/50 each. Day 2 has eggs 4 and 9 (other order):
    # 110+110 -> 20^2/(2*50) = 4; 120+100 -> 4. chi2 = 9 on 4.
    put(work, "2005-03-01", day_text("2005-03-01 23:59:57", [9], [[60], [105], [95]]))
    put(work, "2005-03-02", day_text("2005-03-02 00:00:00", [9, 4], [[110, 110], [100, 120], [60, 60]]))
    m = sp.read_event(event(("2005-03-01 23:59:58", "2005-03-02 00:00:01")), work)
    r = sp.calculate(m, ())
    assert (r.chi2, r.df) == (pytest.approx(9.0, abs=1e-14), 4)
    assert [(e.egg, e.count, e.sum) for e in r.eggs] == [(4, 2, 230), (9, 4, 410)]
    assert list(m.eggs) == [4, 9] and m.values[0, 0] == sp.MISSING and m.values[3, 0] == 120


def test_windows_that_overlap_count_their_shared_seconds_twice(work):
    # 110 + s at second s of 0 to 5; windows 0-3 and 2-5. Squares/50: 100 121 144 169 | 144 169 196 225 = 1268/50.
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7], [[110 + s] for s in range(6)]))
    e = event(("2005-03-01 00:00:00", "2005-03-01 00:00:03"), ("2005-03-01 00:00:02", "2005-03-01 00:00:05"))
    r = sp.calculate(sp.read_event(e, work), ())
    assert (r.chi2, r.df, r.seconds) == (pytest.approx(1268 / 50, abs=1e-12), 8, 8)
    assert [(x.count, x.sum, x.count_once, x.sum_once) for x in r.eggs] == [(8, 900, 6, 675)]


def test_each_limit_value_an_empty_field_and_a_second_with_nothing(work):
    values = [0, 55, 56, 144, 145, 200, 255, 201, -1, None]
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7], [[v] for v in values]))
    m = sp.read_event(event(("2005-03-01 00:00:00", "2005-03-01 00:00:09")), work)
    r = sp.calculate(m, ())
    # Left: 56 and 144, each 44^2/50.
    assert (r.chi2, r.df) == (pytest.approx(2 * 44**2 / 50, abs=1e-12), 2)
    assert (r.removed_outside_0_200, r.removed_limits, r.seconds, r.seconds_with_value) == (3, 4, 10, 2)
    # Kept for the count and the sum: 0 55 56 144 145 200.
    assert [(e.count, e.sum) for e in r.eggs] == [(6, 600)]
    assert m.values[:, 0].tolist() == [0, 55, 56, 144, 145, 200, 255, 201, -1, sp.MISSING]
    # GCP's other limits, and none: the rule of 0 to 200 still stands.
    assert sp.calculate(m, (), Options(low=54, high=146)).df == 4
    assert sp.calculate(m, (), Options(low=None, high=None)).df == 6


def test_an_empty_field_is_not_a_zero_and_the_divisor_is_the_number_reporting(work):
    # Second 0: 110 and nothing -> 100/50 = 2. Second 1: 110, 110 -> 4. Second 2: 110, 0 -> the 0 goes, 2.
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7, 8], [[110, None], [110, 110], [110, 0], [None, None]]))
    m = sp.read_event(event(("2005-03-01 00:00:00", "2005-03-01 00:00:03")), work)
    r = sp.calculate(m, ())
    assert (r.chi2, r.df) == (pytest.approx(8.0, abs=1e-13), 3)
    assert [(e.egg, e.count, e.sum) for e in r.eggs] == [(7, 3, 330), (8, 2, 110)]
    # Divided by the two eggs of the window instead: 1 + 4 + 1.
    assert sp.calculate(m, (), Options(second_divisor="window")).chi2 == pytest.approx(6.0, abs=1e-13)
    assert sp.calculate(m, (), Options(drop_eggs=(7,))).chi2 == pytest.approx(2.0, abs=1e-13)
    assert sp.calculate(m, (), Options(sd=10.0)).chi2 == pytest.approx(4.0, abs=1e-13)


def test_blocks_with_gaps_an_egg_without_a_value_and_a_short_last_piece(work):
    # Two blocks and 10 s over. Egg 1: 101 always -> 900^2/(900*50) = 18 a block. Egg 2: 110 four times in
    # block 1 -> 40^2/(4*50) = 8, nothing in block 2. Egg 3: nothing. Egg 4: only in the last 10 s, dropped.
    rows = [[101, 110 if s in (0, 5, 77, 899) else None, None, 120 if s >= 1800 else None] for s in range(1810)]
    put(work, "2005-03-01", day_text("2005-03-01 00:07:00", [1, 2, 3, 4], rows))
    m = sp.read_event(event(("2005-03-01 00:07:00", "2005-03-01 00:37:09"), **BLOCKS), work)
    r = sp.calculate(m, ())
    assert (r.chi2, r.df, r.cells) == (pytest.approx(44.0, abs=1e-12), 3, 3)
    assert [(e.egg, e.count) for e in r.eggs] == [(1, 1810), (2, 4), (4, 10)]
    # The recipe's own formula: 18 + 18 + 40^2/(900*50), on 2 blocks times the 3 eggs with a value in the window.
    b = sp.calculate(m, (), Options(block_divisor="block"))
    assert (b.chi2, b.df) == (pytest.approx(36 + 1600 / 45000, abs=1e-12), 6)


def test_blocks_start_again_with_each_window(work):
    # Two windows of 900 s, far apart: 101 in the first and 98 in the second -> 18 and 72.
    rows = [[101 if s < 1000 else 98] for s in range(3000)]
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [1], rows))
    e = event(("2005-03-01 00:00:10", "2005-03-01 00:15:09"), ("2005-03-01 00:20:00", "2005-03-01 00:34:59"), **BLOCKS)
    r = sp.calculate(sp.read_event(e, work), ())
    assert (r.chi2, r.df) == (pytest.approx(90.0, abs=1e-12), 2)
    # Two windows of 1,000 s: 101 for 900 s, then 104 for the 100 s left over; 98 for 900 s, then 104.
    # The left-over pieces are dropped, so 18 and 72 again. Blocks that ran on would mix 104 with 98.
    rows = [[104 if 900 <= s < 1000 or s >= 2100 else 101 if s < 1000 else 98] for s in range(2200)]
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [1], rows))
    e = event(("2005-03-01 00:00:00", "2005-03-01 00:16:39"), ("2005-03-01 00:20:00", "2005-03-01 00:36:39"), **BLOCKS)
    r = sp.calculate(sp.read_event(e, work), ())
    assert (r.chi2, r.df, r.seconds) == (pytest.approx(90.0, abs=1e-12), 2, 2000)


def test_error_list_rows(work):
    listed = error_list(
        work,
        "47,2001-06-29 00:00:00,2001-06-31 23:59:59,5",
        "47,2001-06-30 23:59:59,2001-07-01 00:00:00,6",
        "47,2001-07-01 00:00:01,current--* 23:59:59,7",
        "47,2008-04-25 00:00:00,2008-04-55 23:59:59,8",
        "47,1999-01-01 00:00:00,1999-12-31 23:59:59,9",
    )
    assert [r.number for r in listed] == [1, 2, 3, 4, 5]
    assert listed[0].end == at("2001-06-30 23:59:59") and listed[3].end == at("2008-04-30 23:59:59")
    row = [101, 102, 103, 104, 105]
    put(work, "2001-06-30", day_text("2001-06-30 23:59:58", [5, 6, 7, 8, 9], [row] * 2))
    put(work, "2001-07-01", day_text("2001-07-01 00:00:00", [5, 6, 7, 8, 9], [row] * 3))
    put(work, "2015-07-01", day_text("2015-07-01 00:00:00", [5, 7], [[101, 103]]))
    m = sp.read_event(event(("2001-06-30 23:59:58", "2001-07-01 00:00:02")), work)
    r = sp.calculate(m, listed)
    # Egg 5 goes for the two seconds of June, 6 for :59 and :00, 7 from :01 on, 8 and 9 stay.
    assert [(e.egg, e.count, e.sum) for e in r.eggs] == [
        (5, 3, 303), (6, 3, 306), (7, 3, 309), (8, 5, 520), (9, 5, 525),
    ]  # fmt: skip
    assert r.removed_error_list == 6
    late = sp.calculate(sp.read_event(event(("2015-07-01 00:00:00", "2015-07-01 00:00:00")), work), listed)
    assert [e.egg for e in late.eggs] == [5]
    # A row not applied, and one added.
    back = sp.calculate(m, listed, Options(ignore_error_rows=(1, 3)))
    assert back.removed_error_list == 2 and {e.egg: e.count for e in back.eggs}[7] == 5
    more = sp.ErrorRow(0, 9, at("2001-07-01 00:00:02"), None, "added")
    assert {e.egg: e.count for e in sp.calculate(m, listed, Options(extra_error_rows=(more,))).eggs}[9] == 4
    with pytest.raises(Problem):
        sp.calculate(m, listed, Options(ignore_error_rows=(77,)))


def test_a_shift_moves_either_end_of_every_window(work):
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7], [[100 + s] for s in range(12)]))
    e = event(("2005-03-01 00:00:02", "2005-03-01 00:00:03"), ("2005-03-01 00:00:07", "2005-03-01 00:00:08"))
    m = sp.read_event(e, work, pad=(2, 2))
    chi = lambda o: round(50 * sp.calculate(m, (), o).chi2, 9)  # noqa: E731
    assert chi(Options()) == 4 + 9 + 49 + 64
    assert chi(Options(shift_begin=-1)) == 1 + 4 + 9 + 36 + 49 + 64
    assert chi(Options(shift_begin=1)) == 9 + 64
    assert chi(Options(shift_end=1)) == 4 + 9 + 16 + 49 + 64 + 81
    assert chi(Options(shift_end=-1)) == 4 + 49
    assert chi(Options(shift_begin=2, shift_end=2)) == 16 + 25 + 81 + 100
    for o in (Options(shift_begin=-3), Options(shift_end=3), Options(shift_begin=2)):
        with pytest.raises(Problem):
            sp.calculate(m, (), o)


def test_a_file_shorter_than_its_day_gives_missing_seconds_and_says_so(work):
    put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7], [[110]] * 3))
    r = sp.calculate(sp.read_event(event(("2005-03-01 00:00:01", "2005-03-01 00:00:05")), work), ())
    assert (r.df, r.seconds, r.seconds_without_row) == (2, 5, 3)


# --------------------------------------------------------------------------
# Probabilities
# --------------------------------------------------------------------------


@pytest.mark.parametrize("df", [1, 2, 3, 16, 108, 777, 1800, 14401, 86400])
@pytest.mark.parametrize("z", [-4.0, -1.0, 0.0, 0.7, 2.0, 5.0])
def test_normal_score_against_the_finite_sums(df, z):
    x = max(df * (1 - 2 / (9 * df) + z * math.sqrt(2 / (9 * df))) ** 3, 1e-3)
    upper, lower = slow_tails(x, df)
    assert upper + lower == pytest.approx(1, abs=1e-9)
    got, p = sp.normal_score(x, df)
    assert p == pytest.approx(upper, rel=1e-8)
    assert got == pytest.approx(slow_z(upper, lower), abs=1e-9)


def test_known_scores():
    # On 2 df the upper tail is exp(-x/2): at x = 2 ln 2 it is one half.
    assert sp.normal_score(2 * math.log(2), 2)[0] == pytest.approx(0.0, abs=1e-12)
    # p = 0.025 is Z = 1.959963984540054.
    assert sp.normal_score(-2 * math.log(0.025), 2)[0] == pytest.approx(1.959963984540054, abs=1e-12)
    p, z = sp.two_tailed(-2 * math.log(0.025), 2)
    assert (p, z) == (pytest.approx(0.05, abs=1e-14), pytest.approx(1.6448536269514722, abs=1e-12))
    p, z = sp.two_tailed(-2 * math.log(0.975), 2)
    assert (p, z) == (pytest.approx(0.05, abs=1e-14), pytest.approx(1.6448536269514722, abs=1e-12))
    with pytest.raises(Problem):
        sp.normal_score(0.0, 0)
    with pytest.raises(Problem):
        sp.normal_score(1e6, 10)


def test_composite_on_600():
    parts = [(35.0, 30), (12.0, 21), (950.0, 900)]
    slow = [slow_chi2_at(slow_tails(x, k)[0], 600) for x, k in parts]
    chi2, df, z = sp.composite_on_600(parts)
    assert df == 1800
    assert chi2 == pytest.approx(math.fsum(slow), rel=1e-9)
    assert z == pytest.approx(slow_z(slow_tails(math.fsum(slow), 1800)[0]), abs=1e-7)


# --------------------------------------------------------------------------
# The registry as GCP has it
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def events():
    return sp.load_events(REGISTRY, OVERRIDES)


# Typed by hand from the registry page (and, for the last six, the override table).
WINDOWS = {
    3: ["1998-08-20 17:15:00 17:44:59"],
    4: ["1998-09-03 01:00:00 03:59:59"],
    41: ["1999-12-22 05:27:36 05:32:23"],
    96: [
        "2001-12-09 18:15:00 22:14:59", "2001-12-14 00:06:00 04:05:59", "2001-12-14 04:35:00 08:34:59",
        "2001-12-14 05:03:00 09:02:59", "2001-12-14 09:10:00 13:09:59",
    ],
    110: ["2002-06-20 15:48:00 19:47:59", "2002-06-23 15:06:00 19:05:59", "2002-06-23 18:57:00 22:56:59"],
    113: ["2002-08-22 12:00:00 12:19:59", "2002-08-22 22:20:00 22:39:59"],
    150: ["2003-09-10 12:00:00 12:19:59", "2003-09-10 14:30:00 14:49:59"],
    182: ["2004-09-03 02:09:59 03:11:59"],
    241: ["2007-05-20 04:00:00 06:59:59", "2007-05-20 10:00:00 12:59:59", "2007-05-20 21:00:00 23:59:59"],
    263: [
        "2008-05-04 12:00:00 12:02:59", "2008-05-04 13:00:00 13:03:59", "2008-05-04 14:00:00 14:02:59",
        "2008-05-04 15:00:00 15:02:59",
    ],
    340: [
        "2010-07-21 00:00:00 23:59:59", "2010-07-22 00:00:00 23:59:59", "2010-07-31 00:00:00 23:59:59",
        "2010-08-01 00:00:00 23:59:59",
    ],
    365: ["2011-02-05 10:00:00 11:59:59", "2011-02-06 10:00:00 11:59:59"],
    398: ["2011-10-23 10:00:00 2011-10-24 09:59:59"],
    84: ["2001-09-23 11:45:00 2001-09-27 23:29:59"],
    512: ["2015-12-03 00:00:00 23:59:59"],
    350: ["2010-11-03 12:00:00 19:59:59"],
    392: ["2011-09-22 00:00:00 05:59:59"],
    488: ["2014-10-22 14:00:00 19:59:59"],
    505: ["2015-06-18 00:00:00 07:59:59"],
    351: [f"2010-11-{d} 04:00:00 04:59:59" for d in range(12, 23)],
    274: [f"2008-09-{d} 15:45:00 16:24:59" for d in range(14, 21)],
}  # fmt: skip


def typed(i):
    out = []
    for text in WINDOWS[i]:
        p = text.split()
        out.append((at(f"{p[0]} {p[1]}"), at(f"{p[0]} {p[2]}" if len(p) == 3 else f"{p[2]} {p[3]}")))
    return tuple(out)


@pytest.mark.parametrize("i", sorted(WINDOWS))
def test_windows_of_the_registry(events, i):
    assert events[i].windows == typed(i)


def test_the_445_events(events):
    ids = json.loads((GIVEN / "compared_events.json").read_text())
    recipes = {i: sp.recipe_of(events[i]) for i in ids}
    two = [i for i, r in recipes.items() if r == 2]
    assert len(ids) == 445 and two == [*range(3, 10), *range(11, 17), 21, 22, 23, 24, 26, 27, 28, 29, 31, 32, 35, 36]
    assert {i for i in ids if len(events[i].windows) > 1} == {96, 110, 113, 150, 241, 263, 340, 351, 365}
    assert {i for i in ids if events[i].notes} == {340, 365}
    assert all((e - b + 1) % 900 == 0 for i in two for b, e in events[i].windows)
    assert {i: events[i].windows_from for i in ids if events[i].windows_from != "registry"} == {
        350: "override (rewrite)", 351: "override (repair)", 392: "override (repair)",
        488: "override (rewrite)", 505: "override (rewrite)",
    }  # fmt: skip
    # Rows inside HTML comments are not events: 226, 269 and 347 are those of the table.
    assert events[226].description == "Election 2006 Results" and events[269].description == "War ends in Georgia"
    assert events[347].description == "World Day of Interconnection" and 508 not in events


@pytest.mark.parametrize("i", [2, 37, 39, 40, 43, 44, 46, 48, 76, 79, 90, 97, 138, 210, 223, 250, 257, 274])
def test_events_without_a_calculation_are_refused(events, i):
    with pytest.raises(Problem):
        sp.recipe_of(events[i])


def test_the_registered_error_list():
    listed = sp.read_error_list(ERRORS)
    assert len(listed) == 76
    assert [r.egg for r in listed if r.end is None] == [224, 1251, 2006]
    assert {(r.egg, r.begin, 10**12 if r.end is None else r.end) for r in listed} == set(slow_list(ERRORS))


def test_a_bare_time_rolls_over_midnight(work):
    page = work / "r.html"
    page.write_text(
        registry_page(
            [1, "x", "2005-03-01 22:00:00<br>01:00:00<br />+02:00:00", "2005-03-01 22:59:59<br>01:09:59<br>02:09:59",
             "1-sec", "Stouffer Z", "Chisquare<br>600 df weight", "Yes"],
            [2, "y", "2005-03-02 00:00:00", "2005-03-01 23:59:59", "1-sec", "Stouffer Z", sp.PLAIN, "Yes"],
            [3, "z", "2005-03-09 10:00:00<br>2005-03-04 10:00:00<br>12:00:00",
             "2005-03-09 10:59:59<br>2005-03-04 10:59:59<br>12:59:59", "1-sec", "Stouffer Z", sp.PLAIN, "Yes"],
        )
    )  # fmt: skip
    got = sp.load_events(page, OVERRIDES)
    assert got[1].windows == (
        (at("2005-03-01 22:00:00"), at("2005-03-01 22:59:59")),
        (at("2005-03-02 01:00:00"), at("2005-03-02 01:09:59")),
        (at("2005-03-02 02:00:00"), at("2005-03-02 02:09:59")),
    )
    assert 2 not in got
    # The date is that of the most recent line that has one, not of the first.
    assert got[3].windows[2] == (at("2005-03-04 12:00:00"), at("2005-03-04 12:59:59"))


# --------------------------------------------------------------------------
# The made-up files, against the slow loop
# --------------------------------------------------------------------------

TRY = [3, 4, 41, 96, 113, 182, 241, 263, 350, 392, 398]


@pytest.mark.parametrize("i", TRY)
def test_made_up_files(events, i):
    m = sp.read_event(events[i], MADE_UP)
    same(sp.calculate(m, sp.read_error_list(ERRORS)), slow_event(MADE_UP, typed(i), 2 if i < 40 else 1, slow_list(ERRORS)))


@pytest.mark.parametrize(
    ("i", "ours", "slow"),
    [
        (41, {"low": 49, "high": 151}, {"low": 49, "high": 151}),
        (182, {"low": 54, "high": 146}, {"low": 54, "high": 146}),
        (263, {"low": None, "high": None}, {"low": -1, "high": 201}),
        (113, {"sd": 7.071}, {"sd2": 7.071**2}),
        (113, {"second_divisor": "window"}, {"fixed_n": True}),
        (3, {"block_divisor": "block"}, {"root900": True}),
        (4, {"block_divisor": "block", "low": 49, "high": 151}, {"root900": True, "low": 49, "high": 151}),
    ],
)
def test_options_against_the_slow_loop(events, i, ours, slow):
    m = sp.read_event(events[i], MADE_UP)
    got = sp.calculate(m, sp.read_error_list(ERRORS), Options(**ours))
    same(got, slow_event(MADE_UP, typed(i), m.recipe, slow_list(ERRORS), **slow))


def test_a_shifted_window_and_a_list_without_a_row_against_the_slow_loop(events):
    listed = sp.read_error_list(ERRORS)
    m = sp.read_event(events[41], MADE_UP, pad=(3600, 5))
    b, e = typed(41)[0]
    row = next(r for r in listed if r.egg == 1026)
    rest = [r for r in slow_list(ERRORS) if r[:2] != (1026, row.begin)]
    same(sp.calculate(m, listed, Options(shift_begin=-3600, shift_end=-3600)), slow_event(MADE_UP, ((b - 3600, e - 3600),), 1, slow_list(ERRORS)))
    same(sp.calculate(m, listed, Options(ignore_error_rows=(row.number,), shift_end=5)), slow_event(MADE_UP, ((b, e + 5),), 1, rest))


def test_the_command_line_writes_what_the_functions_give(events, work):
    out = work / "o.json"
    done = command(work, out, GIVEN / "try_events.json", MADE_UP, "--processes", "2")
    assert done.returncode == 0, done.stderr
    got = json.loads(out.read_text())
    listed = sp.read_error_list(ERRORS)
    assert [e["event"] for e in got["events"]] == TRY
    assert got["inputs"]["registry"]["is_the_registered_snapshot"] and got["inputs"]["error_list"]["is_the_registered_snapshot"]
    for e in got["events"]:
        r = sp.calculate(sp.read_event(events[e["event"]], MADE_UP), listed)
        assert (e["chi2"], e["df"], e["z"]) == (r.chi2, r.df, r.z)
        assert [(x["egg"], x["count"], x["sum"]) for x in e["eggs"]] == [(x.egg, x.count, x.sum) for x in r.eggs]
        assert [[at(b), at(x)] for b, x in e["windows"]] == [list(w) for w in typed(e["event"])]
    by_id = {e["event"]: e for e in got["events"]}
    assert set(by_id[241]) - set(by_id[3]) == {"two_tailed"}
    upper = slow_tails(by_id[241]["chi2"], by_id[241]["df"])[0]
    assert by_id[241]["two_tailed"]["z"] == pytest.approx(slow_z(2 * min(upper, 1 - upper)), abs=1e-8)
    # #96: the five windows one by one, by the slow loop, each put on 600 df.
    slow = [slow_event(MADE_UP, (w,), 1, slow_list(ERRORS)) for w in typed(96)]
    c = by_id[96]["composite_on_600"]
    assert [(w["df"], pytest.approx(w["chi2"], rel=1e-11)) for w in c["windows"]] == [(s["df"], s["chi2"]) for s in slow]
    total = math.fsum(slow_chi2_at(slow_tails(s["chi2"], s["df"])[0], 600) for s in slow)
    assert c["df"] == 3000 and c["chi2"] == pytest.approx(total, rel=1e-9)
    assert math.fsum(s["chi2"] for s in slow) == pytest.approx(by_id[96]["chi2"], rel=1e-11)


# --------------------------------------------------------------------------
# The format, and what stops the program
# --------------------------------------------------------------------------


def test_the_sample_on_the_format_page_reads(work):
    # Shape only: 30 seconds, 6 eggs, and the empty fields the page points out. Nothing is calculated.
    page = (PAGES / "basket_CSV_v2.html").read_text(encoding="utf-8")
    lines = [line for line in re.sub(r"<[^>]*>", "", page).split("\n") if re.match(r"1[0123],", line.strip())]
    path = put(work, "1998-09-16", "\n".join(x.strip().replace("&quot;", '"') for x in lines) + "\n")
    t0 = at("1998-09-16 14:00:00")
    t = sp.read_day(path, datetime(1998, 9, 16).date(), [(t0, t0 + 29)])
    assert t.values.shape == (30, 6) and t.eggs.tolist() == [1, 28, 33, 37, 1000, 1003]
    empty = [(int(a), int(b)) for a, b in zip(*(t.values == sp.MISSING).nonzero())]
    assert empty == [(2, 2), (7, 5), (9, 4), (9, 5), (12, 0), *((16, k) for k in range(6)), (25, 1), (25, 2), (25, 3)]


def good(**change):
    return day_text("2005-03-01 00:00:00", [7, 8], [[101, 102]] * 5, **change)


T0 = at("2005-03-01 00:00:00")
BROKEN = {
    "trial size 32": good(size=32),
    "header egg count": good(n_eggs=3),
    "header seconds": good(n=6),
    "header first second": good(first=T0 + 1),
    "header last second": good(last=T0 + 5),
    "header item missing": good().replace('10,4,200,"Trial size"\n', ""),
    "header item twice": good().replace('10,4,200,"Trial size"\n', '10,4,200,"Trial size"\n' * 2),
    "header number not a number": good().replace("10,4,200", "10,4,x"),
    "header of another type": "9,1,1,1\n" + good(),
    "no egg numbers": good().replace('12,"gmtime",,7,8\n', ""),
    "egg number twice": good().replace('12,"gmtime",,7,8\n', '12,"gmtime",,7,7\n'),
    "no data rows": good()[: good().index("13,")],
    "row too short": good().replace(f"13,{T0 + 2},,101,102", f"13,{T0 + 2},,101"),
    "row too long": good().replace(f"13,{T0 + 2},,101,102", f"13,{T0 + 2},,101,102,103"),
    "short and long rows that even out": good()
    .replace(f"13,{T0 + 1},,101,102", f"13,{T0 + 1},,101")
    .replace(f"13,{T0 + 2},,101,102", f"13,{T0 + 2},,101,102,103"),
    "row of another type": good().replace(f"13,{T0 + 2},", f"14,{T0 + 2},"),
    "blank row": good().replace(f"13,{T0 + 2},", f"\n13,{T0 + 2},"),
    "second repeated": good(seconds=[T0, T0 + 1, T0 + 1, T0 + 3, T0 + 4]),
    "second out of order": good(seconds=[T0, T0 + 2, T0 + 1, T0 + 3, T0 + 4]),
    "gap in the seconds": good(seconds=[T0, T0 + 1, T0 + 3, T0 + 4, T0 + 5]),
    "second not a number": good().replace(f"13,{T0 + 2},", "13,x,"),
    "no second": good().replace(f"13,{T0 + 2},", "13,,"),
    "another day": good(seconds=list(range(T0 + 86400, T0 + 86405))),
    "runs into the next day": day_text("2005-03-01 23:59:58", [7, 8], [[101, 102]] * 5),
    "value not a number": good().replace(f"13,{T0 + 2},,101", f"13,{T0 + 2},,1o1"),
    "value with a point": good().replace(f"13,{T0 + 2},,101", f"13,{T0 + 2},,101.0"),
    "time in words is another second": good(words=True).replace("00:00:02,101", "00:00:03,101"),
    "carriage returns": good().replace("\n", "\r\n"),
}


@pytest.mark.parametrize("what", sorted(BROKEN))
def test_a_file_not_as_described_stops(work, what):
    e = event(("2005-03-01 00:00:00", "2005-03-01 00:00:04"))
    put(work, "2005-03-01", good())
    assert sp.calculate(sp.read_event(e, work), ()).df == 5
    put(work, "2005-03-01", good(words=True))
    assert sp.calculate(sp.read_event(e, work), ()).df == 5
    put(work, "2005-03-01", BROKEN[what])
    with pytest.raises(Problem):
        sp.read_event(e, work)


def test_a_missing_doubled_or_cut_file_stops(work):
    e = event(("2005-03-01 00:00:00", "2005-03-02 00:00:04"))
    path = put(work, "2005-03-01", day_text("2005-03-01 00:00:00", [7], [[100]] * 86400))
    with pytest.raises(Problem, match="2005-03-02"):
        sp.read_event(e, work)
    put(work, "2005-03-02", day_text("2005-03-02 00:00:00", [7], [[100]] * 86400))
    assert sp.read_event(e, work).values.shape == (86405, 1)
    (work / "2005").mkdir()
    shutil.copy(path, work / "2005" / path.name)
    with pytest.raises(Problem):
        sp.read_event(e, work)
    path.unlink()
    assert sp.read_event(e, work).values.shape == (86405, 1)
    cut = work / "2005" / path.name
    cut.write_bytes(cut.read_bytes()[:-20])
    with pytest.raises(Problem):
        sp.read_event(e, work)


def test_leap_second_records(work):
    end = at("2005-12-31 23:59:59")
    rows = [[101], [102], [103], [104]]
    window = event(("2005-12-31 23:59:57", "2005-12-31 23:59:59"))
    # A repeat of 23:59:59, and the same stamped 23:59:60: dropped, on that date.
    text = day_text("2005-12-31 23:59:57", [7], rows, seconds=[end - 2, end - 1, end, end])
    put(work, "2005-12-31", text)
    m = sp.read_event(window, work)
    assert (m.leap_dropped, m.values[:, 0].tolist()) == (1, [101, 102, 103])
    text = day_text("2005-12-31 23:59:57", [7], rows, words=True, seconds=[end - 2, end - 1, end, end])
    put(work, "2005-12-31", text.replace("23:59:59,104", "23:59:60,104"))
    m = sp.read_event(window, work)
    assert (m.leap_dropped, m.values[:, 0].tolist()) == (1, [101, 102, 103])
    # On another date it stops.
    end = at("2006-12-31 23:59:59")
    put(work, "2006-12-31", day_text("2006-12-31 23:59:57", [7], rows, seconds=[end - 2, end - 1, end, end]))
    with pytest.raises(Problem):
        sp.read_event(event(("2006-12-31 23:59:57", "2006-12-31 23:59:59")), work)


@pytest.mark.parametrize(
    "row",
    [
        "47,2001-06-29 00:00:00,2001-06-30,5",
        "47,2001-06-29 00:00:00,later,5",
        "47,2001-06-31 00:00:00,2001-07-01 00:00:00,5",
        "47,2001-06-29 00:00:00,2001-06-28 00:00:00,5",
        "48,2001-06-29 00:00:00,2001-06-30 00:00:00,5",
        "47,2001-06-29 00:00:00,2001-06-30 00:00:00",
        "47,2001-06-29 00:00:00,2001-13-30 00:00:00,5",
    ],
)
def test_an_error_list_row_of_another_shape_stops(work, row):
    with pytest.raises(Problem):
        error_list(work, row)


def test_registry_and_overrides_that_do_not_fit_stop(work):
    page, table = work / "r.html", work / "o.json"
    row = [1, "x", "2005-03-01 00:00:00", "2005-03-01 00:59:59", "1-sec", "Stouffer Z", sp.PLAIN, "Yes"]
    entry = {
        "id": 1, "description": "x", "resolution": "1-sec", "recipe": "Stouffer Z", "statistic": sp.PLAIN,
        "windows": [["2005-04-01T00:00:00+00:00", "2005-04-01T00:59:59+00:00"]],
        "replaces_parsed_windows": [["2005-03-01T00:00:00+00:00", "2005-03-01T00:59:59+00:00"]],
    }  # fmt: skip

    def load(rows, *entries, version=3):
        page.write_text(registry_page(*rows))
        table.write_text(json.dumps({"schema_version": version, "overrides": list(entries)}))
        return sp.load_events(page, table)

    assert load([row], entry)[1].windows[0][0] == at("2005-04-01 00:00:00")
    # An entry that does not say it replaces a window leaves a readable row alone (§5.2), and says so.
    plain = {k: v for k, v in entry.items() if k != "replaces_parsed_windows"}
    assert load([row], plain)[1].windows[0][0] == at("2005-03-01 00:00:00") and load([row], plain)[1].notes
    wrong = [
        ([row], entry | {"replaces_parsed_windows": [["2005-03-01T00:00:00+00:00", "2005-03-01T01:59:59+00:00"]]}, 3),
        ([row], entry | {"recipe": "another"}, 3),
        ([row], entry | {"windows": []}, 3),
        ([row], entry | {"windows": [["2005-04-01T00:00:00+01:00", "2005-04-01T00:59:59+01:00"]]}, 3),
        ([row], entry, 2),
        ([row, row], entry, 3),
        ([row[:-1]], entry, 3),
        ([["one", *row[1:]]], entry, 3),
    ]
    for rows, e, version in wrong:
        with pytest.raises(Problem):
            load(rows, e, version=version)
    page.write_text("<table><tr><td>1</td></tr></table>")
    with pytest.raises(Problem):
        sp.load_events(page, OVERRIDES)


def command(work, out, ids, raw, *more):
    return subprocess.run(
        [sys.executable, "-I", str(PROGRAM), "--registry", str(REGISTRY), "--overrides", str(OVERRIDES),
         "--error-list", str(ERRORS), "--raw", str(raw), "--events", str(ids), "--out", str(out), *more],
        capture_output=True, text=True, cwd=work,
    )  # fmt: skip


def test_the_command_line_stops_names_every_problem_and_writes_nothing(work):
    for f in MADE_UP.iterdir():
        shutil.copy(f, work / f.name)
    text = gzip.decompress((work / "basketdata-2007-05-20.csv.gz").read_bytes()).decode()
    put(work, "2007-05-20", text.replace('10,4,200,"Trial size"', '10,4,32,"Trial size"'))
    (work / "basketdata-2011-10-24.csv.gz").unlink()
    ids, out = work / "ids.json", work / "o.json"
    ids.write_text(json.dumps([3, 241, 398, 250, 508]))
    done = command(work, out, ids, work, "--processes", "2")
    assert done.returncode == 1 and not out.exists()
    for words in ("trial size 32", "basketdata-2011-10-24", "Negative Stouffer Z", "event 508"):
        assert words in done.stderr
    ids.write_text("[3, 3]")
    assert command(work, out, ids, work).returncode == 1 and not out.exists()


if __name__ == "__main__":
    sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", __file__]))
