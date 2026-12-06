"""Every live bug of the adversarial catalogue anchors exactly once in this tree (2026-12-07).

``scripts/mutation/adversarial_bugs.py`` applies a bug by exact substitution, and refuses one whose
anchor matches other than exactly once as a stale anchor, which runs no suite and so measures
nothing. Two bugs ran that way unnoticed: A04's anchor died at ``7330123`` (2026-08-24) and was
found on 2026-09-24, when a whole ``--run`` stopped there; A10's died at ``46f1be29``
(2026-10-08), when §9.3's block-bootstrap code it targets was removed, and it was retired on
2026-12-07. Nothing checked the catalogue against the tree between runs, and a run is rare.

Oracle: the harness's own rule, read-only (``anchor_failures``, which ``_apply`` refuses by before
writing anything), on the real tree; a retired bug is exempt and is never applied. The Study 2
half of the catalogue is checked by a test of its own, private with it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from scripts.mutation.adversarial_bugs import BUGS, ROUND2, Bug, anchor_failures, run

LIVE = [bug for bug in BUGS + ROUND2 if not bug.retired]


def test_the_catalogue_is_the_one_measured() -> None:
    """The premise, so the next test cannot pass on an emptied catalogue: rounds 1 and 2 hold
    sixteen bugs here, one retired (A10)."""
    assert len(BUGS + ROUND2) == 16
    assert [bug.bug_id for bug in BUGS + ROUND2 if bug.retired] == ["A10"]
    assert len({bug.bug_id for bug in BUGS + ROUND2}) == 16


@pytest.mark.parametrize("bug", LIVE, ids=[bug.bug_id for bug in LIVE])
def test_every_live_bug_anchors_exactly_once(bug: Bug) -> None:
    assert anchor_failures(bug) == []


def _toy(tmp_path: Path, text: str) -> tuple[Path, Bug]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "toy.py").write_text(text, encoding="utf-8")
    edit = ("toy.py", "LIMIT = 3\n", "LIMIT = 4\n")
    return tmp_path, Bug("Z01", "toy.py", "toy", "test", "none", "none", "caught", (edit,))


@pytest.mark.parametrize(
    ("text", "stale"),
    [("LIMIT = 3\n", False), ("LIMIT = 3\nLIMIT = 3\n", True), ("LIMIT = 5\n", True)],
    ids=["once", "twice", "never"],
)
def test_the_rule_is_exactly_once(tmp_path: Path, text: str, stale: bool) -> None:
    """An anchor matching twice is as stale as one matching nowhere: the substitution would edit
    both places, not the one the bug names."""
    root, bug = _toy(tmp_path, text)
    assert bool(anchor_failures(bug, root)) is stale


def test_a_second_edit_anchors_in_the_text_the_first_left(tmp_path: Path) -> None:
    """As ``_apply`` makes them, in order: an anchor only the first edit creates is found."""
    (tmp_path / "toy.py").write_text("A = 1\n", encoding="utf-8")
    bug = Bug(
        "Z02",
        "toy.py",
        "toy",
        "test",
        "none",
        "none",
        "caught",
        (("toy.py", "A = 1\n", "A = 2\n"), ("toy.py", "A = 2\n", "A = 3\n")),
    )
    assert anchor_failures(bug, tmp_path) == []


def test_a_retired_bug_is_reported_retired_and_never_applied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through ``run``, on a toy tree standing for the repository: a retired bug whose anchor would
    apply is not applied, runs no suite, and is recorded retired, apart from a stale anchor
    (``ran`` false, ``retired`` true). Mirror: the same bug live is applied and its suite run."""
    import scripts.mutation.adversarial_bugs as adv

    root, live = _toy(tmp_path / "repo", "LIMIT = 3\n")
    suites: list[str] = []

    def suite(workers: int, timeout: int) -> tuple[int, str]:
        suites.append((root / "toy.py").read_text(encoding="utf-8"))
        return 0, ""

    monkeypatch.setattr(adv, "REPO", root)
    monkeypatch.setattr(adv, "_assert_import_provenance", lambda: None)
    monkeypatch.setattr(adv, "_run_suite", suite)
    retired = replace(live, bug_id="Z03", retired="2026-12-07: a test's")
    out = tmp_path / "adv.json"
    run(workers=0, timeout=60, out_path=out, only=None, catalogue=(retired, live))
    assert suites == ["LIMIT = 4\n"]  # the live bug alone was applied, then restored
    assert (root / "toy.py").read_text(encoding="utf-8") == "LIMIT = 3\n"
    results = json.loads(out.read_text(encoding="utf-8"))["results"]
    assert [(r["bug_id"], r["ran"], r["retired"], r["agreed"]) for r in results] == [
        ("Z03", False, True, None),
        ("Z01", True, False, False),
    ]
