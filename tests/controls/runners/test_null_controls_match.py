"""The §6.8.1 and §6.8.2 null controls match by §4.5 alone: what the outcome report states of them.

§10's §7.8-D2 bullet (amendment 2026-12-06, fourth entry): where the era check adopts the
era-augmented match, "The §6.8.1 and §6.8.2 controls are not re-run under it ... The report states
that they calibrated the unrestricted match." The report states it
(:data:`gcpsig.supervised.main_set_outcome.NULL_CONTROLS_UNRESTRICTED_MATCH`, through
:func:`~gcpsig.supervised.main_set_outcome.compose_outcome_report`, whose test is
``tests/supervised/test_main_set_outcome.py``'s ``TestTheEraDecision``). The statement is true only
while neither control's §4.5 match takes an epoch; this holds the code to it.

Oracle: the call sites, enumerated from the source (``ast``): every call of ``match_contrast`` or
``match_window`` in the two controls' modules and their drivers passes no ``epochs``. Positive
controls: the enumeration finds the four call sites the modules have, and on Phase 3's driver,
whose matches take the era epochs, it finds the keyword passed, so it can see one. The fourth,
:func:`gcpsig.controls.runners.shuffled_event.first_placement`, is §7.8-D2's enumeration of an
event's placement alone (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint case
(option C), amendment 2026-12-10, third entry): it matches as the placement's own draw does, with no
epoch.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CONTROLS = (
    ROOT / "src" / "gcpsig" / "controls" / "runners" / "pseudorandom_substrate.py",
    ROOT / "src" / "gcpsig" / "controls" / "runners" / "shuffled_event.py",
    ROOT / "scripts" / "study1_pseudorandom_control.py",
    ROOT / "scripts" / "study1_shuffled_event_control.py",
)
MATCHERS = frozenset({"match_contrast", "match_window"})


def _match_calls(path: Path) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else None
            if isinstance(node.func, ast.Name):
                name = node.func.id
            if name in MATCHERS:
                calls.append(node)
    return calls


def _passes_epochs(call: ast.Call) -> bool:
    return any(k.arg == "epochs" or k.arg is None for k in call.keywords)


def test_the_controls_have_their_four_match_calls() -> None:
    """The placement's draw and :func:`~gcpsig.controls.runners.shuffled_event.first_placement`
    in ``shuffled_event.py``; two in ``pseudorandom_substrate.py``."""
    counts = {path.name: len(_match_calls(path)) for path in CONTROLS}
    assert counts == {
        "pseudorandom_substrate.py": 2,
        "shuffled_event.py": 2,
        "study1_pseudorandom_control.py": 0,
        "study1_shuffled_event_control.py": 0,
    }


@pytest.mark.parametrize("path", CONTROLS, ids=lambda p: p.name)
def test_no_control_match_takes_an_epoch(path: Path) -> None:
    """A ``**kwargs`` splat counts as passing one: it could."""
    assert [ast.unparse(c)[:80] for c in _match_calls(path) if _passes_epochs(c)] == []


def test_the_enumeration_sees_an_epoch_passed() -> None:
    driver = ROOT / "src" / "gcpsig" / "supervised" / "phase3" / "driver.py"
    calls = _match_calls(driver)
    assert calls and all(_passes_epochs(c) for c in calls)
