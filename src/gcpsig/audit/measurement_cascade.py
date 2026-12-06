"""The measurement-cascade gate: does each amendment say what it did to the *measurements*.

Why this exists
---------------
:mod:`gcpsig.audit.amendments` checks one half of an amendment's cascade — whether the
binding *documents* were brought into step. This module checks the other half, which had no
gate at all and cost three recorded conclusions before it was noticed.

An amendment that changes a **construction** invalidates more than prose. Every measurement
already recorded in a dated ``docs/*_diagnostics.md`` entry was produced by a harness running
the *old* construction, and stays on the page reading as current. Nothing in the log, in CI,
or in the review process asked what happened to those numbers.

The incident, dated
-------------------
The 2026-08-19 amendment changed the §5.1 sub-path lift so the cumulative sum restarts at the
origin. At least three recorded measurements were produced by that construction:

1. ``docs/phase5_diagnostics.md`` 2026-08-19 — "is route (c) a better Phase-5 primary than
   M_b? No." The amendment **named this measurement** and said "the Phase-5 question is
   answered 'no' there and **is independent of this entry**". That is false: the route-(c)
   arm *is* the amended construction, and the harness froze a pre-amendment copy of it. The
   supportable claim is the narrower "pre-amendment route (c) is not better".
2. ``docs/phase6_diagnostics.md`` 2026-07-29 — the window-heterogeneity sweep's "every MMD²
   came out positive". Re-run 2026-08-25 it no longer reproduces (two negatives at f = 0.125).
3. The lag-1/lag-2/lag-3 table inside the amendment entry itself, whose harness draws its null
   from a generator that does not match its alternative.

None of the three was re-run when the amendment landed. The first is the sharpest case,
because it has the same shape as the 2026-07-08 failure that motivated the document gate: the
work was **booked as not-needed**, and a claim of discharge is what stops anyone looking again.

What the gate asks
------------------
Of every entry under the rule:

- :func:`check_disclosure` — is there a ``**Measurements affected:**`` field, naming dated
  diagnostics entries or stating there are none?
- :func:`check_measurement_refs` — does each ``docs/<x>_diagnostics.md`` named exist, and does
  each date it is paired with resolve to a real ``## <date>`` entry in that file? In the public
  Study 1 tree, a document on :data:`gcpsig.audit.public_absences.ABSENT_IN_PUBLIC_TREE` that is
  absent is accepted unread (the owner's decision of 2026-12-06); one that is present is read.
- :func:`check_dispositions` — does each named measurement carry a verdict from
  :data:`DISPOSITIONS`? Naming a measurement without saying what happened to it is the failure
  in its politest form: it looks like disclosure and discharges nothing.
- :func:`check_unclassified_citations` — does every *dated* diagnostics citation anywhere in
  the entry appear in the field? An entry cites a measurement in one of two roles — the
  **basis** it rests on, or a **downstream** result it disturbs — and the 2026-08-19 failure
  was a downstream citation written in prose, in the basis's position. Both roles are declared
  in the field, so neither can be left implicit.

``unmeasured`` is a first-class passing disposition, on purpose
---------------------------------------------------------------
The honest status of a conclusion whose harness was amended underneath it is neither "still
true" nor "refuted" — it is **unmeasured**. A gate that accepted only ``re-run`` and
``unaffected`` would manufacture pressure to claim the second when the truth is the fourth,
which is the failure it was built to prevent, wearing a green tick. This follows proposal
§7.3, where "inconclusive" is a reportable outcome, and :mod:`gcpsig.audit.commitments`, which
fails on false claims and never on honest, annotated absence.

Deliberate limits — read these before trusting a pass
-----------------------------------------------------
**The gate cannot tell whether the list is complete.** Finding every measurement a
construction feeds *is* the analysis. Two mechanical discovery routes were considered and
rejected, both for cause:

- *Import closure from the changed symbol.* It would have **missed the sharpest case**: the
  Phase-5 harness does not import ``subpath_expected_signature``; it carries its own inlined
  copy. A discovery step that fails on the incident that motivated it is decoration.
- *Git-history staleness* (did the harness change after the measurement's date?). It fires on
  every typo fix, and nothing mechanical separates a semantic change from a cosmetic one.

So this gate makes the claim **enumerable and re-checkable**; it does not make it true. It
would not have caught the 2026-08-19 error — that entry would have written ``unaffected`` and
been wrong — but the claim would have been in a field a reviewer walks, rather than in a
subordinate clause. That is the same bargain the document gate takes.

**The pin list is the backlog, not an exemption.** ``PINNED`` names entries under the rule's
date whose cascade nobody has analysed yet. Each carries its reason. It shrinks; it does not
grow, and :func:`~tests.audit.test_measurement_cascade` asserts both.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from gcpsig.audit._text import FENCE, field_text
from gcpsig.audit.amendments import AmendmentEntry, load_entries
from gcpsig.audit.public_absences import excused_absence

_REPO_ROOT: Final = Path(__file__).resolve().parents[3]

DOCS_DIR: Final = _REPO_ROOT / "docs"

#: The rule binds entries from this date on. It is the date of the §5.1 amendment that
#: created the pattern, not the date the gate was written: the entries between are exactly
#: the ones with a live cascade, and dating the rule to the fix would have exempted them.
RULE_ADOPTED: Final[str] = "2026-08-19"

#: What may have happened to a measurement the amendment disturbs. ``unmeasured`` passes —
#: see the module docstring for why that is the load-bearing choice here.
DISPOSITIONS: Final[dict[str, str]] = {
    "re-run": "re-run under the amended construction; the new result is recorded",
    "re-measured": "re-run under the amended construction; the new result is recorded",
    "unaffected": "does not use the changed construction — state the mechanism",
    "superseded": "replaced by a later measurement; no re-run needed",
    "unmeasured": "harness amended underneath it; neither still-true nor refuted",
    "basis": "upstream — this measurement is the evidence for the amendment",
}

_FIELD_MARKER = re.compile(r"\*\*Measurements?\s+affected\*\*:?|\*\*Measurements?\s+affected:\*\*")

#: "None.", "no measurements affected", "no measurement cascade", "None recorded".
#: A line-initial bold label — ``**Words:**`` or ``**Words**:`` — begins a *different* field
#: and so terminates this one. Line-initial and bounded to 60 characters on purpose: a bold
#: sentence inside the field's own prose is not a field label, and cutting there would drop
#: real citations. See :func:`measurements_field` for the measurement that fixed the shape.
_NEXT_FIELD_LABEL = re.compile(r"(?m)^\*\*[^*\n]{1,60}?\*\*:|^\*\*[^*\n]{1,60}?:\*\*")

_NO_MEASUREMENTS = re.compile(
    r"\bnone\b|\bno\b(?:\W+\w+){0,3}?\W+measurements?\b|\bno\b(?:\W+\w+){0,3}?\W+cascade\b",
    re.IGNORECASE,
)

#: A dated diagnostics citation is found by anchoring on the **file**, not by a regex
#: alternation over ``file … date`` and ``date … file``.
#:
#: The alternation was the original design and it had two defects, both found 2026-09-08 by
#: the invariants lens and its own repair:
#:
#: 1. **The gap class excluded every ``.``**, standing in for a sentence rule without being
#:    one. A ``§5.2``, a ``v1.2`` or a ``p = 0.05`` between file and date made the citation
#:    unparseable — and an unparseable citation is invisible to **all four** checks at once,
#:    including :func:`check_unclassified_citations`, whose entire job is finding citations the
#:    field omits. One parseable sibling immunises the whole field, because
#:    :func:`check_disclosure` returns on the first non-empty :func:`citations`.
#: 2. **The date-first alternative could steal a file from its own date.** Widening the window
#:    to admit (1) exposed it immediately on the live log: a field opening
#:    ``*(added 2026-08-27, working the measurement-cascade backlog.)*
#:    `docs/phase3_diagnostics.md` 2026-05-13`` paired the *provenance annotation* 2026-08-27
#:    with the file, and — because ``re`` takes the leftmost match — consumed the file token, so
#:    the real citation 2026-05-13 was lost. Five live entries reported a phantom 2026-08-27.
#:
#: So the character window is gone and the structure does the work. For each file token, the
#: date is the **first date after it in the same sentence**; failing that, the **last date
#: before it in the same sentence**. The forward pass is deliberately not stopped by an
#: intervening file token, so ``\`a.md\` and \`b.md\` 2026-08-25`` cites both. A sentence is
#: ended by a period followed by whitespace, or by a blank line — a date in the next sentence
#: is not this file's date, and a blank line ends the paragraph and with it the citation's
#: scope. Where a field is written loosely enough for this to mis-pair, the failure is a
#: spurious demand for a verdict: loud and checkable, not a silent skip.
_FILE_TOKEN = re.compile(r"(?P<file>\w+_diagnostics)\.md")

#: A date, with the optional ``(… entry)`` qualifier that pins *which* entry of a day is meant,
#: so a reference to the third entry of a date is validated against that entry and not merely
#: against the date.
_DATED = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2})(?:\s*\((?P<q>[a-z]+ entry)\))?")

#: A sentence or paragraph boundary. ``\.\s`` and not ``\.`` — that difference is the whole of
#: defect (1) above.
_BOUNDARY = re.compile(r"\.\s|\n\s*\n")


_DIAGNOSTICS_HEADING = re.compile(r"(?m)^## (?P<date>\d{4}-\d{2}-\d{2})(?:\s*\((?P<q>[^)]+)\))?")

#: Entries at or after :data:`RULE_ADOPTED` whose measurement cascade has not been analysed.
#: This is the backlog. Every line states what is owed, so an unanalysed entry cannot pass as
#: an analysed one. The list only ever shrinks.
PINNED: Final[dict[str, str]] = {}

#: Ratchet on :data:`PINNED`. It only ever decreases, the way ``GRANDFATHERED`` and
#: ``E1_SURFACE_CEILING`` do.
#:
#: `PINNED` was worked to zero on 2026-08-27 and the invariant above — "It shrinks; it does
#: not grow" — had no assertion behind it until 2026-09-08. What stood in its place was a
#: hard-coded `len(live) >= 10` in the test, set to the live count on the day it was written;
#: the live count then grew to 16, leaving six entries that could be pinned away in silence.
#: A floor that does not track the thing it guards turns into permission.
PINNED_CEILING: Final[int] = 0


def _entries_under_rule(path: Path | None = None) -> list[AmendmentEntry]:
    """Entries dated at or after :data:`RULE_ADOPTED` and not pinned."""
    return [
        entry
        for entry in load_entries(path)
        if entry.heading[:10] >= RULE_ADOPTED and entry.heading not in PINNED
    ]


def measurements_field(entry: AmendmentEntry) -> str | None:
    """Return the measurements-affected field's text, or ``None`` if the entry has none.

    The field runs from its bold marker to the end of that paragraph **or to the start of the
    next field, whichever comes first**. The *mechanism* is shared with
    :attr:`~gcpsig.audit.amendments.AmendmentEntry.sections_field` — both call
    :func:`~gcpsig.audit.amendments.field_text` — but the **terminator policy is deliberately
    broader here**, and that difference is argued in `field_text`'s own docstring. This
    docstring claimed outright parity until 2026-09-08, which was false in one direction
    between rounds 2 and 3 and in the other direction after.

    That parity claim was in this docstring and false between 2026-09-08's two rounds:
    `sections_field` gained a second terminator and this did not. Markdown renders consecutive
    ``**Field:**`` lines as one paragraph, so a blank-line terminator swallows whatever field
    comes next — and :data:`_NO_MEASUREMENTS` matches a bare ``none``. Measured: an entry whose
    measurements marker is followed immediately by ``**What does not need re-running:** none of
    the §9 deliverables touch this path`` (a field shape the live log uses three times) passed
    *both* halves of the cascade while naming no measurement at all. Found by the seams lens.

    The terminator is a **line-initial bold label**, not any bold marker, and the distinction is
    the same one :data:`~gcpsig.audit.amendments._NEXT_FIELD_MARKER` draws for the opposite
    reason: measurements fields routinely carry a bold *sentence* mid-paragraph (the 2026-08-21
    `chunk_size` entry ends on one), and cutting there would drop real citations. Measured
    against the live log before adoption: **0 of 16 in-range entries change**, in field text or
    in extracted citations.
    """
    return field_text(entry.body, _FIELD_MARKER, _NEXT_FIELD_LABEL)


def _located_citations(text: str) -> list[tuple[int, tuple[str, str, str | None]]]:
    """Every citation with the offset of its **file token**, in document order, undeduplicated.

    The offset anchors :func:`check_dispositions`' spans; the file token is the anchor for
    both citation shapes, so there is no longer an alternation whose branch decides where a
    citation "starts". See :data:`_FILE_TOKEN` for why the search is file-anchored.
    """
    located: list[tuple[int, tuple[str, str, str | None]]] = []
    for token in _FILE_TOKEN.finditer(text):
        after = text[token.end() :]
        stop = _BOUNDARY.search(after)
        dated = _DATED.search(after if stop is None else after[: stop.start()])
        if dated is None:
            before = text[: token.start()]
            opened = list(_BOUNDARY.finditer(before))
            sentence = before if not opened else before[opened[-1].end() :]
            preceding = list(_DATED.finditer(sentence))
            dated = preceding[-1] if preceding else None
        if dated is None:
            continue
        name = f"{token.group('file')}.md"
        located.append((token.start(), (name, dated.group("date"), dated.group("q"))))
    return located


def citations(text: str) -> list[tuple[str, str, str | None]]:
    """Every ``(diagnostics-file, date, qualifier)`` citation in ``text``, in document order.

    Deduplicated, because an entry may name the same measurement twice and the caller counts
    references rather than mentions.
    """
    found: list[tuple[str, str, str | None]] = []
    for _, item in _located_citations(text):
        if item not in found:
            found.append(item)
    return found


def diagnostics_entries(name: str) -> set[tuple[str, str | None]]:
    """Every ``(date, qualifier)`` a dated ``## `` heading of ``docs/<name>`` declares.

    Fenced blocks are stripped first — the same rule
    :func:`gcpsig.audit.commitments.prereg_section_labels` applies, and until 2026-09-08 it was
    the only one of this package's three ``## ``-heading parsers that had it. A heading shown
    inside a fence is a template or a pasted log line, not an entry: `phase3_diagnostics.md`
    alone carries four fenced blocks and is cited by a live measurements field. Reporting a
    phantom entry is the failure this module exists for, since a citation would then validate
    against a measurement that does not exist and book the cascade as discharged. No live
    document has one today; found latent by the reuse lens.
    """
    path = DOCS_DIR / name
    if not path.is_file():
        return set()
    prose = FENCE.sub("", path.read_text(encoding="utf-8"))
    return {
        (match.group("date"), match.group("q")) for match in _DIAGNOSTICS_HEADING.finditer(prose)
    }


def check_disclosure(entry: AmendmentEntry) -> str | None:
    """Return a failure reason, or ``None`` if the entry discloses its measurement cascade."""
    field = measurements_field(entry)
    if field is None:
        return "no 'Measurements affected' field"
    if citations(field):
        return None
    if _NO_MEASUREMENTS.search(field):
        return None
    return (
        "field names no dated diagnostics entry and states no absence; name the measurements "
        "this change disturbs, or say there are none"
    )


def check_measurement_refs(entry: AmendmentEntry) -> list[str]:
    """Return failures for cited measurements that do not resolve to a real dated entry.

    This is the analogue of :func:`gcpsig.audit.amendments.check_section_refs`, and targets
    the same failure: a reference that *looks* discharged because it names a plausible place.
    """
    field = measurements_field(entry)
    if field is None:
        return []
    failures: list[str] = []
    for name, date, qualifier in citations(field):
        if not (DOCS_DIR / name).is_file():
            # The public Study 1 tree does not hold Study 2's diagnostics records, which the log's
            # Study 2 entries cite. Only a document on that closed list is accepted unread
            # (:mod:`gcpsig.audit.public_absences`; the owner's decision of 2026-12-06).
            if not excused_absence(DOCS_DIR, name):
                failures.append(f"names docs/{name}, which does not exist")
            continue
        available = diagnostics_entries(name)
        if not any(existing == date for existing, _ in available):
            failures.append(f"names docs/{name} {date}, which is not a dated entry there")
        elif qualifier is not None and (date, qualifier) not in available:
            failures.append(
                f"names docs/{name} {date} ({qualifier}), but that day's entries are "
                + ", ".join(sorted(q or "first" for d, q in available if d == date))
            )
    return failures


def check_dispositions(entry: AmendmentEntry) -> list[str]:
    """Return failures for cited measurements carrying no verdict from :data:`DISPOSITIONS`.

    A citation's disposition is looked for in the span running from it to the next citation,
    so each named measurement must carry its own — one verdict cannot cover a list.

    **The spans are walked over the raw matches and deduplicated inside the loop.** Zipping
    the deduplicated :func:`citations` list against the raw match offsets — which is what this
    did until 2026-09-08 — misaligns every citation after the first repeat, because
    :func:`citations` collapses duplicates and the offset list does not. `citations`' own
    docstring records that an entry may name the same measurement twice, and a test pins that,
    so the trigger is supported input rather than an exotic one.

    Measured: a field naming phase5 twice with `re-run` and then phase6 with **no verdict at
    all** returned no failures, and both gates passed on it. That is the failure this module's
    header calls "the failure in its politest form: it looks like disclosure and discharges
    nothing" — reached through the checker meant to prevent it.
    """
    field = measurements_field(entry)
    if field is None:
        return []
    matches = _located_citations(field)
    bounds = [offset for offset, _ in matches] + [len(field)]
    failures: list[str] = []
    # Keyed on the FULL identity, qualifier included. A day can hold several distinct
    # measurements — `phase6_diagnostics.md` has three dated 2026-08-25, and
    # `check_measurement_refs` validates the qualifier precisely because of that — so keying
    # on (file, date) alone collapsed "(second entry)" and "(third entry)" into one and let
    # the second go unverdicted. Measured 2026-09-08.
    seen: set[tuple[str, str, str | None]] = set()
    for index, (_, (name, date, qualifier)) in enumerate(matches):
        if (name, date, qualifier) in seen:
            continue
        seen.add((name, date, qualifier))
        text = field[bounds[index] : bounds[index + 1]].lower()
        if not any(word in text for word in DISPOSITIONS):
            # The qualifier is carried into the message because without it the failure does
            # not identify its target: three measurements share 2026-08-25 in
            # `phase6_diagnostics.md`, and "docs/phase6_diagnostics.md 2026-08-25 has no
            # disposition" names all three.
            named = f"docs/{name} {date}" + (f" ({qualifier})" if qualifier else "")
            failures.append(
                f"names {named} with no disposition; say which of "
                f"{', '.join(sorted(DISPOSITIONS))} applies"
            )
    return failures


def check_unclassified_citations(entry: AmendmentEntry) -> list[str]:
    """Return failures for dated diagnostics cited in the body but absent from the field.

    The 2026-08-19 failure was exactly this: a downstream measurement cited in prose, with its
    disposition ("independent of this entry") buried in a subordinate clause where no reviewer
    walks. Every dated citation belongs in the field under one of the two roles — ``basis`` for
    the evidence the amendment rests on, or a downstream verdict.
    """
    field = measurements_field(entry)
    if field is None:
        return []
    # Keyed on the FULL identity, qualifier included — the same key `check_dispositions` uses,
    # and for the same reason. This read `{(name, date)}` until 2026-09-08, one function away
    # from where round 2 had just fixed the identical collapse: `phase6_diagnostics.md` holds
    # three distinct measurements dated 2026-08-25, so naming the *second* in the field with a
    # verdict and citing the *third* in prose discharged both gates. That is the 2026-08-19
    # incident shape verbatim — a downstream measurement in a subordinate clause where no
    # reviewer walks — reached through the checker written to prevent it. The repair reached the
    # sibling's `seen` set and not this `declared` set; found by the line-by-line lens.
    declared = set(citations(field))
    # An UNQUALIFIED prose citation is satisfied by any declaration of the same file and date:
    # prose routinely writes "the 2026-08-25 entry" without saying which, and demanding the
    # qualifier there would fire on every such sentence. Only a citation that *names* an entry
    # must match that entry.
    declared_dates = {(name, date) for name, date, _ in declared}
    body_outside_field = entry.body.replace(field, "", 1)
    return [
        f"cites docs/{name} {date}{f' ({qualifier})' if qualifier else ''} in the body but not "
        "in the field; classify it as 'basis' or give it a disposition"
        for name, date, qualifier in citations(body_outside_field)
        if (name, date, qualifier) not in declared
        and (qualifier is not None or (name, date) not in declared_dates)
    ]


def check_all(path: Path | None = None) -> list[str]:
    """Every failure across every entry under the rule, formatted for an assert message."""
    failures: list[str] = []
    for entry in _entries_under_rule(path):
        prefix = f"amendments.md:{entry.line}  {entry.heading[:72]}"
        reason = check_disclosure(entry)
        if reason is not None:
            failures.append(f"{prefix}\n    → {reason}")
        for check in (check_measurement_refs, check_dispositions, check_unclassified_citations):
            for message in check(entry):
                failures.append(f"{prefix}\n    → {message}")
    return failures
