"""The measurement-cascade gate, run as a test so CI enforces it.

`tests/audit/test_amendment_cascade.py` checks that an amendment says what it did to the
binding *documents*. This file checks the other half of the same cascade — what it did to the
*measurements* — which had no gate at all until 2026-08-27, and cost three recorded conclusions
before anyone noticed.

The incident it exists for is the 2026-08-19 §5.1 amendment. It named the Phase-5 route-(c)
measurement and declared it "independent of this entry"; route (c) **is** the construction the
entry amends, so the measurement was downstream of it, not independent. Two further recorded
results ran on the same changed construction and were never mentioned. Nothing was re-run.

That is the same shape as the 2026-07-08 document failure: the work was **booked as
not-needed**, and a claim of discharge is what stops anyone looking again.

The power tests below are the point of this file. Each check is exercised against a
construction of the failure it targets *and* against the near-miss that must not trip it,
because a gate that cannot demonstrate it would catch its own incident is decoration.

See :mod:`gcpsig.audit.measurement_cascade` for what this gate deliberately does not check —
in particular that it cannot tell whether the list of affected measurements is **complete**,
and why both mechanical routes to that were rejected.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gcpsig.audit._text import field_text
from gcpsig.audit.amendments import AmendmentEntry, load_entries
from gcpsig.audit.measurement_cascade import (
    _FIELD_MARKER,
    _NEXT_FIELD_LABEL,
    DISPOSITIONS,
    PINNED,
    PINNED_CEILING,
    RULE_ADOPTED,
    _entries_under_rule,
    check_all,
    check_disclosure,
    check_dispositions,
    check_measurement_refs,
    check_unclassified_citations,
    citations,
    diagnostics_entries,
    measurements_field,
)
from gcpsig.audit.public_absences import ABSENT_IN_PUBLIC_TREE


def _entry(body: str, heading: str = "2099-01-01 — synthetic entry") -> AmendmentEntry:
    return AmendmentEntry(heading=heading, body=body, line=0)


def _field(text: str) -> AmendmentEntry:
    return _entry(f"**Measurements affected:** {text}\n\nBody text.")


# --------------------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------------------


def test_every_amendment_discloses_its_measurement_cascade() -> None:
    """THE GATE: every entry under the rule says what it did to the measurements."""
    failures = check_all()
    assert not failures, "\n" + "\n".join(failures)


# --------------------------------------------------------------------------------------
# Power: the incident, in the shape it actually took
# --------------------------------------------------------------------------------------


def test_catches_an_entry_that_never_mentions_its_measurements() -> None:
    """The plain half of the 2026-08-19 failure: two measurements simply not named."""
    reason = check_disclosure(_entry("**Sections affected:** `proposal_v2.tex` §5.1.\n\nBody."))
    assert reason == "no 'Measurements affected' field"


def test_catches_a_downstream_measurement_cited_only_in_prose() -> None:
    """The sharp half: the Phase-5 citation, written where no reviewer walks.

    This is the check with real teeth. The entry *did* mention the measurement — in a
    subordinate clause, with its disposition ("is independent of this entry") attached as an
    aside. Requiring every dated citation to appear in the field is what converts that from
    prose into an enumerable claim.
    """
    entry = _entry(
        "**Measurements affected:** `docs/phase6_diagnostics.md` 2026-08-19 — basis.\n\n"
        "Surfaced while measuring route (c) (`docs/phase5_diagnostics.md` 2026-08-19); "
        "the Phase-5 question is answered there and is independent of this entry."
    )
    failures = check_unclassified_citations(entry)
    assert len(failures) == 1, failures
    assert "phase5_diagnostics.md 2026-08-19" in failures[0]


def test_a_citation_declared_in_the_field_is_not_reported_again() -> None:
    """The near-miss: the same prose citation, once the field declares it, must pass."""
    entry = _entry(
        "**Measurements affected:** `docs/phase5_diagnostics.md` 2026-08-19 — unmeasured.\n\n"
        "Surfaced while measuring route (c) (`docs/phase5_diagnostics.md` 2026-08-19)."
    )
    assert not check_unclassified_citations(entry)


def test_catches_a_measurement_named_without_a_verdict() -> None:
    """Naming a measurement and saying nothing about it looks like disclosure and is not."""
    failures = check_dispositions(_field("`docs/phase5_diagnostics.md` 2026-08-19."))
    assert len(failures) == 1, failures
    assert "no disposition" in failures[0]


def test_one_verdict_cannot_cover_a_list() -> None:
    """A disposition is scoped to its own citation, not to everything that follows it.

    Without per-citation scoping, "A, B and C — re-run" would discharge all three on one
    word, which is exactly the bulk claim the 2026-08-24 §9 entry had to make honestly and
    the kind a future entry could make dishonestly.
    """
    failures = check_dispositions(
        _field(
            "`docs/phase5_diagnostics.md` 2026-08-19 — re-run. "
            "`docs/phase6_diagnostics.md` 2026-07-29."
        )
    )
    assert len(failures) == 1, failures
    assert "phase6_diagnostics.md 2026-07-29" in failures[0]


@pytest.mark.parametrize("disposition", sorted(DISPOSITIONS))
def test_every_disposition_in_the_vocabulary_discharges_a_citation(disposition: str) -> None:
    """Including ``unmeasured`` — see the module docstring for why that one is load-bearing."""
    assert not check_dispositions(
        _field(f"`docs/phase5_diagnostics.md` 2026-08-19 — {disposition}.")
    )


def test_unmeasured_is_an_accepted_verdict() -> None:
    """Stated separately from the parametrised sweep because it is the design decision.

    A gate accepting only ``re-run`` and ``unaffected`` would push an author toward claiming
    the second when the truth is neither — which is the failure it was built to prevent,
    wearing a green tick. Proposal §7.3 makes "inconclusive" reportable; this is its analogue.
    """
    assert "unmeasured" in DISPOSITIONS
    assert not check_dispositions(
        _field("`docs/phase6_diagnostics.md` 2026-07-29 — **unmeasured**, harness amended.")
    )


# --------------------------------------------------------------------------------------
# Power: references that name a plausible place which does not hold the thing
# --------------------------------------------------------------------------------------


def test_catches_a_date_that_is_not_an_entry_in_that_file() -> None:
    """The 2026-07-08 shape, transposed: a real file, a date it does not carry."""
    failures = check_measurement_refs(_field("`docs/phase5_diagnostics.md` 1999-12-31 — re-run."))
    assert len(failures) == 1, failures
    assert "not a dated entry" in failures[0]


def test_accepts_a_date_that_is_an_entry_in_that_file() -> None:
    assert not check_measurement_refs(_field("`docs/phase5_diagnostics.md` 2026-08-19 — re-run."))


def test_catches_a_diagnostics_file_that_does_not_exist() -> None:
    failures = check_measurement_refs(_field("`docs/phase9_diagnostics.md` 2026-08-19 — re-run."))
    assert len(failures) == 1 and "does not exist" in failures[0]


def test_catches_a_qualifier_that_names_the_wrong_entry_of_a_day() -> None:
    """Three entries share 2026-08-25 in `phase6_diagnostics.md`; the qualifier must resolve.

    Validating the date alone would accept "(fourth entry)" on a day with three, which is a
    reference precise enough to look checked and wrong enough to mislead.
    """
    failures = check_measurement_refs(
        _field("`docs/phase6_diagnostics.md` 2026-08-25 (fourth entry) — re-run.")
    )
    assert len(failures) == 1, failures
    assert "third entry" in failures[0], f"should list the day's real entries: {failures[0]}"


def test_accepts_a_qualifier_that_names_a_real_entry_of_a_day() -> None:
    assert not check_measurement_refs(
        _field("`docs/phase6_diagnostics.md` 2026-08-25 (third entry) — unmeasured.")
    )


def test_stating_there_are_no_affected_measurements_discharges_the_rule() -> None:
    """Honest absence must pass, or the gate manufactures citations."""
    for text in ("None.", "No measurements affected.", "No measurement cascade."):
        assert check_disclosure(_field(text)) is None, text


def test_an_empty_field_does_not_discharge_the_rule() -> None:
    """The near-miss to the line above: a field with neither a citation nor an absence."""
    reason = check_disclosure(_field("Considered."))
    assert reason is not None and "states no absence" in reason


# --------------------------------------------------------------------------------------
# The parsing primitives the checks rest on
# --------------------------------------------------------------------------------------


def test_a_citation_split_across_a_line_break_is_still_found() -> None:
    """These entries wrap at ~95 chars, so this is the common shape, not the exotic one.

    Written to forbid newlines inside a citation, the pattern silently missed the first real
    field written against this gate — the 2026-08-24 §9 entry, whose file reference ends a
    line and whose date begins the next. It reported "names no dated diagnostics entry" about
    a field that named one.
    """
    assert citations("`docs/phase6_diagnostics.md`\n2026-08-24 — basis.") == [
        ("phase6_diagnostics.md", "2026-08-24", None)
    ]


def test_the_pattern_finds_the_real_citations_in_the_live_log() -> None:
    """`docs/testing_instructions.md` §2.8: exercise the pattern on the document it scans.

    Every other test here feeds the pattern a fixture written by the same hand that wrote the
    pattern, in the shape the pattern expects. That is §3's problem in miniature, and it has
    already cost this file once: forbidding newlines inside a citation passed thirty-two tests
    and then missed the first real field written against it, because the log wraps at ~95
    characters and a citation straddles the break.

    The gate above cannot substitute for this. `check_disclosure` accepts a field that names no
    citation *if* it states an absence — and one live field legitimately contains the words "No
    other recorded measurement", so a wholly broken pattern could still leave that entry green.
    This asserts identity and count, which no absence phrase can satisfy.
    """
    # Through `_entries_under_rule`, not a re-typed copy of its predicate. This line was
    # byte-identical to the production selector until 2026-09-08, so it kept passing about an
    # entry the gate had stopped reading — see `test_the_rule_is_actually_checking_entries`.
    found = {
        entry.heading: citations(measurements_field(entry) or "") for entry in _entries_under_rule()
    }

    def one(prefix: str) -> list[tuple[str, str, str | None]]:
        matches = [v for k, v in found.items() if k.startswith(prefix)]
        assert len(matches) == 1, f"{prefix!r} matched {len(matches)} entries"
        return matches[0]

    # Keyed on the full heading, not the date: two entries share 2026-08-24, and keying on
    # the date silently collapsed them into one — the second overwrote the first, and the
    # assertion below then compared the wrong entry's citations. Found by this test failing
    # once the backlog was worked down and the second 2026-08-24 entry came under the rule.
    assert one("2026-08-19") == [
        ("phase6_diagnostics.md", "2026-08-19", None),
        ("phase5_diagnostics.md", "2026-08-19", None),
        ("phase6_diagnostics.md", "2026-07-29", None),
    ], "the incident entry's three measurements must parse out of the log as written"
    assert one("2026-08-24 — ") == [
        ("phase6_diagnostics.md", "2026-08-24", None),
        ("phase6_diagnostics.md", "2026-08-26", None),
    ], (
        "both citations straddle a line break in the log — the shape the newline-forbidding "
        "pattern silently missed; the second arrived when the §7.6 directional cut was "
        "re-measured at production geometry"
    )
    assert one("2026-08-25 — §4.5") == [("phase2_diagnostics.md", "2026-08-24", "second entry")], (
        "a qualified citation must carry its qualifier through the parse"
    )
    # An entry may legitimately cite nothing — it declares an absence instead, which
    # `check_disclosure` enforces. So assert the INVARIANT rather than a snapshot of which
    # entries happen to be citation-free today: pinning the exact list turned every new
    # no-cascade amendment into a test failure, which it did on 2026-09-01 for the §10 entry.
    by_heading = {e.heading: e for e in load_entries()}
    for heading, cites in found.items():
        if not cites:
            assert check_disclosure(by_heading[heading]) is None, (
                f"{heading[:60]} cites no measurement and declares no absence"
            )


def test_a_citation_does_not_reach_across_a_blank_line() -> None:
    """The converse: a blank line ends the paragraph, and with it the citation's scope."""
    assert not citations("`docs/phase6_diagnostics.md`\n\n2026-08-24 — basis.")


