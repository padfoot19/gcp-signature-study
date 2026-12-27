"""The Phase-1 hold in Phase 3's real run: the driver's ``prepare`` and ``record``, and the job file.

``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". A real Phase-3 run is refused, before it
reads any archive file, unless its Phase-1 verdict was written at the run's own commit and covers the
main set, and the release beside it meets §11's three conditions for going on with check 2's failure
disclosed (:func:`gcpsig.supervised.phase3.driver.admit_archive_run`, on
:func:`gcpsig.acquisition.failure_disclosed.require_disclosed_release`; amendment 2026-12-27, second
entry). Whether check 2 passes decides nothing. A dry run on a synthetic archive takes none.

Every step is driven through ``scripts/study1_phase3_run.py``'s ``main``, its commit check
(``start_state``) substituted. A guard is shown to fire by **where** the step stopped
(``docs/testing_instructions.md`` §2.5 and §2.6): the archive's first read, the index
(``build_archive_index``), is replaced by a stub that raises :class:`_ReachedError`, so a refusal is
an exit before it, and every refusal has a mirror that reaches it. The hold's refusal exits 3 and
the driver's other refusals 1, so the two kinds are told apart by status, not by wording.

Oracles: the hold's conditions as the protocol gives them (the verdicts and their releases are written
by :func:`tests.acquisition.phase1_days.write_phase1_verdict`, each failing one condition; the
release's own conditions one by one are ``tests/acquisition/test_failure_disclosed.py``'s), the verdict
file hashed here for the record, and, for the job file, the arguments a stand-in interpreter
records.

Released, a real run's archive must be the cleaning its verdict reproduced on, by its record's
sha256 (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, 2026-12-06). The fixture's
archive is Phase 1's primary cleaning at ``HEAD`` (:func:`tests.acquisition.phase1_days.
write_primary_cleaning`) and its verdict names that record, so a releasing verdict reaches the
archive; :class:`TestTheArchiveIsTheCleaningTheVerdictNames` breaks one of the two at a time. Its
oracle is the record's sha256 hashed here and the verdict's ``clean_record_sha256``, the field
Phase 1's ``reproduce`` names its cleaning by.
"""

from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from gcpsig.acquisition.phase1_run import CLEAN_RECORD, Phase1HoldError
from gcpsig.controls.era_freeze import EraDecision
from gcpsig.supervised.phase3.driver import admit_archive_run
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import (
    BROKEN_RELEASES,
    HEAD,
    break_release,
    write_error_list_cleaning,
    write_phase1_verdict,
    write_primary_cleaning,
)
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_phase3_run.py"
_JOB = _ROOT / "scripts" / "hpc" / "phase3" / "study1_phase3_run.pbs"
#: The exit status of the hold's refusal; every other refusal of the driver exits 1.
HOLD_REFUSED = 3


def _driver() -> ModuleType:
    sys.modules.pop("study1_phase3_run_hold", None)
    spec = importlib.util.spec_from_file_location("study1_phase3_run_hold", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase3_run_hold"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


class _ReachedError(Exception):
    """Raised by the stub standing at the archive's first read: every guard before it passed."""


def _reached(*_args: object, **_kwargs: object) -> Any:
    raise _ReachedError


@dataclass
class Run:
    registered: Path
    verdict: Path
    tmp: Path

    def argv(self, step: str, *extra: str, kind: str = "--real", verdict: bool = True) -> list[str]:
        held = kind == "--real" and verdict
        return [
            step,
            "--processed",
            str(self.tmp / "processed"),
            "--registry",
            str(self.tmp / "registry.html"),
            "--registered",
            str(self.registered),
            "--out",
            str(self.tmp / "out"),
            kind,
            *(["--phase1-verdict", str(self.verdict)] if held else []),
            *extra,
        ]


#: What the era check's hold hands a released run, stood in here: the era hold, which a real run
#: meets after the Phase-1 hold, has its own tests (``test_era_hold.py``).
ERA_RELEASED = EraDecision(adopted=False, epochs=None, record={"stood_in": True})


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    """A dry run's registered values, a releasing verdict at ``HEAD``, and the archive stubbed.

    The archive is Phase 1's primary cleaning at ``HEAD`` and the verdict names its record, as
    Phase 1's ``reproduce`` names the cleaning it read. The era check's hold, which a real run
    passes after this one, is stood in as released.
    """
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "committed_freeze", lambda _repo: b"")
    monkeypatch.setattr(drv, "admit_era_verdict", lambda *_a, **_k: ERA_RELEASED)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: SimpleNamespace())
    monkeypatch.setattr(drv, "build_archive_index", _reached)
    # The registry file the run hashes for its record; the parse is stubbed above.
    (tmp_path / "registry.html").write_bytes(b"<html>a registry stand-in</html>")
    named = write_primary_cleaning(tmp_path / "processed", HEAD)
    return Run(
        registered=_written(_document(), tmp_path),
        verdict=write_phase1_verdict(
            tmp_path / "p1" / "phase1_reproduction.json", HEAD, clean_record_sha256=named
        ),
        tmp=tmp_path,
    )


