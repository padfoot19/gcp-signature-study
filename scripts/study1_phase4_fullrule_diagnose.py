"""Three diagnostics of job 1010189's `full`-rule repair measurement, read from its artifacts.

Why this exists
---------------
Job 1010189 (``scripts/study1_phase4_fullrule_rescue.py``) found that excluding the New-Year events
repairs the `full` rule on every New-Year bump size, and that no repair passes the pre-committed bar
because of cells under ``era_1``. Before that could be reported, the ``era_1`` cells needed a
mechanism: the event exclusion *raised* them from 4/200 to 7/200 at alpha = 0.01. Three checks, all
recorded in ``docs/phase4_diagnostics.md`` 2026-09-23 §4 (verdict: unresolved, leaning noise):

1. **Uniformity.** The Kolmogorov–Smirnov distance of each model's stored p-values from U(0, 1),
   for ``raw`` scores under the day null, alongside the tail counts the bar reads, plus the paired
   comparison of the all-events and excluded-events p-values on the same ``era_1`` archives. The
   tail cells use two points of the distribution; the KS test uses all of it.
2. **The real era size** (``era_size``) and the large-size limit; see *Anchoring the size*.
3. **The ballast hypothesis, tested in isolation.** The candidate mechanism was that the recurring
   New-Year events spread weight evenly across calendar years, so removing them sharpens the event
   set's year-to-year imbalance, which the era model — independent random offsets per calendar
   year — would then exploit. The statistic is linear in the score field, so the era component of
   T under shift ``k`` is exactly ``delta * W[k] @ e``, with ``W[k, y]`` the T of year ``y``'s
   indicator field at shift ``k`` and ``e`` the per-year offsets. This computes ``W`` for every
   shift and geometry and simulates ``T(k) = delta * W[k] @ e + eps_k`` over many era draws.

**Anchoring the size.** A scan over ``delta`` means nothing without the real size, so
``era_size`` reads it off the run: under the era model the observed statistic's variance gains
``delta^2 |W[0]|^2``, so comparing Var(T) under ``era_1`` with Var(T) on the power runs' stationary
null archives gives ``delta``. The large-``delta`` limit is read separately, as the ratio of the
observed calendar's era exposure ``|W[0]|`` to its shifts' — the only thing that decides whether
the null absorbs an era field of any size.

**The noise approximation.** ``eps_k`` is iid N(0, 1) across shifts. The real noise term is
correlated between shifts closer than an event's duration; the approximation is adequate for the
question asked — whether a first-order era field inflates any geometry — and it is exact at the
level the geometries are compared. Seed 20260923.

Usage::

    uv run python scripts/study1_phase4_fullrule_diagnose.py [RESULTS_DIR]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_fullrule_rescue as m

base = m.base
SEED = 20260923
DRAWS = 20_000
#: 0.05 is the size measured from the run itself (``era_size``); the rest bracket it by 100x.
DELTAS = (0.0, 0.02, 0.05, 0.2, 1.0, 5.0)


def p_values(out: Path, label: str) -> np.ndarray:
    """Return one Type-I model's stored p-values, shape ``(rep, variant, geom, choice, null)``."""
    idx = [m.POWER_TASKS + i for i, (lab, _, _) in enumerate(m.type1_tasks()) if lab == label]
    return np.concatenate([np.load(out / f"task_{t:02d}.npz")["p"] for t in idx])


def uniformity(out: Path) -> None:
    """Print KS uniformity and tail counts per model, and the paired era_1 comparison."""
    v, n = m.VARIANTS.index("raw"), m.NULLS.index("day")
    print("1. Uniformity of raw-score, day-null p-values (KS vs U(0,1); rejections at .01/.05)")
    for label in ("era_1", "seasonal_0.3", "mix_1", "newyear_0.1", "newyear_0.3"):
        p_all = p_values(out, label)
        cells = []
        for g, c in (("all", 0), ("excl", 0), ("all", 1)):
            p = p_all[:, v, m.GEOMETRIES.index(g), c, n]
            ks = stats.kstest(p, "uniform").pvalue
            cells.append(f"KS {ks:.3f} {int((p <= 0.01).sum()):>2}/{int((p <= 0.05).sum()):>2}")
        print(
            f"  {label:<13}{p_all.shape[0]:>4}  all/full {cells[0]}  excl/full {cells[1]}  "
            f"all/central {cells[2]}"
        )
    p_all = p_values(out, "era_1")
    a = p_all[:, v, 0, 0, n]
    e = p_all[:, v, m.GEOMETRIES.index("excl"), 0, n]
    print("  era_1 paired, raw/full/day:")
    for al in (0.01, 0.05):
        both, only_a, only_e = (
            int(((a <= al) & (e <= al)).sum()),
            int(((a <= al) & (e > al)).sum()),
            int(((a > al) & (e <= al)).sum()),
        )
        print(f"    alpha {al}: both {both}, only all {only_a}, only excl {only_e}")
    print(f"    Spearman(p_all, p_excl) {stats.spearmanr(a, e).correlation:.3f}")


