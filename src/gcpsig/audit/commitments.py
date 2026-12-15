"""The commitment-registry gate: does the code we *promised* exist, and is it composed.

Every other gate in this project (ruff, mypy, pytest) verifies the code that exists. None
can verify that the code the protocol commits to exists. This module closes that, by
checking ``docs/commitment_registry.yaml`` against the codebase.

The failure it is built around
------------------------------
On 2026-07-28 the time-split protocol — which ``proposal_study2.tex`` calls the study's
decisive test — was found to have a well-tested primitive (``split_by_time``) that
**nothing called**. Grep found it. A unit test asserted it worked. Coverage was fine. The
absence was one level up, in *composition*, and no signal available to the project could
see it. So ``implemented_unwired`` is a first-class status here: "built and tested" and
"actually part of the pipeline" are different claims and are checked separately.

What the gate fails on, and what it deliberately does not
---------------------------------------------------------
It fails on **broken claims**: a symbol that does not resolve, a named test file that does
not exist, a ``wired_into`` module that does not in fact reference the symbol, a duplicate
id, an unknown status, or an un-built entry with no explanatory ``note``.

It does **not** fail on honest absence. ``absent`` and ``deferred`` are legitimate states —
failing on them would only teach people to delete the entry, converting a visible gap into
an invisible one, which is the exact failure this registry exists to prevent. Absence is
surfaced in the census instead.

References
----------
- ``docs/commitment_registry.yaml`` — the registry itself, including its own honest
  ``coverage`` scope statement.
- ``docs/proposal_study2.tex`` ``sec:boundary-commit`` — the pre-committed ledger the
  Study-2 entries are drawn from.
"""

from __future__ import annotations

import ast
import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

from gcpsig.audit._text import FENCE, heading_label

#: Statuses an entry may carry. ``implemented`` is the only one asserting the commitment
#: is live in a production path; the rest each describe a different kind of not-yet.
VALID_STATUSES: Final[frozenset[str]] = frozenset(
    {"implemented", "implemented_unwired", "deferred", "absent", "unaudited"}
)

#: Statuses whose ``symbols`` must resolve and whose ``exercised_by`` files must exist.
BUILT_STATUSES: Final[frozenset[str]] = frozenset({"implemented", "implemented_unwired"})

#: Statuses that must carry a ``note`` explaining the gap — so an absence is always a
#: recorded decision rather than an oversight.
NOTE_REQUIRED_STATUSES: Final[frozenset[str]] = frozenset(
    {"implemented_unwired", "deferred", "absent", "unaudited"}
)

#: Default registry location, relative to the repository root.
REGISTRY_PATH: Final[Path] = Path("docs/commitment_registry.yaml")


@dataclass(frozen=True)
class Commitment:
    """One pre-committed protocol item and its claimed realisation in code."""

    id: str
    study: int
    source: str
    statement: str
    status: str
    symbols: tuple[str, ...] = ()
    exercised_by: tuple[str, ...] = ()
    wired_into: tuple[str, ...] = ()
    note: str = ""


