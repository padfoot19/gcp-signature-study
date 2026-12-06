"""Module-level frozen-dataclass singletons must actually be immutable.

Why this test and not fifty-nine others
---------------------------------------
The mutation campaign flips ``frozen=True`` to ``frozen=False`` on every dataclass
in the project. **59 of those flips survive the entire test suite** — no test
anywhere notices that a frozen dataclass stopped being frozen.

Most of that is not worth closing. A dataclass constructed per call and thrown
away is unaffected by ``frozen``: nothing mutates it, so unfreezing it changes no
observable behaviour, and the mutant is equivalent in every sense that matters.
Writing fifty-nine ``pytest.raises(FrozenInstanceError)`` tests would raise the
kill rate by four points while adding no ability to detect a real defect — which
is precisely the ornamental testing this audit exists to find, so it is not done.

The exception is a dataclass instantiated **once at module level and shared**.
There, ``frozen`` is load-bearing: every caller holds the same object, so a single
stray attribute assignment silently rewrites a pre-committed definition for the
rest of the process, and the next reader sees the corrupted value with no error
and no trace. Two of the seven are named directly in
``docs/commitment_registry.yaml`` — ``FROZEN_ROSTER_EPOCHS``
(``s2-07c-roster-epoch-boundaries``) and ``HUMAN_IMPACT_VS_ATTENTION``
(``s2-r3-family-contrasts``) — and the rest are the frozen contrast definitions
and the dedup-key config.

The census is discovered by AST rather than listed, so a new shared artifact whose
class someone forgot to freeze fails this test on arrival rather than joining the
survivor pile.
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"


def _frozen_dataclass_names(tree: ast.Module) -> set[str]:
    """Classes in this module carrying ``@dataclass(frozen=True)``."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and any(
                kw.arg == "frozen" and isinstance(kw.value, ast.Constant) and kw.value.value
                for kw in dec.keywords
            ):
                out.add(node.name)
    return out


def _dataclass_names(tree: ast.Module) -> set[str]:
    """Every class decorated with ``dataclass``, frozen or not."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for dec in node.decorator_list:
            name = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(name, ast.Name) and name.id == "dataclass":
                out.add(node.name)
            elif isinstance(name, ast.Attribute) and name.attr == "dataclass":
                out.add(node.name)
    return out


def _singletons() -> list[tuple[str, str, str]]:
    """``(module, constant, class)`` for every module-level dataclass singleton.

    A singleton is an UPPER_CASE module-level assignment whose value is a direct
    call to a dataclass defined in the same module. Deliberately syntactic: it
    needs no imports, so a module that cannot be imported in this environment is
    still censused rather than silently skipped.
    """
    found: list[tuple[str, str, str]] = []
    for path in sorted(SRC.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover - would fail collection anyway
            continue
        classes = _dataclass_names(tree)
        if not classes:
            continue
        module = path.relative_to(SRC).with_suffix("").as_posix().replace("/", ".")
        target: ast.expr
        value: ast.expr | None
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
            elif isinstance(node, ast.AnnAssign):
                target, value = node.target, node.value
            else:
                continue
            if (
                isinstance(target, ast.Name)
                and target.id.isupper()
                and isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id in classes
            ):
                found.append((module, target.id, value.func.id))
    return found


SINGLETONS = _singletons()


def test_the_census_finds_study_one_s_artifacts() -> None:
    """Guard against a discovery bug turning this file into a no-op, on Study 1's artifacts.

    A census-driven test that silently finds nothing passes forever. The original pin named two
    Study 2 artifacts, and it moved to a private test file with them on 2026-12-06 (the repository
    split, step 1). These are Study 1's: §11 check 1's empty correspondence in
    ``acquisition.reproduction`` and the genuineness validation's two-stage count, each a
    module-level singleton by construction. (Phase 5's ``PHASE5_NOT_RUN`` was the first of the two
    until 2026-12-06, when the code only its own tests used was deleted; the pin moved with it.)
    """
    names = {name for _, name, _ in SINGLETONS}
    assert "NO_DIFFERENCES" in names
    assert "TWO_STAGE" in names


@pytest.mark.parametrize(("module", "const", "cls"), SINGLETONS, ids=lambda v: str(v))
def test_shared_artifacts_are_immutable(module: str, const: str, cls: str) -> None:
    obj = getattr(importlib.import_module(module), const)
    assert dataclasses.is_dataclass(obj), f"{module}.{const} is not a dataclass instance"
    # `__dataclass_params__` is a CPython implementation detail and is absent from
    # typeshed's DataclassInstance protocol, so this does not type-check even though
    # is_dataclass() has narrowed obj. Reading the flag is deliberate: the behavioural
    # alternative (setattr and expect FrozenInstanceError) would MUTATE a module-level
    # singleton for every later test in the session if the class turned out unfrozen —
    # which is precisely the failure this test exists to detect.
    params = obj.__dataclass_params__  # type: ignore[union-attr]
    assert params.frozen, (
        f"{module}.{const} is a shared module-level singleton, so its class {cls} must be "
        "frozen: one caller assigning to a field would rewrite it for every other caller, "
        "silently and without a traceback"
    )
    fields = dataclasses.fields(obj)
    assert fields, f"{module}.{const} has no fields to protect"
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, fields[0].name, getattr(obj, fields[0].name))