def test_a_citation_does_not_reach_into_the_next_sentence() -> None:
    """A date in the following sentence is not this file's date."""
    assert not citations("See `docs/phase6_diagnostics.md`. The run of 2026-08-24 was slow.")


def test_the_date_before_the_file_is_found_too() -> None:
    """Both orders occur in the log; only matching one would make the body check leaky."""
    assert citations("the 2026-08-24 entry of `docs/phase6_diagnostics.md`") == [
        ("phase6_diagnostics.md", "2026-08-24", None)
    ]


def test_the_same_measurement_cited_twice_counts_once() -> None:
    text = (
        "`docs/phase5_diagnostics.md` 2026-08-19 and again `docs/phase5_diagnostics.md` 2026-08-19"
    )
    assert len(citations(text)) == 1


def test_the_field_ends_at_the_paragraph_break() -> None:
    """Or the body check would read the field's own citations back as unclassified prose."""
    field = measurements_field(_entry("**Measurements affected:** None.\n\nLater prose."))
    assert field is not None and "Later prose" not in field


def test_diagnostics_headings_parse_with_and_without_qualifiers() -> None:
    """The premise of the qualifier check: both heading shapes are in use."""
    entries = diagnostics_entries("phase6_diagnostics.md")
    assert ("2026-08-25", None) in entries
    assert ("2026-08-25", "third entry") in entries


