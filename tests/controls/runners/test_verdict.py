"""Tests for :mod:`gcpsig.controls.runners._verdict`."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    build_aggregate_score_field,
)
from gcpsig.controls.runners import _verdict
from gcpsig.controls.runners._verdict import (
    ENVELOPE_FIELDS,
    GIT_COMMIT_UNAVAILABLE,
    REQUIRED_VERDICT_FIELDS,
    VERDICT_SCHEMA_VERSION,
    VerdictPayload,
    write_verdict,
)


@dataclass(frozen=True)
class _ToyResult:
    """Minimal dataclass used as a stand-in result in schema tests."""

    block_length_seconds: int
    passed: bool


def _toy_result() -> _ToyResult:
    return _ToyResult(block_length_seconds=4, passed=True)


def _fixed_timestamp() -> datetime:
    return datetime(2026, 5, 13, 12, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Overwrite refusal & allow_overwrite=True
# ---------------------------------------------------------------------------


class TestOverwriteRefusal:
    def test_refuses_to_overwrite_by_default(self, tmp_path: Path) -> None:
        path = tmp_path / "verdict.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="deadbeef",
            timestamp=_fixed_timestamp(),
        )
        # The type is the contract; the message named a `--rerun` CLI that does not exist, and
        # asserting its prose is what CLAUDE.md rules out (claims lens C3, 2026-09-24).
        with pytest.raises(FileExistsError):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="deadbeef",
                timestamp=_fixed_timestamp(),
            )

    def test_allow_overwrite_replaces_file(self, tmp_path: Path) -> None:
        path = tmp_path / "verdict.json"
        write_verdict(
            _ToyResult(block_length_seconds=4, passed=True),
            path,
            control_id="§9.3",
            git_commit="aaa111",
            timestamp=_fixed_timestamp(),
            notes="first run",
        )
        first = json.loads(path.read_text())
        write_verdict(
            _ToyResult(block_length_seconds=7, passed=False),
            path,
            control_id="§9.3",
            git_commit="bbb222",
            timestamp=_fixed_timestamp(),
            notes="re-run after seeing more data",
            allow_overwrite=True,
        )
        second = json.loads(path.read_text())
        # The re-run shows up as a visible diff in the verdict file —
        # which is precisely the structural deterrent against silent
        # recalibration once the file is under git.
        assert first != second
        assert second["result"]["block_length_seconds"] == 7
        assert second["result"]["passed"] is False
        assert second["notes"] == "re-run after seeing more data"


# ---------------------------------------------------------------------------
# JSON schema
# ---------------------------------------------------------------------------


class TestVerdictSchema:
    def test_required_fields_present(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
            notes="hello",
        )
        loaded = json.loads(path.read_text())
        assert set(loaded.keys()) >= REQUIRED_VERDICT_FIELDS
        # The contract, restated rather than imported: `_verdict.py` says the tests assert it
        # verbatim, and they did not — a mutant dropping two fields from the constant passed
        # both suites (claims lens, 2026-09-24). The aggregator refuses a verdict missing any.
        assert (
            frozenset(
                {"schema_version", "control_id", "timestamp", "git_commit", "notes", "result"}
            )
            == REQUIRED_VERDICT_FIELDS
        )
        assert loaded["schema_version"] == VERDICT_SCHEMA_VERSION
        assert loaded["control_id"] == "§9.3"
        assert loaded["timestamp"] == "2026-05-13T12:00:00+00:00"
        assert loaded["git_commit"] == "abc123"
        assert loaded["notes"] == "hello"
        assert loaded["result"] == {"block_length_seconds": 4, "passed": True}

    def test_a_verdict_without_extra_fields_is_the_envelope_alone(self, tmp_path: Path) -> None:
        """Every verdict but the real Phase-4 run's is written as before 2026-12-06: the top level is
        the six fields and the manifest, and ``extra`` is no name on disk. Oracle: the envelope's
        names typed here."""
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
        )
        assert set(json.loads(path.read_text())) == {
            "schema_version",
            "control_id",
            "timestamp",
            "git_commit",
            "notes",
            "result",
            "import_manifest",
        }

    def test_extra_fields_are_written_at_the_top_level(self, tmp_path: Path) -> None:
        """The real Phase-4 run's ``phase1_verdict`` sits beside the envelope's fields, under its
        own name, and the returned payload holds it in ``extra``."""
        path = tmp_path / "v.json"
        named = {"sha256": "a" * 64, "git_commit": "abc123"}
        payload = write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
            extra={"phase1_verdict": named},
        )
        loaded = json.loads(path.read_text())
        assert loaded["phase1_verdict"] == named and "extra" not in loaded
        assert set(loaded) == REQUIRED_VERDICT_FIELDS | {"import_manifest", "phase1_verdict"}
        assert payload.extra == {"phase1_verdict": named}
        assert loaded["result"] == {"block_length_seconds": 4, "passed": True}

    @pytest.mark.parametrize("name", sorted(ENVELOPE_FIELDS))
    def test_an_extra_field_may_not_replace_the_envelopes(self, tmp_path: Path, name: str) -> None:
        """Each of the envelope's own names, ``extra`` included, is refused before anything is
        written. Oracle: the names typed in the test above, and the dataclass's ``extra``."""
        assert {"import_manifest", "extra"} < ENVELOPE_FIELDS
        assert ENVELOPE_FIELDS == REQUIRED_VERDICT_FIELDS | {"import_manifest", "extra"}
        path = tmp_path / "v.json"
        with pytest.raises(ValueError):
            write_verdict(_toy_result(), path, control_id="§9.3", git_commit="x", extra={name: 1})
        assert not path.exists()

    def test_payload_round_trips(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        payload = write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
            notes="r/t",
        )
        loaded = json.loads(path.read_text())
        rebuilt = VerdictPayload(
            schema_version=loaded["schema_version"],
            control_id=loaded["control_id"],
            timestamp=loaded["timestamp"],
            git_commit=loaded["git_commit"],
            notes=loaded["notes"],
            result=loaded["result"],
            import_manifest=loaded["import_manifest"],
        )
        assert rebuilt == payload

    def test_real_aggregate_result_serialises(self, tmp_path: Path) -> None:
        """A real §6.6 result — ndarray fields included — writes as plain JSON lists.

        This used §9.3's block-length result until §9.3 was retired (2026-09-25, fifth entry). The
        aggregate is the stronger case: its null statistics and per-event z are arrays, which the
        envelope must turn into lists without losing a value.
        """
        start = datetime(2001, 3, 1, tzinfo=timezone.utc)
        starts = pd.date_range(start, periods=3 * 288, freq="300s")
        scores = pd.DataFrame(
            {"window_start": starts, "score": np.random.default_rng(0).standard_normal(3 * 288)}
        )
        field = build_aggregate_score_field(
            scores, start_date=start, end_date=datetime(2001, 3, 4, tzinfo=timezone.utc)
        )
        # One event registered as two windows, a day apart.
        windows = [EventWindow(7, starts[80], starts[90]), EventWindow(7, starts[400], starts[420])]
        result = aggregate_enrichment(field, windows)
        path = tmp_path / "v.json"
        write_verdict(
            result,
            path,
            control_id="phase4_anomaly_scan",
            git_commit="deadbeef",
            timestamp=_fixed_timestamp(),
        )
        loaded = json.loads(path.read_text())["result"]
        assert loaded["p_value"] == result.p_value
        for name in ("full", "central"):
            rule = getattr(result, name)
            assert loaded[name]["statistic"] == rule.statistic
            assert loaded[name]["event_ids"] == [7]
            assert loaded[name]["null_statistics"] == rule.null_statistics.tolist()
            assert loaded[name]["event_z"] == rule.event_z.tolist()


