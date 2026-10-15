"""The cited-figures gate, run as a test so CI enforces it.

A tally quoted in a paragraph that cites a dated ``docs/*_diagnostics.md`` entry must be in a cited
entry (:mod:`gcpsig.audit.cited_figures`). The incident is the anomaly round's linear lens, part B,
L3 (2026-10-15): a test docstring quoted a permutation null's 13/40 (64/200) beside a citation of
an entry that never mentions the fixture, and a committed harness then read 9/40 (48/200).

The power tests read the real diagnostics files, not fixtures written in the shape the pattern
expects (``docs/testing_instructions.md`` §2.8). This file and the gate's module are the only two
the scan skips, since both quote the incident on purpose.
"""

from __future__ import annotations

from pathlib import Path

from gcpsig.audit import cited_figures as cf

_ROOT = Path(__file__).resolve().parents[2]
_FILE = "``docs/study2_translation_a_diagnostics.md``"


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
# Power: the incident, as it was written
# --------------------------------------------------------------------------------------

#: The serial-dependence test's docstring paragraph at ``1120027``, verbatim but for ``α``, spelled
#: out for the linter.
_INCIDENT = f"""
    (the test's seeds 0-39, and 0-199): it rejects 1/40 (1/200) at alpha = 0.01, a within-stratum
    permutation of the same statistic 13/40 (64/200) ({_FILE}
    2026-10-09, second entry). Under the whole-scale statistic first adopted, the same fixture read
    2/40 against 11/40.
"""


def test_the_incident_is_caught() -> None:
    """The figures with no record are reported against the real entry the paragraph cited.

    13/40 is not among them: the cited day's second entry holds a 13/40 of its own, a power
    count. The gate checks that a tally is in the record, not that it means the same thing there.
    """
    reported = _reported(_INCIDENT)
    assert {"64/200", "1/200"} <= reported
    assert "13/40" not in reported


def test_the_fixed_paragraph_passes() -> None:
    """The same paragraph citing the entry that records the fixture, and the one holding 2/40."""
    fixed = f"""
    (the test's seeds 0-39, and 0-199): it rejects 1/40 (1/200) at alpha = 0.01, a within-stratum
    permutation of the same statistic 9/40 (48/200) ({_FILE}
    2026-10-15). Under the whole-scale statistic first adopted, the same fixture read 2/40
    against 11/40 ({_FILE} 2026-10-09).
    """
    assert _reported(fixed) == set()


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
    """56/200 is in the first 2026-10-09 entry and not the second."""
    second = f"A permutation read 56/200 ({_FILE} 2026-10-09 (second entry))."
    either = f"A permutation read 56/200 ({_FILE} 2026-10-09)."
    assert _reported(second) == {"56/200"}
    assert _reported(either) == set()


def test_a_citation_that_names_no_entry_cannot_vouch_for_a_tally() -> None:
    assert _reported(f"It read 1/40 ({_FILE} 1999-12-31).") == {"1/40"}


def test_a_tally_in_another_paragraph_is_not_tied_to_the_citation() -> None:
    text = f"It read 3/41.\n\nSee {_FILE} 2026-10-09."
    assert list(cf.cited_tallies(text, "x.py")) == []


def test_arithmetic_and_lists_are_not_tallies() -> None:
    """Small denominators, a numerator above its denominator, and slash-separated lists."""
    for text in ("1/3", "3/2", "z·√(2/9)", "1,200 / 48 / 32 / 50", "jobs 989811 / 990058 / 990257"):
        assert list(cf.tallies(text)) == [], text
    assert list(cf.tallies("50/10")) == []
    assert [f for _, f in cf.tallies("13/40 and 64/200")] == ["13/40", "64/200"]


# --------------------------------------------------------------------------------------
# Power: discovery reaches what it claims to scan
# --------------------------------------------------------------------------------------


def test_the_scan_finds_known_cited_tallies_in_each_kind_of_file() -> None:
    """A source docstring, a test docstring and the amendments log, each read where it lives."""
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
        ("tests/study2/gdelt/anomaly/test_enrichment.py", "48/200"),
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