def test_a_missing_diagnostics_file_yields_no_entries_rather_than_raising() -> None:
    assert diagnostics_entries("phase9_diagnostics.md") == set()


# --------------------------------------------------------------------------------------
# The public Study 1 tree: only a listed document may be absent (the owner, 2026-12-06)
#
# `gcpsig.audit.public_absences`. Both tests run the gate's entry point, `check_all`, on a log
# and a docs directory written here, so they hold in either tree. The run on the simulated public
# tree itself is one of the repository split's own tests, which only the private archive holds.
# --------------------------------------------------------------------------------------

_LISTED = min(ABSENT_IN_PUBLIC_TREE).removeprefix("docs/")


def _one_entry_log(directory: Path, citation: str) -> Path:
    directory.mkdir(parents=True)
    path = directory / "amendments.md"
    path.write_text(
        "# Amendments\n\n## 2099-01-01 — synthetic entry\n\n"
        f"**Measurements affected:** {citation} — re-run.\n\nBody.\n",
        encoding="utf-8",
    )
    return path


def test_an_absent_document_is_accepted_only_if_it_is_on_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a docs directory holding neither document: the listed one passes, the other fails."""
    import gcpsig.audit.measurement_cascade as module

    docs = tmp_path / "docs"
    docs.mkdir()
    monkeypatch.setattr(module, "DOCS_DIR", docs)
    listed = module.check_all(_one_entry_log(tmp_path / "a", f"`docs/{_LISTED}` 2026-09-21"))
    unlisted = module.check_all(
        _one_entry_log(tmp_path / "b", "`docs/phase6_diagnostics.md` 2026-08-25")
    )
    assert listed == []
    assert len(unlisted) == 1 and "docs/phase6_diagnostics.md" in unlisted[0], unlisted


def test_a_listed_document_that_is_present_is_checked_in_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The list excuses an absence, not a citation: a present listed document's dates are read."""
    import gcpsig.audit.measurement_cascade as module

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / _LISTED).write_text("# Record\n\n## 2026-09-21 — a measurement\n\nbody\n")
    monkeypatch.setattr(module, "DOCS_DIR", docs)
    assert module.check_all(_one_entry_log(tmp_path / "a", f"`docs/{_LISTED}` 2026-09-21")) == []
    wrong = module.check_all(_one_entry_log(tmp_path / "b", f"`docs/{_LISTED}` 1999-12-31"))
    assert len(wrong) == 1 and "1999-12-31" in wrong[0], wrong