@dataclass
class RegistryReport:
    """Violations found, plus the census that makes the backlog visible."""

    violations: list[str] = field(default_factory=list)
    census: dict[str, int] = field(default_factory=dict)
    #: ids of entries whose commitment is not yet live — the actionable backlog.
    outstanding: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Whether every *claim* in the registry checks out (absence is not a violation)."""
        return not self.violations


def _repo_root() -> Path:
    """Return the repository root (this file is ``src/gcpsig/audit/commitments.py``)."""
    return Path(__file__).resolve().parents[3]


def _load_document(resolved: Path) -> dict[str, Any]:
    """Parse the registry, refusing anything that is not a mapping.

    Shared by :func:`load_registry` and :func:`check_section_scope` so both honour the same
    contract: a registry that cannot be parsed is a *failed* gate, not an empty one.
    """
    document: Any = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"{resolved}: expected a mapping, read {type(document).__name__}")
    return document


#: Every key an entry may carry — the ones :func:`load_registry` reads.
_ENTRY_KEYS: Final = frozenset(
    {
        "id",
        "study",
        "source",
        "statement",
        "status",
        "symbols",
        "exercised_by",
        "wired_into",
        "note",
    }
)


def load_registry(path: Path | None = None) -> tuple[Commitment, ...]:
    """Load and structurally validate the registry file.

    Raises
    ------
    ValueError
        If the document is malformed — a registry that cannot be parsed is a failed gate,
        not an empty one, since silently reading zero commitments would pass everything.
    """
    resolved = (_repo_root() / REGISTRY_PATH) if path is None else path
    document = _load_document(resolved)
    if "commitments" not in document:
        raise ValueError(f"{resolved}: expected a mapping with a 'commitments' key")
    entries = document["commitments"]
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{resolved}: 'commitments' must be a non-empty list")

    commitments: list[Commitment] = []
    for position, raw in enumerate(entries, start=1):
        if not isinstance(raw, dict):
            # An empty list item parses to None and a bare scalar to str; both used to reach
            # `set(raw)` / `raw.get` and surface as TypeError / AttributeError. The Raises
            # section promises ValueError for every malformed document, and the distinction is
            # load-bearing: a structured failure is a failed gate, an unexpected one is a
            # broken gate. Found 2026-09-08 by the invariants lens.
            raise ValueError(
                f"{resolved}: commitments[{position}] is {type(raw).__name__}, expected a mapping"
            )
        missing = {"id", "study", "source", "statement", "status"} - set(raw)
        if missing:
            raise ValueError(
                f"{resolved}: entry {raw.get('id', '<no id>')} missing {sorted(missing)}"
            )
        # A key the gate does not read is refused, not dropped: an unchecked field reads as a
        # checked claim — `driven_by:` naming a file that does not exist passed (the
        # `scripts/hpc/` drivers commitments lens, K2, 2026-09-24).
        unknown = set(raw) - _ENTRY_KEYS
        if unknown:
            raise ValueError(
                f"{resolved}: entry {raw.get('id', '<no id>')} has keys the gate does not read: "
                f"{sorted(unknown)}"
            )
        commitments.append(
            Commitment(
                id=str(raw["id"]),
                study=int(raw["study"]),
                source=str(raw["source"]),
                statement=str(raw["statement"]).strip(),
                status=str(raw["status"]),
                symbols=tuple(raw.get("symbols") or ()),
                exercised_by=tuple(raw.get("exercised_by") or ()),
                wired_into=tuple(raw.get("wired_into") or ()),
                note=str(raw.get("note") or "").strip(),
            )
        )
    return tuple(commitments)


def _symbol_resolves(dotted: str) -> bool:
    """Whether ``pkg.mod``, ``pkg.mod.NAME`` or ``pkg.mod.Class.member`` exists.

    Walks the dotted path — longest importable module prefix first, then attribute by
    attribute — rather than splitting on the last dot only. A commitment is very often
    implemented as a *method*, and until 2026-08-25 this function could not resolve one:
    ``gcpsig.paths.window.Window.without_out_of_bound`` split into a module path of
    ``…window.Window``, which does not import. The effect was silent pressure toward naming
    the enclosing class, which is coarser than the precision this gate exists to provide —
    a class resolving says nothing about whether the promised *method* is there.

    Dataclass fields are resolved from ``__dataclass_fields__`` as well as by ``hasattr``:
    a field with a default exists as a class attribute while one without does not, and the
    registry should not have to know which.
    """
    parts = dotted.split(".")
    # An empty or malformed path is not a symbol. The previous implementation got this from
    # `rpartition` returning an empty module path; walking the parts does not, and
    # `import_module("")` raises ValueError rather than ImportError, so it would escape the
    # handler below instead of reporting a missing symbol.
    if not dotted or not all(parts):
        return False
    for split in range(len(parts), 0, -1):
        try:
            obj: Any = importlib.import_module(".".join(parts[:split]))
        except ImportError:
            continue
        for attribute in parts[split:]:
            fields = getattr(obj, "__dataclass_fields__", {})
            if attribute in fields:
                obj = fields[attribute]
                continue
            if not hasattr(obj, attribute):
                return False
            obj = getattr(obj, attribute)
        return True
    return False


#: Study 2's code lives under this prefix; everything else under ``src/gcpsig/`` is Study 1
#: or shared. Crude, but it is the actual layout and it is what the registry's ``study``
#: field means.
_STUDY2_PREFIX = "src/gcpsig/study2/"


def _wired_into_own_study(entry: Commitment) -> bool:
    """Report whether at least one ``wired_into`` path belongs to the entry's own study.

    **Why this check exists.** ``s1-permutation-count`` — the B >= 10,000 floor, a
    CLAUDE.md do-not-list item — sat at ``study: 1``, ``status: implemented``, with both
    ``wired_into`` paths under ``src/gcpsig/study2/``. Every other check passed: the files
    existed, and each genuinely referenced the symbol. So the registry asserted a Study 1
    commitment was composed while the confirmatory study was the one place the floor was
    *not* enforced, and CI agreed. Found by external review on 2026-08-05, not by this gate.

    A commitment may legitimately be wired into shared code (``mmd/``, ``paths/``) as well,
    which is why the rule is "at least one path in its own study" rather than "all paths".

    References
    ----------
    - ``docs/commitment_registry.yaml`` — ``s1-permutation-count``, note dated 2026-08-05.
    """
    if not entry.wired_into:
        return True
    if entry.study == 2:
        return any(p.startswith(_STUDY2_PREFIX) for p in entry.wired_into)
    return any(not p.startswith(_STUDY2_PREFIX) for p in entry.wired_into)


def _code_identifiers(source: str) -> set[str]:
    """Every name ``source`` uses as *code* — references, definitions and imported aliases.

    Deliberately not an import-graph walk: a symbol reached through a re-export or a registry
    table still shows up as a name here, and the question this answers is the weak one, "does
    this production module have anything to do with the commitment", not "is it called on
    every path".
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.alias):
            names.add((node.asname or node.name).rpartition(".")[2])
    return names


def _references_any(source_file: Path, symbols: tuple[str, ...]) -> bool:
    """Whether ``source_file`` uses any symbol's leaf name **as an identifier**.

    A weak check on purpose — see :func:`_code_identifiers`. What it is no longer is a
    *substring* check. Until 2026-09-08 this was ``leaf in text``, which passes on a mention
    inside a docstring and, worse, on a longer identifier that merely contains the leaf.
    Measured across all 55 entries at `757a7c5` and their 37 ``wired_into`` claims: one was carried
    by nothing else — ``s2-03-signature-object`` claimed
    ``study2/gdelt/sweep/engine.py``, and its only match there was the string ``MmdReducer``
    appearing in three docstrings, two of which are ``LevelMmdReducer``, a *different* class in
    a *different* module. `engine.py` really does compose the signature object, through the
    ``SignatureProvider`` / ``StatisticReducer`` protocols — so the entry had a true claim
    resting on a false reason, which is the state this gate exists to make impossible. The
    entry now names the protocols it actually uses. Found by the seams lens.

    The original docstring's warning still stands and is why this is an *identifier* check and
    not an import-graph one: "a false failure would be worse, because it would push people to
    drop the ``wired_into`` claim rather than fix the wiring."
    """
    return bool(
        _code_identifiers(source_file.read_text(encoding="utf-8"))
        & {symbol.rpartition(".")[2] for symbol in symbols}
    )


#: The pre-registration is Study 1's real commitment surface. ``proposal_v2.tex``
#: delegates to it explicitly ("Full test specifications, decision and calibration rules
#: ... are fixed in the pre-registration"), which is why the section-scope gate below is
#: over this file and not the proposal.
PRE_REGISTRATION_PATH: Final[Path] = Path("docs/pre_registration.md")

