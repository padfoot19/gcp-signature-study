"""``scripts/hpc/pack_multinode.pbs``: one PBS job of several chunks, each packing its own shard.

The oracle is the launcher's contract as its header states it: every index in the pack file runs
exactly once, dealt round-robin in file order to the chunks in ``$PBS_NODEFILE`` order; each chunk
runs on its own node at most ``CHUNK_NCPUS`` tasks at once; the variables named in ``PASS_VARS``
reach every task; the job fails if any chunk fails or leaves no exit code, and refuses a bad pack
file before any chunk starts.

``pbsdsh`` is replaced by a shim on ``PATH`` that runs the command under ``env -i``: a pbsdsh task
is not promised the job's environment, so the shim gives it none, and the variables a task sees
are only those the launcher's env file carries. The shim records which chunk index it was given,
so the test can tell the shards apart.

The shim also points the shard at a stand-in for the node's login profile (``PACK_PROFILE``),
which reads a variable it never sets and defines ``module``, as Vanda's does: on 2026-12-09 that
profile ended every shard under ``set -u`` before it wrote an exit code, which a machine with no
module system could not show.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

HPC = Path(__file__).resolve().parents[1] / "scripts" / "hpc"

_SHIM = """#!/bin/bash
# pbsdsh -n S -- PROGRAM ARGS...: run PROGRAM as chunk S's node would, with no inherited environment.
[ "$1" = -n ] && [ "$3" = -- ] || { echo "shim: unexpected args $*" >&2; exit 64; }
node=$2; shift 3
echo "$node" >> "{log}/shim_calls.txt"
if [ -n "${FAIL_LAUNCH_ON:-}" ] && [ "$node" = "$FAIL_LAUNCH_ON" ]; then exit 1; fi
exec env -i PATH=/usr/bin:/bin HOME="$HOME" FAKE_NODE="$node" PACK_PROFILE="{log}/profile.sh" \
  FAIL_MODULE="${FAIL_MODULE:-none}" "$@"
