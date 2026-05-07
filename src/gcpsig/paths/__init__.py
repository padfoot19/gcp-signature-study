"""Phase 2 — path construction over the cleaned GCP archive.

Phase 2 turns one or more cleaned-parquet files into multivariate
piecewise-linear paths that signature methods can consume. The module
is **label-agnostic**: it never imports the event registry, which is
what keeps the structural blinding (CLAUDE.md "Do-not list") around
``gcpsig.anomaly`` intact.

Locked invariants (full discussion in ``docs/phase2_diagnostics.md``)
--------------------------------------------------------------------
1. **NaN-trial imputation: z = 0.** A null trial (network outage or
   rotten-egg masking) contributes zero to the path's increment.
   Applied at the z-score level, not the trial-sum level. Reasons:

   - Time augmentation (``τ = k/T``) and the lead-lag transform both
     require a uniform per-second sampling grid; dropping null
     seconds breaks that grid.
   - ``z = 0`` is the maximum-likelihood value under the
     ``Binomial(200, 0.5)`` null.
   - The choice is conservative: it can only attenuate signal, never
     inflate it.
   - It matches Recipe #2 in ``gcpsig.acquisition.validate``
     (``np.nan_to_num(z_block, nan=0.0)``).

2. **Network normalisation uses the pre-imputation count.** The
   per-second network average is ``Z_net(t) = (1/√N(t)) Σᵢ zᵢ(t)``
   where ``N(t)`` is the number of *originally non-null* eggs at
   second ``t`` — never the imputed count. ``network_average``
   therefore takes a ``valid_mask`` argument so the count is faithful
   to the actual measurement record.

3. **Active-egg policy.** An egg participates in path construction
   iff it has at least one non-null measurement in the window.
   All-null eggs are excluded entirely.

Pipeline (per ``docs/pre_registration.md`` §5.1)
------------------------------------------------
- Per-egg path (Phase 5): z-score → cumulative sum → time-augment
  with ``τ = k/T`` → Morrill et al. 2021 lead-lag.
- Network path (Phases 3, 4): z-score → network-average with valid
  mask → cumulative sum → time-augment → lead-lag.

References
----------
- ``docs/pre_registration.md`` §5.1 (path construction).
- ``docs/proposal_v2.pdf`` §5.1 Phase 2.
- ``docs/phase2_diagnostics.md`` (Phase 2 design notes).
"""

from gcpsig.paths.signature import (
    LOCKED_DEPTHS,
    phi_scaled_signature,
    signature_levels,
    truncated_signature,
    word_index,
)
from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
    z_score,
)
from gcpsig.paths.window import Window, build_window

__all__ = [
    "LOCKED_DEPTHS",
    "Window",
    "build_window",
    "cumulative_sum",
    "lead_lag",
    "network_average",
    "phi_scaled_signature",
    "signature_levels",
    "time_augment",
    "truncated_signature",
    "word_index",
    "z_score",
]
