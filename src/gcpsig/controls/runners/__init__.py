"""Phase 6 control runners (§6.8) and calibration runners (§9).

Each runner is a thin layer above the substrate-and-utility primitives
in :mod:`gcpsig.controls.synthetic` and
:mod:`gcpsig.controls.calibration_utils`: it composes them into a single
end-to-end calibration step whose output is a structured result that can
be written to a verdict file (see :mod:`gcpsig.controls.runners._verdict`)
and committed alongside ``configs/registered.yaml`` at OSF lock-in.

This subpackage will hold:

* :mod:`block_length` — §9.3 block-bootstrap block-length calibration
  (present in this chunk).
* the joint §9.1 / §9.2 / §6.8.3 power-sweep runner (next chunk).
* the §6.8.1 / §6.8.2 K–S uniformity runners.
* the §6.8.4 XOR-ablation runner.

References
----------
- ``docs/pre_registration.md`` §6.8 (Phase 6 controls), §9 (calibration
  steps), §10 (contingencies for calibration failure).
"""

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
from gcpsig.controls.runners.block_length import (
    BlockLengthResult,
    calibrate_block_length,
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
    run_phase4_diurnality_diagnostic,
    run_phase4_enrichment_control,
    run_phase4_positive_control,
    run_phase4_type_i_control,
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

__all__ = [
    "KNOWN_CONTROL_IDS",
    "OUTCOME8_CONTROL_ID",
    "PHASE4_ENRICHMENT_CONTROL_ID",
    "PREREGISTERED_DEFAULTS",
    "SEVERITY_BLOCKING",
    "SEVERITY_REFUSAL",
    "SEVERITY_WARNING",
    "VERDICT_SCHEMA_VERSION",
    "BlockLengthResult",
    "DiurnalityResult",
    "LockInVerdict",
    "Outcome8ControlResult",
    "Phase4AnomalyScanResult",
    "Phase4EnrichmentControlResult",
    "PositiveControlResult",
    "PowerSweepResult",
    "TypeIResult",
    "UniformityResult",
    "VerdictPayload",
    "XorAblationResult",
    "aggregate_verdicts",
    "calibrate_block_length",
    "run_outcome8_control",
    "run_phase4_anomaly_scan",
    "run_phase4_diurnality_diagnostic",
    "run_phase4_enrichment_control",
    "run_phase4_positive_control",
    "run_phase4_type_i_control",
    "run_power_sweep",
    "run_pseudorandom_control",
    "run_shuffled_event_control",
    "run_xor_ablation",
    "write_outcome8_control_verdict",
    "write_phase4_anomaly_scan_verdict",
    "write_phase4_enrichment_control_verdict",
    "write_power_sweep_verdict",
    "write_uniformity_verdict",
    "write_verdict",
    "write_xor_ablation_verdict",
]
