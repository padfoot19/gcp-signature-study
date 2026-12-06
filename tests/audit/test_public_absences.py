"""The public tree's list of absent documents stays closed (the owner's decision of 2026-12-06).

:data:`gcpsig.audit.public_absences.ABSENT_IN_PUBLIC_TREE` lets the measurement-cascade and
cited-figures gates accept, in the public Study 1 tree, a citation of a listed document they cannot
read. These guards keep the list to what the owner decided: eleven Study 2 records, each cited by
the amendments log where a gate reads it, none read for a Study 1 entry. They run in both trees.
The guards that need the manifest or the documents themselves, and the run of both gates on the
simulated public tree, are in ``tests/audit/test_repo_split_public_tree.py``, which the public
tree does not hold.

The oracle for the real-log tests is the gates' own discovery (``tests/audit/gate_reads.py``) over
the log as written (``docs/testing_instructions.md`` §2.8). The power tests write a small log
whose expected reads are written into the test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gcpsig.audit.amendments import AmendmentEntry, load_entries
from gcpsig.audit.public_absences import ABSENT_IN_PUBLIC_TREE
from tests.audit.gate_reads import is_study_two, log_reads, study_one_reads

# --------------------------------------------------------------------------------------
# The real log
# --------------------------------------------------------------------------------------


def test_every_listed_document_is_read_by_a_gate_from_the_amendments_log() -> None:
    """No dead entry: each listed document is one a gate would fail on in the public tree."""
    read = {r.document for r in log_reads()}
    assert sorted(ABSENT_IN_PUBLIC_TREE - read) == []


def test_no_study_one_entry_has_a_gate_read_a_listed_document() -> None:
    """THE GUARD: a Study 1 citation is never excused, because none reaches a gate.

    Stated over the gates' reads, not over every mention, because only a read can be excused: a
    document named where no gate resolves it is accepted or refused by nothing. The one Study 1
    mention of a listed document is of that kind, and is pinned below.
    """
    listed = [r for r in log_reads() if r.document in ABSENT_IN_PUBLIC_TREE]
    assert listed, "no gate reads a listed document, so this guard checks nothing"
    assert study_one_reads(ABSENT_IN_PUBLIC_TREE) == []


def test_the_study_rule_places_every_entry_a_gate_reads_for_by_the_records_it_reads() -> None:
    """The guard's definition of a Study 1 entry is not vacuous on the real log.

    A rule calling every entry Study 2's would pass the guard above and check nothing. So every
    entry a gate reads for is placed against an independent signal, the records it reads: an
    entry reading a listed (Study 2) record is Study 2's, the guard's own assertion, and one
    reading none of them is Study 1's. Measured 2026-12-06: 163 such entries, 26 and 137.

    A failure of the second half is a Study 2 entry citing only Study 1's records, or a Study 1
    entry the rule misplaces; read it before changing the rule.
    """
    by_entry: dict[str, tuple[AmendmentEntry, set[str]]] = {}
    for read in log_reads():
        assert read.entry is not None, read
        by_entry.setdefault(read.entry.heading, (read.entry, set()))[1].add(read.document)
    study_one = [e for e, docs in by_entry.values() if not docs & ABSENT_IN_PUBLIC_TREE]
    study_two = [e for e, docs in by_entry.values() if docs & ABSENT_IN_PUBLIC_TREE]
    assert study_one and study_two
    assert [e.heading for e in study_one if is_study_two(e)] == []
    assert [e.heading for e in study_two if not is_study_two(e)] == []


def test_the_one_study_one_mention_of_a_listed_document_is_read_by_no_gate() -> None:
    """Measured 2026-12-06: one Study 1 entry names a listed document, and no gate reads it.

    The 2026-07-10 anchor amendment lists ``docs/study2_sweep_diagnostics.md`` among its cascade
    correction pointers, a file it added a dated note to. It is not a dated citation of a
    measurement (the shared parser pairs the name with the 2026-06-01 of the next clause), the
    entry predates the measurement-cascade rule, and no tally sits in its paragraph. In the
    public tree it names a record the public cannot read. Pinned so that a second such mention
    is looked at rather than added.
    """
    mentions = sorted(
        (entry.heading[:40], doc)
        for entry in load_entries()
        if not is_study_two(entry)
        for doc in ABSENT_IN_PUBLIC_TREE
        if doc.removeprefix("docs/") in entry.body
    )
    assert mentions == [
        ("2026-07-10 — GCP-scale anchor corrected:", "docs/study2_sweep_diagnostics.md")
    ]
    assert not [
        r
        for r in log_reads()
        if r.entry is not None
        and r.entry.heading.startswith("2026-07-10 — GCP-scale")
        and r.document in ABSENT_IN_PUBLIC_TREE
    ]


# --------------------------------------------------------------------------------------
# Power: the guard and its definition, on a log written here
# --------------------------------------------------------------------------------------

_LISTED = min(ABSENT_IN_PUBLIC_TREE)


def _log(tmp_path: Path, *entries: str) -> Path:
    path = tmp_path / "amendments.md"
    path.write_text("# Amendments\n\n" + "\n".join(entries), encoding="utf-8")
    return path


_STUDY_ONE_FIELD = (
    "## 2099-01-01 — a Study 1 entry\n\n"
    "**Sections affected:** `pre_registration.md` §6.7. No cascade to `proposal_study2.tex`.\n"
    "**Measurements affected:** `{doc}` 2026-09-21 — unaffected.\n\n"
)
_STUDY_TWO_FIELD = (
    "## 2099-01-02 — a Study 2 entry\n\n"
    "**Sections affected:** `proposal_study2.tex` `sec:x`. `proposal_v2.tex` is not affected.\n"
    "**Measurements affected:** `{doc}` 2026-09-21 — unaffected.\n\n"
)
_STUDY_ONE_TALLY = (
    "## 2026-07-01 — a Study 1 entry before the rule\n\n"
    "**Sections affected:** §6.8 item 3.\n\n"
    "It read 13/200 (`{doc}` 2026-09-21).\n\n"
)


def test_the_guard_finds_a_study_one_citation_through_either_gate(tmp_path: Path) -> None:
    """Each gate's read is found: a measurements field under the rule, and a tally's paragraph."""
    path = _log(
        tmp_path,
        _STUDY_ONE_TALLY.format(doc=_LISTED),
        _STUDY_ONE_FIELD.format(doc=_LISTED),
        _STUDY_TWO_FIELD.format(doc=_LISTED),
    )
    assert study_one_reads(ABSENT_IN_PUBLIC_TREE, path) == [
        ("2026-07-01 — a Study 1 entry before the rule", _LISTED),
        ("2099-01-01 — a Study 1 entry", _LISTED),
    ]
    gates = {(r.gate, r.entry.heading[:10]) for r in log_reads(path) if r.entry is not None}
    assert gates == {
        ("cited_figures", "2026-07-01"),
        ("measurement_cascade", "2099-01-01"),
        ("measurement_cascade", "2099-01-02"),
    }


def test_an_unlisted_document_is_not_the_guards_business(tmp_path: Path) -> None:
    """The near-miss: a Study 1 entry citing a Study 1 record is what the log is for."""
    path = _log(tmp_path, _STUDY_ONE_FIELD.format(doc="docs/phase6_diagnostics.md"))
    assert study_one_reads(ABSENT_IN_PUBLIC_TREE, path) == []


@pytest.mark.parametrize(
    ("field", "study_two"),
    [
        ("`proposal_study2.tex` `sec:x`. `proposal_v2.tex` is not affected.", True),
        (
            "`docs/a_spec.md` §1. `proposal_study2.tex` `app:y`; `pre_registration.md`: no cascade.",
            True,
        ),
        ("`pre_registration.md` §6.7. No cascade to `proposal_study2.tex`.", False),
        ("No cascade to `proposal_study2.tex`; `pre_registration.md` §6.7.", False),
        ("`proposal_study2.tex` `sec:x`; `proposal_v2.tex` §5.1.", False),
        ("`proposal_v2.tex`: none. `proposal_study2.tex` `sec:x`.", False),
        ("§6.8 item 3; Appendix A.", False),
        (None, False),
    ],
    ids=[
        "study-2",
        "study-2-numbering-its-own-spec",
        "study-1",
        "study-1-naming-study-2-first",
        "a-study-1-number",
        "study-1-document-first",
        "no-binding-document",
        "no-field",
    ],
)
def test_the_study_rule_on_each_shape(field: str | None, study_two: bool) -> None:
    """Each branch of :func:`is_study_two`, and the conservative default it falls back on."""
    body = "\nBody.\n" if field is None else f"\n**Sections affected:** {field}\n\nBody.\n"
    entry = AmendmentEntry(heading="2099-01-01 — synthetic", body=body, line=0)
    assert is_study_two(entry) is study_two
    assert is_study_two(None) is False
