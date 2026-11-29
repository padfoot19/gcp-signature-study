"""§6.8.1 (pseudorandom) and §6.8.2 (shuffled-event) uniformity runners.

Each runner draws ``n_simulations`` independent samples from the null
substrate, runs Test A on §5.1's τ_s* = 3 s sub-path expected-signature feature (the
confirmatory construction), and tests whether the resulting empirical
p-value vector is consistent with ``Uniform(0, 1)`` via a one-sample
Kolmogorov–Smirnov test at level ``alpha``, and that its count below 0.05 is nominal by a one-sided
exact binomial test at :data:`TYPE_I_RATE_ALPHA` (amendment 2026-09-26, seventh entry: against a
Test A at twice nominal Type-I the K–S alone failed 22 % of the time, the binomial 86 %). The rule
text each verdict records said the binomial ran "at alpha", true until the conjunct took its own α
(review, chunk 3, linear L2). Until 2026-09-26 the arm ran the whole-window
m = 1 echo, which §5.1 gives "no confirmatory role": on an era-imbalanced null at T* the headline
construction's Type-I was 0.265 while the echo's K–S passed (review, chunk 3, finding K1;
``docs/phase6_diagnostics.md`` 2026-09-26, second entry). A pass here is necessary
(though not sufficient) evidence that the truncated-signature MMD
permutation test is calibrated under the synthetic null.

* :func:`run_pseudorandom_control` (**§6.8.1**) — both the event and
  the baseline samples are drawn from
  :class:`gcpsig.controls.synthetic.BinomialNullGenerator`. This is
  the strict-null calibration check: if the permutation test is well
  formed, p-values are uniform on ``[0, 1]`` and the K-S test passes
  at ``alpha = 0.05`` per ``docs/pre_registration.md`` §6.8.1.
* :func:`run_shuffled_event_control` (**§6.8.2**) — accepts the
  tuning-set date range ``event_dates`` and a synthetic stand-in for
  permuted event placement. While the GCP archive is unavailable
  (2026-05 status, see ``docs/phase1_diagnostics.md``), both samples
  are again drawn from ``BinomialNullGenerator`` and the date range
  is recorded in ``config_echo`` as a forward-compatible parameter.
  Under the synthetic null the two runners are statistically
  equivalent — they differ only in their ``control_id`` salt (so the two
  p-value streams are independent), the verdict identifier and the
  ``rule`` text recorded in the file; ``event_dates`` reaches the echo only. §6.8.2's
  real procedure — the tuning-set event windows at permuted dates, with
  their §4.5 baselines — is not built (registry ``s1-shuffled-event-control``,
  absent), so every verdict this runner writes is a synthetic stand-in the
  lock-in gate refuses.

**Phase-5 arm.** Since Phase 5 now emits rejections (outcomes 1, 6, 8),
both controls additionally run the §6.8 control *constructions* through
the Phase-5 cross-egg path: each simulation builds null event and
baseline windows (the same null substrate / shuffled-label construction
as the Test A arm — **not** the §6.8 discrimination generators (ii)/(iii)/
(iv), which validate the *statistic*; these validate the *pipeline*) and
runs :func:`gcpsig.network.phase5.run_phase5`, collecting the joint M_b
headline and the D⁽²⁾ second-moment p-values. Each stream is K-S-tested
for uniformity; ``phase5_passed`` is the M_b joint headline's verdict alone — its K–S and the same
rate conjunct (amendment 2026-09-26, eighth entry) — and D⁽²⁾'s is
reported and gates nothing (§6.8 item 1 and §12.1; amendment 2026-09-26, fifth entry, the owner's
decision on review finding K4 — it required both, so an exploratory stream's failure demoted four
confirmatory outcomes). The aggregator's ``.phase5`` gate keys consume it. It does **not**
power the detection — that is §6.8.3 (the power sweep).

Permutation p-values lie on the ``(1 + #ge) / (B + 1)`` lattice (Phipson & Smyth 2010, cited
for that formula and its validity only). On it the one-sample K–S test at ``alpha = 0.05`` keeps
its size for every B ≥ 99 at ``n_simulations = 200`` (0.046–0.053 across 20,000 null streams),
and breaks at B = 19 (0.28), which the lock-in gate refuses anyway (``docs/phase6_diagnostics.md``
2026-09-27, §5). This said the K–S is "mildly anti-conservative" from the discreteness and
attributed that to Phipson & Smyth, who do not discuss it (review, chunk 3, conformance F6).

Dependency on §9.1: ``c_phi`` is a required (non-defaulted)
parameter because §6.8.1 / §6.8.2 are calibration steps that
consume the c value selected by §9.1, which
:func:`gcpsig.controls.runners.event_set_calibration.run_c_selection` produces (it named the
retired per-small-set sweep); passing the right c is the caller's
responsibility, enforced structurally by the missing default.

References
----------
- ``docs/pre_registration.md`` §6.8.1, §6.8.2, §10 (contingencies).
- ``docs/phase6_diagnostics.md``.
- Phipson & Smyth (2010), "Permutation P-values Should Never Be
  Zero", https://doi.org/10.2202/1544-6115.1585.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import KSResult, ks_uniformity_test, validate_p_values
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.event_set_calibration import DEFAULT_T_SECONDS
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_N_EGGS_PER_WINDOW,
    _generate_windows,
    _seed_for_cell_sim,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import run_phase5
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, stack_window_features
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.supervised.test_a import run_test_a_on_features

#: Identifier for the pseudorandom-null uniformity control.
PSEUDORANDOM_CONTROL_ID: Final[str] = "§6.8.1"

#: Identifier for the shuffled-event uniformity control.
SHUFFLED_EVENT_CONTROL_ID: Final[str] = "§6.8.2"

#: K-S decision threshold per ``docs/pre_registration.md`` §6.8.1/§6.8.2.
DEFAULT_KS_ALPHA: Final[float] = 0.05

#: §6.8.1/§6.8.2's registered minimum replicate count (amendment 2026-09-25, fourth entry;
#: Appendix A), and both runners' default. The lock-in gate reads this one constant; it was typed
#: there and at both defaults (reuse lens R7, 2026-09-25).
NULL_CONTROL_REPLICATE_FLOOR: Final[int] = 200

#: The Type-I rate conjunct's reading level: Test A's null p-values are counted below it
#: (amendment 2026-09-26, seventh entry).
TYPE_I_RATE_LEVEL: Final[float] = 0.05

#: The rate conjunct's own size: its exact binomial p-value must exceed this. Appendix A registers
#: it in its own row. Producer and gate had each borrowed it from a different source — the
#: runner's K–S ``alpha`` and ``DEFAULT_KS_ALPHA`` — which agree only because the gate audits the
#: echoed α (review, chunk 3, reuse R3).
TYPE_I_RATE_ALPHA: Final[float] = 0.05


# ---------------------------------------------------------------------------
# Result bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class UniformityResult:
    """Output of the §6.8.1 and §6.8.2 uniformity runners.

    ``eq=False`` because the ``p_values`` ndarray field uses
    elementwise ``__eq__`` semantics that would break the
    dataclass-generated equality method. Equality of two results
    should be compared via dedicated array-aware logic when needed.

    Attributes
    ----------
    control_id
        Pre-registration section identifier (``"§6.8.1"`` or
        ``"§6.8.2"``).
    p_values
        Length-``n_simulations`` array of empirical Test A p-values.
    ks_statistic
        One-sample Kolmogorov–Smirnov statistic against
        ``Uniform(0, 1)``.
    ks_p_value
        K-S p-value under the uniformity null.
    passed
        The Phase-3 Test-A arm's verdict: ``ks_passed and type_i_rate_passed``
        (amendment 2026-09-26, seventh entry).
    ks_passed
        ``True`` iff ``ks_p_value > alpha``.
    type_i_count
        Number of ``p_values`` below :data:`TYPE_I_RATE_LEVEL`.
    type_i_binomial_p_value
        One-sided exact binomial p-value of ``type_i_count`` under
        ``Binomial(n_simulations, TYPE_I_RATE_LEVEL)``.
    type_i_rate_passed
        ``True`` iff ``type_i_binomial_p_value > TYPE_I_RATE_ALPHA``. At 200 replicates a count
        of 16 or more fails.
    phase5_joint_p_values, phase5_d2_p_values
        Length-``n_simulations`` arrays of Phase-5 p-values per
        simulation — the joint M_b headline and the D⁽²⁾ second moment.
        Empty when the Phase-5 arm was not run (direct ``_ks_verdict``
        construction).
    phase5_joint_ks_statistic, phase5_joint_ks_p_value
        K-S-against-uniform outputs for the joint M_b stream. ``nan``
        when the Phase-5 arm was not run.
    phase5_d2_ks_statistic, phase5_d2_ks_p_value
        K-S outputs for the D⁽²⁾ stream. ``nan`` when not run.
    phase5_passed
        ``True`` iff the joint M_b headline's stream is uniform (``ks_p_value > alpha``) and
        passes the Type-I rate conjunct: the Phase-5 arm (§6.8 item 1, amendment 2026-09-26,
        fifth and eighth entries). ``False`` when the arm was
        not run — the conservative default the aggregator's ``.phase5`` gate reads as
        not-yet-satisfied.
    phase5_d2_passed
        Whether the exploratory D⁽²⁾ stream is uniform: reported, gating nothing (§12.1).
        ``False`` when the arm was not run.
    n_simulations
        Number of independent Test A invocations behind ``p_values``.
    alpha
        K-S decision threshold (default 0.05).
    criterion
        Structured audit dict for the verdict JSON. Contains the
        rule, config echo, K-S outputs, and summary statistics
        (mean / median / fraction-below-0.05 of ``p_values``).
    config_echo
        Full echo of every keyword argument the runner consumed.
    """

    control_id: str
    p_values: npt.NDArray[np.float64]
    ks_statistic: float
    ks_p_value: float
    passed: bool
    ks_passed: bool
    type_i_count: int
    type_i_binomial_p_value: float
    type_i_rate_passed: bool
    phase5_joint_p_values: npt.NDArray[np.float64]
    phase5_joint_ks_statistic: float
    phase5_joint_ks_p_value: float
    phase5_d2_p_values: npt.NDArray[np.float64]
    phase5_d2_ks_statistic: float
    phase5_d2_ks_p_value: float
    phase5_passed: bool
    phase5_d2_passed: bool
    n_simulations: int
    alpha: float
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any]


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def run_pseudorandom_control(
    *,
    c_phi: float,
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = DEFAULT_T_SECONDS,  # noqa: N803 — pre-reg symbol
    n_simulations: int = NULL_CONTROL_REPLICATE_FLOOR,
    B: int = B_PREREG,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
    sub_window_tau: int = SUBPATH_TAU_HEADLINE,
) -> UniformityResult:
    """§6.8.1: K-S uniformity test on Test A null p-values.

    Both the event and the baseline samples in every simulation are
    independent draws from
    :class:`gcpsig.controls.synthetic.BinomialNullGenerator`. The
    resulting Test A p-values are tested for uniformity on
    ``[0, 1]`` via :func:`gcpsig.controls.calibration_utils.ks_uniformity_test`.

    Parameters
    ----------
    c_phi
        φ-scaling parameter to apply in Test A. Required — see the
        module docstring for the §9.1 dependency.
    depth, T_seconds, B, n_event_paths, n_baseline_paths, n_eggs_per_window
        Test A configuration; see
        :func:`gcpsig.supervised.test_a.run_test_a_on_features`. Below B = 10,000 the run is
        exploratory, and the lock-in gate refuses its verdict.
    n_simulations
        Number of independent Test A invocations.
    alpha
        K-S decision threshold.
    seed
        Master integer seed; defaults to :data:`gcpsig.config.RNG_SEED`.
    sub_window_tau
        §5.1's sub-path length for the Test-A feature; τ_s* = 3 s is the confirmatory
        construction, and the lock-in gate audits it.

    Returns
    -------
    UniformityResult

    Raises
    ------
    ValueError
        If ``alpha`` lies outside (0, 1), ``n_eggs_per_window < 2``, ``n_simulations < 1``, or
        fewer than 2 event or baseline windows, before any simulation.
    """
    _validate_entry(
        alpha=alpha,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
    )
    master_seed = int(RNG_SEED if seed is None else seed)
    p_values = _run_null_simulations(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        master_seed=master_seed,
        control_id=PSEUDORANDOM_CONTROL_ID,
        sub_window_tau=sub_window_tau,
    )
    phase5_joint, phase5_d2 = _run_phase5_null_simulations(
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        master_seed=master_seed,
        control_id=PSEUDORANDOM_CONTROL_ID,
    )
    config_echo = _config_echo(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        n_simulations=n_simulations,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        alpha=alpha,
        seed=master_seed,
        sub_window_tau=sub_window_tau,
    )
    return _ks_verdict(
        control_id=PSEUDORANDOM_CONTROL_ID,
        p_values=p_values,
        alpha=alpha,
        config_echo=config_echo,
        rule=(
            "Test A (the §5.1 sub-path feature at sub_window_tau) run n_simulations times with "
            "both event and baseline samples drawn from BinomialNullGenerator; empirical "
            "p-value vector tested for Uniform(0, 1) by one-sample K-S at alpha, and its rate "
            "below 0.05 by a one-sided exact binomial test at the conjunct's own alpha "
            "(type_i_rate.alpha). Phase-5 arm: the same null construction through run_phase5; "
            "the M_b joint stream decides by the same two tests, D⁽²⁾ is K-S-tested and "
            "reported."
        ),
        phase5_joint_p_values=phase5_joint,
        phase5_d2_p_values=phase5_d2,
    )


def run_shuffled_event_control(
    *,
    c_phi: float,
    event_dates: tuple[date, date],
    depth: int = HEADLINE_DEPTH,
    T_seconds: int = DEFAULT_T_SECONDS,  # noqa: N803 — pre-reg symbol
    n_simulations: int = NULL_CONTROL_REPLICATE_FLOOR,
    B: int = B_PREREG,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
    sub_window_tau: int = SUBPATH_TAU_HEADLINE,
) -> UniformityResult:
    """§6.8.2: K-S uniformity test on null p-values with shuffled events.

    The pre-registered procedure applies tuning-set event windows to
    new dates within tuning, time of day kept, one placement a replicate
    (amendment 2026-11-29, tenth entry). While the real GCP archive
    is unavailable, this runner uses
    :class:`gcpsig.controls.synthetic.BinomialNullGenerator` for both
    event and baseline samples, identical to
    :func:`run_pseudorandom_control` at the simulation level. The
    ``control_id`` salt separates its p-value stream from §6.8.1's;
    ``event_dates`` is recorded in ``config_echo`` only and reaches no
    draw (two date ranges at one seed give identical p-values; review,
    chunk 3, K2 — this said the dates were "used as seeding entropy").
    The real procedure, re-slicing archive windows at permuted
    tuning-set dates with their §4.5 baselines, is not built (registry
    ``s1-shuffled-event-control``); this said building it needed no
    amendment, which holds only on the §5.1 construction (K1).

    Parameters
    ----------
    c_phi
        φ-scaling parameter to apply in Test A. Required — see the
        module docstring for the §9.1 dependency.
    event_dates
        ``(start_date, end_date)`` of the tuning-set range. Inclusive
        on both ends. ``end_date >= start_date`` required.
    depth, T_seconds, B, n_event_paths, n_baseline_paths, n_eggs_per_window
        Test A configuration.
    n_simulations
        Number of independent Test A invocations.
    alpha
        K-S decision threshold.
    seed
        Master integer seed; defaults to :data:`gcpsig.config.RNG_SEED`.
    sub_window_tau
        §5.1's sub-path length for the Test-A feature, as for :func:`run_pseudorandom_control`.

    Returns
    -------
    UniformityResult

    Raises
    ------
    ValueError
        If ``alpha`` lies outside (0, 1), ``n_eggs_per_window < 2``, ``n_simulations < 1``, fewer
        than 2 event or baseline windows, or the dates run backwards, before any simulation.
    TypeError
        If either date is not exactly a :class:`datetime.date` (a ``datetime`` included),
        before any simulation.
    """
    _validate_entry(
        alpha=alpha,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
    )
    start_date, end_date = event_dates
    # Exactly `date`: a `datetime` is a `date` subclass whose echo, `isoformat()`, carries a time
    # part the lock-in gate's `date.fromisoformat` cannot read, so it refused the verdict as
    # recording "no readable event dates" (review, chunk 3, seams S3).
    if type(start_date) is not date or type(end_date) is not date:
        raise TypeError(
            f"event_dates must be two datetime.date values (not datetime); got "
            f"{type(start_date).__name__} and {type(end_date).__name__}"
        )
    if end_date < start_date:
        raise ValueError(f"event_dates end_date ({end_date}) precedes start_date ({start_date})")

    master_seed = int(RNG_SEED if seed is None else seed)
    p_values = _run_null_simulations(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        master_seed=master_seed,
        control_id=SHUFFLED_EVENT_CONTROL_ID,
        sub_window_tau=sub_window_tau,
    )
    phase5_joint, phase5_d2 = _run_phase5_null_simulations(
        depth=depth,
        T_seconds=T_seconds,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        n_simulations=n_simulations,
        master_seed=master_seed,
        control_id=SHUFFLED_EVENT_CONTROL_ID,
    )
    config_echo = _config_echo(
        c_phi=c_phi,
        depth=depth,
        T_seconds=T_seconds,
        n_simulations=n_simulations,
        B=B,
        n_event_paths=n_event_paths,
        n_baseline_paths=n_baseline_paths,
        n_eggs_per_window=n_eggs_per_window,
        alpha=alpha,
        seed=master_seed,
        sub_window_tau=sub_window_tau,
    )
    config_echo["event_dates"] = {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }
    return _ks_verdict(
        control_id=SHUFFLED_EVENT_CONTROL_ID,
        p_values=p_values,
        alpha=alpha,
        config_echo=config_echo,
        rule=(
            "Test A run n_simulations times with both samples drawn from "
            "BinomialNullGenerator (synthetic stand-in for "
            "real-archive windows at permuted tuning-set dates); "
            "empirical p-value vector tested for Uniform(0, 1) by "
            "one-sample K-S at alpha, and its rate below 0.05 by a one-sided exact "
            "binomial test at the conjunct's own alpha (type_i_rate.alpha); Test A on the "
            "§5.1 sub-path feature. Phase-5 arm: the same null construction through "
            "run_phase5; the M_b joint stream decides by the same two tests, D⁽²⁾ is reported."
        ),
        phase5_joint_p_values=phase5_joint,
        phase5_d2_p_values=phase5_d2,
    )


# ---------------------------------------------------------------------------
# Verdict writer
# ---------------------------------------------------------------------------


def write_uniformity_verdict(
    result: UniformityResult,
    path: Path,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    git_commit: str | None = None,
    timestamp: Any = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Persist a :class:`UniformityResult` to a verdict JSON file.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict`; the
    runner's ``control_id`` (``"§6.8.1"`` or ``"§6.8.2"``) is taken
    from the result itself.
    """
    return write_verdict(
        result,
        path,
        control_id=result.control_id,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


# ---------------------------------------------------------------------------
# Shared internals
# ---------------------------------------------------------------------------


def _sub_floor_label(control_id: str, B: int) -> str | None:  # noqa: N803 — pre-reg symbol
    """Return the exploratory label both arms pass to their permutation-floor guard.

    ``None`` at B ≥ 10,000, where the guard has nothing to refuse; below it, a label saying what
    happens to the verdict. So the guard can never raise from this runner, whatever B is: the
    enforcement is the lock-in gate's B audit, which refuses any §6.8.1/§6.8.2 verdict echoing a
    B other than 10,000 (review, chunk 3, seams S4; the records had said the floor "applies" at
    the locked B, which checks nothing). The Phase-5 arm passed a constant calling itself "not a
    reported Phase-5 verdict", though its failure demotes Outcomes 1, 4, 6 and 8.
    """
    if B >= B_PREREG:
        return None
    return f"{control_id} null control at B = {B}: the lock-in gate refuses its verdict"


def _validate_entry(
    *,
    alpha: float,
    n_eggs_per_window: int,
    n_simulations: int,
    n_event_paths: int,
    n_baseline_paths: int,
) -> None:
    """Refuse inputs that would otherwise surface only after both arms have run.

    ``alpha`` outside (0, 1) passed a ``B = 1`` stream at α ≤ 0, where ``xor_ablation`` refused
    it (review, chunk 3, I5). ``n_eggs_per_window < 2`` ran the whole Test-A arm before the
    Phase-5 arm's correlation matrix refused it (I6). The count checks sat in each arm's helper,
    where the Phase-5 helper's copies were unreachable — the Test-A arm always refused first
    (review, chunk 3, linear L7); here one site serves both arms whatever order they run in.
    """
    if n_simulations < 1:
        raise ValueError(f"n_simulations must be >= 1; got {n_simulations}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError("n_event_paths and n_baseline_paths must each be >= 2")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if n_eggs_per_window < 2:
        raise ValueError(
            f"n_eggs_per_window must be >= 2 (the Phase-5 arm needs a correlation matrix); "
            f"got {n_eggs_per_window}"
        )


def _run_null_simulations(
    *,
    c_phi: float,
    depth: int,
    T_seconds: int,  # noqa: N803
    B: int,  # noqa: N803
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    master_seed: int,
    control_id: str,
    sub_window_tau: int,
) -> npt.NDArray[np.float64]:
    """Run ``n_simulations`` Test A invocations on independent nulls.

    Both event and baseline samples are drawn from
    :class:`BinomialNullGenerator`. Per-simulation seeding is
    :func:`power_sweep._seed_for_cell_sim` with the control's salt in its c slot, i.e.
    ``SeedSequence([master_seed, round(_control_id_int(control_id) * 1e6), 0, sim_index])``, so the
    two §6.8.x runners produce independent p-value streams from the same master seed. (This named
    a three-slot ``SeedSequence`` the code never built; review, chunk 3, linear L4.) Test A runs on §5.1's sub-path expected
    signature at ``sub_window_tau``, through its confirmatory feature entry, on the same draw the
    whole-window paths were built from (review, chunk 3, K1).
    """
    control_salt = _control_id_int(control_id)
    p_values = np.empty(n_simulations, dtype=np.float64)
    for sim_index in range(n_simulations):
        # We re-use the power-sweep cell-sim seeding helper but
        # supply ``control_salt`` in the c slot and ``0.0`` in the
        # magnitude slot. The encoding does not collide with any
        # power-sweep cell because ``control_salt`` (a 31-bit hash, 27–31
        # bits in use) lies far outside the realistic ``round(c * 1e6)``
        # range. The magnitude slot is entropy only: the null draw comes
        # from ``_null_subpath_features``'s own ``magnitude=0.0``.
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=float(control_salt),
            magnitude=0.0,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)
        features = [
            _null_subpath_features(
                n_paths=n_paths,
                T_seconds=T_seconds,
                n_eggs_per_window=n_eggs_per_window,
                seed_seq=seq,
                tau=sub_window_tau,
                depth=depth,
            )
            for n_paths, seq in ((n_event_paths, event_seq), (n_baseline_paths, baseline_seq))
        ]
        test_a_seed = int(test_a_seq.generate_state(1, dtype=np.uint32)[0])
        result = run_test_a_on_features(
            features[0],
            features[1],
            depth=depth,
            T_seconds=T_seconds,
            c_phi=c_phi,
            kernel="linear",
            B=B,
            seed=test_a_seed,
            exploratory_reason=_sub_floor_label(control_id, B),
        )
        p_values[sim_index] = float(result.p_value)
    return p_values


def _null_subpath_features(
    *,
    n_paths: int,
    T_seconds: int,  # noqa: N803
    n_eggs_per_window: int,
    seed_seq: np.random.SeedSequence,
    tau: int,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Raw (c = 1) §5.1 sub-path expected-signature features of ``n_paths`` null windows.

    Through :func:`gcpsig.paths.features.stack_window_features`, the ``Window`` → feature bridge
    the primary analysis reads, on :func:`power_sweep._generate_windows`'s null draw. It was a copy
    of that path's steps, anchored to ``xor_ablation``'s copy rather than to §6.1's: a change to
    §5.1 steps 1–2 made in ``Window.network_z_series`` reached neither, and no test failed
    (review, chunk 3, reuse R1). Byte-identical to the copy it replaces.
    """
    windows = _generate_windows(
        injection="inter_egg_correlation",
        magnitude=0.0,
        n_paths=n_paths,
        T_seconds=T_seconds,
        n_eggs_per_window=n_eggs_per_window,
        seed_seq=seed_seq,
    )
    return stack_window_features(windows, tau=tau, depth=depth)


def _run_phase5_null_simulations(
    *,
    depth: int,
    T_seconds: int,  # noqa: N803
    B: int,  # noqa: N803
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    n_simulations: int,
    master_seed: int,
    control_id: str,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Run ``n_simulations`` Phase-5 invocations on the §6.8 null construction.

    Each simulation builds ``n_event_paths`` event and ``n_baseline_paths``
    baseline windows, both from the null substrate (the §6.8.1/§6.8.2
    construction — *not* the §6.8 discrimination generators), and runs
    :func:`run_phase5`, recording the joint M_b headline and the D⁽²⁾
    second-moment p-values. Seeded off a ``control_id + ".phase5"`` salt so
    the Phase-5 stream is independent of the Test A stream and of the other
    §6.8.x control. Under a well-formed pipeline both streams are uniform.
    """
    phase5_salt = _control_id_int(control_id + ".phase5")
    joint_p = np.empty(n_simulations, dtype=np.float64)
    d2_p = np.empty(n_simulations, dtype=np.float64)
    for sim_index in range(n_simulations):
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=float(phase5_salt),
            magnitude=0.0,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, phase5_seq = cell_sim_seq.spawn(3)
        event_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.0,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.0,
            n_paths=n_baseline_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=baseline_seq,
        )
        phase5_seed = int(phase5_seq.generate_state(1, dtype=np.uint32)[0])
        result = run_phase5(
            event_windows,
            baseline_windows,
            depth=depth,
            B=B,
            seed=phase5_seed,
            exploratory_reason=_sub_floor_label(control_id, B)
            or "synthetic stand-in at one egg count with every second valid, where the "
            "registered triple is §6.7's standardised one's limit (amendment 2026-11-27)",
            null_draws=None,
        )
        joint_p[sim_index] = float(result.joint_headline.p_value)
        d2_p[sim_index] = float(result.second_moment.result.p_value)
    return joint_p, d2_p


@dataclass(frozen=True)
class TypeIRateCheck:
    """The §6.8.1/§6.8.2 Type-I rate conjunct on one Test-A null p-value stream."""

    count: int
    n: int
    binomial_p_value: float
    passed: bool


def type_i_rate_check(
    p_values: npt.ArrayLike, *, alpha: float = TYPE_I_RATE_ALPHA
) -> TypeIRateCheck:
    """Whether Test A's null rejection rate at :data:`TYPE_I_RATE_LEVEL` is nominal.

    Counts the p-values below the level and tests the count one-sided against
    ``Binomial(n, level)``; the conjunct fails iff the exact binomial p-value is at most
    ``alpha``. At n = 200 that is a count of 16 or more, size 0.044.

    Why a second conjunct beside the K–S: against a Test A at twice nominal Type-I whose excess
    sits where Test A rejects, the 200-replicate K–S fails it 22 % of the time, this test 86 %
    (``docs/phase6_diagnostics.md`` 2026-09-26, fourth entry; amendment 2026-09-26, seventh
    entry, the owner's decision on review finding I3). The lock-in gate re-derives it from the
    recorded p-values through this function, so a verdict written before the conjunct existed
    cannot pass on the K–S alone.

    Raises
    ------
    ValueError
        If the stream is empty or not one-dimensional, or carries a value no p-value can be
        (non-finite, outside [0, 1]) — the shared check (``validate_p_values``), which this kept
        a copy of without the range: a stream of 2.0s passed here, and the lock-in gate re-derives
        the rate conjunct through this function (review, controls/runners chunk 6, R2).
    """
    arr = validate_p_values(p_values)
    count = int(np.sum(arr < TYPE_I_RATE_LEVEL))
    result = stats.binomtest(count, int(arr.size), TYPE_I_RATE_LEVEL, alternative="greater")
    p = float(result.pvalue)
    return TypeIRateCheck(count=count, n=int(arr.size), binomial_p_value=p, passed=p > alpha)


@dataclass(frozen=True)
class NullStreamVerdict:
    """§6.8.1/§6.8.2's two-part rule read on one null p-value stream."""

    ks: KSResult
    rate: TypeIRateCheck
    passed: bool


def null_stream_rule(
    p_values: npt.ArrayLike, *, alpha: float, rate_alpha: float = TYPE_I_RATE_ALPHA
) -> NullStreamVerdict:
    """§6.8.1/§6.8.2's rule: the K–S against U(0, 1) at ``alpha`` and the Type-I rate conjunct.

    The one place the rule is composed. §6.8.1/§6.8.2's Test-A and Phase-5 M_b arms read it, and so
    does §7.8-D2's era check, which applies "the §6.8.1/§6.8.2 rule" by reference. An amendment
    that changes the rule therefore changes all three, and its "Sections affected" must name
    §7.8-D2. It was composed at each site, so a conjunct added at one would have left the others
    behind with no test failing (review, ``controls/runners/`` chunk 5, reuse R3).

    Raises
    ------
    ValueError
        As :func:`type_i_rate_check`.
    """
    arr = np.asarray(p_values, dtype=np.float64)
    ks = ks_uniformity_test(arr, alpha=alpha)
    rate = type_i_rate_check(arr, alpha=rate_alpha)
    return NullStreamVerdict(ks=ks, rate=rate, passed=bool(ks.passed and rate.passed))


def _ks_verdict(
    *,
    control_id: str,
    p_values: npt.NDArray[np.float64],
    alpha: float,
    config_echo: Mapping[str, Any],
    rule: str,
    phase5_joint_p_values: npt.NDArray[np.float64] | None = None,
    phase5_d2_p_values: npt.NDArray[np.float64] | None = None,
) -> UniformityResult:
    """Run the K-S test(s) and assemble the verdict bundle.

    The Phase-3 Test A stream is always tested. When the Phase-5 streams
    are supplied (the runners always supply them; direct test construction
    may not), each is K-S-tested for uniformity; ``phase5_passed`` is the M_b joint stream's
    verdict, and D⁽²⁾'s is reported as ``phase5_d2_passed`` (amendment 2026-09-26, fifth entry).
    When absent, the Phase-5 fields record "not run" (empty arrays, ``nan`` K-S, both ``False``).
    """
    test_a = null_stream_rule(p_values, alpha=alpha)
    ks: KSResult = test_a.ks
    rate = test_a.rate
    test_a_passed = test_a.passed
    n = int(p_values.size)
    B = int(config_echo["B"])  # noqa: N806

    phase5_ran = phase5_joint_p_values is not None and phase5_d2_p_values is not None
    if phase5_joint_p_values is not None and phase5_d2_p_values is not None:
        joint_arr = np.asarray(phase5_joint_p_values, dtype=np.float64)
        d2_arr = np.asarray(phase5_d2_p_values, dtype=np.float64)
        # The same rule as the Test-A arm (amendment 2026-09-26, eighth entry).
        joint = null_stream_rule(joint_arr, alpha=alpha)
        joint_ks: KSResult = joint.ks
        d2_ks: KSResult = ks_uniformity_test(d2_arr, alpha=alpha)
        joint_rate: TypeIRateCheck | None = joint.rate
        phase5_passed = joint.passed
        phase5_d2_passed = bool(d2_ks.passed)
        phase5_joint_stat, phase5_joint_p = float(joint_ks.statistic), float(joint_ks.p_value)
        phase5_d2_stat, phase5_d2_p = float(d2_ks.statistic), float(d2_ks.p_value)
    else:
        joint_arr = np.empty(0, dtype=np.float64)
        d2_arr = np.empty(0, dtype=np.float64)
        joint_rate = None
        phase5_passed = False
        phase5_d2_passed = False
        phase5_joint_stat = phase5_joint_p = float("nan")
        phase5_d2_stat = phase5_d2_p = float("nan")

    summary: dict[str, Any] = {
        "n_simulations": n,
        "mean": float(p_values.mean()),
        "median": float(np.median(p_values)),
        "fraction_below_0.05": float(np.mean(p_values < 0.05)),
        "fraction_below_0.01": float(np.mean(p_values < 0.01)),
        "permutation_discreteness_grid": 1.0 / (B + 1.0),
    }
    criterion: dict[str, Any] = {
        "name": f"{control_id} K-S uniformity check",
        "rule": rule,
        "ks_alpha": float(alpha),
        "ks_statistic": float(ks.statistic),
        "ks_p_value": float(ks.p_value),
        "ks_passed": bool(ks.passed),
        "type_i_rate": {
            "level": TYPE_I_RATE_LEVEL,
            "alpha": TYPE_I_RATE_ALPHA,
            "count": rate.count,
            "n": rate.n,
            "binomial_p_value": rate.binomial_p_value,
            "passed": rate.passed,
            "rule": (
                "count(p < level) tested one-sided against Binomial(n, level); fails iff "
                "the exact binomial p-value <= alpha (amendment 2026-09-26, seventh entry)"
            ),
        },
        "passed": test_a_passed,
        "summary": summary,
        "config": dict(config_echo),
        "phase5": {
            "ran": phase5_ran,
            "passed": phase5_passed,
            "d2_passed": phase5_d2_passed,
            "n_simulations": int(joint_arr.size),
            "joint_ks_statistic": phase5_joint_stat,
            "joint_ks_p_value": phase5_joint_p,
            "joint_type_i_rate": None
            if joint_rate is None
            else {
                "level": TYPE_I_RATE_LEVEL,
                "alpha": TYPE_I_RATE_ALPHA,
                "count": joint_rate.count,
                "n": joint_rate.n,
                "binomial_p_value": joint_rate.binomial_p_value,
                "passed": joint_rate.passed,
            },
            "d2_ks_statistic": phase5_d2_stat,
            "d2_ks_p_value": phase5_d2_p,
            "rule": (
                "§6.8 null construction (not the (ii)/(iii)/(iv) generators) "
                "through run_phase5; joint M_b and D⁽²⁾ p-value streams each "
                "K-S-tested for Uniform(0,1); phase5_passed = the M_b joint "
                "stream's K-S and its Type-I rate conjunct; D⁽²⁾ reported, gating "
                "nothing (§12.1)"
            ),
        },
        "discreteness_note": (
            "Permutation p-values lie on the (1 + #ge) / (B + 1) lattice (Phipson & "
            "Smyth 2010). On it the K-S test keeps its size for B >= 99 at n = 200 "
            "(measured 0.046-0.053) and breaks at B = 19 (0.28); the locked B is 10,000."
        ),
    }
    return UniformityResult(
        control_id=control_id,
        p_values=p_values,
        ks_statistic=float(ks.statistic),
        ks_p_value=float(ks.p_value),
        passed=test_a_passed,
        ks_passed=bool(ks.passed),
        type_i_count=rate.count,
        type_i_binomial_p_value=rate.binomial_p_value,
        type_i_rate_passed=rate.passed,
        phase5_joint_p_values=joint_arr,
        phase5_joint_ks_statistic=phase5_joint_stat,
        phase5_joint_ks_p_value=phase5_joint_p,
        phase5_d2_p_values=d2_arr,
        phase5_d2_ks_statistic=phase5_d2_stat,
        phase5_d2_ks_p_value=phase5_d2_p,
        phase5_passed=phase5_passed,
        phase5_d2_passed=phase5_d2_passed,
        n_simulations=n,
        alpha=float(alpha),
        criterion=criterion,
        config_echo=dict(config_echo),
    )


def _config_echo(
    *,
    c_phi: float,
    depth: int,
    T_seconds: int,  # noqa: N803
    n_simulations: int,
    B: int,  # noqa: N803
    n_event_paths: int,
    n_baseline_paths: int,
    n_eggs_per_window: int,
    alpha: float,
    seed: int,
    sub_window_tau: int,
) -> dict[str, Any]:
    """Assemble the verdict-file config echo (each kwarg the runner saw)."""
    return {
        "c_phi": float(c_phi),
        "depth": int(depth),
        "T_seconds": int(T_seconds),
        "n_simulations": int(n_simulations),
        "B": int(B),
        "n_event_paths": int(n_event_paths),
        "n_baseline_paths": int(n_baseline_paths),
        "n_eggs_per_window": int(n_eggs_per_window),
        "alpha": float(alpha),
        "seed": int(seed),
        "sub_window_tau": int(sub_window_tau),
    }


def _control_id_int(control_id: str) -> int:
    """Stable 31-bit hash of a control_id string for seeding entropy.

    A 31-bit hash sits comfortably inside ``SeedSequence``'s integer
    entropy slots and is unlikely to collide with realistic
    ``round(c * 1e6)`` values produced by the power-sweep runner.
    """
    digest = hashlib.sha256(control_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], byteorder="big") & 0x7FFFFFFF
