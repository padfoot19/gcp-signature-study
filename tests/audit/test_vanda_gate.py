"""``scripts/hpc/gate/vanda_gate.sh``, run as real bash against a stub Vanda.

**Why this file exists.** On 2026-12-06 two launches of the gate at one commit shared the staging
directory ``gate/incoming/<sha12>`` on Vanda: the second launch's ``args.1`` replaced the first's,
so job 1708354 ran the second launch's pytest arguments, and the second launch then failed on
``mv: cannot stat args.*``. The same day a launch exited 1 with no message because the gates
clone lacked the bundle's basis commit (the local origin/main was ahead of the clone's), and
``git bundle verify -q`` on Vanda's login node (git 2.43.5) reports a missing prerequisite by its
exit status alone. Nothing ran the script under test before this file.

**Stubs.** ``ssh`` runs its command under a temporary remote home with ``bash -c``, the words
joined as sshd joins them for the login shell and stdin passed through for the heredoc. ``scp``
copies, ``HOST:PATH`` naming PATH under that home. On the remote ``PATH``, ``qsub`` stands in
for PBS and runs nothing: it copies each ``args.N`` of the run to ``pytest.N.log``, so a run's log
holds exactly the arguments the job would have been given, and writes ``exit.txt``; ``qstat``
reports every job finished. git and the file tools are the system's, the ``PATH`` cut to the
system directories (:data:`tests._system_path.SYSTEM_PATH`). The remote ``date`` reads a clock
that only the remote ``sleep`` moves, so two launches reach their run directory in the same
second every time, not by luck. ``VANDA_HOST`` names a host that does not resolve.

The oracle in every case is the pytest arguments each launch was given: the log its own run
brought back must hold those and nothing else, and a refused launch must leave no staging
directory behind.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[2]
_GATE = _ROOT / "scripts" / "hpc" / "gate" / "vanda_gate.sh"
_DATE = shutil.which("date", path=SYSTEM_PATH)

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git", path=SYSTEM_PATH) is None or _DATE is None,
    reason="bash, git or date is not on the system PATH",
)


def _executable(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


_SSH = """#!/bin/bash
# ssh [-o OPTION]... HOST COMMAND...: COMMAND under the remote home, as sshd hands it to bash.
while [ "${1:-}" = -o ]; do shift 2; done
shift
case " $* " in
  *" bash -s "*)
    # STUB_BARRIER: hold the submission until STUB_BARRIER_N uploads have landed.
    if [ -n "${STUB_BARRIER:-}" ]; then
      n=0
      until [ "$(ls "$STUB_BARRIER" | wc -l)" -ge "$STUB_BARRIER_N" ]; do
        n=$((n + 1))
        [ "$n" -le 1200 ] || { echo "ssh stub: barrier timed out" >&2; exit 255; }
        sleep 0.05
      done
    fi
    ;;
esac
cd "$REMOTE_HOME" || exit 255
exec env HOME="$REMOTE_HOME" PATH="$REMOTE_PATH" bash -c "$*"
"""

_SCP = """#!/bin/bash
# scp [-q] [-o OPTION]... SOURCE... TARGET, HOST:PATH being PATH under the remote home.
[ -z "${STUB_SCP_FAIL:-}" ] || exit 1
files=()
while [ $# -gt 0 ]; do
  case $1 in -q) shift ;; -o) shift 2 ;; *) files+=("$1"); shift ;; esac
done
remote() { local p=${1#*:}; case $p in /*) ;; *) p=$REMOTE_HOME/$p ;; esac; printf '%s' "$p"; }
target=${files[-1]}
unset 'files[-1]'
case $target in *:*) target=$(remote "$target") ;; esac
rc=0
for src in "${files[@]}"; do
  case $src in
    *:*) for f in $(remote "$src"); do cp "$f" "$target" 2> /dev/null || rc=1; done ;;
    *) cp "$src" "$target" || rc=1 ;;
  esac