# --------------------------------------------------------------------------------------
# The pin list is a backlog, so it needs the same guards the grandfather list has
# --------------------------------------------------------------------------------------


def test_pinned_headings_all_still_exist() -> None:
    """A pin that no longer matches an entry is a stale exemption. The list only shrinks.

    **Vacuous while `PINNED` is empty, which it is, and which is the goal state.** Said out
    loud rather than left for someone to discover: the backlog was worked to zero on
    2026-08-27, so this and the two guards below iterate nothing. They arm the moment a pin
    is added, which is when a stale or debtless one could appear — but until then they are
    decoration, and `docs/testing_instructions.md` §2.1 is clear that a green suite cannot
    tell the difference. `test_the_rule_is_actually_checking_entries` is the one carrying
    real weight here.
    """
    headings = {entry.heading for entry in load_entries()}
    stale = sorted(PINNED.keys() - headings)
    assert not stale, "pinned headings no longer in the log:\n  " + "\n  ".join(stale)


def test_no_entry_is_pinned_from_before_the_rule() -> None:
    """Pins are for entries the rule reaches. One from before it is noise, not an exemption."""
    early = sorted(h for h in PINNED if h[:10] < RULE_ADOPTED)
    assert not early, "pins below the rule date:\n  " + "\n  ".join(early)