def year_weights(calendar: Path) -> tuple[dict[str, dict[str, np.ndarray]], np.ndarray]:
    """Return each geometry's per-year weight ``W[shift, year]``, for both choices, and the shifts."""
    geos = {
        k: g
        for k, g in m.geometries(base.load_calendar(calendar, check=False)).items()
        if k in ("all", "excl")
    }
    win_year = np.repeat(base._day_info()["year"], base.BLOCKS_PER_DAY)[: base.N_BLOCKS]
    years = np.unique(win_year)
    shifts = np.concatenate([[0], base.NULL_SHIFTS["day"]]).astype(np.int64)
    w: dict[str, dict[str, np.ndarray]] = {}
    for gname, geo in geos.items():
        cols = [base.set_statistics((win_year == y).astype(np.float64), geo, shifts) for y in years]
        w[gname] = {
            "full": np.stack([c[0] for c in cols], 1),
            "central": np.stack([c[1] for c in cols], 1),
        }
    return w, shifts


def era_size(out: Path, w: dict[str, dict[str, np.ndarray]]) -> None:
    """Estimate the real era size from Var(T) under era_1 against the stationary null archives."""
    idx = [m.POWER_TASKS + i for i, (lab, _, _) in enumerate(m.type1_tasks()) if lab == "era_1"]
    t_era = np.concatenate([np.load(out / f"task_{t:02d}.npz")["t"] for t in idx])
    t_null = np.concatenate(
        [np.load(out / f"task_{t:02d}.npz")["t"][:, 0] for t in range(m.POWER_TASKS)]
    )
    v = m.VARIANTS.index("raw")
    print("\n2. The real era size, from the stored T values (raw score)")
    for g in ("all", "excl"):
        for ci, c in enumerate(("full", "central")):
            gi = m.GEOMETRIES.index(g)
            v_era = t_era[:, v, gi, ci].var(ddof=1)
            v_null = t_null[:, v, gi, ci].var(ddof=1)
            w0 = w[g][c][0]
            delta = np.sqrt(max(v_era - v_null, 0.0) / float(w0 @ w0))
            print(f"  {g}/{c:<8} Var(T) era_1 {v_era:.3f}, null {v_null:.3f} -> delta {delta:.4f}")
    print("  large-delta limit: |W[0]| / median |W[k]|, and P(|W[k]| >= |W[0]|)")
    for g in ("all", "excl"):
        for c in ("full", "central"):
            n = np.linalg.norm(w[g][c], axis=1)
            print(
                f"  {g}/{c:<8} ratio {n[0] / np.median(n[1:]):.3f}, P {np.mean(n[1:] >= n[0]):.3f}"
            )


def ballast(w: dict[str, dict[str, np.ndarray]], shifts: np.ndarray) -> None:
    """Simulate a pure per-calendar-year era field against each geometry's shift null."""
    n_years = w["all"]["full"].shape[1]
    print("\n3. Ballast: coefficient of variation of the observed calendar's per-year weight")
    for g in w:
        for c in ("full", "central"):
            w0 = w[g][c][0]
            print(f"  {g:<5}{c:<8} CV {w0.std() / w0.mean():.3f}")
    gone = w["all"]["full"][0] - w["excl"]["full"][0]
    print(f"  the excluded events' per-year weight under `full`: CV {gone.std() / gone.mean():.3f}")
    rng = np.random.default_rng(SEED)
    print(f"  rejection rate under a pure era field, {DRAWS} draws (alpha .01/.05):")
    for delta in DELTAS:
        row = []
        for g in w:
            for c in ("full", "central"):
                r1 = r5 = 0
                for _ in range(0, DRAWS, 2000):
                    e = rng.standard_normal((2000, n_years))
                    t = delta * (e @ w[g][c].T) + rng.standard_normal((2000, shifts.size))
                    p = (1 + (t[:, 1:] >= t[:, :1]).sum(1)) / shifts.size
                    r1 += int((p <= 0.01).sum())
                    r5 += int((p <= 0.05).sum())
                row.append(f"{g}/{c} {r1 / DRAWS:.3f}/{r5 / DRAWS:.3f}")
        print(f"    delta {delta:<6} " + "  ".join(row))


def main() -> int:
    """Run both diagnostics on a results directory."""
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "results/phase4_fullrule_rescue_2026-09-21")
    uniformity(out)
    w, shifts = year_weights(out / "calendar.json")
    era_size(out, w)
    ballast(w, shifts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
