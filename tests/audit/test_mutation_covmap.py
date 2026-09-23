"""The coverage map keys every line of an executed statement, not only the line coverage names.

``coverage.py`` reports a multi-line statement under its first line. Mutants sit on their node's
line, so a constant on line 86 of a ``frozenset`` literal starting on line 84 found no key, and the
audited campaign's zero-coverage pass recorded **973** mutants on executed statements as "no test
executes this line" — 973 of the 1,323 it called unreached (invariants lens I2, 2026-09-23).

The oracle is the toy module's own construction: which statements its test executes is known by
writing it, and the map is built by the real ``covmap.py`` over a real ``coverage.py`` run, not
from a coverage payload written here (``docs/testing_instructions.md`` §2.8).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

_MODULE = """\
TABLE = frozenset(
    {
        1,
        2,
    }
)


def f(
    a=1,
    b=2,
):
    total = sum(
        [a,
         b]
    )
    return total


def never(
    x=3,
):
    return (
        x
        + 1
    )
"""

_TEST = "from gcpsig.m import TABLE, f\n\n\ndef test_f():\n    assert f() == 3 and 1 in TABLE\n"


def _covmap(tmp_path: Path) -> dict[str, list[str]]:
    toy = tmp_path / "toy"
    (toy / "src" / "gcpsig").mkdir(parents=True)
    (toy / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    (toy / "src" / "gcpsig" / "m.py").write_text(_MODULE, encoding="utf-8")
    (toy / "tests").mkdir()
    (toy / "tests" / "test_m.py").write_text(_TEST, encoding="utf-8")
    script = str(REPO / "scripts" / "mutation" / "covmap.py")
    out = tmp_path / "cov"
    for extra in (["--shard", "0", "--of", "1"], ["--merge"]):
        proc = subprocess.run(
            [sys.executable, script, "--repo", str(toy), "--out", str(out), *extra],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
    covmap: dict[str, list[str]] = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
    return covmap


def test_every_line_of_an_executed_statement_is_keyed_and_no_line_of_an_unexecuted_one(
    tmp_path: Path,
) -> None:
    covmap = _covmap(tmp_path)
    keyed = {int(k.rsplit(":", 1)[1]) for k in covmap if k.startswith("src/gcpsig/m.py:")}
    # Executed: the frozenset literal (1-6), both `def` headers with their default lines (9-12,
    # 20-22 — a `def` runs at import), and f's body (13-17).
    executed = set(range(1, 7)) | set(range(9, 18)) | set(range(20, 23))
    # Never executed: the body of `never`, a four-line `return`.
    unexecuted = set(range(23, 27))
    assert executed <= keyed, sorted(executed - keyed)
    assert not unexecuted & keyed, sorted(unexecuted & keyed)
    assert covmap["src/gcpsig/m.py:3"] == ["tests/test_m.py"]
