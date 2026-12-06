"""The cited-figures gate, run as a test so CI enforces it.

A tally quoted in a paragraph that cites a dated ``docs/*_diagnostics.md`` entry must be in a cited
entry (:mod:`gcpsig.audit.cited_figures`). The incident is the anomaly round's linear lens, part B,
L3 (2026-10-15): a test docstring quoted a permutation null's 13/40 (64/200) beside a citation of
an entry that never mentions the fixture, and a committed harness then read 9/40 (48/200).

The power tests read the real diagnostics files, not fixtures written in the shape the pattern
expects (``docs/testing_instructions.md`` §2.8). This file and the gate's module are the only two
the scan skips, since both quote the incident on purpose.

The incident happened in the second study's code and record, and its replay, which reads that
record, moved to a private test file on 2026-12-06 with the scan's test-docstring example (the
repository split, step 1). The rules are tested here on Study 1's ``docs/phase4_diagnostics.md``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gcpsig.audit import cited_figures as cf
from gcpsig.audit.public_absences import ABSENT_IN_PUBLIC_TREE

_ROOT = Path(__file__).resolve().parents[2]
_FILE = "``docs/phase4_diagnostics.md``"


def _reported(text: str) -> set[str]:
    return {item.figure for item in cf.unrecorded(text, "synthetic.py")}


# --------------------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------------------


def test_every_cited_tally_is_in_an_entry_it_cites() -> None:
    """THE GATE."""
    failures = cf.check_all()
    assert not failures, "\n" + "\n".join(failures)


# --------------------------------------------------------------------------------------
# Power: each rule, against its near-miss
# --------------------------------------------------------------------------------------


def test_spacing_and_thousands_commas_are_normalised_on_both_sides() -> None:
    """The record writes ``7 / 200``; a docstring's ``7/200`` is the same tally, ``6/200`` is not."""
    cite = "``docs/phase4_diagnostics.md`` 2026-09-23"
    assert _reported(f"It read 7/200 at 0.01 ({cite}).") == set()
    assert _reported(f"It read 6/200 at 0.01 ({cite}).") == {"6/200"}
    assert list(cf.tallies("8 / 1,200 at 0.01")) == [(0, "8/1200")]


def test_a_qualified_citation_reads_only_its_own_entry() -> None:
    """13/200 is in the first 2026-09-25 entry and not the second (measured 2026-12-06)."""
    second = f"A permutation read 13/200 ({_FILE} 2026-09-25 (second entry))."
    either = f"A permutation read 13/200 ({_FILE} 2026-09-25)."
    assert _reported(second) == {"13/200"}
    assert _reported(either) == set()


def test_a_citation_that_names_no_entry_cannot_vouch_for_a_tally() -> None:
    """13/200 is in the file (its 2026-09-25 entry), so only the date naming no entry reports it.

    A tally absent from the whole file would be reported whether or not the date were read.
    """
    assert _reported(f"It read 13/200 ({_FILE} 1999-12-31).") == {"13/200"}


def test_a_tally_in_another_paragraph_is_not_tied_to_the_citation() -> None:
    text = f"It read 3/41.\n\nSee {_FILE} 2026-09-25."
    assert list(cf.cited_tallies(text, "x.py")) == []


def test_arithmetic_and_lists_are_not_tallies() -> None:
    """Small denominators, a numerator above its denominator, and slash-separated lists."""
    for text in ("1/3", "3/2", "z·√(2/9)", "1,200 / 48 / 32 / 50", "jobs 989811 / 990058 / 990257"):
        assert list(cf.tallies(text)) == [], text
    assert list(cf.tallies("50/10")) == []
    assert [f for _, f in cf.tallies("13/40 and 64/200")] == ["13/40", "64/200"]


# --------------------------------------------------------------------------------------
# The public Study 1 tree: only a listed document may be absent (the owner, 2026-12-06)
#
# `gcpsig.audit.public_absences`. Both tests run the gate's entry point, `check_all`, on a tree
# written here, so they hold in either tree. The run on the simulated public tree itself is one of
# the repository split's own tests, which only the private archive holds.
# --------------------------------------------------------------------------------------