#: Any ``##``–``####`` heading, and the leading number of one that has a number: ``## 5.
#: Variables`` or ``### 6.8.7 ...``. The optional period after the number is what distinguishes
#: a top-level section from a subsection in this document.
#:
#: **The universe is every heading, not every numbered heading, since 2026-09-08.** It was
#: numbered-only from the start, so the classification denominator was set by a regex requiring
#: a leading digit — and the single most commitment-dense block of the protocol has no digit.
#: ``## Appendix A — Locked Hyperparameter Table`` carries 40+ pre-committed values (L, T*, B,
#: τ_s*, the φ-c grid, all five §7.1 decision zones, the §6.8.7 anchor bracket, the whole §6.9
#: battery table) and could not be classified `reconciled`, could not be classified
#: `unreconciled`, and could not contribute to :data:`E1_SURFACE_CEILING`. A future
#: ``## Appendix B`` would have escaped silently while a ``## 14.`` failed loudly. The project
#: had already been burned at this exact target: the 2026-09-01 amendment records that the
#: 2026-08-24 §7.6 cascade "reached §7.6 and not Appendix A, which is the table an implementer
#: transcribes."
_SECTION_HEADING: Final[re.Pattern[str]] = re.compile(r"^#{2,4}\s+(?P<text>.+?)\s*$", re.M)

#: The leading section number of a heading, if it has one.
_HEADING_NUMBER: Final[re.Pattern[str]] = re.compile(r"^(\d+(?:\.\d+)*)\.?(?:\s|$)")

#: Names of binding documents a registry entry may cite. A ``§`` is attributed to the most
#: recently named document, the same rule ``gcpsig.audit.amendments`` uses — an entry may
#: legitimately cite ``proposal_v2.tex §8`` and ``pre_registration.md §5`` in one string,
#: and attributing the first to the pre-registration would invent coverage that is not there.
_CITED_DOCS: Final[tuple[str, ...]] = (
    "pre_registration.md",
    "proposal_v2.tex",
    "proposal_study2.tex",
    "amendments.md",
)


def prereg_section_labels(path: Path | None = None) -> frozenset[str]:
    """Every section of the pre-registration, by number where it has one and by label where not.

    ``## 6.9.4 Timing / archive`` is ``6.9.4``; ``## Appendix A — Locked Hyperparameter Table``
    is ``Appendix A``; ``## Lock-in clause`` is itself. See :data:`_SECTION_HEADING` for why
    the universe is every heading rather than every numbered one.
    """
    resolved = (_repo_root() / PRE_REGISTRATION_PATH) if path is None else path
    prose = FENCE.sub("", resolved.read_text(encoding="utf-8"))
    labels: set[str] = set()
    for heading in _SECTION_HEADING.finditer(prose):
        text = heading.group("text").strip()
        numbered = _HEADING_NUMBER.match(text)
        labels.add(numbered.group(1) if numbered else heading_label(text))
    return frozenset(labels)


#: A citation to a pre-registration section, in either of the two forms the document has.
#:
#: ``§7.6`` for a numbered section; ``§Appendix A`` / ``§Lock-in clause`` for one of the two
#: that carry no number. **The `§` is required in both**, which is what keeps a label citation
#: distinguishable from prose that merely says "Appendix A" — a bare label would make any
#: sentence mentioning the table into a filing claim.
#:
#: The label form is a DECISION taken 2026-09-08, and the protocol is silent on it: nothing in
#: `pre_registration.md` §13 or `CLAUDE.md` says how an entry cites an unnumbered section. It
#: had to be decided because the 2026-09-08 heading-universe widening put `Appendix A` and
#: `Lock-in clause` into the burn-down, and `check_section_scope` requires every `reconciled`
#: section to be cited by a Study-1 entry — so with a digits-only pattern those two were
#: **unreconcilable by construction**: moving either to `reconciled` produced a failure that
#: could only be cleared by moving it back, i.e. by undoing the work. Found by the seams lens.
#:
#: The alternative considered and rejected was a structured `sections:` list field on each
#: entry. It is cleaner, and it is a schema change to 57 live entries for two sections; the
#: `§Label` form reuses the nearest-preceding-document rule unchanged. Revisit if a third
#: unnumbered section appears.
_PREREG_CITATION: Final[re.Pattern[str]] = re.compile(
    r"§\s?(\d+(?:\.\d+)*|Appendix\s+[A-Z]|Lock-in\s+clause)"
)


def _normalise_citation(reference: str) -> str:
    """Collapse a citation's whitespace so ``§Appendix  A`` and ``§Appendix A`` are one section."""
    return " ".join(reference.split())


def prereg_sections_cited(entry: Commitment) -> frozenset[str]:
    """Pre-registration sections this entry cites, by nearest-preceding-document rule."""
    return _cited_prereg_sections(f"{entry.source} {entry.statement} {entry.note}")


def _cited_prereg_sections(text: str) -> frozenset[str]:
    """Sections in ``text`` attributed to the pre-registration by nearest preceding document.

    Split out 2026-09-08 so :func:`_sections_in_source` reuses the attribution rule rather than
    re-typing the scan without it. See that function for what the omission cost.
    """
    markers = [
        (m.start(), m.group(0)) for d in _CITED_DOCS for m in re.finditer(re.escape(d), text)
    ]
    markers.sort()
    cited: set[str] = set()
    for ref in _PREREG_CITATION.finditer(text):
        owner = None
        for pos, name in markers:
            if pos < ref.start():
                owner = name
            else:
                break
        if owner == "pre_registration.md":
            cited.add(_normalise_citation(ref.group(1)))
    return frozenset(cited)


