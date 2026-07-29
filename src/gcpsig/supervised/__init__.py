"""Phase 3 — supervised tests on event vs matched-baseline paths.

Implements the five pre-registered Phase 3 tests
(``docs/pre_registration.md`` §§6.1–6.5):

- :func:`run_test_a` (Test A) — primary truncated-signature MMD.
- :func:`run_test_b` (Test B) — level-decomposed MMD with
  max-statistic FWER across signature levels.
- :func:`run_test_d` (Test D) — window-robustness perturbation
  analysis: re-runs Test A under 12 boundary perturbations and
  reports decision-zone consistency.

Test E (experimenter selection) lands in the next chunk. Test C
(signature feature classification) is independent of the MMD
harness and lands last.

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
    DecisionZone,
    TestDResult,
    run_test_d,
)
from gcpsig.supervised.test_e import (
    POWER_ALPHA,
    POWER_THRESHOLD,
    TestEEventInput,
    TestEInterpretation,
    TestEResult,
    run_test_e,
)

__all__ = [
    "LOCKED_WINDOW_SIZES_SECONDS",
    "LOGISTIC_C_GRID",
    "PERTURBATION_LABELS",
    "POWER_ALPHA",
    "POWER_THRESHOLD",
    "Corroboration",
    "DecisionZone",
    "FinalStatus",
    "KernelName",
    "TestAResult",
    "TestBResult",
    "TestCResult",
    "TestDResult",
    "TestEEventInput",
    "TestEInterpretation",
    "TestEResult",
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
    "run_test_e",
    "zone_of",
]