def _exit_code(argv: list[str]) -> int:
    with pytest.raises(SystemExit) as stop:
        drv.main(argv)
    return stop.value.code if isinstance(stop.value.code, int) else 1


STEPS = ("prepare", "record")


class TestTheRealRunIsHeld:
    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize("reproduced", [True, False], ids=["check_2_passes", "check_2_fails"])
    def test_a_verdict_with_its_release_releases_the_run(
        self, setup: Run, step: str, reproduced: bool
    ) -> None:
        """§11: the hold ends on the three conditions, "whether or not it passes its band"."""
        named = hashlib.sha256((setup.tmp / "processed" / CLEAN_RECORD).read_bytes()).hexdigest()
        write_phase1_verdict(setup.verdict, HEAD, reproduced=reproduced, clean_record_sha256=named)
        with pytest.raises(_ReachedError):
            drv.main(setup.argv(step))

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize(
        "verdict", ["none", "absent", "another_commit", "a_dry_runs_span", *BROKEN_RELEASES]
    )
    def test_a_verdict_that_does_not_release_is_refused_before_the_archive(
        self, setup: Run, tmp_path: Path, step: str, verdict: str
    ) -> None:
        where = tmp_path / "held" / "phase1_reproduction.json"
        if verdict in BROKEN_RELEASES:
            write_phase1_verdict(where, HEAD)
            break_release(where, verdict)
        elif verdict == "another_commit":
            write_phase1_verdict(where, "d" * 40)
        elif verdict == "a_dry_runs_span":
            write_phase1_verdict(where, HEAD, first_day=date(2000, 1, 1), last_day=date(2000, 1, 2))
        extra = [] if verdict == "none" else ["--phase1-verdict", str(where)]
        assert _exit_code([*setup.argv(step, verdict=False), *extra]) == HOLD_REFUSED

    @pytest.mark.parametrize("step", STEPS)
    def test_a_tree_that_cannot_vouch_for_a_run_is_refused(
        self, setup: Run, monkeypatch: pytest.MonkeyPatch, step: str
    ) -> None:
        """The commit the hold reads is the one the record will carry: an unclean tree names none."""

        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        monkeypatch.setattr(drv, "start_state", dirty)
        assert _exit_code(setup.argv(step)) == 1

    @pytest.mark.parametrize("step", STEPS)
    def test_the_commit_read_is_the_runs_own(
        self, setup: Run, monkeypatch: pytest.MonkeyPatch, step: str
    ) -> None:
        """The driver's commit moves, and the same verdict no longer releases it."""
        monkeypatch.setattr(drv, "start_state", lambda _driver: "e" * 40)
        assert _exit_code(setup.argv(step)) == HOLD_REFUSED


