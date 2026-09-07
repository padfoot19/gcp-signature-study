"""Text utilities shared by the three document gates in this package.

Each of `amendments`, `measurement_cascade` and `commitments` parses a hand-written document —
`docs/amendments.md`, `docs/*_diagnostics.md`, `docs/pre_registration.md` — and the three had
grown their own copies of the same three rules. Every copy diverged, and each divergence cost
something measurable (found by the reuse lens, 2026-09-08):

* **Field extraction.** `sections_field` and `measurements_field` were byte-identical
  twelve-line copies differing only in their terminator. Round 2 gave one a second terminator
  and round 3 had to give the other one separately, while its docstring claimed parity in
  between.
* **Heading labels.** `commitments` split a heading at a dash and `amendments` split it at a
  colon, each matching the delimiter its own document happens to use, while a docstring called
  them "the same rule". Neither implemented the other.
* **Fenced blocks.** `commitments` strips them before reading headings — `pre_registration.md`
  §13 documents the amendment format by *showing* a `## YYYY-MM-DD` heading inside a fence, and
  a template is not a section. The other two parsers did not strip.

This module is a leaf: it imports nothing from the package, so the three gates can share it
without a cycle.
"""

from __future__ import annotations

import re
from typing import Final

#: A fenced code block. Strip before reading headings out of a Markdown document: a heading
#: shown inside a fence is a template or a quoted example, not a section of the document.
FENCE: Final[re.Pattern[str]] = re.compile(r"^(?P<mark>```|~~~).*?^(?P=mark)", re.M | re.S)

#: Separates a heading's stable label from its title — an em/en dash or hyphen surrounded by
#: whitespace, or a colon. Both live binding documents are covered: `pre_registration.md` writes
#: ``## Appendix A — Locked Hyperparameter Table`` and `proposal_v2.tex` writes
#: ``\section*{Appendix A: Toward a Successor Instrument}``.
_HEADING_LABEL: Final[re.Pattern[str]] = re.compile(r"\s+[\u2014\u2013-]\s+|\s*:\s+")


def heading_label(text: str) -> str:
    """Return a heading's stable label: everything before its first title delimiter.

    ``Appendix A — Locked Hyperparameter Table`` and ``Appendix A: Toward a Successor
    Instrument`` both give ``Appendix A``, so retitling a section does not silently unclassify
    it and the two documents' differing house styles name the same section.

    A label with no delimiter is returned whole — ``Lock-in clause`` keeps its hyphen, which is
    not surrounded by whitespace.
    """
    return _HEADING_LABEL.split(text, 1)[0].strip() or text.strip()


def field_text(body: str, marker: re.Pattern[str], terminator: re.Pattern[str]) -> str | None:
    """Return one bold-marked field's text: marker to paragraph break or ``terminator``.

    **The terminator stays a parameter, because the two callers' policies genuinely differ.**
    This is a shared mechanism, not a shared rule, and each policy is pinned by a live entry:

    * :attr:`gcpsig.audit.amendments.AmendmentEntry.sections_field` takes a **narrow**
      terminator — the measurements marker alone. Entries put continuation markers inside the
      disclosure paragraph, and ``**Cascade — `proposal_v2.tex` §5.1:**`` is the house style for
      the proposal disclosure *itself*, so a broader terminator cuts the disclosure the field
      exists to carry. Measured: a broad policy makes the live ``2026-08-24 (second entry)``
      fail the document gate.
    * :func:`gcpsig.audit.measurement_cascade.measurements_field` takes a **broad** one — any
      line-initial bold label — because its ``_NO_MEASUREMENTS`` pattern matches a bare ``none``
      and so *any* adjacent field can discharge it. Measured: ``**What does not need
      re-running:** none of the §9 deliverables touch this path`` discharged both halves of the
      cascade under a narrow rule.

    Collapsing them to one policy breaks one side or the other, and
    ``test_the_two_field_policies_differ_for_a_reason`` pins both constraints so a later reader
    cannot unify them by tidiness.
    """
    match = marker.search(body)
    if match is None:
        return None
    rest = body[match.end() :]
    stops: list[int] = []
    paragraph = rest.find("\n\n")
    if paragraph != -1:
        stops.append(paragraph)
    next_field = terminator.search(rest)
    if next_field is not None:
        stops.append(next_field.start())
    return rest if not stops else rest[: min(stops)]
