"""What the two citation gates read, and for which amendment entry: the basis of the list's guards.

:data:`gcpsig.audit.public_absences.ABSENT_IN_PUBLIC_TREE` lets a gate accept, in the public
Study 1 tree, a citation of a listed document it cannot read. Only a citation a gate resolves can
be excused that way, so the guards on the list are stated over those *reads*:

- the measurement-cascade gate resolves every citation in the measurements field of every entry
  under its rule (:func:`gcpsig.audit.measurement_cascade.check_measurement_refs`);
- the cited-figures gate resolves every citation in a paragraph that quotes a tally
  (:func:`gcpsig.audit.cited_figures.unrecorded`), in the log and in the Python files it scans.

Each read is found through the gates' own selectors (``_entries_under_rule``,
``measurements_field``, ``citations``, ``cited_tallies``, ``scanned_files``), not a re-typed copy
of them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from gcpsig.audit import cited_figures as cf
from gcpsig.audit.amendments import AMENDMENTS_PATH, AmendmentEntry, load_entries
from gcpsig.audit.measurement_cascade import _entries_under_rule, citations, measurements_field

ROOT: Final = Path(__file__).resolve().parents[2]
LOG: Final[str] = "docs/amendments.md"

#: The binding documents an entry's Sections affected field names, and the two that are Study 1's.
_BINDING: Final = re.compile(r"proposal_study2\.tex|proposal_v2\.tex|pre_registration\.md")
_STUDY_ONE_BINDING: Final[frozenset[str]] = frozenset({"proposal_v2.tex", "pre_registration.md"})
#: A numbered section reference, as the document gate reads one (``amendments._SECTION_REF``).
_NUMBERED: Final = re.compile(r"§\s?\d")


@dataclass(frozen=True)
class GateRead:
    """One citation a gate resolves: the document, the gate, and where the citation sits."""

    gate: Literal["measurement_cascade", "cited_figures"]
    document: str
    source: str
    entry: AmendmentEntry | None


def _entry_at(entries: list[AmendmentEntry], line: int) -> AmendmentEntry | None:
    """The entry whose text holds ``line`` (1-based), or ``None`` above the first heading."""
    found = None
    for entry in entries:
        if entry.line > line:
            break
        found = entry
    return found


def log_reads(path: Path | None = None) -> list[GateRead]:
    """Every read both gates make when they read the amendments log, with its entry."""
    path = path or AMENDMENTS_PATH
    reads = [
        GateRead("measurement_cascade", f"docs/{name}", LOG, entry)
        for entry in _entries_under_rule(path)
        for name, _, _ in citations(measurements_field(entry) or "")
    ]
    entries = load_entries(path)
    for item in cf.cited_tallies(path.read_text(encoding="utf-8"), LOG):
        entry = _entry_at(entries, item.line)
        reads += [
            GateRead("cited_figures", f"docs/{name}", LOG, entry) for name, _, _ in item.cited
        ]
    return reads


def scanned_reads(root: Path = ROOT) -> list[GateRead]:
    """Every read the cited-figures gate makes in the files it scans other than the log."""
    reads: list[GateRead] = []
    for path in cf.scanned_files(root):
        rel = path.relative_to(root).as_posix()
        if rel == LOG:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for item in cf.cited_tallies(text, rel):
            reads += [GateRead("cited_figures", f"docs/{n}", rel, None) for n, _, _ in item.cited]
    return reads


def is_study_two(entry: AmendmentEntry | None) -> bool:
    """Return whether an amendment entry is Study 2's, read from its Sections affected field.

    It is when the field names ``proposal_study2.tex`` before either Study 1 binding document
    (``proposal_v2.tex``, ``pre_registration.md``) and attributes no numbered section to a Study 1
    one. A ``§`` reference belongs to the binding document named last before it, as
    :func:`gcpsig.audit.amendments.check_section_refs` attributes one among the binding
    documents; one before any is attributed to none. Every other entry is Study 1's, including one
    with no field or naming no binding document: an entry the rule cannot place is held to Study
    1's standard.

    Measured 2026-12-06 on the log: Study 2 names its own binding documents' places by label
    (``sec:data-gdelt``, ``app:fam-impact``) and Study 1 its by number, and a Study 2 entry names
    Study 1's documents only to say they are not affected. Requiring the first-named document as
    well as the attribution matters: three Study 1 entries of the cascade rule's own history
    (2026-08-16 sixth, 2026-08-21, 2026-08-27) attribute no number to a Study 1 document.
    """
    field = entry.sections_field if entry is not None else None
    if field is None:
        return False
    named = [(match.start(), match.group(0)) for match in _BINDING.finditer(field)]
    if not named or named[0][1] != "proposal_study2.tex":
        return False
    for ref in _NUMBERED.finditer(field):
        owners = [doc for at, doc in named if at < ref.start()]
        if owners and owners[-1] in _STUDY_ONE_BINDING:
            return False
    return True


def study_one_reads(documents: frozenset[str], path: Path | None = None) -> list[tuple[str, str]]:
    """Return ``(heading, document)`` for each read of ``documents`` made for a Study 1 entry."""
    return sorted(
        {
            (
                read.entry.heading if read.entry is not None else "(above the first entry)",
                read.document,
            )
            for read in log_reads(path)
            if read.document in documents and not is_study_two(read.entry)
        }
    )