def test_every_pin_states_what_is_owed() -> None:
    """A pin without a reason is indistinguishable from an analysed entry, which is the point.

    ``commitment_registry.yaml``'s ``absent`` entries take the same shape: the backlog is
    written down, so nobody has to remember it, and an unanalysed entry cannot read as done.
    """
    for heading, reason in PINNED.items():
        assert "Owed:" in reason or "OWED:" in reason, f"pin states no debt: {heading[:60]}"


def test_the_rule_is_actually_checking_entries() -> None:
    """Guards against the gate passing because every entry in range happens to be pinned.

    `PINNED` was emptied on 2026-08-27, and `measurement_cascade.py` states the invariant that
    matters: "It shrinks; it does not grow." **That is asserted directly, not approximated by
    a count floor.**

    It was a hard-coded `len(live) >= 10` until 2026-09-08, set to the live count on the day
    it was written. The live count then grew to 16, so six entries — every amendment from
    2026-09-01 onward, including three protocol-defect rounds and the interval-coverage entry
    — could have been pinned away with this whole suite green and `check_all()` empty. That is
    precisely the "exemption list rather than a backlog" state the floor existed to prevent,
    and a floor that does not track the thing it guards drifts into permission.

    Note the asymmetry this restores. `GRANDFATHERED` is protected the same way by
    `test_grandfathering_covers_only_pre_rule_entries`, which forbids exempting any entry
    dated on or after the rule. `PINNED`'s own date guard runs the other way — it admits only
    entries *after* the rule — so without this assertion it could absorb every new amendment
    without limit.

    Adding a pin is still allowed; it just cannot be silent. Raising the ceiling below is a
    deliberate edit that shows up in the diff, alongside the note saying what is owed — the
    same discipline `GRANDFATHERED` and `E1_SURFACE_CEILING` already carry.
    """
    # `entries_in_range` is computed here on purpose — it is the *population*, and the
    # production selector has no equivalent, so re-deriving it is what makes the comparison
    # below a check rather than a tautology. `live` is the gate's own answer, for the opposite
    # reason: taking it from a copy of the predicate is what let a one-character mutation of
    # `_entries_under_rule` drop the 2026-08-19 incident entry with all 223 tests green.
    entries_in_range = [e for e in load_entries() if e.heading[:10] >= RULE_ADOPTED]
    live = _entries_under_rule()

    assert len(PINNED) <= PINNED_CEILING, (
        f"{len(PINNED)} entries pinned against a ceiling of {PINNED_CEILING}. The pin list is "
        "a backlog and only ever shrinks; raising the ceiling is a deliberate act that must "
        "carry what is owed."
    )
    # No entry in range escapes the gate by any route other than an accounted-for pin.
    assert len(live) == len(entries_in_range) - len(PINNED)
    assert entries_in_range, "no entries under the rule at all — has RULE_ADOPTED drifted?"
    assert all(measurements_field(entry) is not None for entry in live)


def test_a_repeated_citation_does_not_shift_later_dispositions() -> None:
    """The disposition spans must stay aligned when an entry names one measurement twice.

    `check_dispositions` zipped the DEDUPLICATED citation list against the RAW match offsets
    until 2026-09-08, so one repeat shifted every later citation onto the previous one's span.
    Here phase6 carries no verdict at all and was scored against phase5's `re-run`: the gate
    returned no failures and `check_all` was empty.

    `citations()` documents that a repeat is expected — "an entry may name the same
    measurement twice" — and `test_the_same_measurement_cited_twice_counts_once` pins it, so
    this is supported input, not an exotic one. It is also the module's own headline failure
    mode reached through the checker written to prevent it: "it looks like disclosure and
    discharges nothing".
    """
    field = (
        "`docs/phase5_diagnostics.md` 2026-08-19 — re-run. "
        "Again `docs/phase5_diagnostics.md` 2026-08-19 — re-run. "
        "`docs/phase6_diagnostics.md` 2026-07-29."
    )
    failures = check_dispositions(_field(field))
    assert len(failures) == 1
    assert "phase6_diagnostics.md 2026-07-29" in failures[0]