"""

_MODULES_INIT = """# Vanda's /etc/sysconfig/modules/init.sh, line 1, reads ENABLE_LMOD, which nothing sets.
if [ "$ENABLE_LMOD" = 1 ]; then :; fi
module() {
  echo "$FAKE_NODE $*" >> "{log}/module_calls.txt"
  [ "$2" != "${FAIL_MODULE:-none}" ]
}
"""

_TASK = """#!/bin/bash
echo "$PBS_ARRAY_INDEX ${FAKE_NODE:-?} ${NCPUS:-?} ${PASSED:-unset} ${NOT_PASSED:-unset}" >> "{out}/ran.txt"
[ "$PBS_ARRAY_INDEX" = "${FAIL_INDEX:-none}" ] && exit 3
exit 0
"""


def _run(
    tmp_path: Path,
    pack: str,
    nodes: int,
    *,
    fail_index: str | None = None,
    fail_launch_on: str | None = None,
    fail_module: str | None = None,
    chunk_ncpus: str = "2",
) -> subprocess.CompletedProcess[str]:
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    shim = bindir / "pbsdsh"
    shim.write_text(_SHIM.replace("{log}", str(tmp_path)), encoding="utf-8")
    shim.chmod(0o755)
    (tmp_path / "profile.sh").write_text(
        _MODULES_INIT.replace("{log}", str(tmp_path)), encoding="utf-8"
    )
    task = tmp_path / "task.sh"
    task.write_text(_TASK.replace("{out}", str(tmp_path)), encoding="utf-8")
    packs = tmp_path / "packs.txt"
    packs.write_text(pack, encoding="utf-8")
    nodefile = tmp_path / "nodefile"
    nodefile.write_text("".join(f"node{i}\n" for i in range(nodes)), encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "PACKER": str(HPC / "pack_parallel.sh"),
        "SHARD": str(HPC / "pack_shard.sh"),
        "TASK_SCRIPT": str(task),
        "PACK_FILE": str(packs),
        "LOGDIR": str(tmp_path / "logs"),
        "CHUNK_NCPUS": chunk_ncpus,
        "PBS_NODEFILE": str(nodefile),
        "LOAD_MODULES": "git/2.45.1 other/1",
        "PASS_VARS": "PASSED FAIL_INDEX",
        "PASSED": "yes it is",
        "NOT_PASSED": "leaked",
        "FAIL_INDEX": fail_index or "none",
    }
    if fail_launch_on is not None:
        env["FAIL_LAUNCH_ON"] = fail_launch_on
    if fail_module is not None:
        env["FAIL_MODULE"] = fail_module
    return subprocess.run(
        ["bash", str(HPC / "pack_multinode.pbs")],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _ran(tmp_path: Path) -> list[list[str]]:
    path = tmp_path / "ran.txt"
    if not path.exists():
        return []
    return [line.split(" ", 2) for line in path.read_text(encoding="utf-8").splitlines()]


def test_every_index_runs_once_dealt_round_robin_to_the_chunks(tmp_path: Path) -> None:
    proc = _run(tmp_path, "7 3 9\n1 4\n12 5\n", nodes=3)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    ran = _ran(tmp_path)
    by_index = {r[0]: r[1] for r in ran}
    assert sorted(by_index, key=int) == ["1", "3", "4", "5", "7", "9", "12"]
    assert len(ran) == 7
    # file order 7 3 9 1 4 12 5 -> chunk 0: 7 1 5, chunk 1: 3 4, chunk 2: 9 12
    assert by_index == {"7": "0", "1": "0", "5": "0", "3": "1", "4": "1", "9": "2", "12": "2"}


def test_each_task_sees_the_passed_variables_and_the_chunk_cores_and_nothing_else(
    tmp_path: Path,
) -> None:
    proc = _run(tmp_path, "0 1 2 3", nodes=2, chunk_ncpus="5")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    for _, _, rest in _ran(tmp_path):
        ncpus, tail = rest.split(" ", 1)
        assert ncpus == "5"
        assert tail == "yes it is unset"


def test_each_chunk_loads_the_modules_under_an_init_that_reads_unset_variables(
    tmp_path: Path,
) -> None:
    proc = _run(tmp_path, "0 1 2 3 4", nodes=2)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    calls = sorted((tmp_path / "module_calls.txt").read_text(encoding="utf-8").splitlines())
    assert calls == [
        "0 load git/2.45.1",
        "0 load other/1",
        "1 load git/2.45.1",
        "1 load other/1",
    ]
    assert len(_ran(tmp_path)) == 5


def test_a_module_that_does_not_load_stops_the_shard_before_any_task(tmp_path: Path) -> None:
    proc = _run(tmp_path, "0 1 2 3", nodes=2, fail_module="other/1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert _ran(tmp_path) == []
    for chunk in ("chunk_0", "chunk_1"):
        assert (tmp_path / "logs" / chunk / "rc").read_text().strip() == "4"


def test_a_failed_task_fails_the_job_and_the_rest_still_run(tmp_path: Path) -> None:
    proc = _run(tmp_path, "0 1 2 3 4 5", nodes=2, fail_index="2")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert len(_ran(tmp_path)) == 6
    assert (tmp_path / "logs" / "chunk_0" / "rc").read_text().strip() == "1"
    assert (tmp_path / "logs" / "chunk_1" / "rc").read_text().strip() == "0"


def test_a_chunk_that_never_starts_fails_the_job(tmp_path: Path) -> None:
    """pbsdsh's own exit code is not relied on: a chunk with no rc file counts as failed."""
    proc = _run(tmp_path, "0 1 2 3", nodes=2, fail_launch_on="1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "chunk 1 on node1 exit none" in proc.stdout
    assert sorted(r[0] for r in _ran(tmp_path)) == ["0", "2"]


def test_more_chunks_than_tasks_launches_only_chunks_with_work(tmp_path: Path) -> None:
    proc = _run(tmp_path, "4 8", nodes=5)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    calls = (tmp_path / "shim_calls.txt").read_text().split()
    assert sorted(calls) == ["0", "1"]  # the chunks start together, in no fixed order


@pytest.mark.parametrize("pack", ["", "   \n", "1 2 2", "1 x 3", "1 -2"])
def test_a_bad_pack_file_exits_2_before_any_chunk(tmp_path: Path, pack: str) -> None:
    proc = _run(tmp_path, pack, nodes=2)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert not (tmp_path / "shim_calls.txt").exists()
    assert _ran(tmp_path) == []


def test_a_missing_variable_exits_2(tmp_path: Path) -> None:
    proc = subprocess.run(
        ["bash", str(HPC / "pack_multinode.pbs")],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"]},
        check=False,
    )
    assert proc.returncode == 2


def test_a_previous_runs_exit_code_does_not_pass_a_chunk_that_never_starts(tmp_path: Path) -> None:
    """A resubmission into the same LOGDIR: chunk 1's rc of 0 from before must not count."""
    stale = tmp_path / "logs" / "chunk_1"
    stale.mkdir(parents=True)
    (stale / "rc").write_text("0\n", encoding="utf-8")
    proc = _run(tmp_path, "0 1 2 3", nodes=2, fail_launch_on="1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "chunk 1 on node1 exit none" in proc.stdout
