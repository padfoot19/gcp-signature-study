"""Gate the guards in ``scripts/hpc/calibration/*.pbs``.

**Why this file exists.** The calibration jobs measure the numbers that steer protocol decisions —
§9's event-set calibration, the Phase-4 design runs — and each
repeats one guard pattern before it computes anything:

* the job fails fast (``set -euo pipefail``) and pins the BLAS thread pools to one thread;
* the clone's HEAD contains a pinned pre-commit;
* ``src/`` and every script the job runs are identical to that pre-commit, committed and in the
  working tree;
* ``gcpsig`` is imported from the clone (``PYTHONPATH="$REPO/src"`` and a check on
  ``gcpsig.__file__``), not from wherever the environment's editable install points.

A guard that fails does so loudly, at job start. A guard that checks the *wrong thing* passes
silently, and that is a test's job, not a review round's (``docs/review_process.md``, the
``scripts/`` decisions table, 2026-09-24). Measured when this gate was written: two transfer jobs
guarded their driver and not the driver it imports, so an edit to that file would have run
unguarded. The in-flight job's clone was checked clean on Atlas, and the file has no commit after
either pre-commit, so no recorded run was affected.

**Study 1's jobs, and the shared ones.** The second study's calibration jobs (its location
read-outs, among them the two transfer jobs above) and their exemptions moved to a private test
file on 2026-12-06 (the repository split, step 1), which runs these checks on them unchanged. They
are told apart by name, :data:`_STUDY2_JOB`, the rule the split's manifest uses for these files.

**Static by design.** It reads the job files; it does not submit or run them. Each guard's
behaviour was exercised on a throwaway clone when its job was written (for example ``bb6aa27``:
ten cases over six scripts). What drifts afterwards, and what this gate catches, is a guard's
*coverage*: a job file that gains an import, loses a guard, or pins a commit that is not in the
history.

**Exemptions are named, and each must still be true.** The jobs written before a guard existed are
records of what ran, not templates, and are not rewritten. Each exemption says why, and a test
fails if an exempt file has since gained the guard, so an exemption cannot outlive its reason.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH
from tests.audit.commit_map import commit_here, read_map

_ROOT = Path(__file__).resolve().parents[2]
_CAL = _ROOT / "scripts" / "hpc" / "calibration"
_SCRIPTS = _ROOT / "scripts"
#: The second study's jobs: named for it, or its location read-outs (``location_calibration*``).
#: Checked by a private test file since 2026-12-06; the public repository holds none of them.
_STUDY2_JOB = re.compile(r"(?i)study2|gdelt|^location_calibration")
_JOBS = sorted(p.name for p in _CAL.glob("*.pbs") if not _STUDY2_JOB.search(p.name))

#: Written before the import-provenance check (introduced ``bb6aa27``, 2026-09-17, when the runs
#: moved to a second clone). They ran from ``~/gcp-signature-reanalysis`` with ``~/gcpsig-mm``,
#: whose editable install points at that clone's ``src``. Its ``.pth`` was last written on
#: 2026-08-22, before every one of these runs (read on Atlas, 2026-09-24), so the code their diff
#: guards checked is the code they imported. That is inferred from the file's date; the runs did not
#: record it.
_BEFORE_PROVENANCE = frozenset(
    {
        "study1_calibration.pbs",
        "study1_level_share_tail.pbs",
    }
)

#: The two §9 jobs of 2026-08-31 predate the diff guard. They require HEAD to contain the
#: origin-restart fix ``ddbc581`` and log ``git rev-parse HEAD``, so the code that ran is recorded
#: rather than pinned. A re-run should adopt the full pattern.
_BEFORE_DIFF_GUARD = frozenset({"study1_calibration.pbs", "study1_level_share_tail.pbs"})

#: The jobs here that run again after the registration commit R, for a verdict the lock-in gate reads:
#: the gate refuses one whose source files are not R's (the import tie, amendment 2026-11-13, third
#: entry). Until R each carries ``set-at-R``, as the jobs in ``scripts/hpc/lockin/`` do, and refuses
#: to run; they stay in this folder because the amendments log names them here. Until 2026-12-15 they
#: kept the pins of their last runs, which the code had moved past.
#: ``tests/audit/test_lockin_reruns.py`` runs each one.
SET_AT_R = frozenset(
    {
        "study1_genuineness_validation.pbs",
        "study1_mask_family_validation_vanda.pbs",
        "study1_phase4_control_run.pbs",
        "study1_phase4_recall_run.pbs",
        "study1_phase4_scan_run.pbs",
        "study1_xor_verdict.pbs",
    }
)

_CONTROL = {"\\", ";", "||", "|", "&&", "then", "do", ")", "2>/dev/null", ">/dev/null"}


def _code(name: str) -> str:
    """The job's executable lines, with backslash continuations joined."""
    lines = [
        ln
        for ln in (_CAL / name).read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    ]
    return re.sub(r"\\\n\s*", " ", "\n".join(lines))


