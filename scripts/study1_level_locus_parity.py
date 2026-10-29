"""§7.6 level-locus measurements of 2026-09-17: sign-flip parity, push size, and the XOR mask.

Produced every number in ``docs/phase6_diagnostics.md`` 2026-09-17, its second entry and
2026-09-18 (third entry). Five subcommands, all synthetic, no real-archive data: ``xor``,
``profiles``, ``harness``, ``persistence`` and ``lag``.

**Runs at.** The records in ``results/level_locus_parity_2026-09-17/`` were written with this
script as committed at ``eb52241`` (``xor``, ``profiles``, ``harness``), ``ae47c0c``
(``persistence``) and ``9eede70`` (``lag``); written before each commit, they name none. Since
``638d315`` (amendment 2026-10-01, third entry, C7) generator (i)'s trial variance is
1 − δ²/200, not 1 − δ²/8, and the records were not regenerated. At HEAD ``xor`` reproduces its
record exactly. In ``profiles`` the push cells' odd shares differ by at most 0.0013, their level
shares by at most 0.0023 (at 0.5σ) and their expected MMD² by up to 2.4 % (at 1σ); ``persistence``
and ``lag`` differ by at most 0.0009 (π 0.66759 → 0.66670); no region classification changes.
``d_eq`` in ``_moment_effects`` is the superseded model's value (HEAD's ``profiles`` gives 0.012741007), so a
``persistence`` or ``lag`` re-run at HEAD mixes the two models unless it takes HEAD's. *(Added
2026-10-23, the ``scripts/`` round, chunk 4a, lens 2, C6: this said the script reproduces every
number of 2026-09-17 with three subcommands.)*

``xor``
    Bit-level simulation of the XOR mask (proposal §3.6): a shared tilt on each egg's raw bits,
    acting before or after the mask, held steady, changed every second, or changed every bit.
    Pure NumPy — independent of every ``gcpsig`` module, so it is a check on the §3.6 argument
    rather than on the project's code.

``profiles``
    Population (expected-value) Test-B quantities under the canonical §5.1 feature map
    (:func:`gcpsig.paths.features.subpath_expected_signature`), by common-random-number Monte
    Carlo over ``K`` sub-paths. For the unbiased linear-kernel estimator on i.i.d. windows
    ``E[MMD²_(n)] = ‖c^n (E₁[S_n] − E₀[S_n])‖²`` exactly, so every expected share is a function of
    the mean feature displacement alone. A sign-mixed shift here has independent signs; a balanced
    half-up, half-down set is not i.i.d., and its odd part gains −‖a_odd‖²/(n − 1) (amendment
    2026-10-01, third entry, C2; at the harness's n = 450 the netvar-matched push reads 9.0× ρ*,
    not 10.5×: chunk 4a, lens 2, C5). Reports the level-share profile and the **odd-word share**
    (the part of the expected MMD² carried by coordinates that flip sign under ``z → −z``) for a
    consistent network mean shift across sizes, for generator (ii) coherence, and for a
    sign-mixed shift (each window pushed up or down by an independent fair sign); the two
    "GCP-scale" push sizes; the mixed-shift size whose expected MMD² equals coherence at ρ*; and
    the level-2 contrast between the squared 3-second displacement and the sum of squared steps.

``harness``
    The same questions through the real entry points: ``scripts/study1_level_share_directional.py``
    (whose ``_run_cell`` produced the §7.6 cuts) for push sizes down to GCP scale, and
    :func:`~gcpsig.supervised.test_a.run_test_a_on_features` /
    :func:`~gcpsig.supervised.test_b.run_test_b_on_features` for a sign-mixed push at the
    netvar-matched size against coherence at ρ_w. Geometry 450 event / 1,500 baseline windows —
    production uses 4,500 baselines; expected shares do not depend on the count, only their noise
    and Test A's power do. B = 200 (Test A) / 100 (Test B): a p-value resolution of 1/201 is
    enough to read rejection at α = 0.05, and shares are permutation-independent.

``persistence`` (added for ``docs/phase6_diagnostics.md`` 2026-09-17, second entry)
    The level-2 persistence share π — the fraction of the level-2 second-moment excess carried by
    cross-second products rather than by fresh-each-second variance — for every effect the
    correlation-branch amendment turns on: its exact per-path identities, exact values from the
    effect's covariances, a common-random-number simulation check (K sub-paths), the expected
    level profile, and a Gaussian-approximation rate at which the plug-in estimate reaches 0.5 at
    the production geometry.

Usage::

    uv run python scripts/study1_level_locus_parity.py xor
    uv run python scripts/study1_level_locus_parity.py profiles --k 300000
    uv run python scripts/study1_level_locus_parity.py harness --workers 5
    uv run python scripts/study1_level_locus_parity.py persistence --k 300000
    uv run python scripts/study1_level_locus_parity.py lag
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import GCP_ANCHOR_Z0, rho_window_equivalent
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.test_a import run_test_a_on_features
from gcpsig.supervised.test_b import run_test_b_on_features

sys.path.insert(0, str(Path(__file__).resolve().parent))
import study1_level_share_directional as harness

OUT_DIR = Path("results/level_locus_parity_2026-09-17")

N_EGGS = 30
T_WINDOW = 900
TAU = 3
DEPTH = 5
C_LOCKED = 0.5
#: Mean per-event Z of the GCP formal result (Bancel 2015; `docs/pre_registration.md` §6.8.7): the
#: anchor's, re-typed as 0.334 until 2026-10-30 (the ``controls/`` round, chunk 1, lens 5, R4).
Z0 = GCP_ANCHOR_Z0
#: 80%-power crossing of the §6.8.7 set-level curve, provisional pre-lock (2026-08-24 re-run).
RHO_STAR = 4.11e-4
#: Seed shared by the xor and profiles subcommands.
SEED = 20260917

WHY_B_LOW = (
    "measurement for docs/phase6_diagnostics.md 2026-09-17: shares are permutation-independent "
    "and Test A is read only for rejection at alpha = 0.05; not a pre-registered test"
)


def delta_mean_z_matched() -> float:
    """Per-egg push (σ) whose 900-s window mean z equals Z0: √N·δ·√T = Z0."""
    return float(Z0 / (np.sqrt(N_EGGS) * np.sqrt(T_WINDOW)))


def delta_netvar_matched() -> float:
    """Per-egg push (σ) whose 900-s window netvar Z equals Z0.

    The GCP's per-event Z is a netvar statistic, Σ_t (Z_net² − 1)/√(2T). A network drift m adds
    m² per second, so m²·√(T/2) = Z0 — the same relation ρ_w solves with (N−1)ρ in place of m².
    """
    m_squared = Z0 / np.sqrt(T_WINDOW / 2)
    return float(np.sqrt(m_squared) / np.sqrt(N_EGGS))


# --------------------------------------------------------------------------------------- xor


def _xor_run(
    rng: np.random.Generator,
    mask: npt.NDArray[np.uint8],
    kind: str,
    where: str,
    *,
    n_trials: int,
) -> dict[str, float]:
    n_eggs, n_bits = mask.shape
    sums = np.empty((n_trials, n_eggs))
    for start in range(0, n_trials, 500):
        n = min(500, n_trials - start)
        if kind == "steady":
            eps = np.full((n, 1, 1), 0.01)
        elif kind == "per_second":
            eps = rng.normal(0, 0.02, size=(n, 1, 1))
        elif kind == "per_bit":
            eps = rng.normal(0, 0.10, size=(n, 1, n_bits))
        else:
            eps = np.zeros((n, 1, 1))
        p = np.clip(0.5 + eps, 0, 1)
        u = rng.random((n, n_eggs, n_bits))
        if where == "before":
            out = (u < p).astype(np.uint8) ^ mask[None]
        else:
            # The influence acts on the recorded bit: an output bit drawn with success
            # probability p, which is what biasing the already-masked stream means in law.
            out = (u < p).astype(np.uint8)
        sums[start : start + n] = out.sum(axis=2)
    z = (sums - n_bits / 2) / np.sqrt(n_bits / 4)
    corr = np.corrcoef(z, rowvar=False)
    phase = mask[:, 0].astype(int)
    agree = np.where(phase[:, None] == phase[None, :], 1.0, -1.0)
    iu = np.triu_indices(n_eggs, 1)
    znet = z.sum(axis=1) / np.sqrt(n_eggs)
    return {
        "mean_z": float(z.mean()),
        "mean_pair_corr": float(corr[iu].mean()),
        "mask_signed_pair_corr": float((corr * agree)[iu].mean()),
        "netvar_excess": float((znet**2).mean() - 1),
    }


def cmd_xor(args: argparse.Namespace) -> dict[str, Any]:
    """Simulate the XOR mask at the bit level (see the module docstring)."""
    n_bits, n_trials = 200, 6000
    rng = np.random.default_rng(SEED)
    phase = np.array([0] * (N_EGGS // 2) + [1] * (N_EGGS - N_EGGS // 2))
    j = np.arange(n_bits)
    mask = ((j[None, :] + phase[:, None]) % 2).astype(np.uint8)
    rows = []
    for kind, where in (
        ("null", "before"),
        ("steady", "before"),
        ("steady", "after"),
        ("per_second", "before"),
        ("per_second", "after"),
        ("per_bit", "before"),
        ("per_bit", "after"),
    ):
        r = _xor_run(rng, mask, kind, where, n_trials=n_trials)
        rows.append({"influence": kind, "acts": where, **r})
        print(
            f"{kind:<11} {where:<7} mean z {r['mean_z']:+.4f}  pair r {r['mean_pair_corr']:+.4f}  "
            f"mask-signed r {r['mask_signed_pair_corr']:+.4f}  netvar excess {r['netvar_excess']:+.4f}",
            flush=True,
        )
    theory = {
        "steady_after_mean_z": 200 * 0.01 / np.sqrt(50),
        "per_second_after_pair_corr": (800 * 0.02**2) / (1 - 4 * 0.02**2 + 800 * 0.02**2),
        "per_bit_mask_signed_corr": 4 * 0.1**2,
        "per_bit_after_netvar_excess": 4 * 0.1**2 * (N_EGGS - 1),
    }
    return {
        "n_eggs": N_EGGS,
        "bits_per_trial": n_bits,
        "n_trials": n_trials,
        "seed": SEED,
        "mask": "alternating, 15 eggs per phase",
        "rows": rows,
        "theory": theory,
        "se_null": {
            "mean_z": 1 / np.sqrt(N_EGGS * n_trials),
            "netvar_excess": np.sqrt(2 / n_trials),
        },
    }


# ---------------------------------------------------------------------------------- profiles

_Z: npt.NDArray[np.float64] | None = None


def _init_worker(z: npt.NDArray[np.float64]) -> None:
    global _Z
    _Z = z


def _mean_feature(job: tuple[str, float, float]) -> npt.NDArray[np.float64]:
    """Mean sub-path feature of a transformed copy of the shared draw.

    ``("gauss", scale, shift)``: an i.i.d. network series N(shift, scale²) — coherence, variance
    inflation, a shift, or both. ``("ar", phi, _)``: a stationary AR(1) series with unit variance
    and lag-1 correlation ``phi``, driven by the same innovations.
    """
    kind, a, b = job
    assert _Z is not None
    if kind == "ar":
        x = np.empty_like(_Z)
        x[0] = _Z[0]
        innovation = np.sqrt(1 - a * a)
        for t in range(1, x.shape[0]):
            x[t] = a * x[t - 1] + innovation * _Z[t]
        return subpath_expected_signature(x, tau=TAU, depth=DEPTH)
    return subpath_expected_signature(a * _Z + b, tau=TAU, depth=DEPTH)


def _level_slices() -> list[slice]:
    out, start = [], 0
    for n in range(1, DEPTH + 1):
        out.append(slice(start, start + 4**n))
        start += 4**n
    return out


def _odd_mask(rng: np.random.Generator) -> npt.NDArray[np.bool_]:
    """Read word parity off the implementation: f(−z) = D·f(z), D = diag(±1)."""
    probe = rng.standard_normal(TAU)
    fp = subpath_expected_signature(probe, tau=TAU, depth=DEPTH)
    fm = subpath_expected_signature(-probe, tau=TAU, depth=DEPTH)
    if np.any(fp == 0) or not np.allclose(np.abs(fm), np.abs(fp), rtol=0, atol=1e-12):
        raise RuntimeError("feature map is not sign-equivariant on the probe")
    return np.asarray(fm * fp < 0)


def _weighted(
    dv: npt.NDArray[np.float64], sl: list[slice], c: float, mask: Any = None
) -> list[float]:
    out = []
    for n, s in enumerate(sl, start=1):
        x = dv[s] if mask is None else dv[s][mask[s]]
        out.append(c ** (2 * n) * float(np.sum(x**2)))
    return out


def _region_2026_08_24(shares: list[float]) -> str:
    """§7.6 as written since 2026-08-24, at c = 0.5."""
    if shares[1] >= 0.25 and shares[4] <= 0.15:
        return "correlation"
    if shares[4] >= 0.45 and shares[1] <= 0.10:
        return "directional"
    return "neither"


def cmd_profiles(args: argparse.Namespace) -> dict[str, Any]:
    """Compute population Test-B profiles and odd-word shares (see the module docstring)."""
    k = int(args.k)
    rng = np.random.default_rng(SEED)
    z = rng.standard_normal(TAU * k)
    odd = _odd_mask(rng)
    sl = _level_slices()
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_WINDOW)))
    d_z, d_nv = delta_mean_z_matched(), delta_netvar_matched()
    push_grid = {
        "mean_z_matched": d_z,
        "0.01": 0.01,
        "0.03": 0.03,
        "netvar_matched": d_nv,
        "0.05": 0.05,
        "0.1": 0.1,
        "0.2": 0.2,
        "0.25": 0.25,
        "0.3": 0.3,
        "0.35": 0.35,
        "0.4": 0.4,
        "0.5": 0.5,
        "1.0": 1.0,
    }
    mixed_equiv_refs = (0.005, 0.01, 0.015, 0.02)
    mixture_shifts = (0.005, 0.0065, 0.008, 0.012)
    jobs: dict[str, tuple[str, float, float]] = {"base": ("gauss", 1.0, 0.0)}
    for label, rho in (("rho_star", RHO_STAR), ("rho_w", rho_w), ("5rho_w", 5 * rho_w)):
        jobs[f"coh_{label}"] = ("gauss", float(np.sqrt(1 + (N_EGGS - 1) * rho)), 0.0)
    for d in list(push_grid.values()) + list(mixed_equiv_refs):
        # generator (i) is binomial: p = 0.5 + δ√50/200 lowers the trial variance to 1 − δ²/200
        # (200·(¼ − Δp²) over 50). This said 1 − δ²/8, 25× too large (review, chunk 5, claims C7).
        v, m = 1 - d**2 / 200, float(np.sqrt(N_EGGS) * d)
        jobs[f"push+_{d!r}"] = ("gauss", float(np.sqrt(v)), m)
        jobs[f"push-_{d!r}"] = ("gauss", float(np.sqrt(v)), -m)
    # The other direction-free generators the verification uses, and its mixtures: coherence at
    # 5·rho_w (Gaussian, so no binomial variance loss) plus a shift.
    jobs["variance_inflation_1.03"] = ("gauss", float(np.sqrt(1.03)), 0.0)
    jobs["temporal_ar_0.02"] = ("ar", 0.02, 0.0)
    for d in mixture_shifts:
        jobs[f"mix_{d!r}"] = (
            "gauss",
            float(np.sqrt(1 + (N_EGGS - 1) * 5 * rho_w)),
            float(np.sqrt(N_EGGS) * d),
        )
    keys = list(jobs)
    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=_init_worker, initargs=(z,)
    ) as ex:
        feats = dict(zip(keys, ex.map(_mean_feature, [jobs[key] for key in keys]), strict=True))
    base = feats["base"]

    def summarise(dv: npt.NDArray[np.float64]) -> dict[str, Any]:
        w = _weighted(dv, sl, C_LOCKED)
        w_odd = _weighted(dv, sl, C_LOCKED, odd)
        w1 = _weighted(dv, sl, 1.0)
        w1_odd = _weighted(dv, sl, 1.0, odd)
        shares = [x / sum(w) for x in w]
        return {
            "expected_mmd2_c05": sum(w),
            "shares_c05": shares,
            "shares_c1": [x / sum(w1) for x in w1],
            "odd_share_c05": sum(w_odd) / sum(w),
            "odd_share_c1": sum(w1_odd) / sum(w1),
            "odd_fraction_by_level": [a / b for a, b in zip(w_odd, w, strict=True)],
            "region_2026_08_24": _region_2026_08_24(shares),
        }

    out: dict[str, Any] = {
        "k_subpaths": k,
        "seed": SEED,
        "words_odd_even_by_level": [[int(odd[s].sum()), int((~odd[s]).sum())] for s in sl],
        "rho_w": rho_w,
        "rho_star": RHO_STAR,
        "delta_mean_z_matched": d_z,
        "delta_netvar_matched": d_nv,
        "netvar_excess_per_second": {
            "coherence_rho_w": (N_EGGS - 1) * rho_w,
            "push_netvar_matched": N_EGGS * d_nv**2,
        },
        "coherence": {},
        "push": {},
        "mixed": {},
    }
    for label in ("rho_star", "rho_w", "5rho_w"):
        dv = feats[f"coh_{label}"] - base
        out["coherence"][label] = summarise(dv) | {
            "max_abs_odd_displacement": float(np.abs(dv[odd]).max()),
            "max_abs_even_displacement": float(np.abs(dv[~odd]).max()),
        }
    for name, d in push_grid.items():
        plus, minus = feats[f"push+_{d!r}"], feats[f"push-_{d!r}"]
        out["push"][name] = {
            "delta": d,
            "window_mean_z": d * np.sqrt(N_EGGS) * np.sqrt(T_WINDOW),
        } | summarise(plus - base)
        out["mixed"][name] = {"delta": d} | summarise(0.5 * (plus + minus) - base)
    t_star = out["coherence"]["rho_star"]["expected_mmd2_c05"]
    t_rho_w = out["coherence"]["rho_w"]["expected_mmd2_c05"]
    out["other_direction_free"] = {}
    for label in ("variance_inflation_1.03", "temporal_ar_0.02"):
        r = summarise(feats[label] - base)
        out["other_direction_free"][label] = r | {
            "times_rho_w": r["expected_mmd2_c05"] / t_rho_w,
            "times_rho_star": r["expected_mmd2_c05"] / t_star,
        }
    out["mixtures_5rho_w_plus_shift"] = {}
    for d in mixture_shifts:
        r = summarise(feats[f"mix_{d!r}"] - base)
        both = r["region_2026_08_24"] == "correlation" and r["odd_share_c05"] >= 0.5
        out["mixtures_5rho_w_plus_shift"][repr(d)] = r | {"both_regions": both}
    for label in out["push"]:
        out["push"][label]["times_rho_star"] = out["push"][label]["expected_mmd2_c05"] / t_star
    implied = []
    for d in mixed_equiv_refs:
        mixed = 0.5 * (feats[f"push+_{d!r}"] + feats[f"push-_{d!r}"]) - base
        t_mixed = sum(_weighted(mixed, sl, C_LOCKED))
        implied.append(d * (t_star / t_mixed) ** 0.25)  # expected MMD² ∝ δ⁴ for a mixed push
    d_eq = float(np.mean(implied))
    out["mixed_equal_to_rho_star"] = {
        "implied_delta_by_reference": implied,
        "delta": d_eq,
        "window_mean_z": d_eq * np.sqrt(N_EGGS) * np.sqrt(T_WINDOW),
        "times_z0": d_eq * np.sqrt(N_EGGS) * np.sqrt(T_WINDOW) / Z0,
        "delta_netvar_matched_over_this": d_nv / d_eq,
    }

    # Level 2, words (i, j) at offset 4 + 4i + j; channels 0 τ_lead, 1 S_lead, 2 τ_lag, 3 S_lag.
    # S_lead S_lead = D²/2 (squared 3-second displacement); S_lead S_lag − S_lag S_lead = Q
    # (sum of squared steps — the lead-lag area identity).
    def level2_contrast(dv: npt.NDArray[np.float64]) -> dict[str, float]:
        sym = float(dv[4 + 4 * 1 + 1])
        area = float(dv[4 + 4 * 1 + 3] - dv[4 + 4 * 3 + 1])
        return {"d_sym_DD_over_2": sym, "d_area_Q": area, "area_over_sym": area / sym}

    out["level2_contrast"] = {
        "coherence_5rho_w": level2_contrast(feats["coh_5rho_w"] - base),
        "mixed_push_0.03": level2_contrast(
            0.5 * (feats[f"push+_{0.03!r}"] + feats[f"push-_{0.03!r}"]) - base
        ),
    }
    out["level2_contrast"]["ratio_of_ratios"] = (
        out["level2_contrast"]["coherence_5rho_w"]["area_over_sym"]
        / out["level2_contrast"]["mixed_push_0.03"]["area_over_sym"]
    )
    _print_profiles(out)
    return out


def _print_profiles(out: dict[str, Any]) -> None:
    fmt = lambda xs: "[" + ", ".join(f"{x:.3f}" for x in xs) + "]"  # noqa: E731
    print(
        f"K={out['k_subpaths']}  rho_w={out['rho_w']:.4e}  words odd/even {out['words_odd_even_by_level']}"
    )
    print(
        f"delta mean-z matched {out['delta_mean_z_matched']:.5f}; netvar matched {out['delta_netvar_matched']:.5f}"
    )
    for label, r in out["coherence"].items():
        print(
            f"coherence {label:<8} E[MMD2]={r['expected_mmd2_c05']:.3e} shares {fmt(r['shares_c05'])} "
            f"O={r['odd_share_c05']:.2e} -> {r['region_2026_08_24']}"
        )
    for name in out["push"]:
        p, m = out["push"][name], out["mixed"][name]
        print(
            f"push {name:<15} d={p['delta']:.5f} zwin={p['window_mean_z']:7.2f} E={p['expected_mmd2_c05']:.3e} "
            f"shares {fmt(p['shares_c05'])} O={p['odd_share_c05']:.4f} (c=1 {p['odd_share_c1']:.4f}) -> "
            f"{p['region_2026_08_24']:<11} | mixed E={m['expected_mmd2_c05']:.3e} shares {fmt(m['shares_c05'])} "
            f"O={m['odd_share_c05']:.1e} -> {m['region_2026_08_24']}"
        )
    print("mixed equal to rho*:", json.dumps(out["mixed_equal_to_rho_star"]))
    for label, r in out["other_direction_free"].items():
        print(
            f"{label:<26} {r['times_rho_w']:.2f}x rho_w shares {fmt(r['shares_c05'])} "
            f"O={r['odd_share_c05']:.1e} -> {r['region_2026_08_24']}"
        )
    for d, r in out["mixtures_5rho_w_plus_shift"].items():
        print(
            f"5rho_w + shift {d:<7} shares {fmt(r['shares_c05'])} O={r['odd_share_c05']:.3f} "
            f"old -> {r['region_2026_08_24']}; both regions {r['both_regions']}"
        )
    print("level-2 contrast:", json.dumps(out["level2_contrast"]))


# ----------------------------------------------------------------------------------- harness


def _mixed_power_one(args: tuple[str, int, int, int]) -> dict[str, Any]:
    cell, i, n_event, n_baseline = args
    ss = np.random.SeedSequence([RNG_SEED, harness._label_seed(cell), i])
    a, b, c, t = ss.spawn(4)
    d_nv = delta_netvar_matched()
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_WINDOW)))
    if cell == "mixed_push_delta_nv":
        ev = np.vstack(
            [
                harness._subpath_features(
                    injection="mean_shift", magnitude=d_nv, n_windows=n_event // 2, seed_seq=a
                ),
                harness._subpath_features(
                    injection="mean_shift", magnitude=-d_nv, n_windows=n_event // 2, seed_seq=b
                ),
            ]
        )
        bl = harness._subpath_features(
            injection="mean_shift", magnitude=0.0, n_windows=n_baseline, seed_seq=c
        )
    else:
        ev = harness._subpath_features(
            injection="inter_egg_correlation", magnitude=rho_w, n_windows=n_event, seed_seq=a
        )
        bl = harness._subpath_features(
            injection="inter_egg_correlation", magnitude=0.0, n_windows=n_baseline, seed_seq=c
        )
    seed = int(t.generate_state(1, dtype=np.uint32)[0])
    ra = run_test_a_on_features(
        ev,
        bl,
        depth=DEPTH,
        T_seconds=T_WINDOW,
        c_phi=C_LOCKED,
        kernel="linear",
        B=200,
        seed=seed,
        exploratory_reason=WHY_B_LOW,
    )
    rb = run_test_b_on_features(
        ev,
        bl,
        depth=DEPTH,
        T_seconds=T_WINDOW,
        c_phi=C_LOCKED,
        B=100,
        seed=seed,
        n_channels=4,
        exploratory_reason=WHY_B_LOW,
    )
    shares = [rb.level_share[n] for n in range(1, DEPTH + 1)]
    return {
        "cell": cell,
        "replicate": i,
        "p_test_a": ra.p_value,
        "total": rb.total_mmd_squared,
        "shares": shares,
        "region_2026_08_24": _region_2026_08_24(shares)
        if rb.total_mmd_squared > 0
        else "degenerate",
    }


def cmd_harness(args: argparse.Namespace) -> dict[str, Any]:
    """Run the entry-point checks through the §7.6 harness and Tests A/B (see the module docstring)."""
    common = {"n_event": args.n_event, "n_baseline": args.n_baseline, "b": 100, "seed": RNG_SEED}
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_WINDOW)))
    cells = [
        harness._Cell("(i)push_0.5sigma_control", "mean_shift", 0.5, n_sim=6, **common),
        harness._Cell(
            "(ii)coherence_5x_rho_w_control", "inter_egg_correlation", 5 * rho_w, n_sim=12, **common
        ),
        harness._Cell(
            "(i)push_gcp_scale", "mean_shift", delta_mean_z_matched(), n_sim=20, **common
        ),
        harness._Cell("(i)push_0.01sigma", "mean_shift", 0.01, n_sim=20, **common),
        harness._Cell("(i)push_0.03sigma", "mean_shift", 0.03, n_sim=12, **common),
    ]
    out: dict[str, Any] = {
        "n_event": args.n_event,
        "n_baseline": args.n_baseline,
        "push_cells": [],
        "mixed_power": {},
    }
    for cell in cells:
        t0 = time.time()
        r = harness._run_cell(cell, args.workers, emit_per_replicate=True)
        reps = r["per_replicate_c0.5"]
        regions = [
            _region_2026_08_24(x["shares"]) if x["total"] > 0 else "degenerate" for x in reps
        ]
        counts = {
            k: regions.count(k) for k in ("directional", "correlation", "neither", "degenerate")
        }
        print(
            f"{cell.label:<32} median c=0.5 {r['median_shares_c0.5']} regions {counts} [{time.time() - t0:.0f}s]",
            flush=True,
        )
        out["push_cells"].append(r | {"regions_c0.5": counts})
    work = [
        (cell, i, args.n_event, args.n_baseline)
        for cell in ("mixed_push_delta_nv", "coherence_rho_w")
        for i in range(20)
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(_mixed_power_one, work))
    for cell in ("mixed_push_delta_nv", "coherence_rho_w"):
        rs = [x for x in rows if x["cell"] == cell]
        summary = {
            "test_a_rejects_at_0.05": sum(x["p_test_a"] <= 0.05 for x in rs),
            "n": len(rs),
            "median_p_test_a": float(np.median([x["p_test_a"] for x in rs])),
            "median_shares_c05": np.median([x["shares"] for x in rs], axis=0).tolist(),
            "regions": {
                k: sum(x["region_2026_08_24"] == k for x in rs)
                for k in ("correlation", "directional", "neither", "degenerate")
            },
            "median_total": float(np.median([x["total"] for x in rs])),
            "replicates": rs,
        }
        print(
            f"{cell:<22} Test A rejects {summary['test_a_rejects_at_0.05']}/{summary['n']}; "
            f"median shares {np.round(summary['median_shares_c05'], 3)}; regions {summary['regions']}",
            flush=True,
        )
        out["mixed_power"][cell] = summary
    return out


# ------------------------------------------------------------------------------ persistence

#: Level-2 words of the flat §5.1 signature (channels 0 τ_lead, 1 S_lead, 2 τ_lag, 3 S_lag).
#: Per sub-path with steps x_1..x_τ: S^{lead,lead} = D²/2 with D = Σx; S^{lag,lead} = Σ_{i<j} x_i x_j;
#: S^{lead,lag} − S^{lag,lead} = Q = Σ x_i² (the lead-lag area identity).
W_LEAD_LEAD = 4 + 4 * 1 + 1
W_LEAD_LAG = 4 + 4 * 1 + 3
W_LAG_LEAD = 4 + 4 * 3 + 1


def _persistence_of(dv: npt.NDArray[np.float64]) -> dict[str, float]:
    """Return p = 2·Δ(cross-second products), q = Δ(sum of squared steps), π = |p|/(|p|+|q|)."""
    p = 2.0 * float(dv[W_LAG_LEAD])
    q = float(dv[W_LEAD_LAG] - dv[W_LAG_LEAD])
    return {"p": p, "q": q, "pi": abs(p) / (abs(p) + abs(q))}


def _analytic(var_excess: float, gamma1: float, gamma2: float) -> dict[str, float]:
    """Exact p, q, π for a stationary effect on the network series at τ_s = 3.

    q = 3·(per-second variance excess); p = 2·(2γ₁ + γ₂) — two lag-1 pairs and one lag-2 pair.
    """
    p = 2.0 * (2.0 * gamma1 + gamma2)
    q = 3.0 * var_excess
    return {"p": p, "q": q, "pi": abs(p) / (abs(p) + abs(q))}


def _factor_ar_series(rho: float, phi: float) -> npt.NDArray[np.float64]:
    """Network series of generator (ii) with an AR(1) common factor: √(1−ρ)·e + √(Nρ)·g."""
    assert _Z is not None
    g_innov = np.random.default_rng(SEED + 1).standard_normal(_Z.shape[0])
    g = np.empty_like(g_innov)
    g[0] = g_innov[0]
    c = np.sqrt(1 - phi * phi)
    for t in range(1, g.shape[0]):
        g[t] = phi * g[t - 1] + c * g_innov[t]
    return np.sqrt(1 - rho) * _Z + np.sqrt(N_EGGS * rho) * g


def _persistence_job(job: tuple[str, float, float]) -> npt.NDArray[np.float64]:
    kind, a, b = job
    if kind == "factor_ar":
        assert _Z is not None
        return subpath_expected_signature(_factor_ar_series(a, b), tau=TAU, depth=DEPTH)
    return _mean_feature((kind, a, b))


Job = tuple[str, float, float]


def _moment_effects() -> dict[str, tuple[tuple[float, float, float], list[Job]]]:
    """Every effect the §7.6 amendments and the §7.8-C2 lag reading are measured on.

    For each: the exact ``(variance excess, γ₁, γ₂)`` of the network series — the per-second
    variance excess and the lag-1 and lag-2 autocovariance excesses — and the common-random-number
    jobs that simulate it. Shared by ``persistence`` (added 2026-09-17) and ``lag`` (2026-09-18),
    so the two read the same effects by construction.
    """
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_WINDOW)))
    a_w = (N_EGGS - 1) * rho_w
    d_nv = delta_netvar_matched()
    d_eq = 0.012750415324899803  # mixed shift matching coherence at rho* (profiles, 2026-09-17)
    effects: dict[str, tuple[tuple[float, float, float], list[Job]]] = {}

    def push_moments(d: float) -> tuple[float, float, float]:
        m2 = N_EGGS * d * d
        return m2 - d * d / 200, m2, m2  # variance excess (binomial loss), gamma1, gamma2

    def add(name: str, moments: tuple[float, float, float], jobs: list[Job]) -> None:
        effects[name] = (moments, jobs)

    for label, rho in (("rho_star", RHO_STAR), ("rho_w", rho_w), ("5rho_w", 5 * rho_w)):
        a = (N_EGGS - 1) * rho
        add(f"coherence_{label}", (a, 0.0, 0.0), [("gauss", float(np.sqrt(1 + a)), 0.0)])
    add("variance_inflation_1.03", (0.03, 0.0, 0.0), [("gauss", float(np.sqrt(1.03)), 0.0)])
    for name, d in (("mixed_push_netvar_matched", d_nv), ("mixed_push_rho_star_equivalent", d_eq)):
        s, m = float(np.sqrt(1 - d * d / 200)), float(np.sqrt(N_EGGS) * d)
        add(name, push_moments(d), [("gauss", s, m), ("gauss", s, -m)])
    s, m = float(np.sqrt(1 - d_nv * d_nv / 200)), float(np.sqrt(N_EGGS) * d_nv)
    add("consistent_push_netvar_matched", push_moments(d_nv), [("gauss", s, m)])
    for phi in (0.02, 0.2):
        add(f"temporal_ar_{phi}", (0.0, phi, phi * phi), [("ar", phi, 0.0)])
    for label, rho in (("rho_w", rho_w), ("5rho_w", 5 * rho_w)):
        a, nr = (N_EGGS - 1) * rho, N_EGGS * rho
        for phi in (0.2, 0.5, 0.9):
            add(
                f"coherence_{label}_factor_ar_{phi}",
                (a, nr * phi, nr * phi * phi),
                [("factor_ar", rho, phi)],
            )
    for label, frac in (("half", 0.5), ("equal", 1.0), ("double", 2.0)):
        m2 = frac * a_w
        m = float(np.sqrt(m2))
        add(
            f"coherence_rho_w_plus_mixed_push_{label}",
            (a_w + m2, m2, m2),
            [("gauss", float(np.sqrt(1 + a_w)), m), ("gauss", float(np.sqrt(1 + a_w)), -m)],
        )
    return effects


def cmd_persistence(args: argparse.Namespace) -> dict[str, Any]:
    """Level-2 persistence share: exact identities, exact values, simulation checks, coverage."""
    rng = np.random.default_rng(SEED)
    # 1. The per-path identities, on random sub-paths through the real lift and signature.
    worst = 0.0
    for _ in range(2000):
        x = rng.standard_normal(TAU)
        sig = subpath_expected_signature(x, tau=TAU, depth=DEPTH)
        d2, q_, cross = (
            float(x.sum() ** 2),
            float((x**2).sum()),
            float(x[0] * x[1] + x[0] * x[2] + x[1] * x[2]),
        )
        worst = max(
            worst,
            abs(sig[W_LEAD_LEAD] - d2 / 2),
            abs(sig[W_LAG_LEAD] - cross),
            abs(sig[W_LEAD_LAG] - sig[W_LAG_LEAD] - q_),
        )
    k = int(args.k)
    z = np.random.default_rng(SEED).standard_normal(TAU * k)
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_WINDOW)))
    a_w = (N_EGGS - 1) * rho_w
    boundary_phi = float(-1 + np.sqrt(1 + 1.5 * (N_EGGS - 1) / N_EGGS))
    effects = {name: (_analytic(*m), jobs) for name, (m, jobs) in _moment_effects().items()}
    all_jobs = sorted({j for _, jobs in effects.values() for j in jobs} | {("gauss", 1.0, 0.0)})
    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=_init_worker, initargs=(z,)
    ) as ex:
        feats = dict(zip(all_jobs, ex.map(_persistence_job, all_jobs), strict=True))
    base = feats[("gauss", 1.0, 0.0)]
    sl = _level_slices()
    # Production-geometry standard errors of the plug-in p and q, Gaussian null: per sub-path
    # Var(Σ_{i<j} x_i x_j) = 3 and Var(Σ x_i²) = 6; each window averages 300 sub-paths.
    n_sub = T_WINDOW // TAU
    se_p = float(2 * np.sqrt(3 / n_sub * (1 / 450 + 1 / 4500)))
    se_q = float(np.sqrt(6 / n_sub * (1 / 450 + 1 / 4500)))
    draws = np.random.default_rng(SEED + 2).standard_normal((1_000_000, 2))
    out: dict[str, Any] = {
        "identity_max_error": worst,
        "k_subpaths": k,
        "a_w": a_w,
        "boundary_factor_phi": boundary_phi,
        "se_p_production": se_p,
        "se_q_production": se_q,
        "effects": {},
    }
    for name, (analytic, jobs) in effects.items():
        dv = np.mean([feats[j] for j in jobs], axis=0) - base
        w = _weighted(dv, sl, C_LOCKED)
        shares = [x / sum(w) for x in w]
        simulated = _persistence_of(dv)
        # Gaussian-approximation rate at which the plug-in π̂ reaches 0.5 at production geometry.
        p_hat = analytic["p"] + se_p * draws[:, 0]
        q_hat = analytic["q"] + se_q * draws[:, 1]
        rate = float(np.mean(np.abs(p_hat) >= np.abs(q_hat)))
        out["effects"][name] = {
            "analytic": analytic,
            "simulated": simulated,
            "shares_c05": shares,
            "region_2026_08_24": _region_2026_08_24(shares),
            "predicted_rate_pi_at_least_half": rate,
        }
        print(
            f"{name:<44} pi exact {analytic['pi']:.3f} sim {simulated['pi']:.3f} | "
            f"shares {np.array2string(np.array(shares), precision=3, floatmode='fixed')} "
            f"-> {_region_2026_08_24(shares):<11} | predicted P(pi_hat>=0.5) {rate:.4f}",
            flush=True,
        )
    print(
        f"identity max error {worst:.2e}; boundary factor phi {boundary_phi:.4f}; "
        f"SE p {se_p:.4f} q {se_q:.4f}"
    )
    return out


# ---------------------------------------------------------------------------------------- lag

#: Pair moments of a 3-step sub-path, in the order the library readout uses.
PAIRS = ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))


def _pair_design(tau: int, depth: int) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.int64]]:
    """Return the quadratic-word design over the pair moments, and each row's signature level.

    Built here by polarisation from the feature map — independently of
    ``gcpsig.paths.features.pair_moment_readout``, so the ranks recorded are not the library
    readout's own.
    """
    counts = []
    levels = []
    for level in range(1, depth + 1):
        index = np.arange(4**level)
        k = np.zeros(4**level, dtype=np.int64)
        for _ in range(level):
            k += np.isin(index % 4, (1, 3))
            index //= 4
        counts.append(k)
        levels.append(np.full(4**level, level))
    quad = np.concatenate(counts) == 2
    level_of = np.concatenate(levels)[quad]

    def feature(x: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        return np.asarray(subpath_expected_signature(x, tau=tau, depth=depth)[quad])

    pairs = [(i, i) for i in range(tau)] + [(i, j) for i in range(tau) for j in range(i + 1, tau)]
    e = np.eye(tau)
    single = [feature(e[i]) for i in range(tau)]
    cols = [single[i] if i == j else feature(e[i] + e[j]) - single[i] - single[j] for i, j in pairs]
    return np.stack(cols, axis=1), level_of


def cmd_lag(args: argparse.Namespace) -> dict[str, Any]:
    """Lag structure of the quadratic coordinates: ranks, exact recovery, SEs, predicted readings."""
    from gcpsig.controls.runners.level_locus_verification import (
        baseline_trial_sums,
        window_features,
    )
    from gcpsig.paths.features import lag_moment_readout, pair_moment_readout

    out: dict[str, Any] = {}
    # 1. What each level can see, over the six pair moments of a 3-step sub-path.
    design, level_of = _pair_design(TAU, DEPTH)
    stationary = np.stack(
        [design[:, :3].sum(axis=1), design[:, 3] + design[:, 5], design[:, 4]], axis=1
    )
    ranks: dict[str, Any] = {}
    for name, rows in (
        ("level 2", level_of == 2),
        ("level 3", level_of == 3),
        ("levels 2-3", level_of <= 3),
        ("levels 2-4", level_of <= 4),
        ("levels 2-5", level_of <= 5),
    ):
        a, st = design[rows], stationary[rows]
        ranks[name] = {
            "rows": int(rows.sum()),
            "rank_of_6_moments": int(np.linalg.matrix_rank(a)),
            "rank_of_3_stationary": int(np.linalg.matrix_rank(st)),
        }
        print(
            f"{name:<11} rows {int(rows.sum()):3d}  rank {ranks[name]['rank_of_6_moments']}/6  "
            f"stationary rank {ranks[name]['rank_of_3_stationary']}/3",
            flush=True,
        )
    _, sv2, vt2 = np.linalg.svd(design[level_of == 2])
    visible = vt2[: int((sv2 > 1e-9).sum())]
    # Level 2 sees exactly span{Σ m_ii, Σ_{i<j} m_ij}: project those two onto its row space.
    totals = np.array([[1, 1, 1, 0, 0, 0], [0, 0, 0, 1, 1, 1]], dtype=np.float64)
    residual = totals - (totals @ visible.T) @ visible
    _, _, vt23 = np.linalg.svd(design[level_of <= 3])
    blind = vt23[-1] / np.abs(vt23[-1]).max()
    targets = {
        "mean_square": np.array([1, 1, 1, 0, 0, 0]) / 3,
        "lag1_mean": np.array([0, 0, 0, 0.5, 0, 0.5]),
        "lag2": np.array([0, 0, 0, 0, 1.0, 0]),
    }
    out["ranks_tau3"] = ranks
    out["level2_visible_is_the_two_totals_residual"] = float(np.abs(residual).max())
    out["levels23_blind_direction"] = blind.tolist()
    out["levels23_blind_overlap_with_targets"] = {k: float(blind @ v) for k, v in targets.items()}
    print(
        f"level-2 row space = span(total squares, total cross products): residual "
        f"{out['level2_visible_is_the_two_totals_residual']:.1e}"
    )
    print(
        f"levels 2-3 blind direction (m11,m22,m33,m12,m13,m23): {np.round(blind, 6)}; overlap "
        f"with targets {out['levels23_blind_overlap_with_targets']}"
    )
    d15, _ = _pair_design(15, DEPTH)
    lags15 = np.stack(
        [
            sum(
                d15[:, p]
                for p, (i, j) in enumerate(
                    [(i, i) for i in range(15)]
                    + [(i, j) for i in range(15) for j in range(i + 1, 15)]
                )
                if j - i == k
            )
            for k in range(15)
        ],
        axis=1,
    )
    out["tau15"] = {
        "rank_of_120_moments": int(np.linalg.matrix_rank(d15)),
        "rank_of_15_lags": int(np.linalg.matrix_rank(lags15)),
        "lag_condition_number": float(np.linalg.cond(lags15)),
    }
    print(
        f"tau_s = 15: rank {out['tau15']['rank_of_120_moments']}/120 moments, "
        f"{out['tau15']['rank_of_15_lags']}/15 lags, cond {out['tau15']['lag_condition_number']:.1e}"
    )

    # 2. The library readout is exact: products of the steps, on non-stationary sub-paths.
    readout, pairs = pair_moment_readout(tau=TAU, depth=DEPTH)
    rng = np.random.default_rng(SEED + 18)
    worst = 0.0
    for _ in range(2000):
        x = rng.standard_normal(TAU) * rng.uniform(0.2, 3.0, TAU)
        f = subpath_expected_signature(x, tau=TAU, depth=DEPTH)
        worst = max(worst, float(np.abs(readout @ f - [x[i] * x[j] for i, j in pairs]).max()))
    out["readout_max_error"] = worst
    print(f"library readout vs direct products, 2,000 non-stationary sub-paths: {worst:.2e}")

    # 3. Common-random-number check per effect: the readout applied to the mean feature
    #    displacement against the exact (variance excess, gamma1, gamma2).
    lags = lag_moment_readout(tau=TAU, depth=DEPTH)
    effects = _moment_effects()
    k = int(args.k)
    z = np.random.default_rng(SEED).standard_normal(TAU * k)
    all_jobs = sorted({j for _, jobs in effects.values() for j in jobs} | {("gauss", 1.0, 0.0)})
    with ProcessPoolExecutor(
        max_workers=args.workers, initializer=_init_worker, initargs=(z,)
    ) as ex:
        feats = dict(zip(all_jobs, ex.map(_persistence_job, all_jobs), strict=True))
    base = feats[("gauss", 1.0, 0.0)]

    # 4. Production standard errors: closed form under the Gaussian null (per sub-path
    #    Var(x²) = 2 over three squares, Var(x_i x_j) = 1), and measured on real-generator windows.
    n_sub = T_WINDOW // TAU
    geometry = 1 / 450 + 1 / 4500
    se_closed = np.sqrt(np.array([2 / 3, 1 / 2, 1.0]) / n_sub * geometry)
    feats_bl = window_features(
        baseline_trial_sums(n_windows=args.n_windows, seed_seq=np.random.SeedSequence(SEED + 19))
    )
    per_window = feats_bl @ lags.T
    cov_null = np.cov(per_window, rowvar=False) * geometry
    se_measured = np.sqrt(np.diag(cov_null))
    out["production_se"] = {
        "closed_form": se_closed.tolist(),
        "measured": se_measured.tolist(),
        "measured_corr_lag1_lag2": float(cov_null[1, 2] / np.sqrt(cov_null[1, 1] * cov_null[2, 2])),
        "n_windows": int(args.n_windows),
    }
    print(
        f"production SE (450/4500): closed {np.round(se_closed, 6)}  measured "
        f"{np.round(se_measured, 6)} ({args.n_windows} generator-(0) windows); corr(lag1, lag2) "
        f"{out['production_se']['measured_corr_lag1_lag2']:+.3f}"
    )

    # 5. Predicted readings at production geometry (Gaussian approximation, null covariance):
    #    the contrast reading against a point cut on the ratio.
    c11, c22, c12 = cov_null[1, 1], cov_null[2, 2], cov_null[1, 2]
    draws = np.random.default_rng(SEED + 20).multivariate_normal(
        [0.0, 0.0], [[c11, c12], [c12, c22]], size=1_000_000
    )
    se1, se_d = np.sqrt(c11), np.sqrt(c22 + 0.25 * c11 - c12)

    def readings(g1: float, g2: float) -> dict[str, float]:
        h1, h2 = g1 + draws[:, 0], g2 + draws[:, 1]
        resolved = h1 > 1.96 * se1
        d = h2 - 0.5 * h1
        return {
            "flat": float(np.mean(resolved & (d > 1.96 * se_d))),
            "decaying": float(np.mean(resolved & (d < -1.96 * se_d))),
            "unresolved": float(np.mean(~(resolved & (np.abs(d) > 1.96 * se_d)))),
            "point_cut_ratio_below_half": float(np.mean(h2 / h1 < 0.5)),
        }

    out["effects"] = {}
    for name, ((v, g1, g2), jobs) in effects.items():
        dv = np.mean([feats[j] for j in jobs], axis=0) - base
        simulated = (lags @ dv).tolist()
        rate = readings(g1, g2)
        out["effects"][name] = {
            "exact": [v, g1, g2],
            "simulated": simulated,
            "lambda": g2 / g1 if g1 else float("nan"),
            "lag1_z": g1 / se1,
            "contrast_z": (g2 - 0.5 * g1) / se_d,
            "predicted": rate,
        }
        print(
            f"{name:<44} exact ({v:.3e}, {g1:.3e}, {g2:.3e}) sim ({simulated[0]:.3e}, "
            f"{simulated[1]:.3e}, {simulated[2]:.3e}) | lambda "
            f"{out['effects'][name]['lambda']:.3f} z1 {g1 / se1:6.2f} zd "
            f"{(g2 - 0.5 * g1) / se_d:6.2f} | flat {rate['flat']:.4f} decaying "
            f"{rate['decaying']:.2e} unresolved {rate['unresolved']:.4f} | point<0.5 "
            f"{rate['point_cut_ratio_below_half']:.4f}",
            flush=True,
        )
    # The size comparison the reading's docstring cites: a flat effect at lag-1 z = 3.
    out["flat_at_lag1_z3"] = readings(3 * se1, 3 * se1)
    print(f"flat effect at lag-1 z = 3: {out['flat_at_lag1_z3']}")
    return out


def main() -> int:
    """Dispatch a subcommand and write its JSON under ``results/``; refuses to replace one."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("xor")
    p = sub.add_parser("profiles")
    p.add_argument("--k", type=int, default=300_000)
    p.add_argument("--workers", type=int, default=10)
    h = sub.add_parser("harness")
    h.add_argument("--workers", type=int, default=5)
    h.add_argument("--n-event", type=int, default=450)
    h.add_argument("--n-baseline", type=int, default=1500)
    ps = sub.add_parser("persistence")
    ps.add_argument("--k", type=int, default=300_000)
    ps.add_argument("--workers", type=int, default=10)
    lg = sub.add_parser("lag")
    lg.add_argument("--k", type=int, default=300_000)
    lg.add_argument("--workers", type=int, default=10)
    lg.add_argument("--n-windows", type=int, default=1500)
    args = parser.parse_args()
    # The dated record is the only copy (``results/`` is ignored), and at HEAD the script no
    # longer reproduces three of its five files ("Runs at"), so a re-run must not replace it:
    # refused before anything is computed (chunk 4a, lens 3, I3).
    path = OUT_DIR / f"{args.cmd}.json"
    # The mixed-power cells split the events half up, half down with ``//``: an odd count would
    # pull n − 1 windows where the record states n, and C5's −‖a_odd‖²/(n − 1) reads n (lens 8, L7).
    if args.cmd == "harness" and args.n_event % 2:
        print(
            f"FATAL: --n-event {args.n_event} is odd; the sign-mixed push needs an even count",
            file=sys.stderr,
        )
        return 2
    if path.exists():
        print(
            f"FATAL: {path} exists: it is the dated record; move it aside to re-run",
            file=sys.stderr,
        )
        return 4
    t0 = time.time()
    result = {
        "xor": cmd_xor,
        "profiles": cmd_profiles,
        "harness": cmd_harness,
        "persistence": cmd_persistence,
        "lag": cmd_lag,
    }[args.cmd](args)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("x") as fh:
        fh.write(
            json.dumps(
                result | {"wall_seconds": round(time.time() - t0, 1)}, indent=1, default=float
            )
        )
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
