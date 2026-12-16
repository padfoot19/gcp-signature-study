r"""Every quotation of the pre-registration must still be in it.

``pre_registration.md`` is Study 1's binding protocol, and its sentences are copied, in quotation
marks, into the places that read it: the commitment registry's ``source`` fields and the
docstrings of the code that implements them. When an amendment rewrites a sentence, those copies
do not move. The ``scripts/`` round's chunk 3 (lens 2, C2, 2026-10-22) found five registry
quotations stale or misquoted, among them §6.8 item 4's rule as it read before amendment
2026-10-01, and two docstrings quoting §6.6 and §3.2 as they read before amendments 2026-09-25 and
2026-10-08.

A paraphrase written as a quotation is the same defect: a reader takes the words as the text's. A
wording quoted for its history, as "it read ...", is written in single quotes, which are not read
as quotations of the text.

The gate was written for Study 2's proposal (the clustering round, 2026-10-20) and has read the
pre-registration too since 2026-10-22. The repository split of 2026-12-15 removed it, its removal
list describing it as Study 2's alone; it was restored here the next day, for the pre-registration.

What counts as a quotation of the text
--------------------------------------
A double-quoted span (straight or curly) of at least
:data:`~gcpsig.audit.amendments.MIN_QUOTE_CHARS` normalised characters attributed to
``pre_registration.md``. In a registry ``source`` a quotation belongs to the last document named
before it, the field's ``document § ("quote")`` convention, since one field names several. In a
docstring it belongs to the nearest document named before it within the window, and failing that
to the nearest named after it, since a block quote names its source after it while a References
entry names it before. In a docstring the quote must also sit within :data:`ATTRIBUTION_WINDOW`
characters of that mention, so a scare quote in a paragraph that merely names the protocol is not
read as one, and a mention after the quote attributes it only when nothing but spacing and
punctuation stands between them (``*"…"*`` then ``— document``, or ``"…"`` then ``(document §)``),
so a paper's title in a References entry is not read as the next entry's quotation. Quote marks
pair in the order they appear, so a quotation too short to check cannot pair its closing mark with
the next one's opening mark; RST ``literals`` are blanked while pairing, so a code string's quote
marks cannot pair, and the quotation itself is read with its literals in. An elision (``...`` or
``…``) splits a quotation into fragments, each of which must be in the text.

Matching is on :func:`normalise`: letters and digits only, LaTeX commands dropped, and Greek
letters spelled out on both sides, so ``α`` and ``\alpha`` meet. That is the amendment gate's rule
(``amendments.normalise``) and one more: a comparison is kept as a word, so ``≥``, ``>=`` and
``\geq`` all read ``ge``. Dropped, as the amendment gate drops it, a gate quoted with its
direction reversed matched the gate; three of §6.8 item 3's gates are quoted in ASCII (the
``scripts/`` round's chunk 3, lens 7, V2). A sign before a number and a superscript or subscript
digit are kept as words for the same reason: a bound's sign, a lag's index and a power of ten are
each the content of a rule (lens 8, L4).

References
----------
- ``docs/scripts_review_2026-10-20.md`` — chunk 3's lenses 2, 7 and 8, which built and tested this.
- :func:`gcpsig.audit.amendments.check_quoted_text` — the same check for ``amendments.md``
  against ``proposal_v2.tex``.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import yaml

from gcpsig.audit.amendments import MIN_QUOTE_CHARS

_REPO: Final[Path] = Path(__file__).resolve().parents[3]

#: The binding document whose quotations are checked.
PRE_REGISTRATION: Final[Path] = _REPO / "docs" / "pre_registration.md"
#: The registry, whose ``source`` fields quote it.
REGISTRY: Final[Path] = _REPO / "docs" / "commitment_registry.yaml"
#: The code whose docstrings quote it.
SOURCE_ROOT: Final[Path] = _REPO / "src" / "gcpsig"

_NAME: Final[str] = PRE_REGISTRATION.name

#: In a docstring, how far a quote may sit from the mention that attributes it.
ATTRIBUTION_WINDOW: Final[int] = 80

_DOCUMENT = re.compile(r"[\w./-]+\.(?:tex|md|yaml|py|pdf|json|txt|csv)\b")
_MARK = re.compile(r"[\"“”]")
#: The shortest span between paired quote marks that is read as a quotation.
_MIN_SPAN: Final[int] = 12
#: What may stand between a quotation and a document named after it that attributes it.
_ADJACENT = re.compile(r"[\s*(\u2014\u2013`-]*")
_LITERAL = re.compile(r"``[^`\n]*``")
_ELISION = re.compile(r"\.\.\.|…")
#: Greek letters, spelled out to meet the LaTeX commands.
_GREEK: Final[dict[str, str]] = {
    "\u03b1": "alpha",
    "\u03b2": "beta",
    "\u03b3": "gamma",
    "\u03b4": "delta",
    "\u03b8": "theta",
    "\u03ba": "kappa",
    "\u03bb": "lambda",
    "\u03bc": "mu",
    "\u03c1": "rho",
    "\u03c3": "sigma",
    "\u03c4": "tau",
    "\u03c6": "phi",
    "\u03c7": "chi",
}
#: A LaTeX command name ends at the first non-letter, so ``\\rho_w`` keeps its ``rho``.
_GREEK_COMMAND = re.compile(r"\\(" + "|".join(_GREEK.values()) + r")(?![A-Za-z])")
_KEYED_COMMAND = re.compile(r"\\(?:cite|label)\{[^}]*\}")
#: Comparisons under each spelling the quotations and the texts use, one word per direction.
#: Letters-and-digits matching would drop them, and a gate quoted reversed would match the gate.
_COMPARISONS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\u2273|\\gtrsim(?![A-Za-z])"), "gesim"),
    (re.compile(r"\u2272|\\lesssim(?![A-Za-z])"), "lesim"),
    (re.compile(r"\u226b|\\gg(?![A-Za-z])"), "gg"),
    (re.compile(r"\u226a|\\ll(?![A-Za-z])"), "ll"),
    (re.compile(r"\u2265|>=|\\geq?(?:slant)?(?![A-Za-z])"), "ge"),
    (re.compile(r"\u2264|<=|\\leq?(?:slant)?(?![A-Za-z])"), "le"),
    (re.compile(r"\u2260|!=|\\neq?(?![A-Za-z])"), "ne"),
    (re.compile(r">|\\textgreater(?![A-Za-z])"), "gt"),
    (re.compile(r"<|\\textless(?![A-Za-z])"), "lt"),
)
#: A sign before a number, and a superscript or subscript digit, as a word on each side: dropped,
#: ``d < −1.96·SE(d)`` matched its bound with the sign flipped, ``γ̂₁`` matched ``γ̂₂``, and
#: ``10⁻⁴`` matched ``10⁻⁶`` (lens 8, L4). A hyphen inside a word or a date is not a sign.
_SIGN = re.compile(r"[\u2212\u207b\u208b]|(?<![\w.])-(?=[0-9])")
_INDEX: Final[dict[str, str]] = {
    **{
        chr(c): f" sup{d} "
        for d, c in enumerate((0x2070, 0xB9, 0xB2, 0xB3, *range(0x2074, 0x207A)))
    },
    **{chr(0x2080 + d): f" sub{d} " for d in range(10)},
}


@dataclass(frozen=True)
class Quotation:
    """One quoted fragment attributed to the binding text, and where it was found."""

    where: str
    fragment: str


def normalise(text: str) -> str:
    """Reduce prose to letters and digits; LaTeX, Greek and comparisons get one spelling each."""
    for comparison, word in _COMPARISONS:
        text = comparison.sub(f" {word} ", text)
    text = _SIGN.sub(" minus ", text)
    for digit, word in _INDEX.items():
        text = text.replace(digit, word)
    for letter, name in _GREEK.items():
        text = text.replace(letter, f" {name} ")
    text = _KEYED_COMMAND.sub(" ", text)
    text = _GREEK_COMMAND.sub(r" \1 ", text)
    text = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    return re.sub(r"[^0-9a-z]+", "", text.lower())


def _fragments(quote: str) -> list[str]:
    return [f for f in _ELISION.split(quote) if len(normalise(f)) >= MIN_QUOTE_CHARS]


def quotations(
    text: str,
    where: str,
    *,
    following: bool,
    window: int | None = None,
) -> list[Quotation]:
    """Return the fragments of ``text``'s quotations that are attributed to the pre-registration.

    A quotation belongs to the nearest document named before it, within ``window`` characters
    (``None``: any distance). With ``following``, a quotation with none before it belongs to the
    nearest named after it, within the window, if only spacing and punctuation stand between
    them. Quote marks pair in order with RST literals blanked; the quotation is read from the
    text as written, and documents are named anywhere, literals included.
    """
    limit = window if window is not None else len(text)
    blanked = _LITERAL.sub(lambda m: " " * len(m.group(0)), text)
    marks = [m.start() for m in _MARK.finditer(blanked)]
    mentions = [(m.start(), m.end(), m.group(0)) for m in _DOCUMENT.finditer(text)]
    found: list[Quotation] = []
    for start, close in zip(marks[0::2], marks[1::2], strict=False):
        end = close + 1
        if close - start - 1 < _MIN_SPAN:
            continue
        before = [(start - e, n) for _, e, n in mentions if e <= start and start - e <= limit]
        after = [
            (s_ - end, n)
            for s_, _, n in mentions
            if s_ >= end and s_ - end <= limit and _ADJACENT.fullmatch(text, end, s_)
        ]
        candidates = before or (after if following else [])
        if not candidates or not min(candidates)[1].endswith(_NAME):
            continue
        found.extend(Quotation(where, f) for f in _fragments(text[start + 1 : close]))
    return found


def registry_quotations(path: Path = REGISTRY) -> list[Quotation]:
    """Quotations of the pre-registration in the registry's ``source`` fields."""
    found: list[Quotation] = []
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for entry in data["commitments"]:
        where = f"registry {entry.get('id')}"
        found.extend(quotations(str(entry.get("source", "")), where, following=False))
    return found


def source_quotations(root: Path = SOURCE_ROOT) -> list[Quotation]:
    """Quotations of the pre-registration in the docstrings under ``root``."""
    found: list[Quotation] = []
    kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for path in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, kinds):
                continue
            doc = ast.get_docstring(node, clean=True)
            if doc and _NAME in doc:
                where = str(path.relative_to(_REPO))
                found.extend(quotations(doc, where, following=True, window=ATTRIBUTION_WINDOW))
    return found


def check(found: list[Quotation], path: Path = PRE_REGISTRATION) -> list[str]:
    """Return one failure per fragment the binding text does not contain."""
    text = normalise(path.read_text(encoding="utf-8"))
    return [
        f'{q.where}: "{" ".join(q.fragment.split())[:90]}" is not in {path.name}'
        for q in found
        if normalise(q.fragment) not in text
    ]