#: The E1/E2 surface: how many *commitment-bearing* pre-registration sections remain
#: unreconciled against the code. This is the denominator that decides whether code review
#: converges (`docs/finding_taxonomy.md`) — E1 is drawn from the protocol, which is finite
#: and frozen, so reconciling sections drives it to zero.
#:
#: **It may only ever decrease.** Lowering it requires editing this line, which is the same
#: discipline `GRANDFATHERED` and `PINNED` use in :mod:`gcpsig.audit.amendments`: a bound
#: that can be raised silently is not a bound. Reconciling a section either finds an E1/E2
#: or proves none is there; both outcomes shrink it.
#:
#: **Raised 30 → 43 on 2026-09-01, deliberately, and the reason is the whole point of the
#: rule.** The first value was computed on 2026-08-27 by classifying 21 sections as
#: rule-free from their GROUP LABELS — "container headings", "narrative prose", "process
#: sections" — rather than by reading them. A commitments review then found an E1 in §10,
#: a section the classification asserted could not contain one. Auditing all 21 by hand
#: found **13 misclassified**, including §11 (the ``RNG_SEED`` single-source rule and the
#: Phase-1 Z = 7.31 gate), §3.2 (structural blinding, which CLAUDE.md's do-not list cites)
#: and §12.1 ("No entry gates any §7.4 outcome").
#:
#: So the ceiling did not grow because the protocol grew; it grew because the first count
#: was **43% too low**. That is the failure this constant exists to make visible rather
#: than convenient: a bound is only worth having if raising it costs an argument.
#: **Lowered 43 → 33 on 2026-09-01** by the first reconciliation of §6.9 — ten sections in one
#: sweep, the largest single block in the burn-down. This is the direction the ratchet is for:
#: the previous move (30 → 43) was a correction to a bad count, this one is work.
#:
#: **Raised 33 → 35 on 2026-09-08**, and it is the 30 → 43 kind of move rather than the
#: 43 → 33 kind: the protocol did not grow, the denominator was drawn wrong. The universe was
#: *numbered* headings, so ``## Appendix A — Locked Hyperparameter Table`` and
#: ``## Lock-in clause`` were outside it — unclassifiable and uncountable, while a future
#: ``## 14.`` would have failed loudly (:data:`_SECTION_HEADING`). Both carry rules: Appendix A
#: is the table an implementer transcribes, and a table disagreeing with its own cited section
#: is a defect class this project has been burned by twice; the lock-in clause obliges every
#: amendment to state "what the unamended protocol would have produced", which nothing checks.
#: The registry's ``e1_surface`` block carries the full argument and what each owes.
#:
#: **Lowered 35 → 34 the same day** by reconciling Appendix A row by row — all 72 rows of the
#: Locked Hyperparameter Table against the sections they cite. 71 agreed; the 72nd found an
#: amendment cascade that had stopped three sections short (`docs/amendments.md` 2026-09-08).
#: That is the first move in this direction that is *work* since 43 → 33: the two in between
#: were corrections to a bad count and then to a bad denominator.
#:
#: **Lowered 33 → 32 on 2026-10-06** by reconciling §7.6 clause by clause, once
#: ``controls/runners/`` chunk 5 had closed: two E1s, both decided by the owner — §9.2(e) read at
#: the selected c while §7.6 reads c = 0.5, and level-share cuts called "§9-calibrated" with no
#: rule for how (``docs/amendments.md`` 2026-10-06).
#:
#: **Lowered 32 → 31 on 2026-10-07** by reconciling §6.6 clause by clause, once
#: ``controls/runners/`` chunk 6 had closed: no E1, one untested disclosure (the scan's
#: 44-dimension span) and stale docstrings in ``anomaly/scan.py``.
#:
#: **Lowered 31 → 30 the same day** by reconciling §6.8, the Phase-6 controls: one E1, decided by
#: the owner — (v)(a) stated a per-window result at the set scale it is read at, and nothing read
#: its per-summary breakdown (``docs/amendments.md`` 2026-10-07).
#:
#: **Lowered 30 → 29 the same day** by reconciling §6.8.7, the GCP-scale anchor: one E1, decided by
#: the owner — its code-constant paragraph named a pipeline-functionality gate that nothing reads
#: and that could not pass (``docs/amendments.md`` 2026-10-07, second entry).
#:
#: **Lowered 29 → 28 the same day** by reconciling §6.1, Test A: no E1; its module's docstrings had
#: described the whole-window echo as Test A's pipeline.
#:
#: **Lowered 28 → 27 the same day** by reconciling §6.4, Test D: two E1s, decided by the owner —
#: the criterion compares §7.1's p bands, and duration changes keep the window's centre
#: (``docs/amendments.md`` 2026-10-07, third entry).
#:
#: **Lowered 27 → 26 the same day** by reconciling §6.2, Test B: no E1; its module's docstrings had
#: described the whole-window echo as Test B's pipeline, and §10's Test-B fallback is now registered.
#:
#: **Lowered 26 → 25 the same day** by reconciling §6.5, Test E's removal: its stated reasons were the
#: two decision D4 had retracted (``docs/amendments.md`` 2026-10-07, fourth entry). With it, the
#: last of the §6 test specifications is reconciled.
#:
#: **Lowered 25 → 24 the same day** by reconciling §7.1, the decision zones: one E1, decided by the
#: owner — the p ≥ 0.20 split read "CI contains zero" for Test C's AUC, whose null value is 0.5
#: (``docs/amendments.md`` 2026-10-07, fifth entry).
#:
#: **Lowered 24 → 23 the same day** by reconciling §7.5, mixed and unanticipated patterns: no E1;
#: the one routing to §7.5 now carries the label the report must use.
#:
#: **Lowered 23 → 22 the same day** by reconciling §7.8, the signal-shape assumptions: one E1,
#: decided by the owner — C1 flagged heteroscedasticity with no criterion and cited a §8 item that
#: does not exist (``docs/amendments.md`` 2026-10-07, sixth entry). With it, every §7 section is
#: reconciled.
#:
#: **Lowered 22 → 21 on 2026-10-08** by reconciling §10, the contingencies: no E1; its lock-in table
#: matches the gate row for row, and three contingencies with no entry are registered absent.
#:
#: **Lowered 21 → 20 the same day** by reconciling §11, reproducibility: two E1s, decided by the
#: owner — "all randomness flows through RNG_SEED" was false of the dated measurements' seeds, and
#: the GPW raster was registered under a name no file carried (``docs/amendments.md`` 2026-10-08).
#:
#: **Lowered 20 → 18 the same day** by reconciling §12 and §12.1 together, the confirmatory boundary
#: and the multiple-comparison ledger: one E1, decided by the owner — the 2026-06-24 retirement of
#: the signature-kernel matrix had not reached five sections, among them the lagged supplementary,
#: which now lags M_b (``docs/amendments.md`` 2026-10-08, second entry).
#:
#: **Lowered 18 → 16 the same day** by reconciling §13 and the Lock-in clause together: one E1,
#: decided by the owner — §13's format was not the log's, and the status field and the Lock-in
#: clause's post-lock field were ungated; both are now CI-gated (``docs/amendments.md``
#: 2026-10-08, third entry). With them, every process section is reconciled.
#:
#: **Lowered 16 → 15 the same day** by reconciling §8: one E1, decided by the owner — the
#: active-egg strata overlapped at 15 and 40 and left fewer than 4 eggs in none
#: (``docs/amendments.md`` 2026-10-08, fourth entry).
#:
#: **Lowered 15 → 13 the same day** by reconciling §9.3 and §9.4 together: two E1s, decided by
#: the owner — §9.4's power gate was never re-checked at the α the Bonferroni fallback applies,
#: and its joint false-positive rate had no resample count and two wordings of its trigger — plus
#: the removal of §9.3's retired code (``docs/amendments.md`` 2026-10-08, fifth entry).
#:
#: **Lowered 13 → 10 the same day** by reconciling §4.1, §4.2 and §4.4 together: six E1s, all
#: decided by the owner — four accepted main-set events whose windows the parser misread or
#: dropped, the 30% rule's denominator, out-of-support trial sums, leap seconds, the acquisition
#: endpoint, and which registry representation is read (``docs/amendments.md`` 2026-10-08, sixth
#: entry).
#:
#: **Lowered 10 → 8 the same day** by reconciling §5.2 and §5.3 together: two E1s, decided by the
#: owner — bare times took the first date in their cell, misdating three of #96's windows, and
#: §5.3's "midpoint" had no reading for the 15 events with several registered windows
#: (``docs/amendments.md`` 2026-10-08, seventh entry).
#:
#: **Lowered 8 → 5 the same day** by reconciling §3.2, §3.3 and §3.4 together: one E1, decided by
#: the owner — §3.2 read as if no anomaly/ module reached the registry, which the enrichment step
#: does by design (``docs/amendments.md`` 2026-10-08, eighth entry).
#:
#: **Lowered 5 → 0 the same day** by reconciling §1.3 and §2-§2.3, the last five: §2 with no
#: finding, §1.3 with one E1, decided by the owner — it called Phases 1 and 2 unregistered
#: mechanical reproductions, which §4 and §5 contradicted (``docs/amendments.md`` 2026-10-08,
#: ninth entry). Every commitment-bearing section is reconciled; the eight that remain
#: unreconciled carry no rule (``no_rules``). A section added to the protocol later, or a rule
#: found in a ``no_rules`` section, has to raise this ceiling, which costs an argument.
E1_SURFACE_CEILING: Final[int] = 0

