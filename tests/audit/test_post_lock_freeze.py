"""The post-lock freeze check (the Lock-in clause, amendment 2026-11-13, third entry).

The live check reads this repository and is dormant before registration. Its power is shown on a
scratch git repository built here, which is registered, amended and calibrated one step at a time,
each step a cell of the clause: a frozen region changed with and without an amendment naming it, an
amendment on the lock day itself, a region not frozen, K with an extra file, Study 1's code moving
between R and K, Study 2's moving, and ``registered.yaml`` changed after K. The region parser is
read against the real pre-registration as well as the scratch one
(``docs/testing_instructions.md`` §2.8).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    ERA_FREEZE_REL,
    REGISTERED_REL,
    check_freeze,
    commit_chain_failures,
    frozen_regions,
)

_REAL = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"

_PREREG = """# Pre-Registration

**Status:** DRAFT
**Date:** {date}
**Companion code:** {code}

---

## 4. Sampling Plan

### 4.3 Sample splits (locked)

Main 2000-2014; replication 2015; tuning 1998-1999.

## 6. Analysis Plan

### 6.1 Test A

The headline test.

## 7. Inference Criteria

### 7.1 Decision zones

Clean rejection at p < 0.005.

### 7.2 Combination rules

A required.

## Appendix A — Locked Hyperparameter Table

| B | 10,000 |
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _amendment(date: str, sections: str) -> str:
    return (
        f"\n## {date} — a change\n\n**Status of analysis at time of amendment:** post-lock.\n\n"
        f"**Sections affected:** {sections}.\n\n**Measurements affected:** none.\n"
    )