def test_the_pin_ceiling_is_a_ratchet_not_a_count_floor() -> None:
    """`PINNED` only ever shrinks, and that is asserted rather than approximated.

    The guard was `len(live) >= 10`, hard-coded to the live count on the day it was written.
    The live count grew to 16, so six entries could be pinned away in silence — every
    amendment from 2026-09-01 on. A floor that does not track what it guards becomes
    permission.
    """
    assert PINNED_CEILING == 0
    assert len(PINNED) <= PINNED_CEILING
    # And the guard is stated against the ceiling, not against a literal: a ceiling raised
    # without emptying the list is a deliberate, visible edit.
    entries_in_range = [e for e in load_entries() if e.heading[:10] >= RULE_ADOPTED]
    live = _entries_under_rule()
    assert len(live) == len(entries_in_range) - len(PINNED)


# --------------------------------------------------------------------------------------
# The citation extractor's reach — found 2026-09-08 by the invariants lens (I4, I6)
#
# `citations()` is the SOLE discovery mechanism for all four checks in this module, so a
# citation shape it cannot parse is invisible to `check_disclosure`, `check_measurement_refs`,
# `check_dispositions` AND `check_unclassified_citations` at once — including the last, whose
# entire job is finding citations a field omits. And one parseable sibling immunises the whole
# field, because `check_disclosure` returns on the first non-empty `citations()`. That makes
# the extractor's reach a correctness property of the gate, not a parsing detail.
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("shape", "text"),
    [
        # Each of these silently parsed to ZERO citations until 2026-09-08, because the gap
        # class excluded every `.` as a stand-in for a sentence rule. A section reference, a
        # version string or a decimal p-value between the file and its date was enough.
        (
            "a section reference between file and date",
            "`docs/phase6_diagnostics.md` §5.2 2026-08-25 — re-run.",
        ),
        (
            "a version string between file and date",
            "`docs/phase6_diagnostics.md` v1.2 2026-08-25 — re-run.",
        ),
        (
            "a decimal p-value between file and date",
            "`docs/phase6_diagnostics.md`, the p = 0.05 arm, 2026-08-25 — re-run.",
        ),
        # This one was defeated by the 30-character window on the date-first branch.
        (
            "a long date-first lead-in",
            "the 2026-08-25 window-heterogeneity entry of `docs/phase6_diagnostics.md`",
        ),
    ],
)
def test_a_citation_is_found_whatever_prose_separates_the_file_from_its_date(
    shape: str, text: str
) -> None:
    """The oracle is the field's meaning, not its punctuation: each names one measurement."""
    assert citations(text) == [("phase6_diagnostics.md", "2026-08-25", None)], shape


def test_a_provenance_annotation_does_not_steal_the_file_from_its_own_date() -> None:
    """The regression that the 2026-09-08 widening exposed on the live log, before the rewrite.

    Five live entries open their field with `*(added 2026-08-27, working the backlog.)*` and
    then cite a file with its own, different date. Under the old `file … date | date … file`
    alternation, widening the window let the date-first branch match FIRST — leftmost wins in
    `re` — consuming the file token and reporting the annotation's date instead of the
    citation's. The extractor is file-anchored now, so the annotation is not a citation at all.
    """
    field = "*(added 2026-08-27, working the backlog.)* `docs/phase3_diagnostics.md` 2026-05-13 — unaffected."
    assert citations(field) == [("phase3_diagnostics.md", "2026-05-13", None)]


def test_two_files_sharing_one_date_are_both_cited() -> None:
    """The forward search is deliberately not stopped by an intervening file token."""
    assert citations(
        "`docs/a_diagnostics.md` and `docs/b_diagnostics.md` 2026-08-25 — re-run."
    ) == [
        ("a_diagnostics.md", "2026-08-25", None),
        ("b_diagnostics.md", "2026-08-25", None),
    ]


