"""Every array-carrying dataclass must disable the generated ``__eq__``.

A ``@dataclass`` that holds a NumPy array and lets Python generate ``__eq__`` is broken in
a way that does not show up until someone compares one: the generated method evaluates
``self.field == other.field``, which for arrays yields an *array*, and taking its truth
value raises ``ValueError: The truth value of an array with more than one element is
ambiguous``. ``frozen=True`` compounds it — the generated ``__hash__`` hashes the field
tuple, so ``hash(obj)`` raises ``TypeError: unhashable type: 'numpy.ndarray'``. Anything
built on either (``in``, ``set``, ``dict`` keys, ``assertEqual``, ``sorted``) fails too.

There are two fixes. ``eq=False`` leaves ``object``'s identity comparison in place, and
this codebase applies it to **26 of the 28 array-carrying dataclasses the walk below finds**
(31 ``eq=False`` dataclass decorators across ``src/`` in total, counted by AST on 2026-09-16 — the
33 this sentence carried before matched no version of the source: there were 30); ``anomaly/variance_norm.py``
documents why. *This read "applied it four times" until 2026-09-08, naming four modules of
which two — ``anomaly/score.py`` and ``anomaly/scan.py``'s ``HoldoutFit`` — are not
array-carrying at all and so are outside the walk entirely. A reader sized the property's
coverage at ~5 classes when it is 27, and ``test_the_walk_finds_the_known_array_dataclasses``
pins only 3 of them, so a walk that narrowed from 27 to 4 would still pass.* A hand-written
``__eq__`` that compares the arrays properly is equally valid, and is what
``paths/window.py`` and ``acquisition/parse.py`` now use: ``eq=False`` had made ``==``,
``hash`` and ``in`` fall through to **identity**, so two instances built from byte-identical
fields compared unequal — a loud error traded for a silently wrong answer (external review
2026-08-25, finding F7). Which fix is right depends on whether comparing two instances is
meaningful; what is never right is the generated method.

``Window`` was the sole class missing *either* fix, found by external review on 2026-08-04
and latent because nothing had yet compared two windows.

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


def _is_dataclass_generated(func: Any) -> bool:
    """Whether ``func`` was synthesised by ``@dataclass`` rather than written by hand.

    ``dataclasses`` builds its methods with ``exec``, so the resulting code object carries
    ``co_filename == "<string>"``; a hand-written method carries its real source path. This
    is the discriminator the property actually needs — see the test below for why the
    cheaper "is ``__eq__`` absent?" check was wrong.
    """
    code = getattr(func, "__code__", None)
    return code is not None and code.co_filename == "<string>"


@pytest.mark.parametrize(
    "name,cls", _array_carrying_dataclasses(), ids=[n for n, _ in _array_carrying_dataclasses()]
)
def test_array_dataclasses_disable_generated_equality(name: str, cls: type[Any]) -> None:
    """No array-carrying dataclass may use the ``@dataclass``-**generated** ``__eq__``.

    Two ways to satisfy it: ``eq=False`` (the machinery injects nothing and comparison falls
    through to ``object``'s identity), or a hand-written ``__eq__`` that compares the arrays
    properly. Both are legitimate, and this docstring said so from the start — but until
    2026-08-25 the assertion read ``"__eq__" not in vars(cls)``, which **fails** for the
    hand-written case it claimed to allow. That is this file's own §2.1 defect: the body
    asserted something narrower than the name and the docstring promised, and it surfaced
    when ``Window`` and ``RawDayData`` gained real value equality (review finding F7 —
    ``eq=False`` had left ``==``, ``hash`` and ``in`` silently using identity, so two windows
    built from byte-identical fields compared unequal).

    The check is now on *provenance* rather than presence, and the hand-written alternative
    is no longer taken on trust: :func:`test_hand_written_equality_is_correct` exercises it.
    """
    eq = vars(cls).get("__eq__")
    assert eq is None or not _is_dataclass_generated(eq), (
        f"{name} carries a NumPy array field but lets @dataclass generate __eq__. "
        f"Comparing two instances raises ValueError on ambiguous array truth, and if the "
        f"class is frozen, hash() raises TypeError. Add eq=False, as "
        f"anomaly/variance_norm.py does and documents — or hand-write __eq__ and register a "
        f"factory in _HANDWRITTEN_EQ_FACTORIES so it is exercised."
    )


def _two_equal_windows_and_a_different_one() -> tuple[Any, Any, Any]:
    from datetime import datetime, timezone

    from gcpsig.paths.window import Window

    sums = np.full((4, 2), 100.0, dtype=np.float32)
    sums[1, 0] = np.nan  # a null trial is part of a window's identity
    common: dict[str, Any] = {
        "t_start": datetime(2020, 1, 1, tzinfo=timezone.utc),
        "duration_seconds": 4,
        "egg_ids": (1, 2),
        "valid_mask": np.ones((4, 2), dtype=bool),
    }
    other = sums.copy()
    other[0, 0] = 99.0
    return (
        Window(trial_sums=sums.copy(), **common),
        Window(trial_sums=sums.copy(), **common),
        Window(trial_sums=other, **common),
    )


def _two_equal_days_and_a_different_one() -> tuple[Any, Any, Any]:
    from datetime import date

    from gcpsig.acquisition.parse import RawDayData

    sums = np.full((3, 2), 100.0, dtype=np.float32)
    sums[1, 0] = np.nan
    common: dict[str, Any] = {
        "day": date(2020, 1, 1),
        "start_unix": 1_577_836_800,
        "end_unix": 1_577_836_802,
        "seconds_of_data": 3,
        "egg_ids": (1, 2),
        "timestamps": np.arange(1_577_836_800, 1_577_836_803, dtype=np.int64),
        "day_type": "short",
        "null_count": 1,
    }
    other = sums.copy()
    other[0, 0] = 99.0
    return (
        RawDayData(trial_sums=sums.copy(), **common),
        RawDayData(trial_sums=sums.copy(), **common),
        RawDayData(trial_sums=other, **common),
    )


#: A hand-written ``__eq__`` is a legitimate alternative to ``eq=False`` — but only if it
#: works, and the array fields are exactly where it is easy to get wrong. Each class that
#: hand-writes one owes a factory returning ``(a, b, c)`` with ``a == b`` and ``a != c``.
_HANDWRITTEN_EQ_FACTORIES: dict[str, Any] = {
    "gcpsig.paths.window.Window": _two_equal_windows_and_a_different_one,
    "gcpsig.acquisition.parse.RawDayData": _two_equal_days_and_a_different_one,
}


def test_every_hand_written_equality_is_registered() -> None:
    """Guard the guard: a new hand-written ``__eq__`` must not slip past unexercised."""
    unregistered = [
        name
        for name, cls in _array_carrying_dataclasses()
        if (eq := vars(cls).get("__eq__")) is not None
        and not _is_dataclass_generated(eq)
        and name not in _HANDWRITTEN_EQ_FACTORIES
    ]
    assert not unregistered, (
        f"{unregistered} hand-write __eq__ but have no factory in "
        f"_HANDWRITTEN_EQ_FACTORIES, so nothing checks that it works. Add one."
    )


@pytest.mark.parametrize("name", sorted(_HANDWRITTEN_EQ_FACTORIES))
def test_hand_written_equality_is_correct(name: str) -> None:
    """The hand-written path must do what ``eq=False`` avoided *and* be right.

    Three properties, all of which the generated ``__eq__`` fails: comparison returns a
    plain ``bool`` rather than an array, equal content compares equal (with ``NaN`` in the
    same cells — a null trial is content, so plain ``array_equal`` would say otherwise), and
    differing content compares unequal. Hashing is checked where the class is frozen, since
    that is the other half of what ``frozen=True`` promises.
    """
    a, b, c = _HANDWRITTEN_EQ_FACTORIES[name]()
    assert isinstance(a == b, bool), f"{name}.__eq__ returned a non-bool — an array leaked"
    assert a == b, f"{name}: byte-identical instances compare unequal"
    assert a != c, f"{name}: differing content compares equal"
    assert (a == "not one of these") is False, f"{name}: compares equal to an unrelated type"
    if dataclasses.is_dataclass(type(a)) and getattr(type(a), "__hash__", None) is not None:
        assert hash(a) == hash(b), f"{name}: equal instances hash differently"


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


# --------------------------------------------- field coverage (found 2026-09-08, seams lens)
#
# `test_hand_written_equality_is_correct` varies ONE field, so it certifies that `__eq__`
# works — not that it looks at everything. Both fields `Window` gained in `40d38a7`
# (`roster_egg_ids`, `out_of_bound_excluded`) were omitted from `__eq__` and this file passed
# throughout: a window whose §6.9.4 missing-trial denominator was 2 compared equal to one whose
# denominator was 10, and `w.without_out_of_bound()` — the §8 sensitivity arm — compared equal
# to `w` whenever no trial was flagged. A field-addition defect needs a field-addition check.


def _compared_fields(cls: type[Any]) -> set[str]:
    """Field names the class's own ``__eq__`` reads off ``self``.

    Source inspection, not behaviour: a behavioural probe would have to synthesise a
    distinguishing value for every field type, and the failure this catches is a field the
    method never mentions.
    """
    import inspect
    import re

    source = inspect.getsource(vars(cls)["__eq__"])
    return {f.name for f in dataclasses.fields(cls) if re.search(rf"\bself\.{f.name}\b", source)}


@pytest.mark.parametrize("name", sorted(_HANDWRITTEN_EQ_FACTORIES))
def test_hand_written_equality_compares_every_field(name: str) -> None:
    """Every declared field is read by ``__eq__``, so a new one fails here on arrival.

    A field deliberately outside identity is possible in principle — a cache, a debug handle —
    and this is the assertion that forces the exclusion to be argued rather than forgotten.
    Exclude one by naming it here with the reason; there are none today.
    """
    module_name, _, class_name = name.rpartition(".")
    cls = getattr(importlib.import_module(module_name), class_name)
    declared = {f.name for f in dataclasses.fields(cls)}
    missing = declared - _compared_fields(cls)
    assert not missing, (
        f"{name}.__eq__ never reads {sorted(missing)}, so two instances differing only in "
        f"those fields compare equal. Add them, or record here why they are outside identity."
    )
