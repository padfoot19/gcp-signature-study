"""Every array-carrying dataclass must disable the generated ``__eq__``.

A ``@dataclass`` that holds a NumPy array and lets Python generate ``__eq__`` is broken in
a way that does not show up until someone compares one: the generated method evaluates
``self.field == other.field``, which for arrays yields an *array*, and taking its truth
value raises ``ValueError: The truth value of an array with more than one element is
ambiguous``. ``frozen=True`` compounds it — the generated ``__hash__`` hashes the field
tuple, so ``hash(obj)`` raises ``TypeError: unhashable type: 'numpy.ndarray'``. Anything
built on either (``in``, ``set``, ``dict`` keys, ``assertEqual``, ``sorted``) fails too.

The fix is ``eq=False``, and this codebase already applied it four times —
``anomaly/variance_norm.py``, ``anomaly/scan.py`` (twice) and ``anomaly/score.py``, the
first of which documents why. ``paths/window.py``'s ``Window`` was the sole omission,
found by external review on 2026-08-04 and latent because nothing had yet compared two
windows.

**Why this test is roster-driven rather than a case for ``Window``.** Pinning the one
instance would leave the next array-carrying dataclass free to repeat it, and the defect
is invisible until exercised — four correct siblings did not stop the fifth from being
wrong. This walks every dataclass the package defines and checks the property directly,
so a new one that forgets fails here without anyone remembering to add a test.
"""

from __future__ import annotations

import dataclasses
import importlib
import pkgutil
from typing import Any

import numpy as np
import pytest

import gcpsig

#: Modules that cannot be imported without optional or heavy extras. Empty today; kept as
#: the documented place to record a skip rather than silently narrowing the walk.
_UNIMPORTABLE: frozenset[str] = frozenset()


def _all_modules() -> list[str]:
    """Every importable module under ``gcpsig``.

    Walks the package rather than taking a hand-written list: a hand-written list is the
    thing that goes stale, and staleness here silently shrinks the property's coverage.
    """
    found = [gcpsig.__name__]
    for info in pkgutil.walk_packages(gcpsig.__path__, prefix=f"{gcpsig.__name__}."):
        if info.name not in _UNIMPORTABLE:
            found.append(info.name)
    return sorted(found)


def _array_carrying_dataclasses() -> list[tuple[str, type[Any]]]:
    """Return ``(qualified_name, cls)`` for each dataclass holding an ambiguous-truth field.

    Detection is by *annotation text*, not by instantiating and inspecting values: these
    classes generally cannot be constructed without real data, and the annotation is what
    the dataclass machinery keys ``__eq__`` generation off anyway.
    """
    seen: dict[str, type[Any]] = {}
    for module_name in _all_modules():
        try:
            module = importlib.import_module(module_name)
        except Exception as exc:  # pragma: no cover - reported, never silently skipped
            pytest.fail(f"{module_name} could not be imported: {exc!r}")
        for attr in vars(module).values():
            if not (isinstance(attr, type) and dataclasses.is_dataclass(attr)):
                continue
            if not attr.__module__.startswith("gcpsig"):
                continue  # re-exported from elsewhere; owned by its defining module
            fields = dataclasses.fields(attr)
            if any(_has_ambiguous_truth(f.type) for f in fields):
                seen[f"{attr.__module__}.{attr.__qualname__}"] = attr
    return sorted(seen.items())


#: Type names whose ``==`` returns a container rather than a bool, so a generated
#: ``__eq__`` raises on its truth value. NumPy arrays are the obvious case; **pandas
#: objects are the same hazard** and were nearly missed — ``anomaly/scan.py``'s
#: ``ScanResult`` carries a ``DataFrame``, not an array, and a NumPy-only check found
#: only 2 of the classes this property covers.
_AMBIGUOUS_TRUTH = ("NDArray", "np.ndarray", "numpy.ndarray", "pd.DataFrame", "pd.Series")


def _has_ambiguous_truth(annotation: Any) -> bool:
    """True when the annotation names a type whose ``==`` yields a container.

    Transitive containment is deliberately NOT flagged: a dataclass holding another
    dataclass that already sets ``eq=False`` compares it by identity, which returns a
    plain bool and is safe. Flagging those would make the property fire on classes that
    are correct, and a check that cries wolf gets suppressed.
    """
    text = annotation if isinstance(annotation, str) else getattr(annotation, "__name__", "")
    return any(marker in str(text) for marker in _AMBIGUOUS_TRUTH)


def test_the_walk_finds_the_known_array_dataclasses() -> None:
    """Guard the guard: if the walk finds nothing, the test below passes vacuously."""
    found = dict(_array_carrying_dataclasses())
    for expected in (
        "gcpsig.paths.window.Window",  # NDArray fields — the 2026-08-04 omission
        "gcpsig.anomaly.variance_norm.VarianceNormState",  # NDArray fields
        "gcpsig.anomaly.scan.ScanResult",  # pandas DataFrame — same hazard, not an array
    ):
        assert expected in found, (
            f"{expected} not discovered — the walk narrowed. This guard exists because the "
            f"first version of _has_ambiguous_truth checked NumPy only and silently covered "
            f"2 classes instead of all of them."
        )


@pytest.mark.parametrize(
    "name,cls", _array_carrying_dataclasses(), ids=[n for n, _ in _array_carrying_dataclasses()]
)
def test_array_dataclasses_disable_generated_equality(name: str, cls: type[Any]) -> None:
    """``eq=False``, so ``__eq__`` is object identity rather than an ambiguous array truth.

    Tested as "the class does not define ``__eq__`` in its own namespace", which is exactly
    what ``eq=False`` produces — the dataclass machinery simply does not inject one, and
    comparison falls through to ``object``'s identity. That is a more direct statement of
    the property than reading the decorator text, and it also passes for a class that
    hand-writes a correct ``__eq__``, which is a legitimate alternative.
    """
    assert "__eq__" not in vars(cls), (
        f"{name} carries a NumPy array field but lets @dataclass generate __eq__. "
        f"Comparing two instances raises ValueError on ambiguous array truth, and if the "
        f"class is frozen, hash() raises TypeError. Add eq=False, as "
        f"anomaly/variance_norm.py does and documents."
    )


def test_the_failure_mode_is_real_not_theoretical() -> None:
    """Demonstrate what ``eq=False`` prevents, so the rule is not taken on faith.

    Builds a throwaway dataclass *without* ``eq=False`` and shows both failures. If a
    future NumPy makes array equality scalar-truthy, this test fails and the rule above
    can be revisited on evidence rather than repealed on a hunch.
    """

    @dataclasses.dataclass(frozen=True)
    class Bad:
        values: Any

    left, right = Bad(np.zeros(3)), Bad(np.zeros(3))
    with pytest.raises(ValueError, match="truth value of an array"):
        _ = left == right
    with pytest.raises(TypeError, match="unhashable"):
        hash(left)
