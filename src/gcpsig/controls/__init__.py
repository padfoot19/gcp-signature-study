"""Phase 6 controls: synthetic-data generators, calibration utilities, runners.

Substrate (generators + primitives) lives here today. End-to-end runners
that compose them into a single calibration step (e.g. §9.3 block-length
selection) live under :mod:`gcpsig.controls.runners`; the four §6.8
control runners proper are still deferred until Phase 3 Test A / Test B
have landed.
"""

from gcpsig.controls.calibration_utils import (
    KSResult,
    PowerCurveResult,
    autocorrelation_block_length,
    ks_uniformity_test,
    power_curve,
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
    "BinomialNullGenerator",
    "BlockLengthResult",
    "EmittedArchive",
    "EmittedYear",
    "KSResult",
    "LockInVerdict",
    "MarginalBiasGenerator",
    "MeanShiftGenerator",
    "PowerCurveResult",
    "PowerSweepResult",
    "PseudoArchiveEmitter",
    "TemporalCorrelationGenerator",
    "TrialSumGenerator",
    "UniformityResult",
    "VerdictPayload",
    "XorAblationResult",
    "aggregate_verdicts",
    "autocorrelation_block_length",
    "calibrate_block_length",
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
