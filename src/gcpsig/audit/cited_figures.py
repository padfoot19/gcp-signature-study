"""A tally quoted beside a dated diagnostics citation must be in the entry it cites.

The incident: a test's docstring quoted "1/40 (1/200) … 13/40 (64/200)" for the serial-dependence
fixture and cited ``docs/study2_translation_a_diagnostics.md`` 2026-10-09, second entry. That
entry never mentions the fixture. The amendment that adopted the change called the fixture
"re-measured", and :mod:`gcpsig.audit.measurement_cascade` passed, since it checks that a named
entry exists and carries a verdict, not that it holds the figures quoted against it. When the
fixture was measured on a committed harness, the permutation side read 9/40 (48/200): the quoted
figures had no record and did not reproduce (``docs/study2_translation_a_diagnostics.md``
2026-10-15; the anomaly round's linear lens, part B, L3). The same round met the shape twice
more: a "one definition" claim whose definition only the script used, and a harness whose
recorded figures belonged to a construction the null had replaced.

The rule. In every paragraph of ``src/``, ``tests/`` and ``scripts/`` (Python), and of
``docs/amendments.md``, that cites one or more dated entries of a ``docs/*_diagnostics.md``
file, every **tally** ``k/n`` with ``n ≥ 10`` must appear in one of the cited entries. A
citation is found exactly as the measurement-cascade gate finds one
(:func:`gcpsig.audit.measurement_cascade.citations`); an unqualified date admits every entry of
that day. Spacing round the slash and thousands commas are normalised on both sides, so
``7 / 200`` in a record satisfies ``7/200`` in a docstring.

What it deliberately does not check, each a choice:

- **Decimals.** 371 decimals sat beside such citations on 2026-10-15, 65 of them absent from the
  cited entry; most are levels, tolerances and thresholds, not results. A tally is a count of
  replicates or draws, which is what a measurement is reported as and what the incident quoted.
- **Denominators below ten.** ``1/3``, ``3/2`` and ``2/3`` are arithmetic, not tallies. Nor is a
  numerator above its denominator, or a number inside a slash-separated list of three or more
  (``jobs 989811 / 990058 / 990257``, ``1,200 / 48 / 32 / 50``): a tally is ``k`` of ``n``.
- **A figure with no citation in its paragraph.** The amendment's own "1/40 against the
  permutation's 13/40" sat in a bullet with no dated citation, and nothing here can tie an
  uncited figure to a record. The docstring's citation is what made the incident checkable.
- **Whether the figure is current.** An entry can hold a superseded figure. The gate makes a
  quoted tally traceable to a record, not true.
- **Whether it means the same thing there.** A tally passes if the cited entry holds it anywhere.
  The incident's 13/40 passes this way: the cited day's second entry holds a power count of
  13/40. Its 64/200 and 1/200 do not, and those are what catch it.
- **The comma form of a qualifier.** ``2026-10-09, second entry`` reads as an unqualified date,
  as the shared citation parser reads it, so it admits every entry of that day; only the
  parenthesised ``2026-10-09 (second entry)`` narrows to one.
- **A tally beside a listed absent document, in the public Study 1 tree.** That tree does not
  hold the documents on :data:`gcpsig.audit.public_absences.ABSENT_IN_PUBLIC_TREE`, so a tally
  that no readable cited entry holds passes when its paragraph cites one of them (the owner's
  decision of 2026-12-06). An absent document not on the list vouches for nothing, as before,
  and a listed one that is present is read like any other.

Two named exceptions, each with its reason: :data:`PINNED`, figures owed a record, which only
shrinks (:data:`PINNED_CEILING`); and :data:`NOT_A_TALLY`, slash-separated integers that are not
measured counts. Both are keyed ``"<path> :: <k/n>"``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from gcpsig.audit._text import FENCE
from gcpsig.audit.measurement_cascade import _DIAGNOSTICS_HEADING, DOCS_DIR, citations
from gcpsig.audit.public_absences import excused_absence

_REPO_ROOT: Final = Path(__file__).resolve().parents[3]

#: What the gate scans: Python under these directories, and these documents.
SCANNED_DIRS: Final[tuple[str, ...]] = ("src", "tests", "scripts")
SCANNED_DOCS: Final[tuple[str, ...]] = ("docs/amendments.md",)

#: The gate's own module quotes the incident's figures, and its tests construct cited tallies,
#: both on purpose.
_SELF: Final[frozenset[str]] = frozenset(
    {"src/gcpsig/audit/cited_figures.py", "tests/audit/test_cited_figures.py"}
)

#: Smallest denominator read as a tally.
MIN_DENOMINATOR: Final[int] = 10

#: ``k/n`` or ``k / n``, each side digits with optional thousands commas, not part of a path, a
#: date, a version or a longer number.
_TALLY = re.compile(
    r"(?<![\w/.,\-])(?P<k>\d{1,3}(?:,\d{3})+|\d+)\s?/\s?(?P<n>\d{1,3}(?:,\d{3})+|\d+)(?![\w/]|,\d)"
)

#: A further slash-separated number on either side makes a list, not a tally.
_CHAIN_AFTER = re.compile(r"\s?/\s?\d")
_CHAIN_BEFORE = re.compile(r"\d\s?/\s?$")

#: A blank line ends a paragraph, and with it a citation's scope.
_PARAGRAPH = re.compile(r"\n\s*\n")

#: Figures owed a record: each line says what is owed. Only ever shrinks.
PINNED: Final[dict[str, str]] = {
    "docs/amendments.md :: 197/200": (
        "amendment 2026-09-18 (second entry) re-measured §7.6's correlation branch, 197/200 firing "
        "under the timescale conjunct, and no docs/phase6_diagnostics.md entry holds it; record "
        "the run in a dated entry, or cite the one that holds it"
    ),
    "scripts/study1_phase4_fullrule_diagnose.py :: 4/200": (
        "the all-events era_1 count is recorded in docs/phase4_diagnostics.md 2026-09-25, while "
        "the docstring cites 2026-09-23 only; cite the 2026-09-25 entry beside it"
    ),
}

#: Ratchet on :data:`PINNED`; it only ever decreases.
PINNED_CEILING: Final[int] = 2

#: Slash-separated integers beside a citation that are not measured counts.
NOT_A_TALLY: Final[dict[str, str]] = {
    "tests/acquisition/test_download.py :: 313/415": (
        "named as appearing nowhere in the record: the sentence says the figure is absent"
    ),
    "tests/acquisition/test_download.py :: 313/421": (
        "named as appearing nowhere in the record: the sentence says the figure is absent"
    ),
    "scripts/study1_phase4_power_gcp_scale.py :: 2/900": "inside a formula, Z0·√(2/900)",
}


@dataclass(frozen=True)
class CitedTally:
    """One tally quoted in a paragraph that cites dated diagnostics entries."""

    path: str
    line: int
    figure: str
    cited: tuple[tuple[str, str, str | None], ...]

    @property
    def key(self) -> str:
        """The exception key, ``"<path> :: <k/n>"``."""
        return f"{self.path} :: {self.figure}"


def _normalise(k: str, n: str) -> str:
    return f"{k.replace(',', '')}/{n.replace(',', '')}"


def tallies(text: str) -> Iterator[tuple[int, str]]:
    """Every tally ``k/n`` in ``text``, as (offset, ``"k/n"``).

    A tally has ``n ≥`` :data:`MIN_DENOMINATOR` and ``k ≤ n``, and is not one link of a
    slash-separated list.
    """
    for match in _TALLY.finditer(text):
        k, n = (int(match.group(g).replace(",", "")) for g in ("k", "n"))
        if n < MIN_DENOMINATOR or k > n:
            continue
        if _CHAIN_AFTER.match(text, match.end()) or _CHAIN_BEFORE.search(text[: match.start()]):
            continue
        yield match.start(), _normalise(match.group("k"), match.group("n"))


def entry_text(name: str, date: str, qualifier: str | None) -> str:
    """Return the text of every entry of ``docs/<name>`` a ``(date, qualifier)`` citation names.

    An unqualified citation names every entry of the day. An entry runs from its dated ``## ``
    heading to the next ``## `` heading; fenced blocks are stripped first, as
    :func:`gcpsig.audit.measurement_cascade.diagnostics_entries` strips them.
    """
    path = DOCS_DIR / name
    if not path.is_file():
        return ""
    prose = FENCE.sub("", path.read_text(encoding="utf-8"))
    starts = [m.start() for m in re.finditer(r"(?m)^## ", prose)] + [len(prose)]
    chunks = []
    for match in _DIAGNOSTICS_HEADING.finditer(prose):
        if match.group("date") != date or (qualifier is not None and match.group("q") != qualifier):
            continue
        end = next(s for s in starts if s > match.start())
        chunks.append(prose[match.start() : end])
    return "\n".join(chunks)


def recorded_tallies(cited: Iterable[tuple[str, str, str | None]]) -> set[str] | None:
    """Return the tallies the cited entries hold, or ``None`` if no citation names an entry."""
    texts = [entry_text(name, date, q) for name, date, q in cited]
    if not any(texts):
        return None
    return {figure for text in texts for _, figure in tallies(text)}


def cited_tallies(text: str, path: str) -> Iterator[CitedTally]:
    """Every tally in a paragraph of ``text`` that also cites a dated diagnostics entry."""
    offset = 0
    for paragraph in _PARAGRAPH.split(text):
        start = text.index(paragraph, offset)
        offset = start + len(paragraph)
        cited = citations(paragraph)
        if not cited:
            continue
        for at, figure in tallies(paragraph):
            line = text.count("\n", 0, start + at) + 1
            yield CitedTally(path, line, figure, tuple(cited))


def unrecorded(text: str, path: str) -> list[CitedTally]:
    """Return the cited tallies in ``text`` that no cited entry holds.

    A tally no readable cited entry holds is still not returned when its paragraph also cites a
    document absent from this tree and on the public tree's closed list
    (:data:`gcpsig.audit.public_absences.ABSENT_IN_PUBLIC_TREE`; the owner's decision of
    2026-12-06): the entry that would vouch for it cannot be read here. A listed document that
    is present is read like any other.
    """
    out = []
    for item in cited_tallies(text, path):
        held = recorded_tallies(item.cited)
        if held is not None and item.figure in held:
            continue
        if any(excused_absence(DOCS_DIR, name) for name, _, _ in item.cited):
            continue
        out.append(item)
    return out


def scanned_files(root: Path = _REPO_ROOT) -> list[Path]:
    """Return the files the gate reads, in a fixed order."""
    files = sorted(p for d in SCANNED_DIRS for p in (root / d).rglob("*.py"))
    files += [root / doc for doc in SCANNED_DOCS]
    return [p for p in files if p.relative_to(root).as_posix() not in _SELF]


def check_all(root: Path = _REPO_ROOT) -> list[str]:
    """Every unrecorded cited tally not named in :data:`PINNED` or :data:`NOT_A_TALLY`."""
    failures = []
    for path in scanned_files(root):
        rel = path.relative_to(root).as_posix()
        for item in unrecorded(path.read_text(encoding="utf-8", errors="replace"), rel):
            if item.key in PINNED or item.key in NOT_A_TALLY:
                continue
            cited = ", ".join(f"{n} {d}" + (f" ({q})" if q else "") for n, d, q in item.cited)
            failures.append(
                f"{rel}:{item.line}: {item.figure} is quoted beside {cited}, which does not hold it"
            )
    return failures