_LISTED = min(ABSENT_IN_PUBLIC_TREE).removeprefix("docs/")


def _tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, log: str) -> Path:
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "amendments.md").write_text(log, encoding="utf-8")
    monkeypatch.setattr(cf, "DOCS_DIR", root / "docs")
    return root


def test_a_tally_beside_an_absent_document_passes_only_if_the_document_is_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a docs directory holding neither document: the listed one excuses, the other does not."""
    root = _tree(
        tmp_path,
        monkeypatch,
        f"It read 13/200 (``docs/{_LISTED}`` 2026-09-21).\n\n"
        "It read 13/200 (``docs/phase4_diagnostics.md`` 2026-09-25).\n",
    )
    failures = cf.check_all(root)
    assert len(failures) == 1 and "phase4_diagnostics.md" in failures[0], failures


def test_a_listed_document_that_is_present_is_read_like_any_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The list excuses an absence, not a tally: a present listed document must hold it."""
    root = _tree(
        tmp_path,
        monkeypatch,
        f"It read 12/200 (``docs/{_LISTED}`` 2026-09-21).\n\n"
        f"It read 13/200 (``docs/{_LISTED}`` 2026-09-21).\n",
    )
    (root / "docs" / _LISTED).write_text("## 2026-09-21 — a measurement\n\nIt read 12/200.\n")
    failures = cf.check_all(root)
    assert len(failures) == 1 and "13/200" in failures[0], failures


# --------------------------------------------------------------------------------------
# Power: discovery reaches what it claims to scan
# --------------------------------------------------------------------------------------


def test_the_scan_finds_known_cited_tallies_in_each_kind_of_study_one_file() -> None:
    """A source docstring, a test docstring and the amendments log, each read where it lives.

    The test-docstring example was a Study 2 test until 2026-12-06; ``test_download.py``'s is the
    one Study 1 test docstring with a cited tally, and the gate exempts it (``NOT_A_TALLY``) only
    after finding it, so finding it is what this asserts.
    """
    found = {
        (item.path, item.figure)
        for path in cf.scanned_files()
        for item in cf.cited_tallies(
            path.read_text(encoding="utf-8", errors="replace"),
            path.relative_to(_ROOT).as_posix(),
        )
    }
    for expected in (
        ("src/gcpsig/supervised/level_locus.py", "200/200"),
        ("tests/acquisition/test_download.py", "313/415"),
        ("docs/amendments.md", "197/200"),
    ):
        assert expected in found, expected


def test_the_scan_skips_only_the_gate_itself() -> None:
    scanned = {p.relative_to(_ROOT).as_posix() for p in cf.scanned_files()}
    assert "src/gcpsig/audit/cited_figures.py" not in scanned
    assert "tests/audit/test_cited_figures.py" not in scanned
    assert "docs/amendments.md" in scanned
    assert {"src", "tests", "scripts"} <= {path.split("/")[0] for path in scanned}


# --------------------------------------------------------------------------------------
# The exceptions stay honest
# --------------------------------------------------------------------------------------


def _live_unrecorded_keys() -> set[str]:
    keys = set()
    for path in cf.scanned_files():
        rel = path.relative_to(_ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        keys |= {item.key for item in cf.unrecorded(text, rel)}
    return keys


def test_every_exception_is_still_live() -> None:
    """A pin or exemption whose figure is gone, or now recorded, must be deleted, not kept."""
    stale = (set(cf.PINNED) | set(cf.NOT_A_TALLY)) - _live_unrecorded_keys()
    assert not stale, sorted(stale)


def test_the_pins_only_shrink_and_each_says_what_is_owed() -> None:
    assert len(cf.PINNED) <= cf.PINNED_CEILING
    assert all(reason.strip() for reason in (*cf.PINNED.values(), *cf.NOT_A_TALLY.values()))
    assert not set(cf.PINNED) & set(cf.NOT_A_TALLY)