@pytest.fixture
def registered(tmp_path: Path) -> tuple[Path, str]:
    """A repository registered at R, with the header filled at a later commit."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "test")
    _write(repo, "docs/pre_registration.md", _PREREG.format(date="_to be filled_", code="_tbd_"))
    _write(repo, "docs/amendments.md", "# Amendments\n")
    _write(repo, "src/gcpsig/supervised/test_a.py", "X = 1\n")
    _write(repo, "src/gcpsig/study2/sweep.py", "Y = 1\n")
    _write(repo, "configs/rotten.txt", "list\n")
    r = _commit(repo, "R")
    _write(
        repo,
        "docs/pre_registration.md",
        _PREREG.format(date="2027-01-10", code=f"repo URL, registration commit R `{r}`"),
    )
    _commit(repo, "the header records R")
    return repo, r


def _replace(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


class TestTheLiveRepository:
    def test_nothing_frozen_has_changed_without_its_entry(self) -> None:
        """Dormant until the header records R, in the commit after it; from then on this is the
        freeze check itself, read on this repository."""
        assert check_freeze() == []

    def test_the_real_document_s_frozen_regions_are_found(self) -> None:
        regions = frozen_regions(_REAL.read_text(encoding="utf-8"))
        assert {f"§7.{n}" for n in range(1, 9)} <= set(regions)
        assert {"§4.3", "Appendix A"} <= set(regions)
        assert "Clean rejection" in regions["§7.1"]
        assert not any(name.startswith(("§6", "§5")) for name in regions)


class TestAfterRegistration:
    def test_no_change_no_failure(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        assert check_freeze(repo) == []

    @pytest.mark.parametrize(
        ("region", "old", "new"),
        [
            ("§7.2", "A required.", "A and B required."),
            ("§4.3", "replication 2015", "replication 2014"),
            ("Appendix A", "| B | 10,000 |", "| B | 1,000 |"),
        ],
    )
    def test_a_frozen_region_changed_without_an_amendment_fails(
        self, registered: tuple[Path, str], region: str, old: str, new: str
    ) -> None:
        repo, _ = registered
        _replace(repo, "docs/pre_registration.md", old, new)
        failures = check_freeze(repo)
        assert len(failures) == 1 and failures[0].startswith(region)

    @pytest.mark.parametrize("named", ["§7.2", "§7"])
    def test_an_amendment_after_the_lock_naming_it_passes(
        self, registered: tuple[Path, str], named: str
    ) -> None:
        repo, _ = registered
        _replace(repo, "docs/pre_registration.md", "A required.", "A and B required.")
        _write(
            repo,
            "docs/amendments.md",
            "# Amendments\n" + _amendment("2027-02-01", f"`pre_registration.md` {named}"),
        )
        assert check_freeze(repo) == []

    @pytest.mark.parametrize(
        ("date", "named"),
        [("2027-01-10", "§7.2"), ("2027-02-01", "§7.1"), ("2027-02-01", "§7.21")],
        ids=["on-the-lock-day", "another-subsection", "a-longer-number"],
    )
    def test_an_amendment_that_does_not_cover_it_fails(
        self, registered: tuple[Path, str], date: str, named: str
    ) -> None:
        repo, _ = registered
        _replace(repo, "docs/pre_registration.md", "A required.", "A and B required.")
        _write(repo, "docs/amendments.md", "# Amendments\n" + _amendment(date, named))
        assert len(check_freeze(repo)) == 1

    def test_a_region_not_frozen_may_change(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        _replace(repo, "docs/pre_registration.md", "The headline test.", "The headline test, B.")
        assert check_freeze(repo) == []

    def test_an_unreadable_registration_commit_is_refused(
        self, registered: tuple[Path, str]
    ) -> None:
        repo, r = registered
        _replace(repo, "docs/pre_registration.md", r, "0" * 40)
        with pytest.raises(RuntimeError):
            check_freeze(repo)


class TestTheCalibrationCommit:
    @staticmethod
    def _calibrate(repo: Path, *, extra: str | None = None) -> str:
        _write(repo, REGISTERED_REL, "c_phi: 0.5\n")
        _write(repo, CALIBRATION_RECORD_REL, "verdicts: []\n")
        if extra is not None:
            _write(repo, extra, "changed\n")
        return _commit(repo, "K")

    def test_k_with_its_two_files_passes(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        self._calibrate(repo)
        assert check_freeze(repo) == []

    def test_k_changing_another_file_fails(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        self._calibrate(repo, extra="configs/rotten.txt")
        failures = check_freeze(repo)
        assert any("more than its two files" in f for f in failures)

    def test_study_1_code_moving_between_r_and_k_fails(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        _write(repo, "src/gcpsig/supervised/test_a.py", "X = 2\n")
        _commit(repo, "a code change after R")
        self._calibrate(repo)
        assert any("between R" in f for f in check_freeze(repo))

    def test_study_2_code_moving_between_r_and_k_passes(self, registered: tuple[Path, str]) -> None:
        repo, _ = registered
        _write(repo, "src/gcpsig/study2/sweep.py", "Y = 2\n")
        _commit(repo, "Study 2 work after R")
        self._calibrate(repo)
        assert check_freeze(repo) == []

    def test_registered_yaml_changed_after_k_needs_an_amendment(
        self, registered: tuple[Path, str]
    ) -> None:
        repo, _ = registered
        self._calibrate(repo)
        _write(repo, REGISTERED_REL, "c_phi: 1.0\n")
        assert any(REGISTERED_REL in f for f in check_freeze(repo))
        _write(
            repo,
            "docs/amendments.md",
            "# Amendments\n" + _amendment("2027-03-01", f"`{REGISTERED_REL}`"),
        )
        assert check_freeze(repo) == []


# ------------------------------------------------------------------- the era check's commit chain

_CODE = "src/gcpsig/acquisition/phase1_run.py"


def _chain(tmp_path: Path) -> tuple[Path, str]:
    """A repository at the cleaning's commit C: code, configuration and K's file, no freeze."""
    repo = tmp_path / "chain"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "user.name", "test")
    _write(repo, _CODE, "X = 1\n")
    _write(repo, REGISTERED_REL, "c_phi: 0.5\n")
    _write(repo, "configs/rotten.txt", "list\n")
    return repo, _commit(repo, "C")


#: Each change from C to the run's commit F, and whether the chain accepts C's artefacts at F.
#: Oracle: the owner's decision (``docs/preregistration_design_notes.md`` 2026-12-06, fourth
#: entry, item 2), "accepts an earlier commit whose only difference from the freeze commit F is
#: the freeze file ... strict about everything else", one cell each.
CHAIN_CELLS: dict[str, tuple[dict[str, str | None], bool]] = {
    "the_freeze_added": ({ERA_FREEZE_REL: "{}\n"}, True),
    "the_freeze_and_code": ({ERA_FREEZE_REL: "{}\n", _CODE: "X = 2\n"}, False),
    "the_freeze_and_k_s_file": ({ERA_FREEZE_REL: "{}\n", REGISTERED_REL: "c_phi: 1.0\n"}, False),
    "code_only": ({_CODE: "X = 2\n"}, False),
    "another_config_only": ({"configs/rotten.txt": "another list\n"}, False),
    "the_freeze_at_another_path": ({"configs/era_freeze_v2.json": "{}\n"}, False),
    "the_freeze_at_the_root": ({"era_freeze.json": "{}\n"}, False),
    "another_file_removed": ({"configs/rotten.txt": None}, False),
}


def _f(repo: Path, changes: dict[str, str | None]) -> str:
    for rel, text in changes.items():
        if text is None:
            (repo / rel).unlink()
        else:
            _write(repo, rel, text)
    return _commit(repo, "F")


class TestTheEraCommitChain:
    """:func:`commit_chain_failures` on a scratch repository: C's artefacts read at F."""

    def test_the_same_commit_is_accepted(self, tmp_path: Path) -> None:
        repo, c = _chain(tmp_path)
        assert commit_chain_failures(c, c, repo) == []

    @pytest.mark.parametrize("cell", sorted(CHAIN_CELLS))
    def test_only_the_freeze_may_differ(self, tmp_path: Path, cell: str) -> None:
        repo, c = _chain(tmp_path)
        changes, accepted = CHAIN_CELLS[cell]
        f = _f(repo, changes)
        assert (commit_chain_failures(c, f, repo) == []) is accepted

    def test_the_freeze_changed_again_is_still_the_freeze_alone(self, tmp_path: Path) -> None:
        """Held at C with a freeze, F's freeze is another's: the one path differs, modified."""
        repo, _ = _chain(tmp_path)
        c = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        f = _f(repo, {ERA_FREEZE_REL: '{"cut": 2}\n'})
        assert commit_chain_failures(c, f, repo) == []

    def test_the_trees_are_compared_not_each_commit_between(self, tmp_path: Path) -> None:
        """What C's artefacts are held to is C's tree against F's: a change made and undone
        between them leaves the freeze alone; one left in place does not."""
        repo, c = _chain(tmp_path)
        _f(repo, {_CODE: "X = 2\n"})
        _f(repo, {_CODE: "X = 1\n"})
        f = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        assert commit_chain_failures(c, f, repo) == []
        g = _f(repo, {"configs/rotten.txt": "another list\n"})
        assert commit_chain_failures(c, g, repo)

    def test_the_freeze_removed_is_refused(self, tmp_path: Path) -> None:
        repo, _ = _chain(tmp_path)
        c = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        assert commit_chain_failures(c, _f(repo, {ERA_FREEZE_REL: None}), repo)

    def test_the_freeze_moved_from_another_path_is_refused(self, tmp_path: Path) -> None:
        """Renames are not detected: the move is a path removed and the freeze added."""
        repo, _ = _chain(tmp_path)
        c = _f(repo, {"configs/era_freeze_v2.json": '{"cut": 2}\n'})
        f = _f(repo, {"configs/era_freeze_v2.json": None, ERA_FREEZE_REL: '{"cut": 2}\n'})
        assert commit_chain_failures(c, f, repo)

    def test_no_change_at_all_is_refused(self, tmp_path: Path) -> None:
        """An empty commit between them: another commit, and not by the freeze."""
        repo, c = _chain(tmp_path)
        _git(repo, "commit", "-q", "--allow-empty", "-m", "nothing")
        assert commit_chain_failures(c, _git(repo, "rev-parse", "HEAD"), repo)

    def test_a_later_or_unrelated_commit_is_refused(self, tmp_path: Path) -> None:
        """The decision's "an earlier commit": an artefact made after F, or off F's history, is
        refused even where its commit differs from F by the freeze alone. The first two cells are
        the ones only the ancestry check refuses (a later freeze, modified; C's tree committed
        again, apart): without it the diff alone would accept both."""
        repo, c = _chain(tmp_path)
        f = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        later = _f(repo, {ERA_FREEZE_REL: '{"cut": 2}\n'})
        assert commit_chain_failures(later, f, repo)
        apart = _git(repo, "commit-tree", f"{c}^{{tree}}", "-m", "C's tree, committed apart")
        assert apart != c and commit_chain_failures(apart, f, repo)
        assert commit_chain_failures(c, f, repo) == []  # the mirror: C itself
        assert commit_chain_failures(f, c, repo)
        _git(repo, "checkout", "-q", "-b", "aside", c)
        aside = _f(repo, {"configs/rotten.txt": "another list\n"})
        _git(repo, "checkout", "-q", "-")
        assert commit_chain_failures(aside, f, repo)

    @pytest.mark.parametrize(
        "made",
        [None, 7, "", "abc", "f" * 40, "F" * 40],
        ids=["none", "int", "empty", "short", "unknown", "upper"],
    )
    def test_what_is_not_a_commit_of_the_repository_is_refused(
        self, tmp_path: Path, made: object
    ) -> None:
        repo, _ = _chain(tmp_path)
        f = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        assert commit_chain_failures(made, f, repo)

    def test_a_prefix_of_c_is_refused(self, tmp_path: Path) -> None:
        """The records name full hashes; a prefix git would resolve is not one."""
        repo, c = _chain(tmp_path)
        f = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        assert commit_chain_failures(c, f, repo) == []
        assert commit_chain_failures(c[:12], f, repo)

    def test_the_default_repository_is_read_at_call_time(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The readers pass no repository: the chain reads the module's root as set when called."""
        import gcpsig.audit.post_lock_freeze as plf

        repo, c = _chain(tmp_path)
        f = _f(repo, {ERA_FREEZE_REL: "{}\n"})
        assert commit_chain_failures(c, f)  # this repository holds neither commit
        monkeypatch.setattr(plf, "_REPO_ROOT", repo)
        assert commit_chain_failures(c, f) == []

    def test_the_path_is_the_era_freeze_s(self) -> None:
        from gcpsig.controls.era_freeze import FREEZE_REL

        assert ERA_FREEZE_REL == FREEZE_REL == "configs/era_freeze.json"
