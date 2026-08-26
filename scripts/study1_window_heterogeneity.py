r"""Does Test A lose an effect concentrated in a minority of event windows.

Found incidentally on 2026-07-29 while building the §6.8.6 gate control: injecting an effect
into a *subset of event windows* drove the **unbiased** MMD² **negative**, and more negative
as the injection strengthened. That was recorded as a limitation of the control, but the
implication reaches further — Test A is Study 1's primary test, so if a real effect confined
to a minority of event windows reads as negative MMD², that is a **blind spot rather than an
attenuation**.

§7.8 enumerates the tests' signal-shape assumptions: A1 simultaneity, A2 stationarity
*within* a window. What this probes is a sibling that is not listed — stationarity *across
the event set*.

Two sweeps over the carrying fraction f (the share of event windows that carry the effect):

- **fixed per-window magnitude** — the natural "how much of the event set carries it" read;
  total effect falls with f, so any decline is confounded with magnitude;
- **fixed total magnitude** — per-window effect scaled as ``1/√f`` so the aggregate effect is
  held roughly constant. This one is decisive: a decline here is caused by **concentration**,
  not by there being less effect.

Run per the measurement-record discipline; result recorded in ``docs/phase6_diagnostics.md``.
Usage::

    python scripts/study1_window_heterogeneity.py
"""

from __future__ import annotations

import numpy as np

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.test_a import run_test_a_on_features

TAU, DEPTH, B = 3, 5, 200
N_WINDOWS, T, N_EGGS = 40, 60, 12


def _net_z(w: np.ndarray) -> np.ndarray:
    z = (w - 100.0) / np.sqrt(50.0)
    return np.asarray(z.mean(axis=1) * np.sqrt(w.shape[1]), dtype=np.float64)


def _feats(ws: list[np.ndarray]) -> np.ndarray:
    return np.stack([subpath_expected_signature(_net_z(w), tau=TAU, depth=DEPTH) for w in ws])


def run(
    fraction: float, *, generator: str, magnitude: float, seed: int = 11
) -> tuple[float, float]:
    """Return (unbiased MMD², p) for an effect carried by ``fraction`` of event windows."""
    rng = np.random.default_rng(seed)
    null = BinomialNullGenerator()
    n_carrying = max(1, round(fraction * N_WINDOWS))
    ev, bl = [], []
    for i in range(N_WINDOWS):
        bl.append(np.asarray(null.generate(T, N_EGGS, seed=int(rng.integers(1 << 30))), float))
        if i < n_carrying:
            if generator == "mean_shift":
                w = np.asarray(
                    MeanShiftGenerator(delta_sigma=magnitude).generate(
                        T, N_EGGS, seed=int(rng.integers(1 << 30))
                    ),
                    float,
                )
            else:
                w = np.asarray(
                    InterEggCorrelationGenerator(rho=min(magnitude, 0.99)).generate(
                        T, N_EGGS, seed=int(rng.integers(1 << 30))
                    ),
                    float,
                )
        else:
            w = np.asarray(null.generate(T, N_EGGS, seed=int(rng.integers(1 << 30))), float)
        ev.append(w)
    #: Why this diagnostic may run below the pre-registered B floor.
    #:
    #: The recorded reading is the **sign of MMD²** — `docs/phase6_diagnostics.md`: "every
    #: MMD² came out positive — no inversion anywhere". MMD² is the *observed* statistic, so
    #: the permutation count cannot move it, and the hypothesis under test (does a
    #: minority-carried effect inverse to a negative MMD²?) is answered by the sign alone.
    #: The p column is printed for orientation and is not the finding. Marked rather than
    #: silently sub-floor: the guard's design point is that sub-floor runs stay VISIBLE, and
    #: until 2026-08-25 this script's documented Usage:: simply aborted with
    #: ProtocolViolationError (the floor landed 9ed5540, after this ran).
    r = run_test_a_on_features(
        _feats(ev),
        _feats(bl),
        depth=DEPTH,
        T_seconds=T,
        c_phi=1.0,
        kernel="linear",
        B=B,
        seed=seed,
        exploratory_reason=(
            None
            if B >= B_PREREG
            else (
                "window-heterogeneity diagnostic: the recorded reading is the SIGN of the "
                "observed MMD^2, which the permutation count cannot move; p is printed for "
                "orientation only"
            )
        ),
    )
    return float(r.mmd_squared), float(r.p_value)


def main() -> None:
    """Sweep the carrying fraction under both magnitude conventions."""
    fractions = (1.0, 0.75, 0.50, 0.25, 0.125)
    for generator, base in (("mean_shift", 0.30), ("inter_egg", 0.30)):
        for mode in ("fixed per-window", "fixed total (~1/sqrt(f))"):
            print(f"\n=== {generator} | {mode} ===")
            print("     f    n_carry      MMD^2        p")
            for f in fractions:
                mag = base if mode.startswith("fixed per") else base / np.sqrt(f)
                if generator == "inter_egg":
                    mag = min(mag, 0.99)
                mmd, p = run(f, generator=generator, magnitude=float(mag))
                print(f"  {f:5.3f}   {max(1, round(f * N_WINDOWS)):4d}   {mmd:+11.4e}   {p:.4f}")


if __name__ == "__main__":
    main()
