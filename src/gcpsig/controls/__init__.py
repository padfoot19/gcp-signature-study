"""Phase 6 controls: synthetic-data generators, calibration utilities, runners.

Substrate (generators + primitives) lives here today, with the generator of §6.8.1's
pseudorandom clone (:mod:`gcpsig.controls.pseudorandom_clone`, 2026-11-11). End-to-end runners
that compose them into a single calibration step
live under :mod:`gcpsig.controls.runners` — the §6.8 controls
(pseudorandom, shuffled-event, the §6.8.7 event-set calibration, XOR-ablation, the §6.8.5
Phase-4 enrichment control, the §6.8.6 gate-validation) and the set-level §6.8(v) Outcome-8 control
(:func:`gcpsig.controls.runners.event_set_calibration.run_outcome8_verdict_discrimination`,
§6.8(v)(c)'s evidence since amendment 2026-09-25, second entry). The per-window
:func:`gcpsig.controls.runners.power_sweep.run_outcome8_control` is a construction check; this
said it was the positive-detection control (review, seams lens, 2026-09-25).
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
    from gcpsig.controls.calibration_utils import (
        KSResult,
        PowerCurveResult,
        ks_uniformity_test,
        power_curve,
    )
    from gcpsig.controls.genuineness import (
        Axis,
        GateVerdict,
        GenuinenessReport,
        SubsetFamily,
        SubsetResult,
        genuineness_gate,
        integrity_subsets,
        leverage_decile,
    )
    from gcpsig.controls.pseudorandom_clone import (
        CloneFileReport,
        CloneReport,
        CloneVerificationError,
        clone_archive,
        clone_draws,
    )
    from gcpsig.controls.runners import (
        LockInVerdict,
        PowerSweepResult,
        UniformityResult,
        VerdictPayload,
        XorAblationResult,
        aggregate_verdicts,
        run_power_sweep,
        run_pseudorandom_control,
        run_shuffled_event_control,
        run_xor_ablation,
        write_power_sweep_verdict,
        write_uniformity_verdict,
        write_verdict,
        write_xor_ablation_verdict,
    )
    from gcpsig.controls.synthetic import (
        BinomialNullGenerator,
        EmittedArchive,
        EmittedYear,
        MarginalBiasGenerator,
        MeanShiftGenerator,
        PseudoArchiveEmitter,
        TemporalCorrelationGenerator,
        TrialSumGenerator,
    )

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "Axis": ("genuineness", "Axis"),
    "BinomialNullGenerator": ("synthetic", "BinomialNullGenerator"),
    "CloneFileReport": ("pseudorandom_clone", "CloneFileReport"),
    "CloneReport": ("pseudorandom_clone", "CloneReport"),
    "CloneVerificationError": ("pseudorandom_clone", "CloneVerificationError"),
    "EmittedArchive": ("synthetic", "EmittedArchive"),
    "EmittedYear": ("synthetic", "EmittedYear"),
    "GateVerdict": ("genuineness", "GateVerdict"),
    "GenuinenessReport": ("genuineness", "GenuinenessReport"),
    "KSResult": ("calibration_utils", "KSResult"),
    "LockInVerdict": ("runners", "LockInVerdict"),
    "MarginalBiasGenerator": ("synthetic", "MarginalBiasGenerator"),
    "MeanShiftGenerator": ("synthetic", "MeanShiftGenerator"),
    "PowerCurveResult": ("calibration_utils", "PowerCurveResult"),
    "PowerSweepResult": ("runners", "PowerSweepResult"),
    "PseudoArchiveEmitter": ("synthetic", "PseudoArchiveEmitter"),
    "SubsetFamily": ("genuineness", "SubsetFamily"),
    "SubsetResult": ("genuineness", "SubsetResult"),
    "TemporalCorrelationGenerator": ("synthetic", "TemporalCorrelationGenerator"),
    "TrialSumGenerator": ("synthetic", "TrialSumGenerator"),
    "UniformityResult": ("runners", "UniformityResult"),
    "VerdictPayload": ("runners", "VerdictPayload"),
    "XorAblationResult": ("runners", "XorAblationResult"),
    "aggregate_verdicts": ("runners", "aggregate_verdicts"),
    "clone_archive": ("pseudorandom_clone", "clone_archive"),
    "clone_draws": ("pseudorandom_clone", "clone_draws"),
    "genuineness_gate": ("genuineness", "genuineness_gate"),
    "integrity_subsets": ("genuineness", "integrity_subsets"),
    "ks_uniformity_test": ("calibration_utils", "ks_uniformity_test"),
    "leverage_decile": ("genuineness", "leverage_decile"),
    "power_curve": ("calibration_utils", "power_curve"),
    "run_power_sweep": ("runners", "run_power_sweep"),
    "run_pseudorandom_control": ("runners", "run_pseudorandom_control"),
    "run_shuffled_event_control": ("runners", "run_shuffled_event_control"),
    "run_xor_ablation": ("runners", "run_xor_ablation"),
    "write_power_sweep_verdict": ("runners", "write_power_sweep_verdict"),
    "write_uniformity_verdict": ("runners", "write_uniformity_verdict"),
    "write_verdict": ("runners", "write_verdict"),
    "write_xor_ablation_verdict": ("runners", "write_xor_ablation_verdict"),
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
    "Axis",
    "BinomialNullGenerator",
    "CloneFileReport",
    "CloneReport",
    "CloneVerificationError",
    "EmittedArchive",
    "EmittedYear",
    "GateVerdict",
    "GenuinenessReport",
    "KSResult",
    "LockInVerdict",
    "MarginalBiasGenerator",
    "MeanShiftGenerator",
    "PowerCurveResult",
    "PowerSweepResult",
    "PseudoArchiveEmitter",
    "SubsetFamily",
    "SubsetResult",
    "TemporalCorrelationGenerator",
    "TrialSumGenerator",
    "UniformityResult",
    "VerdictPayload",
    "XorAblationResult",
    "aggregate_verdicts",
    "clone_archive",
    "clone_draws",
    "genuineness_gate",
    "integrity_subsets",
    "ks_uniformity_test",
    "leverage_decile",
    "power_curve",
    "run_power_sweep",
    "run_pseudorandom_control",
    "run_shuffled_event_control",
    "run_xor_ablation",
    "write_power_sweep_verdict",
    "write_uniformity_verdict",
    "write_verdict",
    "write_xor_ablation_verdict",
]
