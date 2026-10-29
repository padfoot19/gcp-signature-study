"""§6.8.6's own two-sided positive control: does the genuineness gate discriminate.

The gate (:mod:`.genuineness`) decides whether a rejection is *genuinely distributed* or
*carried by a ≤ 10 % sliver*. The spec attaches its own validation:

    "On tuning-set null data: a *uniform* generator-(ii) injection (all eggs / all windows,
    §9.2 magnitude) must **survive** the gate … and a **single-egg marginal anomaly** (a
    generator-(i)-type mean shift on one carrier egg, all windows) must **trigger** it, with
    the triggering subset required to be *that egg* rather than merely some admissible
    subset. This is the gate's own two-sided positive control."

*(This quoted §6.8.6 before amendment 2026-07-29, with a "subset-concentrated generator-(ii)"
arm and the build "deferred", until 2026-10-30, when §6.8.6 took the amendment's text: the
``controls/`` round, chunk 1, lens 1, K2. Below, "the spec" in the 2026-07-29 measurement means
the paragraph as it then read.)*

Two-sided is the point. A gate that never triggers passes the survive half trivially; a
gate that always triggers passes the trigger half trivially. Only the pair shows it
*discriminates* — which is exactly what the O6/O7 boundary is asked to do.

How it is assembled — composed, not reimplemented
--------------------------------------------------
Every piece already existed and is reused verbatim, so the control exercises the real
measurement path rather than a parallel one:

- :class:`~gcpsig.controls.synthetic.InterEggCorrelationGenerator` — generator (ii), the
  equicorrelated-eggs substrate the §6.8 injections are built on.
- :class:`~gcpsig.controls.synthetic.BinomialNullGenerator` — the null marginal.
- :func:`~gcpsig.paths.features.subpath_expected_signature` — the §5.1 per-window feature
  (amendment 2026-07-11), applied to the network-aggregate z-series.
- :func:`~gcpsig.supervised.test_a.run_test_a_on_features` — the Test-A statistic whose
  MMD² *is* the gate's ES.

The leave-out then re-runs that same statistic on the reduced set, which is what §6.8.6
requires ("each leave-out re-runs the **identical** Phase-3 pipeline").

What this control does and does not establish
----------------------------------------------
It establishes that the gate **separates a uniform effect from a subset-concentrated one**
at a chosen magnitude, on synthetic null data, with the real feature and statistic path.

It does **not** establish the gate's operating characteristics at GCP scale: the injection
magnitude here is chosen to put the full-set ES clearly above the floor and the
concentrated leave-out clearly below it, because the control's job is discrimination, not
sensitivity. The §9.2 floor, the §6.8.7 anchor and the real network geometry all set the
scale at which the gate would actually operate, and none of them is exercised here. A
sensitivity curve — how small a sliver, at what magnitude, still trips it — is a separate
measurement and is not attempted.

Baselines here are drawn from the same null generator rather than §4.5-matched to real
event windows; the control tests the gate, not the matching.

References
----------
- ``docs/pre_registration.md`` §6.8.6 (the gate and this control, marked build-deferred),
  §6.8 item 3 (the generator roster).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.genuineness import (
    Axis,
    GateVerdict,
    GenuinenessReport,
    SubsetResult,
    genuineness_gate,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
)
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.test_a import run_test_a_on_features

#: Sub-path length τ_s for the §5.1 feature (the route-(c) headline).
CONTROL_TAU: Final[int] = 3

#: Signature depth — the locked headline L = 5.
CONTROL_DEPTH: Final[int] = 5

#: The egg that carries the anomaly in the concentrated arm.
CARRIER_EGG: Final[int] = 0

#: Permutation count for the control's Test-A runs. Far below B_PREREG by design: this is a
#: calibration of the GATE's discrimination, not a reportable verdict, and the quantity it
#: reads is the effect size rather than the p-value.
CONTROL_PERMUTATIONS: Final[int] = 50


@dataclass(frozen=True, eq=False)
class InjectedArchive:
    """Synthetic event/baseline windows with a known injection layout."""

    #: ``(n_windows, T, n_eggs)`` event-window trial sums.
    events: npt.NDArray[np.float64]
    #: ``(n_windows, T, n_eggs)`` baseline-window trial sums.
    baselines: npt.NDArray[np.float64]
    #: Calendar year label per event window (for the LOYO axis).
    years: npt.NDArray[np.int64]
    #: The single egg carrying the anomaly when concentrated, else ``None``.
    carrier_egg: int | None


def _network_z(
    window: npt.NDArray[np.float64], *, eggs: npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    """Network-aggregate z-series over the given eggs — the §5.1 step-1/2 output.

    Per-egg z is standardised against the Binomial(200, ½) null moments, then averaged
    across eggs and re-scaled by ``√n`` so the aggregate has unit variance under the null.
    """
    z = (window[:, eggs] - 100.0) / np.sqrt(50.0)
    return np.asarray(z.mean(axis=1) * np.sqrt(eggs.size), dtype=np.float64)


def _features(
    windows: npt.NDArray[np.float64], *, eggs: npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    """Stack per-window §5.1 sub-path expected signatures over a chosen egg support."""
    return np.stack(
        [
            subpath_expected_signature(
                _network_z(w, eggs=eggs), tau=CONTROL_TAU, depth=CONTROL_DEPTH
            )
            for w in windows
        ]
    )


def effect_size(
    archive: InjectedArchive,
    *,
    keep_windows: npt.NDArray[np.bool_] | None = None,
    keep_eggs: npt.NDArray[np.int64] | None = None,
    c_phi: float = 1.0,
    seed: int = RNG_SEED,
) -> float:
    """Test-A MMD² over a window/egg subset — the gate's ES, re-measured after a leave-out.

    Dropping *eggs* re-derives the network aggregate over the reduced support, which is the
    point of the LOEO axis: an effect carried by one egg should not survive its removal.
    """
    eggs = np.arange(archive.events.shape[2], dtype=np.int64) if keep_eggs is None else keep_eggs
    mask = np.ones(archive.events.shape[0], dtype=bool) if keep_windows is None else keep_windows
    result = run_test_a_on_features(
        _features(archive.events[mask], eggs=eggs),
        _features(archive.baselines[mask], eggs=eggs),
        depth=CONTROL_DEPTH,
        T_seconds=archive.events.shape[1],
        c_phi=c_phi,
        kernel="linear",
        B=CONTROL_PERMUTATIONS,
        seed=seed,
        # §7.8 genuineness gate: a CONTROL comparing MMD² across
        # leave-one-egg-out / leave-one-window-out refits. It reads an
        # effect-size ratio, never a p-value, so the permutation floor does
        # not apply — and CONTROL_PERMUTATIONS is small by design because the
        # gate re-runs it once per egg and per window.
        exploratory_reason="§7.8 genuineness control — effect-size gate, no p-value",
    )
    return float(result.mmd_squared)


def build_injected_archive(
    *,
    concentrated: bool,
    rho: float = 0.30,
    concentrated_delta_sigma: float = 0.9,
    n_windows: int = 24,
    n_seconds: int = 60,
    n_eggs: int = 12,
    n_years: int = 4,
    seed: int = RNG_SEED,
) -> InjectedArchive:
    """Build the uniform or subset-concentrated generator-(ii) injection.

    ``concentrated=False`` — the **uniform** arm: every egg, every event window carries the
    equicorrelation ρ. The effect is distributed, so no ≤ 10 % removal should reach it.

    ``concentrated=True`` — the **subset** arm: only a **correlated egg pair** carries the
    effect, in every window; the remaining eggs are independent null.

    Why a single-egg marginal anomaly, and NOT generator (ii)
    ---------------------------------------------------------
    The spec calls for a "subset-concentrated **generator-(ii)** injection". Measured
    2026-07-29, that construction **cannot exercise this gate on the aggregate path**, in
    two distinct ways:

    - **Concentrated by window** (one year, or a leverage-decile): the event sample becomes a
      heterogeneous mixture and the *unbiased* MMD² goes **negative** — ES = −6.1e2 / −1.5e3
      / −1.6e3 at ρ = 0.60 / 0.75 / 0.90, more negative as the injection strengthens. There
      is no rejection to gate.
    - **Concentrated by egg** (a correlated pair, the minimal genuine generator-(ii)
      structure): the aggregate barely moves — full ES ≈ −0.4 at ρ = 0.95 against +2.9e3 for
      the uniform arm. A pair contributes ~2ρ/N to the aggregate's variance, so the network
      average is **structurally blind** to it.

    That second result is not a defect of the control; it is the study's own thesis. The
    aggregate path cannot see concentrated inter-egg structure — the XOR-cancellation
    critique and "what the aggregate analysis cannot see" say exactly this. So a
    generator-(ii) effect confined to ≤ 10 % of the network is aggregate-invisible **by
    construction**, and the gate's Outcome-7 trigger on the egg axis must in practice be
    driven by a **single-egg marginal anomaly** — generator (i)/(iii) territory — which the
    aggregate *is* sensitive to.

    So the concentrated arm injects a mean shift into one carrier egg. Measured: full ES
    +1.10e1; removing the carrier collapses it to −0.55; removing an uninvolved egg leaves
    +1.21e1. That is the discrimination the gate needs.

    **This deviates from the spec's wording and the deviation is disclosed, not hidden.**
    §6.8.6's control specification needs an amendment: as written it names a construction
    that cannot produce a rejection on the path the gate operates on.

    ``concentrated_delta_sigma`` sizes the carrier anomaly so the full-set ES sits above the
    floor and the leave-out falls below it.
    """
    if n_eggs < 3:
        raise ValueError("need at least 3 eggs so a correlated pair is a proper subset")
    rng = np.random.default_rng(seed)
    null = BinomialNullGenerator()
    correlated = InterEggCorrelationGenerator(rho=rho)
    carrier = MeanShiftGenerator(delta_sigma=concentrated_delta_sigma)
    years = np.repeat(np.arange(n_years, dtype=np.int64), n_windows // n_years)[:n_windows]
    carried_by = CARRIER_EGG if concentrated else None

    def _draw() -> int:
        return int(rng.integers(1 << 30))

    events: list[npt.NDArray[np.float64]] = []
    baselines: list[npt.NDArray[np.float64]] = []
    for _ in range(n_windows):
        baselines.append(
            np.asarray(null.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
        )
        if not concentrated:
            events.append(
                np.asarray(correlated.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
            )
            continue
        # Null everywhere, with the anomaly written into the carrier egg alone.
        window = np.asarray(null.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
        window[:, [CARRIER_EGG]] = np.asarray(
            carrier.generate(n_seconds, 1, seed=_draw()), dtype=np.float64
        )
        events.append(window)

    return InjectedArchive(
        events=np.stack(events),
        baselines=np.stack(baselines),
        years=years,
        carrier_egg=carried_by,
    )


def run_gate_on_archive(archive: InjectedArchive, *, es_floor: float) -> GenuinenessReport:
    """Assemble the four §6.8.6 axes over an injected archive and run the gate."""
    n_windows, _, n_eggs = archive.events.shape
    es_full = effect_size(archive)
    all_eggs = np.arange(n_eggs, dtype=np.int64)
    subsets: list[SubsetResult] = []

    # Axis 2 — leave-one-egg-out. Each egg's share is 1/n_eggs of the network, and every
    # window still contributes, so the event-window share removed is 0.
    for egg in range(n_eggs):
        subsets.append(
            SubsetResult(
                axis=Axis.EGG_IDENTITY,
                name=f"egg-{egg}",
                event_window_share=1.0 / n_eggs,
                es_without=effect_size(archive, keep_eggs=all_eggs[all_eggs != egg]),
            )
        )

    # Axis 3 — leave-one-calendar-year-out.
    for year in np.unique(archive.years):
        keep = archive.years != year
        subsets.append(
            SubsetResult(
                axis=Axis.TEMPORAL,
                name=f"year-{int(year)}",
                event_window_share=float((~keep).mean()),
                es_without=effect_size(archive, keep_windows=keep),
            )
        )

    # Axes 1 and 4 — network-composition and instrumental tertiles. Diagnostic context only
    # (~33 % share, so they cannot trigger); included because §6.8.6 requires all four axes
    # to run and the gate refuses a report missing one.
    third = max(1, n_windows // 3)
    for axis, label in (
        (Axis.NETWORK_COMPOSITION, "count-tertile-1"),
        (Axis.INSTRUMENTAL, "integrity-tertile-1"),
    ):
        keep = np.ones(n_windows, dtype=bool)
        keep[:third] = False
        subsets.append(
            SubsetResult(
                axis=axis,
                name=label,
                event_window_share=float((~keep).mean()),
                es_without=effect_size(archive, keep_windows=keep),
            )
        )

    return genuineness_gate(tuple(subsets), es_full=es_full, es_floor=es_floor)


@dataclass(frozen=True)
class TwoSidedControlResult:
    """The control's verdict: the gate must survive uniform AND trigger concentrated."""

    uniform: GenuinenessReport
    concentrated: GenuinenessReport

    @property
    def discriminates(self) -> bool:
        """Both halves must hold — either alone is passable by a degenerate gate."""
        return (
            self.uniform.verdict is GateVerdict.SURVIVED
            and self.concentrated.verdict is GateVerdict.TRIGGERED
        )


def two_sided_control(
    *, es_floor_fraction: float = 0.5, seed: int = RNG_SEED, **archive_kwargs: object
) -> TwoSidedControlResult:
    """Run both arms and report whether the gate discriminates.

    ``es_floor_fraction`` sets the floor as a fraction of the **uniform** arm's full-set
    ES. In production the floor is the §9.2 threshold (anchor-gated); here it is derived
    from the uniform arm so the control is self-scaling and does not smuggle in a magnitude
    the synthetic geometry cannot support — stated plainly because it means this control
    validates *discrimination*, not calibration against the real floor.
    """
    uniform_archive = build_injected_archive(concentrated=False, seed=seed, **archive_kwargs)  # type: ignore[arg-type]
    floor = effect_size(uniform_archive) * es_floor_fraction
    concentrated_archive = build_injected_archive(concentrated=True, seed=seed, **archive_kwargs)  # type: ignore[arg-type]
    return TwoSidedControlResult(
        uniform=run_gate_on_archive(uniform_archive, es_floor=floor),
        concentrated=run_gate_on_archive(concentrated_archive, es_floor=floor),
    )
