"""Phase 6 control runners (§6.8) and calibration runners (§9).

Each runner is a thin layer above the substrate-and-utility primitives
in :mod:`gcpsig.controls.synthetic` and
:mod:`gcpsig.controls.calibration_utils`: it composes them into a single
end-to-end calibration step whose output is a structured result that can
be written to a verdict file (see :mod:`gcpsig.controls.runners._verdict`), meant to accompany
``configs/registered.yaml`` at OSF lock-in. Whether the verdicts are committed is an open decision:
``results/`` is gitignored (``_verdict``'s docstring).

The runners (this listed four as the chunk "will hold"; claims lens C6, 2026-09-25):

* :mod:`uniformity` — the §6.8.1 / §6.8.2 K–S uniformity controls (Test-A and Phase-5 arms).
* :mod:`event_set_calibration` — §6.8.7's set-level replication, which carries §9.1, §9.2 and
  §6.8.3 as amended, and the set-level §6.8(v) Outcome-8 control.
* :mod:`power_sweep` — the legacy per-small-set forms of §9.1 / §9.2 / §6.8.3, and the per-window
  §6.8(v) construction check; neither gates lock-in (seams lens S5, 2026-09-24).
* :mod:`xor_ablation` — the §6.8.4 XOR ablation.
* :mod:`phase4_enrichment_control` — the §6.8.5 Phase-4 enrichment control.
* :mod:`phase4_anomaly_scan` — the Phase-4 run: the scan, then the §6.6 event-aggregated test,
  and its verdict writer. (``block_length``, §9.3's block-bootstrap block length, was removed
  with §9.3's retirement by amendment 2026-09-25, fifth entry.)
* :mod:`level_locus_verification`, :mod:`level_locus_persistence_verification`,
  :mod:`lag_structure_verification` — the pre-committed verifications of §7.6's directional rule,
  its persistence conjunct and §7.8-C2's lag reading; :mod:`era_uniformity` — the §7.8-D2 era
  harness. The lock-in gate reads none of them (review, chunk 5, claims C6; this called them the
  "§6.8.x verification runners").
* :mod:`aggregator` — the lock-in gate over the §6.8 and §9 verdicts; :mod:`_verdict` — the
  envelope.

References
----------
- ``docs/pre_registration.md`` §6.8 (Phase 6 controls), §9 (calibration
  steps), §10 (contingencies for calibration failure).
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
    from gcpsig.controls.runners._verdict import (
        VERDICT_SCHEMA_VERSION,
        VerdictPayload,
        write_verdict,
    )
    from gcpsig.controls.runners.aggregator import (
        KNOWN_CONTROL_IDS,
        PREREGISTERED_DEFAULTS,
        SEVERITY_BLOCKING,
        SEVERITY_REFUSAL,
        SEVERITY_WARNING,
        LockInVerdict,
        aggregate_verdicts,
    )
    from gcpsig.controls.runners.genuineness_validation import (
        GenuinenessValidationResult,
        ValidationPlan,
        run_genuineness_validation,
        write_genuineness_validation_verdict,
    )
    from gcpsig.controls.runners.phase4_anomaly_scan import (
        Phase4AnomalyScanResult,
        run_phase4_anomaly_scan,
        write_phase4_anomaly_scan_verdict,
    )
    from gcpsig.controls.runners.phase4_enrichment_control import (
        CONTROL_ID as PHASE4_ENRICHMENT_CONTROL_ID,
    )
    from gcpsig.controls.runners.phase4_enrichment_control import (
        DiurnalityResult,
        Phase4EnrichmentControlResult,
        PositiveControlResult,
        TypeIResult,
        run_phase4_enrichment_control,
        write_phase4_enrichment_control_verdict,
    )
    from gcpsig.controls.runners.power_sweep import (
        OUTCOME8_CONTROL_ID,
        Outcome8ControlResult,
        PowerSweepResult,
        run_outcome8_control,
        run_power_sweep,
        write_outcome8_control_verdict,
        write_power_sweep_verdict,
    )
    from gcpsig.controls.runners.uniformity import (
        UniformityResult,
        run_pseudorandom_control,
        run_shuffled_event_control,
        write_uniformity_verdict,
    )
    from gcpsig.controls.runners.xor_ablation import (
        XorAblationResult,
        run_xor_ablation,
        write_xor_ablation_verdict,
    )

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "DiurnalityResult": ("phase4_enrichment_control", "DiurnalityResult"),
    "KNOWN_CONTROL_IDS": ("aggregator", "KNOWN_CONTROL_IDS"),
    "LockInVerdict": ("aggregator", "LockInVerdict"),
    "OUTCOME8_CONTROL_ID": ("power_sweep", "OUTCOME8_CONTROL_ID"),
    "Outcome8ControlResult": ("power_sweep", "Outcome8ControlResult"),
    "PHASE4_ENRICHMENT_CONTROL_ID": ("phase4_enrichment_control", "CONTROL_ID"),
    "PREREGISTERED_DEFAULTS": ("aggregator", "PREREGISTERED_DEFAULTS"),
    "Phase4AnomalyScanResult": ("phase4_anomaly_scan", "Phase4AnomalyScanResult"),
    "Phase4EnrichmentControlResult": ("phase4_enrichment_control", "Phase4EnrichmentControlResult"),
    "PositiveControlResult": ("phase4_enrichment_control", "PositiveControlResult"),
    "PowerSweepResult": ("power_sweep", "PowerSweepResult"),
    "SEVERITY_BLOCKING": ("aggregator", "SEVERITY_BLOCKING"),
    "SEVERITY_REFUSAL": ("aggregator", "SEVERITY_REFUSAL"),
    "SEVERITY_WARNING": ("aggregator", "SEVERITY_WARNING"),
    "TypeIResult": ("phase4_enrichment_control", "TypeIResult"),
    "UniformityResult": ("uniformity", "UniformityResult"),
    "VERDICT_SCHEMA_VERSION": ("_verdict", "VERDICT_SCHEMA_VERSION"),
    "VerdictPayload": ("_verdict", "VerdictPayload"),
    "GenuinenessValidationResult": ("genuineness_validation", "GenuinenessValidationResult"),
    "ValidationPlan": ("genuineness_validation", "ValidationPlan"),
    "run_genuineness_validation": ("genuineness_validation", "run_genuineness_validation"),
    "write_genuineness_validation_verdict": (
        "genuineness_validation",
        "write_genuineness_validation_verdict",
    ),
    "XorAblationResult": ("xor_ablation", "XorAblationResult"),
    "aggregate_verdicts": ("aggregator", "aggregate_verdicts"),
    "run_outcome8_control": ("power_sweep", "run_outcome8_control"),
    "run_phase4_anomaly_scan": ("phase4_anomaly_scan", "run_phase4_anomaly_scan"),
    "run_phase4_enrichment_control": ("phase4_enrichment_control", "run_phase4_enrichment_control"),
    "run_power_sweep": ("power_sweep", "run_power_sweep"),
    "run_pseudorandom_control": ("uniformity", "run_pseudorandom_control"),
    "run_shuffled_event_control": ("uniformity", "run_shuffled_event_control"),
    "run_xor_ablation": ("xor_ablation", "run_xor_ablation"),
    "write_outcome8_control_verdict": ("power_sweep", "write_outcome8_control_verdict"),
    "write_phase4_anomaly_scan_verdict": (
        "phase4_anomaly_scan",
        "write_phase4_anomaly_scan_verdict",
    ),
    "write_phase4_enrichment_control_verdict": (
        "phase4_enrichment_control",
        "write_phase4_enrichment_control_verdict",
    ),
    "write_power_sweep_verdict": ("power_sweep", "write_power_sweep_verdict"),
    "write_uniformity_verdict": ("uniformity", "write_uniformity_verdict"),
    "write_verdict": ("_verdict", "write_verdict"),
    "write_xor_ablation_verdict": ("xor_ablation", "write_xor_ablation_verdict"),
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
    "KNOWN_CONTROL_IDS",
    "OUTCOME8_CONTROL_ID",
    "PHASE4_ENRICHMENT_CONTROL_ID",
    "PREREGISTERED_DEFAULTS",
    "SEVERITY_BLOCKING",
    "SEVERITY_REFUSAL",
    "SEVERITY_WARNING",
    "VERDICT_SCHEMA_VERSION",
    "DiurnalityResult",
    "GenuinenessValidationResult",
    "LockInVerdict",
    "Outcome8ControlResult",
    "Phase4AnomalyScanResult",
    "Phase4EnrichmentControlResult",
    "PositiveControlResult",
    "PowerSweepResult",
    "TypeIResult",
    "UniformityResult",
    "ValidationPlan",
    "VerdictPayload",
    "XorAblationResult",
    "aggregate_verdicts",
    "run_genuineness_validation",
    "run_outcome8_control",
    "run_phase4_anomaly_scan",
    "run_phase4_enrichment_control",
    "run_power_sweep",
    "run_pseudorandom_control",
    "run_shuffled_event_control",
    "run_xor_ablation",
    "write_genuineness_validation_verdict",
    "write_outcome8_control_verdict",
    "write_phase4_anomaly_scan_verdict",
    "write_phase4_enrichment_control_verdict",
    "write_power_sweep_verdict",
    "write_uniformity_verdict",
    "write_verdict",
    "write_xor_ablation_verdict",
]