# ---------------------------------------------------------------------------
# Git commit resolution
# ---------------------------------------------------------------------------


class TestTheResultGuardComesFirst:
    """``write_verdict`` refuses a non-dataclass result before it looks at the path.

    ``or`` → ``and`` in the guard (cr1 replay at HEAD, ``_verdict.py:153``) let a plain dict past
    it: onto an existing file it raised ``FileExistsError``, and into a missing directory
    ``FileNotFoundError``, not the ``TypeError`` a caller branches on.
    """

    @pytest.mark.parametrize("where", ["existing", "missing_dir"])
    @pytest.mark.parametrize("result", [{"a": 1}, _ToyResult])
    def test_a_non_instance_raises_type_error(
        self, tmp_path: Path, where: str, result: Any
    ) -> None:
        path = tmp_path / "v.json"
        if where == "existing":
            path.write_text("{}")
        else:
            path = tmp_path / "absent" / "v.json"
        with pytest.raises(TypeError):
            write_verdict(result, path, control_id="§9.3", timestamp=_fixed_timestamp())

    def test_the_payload_is_frozen(self, tmp_path: Path) -> None:
        """The in-memory verdict is immutable (``_verdict.py:73``, frozen=True → False)."""
        import dataclasses

        payload = write_verdict(
            _toy_result(), tmp_path / "v.json", control_id="§9.3", timestamp=_fixed_timestamp()
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            payload.notes = "edited"  # type: ignore[misc]


class TestGitCommitResolution:
    def test_override_takes_precedence(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="injected-sha",
            timestamp=_fixed_timestamp(),
        )
        loaded = json.loads(path.read_text())
        assert loaded["git_commit"] == "injected-sha"

    def test_unavailable_when_outside_repo(self, tmp_path: Path) -> None:
        # tmp_path is not inside the project git repo — running
        # `git rev-parse HEAD` there returns non-zero, and the resolver
        # falls back to the sentinel.
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            timestamp=_fixed_timestamp(),
            repo_root=tmp_path,
        )
        loaded = json.loads(path.read_text())
        assert loaded["git_commit"] == GIT_COMMIT_UNAVAILABLE

    def test_a_git_without_dash_c_still_names_the_commit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the real git's HEAD, through a stand-in that refuses ``-C`` as git 1.8.3 does.

        Atlas runs git 1.8.3, and ``git -C`` left every record written there without a commit.
        The repository is built here: rooted at the test file, a copy that is not a git checkout
        (a mutation run's) failed the unmutated control, and ``capture_output``/``text`` flipped
        to ``False`` survived there (cr1 replay at HEAD, ``_verdict.py:249-250``).
        """
        real = shutil.which("git")
        assert real is not None
        fake = tmp_path / "bin" / "git"
        fake.parent.mkdir()
        fake.write_text(
            f'#!/bin/sh\nfor a in "$@"; do [ "$a" = "-C" ] && {{ echo "Unknown option: -C" >&2; '
            f'exit 129; }}; done\nexec {real} "$@"\n'
        )
        fake.chmod(0o755)
        monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")
        root = tmp_path / "repo"
        root.mkdir()
        for args in (
            ["init", "-q"],
            [
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "t",
            ],
        ):
            subprocess.run([real, *args], cwd=root, capture_output=True, check=True)
        head = subprocess.run(
            [real, "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
        assert len(head) == 40
        resolved = _verdict._resolve_git_commit(root)
        assert isinstance(resolved, str)
        assert resolved == head

    @pytest.mark.parametrize("kind", ["missing", "file"])
    def test_a_root_that_is_not_a_directory_is_the_sentinel(
        self, tmp_path: Path, kind: str
    ) -> None:
        root = tmp_path / "absent"
        if kind == "file":
            root.write_text("")
        assert _verdict._resolve_git_commit(root) == GIT_COMMIT_UNAVAILABLE

    def test_repo_root_is_what_the_resolution_is_rooted_at(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``repo_root`` must be used when given; the code's own location is the fallback.

        The fallback was ``path.parent`` until invariants lens I7 (2026-09-24); the case below
        pins the new one. The case above passes ``repo_root=tmp_path`` and writes into
        ``tmp_path`` — the two candidate roots are the *same directory*, so it cannot tell
        whether ``repo_root`` was honoured or silently ignored. That matters: ``repo_root``
        exists so a caller can name the tree whose commit a verdict records, and inverting the
        branch would stamp every such artefact with the fallback's commit while this suite
        stayed green. Provenance is the verdict
        file's entire job (the ``_verdict`` module docstring; the citation here was
        ``docs/freeze_provenance.md``, which does not mention verdicts).

        The resolver is stubbed rather than driven by a real repository because the
        argument routing is the claim under test, and because a git-dependent
        assertion is not reproducible in a checkout without ``.git``.
        """
        from gcpsig.controls.runners import _verdict

        seen: list[Path] = []

        def _record(root: Path) -> str:
            seen.append(root)
            return "resolved-sha"

        monkeypatch.setattr(_verdict, "_resolve_git_commit", _record)

        declared_root = tmp_path / "repo"
        declared_root.mkdir()
        elsewhere = tmp_path / "artefacts"
        elsewhere.mkdir()
        path = elsewhere / "v.json"

        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            timestamp=_fixed_timestamp(),
            repo_root=declared_root,
            manifest={},  # the manifest resolves its own state; this test is the commit's
        )
        assert seen == [declared_root], f"resolution was rooted at {seen}, not {declared_root}"
        assert json.loads(path.read_text())["git_commit"] == "resolved-sha"

    def test_the_code_location_is_the_fallback_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With no ``repo_root``, the hash is resolved where the code lives (invariants lens I7).

        It fell back to the verdict file's directory, so a verdict written into another
        repository recorded that repository's HEAD.
        """
        from gcpsig.controls.runners import _verdict

        seen: list[Path] = []

        def _record(root: Path) -> str:
            seen.append(root)
            return "resolved-sha"

        monkeypatch.setattr(_verdict, "_resolve_git_commit", _record)

        elsewhere = tmp_path / "artefacts"
        elsewhere.mkdir()
        write_verdict(
            _toy_result(),
            elsewhere / "v.json",
            control_id="§9.3",
            timestamp=_fixed_timestamp(),
            manifest={},
        )
        assert seen == [Path(_verdict.__file__).resolve().parent]


def _git_repo(root: Path) -> Path:
    """A real repository at ``root`` with one committed module under ``src/``; its code root."""
    real = shutil.which("git")
    assert real is not None
    code = root / "src" / "pkg"
    code.mkdir(parents=True)
    (code / "mod.py").write_text("x = 1\n")
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    for args in (["init", "-q"], ["add", "-A"], [*ident, "commit", "-q", "-m", "t"]):
        subprocess.run([real, *args], cwd=root, capture_output=True, check=True)
    return code


#: A driver as the project's are: a script that writes a verdict by the production writer.
_DRIVER_SCRIPT = """\
import sys
from dataclasses import dataclass
from pathlib import Path

