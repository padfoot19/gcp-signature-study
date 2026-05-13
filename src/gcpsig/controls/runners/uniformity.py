"""§6.8.1 (pseudorandom) and §6.8.2 (shuffled-event) uniformity runners.

Each runner draws ``n_simulations`` independent samples from the null
substrate, runs Test A, and tests whether the resulting empirical
p-value vector is consistent with ``Uniform(0, 1)`` via a one-sample
Kolmogorov–Smirnov test at level ``alpha``. A pass here is necessary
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
  equivalent — they differ only in their seeding entropy (so the two
  p-value streams are independent) and in the verdict identifier
  recorded in the file. When the archive returns, this runner will
  re-slice real archive windows at randomly permuted tuning-set
  dates; the §6.8.2 spec requires that change.

The K-S test on permutation p-values is mildly anti-conservative
because empirical p-values from a finite permutation test are
super-uniform with discreteness at level ``1 / (B + 1)`` (Phipson &
Smyth 2010 — same reference cited in
``docs/phase3_diagnostics.md`` for the ``(1 + #ge) / (B + 1)``
formula). At the locked ``B = 10_000`` the discreteness is ~``1e-4``,
well below the K-S test's resolution at ``n_simulations = 200``, so
the one-sample K-S test at ``alpha = 0.05`` is adequate. The runner
documents this in its result so reviewers can see the discreteness
budget against ``n_simulations``.

Dependency on §9.1: ``c_phi`` is a required (non-defaulted)
parameter because §6.8.1 / §6.8.2 are calibration steps that
consume the c value selected by §9.1. The runners cannot run before
:func:`gcpsig.controls.runners.power_sweep.run_power_sweep` has
produced a selected c; passing the right c is the caller's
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

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import KSResult, ks_uniformity_test
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_N_EGGS_PER_WINDOW,
    _generate_paths,
    _seed_for_cell_sim,
)
from gcpsig.supervised.test_a import _run_test_a_unchecked_window_size

#: Identifier for the pseudorandom-null uniformity control.
PSEUDORANDOM_CONTROL_ID: Final[str] = "§6.8.1"

#: Identifier for the shuffled-event uniformity control.
SHUFFLED_EVENT_CONTROL_ID: Final[str] = "§6.8.2"

#: K-S decision threshold per ``docs/pre_registration.md`` §6.8.1/§6.8.2.
DEFAULT_KS_ALPHA: Final[float] = 0.05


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
        ``True`` iff ``ks_p_value > alpha``.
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
    depth: int = 5,
    T_seconds: int = 900,  # noqa: N803 — pre-reg symbol
    n_simulations: int = 200,
    B: int = 10_000,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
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
        :func:`gcpsig.supervised.test_a.run_test_a`.
    n_simulations
        Number of independent Test A invocations.
    alpha
        K-S decision threshold.
    seed
        Master integer seed; defaults to :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    UniformityResult
    """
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
    )
    return _ks_verdict(
        control_id=PSEUDORANDOM_CONTROL_ID,
        p_values=p_values,
        alpha=alpha,
        config_echo=config_echo,
        rule=(
            "Test A run n_simulations times with both event and baseline "
            "samples drawn from BinomialNullGenerator; empirical p-value "
            "vector tested for Uniform(0, 1) by one-sample K-S at alpha."
        ),
    )


