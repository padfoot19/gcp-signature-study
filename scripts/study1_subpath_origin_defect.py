"""The §5.1 sub-path feature discards the first second of every sub-window.

``subpath_expected_signature`` restarts the cumulative sum at each sub-window
boundary as ``cumulative_sum(segment)`` — i.e. at the segment's *first value*,
not at the origin. A signature is translation-invariant, so the resulting
sub-path depends only on the segment's **increments**, of which there are
``tau_s − 1``, and the segment's first second contributes nothing at any level.

At the headline ``tau_s* = 3`` that leaves **two** increments, spanning lag 1
only. The pre-registered rationale for choosing ``tau_s* = 3`` says otherwise in
three places — ``docs/pre_registration.md`` §5.1, ``docs/amendments.md``
2026-07-11, ``gcpsig.paths.features`` — all asserting "three increments … both
lag-1 and lag-2 dependence".

This script quantifies the gap and measures what the one-line fix (cumulative sum
started at the origin) buys, on three axes:

``invariance``  the defect itself, per tau_s: increments retained, seconds inert
``lag``         a lag-2-only process, which the current construction cannot see
                and the fixed one can — the specific claim that fails
``power``       set-level Test-A power at the §6.8.7 anchor through the *real*
                event-set calibration machinery, current vs fixed on identical
                seeds (the construction is swapped by patching the one function
                the runner calls, so the draws are paired)

Usage::

    uv run python scripts/study1_subpath_origin_defect.py invariance
    uv run python scripts/study1_subpath_origin_defect.py lag --n 400
    uv run python scripts/study1_subpath_origin_defect.py power --n-replicates 50

References
----------
- ``docs/pre_registration.md`` §5.1; ``docs/proposal_v2.tex`` §5.1;
  ``docs/amendments.md`` 2026-07-11 (route (c)).
- ``docs/phase6_diagnostics.md`` 2026-07-10/11 (the route-(c) power table this
  re-measures).
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import numpy.typing as npt

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners.event_set_calibration import _ReplicateSpec, _run_replicate_level
from gcpsig.controls.synthetic import (
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
    BinomialNullGenerator,
)
from gcpsig.mmd import linear_mmd_squared, permutation_test
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.transforms import lead_lag, network_average, time_augment, z_score

Array = npt.NDArray[np.float64]
_STD = float(np.sqrt(TRIAL_THEORETICAL_VARIANCE))
TAUS = (2, 3, 5, 15, 60)


def _require_every_second_reported(reported: npt.NDArray[np.bool_] | None) -> None:
    """Refuse a window with a second no egg reports: neither arm knows what to do with one.

    Since amendment 2026-11-11 (fourth entry) the engine reaches the feature through
    ``gcpsig.paths.features.window_feature``, which passes each window's reported seconds, and
    the feature leaves out a sub-path holding an unreported one. Both arms here predate that
    rule and read every sub-path. The harness's synthetic windows report every second, so the
    arms compute what they computed; handed a window that does not, they would compute a
    construction neither name describes.
    """
    if reported is not None and not bool(np.all(reported)):
        raise ValueError("this harness's arms predate the complete-sub-path rule (2026-11-11)")


def current_subpath_expected_signature(
    net_z: Array, *, tau: int, depth: int, reported: npt.NDArray[np.bool_] | None = None
) -> Array:
    """Return the **pre-amendment** construction — this script's frozen "current" arm.

    The sub-path is ``[z_1, z_1+z_2, …]``: ``tau`` points, ``tau − 1`` increments, so a
    translation-invariant signature cannot see the sub-window's first second.

    **Why this is inlined rather than imported.** Until 2026-08-25 the "current" arm called
    :func:`gcpsig.paths.features.subpath_expected_signature` directly. That was correct when
    this harness ran on 2026-08-19 — and stopped being correct hours later, when the
    amendment this script is the *sole recorded basis for*
    (``docs/amendments.md`` 2026-08-19: "Basis: three synthetic measurements … harness
    ``scripts/study1_subpath_origin_defect.py``") changed that function to restart at the
    origin. From then on both arms called the same code: the script silently compared the
    fix against itself, printed the *fixed* number in the "current" column, and printed a
    hard-coded conclusion asserting exact invariance directly beneath a table showing
    ``4.04e+02``. Re-running it could not reproduce ``docs/phase6_diagnostics.md``
    (2026-08-19), and nothing said so.

    Freezing the pre-amendment construction here is the same treatment
    ``scripts/study1_phase5_instrument_comparison.py::build_subpaths`` was given on
    2026-08-25, and for the same reason: a harness whose recorded output is cited by a
    binding document must keep computing what it computed, or the citation is to nothing.
    """
    _require_every_second_reported(reported)
    n_seconds = int(net_z.shape[0])
    m = n_seconds // tau
    total: Array | None = None
    for j in range(m):
        segment = net_z[j * tau : (j + 1) * tau]
        path = lead_lag(time_augment(np.cumsum(segment), T=float(tau)))
        sig = truncated_signature(path, depth)
        total = sig if total is None else total + sig
    assert total is not None
    return np.asarray(total / m, dtype=np.float64)


def fixed_subpath_expected_signature(
    net_z: Array, *, tau: int, depth: int, reported: npt.NDArray[np.bool_] | None = None
) -> Array:
    """Restart each sub-window's cumulative sum at the **origin** — the candidate fix.

    Identical to :func:`current_subpath_expected_signature` except that the sub-path is
    ``[0, z_1, z_1+z_2, …]`` rather than ``[z_1, z_1+z_2, …]``, so it has ``tau``
    increments instead of ``tau − 1`` and every second of the sub-window enters the
    feature. This is what ``gcpsig.paths.features.subpath_expected_signature`` became on
    2026-08-19; it is kept inline so the comparison this script exists to make does not
    depend on the library staying still.
    """
    _require_every_second_reported(reported)
    n_seconds = int(net_z.shape[0])
    m = n_seconds // tau
    total: Array | None = None
    for j in range(m):
        segment = net_z[j * tau : (j + 1) * tau]
        cumsum = np.concatenate(([0.0], np.cumsum(segment)))
        path = lead_lag(time_augment(cumsum, T=float(tau)))
        sig = truncated_signature(path, depth)
        total = sig if total is None else total + sig
    assert total is not None
    return np.asarray(total / m, dtype=np.float64)


# ---------------------------------------------------------------------------
# invariance
# ---------------------------------------------------------------------------


def run_invariance(depth: int = 5) -> None:
    """Show, per tau_s, how many increments survive and how much data is inert."""
    rng = np.random.default_rng(0)
    net = rng.standard_normal(900)
    print(
        f"{'tau_s':>6}{'m':>7}{'incr':>7}{'inert':>9}"
        f"{'|d feature| when 1st second of each sub-window is perturbed':>62}"
    )
    for tau in TAUS:
        base = current_subpath_expected_signature(net, tau=tau, depth=depth)
        perturbed = net.copy()
        perturbed[0::tau] += 5.0
        delta = float(
            np.abs(base - current_subpath_expected_signature(perturbed, tau=tau, depth=depth)).max()
        )
        fixed_base = fixed_subpath_expected_signature(net, tau=tau, depth=depth)
        fixed_delta = float(
            np.abs(
                fixed_base - fixed_subpath_expected_signature(perturbed, tau=tau, depth=depth)
            ).max()
        )
        print(
            f"{tau:>6}{900 // tau:>7}{tau - 1:>7}{1 / tau:>8.1%}"
            f"{delta:>36.2e}   (fixed: {fixed_delta:.3e})"
        )
    print("\nA translation-invariant signature cannot see the value that only sets the")
    print("sub-path's origin, so the current construction is EXACTLY invariant to it.")


# ---------------------------------------------------------------------------
# lag: the reach the rationale claims and the construction does not have
# ---------------------------------------------------------------------------


def _lag_only_trial_sums(
    n_seconds: int, n_eggs: int, *, lag: int, theta: float, seed: int
) -> npt.NDArray[np.float32]:
    """Per-egg MA process with autocorrelation ONLY at ``lag``.

    ``z(t) = (eps(t) + theta*eps(t-lag)) / sqrt(1+theta^2)`` has unit variance,
    zero autocorrelation at every lag except ``lag``, where it is
    ``theta/(1+theta^2)``. A sub-path spanning ``k`` increments sees lags
    ``1..k-1``; at tau_s = 3 the current construction spans lag 1 only, the
    fixed construction spans lags 1 and 2.

    **Scope limitation, disclosed 2026-08-25 (`/code-review max`).** ``run_lag`` draws its
    ALTERNATIVE from this MA family but its NULL (``theta == 0``) from
    ``BinomialNullGenerator`` — discrete Binomial(200, 0.5) trial sums against a continuous
    Gaussian MA process. At depth 5 the upper levels are sensitive to higher moments and to
    lattice support, so an *absolute* rejection is not attributable to lag structure alone.
    This function's own ``theta = 0.0`` case reduces exactly to iid standard normals — the
    family's own null — and would remove the mismatch with a one-word change.

    It is NOT changed, for the same reason ``current_subpath_expected_signature`` is frozen:
    the recorded lag table (``docs/amendments.md`` 2026-08-19 — lag-1 control p = 0.0005 on
    both arms, lag-2 0.7901 vs 0.0005, lag-3 0.7421 vs 0.6842) was measured with this null,
    and switching generators would stop the harness reproducing it. Re-running at
    n = 400 / B = 2,000 is the alternative, and that is a decision, not a cleanup.

    Why the recorded reading survives the limitation: the load-bearing quantity is the
    **arm-to-arm contrast** at a fixed null, which a common mismatch cannot manufacture. And
    if the Binomial-vs-Gaussian difference were driving rejections, lag-2-current would
    reject too — it does not (p = 0.7901). The limitation bounds what an absolute p means
    here; it does not undermine the contrast the amendment rests on.
    """
    rng = np.random.default_rng(seed)
    eps = rng.standard_normal((n_seconds + lag, n_eggs))
    z = (eps[lag:] + theta * eps[:-lag]) / np.sqrt(1.0 + theta * theta)
    return (TRIAL_THEORETICAL_MEAN + _STD * z).astype(np.float32, copy=False)


def _net_z(trial_sums: npt.NDArray[np.floating]) -> Array:
    z = z_score(trial_sums)
    return network_average(z, np.ones(z.shape, dtype=bool))


def _lag_features(args: tuple[int, int, float, int, int, int]) -> tuple[Array, Array]:
    n_seconds, n_eggs, theta, lag, seed, depth = args
    if theta == 0.0:
        trial_sums = BinomialNullGenerator().generate(n_seconds, n_eggs, seed=seed)
    else:
        trial_sums = _lag_only_trial_sums(n_seconds, n_eggs, lag=lag, theta=theta, seed=seed)
    net = _net_z(trial_sums)
    return (
        current_subpath_expected_signature(net, tau=3, depth=depth),
        fixed_subpath_expected_signature(net, tau=3, depth=depth),
    )


def run_lag(
    n: int,
    *,
    n_eggs: int,
    t_seconds: int,
    theta: float,
    n_perm: int,
    workers: int,
    depth: int,
) -> None:
    """Two-sample power against lag-k-only processes, both constructions."""
    print(
        f"tau_s=3, L={depth}, N={n_eggs}, T={t_seconds}, theta={theta}, {n} windows/group, B={n_perm}\n"
    )
    print(f"{'process':<26}{'current (2 incr)':>20}{'fixed (3 incr)':>18}")
    for label, lag in (
        ("lag-1 only (control)", 1),
        ("lag-2 only", 2),
        ("lag-3 only", 3),
    ):
        jobs_alt = [
            (t_seconds, n_eggs, theta, lag, 41_000_000 + lag * 500_000 + i, depth) for i in range(n)
        ]
        jobs_null = [
            (t_seconds, n_eggs, 0.0, lag, 42_000_000 + lag * 500_000 + i, depth) for i in range(n)
        ]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            alt = list(pool.map(_lag_features, jobs_alt, chunksize=4))
            nul = list(pool.map(_lag_features, jobs_null, chunksize=4))
        cells = []
        for arm in (0, 1):
            feats_alt = np.vstack([a[arm] for a in alt])
            feats_null = np.vstack([b[arm] for b in nul])
            res = permutation_test(feats_alt, feats_null, linear_mmd_squared, n_perm, seed=7)
            cells.append(f"p={res.p_value:.4f}")
        print(f"{label:<26}{cells[0]:>20}{cells[1]:>18}")
    print(
        "\nA sub-path with k increments spans lags 1..k-1. At tau_s = 3 the current"
        "\nconstruction has k = 2 (lag 1 only) and the fixed one k = 3 (lags 1-2); both"
        "\nare blind at lag 3. Pre-registration §7.8-A5 discloses blindness on (tau_s, T],"
        "\nwhich would claim lag 3 is covered at tau_s = 3 -- off by one even after the fix."
    )


# ---------------------------------------------------------------------------
# power: set-level Test A through the real calibration machinery
# ---------------------------------------------------------------------------

_ARM_SLOT = 11
C_GRID = (0.25, 0.5, 1.0)


def _patch_current() -> None:
    """Point the calibration engine at the frozen PRE-amendment construction.

    Explicit since 2026-08-25. The "current" arm used to leave the engine alone and pick up
    whatever ``event_set_calibration`` imported — which became the fixed construction on
    2026-08-19, making both arms identical and the comparison vacuous.

    The patch is on ``gcpsig.paths.features``, where ``stack_window_features`` looks the name
    up: the engine reads the §5.1 feature through that bridge since 2026-09-29 (review,
    controls/runners chunk 4, R1), and a patch on the engine's own module would reach nothing,
    making the two arms identical again.
    """
    import gcpsig.paths.features as features

    features.subpath_expected_signature = current_subpath_expected_signature


def _patch_fixed() -> None:
    import gcpsig.paths.features as features

    features.subpath_expected_signature = fixed_subpath_expected_signature


def _replicate_ps(spec: _ReplicateSpec) -> dict[str, float]:
    res = _run_replicate_level(spec)
    return {str(c): res.p_value_at_c(c) for c in C_GRID}


def run_power(
    *,
    n_replicates: int,
    n_perm: int,
    workers: int,
    m_events: int,
    n_eggs: int,
    t_seconds: int,
) -> None:
    """Set-level power at the §6.8.7 anchor, current vs fixed, on identical seeds."""
    rho_w = rho_window_equivalent(n_eggs, float(t_seconds))
    print(
        f"set-level Test A, tau_s=3, L=5, N={n_eggs}, T={t_seconds}, "
        f"M={m_events} events 10:1, B={n_perm}, n={n_replicates}/cell"
    )
    print(f"anchor rho_w({n_eggs}, {t_seconds}) = {rho_w:.4e}\n")
    print(
        f"{'rho':<14}{'construction':<16}" + "".join(f"{'power c=' + str(c):>16}" for c in C_GRID)
    )
    for label, rho in (("rho_w", rho_w), ("0 (type I)", 0.0)):
        for arm, init in (("current", _patch_current), ("fixed", _patch_fixed)):
            specs = [
                _ReplicateSpec(
                    master_seed=20_260_819,
                    arm=_ARM_SLOT,
                    rho=rho,
                    c_phi=1.0,
                    replicate=r,
                    m_events=m_events,
                    n_baseline_per_event=10,
                    T_seconds=t_seconds,
                    n_eggs=n_eggs,
                    depth=5,
                    B=n_perm,
                    chunk_size=500,
                    with_phase5=False,
                    sub_window_tau=3,
                )
                for r in range(n_replicates)
            ]
            t0 = time.time()
            with ProcessPoolExecutor(max_workers=workers, initializer=init) as pool:
                rows = list(pool.map(_replicate_ps, specs))
            powers = "".join(
                f"{float(np.mean([r[str(c)] < 0.05 for r in rows])):>16.3f}" for c in C_GRID
            )
            print(f"{label:<14}{arm:<16}{powers}   [{time.time() - t0:.0f}s]")


def main() -> None:
    """Parse arguments and dispatch to the requested mode."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("invariance")
    p_lag = sub.add_parser("lag")
    p_lag.add_argument("--n", type=int, default=400)
    p_lag.add_argument("--n-eggs", type=int, default=30)
    p_lag.add_argument("--T-seconds", type=int, default=900)
    p_lag.add_argument("--theta", type=float, default=0.30)
    p_lag.add_argument("-B", type=int, default=2000)
    p_lag.add_argument("--workers", type=int, default=5)
    p_lag.add_argument("--depth", type=int, default=5)
    p_pow = sub.add_parser("power")
    p_pow.add_argument("--n-replicates", type=int, default=50)
    p_pow.add_argument("-B", type=int, default=2000)
    p_pow.add_argument("--workers", type=int, default=5)
    p_pow.add_argument("--m-events", type=int, default=450)
    p_pow.add_argument("--n-eggs", type=int, default=30)
    p_pow.add_argument("--T-seconds", type=int, default=900)
    args = parser.parse_args()

    if args.mode == "invariance":
        run_invariance()
    elif args.mode == "lag":
        run_lag(
            args.n,
            n_eggs=args.n_eggs,
            t_seconds=args.T_seconds,
            theta=args.theta,
            n_perm=args.B,
            workers=args.workers,
            depth=args.depth,
        )
    else:
        run_power(
            n_replicates=args.n_replicates,
            n_perm=args.B,
            workers=args.workers,
            m_events=args.m_events,
            n_eggs=args.n_eggs,
            t_seconds=args.T_seconds,
        )


if __name__ == "__main__":
    main()
