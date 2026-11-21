"""Appendix A — the Locked Hyperparameter Table — against the sections it cites.

Appendix A is the table an implementer transcribes: 111 rows on 2026-11-06, each naming the section
that fixes its value. Nothing checked it until 2026-09-08, and it could not even be *classified*
until then — the registry's scope gate ranged over *numbered* headings, so an appendix was
outside the E1 denominator entirely (`gcpsig.audit.commitments._SECTION_HEADING`).

The first row-by-row reconciliation found one defect in 72 rows, and pulling on it found an
amendment cascade that had stopped three sections short: the 2026-09-01 entry made §6.9.9 the
fifth primary test and moved §7.7's Bonferroni divisor to α/5, while §9.4, §10 and this table
went on saying α/4 — §9.4 contradicting §7.7 inside the section that adopts the fallback. See
`docs/amendments.md` 2026-09-08.

**What this file can and cannot do.** It holds the table's *structure*: every row cites a
section, and every cited section exists. That is mechanical and exactly the check
`tests/audit/test_amendment_cascade.py` performs for amendment entries, which Appendix A never
had. Whether a row's *value* matches the prose of its section is not mechanisable — the values
are prose ("linear on φ-weighted signature", "_selected at calibration on the synthetic
main-set replication, see §9.1_") — so that remains a reading, recorded in
`docs/audit_review_2026-09-08.md`. What this file prevents is the cheaper failure: a row citing a
section that was renumbered or removed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import pytest

from gcpsig.audit._text import FENCE

PRE_REGISTRATION: Final = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"

#: A table row: ``| Parameter | Symbol | Value | Section |``.
_ROW: Final = re.compile(r"(?m)^\|(?P<cells>[^\n]*)\|\s*$")

#: A numbered heading, the same shape `gcpsig.audit.commitments` reads.
_HEADING: Final = re.compile(r"(?m)^#{2,4}\s+(\d+(?:\.\d+)*)\.?\s")

#: A section reference inside a table cell.
_SECTION_REF: Final = re.compile(r"§\s?(\d+(?:\.\d+)*)")


def _appendix_rows(text: str) -> list[tuple[str, str, str]]:
    """``(parameter, value, section-cell)`` for every data row of Appendix A."""
    appendix = text[text.index("## Appendix A") :]
    rows: list[tuple[str, str, str]] = []
    for match in _ROW.finditer(appendix):
        cells = [c.strip() for c in match.group("cells").split("|")]
        if len(cells) != 4 or cells[0] in ("Parameter", "") or set(cells[0]) <= set("- :"):
            continue
        rows.append((cells[0], cells[2], cells[3]))
    return rows


def _numbered_sections(text: str) -> set[str]:
    return set(_HEADING.findall(FENCE.sub("", text)))


def test_the_table_is_found_and_is_not_empty() -> None:
    """Power: a parser that matched nothing would make every assertion below vacuous.

    72 rows on 2026-09-08 and 111 on 2026-11-06. Asserted as a floor rather than an equality so
    adding a locked parameter is not a test failure, but losing the table is. The floor stood at 70
    until 2026-11-06, so losing 41 rows would have passed.
    """
    rows = _appendix_rows(PRE_REGISTRATION.read_text(encoding="utf-8"))
    assert len(rows) >= 100, f"only {len(rows)} Appendix A rows parsed — is the table still there?"
    params = [p for p, _, _ in rows]
    assert "Permutation count" in params and "Truncation depths" in params, params[:8]


def test_every_row_cites_at_least_one_section() -> None:
    """A locked value with no provenance cannot be reconciled against anything."""
    text = PRE_REGISTRATION.read_text(encoding="utf-8")
    uncited = [p for p, _, sec in _appendix_rows(text) if not _SECTION_REF.search(sec)]
    assert not uncited, f"Appendix A rows citing no section: {uncited}"


def test_every_cited_section_exists() -> None:
    """The check `test_amendment_cascade.py` runs for amendments, never run for this table.

    A renumbered or deleted section leaves the row pointing at nothing, and the row is what an
    implementer reads.
    """
    text = PRE_REGISTRATION.read_text(encoding="utf-8")
    sections = _numbered_sections(text)
    assert len(sections) > 40  # premise: the heading walk found the document
    dangling = {
        param: sorted(set(_SECTION_REF.findall(sec)) - sections)
        for param, _, sec in _appendix_rows(text)
        if set(_SECTION_REF.findall(sec)) - sections
    }
    assert not dangling, f"Appendix A rows citing sections that do not exist: {dangling}"


@pytest.mark.parametrize("bad", ["§99.9", "§6.9.99"])
def test_a_dangling_citation_would_be_caught(bad: str) -> None:
    """Power: the check must kill a constructed instance of the defect it targets."""
    text = PRE_REGISTRATION.read_text(encoding="utf-8")
    sections = _numbered_sections(text)
    assert set(_SECTION_REF.findall(f"| x | — | v | {bad} |")) - sections


def test_the_bonferroni_divisor_is_stated_conditionally_everywhere() -> None:
    """The 2026-09-08 defect, pinned where it actually lived: in four places at once.

    The divisor is conditional on the base outcome, and a lone `α/4` is the shape that survived
    the 2026-09-01 cascade in §9.4, §10 and Appendix A. Until 2026-11-20 the conditional's other
    arm was `α/5` for a base Outcome 8. Amendment 2026-11-20 (second entry) made §6.9.9 the one
    test engaged for a base Outcome 8, which then needs no correction, so the other arm is now
    stated as Outcome 8's, and `α/5` may survive only in a note citing that amendment.
    """
    text = PRE_REGISTRATION.read_text(encoding="utf-8")
    # Written as escapes because the codepoint is the check: these must be GREEK SMALL LETTER
    # ALPHA (U+03B1), exactly as the protocol writes them, not a Latin "a".
    four, five = "\u03b1/4", "\u03b1/5"
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    lonely = [line[:110] for line in lines if four in line and "Outcome 8" not in line]
    assert not lonely, "divisor stated without its Outcome 8 arm:\n  " + "\n  ".join(lonely)
    stale = [line[:110] for line in lines if five in line and "2026-11-20" not in line]
    assert not stale, "the Outcome 8 divisor stated as current:\n  " + "\n  ".join(stale)
    assert any(four in line for line in lines), "the divisor is stated nowhere: nothing checked"
