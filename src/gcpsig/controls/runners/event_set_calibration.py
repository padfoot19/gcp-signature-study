r"""§6.8.7/§9.1/§9.2 event-set-level calibration engine (amendment 2026-07-10).

Implements the corrected calibration of ``docs/pre_registration.md``:
the synthetic **main-set replication** — M events at the §5.3 window
rule, ``n_baseline_per_event`` matched baselines per event, ``n_eggs``
active eggs per window, generator (ii) at injected ρ — pushed through
the **pooled set-level Test A** (§6.1: all event windows against all
baseline windows, one MMD², B permutations). Power(ρ) is the
probability that this set-level test rejects at α; ρ\* is the
80%-power crossing; the §9.2 clean-rejection threshold is the median
set-level MMD² at ρ\*.

Arms
----
* :func:`run_bracket_curve` — the power curve over the §6.8.7 bracket
  grid (Test A at a fixed φ-scaling c; optionally the Phase-5 M_b
  joint/per-summary tests on the *same* replicate draws, which yields
  the Outcome-1/Outcome-8 routing table as joint verdict counts).
* :func:`run_c_selection` — the §9.1 pass-2 constrained argmax over the
  c-grid at the pass-1 selection point ρ\*₍c₌₁₎, with the Type-I
  constraint evaluated on the seeded synthetic null at the same
  M-event/window geometry (ρ = 0) — the §9.1-specified null source.
* :func:`run_threshold_batch` — the §9.2 threshold (median set-level
  MMD² at ρ\*) plus the §7.6 level-share distributions (c-scaled and
  c = 1, per the 2026-07-07 reporting obligation).
* :func:`run_test_c_auc_floor` — the §7.2 Test-C AUC floor (median
  nested-CV AUC at the §9.2 injection).
* :func:`run_outcome8_verdict_discrimination` — the §6.8(v) Outcome-8
  control re-pointed at the **live set-level verdicts** at the selected
  c (Pass-3 finding 9): generator (v) over an O8 magnitude grid;
  detection pole = the Phase-5 80%-power crossing, invisibility pole =
  the live Test-A crossing on the aggregate deflation, routing = the
  joint-verdict counts (contrast: the §9 generator-(ii) table).
* :func:`run_generator_battery` — §6.8 item 3's generators (iii) variance
  inflation and (iv) shared volatility through the same instrument as the
  §6.8(v) control: Test A and the Phase-5 M_b joint on the same draws over each
  generator's registered grid, each curve required monotone, and (iii)'s Phase-5
  power held under the separation bar (the K4 build; amendment 2026-09-27,
  third entry). Generator (i), the network mean shift, runs through it too, on a
  grid this build chose and the owner has not yet decided
  (:func:`generator_i_grid`; ``docs/preregistration_design_notes.md``
  2026-12-05, third entry): until then (i) had no set-level power curve, so §6.8
  item 3's "power monotone in each generator's magnitude" was unread for it.
* :func:`run_event_set_calibration` — the staged §9.1 two-pass
  orchestration (pass-1 curve at c = 1 → selection at ρ\*₍c₌₁₎ →
  final curve at the selected c → threshold batch at the final ρ\*).

Fast paths (exact, not approximate)
-----------------------------------
At the production geometry (467 + 4,670 windows, 1,364 signature
features) the generic :func:`gcpsig.mmd.permutation_test` — which
re-slices the pooled feature matrix and rebuilds Gram matrices per
permutation — is infeasible. This module implements the identical
statistics through their sufficient sums:

* linear-kernel unbiased MMD² from group sums
  (Σ_{i≠j}⟨x_i,x_j⟩ = ‖Σx_i‖² − Σ‖x_i‖²), computed **per signature
  level**, so one permutation pass yields the statistic at *every*
  φ-scaling c simultaneously (level n scales by c²ⁿ) plus the Test-B
  level decomposition;
* RBF-kernel unbiased MMD² from pooled-Gram block sums with the
  median-heuristic σ fixed once (σ is a function of the pooled sample
  and is permutation-invariant — see
  :func:`gcpsig.mmd.kernels.median_heuristic_sigma`).

Both fast paths draw their permutation index streams **exactly** as
:func:`gcpsig.mmd.permutation_test` does (same ``Generator``
consumption), so equality against the reference implementation is
asserted in the test suite permutation-by-permutation, and the Phase-5
joint replicates :func:`gcpsig.network.phase5.run_phase5`'s seed
derivation so its p-values match the reference run exactly, up to exact ties: a permutation that
re-draws the observed partition can fall either side of ``>=`` in the two float paths, moving a
p-value by one count at tiny sizes (review, chunk 4, C7; negligible at 450 against 4,500).

Seeding scheme
--------------
Per-replicate seeds derive as::

    SeedSequence([master, ARM_SLOT, round(rho * 1e12), round(c * 1e6), replicate])

spawned into (event-generation, baseline-generation, Test-A
permutation, Phase-5) children. The 1e12 ρ-scaling keeps the §6.8.7
bracket magnitudes (~1e-5 … 1e-3) collision-free. Same tuple ⇒
byte-identical replicate, independent of ``n_workers`` **and of
``chunk_size``** — the latter only since 2026-08-21, when per-chunk seeding was
replaced by per-window seeding. Before that, the same tuple at a different
``chunk_size`` produced entirely different numbers (see :func:`_simulate_group`).

Computational budget
--------------------
Measured on the development laptop (single core, production geometry
M = 450, 10:1 baselines, N = 30, T = 900 s, L = 5, B = 10,000):
generation ≈ 9 s, signatures ≈ 35 s, Test-A fast permutation ≈ 13 s,
Phase-5 triples + joint ≈ 20–30 s → ≈ 60 s per Test-A-only replicate,
≈ 85–95 s with the Phase-5 arm (313 core-seconds on Atlas, 2026-08-24; 95 on the 2026-09-28
nodes). At today's floors the stages are two 11-point curves × 800 replicates with Phase 5 (the
final curve re-run when the selected c is not 1), the Phase-5 floor's 400, the selection's two
1,900-replicate arms in one pass over the 6-point c-grid, and the threshold's 200: about
490–540 core-hours at the laptop costs above, and 580–1,900 at the Atlas ones. This said
"≈ 30–40 core-hours" for 100-replicate curves and a 4-point grid, which the 2026-08-24 sizing had
already measured 3.2× short (``docs/phase6_diagnostics.md``; review, chunk 4, C6). The module's
other producers run Phase 5 on every replicate too: the set-level §6.8(v) control's 9 points × 900
(8,100), generator (iii)'s 11 points and its (ii) positive control × 900 (10,800), and generator
(iv)'s 8 points × 800 (6,400) — another 600–670 core-hours at the laptop costs and about 2,200 at
Atlas's 313 s, before (iv)'s D⁽²⁾ and the Test-C floor's 15 nested-CV fits. (iv)'s registered run
has since timed its D⁽²⁾ replicate on Vanda: 166 core-hours for its 6,400, about 93 s each
(``docs/phase6_diagnostics.md`` 2026-11-28). Generator (i)'s 11 points × 800 (8,800) add about
230 core-hours at that rate and about 770 at Atlas's 313 s. The budget priced the §9 stages alone
(review, chunk 4, linear LA5). Each worker peaks ≈ 350 MB: chunked generation and the 196-MB
pooled Phase-5 Gram.

References
----------
- ``docs/pre_registration.md`` §6.8.7, §9.1, §9.2, §7.6 (amendment
  2026-07-10); §6.1 (pooled permutation, Phipson–Smyth p).
- ``docs/references/bancel_anchor_provenance.md`` (anchor sources).
- Gretton et al. (2012) JMLR 13 (unbiased MMD²); Phipson & Smyth
  (2010) (permutation p-values).
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import types
import typing
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import (
    GCP_ANCHOR_XI0,
    bracket_grid,
    rho_window_equivalent,
)
from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    monotone_within,
    replicates_for_cut,
    replicates_for_step_allowance,
    require_monotone_tolerance,
)
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE, VerdictPayload, write_verdict
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_ALPHA_REJECTION,
    DEFAULT_ALPHA_TYPE_I,
    DEFAULT_C_GRID,
    DEFAULT_OUTCOME8_DEFLATION_VISIBILITY,
    DEFAULT_TARGET_POWER,
    Injection,
    _generate_window_trial_sums,
    _harness_informative,
    _select_c_with_tie_break,
    _synthetic_network_path,
    _windows_from_trial_sums,
)
from gcpsig.mmd.kernels import median_heuristic_sigma, rbf_gram
from gcpsig.mmd.permutation import B_PREREG, PermutationResult, _resolve_rng
from gcpsig.network.phase5 import _child_seeds, _second_moment_offdiag, _standardise_pooled
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    stack_features,
)
from gcpsig.paths.signature import HEADLINE_DEPTH, _level_offsets, truncated_signature
from gcpsig.paths.transforms import z_score
from gcpsig.supervised.level_locus import LEVEL_LOCUS_C
from gcpsig.supervised.test_b import bonferroni_level_p_values, level_permutation_p_values
from gcpsig.supervised.test_c import N_INNER_FOLDS, N_OUTER_FOLDS, run_test_c_on_features

#: Verdict identifier for the event-set calibration (the corrected §9.1/§9.2 machinery). The
#: lock-in aggregator reads §9.1, §9.2 and §6.8.3 from this verdict; the legacy per-small-set
#: ``power_sweep`` CONTROL_ID gates nothing since 2026-09-25 (this said it "remains the
#: pipeline-functionality gate"; claims lens C5).
CONTROL_ID: Final[str] = "§6.8.7+§9.1+§9.2 (event-set)"

#: Verdict-file control identifier for the set-level §6.8(v) Outcome-8 control
#: (:func:`run_outcome8_verdict_discrimination`), §6.8(v)(c)'s evidence since the
#: 2026-09-25 second amendment. Distinct from :data:`CONTROL_ID`: the lock-in gate
#: refuses two verdicts under one id (review finding K6, 2026-09-25).
OUTCOME8_VERDICT_CONTROL_ID: Final[str] = "§6.8(v) (event-set)"

#: §6.8.7 calibration egg count N_cal (era-typical active-egg count).
DEFAULT_N_CAL: Final[int] = 30

#: §6.8.7's M: the main-set windows Test A reads at the headline T = 900 s, every event of the
#: 2026-09-26 registry snapshot §4.3 places in the main set whatever its Include column says, a
#: window two events register identically read once (§4.2): ``len(plan_event_windows(registry).
#: of("main", 900))`` on the pinned snapshot, 467 (468 parsed, #116 read through #115). It reads
#: no RNG data and so is fixed before lock; it is typed here, not read from the registry, because
#: the gate audits against it without reading a file, and a test pins it to the planner on the
#: snapshot (``tests/controls/runners/test_event_set_calibration_m.py``). The owner's decision of
#: 2026-12-08 on item 20 (a) (round 5's K1; amendment 2026-12-08, twenty-ninth entry): it was 465,
#: Phase 4's calendar of accepted events, since amendment 2026-11-30 (third entry), so the
#: calibration that sets Test A's threshold was sized on another analysis's set; and the nominal 450
#: of the 512-event registry scrape before that. The lock-in gate audits every §6.8.7-scale
#: verdict's M against it (``aggregator._EVENT_SET_RUN``), so a verdict recorded at 450 or 465 is
#: refused and the calibration runs at 467 before lock, as §6.8.7 always required at the exact M
#: (``s1-calibration-exact-m-rerun``). Phase 4's calendar of 465 accepted events
#: (``phase4_enrichment_control.PHASE4_CALENDAR_SHA256``) is no longer this M; the period rule's
#: geometry on it (§9.2's floors, §6.8.6's period arm, §6.8.7's period reading: 414 of its 465
#: since amendment 2026-12-09, seventh entry reads each tile once, 464 before) is not moved by the
#: decision.
DEFAULT_M_EVENTS: Final[int] = 467

#: §4.5 matched baselines per event.
DEFAULT_N_BASELINE_PER_EVENT: Final[int] = 10

#: Headline window duration (§6.1) and depth (§6.1). The depth is ``paths.signature``'s registered
#: L*, read, not re-typed: the gate audits every verdict against it, so a re-typed 5 would have
#: refused every honest verdict after an amended L* (review, chunk 4, R2). So is B, ``B_PREREG``.
DEFAULT_T_SECONDS: Final[int] = 900
DEFAULT_DEPTH: Final[int] = HEADLINE_DEPTH

#: Replicate floors, derived by the one-tenth resolution rule from the cuts each result is judged
#: against (amendment 2026-09-25, eighth entry; ``calibration_utils.replicates_for_cut``). The
#: defaults below are these floors, and the lock-in gate refuses a verdict under them. Until then
#: the defaults were 200 for the §9.1 selection and 100 for the curves, and nothing checked either:
#: the record's selection ran at 2,000 only because a flag said so, and a 200-replicate Type-I arm
#: had once selected the wrong c (amendment 2026-08-24; review finding I1).
#:
#: - the §9.1 selection, both arms: Type-I against α → 1,900;
#: - a power curve: power against the 0.80 target (400), and steps against the 0.05 monotone
#:   allowance (800) → 800;
#: - the set-level §6.8(v) control: also Test A against the 0.10 visibility bar (900) → 900;
#: - the Phase-5 floor: power against the target at one point → 400.
#:
#: The §9.2 threshold and the §7.2 Test-C floor are medians. Their rule is a relative standard
#: error of at most 5%, read from their own quartiles, and each also has a count floor below.
SELECTION_REPLICATE_FLOOR: Final[int] = replicates_for_cut(DEFAULT_ALPHA_TYPE_I)
CURVE_REPLICATE_FLOOR: Final[int] = max(
    replicates_for_cut(DEFAULT_TARGET_POWER), replicates_for_step_allowance(MONOTONE_TOLERANCE)
)
OUTCOME8_REPLICATE_FLOOR: Final[int] = max(
    replicates_for_cut(DEFAULT_OUTCOME8_DEFLATION_VISIBILITY), CURVE_REPLICATE_FLOOR
)
PHASE5_FLOOR_REPLICATE_FLOOR: Final[int] = replicates_for_cut(DEFAULT_TARGET_POWER)

#: The c the §6.7 Phase-5 floor batch draws at. M_b reads no c, but every replicate's seed includes
#: its c (the seeding scheme above), so the floor is a Monte Carlo draw at this c, and the lock-in
#: gate checks it. The §7.2 Test-C floor draws at the §9.1-selected c, for the same reason. Neither
#: floor's c was checked, so any c re-drew a floor unseen (the owner's decision on review finding
#: LA1, chunk 4; amendment 2026-09-30, second entry).
PHASE5_FLOOR_C_PHI: Final[float] = 1.0

#: The two medians' count floors, each the producer's recorded default (amendment 2026-09-28,
#: fourth entry; the owner's decision on review finding I1, chunk 4). The median rule reads its
#: standard error from the sample's own quartiles, and at tiny n those collapse: on the recorded
#: threshold spread a 2-replicate median passed the rule 16% of the time, against under 1% at 10–50
#: replicates. The floors remove that region; above them the rule still decides precision, and at
#: 200 the recorded spread passes it about 74% of the time (``docs/phase6_diagnostics.md``
#: 2026-09-28, fifth entry).
THRESHOLD_REPLICATE_FLOOR: Final[int] = 200
TESTC_FLOOR_REPLICATE_FLOOR: Final[int] = 15


#: The set-level §6.8(v) control's grids, as multiples of ρ_w: the detection/deflation grid, and
#: the dual c = 1 pole. Registered as the recorded 2026-08-24 run used them (amendment 2026-09-25,
#: ninth entry; review finding S4): the window bounds are interpolated on them, as ρ\* is on the
#: §6.8.7 bracket grid, and the protocol named neither.
OUTCOME8_GRID_MULTIPLES: Final[tuple[float, ...]] = (0.2, 0.5, 1.0, 3.0, 9.0, 27.0, 81.0)
OUTCOME8_DUAL_C1_MULTIPLES: Final[tuple[float, ...]] = (1.0, 27.0)

#: Verdict-file control identifiers for §6.8 item 3's generators (iii) variance inflation and
#: (iv) shared volatility at set level (:func:`run_generator_battery`; the K4 build, design notes
#: 2026-09-24; amendment 2026-09-27, third entry).
GENERATOR_III_CONTROL_ID: Final[str] = "§6.8.3 generator (iii) (event-set)"
GENERATOR_IV_CONTROL_ID: Final[str] = "§6.8.3 generator (iv) (event-set)"
#: Generator (i), the network mean shift, through the same battery: §6.8 item 3's monotone
#: requirement for (i) had no set-level curve to read (``s1-synthetic-injection-monotone-each-
#: generator``, built 2026-12-05). Its own id, as (iii) and (iv) have theirs: the lock-in gate
#: refuses two verdicts under one id.
GENERATOR_I_CONTROL_ID: Final[str] = "§6.8.3 generator (i) (event-set)"

#: (iii)'s separation bar: Phase-5 joint power on generator (iii) must be at most this at every
#: grid point, so that Phase 5 reads non-relational variance as null while Test A sees it (§6.8
#: item 3, "confirms Phase 5 separates (ii) from (iii)"). It mirrors the visibility bar §6.8(v)(b)
#: holds Test A to on (v), and is registered in its own Appendix A row, so a re-cut of one does not
#: move the other (amendment 2026-09-27, third entry; the owner's decision).
GENERATOR_III_PHASE5_NULL_BAR: Final[float] = 0.10

#: (iv)'s grid: the log-volatility's standard deviation ω — the SD of log σ², so Var(σ²) = e^{ω²} − 1
#: (amendment 2026-09-28; review, chunk 4, K8) — on {0.8·2⁻ᵏ, k = 0 … 7}, ascending,
#: anchored at the value the per-window battery recorded (``docs/phase5_diagnostics.md``, A0;
#: amendment 2026-09-27, third entry). (iv) has no network-variance match: its network variance is
#: the null's at every ω.
GENERATOR_IV_GRID: Final[tuple[float, ...]] = tuple(0.8 / 2.0**k for k in range(7, -1, -1))

#: Replicate floors by the one-tenth rule: each curve's steps against the 0.05 monotone allowance
#: (800), and (iii)'s Phase-5 power against its 0.10 separation bar (900).
GENERATOR_III_REPLICATE_FLOOR: Final[int] = max(
    replicates_for_cut(GENERATOR_III_PHASE5_NULL_BAR), CURVE_REPLICATE_FLOOR
)
GENERATOR_IV_REPLICATE_FLOOR: Final[int] = CURVE_REPLICATE_FLOOR
#: (i)'s floor by the same rule: its two curves' steps against the 0.05 monotone allowance (800),
#: and Test A against the 0.80 target (400). (i) has no other cut.
GENERATOR_I_REPLICATE_FLOOR: Final[int] = CURVE_REPLICATE_FLOOR

#: The generator each set-level verdict's injected windows are drawn from, which the lock-in gate
#: audits: the §6.8.7/§9 event-set curves and floors, and (iii)'s positive control, draw generator
#: (ii); the §6.8(v) control draws generator (v). The gate audited only (iii)'s and (iv)'s, so a
#: §6.8(v) verdict run on generator (ii) passed (review, chunk 4, S1).
EVENT_SET_INJECTION: Final[Injection] = "inter_egg_correlation"
OUTCOME8_INJECTION: Final[Injection] = "sign_balanced"

#: The injection each generator is drawn with (:func:`power_sweep._generate_window_trial_sums`).
#: Public: the lock-in gate's (iii)/(iv) audit rows read it, not a re-typed copy (review, chunk 4, R2).
GENERATOR_INJECTION: Final[dict[str, Injection]] = {
    "i": "mean_shift",
    "iii": "variance_inflation",
    "iv": "shared_volatility",
}


def generator_iii_grid(
    *, n_eggs: int = DEFAULT_N_CAL, T_seconds: int = DEFAULT_T_SECONDS
) -> tuple[float, ...]:
    """Return (iii)'s grid: per-egg variance scales matching the §6.8.7 bracket's network variance.

    Generator (ii) at ρ raises the network variance to 1 + (N − 1)ρ; generator (iii) at scale s
    raises it to s. So s = 1 + (N − 1)ρ over :func:`gcpsig.controls.anchor.bracket_grid` puts
    each (iii) point at the network variance of a (ii) point, and the two curves are the
    Outcome-1-against-6 contrast at matched aggregate effect (amendment 2026-09-27, third entry).
    """
    return tuple(
        1.0 + (n_eggs - 1) * rho
        for rho in bracket_grid(n_eggs=n_eggs, T_w_seconds=float(T_seconds))
    )


def generator_i_grid(
    *, n_eggs: int = DEFAULT_N_CAL, T_seconds: int = DEFAULT_T_SECONDS
) -> tuple[float, ...]:
    """Return (i)'s grid: per-egg mean shifts δ (in trial-sum SDs) matching the bracket's event Z.

    **A fork, built and not decided** (``docs/preregistration_design_notes.md`` 2026-12-05, third
    entry). No binding text gives (i) a grid. This is (iii)'s construction, one generator point per
    §6.8.7 bracket point ρ, with (i)'s own scale of "the same aggregate effect". Generator (ii) at
    ρ gives a T-second window the GCP's netvar Z of (N − 1)ρ√(T/2), the relation ρ_w solves for
    Z₀. A mean shift δ on each of N eggs gives the window a mean z of δ√(NT). Equating the two,

        δ = (N − 1)ρ / √(2N),

    so each (i) point's window mean z equals a (ii) point's netvar Z, and the ρ_w point is
    δ = Z₀/√(NT) = 0.00203σ, the "window mean z = Z₀" push of §7.6's verification
    (:func:`gcpsig.controls.runners.level_locus_verification.delta_mean_z_matched`).

    (iii)'s match, network variance, gives δ = √((N − 1)ρ/N) instead: 0.0229σ at ρ_w, the
    verification's netvar-matched push. It is not built, because the record puts that grid at
    saturation: a shift's expected MMD² is 5.0× ρ*'s at 0.00203σ and 658× at 0.0229σ
    (``docs/phase6_diagnostics.md`` 2026-09-17, the profiles table), and its lowest point,
    0.0037σ, sits near 17× by the δ² scaling. A curve at 1.0 everywhere is monotone and shows
    nothing. On this grid the same scaling puts the expected MMD² from about 0.003× ρ*'s at the
    lowest point to 45× at the highest, so the curve should cross the 0.80 target inside the grid.
    That is a reading of a population table, not a measurement.
    """
    return tuple(
        (n_eggs - 1) * rho / math.sqrt(2.0 * n_eggs)
        for rho in bracket_grid(n_eggs=n_eggs, T_w_seconds=float(T_seconds))
    )


def _stage_echo(
    *,
    m_events: int,
    n_baseline_per_event: int,
    T_seconds: int,
    n_eggs: int,
    depth: int,
    seed: int | None,
    sub_window_tau: int | None,
    feature_form: str,
    n_replicates: int,
    **extra: Any,
) -> dict[str, Any]:
    """Return the geometry, resolved seed and count a stage ran at, as the curves echo them."""
    return {
        "m_events": m_events,
        "n_baseline_per_event": n_baseline_per_event,
        "T_seconds": T_seconds,
        "n_eggs": n_eggs,
        "depth": depth,
        "seed": int(RNG_SEED if seed is None else seed),
        "sub_window_tau": sub_window_tau,
        **feature_form_echo(feature_form, tau=sub_window_tau),
        "n_replicates": n_replicates,
        **extra,
    }


#: The form this engine's lock-in runs compute the §5.1 feature in at τ_s* (amendment 2026-12-10,
#: sixth entry): the exact polynomial form, since their trials are drawn in memory. The default of
#: every public run here and of the harnesses built on this engine; the lock-in gate expects their
#: records to state it (``aggregator``). A harness whose check against iisignature fails computes
#: the feature through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL

#: Windows generated per chunk inside a replicate (memory control:
#: a chunk holds ``(T, chunk, N)`` float32 trial sums ≈ 54 MB at the
#: production geometry).
DEFAULT_CHUNK_SIZE: Final[int] = 500

#: Seeding-scheme arm slots (see module docstring).
_ARM_CURVE: Final[int] = 1
_ARM_SELECTION: Final[int] = 2
_ARM_TYPE_I: Final[int] = 3
_ARM_THRESHOLD: Final[int] = 4
_ARM_PHASE5_FLOOR: Final[int] = 5
_ARM_TESTC_FLOOR: Final[int] = 6
_ARM_O8_VERDICT: Final[int] = 7
#: 8, 11, 20 and 21 are taken by scripts (subpath exploration, the origin defect, splice
#: visibility, the protocol null rate); a test reads the scripts for them.
_ARM_GEN_III: Final[int] = 9
_ARM_GEN_IV: Final[int] = 10
#: The (iii) run's generator-(ii) Phase-5 positive control at ρ_w (review, chunk 4, I4).
_ARM_GEN_III_POSITIVE: Final[int] = 12
#: Generator (i)'s battery (2026-12-05): a slot no other arm, module or script takes.
_ARM_GEN_I: Final[int] = 13
#: §6.8.7's period reading (:mod:`gcpsig.controls.runners.period_reading`; amendment 2026-11-30,
#: third entry): its window placement and its field placement, each a replicate of this engine at
#: its own slot, whose fifth child seeds what the period rule adds (:class:`ReplicateDraws`). Tags
#: no other module, script or dated measurement uses, so no stream here was drawn before.
_ARM_PERIOD_READING_WINDOW: Final[int] = 6_871
_ARM_PERIOD_READING_FIELD: Final[int] = 6_872

#: Signature channel count of the §5.1 4-channel lead-lag path.
_N_CHANNELS: Final[int] = 4


# ---------------------------------------------------------------------------
# Fast linear-kernel permutation core (per-level sufficient sums)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class LevelPermResult:
    """Per-level linear-MMD² observed values and permutation draws.

    ``level_observed[ℓ]`` is the unbiased linear-kernel MMD² of the
    level-(ℓ+1) feature block on the original partition;
    ``level_permuted[b, ℓ]`` the same on permutation ``b``. Because the
    linear-kernel MMD² is additive over orthogonal feature blocks and
    φ-scaling multiplies level n by cⁿ (hence its MMD² by c²ⁿ), the
    Test-A statistic at any c is ``Σ_ℓ c^{2(ℓ+1)} · level[ℓ]`` — one
    permutation pass serves every c and the Test-B decomposition.
    """

    level_observed: npt.NDArray[np.float64]
    level_permuted: npt.NDArray[np.float64]
    n: int
    m: int
    B: int

    def statistic_at_c(self, c: float) -> float:
        """Observed set-level MMD² at φ-scaling ``c``."""
        return float(self.level_observed @ _c_weights(c, self.level_observed.shape[0]))

    def p_value_at_c(self, c: float) -> float:
        """Phipson–Smyth p-value of the c-scaled statistic."""
        w = _c_weights(c, self.level_observed.shape[0])
        obs = float(self.level_observed @ w)
        perm = self.level_permuted @ w
        n_ge = int(np.sum(perm >= obs))
        return (1.0 + n_ge) / (self.B + 1.0)

    def as_permutation_result(self, c: float) -> PermutationResult:
        """Package the c-scaled statistic as a :class:`PermutationResult`."""
        w = _c_weights(c, self.level_observed.shape[0])
        obs = float(self.level_observed @ w)
        perm = np.asarray(self.level_permuted @ w, dtype=np.float64)
        n_ge = int(np.sum(perm >= obs))
        return PermutationResult(
            observed=obs,
            permutation_distribution=perm,
            p_value=(1.0 + n_ge) / (self.B + 1.0),
            B=self.B,
        )


def _c_weights(c: float, n_levels: int) -> npt.NDArray[np.float64]:
    """Level weights ``c^{2n}`` for n = 1..n_levels (MMD² scaling)."""
    return np.asarray([float(c) ** (2 * (ell + 1)) for ell in range(n_levels)], dtype=np.float64)


def scale_levels(
    features: npt.NDArray[np.float64],
    c: float,
    *,
    d: int,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Apply φ-scaling (level n × cⁿ) to stacked raw signature features.

    Row-for-row identical to
    :func:`gcpsig.paths.signature.phi_scaled_signature` applied per
    path (asserted in the test suite).
    """
    weights = np.empty(features.shape[1], dtype=np.float64)
    for n_level, (start, end) in enumerate(_level_offsets(d, depth), start=1):
        weights[start:end] = float(c) ** n_level
    return features * weights[None, :]