class TestTheArchiveIsTheCleaningTheVerdictNames:
    """A released real run reads the cleaning its verdict reproduced on, at each step that reads.

    Each case breaks the archive or the verdict's name for it alone, and the step stops before the
    archive's first read with the driver's refusal, 1, not the hold's 3; its mirror, the fixture as
    built, reaches the read (:class:`TestTheRealRunIsHeld`). A dry run reads no record.
    """

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize(
        "broken", ["another_cleaning", "names_none", "no_record", "parquet_rewritten"]
    )
    def test_an_archive_the_verdict_does_not_name_is_refused_before_it_is_read(
        self, setup: Run, tmp_path: Path, step: str, broken: str
    ) -> None:
        archive = tmp_path / "processed"
        record = archive / CLEAN_RECORD
        verdict = setup.verdict
        if broken == "another_cleaning":
            # A valid cleaning, but not the one the verdict reproduced on: it names another record.
            other = hashlib.sha256(b"another cleaning's record").hexdigest()
            verdict = write_phase1_verdict(
                tmp_path / "other" / "phase1_reproduction.json", HEAD, clean_record_sha256=other
            )
        elif broken == "names_none":
            # The hold itself refuses it: the release is on the cleaning the verdict names.
            verdict = write_phase1_verdict(
                tmp_path / "none" / "phase1_reproduction.json", HEAD, clean_record_sha256=None
            )
        elif broken == "no_record":
            record.unlink()
        else:
            (archive / "2000.parquet").write_bytes(b"a year cleaned again")
        argv = [*setup.argv(step, verdict=False), "--phase1-verdict", str(verdict)]
        assert _exit_code(argv) == (HOLD_REFUSED if broken == "names_none" else 1)

    @pytest.mark.parametrize("step", STEPS)
    def test_the_record_read_is_the_archive_s_own(self, setup: Run, step: str) -> None:
        """The verdict names the archive's record by the sha256 of its bytes: the same record
        rewritten, its fields unchanged but its bytes not, is another record."""
        record = setup.tmp / "processed" / CLEAN_RECORD
        record.write_text(record.read_text() + "\n")
        assert _exit_code(setup.argv(step)) == 1

    @pytest.mark.parametrize("step", STEPS)
    def test_a_dry_run_reads_no_record(self, setup: Run, step: str) -> None:
        """The archive with no record at all: a real run is refused (``no_record`` above), a dry
        run reaches the archive."""
        (setup.tmp / "processed" / CLEAN_RECORD).unlink()
        with pytest.raises(_ReachedError):
            drv.main(setup.argv(step, kind="--synthetic-stand-in"))


@dataclass
class WithErrorList:
    """The fixture's run given §8's error-list arm's archive as Phase 1 leaves it (``el``), and a
    verdict naming both cleanings as ``reproduce`` names them (``verdict``)."""

    run: Run
    el: Path
    verdict: Path

    def argv(self, step: str, *, verdict: Path | None = None, el: Path | None = None) -> list[str]:
        return [
            *self.run.argv(step, verdict=False),
            "--phase1-verdict",
            str(self.verdict if verdict is None else verdict),
            "--error-list",
            str(self.el if el is None else el),
        ]


@pytest.fixture
def with_el(setup: Run, tmp_path: Path) -> WithErrorList:
    el = tmp_path / "error_list"
    named = write_error_list_cleaning(el, HEAD)
    primary = hashlib.sha256((tmp_path / "processed" / CLEAN_RECORD).read_bytes()).hexdigest()
    verdict = write_phase1_verdict(
        tmp_path / "both" / "phase1_reproduction.json",
        HEAD,
        clean_record_sha256=primary,
        error_list_clean_record_sha256=named,
    )
    return WithErrorList(run=setup, el=el, verdict=verdict)


