"""§6.9.5 Day-of-week stratification (calendar-activity confound) — *exploratory*.

Descriptive only: it reports the headline (Test A) effect size restricted to each
day-of-week stratum, with bootstrap CIs, and the weekday/weekend contrast.

**One pre-registered reporting item is NOT implemented, and this note is the disclosure.**
§6.9.5's Reporting clause lists three items: per-stratum effect sizes with CIs; the
weekday/weekend contrast; and **"the event-category composition of each stratum (to expose
the §6.9.3 confound)"**. The first two are here; the third is not, and `DayOfWeekResult`
carries no field for it.

That item is not decoration — it is the mechanism by which this test's own stated reason for
being *exploratory* is made auditable. §6.9.5 is exploratory because "day-of-week is strongly
correlated with event-category (§6.9.3) — weekend events skew broadcast-synchronous", so
without the composition a reader gets stratum effect sizes with no way to see the confound the
protocol says dominates them.

The blocker is real: the composition needs `data/auxiliary/event_category_locked.csv`, the
§6.9.3 human double-coding lock-in artefact, which does not exist. But it was **undisclosed**
until 2026-09-01 — and `docs/phase5_diagnostics.md`'s dependency partition classifies §6.9.5
as "archive only (UTC-derived)" with "Auxiliary to capture now: none", which is false for this
clause. Tracked as `s1-battery-day-of-week` (`implemented_unwired`). Found by both lenses
independently (C6 and K6). It
**gates no §7.4 outcome**, carries **no sharp null / verdict**, and enters
**no** lock-in or §7.7 mapping set — exploratory because baselines are already
day-of-week-matched and the axis is confounded with §6.9.3 event-category. The
no-gate status is structural: this module produces a descriptive
:class:`DayOfWeekResult` with no ``rejected`` / ``passed`` field and no verdict
writer, and exposes no ``CONTROL_ID`` the aggregator would recognise.

Statistic: the §6.1 Test A signature MMD² restricted to a stratum's events vs the
shared matched baselines, reusing the φ-scaled signature features so the
bootstrap (resampling stratum events) recomputes only the linear MMD² on feature
rows — no re-signaturing. The stratification scheme (weekday/weekend or 7-way)
is reported, per the spec's permitted flexibility.

Archive posture: builds + unit-tests on fixtures now; the real run is
xfail-until-archive-restoration, like the other archive-gated integration tests.

References
----------
- ``docs/pre_registration.md`` §6.9.5, §6.9 (battery preamble), §6.1 (Test A).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timezone
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.bootstrap import MIN_N_FOR_CI as MIN_N_FOR_CI
from gcpsig.mmd.bootstrap import event_bootstrap_interval as _bootstrap_ci
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight, stack_window_features
from gcpsig.paths.window import Window

#: This is an exploratory, descriptive analysis: it gates nothing. Asserted by a
#: test that pins it absent from every aggregator gating set.
EXPLORATORY: Final[bool] = True

Scheme = Literal["weekday_weekend", "seven_way"]

_WEEKDAY_NAMES: Final[tuple[str, ...]] = (
    "Mon",
    "Tue",
    "Wed",
    "Thu",
    "Fri",
    "Sat",
    "Sun",
)

#: Each scheme's strata, by name, in the order :attr:`DayOfWeekResult.strata` holds them. §12.1's
#: ledger enters each scheme's per-stratum effect sizes under these names, and holds a result to
#: them (:func:`gcpsig.supervised.ledger.day_of_week_failures`).
STRATA: Final[Mapping[str, tuple[str, ...]]] = {
    "weekday_weekend": ("weekday", "weekend"),
    "seven_way": _WEEKDAY_NAMES,
}


@dataclass(frozen=True)
class StratumEffect:
    """Per-stratum descriptive effect size (no verdict)."""

    name: str
    n_events: int
    mmd_squared: float | None
    ci95_low: float | None
    ci95_high: float | None
    note: str = ""


@dataclass(frozen=True)
class DayOfWeekResult:
    """Descriptive output of :func:`run_day_of_week_analysis` (no verdict/gate)."""

    scheme: str
    strata: tuple[StratumEffect, ...]
    weekday_mmd_squared: float | None
    weekend_mmd_squared: float | None
    weekday_weekend_difference: float | None
    n_baseline_windows: int
    config_echo: Mapping[str, Any]


def _weekday_index(window: Window) -> int:
    """Monday=0 … Sunday=6 from the window's UTC start."""
    # `.weekday()` reads the datetime's own wall-clock fields, so a tz-aware window in a
    # non-UTC zone answers for its LOCAL day. `Window.__post_init__` requires tzinfo but not
    # UTC, and `Window.__eq__` compares instants — so two windows that compare EQUAL landed
    # in different strata: 2001-09-14T23:30Z (Friday, 4) and the identical instant written
    # +13:00 (Saturday, 5), i.e. weekday against weekend. `build_window` normalises to UTC,
    # so the archive path was safe; hand-built windows were not, and §9's Phase-5
    # calibration builds them by hand. Found 2026-09-02.
    return int(window.t_start.astimezone(timezone.utc).weekday())


