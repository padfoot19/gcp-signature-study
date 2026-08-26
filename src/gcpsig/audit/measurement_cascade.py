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
  each date it is paired with resolve to a real ``## <date>`` entry in that file?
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

from gcpsig.audit.amendments import AmendmentEntry, load_entries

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
_NO_MEASUREMENTS = re.compile(
    r"\bnone\b|\bno\b(?:\W+\w+){0,3}?\W+measurements?\b|\bno\b(?:\W+\w+){0,3}?\W+cascade\b",
    re.IGNORECASE,
)

#: A dated diagnostics citation: the file, then a date within a short window, or the reverse.
#: The optional ``(… entry)`` qualifier is captured so a reference to the third entry of a day
#: is validated against that entry rather than merely against the date.
#:
#: The gap class admits a **single** newline but never a blank one. These entries wrap at ~95
#: characters, so a citation split across a line break is the common shape, not the exotic one
#: — a class forbidding ``\n`` silently skipped the first real field written against this gate.
#: A blank line ends the paragraph, and with it the citation's scope, so the pairing must not
#: reach across one. ``.`` stays excluded throughout: it ends the sentence, and a date in the
#: *next* sentence is not this file's date.
_GAP = r"(?:[^.\n]|\n(?!\n)){0,%d}?"
_QUALIFIER = r"(?:\s*\((?P<q{n}>[a-z]+ entry)\))?"
_CITATION = re.compile(
    r"(?P<file1>\w+_diagnostics)\.md"
    + (_GAP % 40)
    + r"(?P<date1>\d{4}-\d{2}-\d{2})"
    + _QUALIFIER.format(n=1)
    + r"|(?P<date2>\d{4}-\d{2}-\d{2})"
    + _QUALIFIER.format(n=2)
    + (_GAP % 30)
    + r"(?P<file2>\w+_diagnostics)\.md"
)

_DIAGNOSTICS_HEADING = re.compile(r"(?m)^## (?P<date>\d{4}-\d{2}-\d{2})(?:\s*\((?P<q>[^)]+)\))?")

#: Entries at or after :data:`RULE_ADOPTED` whose measurement cascade has not been analysed.
#: This is the backlog. Every line states what is owed, so an unanalysed entry cannot pass as
#: an analysed one. The list only ever shrinks.
PINNED: Final[dict[str, str]] = {
    "2026-08-21 — §5 out-of-bound trials: the pre-registration was wrong, the code was right": (
        "document-only correction; the code was already right, so no measurement moved. "
        "Owed: confirm no §8 sensitivity figure was computed under the strict inequality."
    ),
    "2026-08-21 — §6.3 Test C: φ-scaling removed, restoring the literal §5.1 features": (
        "the entry proves the Test-C output is bit-identical across the whole locked c grid, "
        "so every recorded Test-C number is provably unaffected. Owed: transcribe that into "
        "the field naming the phase3 entries it covers."
    ),
    "2026-08-21 — §9 calibration: `chunk_size` was a silent seeding parameter": (
        "THE LIVE ONE. This changed which draws happen, so every §9 calibration recorded "
        "before it ran on different numbers. Owed: enumerate the affected phase6 entries and "
        "say whether each was re-run in the 2026-08-24 §9 re-sequence."
    ),
    "2026-08-22 — App A.5 human-impact: the max-vs-95th read-out is pre-committed, and one "
    "robustification claim is withdrawn": (
        "read-out rule plus a withdrawn claim; the entry's own measurement is its basis. "
        "Owed: confirm no App A.5 figure was reported under the withdrawn claim."
    ),
    "2026-08-24 (second entry) — the §5.1 origin restart reached one of four implementations: "
    "both `Window` constructors and the synthetic counterpart kept the pre-amendment lift": (
        "needs analysis, not transcription: three further lift sites changed, so the "
        "downstream set is every measurement built on `Window.network_path`, "
        "`Window.per_egg_paths` or `power_sweep._synthetic_network_path` — which reaches the "
        "Phase-5 M_b work and the power sweep. Owed: that enumeration."
    ),
    "2026-08-25 — §4.5 gains a fifth matching criterion: window coverage": (
        "adds a criterion rather than changing a construction, so no prior measurement is "
        "invalidated. Owed: confirm no recorded matching was performed under the four-criterion "
        "rule in a way the fifth would change."
    ),
}


def _entries_under_rule(path: Path | None = None) -> list[AmendmentEntry]:
    """Entries dated at or after :data:`RULE_ADOPTED` and not pinned."""
    return [
        entry
        for entry in load_entries(path)
        if entry.heading[:10] >= RULE_ADOPTED and entry.heading not in PINNED
    ]


def measurements_field(entry: AmendmentEntry) -> str | None:
    """Return the measurements-affected field's text, or ``None`` if the entry has none.

    The field runs from its bold marker to the end of that paragraph, matching how
    :attr:`~gcpsig.audit.amendments.AmendmentEntry.sections_field` delimits its own.
    """
    match = _FIELD_MARKER.search(entry.body)
    if match is None:
        return None
    rest = entry.body[match.end() :]
    end = rest.find("\n\n")
    return rest if end == -1 else rest[:end]


def citations(text: str) -> list[tuple[str, str, str | None]]:
    """Every ``(diagnostics-file, date, qualifier)`` citation in ``text``, in document order.

    Deduplicated, because an entry may name the same measurement twice and the caller counts
    references rather than mentions.
    """
    found: list[tuple[str, str, str | None]] = []
    for match in _CITATION.finditer(text):
        name = match.group("file1") or match.group("file2")
        date = match.group("date1") or match.group("date2")
        qualifier = match.group("q1") or match.group("q2")
        item = (f"{name}.md", date, qualifier)
        if item not in found:
            found.append(item)
    return found


def diagnostics_entries(name: str) -> set[tuple[str, str | None]]:
    """Every ``(date, qualifier)`` a dated ``## `` heading of ``docs/<name>`` declares."""
    path = DOCS_DIR / name
    if not path.is_file():
        return set()
    return {
        (match.group("date"), match.group("q"))
        for match in _DIAGNOSTICS_HEADING.finditer(path.read_text(encoding="utf-8"))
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
    """
    field = measurements_field(entry)
    if field is None:
        return []
    spans = [match.start() for match in _CITATION.finditer(field)] + [len(field)]
    failures: list[str] = []
    for index, (name, date, _) in enumerate(citations(field)):
        if index + 1 >= len(spans):
            break
        text = field[spans[index] : spans[index + 1]].lower()
        if not any(word in text for word in DISPOSITIONS):
            failures.append(
                f"names docs/{name} {date} with no disposition; say which of "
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
    declared = {(name, date) for name, date, _ in citations(field)}
    body_outside_field = entry.body.replace(field, "", 1)
    return [
        f"cites docs/{name} {date} in the body but not in the field; classify it as "
        f"'basis' or give it a disposition"
        for name, date, _ in citations(body_outside_field)
        if (name, date) not in declared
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