def run_shuffled_event_control(
    *,
    c_phi: float,
    event_dates: tuple[date, date],
    depth: int = 5,
    T_seconds: int = 900,  # noqa: N803 — pre-reg symbol
    n_simulations: int = 200,
    B: int = 10_000,  # noqa: N803 — pre-reg symbol
    n_event_paths: int = 20,
    n_baseline_paths: int = 20,
    n_eggs_per_window: int = DEFAULT_N_EGGS_PER_WINDOW,
    alpha: float = DEFAULT_KS_ALPHA,
    seed: int | None = None,
) -> UniformityResult:
    """§6.8.2: K-S uniformity test on null p-values with shuffled events.

    The pre-registered procedure applies tuning-set event windows to
    randomly permuted dates within tuning. While the real GCP archive
    is unavailable, this runner uses
    :class:`gcpsig.controls.synthetic.BinomialNullGenerator` for both
    event and baseline samples, identical to
    :func:`run_pseudorandom_control` at the simulation level. The
    distinguishing inputs — the ``event_dates`` range and the
    ``control_id`` salt — are recorded in ``config_echo`` and used as
    seeding entropy so the two runners produce statistically
    independent p-value streams. When the archive returns, this
    runner will re-slice real archive windows at permuted dates
    drawn from ``event_dates``; that change does not require a
    pre-registration amendment, since it is the literal §6.8.2
    procedure.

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

    Returns
    -------
    UniformityResult
    """
    start_date, end_date = event_dates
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
            "one-sample K-S at alpha."
        ),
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
) -> npt.NDArray[np.float64]:
    """Run ``n_simulations`` Test A invocations on independent nulls.

    Both event and baseline samples are drawn from
    :class:`BinomialNullGenerator`. Per-simulation seeding uses
    ``SeedSequence([master_seed, _control_id_int(control_id),
    sim_index])`` so the two §6.8.x runners produce independent
    p-value streams from the same master seed.
    """
    if n_simulations < 1:
        raise ValueError(f"n_simulations must be >= 1; got {n_simulations}")
    if n_event_paths < 2 or n_baseline_paths < 2:
        raise ValueError("n_event_paths and n_baseline_paths must each be >= 2")
    control_salt = _control_id_int(control_id)
    p_values = np.empty(n_simulations, dtype=np.float64)
    for sim_index in range(n_simulations):
        # We re-use the power-sweep cell-sim seeding helper but
        # supply ``control_salt`` in the c slot and ``0.0`` in the
        # delta slot. The encoding does not collide with any
        # power-sweep cell because ``control_salt`` lies far outside
        # the realistic ``round(c * 1e6)`` range (always positive
        # and >= 32-bit-ish hash).
        cell_sim_seq = _seed_for_cell_sim(
            master_seed=master_seed,
            c=float(control_salt),
            delta_sigma=0.0,
            sim_index=sim_index,
        )
        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)
        event_paths = _generate_paths(
            delta_sigma=0.0,
            n_paths=n_event_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=event_seq,
        )
        baseline_paths = _generate_paths(
            delta_sigma=0.0,
            n_paths=n_baseline_paths,
            T_seconds=T_seconds,
            n_eggs_per_window=n_eggs_per_window,
            seed_seq=baseline_seq,
        )
        test_a_seed = int(test_a_seq.generate_state(1, dtype=np.uint32)[0])
        result = _run_test_a_unchecked_window_size(
            event_paths,
            baseline_paths,
            depth=depth,
            T_seconds=T_seconds,
            c_phi=c_phi,
            kernel="linear",
            B=B,
            seed=test_a_seed,
        )
        p_values[sim_index] = float(result.p_value)
    return p_values


def _ks_verdict(
    *,
    control_id: str,
    p_values: npt.NDArray[np.float64],
    alpha: float,
    config_echo: Mapping[str, Any],
    rule: str,
) -> UniformityResult:
    """Run the K-S test on ``p_values`` and assemble the verdict bundle."""
    ks: KSResult = ks_uniformity_test(p_values, alpha=alpha)
    n = int(p_values.size)
    B = int(config_echo["B"])  # noqa: N806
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
        "passed": bool(ks.passed),
        "summary": summary,
        "config": dict(config_echo),
        "discreteness_note": (
            "Empirical permutation p-values are super-uniform with "
            "discreteness 1 / (B + 1). At the locked B = 10,000 the "
            "discreteness is ~1e-4, well below the K-S test's "
            "resolution at typical n_simulations (Phipson & Smyth 2010)."
        ),
    }
    return UniformityResult(
        control_id=control_id,
        p_values=p_values,
        ks_statistic=float(ks.statistic),
        ks_p_value=float(ks.p_value),
        passed=bool(ks.passed),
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
    }


def _control_id_int(control_id: str) -> int:
    """Stable 31-bit hash of a control_id string for seeding entropy.

    A 31-bit hash sits comfortably inside ``SeedSequence``'s integer
    entropy slots and is unlikely to collide with realistic
    ``round(c * 1e6)`` values produced by the power-sweep runner.
    """
    digest = hashlib.sha256(control_id.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], byteorder="big") & 0x7FFFFFFF