#: The VERDICT surface: how many reported-verdict slots are not yet pinned.
#:
#: Where :data:`E1_SURFACE_CEILING` counts places an E1 can **hide**, this counts places a
#: wrong answer can be **reported** — the denominator for the ``verdict`` stake class
#: (``docs/finding_taxonomy.md``, "A second axis: consequence").
#:
#: **The convergence argument is NOT E1's, and the difference matters.** The pool of ways a
#: verdict can be wrong is a defect space and is unbounded, exactly like E3. What is finite is
#: the *stake* surface: every slot in ``coverage.verdict_surface`` draws from a closed alphabet
#: fixed by pre-registration — §7.1's five zones, §7.2's five combined verdicts over a total
#: function on 128 cells, §7.4's thirteen named outcomes, §7.7's five attribution rules, and the
#: binary control and blocking gates. §7.5 is the one open node and is excluded as a **sink**:
#: it emits a label from a closed pair and nothing routes out of it into a stamp, so its
#: unbounded prose content does not propagate back into the closed part of the graph.
#:
#: So the stopping rule is a checklist that terminates rather than a defect count that empties:
#: **each slot needs an independent oracle pin, a demonstrated mutation kill, and a
#: degenerate-input battery.**
#:
#: **It may only ever decrease**, the discipline :data:`E1_SURFACE_CEILING`, ``GRANDFATHERED``
#: and ``PINNED`` already carry: a bound that can be raised silently is not a bound.
#:
#: 30 at introduction (2026-09-09). Every slot starts ``pinned: false``, which means **not yet
#: audited** against the three-part checklist rather than "known to have no test" — several
#: plainly have tests. Starting them all false makes this a true value rather than a flattering
#: one, the same choice ``section_scope`` made by starting sections unreconciled until proven.
#:
#: **Raised 30 → 32 on 2026-09-25**, and it is the kind of move where the protocol grew rather
#: than the count being wrong: amendment 2026-09-25 (fourth entry) made §6.8.3 generator (iii) a
#: demotion key for Outcome 6, and the second and sixth entries made the set-level §6.8(v)
#: verdict a gate that demotes Outcome 8 when missing or dead. Both are places a wrong answer is
#: now reported that did not exist on 2026-09-09. The `controls/runners/` chunk-2 seams lens (S8)
#: found them by diffing the slot list against the aggregator's demotion keys and blocking gates;
#: the registry's ``verdict_surface`` block carries the argument.
#:
#: **Lowered 32 → 31 on 2026-09-25**: amendment 2026-09-25 (fifth entry) retired §9.3, and the
#: ``gate-block-length`` slot went with its aggregator row and runner.
#:
#: **Raised 31 → 32 on 2026-10-01**, the protocol growing again: amendment 2026-10-01 (second
#: entry) made §7.8-C2's lag reading a confirmatory reported label, ``lag-reading``, where it had
#: no status (the owner's decision on the chunk-5 commitments lens's K8). The registry's
#: ``verdict_surface`` block carries the argument.
#:
#: **Raised 32 → 33 on 2026-10-01**, an omission rather than growth: the same entry pre-committed
#: §7.8-D2's era check, whose verdict selects the §4.5 match every headline test runs under, and
#: its slot, ``era-check``, was not added (the chunk-5 seams lens, S5).
#:
#: **Lowered 33 → 24 on 2026-11-10**, the first pins: nine slots shown to have an oracle, a mutation
#: kill on the lines that decide them and a degenerate-input battery
#: (``docs/verdict_surface_audit_2026-11-09.md``, Pins).
#:
#: **Raised 24 → 25 on 2026-11-13**, an omission like ``era-check``'s: §7.3's replication
#: disposition (``replication-disposition``) moves a reported verdict and had no slot (the
#: ``supervised/`` round's chunk 2, lens 1, K2). The registry's ``verdict_surface`` block carries
#: the argument.
#:
#: **Lowered 25 → 24 on 2026-11-15**: that slot left with its rule, when amendment 2026-11-15
#: folded 2015 into the main set and removed §7.3. A removal, not a pin.
#:
#: **Lowered 24 → 0 on 2026-12-15**: the last 24 pins, after the end mutation campaign and a
#: degenerate-input check of every decider (``docs/verdict_surface_audit_2026-11-09.md``, Pins,
#: 2026-12-15). Nine slots read a result from a value that is none, and each was given the missing
#: refusal before it was pinned. A slot added later starts unpinned and needs an argued raise.
VERDICT_PIN_CEILING: Final[int] = 0


