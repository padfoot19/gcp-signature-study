"""The comparison of a cleaned archive with the fetched files, on made-up files (section 11, amendment 2026-12-27, second entry).

    python -m pytest test_whole_archive.py -q

The archive is written here from a dictionary {second: {egg: value}} by the rules in words: a value GCP's list covers or outside
0 to 200 is not in it. Nothing of the program is used for it. Each fault is then put into one side alone.
"""

import csv
import gzip
import hashlib
import json
import random
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import whole_archive as wa
from test_diagnosis import CONFIGS, day_file

HERE = Path(__file__).resolve().parent
LIST, ARM = CONFIGS / "rotten_eggs_source.txt", CONFIGS / "rotten_eggs_prose_arm.json"
#: Egg 223 is in GCP's list for these days. Egg 111 is in the arm's list for 2000-06-22 alone.
DAYS, EGGS = (date(2000, 6, 21), date(2000, 6, 22), date(2000, 6, 24)), (111, 223, 1, 37)
#: 2000-06-23 has no file and is on the list of days not held.
GONE = date(2000, 6, 23)
SPAN = 600


def start(day):
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


def write_archive(folder, values, arm, unit="us", more_rows=()):
    rows = []
    for day, by_second in values.items():
        for second, by_egg in by_second.items():
            for egg, value in by_egg.items():
                out = egg == 223 or (arm == "error_list" and egg == 111 and day == date(2000, 6, 22))
                rows.append((second, egg, None if out or not 0 <= value <= 200 else float(value)))
    rows += list(more_rows)
    rows.sort(key=lambda row: row[:2])
    folder.mkdir(parents=True)
    scale = {"us": 10**6, "ns": 10**9}[unit]
    table = pa.table(
        {
            "timestamp": pa.array([s * scale for s, _, _ in rows], pa.int64()).cast(pa.timestamp(unit, tz="UTC")),
            "egg_id": pa.array([e for _, e, _ in rows], pa.int32()),
            "trial_sum": pa.array([v for _, _, v in rows], pa.float32()),
        }
    )
    pq.write_table(table, folder / "2000.parquet")


@pytest.fixture
def world(tmp_path):
    rng = random.Random(20261227)
    values = {
        day: {
            start(day) + k: {e: rng.randint(60, 140) for e in EGGS if rng.random() < 0.9} for k in range(SPAN)
        }
        for day in DAYS
    }
    values[DAYS[0]][start(DAYS[0]) + 5][37] = 255  # outside 0 to 200: in neither
    for day in DAYS:
        day_file(tmp_path / "raw", start(day), start(day) + SPAN - 1, values[day], EGGS)
    with (tmp_path / "gone.csv").open("w", newline="") as handle:
        csv.writer(handle).writerows([("day", "outcome", "seen", "evidence"), (GONE, "absent", "x", "HTTP 404")])
    return tmp_path, values


def run(folder, arm="primary", expect=0, gone="gone.csv", **changes):
    out = folder / f"out_{len(list(folder.glob('out_*')))}.json"
    said = {
        "arm": arm, "archive": folder / f"archive_{arm}", "raw": folder / "raw", "error-list": LIST, "not-held": folder / gone,
        "commit": "a" * 40, "out": out, "first": DAYS[0], "last": DAYS[2], "processes": 2, **({"more": ARM} if arm != "primary" else {}),
    }  # fmt: skip
    said.update(changes)
    argv = [x for k, v in said.items() if v is not None for x in (f"--{k}", str(v))]
    done = subprocess.run([sys.executable, HERE / "whole_archive.py", *argv], capture_output=True, text=True)
    assert (done.returncode != 0) == bool(expect), done.stderr
    return json.loads(out.read_text()) if not expect else done.stderr


def counted(values, arm):
    return sum(
        0 <= v <= 200 and e != 223 and not (arm == "error_list" and e == 111 and day == date(2000, 6, 22))
        for day, s in values.items() for by in s.values() for e, v in by.items()
    )  # fmt: skip


@pytest.mark.parametrize("arm", ["primary", "error_list"])
@pytest.mark.parametrize("unit", ["us", "ns"])
def test_an_archive_cleaned_by_the_rules_is_the_files(world, arm, unit):
    folder, values = world
    write_archive(folder / f"archive_{arm}", values, arm, unit)
    got = run(folder, arm)
    n = counted(values, arm)
    assert (got["total"]["archive"], got["total"]["second"], got["total"]["equal"]) == (n, n, n)
    assert got["days_that_differ"] == [] and got["total"]["days compared"] == 3 and got["total"]["days not held"] == 1
    assert got["days"][GONE.isoformat()] == {"held": False, "archive": 0}
    for day in DAYS:
        body = (folder / "raw" / f"basketdata-{day}.csv.gz").read_bytes()
        assert got["days"][day.isoformat()]["file_sha256"] == hashlib.sha256(body).hexdigest()
    year = (folder / f"archive_{arm}" / "2000.parquet").read_bytes()
    assert got["parquet_sha256"] == {"2000.parquet": hashlib.sha256(year).hexdigest()}
    assert (got["arm"], got["program_commit"]) == (arm, "a" * 40)
    assert got["error_list_sha256"] == hashlib.sha256(LIST.read_bytes()).hexdigest()
    assert got["more_sha256"] == (hashlib.sha256(ARM.read_bytes()).hexdigest() if arm != "primary" else None)


