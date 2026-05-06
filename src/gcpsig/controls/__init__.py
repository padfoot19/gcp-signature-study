"""Phase 6 controls: synthetic-data generators and calibration utilities.

The four control runners (pseudorandom, shuffled-event, synthetic-injection,
XOR-ablation) themselves are deferred until Phase 3 Test A and Test B exist;
the substrate they will consume — generators and calibration primitives —
lives here today.
"""

from gcpsig.controls.calibration_utils import (
    KSResult,
    PowerCurveResult,
    autocorrelation_block_length,
    ks_uniformity_test,
    power_curve,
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
    "EmittedArchive",
    "EmittedYear",
    "KSResult",
    "MarginalBiasGenerator",
    "MeanShiftGenerator",
    "PowerCurveResult",
    "PseudoArchiveEmitter",
    "TemporalCorrelationGenerator",
    "TrialSumGenerator",
    "autocorrelation_block_length",
    "ks_uniformity_test",
    "power_curve",
]