from gcpsig.controls.runners._verdict import write_verdict


@dataclass(frozen=True)
class Result:
    passed: bool = True


write_verdict(Result(), Path(sys.argv[1]), control_id="x")
"""


def _writer_repository(root: Path) -> tuple[str, ...]:
    """Build a repository at ``root`` holding the writer itself under ``src/`` and a driver under
    ``scripts/``, both committed; return the paths of the modules a driver imports by it.

    The modules are this process's own files, so the code the driver runs is the code under test:
    the writer and the three packages above it, which are all of ``gcpsig`` that importing it
    reads (a further import there fails the driver's run, and its path belongs in this list)."""
    source = Path(_verdict.__file__).resolve().parents[3]
    modules = (
        "gcpsig/__init__.py",
        "gcpsig/controls/__init__.py",
        "gcpsig/controls/runners/__init__.py",
        "gcpsig/controls/runners/_verdict.py",
    )
    for rel in modules:
        copy = root / "src" / rel
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes((source / rel).read_bytes())
    (root / "scripts").mkdir()
    (root / "scripts" / "driver.py").write_text(_DRIVER_SCRIPT)
    # As the project's own does: the bytecode a run writes beside its modules is not dirt.
    (root / ".gitignore").write_text("__pycache__/\n")
    _git_repo(root)
    return tuple(f"src/{rel}" for rel in modules)


def _verdict_of(root: Path, script: str, out: Path) -> dict[str, Any]:
    """Run ``script`` of the repository at ``root`` in a process of its own, importing that
    repository's ``gcpsig``, and return the verdict it wrote to ``out``."""
    subprocess.run(
        [sys.executable, str(root / script), str(out)],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
        capture_output=True,
        check=True,
    )
    return _verdict.read_verdict_envelope(out)


def _in_repo(root: Path, *args: str) -> str:
    """What git prints for ``args`` in the repository at ``root``."""
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        ["git", *ident, *args], cwd=root, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


class TestTheCommitReadIsGivenTime:
    """A commit read that takes longer than five seconds is still read.

    On Atlas, 24 tasks of a pack end together and each asks one shared clone for its commit.
    ``git rev-parse HEAD`` had 5 s and did not always answer: eight tasks of about 2,400 were
    refused after computing their replicates, the commit unknown, and where the record shows it
    the tree clean, read by a status call that had 30 s (``docs/phase6_diagnostics.md``
    2026-11-10, 2026-11-12).
    Oracle: a git that answers after six seconds, simulated without the wait.
    """

    def test_a_six_second_answer_is_read(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        commit = "a" * 40

        def slow_git(cmd: list[str], *, timeout: float, **_kw: Any) -> Any:
            if timeout < 6:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return subprocess.CompletedProcess(cmd, 0, stdout=commit + "\n", stderr="")

        monkeypatch.setattr(subprocess, "run", slow_git)
        assert _verdict._resolve_git_commit(tmp_path) == commit


class TestTheSourceState:
    """I6 (chunk 4, 2026-09-28): a driver's provenance named the wrong code, or a dirty tree clean.

    Oracle: real repositories built here — the commit is ``git rev-parse HEAD`` of the tree the
    code lives in, and dirtiness is any change under ``src/`` that ``git status`` reports,
    untracked files included (an untracked module can shadow a tracked one).
    """

    def test_a_clean_tree_reads_clean_at_its_head(self, tmp_path: Path) -> None:
        code = _git_repo(tmp_path / "a")
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=code, capture_output=True, text=True, check=True
        ).stdout.strip()
        assert _verdict.source_state(code) == (head, False)

    @pytest.mark.parametrize("change", ["untracked", "tracked"])
    def test_any_change_under_src_reads_dirty(self, tmp_path: Path, change: str) -> None:
        code = _git_repo(tmp_path / "a")
        if change == "untracked":
            (code / "shadow.py").write_text("y = 2\n")
        else:
            (code / "mod.py").write_text("x = 2\n")
        assert _verdict.source_state(code)[1] is True

    def test_a_change_outside_src_does_not(self, tmp_path: Path) -> None:
        code = _git_repo(tmp_path / "a")
        (tmp_path / "a" / "notes.md").write_text("n\n")
        assert _verdict.source_state(code)[1] is False

    def test_outside_any_repository_the_state_is_unknown(self, tmp_path: Path) -> None:
        assert _verdict.source_state(tmp_path) == (GIT_COMMIT_UNAVAILABLE, None)

    def test_a_driver_passed_in_also_is_read_for_dirt(self, tmp_path: Path) -> None:
        """S6 (chunk 4): an edit to the driver that stamps a record read clean."""
        code = _git_repo(tmp_path / "a")
        driver = tmp_path / "a" / "scripts" / "driver.py"
        driver.parent.mkdir()
        driver.write_text("print(1)\n")
        subprocess.run(["git", "add", "-A"], cwd=tmp_path / "a", check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "d"],
            cwd=tmp_path / "a",
            check=True,
        )
        assert _verdict.source_state(code, also=(driver,))[1] is False
        driver.write_text("print(2)\n")
        assert _verdict.source_state(code)[1] is False  # src/ alone does not see it
        assert _verdict.source_state(code, also=(driver,))[1] is True

    def test_a_path_outside_the_repository_reads_unknown(self, tmp_path: Path) -> None:
        code = _git_repo(tmp_path / "a")
        outside = tmp_path / "elsewhere.py"
        outside.write_text("x\n")
        assert _verdict.source_state(code, also=(outside,))[1] is None

    def test_a_built_copy_inside_the_repository_is_not_vouched_for(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """LA2 (chunk 4, linear): a non-editable install's copy read as HEAD, clean.

        Oracle: a real repository whose committed ``src/`` differs from a copy of the package in
        its gitignored ``.venv/``. Git resolves the enclosing repository from the copy and its
        ``src/`` is clean, so only the copy's location can say it is not the tracked code. Both
        entry points are read: the drivers' :func:`source_state` and the writer's default commit.
        """
        root = tmp_path / "a"
        code = _git_repo(root)
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
        (root / ".gitignore").write_text(".venv/\n")
        copy = root / ".venv" / "lib" / "pkg"
        copy.mkdir(parents=True)
        (copy / "mod.py").write_text("x = 99\n")
        assert _verdict.source_state(code) == (head, False), "fixture: the tracked src/ is clean"
        assert _verdict.source_state(copy)[1] is None
        monkeypatch.setattr(_verdict, "_CODE_ROOT", copy)
        written = write_verdict(
            _toy_result(), tmp_path / "v.json", control_id="§9.3", timestamp=_fixed_timestamp()
        )
        assert written.git_commit == GIT_COMMIT_UNAVAILABLE
        monkeypatch.setattr(_verdict, "_CODE_ROOT", code)
        written = write_verdict(
            _toy_result(), tmp_path / "w.json", control_id="§9.3", timestamp=_fixed_timestamp()
        )
        assert written.git_commit == head


class TestTheWriteIsAtomic:
    """S7 (chunk 4): a writer killed mid-write left a truncated verdict.

    The gate refuses a file it cannot parse, and ``allow_overwrite=False`` then kept the re-run from
    replacing it. Oracle: a write that dies before the rename leaves the verdict path as it was, and
    the temporary file is not a ``*.json`` the gate would read.
    """

    @pytest.mark.parametrize(
        ("publish", "allow_overwrite"), [("os.link", False), ("os.replace", True)]
    )
    def test_a_write_that_dies_before_it_is_published_leaves_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, publish: str, allow_overwrite: bool
    ) -> None:
        """The verdict is published by a link, or by a rename where the caller allows an
        overwrite (2026-12-06; a rename alone until then). A writer dying at that step leaves no
        verdict, and no temporary either, since the temporary is removed whatever happens."""
        path = tmp_path / "v.json"

        def dies(*_: Any) -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr(publish, dies)
        with pytest.raises(KeyboardInterrupt):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                timestamp=_fixed_timestamp(),
                git_commit="x",
                allow_overwrite=allow_overwrite,
            )
        assert not path.exists()
        assert list(tmp_path.iterdir()) == []

    def test_the_bytes_are_the_documented_form(self, tmp_path: Path) -> None:
        """A change-detector by design, not an oracle of correctness: the verdict's bytes, with and
        without an ``extra`` field, typed here as the writer produced them before its publication
        became a link (2026-12-06), read from that version's output and checked identical then.
        The form is JSON with sorted keys, an indent of two and a closing newline, non-ASCII
        escaped; the lock record pins each verdict by its SHA-256, so the form may not drift."""
        head = (
            '{\n  "control_id": "\\u00a79.3",\n  "git_commit": "abc123",\n  "import_manifest": '
            '{\n    "clean": true,\n    "files": {\n      "src/gcpsig/x.py": "' + "b" * 40 + '"\n'
            '    }\n  },\n  "notes": "n",\n'
        )
        phase1 = (
            '  "phase1_verdict": {\n    "git_commit": "abc123",\n    "sha256": "'
            + "a" * 64
            + '"\n  },\n'
        )
        tail = (
            '  "result": {\n    "block_length_seconds": 4,\n    "passed": true\n  },\n'
            '  "schema_version": "1",\n  "timestamp": "2026-05-13T12:00:00+00:00"\n}\n'
        )
        manifest = {"files": {"src/gcpsig/x.py": "b" * 40}, "clean": True}
        for name, extra, want in (
            ("plain.json", None, head + tail),
            ("extra.json", {"phase1_verdict": {"sha256": "a" * 64, "git_commit": "abc123"}},
             head + phase1 + tail),
        ):  # fmt: skip
            write_verdict(
                _toy_result(),
                tmp_path / name,
                control_id="§9.3",
                git_commit="abc123",
                timestamp=_fixed_timestamp(),
                notes="n",
                manifest=manifest,
                extra=extra,
            )
            assert (tmp_path / name).read_bytes() == want.encode("ascii")

    def test_a_completed_write_leaves_only_the_verdict(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(), path, control_id="§9.3", timestamp=_fixed_timestamp(), git_commit="x"
        )
        assert [p.name for p in tmp_path.iterdir()] == ["v.json"]
        assert json.loads(path.read_text())["git_commit"] == "x"

    def test_a_driver_in_another_repository_is_refused(self, tmp_path: Path) -> None:
        driver_repo = tmp_path / "a"
        _git_repo(driver_repo)
        code = _git_repo(tmp_path / "b")
        assert _verdict.driver_repository_mismatch(driver_repo, code) is not None
        assert _verdict.driver_repository_mismatch(tmp_path / "b", code) is None
        # Code in no repository reads unknown, which every consumer refuses; not a mismatch.
        assert _verdict.driver_repository_mismatch(driver_repo, tmp_path) is None


