"""Every module that calls ``permutation_test`` is either behind the B floor or listed here.

The defect this gate exists for has now happened **three times**, and each time the fix was
an enumeration typed from memory rather than a query:

* **2026-07-29** — ``require_prereg_permutations`` written; wired into Study 2 only.
* **2026-08-05** — external review found Study 1 unguarded; wired into ``test_a``, ``test_b``,
  ``test_d``. That enumeration missed §6.7.
* **2026-08-27** — the ``mmd/`` review found ``network.phase5`` (§6.7) and
  ``alternatives.timing_archive`` (§6.9.4) still unguarded. The second was nearly recorded as
  "exploratory, correctly unguarded" **from its directory name**; §6.9 says the opposite —
  §6.9.1–§6.9.4 and §6.9.9 are the five *primary* battery tests, "reported with equal
  prominence to the §6.1–§6.7 headline tests".

An API change was considered instead — enforcing inside ``permutation_test`` so a caller must
opt *out*. It was rejected: the honest default for a statistic-agnostic engine driven by every
calibration and unit test is *not* to enforce, and inverting it would force an
``exploratory_reason`` through hundreds of legitimate sub-floor call sites. The composition
question is better answered by a gate than by a parameter.

**What this gate can and cannot do.** It checks that every ``permutation_test`` caller in
``src/`` is accounted for — guarded, or exempt with a written reason. It cannot decide
*whether* a module produces a pre-registered verdict; that is a judgement about the protocol,
and it is why each exemption below cites the section that makes it one. A new caller fails
until someone writes that sentence down.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Final

_SRC: Final = Path(__file__).resolve().parents[2] / "src" / "gcpsig"

#: Modules that call ``permutation_test`` without the floor guard, each with the reason it is
#: not a pre-registered verdict layer. Cite the protocol, never the directory name — that is
#: the mistake this gate was written after. The list only shrinks.
EXEMPT: Final[dict[str, str]] = {
    "controls/runners/event_set_calibration.py": (
        "§9 calibration, via its own `fast_*_permutation_test` loops. Sub-floor by design — "
        "it sweeps replicates to SET the thresholds a verdict is later read against, and is "
        "never itself reported as a verdict."
    ),
    "controls/runners/era_uniformity.py": (
        "§6.8 uniformity control, via `block_restricted_level_permutation_test`. Produces a "
        "p-value STREAM fed to a K-S test, not a reported per-window verdict."
    ),
}

#: The engine's own module — it defines the function rather than calling it as a verdict.
_ENGINE: Final = "mmd/permutation.py"


def _calls_permutation_test(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            # Any *_permutation_test, not just the shared engine. The project implements
            # its own permutation loops (`fast_linear_level_permutation_test`,
            # `block_restricted_level_permutation_test`), which draw permutations and
            # produce p-values exactly as the engine does. A walk matching only the engine's
            # name would have reported a clean roster while three such loops ran outside it.
            if name is not None and name.endswith("permutation_test"):
                return True
    return False


def _guards(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            if name == "require_prereg_permutations":
                return True
    return False


def _callers() -> dict[str, bool]:
    """Map each src module calling ``permutation_test`` to whether it also guards."""
    found: dict[str, bool] = {}
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == _ENGINE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if _calls_permutation_test(tree):
            found[rel] = _guards(tree)
    return found


def test_every_permutation_test_caller_is_guarded_or_exempt() -> None:
    """THE GATE. A new unguarded caller fails until it is guarded or explained."""
    unaccounted = [rel for rel, guarded in _callers().items() if not guarded and rel not in EXEMPT]
    assert not unaccounted, (
        "these modules call permutation_test with no B-floor guard and no exemption:\n  "
        + "\n  ".join(unaccounted)
        + "\n\nEither call require_prereg_permutations at the verdict entry point, or add an "
        "EXEMPT entry citing the protocol section that makes it not a verdict."
    )


def test_the_walk_finds_the_known_callers() -> None:
    """Power: a walk that silently matched nothing would make the gate vacuous.

    Names the two modules the 2026-08-27 round actually wired, so a refactor that moves or
    renames the call cannot quietly empty the roster — the failure mode this project has
    rediscovered more than any other.
    """
    callers = _callers()
    assert len(callers) >= 5, f"walk found only {len(callers)} callers — is it matching?"
    # The engine's three verdict callers, plus the two modules running their own loops. The
    # first roster of this gate matched only the engine's exact name and found 3, while
    # listing two exemptions for modules it could not see — a roster and an exemption list
    # that disagreed, which is the vacuity this assertion exists to catch.
    for expected in (
        "network/phase5.py",
        "alternatives/timing_archive.py",
        "supervised/test_a.py",
        "controls/runners/event_set_calibration.py",
        "controls/runners/era_uniformity.py",
    ):
        assert expected in callers, f"{expected} runs permutations and was not found"
    for guarded_module in ("network/phase5.py", "alternatives/timing_archive.py"):
        assert callers[guarded_module], f"{guarded_module} lost its B-floor guard"


def test_the_gate_catches_a_constructed_unguarded_caller(tmp_path: Path) -> None:
    """It must kill an instance of the defect it targets, not merely pass today."""
    module = ast.parse("def run():\n    return permutation_test(x, y, f, B=200)\n")
    assert _calls_permutation_test(module)
    assert not _guards(module)


def test_the_gate_accepts_a_constructed_guarded_caller() -> None:
    """The near-miss: guarded code must not trip it."""
    module = ast.parse(
        "def run(B):\n"
        "    require_prereg_permutations(B, context='x')\n"
        "    return permutation_test(x, y, f, B=B)\n"
    )
    assert _calls_permutation_test(module)
    assert _guards(module)


def test_every_exemption_cites_a_protocol_section() -> None:
    """An exemption reasoning from a directory name is the mistake that produced this gate."""
    for rel, reason in EXEMPT.items():
        assert "§" in reason, f"{rel}: exemption cites no protocol section"


def test_exempt_modules_all_still_exist() -> None:
    """A stale exemption is an exemption for nothing. The list only shrinks."""
    stale = [rel for rel in EXEMPT if not (_SRC / rel).is_file()]
    assert not stale, f"exempt modules no longer present: {stale}"
    unseen = [rel for rel in EXEMPT if rel not in _callers()]
    assert not unseen, (
        "these modules are exempted but the walk does not see them running permutations, so "
        f"the exemption protects nothing: {unseen}"
    )