def _level_sums(
    F: npt.NDArray[np.float64],
    offsets: Sequence[tuple[int, int]],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Per-row squared norms per level and the level-sliced column sums.

    Returns ``(q_levels, t)`` with ``q_levels[i, ℓ] = ‖F[i, s_ℓ:e_ℓ]‖²``
    and ``t = F.sum(axis=0)``.
    """
    q_levels = np.empty((F.shape[0], len(offsets)), dtype=np.float64)
    for ell, (start, end) in enumerate(offsets):
        block = F[:, start:end]
        q_levels[:, ell] = np.einsum("ij,ij->i", block, block)
    return q_levels, F.sum(axis=0)


def _level_mmd_from_sums(
    t_a: npt.NDArray[np.float64],
    q_a: npt.NDArray[np.float64],
    t_b: npt.NDArray[np.float64],
    q_b: npt.NDArray[np.float64],
    n: int,
    m: int,
    offsets: Sequence[tuple[int, int]],
) -> npt.NDArray[np.float64]:
    """Per-level unbiased linear MMD² from group sums.

    ``t_a``/``t_b`` are the group column sums, ``q_a``/``q_b`` the group
    totals of per-row level norms. Mathematically identical to
    :func:`gcpsig.mmd.linear_mmd_squared` on each level block:
    Σ_{i≠j}⟨x_i, x_j⟩ = ‖Σ_i x_i‖² − Σ_i ‖x_i‖².
    """
    out = np.empty(len(offsets), dtype=np.float64)
    for ell, (start, end) in enumerate(offsets):
        ta = t_a[start:end]
        tb = t_b[start:end]
        sum_xx = float(ta @ ta) - float(q_a[ell])
        sum_yy = float(tb @ tb) - float(q_b[ell])
        sum_xy = float(ta @ tb)
        out[ell] = sum_xx / (n * (n - 1)) + sum_yy / (m * (m - 1)) - 2.0 * sum_xy / (n * m)
    return out


def fast_linear_level_permutation_test(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
    *,
    offsets: Sequence[tuple[int, int]],
    B: int,
    seed: int | None = None,
) -> LevelPermResult:
    """Level-decomposed linear-MMD² permutation test via sufficient sums.

    Draws the permutation index stream **exactly** as
    :func:`gcpsig.mmd.permutation_test` (same ``_resolve_rng`` policy,
    same per-permutation ``rng.shuffle`` consumption), so
    ``LevelPermResult.as_permutation_result(c)`` reproduces the
    reference test on the c-scaled features permutation-by-permutation.
    """
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    if X.ndim != 2 or Y.ndim != 2 or X.shape[1] != Y.shape[1]:
        raise ValueError(f"X and Y must be 2-D with equal feature dim; got {X.shape}, {Y.shape}")
    n, m = X.shape[0], Y.shape[0]
    if n < 2 or m < 2:
        raise ValueError(f"unbiased MMD² requires n ≥ 2 and m ≥ 2; got n={n}, m={m}")
    if not offsets or offsets[-1][1] != X.shape[1]:
        raise ValueError(f"offsets {offsets!r} do not tile feature dim {X.shape[1]}")

    Z = np.vstack([np.asarray(X, dtype=np.float64), np.asarray(Y, dtype=np.float64)])
    q_levels, t_tot = _level_sums(Z, offsets)
    q_tot = q_levels.sum(axis=0)

    t_x = Z[:n].sum(axis=0)
    q_x = q_levels[:n].sum(axis=0)
    level_obs = _level_mmd_from_sums(t_x, q_x, t_tot - t_x, q_tot - q_x, n, m, offsets)

    rng = _resolve_rng(seed, n, m)
    indices = np.arange(n + m)
    level_perm = np.empty((B, len(offsets)), dtype=np.float64)
    for b in range(B):
        rng.shuffle(indices)
        idx = indices[:n]
        sub = Z[idx]
        t_a = sub.sum(axis=0)
        q_a = q_levels[idx].sum(axis=0)
        level_perm[b] = _level_mmd_from_sums(t_a, q_a, t_tot - t_a, q_tot - q_a, n, m, offsets)

    return LevelPermResult(level_observed=level_obs, level_permuted=level_perm, n=n, m=m, B=B)


# ---------------------------------------------------------------------------
# Fast RBF permutation core (pooled Gram + block sums)
# ---------------------------------------------------------------------------


def fast_rbf_permutation_test(
    X: npt.NDArray[np.float64],
    Y: npt.NDArray[np.float64],
    *,
    B: int,
    seed: int | None = None,
    perm_chunk: int = 512,
) -> PermutationResult:
    """RBF unbiased-MMD² permutation test via pooled-Gram block sums.

    σ is fixed once by the median heuristic on the pooled sample —
    numerically identical to recomputing per permutation, since the
    pooled sample is permutation-invariant (see
    :func:`gcpsig.mmd.kernels.median_heuristic_sigma`). The index
    stream matches :func:`gcpsig.mmd.permutation_test` exactly.
    """
    if B < 1:
        raise ValueError(f"B must be ≥ 1; got B={B}")
    n, m = X.shape[0], Y.shape[0]
    if n < 2 or m < 2:
        raise ValueError(f"unbiased MMD² requires n ≥ 2 and m ≥ 2; got n={n}, m={m}")
    sigma = median_heuristic_sigma(X, Y)
    Z = np.vstack([np.asarray(X, dtype=np.float64), np.asarray(Y, dtype=np.float64)])
    K = rbf_gram(Z, Z, sigma)
    n_tot = n + m

    diag = np.diagonal(K).copy()
    row_tot = K.sum(axis=1)
    s_tot = float(row_tot.sum())
    trace = float(diag.sum())

    def _stat_from_group(s_aa: float, s_a_tot: float, diag_a: float) -> float:
        sum_xx = s_aa - diag_a
        s_bb = s_tot - 2.0 * s_a_tot + s_aa
        sum_yy = s_bb - (trace - diag_a)
        sum_xy = s_a_tot - s_aa
        return float(sum_xx / (n * (n - 1)) + sum_yy / (m * (m - 1)) - 2.0 * sum_xy / (n * m))

    idx_obs = np.arange(n)
    obs_l = np.zeros((n_tot, 1), dtype=np.float64)
    obs_l[idx_obs, 0] = 1.0
    m1 = K @ obs_l
    observed = _stat_from_group(
        float((obs_l * m1).sum()),
        float(row_tot[idx_obs].sum()),
        float(diag[idx_obs].sum()),
    )

    rng = _resolve_rng(seed, n, m)
    indices = np.arange(n_tot)
    perms = np.empty((B, n), dtype=np.intp)
    for b in range(B):
        rng.shuffle(indices)
        perms[b] = indices[:n]

    perm_stats = np.empty(B, dtype=np.float64)
    for start in range(0, B, perm_chunk):
        chunk = perms[start : start + perm_chunk]
        bc = chunk.shape[0]
        L = np.zeros((n_tot, bc), dtype=np.float64)
        L[chunk.T, np.arange(bc)[None, :]] = 1.0
        M1 = K @ L
        s_aa = np.einsum("ib,ib->b", L, M1)
        s_a_tot = row_tot[chunk].sum(axis=1)
        diag_a = diag[chunk].sum(axis=1)
        for j in range(bc):
            perm_stats[start + j] = _stat_from_group(
                float(s_aa[j]), float(s_a_tot[j]), float(diag_a[j])
            )

    n_ge = int(np.sum(perm_stats >= observed))
    return PermutationResult(
        observed=observed,
        permutation_distribution=perm_stats,
        p_value=(1.0 + n_ge) / (B + 1.0),
        B=B,
    )


# ---------------------------------------------------------------------------
# Replicate simulation (chunked generation → signatures + M_b triples)
# ---------------------------------------------------------------------------


def _simulate_group(
    *,
    rho: float,
    n_windows: int,
    T_seconds: int,
    n_eggs: int,
    depth: int,
    seed_seq: np.random.SeedSequence,
    chunk_size: int,
    with_triples: bool,
    sub_window_tau: int | None = None,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
    injection: Injection = EVENT_SET_INJECTION,
    with_d2: bool = False,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64] | None, npt.NDArray[np.float64] | None]:
    """Simulate one group's raw signatures (and optionally M_b triples and D⁽²⁾ values).

    ``injection`` at ``rho`` (``rho = 0`` is the binomial null for every
    injection kind), the §5.1 network path per window, raw truncated
    signatures (c = 1). The default is generator (ii)
    (``"inter_egg_correlation"``); ``"sign_balanced"`` is generator (v)
    for the §6.8(v) Outcome-8 verdict-level control, and
    ``"variance_inflation"`` and ``"shared_volatility"`` are generators (iii)
    and (iv) for their set-level batteries (:data:`GENERATOR_INJECTION`).
    With ``sub_window_tau`` set, the per-window feature is instead the
    §5.1 sub-path expected signature, read through the shared Window bridge
    (:func:`gcpsig.paths.features.stack_window_features`;
    amendment 2026-07-11; review, chunk 4, R1). Triples are the Phase-5 M_b summaries
    per window (:func:`gcpsig.network.statistics.matrix_summary_triple`
    of the per-second cross-egg correlation matrix), computed from the
    same trial sums in the same chunk pass. With ``with_d2`` set, each window's D⁽²⁾ off-diagonal
    mean is computed from the same trial sums by §6.7's own per-window statistic
    (:func:`gcpsig.network.phase5._second_moment_offdiag`), for the (iv) battery (amendment
    2026-09-28; review, controls/runners chunk 4, K1).

    ``chunk_size`` is a **memory knob only** — the output is byte-identical at
    every chunk size, which the module's determinism claim implies and which
    ``test_chunk_size_is_a_memory_knob_not_a_seeding_parameter`` pins.

    That was not always so. Until 2026-08-21 the seeds were spawned *per chunk*
    (``seed_seq.spawn(n_chunks)``), so the chunk count decided every child stream
    and the same seed produced entirely different numbers at different chunk
    sizes — measured checksums 300435 / 46200 / 43865 / 22315 at chunk sizes
    3 / 4 / 7 / 500. The null cells compounded it: the flat draw asks for
    ``count * n_eggs`` columns at once, so a window's values also depended on how
    many windows shared its batch. Seeds are now spawned **per window** and the
    generator is called one window at a time, which makes both couplings
    impossible. See ``docs/amendments.md`` 2026-08-21.
    """
    sig_dim = sum(_N_CHANNELS**n for n in range(1, depth + 1))
    features = np.empty((n_windows, sig_dim), dtype=np.float64)
    triples = np.empty((n_windows, 3), dtype=np.float64) if with_triples else None
    d2 = np.empty(n_windows, dtype=np.float64) if with_d2 else None

    # Per-window, never per-chunk: SeedSequence.spawn is prefix-deterministic, so
    # window i draws child i whatever the chunking. `chunk_size` then only bounds
    # how many windows are held in flight.
    window_seqs = seed_seq.spawn(n_windows)
    n_chunks = math.ceil(n_windows / chunk_size)
    row = 0
    for _chunk_index in range(n_chunks):
        count = min(chunk_size, n_windows - row)
        trial_sums = np.concatenate(
            [
                _generate_window_trial_sums(
                    injection=injection,
                    magnitude=rho,
                    n_paths=1,
                    T_seconds=T_seconds,
                    n_eggs_per_window=n_eggs,
                    seed_seq=window_seqs[row + j],
                )
                for j in range(count)
            ],
            axis=1,
        )
        # The §5.1 feature reads the chunk's Windows through the shared bridge,
        # ``stack_window_features``: the construction Test D, the null controls, the XOR ablation
        # and Study 2 read. (D⁽²⁾ reads the same Windows through §6.7's own
        # ``_second_moment_offdiag``, not the bridge; this said both used it — review, chunk 4,
        # linear LA7.) This built its own copy of the composition, so a change at the
        # canonical site would have left §9's calibration on a different feature from the statistic
        # it zones, with every test green (review, chunk 4, R1). Byte-identical, measured on 45
        # cells and a full replicate (``docs/optimization_ledger.md``). The retired whole-window
        # echo keeps its own path, pinned by ``TestSyntheticNetworkPathBitIdentity``.
        # Through ``feature_form``'s bridge since amendment 2026-12-10 (sixth entry): the trials
        # here are drawn in memory, so at τ_s* the lock-in reads the exact polynomial form, and
        # through iisignature the bridge is ``stack_window_features`` itself.
        windows = (
            _windows_from_trial_sums(trial_sums)
            if sub_window_tau is not None or d2 is not None
            else None
        )
        sub_features = (
            stack_features(windows, tau=sub_window_tau, depth=depth, form=feature_form)
            if windows is not None and sub_window_tau is not None
            else None
        )
        for i in range(count):
            window_ts = trial_sums[:, i, :]
            if sub_features is None:
                path = _synthetic_network_path(window_ts, T=float(T_seconds))
                features[row + i] = truncated_signature(path, depth)
            else:
                features[row + i] = sub_features[i]
            if triples is not None:
                # The registered triple: every window here has one egg count and every second
                # valid, where §6.7's standardised triple is this under one affine map a
                # coordinate up to its draws' error, so this is its limit (amendment 2026-11-27).
                m_b = correlation_matrix(z_score(window_ts).T)
                triples[row + i] = np.asarray(matrix_summary_triple(m_b), dtype=np.float64)
            if d2 is not None:
                assert windows is not None
                d2[row + i] = _second_moment_offdiag(windows[i])
        row += count
    return features, triples, d2


@dataclass(frozen=True)
class ReplicateOutcome:
    """One replicate's test outputs (plain floats; multiprocessing-safe)."""

    test_a_p: float
    test_a_mmd: float
    level_mmds: tuple[float, ...]
    p5_joint_p: float | None
    p5_joint_mmd: float | None
    p5_summary_ps: tuple[float, float, float] | None
    #: The exploratory D⁽²⁾ test's p-value, for the (iv) battery (review, chunk 4, K1).
    p5_d2_p: float | None = None
    #: Test B's per-level unadjusted and standardised-maxT p-values, read off Test A's own
    #: permutations on the c-weighted levels (:func:`gcpsig.supervised.test_b.level_permutation_p_values`),
    #: for §10's fallback trigger (amendment 2026-11-14, third entry). They take no draw, and equal
    #: production Test B's on the same seed up to exact ties (amendment 2026-09-28, correction C7).
    test_b_p_unadjusted: tuple[float, ...] | None = None
    test_b_p_fwer: tuple[float, ...] | None = None


@dataclass(frozen=True)
class _ReplicateSpec:
    """Picklable work unit for one replicate."""

    master_seed: int
    arm: int
    rho: float
    c_phi: float
    replicate: int
    m_events: int
    n_baseline_per_event: int
    T_seconds: int
    n_eggs: int
    depth: int
    B: int
    chunk_size: int
    with_phase5: bool
    #: The §5.1 sub-path scale τ_s: mean τ-scale sub-path signatures, the locked construction
    #: since 2026-07-11 (Appendix A: τ_s* = 3 s). ``None`` is the retired whole-window echo; it said
    #: "``None`` = the locked construction", false since then, and six public producers defaulted
    #: to it while the lock-in gate audits τ_s = 3 (review, chunk 4, K8; their defaults are now
    #: τ_s*). Deliberately not part of the seeding entropy, so ``None`` runs keep
    #: their pre-existing seeds and a τ run reuses the same draws (paired
    #: comparison across τ at equal (arm, ρ, c, replicate)).
    sub_window_tau: int | None = None
    #: Event-group generator. Default (ii); ``"sign_balanced"`` = (v) for
    #: the §6.8(v) verdict-level control; (iii) and (iv) as in
    #: :data:`GENERATOR_INJECTION`. Like ``sub_window_tau``, not
    #: part of the seeding entropy — injection arms take distinct ``arm``
    #: slots, and the default keeps every existing arm byte-identical.
    injection: Injection = "inter_egg_correlation"
    #: Also run the exploratory D⁽²⁾ test on the same draws (the (iv) battery). Not part of the
    #: seeding entropy: D⁽²⁾ takes the fifth Phase-5 child seed, which no other test reads.
    with_d2: bool = False
    #: The form the §5.1 feature is computed in (:mod:`gcpsig.paths.polynomial_feature`; amendment
    #: 2026-12-10, sixth entry). Not part of the seeding entropy, so both forms read the same
    #: draws: the check against iisignature compares them replicate for replicate. iisignature by
    #: default, the engine's form before the amendment; the lock-in's entry points pass
    #: :data:`DEFAULT_FEATURE_FORM`.
    feature_form: str = FEATURE_FORM_IISIGNATURE


def _replicate_seed_seq(spec: _ReplicateSpec) -> np.random.SeedSequence:
    return np.random.SeedSequence(
        [
            int(spec.master_seed),
            int(spec.arm),
            round(spec.rho * 1e12),
            round(spec.c_phi * 1e6),
            int(spec.replicate),
        ]
    )


@dataclass(frozen=True, eq=False)
class ReplicateDraws:
    """One replicate's simulated groups and the seed sequences its tests draw from.

    ``seed_seq`` has spawned its first four children (events, baselines, Test A, Phase 5), so a
    reader that needs more draws on the same replicate spawns the next ones from it, leaving
    these four, and every recorded result, as they were.
    """

    X: npt.NDArray[np.float64]
    Y: npt.NDArray[np.float64]
    ev_triples: npt.NDArray[np.float64] | None
    bl_triples: npt.NDArray[np.float64] | None
    ev_d2: npt.NDArray[np.float64] | None
    bl_d2: npt.NDArray[np.float64] | None
    ta_seq: np.random.SeedSequence
    p5_seq: np.random.SeedSequence
    seed_seq: np.random.SeedSequence


def simulate_replicate(spec: _ReplicateSpec) -> ReplicateDraws:
    """Simulate one main-set replicate's event and baseline groups, as :func:`_run_replicate` does."""
    rep_seq = _replicate_seed_seq(spec)
    ev_seq, bl_seq, ta_seq, p5_seq = rep_seq.spawn(4)

    X, ev_triples, ev_d2 = _simulate_group(
        rho=spec.rho,
        n_windows=spec.m_events,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=ev_seq,
        chunk_size=spec.chunk_size,
        with_triples=spec.with_phase5,
        sub_window_tau=spec.sub_window_tau,
        feature_form=spec.feature_form,
        injection=spec.injection,
        with_d2=spec.with_d2,
    )
    Y, bl_triples, bl_d2 = _simulate_group(
        rho=0.0,
        n_windows=spec.m_events * spec.n_baseline_per_event,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=bl_seq,
        chunk_size=spec.chunk_size,
        with_triples=spec.with_phase5,
        sub_window_tau=spec.sub_window_tau,
        feature_form=spec.feature_form,
        with_d2=spec.with_d2,
    )
    return ReplicateDraws(
        X=X,
        Y=Y,
        ev_triples=ev_triples,
        bl_triples=bl_triples,
        ev_d2=ev_d2,
        bl_d2=bl_d2,
        ta_seq=ta_seq,
        p5_seq=p5_seq,
        seed_seq=rep_seq,
    )


def _run_replicate(spec: _ReplicateSpec) -> ReplicateOutcome:
    """Simulate one main-set replicate and run the set-level tests."""
    return replicate_outcome(spec, simulate_replicate(spec))


def replicate_outcome(spec: _ReplicateSpec, draws: ReplicateDraws) -> ReplicateOutcome:
    """Run the set-level tests on one replicate's draws: Test A, Test B's p-values, Phase 5."""
    X, Y = draws.X, draws.Y
    ev_triples, bl_triples, ev_d2, bl_d2 = (
        draws.ev_triples,
        draws.bl_triples,
        draws.ev_d2,
        draws.bl_d2,
    )
    ta_seq, p5_seq = draws.ta_seq, draws.p5_seq
    offsets = _level_offsets(_N_CHANNELS, spec.depth)
    ta_seed = int(ta_seq.generate_state(1, dtype=np.uint32)[0])
    level_res = fast_linear_level_permutation_test(X, Y, offsets=offsets, B=spec.B, seed=ta_seed)
    test_a = level_res.as_permutation_result(spec.c_phi)
    w = _c_weights(spec.c_phi, spec.depth)
    level_mmds = tuple(float(v) for v in (level_res.level_observed * w))
    b_unadjusted, b_fwer = level_permutation_p_values(
        level_res.level_observed * w, level_res.level_permuted * w
    )

    p5_joint_p: float | None = None
    p5_joint_mmd: float | None = None
    p5_summary_ps: tuple[float, float, float] | None = None
    p5_d2_p: float | None = None
    if spec.with_phase5:
        assert ev_triples is not None and bl_triples is not None
        p5_seed = int(p5_seq.generate_state(1, dtype=np.uint32)[0])
        # Same per-sub-test seed derivation as gcpsig.network.phase5.run_phase5.
        seeds = _child_seeds(p5_seed, 5)
        summary_ps: list[float] = []
        scalar_offsets = [(0, 1)]
        for col in range(3):
            res = fast_linear_level_permutation_test(
                ev_triples[:, col : col + 1],
                bl_triples[:, col : col + 1],
                offsets=scalar_offsets,
                B=spec.B,
                seed=seeds[col],
            )
            summary_ps.append(res.p_value_at_c(1.0))
        ev_std, bl_std = _standardise_pooled(ev_triples, bl_triples)
        joint = fast_rbf_permutation_test(ev_std, bl_std, B=spec.B, seed=seeds[3])
        p5_joint_p = joint.p_value
        p5_joint_mmd = joint.observed
        p5_summary_ps = (summary_ps[0], summary_ps[1], summary_ps[2])
        if ev_d2 is not None and bl_d2 is not None:
            # §6.7's D⁽²⁾ arm: the linear scalar MMD on the per-window off-diagonal means, on
            # run_phase5's fifth child seed, as it runs it (review, chunk 4, K1).
            d2_res = fast_linear_level_permutation_test(
                ev_d2[:, None], bl_d2[:, None], offsets=scalar_offsets, B=spec.B, seed=seeds[4]
            )
            p5_d2_p = d2_res.p_value_at_c(1.0)

    return ReplicateOutcome(
        test_a_p=test_a.p_value,
        test_a_mmd=test_a.observed,
        level_mmds=level_mmds,
        p5_joint_p=p5_joint_p,
        p5_joint_mmd=p5_joint_mmd,
        p5_summary_ps=p5_summary_ps,
        p5_d2_p=p5_d2_p,
        test_b_p_unadjusted=tuple(b_unadjusted[n] for n in sorted(b_unadjusted)),
        test_b_p_fwer=tuple(b_fwer[n] for n in sorted(b_fwer)),
    )


def _run_replicates(
    specs: Sequence[_ReplicateSpec],
    n_workers: int,
) -> list[ReplicateOutcome]:
    if n_workers <= 1:
        return [_run_replicate(s) for s in specs]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        return list(pool.map(_run_replicate, specs))


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


def wilson_ci(k: int, n: int, *, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion (95% default).

    The interval §9.2(d)'s power CIs are registered as (amendment 2026-09-30). Report only: no
    gate reads it. Unlike the Wald interval it does not collapse to zero width at k = 0 or k = n.

    References
    ----------
    - Wilson, E. B. (1927). Probable inference, the law of succession, and statistical
      inference. *JASA* 22, 209–212.
    - Brown, L. D., Cai, T. T. & DasGupta, A. (2001). Interval estimation for a binomial
      proportion. *Statistical Science* 16, 101–133.
    """
    if n < 1:
        raise ValueError(f"n must be ≥ 1; got {n}")
    p_hat = k / n
    denom = 1.0 + z * z / n
    centre = (p_hat + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p_hat * (1.0 - p_hat) / n + z * z / (4 * n * n))
    return (max(0.0, centre - half), min(1.0, centre + half))


def interpolate_crossing(
    rhos: Sequence[float],
    powers: Sequence[float],
    *,
    target: float,
    strict: bool = False,
) -> tuple[float | None, bool]:
    """First upward crossing of ``target`` — linear in log10(ρ).

    Returns ``(rho_star, at_grid_floor)``. ``rho_star`` is ``None`` if
    the power curve never reaches ``target``; ``at_grid_floor`` is
    ``True`` when the first grid point already meets the target (then
    ``rho_star`` equals the grid floor and the true crossing lies at or
    below it — reported, not extrapolated).

    ``strict`` asks for the first power *above* ``target`` rather than the first at or above it.
    A power curve *reaches* a target, so ρ*, the Phase-5 ρ* and §6.8(v)'s detection bound use the
    default. §6.8(v)'s deflation bound is where Test A stops being null, and §6.8(v)(b) calls a rate
    "at or below the 0.10 visibility bar" null, so it is strict, as its per-window twin
    (:func:`power_sweep._interp_threshold_crossing`) is. On the k/n lattice a rate of exactly 0.10
    is ordinary, and at one the window read as absent (review, chunk 4, I3).

    The rule is registered in §6.8.7 and Appendix A (amendment 2026-09-30, review finding F1):
    the first grid interval whose upper point reaches the target, interpolated linearly in log₁₀ ρ
    — log-dose interpolation, the conventional reading on a log-spaced grid (Reed & Muench 1938,
    *Am. J. Hygiene* 27, 493–497). Read linearly in ρ, the recorded final ρ* would be 3.6% higher
    (``docs/phase6_diagnostics.md`` 2026-09-30).
    """
    if len(rhos) != len(powers) or not rhos:
        raise ValueError("rhos and powers must be equal-length and non-empty")

    def crosses(power: float) -> bool:
        return power > target if strict else power >= target

    if crosses(powers[0]):
        return float(rhos[0]), True
    for i in range(1, len(rhos)):
        if crosses(powers[i]):
            p_lo, p_hi = powers[i - 1], powers[i]
            x_lo, x_hi = math.log10(rhos[i - 1]), math.log10(rhos[i])
            # crosses(p_hi) and not crosses(p_lo) imply p_hi != p_lo, so the division is safe; a
            # branch for equal powers here could not be reached (review, chunk 4, linear, carried).
            frac = (target - p_lo) / (p_hi - p_lo)
            return float(10.0 ** (x_lo + frac * (x_hi - x_lo))), False
    return None, False


def _median_shares(level_rows: npt.NDArray[np.float64]) -> tuple[tuple[float, ...], int]:
    r"""Median per-level share across replicates, **and** the degenerate count.

    Per ``gcpsig.supervised.test_b``: shares are 0.0 for a replicate whose total
    MMD² is ≤ 0 (the unbiased estimator can be negative). Those all-zero rows are
    still pooled into the median — that is the Test-B convention and is retained,
    because changing it would move recorded numbers.

    What changed on 2026-08-25 is that the count is **returned rather than
    discarded**, so a caller cannot report a share profile without also reporting
    how many replicates contributed nothing but zeros to it. The tuple return is
    deliberate: the count cannot be dropped by forgetting to ask for it.

    Why it matters, measured. At the §9.2 threshold operating point (rho* = 4.11e-4,
    M = 450 events at 10:1, 100 replicates) the rate is **1%** and the medians move
    only in the fourth decimal — harmless. But the rate is a property of the
    operating point, not of the code: the same construction at a weak cell
    (ρ_w, 80 vs 80 windows) ran **36% degenerate** with a level-5 share range of
    [−3.66, 14.20]. ``run_bracket_curve`` sweeps grid points *below* ρ\*, where
    nothing currently says which regime it is in.

    References
    ----------
    - ``docs/phase6_diagnostics.md`` 2026-08-25 (both measurements).
    - ``docs/scripts_review_2026-08-25.md`` — the sibling defect in
      ``scripts/study1_level_share_directional.py``, found first.
    """
    totals = level_rows.sum(axis=1)
    shares = np.zeros_like(level_rows)
    positive = totals > 0.0
    shares[positive] = level_rows[positive] / totals[positive, None]
    n_degenerate = int(level_rows.shape[0] - positive.sum())
    return tuple(float(v) for v in np.median(shares, axis=0)), n_degenerate


# ---------------------------------------------------------------------------
# Result bundles
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GridPointResult:
    """Aggregated outcomes at one injection magnitude ρ."""

    rho: float
    n_replicates: int
    test_a_power: float
    test_a_power_ci: tuple[float, float]
    median_test_a_mmd: float
    median_level_shares: tuple[float, ...]
    #: Replicates whose total MMD² was ≤ 0 and so contributed an all-zero share
    #: vector to the median above. Reported, not hidden: a profile over 64 of 100
    #: replicates is a different object from one over 100.
    n_degenerate_shares: int
    phase5_joint_power: float | None
    phase5_joint_power_ci: tuple[float, float] | None
    median_phase5_joint_mmd: float | None
    phase5_summary_powers: tuple[float, float, float] | None
    n_both_reject: int | None
    n_test_a_only: int | None
    n_phase5_only: int | None
    n_neither: int | None
    #: The quartiles of the Phase-5 joint MMD² behind ``median_phase5_joint_mmd``. The §6.7 floor
    #: is that median at ρ\*_P5, and the resolution rule's median test reads its spread
    #: (amendment 2026-09-25, ninth entry; review finding S5). ``None`` without a Phase-5 arm.
    phase5_joint_mmd_iqr: tuple[float, float] | None = None
    #: The exploratory D⁽²⁾ test's rejection rate, when the curve ran it (the (iv) battery; review,
    #: chunk 4, K1). ``None`` otherwise.
    phase5_d2_power: float | None = None
    #: Per level n (index n - 1), the paired Test-B rejections at alpha §10's trigger reads:
    #: ``(maxT rejects, Bonferroni rejects, Bonferroni only, maxT only)``
    #: (:func:`paired_test_b_rejections`; amendment 2026-11-14, third entry). ``None`` when the
    #: replicates did not record Test B's p-values.
    test_b_level_rejections: tuple[tuple[int, int, int, int], ...] | None = None


@dataclass(frozen=True)
class BracketCurveResult:
    """The §6.8.7 set-level power curve (one φ-scaling c)."""

    c_phi: float
    points: tuple[GridPointResult, ...]
    rho_star: float | None
    rho_star_at_grid_floor: bool
    monotonic: bool
    phase5_rho_star: float | None
    alpha: float
    target_power: float
    B: int
    config_echo: Mapping[str, Any]

    def power_at(self, rho: float) -> float | None:
        """Test-A power at an exact grid point (None if absent)."""
        for pt in self.points:
            if abs(pt.rho - rho) <= 1e-12 * max(abs(rho), 1e-300):
                return pt.test_a_power
        return None


@dataclass(frozen=True)
class SelectionResult:
    """§9.1 pass-2 constrained argmax at the selection point."""

    rho_selection: float
    c_grid: tuple[float, ...]
    power_by_c: Mapping[float, float]
    type_i_by_c: Mapping[float, float]
    selected_c: float | None
    tie_set: tuple[float, ...]
    selection_failed: bool
    selection_failure_reason: str | None
    n_replicates: int
    B: int
    #: The standard error of each c's power at the selection point, ``√(p(1−p)/n)``. §9.1
    #: requires "the power and its standard error at every c" to be reported; until 2026-09-24
    #: no SE was (review finding K6).
    power_se_by_c: Mapping[float, float]
    #: Each replicate's reject decision at every c, in replicate order: one draw scored at every
    #: c, so the per-c powers are paired. The §9.1 tie band is the paired SE of the difference,
    #: computed from these (amendment 2026-09-24), and they are kept so it can be recomputed.
    power_rejections_by_c: Mapping[float, tuple[bool, ...]]
    #: The geometry, seed and counts the selection ran at (:func:`_stage_echo`). It recorded only B,
    #: so a selection re-run at another seed or M was invisible to the lock-in gate (review
    #: finding S2; amendment 2026-09-25, ninth entry).
    config_echo: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ThresholdBatchResult:
    """§9.2 threshold batch at one (ρ, c): median set-level MMD² + shares."""

    rho: float
    c_phi: float
    n_replicates: int
    rejection_rate: float
    rejection_rate_ci: tuple[float, float]
    median_mmd: float
    mmd_iqr: tuple[float, float]
    median_level_shares_scaled: tuple[float, ...]
    median_level_shares_unscaled: tuple[float, ...]
    #: Replicates contributing an all-zero c-scaled share vector (c-scaled total MMD² ≤ 0).
    #: Per-level unbiased MMD² takes both signs, and c²ⁿ weights the levels differently, so a
    #: total can change sign between the columns: this said the count was identical for both,
    #: and the c = 1 column went out with a count not its own (review, chunk 4, C1).
    n_degenerate_shares: int
    B: int
    #: As :attr:`SelectionResult.config_echo` (review finding S2).
    config_echo: Mapping[str, Any] = field(default_factory=dict)
    #: Each replicate's unscaled (c = 1) per-level MMD², from which both share distributions
    #: derive (level n scales by c²ⁿ). §9.2(e) asks for the distributions; the medians alone were
    #: kept (review, chunk 4, K7; amendment 2026-09-28).
    level_mmds_per_replicate: tuple[tuple[float, ...], ...] = ()
    #: The unscaled (c = 1) column's own degenerate count (review, chunk 4, C1).
    n_degenerate_shares_unscaled: int = 0
    #: The c = 0.5 column §7.6 reads and its cuts were set at, whatever c §9.1 selects (amendment
    #: 2026-10-06): recovered exactly from :attr:`level_mmds_per_replicate`. It was the selected c
    #: only, which a selection of c = 1 would have read as a median level-2 share of 0.05 against
    #: the 0.47 §7.6 reads (``docs/phase6_diagnostics.md`` 2026-09-01, the tail run's c = 1 column).
    median_level_shares_c05: tuple[float, ...] = ()
    #: The c = 0.5 column's own degenerate count.
    n_degenerate_shares_c05: int = 0


@dataclass(frozen=True)
class TestCFloorResult:
    """§7.2 Test-C AUC floor at the §9.2 injection."""

    rho: float
    #: The c the replicates were drawn at: the §9.1-selected c. Test C reads no c, but the seed
    #: does (review, chunk 4, linear LA1; amendment 2026-09-30, second entry).
    c_phi: float
    n_replicates: int
    aucs: tuple[float, ...]
    median_auc: float
    #: As :attr:`SelectionResult.config_echo` (review finding S2).
    config_echo: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EventSetCalibrationResult:
    """Joint output of :func:`run_event_set_calibration` (§9.1 two-pass).

    A failed calibration is a result too, recorded as far as it ran: ``selection`` is ``None`` when
    pass 1 never reaches the target (ρ* undefined), and ``final_curve``, the threshold and both
    floors are ``None`` when the selection is undefined or fails. The lock-in gate reads that as
    §10's documented failure; it read "verdict missing" instead, because a failure wrote nothing
    (review, chunk 4, S5).
    """

    pass1_curve: BracketCurveResult
    selection: SelectionResult | None
    final_curve: BracketCurveResult | None
    rho_star_final: float | None
    threshold: ThresholdBatchResult | None
    power_at_xi0: float | None
    power_at_rho_w: float | None
    gate_power_at_rho_w_passed: bool | None
    config_echo: Mapping[str, Any]
    #: The §6.7 Phase-5 floor (a one-point curve at ρ\*_P5) and the §7.2 Test-C floor (at ρ\*),
    #: routed into the lock-in gate by amendment 2026-09-25, ninth entry (review finding S5): they
    #: were driver checkpoints the gate could not read. The orchestrator measures both in-process
    #: and the driver's writer assembles them from its stages (review, chunk 4, K2).
    phase5_floor: BracketCurveResult | None = None
    testc_floor: TestCFloorResult | None = None


@dataclass(frozen=True)
class Outcome8VerdictResult:
    """§6.8(v) Outcome-8 control at event-set scale, on the live verdicts.

    The set-level re-pointing of the generator-(v) control (Pass-3
    finding 9): both poles and the routing are read off the **live**
    Test-A and Phase-5 verdicts at the §9.1-selected c, not the
    seeded Monte Carlo aggregate-variance-ratio proxy at c = 1 that the
    per-window ``power_sweep.run_outcome8_control`` uses.

    ``detection_rho`` is the (v)-magnitude where the Phase-5 M_b joint
    reaches the target power (the Outcome-8 window's lower bound);
    ``deflation_rho`` is the (v)-magnitude where the *live* set-level
    Test A crosses ``deflation_visibility`` on the aggregate's (1−ρ)
    variance deficit (the upper bound — measured, not assumed, per the
    2026-06-24 amendment's invisibility pole). ``clean_window_exists``
    is True when a magnitude range lies between the two (an absent or
    empty window is a **reported finding**, not a calibration failure,
    per the amendment's non-blocking clause). ``routing_at_rho_w`` is
    the (both, A-only, P5-only, neither) joint-verdict count at
    ρ_w(N_cal, T), the point at which the §9 final curve records generator
    (ii)'s routing, so the 1-vs-8 discrimination is a same-engine,
    same-geometry, same-B contrast of the two tables. (This quoted (ii)'s
    2026-07-13 routing, 95/0/5/0, which the 2026-08-24 re-run superseded;
    review, chunk 4, linear LA4.)
    """

    curve: BracketCurveResult
    dual_c1: BracketCurveResult | None
    #: ``True`` iff some grid point's Phase-5 rate is significantly above ``alpha`` (a one-sided
    #: exact binomial, Bonferroni over the points; amendment 2026-09-28). When it is not, the
    #: harness measured nothing, and an absent window says nothing about Outcome 8 (it read
    #: "exceeds alpha somewhere"; review, chunk 4, C4). The per-window twin gained this in round 4
    #: (S2) and this one did not (reuse lens R2, 2026-09-25).
    harness_informative: bool
    #: §6.8(v)(a): Phase-5 power rises monotonically in the (v) magnitude, by the registered
    #: §6.8.3 rule. ``curve.monotonic`` is Test A's, and incidental here.
    phase5_monotonic: bool
    detection_rho: float | None
    detection_at_grid_floor: bool
    deflation_rho: float | None
    deflation_at_grid_floor: bool
    clean_window_exists: bool
    routing_at_rho_w: tuple[int, int, int, int] | None
    deflation_visibility: float
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Arms
# ---------------------------------------------------------------------------


def _curve_specs(
    *,
    master_seed: int,
    arm: int,
    grid: Sequence[float],
    c_phi: float,
    n_replicates: int,
    m_events: int,
    n_baseline_per_event: int,
    T_seconds: int,
    n_eggs: int,
    depth: int,
    B: int,
    chunk_size: int,
    with_phase5: bool,
    sub_window_tau: int | None = None,
    feature_form: str = FEATURE_FORM_IISIGNATURE,
    injection: Injection = "inter_egg_correlation",
    with_d2: bool = False,
) -> list[_ReplicateSpec]:
    return [
        _ReplicateSpec(
            master_seed=master_seed,
            arm=arm,
            rho=float(rho),
            c_phi=float(c_phi),
            replicate=rep,
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            B=B,
            chunk_size=chunk_size,
            with_phase5=with_phase5,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
            injection=injection,
            with_d2=with_d2,
        )
        for rho in grid
        for rep in range(n_replicates)
    ]


def paired_test_b_rejections(
    outcomes: Sequence[ReplicateOutcome], *, alpha: float
) -> tuple[tuple[int, int, int, int], ...] | None:
    """Count, per level, the replicates each family-wise control rejects at ``alpha``, paired.

    Returns one ``(maxT, Bonferroni, Bonferroni only, maxT only)`` tuple per level, or ``None``
    if any replicate lacks Test B's p-values. The last two are the discordant pairs §10's trigger
    tests (amendment 2026-11-14, third entry).
    """
    if not outcomes or any(
        o.test_b_p_unadjusted is None or o.test_b_p_fwer is None for o in outcomes
    ):
        return None
    n_levels = len(outcomes[0].test_b_p_unadjusted or ())
    counts = []
    for level in range(n_levels):
        k_max = k_bon = bon_only = max_only = 0
        for o in outcomes:
            assert o.test_b_p_unadjusted is not None and o.test_b_p_fwer is not None
            unadjusted = dict(enumerate(o.test_b_p_unadjusted, start=1))
            by_max = o.test_b_p_fwer[level] < alpha
            by_bon = bonferroni_level_p_values(unadjusted)[level + 1] < alpha
            k_max += by_max
            k_bon += by_bon
            bon_only += by_bon and not by_max
            max_only += by_max and not by_bon
        counts.append((k_max, k_bon, bon_only, max_only))
    return tuple(counts)


def _aggregate_point(
    rho: float,
    outcomes: Sequence[ReplicateOutcome],
    *,
    alpha: float,
    with_phase5: bool,
) -> GridPointResult:
    n = len(outcomes)
    a_reject = [o.test_a_p < alpha for o in outcomes]
    k_a = sum(a_reject)
    level_rows = np.asarray([o.level_mmds for o in outcomes], dtype=np.float64)
    _shares = _median_shares(level_rows)

    if with_phase5:
        p5_reject = [o.p5_joint_p is not None and o.p5_joint_p < alpha for o in outcomes]
        k_p5 = sum(p5_reject)
        joint_mmds = [o.p5_joint_mmd for o in outcomes if o.p5_joint_mmd is not None]
        summary_arr = np.asarray(
            [o.p5_summary_ps for o in outcomes if o.p5_summary_ps is not None],
            dtype=np.float64,
        )
        summary_powers = tuple(float(v) for v in (summary_arr < alpha).mean(axis=0))
        n_both = sum(1 for a, p in zip(a_reject, p5_reject, strict=True) if a and p)
        n_a_only = sum(1 for a, p in zip(a_reject, p5_reject, strict=True) if a and not p)
        n_p5_only = sum(1 for a, p in zip(a_reject, p5_reject, strict=True) if not a and p)
        n_neither = n - n_both - n_a_only - n_p5_only
        d2_ps = [o.p5_d2_p for o in outcomes if o.p5_d2_p is not None]
        d2_power = sum(1 for p in d2_ps if p < alpha) / n if d2_ps and len(d2_ps) == n else None
        return GridPointResult(
            rho=rho,
            n_replicates=n,
            test_a_power=k_a / n,
            test_a_power_ci=wilson_ci(k_a, n),
            median_test_a_mmd=float(np.median([o.test_a_mmd for o in outcomes])),
            median_level_shares=_shares[0],
            n_degenerate_shares=_shares[1],
            phase5_joint_power=k_p5 / n,
            phase5_joint_power_ci=wilson_ci(k_p5, n),
            median_phase5_joint_mmd=float(np.median(joint_mmds)),
            phase5_summary_powers=(summary_powers[0], summary_powers[1], summary_powers[2]),
            phase5_joint_mmd_iqr=(
                float(np.percentile(joint_mmds, 25)),
                float(np.percentile(joint_mmds, 75)),
            ),
            n_both_reject=n_both,
            n_test_a_only=n_a_only,
            n_phase5_only=n_p5_only,
            n_neither=n_neither,
            phase5_d2_power=d2_power,
            test_b_level_rejections=paired_test_b_rejections(outcomes, alpha=alpha),
        )
    return GridPointResult(
        rho=rho,
        n_replicates=n,
        test_a_power=k_a / n,
        test_a_power_ci=wilson_ci(k_a, n),
        median_test_a_mmd=float(np.median([o.test_a_mmd for o in outcomes])),
        median_level_shares=_shares[0],
        n_degenerate_shares=_shares[1],
        phase5_joint_power=None,
        phase5_joint_power_ci=None,
        median_phase5_joint_mmd=None,
        phase5_summary_powers=None,
        n_both_reject=None,
        n_test_a_only=None,
        n_phase5_only=None,
        n_neither=None,
        test_b_level_rejections=paired_test_b_rejections(outcomes, alpha=alpha),
    )


def run_bracket_curve(
    *,
    c_phi: float = 1.0,
    grid: Sequence[float] | None = None,
    n_replicates: int = CURVE_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    target_power: float = DEFAULT_TARGET_POWER,
    with_phase5: bool = True,
    monotonic_tolerance: float = MONOTONE_TOLERANCE,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    arm: int = _ARM_CURVE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
    injection: Injection = EVENT_SET_INJECTION,
    with_d2: bool = False,
) -> BracketCurveResult:
    """Measure the §6.8.7 set-level power curve over the bracket grid.

    With ``with_phase5=True`` each replicate also runs the Phase-5 M_b
    joint (RBF on pooled-standardised triples) and per-summary tests on
    the **same draws**, so the per-point routing counts
    (Test-A × Phase-5 joint verdicts) are true joint probabilities —
    the Outcome-1/Outcome-8 discrimination table at honest scale.
    ``injection`` selects the event-group generator (default (ii);
    ``"sign_balanced"`` = (v), the §6.8(v) verdict-level control arm; (iii) and (iv) as in
    :data:`GENERATOR_INJECTION`, for their batteries). ``with_d2`` also runs §6.7's
    exploratory D⁽²⁾ test on the same draws (the (iv) battery); it needs the Phase-5 arm.
    """
    if with_d2 and not with_phase5:
        raise ValueError("with_d2 needs the Phase-5 arm (with_phase5=True)")
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    require_monotone_tolerance(monotonic_tolerance, name="monotonic_tolerance")  # L7
    grid_t = (
        bracket_grid(n_eggs=n_eggs, T_w_seconds=float(T_seconds))
        if grid is None
        else tuple(float(g) for g in grid)
    )
    _require_ascending(grid_t, name="grid")
    master_seed = int(RNG_SEED if seed is None else seed)
    specs = _curve_specs(
        master_seed=master_seed,
        arm=arm,
        grid=grid_t,
        c_phi=c_phi,
        n_replicates=n_replicates,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        B=B,
        chunk_size=chunk_size,
        with_phase5=with_phase5,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
        injection=injection,
        with_d2=with_d2,
    )
    outcomes = _run_replicates(specs, n_workers)

    points: list[GridPointResult] = []
    for gi, rho in enumerate(grid_t):
        chunk = outcomes[gi * n_replicates : (gi + 1) * n_replicates]
        points.append(_aggregate_point(rho, chunk, alpha=alpha, with_phase5=with_phase5))

    powers = [pt.test_a_power for pt in points]
    rho_star, at_floor = interpolate_crossing(grid_t, powers, target=target_power)
    # Reuse lens R1, 2026-09-25: this was a third literal 0.05, and the one that decided the recorded
    # §6.8.3 PASS; the audited constant was another copy. The registered rule, exact on the counts.
    monotonic = monotone_within(powers, tolerance=monotonic_tolerance, n=n_replicates)
    phase5_rho_star: float | None = None
    if with_phase5:
        p5_powers = [pt.phase5_joint_power for pt in points]
        if all(p is not None for p in p5_powers):
            phase5_rho_star, _ = interpolate_crossing(
                grid_t, [float(p) for p in p5_powers if p is not None], target=target_power
            )

    return BracketCurveResult(
        c_phi=c_phi,
        points=tuple(points),
        rho_star=rho_star,
        rho_star_at_grid_floor=at_floor,
        monotonic=monotonic,
        phase5_rho_star=phase5_rho_star,
        alpha=alpha,
        target_power=target_power,
        B=B,
        config_echo={
            "m_events": m_events,
            "n_baseline_per_event": n_baseline_per_event,
            "T_seconds": T_seconds,
            "n_eggs": n_eggs,
            "depth": depth,
            "n_replicates": n_replicates,
            "grid": list(grid_t),
            "with_phase5": with_phase5,
            "seed": master_seed,
            "arm": arm,
            "sub_window_tau": sub_window_tau,
            **feature_form_echo(feature_form, tau=sub_window_tau),
            "injection": injection,
            # The tolerance that decided ``monotonic``; the 2026-08-24 curves record none.
            "monotonic_tolerance": monotonic_tolerance,
            "with_d2": with_d2,
        },
    )


def _require_ascending(grid: tuple[float, ...], *, name: str) -> None:
    """Refuse a ρ grid that is not strictly ascending.

    The crossings and the monotone checks read a curve in grid order. Reversed, the set-level
    Outcome-8 control reported Phase 5 not monotone and its detection bound at the grid floor on
    the same curve; the per-window twin sorts its grid (linear lens L4, 2026-09-25). Refused rather
    than sorted, because ``points`` keeps the grid's order into the recorded JSON.
    """
    if any(b <= a for a, b in itertools.pairwise(grid)):
        raise ValueError(f"{name} must be strictly ascending; got {list(grid)}")


@dataclass(frozen=True)
class Outcome8Window:
    """§6.8(v)'s window flags, as :func:`derive_outcome8_window` reads them off one curve."""

    harness_informative: bool
    phase5_monotonic: bool
    detection_rho: float | None
    detection_at_grid_floor: bool
    deflation_rho: float | None
    deflation_at_grid_floor: bool
    clean_window_exists: bool


def derive_outcome8_window(
    grid: Sequence[float],
    test_a_powers: Sequence[float],
    phase5_powers: Sequence[float],
    *,
    alpha: float,
    target_power: float,
    deflation_visibility: float,
    monotonic_tolerance: float,
    n_replicates: int | None,
) -> Outcome8Window:
    """Read §6.8(v)'s window off a set-level curve: the one rule, for the producer and the gate.

    The detection bound is where Phase-5 power first reaches ``target_power``; the deflation
    bound is where Test A first rises above ``deflation_visibility``, a rate at the bar being null
    by §6.8(v)(b); a clean window lies between them. The harness is informative if some point's Phase-5 rate is significantly above
    ``alpha`` (:func:`power_sweep._harness_informative`; amendment 2026-09-28), and (a) needs
    it monotone by the registered §6.8.3 rule. Extracted from
    :func:`run_outcome8_verdict_discrimination` so the lock-in gate re-derives the flags from the
    recorded curve instead of reading them as stored, as it does §6.8.3's gate and §9.1's
    selection (linear lens L1, 2026-09-26).

    Raises
    ------
    ValueError
        If the grid and either power list differ in length, or any is empty
        (:func:`interpolate_crossing`).
    """
    # Strict: §6.8(v)(b) calls a Test-A rate at the bar null (review, chunk 4, I3).
    deflation_rho, deflation_at_floor = interpolate_crossing(
        grid, test_a_powers, target=deflation_visibility, strict=True
    )
    detection_rho, detection_at_floor = interpolate_crossing(
        grid, phase5_powers, target=target_power
    )
    return Outcome8Window(
        harness_informative=_harness_informative(phase5_powers, alpha, n_replicates),
        phase5_monotonic=monotone_within(
            phase5_powers, tolerance=monotonic_tolerance, n=n_replicates
        ),
        detection_rho=detection_rho,
        detection_at_grid_floor=detection_at_floor,
        deflation_rho=deflation_rho,
        deflation_at_grid_floor=deflation_at_floor,
        clean_window_exists=detection_rho is not None
        and (deflation_rho is None or deflation_rho > detection_rho),
    )


def run_outcome8_verdict_discrimination(
    *,
    c_phi: float,
    grid: Sequence[float] | None = None,
    dual_c1_grid: Sequence[float] | None = None,
    n_replicates: int = OUTCOME8_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    target_power: float = DEFAULT_TARGET_POWER,
    deflation_visibility: float = DEFAULT_OUTCOME8_DEFLATION_VISIBILITY,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
    monotonic_tolerance: float = MONOTONE_TOLERANCE,
) -> Outcome8VerdictResult:
    """Run the §6.8(v) Outcome-8 control on the live set-level verdicts.

    Generator (v) (sign-balanced inter-egg correlation) pushed through
    the full event-set replication — the same engine, geometry, B and
    verdicts as the §9 calibration — at the §9.1-selected ``c_phi``,
    with the Phase-5 M_b arm on the same draws. Implements the owed
    verdict-level re-pointing of the per-window
    ``power_sweep.run_outcome8_control`` (Pass-3 finding 9,
    `docs/adversarial_review_response.md` owed item 5): the old control
    classifies aggregate visibility by a seeded Monte Carlo variance-ratio
    proxy at c = 1; here both poles and the {1, 8} routing are the live
    permutation verdicts at the selected c.

    Default grid: ρ_w(N_cal, T) × (1/5, 1/2, 1, 3, 9, 27, 81). The two
    sub-ρ_w rungs bracket the §9-measured Phase-5 crossing on (ii)
    (ρ*_P5 = 2.714×10⁻⁴, just under ρ_w/2, in the 2026-08-24 re-run, §6.7;
    this quoted the 2026-07-13 value, 2.90×10⁻⁴, which lies above both
    rungs — review, chunk 4, linear LA4); the supra-ρ_w rungs span the
    predicted deflation onset (Test A sees (v)'s aggregate variance
    deficit −ρ near (N−1)·ρ*_A ≈ 1.3×10⁻²) with one rung above it.
    **Measured (2026-07-18 production run, B = 10,000 —
    `docs/phase6_diagnostics.md`):** the design expectation that (v)'s
    Phase-5 detection sits at the (ii) scale ("same M_b spectrum") was
    **refuted** — the (v) crossing is 3.82×10⁻³, ≈ 13× above ρ*_P5,
    because (ii)'s set-scale detection is carried by the off-diagonal
    mean, which for (v) is (N−1)× weaker and opposite-signed, so (v)
    waits for the MP-noise-gated spectral pair; the deflation's
    **80%-power** crossing ≈ 1.2×10⁻² matched the prediction, but the
    0.10-*visibility* crossing sits at 1.93×10⁻³ — below the detection
    pole, so the clean Outcome-8 window is **absent** at set scale
    under the locked thresholds (the 2026-06-24 amendment's
    pre-committed reported-finding branch). ``dual_c1_grid`` (default
    {ρ_w, 27 ρ_w}) re-measures the poles at c = 1 — continuity with the
    old control's ``_OUTCOME8_C`` and the 2026-07-07 c = 1
    dual-reporting obligation.

    The inner curve's ``rho_star``/``monotonic`` fields keep their
    §6.8.7 Test-A semantics and are incidental here; the Outcome-8
    bounds are this wrapper's ``detection_rho``/``deflation_rho``.
    It never blocks lock-in. A harness none of whose grid points has a
    Phase-5 rate significantly above α demotes Outcome 8 (amendment
    2026-09-25, sixth entry); a live harness's shortfalls set
    ``clean_window_exists`` False and are reported findings per the
    2026-06-24 amendment. (This said "No gate", false since the sixth
    entry; review, chunk 4, linear LA4.)

    References
    ----------
    - ``docs/pre_registration.md`` §6.8 (v) and §7.4 Outcome 8.
    - ``docs/amendments.md`` 2026-06-24 (generator (v); the two-sided
      requirement), 2026-06-25 (all three M_b summaries detect (v)).
    - ``docs/adversarial_review_response.md`` Pass-3 finding 9.
    - ``docs/phase6_diagnostics.md`` 2026-07-12/13 (the generator-(ii)
      routing counterpart this arm contrasts against).
    """
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    if n_eggs < 2 or n_eggs % 2:
        # As in power_sweep.run_outcome8_control: §6.8(v)'s loadings are half +√ρ, half −√ρ, so
        # N is even; at odd N one egg is unloaded and (v)'s identities fail (conformance lens F2).
        raise ValueError(f"n_eggs must be even and >= 2 for generator (v); got {n_eggs}")
    require_monotone_tolerance(monotonic_tolerance, name="monotonic_tolerance")  # L7
    rho_w = rho_window_equivalent(n_eggs, float(T_seconds))
    grid_t = (
        tuple(rho_w * f for f in OUTCOME8_GRID_MULTIPLES)
        if grid is None
        else tuple(float(g) for g in grid)
    )
    dual_t = (
        tuple(rho_w * f for f in OUTCOME8_DUAL_C1_MULTIPLES)
        if dual_c1_grid is None
        else tuple(float(g) for g in dual_c1_grid)
    )
    _require_ascending(grid_t, name="grid")
    _require_ascending(dual_t, name="dual_c1_grid")
    common: dict[str, Any] = {
        "n_replicates": n_replicates,
        "m_events": m_events,
        "n_baseline_per_event": n_baseline_per_event,
        "T_seconds": T_seconds,
        "n_eggs": n_eggs,
        "depth": depth,
        "B": B,
        "alpha": alpha,
        "target_power": target_power,
        "with_phase5": True,
        # The resolved seed, not the raw argument: the echo said None for the default, and the
        # lock-in audit checks it against RNG_SEED (review finding K7). The draws are unchanged,
        # since every consumer resolves None to RNG_SEED.
        "seed": int(RNG_SEED if seed is None else seed),
        "n_workers": n_workers,
        "chunk_size": chunk_size,
        "arm": _ARM_O8_VERDICT,
        "sub_window_tau": sub_window_tau,
        "feature_form": feature_form,
        "injection": OUTCOME8_INJECTION,
        "monotonic_tolerance": monotonic_tolerance,
    }
    curve = run_bracket_curve(c_phi=c_phi, grid=grid_t, **common)
    dual = run_bracket_curve(c_phi=1.0, grid=dual_t, **common) if dual_t else None

    window = derive_outcome8_window(
        grid_t,
        [pt.test_a_power for pt in curve.points],
        [float(pt.phase5_joint_power) for pt in curve.points if pt.phase5_joint_power is not None],
        alpha=alpha,
        target_power=target_power,
        deflation_visibility=deflation_visibility,
        monotonic_tolerance=monotonic_tolerance,
        n_replicates=n_replicates,
    )
    routing: tuple[int, int, int, int] | None = None
    for pt in curve.points:
        if abs(pt.rho - rho_w) <= 1e-12 * rho_w and pt.n_both_reject is not None:
            assert (
                pt.n_test_a_only is not None
                and pt.n_phase5_only is not None
                and pt.n_neither is not None
            )
            routing = (pt.n_both_reject, pt.n_test_a_only, pt.n_phase5_only, pt.n_neither)

    return Outcome8VerdictResult(
        curve=curve,
        dual_c1=dual,
        harness_informative=window.harness_informative,
        phase5_monotonic=window.phase5_monotonic,
        detection_rho=window.detection_rho,
        detection_at_grid_floor=window.detection_at_grid_floor,
        deflation_rho=window.deflation_rho,
        deflation_at_grid_floor=window.deflation_at_grid_floor,
        clean_window_exists=window.clean_window_exists,
        routing_at_rho_w=routing,
        deflation_visibility=deflation_visibility,
        config_echo={
            "c_phi": c_phi,
            "grid": list(grid_t),
            "dual_c1_grid": list(dual_t),
            "rho_w": rho_w,
            **{k: v for k, v in common.items() if k not in ("with_phase5", "arm")},
            **feature_form_echo(feature_form, tau=sub_window_tau),
        },
    )


@dataclass(frozen=True)
class GeneratorBatteryFlags:
    """§6.8 item 3's reading of one (i), (iii) or (iv) curve, as :func:`derive_generator_battery` makes it."""

    #: The run measured something. For (iii): Test A reaches the target power somewhere on the grid,
    #: the verdict the separation is read against, so that "Phase 5 null while Test A sees it" is
    #: not vacuous. For (iv): some point of the two curves together is significantly above α,
    #: Bonferroni over all their points (:func:`power_sweep._harness_informative`; C2). Both readings are the owner's decision on review
    #: finding K3 (amendment 2026-09-28); "the highest power exceeds α" read a harness at its
    #: exact null rate as live with probability 0.9989 at the registered floor. For (i), (iv)'s
    #: reading, the other generator §10 reports and demotes nothing on: an open fork (design notes
    #: 2026-12-05, third entry), since no binding text says when (i)'s harness is live.
    harness_informative: bool
    test_a_monotonic: bool
    phase5_monotonic: bool
    phase5_max_power: float
    #: (iii) only: Phase-5 joint power at most the separation bar at every grid point. ``None``
    #: for (i) and (iv).
    separation_passed: bool | None
    #: Some point's Phase-5 joint rate is significantly above α. For (iv) it is a reported finding:
    #: §6.7 says purely nonlinear coupling is null in M_b by construction (review, chunk 4, K1).
    phase5_detects: bool
    #: (iii) only: Phase 5 reaches the target power on generator (ii) at ρ_w in the same run, so its
    #: null on (iii) is a reading of a live test. A dead Phase 5 has power 0 everywhere and passed
    #: the separation bar, reading healthier than a working one (the owner's decision on review
    #: finding I4, amendment 2026-09-28, fourth entry). ``None`` for (i) and (iv).
    phase5_live: bool | None
    #: (iv) only: some point's D⁽²⁾ rate is significantly above α, by the harness's own reading.
    #: §6.7 calibrates D⁽²⁾ on (iv), and the gate reports it on every (iv) verdict (the owner's
    #: decision on review finding S4, amendment 2026-09-28, sixth entry). ``None`` for (i) and
    #: (iii), or when D⁽²⁾ is not recorded at every point.
    d2_detects: bool | None


def derive_generator_battery(
    generator: str,
    test_a_powers: Sequence[float],
    phase5_powers: Sequence[float],
    *,
    alpha: float,
    monotonic_tolerance: float,
    n_replicates: int | None,
    phase5_null_bar: float = GENERATOR_III_PHASE5_NULL_BAR,
    target_power: float = DEFAULT_TARGET_POWER,
    phase5_positive_power: float | None = None,
    phase5_d2_powers: Sequence[float] | None = None,
) -> GeneratorBatteryFlags:
    """Read §6.8 item 3's requirements off a (i), (iii) or (iv) curve: the one rule, producer and gate.

    Both curves must be monotone by the registered §6.8.3 rule, Test A's and Phase 5's (the
    owner's decision, 2026-09-27, for (iii) and (iv); for (i) the same reading, built 2026-12-05
    and not yet decided). For (iii), Phase 5's joint power must also stay at or below
    ``phase5_null_bar`` at every grid point, and Test A must reach ``target_power`` somewhere, or
    the run is read as missing (amendment 2026-09-28). For (iii), Phase 5 is live only if
    ``phase5_positive_power`` — its power on generator (ii) at ρ_w in the same run — reaches
    ``target_power``; ``None`` (not measured) reads as not live (amendment 2026-09-28, fourth
    entry). For (iv), ``phase5_d2_powers`` gives D⁽²⁾'s power at each point, read for
    significance as the harness is. (i) is read as (iv) is, without D⁽²⁾. The lock-in gate re-derives these from the recorded curves, as
    it does §6.8(v)'s window, rather than reading the stored flags.

    Raises
    ------
    ValueError
        On an unknown generator, power lists that are empty or of different lengths, or a power
        outside [0, 1]. The gate reads a refusal as a curve it cannot read.
    """
    if generator not in GENERATOR_INJECTION:
        raise ValueError(f"generator must be 'i', 'iii' or 'iv'; got {generator!r}")
    if not test_a_powers or len(test_a_powers) != len(phase5_powers):
        raise ValueError(
            f"need equal, non-empty power lists; got {len(test_a_powers)} and {len(phase5_powers)}"
        )
    positive = [] if phase5_positive_power is None else [phase5_positive_power]
    for powers in (test_a_powers, phase5_powers, positive, phase5_d2_powers or []):
        if not all(0.0 <= power <= 1.0 for power in powers):
            raise ValueError(f"a power must lie in [0, 1]; got {list(powers)}")
    phase5_max = float(max(phase5_powers))
    phase5_detects = _harness_informative(phase5_powers, alpha, n_replicates)
    if generator == "iii":
        informative = max(test_a_powers) >= target_power
    else:
        # One test over both curves' points: Bonferroni over all of them, so a harness at its
        # null rate reads live at most 5% of the time, as registered. Either curve alone at
        # 0.05 / its points read a dead (iv) harness live 7.9-8.6% of the time (the owner's
        # decision on review finding C2, amendment 2026-09-28, second entry). (i) reads the same
        # test: an open fork, built at (iv)'s reading (design notes 2026-12-05, third entry).
        informative = _harness_informative([*test_a_powers, *phase5_powers], alpha, n_replicates)
    return GeneratorBatteryFlags(
        harness_informative=informative,
        test_a_monotonic=monotone_within(
            test_a_powers, tolerance=monotonic_tolerance, n=n_replicates
        ),
        phase5_monotonic=monotone_within(
            phase5_powers, tolerance=monotonic_tolerance, n=n_replicates
        ),
        phase5_max_power=phase5_max,
        separation_passed=phase5_max <= phase5_null_bar if generator == "iii" else None,
        phase5_detects=phase5_detects,
        phase5_live=(
            phase5_positive_power is not None and phase5_positive_power >= target_power
            if generator == "iii"
            else None
        ),
        d2_detects=(
            _harness_informative(phase5_d2_powers, alpha, n_replicates)
            if generator == "iv" and phase5_d2_powers is not None
            else None
        ),
    )


@dataclass(frozen=True)
class GeneratorBatteryResult:
    """§6.8 item 3's generator (i), (iii) or (iv) through the set-level battery.

    ``curve`` holds, per grid point, Test A's and Phase 5's power and the (both, A-only, P5-only,
    neither) routing counts on the same draws. For (iii) the routing is §6.8(v)(c)'s (iii) → 6
    evidence: Test A sees non-relational variance and Phase 5 does not. The flags are
    :func:`derive_generator_battery`'s; the lock-in gate re-derives them from ``curve`` and, for
    (iii), from ``phase5_positive_control``.
    """

    generator: str
    curve: BracketCurveResult
    harness_informative: bool
    test_a_monotonic: bool
    phase5_monotonic: bool
    phase5_max_power: float
    separation_passed: bool | None
    phase5_null_bar: float | None
    #: Some point's Phase-5 joint rate is significantly above α; for (iv), a reported finding.
    phase5_detects: bool
    #: (iii) only: generator (ii) at ρ_w, one point, in the same run and at the same count, whose
    #: Phase-5 power shows the test live (review, chunk 4, I4). ``None`` for (i) and (iv).
    phase5_positive_control: BracketCurveResult | None
    phase5_live: bool | None
    #: (iv) only: D⁽²⁾ significantly above α at some point (S4). ``None`` for (i) and (iii).
    d2_detects: bool | None
    config_echo: Mapping[str, Any]


def run_generator_battery(
    *,
    generator: Literal["i", "iii", "iv"],
    c_phi: float,
    grid: Sequence[float] | None = None,
    n_replicates: int | None = None,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    target_power: float = DEFAULT_TARGET_POWER,
    phase5_null_bar: float = GENERATOR_III_PHASE5_NULL_BAR,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
    monotonic_tolerance: float = MONOTONE_TOLERANCE,
) -> GeneratorBatteryResult:
    """Push §6.8 item 3's generator (i), (iii) or (iv) through the full set-level battery.

    The owed K4 build (design notes 2026-09-24): "verdict-level power through the full Phase 3–5
    battery at the §6.8.7 set geometry", the instrument and geometry of the §6.8(v) set-scale
    control, :func:`run_outcome8_verdict_discrimination`. Each grid point runs M event windows
    from the generator against M·10 binomial-null baselines, and Test A and the Phase-5 M_b joint
    on the same draws, at the §9.1-selected ``c_phi``.

    The grids are registered (amendment 2026-09-27, third entry). (iii) uses the per-egg variance
    scale matching the §6.8.7 bracket's network variance, :func:`generator_iii_grid`. (iv) uses
    the log-volatility SD on :data:`GENERATOR_IV_GRID`. (i)'s grid is not registered: it is built
    at :func:`generator_i_grid`, the per-egg mean shift matching each bracket point's event Z, and
    is the owner's to decide (design notes 2026-12-05, third entry). The defaults are the registered
    geometry, including the §5.1 sub-path construction at τ_s* = 3 s, and each generator's
    replicate floor.

    (iii) also runs one generator-(ii) point at ρ_w, at the same count, on its own seed arm: the
    Phase-5 positive control that shows the test live, without which a Phase 5 that never rejects
    passes (iii)'s separation bar (amendment 2026-09-28, fourth entry). It costs one point beside
    (iii)'s eleven.

    Parameters
    ----------
    generator
        ``"i"`` (network mean shift), ``"iii"`` (variance inflation) or ``"iv"`` (shared
        volatility).
    c_phi
        The §9.1-selected c; required, as for the §6.8(v) control.
    grid
        The magnitudes, strictly ascending and positive. A magnitude of 0 would draw the binomial
        null (:func:`power_sweep._generate_window_trial_sums`), so it is refused.
    n_replicates
        Replicates per grid point. Default: the generator's floor, 900 for (iii) and 800 for (i)
        and (iv).
    phase5_null_bar
        (iii)'s separation bar. (i)'s and (iv)'s verdicts do not read it, but it is validated for
        every generator; it is recorded as ``None`` for them and audited at lock-in. This said
        "ignored for (iv)" (review, chunk 4, linear LA7).

    Raises
    ------
    ValueError
        On an unknown generator, a grid that is not strictly ascending or holds a magnitude ≤ 0,
        ``n_replicates < 1``, ``n_eggs < 2``, a bar outside (0, 1), or an invalid monotone tolerance.

    References
    ----------
    - ``docs/pre_registration.md`` §6.8 item 3; ``docs/preregistration_design_notes.md``
      2026-09-24 (the K4 reading) and 2026-12-05, third entry (generator (i)); ``docs/amendments.md``
      2026-09-27 (third entry).
    """
    if generator not in GENERATOR_INJECTION:
        raise ValueError(f"generator must be 'i', 'iii' or 'iv'; got {generator!r}")
    if n_eggs < 2:
        raise ValueError(f"n_eggs must be >= 2; got {n_eggs}")
    if not 0.0 < phase5_null_bar < 1.0:
        raise ValueError(f"phase5_null_bar must lie in (0, 1); got {phase5_null_bar}")
    require_monotone_tolerance(monotonic_tolerance, name="monotonic_tolerance")
    floor = {
        "i": GENERATOR_I_REPLICATE_FLOOR,
        "iii": GENERATOR_III_REPLICATE_FLOOR,
        "iv": GENERATOR_IV_REPLICATE_FLOOR,
    }[generator]
    n_rep = floor if n_replicates is None else n_replicates
    if n_rep < 1:
        raise ValueError(f"n_replicates must be >= 1; got {n_rep}")
    if grid is not None:
        grid_t = tuple(float(g) for g in grid)
    elif generator == "i":
        grid_t = generator_i_grid(n_eggs=n_eggs, T_seconds=T_seconds)
    elif generator == "iii":
        grid_t = generator_iii_grid(n_eggs=n_eggs, T_seconds=T_seconds)
    else:
        grid_t = GENERATOR_IV_GRID
    _require_ascending(grid_t, name="grid")
    if not grid_t or not all(g > 0.0 and math.isfinite(g) for g in grid_t):
        raise ValueError(f"grid magnitudes must be finite and > 0; got {list(grid_t)}")
    master_seed = int(RNG_SEED if seed is None else seed)
    curve = run_bracket_curve(
        c_phi=c_phi,
        grid=grid_t,
        n_replicates=n_rep,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        B=B,
        alpha=alpha,
        target_power=target_power,
        with_phase5=True,
        monotonic_tolerance=monotonic_tolerance,
        seed=master_seed,
        n_workers=n_workers,
        chunk_size=chunk_size,
        arm={"i": _ARM_GEN_I, "iii": _ARM_GEN_III, "iv": _ARM_GEN_IV}[generator],
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
        injection=GENERATOR_INJECTION[generator],
        # §6.7's D⁽²⁾ beside M_b on (iv)'s draws, so that its reading is measured, not assumed (the
        # owner's decision on review finding K1, 2026-09-28; settled on the registered run,
        # amendment 2026-11-28, fifth entry).
        with_d2=generator == "iv",
    )
    # (iii)'s separation reads a Phase-5 null, so the same run shows Phase 5 live on generator (ii)
    # at ρ_w, the event-set Phase-5 arm's point (the owner's decision on review finding I4).
    positive: BracketCurveResult | None = None
    positive_rho: float | None = None
    if generator == "iii":
        positive_rho = rho_window_equivalent(n_eggs, float(T_seconds))
        positive = run_bracket_curve(
            c_phi=c_phi,
            grid=[positive_rho],
            n_replicates=n_rep,
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            B=B,
            alpha=alpha,
            target_power=target_power,
            with_phase5=True,
            monotonic_tolerance=monotonic_tolerance,
            seed=master_seed,
            n_workers=n_workers,
            chunk_size=chunk_size,
            arm=_ARM_GEN_III_POSITIVE,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
            injection=EVENT_SET_INJECTION,
        )
    positive_power = positive.points[0].phase5_joint_power if positive is not None else None
    d2_raw = [pt.phase5_d2_power for pt in curve.points]
    d2_powers = (
        [float(p) for p in d2_raw if p is not None] if all(p is not None for p in d2_raw) else None
    )
    flags = derive_generator_battery(
        generator,
        [pt.test_a_power for pt in curve.points],
        [float(pt.phase5_joint_power) for pt in curve.points if pt.phase5_joint_power is not None],
        alpha=alpha,
        monotonic_tolerance=monotonic_tolerance,
        n_replicates=n_rep,
        phase5_null_bar=phase5_null_bar,
        target_power=target_power,
        phase5_positive_power=positive_power,
        phase5_d2_powers=d2_powers,
    )
    bar = phase5_null_bar if generator == "iii" else None
    return GeneratorBatteryResult(
        generator=generator,
        curve=curve,
        harness_informative=flags.harness_informative,
        test_a_monotonic=flags.test_a_monotonic,
        phase5_monotonic=flags.phase5_monotonic,
        phase5_max_power=flags.phase5_max_power,
        separation_passed=flags.separation_passed,
        phase5_null_bar=bar,
        phase5_detects=flags.phase5_detects,
        phase5_positive_control=positive,
        phase5_live=flags.phase5_live,
        d2_detects=flags.d2_detects,
        config_echo={
            "generator": generator,
            "injection": GENERATOR_INJECTION[generator],
            "c_phi": c_phi,
            "grid": list(grid_t),
            "phase5_null_bar": bar,
            "phase5_positive_rho": positive_rho,
            "n_replicates": n_rep,
            "m_events": m_events,
            "n_baseline_per_event": n_baseline_per_event,
            "T_seconds": T_seconds,
            "n_eggs": n_eggs,
            "depth": depth,
            "B": B,
            "alpha": alpha,
            "target_power": target_power,
            "seed": master_seed,
            "n_workers": n_workers,
            "chunk_size": chunk_size,
            "sub_window_tau": sub_window_tau,
            **feature_form_echo(feature_form, tau=sub_window_tau),
            "monotonic_tolerance": monotonic_tolerance,
            "with_d2": generator == "iv",
        },
    )


def write_generator_battery_verdict(
    result: GeneratorBatteryResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a :class:`GeneratorBatteryResult` under its generator's control identifier.

    Raises
    ------
    ValueError
        If ``result.generator`` is not ``"i"``, ``"iii"`` or ``"iv"``.
    """
    ids = {
        "i": GENERATOR_I_CONTROL_ID,
        "iii": GENERATOR_III_CONTROL_ID,
        "iv": GENERATOR_IV_CONTROL_ID,
    }
    if result.generator not in ids:
        raise ValueError(f"generator must be 'i', 'iii' or 'iv'; got {result.generator!r}")
    return write_verdict(
        result,
        path,
        control_id=ids[result.generator],
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


def validate_c_grid(c_grid: Sequence[float]) -> tuple[float, ...]:
    """Return ``c_grid`` as floats, or raise if the §9.1 selection could not run on it.

    Non-empty, every value positive and finite, none repeated. c = 0 scores p = 1 on every draw
    (invariants lens I4, 2026-09-24) and +inf is not finite (reuse lens cut list, 2026-09-25). A
    repeated c ran both selection arms in full and then failed inside the tie-break; the staged
    driver checked none of this until pass 1 had run and been written (review, chunk 4, linear,
    carried). Whether the grid is the registered one is the lock-in gate's audit.

    Raises
    ------
    ValueError
        If the grid is empty, or holds a value that is not positive and finite, or a repeat.
    """
    c_tuple = tuple(float(c) for c in c_grid)
    if not c_tuple or any(not (c > 0.0 and math.isfinite(c)) for c in c_tuple):
        raise ValueError(f"c_grid must be non-empty positive finite values; got {list(c_tuple)}")
    if len(set(c_tuple)) != len(c_tuple):
        raise ValueError(f"c_grid must not repeat a value; got {list(c_tuple)}")
    return c_tuple


def run_c_selection(
    *,
    rho_selection: float,
    c_grid: Sequence[float] = DEFAULT_C_GRID,
    n_replicates: int = SELECTION_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    alpha_type_i: float = DEFAULT_ALPHA_TYPE_I,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> SelectionResult:
    """§9.1 pass-2: constrained argmax over c at the selection point.

    One permutation pass per replicate serves **every** c (the level
    decomposition makes the c-scaled statistic a weighted sum), so the
    per-c powers are computed on identical draws — a paired comparison,
    which is what the 2-SE tie rule wants. The Type-I constraint per c
    is evaluated on the §9.1-specified null source: the seeded
    synthetic null at the same M-event/window geometry, ρ = 0.

    Raises
    ------
    ValueError
        If ``n_replicates < 1`` (it surfaced as a ``ZeroDivisionError``; review, chunk 4, I8), or
        ``c_grid`` fails :func:`validate_c_grid`.
    """
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    master_seed = int(RNG_SEED if seed is None else seed)
    c_tuple = validate_c_grid(c_grid)

    power_specs = _curve_specs(
        master_seed=master_seed,
        arm=_ARM_SELECTION,
        grid=[rho_selection],
        c_phi=1.0,
        n_replicates=n_replicates,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        B=B,
        chunk_size=chunk_size,
        with_phase5=False,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
    )
    null_specs = _curve_specs(
        master_seed=master_seed,
        arm=_ARM_TYPE_I,
        grid=[0.0],
        c_phi=1.0,
        n_replicates=n_replicates,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        B=B,
        chunk_size=chunk_size,
        with_phase5=False,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
    )

    # The per-c p-values are recoverable from the level decomposition,
    # so each replicate is simulated once and scored at every c.
    def _per_c_rejections(specs: Sequence[_ReplicateSpec]) -> dict[float, tuple[bool, ...]]:
        flags: dict[float, list[bool]] = {c: [] for c in c_tuple}
        for out in _run_replicates_level(specs, n_workers):
            for c in c_tuple:
                flags[c].append(bool(out.p_value_at_c(c) < alpha))
        return {c: tuple(v) for c, v in flags.items()}

    power_rejections = _per_c_rejections(power_specs)
    power_by_c = {c: sum(power_rejections[c]) / len(power_specs) for c in c_tuple}
    type_i_rejections = _per_c_rejections(null_specs)
    type_i_by_c = {c: sum(type_i_rejections[c]) / len(null_specs) for c in c_tuple}

    selected_c, failure_reason, tie_set = _select_c_with_tie_break(
        c_grid=c_tuple,
        type_i_by_c=type_i_by_c,
        power_at_selection_delta=power_by_c,
        n_simulations_per_cell=n_replicates,
        alpha_type_i=alpha_type_i,
        rejections_by_c=power_rejections,
    )
    return SelectionResult(
        rho_selection=float(rho_selection),
        c_grid=c_tuple,
        power_by_c=power_by_c,
        type_i_by_c=type_i_by_c,
        selected_c=selected_c,
        tie_set=tie_set,
        selection_failed=selected_c is None,
        selection_failure_reason=failure_reason,
        n_replicates=n_replicates,
        B=B,
        power_se_by_c={c: math.sqrt(p * (1.0 - p) / n_replicates) for c, p in power_by_c.items()},
        power_rejections_by_c=power_rejections,
        config_echo=_stage_echo(
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed=seed,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
            n_replicates=n_replicates,
            alpha=alpha,
            alpha_type_i=alpha_type_i,
        ),
    )


def _run_replicate_level(spec: _ReplicateSpec) -> LevelPermResult:
    """One replicate returning the raw level-permutation result."""
    rep_seq = _replicate_seed_seq(spec)
    ev_seq, bl_seq, ta_seq, _ = rep_seq.spawn(4)
    X, _, _ = _simulate_group(
        rho=spec.rho,
        n_windows=spec.m_events,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=ev_seq,
        chunk_size=spec.chunk_size,
        with_triples=False,
        sub_window_tau=spec.sub_window_tau,
        feature_form=spec.feature_form,
    )
    Y, _, _ = _simulate_group(
        rho=0.0,
        n_windows=spec.m_events * spec.n_baseline_per_event,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=bl_seq,
        chunk_size=spec.chunk_size,
        with_triples=False,
        sub_window_tau=spec.sub_window_tau,
        feature_form=spec.feature_form,
    )
    offsets = _level_offsets(_N_CHANNELS, spec.depth)
    ta_seed = int(ta_seq.generate_state(1, dtype=np.uint32)[0])
    return fast_linear_level_permutation_test(X, Y, offsets=offsets, B=spec.B, seed=ta_seed)


def _run_replicates_level(
    specs: Sequence[_ReplicateSpec],
    n_workers: int,
) -> list[LevelPermResult]:
    if n_workers <= 1:
        return [_run_replicate_level(s) for s in specs]
    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        return list(pool.map(_run_replicate_level, specs))


def run_threshold_batch(
    *,
    rho: float,
    c_phi: float,
    n_replicates: int = THRESHOLD_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    arm: int = _ARM_THRESHOLD,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> ThresholdBatchResult:
    """§9.2 threshold batch: median set-level MMD² at (ρ, c) + level shares.

    The §7.6 level-share distributions are reported at ``c_phi``, unscaled (c = 1), per the
    2026-07-07 reporting obligation, and at c = 0.5, where §7.6 is read and its lock check runs
    (amendment 2026-10-06); all three derive from the same per-level MMD²s (level n scales by c²ⁿ),
    which are kept per replicate.

    Raises
    ------
    ValueError
        If ``n_replicates < 1``. It surfaced as numpy's ``AxisError``, after every earlier stage
        of an orchestrated run had spent its compute (review, chunk 4, I8).
    """
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    master_seed = int(RNG_SEED if seed is None else seed)
    specs = _curve_specs(
        master_seed=master_seed,
        arm=arm,
        grid=[rho],
        c_phi=1.0,
        n_replicates=n_replicates,
        m_events=m_events,
        n_baseline_per_event=n_baseline_per_event,
        T_seconds=T_seconds,
        n_eggs=n_eggs,
        depth=depth,
        B=B,
        chunk_size=chunk_size,
        with_phase5=False,
        sub_window_tau=sub_window_tau,
        feature_form=feature_form,
    )
    level_results = _run_replicates_level(specs, n_workers)

    w_scaled = _c_weights(c_phi, depth)
    w_unscaled = _c_weights(1.0, depth)
    mmds = np.asarray([r.statistic_at_c(c_phi) for r in level_results], dtype=np.float64)
    rejections = sum(1 for r in level_results if r.p_value_at_c(c_phi) < alpha)
    scaled_rows = np.asarray([r.level_observed * w_scaled for r in level_results], dtype=np.float64)
    _scaled_shares = _median_shares(scaled_rows)
    unscaled_rows = np.asarray(
        [r.level_observed * w_unscaled for r in level_results], dtype=np.float64
    )
    _unscaled_shares = _median_shares(unscaled_rows)
    c05_rows = np.asarray(
        [r.level_observed * _c_weights(LEVEL_LOCUS_C, depth) for r in level_results],
        dtype=np.float64,
    )
    _c05_shares = _median_shares(c05_rows)
    q25, q75 = (float(v) for v in np.percentile(mmds, [25.0, 75.0]))
    return ThresholdBatchResult(
        rho=float(rho),
        c_phi=float(c_phi),
        n_replicates=n_replicates,
        rejection_rate=rejections / n_replicates,
        rejection_rate_ci=wilson_ci(rejections, n_replicates),
        median_mmd=float(np.median(mmds)),
        mmd_iqr=(q25, q75),
        median_level_shares_scaled=_scaled_shares[0],
        median_level_shares_unscaled=_unscaled_shares[0],
        n_degenerate_shares=_scaled_shares[1],
        B=B,
        level_mmds_per_replicate=tuple(
            tuple(float(v) for v in r.level_observed) for r in level_results
        ),
        n_degenerate_shares_unscaled=_unscaled_shares[1],
        median_level_shares_c05=_c05_shares[0],
        n_degenerate_shares_c05=_c05_shares[1],
        config_echo=_stage_echo(
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed=seed,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
            n_replicates=n_replicates,
            alpha=alpha,
        ),
    )


def run_test_c_auc_floor(
    *,
    rho: float,
    c_phi: float,
    n_replicates: int = TESTC_FLOOR_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    n_outer_folds: int = N_OUTER_FOLDS,
    n_inner_folds: int = N_INNER_FOLDS,
    seed: int | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> TestCFloorResult:
    """§7.2 Test-C AUC floor: median nested-CV AUC at the §9.2 injection.

    Runs :func:`gcpsig.supervised.test_c.run_test_c_on_features` on
    freshly simulated main-set replicates at ``rho``, using the same
    §5.1 feature construction as every other arm (``sub_window_tau``;
    amendment 2026-07-11). Serial (Test C's sklearn internals are
    memory-heavy at the production geometry); the small default
    replicate count is a disclosed compromise, reported with the full
    per-replicate AUC tuple so the spread is auditable. The default is the registered count
    floor, :data:`TESTC_FLOOR_REPLICATE_FLOOR`.

    Raises
    ------
    ValueError
        If ``n_replicates < 1``. It returned an empty AUC tuple with a NaN median, which a driver
        then wrote into the verdict (review, chunk 4, I8).
    """
    if n_replicates < 1:
        raise ValueError(f"n_replicates must be ≥ 1; got {n_replicates}")
    master_seed = int(RNG_SEED if seed is None else seed)
    aucs: list[float] = []
    for rep in range(n_replicates):
        spec = _ReplicateSpec(
            master_seed=master_seed,
            arm=_ARM_TESTC_FLOOR,
            rho=float(rho),
            c_phi=float(c_phi),
            replicate=rep,
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            B=1,
            chunk_size=chunk_size,
            with_phase5=False,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
        )
        rep_seq = _replicate_seed_seq(spec)
        ev_seq, bl_seq, tc_seq, _ = rep_seq.spawn(4)
        X_raw, _, _ = _simulate_group(
            rho=float(rho),
            n_windows=m_events,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed_seq=ev_seq,
            chunk_size=chunk_size,
            with_triples=False,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
        )
        Y_raw, _, _ = _simulate_group(
            rho=0.0,
            n_windows=m_events * n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed_seq=bl_seq,
            chunk_size=chunk_size,
            with_triples=False,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
        )
        tc_seed = int(tc_seq.generate_state(1, dtype=np.uint32)[0])
        # No c_phi: Test C uses the raw §5.1 feature vectors (amendment 2026-08-21) — φ-scaling
        # was provably inert here, absorbed by the per-fold StandardScaler. The AUC reads no c,
        # but the draws above do, through the replicate seed, so the floor is a Monte Carlo draw
        # at the selected c, recorded in ``c_phi`` and checked at lock-in. This said the floor was
        # c-independent and "no longer reported at c = 0.5", and the gate dropped its c check on
        # that premise (the owner's decision on review finding LA1, chunk 4; amendment 2026-09-30,
        # second entry).
        result = run_test_c_on_features(
            X_raw,
            Y_raw,
            depth=depth,
            seed=tc_seed,
            n_channels=_N_CHANNELS,
            n_outer_folds=n_outer_folds,
            n_inner_folds=n_inner_folds,
        )
        aucs.append(float(result.full_signature_auc))
    return TestCFloorResult(
        rho=float(rho),
        c_phi=float(c_phi),
        n_replicates=n_replicates,
        aucs=tuple(aucs),
        median_auc=float(np.median(aucs)),
        config_echo=_stage_echo(
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed=seed,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
            n_replicates=n_replicates,
            n_outer_folds=n_outer_folds,
            n_inner_folds=n_inner_folds,
        ),
    )


def run_event_set_calibration(
    *,
    grid: Sequence[float] | None = None,
    c_grid: Sequence[float] = DEFAULT_C_GRID,
    n_replicates_curve: int = CURVE_REPLICATE_FLOOR,
    n_replicates_selection: int = SELECTION_REPLICATE_FLOOR,
    n_replicates_threshold: int = THRESHOLD_REPLICATE_FLOOR,
    n_replicates_phase5_floor: int = PHASE5_FLOOR_REPLICATE_FLOOR,
    n_replicates_testc: int = TESTC_FLOOR_REPLICATE_FLOOR,
    m_events: int = DEFAULT_M_EVENTS,
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT,
    T_seconds: int = DEFAULT_T_SECONDS,
    n_eggs: int = DEFAULT_N_CAL,
    depth: int = DEFAULT_DEPTH,
    B: int = B_PREREG,
    alpha: float = DEFAULT_ALPHA_REJECTION,
    alpha_type_i: float = DEFAULT_ALPHA_TYPE_I,
    target_power: float = DEFAULT_TARGET_POWER,
    with_phase5: bool = True,
    seed: int | None = None,
    n_workers: int = 1,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sub_window_tau: int | None = SUBPATH_TAU_HEADLINE,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> EventSetCalibrationResult:
    r"""Run the §9.1 two-pass event-set calibration (§6.8.7/§9.1/§9.2).

    Pass 1: the bracket power curve at c = 1 (with the Phase-5 arm →
    the routing table) and its 80%-power crossing ρ\*₍c₌₁₎. Pass 2:
    the §9.1 selection at ρ\*₍c₌₁₎ (Type-I on the ρ = 0 null at the
    same geometry). Then the curve is re-measured at the selected c
    (reused when the selected c is 1.0 — the pass-1 curve *is* that
    curve), the final ρ\* extracted, and the §9.2 threshold batch run
    at (ρ\*, selected c). The §6.8.3 gate — set-level power ≥ 0.80 at
    ρ_w — is evaluated on the final curve. The §6.7 Phase-5 floor (at the final curve's ρ\*_P5)
    and the §7.2 Test-C floor (at its ρ\*) are measured in the same process, as the staged driver
    measures them, so one run at one commit is a verdict the lock-in gate can accept; it measured
    neither, and a verdict written from it was refused at every argument (review, chunk 4, K2).
    ``n_replicates_testc=0`` skips the Test-C floor, for geometries under the five events per class
    its cross-validation needs; the lock-in gate then refuses the verdict as missing that floor.

    A failed calibration returns its failure record rather than raising: pass 1 alone when it never
    reaches the target (no ρ*, so no selection), or pass 1 and the failed selection. Nothing
    downstream of a selected c is measured, and the lock-in gate blocks on the recorded reason
    (review, chunk 4, S5).

    Raises
    ------
    ValueError
        If ``n_replicates_testc`` is negative, or any other count is below 1, or ``c_grid`` fails
        :func:`validate_c_grid`. Checked before any stage runs: a threshold count of 0 raised numpy's
        ``AxisError`` only after pass 1, the selection and the final curve had spent their compute
        (review, chunk 4, I8), and the grid was checked only after pass 1.
    """
    validate_c_grid(c_grid)
    if n_replicates_testc < 0:
        raise ValueError(f"n_replicates_testc must be >= 0; got {n_replicates_testc}")
    for name, count in (
        ("n_replicates_curve", n_replicates_curve),
        ("n_replicates_selection", n_replicates_selection),
        ("n_replicates_threshold", n_replicates_threshold),
        ("n_replicates_phase5_floor", n_replicates_phase5_floor),
    ):
        if count < 1:
            raise ValueError(f"{name} must be >= 1; got {count}")
    grid_t = (
        bracket_grid(n_eggs=n_eggs, T_w_seconds=float(T_seconds))
        if grid is None
        else tuple(float(g) for g in grid)
    )
    common: dict[str, Any] = {
        "m_events": m_events,
        "n_baseline_per_event": n_baseline_per_event,
        "T_seconds": T_seconds,
        "n_eggs": n_eggs,
        "depth": depth,
        "B": B,
        # The resolved seed, not the raw argument: the echo said None for the default, and the
        # lock-in audit checks it against RNG_SEED (review finding K7). The draws are unchanged,
        # since every consumer resolves None to RNG_SEED.
        "seed": int(RNG_SEED if seed is None else seed),
        "n_workers": n_workers,
        "chunk_size": chunk_size,
        "sub_window_tau": sub_window_tau,
        # The form asked for; each stage echoes the form it computed in and the map's digest.
        "feature_form": feature_form,
    }
    pass1 = run_bracket_curve(
        c_phi=1.0,
        grid=grid_t,
        n_replicates=n_replicates_curve,
        alpha=alpha,
        target_power=target_power,
        with_phase5=with_phase5,
        **common,
    )
    config_echo = {
        **common,
        **feature_form_echo(feature_form, tau=sub_window_tau),
        "grid": list(grid_t),
        "c_grid": list(c_grid),
    }
    failed: dict[str, Any] = {
        "final_curve": None,
        "threshold": None,
        "phase5_floor": None,
        "testc_floor": None,
        "config_echo": config_echo,
        "target_power": target_power,
    }
    if pass1.rho_star is None:
        # The selection point is undefined (§9.2 deliverable (b) fails — report, do not
        # extrapolate): the record is pass 1 alone (S5).
        return assemble_event_set_result(pass1=pass1, selection=None, **failed)
    selection = run_c_selection(
        rho_selection=pass1.rho_star,
        c_grid=c_grid,
        n_replicates=n_replicates_selection,
        alpha=alpha,
        alpha_type_i=alpha_type_i,
        **common,
    )
    if selection.selected_c is None:
        return assemble_event_set_result(pass1=pass1, selection=selection, **failed)
    if abs(selection.selected_c - 1.0) <= 1e-12:
        final_curve = pass1
    else:
        final_curve = run_bracket_curve(
            c_phi=selection.selected_c,
            grid=grid_t,
            n_replicates=n_replicates_curve,
            alpha=alpha,
            target_power=target_power,
            with_phase5=with_phase5,
            **common,
        )
    rho_star_final = final_curve.rho_star
    threshold: ThresholdBatchResult | None = None
    if rho_star_final is not None:
        threshold = run_threshold_batch(
            rho=rho_star_final,
            c_phi=selection.selected_c,
            n_replicates=n_replicates_threshold,
            alpha=alpha,
            **common,
        )
    phase5_floor: BracketCurveResult | None = None
    if with_phase5 and final_curve.phase5_rho_star is not None:
        phase5_floor = run_bracket_curve(
            c_phi=PHASE5_FLOOR_C_PHI,
            grid=[final_curve.phase5_rho_star],
            n_replicates=n_replicates_phase5_floor,
            alpha=alpha,
            target_power=target_power,
            with_phase5=True,
            arm=_ARM_PHASE5_FLOOR,
            **common,
        )
    testc_floor: TestCFloorResult | None = None
    if rho_star_final is not None and n_replicates_testc > 0:
        testc_floor = run_test_c_auc_floor(
            rho=rho_star_final,
            c_phi=selection.selected_c,
            n_replicates=n_replicates_testc,
            m_events=m_events,
            n_baseline_per_event=n_baseline_per_event,
            T_seconds=T_seconds,
            n_eggs=n_eggs,
            depth=depth,
            seed=seed,
            chunk_size=chunk_size,
            sub_window_tau=sub_window_tau,
            feature_form=feature_form,
        )
    return assemble_event_set_result(
        pass1=pass1,
        selection=selection,
        final_curve=final_curve,
        threshold=threshold,
        phase5_floor=phase5_floor,
        testc_floor=testc_floor,
        config_echo=config_echo,
        target_power=target_power,
    )


def assemble_event_set_result(
    *,
    pass1: BracketCurveResult,
    selection: SelectionResult | None,
    final_curve: BracketCurveResult | None,
    threshold: ThresholdBatchResult | None,
    phase5_floor: BracketCurveResult | None,
    testc_floor: TestCFloorResult | None,
    config_echo: Mapping[str, Any],
    target_power: float = DEFAULT_TARGET_POWER,
) -> EventSetCalibrationResult:
    """Assemble the event-set verdict from its stages: one rule for the orchestrator and the driver.

    The derived fields (the final ρ*, power at ρ_w and ξ₀, and §6.8.3's gate) are computed here
    from the final curve, so the staged driver's verdict and the in-process one are built the
    same way (review, chunk 4, K2). A failure record (S5) has no final curve, and its derived
    fields are ``None``.

    Raises
    ------
    ValueError
        If the stages do not form one run: a final curve without a successful selection, a
        selection without pass 1's ρ*, or a threshold or floor without a final curve.
    """
    if selection is None and pass1.rho_star is not None:
        raise ValueError("pass 1 reached the target, so a record needs its §9.1 selection")
    if selection is not None and pass1.rho_star is None:
        raise ValueError("a §9.1 selection needs pass 1's rho*, and pass 1 has none")
    if final_curve is not None and (selection is None or selection.selected_c is None):
        raise ValueError("a final curve needs a successful §9.1 selection")
    if final_curve is None and (selection is not None and selection.selected_c is not None):
        raise ValueError("a successful §9.1 selection needs its final curve")
    if final_curve is None and any(x is not None for x in (threshold, phase5_floor, testc_floor)):
        raise ValueError("a threshold or floor needs the final curve it is measured on")
    n_eggs = int(config_echo["n_eggs"])
    T_seconds = int(config_echo["T_seconds"])
    rho_w = rho_window_equivalent(n_eggs, float(T_seconds))
    power_at_rho_w = final_curve.power_at(rho_w) if final_curve is not None else None
    power_at_xi0 = final_curve.power_at(GCP_ANCHOR_XI0) if final_curve is not None else None
    gate: bool | None = None
    if final_curve is not None and power_at_rho_w is not None:
        gate = bool(power_at_rho_w >= target_power and final_curve.monotonic)
    return EventSetCalibrationResult(
        pass1_curve=pass1,
        selection=selection,
        final_curve=final_curve,
        rho_star_final=final_curve.rho_star if final_curve is not None else None,
        threshold=threshold,
        power_at_xi0=power_at_xi0,
        power_at_rho_w=power_at_rho_w,
        gate_power_at_rho_w_passed=gate,
        config_echo=dict(config_echo),
        phase5_floor=phase5_floor,
        testc_floor=testc_floor,
    )


# ---------------------------------------------------------------------------
# Verdict writers (review, chunk 4, K2)
# ---------------------------------------------------------------------------


def rebuild_result(cls: type[Any], data: Any) -> Any:
    """Rebuild a result dataclass from its JSON form (``dataclasses.asdict`` through JSON).

    The staged driver checkpoints each stage as JSON; the verdict writer needs the dataclasses
    back to assemble and write the verdict. Nested dataclasses, ``X | None``, tuples and mappings
    are rebuilt from the field annotations; a mapping's keys, which JSON makes strings, are
    converted back to the annotated key type (``power_by_c``'s floats).

    A record's keys must be exactly the class's fields, defaulted fields included. A checkpoint
    written by older code lacked fields added since, and the rebuild filled them with their
    defaults, so the verdict carried values the stamped commit never computed (a zero
    ``n_degenerate_shares_unscaled`` beside per-replicate rows showing one); an unknown key was
    dropped (review, chunk 4, I5).

    Raises
    ------
    ValueError
        If a record lacks a field or carries one the class does not have.
    """
    return _rebuild(cls, data)


def _rebuild(tp: Any, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(tp, type) and dataclasses.is_dataclass(tp):
        hints = typing.get_type_hints(tp)
        names = [f.name for f in dataclasses.fields(tp)]
        if not isinstance(value, Mapping):
            raise ValueError(f"{tp.__name__}: the record is not a mapping: {type(value).__name__}")
        missing = [name for name in names if name not in value]
        unknown = sorted(str(key) for key in value if key not in names)
        if missing or unknown:
            raise ValueError(
                f"{tp.__name__}: the record lacks {missing} and carries unknown {unknown}; it was "
                "written by other code"
            )
        return tp(**{name: _rebuild(hints[name], value[name]) for name in names})
    origin = typing.get_origin(tp)
    args = typing.get_args(tp)
    if origin in (types.UnionType, typing.Union):
        (inner,) = [a for a in args if a is not type(None)]
        return _rebuild(inner, value)
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_rebuild(args[0], v) for v in value)
        return tuple(_rebuild(a, v) for a, v in zip(args, value, strict=True))
    if origin in (Mapping, dict):
        key_type, value_type = args
        return {
            (key_type(k) if key_type in (float, int) else k): _rebuild(value_type, v)
            for k, v in value.items()
        }
    return value


def stages_commit(stages: Mapping[str, Mapping[str, Any]]) -> str:
    """Return the one commit every stage checkpoint was computed at, clean, or refuse.

    A verdict records the commit of the code that ran it, and the gate audits that commit. An
    assembled verdict written at the writer's HEAD would vouch for code that computed nothing:
    the recorded 2026-08-24 run spanned three jobs (review, chunk 4, K2). So each stage records its
    own commit and whether ``src/`` or the driver that ran it was dirty (review, chunk 4, S6; this
    said ``src/`` alone, linear LA6), and the stages must agree.

    Raises
    ------
    ValueError
        If a stage records no commit, the sentinel, a dirty tree, or a commit the others do not.
    """
    commits: dict[str, str] = {}
    for name, stage in stages.items():
        commit = stage.get("git_commit")
        if not isinstance(commit, str) or not commit or commit == GIT_COMMIT_UNAVAILABLE:
            raise ValueError(f"stage {name!r} records no commit ({commit!r})")
        if stage.get("git_dirty") is not False:
            raise ValueError(
                f"stage {name!r} ran from a dirty or unrecorded tree "
                f"(git_dirty={stage.get('git_dirty')!r})"
            )
        commits[name] = commit
    if len(set(commits.values())) != 1:
        raise ValueError(f"the stages ran at different commits: {commits}")
    return next(iter(commits.values()))


def write_event_set_verdict(
    result: EventSetCalibrationResult,
    path: Path,
    *,
    git_commit: str | None = None,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist the event-set verdict under :data:`CONTROL_ID` (§9.1, §9.2, §6.8.3's gate)."""
    return write_verdict(
        result,
        path,
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


def write_outcome8_verdict(
    result: Outcome8VerdictResult,
    path: Path,
    *,
    git_commit: str | None = None,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist the set-level §6.8(v) verdict under :data:`OUTCOME8_VERDICT_CONTROL_ID`.

    It had no writer, and a missing set-level verdict demotes 8 without blocking lock-in, so a
    lock-in could proceed with Outcome 8 unreachable for want of a writer (review, chunk 4, K2).
    """
    return write_verdict(
        result,
        path,
        control_id=OUTCOME8_VERDICT_CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )
