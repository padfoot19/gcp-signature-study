"""The lazy-package export invariant, for **every** lazy package rather than two of them.

``scripts/make_init_lazy.py`` generates each ``__init__.py`` with a ``_EXPORTS`` map (module →
names, read by ``__getattr__``) and a written-out ``__all__``. ``gcpsig/audit/__init__.py``
records why the second list is not ``sorted(_EXPORTS)``: *"ruff and mypy read ``__all__``
statically … So the drift is closed by a test, not by construction."*

**That test existed for two packages.** ``tests/audit/test_commitment_registry.py`` covered
``gcpsig.audit`` and ``tests/acquisition/test_registry.py`` covered ``gcpsig.acquisition``,
whose own docstring is the finding restated: *"the drift guard existed for one package and
``acquisition`` was not it … The rule was written once and applied to one package."* Sixteen
packages, including ``study2.gdelt.l2``, still had none when the l2/ chunk-2 reuse lens (R6)
counted them — and the drift has already happened once, in the package that *did* have the
guard: round 1 added two CI gates to ``_EXPORTS`` and left ``__all__`` at ten names, so
``dir()`` and ``import *`` could not see the package's main product.

What each direction costs, which is why both are asserted:

* a name in ``_EXPORTS`` only — ``dir()`` and ``from … import *`` do not see it, and ruff's
  re-export analysis calls the underlying import unused;
* a name in ``__all__`` only — ``from … import *`` raises ``AttributeError`` out of
  ``__getattr__``, at import time, for every consumer.
"""

from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType

import pytest

import gcpsig


def _lazy_packages() -> list[str]:
    """Every package under ``gcpsig`` whose ``__init__`` defines ``_EXPORTS``.

    Discovered by walking the installed tree, not listed: a package added later is covered
    without editing this file, which is the failure mode the test exists to close.
    """
    found: list[str] = []
    for info in pkgutil.walk_packages(gcpsig.__path__, prefix="gcpsig."):
        if not info.ispkg:
            continue
        module = importlib.import_module(info.name)
        if hasattr(module, "_EXPORTS"):
            found.append(info.name)
    return sorted(found)


LAZY_PACKAGES = _lazy_packages()


def test_the_discovery_found_study_one_s_packages() -> None:
    """A parametrisation over an empty list passes vacuously — so pin the floor and two members.

    The count is a floor, not an equality: adding a lazy package must not fail this test, it
    must gain coverage from it. Eight is Study 1's and the shared code's count (acquisition,
    anomaly, audit, controls, controls.runners, mmd, paths, supervised). Until 2026-12-06 the
    floor was 18 and counted the second study's packages too; that pin moved to a private test
    file with them (the repository split, step 1).
    """
    assert len(LAZY_PACKAGES) >= 8, LAZY_PACKAGES
    assert "gcpsig.acquisition" in LAZY_PACKAGES
    assert "gcpsig.audit" in LAZY_PACKAGES


@pytest.mark.parametrize("name", LAZY_PACKAGES)
def test_the_two_export_rosters_agree(name: str) -> None:
    """``set(__all__) == set(_EXPORTS)``, the invariant the generator establishes."""
    package: ModuleType = importlib.import_module(name)
    exports = set(package._EXPORTS)
    declared = set(package.__all__)
    assert declared - exports == set(), f"{name}: in __all__ but not _EXPORTS (import * raises)"
    assert exports - declared == set(), f"{name}: in _EXPORTS but not __all__ (invisible)"


@pytest.mark.parametrize("name", LAZY_PACKAGES)
def test_every_declared_name_actually_resolves(name: str) -> None:
    """The lists can agree with each other and both be wrong about the submodule.

    ``_EXPORTS`` maps a name to the module it lives in; a rename on the other side leaves both
    rosters consistent and ``__getattr__`` raising. This is the check the two bespoke tests did
    not make.

    ``getattr`` **is** the assertion here — it raises ``AttributeError`` when the roster lies —
    so the only thing asserted explicitly is that the loop had something to do. An
    ``assert getattr(...) is not None`` would be worse than nothing: a legitimately ``None``
    export would fail it, and ``or True`` would make it unfailable.
    """
    package: ModuleType = importlib.import_module(name)
    assert package.__all__, f"{name}: empty __all__, so this test would pass vacuously"
    for attr in package.__all__:
        getattr(package, attr)