def check_section_scope(path: Path | None = None, prereg: Path | None = None) -> list[str]:
    """Every pre-registration section is classified, and reconciled ones are covered.

    The registry's ``coverage`` block has always carried an honest prose scope statement —
    "NOT yet reconciled section-by-section: §5 variables, §6.1-6.7 test specs, ...". Prose
    cannot fail, so it could drift from the registry it describes and nothing would say so.
    This is its machine-checked counterpart, and it enforces two things:

    1. **Every section is classified** as ``reconciled`` or ``unreconciled``. A section added
       to the protocol later must be classified before the gate passes, so protocol growth
       cannot silently escape the registry's own scope statement. This said "every *numbered*
       section" until 2026-09-08 and meant it: the denominator came from a regex requiring a
       leading digit, so an unnumbered heading was not merely unclassified but outside the
       universe — see :data:`_SECTION_HEADING`.
    2. **Every ``reconciled`` section is cited by at least one Study-1 entry.** Reconciling
       a section is a claim that its commitments are registered; this holds that claim.

    **The honest limit, and it is the important one:** this cannot find a commitment sitting
    in a section nobody has reconciled. §4.5 (baseline matching) and the §8 out-of-bound
    robustness arm were both unregistered for months inside sections that were candidly
    listed as unreconciled — this gate would have passed throughout. It catches the *second*
    occurrence, not the first: once a section is reconciled, losing its coverage fails. What
    finds the first is reading the document, which stays an agent's job.

    Deliberately not a violation: an ``unreconciled`` section that *does* have an entry.
    Registering a commitment ahead of a full section sweep is exactly the behaviour the
    registry's "add an entry when a commitment is made" rule asks for.
    """
    resolved = (_repo_root() / REGISTRY_PATH) if path is None else path
    document = _load_document(resolved)
    scope = (document.get("coverage") or {}).get("section_scope")
    if not isinstance(scope, dict):
        return [f"{resolved}: coverage.section_scope is missing or not a mapping"]

    reconciled = set(scope.get("reconciled") or [])
    unreconciled: set[str] = set()
    for sections in (scope.get("unreconciled") or {}).values():
        unreconciled.update(sections or [])

    failures: list[str] = []
    overlap = reconciled & unreconciled
    if overlap:
        failures.append(f"sections classified both ways: {sorted(overlap)}")

    actual = prereg_section_labels(prereg)
    classified = reconciled | unreconciled
    unclassified = actual - classified
    if unclassified:
        failures.append(
            f"pre_registration.md sections in no scope list: {sorted(unclassified)} — "
            "classify each as reconciled or unreconciled"
        )
    phantom = classified - actual
    if phantom:
        failures.append(
            f"scope lists name sections absent from pre_registration.md: {sorted(phantom)}"
        )

    covered: set[str] = set()
    for entry in load_registry(path):
        if entry.study == 1:
            covered |= prereg_sections_cited(entry)
    uncovered = reconciled - covered
    if uncovered:
        failures.append(
            f"sections declared reconciled but cited by no Study-1 entry: {sorted(uncovered)}"
        )
    failures.extend(_check_e1_surface(scope, unreconciled, path))
    failures.extend(_check_verdict_surface(document.get("coverage") or {}, resolved, prereg))
    return failures


def _check_e1_surface(
    scope: dict[str, Any], unreconciled: set[str], path: Path | None
) -> list[str]:
    """Check the burn-down: the E1/E2 surface is partitioned, counted, and shrinking.

    ``unreconciled`` says *why* each section is unreconciled. ``e1_surface`` partitions the
    same sections by whether they can hide an E1/E2 **at all** — which is the number that
    decides whether review converges, since E1 is drawn from a protocol that is finite and
    frozen while E3 and E4 are drawn from unbounded pools (`docs/finding_taxonomy.md`).

    Four checks, and the first is the one that makes the rest mean anything:

    1. **Exact partition.** ``carries_commitments`` and ``no_rules`` together must be exactly
       ``unreconciled``, with no overlap. Without this a section escapes the burn-down by
       being in neither list, and the count would shrink by omission rather than by work.
    2. **``remaining`` matches** ``len(carries_commitments)`` — the number cannot drift from
       the list it counts.
    3. **The ceiling only decreases**, pinned by :data:`E1_SURFACE_CEILING` in code.
    4. **No ``no_rules`` section is cited by a commitment.** Those sections are declared to
       carry no rule; if one turns out to hold a registered commitment it was *misfiled*, and
       the burn-down has been under-counting its own surface.
    """
    surface = scope.get("e1_surface")
    if not isinstance(surface, dict):
        return ["coverage.section_scope.e1_surface is missing or not a mapping"]

    bearing = set(surface.get("carries_commitments") or [])
    no_rules = set(surface.get("no_rules") or [])
    failures: list[str] = []

    both = bearing & no_rules
    if both:
        failures.append(
            f"e1_surface: sections in both carries_commitments and no_rules: {sorted(both)}"
        )
    missing = unreconciled - (bearing | no_rules)
    if missing:
        failures.append(
            f"e1_surface: unreconciled sections in neither list: {sorted(missing)} — "
            "a section must not escape the burn-down by being unclassified"
        )
    extra = (bearing | no_rules) - unreconciled
    if extra:
        failures.append(f"e1_surface: names sections that are not unreconciled: {sorted(extra)}")

    declared = surface.get("remaining")
    if declared != len(bearing):
        failures.append(
            f"e1_surface: remaining={declared} but carries_commitments has {len(bearing)}"
        )
    if isinstance(declared, int) and declared > E1_SURFACE_CEILING:
        failures.append(
            f"e1_surface: remaining={declared} exceeds E1_SURFACE_CEILING="
            f"{E1_SURFACE_CEILING}. The burn-down may only shrink; if a section was newly "
            "found to carry commitments, say so and raise the ceiling deliberately"
        )

    # Deliberately scoped to each entry's `source` field, NOT to `prereg_sections_cited`,
    # which also scans `statement` and `note`. That looser set is right for the permissive
    # check above ("a reconciled section must be cited *somewhere*") and wrong here, where
    # the check is restrictive: a section merely *discussed* in a note has not been filed
    # against. Measured on first run — `s1-permutation-count` mentions §6 in prose about the
    # §6.9 battery, and the loose set reported a misfiling that does not exist.
    filed: set[str] = set()
    for entry in load_registry(path):
        if entry.study == 1:
            filed |= _sections_in_source(entry)
    misfiled = no_rules & filed
    if misfiled:
        failures.append(
            f"e1_surface: sections declared to carry no rules are the stated source of a "
            f"commitment: {sorted(misfiled)} — misfiled, and the E1 surface is under-counted"
        )
    return failures


