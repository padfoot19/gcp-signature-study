"""Breaks the diagnosis's programs in one place at a time, in a scratch copy, and says whether test_diagnosis.py notices.

python break_diagnosis.py [processes] [archive]     ("archive": only the breaks of archive_sums.py, which need the study installed)
"""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = [
    ("archive_sums.py", "if a <= merged[-1][1]:", "if False:"),
    ("archive_sums.py", "have[1] += int(s)", "have[1] = int(s)"),
]
BREAKS = [
    ("decide.py", "LEAST, CHANCE = 5, 1e-3", "LEAST, CHANCE = 4, 1e-3"),
    ("decide.py", "max(moved, turned)", "moved"),
    (
        "decide.py",
        "for k in (2, 5, 10, 20) for s in (1, -1)",
        "for k in (2, 5, 10, 20) for s in (1, 1)",
    ),
    ("decide.py", 'left = [e for e in left if not e["matched"]]', "pass"),
    (
        "decide.py",
        ', e["eggs"] = f"cause {k}: {hit[\'name\']}", hit["eggs"]',
        ", _ = f\"cause {k}: {hit['name']}\", None",
    ),
    ("decide.py", "<= 1e-6", "<= 1e-5"),
    ("decide.py", "return True  # GCP gives", "return False  # GCP gives"),
    ("decide.py", 'row["half"] = 2 * a >= len(miss)', 'row["half"] = True'),
    ("decide.py", "pmf[: seen + 1].sum()", "pmf[: seen].sum()"),
    ("decide.py", "FEW = 10", "FEW = 1"),
    ("decide.py", "COVER = 0.8", "COVER = 0.7"),
    ("decide.py", 'if z is None or (first["df"] and df not in first["df"]):', "if z is None:"),
    ("decide.py", "len(miss) >= FEW", "len(miss) >= 0"),
    ("readings.py", "(49, 151)", "(50, 150)"),
    ("readings.py", "math.floor(a_second.mean() + 0.5)", "math.floor(a_second.mean())"),
    (
        "readings.py",
        "(2 * have.sum(axis=0) >= have.shape[0])",
        "(2 * have.sum(axis=0) > 1.2 * have.shape[0])",
    ),
    ("readings.py", '("an hour later", 3600, 3600)', '("an hour later", 3600, 3599)'),
    ("readings.py", "e - QUARTER + 2, QUARTER", "e - QUARTER + 1, QUARTER"),
    ("readings.py", 'unix(r["end_utc"]) - 1', 'unix(r["end_utc"])'),
    ("readings.py", "\n        (3600, 0),\n        (0, 3600),", ""),
    ("readings.py", "[c.window]", "[0]"),
    ("readings.py", "together if say", "one if say"),
    ("first_values.py", "by_registry(results_table(results), numbers)", "results_table(results)"),
    ("first_values.py", "        if n in gone:\n            continue\n", ""),
    ("first_values.py", "HALF = 0.0005", "HALF = 0.005"),
    ("first_values.py", "FIXES = 0.005", "FIXES = 0.05"),
    ("first_values.py", "if not same(u, v):", "if False:"),
    ("tables.py", "list(range(len(out)))", "sorted(out)"),
    ("tables.py", "if any(row):", "if False:"),
    ("tables.py", "DIFFERS = 9", "DIFFERS = 10"),
    ("tables.py", "(x == 0) != (y == 0) or ", ""),
    ("form.py", "a - a % sp.DAY + sp.DAY - 1", "a - a % sp.DAY + sp.DAY"),
    ("form.py", "for k in range(3):", "for k in range(2):"),
]


def attempt(case: tuple[str, str, str] | None, which: str = "not cleaned_archive") -> str:
    with tempfile.TemporaryDirectory() as t:
        root = Path(t) / "repo"
        d = root / "scripts" / "check2_diagnosis"
        shutil.copytree(HERE, d, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(HERE.parents[1] / "configs", root / "configs")
        g = root / "src/gcpsig/acquisition/_gcp_format.py"
        g.parent.mkdir(parents=True)
        shutil.copy(HERE.parents[1] / "src/gcpsig/acquisition/_gcp_format.py", g)
        if case:
            text = (d / case[0]).read_text()
            if text.count(case[1]) != 1:
                return f"NOT ONE PLACE  {case}"
            (d / case[0]).write_text(text.replace(case[1], case[2]))
        r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-p", "no:xdist", "-k", which, "test_diagnosis.py"], cwd=d, capture_output=True, text=True, env={**os.environ, "PY_COLORS": "0"})  # fmt: skip
        last = next(
            (x for x in r.stdout.splitlines() if x.startswith("FAILED")),
            r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:],
        )
        return f"{ {0: 'passes', 1: 'caught'}.get(r.returncode, 'DID NOT RUN') }  {case or 'nothing broken'}  {last[:110]}"


if __name__ == "__main__":
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
        archive = "archive" in sys.argv
        cases = [None, *(ARCHIVE if archive else BREAKS)]
        for line in pool.map(
            attempt, cases, ["cleaned_archive" if archive else "not cleaned_archive"] * len(cases)
        ):
            print(line, flush=True)