def _script_vars(code: str) -> dict[str, set[str]]:
    """Every ``VAR=scripts/x.py`` assignment, including ones inside ``case`` branches."""
    values: dict[str, set[str]] = {}
    for var, path in re.findall(r'^\s*([A-Z_][A-Z0-9_]*)="?(scripts/[\w/]+\.py)"?\s*$', code, re.M):
        values.setdefault(var, set()).add(path)
    for var, body in re.findall(r"^\s*([A-Z_][A-Z0-9_]*)=\(([^)]*)\)", code, re.M):
        members: set[str] = set()
        for tok in body.split():
            members |= _expand(tok, values)
        values[var] = members
    return values


def _expand(token: str, values: dict[str, set[str]]) -> set[str]:
    token = token.strip('"')
    m = re.fullmatch(r"\$\{?([A-Z_][A-Z0-9_]*)(?:\[@\])?\}?", token)
    if m:
        return set(values.get(m.group(1), {token}))
    return {token}


def _guarded(code: str) -> tuple[set[str], set[str]]:
    """The paths guarded against committed changes, and against uncommitted ones.

    Only a diff against HEAD guards what runs: ``git diff <pin> HEAD -- …`` (committed) and
    ``git diff --quiet HEAD -- …`` (the working tree). A diff between two historical commits — the
    era job's check that its frozen generators match their own pre-commits — says nothing about
    HEAD, and counting it let a script dropped from the HEAD guards pass (2026-09-24, measured).
    """
    values = _script_vars(code)
    committed: set[str] = set()
    tree: set[str] = set()
    # One segment per `git diff`: a joined `a || ! b` line holds a committed and a tree guard.
    for line in re.findall(r"git diff[^\n]*?(?=git diff|\n|$)", code):
        head, sep, tail = line.partition(" -- ")
        if not sep:
            continue
        if re.search(r"git diff --quiet HEAD\s*$", head.strip()):
            target = tree
        elif re.search(r'git diff (--quiet|--name-only) "?\$\{?\w+\}?"? HEAD\s*$', head.strip()):
            target = committed
        else:
            continue
        for tok in tail.split():
            if tok.rstrip(";") in _CONTROL or tok.startswith(("|", ";", ")")):
                break
            target |= _expand(tok.strip(';)"'), values)  # `"$DRIVER")` closes a `$(...)`
    return committed, tree


def _imports(py: Path, seen: set[Path]) -> None:
    """``py`` and every ``scripts/`` module it imports, transitively."""
    if py in seen or not py.exists():
        return
    seen.add(py)
    for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        for name in names:
            _imports(_SCRIPTS / (name.split(".")[0] + ".py"), seen)


def _runs(code: str) -> set[str]:
    """Every script the job names, runs, or imports inside a heredoc — and all they import."""
    named = set(re.findall(r"(scripts/[\w]+\.py)", code))
    for vals in _script_vars(code).values():
        named |= {v for v in vals if v.startswith("scripts/")}
    named |= {
        f"scripts/{m}.py"
        for m in re.findall(r"^\s*(?:import|from)\s+(\w+)", code, re.M)
        if (_SCRIPTS / f"{m}.py").exists()
    }
    seen: set[Path] = set()
    for rel in named:
        _imports(_ROOT / rel, seen)
    return {str(p.relative_to(_ROOT)) for p in seen}


def test_the_gate_sees_every_job() -> None:
    assert len(_JOBS) >= 25, _JOBS
    assert _BEFORE_PROVENANCE <= set(_JOBS) and _BEFORE_DIFF_GUARD <= set(_JOBS)
    assert SET_AT_R <= set(_JOBS)