def _check_verdict_surface(coverage: dict[str, Any], path: Path, prereg: Path | None) -> list[str]:
    """Check the verdict burn-down: the surface is well-formed, counted, and shrinking.

    Four things, and the second is the one that has already caught an error — the block was
    written declaring ``remaining: 31`` against 30 slots, and the drift check found it before
    the gate it belongs to was finished.

    1. **Every slot is well-formed** — ``id``, ``source``, ``alphabet``, ``pinned`` — and ids
       are unique. A slot missing ``pinned`` would be silently uncounted.
    2. **``remaining`` matches the list it counts.** The number cannot drift from the slots.
    3. **The ceiling only decreases**, pinned by :data:`VERDICT_PIN_CEILING` in code.
    4. **Every ``source`` resolves to a real pre-registration heading**, via
       :func:`prereg_section_labels` — the same universe ``check_section_scope`` uses, so a
       renumbered section cannot leave a slot pointing at nothing.

    Not checked, deliberately: whether a slot marked ``pinned: true`` *is* pinned. That is a
    claim about three artifacts (an independent oracle test, a demonstrated mutation kill, a
    degenerate-input battery) and the honest place to establish it is a review round, not a
    parser. This gate holds the denominator; the rounds do the work — exactly the division
    ``E1_SURFACE_CEILING`` and section reconciliation already have.
    """
    failures: list[str] = []
    surface = coverage.get("verdict_surface")
    if not isinstance(surface, dict):
        return [f"{path}: coverage.verdict_surface is missing or not a mapping"]

    slots = surface.get("slots")
    if not isinstance(slots, list) or not slots:
        return [f"{path}: coverage.verdict_surface.slots is missing or empty"]

    required = ("id", "source", "alphabet", "pinned")
    seen: set[str] = set()
    for index, slot in enumerate(slots):
        if not isinstance(slot, dict):
            failures.append(f"verdict_surface: slot {index} is not a mapping")
            continue
        missing = [key for key in required if key not in slot]
        if missing:
            failures.append(f"verdict_surface: slot {slot.get('id', index)} missing {missing}")
            continue
        slot_id = str(slot["id"])
        if slot_id in seen:
            failures.append(f"verdict_surface: duplicate slot id {slot_id!r}")
        seen.add(slot_id)

    unpinned = sum(1 for slot in slots if isinstance(slot, dict) and not slot.get("pinned", True))
    declared = surface.get("remaining")
    if declared != unpinned:
        failures.append(
            f"verdict_surface: remaining={declared} but {unpinned} slots are unpinned; "
            "the count may not drift from the list it counts"
        )
    if isinstance(declared, int) and declared > VERDICT_PIN_CEILING:
        failures.append(
            f"verdict_surface: remaining={declared} exceeds VERDICT_PIN_CEILING="
            f"{VERDICT_PIN_CEILING}. The burn-down may only shrink; pinning a slot lowers "
            "both in the same commit"
        )

    labels = prereg_section_labels(prereg)
    for slot in slots:
        if not isinstance(slot, dict) or "source" not in slot:
            continue
        source = str(slot["source"])
        if source not in labels:
            failures.append(
                f"verdict_surface: slot {slot.get('id')!r} cites §{source}, "
                "which is not a pre-registration heading"
            )
    return failures


def _sections_in_source(entry: Commitment) -> set[str]:
    """Pre-registration sections named in an entry's ``source`` field alone.

    ``source`` is where a commitment declares what it derives from; ``note`` is discussion.
    Only the first is a filing claim.

    **It applies the nearest-preceding-document rule**, which it did not until 2026-09-08: it
    tested ``"pre_registration.md" in entry.source`` and then took *every* ``§`` in the field,
    so a source naming two documents credited both to the pre-registration —
    :data:`_CITED_DOCS`' docstring says exactly why that is wrong ("attributing the first to
    the pre-registration would invent coverage that is not there"), 200 lines above. Measured on
    the live registry at `757a7c5`: 4 of 55 entries over-collected, including
    ``s1-out-of-bound-sensitivity``, whose ``proposal_v2.tex §8`` was credited as
    ``pre_registration.md §8``. This feeds the ``misfiled`` check, whose prescribed remedy is to
    move a section into ``carries_commitments`` — i.e. to inflate the E1 burn-down on the
    strength of a citation to a different document. Found by the reuse lens; the same function
    had already produced one false ``misfiled``, and that fix narrowed the text scanned instead
    of reusing the rule beside it.
    """
    return set(_cited_prereg_sections(entry.source))


