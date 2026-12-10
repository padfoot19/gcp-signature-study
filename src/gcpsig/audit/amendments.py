"""The amendment-cascade gate: does each amendment say what it did to the proposals.

Why this exists
---------------
`docs/amendments.md` is the log of every post-registration protocol change. The binding
proposals (`docs/proposal_v2.tex` for Study 1, `docs/proposal_study2.tex` for Study 2) are
supposed to be kept in step with it. On 2026-08-16 a four-agent review of `proposal_v2.tex`
found 47 distinct defects, almost all of them protocol changes that were logged here and
never propagated — and one that was **logged as propagated and was not**:

    amendments.md (2026-07-08 entry)
      "proposal_v2.tex §8's '>= three of the five Phase 3 tests' is superseded
       (see the S4 erratum)."

The text was in §7.3, not §8; §8 already carried an unrelated note dated the same day; and
the cited erratum said nothing about combination rules. The cascade was recorded as
discharged and was not performed, so the sentence survived another five weeks carrying
three separate errors.

That is the failure mode this gate exists for, and it has two halves:

1. **Silence.** An entry that never mentions the binding proposal leaves a reader unable to
   tell whether the cascade was considered and found unnecessary, or simply forgotten.
2. **A false claim.** An entry that names a section which does not exist is *worse* than
   silence, because it books the work as done.

So the gate asks three questions of each entry, and of every entry two more that §13 and the
Lock-in clause require of the log's format (amendment 2026-10-08, third entry):

- :func:`check_status` — does the entry state the status of analysis at the time?
- :func:`check_post_lock` — once the pre-registration's header records a lock date, does every
  later entry describe what the unamended protocol would have produced?

The cascade questions:

- :func:`check_disclosure` — does the entry's sections-affected field either name a binding
  proposal, or state that there is no cascade?
- :func:`check_section_refs` — do the section numbers it attributes to `proposal_v2.tex`
  actually exist there? (The first version of the 2026-08-16 Tier-0 entry failed this: it
  named §5.1.2/§5.1.3/§5.1.6, which are unnumbered subsubsections.)
- :func:`check_quoted_text` — when an entry quotes the proposal and names the section the
  quote is in, is the quote *actually in that section*?

The third is the one aimed squarely at the 2026-07-08 failure, and it is worth being precise
about why the second is not enough: **§8 exists.** A check that only validates section
numbers would have passed that entry cheerfully. What was wrong was the pairing of a real
section with text that lived somewhere else, and only comparing the quote against the
section's contents detects that.

Deliberate limits
-----------------
This gate checks *disclosure and reference validity*, not *correctness*: it cannot tell
whether the propagation a entry claims was performed well, only that the entry names a real
place. That is the same asymmetry :mod:`gcpsig.audit.commitments` takes — fail on broken
claims, never on honest, annotated absence.

`GRANDFATHERED` pins the entries written before the rule was adopted. They are pinned by
exact heading rather than by a date cutoff on purpose: a cutoff would silently exempt a
future entry that happened to carry an old date, whereas an explicit list only ever shrinks.
Editing a grandfathered entry's heading removes its exemption, which is the desired
behaviour — a rewritten entry is a new claim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from gcpsig.audit._text import field_text, heading_label

_REPO_ROOT: Final = Path(__file__).resolve().parents[3]

AMENDMENTS_PATH: Final = _REPO_ROOT / "docs" / "amendments.md"

#: The documents an amendment may need to cascade into. `pre_registration.md` is *not*
#: here: it is the tightening the amendments are written against, not a downstream target.
BINDING_PROPOSALS: Final[tuple[str, ...]] = ("proposal_v2.tex", "proposal_study2.tex")

PROPOSAL_PATHS: Final[dict[str, Path]] = {
    name: _REPO_ROOT / "docs" / name for name in BINDING_PROPOSALS
}

_ENTRY_HEADING = re.compile(r"(?m)^## (?P<heading>.+?)\s*$")

#: Field-name variants in use. Whitespace is `\s+` because the field name wraps across a
#: newline in at least one entry, which defeated the first version of this parser.
_FIELD_MARKER = re.compile(
    r"\*\*Sections?\s+(?:affected|corrected)[^*]{0,48}?\*\*:?",
    re.IGNORECASE,
)

#: The markers that begin a *different* field, and so terminate this one.
#:
#: Deliberately NOT "any bold marker". Entries put continuation markers inside the
#: sections-affected paragraph — `**Cascade — \`proposal_v2.tex\` §5.1:**` is the house style
#: for the proposal disclosure itself — so a general marker terminator cuts the disclosure it
#: exists to find. Measured: it removed the cascade statement from the 2026-08-24 (second
#: entry) log entry and reported that entry as undisclosed.
#:
#: Only `**Measurements affected:**` is listed, because that is the field whose accepted
#: phrasing ("No measurement cascade") is what one field swallowing the next turns into a
#: false document-cascade disclaimer.
_NEXT_FIELD_MARKER = re.compile(
    r"\*\*Measurements?\s+affected\*\*:?|\*\*Measurements?\s+affected:\*\*"
)

#: "No Study-2 cascade", "no cascade", "no proposal cascade", "No cascade to either proposal".
_NO_CASCADE = re.compile(r"\bno\b(?:\W+\w+){0,4}?\W+cascade", re.IGNORECASE)

#: A section reference such as `§7.3` or `§6.8.7`. Appendix refs (`App. A.1`) are not matched
#: — they are checked by label, not number, and only `proposal_v2.tex` is number-checked.
_SECTION_REF = re.compile(r"§\s?(\d+(?:\.\d+)*)")

#: §13's status field, in either form the log uses ("at time of amendment" / "of revision").
_STATUS_FIELD = re.compile(
    r"\*\*Status\s+of\s+analysis\s+at\s+time\s+of\s+(?:amendment|revision)[^*]{0,40}\*\*",
    re.IGNORECASE,
)

#: The field the Lock-in clause requires of every amendment made after lock-in.
_UNAMENDED_FIELD = re.compile(
    r"\*\*What\s+the\s+unamended\s+protocol\s+would\s+have\s+produced[^*]{0,40}\*\*",
    re.IGNORECASE,
)

#: The pre-registration, whose header records the lock date.
PREREG_PATH: Final = _REPO_ROOT / "docs" / "pre_registration.md"

#: The header's date line once locked; it reads "_to be filled at submission_" until then.
_LOCK_DATE = re.compile(r"(?m)^\*\*Date:\*\*\s*(\d{4}-\d{2}-\d{2})\b")

#: An entry heading's leading date.
_ENTRY_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")

#: The date the document-cascade rule was adopted. Named here rather than left as a literal in
#: `tests/audit/test_amendment_cascade.py`, which is where it lived until 2026-09-08 — and that
#: literal is the *entire* ratchet on :data:`GRANDFATHERED`, which unlike `PINNED`, `PENDING`
#: and `E1_SURFACE_CEILING` has no `_CEILING` constant of its own. So the list's only protection
#: was a date the module owning the list could not see: move one and the other keeps enforcing
#: the old value, in either direction, with nothing failing. `measurement_cascade` already had
#: its own `RULE_ADOPTED` for the same job; this is the third instance of the idiom in the
#: package and the one that was missing. Found by the reuse lens.
RULE_ADOPTED: Final[str] = "2026-08-16"

#: Entries written before the rule was adopted (see :data:`RULE_ADOPTED`). The module docstring
#: says why this is an explicit list rather than a date cutoff. This list only ever shrinks.
# These strings must match the log's headings exactly, so their Unicode (×, ρ, ξ, τ, —)
# is load-bearing and must not be transliterated to ASCII.
GRANDFATHERED: Final[frozenset[str]] = frozenset(
    {
        "2026-06-01 — Network-path correction and outcome restructure (consolidated draft revision)",
        "2026-06-01 — Outcome 12 added (directional shift surviving XOR)",
        "2026-06-15 — §6.9.2 population auxiliary: count (not density), 2015 snapshot (not 2000), UN-adjusted variant",
        "2026-06-15 — §6.4 (Test D): perturbation count corrected 9 → 12 to match the enumerated set",
        "2026-06-23 — Study-2 GDELT threshold grid: uniform 0.2%/≈250-pt → log-spaced 80-pt (measured refinement)",
        "2026-06-24 — §6.8 generator (v): sign-balanced inter-egg correlation, the Outcome-8 positive-detection control",
        "2026-06-24 — §6.7 Phase-5 primary object: cosine-level-1 signature Gram → per-second cross-egg correlation matrix M_b",
        "2026-06-25 — §7.4/§6.7/§6.8(v): Outcome-8 detection characterisation corrected — all three M_b summaries detect (v)",
        "2026-07-07 — §6.8.4 XOR-ablation criterion restated directionally (the enforced form)",
        "2026-07-07 — §7.6 level-share thresholds flagged provisional (c-dependence disclosed)",
        "2026-07-08 — Phase-4 enrichment calibration: §9.3 sup-window rule, §6.6 diurnal-null conditional, §6.8 Phase-4 control arm, constant principles",
        "2026-07-08 — §6.8.6 Phase-6 genuineness gate specified (the Outcome-6/Outcome-7 boundary)",
        "2026-07-08 — §7.1 gap cell closed; §7.2 rewritten as an exhaustive (A × B × C × D) table",  # noqa: RUF001
        "2026-07-08 — §6.9 XOR-preamble corrected; new §6.9.9 mask-family coordinate for Outcome 8",
        "2026-07-08 — §7.4 outcome precedence; §7.4 declared normative over the proposal §8 tree",
        "2026-07-08 — §7.7 attribution rules declared normative; signature table regenerated",
        "2026-07-10 — GCP-scale anchor corrected: per-event Z₀ is not a per-second ρ; the [ξ₀, ρ_w] bracket and event-set-level power (new §6.8.7)",  # noqa: RUF001
        "2026-07-11 — §5.1 construction: τ_s-scale sub-path expected-signature features (route (c) — resolution of the 2026-07-10 §6.8.3/§9.2 calibration failure)",
        "2026-07-14 — §7.6 recalibrated for the §5.1 sub-path construction: the level-1 rule is retired, re-based on the level-2 (correlation) / level-5 (directional) shares",
        '2026-07-19 — §7.4 direction-of-shift disclosure ("B-lite") + the §6.8(v) set-scale verdict-level control recorded (clean O8 window absent)',
        "2026-07-22 — Compute-model philosophy: retire laptop reproducibility, accuracy-first",
        "2026-07-29 — §7.3 gap closed: the replication rule for a *fragile signal* main verdict",
        "2026-07-29 — §6.8.6 control corrected: the concentrated arm cannot be generator (ii)",
        "2026-07-29 — §4.3: the split asymmetry and its era-confound cost, stated",
        "2026-07-29 — §7.8: new A7, concentration across the event set",
        "2026-08-07 — `proposal_study2.tex`: three stale propagations corrected, plus errata (multi-agent document review)",
        "2026-08-07 (second entry) — `proposal_study2.tex`: the XOR channel corrected, and four built-and-calibrated commitments written into the binding text",
        "2026-08-07 (third entry) — `proposal_study2.tex`: the remaining open items closed — four decisions, two propagations, six mathematical corrections",
        "2026-08-07 (fourth entry) — `proposal_study2.tex`: participation-ratio conventions pinned, the overlap question dissolved, and the citation apparatus wired",
        "2026-08-09 — Appendix A: the six family specs brought to the novelty spoke's standard (transcription only)",
    }
)


@dataclass(frozen=True)
class AmendmentEntry:
    """One `## `-headed entry of `docs/amendments.md`."""

    heading: str
    body: str
    line: int

    @property
    def is_grandfathered(self) -> bool:
        """Whether this entry predates the rule and is therefore exempt."""
        return self.heading in GRANDFATHERED

    @property
    def sections_field(self) -> str | None:
        """The sections-affected field's text, or ``None`` if the entry has no such field.

        The field runs from its bold marker to the end of that paragraph **or to the start of
        the measurements-affected field, whichever comes first.** Entries embed it mid-paragraph as often as
        they start one with it, so a blank line alone is not enough of a terminator.

        The second clause is load-bearing. Markdown renders two consecutive ``**Field:**``
        lines as one paragraph, so a blank-line terminator swallows the following field — and
        the following field is usually ``**Measurements affected:**``, whose accepted phrasing
        includes "No measurement cascade". :func:`check_disclosure` then reads the measurement
        gate's blessed phrase as a *document*-cascade disclaimer, which is exactly the mutual
        disarming narrowing that search to this field was meant to stop on 2026-09-08. The
        narrowing held only for the whitespace convention the live log happens to use; one
        missing blank line put it back. Found by the invariant lens the same day.
        """
        return field_text(self.body, _FIELD_MARKER, _NEXT_FIELD_MARKER)


def load_entries(path: Path | None = None) -> list[AmendmentEntry]:
    """Parse `amendments.md` into its entries, in document order."""
    return entries_from_text((path or AMENDMENTS_PATH).read_text(encoding="utf-8"))


def entries_from_text(text: str) -> list[AmendmentEntry]:
    """Parse the text of an amendment log into its entries, in document order.

    :func:`load_entries` reads the file; the post-lock freeze reads a later registration commit's
    log as that commit holds it (``git show``), and parses it here by the same rule.
    """
    matches = list(_ENTRY_HEADING.finditer(text))
    entries: list[AmendmentEntry] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        entries.append(
            AmendmentEntry(
                heading=match.group("heading"),
                body=text[start:end],
                line=text.count("\n", 0, match.start()) + 1,
            )
        )
    return entries


def numbered_sections(tex_path: Path) -> set[str]:
    r"""Every section number LaTeX will actually assign in ``tex_path``.

    Counts ``\\section`` and ``\\subsection`` only. ``\\subsubsection`` is deliberately
    excluded: `proposal_v2.tex` sets an empty number field for it in the preamble
    (``\\titleformat{\\subsubsection}{...}{}{0em}{}``), so those headings are unnumbered and
    a reference like "§5.1.2" points at nothing. Starred sections take no number either.
    """
    numbers: set[str] = set()
    section = subsection = 0
    for raw in tex_path.read_text(encoding="utf-8").splitlines():
        line = raw.lstrip()
        if line.startswith("\\section{"):
            section += 1
            subsection = 0
            numbers.add(str(section))
        elif line.startswith("\\subsection{"):
            subsection += 1
            numbers.add(f"{section}.{subsection}")
    return numbers


def _refs_attributed_to(field: str, proposal: str) -> list[str]:
    """Section numbers in ``field`` that belong to ``proposal``.

    A field may span several documents ("`pre_registration.md` §5.1 … `proposal_v2.tex`
    §2.2"), so each ``§`` reference is attributed to the most recently named document. A
    reference appearing before any document is named is attributed to none — those are
    reported by :func:`check_disclosure` as an entry that named no proposal at all, not
    silently blamed on one.
    """
    markers = [(m.start(), m.group(0)) for m in re.finditer("|".join(BINDING_PROPOSALS), field)]
    markers += [
        (m.start(), "other") for m in re.finditer(r"pre_registration\.md|CLAUDE\.md", field)
    ]
    markers.sort()
    if not markers:
        return []
    refs: list[str] = []
    for match in _SECTION_REF.finditer(field):
        owner = None
        for pos, name in markers:
            if pos < match.start():
                owner = name
            else:
                break
        if owner == proposal:
            refs.append(match.group(1))
    return refs


def check_disclosure(entry: AmendmentEntry) -> str | None:
    """Return a failure reason, or ``None`` if the entry discloses its cascade."""
    field = entry.sections_field
    if field is None:
        return "no 'Sections affected' field"
    if any(name in field for name in BINDING_PROPOSALS):
        return None
    # The no-cascade statement must be IN the field, not anywhere in the entry.
    #
    # This also searched `entry.body` until 2026-09-08, and `_NO_CASCADE` matches "No
    # **measurement** cascade" — the phrase CLAUDE.md and `test_stating_there_are_no_affected_
    # measurements_discharges_the_rule` bless for the *other* half of the cascade. So the two
    # gates disarmed each other: an author correctly declaring no measurement cascade thereby
    # discharged the DOCUMENT cascade rule, and an entry naming neither proposal and saying
    # nothing about either passed. Measured 2026-09-08.
    if _NO_CASCADE.search(field):
        return None
    return (
        "field names no binding proposal and the entry states no no-cascade; "
        "say which proposal changed, or that none did"
    )


def lock_date(prereg: Path | None = None) -> str | None:
    """Return the pre-registration's lock date from its header; ``None`` while it is a draft.

    The header (the text above the first ``---`` rule) carries ``**Date:**``, which reads
    "_to be filled at submission_" until OSF lock-in and the submission date after it. Reading
    the document's own record means the post-lock check switches on at lock with nothing else to
    remember to set.
    """
    header = (prereg or PREREG_PATH).read_text(encoding="utf-8").split("\n---", 1)[0]
    match = _LOCK_DATE.search(header)
    return match.group(1) if match else None


def check_status(entry: AmendmentEntry) -> str | None:
    """Return a failure reason, or ``None`` if the entry states the status of analysis (§13)."""
    if _STATUS_FIELD.search(entry.body):
        return None
    return "no 'Status of analysis at time of amendment' field, which §13 requires"


def check_post_lock(entry: AmendmentEntry, locked: str | None) -> str | None:
    """Return a failure reason, or ``None``: the Lock-in clause's field on a post-lock entry.

    An entry dated strictly after ``locked`` must describe what the unamended protocol would
    have produced. An entry dated on the lock day itself is not held to it, since the
    pre-lock amendments of that day precede the registration.
    """
    if locked is None:
        return None
    match = _ENTRY_DATE.match(entry.heading)
    if match is None or match.group(1) <= locked:
        return None
    if _UNAMENDED_FIELD.search(entry.body):
        return None
    return (
        f"dated after the lock ({locked}) with no 'What the unamended protocol would have "
        "produced' field, which the Lock-in clause requires"
    )


def check_section_refs(entry: AmendmentEntry) -> list[str]:
    """Return failure messages for section numbers that do not exist in the proposal.

    Only `proposal_v2.tex` is number-checked; `proposal_study2.tex` is referenced by label
    (``app:fam-novelty``) rather than by number, so numeric validation would not apply.
    """
    field = entry.sections_field
    if field is None:
        return []
    valid = numbered_sections(PROPOSAL_PATHS["proposal_v2.tex"])
    return [
        f"names proposal_v2.tex §{ref}, which is not a numbered section "
        f"(subsubsections there are unnumbered)"
        for ref in _refs_attributed_to(field, "proposal_v2.tex")
        if ref not in valid
    ]


def _starred_label(line: str) -> str:
    r"""``\section*{Appendix A: Toward a Successor Instrument}`` -> ``Appendix A``.

    Trimmed at the first delimiter so retitling an appendix does not rename its span. It now
    really is *the same rule* :func:`gcpsig.audit.commitments.prereg_section_labels` applies to
    Markdown headings — it calls it. This docstring claimed that from the start while splitting
    only on ``:``, where the sibling split only on a dash; each happened to match the delimiter
    its own document uses and neither implemented the other. Found by the reuse lens 2026-09-08.
    """
    return heading_label(line.partition("{")[2].rstrip().removesuffix("}"))


def section_texts(tex_path: Path) -> dict[str, str]:
    r"""Map each numbered section of ``tex_path`` to the source text it contains.

    A section's span runs to the next ``\\section``/``\\subsection``, so a subsection's text
    belongs to it rather than to its parent — which is the resolution needed here, since the
    2026-07-08 failure was a §7.3-vs-§8 confusion between siblings.

    **A starred section closes a span without opening one.** ``\\section*`` takes no number —
    :func:`numbered_sections` already excludes it for that reason — but this function used the
    same test only to *open*, so the last numbered section ran to end of file. Measured on
    `proposal_v2.tex`: §9's span was 18,199 characters of which 3,830 are §9; the other 79% was
    ``\\section*{Appendix A: Toward a Successor Instrument}`` plus the reference list. A
    quotation living only in Appendix A was therefore unreportable when attributed to §9, and
    when attributed to any *other* section it was reported **with a false location** — "it is in
    §9" — which is the 2026-07-08 failure shape verbatim, a real section number paired with text
    that lives somewhere else. Found by the seams lens, 2026-09-08.
    """
    texts: dict[str, list[str]] = {}
    section = subsection = 0
    current: str | None = None
    for raw in tex_path.read_text(encoding="utf-8").splitlines():
        line = raw.lstrip()
        if line.startswith("\\section{"):
            section += 1
            subsection = 0
            current = str(section)
        elif line.startswith("\\subsection{"):
            subsection += 1
            current = f"{section}.{subsection}"
        elif line.startswith("\\section*{") or line.startswith("\\subsection*{"):
            # Keyed by label, never by number, so it can close a numbered span *and* still be
            # searchable for the "it is in X" hint. A label key can never collide with a
            # `§N.M` attribution — `_QUOTED_CLAIM` requires digits — so this changes which
            # location the diagnostic names and never whether a quote passes.
            current = _starred_label(line)
        if current is not None:
            texts.setdefault(current, []).append(raw)
    return {number: "\n".join(lines) for number, lines in texts.items()}


def normalise(text: str) -> str:
    r"""Reduce prose to a comparable core: no LaTeX, no punctuation, no case, no spacing.

    Quotes in the log are written for humans — ``≥`` for ``at least``, ``--`` for an em dash,
    ``\\emph{}`` dropped — so a literal comparison against the source would be useless. This
    keeps letters and digits only, which is strict enough to localise a quotation and loose
    enough to survive the notation drift between a Markdown log and a LaTeX source.
    """
    without_commands = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    return re.sub(r"[^0-9a-z]+", "", without_commands.lower())


#: `proposal_v2.tex §8's "..."` / `proposal_v2.tex §8 "..."` / `proposal_v2.tex §8**: "..."`
#: — a section paired with a quote.
#:
#: The separator class is deliberately wider than the shape the 2026-07-08 failure happened to
#: take. Written to match only whitespace and ``'s``, the check accepted the *same* wrong
#: attribution written with a colon or wrapped in Markdown bold — so it passed its own power
#: test while a one-character edit defeated it (measured 2026-08-19, while drafting the §5.1
#: sub-path-origin amendment). The class admits no letters and no `.`, and is bounded to 12
#: characters, so a section reference cannot reach a quote that is not directly attributed
#: to it — separated only by punctuation, markup or a line break.
#:
#: The quote itself had an upper bound of 200 characters until 2026-09-08, and it was silent:
#: a 201-character quotation misattributed to the wrong section produced **zero** failures
#: while the same quotation truncated to 200 produced one. The lower bound has a stated
#: rationale (:data:`MIN_QUOTE_CHARS` — shorter than that is too generic to localise); the
#: upper bound had none, and a longer quotation is *more* localisable, not less. It is now
#: bounded by the paragraph instead — a blank line ends the quotation's scope, the same rule
#: :data:`gcpsig.audit.measurement_cascade._BOUNDARY` uses — so an unterminated opening quote
#: cannot swallow the rest of the entry. No live entry in `amendments.md` was over the old cap.
_QUOTED_CLAIM = re.compile(
    r"proposal_v2\.tex[^.\n]{0,40}?§\s?(?P<section>\d+(?:\.\d+)*)"
    r"(?:'s)?[\s:;,*_`\u2014\u2013-]{0,12}[\"“](?P<quote>(?:[^\"”\n]|\n(?!\n)){12,})[\"”]"
)

#: Below this many characters a normalised quote is too generic to localise reliably.
MIN_QUOTE_CHARS: Final[int] = 18


def check_quoted_text(entry: AmendmentEntry) -> list[str]:
    """Return failures where a quote is attributed to a section that does not contain it."""
    texts = section_texts(PROPOSAL_PATHS["proposal_v2.tex"])
    failures: list[str] = []
    for match in _QUOTED_CLAIM.finditer(entry.body):
        section, quote = match.group("section"), match.group("quote")
        needle = normalise(quote)
        if len(needle) < MIN_QUOTE_CHARS:
            continue
        if section not in texts:
            # NOT deferred to check_section_refs — that function reads the sections-affected
            # FIELD only, so a quote attributed in prose to a section that does not exist
            # falls between the two and neither reports it. `_QUOTED_CLAIM` already requires
            # `proposal_v2.tex` within 40 characters, so the attribution is unambiguous here.
            #
            # This `continue` survived until 2026-09-08 and it reopened the exact 2026-07-08
            # failure this module was written for: change one digit of the section number and
            # the entry books its cascade as discharged against a section that is not there.
            failures.append(
                f'attributes the quote "{quote[:60]}" to proposal_v2.tex §{section}, '
                "which is not a numbered section there"
            )
            continue
        if needle in normalise(texts[section]):
            continue
        elsewhere = sorted(n for n, body in texts.items() if needle in normalise(body))
        # `§` prefixes a number, not a label: starred sections are keyed by title, and
        # "§Key References" reads as a section number that does not exist.
        named = ", ".join(f"§{n}" if n[0].isdigit() else n for n in elsewhere)
        found = f"; it is in {named}" if elsewhere else "; not found anywhere"
        failures.append(
            f'attributes the quote "{quote[:60]}" to proposal_v2.tex §{section}, '
            f"but that section does not contain it{found}"
        )
    return failures


def check_all(path: Path | None = None, prereg: Path | None = None) -> list[str]:
    """Every failure across the log, formatted for an assert message.

    The format checks (:func:`check_status`, :func:`check_post_lock`) apply to every entry; the
    cascade checks to every non-grandfathered one.
    """
    failures: list[str] = []
    locked = lock_date(prereg)
    for entry in load_entries(path):
        prefix = f"amendments.md:{entry.line}  {entry.heading[:72]}"
        for format_reason in (check_status(entry), check_post_lock(entry, locked)):
            if format_reason is not None:
                failures.append(f"{prefix}\n    → {format_reason}")
        if entry.is_grandfathered:
            continue
        reason = check_disclosure(entry)
        if reason is not None:
            failures.append(f"{prefix}\n    → {reason}")
        for message in check_section_refs(entry):
            failures.append(f"{prefix}\n    → {message}")
        for message in check_quoted_text(entry):
            failures.append(f"{prefix}\n    → {message}")
    return failures
