"""The stage-2 helper pack's task: which indices a fourth pack runs beside the three.

The oracle is the rule its header states, applied by hand to a state written here:

* an index any pack's ``exits.txt`` records with a non-zero exit runs;
* any other index of pack 0 or 2 is skipped;
* any other index of pack 1 is skipped if pack 1 has started it, and otherwise runs only if at
  least ``MARGIN`` of pack 1's indices below it are unstarted.

The stage-2 job file is replaced by a stub that appends its ``PBS_ARRAY_INDEX`` to a file, so what
ran is read off that file, not off the helper's messages. The table is the real one: the three
lines of ``seq k 3 999`` the packs were submitted with (``docs/preregistration_design_notes.md``,
2026-11-13, stage 2), not a small table in the shape the rule expects.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
HELPER = _ROOT / "scripts/hpc/calibration/study1_phase4_partial_windows_stage2_helper.sh"
HPC = _ROOT / "scripts/hpc"
N_TASKS = 1000

PACKS = [list(range(k, N_TASKS, 3)) for k in range(3)]


def _state(tmp_path: Path, *, started1: int, exits: dict[int, list[tuple[int, int]]]) -> Path:
    """Write the three packs' table and logs: pack 1 started its first ``started1`` indices."""
    (tmp_path / "packs.txt").write_text(
        "".join(" ".join(map(str, line)) + " \n" for line in PACKS), encoding="utf-8"
    )
    logs = tmp_path / "packs"
    for k in range(3):
        (logs / f"pack_{k}").mkdir(parents=True)
        lines = "".join(f"{i} {rc}\n" for i, rc in exits.get(k, []))
        (logs / f"pack_{k}" / "exits.txt").write_text(lines, encoding="utf-8")
    for i in PACKS[1][:started1]:
        (logs / "pack_1" / f"task_{i}.out").write_text("", encoding="utf-8")
    stub = tmp_path / "stage2.pbs"
    stub.write_text('echo "$PBS_ARRAY_INDEX" >> "$RAN"\n', encoding="utf-8")
    return stub


def _env(tmp_path: Path, stub: Path, **extra: str) -> dict[str, str]:
    return {
        **os.environ,
        "STAGE2_TASK": str(stub),
        "PACKS": str(tmp_path / "packs.txt"),
        "PACK_LOGS": str(tmp_path / "packs"),
        "RAN": str(tmp_path / "ran.txt"),
        **extra,
    }


def _ran(tmp_path: Path) -> list[int]:
    path = tmp_path / "ran.txt"
    if not path.exists():
        return []
    return [int(x) for x in path.read_text(encoding="utf-8").split()]


def _one(tmp_path: Path, stub: Path, index: int, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HELPER)],
        capture_output=True,
        text=True,
        env=_env(tmp_path, stub, PBS_ARRAY_INDEX=str(index), **extra),
        check=False,
    )