class TestTheErrorListArchiveIsTheCleaningTheVerdictNames:
    """§8's error-list arm's archive (``--error-list``), where a real run is given one, is the arm's
    cleaning the releasing verdict names, by its record's sha256 (2026-12-06), checked at each step
    that reads it before either archive is read: another refuses the run, exiting 1, writing
    nothing. Mirror: the archive as Phase 1 leaves it, named by the verdict, reaches the read.
    Oracle: the record's sha256 hashed here and the verdict's ``error_list_clean_record_sha256``,
    the key ``reproduce`` names it by."""

    @pytest.mark.parametrize("step", STEPS)
    def test_the_arm_s_cleaning_named_by_the_verdict_reaches_the_archive(
        self, with_el: WithErrorList, step: str
    ) -> None:
        with pytest.raises(_ReachedError):
            drv.main(with_el.argv(step))

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize(
        "broken",
        [
            "another_cleaning",
            "names_none",
            "no_record",
            "parquet_rewritten",
            "record_rewritten",
            "the_primary_given_as_the_arm",
            "another_commit",
        ],
    )
    def test_an_error_list_archive_the_verdict_does_not_name_is_refused(
        self, with_el: WithErrorList, tmp_path: Path, step: str, broken: str
    ) -> None:
        primary = hashlib.sha256((tmp_path / "processed" / CLEAN_RECORD).read_bytes()).hexdigest()
        verdict, el = with_el.verdict, with_el.el
        if broken == "another_cleaning":
            verdict = write_phase1_verdict(
                tmp_path / "other" / "phase1_reproduction.json",
                HEAD,
                clean_record_sha256=primary,
                error_list_clean_record_sha256=hashlib.sha256(b"another record").hexdigest(),
            )
        elif broken == "names_none":
            # A verdict written before 2026-12-06: it names the primary's cleaning alone. The hold
            # itself refuses it, since the release is on both.
            verdict = write_phase1_verdict(
                tmp_path / "none" / "phase1_reproduction.json",
                HEAD,
                clean_record_sha256=primary,
                error_list_clean_record_sha256=None,
            )
        elif broken == "no_record":
            (el / CLEAN_RECORD).unlink()
        elif broken == "parquet_rewritten":
            (el / "2000.parquet").write_bytes(b"a year cleaned again")
        elif broken == "record_rewritten":
            (el / CLEAN_RECORD).write_text((el / CLEAN_RECORD).read_text() + "\n")
        elif broken == "the_primary_given_as_the_arm":
            el = tmp_path / "processed"
        else:
            # Phase 1's cleaning under the arm's list, at another commit, named by the verdict.
            el = tmp_path / "el_elsewhere"
            verdict = write_phase1_verdict(
                tmp_path / "elsewhere" / "phase1_reproduction.json",
                HEAD,
                clean_record_sha256=primary,
                error_list_clean_record_sha256=write_error_list_cleaning(el, "d" * 40),
            )
        before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
        code = _exit_code(with_el.argv(step, verdict=verdict, el=el))
        assert code == (HOLD_REFUSED if broken == "names_none" else 1)
        assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == before

    @pytest.mark.parametrize("step", STEPS)
    def test_a_dry_run_reads_no_record_of_either(self, with_el: WithErrorList, step: str) -> None:
        """Neither archive has a record: a dry run given both reaches the archive."""
        (with_el.el / CLEAN_RECORD).unlink()
        (with_el.run.tmp / "processed" / CLEAN_RECORD).unlink()
        argv = [
            *with_el.run.argv(step, kind="--synthetic-stand-in"),
            "--error-list",
            str(with_el.el),
        ]
        with pytest.raises(_ReachedError):
            drv.main(argv)


class TestADryRunTakesNoVerdict:
    @pytest.mark.parametrize("step", STEPS)
    def test_a_dry_run_reaches_the_archive_without_one(self, setup: Run, step: str) -> None:
        with pytest.raises(_ReachedError):
            drv.main(setup.argv(step, kind="--synthetic-stand-in"))

    @pytest.mark.parametrize("step", STEPS)
    def test_a_dry_run_given_one_is_refused(self, setup: Run, step: str) -> None:
        argv = [
            *setup.argv(step, kind="--synthetic-stand-in"),
            "--phase1-verdict",
            str(setup.verdict),
        ]
        assert _exit_code(argv) == 1

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize(
        "kinds", [(), ("--real", "--synthetic-stand-in")], ids=["neither", "both"]
    )
    def test_the_kind_is_stated_once(self, setup: Run, step: str, kinds: tuple[str, ...]) -> None:
        argv = [a for a in setup.argv(step, verdict=False) if a != "--real"] + list(kinds)
        assert _exit_code(argv) == 2  # argparse's usage error