@pytest.mark.parametrize("name", _JOBS)
def test_the_job_fails_fast_and_pins_its_threads(name: str) -> None:
    """``MKL_NUM_THREADS`` is optional: MKL falls back to ``OMP_NUM_THREADS`` when it is unset."""
    code = _code(name)
    assert "set -euo pipefail" in code
    assert re.search(r"^export OMP_NUM_THREADS=1\s*$", code, re.M), name
    assert re.search(r"^export OPENBLAS_NUM_THREADS=1\s*$", code, re.M), name


@pytest.mark.parametrize("name", _JOBS)
def test_the_pinned_commit_is_required_and_is_in_the_history(name: str) -> None:
    code = _code(name)
    m = re.search(r'git merge-base --is-ancestor "\$\{?(\w+)\}?" HEAD', code)
    assert m, f"{name} does not require HEAD to contain a pinned commit"
    waits = re.findall(rf'^\s*{m.group(1)}="set-at-R"\s*$', code, re.M)
    if name in SET_AT_R and waits:
        return  # no commit yet: test_lockin_reruns.py runs the refusal
    assert not waits, f"{name} waits for R but is not in SET_AT_R"
    # Every assignment, including one per `case` branch (the aggregation job pins two).
    pins = re.findall(rf'^\s*{m.group(1)}="(?:\$\{{{m.group(1)}:-)?([0-9a-f]{{7,40}})', code, re.M)
    assert pins, f"{name}: {m.group(1)} is not pinned to a commit"
    shallow = subprocess.run(
        ["git", "-C", str(_ROOT), "rev-parse", "--is-shallow-repository"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if shallow != "false":
        pytest.skip("a shallow checkout has no history to check the pin against")
    rows = read_map()  # a job keeps the pin it ran at, often a hash from before the split
    for sha in pins:
        here = commit_here(sha, rows)
        rc = subprocess.run(
            ["git", "-C", str(_ROOT), "merge-base", "--is-ancestor", here, "HEAD"],
            capture_output=True,
            check=False,
        ).returncode
        assert rc == 0, f"{name} pins {sha}, which is not in this repository's history"


@pytest.mark.parametrize("name", sorted(set(_JOBS) - _BEFORE_DIFF_GUARD))
def test_the_code_that_runs_is_the_code_guarded(name: str) -> None:
    """The diff guard covers ``src`` and every script the job runs, committed and in the tree."""
    code = _code(name)
    committed, tree = _guarded(code)
    assert committed, f"{name} has no guard against committed changes since its pre-commit"
    assert tree, f"{name} has no guard against uncommitted changes in the clone"
    assert "src" in committed & tree, f"{name}'s diff guards do not both cover src/"
    unguarded = sorted(_runs(code) - (committed & tree))
    assert unguarded == [], f"{name} runs or imports scripts not guarded both ways: {unguarded}"


@pytest.mark.parametrize("name", sorted(set(_JOBS) - _BEFORE_PROVENANCE))
def test_gcpsig_is_imported_from_the_clone(name: str) -> None:
    code = _code(name)
    assert re.search(r'^export PYTHONPATH="\$REPO/src"\s*$', code, re.M), name
    assert re.search(r"realpath\(gcpsig\.__file__\)\.startswith\(", code), name


#: The tier-A drivers that will run again (``docs/scripts_triage_2026-10-21.md``), held to three rules
#: the drivers of recorded runs, left as they ran, are not (the ``scripts/`` round, chunk 3): the
#: guard refuses an untracked file under ``src/`` or the driven script, which ``git diff`` cannot see
#: (lens 3, I4); the import root is checked with ``sys.exit`` and a separator, since ``python -O``
#: strips an ``assert`` and ``src2/`` passes a bare prefix (lens 4, S4); and ``OUTDIR`` is created
#: before the first log line (S5). Each driver pins ``src/`` to its run's commit, so the rules reach
#: a run only once its driver is re-pinned (S3). The second study's drivers that run again are in
#: the private test file with their jobs (2026-12-06).
_RUNS_AGAIN = frozenset(
    {
        # The n ≥ 8 floor's re-measurement under the constant tie correction (2026-12-09), a dated
        # measurement, written to these rules from the start.
        "study1_bootstrap_floor_vanda.pbs",
        "study1_burst_power.pbs",
        "study1_genuineness_validation.pbs",
        # The pre-R pilots of §6.8.6's period arm and §6.8.7's period reading (the owner's decision
        # of 2026-12-03), written to these rules from the start.
        "study1_genuineness_validation_period_pilot.pbs",
        # The pre-R pilot of the generator routing at the zones (design notes 2026-12-05, sixth
        # entry), written to these rules from the start.
        "study1_generator_routing_pilot.pbs",
        # The §7.6 / §7.8-C2 follow-up measurement (design notes 2026-12-05, second entry),
        # written to these rules from the start.
        "study1_level_locus_followup.pbs",
        # The joint Outcome-1 run (the owner's choice of 2026-12-07), written to these rules from
        # the start.
        "study1_outcome1_joint.pbs",
        # The diagnosis of the joint run's period-rule null excess, tier B (the owner's choice of
        # 2026-12-11), written to these rules from the start.
        "study1_outcome1_null_diag.pbs",
        # Its tier A, the signature-free simulation (the same choice), kept to screen candidate
        # fixes later, and written to these rules from the start.
        "study1_outcome1_null_sim.pbs",
        # The comparison with the GCP's own statistic on the joint run's cells (2026-12-12), a dated
        # measurement, written to these rules from the start.
        "study1_outcome1_template.pbs",
        # The ξ₀ field cell with read-once (2026-12-12, run 2026-12-13/14), a dated measurement,
        # written to these rules from the start.
        "study1_outcome1_xi0.pbs",
        "study1_period_reading_pilot.pbs",
        # [G-2]'s polynomial feature check (amendment 2026-12-10, sixth entry), run again for the
        # §9.4 period harness on 2026-12-11 and meeting these rules as it stands.
        "study1_polynomial_feature_check_vanda.pbs",
        # §9.5's sizing reach probe (2026-12-07), a dated pre-R measurement, written to these rules
        # from the start.
        "study1_e_sizing_probe.pbs",
        "study1_phase4_control_run.pbs",
        "study1_phase4_control_sizing.pbs",
        "study1_phase4_recall_run.pbs",
        "study1_phase4_scan_run.pbs",
        "study1_xor_verdict.pbs",
    }
)


@pytest.mark.parametrize("name", sorted(_RUNS_AGAIN))
def test_a_driver_that_runs_again_refuses_an_untracked_file(name: str) -> None:
    code = _code(name)
    assert re.search(r'git status --porcelain --untracked-files=all -- src "\$\w+"', code), name


@pytest.mark.parametrize("name", sorted(_RUNS_AGAIN))
def test_a_driver_that_runs_again_checks_its_import_root_with_a_separator(name: str) -> None:
    code = _code(name)
    assert not re.search(r"assert os\.path\.realpath\(gcpsig\.__file__\)", code), name
    assert re.search(r"realpath\('\$REPO/src'\) \+ os\.sep", code), name


@pytest.mark.parametrize("name", sorted(_RUNS_AGAIN))
def test_a_driver_that_runs_again_creates_its_out_dir_before_its_log(name: str) -> None:
    code = _code(name)
    made, first_tee = code.find('mkdir -p "$OUTDIR'), code.find("tee ")
    assert made != -1 and (first_tee == -1 or made < first_tee), name


@pytest.mark.parametrize(
    "job",
    [None, "calibration/study1_calibration.pbs", "lockin/study1_event_set_calibration.pbs"],
)
def test_the_submit_wrapper_refuses_the_record_job(job: str | None) -> None:
    """``run_calibration.sh`` submitted the 2026-08-22 record, which the lock-in gate refuses.

    Its counts are under today's floors and it writes no verdicts (review, chunk 4, S2). The
    wrapper now needs a named job and refuses that one, before any check or ``qsub``. It refuses the
    lock-in job too, which needs a ``STEP`` this wrapper does not pass and would fail once queued.
    """
    env = {"PATH": SYSTEM_PATH, "DRY_RUN": "1"}
    if job is not None:
        assert (_CAL.parent / job).exists()
        env["PBS"] = str(_CAL.parent / job)
    done = subprocess.run(
        ["bash", str(_CAL / "run_calibration.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 1, done.stderr
    assert "pre-submit checks" not in done.stdout


def _submit_dry(
    tmp_path: Path, wrapper: str, job: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """``run_calibration.sh`` through its checks, its venv's interpreter a wrapper script."""
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True)
    python = venv / "bin" / "python"
    python.write_text(f'#!/bin/sh\n{wrapper}\nexec {sys.executable} "$@"\n')
    python.chmod(0o755)
    if job is None:
        job = tmp_path / "lockin.pbs"
        job.write_text("# a stand-in job; DRY_RUN never submits it\n")
    if not (_ROOT / ".git").exists():
        pytest.skip("run_calibration.sh reads this clone's git state, which a harness copy lacks")
    head = subprocess.run(
        ["git", "-C", str(_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    env = {
        "PATH": SYSTEM_PATH,
        "HOME": str(tmp_path),
        "DRY_RUN": "1",
        "PBS": str(job),
        "OUTDIR": str(tmp_path / "out"),
        "CAL_VENV": str(venv),
        "EXPECT_SHA": head,
    }
    return subprocess.run(
        ["bash", str(_CAL / "run_calibration.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def test_the_submit_wrappers_deploy_guard_runs_on_the_venv_and_this_clone(tmp_path: Path) -> None:
    """It ran under ``${PYTHON:-python3}`` with no ``PYTHONPATH``: a system python3 without numpy
    failed it as if the construction were superseded (the ``scripts/`` round, chunk 3, lens 3,
    I7). Oracle: the venv's interpreter imports this clone's code, which passes it."""
    done = _submit_dry(tmp_path, "")
    assert done.returncode == 0, done.stderr
    assert "origin-restart" in done.stdout


def test_the_submit_wrapper_refuses_a_gcpsig_from_another_tree(tmp_path: Path) -> None:
    """Another checkout's ``gcpsig``, here this clone's code under another package root, passed the
    guard while the job would read a different tree (I7). The guard now requires this clone's."""
    other = tmp_path / "other" / "gcpsig"
    other.mkdir(parents=True)
    (other / "__init__.py").write_text(f"__path__.append({str(_ROOT / 'src' / 'gcpsig')!r})\n")
    done = _submit_dry(tmp_path, f"export PYTHONPATH={other.parent}")
    assert done.returncode == 3, done.stderr
    assert "DRY_RUN set" not in done.stdout


@pytest.mark.parametrize(
    ("guard", "status"),
    [
        ('if [ "$1" = - ]; then cat >/dev/null; exit 5; fi', 1),
        (f'if [ "$1" = - ]; then exec {sys.executable} -c "raise ImportError(1)"; fi', 4),
    ],
    ids=["superseded", "crashed"],
)
def test_the_submit_wrapper_tells_its_guards_outcomes_apart(
    tmp_path: Path, guard: str, status: int
) -> None:
    """The mirror of the case above. The guard's superseded verdict (its status 5) exits 1, and a
    guard that crashed, Python's own 1, exits 4. Both refusals exited 1 until lens 7 (V3), so the
    other-tree case passed with its refusal deleted; and until lens 8 (L6) a crash, a renamed
    function, read as the superseded construction. Oracle: the real interpreter's crash status."""
    done = _submit_dry(tmp_path, guard)
    assert done.returncode == status, done.stderr
    assert "DRY_RUN set" not in done.stdout


@pytest.mark.parametrize("how", ["symlink", "copy"])
def test_the_submit_wrapper_refuses_the_record_under_another_name(tmp_path: Path, how: str) -> None:
    """The record was refused by its file name only (lens 8, L7). Oracle: git's blob of the record;
    the stand-in job of the cases above, which differs from it, passes."""
    record = _CAL / "study1_calibration.pbs"
    job = tmp_path / "s1_lockin.pbs"
    if how == "symlink":
        job.symlink_to(record)
    else:
        job.write_bytes(record.read_bytes())
    done = _submit_dry(tmp_path, "", job=job)
    assert done.returncode == 1, done.stderr
    assert "pre-submit checks" not in done.stdout


@pytest.mark.parametrize(
    ("exempt", "has_guard"),
    [
        (_BEFORE_PROVENANCE, lambda c: "gcpsig.__file__" in c),
        (_BEFORE_DIFF_GUARD, lambda c: "git diff" in c),
    ],
    ids=["provenance", "diff guard"],
)
def test_each_exemption_is_still_true(exempt: frozenset[str], has_guard: object) -> None:
    """A file that has gained the guard leaves the exemption list; the list only shrinks."""
    assert callable(has_guard)
    grown = sorted(n for n in exempt if has_guard(_code(n)))
    assert grown == [], f"exempt but now guarded — remove from the exemption: {grown}"