class TestOneIndex:
    def test_a_failed_index_of_pack_0_runs_and_a_finished_or_unreached_one_does_not(
        self, tmp_path: Path
    ) -> None:
        stub = _state(tmp_path, started1=0, exits={0: [(12, 1), (15, 0)]})
        for i in (12, 15, 18):  # failed, succeeded, not reached (no line)
            assert _one(tmp_path, stub, i).returncode == 0
        assert _ran(tmp_path) == [12]

    def test_a_failed_index_of_pack_2_runs(self, tmp_path: Path) -> None:
        stub = _state(tmp_path, started1=0, exits={2: [(998, 3)]})
        assert _one(tmp_path, stub, 998).returncode == 0
        assert _one(tmp_path, stub, 995).returncode == 0
        assert _ran(tmp_path) == [998]

    @pytest.mark.parametrize("margin", ["36", "0"])
    def test_an_index_pack_1_started_is_left_to_it_unless_it_failed_there(
        self, tmp_path: Path, margin: str
    ) -> None:
        """At margin 0 too: pack 1 starts in order, so only this check, not the margin, holds there."""
        stub = _state(tmp_path, started1=10, exits={1: [(1, 0), (4, 1)]})
        for i in (1, 4, 7):  # finished, failed, still running (started, no line)
            assert _one(tmp_path, stub, i, HELPER_MARGIN=margin).returncode == 0
        assert _ran(tmp_path) == [4]

    @pytest.mark.parametrize("margin", [36, 5])
    def test_an_unstarted_index_of_pack_1_runs_exactly_when_margin_unstarted_lie_below(
        self, tmp_path: Path, margin: int
    ) -> None:
        """At the boundary: the index with exactly ``margin`` unstarted below runs, the next down not."""
        started = 100
        stub = _state(tmp_path, started1=started, exits={})
        at = PACKS[1][started + margin]  # pack 1's indices started+0 .. started+margin-1 lie below
        below = PACKS[1][started + margin - 1]
        extra = {} if margin == 36 else {"HELPER_MARGIN": str(margin)}
        assert _one(tmp_path, stub, at, **extra).returncode == 0
        assert _one(tmp_path, stub, below, **extra).returncode == 0
        assert _ran(tmp_path) == [at]

    @pytest.mark.parametrize("index", ["1000", "x", ""])
    def test_an_index_in_no_pack_is_a_usage_error(self, tmp_path: Path, index: str) -> None:
        stub = _state(tmp_path, started1=0, exits={})
        proc = subprocess.run(
            ["bash", str(HELPER)],
            capture_output=True,
            text=True,
            env=_env(tmp_path, stub, PBS_ARRAY_INDEX=index),
            check=False,
        )
        assert proc.returncode == 2
        assert _ran(tmp_path) == []


def test_through_the_packer_the_helper_runs_the_failures_and_pack_1_s_top_down_to_the_margin(
    tmp_path: Path,
) -> None:
    """The real entry point: ``pack_parallel.pbs`` over the helper list the header composes.

    Pack 1 has started its first 200 of 333; packs 0 and 2 have failed three tasks between them.
    By the rule, the helper runs those three and pack 1's top ``133 - 36 = 97`` unstarted
    indices, and nothing else. The three packs' own ``exits.txt`` files are left as they were.
    """
    exits = {0: [(12, 1), (84, 1), (15, 0)], 2: [(500, 3), (2, 0)], 1: [(1, 0)]}
    stub = _state(tmp_path, started1=200, exits=exits)
    helper_list = PACKS[0] + PACKS[2] + sorted(PACKS[1], reverse=True)
    (tmp_path / "packs_helper.txt").write_text(
        " ".join(map(str, helper_list)) + "\n", encoding="utf-8"
    )
    before = {k: (tmp_path / f"packs/pack_{k}/exits.txt").read_bytes() for k in range(3)}
    proc = subprocess.run(
        ["bash", str(HPC / "pack_parallel.pbs")],
        capture_output=True,
        text=True,
        env=_env(
            tmp_path,
            stub,
            PACKER=str(HPC / "pack_parallel.sh"),
            TASK_SCRIPT=str(HELPER),
            PACK_FILE=str(tmp_path / "packs_helper.txt"),
            LOGDIR=str(tmp_path / "packs_helper"),
            PBS_ARRAY_INDEX="0",
            NCPUS="4",
        ),
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    unstarted = PACKS[1][200:]
    expected = {12, 84, 500} | set(unstarted[36:])
    assert len(unstarted[36:]) == 97  # indices 200+36 .. 332: each has >= 36 unstarted below
    assert sorted(_ran(tmp_path)) == sorted(expected)
    after = {k: (tmp_path / f"packs/pack_{k}/exits.txt").read_bytes() for k in range(3)}
    assert after == before
    helper_exits = (tmp_path / "packs_helper/pack_0/exits.txt").read_text(encoding="utf-8")
    assert len(helper_exits.splitlines()) == len(helper_list)
