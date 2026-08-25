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

import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import yaml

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


def load_registry(path: Path | None = None) -> tuple[Commitment, ...]:
    """Load and structurally validate the registry file.

    Raises
    ------
    ValueError
        If the document is malformed — a registry that cannot be parsed is a failed gate,
        not an empty one, since silently reading zero commitments would pass everything.
    """
    resolved = (_repo_root() / REGISTRY_PATH) if path is None else path
    document: Any = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or "commitments" not in document:
        raise ValueError(f"{resolved}: expected a mapping with a 'commitments' key")
    entries = document["commitments"]
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{resolved}: 'commitments' must be a non-empty list")

    commitments: list[Commitment] = []
    for raw in entries:
        missing = {"id", "study", "source", "statement", "status"} - set(raw)
        if missing:
            raise ValueError(
                f"{resolved}: entry {raw.get('id', '<no id>')} missing {sorted(missing)}"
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


def _references_any(source_file: Path, symbols: tuple[str, ...]) -> bool:
    """Whether ``source_file`` mentions any symbol's leaf name.

    A textual check on purpose: an import-graph walk would miss a symbol reached through a
    re-export or a registry table, and the question here is the weak one — "does this
    production module have anything to do with the commitment" — not "is it called on
    every path". A false pass is possible; a false failure would be worse, because it
    would push people to drop the ``wired_into`` claim rather than fix the wiring.
    """
    text = source_file.read_text(encoding="utf-8")
    return any(symbol.rpartition(".")[2] in text for symbol in symbols)


#: The pre-registration is Study 1's real commitment surface. ``proposal_v2.tex``
#: delegates to it explicitly ("Full test specifications, decision and calibration rules
#: ... are fixed in the pre-registration"), which is why the section-scope gate below is
#: over this file and not the proposal.
PRE_REGISTRATION_PATH: Final[Path] = Path("docs/pre_registration.md")

#: A numbered heading: ``## 5. Variables`` or ``### 6.8.7 ...``. The optional period after
#: the number is what distinguishes a top-level section from a subsection in this document.
_SECTION_HEADING: Final[re.Pattern[str]] = re.compile(r"^#{2,4}\s+(\d+(?:\.\d+)*)\.?\s", re.M)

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


def numbered_prereg_sections(path: Path | None = None) -> frozenset[str]:
    """Every numbered section heading in the pre-registration."""
    resolved = (_repo_root() / PRE_REGISTRATION_PATH) if path is None else path
    return frozenset(_SECTION_HEADING.findall(resolved.read_text(encoding="utf-8")))


def prereg_sections_cited(entry: Commitment) -> frozenset[str]:
    """Pre-registration sections this entry cites, by nearest-preceding-document rule."""
    text = f"{entry.source} {entry.statement} {entry.note}"
    markers = [
        (m.start(), m.group(0)) for d in _CITED_DOCS for m in re.finditer(re.escape(d), text)
    ]
    markers.sort()
    cited: set[str] = set()
    for ref in re.finditer(r"§\s?(\d+(?:\.\d+)*)", text):
        owner = None
        for pos, name in markers:
            if pos < ref.start():
                owner = name
            else:
                break
        if owner == "pre_registration.md":
            cited.add(ref.group(1))
    return frozenset(cited)


def check_section_scope(path: Path | None = None, prereg: Path | None = None) -> list[str]:
    """Every pre-registration section is classified, and reconciled ones are covered.

    The registry's ``coverage`` block has always carried an honest prose scope statement —
    "NOT yet reconciled section-by-section: §5 variables, §6.1-6.7 test specs, ...". Prose
    cannot fail, so it could drift from the registry it describes and nothing would say so.
    This is its machine-checked counterpart, and it enforces two things:

    1. **Every numbered section is classified** as ``reconciled`` or ``unreconciled``. A
       section added to the protocol later must be classified before the gate passes, so
       protocol growth cannot silently escape the registry's own scope statement.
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
    document: Any = yaml.safe_load(resolved.read_text(encoding="utf-8"))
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

    actual = numbered_prereg_sections(prereg)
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
    return failures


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
            for symbol in entry.symbols:
                if not _symbol_resolves(symbol):
                    report.violations.append(f"{entry.id}: symbol does not resolve: {symbol}")
            if not entry.exercised_by:
                report.violations.append(
                    f"{entry.id}: status {entry.status!r} but nothing listed under exercised_by"
                )
            for test_path in entry.exercised_by:
                if not (root / test_path).is_file():
                    report.violations.append(f"{entry.id}: exercised_by file missing: {test_path}")

        if entry.status == "implemented" and not entry.wired_into:
            report.violations.append(
                f"{entry.id}: status 'implemented' claims a production path but wired_into is "
                "empty — use 'implemented_unwired' if it is built but not composed"
            )

        for module_path in entry.wired_into:
            resolved = root / module_path
            if not resolved.is_file():
                report.violations.append(f"{entry.id}: wired_into file missing: {module_path}")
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