@dataclass(frozen=True)
class _Bulky:
    """A result large enough that serialising it takes a good part of a second, so that writers
    released together are all past the early existence check before any publishes."""

    tag: int
    values: list[float]


#: Floats in a bulky result: about 0.3 s to serialise on a laptop core, a 6 MB verdict.
_BULK = 300_000


def _write_bulky(path: str, tag: int, start: Any, outcomes: Any) -> None:
    """One writer process: wait for the others, write its own bulky verdict, report how it ended."""
    result = _Bulky(tag=tag, values=[float(tag)] * _BULK)
    start.wait()
    try:
        write_verdict(
            result,
            Path(path),
            control_id="§9.3",
            git_commit=f"writer-{tag}",
            timestamp=_fixed_timestamp(),
            manifest={},
        )
    except FileExistsError:
        outcomes.put((tag, "refused"))
    except BaseException as other:  # reported, so the test can name it
        outcomes.put((tag, type(other).__name__))
    else:
        outcomes.put((tag, "written"))


class TestTwoWritersOnePath:
    """Two real processes writing one verdict path at once (2026-12-06). The writer checked that the
    path did not exist, then renamed into it, so two writers past the check both "succeeded", the
    second silently replacing the first, through one shared temporary. Oracle: the contract of
    ``allow_overwrite=False``, a verdict "written once": of N writers exactly one lands, every other
    raises ``FileExistsError``, and the file is the lander's verdict, byte for byte. Forked
    processes, no mocks: the check and the publication are the real ones."""

    WRITERS = 4

    def test_of_writers_racing_one_path_exactly_one_lands(self, tmp_path: Path) -> None:
        import multiprocessing

        ctx = multiprocessing.get_context("fork")
        race = tmp_path / "race"
        race.mkdir()
        path = race / "v.json"
        start = ctx.Barrier(self.WRITERS)
        outcomes = ctx.Queue()
        procs = [
            ctx.Process(target=_write_bulky, args=(str(path), tag, start, outcomes))
            for tag in range(self.WRITERS)
        ]
        for proc in procs:
            proc.start()
        ended = dict(outcomes.get(timeout=300) for _ in procs)
        for proc in procs:
            proc.join(timeout=60)
            assert proc.exitcode == 0
        assert sorted(ended.values()) == ["refused"] * (self.WRITERS - 1) + ["written"], ended
        (winner,) = [tag for tag, how in ended.items() if how == "written"]
        alone = tmp_path / "alone"
        alone.mkdir()
        write_verdict(
            _Bulky(tag=winner, values=[float(winner)] * _BULK),
            alone / "v.json",
            control_id="§9.3",
            git_commit=f"writer-{winner}",
            timestamp=_fixed_timestamp(),
            manifest={},
        )
        assert path.read_bytes() == (alone / "v.json").read_bytes()
        # Every loser removed its temporary: the directory holds the verdict and nothing else.
        assert [p.name for p in race.iterdir()] == ["v.json"]

    def test_a_reader_never_sees_a_part_of_a_verdict(self, tmp_path: Path) -> None:
        """A reader polling the path while a writer publishes a 6 MB verdict reads nothing or all
        of it. Probabilistic in its power, not its verdict: a writer that wrote the path in place
        would be caught only if a read landed inside its write, which a tight loop against a 6 MB
        write does in practice; the published file itself is never partial, so the assertion
        cannot fail on the code as written."""
        import multiprocessing

        ctx = multiprocessing.get_context("fork")
        path = tmp_path / "v.json"
        start = ctx.Barrier(2)
        outcomes = ctx.Queue()
        proc = ctx.Process(target=_write_bulky, args=(str(path), 7, start, outcomes))
        proc.start()
        start.wait()
        reads: list[bytes] = []
        while proc.is_alive() and not reads:
            try:
                reads.append(path.read_bytes())
            except FileNotFoundError:
                continue
        proc.join(timeout=300)
        assert outcomes.get(timeout=60) == (7, "written")
        final = path.read_bytes()
        reads.append(final)
        assert json.loads(final)["git_commit"] == "writer-7"
        assert all(read == final for read in reads), sorted({len(r) for r in reads})


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