def test_two_entries_of_one_day_each_need_their_own_verdict() -> None:
    """A measurement's identity is `(file, date, qualifier)`, and the dedup key must match it.

    `phase6_diagnostics.md` holds three measurements dated 2026-08-25 — which is why
    `check_measurement_refs` validates the qualifier at all. `check_dispositions` keyed its
    `seen` set on `(file, date)` until 2026-09-08, so naming the second entry with a verdict
    and the third with none discharged both: the module's own headline failure, "it looks like
    disclosure and discharges nothing", reached through the checker meant to prevent it.
    """
    both_real = _field(
        "`docs/phase6_diagnostics.md` 2026-08-25 (second entry) — re-run. "
        "`docs/phase6_diagnostics.md` 2026-08-25 (third entry)."
    )
    assert check_measurement_refs(both_real) == []  # the premise: both resolve, both are real
    failures = check_dispositions(both_real)
    assert len(failures) == 1 and "third entry" in failures[0], failures


def test_the_near_miss_two_entries_of_one_day_both_with_verdicts_passes() -> None:
    """The other half of the power test: a stricter key must not start reporting real fields."""
    assert (
        check_dispositions(
            _field(
                "`docs/phase6_diagnostics.md` 2026-08-25 (second entry) — re-run. "
                "`docs/phase6_diagnostics.md` 2026-08-25 (third entry) — unmeasured."
            )
        )
        == []
    )


# --------------------------------------------------------------------------------------
# The field's own boundary — found 2026-09-08 by the seams lens (S5)
# --------------------------------------------------------------------------------------


def test_a_following_field_does_not_become_the_measurements_field() -> None:
    """The mirror of the sections-field fix, which this docstring claimed parity with.

    Markdown renders consecutive `**Field:**` lines as one paragraph, so a blank-line
    terminator swallows whatever field comes next — and `_NO_MEASUREMENTS` matches a bare
    `none`. Measured: a construction-changing amendment whose measurements marker is followed
    immediately by `**What does not need re-running:** none of the §9 deliverables touch this
    path` passed BOTH halves of the cascade while naming no measurement at all.
    `**What does not need re-running:**` is a live field shape, used three times in the log.
    """
    body = (
        "\nThe §5.1 sub-path lift is changed so the cumulative sum restarts at the origin.\n\n"
        "**Sections affected:** `proposal_v2.tex` §5.1 — discharged in this commit.\n"
        "**Measurements affected:**\n"
        "**What does not need re-running:** none of the §9 deliverables touch this path.\n\n"
    )
    assert check_disclosure(_entry(body)) is not None


def test_a_bold_sentence_inside_the_field_does_not_end_it() -> None:
    """The near-miss, and why the terminator is a line-initial *label* rather than any bold.

    Measurements fields routinely carry a bold sentence mid-paragraph — the live 2026-08-21
    `chunk_size` entry ends on one — and cutting there would drop real citations.
    """
    field = _field(
        "`docs/phase6_diagnostics.md` 2026-08-25 — re-run.\n"
        "**The §6.8.1 controls are unaffected, and this is verified rather than asserted.** "
        "`docs/phase6_diagnostics.md` 2026-08-22 — unaffected."
    )
    assert len(citations(measurements_field(field) or "")) == 2
    assert check_disclosure(field) is None


def test_the_terminator_changes_nothing_on_the_live_log() -> None:
    """Measured before adoption and pinned after: 0 of the in-range entries move.

    `docs/testing_instructions.md` §2.8 — a pattern that scans a real document is exercised
    against that document, not against a fixture written in the shape it expects.

    The body asserted `check_disclosure(entry) is None` for each entry until 2026-09-08, which
    is a strict subset of what `check_all()` already runs over the same population — so the
    number the name cites was never computed and "pinned after" was unearned. Removing the
    terminator entirely left it green. It now computes the comparison. Found by the vacuity lens.
    """
    import re as _re

    no_terminator = _re.compile(r"(?!x)x")  # matches nothing
    moved = [
        entry.heading
        for entry in _entries_under_rule()
        if field_text(entry.body, _FIELD_MARKER, _NEXT_FIELD_LABEL)
        != field_text(entry.body, _FIELD_MARKER, no_terminator)
    ]
    assert moved == [], moved