def run_day_of_week_analysis(
    event_windows: Sequence[Window],
    baseline_windows: Sequence[Sequence[Window]],
    *,
    depth: int,
    c_phi: float,
    scheme: Scheme = "weekday_weekend",
    n_boot: int = 2000,
    seed: int | None = None,
) -> DayOfWeekResult:
    """Run the §6.9.5 descriptive day-of-week stratification.

    ``depth`` and ``c_phi`` are **required**, matching
    :func:`gcpsig.supervised.test_a.run_test_a`, which makes them keyword-only with no
    defaults so that no caller can silently run an unlocked hyperparameter. They carried
    defaults of ``5`` and ``1.0`` here until 2026-09-01, and ``c_phi = 1.0`` is not the
    locked value — it is *no φ-scaling at all* (``phi_weight``'s own docstring: "returns the
    input unchanged"). §6.9.5 specifies "the Test A statistic (§6.1)", and §6.9.1 spells out
    what that carries: "all §6.1 locked parameters unchanged (L=5, T=900 s, linear kernel,
    **φ-scaling at locked c**, B=10,000)". §9.1 selected c = 0.5.

    The stratum effect sizes are descriptive and gate nothing, but they are *reported*
    numbers, and at c = 1 they are not comparable to the headline they exist to stratify —
    while ``config_echo`` would have recorded ``"c_phi": 1.0`` looking perfectly clean.
    Found by the commitments lens (K7); 14 of the 15 existing call sites already passed
    ``c_phi`` explicitly, and the fifteenth raises before the statistic runs.

    Parameters
    ----------
    event_windows
        The event windows to stratify.
    baseline_windows
        One §4.5-matched baseline **set per event**, parallel to ``event_windows`` — the
        pairing must survive into this function, because §6.9.5 restricts the statistic to
        the stratum on both arms and a flat pool cannot say which baselines belong to the
        weekend events. This took a flat ``Sequence[Window]`` until 2026-09-02.
    depth, c_phi
        Test A signature depth and the locked §9.1 φ-scaling ``c`` (in
        production the locked value; fixtures pass ``c_phi = 1.0``). The
        per-window feature is the §5.1 sub-path expected signature at
        τ_s* = 3 s (amendment 2026-07-11), the same construction as the
        primary Phase-3 tests — so this stratification compares the same
        effect the headline measures.
    scheme
        ``"weekday_weekend"`` (default) or ``"seven_way"``. Reported, per the
        spec's permitted flexibility.
    n_boot
        Bootstrap resamples for the per-stratum CI.
    seed
        Base seed; ``None`` derives from :data:`gcpsig.config.RNG_SEED`.

    Notes
    -----
    **Per-stratum seed derivation.** Each stratum's bootstrap CI is drawn from
    its own stream, offset from ``base_seed`` by a fixed amount that depends
    only on which stratum it is:

    ==========================  ====================
    stratum                     bootstrap seed
    ==========================  ====================
    weekday index ``d`` (0–6)   ``base_seed + d``
    ``"weekday"`` (Mon–Fri)     ``base_seed + 100``
    ``"weekend"`` (Sat–Sun)     ``base_seed + 200``
    ==========================  ====================

    The offsets are stated here rather than left implicit because the CIs are
    reported numbers: a reader given the seed must be able to re-derive the
    interval for a named stratum without reading this function. Two properties
    are load-bearing and the rest is convention — the offsets must be pairwise
    distinct (a shared stream would correlate the CIs of strata that are then
    compared against each other), and the ``d``-indexed block must not collide
    with 100/200, so the seven-way arm and the weekday/weekend contrast draw
    independently even though both run on the same call.
    """
    if not event_windows or not baseline_windows:
        raise ValueError("need at least one event and one baseline window")
    if len(baseline_windows) != len(event_windows):
        raise ValueError(
            f"baseline_windows must carry one §4.5-matched set per event: got "
            f"{len(baseline_windows)} sets for {len(event_windows)} events"
        )
    if any(not group for group in baseline_windows):
        raise ValueError("every event needs at least one matched baseline window")
    if scheme not in ("weekday_weekend", "seven_way"):
        raise ValueError(f"scheme must be 'weekday_weekend' or 'seven_way'; got {scheme!r}")

    base_seed = int(RNG_SEED if seed is None else seed)
    # §5.1 sub-path expected-signature features (amendment 2026-07-11) — the
    # same construction as the primary Phase-3 tests, so the day-of-week
    # stratification compares the headline effect rather than a stale
    # whole-window one. stack_window_features returns raw (c = 1) features;
    # phi_weight applies the locked c^n level weighting.
    # Baselines travel with their event. §6.9.5 restricts the Test A statistic to the
    # stratum **on both arms** (amendment 2026-09-02); pooling them across strata discards
    # §4.5's per-event day-of-week matching at this boundary and makes this section's own
    # premise (a) — "baselines are already day-of-week-matched" — false, since the weekend
    # stratum would then be contrasted against a pool roughly five-sevenths weekday.
    # Measured on a substrate with a weekday/weekend difference in both arms and NO event
    # effect: pooled −0.0158 against stratified +0.0016, over 5 trials against a true zero.
    #
    # Flattened once so the signature transform runs a single time; `baseline_owner` records
    # which event each baseline belongs to, and stratum selection is an index operation.
    flat_baselines = [w for group in baseline_windows for w in group]
    baseline_owner = np.array(
        [i for i, group in enumerate(baseline_windows) for _ in group], dtype=np.int64
    )
    baseline_features = phi_weight(
        stack_window_features(flat_baselines, tau=SUBPATH_TAU_HEADLINE, depth=depth),
        c=c_phi,
        depth=depth,
    )
    # Precompute per-event features once, keyed by weekday index.
    event_features = phi_weight(
        stack_window_features(event_windows, tau=SUBPATH_TAU_HEADLINE, depth=depth),
        c=c_phi,
        depth=depth,
    )
    weekday_of = np.array([_weekday_index(w) for w in event_windows], dtype=np.int64)

    def _effect(name: str, mask: npt.NDArray[np.bool_], stratum_seed: int) -> StratumEffect:
        feats = event_features[mask]
        n = int(feats.shape[0])
        if n < 2:
            return StratumEffect(name, n, None, None, None, note="underpowered (n < 2)")
        # Both arms restricted: only the baselines matched to *this stratum's* events.
        #
        # No `< 2` guard on this side: every baseline group is validated non-empty above, so
        # a stratum that got past `n < 2` has at least two events and therefore at least two
        # matched baselines. A guard was written here on 2026-09-02 and removed the same day
        # — the mutation campaign flagged all five of its mutants as survivors, which is what
        # unreachable code looks like from the outside (`docs/testing_instructions.md` §2.5:
        # a guard nothing can reach is decoration, and a green suite cannot tell).
        base = baseline_features[np.isin(baseline_owner, np.flatnonzero(mask))]
        mmd2 = float(linear_mmd_squared(feats, base))
        lo, hi = _bootstrap_ci(feats, base, n_boot=n_boot, seed=stratum_seed)
        # The point estimate stands at any n >= 2; only the interval has a floor, because
        # only the interval was measured to miss its nominal rate below it (§6.9.5,
        # amendment 2026-09-07). Say which of the two is being withheld and why.
        note = "" if n >= MIN_N_FOR_CI else f"CI withheld (underpowered, n < {MIN_N_FOR_CI})"
        return StratumEffect(name, n, mmd2, lo, hi, note=note)

    if scheme == "seven_way":
        strata = tuple(
            _effect(name, weekday_of == d, base_seed + d)
            for d, name in enumerate(STRATA["seven_way"])
        )
    else:
        is_weekend = weekday_of >= 5
        weekday_name, weekend_name = STRATA["weekday_weekend"]
        strata = (
            _effect(weekday_name, ~is_weekend, base_seed + 100),
            _effect(weekend_name, is_weekend, base_seed + 200),
        )

    # The weekday/weekend contrast is the headline descriptive comparison
    # regardless of scheme.
    #
    # Only ``.mmd_squared`` survives from these two, and that is seed-independent
    # (``_effect`` computes it before drawing) — so both bootstraps run and their CIs
    # are discarded. Under the default scheme they also duplicate the identical calls
    # above, which ``test_headline_contrast_agrees_with_the_weekday_weekend_strata``
    # pins. Kept as-is because the ``seven_way`` scheme needs a contrast that is not
    # among its strata; the cost is two wasted bootstraps in the common path, and the
    # seeds here are consequently unpinned by any test. Noted rather than optimised:
    # this module computes a reported quantity, so a change belongs in
    # ``docs/optimization_ledger.md``.
    is_weekend = weekday_of >= 5
    weekday_eff = _effect("weekday", ~is_weekend, base_seed + 100)
    weekend_eff = _effect("weekend", is_weekend, base_seed + 200)
    diff: float | None = None
    if weekday_eff.mmd_squared is not None and weekend_eff.mmd_squared is not None:
        diff = weekday_eff.mmd_squared - weekend_eff.mmd_squared

    config_echo: dict[str, Any] = {
        "scheme": scheme,
        "depth": int(depth),
        "c_phi": float(c_phi),
        "n_boot": int(n_boot),
        "seed": base_seed,
        "exploratory": EXPLORATORY,
    }
    return DayOfWeekResult(
        scheme=scheme,
        strata=strata,
        weekday_mmd_squared=weekday_eff.mmd_squared,
        weekend_mmd_squared=weekend_eff.mmd_squared,
        weekday_weekend_difference=diff,
        # `len(baseline_windows)` counts matched SETS, not windows — and the length guard
        # above forces that to equal the event count, so the field was identically
        # `len(event_windows)` from the 2026-09-02 signature change until 2026-09-07.
        # It is the only sample-size number this result carries.
        n_baseline_windows=len(flat_baselines),
        config_echo=config_echo,
    )
