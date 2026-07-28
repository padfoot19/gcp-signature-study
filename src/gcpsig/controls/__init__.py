"""Phase 6 controls: synthetic-data generators, calibration utilities, runners.

Substrate (generators + primitives) lives here today. End-to-end runners
that compose them into a single calibration step (e.g. §9.3 block-length
selection) live under :mod:`gcpsig.controls.runners` — the §6.8 controls
(pseudorandom, shuffled-event, synthetic-injection/power, XOR-ablation) plus
the §6.8(v) generator-(v) Outcome-8 positive-detection control
(:func:`gcpsig.controls.runners.power_sweep.run_outcome8_control`, amendments
2026-06-24/25).
"""

from gcpsig.controls.calibration_utils import (
    KSResult,
    PowerCurveResult,
    autocorrelation_block_length,
    ks_uniformity_test,
    power_curve,
)
from gcpsig.controls.genuineness import (
    Axis,
    GateVerdict,
    GenuinenessReport,
    SubsetResult,
    genuineness_gate,
)
from gcpsig.controls.runners import (
    BlockLengthResult,
    LockInVerdict,
    PowerSweepResult,
    UniformityResult,
    VerdictPayload,
    XorAblationResult,
    aggregate_verdicts,
    calibrate_block_length,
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

__all__ = [
    "Axis",
    "BinomialNullGenerator",
    "BlockLengthResult",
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
    "SubsetResult",
    "TemporalCorrelationGenerator",
    "TrialSumGenerator",
    "UniformityResult",
    "VerdictPayload",
    "XorAblationResult",
    "aggregate_verdicts",
    "autocorrelation_block_length",
    "calibrate_block_length",
    "genuineness_gate",
    "ks_uniformity_test",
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
