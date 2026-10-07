"""Phase 3 — supervised tests on event vs matched-baseline paths.

Implements the four pre-registered Phase 3 tests
(``docs/pre_registration.md`` §§6.1–6.4):

- :func:`run_test_a_on_features` (Test A) — primary truncated-signature MMD on the §5.1
  sub-path features; :func:`run_test_a` is its whole-window ``m = 1`` echo, descriptive only.
- :func:`run_test_b` (Test B) — level-decomposed MMD with
  max-statistic FWER across signature levels.
- :func:`run_test_c` (Test C) — signature-feature classification
  under nested cross-validation.
- :func:`run_test_d` (Test D) — window-robustness perturbation
  analysis: re-runs Test A under 12 boundary perturbations and
  reports p-value-band consistency.

**Test E was removed from the protocol** by the 2026-06-01
amendment (§6.5): the May–Spottiswoode experimenter disparity is not
established on the statistic that bears on it, and a salience- or
order-ranked test would be a new researcher degree of freedom (the
reasons as amended 2026-10-07, fourth entry, carrying decision D4;
the earlier "mechanism assumption" reason is retracted). §6.5 states the positive
fact that "no experimenter-conditioned statistic is computed", so
``test_e.py`` and its exports were deleted on 2026-08-05 to make
that true of the code as well as the document. It had survived the
amendment as importable dead code — ``from gcpsig.supervised import
run_test_e`` still returned a working callable computing the
removed Δ = MMD²_Nelson − MMD²_other statistic — while this
docstring claimed it "lands in the next chunk". Found by external
review; see ``docs/pre_registration.md`` §6.5 and §13.

By construction this module **uses event labels** — that is the
defining boundary between Phase 3 and Phase 4 (anomaly,
blinded). The structural blinding rule (CLAUDE.md "Do-not list")
applies to ``gcpsig.anomaly``, not to this module: nothing here
should be imported by anything reachable from ``gcpsig.anomaly``,
but this module is free to import the event registry once it
exists.

References
----------
- ``docs/pre_registration.md`` §§6.1–6.2.
- ``docs/phase3_diagnostics.md``.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
    from gcpsig.supervised.combination import (
        Corroboration,
        FinalStatus,
        Verdict,
        Zone,
        combined_verdict,
        corroboration_class,
        final_verdict,
        zone_of,
    )
    from gcpsig.supervised.test_a import (
        LOCKED_WINDOW_SIZES_SECONDS,
        KernelName,
        TestAResult,
        run_test_a,
        run_test_a_on_features,
    )
    from gcpsig.supervised.test_b import TestBResult, run_test_b, run_test_b_on_features
    from gcpsig.supervised.test_c import (
        LOGISTIC_C_GRID,
        TestCResult,
        run_test_c,
        run_test_c_on_features,
    )
    from gcpsig.supervised.test_d import (
        PERTURBATION_LABELS,
        PValueBand,
        TestDResult,
        run_test_d,
    )

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "Corroboration": ("combination", "Corroboration"),
    "PValueBand": ("test_d", "PValueBand"),
    "FinalStatus": ("combination", "FinalStatus"),
    "KernelName": ("test_a", "KernelName"),
    "LOCKED_WINDOW_SIZES_SECONDS": ("test_a", "LOCKED_WINDOW_SIZES_SECONDS"),
    "LOGISTIC_C_GRID": ("test_c", "LOGISTIC_C_GRID"),
    "PERTURBATION_LABELS": ("test_d", "PERTURBATION_LABELS"),
    "TestAResult": ("test_a", "TestAResult"),
    "TestBResult": ("test_b", "TestBResult"),
    "TestCResult": ("test_c", "TestCResult"),
    "TestDResult": ("test_d", "TestDResult"),
    "Verdict": ("combination", "Verdict"),
    "Zone": ("combination", "Zone"),
    "combined_verdict": ("combination", "combined_verdict"),
    "corroboration_class": ("combination", "corroboration_class"),
    "final_verdict": ("combination", "final_verdict"),
    "run_test_a": ("test_a", "run_test_a"),
    "run_test_a_on_features": ("test_a", "run_test_a_on_features"),
    "run_test_b": ("test_b", "run_test_b"),
    "run_test_b_on_features": ("test_b", "run_test_b_on_features"),
    "run_test_c": ("test_c", "run_test_c"),
    "run_test_c_on_features": ("test_c", "run_test_c_on_features"),
    "run_test_d": ("test_d", "run_test_d"),
    "zone_of": ("combination", "zone_of"),
}


def __getattr__(name: str) -> Any:
    """Resolve a re-export on first access, then cache it in the module globals (PEP 562)."""
    try:
        module, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(importlib.import_module(f".{module}", __name__), attribute)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Keep tab-completion and ``dir()`` working despite the lazy resolution."""
    return sorted(__all__)


__all__ = [
    "LOCKED_WINDOW_SIZES_SECONDS",
    "LOGISTIC_C_GRID",
    "PERTURBATION_LABELS",
    "Corroboration",
    "FinalStatus",
    "KernelName",
    "PValueBand",
    "TestAResult",
    "TestBResult",
    "TestCResult",
    "TestDResult",
    "Verdict",
    "Zone",
    "combined_verdict",
    "corroboration_class",
    "final_verdict",
    "run_test_a",
    "run_test_a_on_features",
    "run_test_b",
    "run_test_b_on_features",
    "run_test_c",
    "run_test_c_on_features",
    "run_test_d",
    "zone_of",
]
