"""Breaks second_program.py on purpose, one place at a time, and runs the tests on each copy.

    python -I -B break_program.py

A break counts as caught only when pytest ran and a test failed (exit status 1). The
unbroken copy is run first and must pass. Copies are made beside this file and removed.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = (HERE / "second_program.py").read_text(encoding="utf-8")

BREAKS = {
    "the last second of a window is left out": (
        "rows = (m.seconds >= first[m.window]) & (m.seconds <= last[m.window])\n    due = last - first + 1",
        "rows = (m.seconds >= first[m.window]) & (m.seconds < last[m.window])\n    due = last - first",
    ),
    "55 is kept": ("remaining &= values > o.low", "remaining &= values >= o.low"),
    "145 is kept": ("remaining &= values < o.high", "remaining &= values <= o.high"),
    "an empty field is read as 0": ("out[length == 0] = MISSING\n    return out", "return out"),
    "an egg's column is taken by position, not by its number": (
        "values[rows[:, None], np.searchsorted(eggs, table.eggs)[None, :]] = table.values[at]",
        "values[rows[:, None], np.arange(table.eggs.size)[None, :]] = table.values[at]",
    ),
    "Recipe #1 divides by all eggs of the event": (
        "below = n[filled].astype(float)",
        "below = float(c.eggs.size)",
    ),
    "a second with no value counts in df": ("int(filled.sum())\n\n\ndef _recipe_2", "int(filled.size)\n\n\ndef _recipe_2"),
    "Recipe #2 divides by the root of 900": (
        "(s[filled] ** 2 / n[filled]).sum() / (o.sd * o.sd)",
        "(s[filled] ** 2 / BLOCK).sum() / (o.sd * o.sd)",
    ),
    "a short last piece is a block": ("range(a, b - BLOCK + 1, BLOCK)", "range(a, b, BLOCK)"),
    "blocks run on across windows": (
        "for a, b in zip(c.starts, c.starts[1:]):\n        for x",
        "for a, b in [(0, c.starts[-1])]:\n        for x",
    ),
    "an error-list row's last second is kept": ("(seconds <= (row.end or 0))", "(seconds < (row.end or 0))"),
    "an open row of the list ends at once": ("((row.end is None) | (seconds <= (row.end or 0)))", "(seconds <= (row.end or 0))"),
    "2001-06-31 reads as 1 July": (
        "end = _epoch(date(y, m, min(d, monthrange(y, m)[1])), _clock(e[2]))",
        "end = _epoch(date(y, m, 1), _clock(e[2])) + (d - 1) * DAY",
    ),
    "a bare time takes the cell's first date": (
        "t = _epoch(day, _clock(m[1]))",
        "t = _epoch(_date(_FULL.fullmatch(lines[0])[1]), _clock(m[1]))",
    ),
    "a bare time does not roll over midnight": ("while t < times[-1]:", "while False:"),
    "overrides that rewrite a window are not applied": (
        'windows, source = _override_windows(row.id, entry["windows"]), "override (rewrite)"',
        'source = "override (rewrite)"',
    ),
    "the lower tail gives Z": ("float(stats.norm.isf(upper)) if upper < 0.5", "float(stats.norm.ppf(upper)) if upper < 0.5"),
    "the count per egg is taken after the limits": (
        "count, off = _sums(c.values, c.kept, 0)",
        "count, off = _sums(c.values, c.remaining, 0)",
    ),
    "the trial size is not looked at": ('if items["10.4"] != 200:', 'if items["10.4"] == 0:'),
    "a gap or a repeat in the seconds passes": ("if (step != 1).any():", "if (step < 0).any():"),
    "problems are passed over by the command line": ("    if problems:\n        sys.stderr", "    if not out:\n        sys.stderr"),
}


def tests(program: Path) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--rootdir", str(HERE),
         "-c", "/dev/null", "--tb=no", "--color=no", str(HERE / "test_second_program.py")],
        capture_output=True, text=True, env=os.environ | {"SECOND_PROGRAM": str(program)},
    )  # fmt: skip
    failed = [x.split("::", 1)[1].split(" - ")[0] for x in done.stdout.splitlines() if x.startswith("FAILED")]
    return done.returncode, failed[0] if failed else done.stdout.strip().splitlines()[-1]


def main() -> int:
    folder = HERE / ".broken"
    folder.mkdir()
    missed = 0
    try:
        copy = folder / "second_program.py"
        copy.write_text(SOURCE, encoding="utf-8")
        status, said = tests(copy)
        print(f"unbroken: exit {status}, {said}", flush=True)
        if status != 0:
            return 2
        for name, (old, new) in BREAKS.items():
            if SOURCE.count(old) != 1:
                print(f"NOT MADE  {name}: its text stands {SOURCE.count(old)} times", flush=True)
                missed += 1
                continue
            copy.write_text(SOURCE.replace(old, new), encoding="utf-8")
            status, said = tests(copy)
            missed += status != 1
            print(f"{'caught' if status == 1 else 'MISSED'}  {name}: {said}", flush=True)
    finally:
        shutil.rmtree(folder)
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