def test_the_two_archives_are_not_the_same(world):
    """The primary archive compared as the arm's: the arm's row shows, so the list given is the one used."""
    folder, values = world
    write_archive(folder / "archive_error_list", values, "primary")
    got = run(folder, "error_list")
    assert got["days_that_differ"] == ["2000-06-22"]
    assert got["total"]["only_archive"] == counted(values, "primary") - counted(values, "error_list") > 0


@pytest.mark.parametrize("fault", ["changed", "missing", "added", "out_of_range", "listed_egg", "twice", "swapped"])
def test_one_wrong_value_shows(world, fault):
    folder, values = world
    kept = {d: {s: dict(by) for s, by in x.items()} for d, x in values.items()}
    day, second = DAYS[1], start(DAYS[1]) + 100
    row = kept[day][second]
    row.update({1: 90, 37: 110})
    values[day][second].update({1: 90, 37: 110})
    day_file(folder / "raw", start(day), start(day) + SPAN - 1, values[day], EGGS)
    more = []
    if fault == "changed":
        row[1] = 91
    elif fault == "missing":
        del row[1]
    elif fault == "added":
        more = [(second, 900, 100.0)]
    elif fault == "out_of_range":
        more = [(start(DAYS[0]) + 5, 37, 255.0)]
    elif fault == "listed_egg":
        more = [(second, 223, 100.0)]
    elif fault == "twice":
        more = [(second, 1, 90.0)]
    else:
        row[1], row[37] = 110, 90
    write_archive(folder / "archive_primary", kept, "primary", more_rows=more)
    got = run(folder)
    where, kind, n = {
        "changed": ("2000-06-22", "differ", 1), "missing": ("2000-06-22", "only_second", 1), "added": ("2000-06-22", "only_archive", 1),
        "out_of_range": ("2000-06-21", "only_archive", 1), "listed_egg": ("2000-06-22", "only_archive", 1),
        "twice": ("2000-06-22", "twice", 1), "swapped": ("2000-06-22", "differ", 2),
    }[fault]  # fmt: skip
    assert got["days_that_differ"] == [where]
    assert {k: got["total"][k] for k in wa.DIFFERENCES} == {k: n if k == kind else 0 for k in wa.DIFFERENCES}


def test_days_that_cannot_be_compared_show(world):
    folder, values = world
    write_archive(folder / "archive_primary", values, "primary")
    broken = folder / "raw" / f"basketdata-{DAYS[0]}.csv.gz"
    broken.write_bytes(gzip.compress(gzip.decompress(broken.read_bytes()) + b"13,x,,garbage\n"))
    with (folder / "wrong.csv").open("w", newline="") as handle:  # lists a day with values; leaves out the one without a file
        csv.writer(handle).writerows([("day", "outcome", "seen", "evidence"), (DAYS[1], "absent", "x", "HTTP 404")])
    got = run(folder, gone="wrong.csv")
    assert got["days_that_differ"] == ["2000-06-21", "2000-06-22", "2000-06-23"]
    assert "not_read" in got["days"]["2000-06-21"] and "not_read" in got["days"]["2000-06-23"]


def test_a_day_the_archive_lacks_shows(world):
    folder, values = world
    write_archive(folder / "archive_primary", {d: v for d, v in values.items() if d != DAYS[2]}, "primary")
    assert run(folder)["days_that_differ"] == ["2000-06-24"]


def test_each_yearly_file_is_named_by_its_own_hash(world):
    """The span begins in 1999, of which the archive has no file: the one hash is 2000's, under its own name."""
    folder, values = world
    write_archive(folder / "archive_primary", values, "primary")
    listed = [("day", "outcome", "seen", "evidence"), (GONE, "absent", "x", "HTTP 404"), (date(1999, 12, 31), "absent", "x", "HTTP 404")]
    year = (folder / "archive_primary" / "2000.parquet").read_bytes()
    more = [(d, "absent", "x", "HTTP 404") for d in (date.fromordinal(k) for k in range(date(2000, 1, 1).toordinal(), DAYS[0].toordinal()))]
    with (folder / "gone_too.csv").open("w", newline="") as handle:
        csv.writer(handle).writerows(listed + more)
    got = run(folder, gone="gone_too.csv", first=date(1999, 12, 31), last=DAYS[0])
    assert got["days_that_differ"] == []
    assert got["parquet_sha256"] == {"2000.parquet": hashlib.sha256(year).hexdigest()}


def test_the_arms_list_goes_with_the_arm(world):
    folder, values = world
    write_archive(folder / "archive_primary", values, "primary")
    run(folder, expect=1, more=ARM)
    run(folder, "error_list", expect=1, more=None, archive=folder / "archive_primary")


def test_the_main_set_is_the_default():
    assert (wa.FIRST, wa.LAST) == (date(2000, 1, 1), date(2015, 12, 31))