done
if [ -n "${STUB_BARRIER:-}" ] && [ "$rc" -eq 0 ]; then mktemp "$STUB_BARRIER/upload.XXXXXX" > /dev/null; fi
exit "$rc"
"""

_QSUB = """#!/bin/bash
# qsub ... SCRIPT: runs nothing. Each args.N of the run becomes its pytest.N.log.
run=$(dirname "${!#}")
for a in "$run"/args.*; do
  i=${a##*.}
  cp "$a" "$run/pytest.$i.log"
  echo "invocation $i rc=0" >> "$run/exit.txt"
done
echo "rc=0 wall_s=0" >> "$run/exit.txt"
echo "$(basename "$run").stub"
"""

_QSTAT = '#!/bin/bash\necho "    job_state = F"\n'

_DATE_STUB = """#!/bin/bash
# The run directory's timestamp: a clock that only `sleep` moves.
if [ "${1:-}" = "+%Y%m%dT%H%M%S" ]; then printf '20261206T1200%02d\\n' "$(cat "$STUB_CLOCK")"; exit 0; fi
exec @DATE@ "$@"
"""

_SLEEP_STUB = '#!/bin/bash\necho $(( $(cat "$STUB_CLOCK") + 1 )) > "$STUB_CLOCK"\n'


@dataclass(frozen=True)
class _World:
    """A local repository, its GitHub stand-in, and a remote home holding the gates clone."""

    tmp: Path
    local: Path
    origin: Path
    remote: Path
    env: dict[str, str]

    @property
    def clone(self) -> Path:
        return self.remote / "gcpsig-gates"

    def git(self, cwd: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    def commit(self, files: dict[str, str], message: str) -> str:
        """A commit on the local repository's HEAD, written with ``files``; its sha."""
        for name, text in files.items():
            (self.local / name).parent.mkdir(parents=True, exist_ok=True)
            (self.local / name).write_text(text, encoding="utf-8")
        self.git(self.local, "add", "-A")
        self.git(self.local, "commit", "-q", "-m", message)
        return self.git(self.local, "rev-parse", "HEAD")

    def launch(self, *argv: str, **env: str) -> subprocess.Popen[str]:
        return subprocess.Popen(
            ["bash", str(_GATE), *argv],
            cwd=self.local,
            env={**self.env, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def run(self, *argv: str, **env: str) -> subprocess.CompletedProcess[str]:
        proc = self.launch(*argv, **env)
        out, err = proc.communicate(timeout=120)
        return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)

    def staging(self) -> list[str]:
        incoming = self.remote / "gate" / "incoming"
        return sorted(p.name for p in incoming.iterdir()) if incoming.exists() else []

    def runs(self) -> list[Path]:
        return sorted((self.remote / "gate" / "runs").iterdir())


@pytest.fixture
def world(tmp_path: Path) -> _World:
    """origin (bare, holding the base commit), a local clone of it, and Vanda's clone of it."""
    local_bin, remote_bin = tmp_path / "bin", tmp_path / "remote_bin"
    local_bin.mkdir()
    remote_bin.mkdir()
    _executable(local_bin / "ssh", _SSH)
    _executable(local_bin / "scp", _SCP)
    _executable(remote_bin / "qsub", _QSUB)
    _executable(remote_bin / "qstat", _QSTAT)
    _executable(remote_bin / "date", _DATE_STUB.replace("@DATE@", str(_DATE)))
    _executable(remote_bin / "sleep", _SLEEP_STUB)
    clock = tmp_path / "clock"
    clock.write_text("0\n", encoding="utf-8")
    remote = tmp_path / "remote"
    remote.mkdir()
    (tmp_path / "home").mkdir()
    env = {
        "PATH": f"{local_bin}{os.pathsep}{SYSTEM_PATH}",
        "HOME": str(tmp_path / "home"),
        "LC_ALL": "C",
        "TMPDIR": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "VANDA_HOST": "stub@vanda.invalid",
        "GATE_RESULTS": str(tmp_path / "results"),
        "REMOTE_HOME": str(remote),
        "REMOTE_PATH": f"{remote_bin}{os.pathsep}{SYSTEM_PATH}",
        "STUB_CLOCK": str(clock),
    }
    seed = tmp_path / "seed"
    seed.mkdir()
    w = _World(tmp_path, tmp_path / "local", tmp_path / "origin.git", remote, env)
    (seed / "uv.lock").write_text("lock 1\n", encoding="utf-8")
    (seed / "README").write_text("base\n", encoding="utf-8")
    w.git(seed, "init", "-q", "-b", "main")
    w.git(seed, "add", "-A")
    w.git(seed, "commit", "-q", "-m", "base")
    w.git(tmp_path, "clone", "-q", "--bare", str(seed), str(w.origin))
    w.git(tmp_path, "clone", "-q", str(w.origin), str(w.local))
    w.git(tmp_path, "clone", "-q", str(w.origin), str(w.clone))
    (w.clone / "data").mkdir()
    return w


def _results(root: Path) -> dict[str, list[str]]:
    """Each run brought back under ``root``: its pytest.1.log, one argument a line."""
    if not root.exists():
        return {}
    return {
        d.name: (d / "pytest.1.log").read_text(encoding="utf-8").splitlines()
        for d in sorted(root.iterdir())
    }


def test_two_launches_at_one_commit_each_run_their_own_arguments(world: _World) -> None:
    """The 2026-12-06 collision: two uploads land before either submission, as on Vanda.

    The barrier holds each submission until both uploads are on the remote side, the interleaving
    that let the second ``args.1`` replace the first under the shared ``gate/incoming/<sha12>``.
    The clock puts both run directories in the same second. Each launch writes its results under
    a root of its own, so which run came back to which launch is read from the filesystem.
    """
    sha = world.commit({"a.txt": "change\n"}, "the commit under test")
    barrier = world.tmp / "barrier"
    barrier.mkdir()
    selections = {"first": ["-k", "first_selection"], "second": ["-k", "second_selection"]}
    procs = {
        name: world.launch(
            "--wait",
            sha,
            "--",
            *argv,
            GATE_RESULTS=str(world.tmp / f"results_{name}"),
            STUB_BARRIER=str(barrier),
            STUB_BARRIER_N="2",
        )
        for name, argv in selections.items()
    }
    errs = {name: p.communicate(timeout=120)[1] for name, p in procs.items()}
    for name, p in procs.items():
        assert p.returncode == 0, (name, errs[name])
    brought = {name: _results(world.tmp / f"results_{name}") for name in selections}
    for name, argv in selections.items():
        assert list(brought[name].values()) == [argv], (name, brought)
    # Both reached the run directory at 12:00:00; the one that found it taken moved to the next
    # second, the name keeping its form.
    run_names = sorted(next(iter(b)) for b in brought.values())
    assert run_names == [f"{sha[:12]}-20261206T120000", f"{sha[:12]}-20261206T120001"]
    assert len(world.runs()) == 2
    assert world.staging() == []


def test_one_launch_runs_its_arguments_and_leaves_no_staging_directory(world: _World) -> None:
    """Control for the collision case: the stubs carry one launch end to end."""
    sha = world.commit({"a.txt": "change\n"}, "the commit under test")
    done = world.run("--wait", sha, "--", "-k", "only", "--", "tests/x.py")
    assert done.returncode == 0, done.stderr
    (run,) = world.runs()
    assert run.name.startswith(f"{sha[:12]}-20261206T120000")
    assert sorted(p.name for p in run.glob("args.*")) == ["args.1", "args.2"]
    assert _results(world.tmp / "results") == {run.name: ["-k", "only"]}
    assert world.staging() == []


def _advance_origin_past_the_clone(world: _World) -> str:
    """Push a commit to origin after Vanda's clone was made: local origin/main is then ahead.

    Returns the sha of a commit on top of it, whose bundle needs the pushed commit as its basis.
    """
    world.commit({"b.txt": "on origin, not in the clone\n"}, "pushed after the clone was made")
    world.git(world.local, "push", "-q", "origin", "HEAD:main")
    world.git(world.local, "fetch", "-q", "origin")
    return world.commit({"c.txt": "local\n"}, "the commit under test")


def test_a_clone_behind_origin_fetches_the_basis_and_runs(world: _World) -> None:
    """The 2026-12-06 silent exit 1: the clone lacked the basis; fetching origin supplies it."""
    sha = _advance_origin_past_the_clone(world)
    basis = world.git(world.local, "rev-parse", "origin/main")
    clone_has = subprocess.run(
        ["git", "cat-file", "-e", f"{basis}^{{commit}}"], cwd=world.clone, env=world.env
    )
    assert clone_has.returncode != 0  # the premise: the clone lacks the basis
    done = world.run("--wait", sha, "--", "-k", "after_fetch")
    assert done.returncode == 0, done.stderr
    assert list(_results(world.tmp / "results").values()) == [["-k", "after_fetch"]]
    assert world.git(world.clone, "rev-parse", "origin/main") == basis
    assert world.staging() == []


def test_a_basis_origin_does_not_have_is_refused_with_its_name(world: _World) -> None:
    """Exit 6, not a silent 1, when fetching origin cannot supply the basis.

    The clone's origin is pointed at a copy made before the basis was pushed. stderr must carry
    the missing commit's sha, the value a reader acts on, so the refusal is not silent.
    """
    stale = world.tmp / "stale.git"
    world.git(world.tmp, "clone", "-q", "--bare", str(world.origin), str(stale))
    world.git(world.clone, "remote", "set-url", "origin", str(stale))
    sha = _advance_origin_past_the_clone(world)
    basis = world.git(world.local, "rev-parse", "origin/main")
    done = world.run(sha, "--", "-k", "never")
    assert done.returncode == 6, done.stderr
    assert basis in done.stderr
    assert not (world.remote / "gate" / "runs").exists() or world.runs() == []
    assert world.staging() == []


@pytest.mark.parametrize(
    ("files", "code"),
    [
        pytest.param({"uv.lock": "lock 2\n"}, 4, id="uv.lock differs"),
        pytest.param({"data/x": "tracked\n"}, 5, id="commit tracks data"),
    ],
)
def test_a_refused_launch_leaves_no_staging_directory(
    world: _World, files: dict[str, str], code: int
) -> None:
    """Every exit path removes the staging directory: before 2026-12-06 a refusal left it."""
    sha = world.commit(files, "refused")
    done = world.run(sha, "--", "-k", "never")
    assert done.returncode == code, done.stderr
    assert world.staging() == []


def test_a_failed_upload_removes_its_staging_directory_from_the_local_side(world: _World) -> None:
    """The submission never ran, so its exit trap did not: the local cleanup removes the directory."""
    sha = world.commit({"a.txt": "change\n"}, "the commit under test")
    done = world.run(sha, "--", "-k", "never", STUB_SCP_FAIL="1")
    assert done.returncode != 0
    assert world.staging() == []
    assert not (world.remote / "gate" / "runs").exists() or world.runs() == []