class TestInputValidation:
    def test_non_dataclass_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        with pytest.raises(TypeError, match="dataclass"):
            write_verdict(
                {"not": "a dataclass"},
                path,
                control_id="§9.3",
            )

    def test_dataclass_class_object_rejected(self, tmp_path: Path) -> None:
        # Passing the class itself rather than an instance is the most likely user mistake.
        # `is_dataclass` returns True for both, and the writer rejects the class form; without
        # that guard `asdict` raises the same TypeError and writes nothing, so the guard is an
        # equivalent mutant, kept for its message (linear lens, 2026-09-25).
        path = tmp_path / "v.json"
        with pytest.raises(TypeError, match="dataclass"):
            write_verdict(
                _ToyResult,
                path,
                control_id="§9.3",
            )

    def test_missing_parent_directory_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "does_not_exist" / "v.json"
        with pytest.raises(FileNotFoundError, match="parent directory"):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="abc",
                timestamp=_fixed_timestamp(),
            )

    def test_naive_timestamp_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        with pytest.raises(ValueError, match="timezone-aware"):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="abc",
                timestamp=datetime(2026, 5, 13, 12, 0, 0),
            )


class TestTheImportManifest:
    """What the lock-in gate ties a verdict to R by (amendment 2026-11-13, third entry).

    Oracle: ``git hash-object`` on the same files, and the tree's own clean state.
    """

    def test_it_lists_the_imported_gcpsig_modules_at_their_blobs(self) -> None:
        import subprocess

        from gcpsig.controls.runners._verdict import import_manifest

        manifest = import_manifest()
        files = manifest["files"]
        for rel in ("src/gcpsig/controls/runners/_verdict.py", "src/gcpsig/__init__.py"):
            expected = subprocess.run(
                ["git", "hash-object", rel],
                cwd=Path(__file__).resolve().parents[3],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            assert files[rel] == expected
        assert all(path.startswith("src/gcpsig/") for path in files), "only gcpsig, no driver"
        assert manifest["driver"] is None, "pytest's __main__ in .venv/ is not a driver"
        assert isinstance(manifest["clean"], bool)

    def test_a_manifest_naming_no_driver_is_not_tied(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review round 4, K3, on the manifest a process records: pytest's, whose ``__main__`` is
        no driver of the repository's, as a script outside it or untracked in it is not. Every
        module it lists is held at its own blob here, so only the driver can refuse it; with a
        driver named and hashed at R, the same modules are tied (the mirror).

        The repository is built here (:func:`_git_repo`), and a ``gcpsig`` module is imported from
        it, so the manifest lists a module in any copy of the project. It read the project's own
        manifest until 2026-12-14, which in a copy that is not a git checkout (a mutation run's)
        is empty, and an empty manifest is refused before its driver is read: the test passed
        there with the driver check reversed (end mutation campaign, batch B's adjudication).
        Oracle for the listed blob: ``git hash-object`` in that repository."""
        from gcpsig.controls.runners._verdict import import_manifest, import_tie_failures

        root = tmp_path / "a"
        code = _git_repo(root)
        module = ModuleType("gcpsig._manifest_fixture")
        module.__file__ = str(code / "mod.py")
        monkeypatch.setitem(sys.modules, module.__name__, module)
        recorded = {**import_manifest(code), "clean": True}
        assert recorded["driver"] is None
        blobs = dict(recorded["files"])
        expected = subprocess.run(
            ["git", "hash-object", "src/pkg/mod.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert blobs == {"src/pkg/mod.py": expected}
        assert len(import_tie_failures("x", {"import_manifest": recorded}, blobs)) == 1
        script, blob = "scripts/study1_e_calibration.py", "a" * 40
        driven = {**recorded, "driver": script, "files": {**blobs, script: blob}}
        assert import_tie_failures("x", {"import_manifest": driven}, {**blobs, script: blob}) == []
        unhashed = {**driven, "files": blobs}
        assert len(import_tie_failures("x", {"import_manifest": unhashed}, blobs)) == 1

    def test_the_scripts_it_is_given_are_listed_at_their_blobs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review round 10, I2: §9.4's harness scripts, which draw the battery's replicates in
        processes of their own, are listed at their blobs (oracle: ``git hash-object``), and one
        the tie could not hold, outside the repository, leaves the manifest not clean. The tree's
        own state is stood in as clean, so only the scripts decide; the mirror is the tracked
        script alone, clean."""
        import subprocess

        from gcpsig.controls.runners import _verdict
        from gcpsig.controls.runners._verdict import import_manifest

        monkeypatch.setattr(_verdict, "source_state", lambda root, also=(): ("c" * 40, False))
        root = Path(__file__).resolve().parents[3]
        rel = "scripts/study1_battery_calibration.py"
        manifest = import_manifest(scripts=[root / rel])
        expected = subprocess.run(
            ["git", "hash-object", rel], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
        assert manifest["files"][rel] == expected and manifest["clean"] is True
        outside = tmp_path / "study1_battery_calibration.py"
        outside.write_bytes((root / rel).read_bytes())
        untied = import_manifest(scripts=[root / rel, outside])
        assert untied["clean"] is False and untied["files"] == manifest["files"]

    def test_a_script_it_is_given_is_read_for_cleanliness(self, tmp_path: Path) -> None:
        """Review round 10, I2: each script it is given is "read for cleanliness with the driver"
        (its docstring), so a tracked harness with an uncommitted change leaves the manifest not
        clean while ``src/`` is clean, and the tie refuses it as it refuses a dirty tree. The
        repository is built here, so the test reads the same in a copy of the project that is not
        a git checkout. Oracle: ``git status`` and ``git hash-object`` in that repository. Mirror:
        the same script, committed, reads clean."""
        from gcpsig.controls.runners._verdict import import_manifest, import_tie_failures

        root = tmp_path / "a"
        code = _git_repo(root)
        harness = root / "scripts" / "harness.py"
        harness.parent.mkdir()
        harness.write_text("print(1)\n")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "h"],
            cwd=root,
            check=True,
        )
        assert import_manifest(code, scripts=[harness])["clean"] is True
        harness.write_text("print(2)\n")
        assert _verdict.source_state(code)[1] is False, "src/ alone is clean"
        manifest = import_manifest(code, scripts=[harness])
        expected = subprocess.run(
            ["git", "hash-object", "scripts/harness.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert manifest["files"] == {"scripts/harness.py": expected}
        assert manifest["clean"] is False
        envelope = {"import_manifest": {**manifest, "driver": "scripts/harness.py"}}
        assert len(import_tie_failures("x", envelope, dict(manifest["files"]))) == 1

    def test_a_driver_s_verdict_lists_its_modules_and_itself_and_ties(self, tmp_path: Path) -> None:
        """The Lock-in clause's tie (amendment 2026-11-13, third entry) on the verdict a tracked
        driver writes, as every driver writes one: a process of its own, the production writer, and
        the manifest it records by itself. ``files`` is every imported ``gcpsig`` module, the
        package ``gcpsig`` itself among them, and the driver, each at its blob; the tree is clean;
        and the gate's rule, read at the commit, has no failure.

        The repository is built here, so the test reads the same in a copy of the project that is
        not a git checkout, where the tests on the project's own manifest cannot run; and no test
        above reads a driver that is recorded, pytest's ``__main__`` being none (end mutation
        campaign, batch E). Oracle: ``git hash-object`` in that repository on the four modules the
        writer is made of and the script."""
        from gcpsig.controls.runners._verdict import blobs_at, import_tie_failures

        root = tmp_path / "a"
        modules = _writer_repository(root)
        envelope = _verdict_of(root, "scripts/driver.py", tmp_path / "v.json")
        manifest = envelope["import_manifest"]
        listed = (*modules, "scripts/driver.py")
        expected = _in_repo(root, "hash-object", *listed).split()
        assert manifest["files"] == dict(zip(listed, expected, strict=True))
        assert manifest["driver"] == "scripts/driver.py"
        assert manifest["clean"] is True
        assert envelope["git_commit"] == _in_repo(root, "rev-parse", "HEAD")
        blobs = blobs_at(envelope["git_commit"], root)
        assert blobs is not None
        assert import_tie_failures("x", envelope, blobs) == []

    def test_a_driver_that_is_not_its_commit_s_is_refused_though_its_blob_is_r_s(
        self, tmp_path: Path
    ) -> None:
        """The manifest's ``clean`` is "whether ``src/`` and the driver match their commit" (its
        docstring), and the tie refuses a verdict from a tree that was not. The driver is changed
        after R and its file put back to R's bytes without a commit, so every blob recorded is R's
        and the verdict names a commit whose driver is another: only the driver's own dirt can
        refuse it. Oracle: ``git status`` there, which names the driver alone. Mirror: the same
        bytes committed are tied."""
        from gcpsig.controls.runners._verdict import blobs_at, import_tie_failures

        root = tmp_path / "a"
        _writer_repository(root)
        registration = _in_repo(root, "rev-parse", "HEAD")
        driver = root / "scripts" / "driver.py"
        at_r = driver.read_bytes()
        driver.write_bytes(at_r + b"# changed after R\n")
        _in_repo(root, "commit", "-q", "-a", "-m", "changed")
        driver.write_bytes(at_r)
        assert _in_repo(root, "status", "--porcelain") == "M scripts/driver.py"
        envelope = _verdict_of(root, "scripts/driver.py", tmp_path / "dirty.json")
        manifest = envelope["import_manifest"]
        blobs = blobs_at(registration, root)
        assert blobs is not None
        assert manifest["driver"] == "scripts/driver.py"
        assert all(blobs[path] == blob for path, blob in manifest["files"].items())
        assert manifest["clean"] is False
        assert len(import_tie_failures("x", envelope, blobs)) == 1
        _in_repo(root, "commit", "-q", "-a", "-m", "put back")
        tied = _verdict_of(root, "scripts/driver.py", tmp_path / "clean.json")
        assert import_tie_failures("x", tied, blobs) == []

    def test_a_script_git_does_not_track_is_no_driver(self, tmp_path: Path) -> None:
        """The manifest's ``driver`` is "``None`` for a driver outside the repository or untracked
        in it, which the tie refuses" (its docstring): an untracked copy of the driver, run from
        the same clean ``src/``, is neither named nor listed. Oracle: ``git ls-files`` there, which
        does not name it."""
        from gcpsig.controls.runners._verdict import blobs_at, import_tie_failures

        root = tmp_path / "a"
        modules = _writer_repository(root)
        (root / "scripts" / "untracked.py").write_text(_DRIVER_SCRIPT)
        assert _in_repo(root, "ls-files", "scripts") == "scripts/driver.py"
        envelope = _verdict_of(root, "scripts/untracked.py", tmp_path / "v.json")
        manifest = envelope["import_manifest"]
        assert manifest["driver"] is None
        assert set(manifest["files"]) == set(modules)
        blobs = blobs_at(envelope["git_commit"], root)
        assert blobs is not None
        assert len(import_tie_failures("x", envelope, blobs)) == 1

    @pytest.mark.parametrize("files", [["scripts/d.py"], "scripts/d.py"], ids=["list", "str"])
    def test_files_that_are_not_a_mapping_are_refused_not_raised(self, files: object) -> None:
        """A malformed envelope whose ``files`` is a list or a string, holding the driver's path,
        records no manifest: the tie returns its one refusal ("at most one failure, the first that
        applies"), and the gate, which reads every verdict by it, reads the next. Raising would
        take the gate down on one malformed file. Oracle: the docstring."""
        from gcpsig.controls.runners._verdict import import_tie_failures

        envelope = {"import_manifest": {"files": files, "driver": "scripts/d.py", "clean": True}}
        assert len(import_tie_failures("x", envelope, {})) == 1

    def test_the_writer_records_it(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(_toy_result(), path, control_id="§9.3", git_commit="abc123")
        recorded = json.loads(path.read_text())["import_manifest"]
        assert "src/gcpsig/controls/runners/_verdict.py" in recorded["files"]


class TestCostOf:
    """``cost_of``: what a pilot's tasks cost, from their provenance records.

    Oracle: the least, the median (the mean of the middle two of an even count) and the most,
    computed here by hand on four tasks.
    """

    @staticmethod
    def _rows() -> list[dict[str, Any]]:
        return [
            {"wall_s": w, "peak_rss_self_gb": g, "host": h}
            for w, g, h in ((10.0, 1.0, "b"), (40.0, 4.0, "a"), (20.0, 3.0, "a"), (30.0, 2.0, "b"))
        ]

    def test_each_field_reads_its_least_median_and_most(self) -> None:
        cost = _verdict.cost_of(self._rows())
        assert cost["tasks"] == 4 and cost["hosts"] == ["a", "b"]
        assert cost["wall_s"] == {"min": 10.0, "median": 25.0, "max": 40.0}
        assert cost["peak_rss_self_gb"] == {"min": 1.0, "median": 2.5, "max": 4.0}

    def test_a_record_of_its_own_process_reads(self) -> None:
        started = datetime.now(timezone.utc)
        row = _verdict.run_provenance(started=started, wall_s=1.5, workers=1, git_head="abc")
        cost = _verdict.cost_of([row])
        assert cost["wall_s"]["median"] == 1.5 and cost["peak_rss_self_gb"]["max"] > 0.0

    @pytest.mark.parametrize("bad", [None, "1.0", True, -1.0, float("nan"), float("inf")], ids=repr)
    def test_a_cost_that_is_not_a_number_is_refused(self, bad: Any) -> None:
        rows = self._rows()
        rows[2]["wall_s"] = bad
        with pytest.raises(ValueError):
            _verdict.cost_of(rows)

    def test_no_task_is_refused(self) -> None:
        with pytest.raises(ValueError):
            _verdict.cost_of([])