class TestTheLibrary:
    def test_a_real_run_with_no_verdict_is_held(self) -> None:
        with pytest.raises(Phase1HoldError):
            admit_archive_run(None, synthetic_stand_in=False, git_head=HEAD)

    def test_a_real_run_with_its_verdict_is_released(self, tmp_path: Path) -> None:
        path = write_phase1_verdict(tmp_path / "v.json", HEAD)
        seen = admit_archive_run(path, synthetic_stand_in=False, git_head=HEAD)
        assert seen is not None and seen["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert seen["failure_disclosed"]["says"]

    def test_a_real_run_naming_no_commit_is_refused(self, tmp_path: Path) -> None:
        path = write_phase1_verdict(tmp_path / "v.json", HEAD)
        with pytest.raises(ValueError):
            admit_archive_run(path, synthetic_stand_in=False, git_head=None)

    def test_a_dry_run_is_let_through(self) -> None:
        assert admit_archive_run(None, synthetic_stand_in=True, git_head=None) is None

    def test_the_kind_must_be_a_bool(self) -> None:
        with pytest.raises(TypeError):
            admit_archive_run(None, synthetic_stand_in=1, git_head=HEAD)  # type: ignore[arg-type]


class TestTheRecordNamesTheVerdict:
    def test_the_record_carries_the_kind_and_the_verdict_seen(
        self, setup: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The record step's body, as the writer is handed it, with the steps between the hold and
        the write substituted: it names the run's kind and the verdict it was released on, hashed
        here."""
        written: list[dict[str, Any]] = []
        contrast = SimpleNamespace()
        monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: SimpleNamespace())
        monkeypatch.setattr(drv, "prepare_phase3", lambda *_a, **_k: SimpleNamespace())
        monkeypatch.setattr(drv, "_test_c_contrasts", lambda _p: {"primary": contrast})
        monkeypatch.setattr(drv, "_unlike_prepare", lambda *_a: None)
        monkeypatch.setattr(drv, "_blocks", lambda _out, _name: [{}])
        monkeypatch.setattr(
            drv, "headline_test_c", lambda *_a: SimpleNamespace(full_signature_auc=0.5)
        )
        monkeypatch.setattr(drv.rec, "compose_label_permutation", lambda *_a, **_k: object())
        monkeypatch.setattr(drv, "run_phase3", lambda *_a, **_k: {"verdict": "inconclusive"})
        monkeypatch.setattr(
            drv.rec, "write_phase3_record", lambda body, _path, **_k: written.append(body)
        )
        assert drv.main(setup.argv("record")) == 0
        (body,) = written
        assert body["synthetic_stand_in"] is False
        # The cleaning read, by its record's sha256 (2026-12-06): the primary's, the archive's
        # record hashed here; the error-list arm's none, no archive given for it.
        cleaning = body["phase1_cleaning"]
        assert (
            cleaning["primary"]["record_sha256"]
            == hashlib.sha256((setup.tmp / "processed" / CLEAN_RECORD).read_bytes()).hexdigest()
        )
        assert cleaning["primary"]["arm"] == "primary" and cleaning["error_list"] is None
        assert (
            body["phase1_verdict"]["sha256"]
            == hashlib.sha256(setup.verdict.read_bytes()).hexdigest()
        )
        assert body["phase1_verdict"]["git_commit"] == HEAD
        assert body["era_check"] == ERA_RELEASED.record
        # The registry the run read, by the sha256 of its bytes (§4.1's pin is a file's sha256).
        registry = setup.tmp / "registry.html"
        assert body["registry"] == {
            "path": str(registry.resolve()),
            "sha256": hashlib.sha256(registry.read_bytes()).hexdigest(),
        }
        written.clear()
        assert drv.main(setup.argv("record", kind="--synthetic-stand-in")) == 0
        assert written[0]["synthetic_stand_in"] is True and written[0]["phase1_verdict"] is None
        assert written[0]["era_check"] is None and written[0]["phase1_cleaning"] is None

    def test_the_record_names_the_error_list_arm_s_cleaning_where_given(
        self, with_el: WithErrorList, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given the arm's archive, the record names its cleaning beside the primary's, each by
        its record's sha256 hashed here."""
        written: list[dict[str, Any]] = []
        contrast = SimpleNamespace()
        monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: SimpleNamespace())
        monkeypatch.setattr(drv, "prepare_phase3", lambda *_a, **_k: SimpleNamespace())
        monkeypatch.setattr(drv, "_test_c_contrasts", lambda _p: {"primary": contrast})
        monkeypatch.setattr(drv, "_unlike_prepare", lambda *_a: None)
        monkeypatch.setattr(drv, "_blocks", lambda _out, _name: [{}])
        monkeypatch.setattr(
            drv, "headline_test_c", lambda *_a: SimpleNamespace(full_signature_auc=0.5)
        )
        monkeypatch.setattr(drv.rec, "compose_label_permutation", lambda *_a, **_k: object())
        monkeypatch.setattr(drv, "run_phase3", lambda *_a, **_k: {"verdict": "inconclusive"})
        monkeypatch.setattr(
            drv.rec, "write_phase3_record", lambda body, _path, **_k: written.append(body)
        )
        assert drv.main(with_el.argv("record")) == 0
        (body,) = written
        for arm, where in (("primary", with_el.run.tmp / "processed"), ("error_list", with_el.el)):
            named = body["phase1_cleaning"][arm]
            assert (
                named["record_sha256"]
                == hashlib.sha256((where / CLEAN_RECORD).read_bytes()).hexdigest()
            )
            assert named["arm"] == arm


# ------------------------------------------------------------------------------------ the job file


@dataclass
class PinnedJob:
    """The job file at a stand-in R: a git repository holding ``src/``, the driver and K's file,
    ``PRECOMMIT_SHA`` set to its commit, and an interpreter that records each driver call."""

    job: Path
    calls: Path
    tmp: Path

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.tmp / "repo"),
            "OUT": str(self.tmp / "out"),
            "PROCESSED": "/processed",
            "REGISTRY": "/registry.html",
        }
        done = subprocess.run(
            ["bash", str(self.job)],
            env={**base, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        return done.returncode, [
            c.strip("\n").split("\n") for c in text.split("---\n") if c.strip()
        ]


@pytest.fixture
def pinned(tmp_path: Path) -> PinnedJob:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_phase3_run.py").write_text("# stand-in\n")
    (repo / "configs").mkdir()
    (repo / "configs" / "registered.yaml").write_text("# K's file, a stand-in\n")
    (repo / ".gitignore").write_text(".venv/\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = repo / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=job, calls=calls, tmp=tmp_path)


class TestTheJob:
    @pytest.mark.parametrize("step", STEPS)
    def test_a_real_run_passes_the_verdict(self, pinned: PinnedJob, step: str) -> None:
        code, calls = pinned.run(
            STEP=step, KIND="real", PHASE1_VERDICT="/p1.json", ERA_VERDICT="/era.json"
        )
        assert code == 0 and len(calls) == 1 and calls[0][1] == step
        assert "--real" in calls[0] and "--synthetic-stand-in" not in calls[0]
        assert calls[0][calls[0].index("--phase1-verdict") + 1] == "/p1.json"
        assert calls[0][calls[0].index("--era-verdict") + 1] == "/era.json"

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize("missing", ["PHASE1_VERDICT", "ERA_VERDICT"])
    def test_a_real_run_without_a_verdict_runs_nothing(
        self, pinned: PinnedJob, step: str, missing: str
    ) -> None:
        """Unset, and set but empty: `set -u` passes the second, and the job's own check refuses
        it. Each of the two holds' verdicts, the other given."""
        given = {"PHASE1_VERDICT": "/p1.json", "ERA_VERDICT": "/era.json"}
        del given[missing]
        code, calls = pinned.run(STEP=step, KIND="real", **given)
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP=step, KIND="real", **given, **{missing: ""})
        assert code != 0 and calls == []

    @pytest.mark.parametrize("step", STEPS)
    def test_a_real_run_reads_ks_file_only(self, pinned: PinnedJob, step: str) -> None:
        code, calls = pinned.run(
            STEP=step,
            KIND="real",
            PHASE1_VERDICT="/p1.json",
            ERA_VERDICT="/era.json",
            REGISTERED="/scratch.yaml",
        )
        assert code != 0 and calls == []

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize("given", ["PHASE1_VERDICT", "ERA_VERDICT"])
    def test_a_dry_run_passes_no_verdict(self, pinned: PinnedJob, step: str, given: str) -> None:
        code, calls = pinned.run(STEP=step, KIND="dry", REGISTERED="/scratch.yaml")
        assert code == 0 and "--synthetic-stand-in" in calls[0]
        assert "--real" not in calls[0] and "--phase1-verdict" not in calls[0]
        assert "--era-verdict" not in calls[0]
        code, calls = pinned.run(
            STEP=step, KIND="dry", REGISTERED="/scratch2.yaml", **{given: "/v.json"}
        )
        assert code != 0 and len(calls) == 1  # the earlier call only

    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize("kind", [None, "clone"], ids=["no_kind", "another_kind"])
    def test_a_step_without_its_kind_runs_nothing(
        self, pinned: PinnedJob, step: str, kind: str | None
    ) -> None:
        env = {"STEP": step, "PHASE1_VERDICT": "/p1.json"}
        if kind is not None:
            env["KIND"] = kind
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_test_c_blocks_take_neither_kind_nor_verdict(self, pinned: PinnedJob) -> None:
        """A block reads the saved contrasts, not the archive."""
        code, calls = pinned.run(STEP="test-c-block", CONTRAST="primary", PBS_ARRAY_INDEX="0")
        assert code == 0 and calls[0][1] == "test-c-block"
        assert "--phase1-verdict" not in calls[0] and "--real" not in calls[0]