def test_a_fenced_heading_is_not_a_diagnostics_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One of this package's three `## `-heading parsers stripped fences; this was not it.

    A heading shown inside a fence is a template or a pasted log line, not an entry —
    `phase3_diagnostics.md` alone carries four fenced blocks and is cited by a live
    measurements field. A phantom entry would let a citation validate against a measurement
    that does not exist, booking the cascade as discharged: the failure this module exists for.
    Latent when found (no live document has one); found by the reuse lens 2026-09-08.
    """
    import gcpsig.audit.measurement_cascade as module

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "fake_diagnostics.md").write_text(
        "# Fake\n\n## 2026-08-19 — a real entry\n\nbody\n\n"
        "The template looks like this:\n\n```\n## 2026-08-20 — <short title>\n```\n"
    )
    monkeypatch.setattr(module, "DOCS_DIR", docs)
    assert module.diagnostics_entries("fake_diagnostics.md") == {("2026-08-19", None)}


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the mutation campaign over `src/gcpsig/audit/`
# --------------------------------------------------------------------------------------


def test_the_backward_search_takes_the_nearest_date_in_the_same_sentence() -> None:
    """`_located_citations`' fallback: the LAST date before the file, in ITS sentence.

    Two mutants survived here because no case had more than one boundary or more than one
    date in the backward window: `opened[-1]` -> `opened[-2]` (the sentence starts one
    boundary too early) and `preceding[-1]` -> `preceding[0]` (the first date rather than the
    nearest). Both misattribute a date-first citation to another measurement's date.
    """
    text = (
        "An earlier run on 2026-05-13 is discussed. "
        "Then 2026-08-22 and later 2026-08-25 both appear, the entry of "
        "`docs/phase6_diagnostics.md` being the relevant one."
    )
    assert citations(text) == [("phase6_diagnostics.md", "2026-08-25", None)]


def test_a_repeated_citation_is_reported_once_not_twice() -> None:
    """The `seen` set in `check_dispositions`: dropping `seen.add` survived the suite.

    `test_the_same_measurement_cited_twice_counts_once` pins the dedup in `citations()`, one
    level below — `check_dispositions` walks the *undeduplicated* located list and dedups in
    its own loop, so nothing covered that.
    """
    field = _field(
        "`docs/phase6_diagnostics.md` 2026-08-25 and again `docs/phase6_diagnostics.md` "
        "2026-08-25, with no verdict anywhere."
    )
    failures = check_dispositions(field)
    assert len(failures) == 1, failures


def test_a_prose_citation_naming_a_different_entry_of_the_same_day_is_reported() -> None:
    """`check_unclassified_citations` keyed on `(file, date)` and dropped the qualifier.

    Round 2 fixed the identical collapse in `check_dispositions`' `seen` set and wrote down why:
    `phase6_diagnostics.md` holds three distinct measurements dated 2026-08-25. The repair
    reached the sibling and not this `declared` set, so naming the SECOND entry in the field
    with a verdict and citing the THIRD in prose discharged both gates — the 2026-08-19 incident
    shape verbatim, reached through the checker written to prevent it. Found by the
    line-by-line lens, 2026-09-08.
    """
    body = (
        "**Measurements affected:** `docs/phase6_diagnostics.md` 2026-08-25 (second entry) "
        "— re-run.\n\nThe construction also disturbs `docs/phase6_diagnostics.md` 2026-08-25 "
        "(third entry), which is discussed only here.\n"
    )
    failures = check_unclassified_citations(_entry(body))
    assert len(failures) == 1 and "third entry" in failures[0], failures


def test_an_unqualified_prose_citation_is_satisfied_by_any_entry_of_that_day() -> None:
    """The near-miss the stricter key must not trip.

    Prose routinely writes "the 2026-08-25 entry" without saying which; demanding the qualifier
    there would fire on every such sentence, which is why the match is exact for a qualified
    citation and file+date for an unqualified one.
    """
    body = (
        "**Measurements affected:** `docs/phase6_diagnostics.md` 2026-08-25 (second entry) "
        "— re-run.\n\nThe construction also disturbs `docs/phase6_diagnostics.md` 2026-08-25, "
        "which is discussed only here.\n"
    )
    assert check_unclassified_citations(_entry(body)) == []