def check_registry(path: Path | None = None) -> RegistryReport:
    """Check every claim in the registry against the codebase.

    Returns
    -------
    RegistryReport
        ``violations`` are broken claims (the gate fails on these); ``census`` and
        ``outstanding`` describe honest gaps (the gate reports these).
    """
    root = _repo_root()
    commitments = load_registry(path)
    report = RegistryReport()
    if path is None:
        # Only for the real registry. `check_section_scope` compares a registry's scope
        # lists against `docs/pre_registration.md`, and a synthetic registry built in a
        # tmp_path has no pre-registration to be scoped against — running it there would
        # measure a fixture against this project's actual protocol, which is meaningless.
        # CI reaches it because `test_registry_claims_all_check_out` calls with no path.
        report.violations.extend(check_section_scope())

    seen: set[str] = set()
    for entry in commitments:
        if entry.id in seen:
            report.violations.append(f"{entry.id}: duplicate id")
        seen.add(entry.id)

        if entry.status not in VALID_STATUSES:
            report.violations.append(
                f"{entry.id}: unknown status {entry.status!r} (expected one of {sorted(VALID_STATUSES)})"
            )
            continue

        report.census[entry.status] = report.census.get(entry.status, 0) + 1
        if entry.status != "implemented":
            report.outstanding.append(entry.id)

        if entry.status in NOTE_REQUIRED_STATUSES and not entry.note:
            report.violations.append(
                f"{entry.id}: status {entry.status!r} requires a note explaining the gap"
            )

        if entry.status in BUILT_STATUSES:
            if not entry.symbols:
                report.violations.append(
                    f"{entry.id}: status {entry.status!r} but no symbols listed"
                )
            if not entry.exercised_by:
                report.violations.append(
                    f"{entry.id}: status {entry.status!r} but nothing listed under exercised_by"
                )

        # Resolution is checked whenever the claim is PRESENT, whatever the status.
        #
        # These two loops sat inside the `BUILT_STATUSES` branch until 2026-09-08, so a
        # `deferred` or `absent` entry could name a function and a test file that do not
        # exist and the gate stayed green. That breaks this module's own stated asymmetry —
        # "fails on broken claims, never on honest absence" — because a phantom symbol under
        # an absence status is a BROKEN CLAIM WEARING AN ABSENCE STATUS, and the gate could
        # not tell the two apart. Honest absence is `symbols: []`, which is still free.
        for symbol in entry.symbols:
            if not _symbol_resolves(symbol):
                report.violations.append(f"{entry.id}: symbol does not resolve: {symbol}")
        for test_path in entry.exercised_by:
            if not (root / test_path).is_file():
                report.violations.append(f"{entry.id}: exercised_by file missing: {test_path}")
            elif not test_path.endswith(".py"):
                report.violations.append(
                    f"{entry.id}: exercised_by {test_path} is not a Python file — the exercise "
                    "check cannot read it"
                )

        # An exercise claim is checked with the same identifier predicate as a composition claim,
        # but at a more lenient grain: at least one listed test file must name one of the entry's
        # symbols, where `wired_into` below requires every listed file to. Until 2026-09-12 only
        # the files' existence was checked, and four built entries listed test files naming none
        # of their symbols — `s2-l2-04` among them, whose three reporting functions no test named
        # at all, so every count it promises to report was reached and unasserted (the l2/
        # chunk-2 commitments lens). The per-file grain was measured and declined: at the built
        # statuses it flags nine entries against four, and it would count a file that exercises
        # its entry through a public wrapper as a violation, the false failure
        # `_references_any`'s docstring warns pushes people to drop the claim. (This comment first
        # said "five" and "ten against five" — counts taken over every status, including the
        # `absent` entry the check exempts; corrected by the chunk-2 claims lens.)
        # Built statuses only: under `absent` or `deferred` an `exercised_by` line documents the
        # gap rather than claiming coverage.
        listed = [root / test_path for test_path in entry.exercised_by]
        present = [path for path in listed if path.is_file() and path.suffix == ".py"]
        if (
            entry.status in BUILT_STATUSES
            and entry.symbols
            and present
            and not any(_references_any(path, entry.symbols) for path in present)
        ):
            report.violations.append(
                f"{entry.id}: no exercised_by file references any of its symbols "
                "— the claim that a test exercises them is not shown"
            )

        if entry.status == "implemented" and not entry.wired_into:
            report.violations.append(
                f"{entry.id}: status 'implemented' claims a production path but wired_into is "
                "empty — use 'implemented_unwired' if it is built but not composed"
            )

        for module_path in entry.wired_into:
            resolved = root / module_path
            if not resolved.is_file():
                report.violations.append(f"{entry.id}: wired_into file missing: {module_path}")
            elif resolved.suffix != ".py":
                # The identifier check parses Python, and on a shell driver it raised
                # SyntaxError — a broken gate where a failed one was owed (K2, 2026-09-24). A
                # driver's part in a composition is recorded in the entry's note.
                report.violations.append(
                    f"{entry.id}: wired_into {module_path} is not a Python file — the "
                    "composition check cannot read it; record a driver's part in the note"
                )
            elif not _references_any(resolved, entry.symbols):
                report.violations.append(
                    f"{entry.id}: wired_into {module_path} references none of its symbols "
                    "— the composition claim is not true"
                )

        if entry.wired_into and not _wired_into_own_study(entry):
            other = 2 if entry.study == 1 else 1
            report.violations.append(
                f"{entry.id}: study {entry.study} commitment is wired ONLY into study "
                f"{other} code — {list(entry.wired_into)}. The composition claim is true "
                "of the wrong study."
            )

    return report


def format_report(report: RegistryReport) -> str:
    """Render the census, backlog and violations for a human or a failing test."""
    lines = ["commitment registry census:"]
    for status in sorted(report.census):
        lines.append(f"  {status:20s} {report.census[status]}")
    if report.outstanding:
        lines.append(f"  outstanding (not live): {', '.join(report.outstanding)}")
    if report.violations:
        lines.append("violations:")
        lines.extend(f"  - {violation}" for violation in report.violations)
    return "\n".join(lines)
