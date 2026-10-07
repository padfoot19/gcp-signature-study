"""The amendment-cascade gate, run as a test so CI enforces it.

Every other gate in this project checks the code. This one checks the *log*: that each
amendment says what it did to the binding proposals, and that what it says is true of a real
place in them.

It exists because of a specific, dated failure. The 2026-07-08 entry recorded a cascade into
`proposal_v2.tex` as discharged, citing §8 — but the text it claimed to supersede was in
§7.3, and the erratum it pointed at said nothing about the matter. The claim survived five
weeks and the sentence it was supposed to fix carried three separate errors the whole time.
An entry that names the wrong place is worse than one that names none, because it stops
anyone looking again.

The power tests below are the point of this file. A gate that cannot demonstrate it would
catch the thing it was written for is decoration, so each check is exercised against a
construction of the failure it targets, and against the near-miss that must *not* trip it.

See :mod:`gcpsig.audit.amendments` for what the gate deliberately does not check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gcpsig.audit.amendments import (
    AMENDMENTS_PATH,
    GRANDFATHERED,
    MIN_QUOTE_CHARS,
    PREREG_PATH,
    PROPOSAL_PATHS,
    RULE_ADOPTED,
    AmendmentEntry,
    _starred_label,
    check_all,
    check_disclosure,
    check_quoted_text,
    check_section_refs,
    load_entries,
    lock_date,
    normalise,
    numbered_sections,
    section_texts,
)


def _longest_quotable_passage(section: str) -> str:
    """The longest quote-free prose run in a real `proposal_v2.tex` section, whitespace-flat.

    Named before the assertion that uses it: the ORACLE is the proposal, so a quote drawn from
    §7.3 is by construction absent from §8 and `check_quoted_text` must say so.
    """
    body = re.sub(
        r"\s+", " ", re.sub(r"%.*", "", section_texts(PROPOSAL_PATHS["proposal_v2.tex"])[section])
    )
    return max((run for run in body.split(". ") if '"' not in run and "\u201d" not in run), key=len)


def _entry(body: str, heading: str = "2099-01-01 — synthetic entry") -> AmendmentEntry:
    return AmendmentEntry(heading=heading, body=body, line=0)


# --------------------------------------------------------------------------------------
# The gate
# --------------------------------------------------------------------------------------


def test_every_amendment_discloses_its_cascade() -> None:
    """THE GATE: every post-rule entry names a binding proposal, or states there is none."""
    failures = check_all()
    assert not failures, "\n" + "\n".join(failures)


def test_the_log_parses_into_entries() -> None:
    """A parser that silently matched nothing would make the gate vacuous."""
    entries = load_entries()
    assert len(entries) > 30
    assert all(entry.heading.strip() for entry in entries)


# --------------------------------------------------------------------------------------
# Power: does the gate actually catch what it was written for?
# --------------------------------------------------------------------------------------


def test_catches_a_quote_attributed_to_the_wrong_section() -> None:
    """The 2026-07-08 failure, in the shape it actually took.

    Note what makes this the hard case: **§8 exists**. Validating section numbers alone
    passes this entry. Only comparing the quote against the section's contents catches it.
    """
    failures = check_quoted_text(
        _entry('proposal_v2.tex §8\'s "This is the reconciliation cell" is superseded.')
    )
    assert failures, "a quote attributed to the wrong section was not caught"
    assert "§7.3" in failures[0], f"should say where the text really is: {failures[0]}"


def test_accepts_a_quote_attributed_to_the_right_section() -> None:
    """The near-miss: the same quote, correctly placed, must not trip the check."""
    assert not check_quoted_text(
        _entry('proposal_v2.tex §7.3\'s "This is the reconciliation cell" is superseded.')
    )


def test_catches_a_section_number_that_does_not_exist() -> None:
    """The error the 2026-08-16 Tier-0 entry made: numbering an unnumbered subsubsection."""
    failures = check_section_refs(
        _entry("**Sections affected:** `proposal_v2.tex` §5.1.2 and §5.1.6.")
    )
    assert len(failures) == 2, f"expected both bad refs, got {failures}"
    assert "5.1.2" in failures[0]


def test_accepts_section_numbers_that_do_exist() -> None:
    assert not check_section_refs(
        _entry("**Sections affected:** `proposal_v2.tex` §5.1, §7.3 and §8.")
    )


def test_catches_silent_non_disclosure() -> None:
    """An entry that changes the protocol and never mentions the proposal at all."""
    reason = check_disclosure(
        _entry("**Sections affected:** `pre_registration.md` §6.1.\n\nBody text.")
    )
    assert reason is not None and "no binding proposal" in reason


def test_catches_a_missing_field_entirely() -> None:
    reason = check_disclosure(_entry("**Summary.** Something changed.\n\nBody text."))
    assert reason == "no 'Sections affected' field"


@pytest.mark.parametrize(
    "field",
    [
        "**Sections affected:** `pre_registration.md` §6.1. No Study-2 cascade.",
        "**Sections affected:** `pre_registration.md` §6.1. No cascade.",
        "**Sections affected:** `proposal_v2.tex` §7.3.",
        "**Sections affected:** `proposal_study2.tex` App. A.1.",
    ],
)
def test_disclosure_is_satisfied_by_either_route(field: str) -> None:
    """Naming a proposal *or* stating no cascade both discharge the rule."""
    assert check_disclosure(_entry(field + "\n\nBody.")) is None


def test_attribution_does_not_blame_the_wrong_document() -> None:
    """A mixed field must not charge `pre_registration.md`'s sections to the proposal.

    Without per-document attribution this field would report §6.8.7 — a real
    pre-registration section, and not a proposal one — as a bad proposal reference.
    """
    entry = _entry(
        "**Sections affected:** `pre_registration.md` §6.8.7 and §7.8; "
        "`proposal_v2.tex` §7.3.\n\nBody."
    )
    assert not check_section_refs(entry)


# --------------------------------------------------------------------------------------
# The grandfather list is an exemption, so it needs its own guards
# --------------------------------------------------------------------------------------


def test_grandfathered_headings_all_still_exist() -> None:
    """The list may only shrink. A heading that no longer matches is a stale exemption."""
    headings = {entry.heading for entry in load_entries()}
    stale = sorted(GRANDFATHERED - headings)
    assert not stale, "grandfathered headings no longer in the log:\n  " + "\n  ".join(stale)


def test_grandfathering_covers_only_pre_rule_entries() -> None:
    """The rule was adopted 2026-08-16; nothing from that date on may be exempt.

    A date cutoff was rejected as the exemption *mechanism* precisely because a future entry
    could carry an old date; this asserts the converse, that the explicit list has not been
    grown to cover new work.
    """
    # `RULE_ADOPTED`, not a literal: this assertion is the ONLY ratchet on GRANDFATHERED —
    # it has no `_CEILING` sibling — and a date the owning module cannot see is a ratchet that
    # silently stops matching the rule it enforces.
    late = sorted(h for h in GRANDFATHERED if h[:10] >= RULE_ADOPTED)
    assert not late, "post-rule entries must not be grandfathered:\n  " + "\n  ".join(late)


def test_the_post_rule_entries_are_actually_being_checked() -> None:
    """Guards against the gate passing because every entry happens to be exempt."""
    checked = [e for e in load_entries() if not e.is_grandfathered]
    assert len(checked) >= 5, f"only {len(checked)} entries under the rule — is it vacuous?"


# --------------------------------------------------------------------------------------
# The parsing primitives the checks rest on
# --------------------------------------------------------------------------------------


def test_subsubsections_are_not_numbered() -> None:
    """The premise of the section-number check: `\\titleformat` blanks their number field."""
    numbers = numbered_sections(PROPOSAL_PATHS["proposal_v2.tex"])
    assert "5.1" in numbers
    assert "5.1.2" not in numbers, "a three-level number implies numbered subsubsections"


def test_section_texts_resolve_siblings_separately() -> None:
    """§7.3 and §8 must be distinct spans, or the wrong-section check cannot fire."""
    texts = section_texts(PROPOSAL_PATHS["proposal_v2.tex"])
    assert "7.3" in texts and "8" in texts
    needle = normalise("This is the reconciliation cell")
    assert needle in normalise(texts["7.3"])
    assert needle not in normalise(texts["8"])


def test_normalise_survives_notation_drift() -> None:
    """The log writes for humans; the source writes LaTeX. Both must reduce to one form."""
    assert normalise("\\emph{three} of the five --- Phase 3 tests") == normalise(
        "three of the five Phase 3 tests"
    )


@pytest.mark.parametrize("separator", ["'s ", ": ", "**: ", " — ", ", ", "\n"])
def test_the_wrong_section_is_caught_through_any_separator(separator: str) -> None:
    """Punctuation between the section reference and the quote must not defeat the check.

    Written to match only whitespace and ``'s``, this check accepted the *same* wrong
    attribution as :func:`test_catches_a_quote_attributed_to_the_wrong_section` as soon as it
    was written with a colon or wrapped in Markdown bold — so it passed its own power test
    while a one-character edit defeated it (found 2026-08-19 while drafting an amendment that
    happened to use the bold-and-colon form).
    """
    failures = check_quoted_text(
        _entry(f'proposal_v2.tex §8{separator}"This is the reconciliation cell" is superseded.')
    )
    assert failures, f"a wrong attribution separated by {separator!r} was not caught"
    assert "§7.3" in failures[0]


@pytest.mark.parametrize("separator", ["'s ", ": ", "**: ", " — "])
def test_the_right_section_still_passes_through_any_separator(separator: str) -> None:
    """The near-miss, in every separator shape the widened class admits."""
    assert not check_quoted_text(
        _entry(f'proposal_v2.tex §7.3{separator}"This is the reconciliation cell" is superseded.')
    )


def test_a_quote_beyond_a_blank_line_is_not_paired_with_the_section() -> None:
    """The widening must not let a section reference capture an unrelated later quote."""
    assert not check_quoted_text(
        _entry('proposal_v2.tex §8.\n\nSeparately, "This is the reconciliation cell" appears.')
    )


def test_a_measurement_no_cascade_does_not_discharge_the_document_rule() -> None:
    """The two cascade gates must not disarm each other.

    `check_disclosure` searched the whole entry body for a no-cascade phrase until
    2026-09-08, and `_NO_CASCADE` matches "No **measurement** cascade" — the exact phrasing
    CLAUDE.md and `test_stating_there_are_no_affected_measurements_discharges_the_rule` bless
    for the *other* half. So an author correctly declaring no measurement cascade thereby
    discharged the document-cascade rule, and an entry naming neither proposal and saying
    nothing whatever about either passed.
    """
    body = (
        "**Sections affected:** `pre_registration.md` §6.1 only.\n\n"
        "**Measurements affected:** No measurement cascade.\n\n"
        "This entry names neither proposal.\n"
    )
    assert check_disclosure(AmendmentEntry("2099-01-01 — synthetic", body, 0)) is not None


def test_both_legitimate_disclosure_routes_still_pass() -> None:
    """The tightening must not close the two routes the rule actually permits."""
    named = "**Sections affected:** `pre_registration.md` §6.1; `proposal_v2.tex` line 12.\n\nx\n"
    stated = (
        "**Sections affected:** `pre_registration.md` §6.1. No cascade to either proposal.\n\nx\n"
    )
    for body in (named, stated):
        assert check_disclosure(AmendmentEntry("2099-01-01 — synthetic", body, 0)) is None


def test_a_quote_attributed_to_a_nonexistent_section_is_reported() -> None:
    """The 2026-07-08 failure survived one digit of change until 2026-09-08.

    `check_section_refs` reads the sections-affected FIELD only; `check_quoted_text` skipped
    unknown sections with `continue  # already reported by check_section_refs` — a deferral to
    a function that never sees the body. So attributing a quote in prose to a section that
    does not exist fell between the two, and the entry booked its cascade as discharged.
    """
    body = (
        "**Sections affected:** `proposal_v2.tex` §7.3.\n\n"
        'prose: proposal_v2.tex §99.9\'s "This is the reconciliation cell" is gone.\n'
    )
    entry = AmendmentEntry("2099-01-01 — synthetic", body, 0)
    assert check_section_refs(entry) == []  # the field is clean; the prose is not
    failures = check_quoted_text(entry)
    assert len(failures) == 1
    assert "§99.9" in failures[0]


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the invariants lens (I2, I7)
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize("separator", ["\n\n", "\n"], ids=["blank-line", "consecutive-lines"])
def test_the_no_cascade_disarming_is_closed_for_both_field_layouts(separator: str) -> None:
    """The round-1 fix held only for the whitespace convention the live log happens to use.

    It narrowed `_NO_CASCADE`'s search from the whole body to `sections_field` — but that
    field was delimited by a *paragraph break*, and Markdown renders two consecutive
    `**Field:**` lines as one paragraph. So with the two fields one line apart, the
    measurement gate's blessed phrase sat back INSIDE the sections field and the two gates
    disarmed each other exactly as before. The field now also terminates at the next
    measurements marker, so the layout cannot decide the verdict.

    The oracle is the rule itself: an entry naming no binding proposal and stating no
    no-cascade must fail, whichever way its author spaced the fields.
    """
    body = (
        "**Sections affected:** `pre_registration.md` §5.1 only."
        + separator
        + "**Measurements affected:** No measurement cascade.\n\n"
        "The sub-path lift now restarts at the window midpoint. Neither proposal is named.\n"
    )
    assert check_disclosure(AmendmentEntry("2099-01-01 — synthetic", body, 0)) is not None


@pytest.mark.parametrize("length", [150, 200, 201, 400], ids=str)
def test_a_misattributed_quote_is_caught_at_any_length(length: int) -> None:
    """The quote class was capped at 200 characters and the wrong side of it was silent.

    A 201-character quotation misattributed to the wrong section produced zero failures while
    the same quotation truncated to 200 produced one. `MIN_QUOTE_CHARS` has a stated rationale
    — below it a normalised quote is too generic to localise — but the upper bound had none in
    the code or the docstring, and a longer quotation is *more* localisable, not less. The
    2026-07-08 failure this check exists for was a full-sentence quotation; a two-sentence one
    escaped.

    The oracle is `proposal_v2.tex` itself: the passage below is genuinely in §7.3, so
    attributing it to §8 is wrong at every length.
    """
    passage = _longest_quotable_passage("7.3")
    assert len(passage) >= 400, "premise: the fixture passage must reach past the old cap"
    body = f'proposal_v2.tex §8\'s "{passage[:length]}" is superseded.'
    failures = check_quoted_text(_entry(body))
    assert len(failures) == 1 and "§7.3" in failures[0], failures


def test_an_unterminated_quote_does_not_swallow_the_next_paragraph() -> None:
    """What replaced the character cap: the quotation is bounded by its paragraph."""
    assert not check_quoted_text(
        _entry('proposal_v2.tex §8\'s "never closed here\n\nA whole new paragraph" and on.')
    )


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the seams lens (S3)
# --------------------------------------------------------------------------------------


def test_a_numbered_section_ends_at_the_first_starred_one() -> None:
    """`\\section*` takes no number, so it closes a span without opening one.

    `numbered_sections` already excludes starred sections for exactly that reason; this
    function used the same test only to OPEN a span, so the last numbered section ran to end
    of file. Measured on the live proposal: §9's span was 18,199 characters of which 3,830 are
    §9 — the other 79% was Appendix A plus the reference list.
    """
    texts = section_texts(PROPOSAL_PATHS["proposal_v2.tex"])
    assert "Toward a Successor Instrument" in PROPOSAL_PATHS["proposal_v2.tex"].read_text()
    assert "Toward a Successor Instrument" not in texts["9"]
    assert len(texts["9"]) < 5000, f"§9 is {len(texts['9'])} chars — it is absorbing an appendix"


def test_appendix_text_is_kept_under_its_label_for_the_location_hint() -> None:
    """Closing the span must not make the appendix invisible to the "it is in X" hint.

    Before the fix, a quotation living only in Appendix A and attributed to another section
    was reported as being "in §9" — a real section number paired with text that is not in it,
    which is the 2026-07-08 failure shape verbatim. Label keys cannot collide with a `§N.M`
    attribution (`_QUOTED_CLAIM` requires digits), so this changes which location the
    diagnostic names and never whether a quote passes.
    """
    texts = section_texts(PROPOSAL_PATHS["proposal_v2.tex"])
    labels = [key for key in texts if not key[0].isdigit()]
    assert "Appendix A" in labels, labels
    body = (
        "\n**Sections affected:** `proposal_v2.tex` §8.\n\n"
        'Cascade: `proposal_v2.tex` §8: "Depth provides graded electromagnetic and cosmic-ray '
        'shielding" is superseded.\n\n**Measurements affected:** none.\n'
    )
    (failure,) = check_quoted_text(AmendmentEntry("2026-09-08 — synthetic", body, 1))
    assert "§9" not in failure, failure  # the false location it used to report
    # The POSITIVE half, and the whole point of keeping label keys. Asserting only the absence
    # of "§9" was satisfied by the span-closing alone — which the sibling test above already
    # forces — so making the hint blind to every label-keyed section left the entire audit
    # suite green. Found by the vacuity lens, 2026-09-08.
    _, separator, location = failure.partition("; it is in ")
    assert separator, f"the hint is gone; the message ends {failure[-30:]!r}"
    # Against the actual label set, not against `not location[0].isdigit()` — which was the
    # second broken repair of this assertion in one day. The message renders a NUMBERED location
    # as `§7.3`, so its first character is `§` and the digit test is True for both cases: the
    # conjunct was decoration, and rendering every location as `§{n}` (reinstating the defect
    # the message builder's own comment describes) left all 249 tests green.
    label_keys = {key for key in texts if not key[0].isdigit()}
    assert location in label_keys, (
        f"the hint must name the starred section it found the quote in; got {location!r}, "
        f"and the label keys are {sorted(label_keys)}"
    )


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the reuse lens (R1, R3, R5)
# --------------------------------------------------------------------------------------


def test_the_two_field_policies_differ_for_a_reason() -> None:
    """`sections_field` and `measurements_field` share a mechanism, not a rule.

    They were byte-identical twelve-line copies differing only in the terminator, and the
    copies drifted twice in one day: round 2 gave the sections one a second terminator, round 3
    gave the measurements one a *broader* terminator separately, and the docstring asserting
    parity was false in one direction and then the other. They now both call `field_text`.

    Collapsing the two policies is what this pins. Each direction is fixed by a live
    constraint, and both are asserted here so a later reader cannot unify them by tidiness.
    """
    from gcpsig.audit._text import field_text
    from gcpsig.audit.amendments import _FIELD_MARKER, _NEXT_FIELD_MARKER
    from gcpsig.audit.measurement_cascade import _FIELD_MARKER as MEASUREMENTS_MARKER
    from gcpsig.audit.measurement_cascade import _NEXT_FIELD_LABEL

    # Direction 1 — the sections policy must stay NARROW. A live entry's disclosure lives in a
    # `**Cascade — proposal_v2.tex §5.1:**` continuation marker inside its own paragraph.
    continuation = next(
        e for e in load_entries() if e.heading.startswith("2026-08-24 (second entry)")
    )
    assert check_disclosure(continuation) is None  # passes today
    broad = field_text(continuation.body, _FIELD_MARKER, _NEXT_FIELD_LABEL) or ""
    assert "proposal_v2.tex" not in broad, (
        "the broad terminator cuts this entry's disclosure, which is why the sections policy "
        "is narrow — see gcpsig.audit._text.field_text"
    )

    # Direction 2 — the measurements policy must stay BROAD. `_NO_MEASUREMENTS` matches a bare
    # `none`, so any adjacent field discharges it under a narrow rule.
    swallowed = (
        "**Measurements affected:**\n"
        "**What does not need re-running:** none of the §9 deliverables touch this path.\n"
    )
    narrow = field_text(swallowed, MEASUREMENTS_MARKER, _NEXT_FIELD_MARKER) or ""
    assert "none" in narrow, "premise: a narrow terminator swallows the following field"
    kept = field_text(swallowed, MEASUREMENTS_MARKER, _NEXT_FIELD_LABEL) or ""
    assert "none" not in kept


def test_one_heading_label_rule_covers_both_documents() -> None:
    """`pre_registration.md` separates a heading's label with a dash; `proposal_v2.tex` a colon.

    Two functions split a heading into its label, a docstring called them "the same rule", and
    each handled only its own document's delimiter. A `## Appendix B: <title>` added to the
    protocol would have been classified under its whole heading — which no `§Appendix B`
    citation can name, reopening one delimiter over the "unreconcilable by construction" state
    round 3 fixed.
    """
    from gcpsig.audit._text import heading_label

    assert heading_label("Appendix A — Locked Hyperparameter Table") == "Appendix A"
    assert heading_label("Appendix B: Locked Table") == "Appendix B"
    assert _starred_label(r"\section*{Appendix A: Toward a Successor Instrument}") == "Appendix A"
    assert _starred_label(r"\section*{Appendix B — Toward X}") == "Appendix B"
    # A hyphen not surrounded by whitespace is part of the label, not a delimiter.
    assert heading_label("Lock-in clause") == "Lock-in clause"


def test_the_grandfathering_ratchet_reads_the_owning_module_s_date() -> None:
    """GRANDFATHERED has no `_CEILING`, so this date literal is its whole protection."""
    assert RULE_ADOPTED == "2026-08-16"
    assert all(h[:10] < RULE_ADOPTED for h in GRANDFATHERED)


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the mutation campaign over `src/gcpsig/audit/`
# --------------------------------------------------------------------------------------


def test_the_minimum_quote_length_is_checked_at_its_boundary() -> None:
    """`MIN_QUOTE_CHARS` is a threshold and nothing sat on it, so +-1 and `<`/`<=` survived.

    The constant has a stated rationale — below it a normalised quote is too generic to
    localise — so the boundary is where the rule actually lives.
    """
    passage = _longest_quotable_passage("7.3")

    def failures_for(normalised_length: int) -> int:
        # Grow the raw quote until its NORMALISED length hits the target; normalise() strips
        # punctuation and spacing, so the two lengths differ.
        for raw in range(normalised_length, len(passage)):
            if len(normalise(passage[:raw])) >= normalised_length:
                quote = passage[:raw]
                break
        else:
            raise AssertionError("fixture passage too short")
        body = f'proposal_v2.tex §8\'s "{quote}" is superseded.'
        return len(check_quoted_text(_entry(body)))

    assert failures_for(MIN_QUOTE_CHARS - 1) == 0, "below the floor, nothing is localised"
    assert failures_for(MIN_QUOTE_CHARS) == 1, "at the floor, the quote is checked"


def test_an_entry_s_line_number_points_at_its_own_heading() -> None:
    """`AmendmentEntry.line` is what an operator follows to the entry; five mutants survived.

    It is only ever rendered into a failure prefix, so nothing read it back. A wrong line is a
    diagnostic that sends the reader to the wrong entry of a 3,500-line log.
    """
    lines = AMENDMENTS_PATH.read_text(encoding="utf-8").splitlines()
    for entry in load_entries():
        assert lines[entry.line - 1] == f"## {entry.heading}", (
            f"{entry.heading[:50]!r} is recorded at line {entry.line}, which holds "
            f"{lines[entry.line - 1][:60]!r}"
        )


# --------------------------------------------------------------------------------------
# §13's format, and the Lock-in clause's post-lock field (amendment 2026-10-08, third entry)
# --------------------------------------------------------------------------------------

_DISCLOSED = (
    "**Sections affected:** `pre_registration.md` §6.1. No cascade into either proposal.\n\n"
)
_STATUS = "**Status of analysis at time of amendment:** none on the real archive.\n\n"
_UNAMENDED = "**What the unamended protocol would have produced:** the same verdict.\n\n"
_DRAFT_HEADER = "# Pre-Registration\n\n**Date:** _to be filled at submission_\n\n---\n\nBody.\n"


def _log(tmp_path: Path, *entries: tuple[str, str]) -> Path:
    """Write an amendment log of ``(heading, body)`` entries and return its path."""
    path = tmp_path / "amendments.md"
    path.write_text("".join(f"## {h}\n\n{b}" for h, b in entries), encoding="utf-8")
    return path


def _prereg(tmp_path: Path, header: str) -> Path:
    path = tmp_path / "pre_registration.md"
    path.write_text(header, encoding="utf-8")
    return path


def test_an_entry_without_a_status_of_analysis_is_caught(tmp_path: Path) -> None:
    """§13 requires the status of analysis; four 2026-08 entries lacked it and nothing checked."""
    prereg = _prereg(tmp_path, _DRAFT_HEADER)
    missing = check_all(_log(tmp_path, ("2099-01-01 — x", _DISCLOSED + "Body.\n")), prereg)
    assert len(missing) == 1 and "Status of analysis" in missing[0]
    for form in ("amendment", "revision"):
        body = _DISCLOSED + f"**Status of analysis at time of {form}:** none.\n\nBody.\n"
        assert check_all(_log(tmp_path, ("2099-01-01 — x", body)), prereg) == []


def test_a_grandfathered_entry_is_still_held_to_the_status_field(tmp_path: Path) -> None:
    """The grandfathering is the cascade rule's, not §13's: the format check reads every entry."""
    heading = sorted(GRANDFATHERED)[0]
    failures = check_all(_log(tmp_path, (heading, _DISCLOSED)), _prereg(tmp_path, _DRAFT_HEADER))
    assert len(failures) == 1 and "Status of analysis" in failures[0]


def test_a_post_lock_entry_must_say_what_the_unamended_protocol_would_have_produced(
    tmp_path: Path,
) -> None:
    """The Lock-in clause's field, required of entries dated after the header's lock date."""
    locked = _prereg(tmp_path, "**Date:** 2099-06-01\n\n---\n")
    after = _log(tmp_path, ("2099-06-02 — x", _DISCLOSED + _STATUS))
    failures = check_all(after, locked)
    assert len(failures) == 1 and "unamended protocol" in failures[0]
    assert (
        check_all(_log(tmp_path, ("2099-06-02 — x", _DISCLOSED + _STATUS + _UNAMENDED)), locked)
        == []
    )
    # The lock day's own entries precede the registration, and a draft header switches it off.
    assert check_all(_log(tmp_path, ("2099-06-01 — x", _DISCLOSED + _STATUS)), locked) == []
    assert check_all(after, _prereg(tmp_path, _DRAFT_HEADER)) == []


def test_the_real_header_reads_as_a_draft_and_switches_on_when_dated() -> None:
    """Read against the real pre-registration, not a fixture in the pattern's own shape (§2.8).

    The header is a draft today. Filling its date line the way lock-in will must make the
    post-lock check live, or the check would stay off for the whole post-lock period.
    """
    assert lock_date() is None
    text = PREREG_PATH.read_text(encoding="utf-8")
    assert "**Date:** _to be filled at submission_" in text
    dated = text.replace("**Date:** _to be filled at submission_", "**Date:** 2099-06-01", 1)
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pre_registration.md"
        path.write_text(dated, encoding="utf-8")
        assert lock_date(path) == "2099-06-01"
